"""Обучает BPE-токенизатор на корпусе.

Вход:  data/processed_raw/*.txt
Выход: checkpoints/tokenizer.json

Запуск: python scripts/train_tokenizer.py [--vocab 16384] [--sample-docs 6000]
"""
from __future__ import annotations

import argparse
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aura.tokenizer import BPETokenizer  # noqa: E402


def split_paras(text: str, max_chars: int = 300_000) -> list[str]:
    parts, cur, size = [], [], 0
    for para in text.split("\n\n"):
        cur.append(para)
        size += len(para) + 2
        if size >= max_chars:
            parts.append("\n\n".join(cur))
            cur, size = [], 0
    if cur:
        parts.append("\n\n".join(cur))
    return parts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vocab", type=int, default=16384)
    ap.add_argument("--sample-docs", type=int, default=8000,
                    help="сколько документов использовать для обучения BPE")
    ap.add_argument("--min-chars", type=int, default=300)
    ap.add_argument("--max-chars", type=int, default=200_000)
    ap.add_argument("--workers", type=int, default=0)
    ap.add_argument("--out", default=str(ROOT / "checkpoints" / "tokenizer.json"))
    args = ap.parse_args()

    src = ROOT / "data" / "processed_raw"
    files = sorted(src.glob("*.txt"))
    if not files:
        print("Нет документов. Сначала: python scripts/prepare_corpus.py")
        return 1
    rng = random.Random(42)
    rng.shuffle(files)
    files = files[: args.sample_docs]

    docs: list[str] = []
    total_bytes = 0
    for f in files:
        t = f.read_text(encoding="utf-8", errors="replace")
        if len(t) < args.min_chars:
            continue
        t = t[: args.max_chars]
        total_bytes += len(t)
        docs.extend(split_paras(t))
    print(f"[tokenizer] документов для обучения: {len(docs):,} ({total_bytes / 1e6:.1f} МБ текста)")

    t0 = time.time()
    tok = BPETokenizer(vocab_size=args.vocab)
    tok.train(docs, workers=args.workers)
    print(f"[tokenizer] время обучения: {time.time() - t0:.1f} с")

    # проверка качества: средняя длина токенизации
    sample = docs[:200]
    n_ids = 0
    n_chars = 0
    for d in sample:
        ids = tok.encode(d[:20000])
        n_ids += len(ids)
        n_chars += len(d[:20000])
    print(f"[tokenizer] сжатие: {n_chars / max(1, n_ids):.2f} символов на токен")
    print(f"[tokenizer] пример: '{tok.decode(tok.encode('Привет! Как спроектировать интерфейс?'))}'")
    tok.save(args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
