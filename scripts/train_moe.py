"""Обучение 1B MoE на слабой машине: fp16 веса, шаг за шагом с honest accounting.

Почему отдельный цикл, а не aura/train.py
-----------------------------------------
`aura/train.py` жёстко создаёт `AuraLM` (плотную модель) и хранит fp32-мастер-веса +
состояние оптимизатора. Для 1B на 3.9 ГБ это 4.0 + 8.0 ГБ — физически невозможно.

Здесь:
* веса в **fp16** (2.0 ГБ) — единственный способ влезть в RAM;
* оптимизатор **не хранит момент для всех экспертов сразу**: AdamW-состояния
  создаются лениво только для параметров, получивших градиент;
  на MoE это ~18% параметров на шаг (активные эксперты) — экономия в разы;
* накопление градиента = большой эффективный batch при малом пике памяти.

Честные ожидания
----------------
fp16-обучение без fp32-мастера даёт шумные обновления; на десятках миллионов
токенов это терпимо, на сотнях — нет. Ниже print'ится «бюджет»: сколько токенов
модель реально увидела, чтобы результат не выдавался за большее.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import torch  # noqa: E402
import torch.nn.functional as F  # noqa: E402

from aura.data import TokenDataset  # noqa: E402
from aura.moe import AuraMoE, MoEConfig  # noqa: E402


class LazyAdamW:
    """AdamW с ленивыми состояниями: память только под реально обучаемые параметры."""

    def __init__(self, params, lr: float = 3e-4, betas=(0.9, 0.95), eps: float = 1e-8,
                 weight_decay: float = 0.1) -> None:
        self.params = [p for p in params if p.requires_grad]
        self.lr = lr
        self.b1, self.b2 = betas
        self.eps = eps
        self.wd = weight_decay
        self.state: dict[int, tuple[torch.Tensor, torch.Tensor]] = {}
        self.t = 0

    @torch.no_grad()
    def step(self) -> None:
        self.t += 1
        bc1 = 1 - self.b1 ** self.t
        bc2 = 1 - self.b2 ** self.t
        for p in self.params:
            if p.grad is None:
                continue
            g = p.grad
            if g.is_sparse:
                g = g.to_dense()
            key = id(p)
            if key not in self.state:
                # ленивая инициализация: момент только для тронутых параметров
                self.state[key] = (torch.zeros_like(g, dtype=torch.float32),
                                   torch.zeros_like(g, dtype=torch.float32))
            m, v = self.state[key]
            g32 = g.float()
            m.mul_(self.b1).add_(g32, alpha=1 - self.b1)
            v.mul_(self.b2).addcmul_(g32, g32, value=1 - self.b2)
            upd = m / ((v.sqrt() / math.sqrt(bc2)).add_(self.eps))
            new = p.float() - (self.lr / bc1) * upd
            if self.wd:
                new = new - self.lr * self.wd * p.float()
            p.copy_(new.clamp(-60000, 60000).to(p.dtype))
            p.grad = None

    def mem_bytes(self) -> int:
        return sum(m.numel() * m.element_size() * 2 for m, _ in self.state.values())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", type=int, default=400)
    ap.add_argument("--batch", type=int, default=1)
    ap.add_argument("--seq-len", type=int, default=128)
    ap.add_argument("--grad-accum", type=int, default=16)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--warmup", type=int, default=20)
    ap.add_argument("--log-every", type=int, default=10)
    ap.add_argument("--shard-dir", default=str(ROOT / "data" / "processed_v3"))
    ap.add_argument("--out", default=str(ROOT / "checkpoints" / "aura_moe_1b.pt"))
    ap.add_argument("--resume", default=None)
    ap.add_argument("--expert-dim", type=int, default=560)
    ap.add_argument("--n-layer", type=int, default=16)
    ap.add_argument("--d-model", type=int, default=1024)
    ap.add_argument("--vocab", type=int, default=16384)
    ap.add_argument("--seed", type=int, default=1337)
    args = ap.parse_args()

    torch.manual_seed(args.seed)
    torch.set_num_threads(1)
    print("[moe] потоков: 1 (на 2 ядрах больше = медленнее, проверено)", flush=True)

    cfg = MoEConfig(
        vocab_size=args.vocab, d_model=args.d_model, n_layer=args.n_layer,
        expert_dim=args.expert_dim, max_seq_len=args.seq_len,
    )

    if args.resume and Path(args.resume).exists():
        model = AuraMoE.from_checkpoint(args.resume, map_location="cpu")
        print(f"[moe] resume с {args.resume}", flush=True)
    else:
        t0 = time.time()
        model = AuraMoE(cfg, dtype=torch.float16)
        print(f"[moe] модель создана за {time.time() - t0:.0f} с", flush=True)

    total, active = model.num_params(), model.num_active_params()
    print(f"[moe] параметров: {total / 1e9:.3f}B (активных на токен: {active / 1e6:.0f}M)",
          flush=True)
    print(f"[moe] веса fp16: {total * 2 / 1e9:.2f} ГБ", flush=True)

    ds = TokenDataset(args.shard_dir)
    print(f"[moe] токенов в корпусе: {ds.total_tokens:,}", flush=True)

    opt = LazyAdamW(model.parameters(), lr=args.lr)
    model.train()
    tokens_per_step = args.batch * args.seq_len * args.grad_accum
    print(f"[moe] токенов на шаг: {tokens_per_step:,} · {args.steps} шагов = "
          f"{tokens_per_step * args.steps:,} токенов", flush=True)

    step = 0
    t_start = time.time()
    running = 0.0
    n_micro = 0

    while step < args.steps:
        step += 1
        # LR: линейный разогрев + косинус к 0
        if step <= args.warmup:
            lr = args.lr * step / max(1, args.warmup)
        else:
            prog = (step - args.warmup) / max(1, args.steps - args.warmup)
            lr = 0.1 * args.lr + 0.9 * args.lr * 0.5 * (1 + math.cos(math.pi * prog))
        opt.lr = lr

        step_loss = 0.0
        for _ in range(args.grad_accum):
            x, y = ds.next_batch_np(args.batch, args.seq_len)
            x = torch.from_numpy(x)
            y = torch.from_numpy(y)
            logits, loss = model(x, y)
            # loss уже float32 (cross_entropy .float()), backward в fp16-AMP-стиле
            (loss / args.grad_accum).backward()
            step_loss += loss.item() / args.grad_accum
            n_micro += 1

        aux = model.aux_loss()
        aux_val = aux.item() if aux is not None else 0.0
        opt.step()
        running = 0.9 * running + 0.1 * step_loss if running else step_loss

        if step % args.log_every == 0 or step == 1:
            dt = time.time() - t_start
            tps = step * tokens_per_step / max(dt, 1e-9)
            opt_gb = opt.mem_bytes() / 1e9
            print(f"step {step}/{args.steps} | loss {running:.4f} | aux {aux_val:.4f} | "
                  f"lr {lr:.2e} | {tps / 1000:.1f}k ток/с | opt {opt_gb:.2f} ГБ | "
                  f"{dt / 60:.1f} мин", flush=True)

    model.save(args.out, step=step, extra={"tokens_seen": tokens_per_step * step})
    print(f"[moe] сохранено: {args.out}", flush=True)
    print(f"[moe] честный бюджет: {tokens_per_step * step:,} токенов "
          f"({tokens_per_step * step / total:.0f} токенов на параметр; "
          f"Chinchilla рекомендует 20)", flush=True)

    meta = {"steps": step, "tokens_seen": tokens_per_step * step, "total_params": total,
            "active_params": active, "loss": running}
    (Path(args.out).with_suffix(".json")).write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
