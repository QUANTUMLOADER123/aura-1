"""Токенизирует корпус и упаковывает в шарды для обучения.

Вход:  data/processed_raw/*.txt + checkpoints/tokenizer.json
Выход: data/processed/shard_*.npy + manifest.json

Запуск: python scripts/prepare_shards.py [--max-tokens 120000000]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aura.data import tokenize_corpus  # noqa: E402
from aura.tokenizer import BPETokenizer  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tokenizer", default=str(ROOT / "checkpoints" / "tokenizer.json"))
    ap.add_argument("--src", default=str(ROOT / "data" / "processed_raw"))
    ap.add_argument("--out", default=str(ROOT / "data" / "processed"))
    ap.add_argument("--max-tokens", type=int, default=None)
    ap.add_argument("--dtype", default="uint16")
    ap.add_argument("--shard-tokens", type=int, default=8_000_000)
    ap.add_argument("--max-chars", type=int, default=200_000)
    args = ap.parse_args()

    tok_path = Path(args.tokenizer)
    if not tok_path.exists():
        print(f"Нет токенизатора: {tok_path}. Сначала python scripts/train_tokenizer.py")
        return 1
    tok = BPETokenizer.load(tok_path)
    print(f"[shards] токенизатор: vocab={tok.vocab_size}, merges={len(tok.merges)}")
    if tok.vocab_size > 65536 and args.dtype == "uint16":
        print("[shards] vocab > 65536 — переключаюсь на uint32")
        args.dtype = "uint32"
    tokenize_corpus(
        args.src, tok, args.out,
        max_chars=args.max_chars, dtype=args.dtype,
        tokens_per_shard=args.shard_tokens, total_tokens=args.max_tokens,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
