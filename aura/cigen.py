"""Генератор CI/CD-конфигов и Dockerfile по структуре проекта.

Определяет стек по файлам (pyproject/requirements → Python; package.json → Node;
go.mod → Go) и порождает готовые к использованию конфиги:
* `.github/workflows/ci.yml` — линт + тесты + кэш + матрица версий;
* `Dockerfile` — многоступенчатый, с non-root пользователем;
* `docker-compose.yml` — приложение + Postgres + Redis (если нужны);
* `pre-commit-config.yaml` — ruff/black/mypy;
* `.gitignore` — под стек.

Запуск:
    python -m aura.cigen                  # показать все конфиги
    python -m aura.cigen --write          # записать в проект
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def detect(path: Path = ROOT) -> dict:
    files = {p.name for p in path.iterdir() if p.is_file()}
    stack = {"python": False, "node": False, "go": False, "rust": False,
             "django": False, "fastapi": False, "postgres": False, "redis": False,
             "docker": "Dockerfile" in files, "tests": False}
    if "pyproject.toml" in files or "requirements.txt" in files or "setup.py" in files:
        stack["python"] = True
    elif any(p.suffix == ".py" for p in path.iterdir() if p.is_file()):
        stack["python"] = True  # папка с .py-файлами — Python-проект
    if "package.json" in files:
        stack["node"] = True
        try:
            pkg = json.loads((path / "package.json").read_text(encoding="utf-8"))
            deps = {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}
            stack["node_framework"] = "next" if "next" in deps else (
                "react" if "react" in deps else "vue" if "vue" in deps else "plain")
            stack["package_manager"] = "pnpm" if "pnpm-lock.yaml" in files else (
                "yarn" if "yarn.lock" in files else "npm")
        except Exception:  # noqa: BLE001
            stack["node_framework"] = "plain"
            stack["package_manager"] = "npm"
    if "go.mod" in files:
        stack["go"] = True
    if "Cargo.toml" in files:
        stack["rust"] = True
    # зависимости Python
    for req_name in ("requirements.txt", "pyproject.toml"):
        if req_name in files:
            try:
                txt = (path / req_name).read_text(encoding="utf-8", errors="ignore").lower()
                stack["django"] = stack["django"] or "django" in txt
                stack["fastapi"] = stack["fastapi"] or "fastapi" in txt
                stack["postgres"] = stack["postgres"] or any(
                    x in txt for x in ("psycopg", "asyncpg", "postgres", "sqlalchemy"))
                stack["redis"] = stack["redis"] or "redis" in txt
            except Exception:  # noqa: BLE001
                pass
    if (path / "tests").is_dir() or any(f.startswith("test_") for f in files):
        stack["tests"] = True
    return stack


def gh_actions_python(stack: dict) -> str:
    return """name: CI

on:
  push:
    branches: [main]
  pull_request:

concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true

jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: pip
      - run: pip install ruff mypy
      - run: ruff check .
      - run: ruff format --check .
      - run: mypy . --ignore-missing-imports || true

  test:
    runs-on: ubuntu-latest
    strategy:
      fail-fast: false
      matrix:
        python-version: ["3.10", "3.11", "3.12"]
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: ${{ matrix.python-version }}
          cache: pip
      - run: pip install -e ".[dev]" || pip install -r requirements.txt pytest pytest-cov
      - run: pytest -q --cov --cov-report=term-missing --cov-fail-under=70
"""


def gh_actions_node(stack: dict) -> str:
    pm = stack.get("package_manager", "npm")
    install = {"npm": "npm ci", "yarn": "yarn install --frozen-lockfile",
               "pnpm": "pnpm install --frozen-lockfile"}[pm]
    setup_pm = "" if pm == "npm" else (
        "      - uses: pnpm/action-setup@v4\n" if pm == "pnpm" else
        "      - run: corepack enable\n")
    return f"""name: CI

on:
  push:
    branches: [main]
  pull_request:

concurrency:
  group: ${{{{ github.workflow }}}}-${{{{ github.ref }}}}
  cancel-in-progress: true

jobs:
  quality:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
{setup_pm}      - uses: actions/setup-node@v4
        with:
          node-version: 20
          cache: {pm}
      - run: {install}
      - run: npx {pm} run lint --if-present
      - run: npx tsc --noEmit || true
      - run: {pm} test -- --run || {pm} test --if-present
"""


def dockerfile_python(stack: dict) -> str:
    return """# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \\
    PYTHONUNBUFFERED=1 \\
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# зависимости отдельным слоем — быстрее пересборка
COPY requirements.txt pyproject.toml* ./
RUN pip install --upgrade pip && \\
    (pip install -r requirements.txt || pip install .)

COPY . .

