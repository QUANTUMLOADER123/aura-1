"""Скачивает публичные датасеты для обучения Aura (только то, что нужно).

Источники (все свободные, воспроизводимые по фиксированным репозиториям):
  1. victorvwier/russian_literature — русская классика в public domain (~88 МБ текста);
  2. siberius/study-prompts — CC0-методология обучения и «мастер-промпты»;
  3. f/awesome-chatgpt-prompts — промпты (англ., CC0);
  4. CHENJIAMIAN/awesome-chatgpt-prompts-zh-CN — промпты (кит., CC0).

Запуск:  python scripts/download_data.py
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPOS = [
    ("victorvwier/russian_literature", "russian_literature"),
    ("siberius/study-prompts", "study-prompts"),
    ("f/awesome-chatgpt-prompts", "awesome-chatgpt-prompts"),
    ("CHENJIAMIAN/awesome-chatgpt-prompts-zh-CN", "awesome-chatgpt-prompts-zh"),
]

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"


def git_clone(url: str, dst: Path, depth: int = 1) -> None:
    if dst.exists():
        print(f"[skip] {dst} уже есть")
        return
    print(f"[get ] {url}")
    subprocess.run(["git", "clone", "--depth", str(depth), url, str(dst)], check=True)


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for repo, name in REPOS:
        git_clone(f"https://github.com/{repo}.git", RAW / name)
    print("\nГотово. Дальше: python scripts/prepare_corpus.py")


if __name__ == "__main__":
    sys.exit(main())
