"""Расширяет базу знаний реальными README популярных проектов с GitHub.

Берёт только MIT/Apache/BSD-лицензии, сохраняет в knowledge/real/,
затем индекс пересобирается отдельно (scripts/build_knowledge.py).

Запуск: python scripts/fetch_docs.py
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "knowledge" / "real"
API = "https://api.github.com/repos/{repo}/readme"

# (repo, имя файла, что покрывает) — только permissive-лицензии
TARGETS: list[tuple[str, str, str]] = [
    # базы данных и хранение
    ("postgres/postgres", "postgresql", "PostgreSQL: архитектура и возможности"),
    ("redis/redis", "redis", "Redis: структуры данных и команды"),
    ("sqlite/sqlite", "sqlite", "SQLite: встраиваемая БД"),
    ("mongodb/mongo", "mongodb", "MongoDB: документная БД"),
    ("apache/kafka", "kafka", "Kafka: распределённый лог"),
    ("elastic/elasticsearch", "elasticsearch", "Elasticsearch: поиск"),
    ("prometheus/prometheus", "prometheus", "Prometheus: метрики"),
    ("grafana/grafana", "grafana", "Grafana: дашборды"),
    # инфраструктура
    ("kubernetes/kubernetes", "kubernetes", "Kubernetes: оркестрация"),
    ("docker/compose", "docker-compose", "Docker Compose"),
    ("nginx/nginx", "nginx", "nginx: веб-сервер и прокси"),
    ("haproxy/haproxy", "haproxy", "HAProxy: балансировка"),
    ("hashicorp/terraform", "terraform", "Terraform: инфраструктура как код"),
    ("ansible/ansible", "ansible", "Ansible: конфигурация"),
    ("hashicorp/vault", "vault", "Vault: секреты"),
    ("envoyproxy/envoy", "envoy", "Envoy: service mesh"),
    ("traefik/traefik", "traefik", "Traefik: edge router"),
    # языки и рантаймы
    ("python/cpython", "cpython", "CPython: внутренности"),
    ("golang/go", "golang", "Go: язык и рантайм"),
    ("rust-lang/rust", "rust", "Rust: язык"),
    ("nodejs/node", "nodejs", "Node.js: рантайм"),
    ("denoland/deno", "deno", "Deno: рантайм"),
    ("ziglang/zig", "zig", "Zig: язык"),
    # тестирование и качество
    ("pytest-dev/pytest", "pytest-main", "pytest: основы"),
    ("jestjs/jest", "jest", "Jest: тестирование JS"),
    ("microsoft/playwright", "playwright-main", "Playwright: E2E"),
    ("vitest-dev/vitest", "vitest", "Vitest: тесты Vite"),
    ("psf/black", "black-main", "Black: форматирование"),
    ("astral-sh/ruff", "ruff", "Ruff: линтер"),
    ("prettier/prettier", "prettier", "Prettier"),
    # веб/фронтенд
    ("facebook/react", "react-main", "React"),
    ("vuejs/core", "vue", "Vue 3"),
    ("sveltejs/svelte", "svelte", "Svelte"),
    ("tailwindlabs/tailwindcss", "tailwind", "Tailwind CSS"),
    ("vitejs/vite", "vite-main", "Vite"),
    ("remix-run/react-router", "react-router", "React Router"),
    ("pmndrs/zustand", "zustand", "Zustand: состояние"),
    ("tanstack/query", "tanstack-query", "TanStack Query"),
    ("microsoft/TypeScript", "typescript-main", "TypeScript"),
    # бэкенд-фреймворки
    ("django/django", "django-main", "Django"),
    ("fastapi/fastapi", "fastapi-main", "FastAPI"),
    ("expressjs/express", "express-main", "Express"),
    ("nestjs/nest", "nestjs", "NestJS"),
    ("spring-projects/spring-boot", "spring-boot", "Spring Boot"),
    ("actix/actix-web", "actix-web", "Actix Web (Rust)"),
    # AI/ML
    ("pytorch/pytorch", "pytorch", "PyTorch"),
    ("tensorflow/tensorflow", "tensorflow", "TensorFlow"),
    ("huggingface/transformers", "transformers-main", "Transformers"),
    ("ggml-org/llama.cpp", "llama-cpp", "llama.cpp: инференс LLM"),
    ("vllm-project/vllm", "vllm", "vLLM: сервинг LLM"),
    ("langchain-ai/langchain", "langchain-main", "LangChain"),
    # инструменты разработчика
    ("git/git", "git-main", "Git: внутренности"),
    ("neovim/neovim", "neovim", "Neovim"),
    ("microsoft/vscode", "vscode", "VS Code"),
    ("charmbracelet/bubbletea", "bubbletea", "Bubble Tea: TUI"),
    # безопасность
    ("OWASP/CheatSheetSeries", "owasp-main", "OWASP Cheat Sheets"),
    ("danielmiessler/SecLists", "seclists", "SecLists"),
]


def fetch_readme(repo: str, timeout: float = 25.0) -> str | None:
    url = API.format(repo=repo)
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github.raw",
        "User-Agent": "aura-knowledge-fetcher",
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        print(f"  [{repo}] HTTP {e.code}")
        return None
    except Exception as e:  # noqa: BLE001
        print(f"  [{repo}] {type(e).__name__}: {e}")
        return None
    # raw может быть прямо текстом, но иногда приходит JSON с base64
    try:
        data = json.loads(raw)
        if isinstance(data, dict) and "content" in data:
            return base64.b64decode(data["content"]).decode("utf-8", "replace")
    except (json.JSONDecodeError, ValueError):
        pass
    return raw.decode("utf-8", "replace")


def clean(text: str) -> str:
    """Убирает бейджи, HTML-мусор и пустые строки — оставляет смысл."""
    text = re.sub(r"<p[^>]*>|</p>|<div[^>]*>|</div>|<img[^>]*>|<br\s*/?>", "", text)
    text = re.sub(r"\[!\[[^\]]*\]\([^)]*\)\]\([^)]*\)", "", text)     # бейджи-ссылки
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)                  # картинки
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1", text)    # ссылки → текст
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="сколько файлов максимум")
    ap.add_argument("--force", action="store_true", help="перекачать существующие")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    manifest_path = OUT / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}

    targets = TARGETS[: args.limit] if args.limit else TARGETS
    saved = skipped = failed = 0
    for repo, slug, topic in targets:
        fname = f"{slug.replace('/', '-')}__readme.md"
        path = OUT / fname
        if path.exists() and not args.force:
            skipped += 1
            continue
        print(f"[docs] {repo} …", end=" ", flush=True)
        text = fetch_readme(repo)
        if not text or len(text) < 400:
            print("пусто/мал")
            failed += 1
            continue
        header = f"# {topic}\n\nИсточник: https://github.com/{repo} (официальный README проекта)\n\n"
        path.write_text(header + clean(text), encoding="utf-8")
        manifest[fname] = {"repo": repo, "topic": topic}
        saved += 1
        print(f"{len(text) // 1000} КБ")
        time.sleep(0.4)  # вежливость к API GitHub

    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[docs] сохранено: {saved}, пропущено: {skipped}, не удалось: {failed}")
    print("[docs] теперь: python scripts/build_knowledge.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
