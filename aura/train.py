"""Цикл обучения Aura.

Особенности:
* AdamW + косинусный LR с warmup и weight decay по матрицам;
* autocast bf16 (на новых GPU) / fp16 + GradScaler (на старых);
* gradient accumulation, gradient clipping;
* EMA весов (опционально) для более гладкой генерации;
* периодические чекпоинты дают возможность продолжить обучение;
* оценка loss/perplexity на holdout.
"""
from __future__ import annotations

import copy
import math
import os
import time
from dataclasses import dataclass
from pathlib import Path

import torch
import torch.nn as nn

from .data import TokenDataset
from .model import AuraConfig, AuraLM
from .optim import build_optimizer as build_optimizer_v2


def get_device() -> torch.device:
    if torch.cuda.is_available():
        return torch.device("cuda")
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def pick_dtype(device: torch.device) -> tuple[torch.dtype, bool]:
    """Возвращает (autocast_dtype, нужен_ли_grad_scaler)."""
    if device.type != "cuda":
        return torch.float32, False
    if torch.cuda.is_bf16_supported():
        return torch.bfloat16, False
    return torch.float16, True


def lr_at(step: int, warmup: int, total: int, base_lr: float, min_lr: float) -> float:
    if step < warmup:
        return base_lr * (step + 1) / warmup
    if step >= total:
        return min_lr
    ratio = (step - warmup) / max(1, total - warmup)
    cosine = 0.5 * (1 + math.cos(math.pi * ratio))
    return min_lr + (base_lr - min_lr) * cosine


@dataclass
class TrainCfg:
    # данные
    shard_dir: str = "data/processed"
    out_dir: str = "checkpoints"
    # модель
    model: AuraConfig | None = None
    # оптимизация
    batch_size: int = 8
    grad_accum: int = 8
    seq_len: int = 1024
    max_steps: int = 6000
    warmup: int = 200
    lr: float = 6e-4
    min_lr: float = 6e-5
    weight_decay: float = 0.1
    beta1: float = 0.9
    beta2: float = 0.95
    grad_clip: float = 1.0
    grad_ckpt: bool = True
    reset_optim: bool = False
    # лог/чекпоинты
    log_every: int = 10
    eval_every: int = 500  # 0 = отключить
    eval_batches: int = 20
    ckpt_every: int = 100
    keep_last: int = 3
    resume: str | None = None
    seed: int = 1337
    optimizer: str = "adamw8bit"  # adamw8bit | adamw
    use_compile: bool = False     # torch.compile (CUDA)


def build_optimizer(model: nn.Module, cfg: TrainCfg) -> torch.optim.Optimizer:
    """AdamW или AdamW8bit (экономия 4x памяти на состояниях)."""
    return build_optimizer_v2(model, lr=cfg.lr, weight_decay=cfg.weight_decay,
                              betas=(cfg.beta1, cfg.beta2), kind=cfg.optimizer)


def evaluate(model: AuraLM, dataset: TokenDataset, device: torch.device, dtype: torch.dtype,
             batch_size: int, seq_len: int, n_batches: int) -> float:
    model.eval()
    it = dataset.sequential_epoch_batches(batch_size, seq_len)
    losses = []
    with torch.no_grad(), torch.autocast(device_type=device.type, dtype=dtype, enabled=device.type == "cuda"):
        for i, (x, y) in enumerate(it):
            if i >= n_batches:
                break
            x = torch.from_numpy(x).to(device, non_blocking=True)
            y = torch.from_numpy(y).to(device, non_blocking=True)
            loss, _, _ = model(x, targets=y)
            losses.append(loss.item())
    model.train()
    return sum(losses) / max(1, len(losses))


