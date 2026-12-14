"""Дистилляция Aura-41M -> Aura-1B MoE.

ЗАЧЕМ
-----
1B учится с нуля на 96 токенах за шаг — это 0.0002 токена на параметр.
41M уже знает язык (loss 4.39 на 30M токенов). Дистилляция передаёт это
знание: ученик учится не «угадать один правильный токен», а повторять
**распределение** учителя — сигнал в 10-100 раз плотнее.

ПОЧЕМУ НЕ ОДНОВРЕМЕННО
---------------------
3.9 ГБ RAM: 41M (0.24 ГБ) + 1B (2.4 ГБ) + активации не помещаются вместе с
обучением. Поэтому работа в две фазы:

  фаза 1 (teacher):  41M считает логиты для N батчей и пишет на диск
  фаза 2 (student):  1B учится по этим логитам, 41M не в памяти

Диск: 2.2 ГБ свободно. Один батч 96 токенов x 16384 vocab x fp16 = 3.1 МБ.
Храним top-64 вероятности на токен (не полное распределение):
  96 x 64 x (2 + 2) байт = 24 КБ на батч -> 10000 батчей = 240 МБ.

ОГРАНИЧЕНИЕ, КОТОРОЕ ЧЕСТНО
--------------------------
Дистилляция ускоряет обучение, но не отменяет физику: шаг ученика всё равно
0.4 мин. При 1000 шагах по 96 токенов это 96K токенов — всё ещё мало,
но каждый токен даёт в разы больше сигнала, чем при обычном кросс-энтропии.

Запуск:
    AURA_THREADS=1 python scripts/distill_teacher.py --batches 200
    AURA_THREADS=1 python scripts/distill_teacher.py --train 200
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import torch  # noqa: E402
import torch.nn.functional as F  # noqa: E402

CACHE_DIR = ROOT / "data" / "soft_labels"
TOP_K = 256         # сколько вероятностей на токен хранить (64 -> 256:
# хвост распределения тоже важен; кэш 42 МБ -> 168 МБ, влезает)


def make_labels(batches: int, seq_len: int = 96) -> int:
    """Фаза 1: 41M считает top-K распределения и пишет их на диск."""
    from aura.data import TokenDataset
    from aura.model import AuraLM

    torch.set_num_threads(1)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    # Учитель на v3-словаре: aura41_v3 дообучен на processed_v3 (loss 9.3 -> 6.0).
    # aura_best.pt — на v2-словаре, с v3-корпусом он давал бы шум (0.4% merges).
    teacher_path = ROOT / "checkpoints" / "aura41_v3" / "aura_final.pt"
    if not teacher_path.exists():
        teacher_path = ROOT / "checkpoints" / "aura_best.pt"
    teacher, _, _ = AuraLM.from_checkpoint(str(teacher_path))
    teacher.eval()
    print(f"[teacher] загружен за {time.time() - t0:.0f} с: "
          f"{teacher.num_params() / 1e6:.0f}M параметров", flush=True)

    # v3-корпус: подчёркивания на месте (v2 их терял на этапе токенизации)
    ds = TokenDataset(str(ROOT / "data" / "processed_v3"))
    print(f"[teacher] корпус: {ds.total_tokens:,} токенов", flush=True)

    t0 = time.time()
    for i in range(batches):
        x, y = ds.next_batch_np(1, seq_len)
        x = torch.from_numpy(x).long()
        y = torch.from_numpy(y).long()
        with torch.no_grad():
            logits, _ = teacher(x)
            logits = logits.float()
            probs = F.softmax(logits, dim=-1)
            top_p, top_i = torch.topk(probs, TOP_K, dim=-1)
        # храним top-K индекс (int16 хватает: vocab 16384) и вероятность (fp16)
        torch.save({
            "x": x[0].to(torch.int16),
            "y": y[0].to(torch.int16),
            "top_i": top_i[0].to(torch.int16),
            "top_p": top_p[0].to(torch.float16),
        }, CACHE_DIR / f"b{i:05d}.pt")
        if (i + 1) % 20 == 0:
            el = time.time() - t0
            print(f"[teacher] {i + 1}/{batches} батчей, {el / (i + 1):.1f} с/батч, "
                  f"{(i + 1) * seq_len / el * 60:.0f} ток/мин", flush=True)
    size = sum(f.stat().st_size for f in CACHE_DIR.glob("*.pt")) / 1e6
    print(f"[teacher] готово: {batches} батчей, {size:.0f} МБ", flush=True)
    return 0


def train_student(steps: int, seq_len: int = 96, lr: float = 2e-4,
                  blocks: int = 4, temperature: float = 1.0) -> int:
    """Фаза 2: 1B учится по soft-меткам учителя (KL-дивергенция)."""
    from aura.moe import AuraMoE

    torch.set_num_threads(1)
    files = sorted(CACHE_DIR.glob("b*.pt"))
    if not files:
        print(f"Нет меток в {CACHE_DIR}. Сначала: --batches N", flush=True)
        return 1

    ckpt = ROOT / "checkpoints" / "aura_moe_1b.pt"
    resume_ok = (ckpt.exists() or Path(str(ckpt) + ".json").exists())
    model = (AuraMoE.from_checkpoint(str(ckpt)) if resume_ok
             else AuraMoE(dtype=torch.float16))
    model.train()
    print(f"[student] {'resume' if resume_ok else 'с нуля'}: "
          f"{model.num_params() / 1e9:.3f}B", flush=True)

    # состояние Adam только для активных параметров (иначе 7.9 ГБ)
    state: dict[int, tuple[torch.Tensor, torch.Tensor]] = {}
    t_adam = 0
    n_layer = model.cfg.n_layer
    n_groups = (n_layer + blocks - 1) // blocks

    @torch.no_grad()
    def adam_step(params, grads_scale: float = 1.0) -> None:
        nonlocal t_adam
        t_adam += 1
        b1, b2 = 0.9, 0.95
        bc1, bc2 = 1 - b1 ** t_adam, 1 - b2 ** t_adam
        for p in params:
            if p.grad is None:
                continue
            k = id(p)
            if k not in state:
                state[k] = (torch.zeros_like(p.grad, dtype=torch.float16),
                            torch.zeros_like(p.grad, dtype=torch.float16))
            m_h, v_h = state[k]
            g = p.grad.float() * grads_scale
            m = m_h.float()
            v = v_h.float()
            m.mul_(b1).add_(g, alpha=1 - b1)
            v.mul_(b2).addcmul_(g, g, value=1 - b2)
            upd = m / (v.sqrt() / (bc2 ** 0.5) + 1e-12)
            new = p.float() - (lr / bc1) * upd
            p.copy_(new.clamp(-60000, 60000).to(p.dtype))
            m_h.copy_(m)
            v_h.copy_(v)
            p.grad = None

    nan_count = 0
    t0 = time.time()
    for step in range(1, steps + 1):
        f = files[(step - 1) % len(files)]
        rec = torch.load(f, map_location="cpu")
        x = rec["x"].long().unsqueeze(0)
        tgt = rec["y"].long().unsqueeze(0)
        t_idx = rec["top_i"].long().unsqueeze(0)
        t_p = rec["top_p"].float().unsqueeze(0)

        group = (step - 1) % n_groups
        lo, hi = group * blocks, min((group + 1) * blocks, n_layer)
        for p in model.parameters():
            p.requires_grad_(False)
        params = []
        for blk in list(model.blocks)[lo:hi]:
            for p in blk.parameters():
                p.requires_grad_(True)
                params.append(p)

        logits, ce = model(x, tgt)
        # KL(teacher || student) по top-K: soft-метки в разы плотнее hard-label
        s_logp = F.log_softmax(logits.float() / temperature, dim=-1)
        s_top = s_logp.gather(-1, t_idx)                       # [1, S, K]
        # 0 * log(0) = 0 * (-inf) = nan: маскируем нулевые вероятности ДО лога
        t_pn = t_p / t_p.sum(-1, keepdim=True).clamp_min(1e-9)
        t_logp = torch.where(t_pn > 0, t_pn.clamp_min(1e-9).log(),
                             torch.zeros_like(t_pn))
        kl = (t_pn * (t_logp - s_top)).sum(-1).mean()
        # ce главнее: KL один даёт имитацию top-256 без обобщения на хвост,
        # проверено экспериментально (KL упал до 2.5, а ce застрял на 9.0)
        loss = ce + 0.2 * kl
        if not torch.isfinite(loss):
            print(f"step {step}: loss не конечен, пропуск (ce={ce.item():.2f} "
                  f"kl={kl.item():.2f})", flush=True)
            del logits, ce, kl, loss
            import gc
            gc.collect()
            continue
        loss.backward()
        g_norm = torch.nn.utils.clip_grad_norm_(
            [p for p in model.parameters() if p.grad is not None], 1.0)
        # защита от «взрыва»: если градиент огромный, шаг пропускаем
        if not torch.isfinite(g_norm) or g_norm > 10:
            nan_count += 1
            print(f"step {step}: градиент {g_norm:.1f}, шаг пропущен "
                  f"(всего {nan_count})", flush=True)
            for p in model.parameters():
                p.grad = None
            continue
        adam_step(params)
        # освобождаем состояние неактивных блоков
        keep = {id(p) for p in params}
        for k in [k for k in state if k not in keep]:
            state.pop(k, None)

        if step % 10 == 0 or step == steps:
            el = time.time() - t0
            print(f"step {step}/{steps} | блоки {lo}..{hi - 1} | ce {ce.item():.3f} "
                  f"kl {kl.item():.3f} | {el / step:.1f} с/шаг | "
                  f"{(step - 1) * seq_len / 60:.0f} мин ETA", flush=True)
        if step % 20 == 0:
            # tokenizer в метаданных: чат обязан взять ТОТ ЖЕ словарь, иначе
            # токены превращаются в шум (v2 и v3 совпадают на 0.4% merges)
            model.save(str(ckpt), step=step, shards=4,
                       extra={"tokenizer": "tokenizer_v3.json"})
            print(f"[student] сохранено (step {step})", flush=True)

    model.save(str(ckpt), step=steps, shards=4,
               extra={"tokenizer": "tokenizer_v3.json"})
    print(f"[student] готово: {ckpt}", flush=True)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--batches", type=int, default=None,
                    help="фаза 1: сколько батчей soft-меток сделать")
    ap.add_argument("--train", type=int, default=None,
                    help="фаза 2: сколько шагов учить ученика")
    ap.add_argument("--seq-len", type=int, default=96)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--blocks", type=int, default=4)
    args = ap.parse_args()
    if args.batches:
        return make_labels(args.batches, args.seq_len)
    if args.train:
        return train_student(args.train, args.seq_len, args.lr, args.blocks)
    ap.error("укажите --batches N (метки) или --train N (обучение)")


if __name__ == "__main__":
    raise SystemExit(main())
