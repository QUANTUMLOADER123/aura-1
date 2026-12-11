"""Извлекает текстовые документы из скачанных датасетов.

Вход:  data/raw/{russian_literature, study-prompts, awesome-chatgpt-prompts, awesome-chatgpt-prompts-zh}
Выход: data/processed_raw/*.txt  (каждый документ — отдельный файл)
       + статистика по объёму и языку.

Запуск: python scripts/prepare_corpus.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed_raw"

CYR = re.compile(r"[А-Яа-яЁё]")
LAT = re.compile(r"[A-Za-z]")
CJK = re.compile(r"[\u4e00-\u9fff]")


def write_doc(idx: int, text: str, prefix: str) -> None:
    text = text.strip()
    if len(text) < 200:
        return
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{prefix}_{idx:05d}.txt").write_text(text, encoding="utf-8")


def extract_books(src: Path) -> int:
    """Русская классика: файлы без расширения в books/<Автор>/<Название>."""
    n = 0
    books = src / "books"
    if not books.exists():
        print(f"[warn] нет {books}")
        return 0
    for i, f in enumerate(sorted(books.rglob("*"))):
        if not f.is_file():
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        # отсеиваем битые/почти пустые файлы и мусор
        if len(text) < 1000:
            continue
        if len(CYR.findall(text)) < len(text) * 0.15:
            continue
        write_doc(i, text, "book")
        n += 1
    return n


def extract_prompts(src: Path, prefix: str, lang: str) -> int:
    """Промпт-базы в markdown/json: вытаскиваем пары prompt-блоки."""
    n = 0
    seen = set()
    for f in sorted(src.rglob("*")):
        if not f.is_file() or f.suffix not in {".md", ".txt", ".json"}:
            continue
        if ".git" in f.parts or any(p in f.parts for p in ("node_modules", "messages", "locales")):
            continue
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            continue
        if len(text) < 500:
            continue
        if lang == "ru" and not CYR.search(text):
            continue
        if lang == "en" and CYR.search(text[:4000]):
            continue
        if lang == "zh" and not CJK.search(text):
            continue
        for chunk in re.split(r"\n(?=#{1,3} )", text):
            chunk = chunk.strip()
            if len(chunk) < 150:
                continue
            h = hash(chunk[:500])
            if h in seen:
                continue
            seen.add(h)
            write_doc(n, chunk, prefix)
            n += 1
    return n


def estimate_tokens(directory: Path) -> dict:
    total_chars = 0
    docs = 0
    cyr = lat = cjk = 0
    for f in directory.glob("*.txt"):
        t = f.read_text(encoding="utf-8", errors="replace")
        total_chars += len(t)
        docs += 1
        cyr += len(CYR.findall(t))
        lat += len(LAT.findall(t))
        cjk += len(CJK.findall(t))
    return {
        "docs": docs,
        "chars": total_chars,
        "approx_tokens": int(total_chars / 3.2),
        "share_cyrillic": round(cyr / max(1, cyr + lat + cjk), 3),
        "share_latin": round(lat / max(1, cyr + lat + cjk), 3),
        "share_cjk": round(cjk / max(1, cyr + lat + cjk), 3),
    }


def main() -> int:
    if not RAW.exists():
        print("Сначала: python scripts/download_data.py")
        return 1
    stats = {}
    print("[1/4] русская классика...")
    stats["literature"] = extract_books(RAW / "russian_literature")
    print(f"      документов: {stats['literature']}")
    print("[2/4] методология обучения (CC0, ru)...")
    stats["study_prompts"] = extract_prompts(RAW / "study-prompts", "study", "ru")
    print(f"      документов: {stats['study_prompts']}")
    print("[3/4] промпты (en)...")
    stats["prompts_en"] = extract_prompts(RAW / "awesome-chatgpt-prompts", "prompt_en", "en")
    print(f"      документов: {stats['prompts_en']}")
    print("[4/4] промпты (zh)...")
    stats["prompts_zh"] = extract_prompts(RAW / "awesome-chatgpt-prompts-zh", "prompt_zh", "zh")
    print(f"      документов: {stats['prompts_zh']}")

    info = estimate_tokens(OUT)
    stats["corpus"] = info
    (ROOT / "data" / "corpus_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("\n=== Статистика корпуса ===")
    for k, v in info.items():
        print(f"  {k}: {v:,}" if isinstance(v, int) else f"  {k}: {v}")
    print(f"\nГотово: {OUT}")
    print("Дальше: python scripts/prepare_corpus.py --tokenize (обучение BPE на базе знаний)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
