"""Скачивает данные для кодинга и математики (свободные лицензии).

Источники:
  1. code_search_net_tiny — учебный датасет кода (короткие функции python/js);
     в офлайне недоступен, поэтому основной путь: генерируется синтетика в
     scripts/make_code_corpus.py (см. там).
  2. Русские задачи/математика — генерируются программно.
  3. Реальные открытые проекты через GitHub API (опционально, --github):
     несколько популярных репозиториев с MIT/Apache лицензией.

Запуск: python scripts/download_code.py --github
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "processed_raw"

REPOS = [
    # (repo, branch) — популярные репозитории с чистыми лицензиями (MIT/Apache/BSD)
    ("encode/httpx", "master"),
    ("tiangolo/typer", "master"),
    ("pallets/click", "main"),
    ("psf/requests", "main"),
    ("pallets/flask", "main"),
    ("encode/starlette", "master"),
    ("psf/black", "main"),
    ("python-requests/requests", "main"),
    ("expressjs/express", "master"),
    ("sindresorhus/got", "main"),
    ("axios/axios", "v1.x"),
    ("gin-gonic/gin", "master"),
    ("spf13/cobra", "main"),
    ("sqlalchemy/sqlalchemy", "main"),
]


def clone(repo: str, branch: str) -> int:
    dst = ROOT / "data" / "raw_code" / repo.replace("/", "__")
    if dst.exists():
        return 0
    print(f"[code] клонирую {repo}")
    try:
        subprocess.run(
            ["git", "clone", "--depth", "1", "--branch", branch,
             "--filter=blob:none", f"https://github.com/{repo}.git", str(dst)],
            check=True, capture_output=True, timeout=600,
        )
    except Exception as e:  # noqa: BLE001
        print(f"[code] пропуск {repo}: {e}")
        return 0
    n = 0
    exts = {".py", ".js", ".ts", ".tsx", ".go", ".rs", ".md", ".txt", ".toml", ".yml", ".yaml"}
    for f in sorted(dst.rglob("*")):
        if not f.is_file() or f.suffix not in exts:
            continue
        if any(p in f.parts for p in (".git", "node_modules", "docs", "build", "dist", ".github")):
            continue
        try:
            t = f.read_text(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            continue
        if len(t) < 300 or len(t) > 200_000:
            continue
        header = f"# Исходный код: {f.name} (из {repo}, MIT/Apache)\n"
        (OUT / f"code_{repo.replace('/', '_')}_{n:04d}.txt").write_text(header + t, encoding="utf-8")
        n += 1
    print(f"[code] {repo}: {n} файлов")
    return n


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--github", action="store_true", help="клонировать репозитории")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if not args.github:
        print("Ничего не делаю. Запусти с --github, чтобы скачать код,")
        print("или используй scripts/make_code_corpus.py (синтетика, всегда доступна).")
        return 0
    total = 0
    for repo, branch in REPOS:
        total += clone(repo, branch)
    print(f"[code] итого документов: {total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
