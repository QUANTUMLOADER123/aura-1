"""Обучение Aura.

Примеры:
  # базовая модель на целевой конфигурации (32 ГБ RAM / 6 ГБ VRAM)
  python scripts/train.py --config configs/aura-36m.json --preset 6gb

  # быстрый старт на GPU с 6 ГБ (или CPU)
  python scripts/train.py --config configs/aura-16m.json --preset 6gb --steps 6000

  # продолжить обучение
  python scripts/train.py --config configs/aura-36m.json --resume checkpoints/aura_003000.pt

Пресеты под VRAM:
  cpu   — batch 4,  seq 512,  accum 16  (медленно, но работает без GPU)
  6gb   — batch 8,  seq 1024, accum 8, grad_ckpt
  8gb   — batch 12, seq 1024, accum 6, grad_ckpt
  12gb  — batch 16, seq 1024, accum 4, grad_ckpt
  24gb  — batch 24, seq 1024, accum 2, no grad_ckpt
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import torch  # noqa: E402

from aura.model import AuraConfig  # noqa: E402
from aura.train import TrainCfg, train  # noqa: E402

PRESETS = {
    "cpu": dict(batch_size=2, seq_len=256, grad_accum=16, grad_ckpt=False),
    "6gb": dict(batch_size=8, seq_len=1024, grad_accum=8, grad_ckpt=True),
    "8gb": dict(batch_size=12, seq_len=1024, grad_accum=6, grad_ckpt=True),
    "12gb": dict(batch_size=16, seq_len=1024, grad_accum=4, grad_ckpt=True),
    "24gb": dict(batch_size=24, seq_len=1024, grad_accum=2, grad_ckpt=False),
}


def main() -> int:
    import os as _os

    _threads = int(_os.environ.get("AURA_THREADS", "0")) or min(4, _os.cpu_count() or 1)
    torch.set_num_threads(_threads)
    print(f"[train] потоков CPU: {_threads}", flush=True)

    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(ROOT / "configs" / "aura-36m.json"))
    ap.add_argument("--preset", default="6gb", choices=list(PRESETS))
    ap.add_argument("--steps", type=int, default=None, help="переопределить max_steps")
    ap.add_argument("--lr", type=float, default=None)
    ap.add_argument("--recon", action="store_true", help="сначала проверить конфиг на 10 шагах")
    ap.add_argument("--resume", default=None)
    ap.add_argument("--shard-dir", default=str(ROOT / "data" / "processed"))
    ap.add_argument("--out-dir", default=str(ROOT / "checkpoints"))
    ap.add_argument("--batch-size", type=int, default=None, help="переопределить batch")
    ap.add_argument("--seq-len", type=int, default=None, help="переопределить длину контекста")
    ap.add_argument("--no-eval", action="store_true", help="не считать val loss (экономит RAM)")
    ap.add_argument("--reset-optim", action="store_true", help="не загружать состояние оптимизатора")
    ap.add_argument("--grad-accum", type=int, default=None, help="шагов накопления градиента")
    args = ap.parse_args()

    with open(args.config, encoding="utf-8") as f:
        cfg_dict = json.load(f)
    model_cfg = AuraConfig(**cfg_dict)

    preset = PRESETS[args.preset]
    train_cfg = TrainCfg(
        model=model_cfg,
        shard_dir=args.shard_dir,
        out_dir=args.out_dir,
        resume=args.resume,
        **preset,
    )
    if args.batch_size:
        train_cfg.batch_size = args.batch_size
    if args.seq_len:
        train_cfg.seq_len = args.seq_len
    if args.grad_accum:
        train_cfg.grad_accum = args.grad_accum
    if args.reset_optim:
        train_cfg.reset_optim = True
    if args.no_eval:
        train_cfg.eval_every = 0
    if args.steps:
        train_cfg.max_steps = args.steps
    if args.lr:
        train_cfg.lr = args.lr
        train_cfg.min_lr = args.lr / 10
    if args.recon:
        train_cfg.max_steps = 10
        train_cfg.eval_every = 10
        train_cfg.ckpt_every = 10
        train_cfg.log_every = 1

    tokens_per_step = train_cfg.batch_size * train_cfg.seq_len * train_cfg.grad_accum
    print("=" * 70)
    print(f"Aura | {args.config}")
    print(f"параметры: {AuraConfig(**cfg_dict).n_layer} слоёв, d={model_cfg.d_model}, "
          f"контекст={model_cfg.max_seq_len}, vocab={model_cfg.vocab_size}")
    print(f"батч: {train_cfg.batch_size}x{train_cfg.seq_len} x{train_cfg.grad_accum} accum "
          f"= {tokens_per_step:,} токенов/шаг")
    print(f"шагов: {train_cfg.max_steps} => {tokens_per_step * train_cfg.max_steps / 1e6:.0f}M токенов")
    print("=" * 70)
    if torch.cuda.is_available():
        free, total = torch.cuda.mem_get_info()
        print(f"GPU: {torch.cuda.get_device_name(0)}, свободно {free / 1e9:.1f} ГБ из {total / 1e9:.1f} ГБ")
    train(train_cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