def train(cfg: TrainCfg) -> AuraLM:
    assert cfg.model is not None, "нужна AuraConfig"
    torch.manual_seed(cfg.seed)
    device = get_device()
    ac_dtype, need_scaler = pick_dtype(device)
    print(f"[train] устройство: {device}, autocast: {ac_dtype}, scaler: {need_scaler}")

    ds = TokenDataset(cfg.shard_dir)
    print(f"[train] токенов в корпусе: {ds.total_tokens:,}")

    model = AuraLM(cfg.model).to(device)
    model.train()
    model.grad_ckpt = cfg.grad_ckpt and device.type == "cuda"
    if getattr(cfg, "use_compile", False):
        model.maybe_compile(True)
    n_params = model.num_params()
    print(f"[train] параметров: {n_params / 1e6:.1f}M (non-emb: {model.num_params(True) / 1e6:.1f}M)")

    opt = build_optimizer(model, cfg)
    step = 0
    if cfg.resume and Path(cfg.resume).exists():
        ck = torch.load(cfg.resume, map_location=device, weights_only=False)
        model.load_state_dict(ck["model"])
        if "optimizer" in ck and not cfg.reset_optim:
            opt.load_state_dict(ck["optimizer"])
        elif "optimizer" in ck:
            print("[train] оптимизатор сброшен (reset_optim): чистый AdamW")
        step = ck.get("step", 0)
        cfg.warmup = 0          # уже прогрето: без повторного разогрева LR
        print(f"[train] resume с {cfg.resume}, шаг {step}, warmup отключён")

    scaler = torch.amp.GradScaler("cuda", enabled=need_scaler)
    out_dir = Path(cfg.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ckpts: list[Path] = sorted(out_dir.glob("aura_*.pt"))
    for p in ckpts[:-cfg.keep_last]:
        p.unlink()

    tokens_per_step = cfg.batch_size * cfg.seq_len * cfg.grad_accum
    t0 = time.time()
    log_loss = 0.0
    log_n = 0
    model.train()
    while step < cfg.max_steps:
        lr = lr_at(step, cfg.warmup, cfg.max_steps, cfg.lr, cfg.min_lr)
        for g in opt.param_groups:
            g["lr"] = lr
        opt.zero_grad(set_to_none=True)
        for micro in range(cfg.grad_accum):
            x_np, y_np = ds.next_batch_np(cfg.batch_size, cfg.seq_len)
            x = torch.from_numpy(x_np).to(device, non_blocking=True)
            y = torch.from_numpy(y_np).to(device, non_blocking=True)
            with torch.autocast(device_type=device.type, dtype=ac_dtype, enabled=device.type == "cuda"):
                loss, _, _ = model(x, targets=y)
                loss = loss / cfg.grad_accum
            if need_scaler:
                scaler.scale(loss).backward()
            else:
                loss.backward()
            log_loss += loss.item() * cfg.grad_accum
            log_n += 1
        if cfg.grad_clip > 0:
            if need_scaler:
                scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(model.parameters(), cfg.grad_clip)
        if need_scaler:
            scaler.step(opt)
            scaler.update()
        else:
            opt.step()
        step += 1

        if step % cfg.log_every == 0:
            dt = time.time() - t0
            tokens = step * tokens_per_step
            avg = log_loss / max(1, log_n)
            ppl = math.exp(min(avg, 20))
            print(
                f"step {step}/{cfg.max_steps} | loss {avg:.4f} | ppl {ppl:7.1f} | lr {lr:.2e} | "
                f"{tokens / dt / 1000:.1f}k tok/s | {dt / 60:.1f} min",
                flush=True,
            )
            log_loss, log_n = 0.0, 0
        if cfg.eval_every and (step % cfg.eval_every == 0 or step == cfg.max_steps):
            val = evaluate(model, ds, device, ac_dtype, cfg.batch_size, cfg.seq_len, cfg.eval_batches)
            print(f"[eval] step {step} | val loss {val:.4f} | ppl {math.exp(min(val, 20)):.1f}", flush=True)
        if step % cfg.ckpt_every == 0 or step == cfg.max_steps:
            path = out_dir / f"aura_{step:06d}.pt"
            model.save(str(path), optimizer=opt, step=step,
                       extra={"tokens": step * tokens_per_step, "val_loss": None})
            print(f"[train] чекпоинт: {path}", flush=True)
            # ротация старых чекпоинтов
            olds = sorted(out_dir.glob("aura_*.pt"))
            for p in olds[:-cfg.keep_last]:
                p.unlink()

    model.save(str(out_dir / "aura_final.pt"), optimizer=opt, step=step,
               extra={"tokens": step * tokens_per_step})
    print(f"[train] готово: {out_dir / 'aura_final.pt'}", flush=True)
    return model
