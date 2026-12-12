"""SFT (supervised fine-tuning): дообучение Aura на диалогах.

Формат данных — JSONL, по одному диалогу на строку:
    {"messages": [{"role": "user", "content": "..."},
                  {"role": "assistant", "content": "..."}]}

Маска лосса: модель учится только на ответах ассистента (маркер <|assistant|>),
вопросы и системный промпт в loss не входят.

Запуск:
    python scripts/sft.py --checkpoint checkpoints/aura_final.pt --data data/sft.jsonl
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import torch  # noqa: E402
import torch.nn.functional as F  # noqa: E402

from aura.model import AuraConfig, AuraLM  # noqa: E402
from aura.tokenizer import BPETokenizer  # noqa: E402
from aura.train import get_device, lr_at, pick_dtype  # noqa: E402

PERSONA = ("Ты Aura — умный русскоязычный ассистент, эксперт по дизайну, разработке и обучению. "
           "Отвечай по делу, структурированно и конкретно.")


def render_dialog(msgs: list[dict], tok: BPETokenizer) -> tuple[list[int], list[int]]:
    """Возвращает (ids, label_ids): labels=-1 для не-ответов."""
    ids: list[int] = []
    labels: list[int] = []
    sys_ids = tok.encode(f"<|system|>{PERSONA}\n", allow_special=True)
    ids += sys_ids
    labels += [-1] * len(sys_ids)
    for m in msgs:
        role = m["role"]
        tag = {"user": "<|user|>", "assistant": "<|assistant|>", "system": "<|system|>"}[role]
        head = tok.encode(tag, allow_special=True)
        body = tok.encode(m["content"] + "<|eos|>\n", allow_special=True)
        ids += head + body
        if role == "assistant":
            labels += [-1] * len(head) + body
        else:
            labels += [-1] * (len(head) + len(body))
    return ids, labels


class SFTDataset:
    def __init__(self, path: str, tok: BPETokenizer, seq_len: int) -> None:
        self.samples = []
        bad = 0
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    bad += 1
                    continue
                msgs = obj.get("messages") or []
                if not msgs or not any(m.get("role") == "assistant" for m in msgs):
                    bad += 1
                    continue
                ids, labels = render_dialog(msgs, tok)
                if len(ids) > seq_len:
                    ids, labels = ids[-seq_len:], labels[-seq_len:]
                if sum(1 for l in labels if l != -1) < 4:
                    continue
                self.samples.append((ids, labels))
        print(f"[sft] примеров: {len(self.samples)}, отброшено: {bad}")
        if not self.samples:
            raise SystemExit("нет данных для SFT — нужен JSONL с messages[]")

    def split_off_val(self, n: int) -> "SFTDataset":
        """Отрезает n примеров в валидационную выборку."""
        val = SFTDataset.__new__(SFTDataset)
        val.samples = self.samples[:n]
        self.samples = self.samples[n:]
        return val

    def batch(self, batch_size: int, pad_id: int) -> tuple[torch.Tensor, torch.Tensor]:
        batch = random.sample(self.samples, min(batch_size, len(self.samples)))
        maxlen = max(len(x[0]) for x in batch)
        X = torch.full((len(batch), maxlen), pad_id, dtype=torch.long)
        Y = torch.full((len(batch), maxlen), -1, dtype=torch.long)
        for i, (ids, labels) in enumerate(batch):
            X[i, :len(ids)] = torch.tensor(ids, dtype=torch.long)
            Y[i, :len(labels)] = torch.tensor(labels, dtype=torch.long)
        return X, Y


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkpoint", required=True)
    ap.add_argument("--data", required=True, help="JSONL с диалогами")
    ap.add_argument("--tokenizer", default=str(ROOT / "checkpoints" / "tokenizer.json"))
    ap.add_argument("--out", default=str(ROOT / "checkpoints" / "aura_sft.pt"))
    ap.add_argument("--steps", type=int, default=800)
    ap.add_argument("--batch", type=int, default=4)
    ap.add_argument("--seq-len", type=int, default=1024)
    ap.add_argument("--lr", type=float, default=5e-5)
    ap.add_argument("--warmup", type=int, default=50)
    ap.add_argument("--log-every", type=int, default=10)
    ap.add_argument("--grad-accum", type=int, default=4)
    ap.add_argument("--epochs-steps", type=int, default=None)
    ap.add_argument("--val-frac", type=float, default=0.1, help="доля валидации")
    args = ap.parse_args()

    ck = torch.load(args.checkpoint, map_location="cpu", weights_only=False)
    cfg = AuraConfig(**ck["cfg"])
    model = AuraLM(cfg)
    model.load_state_dict(ck["model"])
    tok = BPETokenizer.load(args.tokenizer)
    device = get_device()
    ac_dtype, scaler_need = pick_dtype(device)
    model.to(device)
    model.train()
    model.grad_ckpt = False

    seq_len = min(args.seq_len, cfg.max_seq_len)
    if seq_len != args.seq_len:
        print(f"[sft] seq-len урезан до max_seq_len модели: {seq_len}")
    ds = SFTDataset(args.data, tok, seq_len)
    n_val = max(16, int(len(ds.samples) * args.val_frac))
    val = ds.split_off_val(n_val) if args.val_frac > 0 else None
    if val is not None:
        print(f"[sft] train {len(ds.samples)} / val {len(val.samples)}")
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, betas=(0.9, 0.95), weight_decay=0.01)
    scaler = torch.amp.GradScaler("cuda", enabled=scaler_need)
    pad_id = tok.special_ids["<|eos|>"]

    def ce_step(x: torch.Tensor, y: torch.Tensor) -> torch.Tensor:
        """Правильный каузальный лосс: logits[:, :-1] против labels[:, 1:]."""
        logits, _ = model(x)
        return F.cross_entropy(logits[:, :-1].reshape(-1, logits.size(-1)),
                               y[:, 1:].reshape(-1), ignore_index=-1)

    @torch.no_grad()
    def evaluate() -> float:
        if val is None:
            return float("nan")
        model.eval()
        losses = []
        for _ in range(min(8, len(val.samples))):
            x, y = val.batch(args.batch, pad_id)
            x, y = x.to(device), y.to(device)
            losses.append(ce_step(x, y).item())
        model.train()
        return sum(losses) / len(losses)

    t0 = time.time()
    best_val = float("inf")
    bad_evals = 0
    for step in range(1, args.steps + 1):
        lr = lr_at(step, args.warmup, args.steps, args.lr, args.lr * 0.1)
        for g in opt.param_groups:
            g["lr"] = lr
        opt.zero_grad(set_to_none=True)
        losses = []
        for _ in range(args.grad_accum):
            x, y = ds.batch(args.batch, pad_id)
            x, y = x.to(device), y.to(device)
            with torch.autocast(device_type=device.type, dtype=ac_dtype, enabled=device.type == "cuda"):
                loss = ce_step(x, y) / args.grad_accum
            if scaler_need:
                scaler.scale(loss).backward()
            else:
                loss.backward()
            losses.append(loss.item() * args.grad_accum)
        if scaler_need:
            scaler.unscale_(opt)
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        if scaler_need:
            scaler.step(opt)
            scaler.update()
        else:
            opt.step()
        if step % args.log_every == 0:
            v = evaluate()
            if v < best_val - 1e-4:
                bad_evals = 0
            else:
                bad_evals += 1
            if bad_evals >= 6:
                print(f"[sft] early stop: val не улучшается 6 оценок (best {best_val:.4f})", flush=True)
                break
            msg = (f"sft step {step}/{args.steps} | loss {sum(losses) / len(losses):.4f} | "
                   f"lr {lr:.2e} | {time.time() - t0:.0f}s")
            if v == v:  # not NaN
                msg += f" | val {v:.4f}"
                if v < best_val:
                    best_val = v
                    model.save(args.out, step=step, extra={"type": "sft", "base": args.checkpoint})
                    msg += " *"
            print(msg, flush=True)

    # финальное сохранение — только если не хуже лучшего (иначе оставляем best)
    final_val = evaluate()
    if final_val <= best_val:
        model.save(args.out, step=args.steps, extra={"type": "sft", "base": args.checkpoint})
        print(f"[sft] финальная модель сохранена (val {final_val:.4f})")
    else:
        print(f"[sft] оставлен лучший чекпоинт (val {best_val:.4f} < final {final_val:.4f})")
    print(f"[sft] сохранено: {args.out}")
    print("Проверка ответа:")
    model.eval()
    ids = tok.encode(f"<|system|>{PERSONA}\n<|user|>Что такое дизайн-система?\n<|assistant|>",
                     allow_special=True)[-cfg.max_seq_len:]
    with torch.no_grad():
        out = model.generate(torch.tensor([ids], device=device), max_new_tokens=80, temperature=0.7,
                             stop_ids={tok.special_ids["<|eos|>"]})
    print(tok.decode(out[0].tolist())[:500])
    return 0


if __name__ == "__main__":
    sys.exit(main())
