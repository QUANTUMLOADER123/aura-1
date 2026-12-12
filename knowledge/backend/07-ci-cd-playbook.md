# CI/CD: рабочий плейбук

Категория: разработка · CI, CD, GitHub Actions, Docker

## GitHub Actions: минимальный рабочий CI

```yaml
name: CI
on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: "3.12", cache: pip}
      - run: pip install -r requirements.txt pytest pytest-cov
      - run: pytest --cov --cov-fail-under=70
```

Кэш включается одной строкой `cache: pip` — это ускоряет CI в 2–5 раз.

## Матрица версий

```yaml
strategy:
  fail-fast: false
  matrix:
    python-version: ["3.10", "3.11", "3.12"]
    os: [ubuntu-latest]
```

`fail-fast: false` — увидишь все падения, а не только первое.

## Экономия минут

```yaml
concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true
```

- запускай тяжёлое только на PR в main;
- `paths-ignore: ["docs/**", "*.md"]`;
- разделяй lint (быстро) и тесты (долго) на разные jobs — падение видно раньше.

## Секреты и права

```yaml
permissions:
  contents: read
env:
  DATABASE_URL: ${{ secrets.DATABASE_URL }}
```

Никогда не печатай секреты (`echo`, `set -x`). Для PR из форков секреты недоступны —
это защита, не баг.

## Docker-сборка в CI

```yaml
- uses: docker/setup-buildx-action@v3
- uses: docker/build-push-action@v6
  with:
    context: .
    push: ${{ github.ref == 'refs/heads/main' }}
    tags: ghcr.io/${{ github.repository }}:${{ github.sha }}
    cache-from: type=gha
    cache-to: type=gha,mode=max
```

Кэш слоёв (`type=gha`) — самая полезная настройка после кэша pip.

## CD: безопасный деплой

1. Тег/образ с git sha — уникальный артефакт.
2. Миграции БД отдельным шагом, обратно совместимые.
3. Blue-green или canary: 10% трафика → метрики → 100%.
4. Health-check перед переключением трафика.
5. Автооткат по алерту (error rate > 1%).

```bash
# пример: миграции до переключения
alembic upgrade head
kubectl set image deploy/app app=registry/app:$SHA
kubectl rollout status deploy/app --timeout=120s
```

## Проверки качества в пайплайне

| Проверка | Инструмент | Блокирует merge |
|---|---|---|
| Линт | ruff / eslint | да |
| Формат | ruff format / prettier | да |
| Типы | mypy / tsc --noEmit | да (для нового кода) |
| Тесты | pytest / vitest | да |
| Покрытие | pytest-cov | да (порог 70%) |
| Секреты | gitleaks | да |
| Зависимости | pip-audit / npm audit | предупреждение |
| Docker | trivy | предупреждение |

## Что чаще всего ломается

- **CI зелёный, прод красный** — разные версии зависимостей → lock-файл.
- **Долгий CI** — ставь `--cov` только на одном job, остальное без покрытия.
- **Флаки в CI** — таймауты и часовые пояса; фиксируй TZ и используй fake-время.
- **Кэш «залип»** — версия ключа по хэшу lock-файла, а не по дате.
