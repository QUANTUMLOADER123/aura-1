"""Собирает каталог инструментов разработки с GitHub API.

Берёт ~230 репозиториев (тестирование, линтеры, CI/CD, бэкенд, фронтенд, БД,
DevOps, AI/ML, observability, безопасность, CLI), тянет реальные звёзды,
язык, описание, темы, дату последнего коммита и превращает в:
  1) `knowledge/devtools/<slug>.md` — статьи для базы знаний Aura (по категориям);
  2) `data/tools_catalog.json` — машинный каталог для `aura/toolbox.py`.

Запуск:
    python scripts/fetch_github_tools.py            # использует gh auth token
    python scripts/fetch_github_tools.py --limit 5  # быстрая проверка
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_KB = ROOT / "knowledge" / "devtools"
OUT_JSON = ROOT / "data" / "tools_catalog.json"

# Категория → список репозиториев (owner/name)
CATALOG: dict[str, list[str]] = {
    "testing": [
        "pytest-dev/pytest", "hypothesisWorks/hypothesis", "python-trio/pytest-trio",
        "pytest-dev/pytest-cov", "pytest-dev/pytest-mock", "pytest-dev/pytest-xdist",
        "pytest-dev/pytest-asyncio", "taverntesting/tavern", "kevin1024/vcrpy",
        "microsoft/playwright-python", "playwright/playwright", "microsoft/playwright",
        "cypress-io/cypress", "mochajs/mocha", "jestjs/jest", "vitest-dev/vitest",
        "karma-runner/karma", "seleniumbase/SeleniumBase", "seleniumbase/seleniumbase",
        "pytest-dev/pytest-benchmark", "ionelmc/pytest-benchmark", "unittest-org/unittest",
        "nose-devs/nose", "pytest-dev/pluggy", "pytest-dev/iniconfig",
        "tox-dev/tox", "tox-dev/nox", "bewuethr/tox-docker",
        "getsentry/responses", "spulec/responses", "getsentry/pytest-responses",
        "nedbat/coveragepy", "jacobian/coverage.py", "aaugustin/websockets-tests",
        "jsdom/jsdom", "testing-library/react-testing-library",
        "testing-library/dom-testing-library", "testing-library/jest-dom",
        "testing-library/vue-testing-library", "kentcdodds/react-testing-library",
        "mswjs/msw", "node-fetch/node-fetch", "sinonjs/sinon", "sinonjs/fake-timers",
        "avajs/ava", "facebook/jest", "gajus/puppeteer-extra",
        "taskipy/taskipy", "relekang/python-jsonfixtures",
        "pytest-dev/pytest-randomly", "pytest-dev/pytest-timeout",
        "pytest-dev/pytest-repeat", "pytest-dev/pytest-freezer",
        "pytest-dev/pytest-django", "pytest-dev/pytest-bdd",
        "spulec/freezegun", "check-spelling/check-spelling",
        "codecov/codecov-action", "stryker-mutator/stryker-js",
        "boxed/mutmut", "mutation-testing/mutation-testing",
    ],
    "linting": [
        "astral-sh/ruff", "charliermarsh/ruff", "psf/black", "PyCQA/flake8",
        "PyCQA/isort", "pycqa/isort", "PyCQA/pylint", "microsoft/pyright",
        "python/mypy", "pre-commit/pre-commit", "pre-commit/pre-commit-hooks",
        "eslint/eslint", "prettier/prettier", "stylelint/stylelint",
        "typescript-eslint/typescript-eslint", "biomejs/biome", "rome/tools",
        "okonet/lint-staged", "typicode/husky", "conventional-changelog/commitlint",
        "commitizen-tools/commitizen", "editorconfig/editorconfig",
        "dprint/dprint", "bufbuild/buf", "sqlfluff/sqlfluff",
        "returntocorp/semgrep", "returntocorp/semgrep-rules",
        "sonarsource/sonarqube", "SonarSource/SonarJS",
        "pmd/pmd", "checkstyle/checkstyle", "vsavkin/nx",
    ],
    "cicd": [
        "actions/checkout", "actions/setup-python", "actions/setup-node",
        "actions/cache", "actions/upload-artifact", "actions/github-script",
        "docker/build-push-action", "docker/setup-buildx-action",
        "docker/login-action", "docker/metadata-action",
        "github/super-linter", "nektos/act", "googleapis/release-please",
        "semantic-release/semantic-release", "goreleaser/goreleaser",
        "git-town/git-town", "cli/cli", "nodejs/node", "renovatebot/renovate",
        "dependabot/dependabot-core", "pyupio/pyup",
        "tj-actions/changed-files", "dorny/paths-filter",
        "google/github-actions-validator", "cirruslabs/cirrus-ci-docs",
        "woodpecker-ci/woodpecker", "harness/gitness", "gitea/gitea",
        "argoproj/argo-cd", "argoproj/argo-workflows",
        "jenkinsci/jenkins", "jenkinsci/docker", "hashicorp/terraform",
        "hashicorp/terraform-provider-aws", "pulumi/pulumi",
        "ansible/ansible", "ansible/ansible-lint", "chef/chef", "puppetlabs/puppet",
        "kubernetes-sigs/kustomize", "helm/helm", "wagoodman/dive",
        "aquasecurity/trivy", "anchore/syft", "anchore/grype",
        "sigstore/cosign", "github/codeql-action",
    ],
    "backend": [
        "fastapi/fastapi", "tiangolo/fastapi", "encode/starlette", "encode/httpx",
        "encode/uvicorn", "django/django", "django/django-rest-framework",
        "encode/django-rest-framework", "flask/flask", "pallets/flask",
        "pallets/click", "tiangolo/typer", "sqlalchemy/sqlalchemy",
        "pydantic/pydantic", "encode/databases", "aio-libs/aiohttp",
        "aio-libs/aiopg", "aio-libs/asyncpg", "MagicStack/asyncpg",
        "celery/celery", "taskiq-python/taskiq", "rq/rq",
        "redis/redis-py", "mongodb/mongo-python-driver",
        "psycopg/psycopg", "psycopg/psycopg2", "sqlalchemy/alembic",
        "encode/orm", "tortoise/tortoise-orm", "collerek/ormar",
        "graphql-python/graphene", "strawberry-graphql/strawberry",
        "nestjs/nest", "expressjs/express", "fastify/fastify",
        "koajs/koa", "hapijs/hapi", "honojs/hono",
        "prisma/prisma", "drizzle-team/drizzle-orm", "typeorm/typeorm",
        "socketio/socket.io", "websockets/websockets", "python-websockets/websockets",
        "grpc/grpc", "grpc/grpc-python", "protocolbuffers/protobuf",
        "open-telemetry/opentelemetry-python", "open-telemetry/opentelemetry-js",
        "encode/broadcaster", "jordaneremieff/mangum", "zhanymkanov/fastapi-best-practices",
    ],
    "frontend": [
        "facebook/react", "vercel/next.js", "vercel/vercel", "vuejs/core",
        "vuejs/vue", "sveltejs/svelte", "sveltejs/kit", "solidjs/solid",
        "angular/angular", "nuxt/nuxt", "remix-run/remix",
        "tailwindlabs/tailwindcss", "twbs/bootstrap", "mui/material-ui",
        "chakra-ui/chakra-ui", "ant-design/ant-design", "shadcn-ui/ui",
        "radix-ui/primitives", "vitejs/vite", "webpack/webpack",
        "rollup/rollup", "evanw/esbuild", "swc-project/swc",
        "microsoft/typescript", "immerjs/immer", "pmndrs/zustand",
        "reduxjs/redux-toolkit", "mobxjs/mobx", "tanstack/query",
        "tanstack/table", "tanstack/router", "remix-run/react-router",
        "react-hook-form/react-hook-form", "jaredpalmer/formik",
        "axios/axios", "pmndrs/react-spring", "framer/motion",
        "storybookjs/storybook", "chromaui/chromatic-cli",
        "nuxtjs/i18n", "i18next/i18next", "formatjs/formatjs",
        "honojs/hono", "unocss/unocss", "alexanderzobnin/grafana",
        "lucide-icons/lucide", "tabler/tabler-icons", "feathericons/feather",
    ],
    "databases": [
        "postgres/postgres", "mysql/mysql-server", "mongodb/mongo",
        "redis/redis", "sqlite/sqlite", "duckdb/duckdb",
        "clickhouse/clickhouse", "apache/arrow", "apache/spark",
        "apache/kafka", "apache/flink", "apache/druid", "apache/cassandra",
        "elastic/elasticsearch", "opensearch-project/OpenSearch",
        "meilisearch/meilisearch", "typesense/typesense",
        "qdrant/qdrant", "milvus-io/milvus", "weaviate/weaviate",
        "chroma-core/chroma", "pgvector/pgvector", "supabase/supabase",
        "planetscale/vtprotobuf", "neondatabase/neon",
        "influxdata/influxdb", "timescale/timescaledb", "prometheus/prometheus",
        "grafana/grafana", "netdata/netdata", "minio/minio",
    ],
    "devops": [
        "moby/moby", "docker/compose", "kubernetes/kubernetes", "kubernetes/kubectl",
        "kubernetes-sigs/kind", "kubernetes-sigs/minikube", "k3s-io/k3s",
        "k3s-io/k3d", "derailed/k9s", "helm/helm", "istio/istio",
        "linkerd/linkerd2", "envoyproxy/envoy", "traefik/traefik",
        "nginx/nginx", "caddyserver/caddy", "hashicorp/consul", "hashicorp/vault",
        "hashicorp/packer", "hashicorp/terraform", "pulumi/pulumi",
        "serverless/serverless", "aws/aws-cli", "aws/aws-sam-cli",
        "google-cloud-sdk/google-cloud-sdk", "Azure/azure-cli",
        "cli/cli", "junegunn/fzf", "sharkdp/bat", "sharkdp/fd",
        "BurntSushi/ripgrep", "jqlang/jq", "mikefarah/yq",
        "tstack/lnav", "dandavison/delta", "dandavison/delta",
        "tmux/tmux", "neovim/neovim", "microsoft/vscode",
        "lukas-reineke/indent-blankline.nvim", "nvim-telescope/telescope.nvim",
        "AstroNvim/AstroNvim", "LunarVim/LunarVim", "LazyVim/LazyVim",
        "folke/lazy.nvim", "junegunn/vim-plug",
    ],
    "ai": [
        "pytorch/pytorch", "tensorflow/tensorflow", "google/jax", "keras-team/keras",
        "huggingface/transformers", "huggingface/tokenizers", "huggingface/datasets",
        "huggingface/peft", "huggingface/trl", "huggingface/accelerate",
        "huggingface/diffusers", "vllm-project/vllm", "ggml-org/llama.cpp",
        "ollama/ollama", "ollama/ollama-python", "langchain-ai/langchain",
        "langchain-ai/langgraph", "run-llama/llama_index", "microsoft/autogen",
        "crewAIInc/crewAI", "openai/openai-python", "anthropics/anthropic-sdk-python",
        "google/generative-ai-python", "qdrant/qdrant-client",
        "chroma-core/chroma", "pgvector/pgvector", "facebookresearch/faiss",
        "spotify/annoy", "nmslib/hnswlib", "unum-cloud/usearch",
        "lancedb/lancedb", "instructor-ai/instructor", "jxnl/instructor",
        "guidance-ai/guidance", "outlines-dev/outlines",
        "microsoft/DeepSpeed", "microsoft/DeepSpeedExamples",
        "NVIDIA/Megatron-LM", "NVIDIA/apex", "unslothai/unsloth",
        "axolotl-ai-cloud/axolotl", "OpenAccess-AI-Collective/axolotl",
        "hiyouga/LLaMA-Factory", "artidoro/qlora", "microsoft/LoRA",
        "dmlc/dgl", "ray-project/ray", "mlflow/mlflow", "wandb/wandb",
        "optuna/optuna", "iterative/dvc", "great-expectations/great_expectations",
        "evidentlyai/evidently", "dvc-org/dvc",
    ],
    "observability": [
        "open-telemetry/opentelemetry-python", "open-telemetry/opentelemetry-collector",
        "open-telemetry/opentelemetry-js", "grafana/grafana", "prometheus/prometheus",
        "prometheus/client_python", "prometheus/node_exporter",
        "jaegertracing/jaeger", "grafana/loki", "grafana/tempo",
        "getsentry/sentry", "getsentry/sentry-python", "getsentry/sentry-javascript",
        "loguru/loguru", "Delgan/loguru", "sentry/raven-python",
        "elastic/elasticsearch-py", "aws/aws-xray-sdk-python",
        "datadog/dd-trace-py", "datadog/dd-trace-js",
        "getsentry/sentry-cli", "bugsnag/bugsnag-python",
        "instrumentalid/ostop", "mitmproxy/mitmproxy", "wireshark/wireshark",
        "scapy/scapy", "ncclient/ncclient", "paramiko/paramiko",
    ],
    "security": [
        "OWASP/CheatSheetSeries", "owasp-mastg/mobile-application-security-testing-guide",
        "OWASP/wstg", "OWASP/ASVS", "OWASP/www-project-top-ten",
        "returntocorp/semgrep", "aquasecurity/trivy", "zaproxy/zaproxy",
        "nmap/nmap", "sqlmapproject/sqlmap", "dwisiswant0/ssrfmap",
        "cure53/DOMPurify", "walletconnect/walletconnect-monorepo",
        "pyca/cryptography", "pyca/bcrypt", "dani-garcia/vaultwarden",
        "gitleaks/gitleaks", "zricethezav/gitleaks", "Yelp/detect-secrets",
        "trufflesecurity/trufflehog", "bridgecrewio/checkov", "terraform-linters/tflint",
        "mafintosh/privacy", "hashicorp/vault", "authlib/authlib",
        "jpadilla/pyjwt", "jpadilla/django-rest-framework-jwt",
        "encode/httpx", "kelp404/casbin-python", "casbin/casbin",
    ],
    "cli": [
        "tiangolo/typer", "pallets/click", "google/python-fire",
        "Textualize/textual", "Textualize/rich", "Textualize/typer",
        "charmbracelet/bubbletea", "charmbracelet/lipgloss", "charmbracelet/glamour",
        "charmbracelet/huh", "charmbracelet/gum", "charmbracelet/glow",
        "spf13/cobra", "urfave/cli", "oclif/oclif", "yargs/yargs",
        "commander-js/commander.js", "tj/commander.js", "inquirer/prompts",
        "SBoudrias/Inquirer.js", "enquirer/enquirer", "segmentio/terminal-link",
        "sindresorhus/ora", "sindresorhus/chalk", "chalk/chalk",
        "sindresorhus/execa", "sindresorhus/got", "sindresorhus/update-notifier",
        "jonathanslenders/python-prompt-toolkit", "prompt-toolkit/python-prompt-toolkit",
        "psf/requests", "httpie/httpie", "httpie/cli", "ohmyzsh/ohmyzsh",
        "starship/starship", "junegunn/fzf", "zsh-users/zsh-autosuggestions",
        "zsh-users/zsh-syntax-highlighting", "romkatv/powerlevel10k",
        "tqdm/tqdm", "verigak/progress", "nbconvert/nbconvert",
    ],
}

HEADERS_UA = "Aura-Tool-Catalog/1.0"


def token() -> str:
    t = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if t:
        return t
    try:
        return subprocess.run(["gh", "auth", "token"], capture_output=True,
                              text=True, timeout=10).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def fetch(repo: str, tok: str, retries: int = 2) -> dict | None:
    url = f"https://api.github.com/repos/{repo}"
    hdr = {"Accept": "application/vnd.github+json", "User-Agent": HEADERS_UA}
    if tok:
        hdr["Authorization"] = f"Bearer {tok}"
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=hdr)
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code in (403, 429) and attempt < retries:
                reset = e.headers.get("X-RateLimit-Reset")
                wait = 5 if not reset else max(1, min(60, int(reset) - int(time.time()) + 1))
                print(f"  rate limit, жду {wait}s…", flush=True)
                time.sleep(wait)
                continue
            print(f"  ! {repo}: HTTP {e.code}")
            return None
        except Exception as e:  # noqa: BLE001
            if attempt < retries:
                time.sleep(2)
                continue
            print(f"  ! {repo}: {e}")
            return None
    return None


def build_article(cat: str, repos: list[dict]) -> str:
    titles = {
        "testing": "Инструменты тестирования",
        "linting": "Линтеры и форматеры",
        "cicd": "CI/CD и автоматизация",
        "backend": "Бэкенд-инструменты",
        "frontend": "Фронтенд-инструменты",
        "databases": "Базы данных и хранилища",
        "devops": "DevOps и инфраструктура",
        "ai": "AI/ML-инструменты",
        "observability": "Наблюдаемость и логи",
        "security": "Безопасность",
        "cli": "CLI и терминальные инструменты",
    }
    lines = [f"# {titles.get(cat, cat)}: каталог GitHub", ""]
    lines.append(f"Реальные данные GitHub API на момент сборки: {len(repos)} репозиториев. "
                 "Звёзды отсортированы по популярности.")
    lines.append("")
    lines.append("| Репозиторий | ★ | Язык | О чём |")
    lines.append("|---|---:|---|---|")
    for r in repos:
        desc = (r.get("description") or "—").replace("|", "\\|")
        if len(desc) > 110:
            desc = desc[:107] + "…"
        lang = r.get("language") or "—"
        lines.append(f"| `{r['full_name']}` | {r['stars']:,} | {lang} | {desc} |".replace(",", " "))
    lines.append("")
    lines.append("## Когда что брать")
    lines.append("")
    advice = {
        "testing": {
            "pytest-dev/pytest": "стандарт де-факто для Python; фикстуры, параметризация, плагины.",
            "hypothesisWorks/hypothesis": "property-based тесты — находит краевые случаи, о которых не подумал.",
            "nedbat/coveragepy": "покрытие кода; цель 80%+ на критичных модулях, 100% — на бизнес-логике.",
            "microsoft/playwright": "E2E в браузере: автоожидания, несколько браузеров, трассировки.",
            "cypress-io/cypress": "E2E с интерактивным режимом; удобно для фронтенда.",
            "vitest-dev/vitest": "юнит-тесты Vite-проектов, совместим с API Jest, быстрый.",
            "testing-library/react-testing-library": "тестируй поведение, как пользователь, а не реализацию.",
            "mswjs/msw": "мок сети на уровне Service Worker — без правок кода приложения.",
            "tox-dev/tox": "матрица версий Python × зависимостей в изолированных окружениях.",
            "boxed/mutmut": "мутационное тестирование: проверяет, что тесты реально ловят баги.",
        },
        "linting": {
            "astral-sh/ruff": "один быстрый линтер вместо flake8+isort+pyupgrade; автофикс.",
            "python/mypy": "статическая типизация Python; strict-режим для нового кода.",
            "psf/black": "мнение-имеющий форматтер: минимум споров в ревью.",
            "microsoft/pyright": "типы Python от Microsoft, хорош для больших кодовых баз.",
            "pre-commit/pre-commit": "линтеры/форматтеры до коммита — дешёвая автоматика.",
            "eslint/eslint": "стандарт линтинга JS/TS с плагинами под фреймворки.",
            "prettier/prettier": "единый формат для JS/TS/CSS/MD.",
            "biomejs/biome": "Rust-линтер+форматтер для JS/TS вместо ESLint+Prettier.",
            "returntocorp/semgrep": "семантический поиск багов и секретов в коде.",
        },
        "cicd": {
            "actions/checkout": "первый шаг любого workflow — клонирование.",
            "actions/cache": "кэш зависимостей/сборок — ускоряет CI в разы.",
            "docker/build-push-action": "сборка и пуш Docker-образов в CI.",
            "nektos/act": "запуск GitHub Actions локально — не гоняй коммитами.",
            "renovatebot/renovate": "автообновление зависимостей с PR и зелёным CI.",
            "goreleaser/goreleaser": "релизы Go-бинарников одной командой.",
            "semantic-release/semantic-release": "версии и changelog из conventional commits.",
        },
        "backend": {
            "fastapi/fastapi": "async API с автодокументацией OpenAPI из типов.",
            "encode/starlette": "минимальная ASGI-основа, на которой стоит FastAPI.",
            "django/django": "batteries-included: ORM, админка, миграции, auth.",
            "sqlalchemy/sqlalchemy": "ORM и Core SQL; async-поддержка во 2.x.",
            "pydantic/pydantic": "валидация данных через типы — граница API.",
            "encode/httpx": "async/sync HTTP-клиент с таймаутами и ретраями.",
            "celery/celery": "очереди задач; для новых проектов смотри taskiq/dramatiq.",
            "prisma/prisma": "типизированный ORM для Node/TS с миграциями.",
            "nestjs/nest": "архитектура для Node: модули, DI, тестируемость.",
            "open-telemetry/opentelemetry-python": "трейсы/метрики/логи в одном стандарте.",
        },
        "frontend": {
            "facebook/react": "декларативный UI; экосистема и рынок труда.",
            "vercel/next.js": "SSR/SSG/ISR для React, роутинг и API из коробки.",
            "vuejs/core": "прогрессивный фреймворк, мягкая кривая входа.",
            "sveltejs/svelte": "компиляция вместо рантайма — мало JS на клиенте.",
            "tailwindlabs/tailwindcss": "utility-first CSS; скорость и единообразие.",
            "shadcn-ui/ui": "копируемые компоненты на Radix+Tailwind, полный контроль.",
            "vitejs/vite": "дев-сервер с мгновенным HMR и быстрой сборкой.",
            "tanstack/query": "кэш серверного состояния: ретраи, инвалидация, фоновые обновления.",
            "storybookjs/storybook": "изолированная разработка и визуальная проверка компонентов.",
        },
        "databases": {
            "postgres/postgres": "дефолтная реляционная БД: JSONB, полнотекст, расширения.",
            "pgvector/pgvector": "векторный поиск внутри Postgres — RAG без отдельной БД.",
            "redis/redis": "кэш, сессии, очереди, rate limiting.",
            "duckdb/duckdb": "аналитика in-process по Parquet/CSV — без кластера.",
            "clickhouse/clickhouse": "аналитика на больших объёмах, колоночное хранение.",
            "meilisearch/meilisearch": "поиск с опечатками и релевантностью из коробки.",
            "qdrant/qdrant": "векторная БД для RAG/семантического поиска.",
        },
        "devops": {
            "kubernetes/kubernetes": "оркестрация контейнеров; для одного VPS — часто оверинжиниринг.",
            "docker/compose": "локальная и продовая раскладка сервисов на одном хосте.",
            "derailed/k9s": "TUI для Kubernetes — быстрее kubectl.",
            "traefik/traefik": "реверс-прокси с автовыдачей TLS-сертификатов.",
            "caddyserver/caddy": "HTTP-сервер: HTTPS по умолчанию, простой конфиг.",
            "hashicorp/vault": "секреты и динамические креды.",
        },
        "ai": {
            "huggingface/transformers": "модели и токенизаторы для NLP/vision.",
            "huggingface/peft": "LoRA/QLoRA — дообучение на одной GPU.",
            "vllm-project/vllm": "быстрый инференс LLM, PagedAttention.",
            "ggml-org/llama.cpp": "GGUF-инференс на CPU и потребительских GPU.",
            "ollama/ollama": "локальный запуск LLM одной командой.",
            "langchain-ai/langchain": "оркестрация LLM-приложений; следи за сложностью.",
            "facebookresearch/faiss": "поиск ближайших соседей для RAG.",
            "guidance-ai/guidance": "структурированная генерация (JSON, шаблоны).",
            "mlflow/mlflow": "эксперименты, модели, реестр версий.",
        },
        "observability": {
            "prometheus/prometheus": "метрики и алерты; pull-модель.",
            "grafana/grafana": "дашборды по метрикам/логам/трейсам.",
            "jaegertracing/jaeger": "распределённые трейсы.",
            "getsentry/sentry": "ошибки с контекстом стека и релизов.",
            "Delgan/loguru": "удобные структурные логи в Python.",
        },
        "security": {
            "OWASP/CheatSheetSeries": "шпаргалки по защите: XSS, SQLi, аутентификация.",
            "gitleaks/gitleaks": "поиск секретов в git-истории.",
            "trufflesecurity/trufflehog": "секреты и валидация найденных ключей.",
            "zaproxy/zaproxy": "тестирование веб-приложений на уязвимости.",
            "pyca/cryptography": "криптография на Python, без самодельных шифров.",
            "cure53/DOMPurify": "санитайзинг HTML против XSS.",
        },
        "cli": {
            "tiangolo/typer": "CLI из type hints, на базе Click.",
            "pallets/click": "композируемые команды и аргументы.",
            "Textualize/rich": "таблицы, прогресс, цвет в терминале.",
            "Textualize/textual": "TUI-приложения как веб-приложения.",
            "charmbracelet/bubbletea": "TUI на Go по архитектуре Elm.",
            "BurntSushi/ripgrep": "поиск по коду в разы быстрее grep.",
            "jqlang/jq": "обработка JSON в терминале.",
            "tqdm/tqdm": "прогресс-бары в Python-циклах.",
        },
    }.get(cat, {})
    for full, why in advice.items():
        if any(r["full_name"].lower() == full.lower() for r in repos):
            lines.append(f"- **`{full}`** — {why}")
    return "\n".join(lines) + "\n"


def slug(repo: str) -> str:
    return repo.replace("/", "__").lower()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="ограничить число репозиториев (для теста)")
    ap.add_argument("--sleep", type=float, default=0.15, help="пауза между запросами")
    args = ap.parse_args()

    tok = token()
    OUT_KB.mkdir(parents=True, exist_ok=True)
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)

    catalog: dict[str, list[dict]] = {}
    total = 0
    seen: set[str] = set()
    budget = args.limit or 10**9

    for cat, repos in CATALOG.items():
        got: list[dict] = []
        print(f"\n[{cat}] {len(repos)} репозиториев", flush=True)
        for repo in repos:
            if len(seen) >= budget:
                break
            key = repo.lower()
            if key in seen:
                continue
            seen.add(key)
            d = fetch(repo, tok)
            if not d or d.get("message"):
                continue
            got.append({
                "full_name": d["full_name"],
                "stars": d["stargazers_count"],
                "language": d.get("language"),
                "description": d.get("description"),
                "topics": d.get("topics", []),
                "url": d["html_url"],
                "updated_at": d.get("pushed_at") or d.get("updated_at"),
                "license": (d.get("license") or {}).get("spdx_id"),
                "archived": d.get("archived", False),
                "forks": d.get("forks_count", 0),
                "open_issues": d.get("open_issues_count", 0),
            })
            total += 1
            if total % 20 == 0:
                print(f"  …{total} получено", flush=True)
            time.sleep(args.sleep)
        got.sort(key=lambda x: x["stars"], reverse=True)
        catalog[cat] = got
        md = build_article(cat, got)
        (OUT_KB / f"{cat}.md").write_text(md, encoding="utf-8")
        print(f"  → knowledge/devtools/{cat}.md ({len(got)} шт.)", flush=True)

    OUT_JSON.write_text(json.dumps(catalog, ensure_ascii=False, indent=1), encoding="utf-8")
    n = sum(len(v) for v in catalog.values())
    print(f"\nГотово: {n} инструментов в {len(catalog)} категориях")
    print(f"  {OUT_JSON.relative_to(ROOT)}")
    print(f"  {OUT_KB.relative_to(ROOT)}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
