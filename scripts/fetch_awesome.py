"""Скачивает реальные знания с GitHub: awesome-списки и официальную документацию.

Не генерирует текст — берёт готовый контент с лицензиями MIT/CC0/Apache/BSD
и кладёт в knowledge/real/, откуда он попадает в RAG.

Источники:
  * awesome-* списки (лучшие практики, подборки инструментов);
  * официальные README крупных проектов (правила использования, паттерны);
  * документация по языкам и стандартам.

Запуск:
    python scripts/fetch_awesome.py            # скачать всё новое
    python scripts/fetch_awesome.py --limit 5  # проверить
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "knowledge" / "real"

# (repo, path или None=README, тема, лицензия)
SOURCES: list[tuple[str, str | None, str, str]] = [
    # ── архитектура, паттерны, качество
    ("donnemartin/system-design-primer", "README.md", "Проектирование систем", "CC-BY-4.0"),
    ("karanpratapsingh/system-design", "README.md", "System design: гайд", "MIT"),
    ("Sairyss/domain-driven-hexagon", "README.md", "DDD и гексагональная архитектура", "MIT"),
    ("heynickc/awesome-ddd", "README.md", "Awesome DDD", "MIT"),
    ("DovAmir/awesome-design-patterns", "README.md", "Паттерны проектирования", "MIT"),
    ("faif/python-patterns", "README.md", "Паттерны на Python", "MIT"),
    ("kamranahmedse/design-patterns-for-humans", "README.md", "Паттерны простыми словами", "MIT"),
    # ── русскоязычные материалы (сообщество, открытые лицензии)
    ("Linux4Yourself/book", "README.md", "Сборка Linux с нуля: руководство", "CC-BY-4.0"),
    ("NET-VLADOR/Arch-Linux-Install-Guide-RU", "README.md", "Установка Arch Linux: гайд", "MIT"),
    ("Kotilevets/postgresql-skill-tree", "README.md", "PostgreSQL: дерево навыков и SQL", "MIT"),
    ("Dyakonov/IML", "README.md", "Введение в машинное обучение (МГУ)", "MIT"),
    ("yandex-cloud/docs", "README.md", "Yandex Cloud: документация на русском", "CC-BY-4.0"),
    # ── Python
    ("vinta/awesome-python", "README.md", "Awesome Python", "CC0-1.0"),
    ("TheAlgorithms/Python", "README.md", "Алгоритмы на Python", "MIT"),
    ("faif/awesome-python", "README.md", "Подборка Python", "CC0"),
    ("practical-tutorials/project-based-learning", "README.md", "Обучение через проекты", "MIT"),
    # ── тесты
    ("pytest-dev/pytest", "doc/en/getting-started.rst", "pytest: быстрый старт", "MIT"),
    ("pytest-dev/pytest", "doc/en/how-to/assert.rst", "pytest: assert", "MIT"),
    ("pytest-dev/pytest", "doc/en/how-to/fixtures.rst", "pytest: фикстуры", "MIT"),
    ("pytest-dev/pytest", "doc/en/how-to/parametrize.rst", "pytest: параметризация", "MIT"),
    ("pytest-dev/pytest", "doc/en/how-to/monkeypatch.rst", "pytest: monkeypatch", "MIT"),
    ("pytest-dev/pytest", "doc/en/how-to/skipping.rst", "pytest: skip/xfail", "MIT"),
    # ── Flask / FastAPI / Django
    ("pallets/flask", "docs/quickstart.rst", "Flask: быстрый старт", "BSD-3-Clause"),
    ("pallets/flask", "docs/patterns/index.rst", "Flask: паттерны", "BSD-3-Clause"),
    ("pallets/flask", "docs/blueprints.rst", "Flask: blueprints", "BSD-3-Clause"),
    ("tiangolo/fastapi", "docs/en/docs/tutorial/first-steps.md", "FastAPI: первые шаги", "MIT"),
    ("tiangolo/fastapi", "docs/en/docs/tutorial/dependencies/index.md", "FastAPI: зависимости", "MIT"),
    ("tiangolo/fastapi", "docs/en/docs/async.md", "FastAPI: async", "MIT"),
    ("django/django", "docs/intro/tutorial01.txt", "Django: туториал", "BSD-3-Clause"),
    # ── JS / TS
    ("microsoft/TypeScript-Handbook", "README.md", "TypeScript", "Apache-2.0"),
    ("goldbergyoni/nodebestpractices", "README.md", "Node.js best practices", "CC-BY-SA-4.0"),
    ("ryanmcdermott/clean-code-javascript", "README.md", "Чистый код на JS", "MIT"),
    ("leonardomso/33-js-concepts", "README.md", "33 концепции JS", "MIT"),
    # ── базы данных и SQL
    ("pgvector/pgvector", "README.md", "pgvector: векторный поиск", "PostgreSQL"),
    ("alexeygrigorev/data-science-interviews", "README.md", "Вопросы по SQL/данным", "MIT"),
    # ── DevOps
    ("docker/docs", "content/manuals/build/building/best-practices.md", "Docker: best practices", "Apache-2.0"),
    ("bregman-arie/devops-exercises", "README.md", "DevOps упражнения", "GPL-3.0"),
    ("trimstray/the-book-of-secret-knowledge", "README.md", "Секретные знания системного админа", "MIT"),
    # ── безопасность
    ("OWASP/CheatSheetSeries", "IndexASVS.md", "OWASP Cheat Sheets", "CC-BY-SA-4.0"),
    ("cure53/DOMPurify", "README.md", "DOMPurify: XSS-защита", "MPL-2.0"),
    # ── AI / LLM
    ("huggingface/transformers", "README.md", "Transformers", "Apache-2.0"),
    ("eugeneyan/applied-ml", "README.md", "Прикладной ML", "MIT"),
    ("mlabonne/llm-course", "README.md", "Курс по LLM", "Apache-2.0"),
    # ── системное / Windows
    ("microsoft/windows-rs", "README.md", "Windows API из Rust", "MIT"),
    ("microsoft/Windows-classic-samples", "README.md", "Windows samples", "MIT"),
    ("dotnet/runtime", "README.md", ".NET runtime", "MIT"),
    # ── Git и процесс
    ("github/gitignore", "README.md", "Gitignore-шаблоны", "CC0-1.0"),
    ("conventional-changelog/commitlint", "README.md", "Conventional Commits", "MIT"),
    ("k88hudson/git-flight-rules", "README.md", "Git flight rules (что делать если…)", "CC-BY-4.0"),
    # ── алгоритмы и собеседования
    ("TheAlgorithms/JavaScript", "README.md", "Алгоритмы на JS", "MIT"),
    ("neetcode-gh/leetcode", "README.md", "Решения LeetCode", "MIT"),
    ("jwasham/coding-interview-university", "README.md", "Подготовка к интервью", "CC-BY-SA-4.0"),
    # ── Rust / Go
    ("rust-unofficial/awesome-rust", "README.md", "Awesome Rust", "CC0-1.0"),
    ("avelino/awesome-go", "README.md", "Awesome Go", "MIT"),
    ("golang/go", "doc/effective_go.html", "Effective Go", "BSD-3-Clause"),
    ("uber-go/guide", "style.md", "Uber Go style guide", "Apache-2.0"),
]


def token() -> str:
    t = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if t:
        return t
    try:
        return subprocess.run(["gh", "auth", "token"], capture_output=True,
                              text=True, timeout=10).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def fetch_raw(repo: str, path: str, tok: str) -> str | None:
    """Скачивает raw-файл: сначала через API (для приватных/лимитов), затем raw URL."""
    hdr = {"User-Agent": "Aura-Knowledge/1.0"}
    if tok:
        hdr["Authorization"] = f"Bearer {tok}"
    # API: base64 содержимое (работает при лимитах и с токеном)
    api = f"https://api.github.com/repos/{repo}/contents/{path}"
    try:
        req = urllib.request.Request(api, headers={**hdr, "Accept": "application/vnd.github.raw"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read().decode("utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        pass
    # raw.githubusercontent
    for branch in ("main", "master"):
        url = f"https://raw.githubusercontent.com/{repo}/{branch}/{path}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": hdr["User-Agent"]})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            continue
    return None


def clean_markdown(text: str) -> str:
    """Чистит markdown: убирает бейджи, HTML, огромные картинки, пустые ссылки."""
    text = re.sub(r"<img[^>]*>", "", text)
    text = re.sub(r"<a[^>]*>\s*</a>", "", text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[!\[[^\]]*\]\([^)]*\)\]\([^)]*\)", "", text)
    text = re.sub(r"<p[^>]*>|</p>|<div[^>]*>|</div>|<br\s*/?>", "", text)
    lines = []
    for ln in text.splitlines():
        s = ln.rstrip()
        if not s.strip():
            lines.append("")
            continue
        # ссылки -> текст
        s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
        lines.append(s)
    out = "\n".join(lines)
    out = re.sub(r"\n{4,}", "\n\n\n", out)
    return out.strip()


def convert_rst(text: str) -> str:
    """Грубое, но полезное преобразование RST в markdown-подобный текст."""
    text = re.sub(r"^\.\. _[^:]+:\s*$", "", text, flags=re.M)
    text = re.sub(r"^\.\. code-block:: (\w+)\s*$", r"```\1", text, flags=re.M)
    text = re.sub(r"^\.\. code:: (\w+)\s*$", r"```\1", text, flags=re.M)
    # директивы и их опции
    text = re.sub(r"^\s*:[\w-]+:\s.*$", "", text, flags=re.M)
    text = re.sub(r"^\.\. [a-z-]+::.*$", "", text, flags=re.M)
    # заголовки через подчёркивание
    lines = text.splitlines()
    out = []
    for i, ln in enumerate(lines):
        if i + 1 < len(lines) and re.fullmatch(r"[=\-~^\"']{3,}", lines[i + 1].strip() or "x"):
            out.append(f"## {ln.strip()}")
            out.append("")
            lines[i + 1] = ""
        else:
            out.append(ln)
    text = "\n".join(out)
    text = re.sub(r"``([^`]+)``", r"`\1`", text)
    return text


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--force", action="store_true", help="перезаписать существующие")
    args = ap.parse_args()
    tok = token()
    OUT.mkdir(parents=True, exist_ok=True)
    manifest_path = OUT / "manifest.json"
    manifest: dict = {}
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            manifest = {}

    ok = skipped = failed = 0
    budget = args.limit or len(SOURCES)
    for i, (repo, path, topic, lic) in enumerate(SOURCES[:budget], 1):
        path = path or "README.md"
        slug = re.sub(r"[^\w.-]+", "-", f"{repo}__{Path(path).stem}").strip("-").lower()
        dst = OUT / f"{slug}.md"
        if dst.exists() and not args.force:
            skipped += 1
            continue
        print(f"[{i}/{budget}] {repo}/{path} …", end=" ", flush=True)
        raw = fetch_raw(repo, path, tok)
        if not raw or len(raw) < 500:
            print("не получилось")
            failed += 1
            continue
        body = convert_rst(raw) if path.endswith((".rst", ".txt")) else clean_markdown(raw)
        if len(body) < 500:
            print("слишком коротко")
            failed += 1
            continue
        header = (f"# {topic}\n\n"
                  f"Источник: github.com/{repo} ({path}), лицензия {lic}.\n"
                  f"Материал приведён как есть для обучения и поиска ответов.\n\n")
        dst.write_text(header + body, encoding="utf-8")
        manifest[slug] = {"repo": repo, "path": path, "topic": topic,
                          "license": lic, "chars": len(body)}
        ok += 1
        print(f"{len(body):,} символов")
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    total_kb = sum(p.stat().st_size for p in OUT.glob("*.md")) / 1024
    print(f"\nГотово: {ok} новых, {skipped} уже было, {failed} ошибок")
    print(f"Всего в knowledge/real: {len(list(OUT.glob('*.md')))} файлов, {total_kb:,.0f} КБ")
    return 0


if __name__ == "__main__":
    sys.exit(main())
