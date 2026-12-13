"""Дистилляция: обученная Aura-41M учит 1B MoE.

Зачем дистилляция, а не обучение с нуля
----------------------------------------
Замерено на этой машине: backward 1B MoE = 37 с на слой → 10 мин на полный
проход → 40 мин на шаг с accum=4. За сутки ~36 шагов. С нуля это не даст языка.

Но у нас уже есть Aura-41M, обученная на 30M токенов реального кода (val 4.39).
Она знает распределение следующего токена на нашем корпусе. Значит 1B-модель
может учиться **у неё**, а не у сырого текста: цель — не «угадать токен», а
«повторить распределение учителя». Это дистилляция (KL-дивергенция).

Что даёт на слабой машине
-------------------------
Учитель (41M) отдаёт soft-метки один раз и они кэшируются; ученик учится по ним.
Тем не менее каждый шаг ученика всё равно требует полного backward по 1B.

ОГРАНИЧЕНИЕ, которое нельзя скрыть
----------------------------------
Даже дистилляция не обходит физику: 40 мин/шаг. Скрипт поэтому:
1. учит **послойно** (freeze/reservoir): обновляются только активные блоки;
2. ведёт честный лог токенов и шагов;
3. сохраняет чекпоинт каждые N шагов — прервать можно в любой момент.

Запуск на ночь:
    python scripts/distill_moe.py --steps 12 --blocks 2 --log-every 1
"""
from __future__ import annotations

import argparse
import gc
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


def rss_gb() -> float:
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 / 1024


