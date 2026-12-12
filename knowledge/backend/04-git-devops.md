# Git и DevOps

Категория: разработка · Git, CI/CD, Docker, деплой

## Git: команды
- `git status`, `git diff`, `git log --oneline --graph`
- `git add -p` — частичное стейджинг.
- `git commit -m "type(scope): message"` — conventional commits.
- `git rebase -i` для чистки истории перед PR.
- `git stash` для быстрого переключения.
- `git revert` вместо `reset --hard` в общей ветке.

## Ветвление
Trunk-based: короткоживущие ветки, PR в main. Feature branches, защита main, обязательные ревью и CI. Merge vs squash: squash — чистая линейная история.

## Коммиты
Атомарные, осмысленные сообщения. Формат: `feat: add login`, `fix: correct timeout`, `refactor: extract hook`, `docs:`, `test:`, `chore:`. Тело коммита — почему, не что.

## CR-ревью
Маленькие PR (до 400 строк), описание с контекстом и скриншотами, чек-лист. Ревьюер — про архитектуру/читаемость/тесты, не про вкус.

## Docker
- Многостадийные сборки (build → runtime).
- Небольшие базовые образы (python:3.12-slim, alpine — осторожно с glibc).
- `.dockerignore`, не-root пользователь.
- Кэш слоёв: сначала зависимости, потом код.
- Healthcheck, сигналы.

## Docker Compose
Сервисы, volumes, env_file, depends_on с healthcheck, сети. Для локальной разработки — Postgres/Redis в compose.

## CI/CD
GitHub Actions/GitLab CI: lint → test → build → deploy. Кэш зависимостей. Матрица версий. Секреты — в secrets, не в логах. Деплой: стратегии blue-green/rolling/canary, откат.

## Конфигурация
12-factor: конфиг через env, секреты в менеджере (Vault, AWS Secrets Manager, Doppler), ни в коем случае не в git.

## Наблюдаемость
- Логи структурированные (JSON), уровни, correlation id.
- Метрики (Prometheus) — latency, error rate, saturation.
- Трейсинг (OpenTelemetry) для распределённых систем.
- Алерты по симптомам (пользовательские ошибки/латентность), не по каждой метрике.
- Sentry для ошибок фронта/бэка.

## Деплой
- Миграции ДО кода или совместимые.
- Zero-downtime: rolling, readiness probes.
- Rollback-план на каждый деплой.
- Feature flags для рискованных изменений.
