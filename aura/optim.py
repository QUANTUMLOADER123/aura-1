"""8-bit AdamW: состояния оптимизатора в uint8 (блочное квантование).

Экономия памяти: вместо 8 байт на параметр (fp32 m и v) — ~2 байта,
то есть в 4 раза меньше. Это позволяет обучать модели 250M на 6 ГБ VRAM
даже без bitsandbytes (чистый PyTorch, работает и на CPU, и на CUDA).

Алгоритм (по мотивам bnb/min8bit):
1. Состояния m, v хранятся как uint8-блоки по 256 значений + scale на блок.
2. На шаге обновления блок деквантуется в float32, выполняется обычный
   AdamW-шаг, затем результат квантуется обратно.
"""
from __future__ import annotations

import torch
from torch.optim import Optimizer


class AdamW8bit(Optimizer):
    """AdamW с 8-битными состояниями первого и второго моментов."""

    BLOCK = 256

    def __init__(self, params, lr=1e-3, betas=(0.9, 0.999), eps=1e-8,
                 weight_decay=0.01, block: int = 2048) -> None:
        if lr < 0.0:
            raise ValueError(f"неверный lr: {lr}")
        self.BLOCK = block
        defaults = dict(lr=lr, betas=betas, eps=eps, weight_decay=weight_decay)
        super().__init__(params, defaults)

    # ------------------------------------------------------------ квантование
    @staticmethod
    def _quantize(t: torch.Tensor, block: int) -> tuple[torch.Tensor, torch.Tensor]:
        """t (float32) -> (uint8 codes, fp32 scales)."""
        flat = t.reshape(-1)
        n = flat.numel()
        nb = (n + block - 1) // block
        pad = nb * block - n
        if pad:
            flat = torch.cat([flat, torch.zeros(pad, device=flat.device, dtype=flat.dtype)])
        blocks = flat.view(nb, block)
        absmax = blocks.abs().amax(dim=1).clamp_min(1e-12)
        scales = absmax / 127.0
        codes = (blocks / scales.unsqueeze(1)).round().clamp(-127, 127).to(torch.int8)
        return codes.view(torch.uint8), scales

    def _dequantize(self, codes: torch.Tensor, scales: torch.Tensor,
                    numel: int, dtype=torch.float32) -> torch.Tensor:
        nb = scales.numel()
        blocks = codes.view(nb, self.BLOCK).view(torch.int8).to(dtype) * scales.unsqueeze(1).to(dtype)
        return blocks.reshape(-1)[:numel]

    # ------------------------------------------------------------ шаг
    @torch.no_grad()
    def step(self, closure=None):
        loss = None
        if closure is not None:
            with torch.enable_grad():
                loss = closure()
        for group in self.param_groups:
            lr = group["lr"]
            beta1, beta2 = group["betas"]
            eps = group["eps"]
            wd = group["weight_decay"]
            for p in group["params"]:
                if p.grad is None:
                    continue
                g = p.grad
                if g.is_sparse:
                    raise RuntimeError("AdamW8bit не поддерживает разреженные градиенты")
                state = self.state[p]
                if "m_codes" not in state:
                    state["step"] = 0
                    state["m_codes"], state["m_scales"] = self._quantize(torch.zeros_like(g), self.BLOCK)
                    state["v_codes"], state["v_scales"] = self._quantize(torch.zeros_like(g), self.BLOCK)
                state["step"] += 1
                step = state["step"]
                numel = g.numel()
                m = self._dequantize(state["m_codes"], state["m_scales"], numel, torch.float32).view_as(g)
                v_sqrt = self._dequantize(state["v_codes"], state["v_scales"], numel, torch.float32).view_as(g)
                v = v_sqrt * v_sqrt
                gf = g.float()
                m.mul_(beta1).add_(gf, alpha=1 - beta1)
                v.mul_(beta2).addcmul_(gf, gf, value=1 - beta2)
                m_hat = m / (1 - beta1 ** step)
                v_hat = v / (1 - beta2 ** step)
                if wd:
                    p.data.mul_(1 - lr * wd)
                p.data.addcdiv_(m_hat, v_hat.sqrt().add_(eps), value=-lr)
                state["m_codes"], state["m_scales"] = self._quantize(m, self.BLOCK)
                state["v_codes"], state["v_scales"] = self._quantize(torch.sqrt(v.clamp_min(0)), self.BLOCK)
        return loss

    def state_bytes(self) -> int:
        """Сколько байт занимают состояния (для отчёта)."""
        total = 0
        for group in self.param_groups:
            for p in group["params"]:
                st = self.state.get(p, {})
                for k in ("m_codes", "m_scales", "v_codes", "v_scales"):
                    if k in st:
                        total += st[k].numel() * st[k].element_size()
        return total


def build_optimizer(model, lr: float, weight_decay: float, betas=(0.9, 0.95),
                    kind: str = "adamw8bit"):
    decay, no_decay = [], []
    for n, p in model.named_parameters():
        if not p.requires_grad:
            continue
        (decay if p.dim() >= 2 else no_decay).append(p)
    groups = [
        {"params": decay, "weight_decay": weight_decay},
        {"params": no_decay, "weight_decay": 0.0},
    ]
    if kind == "adamw8bit":
        return AdamW8bit(groups, lr=lr, betas=betas)
    return torch.optim.AdamW(groups, lr=lr, betas=betas, eps=1e-8)
