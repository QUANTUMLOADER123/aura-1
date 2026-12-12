# Фаза 3: инструменты с GitHub, тесты, CI и экспертные практики

Все цифры — из реальных прогонов. Логи: `logs/fetch_tools.log`. Тесты: `tests/`.

## 1. Каталог 414 инструментов с реальными данными GitHub API

`scripts/fetch_github_tools.py` — 414 репозиториев в 11 категориях, живые данные:
★, язык, лицензия, дата пуша, темы, ссылки.

| Категория | Примеры (реальные звёзды на момент сборки) |
|---|---|
| testing (49) | pytest ★14.9k, hypothesis ★9.4k, playwright ★102k, cypress ★51k |
| linting (31) | ruff ★52k, prettier ★53k, eslint ★28k, biome, pre-commit |
| cicd (44) | actions/checkout, act, renovate, goreleaser, semantic-release |
| backend (47) | fastapi, django, sqlalchemy, pydantic, httpx, celery, nest |
| frontend (47) | react, next.js ★130k, vue, svelte, tailwind ★90k, vite, tanstack |
| databases (33) | postgres, pgvector, redis, duckdb ★30k, qdrant, clickhouse |
| devops (49) | kubernetes, compose ★39k, k9s, traefik, caddy, vault |
| ai (51) | transformers ★170k, ollama ★190k, llama.cpp ★139k, peft, vllm |
| observability (14) | prometheus, grafana, jaeger, sentry, opentelemetry |
| security (20) | OWASP CheatSheet, gitleaks ★20k, trivy, zaproxy, DOMPurify |
| cli (29) | typer, click, rich, textual, bubbletea, ripgrep ★57k, jq |

Проверенные запросы в чате:

| Запрос | Ответ |
|---|---|
| «какие библиотеки для тестирования в Python?» | pytest → hypothesis → playwright-python (с ★) |
| «что лучше: pytest или unittest?» | таблица сравнения; unittest — stdlib, без установки |
| «расскажи про ruff» | карточка: ★51.9k, Rust, MIT, ссылка, темы |
| «посоветуй линтер для JS» | prettier, husky, eslint с рекомендацией |

## 2. Генератор тестов (pytest + Hypothesis)

```bash
aura tests module.py -o tests/test_module.py
```

На тестовом `calc.py` (4 функции): **13 тестов, все проходят**.
Генерирует: дымовые тесты, проверки `pytest.raises` для документированных
исключений, граничные значения (0, -1, 2**31), пустые коллекции,
property-based тест Hypothesis.

## 3. Генератор CI/Docker

Определяет стек (`pyproject.toml`, `package.json`, `go.mod`, зависимости) и пишет
`.github/workflows/ci.yml` (линт + матрица + кэш + `--cov-fail-under`),
`Dockerfile` (non-root + healthcheck), `docker-compose.yml` (app + Postgres + Redis
с healthcheck), `.pre-commit-config.yaml`, `.gitignore`.
Все YAML проверены парсером; найден и исправлен баг дублирования `depends_on`.

## 4. 25 экспертных тем без LLM (`aura/practices.py`)

SOLID · DRY/KISS/YAGNI · пирамида тестов · flaky · моки · покрытие · фикстуры ·
параметризация · тесты FastAPI · профилирование · SQL · кэш · архитектура ·
код-ревью · Git · отладка · безопасность · Dockerfile · логи ·
монолит/микросервисы · N+1 · rate limiting · feature flags · REST vs GraphQL · деплой.

Каждый ответ — с кодом и конкретикой. Найдено и исправлено: «SOLID» больше не
путается с SolidJS (практики проверяются раньше каталога инструментов).

## 5. База знаний выросла до 390 чанков

Добавлены плейбуки: `backend/06-testing-playbook.md`, `07-ci-cd-playbook.md`,
`08-architecture-playbook.md` + 11 каталогов `devtools/*.md`.

## 6. Проверка на 15 реальных вопросах — 15/15

SOLID, инструменты тестирования, ruff, pytest vs unittest, оптимизация SQL, N+1,
CI, генерация тестов, закон Хика, 1234*5678 (=7006652), 15% от 240,
2x+10=30, деплой, feature flags, монолит/микросервисы.

Найденные и исправленные баги:
- большие числа выводились как `7.00665e+06` → теперь `7006652` (регрессионный тест);
- «N+1» матчил `unittest` по подстроке → уточнён поиск в toolbox;
- дублирование `depends_on` в compose;
- `SOLID` → SolidJS (порядок маршрутов);
- дубль заголовка в экспертных ответах.

## Запуск

```bash
aura tools --category testing --lang python --top 10
aura tests path/to/module.py
aura ci --path . --write
python -m pytest tests/ -q     # 29 passed
```

Сервер: `python server.py` → live preview.
