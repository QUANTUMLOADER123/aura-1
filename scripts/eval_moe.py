"""Оценка MoE: compute-loss и качество продолжения кода.

Зачем отдельно от тестов: тесты проверяют МЕХАНИКУ (форвард не падает,
сейв-лоад совпадает). Здесь измеряется КАЧЕСТВО — насколько хорошо модель
предсказывает реальный код и насколько связно продолжает функции.

Главная метрика — bits-per-token на валидации. Старт случайной модели
ln(16384) = 9.70; всё, что ниже, — реальный прогресс.

Запуск:
    AURA_THREADS=1 python scripts/eval_moe.py
    AURA_THREADS=1 python scripts/eval_moe.py --ckpt checkpoints/aura_moe_1b.pt --batches 4
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import torch  # noqa: E402
import torch.nn.functional as F  # noqa: E402

from aura.data import TokenDataset  # noqa: E402
from aura.moe import AuraMoE  # noqa: E402

# Функции, которые обязаны быть в корпусе: продолжаем сигнатуру и смотрим,
# содержит ли продолжение ключевые слова правильной реализации.
PROBES = [
    ("def is_prime(n):", ["return", "n", "%", "range", "if"]),
    ("def factorial(n):", ["return", "if", "n", "*", "1"]),
    ("def gcd(a, b):", ["while", "return", "b", "%"]),
    ("def is_palindrome(s):", ["return", "s", "[::-1]"]),
    ("def fibonacci(n):", ["return", "if", "n", "for"]),
]


@torch.no_grad()
def bits_per_token(model: AuraMoE, ds: TokenDataset, batches: int, seq: int) -> float:
    """Средний loss в натах и bits/token на нескольких пакетах."""
    total_nll, total_tok = 0.0, 0
    for _ in range(batches):
        x, y = ds.next_batch_np(1, seq)
        x = torch.from_numpy(x).long()
        y = torch.from_numpy(y).long()
        _, loss = model(x, y)
        n = int((y != -1).sum())
        total_nll += loss.item() * n
        total_tok += n
    return total_nll / max(1, total_tok)


def probe_quality(model: AuraMoE, tok, max_new: int = 24) -> list[tuple[str, bool, str]]:
    out = []
    for prompt, keys, *_ in PROBES:
        ids = torch.tensor([tok.encode(prompt, allow_special=False)])
        gen = model.generate(ids, max_new_tokens=max_new, temperature=0.2, top_k=20,
                             top_p=0.9, repetition_penalty=1.1)
        text = tok.decode(gen[0].tolist())
        hit = sum(1 for k in keys if k in text)
        out.append((prompt, hit >= max(2, len(keys) // 2), text[:70].replace("\n", " ")))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default=str(ROOT / "checkpoints" / "aura_moe_1b.pt"))
    ap.add_argument("--shard-dir", default=str(ROOT / "data" / "processed_v2"))
    ap.add_argument("--batches", type=int, default=3)
    ap.add_argument("--seq-len", type=int, default=96)
    ap.add_argument("--probe", action="store_true", help="проверить продолжение кода")
    args = ap.parse_args()

    torch.set_num_threads(1)
    t0 = time.time()
    model = AuraMoE.from_checkpoint(args.ckpt)
    model.eval()
    print(f"[eval] загружено за {time.time() - t0:.0f} с: "
          f"{model.num_params() / 1e9:.3f}B ({model.num_active_params() / 1e6:.0f}M активных)")

    ds = TokenDataset(args.shard_dir)
    t0 = time.time()
    nll = bits_per_token(model, ds, args.batches, args.seq_len)
    bpt = nll / math.log(2)
    random_bpt = math.log2(model.cfg.vocab_size)
    print(f"[eval] {args.batches} пакетов × {args.seq_len} ток за {time.time() - t0:.0f} с")
    print(f"[eval] loss {nll:.4f} нат = {bpt:.3f} bits/token "
          f"(случайная модель: {random_bpt:.2f})")
    print(f"[eval] в {2 ** (random_bpt - bpt):.1f}× лучше случайной")

    if args.probe:
        from aura.tokenizer import BPETokenizer
        tok = BPETokenizer.load(ROOT / "checkpoints" / "tokenizer_v2.json")
        print("\n[eval] продолжение функций (это НЕ тест, а срез качества):")
        ok = 0
        for prompt, good, text in probe_quality(model, tok):
            ok += good
            print(f"  {'OK ' if good else '—  '} {prompt:28s} -> {text}")
        print(f"\n[eval] осмысленных: {ok}/{len(PROBES)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