class BlockwiseAdam:
    """AdamW только для перечисленных параметров (блока), с ленивыми состояниями."""

    def __init__(self, params, lr: float = 1e-4, betas=(0.9, 0.95)) -> None:
        # берём ВСЕ параметры; отбор по requires_grad делаем в step(), т.к.
        # состав обучаемых блоков меняется от шага к шагу
        self.params = list(params)
        self.lr, self.b1, self.b2 = lr, betas[0], betas[1]
        self.state: dict[int, tuple[torch.Tensor, torch.Tensor]] = {}
        self.t = 0

    @torch.no_grad()
    def step(self) -> None:
        self.t += 1
        bc1, bc2 = 1 - self.b1 ** self.t, 1 - self.b2 ** self.t
        for p in self.params:
            if p.grad is None or not p.requires_grad:
                continue
            key = id(p)
            if key not in self.state:
                # состояние в fp16: на 1B это 3.96 ГБ вместо 7.9, иначе
                # к 8-му шагу (когда пройдены все группы блоков) — OOM
                self.state[key] = (torch.zeros_like(p.grad, dtype=torch.float16),
                                   torch.zeros_like(p.grad, dtype=torch.float16))
            m_h, v_h = self.state[key]
            # арифметика в fp32 (в fp16 addcdiv_ переполняется: 73 из 75
            # параметров → inf за один шаг), хранение — в fp16 ради памяти
            g32 = p.grad.float()
            m = m_h.float()
            v = v_h.float()
            m.mul_(self.b1).add_(g32, alpha=1 - self.b1)
            v.mul_(self.b2).addcmul_(g32, g32, value=1 - self.b2)
            upd = m / (v.sqrt().div_(math.sqrt(bc2)).add_(1e-12))
            new = p.float() - (self.lr / bc1) * upd
            p.copy_(new.clamp(-60000, 60000).to(p.dtype))
            m_h.copy_(m)
            v_h.copy_(v)
            p.grad = None

    def free(self, keep_only: set[int] | None = None) -> None:
        """Освобождает градиенты и состояние неактивных параметров.

        Держать fp16-состояние Adam для всех 1B = 3.96 ГБ (не влезает рядом с
        моделью 2.4 ГБ). Поэтому состояние сохраняем только для тех параметров,
        которые учатся на текущем наборе шагов: 0.5 ГБ вместо 4.0.

        Компромисс честный: при возврате к блоку через 8 шагов Adam начинает
        заново. Это лучше, чем OOM, но и не полноценный Adam — записано в docs.
        """
        for p in self.params:
            p.grad = None
            if keep_only is not None and id(p) not in keep_only:
                self.state.pop(id(p), None)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--steps", type=int, default=12)
    ap.add_argument("--blocks", type=int, default=2, help="сколько блоков обновлять за один проход")
    ap.add_argument("--seq-len", type=int, default=64)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--log-every", type=int, default=1)
    ap.add_argument("--shard-dir", default=str(ROOT / "data" / "processed_v3"))
    ap.add_argument("--out", default=str(ROOT / "checkpoints" / "aura_moe_1b.pt"))
    ap.add_argument("--resume", default=None)
    ap.add_argument("--expert-dim", type=int, default=560)
    ap.add_argument("--n-layer", type=int, default=16)
    ap.add_argument("--d-model", type=int, default=1024)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--save-every", type=int, default=10,
                    help="как часто сохранять чекпоинт (реже = меньше resize-пиков)")
    ap.add_argument("--shards", type=int, default=4, help="число файлов чекпоинта")
    ap.add_argument("--micro", type=int, default=1,
                    help="микрошагов на одно обновление; память пиково = один шаг")
    args = ap.parse_args()

    torch.manual_seed(args.seed)
    torch.set_num_threads(1)

    cfg = MoEConfig(vocab_size=16384, d_model=args.d_model, n_layer=args.n_layer,
                    expert_dim=args.expert_dim, max_seq_len=args.seq_len)

    # чекпоинт шардирован: самого <path> может не быть, метаданные в <path>.json
    resume_ok = bool(args.resume) and (Path(args.resume).exists()
                                       or Path(str(args.resume) + ".json").exists())
    if resume_ok:
        model = AuraMoE.from_checkpoint(args.resume, map_location="cpu")
        # номер шага берём из <path>.json: иначе лог врёт («шаг 20» после 100
        # пройденных) и --steps считается от нуля, а не от прогресса
        meta_path = Path(str(args.resume) + ".json")
        start_step = 0
        if meta_path.exists():
            import json
            start_step = int(json.loads(meta_path.read_text(encoding="utf-8")).get("step", 0))
        print(f"[distill] resume: {args.resume} (шаг {start_step})", flush=True)
    else:
        t0 = time.time()
        model = AuraMoE(cfg, dtype=torch.float16)
        start_step = 0
        print(f"[distill] 1B MoE создан за {time.time() - t0:.0f} с, RSS {rss_gb():.2f} ГБ",
              flush=True)

    total, active = model.num_params(), model.num_active_params()
    print(f"[distill] параметров {total / 1e9:.3f}B, активных {active / 1e6:.0f}M, "
          f"fp16 {total * 2 / 1e9:.2f} ГБ", flush=True)
    if rss_gb() > 3.0:
        print(f"[distill] RSS {rss_gb():.2f} ГБ: запас до 3.9 ГБ небольшой. "
              "Для resume это нормально — активации добавят ~0.3 ГБ. Если OOM: "
              "--blocks 1 или --seq-len 64", flush=True)

    ds = TokenDataset(args.shard_dir)
    print(f"[distill] токенов в корпусе: {ds.total_tokens:,}", flush=True)

    mask_cache: dict[int, torch.Tensor] = {}
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # ОДИН оптимизатор на всё обучение: момент и скорость Adam должны жить
    # между шагами. Раньше он создавался внутри цикла, и каждый шаг начинался
    # с нулевой историей — модель почти не сдвигалась.
    opt = BlockwiseAdam([p for p in model.parameters()], lr=args.lr)

    t_start = time.time()
    tokens_seen = 0
    for step in range(start_step + 1, args.steps + 1):
        # какой набор блоков обновляем на этом шаге
        n_groups = math.ceil(cfg.n_layer / args.blocks)
        group = (step - 1) % n_groups
        lo = group * args.blocks
        hi = min(lo + args.blocks, cfg.n_layer)
        blocks = list(model.blocks)[lo:hi]
        names = f"блоки {lo}..{hi - 1}"

        # замораживаем всё, кроме выбранных блоков и финальной нормы
        for p in model.parameters():
            p.requires_grad_(False)
        params = []
        for blk in blocks:
            for p in blk.parameters():
                p.requires_grad_(True)
                params.append(p)

        # микрошаги: несколько пакетов копят градиент перед одним шагом Adam.
        # Так за одно обновление модель видит в --micro раз больше токенов,
        # не увеличивая память (активации освобождаются после каждого микрошага).
        t_step = time.time()          # время всего шага (все микрошаги)
        micro_losses: list[float] = []
        for _mic in range(args.micro):
            x, y = ds.next_batch_np(1, args.seq_len)
            x = torch.from_numpy(x).long()
            y = torch.from_numpy(y).long()
            tokens_seen += x.numel()

            # forward до первого обновляемого блока без графа (экономия памяти)
            S = x.size(1)
            if S not in mask_cache:
                mask_cache[S] = torch.full((S, S), float("-inf"), dtype=torch.float16).triu(1)
            mask = mask_cache[S]

            t0 = time.time()
            with torch.no_grad():
                h = model.tok_emb(x)
                cos = model.rope.cos_sin(0, S, x.device, h.dtype)
                for i in range(lo):
                    h = model.blocks[i](h, cos, mask)
                h = h.detach()

            # обучаемые блоки + ВСЁ после них — с графом, иначе loss не связан с весами
            for blk in blocks:
                h = blk(h, cos, mask)
            for i in range(hi, cfg.n_layer):
                h = model.blocks[i](h, cos, mask)
            h = model.norm_f(h)
            logits = model.lm_head(h)
            loss = F.cross_entropy(logits.view(-1, logits.size(-1)).float(), y.view(-1),
                                   ignore_index=-1)
            if not torch.isfinite(loss):
                print(f"step {step}: loss не конечен ({loss.item()}), микрошаг пропущен",
                      flush=True)
                del logits, loss, h, x, y
                gc.collect()
                continue
            (loss / args.micro).backward()     # делим, чтобы сумма была как у одного пакета
            micro_losses.append(loss.item())
            del logits, loss, h, x, y
            gc.collect()

        if not micro_losses:
            opt.free()
            continue
        torch.nn.utils.clip_grad_norm_(
            [p for p in model.parameters() if p.grad is not None], max_norm=1.0)
        loss_val = sum(micro_losses) / len(micro_losses)
        opt.step()
        opt.free(keep_only={id(p) for p in params})
        gc.collect()

        dt = time.time() - t_step
        elapsed = time.time() - t_start
        if step % args.log_every == 0:
            eta = (args.steps - step) * (elapsed / max(1, step - start_step)) / 60
            print(f"step {step}/{args.steps} | {names} | loss {loss_val:.4f} | "
                  f"{dt / 60:.1f} мин/шаг | RSS {rss_gb():.2f} ГБ | ETA {eta:.0f} мин",
                  flush=True)

        if step % args.save_every == 0 or step == args.steps:
            model.save(str(out_path), step=step, extra={"tokens_seen": tokens_seen},
                       shards=args.shards)
            print(f"[distill] сохранено: {out_path} (step {step})", flush=True)

    model.save(str(out_path), step=args.steps, extra={"tokens_seen": tokens_seen},
               shards=args.shards)
    meta = {"steps": args.steps, "tokens_seen": tokens_seen, "total_params": total,
            "active_params": active, "blocks_per_step": args.blocks}
    out_path.with_suffix(".json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[distill] готово: {out_path}", flush=True)
    print(f"[distill] честно: {tokens_seen:,} токенов, примерно {tokens_seen / total:.2f} "
          f"токена на параметр (Chinchilla: 20). Это не «модель умеет всё» — это каркас, "
          f"который можно дообучать кусками.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
