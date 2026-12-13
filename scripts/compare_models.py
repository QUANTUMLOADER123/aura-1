"""Сравнение Aura-41M и Aura-1B на одних и тех же данных.

Зачем: «1B параметров» само по себе ничего не значит. Нужно доказать, что
большая модель на том же входе предсказывает лучше — или честно признать,
что пока не лучше.

Запуск ОДНОЙ модели за раз (на 3.9 ГБ RAM 41M и 1B одновременно не влезают):

    AURA_THREADS=1 python scripts/compare_models.py --model dense
    AURA_THREADS=1 python scripts/compare_models.py --model moe
    python scripts/compare_models.py --both     # запустит оба по очереди

Каждая оценка печатает JSON-строку RESULT=<json>, её же использует --both.

Оговорка о честности: 41M обучена на токенизаторе v2, 1B — на v3, поэтому
id различаются. Метрика loss/bits-per-token считается на родной токенизации
каждой модели, значит гранулярность разная; корректно сравнивать обе
цифры и текст генераций, а не делать вид, что токены одинаковые.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SAMPLE_TEXTS = [
    "def is_prime(n):",
    "def gcd(a, b):",
    "def is_palindrome(s):",
    "async def fetch_data(url):",
    "class UserRepository:",
]


def eval_one(kind: str) -> dict:
    """Оценивает ОДНУ модель. Вызывать в отдельном процессе на каждую модель."""
    import torch
    import torch.nn.functional as F

    torch.set_num_threads(1)
    from aura.tokenizer import BPETokenizer
    from aura.data import TokenDataset

    if kind == "moe":
        from aura.moe import AuraMoE
        model = AuraMoE.from_checkpoint(str(ROOT / "checkpoints" / "aura_moe_1b.pt"))
        tok = BPETokenizer.load(ROOT / "checkpoints" / "tokenizer_v3.json")
        data_dir = ROOT / "data" / "processed_v3"
    else:
        from aura.model import AuraLM
        model, _, _ = AuraLM.from_checkpoint(str(ROOT / "checkpoints" / "aura_best.pt"))
        tok = BPETokenizer.load(ROOT / "checkpoints" / "tokenizer_v2.json")
        data_dir = ROOT / "data" / "processed_v2"
    model.eval()

    ds = TokenDataset(str(data_dir))
    x, y = ds.next_batch_np(1, 256)
    ids = torch.from_numpy(x).long()
    tgt = torch.from_numpy(y).long()
    with torch.no_grad():
        logits, _ = model(ids)
        logits = logits.float()
        loss = F.cross_entropy(logits.view(-1, logits.size(-1)), tgt.view(-1),
                               ignore_index=-1).item()
    n_tok = int((tgt != -1).sum())
    text = tok.decode(ids[0].tolist())
    symbols = max(1, len(text))

    gens = []
    for prompt in SAMPLE_TEXTS:
        p_ids = torch.tensor([tok.encode(prompt, allow_special=False)])
        with torch.no_grad():
            out = model.generate(p_ids, max_new_tokens=20, temperature=0.2, top_k=20,
                                 top_p=0.9, repetition_penalty=1.1)
        gens.append({"prompt": prompt, "text": tok.decode(out[0].tolist())[:90]})
    return {
        "model": kind,
        "params": model.num_params(),
        "loss": loss,
        "bits_per_token": loss / math.log(2),
        "tokens_eval": n_tok,
        "symbols_eval": symbols,
        "generations": gens,
    }


def _show(res: dict) -> None:
    print(f"  параметров: {res['params'] / 1e6:.0f}M")
    print(f"  loss {res['loss']:.4f} = {res['bits_per_token']:.3f} bits/token")
    print(f"  символов/токен: {res['symbols_eval'] / max(1, res['tokens_eval']):.2f}")
    for g in res["generations"]:
        print(f"    {g['prompt']:26s} -> {g['text'][:56]!r}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=["dense", "moe"], default=None)
    ap.add_argument("--both", action="store_true")
    args = ap.parse_args()

    if args.model:
        res = eval_one(args.model)
        print(f"=== {args.model} ===")
        _show(res)
        print("RESULT=" + json.dumps(res, ensure_ascii=False))
        return 0

    if not args.both:
        ap.error("укажите --model dense|moe или --both")

    results = []
    here = str(Path(__file__).resolve())
    for kind in ("dense", "moe"):
        print(f"\n=== {kind} (отдельный процесс) ===", flush=True)
        env = {**os.environ, "AURA_THREADS": "1", "OMP_NUM_THREADS": "1"}
        p = subprocess.run([sys.executable, here, "--model", kind],
                           capture_output=True, text=True, env=env)
        print(p.stdout.rstrip())
        if p.returncode != 0:
            print("ошибка:", p.stderr[-600:])
            continue
        line = [ln for ln in p.stdout.splitlines() if ln.startswith("RESULT=")]
        if line:
            results.append(json.loads(line[0][len("RESULT="):]))

    if len(results) == 2:
        d, m = results
        print("\n=== ИТОГ ===")
        print(f"  bits/token:  41M {d['bits_per_token']:.3f}  vs  1B {m['bits_per_token']:.3f}")
        print(f"  verdict: {'1B лучше' if m['bits_per_token'] < d['bits_per_token'] else '41M лучше'}")
        print("  оговорка: у моделей разные токенизаторы (v2/v3), поэтому")
        print("  сравнивайте и bits/token, и сами тексты генераций.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