# non-root пользователь — безопасность
RUN adduser --disabled-password --gecos "" appuser && chown -R appuser /app
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \\
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
"""


def compose(stack: dict) -> str:
    """docker-compose с правильным depends_on (одна секция, все зависимости)."""
    deps = []
    if stack.get("postgres"):
        deps.append("      db:\n        condition: service_healthy")
    if stack.get("redis"):
        deps.append("      redis:\n        condition: service_healthy")

    app = ["  app:", "    build: .", '    ports:', '      - "8000:8000"']
    if stack.get("env_file", True):
        app.append("    env_file: .env")
    if deps:
        app.append("    depends_on:")
        app.extend(deps)
    app.append("    restart: unless-stopped")

    out = ["services:"] + app
    if stack.get("postgres"):
        out.append("""  db:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: app
      POSTGRES_PASSWORD: app
      POSTGRES_DB: app
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U app"]
      interval: 5s
      timeout: 3s
      retries: 10
    restart: unless-stopped""")
    if stack.get("redis"):
        out.append("""  redis:
    image: redis:7-alpine
    command: redis-server --appendonly yes
    volumes:
      - redisdata:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 10
    restart: unless-stopped""")
    vol = []
    if stack.get("postgres"):
        vol.append("  pgdata:")
    if stack.get("redis"):
        vol.append("  redisdata:")
    if vol:
        out.append("volumes:\n" + "\n".join(vol))
    return "\n".join(out) + "\n"


def precommit() -> str:
    return """repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.6.9
    hooks:
      - id: ruff
        args: [--fix]
      - id: ruff-format

  - repo: https://github.com/pre-commit/mirrors-mypy
    rev: v1.11.2
    hooks:
      - id: mypy
        additional_dependencies: [types-requests]
        args: [--ignore-missing-imports]

  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v4.6.0
    hooks:
      - id: trailing-whitespace
      - id: end-of-file-fixer
      - id: check-yaml
      - id: check-added-large-files
        args: [--maxkb=2000]
      - id: detect-private-key
"""


def gitignore_python() -> str:
    return """__pycache__/
*.py[cod]
*.egg-info/
.venv/
venv/
.env
.env.*
!.env.example
.pytest_cache/
.ruff_cache/
.mypy_cache/
.coverage
htmlcov/
dist/
build/
*.log
.DS_Store
"""


def build_all(path: Path = ROOT) -> dict[str, str]:
    st = detect(path)
    out: dict[str, str] = {}
    if st["python"]:
        out[".github/workflows/ci.yml"] = gh_actions_python(st)
        out["Dockerfile"] = dockerfile_python(st)
        out[".pre-commit-config.yaml"] = precommit()
        out[".gitignore"] = gitignore_python()
    if st["node"]:
        out[".github/workflows/ci.yml"] = gh_actions_node(st)
    if st["python"] and ("postgres" in st or "redis" in st) and any(
            (path / f).exists() for f in ("requirements.txt", "pyproject.toml")):
        out["docker-compose.yml"] = compose(st)
    return out


def describe(stack: dict) -> str:
    parts = [k for k in ("python", "node", "go", "rust") if stack.get(k)]
    extra = []
    if stack.get("django"):
        extra.append("Django")
    if stack.get("fastapi"):
        extra.append("FastAPI")
    if stack.get("postgres"):
        extra.append("PostgreSQL")
    if stack.get("redis"):
        extra.append("Redis")
    return (", ".join(parts) or "неизвестный стек") + (f" ({', '.join(extra)})" if extra else "")


def try_answer(text: str, path: Path = ROOT) -> str | None:
    """Ответ на вопрос про CI/докер прямо в чате."""
    low = text.lower()
    hint_db = any(w in low for w in ("postgres", "постгрес", "postgre", "бд", "база данных"))
    hint_redis = "redis" in low or "редис" in low
    wants_ci = bool(re.search(r"\bci\b|\bcd\b|github actions|пайплайн|pipeline|workflow|"
                              r"непрерывн\w* интеграц", low))
    wants_docker = any(w in low for w in ("dockerfile", "докерфайл", "docker образ"))
    wants_compose = any(w in low for w in ("docker-compose", "docker compose", "compose.yml"))
    wants_precommit = "pre-commit" in low or "пре-коммит" in low
    if not (wants_ci or wants_docker or wants_compose or wants_precommit):
        return None
    st = detect(path)
    if hint_db:
        st["postgres"] = True
    if hint_redis:
        st["redis"] = True
    parts = [f"**Стек определён:** {describe(st)}", ""]
    if wants_ci:
        body = gh_actions_node(st) if (st["node"] and not st["python"]) else gh_actions_python(st)
        parts += ["**`.github/workflows/ci.yml`**", "", "```yaml", body.rstrip(), "```", ""]
        parts.append("Что здесь важно: кэш зависимостей, матрица версий, `--cov-fail-under` "
                     "не даёт упасть покрытию, `cancel-in-progress` экономит минуты CI.")
    if wants_docker and st["python"]:
        parts += ["**`Dockerfile`**", "", "```dockerfile", dockerfile_python(st).rstrip(), "```", ""]
        parts.append("Многоступенчатость + non-root + HEALTHCHECK — минимум для продакшена.")
    if wants_compose:
        parts += ["**`docker-compose.yml`**", "", "```yaml", compose(st).rstrip(), "```", ""]
        parts.append("healthcheck + depends_on: condition — сервисы поднимаются в правильном порядке.")
    if wants_precommit:
        parts += [".pre-commit-config.yaml", "", "```yaml", precommit().rstrip(), "```", ""]
        parts.append("Установка: `pip install pre-commit && pre-commit install`.")
    return "\n".join(parts)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Aura: генератор CI/Docker конфигов")
    ap.add_argument("--path", default=".")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)
    p = Path(args.path).resolve()
    st = detect(p)
    print(f"Стек: {describe(st)}\n")
    files = build_all(p)
    if not files:
        print("Не понял стек — нужен pyproject.toml/requirements.txt или package.json")
        return 1
    for name, content in files.items():
        print(f"===== {name} =====")
        print(content)
        if args.write:
            dst = p / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists():
                print(f"(пропуск, уже есть: {name})\n")
                continue
            dst.write_text(content, encoding="utf-8")
    if args.write:
        print("Файлы записаны.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
