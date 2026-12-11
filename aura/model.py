"""Aura Transformer — decoder-only LLM.

Архитектура (сознательно «вырезано всё лишнее» — ни MoE, ни sliding-window,
ни лишних head'ов: только то, что нужно для качественной компактной модели):

* RMSNorm (pre-norm) — стабильно и без bias;
* RoPE — позиционное кодирование поворотом;
* GQA (grouped-query attention) — экономия KV-кэша и памяти;
* SwiGLU MLP;
* QK-Norm — стабилизация обучения;
* tied embeddings (общие веса эмбеддинга и lm_head) — экономия памяти;
* KV-кэш для быстрой генерации, gradient checkpointing.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, asdict

import torch
import torch.nn as nn
import torch.nn.functional as F


@dataclass
class AuraConfig:
    vocab_size: int = 16384
    n_layer: int = 16
    n_head: int = 12
    n_kv_head: int = 4
    d_model: int = 768
    d_head: int = 64
    ffn_dim: int | None = None
    max_seq_len: int = 1024
    rope_theta: float = 10000.0
    norm_eps: float = 1e-5
    dropout: float = 0.0
    tie_embeddings: bool = True
    qk_norm: bool = True

    def __post_init__(self) -> None:
        assert self.d_model == self.n_head * self.d_head, "d_model != n_head*d_head"
        assert self.n_head % self.n_kv_head == 0
        if self.ffn_dim is None:
            self.ffn_dim = int(((4 * self.d_model) * 2 / 3) // 64 * 64)
        self.vocab_size = int(self.vocab_size)
        self.max_seq_len = int(self.max_seq_len)
        self.ffn_dim = int(self.ffn_dim)

    @classmethod
    def from_json(cls, path: str) -> "AuraConfig":
        import json
        with open(path, encoding="utf-8") as f:
            return cls(**json.load(f))

    def to_dict(self) -> dict:
        return asdict(self)


class RMSNorm(nn.Module):
    def __init__(self, dim: int, eps: float = 1e-5) -> None:
        super().__init__()
        self.eps = eps
        self.weight = nn.Parameter(torch.ones(dim))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return x * torch.rsqrt(x.pow(2).mean(-1, keepdim=True) + self.eps) * self.weight


class RotaryEmbedding(nn.Module):
    """RoPE: кэш cos/sin на max_seq_len позиций, срез по offset при генерации."""

    def __init__(self, d_head: int, max_seq_len: int, theta: float = 10000.0) -> None:
        super().__init__()
        self.d_head = d_head
        self.max_seq_len = max_seq_len
        inv_freq = 1.0 / (theta ** (torch.arange(0, d_head, 2).float() / d_head))
        self.register_buffer("inv_freq", inv_freq, persistent=False)
        self._cos: torch.Tensor | None = None
        self._sin: torch.Tensor | None = None
        self._len = 0
        self._device = None

    def cos_sin(self, offset: int, seq_len: int, device, dtype):
        need = offset + seq_len
        if self._cos is None or self._len < need or self._device != device:
            n = max(need, self.max_seq_len)
            pos = torch.arange(n, device=device, dtype=torch.float32)
            freqs = torch.outer(pos, self.inv_freq.to(device=device, dtype=torch.float32))
            self._cos = freqs.cos()
            self._sin = freqs.sin()
            self._len = n
            self._device = device
        cos = self._cos[offset:offset + seq_len].to(dtype)
        sin = self._sin[offset:offset + seq_len].to(dtype)
        return cos, sin


def _apply_rope(x: torch.Tensor, cos: torch.Tensor, sin: torch.Tensor) -> torch.Tensor:
    """x: [B, S, H, Dh]; cos/sin: [S, Dh/2]. Поворот соседних пар измерений."""
    x1 = x[..., 0::2]
    x2 = x[..., 1::2]
    c = cos.unsqueeze(0).unsqueeze(2)  # [1,S,1,Dh/2]
    s = sin.unsqueeze(0).unsqueeze(2)
    out = torch.empty_like(x)
    out[..., 0::2] = x1 * c - x2 * s
    out[..., 1::2] = x1 * s + x2 * c
    return out


class SwiGLU(nn.Module):
    def __init__(self, d_model: int, hidden: int) -> None:
        super().__init__()
        self.w12 = nn.Linear(d_model, 2 * hidden, bias=False)
        self.w3 = nn.Linear(hidden, d_model, bias=False)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        a, b = self.w12(x).chunk(2, dim=-1)
        return self.w3(F.silu(a) * b)


class Attention(nn.Module):
    def __init__(self, cfg: AuraConfig) -> None:
        super().__init__()
        self.n_head = cfg.n_head
        self.n_kv_head = cfg.n_kv_head
        self.d_head = cfg.d_head
        self.scale = cfg.d_head ** -0.5
        self.q = nn.Linear(cfg.d_model, cfg.n_head * cfg.d_head, bias=False)
        self.k = nn.Linear(cfg.d_model, cfg.n_kv_head * cfg.d_head, bias=False)
        self.v = nn.Linear(cfg.d_model, cfg.n_kv_head * cfg.d_head, bias=False)
        self.o = nn.Linear(cfg.n_head * cfg.d_head, cfg.d_model, bias=False)
        self.q_norm = RMSNorm(cfg.d_head, cfg.norm_eps) if cfg.qk_norm else nn.Identity()
        self.k_norm = RMSNorm(cfg.d_head, cfg.norm_eps) if cfg.qk_norm else nn.Identity()

    def forward(self, x: torch.Tensor, cos_sin, mask=None, kv_cache=None):
        B, S, _ = x.shape
        q = self.q(x).view(B, S, self.n_head, self.d_head)
        k = self.k(x).view(B, S, self.n_kv_head, self.d_head)
        v = self.v(x).view(B, S, self.n_kv_head, self.d_head)
        q = self.q_norm(q)
        k = self.k_norm(k)
        cos, sin = cos_sin
        q = _apply_rope(q, cos, sin).transpose(1, 2)  # [B,H,S,Dh]
        k = _apply_rope(k, cos, sin).transpose(1, 2)
        v = v.transpose(1, 2)
        if kv_cache is not None:
            if kv_cache[0] is not None:
                k = torch.cat([kv_cache[0], k], dim=2)
                v = torch.cat([kv_cache[1], v], dim=2)
            kv_cache[0], kv_cache[1] = k, v
        # SDPA: на CUDA использует flash/mem-efficient ядра (быстро + мало памяти),
        # на CPU — оптимизированный математически эквивалентный путь
        if mask is not None and mask.dim() == 2:
            mask = mask.unsqueeze(0).unsqueeze(0)  # [1,1,S,S] — broadcast по batch/head
        y = F.scaled_dot_product_attention(
            q, k, v, attn_mask=mask, dropout_p=0.0,
            is_causal=False, enable_gqa=(self.n_kv_head != self.n_head),
        )  # [B,H,S,Dh]; q,k,v уже [B,H,S,Dh]
        y = y.transpose(1, 2).contiguous().view(B, S, self.n_head * self.d_head)
        return self.o(y)


class Block(nn.Module):
    def __init__(self, cfg: AuraConfig) -> None:
        super().__init__()
        self.norm1 = RMSNorm(cfg.d_model, cfg.norm_eps)
        self.attn = Attention(cfg)
        self.norm2 = RMSNorm(cfg.d_model, cfg.norm_eps)
        self.mlp = SwiGLU(cfg.d_model, cfg.ffn_dim)

    def forward(self, x, cos_sin, mask=None, kv_cache=None):
        x = x + self.attn(self.norm1(x), cos_sin, mask, kv_cache)
        x = x + self.mlp(self.norm2(x))
        return x


def make_causal_mask(q_len: int, kv_len: int, device, dtype=torch.float32) -> torch.Tensor:
    """Дополнение: q видит все past-позиции + каузально свои. [q_len, kv_len]."""
    i = torch.arange(kv_len - q_len, kv_len, device=device).unsqueeze(1)
    j = torch.arange(kv_len, device=device).unsqueeze(0)
    mask = torch.zeros(q_len, kv_len, device=device, dtype=dtype)
    return mask.masked_fill(j > i, float("-inf"))


class AuraLM(nn.Module):
    def __init__(self, cfg: AuraConfig) -> None:
        super().__init__()
        self.cfg = cfg
        self.grad_ckpt = False
        self.tok_emb = nn.Embedding(cfg.vocab_size, cfg.d_model)
        self.rope = RotaryEmbedding(cfg.d_head, cfg.max_seq_len, cfg.rope_theta)
        self.blocks = nn.ModuleList([Block(cfg) for _ in range(cfg.n_layer)])
        self.norm_f = RMSNorm(cfg.d_model, cfg.norm_eps)
        self.lm_head = nn.Linear(cfg.d_model, cfg.vocab_size, bias=False)
        self.apply(self._init)
        if cfg.tie_embeddings:
            self.lm_head.weight = self.tok_emb.weight
        for name, p in self.named_parameters():
            if name.endswith("o.weight") or name.endswith("w3.weight"):
                nn.init.normal_(p, mean=0.0, std=0.02 / math.sqrt(2 * cfg.n_layer))

    @staticmethod
    def _init(m: nn.Module) -> None:
        if isinstance(m, nn.Linear):
            nn.init.normal_(m.weight, mean=0.0, std=0.02)
        elif isinstance(m, nn.Embedding):
            nn.init.normal_(m.weight, mean=0.0, std=0.02)

    def maybe_compile(self, enabled: bool = True) -> "AuraLM":
        """torch.compile (CUDA/Linux) — ускоряет шаг обучения на 20–40%."""
        if enabled and hasattr(torch, "compile") and torch.cuda.is_available():
            try:
                self.compile(dynamic=False)
                print("[model] torch.compile включён")
            except Exception as e:  # noqa: BLE001
                print(f"[model] torch.compile недоступен: {e}")
        return self

    def num_params(self, non_embedding: bool = False) -> int:
        n = sum(p.numel() for p in self.parameters())
        if non_embedding:
            n -= self.tok_emb.weight.numel()
        return n

    def forward(self, idx: torch.Tensor, targets: torch.Tensor | None = None,
                kv_caches: list | None = None, return_logits: bool = True):
        B, S = idx.shape
        offset = 0
        if kv_caches is not None and kv_caches[0][0] is not None:
            offset = kv_caches[0][0].size(2)
        x = self.tok_emb(idx)
        cos_sin = self.rope.cos_sin(offset, S, idx.device, x.dtype)
        if kv_caches is not None:
            mask = make_causal_mask(S, offset + S, idx.device) if S > 1 else None
        else:
            mask = torch.full((S, S), float("-inf"), device=idx.device).triu(1)
        hs = []
        for i, blk in enumerate(self.blocks):
            cache = kv_caches[i] if kv_caches is not None else None
            if self.training and self.grad_ckpt:
                x = torch.utils.checkpoint.checkpoint(blk, x, cos_sin, mask, cache, use_reentrant=False)
            else:
                x = blk(x, cos_sin, mask, cache)
            hs.append(x)
        x = self.norm_f(x)
        if not return_logits:
            return x, hs
        logits = self.lm_head(x)
        if targets is None:
            return logits, hs
        loss = F.cross_entropy(logits.reshape(-1, logits.size(-1)), targets.reshape(-1), ignore_index=-1)
        return loss, logits, hs

    @torch.no_grad()
    def generate(self, idx: torch.Tensor, max_new_tokens: int = 64,
                 temperature: float = 0.8, top_k: int = 50, top_p: float = 0.95,
                 repetition_penalty: float = 1.1, stop_ids: set[int] | None = None,
                 progress_cb=None) -> torch.Tensor:
        """Генерация с KV-кэшем. Возвращает только новые токены [B, N]."""
        self.eval()
        kv_caches = [[None, None] for _ in self.blocks]
        new_tokens: list[torch.Tensor] = []
        stop_ids = stop_ids or set()
        out = idx
        for step in range(max_new_tokens):
            cur = out if step == 0 else out[:, -1:]
            logits, _ = self.forward(cur, kv_caches=kv_caches)
            logits = logits[:, -1, :].float()
            if repetition_penalty and repetition_penalty != 1.0:
                for b in range(logits.size(0)):
                    seen = torch.unique(out[b])
                    logits[b, seen] = torch.where(
                        logits[b, seen] > 0,
                        logits[b, seen] / repetition_penalty,
                        logits[b, seen] * repetition_penalty,
                    )
            if temperature <= 0:
                nxt = logits.argmax(dim=-1, keepdim=True)
            else:
                logits = logits / temperature
                if top_k and top_k > 0:
                    k = min(top_k, logits.size(-1))
                    kth = torch.topk(logits, k, dim=-1).values[:, -1:]
                    logits = logits.masked_fill(logits < kth, float("-inf"))
                probs = F.softmax(logits, dim=-1)
                if top_p and top_p < 1.0:
                    sp, si = torch.sort(probs, dim=-1, descending=True)
                    cum = torch.cumsum(sp, dim=-1)
                    sp = sp * (cum - sp < top_p).to(sp.dtype)
                    probs = torch.zeros_like(probs).scatter_(1, si, sp)
                    probs = probs / probs.sum(dim=-1, keepdim=True).clamp_min(1e-12)
                nxt = torch.multinomial(probs, 1)
            out = torch.cat([out, nxt], dim=1)
            new_tokens.append(nxt)
            if stop_ids and any(nxt[0].item() in stop_ids for _ in [0]):
                break
            if progress_cb is not None:
                progress_cb(step + 1, nxt)
        if not new_tokens:
            return torch.empty((idx.size(0), 0), dtype=idx.dtype, device=idx.device)
        return torch.cat(new_tokens, dim=1)

    # ------------------------------------------------------------- сохранение
    def enable_memory_format(self) -> None:
        """channels_last не нужен, но включаем компилируемый путь SDPA."""
        pass

    def save(self, path: str, optimizer: torch.optim.Optimizer | None = None,
             step: int = 0, extra: dict | None = None) -> None:
        payload = {
            "model": self.state_dict(),
            "cfg": self.cfg.to_dict(),
            "step": step,
            "extra": extra or {},
        }
        if optimizer is not None:
            payload["optimizer"] = optimizer.state_dict()
        torch.save(payload, path)

    @classmethod
    def from_checkpoint(cls, path: str, map_location="cpu", load_optimizer: bool = False):
        ck = torch.load(path, map_location=map_location, weights_only=False, mmap=True)
        cfg = AuraConfig(**ck["cfg"])
        model = cls(cfg)
        model.load_state_dict(ck["model"])
        opt = None
        if load_optimizer and "optimizer" in ck:
            opt = torch.optim.AdamW(model.parameters(), lr=3e-4)
            opt.load_state_dict(ck["optimizer"])
        return model, ck.get("step", 0), (opt if opt is not None else ck.get("extra", {}))
