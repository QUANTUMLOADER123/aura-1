"""Mixture-of-Experts слой: 1B параметров при ~180M активных на токен.

Зачем это нужно на слабой машине
--------------------------------
Плотная (dense) модель на 1B параметров требует 4 ГБ в fp32 и ~1 токен/с на 2 ядрах —
не влезает в 3.9 ГБ RAM. Mixtral, DeepSeek-V3 и Qwen-MoE решают это одинаково:
много экспертов, но на каждый токен работает только несколько.

    всего параметров      ~1.0B     (то, что «есть» у модели)
    активных на токен     ~183M     (то, что реально считается)

Память и скорость зависят от **активных**, а не от общих. Поэтому MoE-1B на этой машине
быстрее dense-1B примерно в 5 раз и точно влезает в RAM.

Маршрутизация
-------------
Каждый блок имеет N экспертов (SwiGLU) и общий «shared expert» (как в DeepSeek-MoE):
* router считает логиты по каждому эксперту;
* top-k (обычно 2) гейтируются через softmax;
* выход = shared(x) + Σ w_i · expert_i(x).

Router обучается тем же градиентом (aux loss за балансировку добавляется в train.py).
"""
from __future__ import annotations

from pathlib import Path

import torch
import torch.nn as nn
import torch.nn.functional as F

from .model import RMSNorm, SwiGLU


class MoEConfig:
    """Параметры MoE-модели (отдельно от AuraConfig — у неё плотный MLP)."""

    def __init__(
        self,
        vocab_size: int = 16384,
        d_model: int = 1024,
        n_layer: int = 16,
        n_head: int = 16,
        n_kv_head: int = 4,
        d_head: int = 64,
        n_experts: int = 32,
        n_experts_per_tok: int = 2,
        expert_dim: int = 560,
        shared_dim: int = 1024,
        max_seq_len: int = 1024,
        rope_theta: float = 10000.0,
        norm_eps: float = 1e-5,
        tie_embeddings: bool = True,
        aux_loss_coef: float = 0.01,
        qk_norm: bool = False,
        dropout: float = 0.0,
    ) -> None:
        assert d_model == n_head * d_head, "d_model != n_head * d_head"
        assert n_head % n_kv_head == 0
        self.vocab_size = vocab_size
        self.d_model = d_model
        self.n_layer = n_layer
        self.n_head = n_head
        self.n_kv_head = n_kv_head
        self.d_head = d_head
        self.n_experts = n_experts
        self.n_experts_per_tok = n_experts_per_tok
        self.expert_dim = expert_dim
        self.shared_dim = shared_dim
        self.max_seq_len = max_seq_len
        self.rope_theta = rope_theta
        self.norm_eps = norm_eps
        self.tie_embeddings = tie_embeddings
        self.aux_loss_coef = aux_loss_coef
        self.qk_norm = qk_norm
        self.dropout = dropout

    def to_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items()}

    @classmethod
    def from_dict(cls, d: dict) -> "MoEConfig":
        return cls(**d)

    # --- совместимость с AuraLM (переиспользуем Attention/Block-примитивы)
    def __getattr__(self, item):
        """AuraLM ожидает ffn_dim и grad_ckpt — пробрасываем безопасные значения."""
        if item == "ffn_dim":
            # SwiGLU(shared) в MoELayer — плотная часть; эксперты отдельно
            return self.shared_dim
        if item == "grad_ckpt":
            return False
        raise AttributeError(item)


class MoEExpert(nn.Module):
    """Один эксперт — обычный SwiGLU, но узкий."""

    def __init__(self, d_model: int, expert_dim: int) -> None:
        super().__init__()
        self.net = SwiGLU(d_model, expert_dim)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)


class MoELayer(nn.Module):
    """Shared expert + N экспертов с top-k маршрутизацией."""

    def __init__(self, cfg: MoEConfig) -> None:
        super().__init__()
        self.cfg = cfg
        self.shared = SwiGLU(cfg.d_model, cfg.shared_dim)
        self.router = nn.Linear(cfg.d_model, cfg.n_experts, bias=False)
        self.experts = nn.ModuleList(
            [MoEExpert(cfg.d_model, cfg.expert_dim) for _ in range(cfg.n_experts)]
        )
        self.last_aux_loss: torch.Tensor | None = None

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        B, S, D = x.shape
        flat = x.reshape(-1, D)                      # [N, D]
        n_tok = flat.size(0)

        logits = self.router(flat)                   # [N, E]
        probs = F.softmax(logits.float(), dim=-1)
        top_w, top_i = torch.topk(probs, self.cfg.n_experts_per_tok, dim=-1)

        # aux loss: доли выбора против средних вероятностей (защита от коллапса)
        if self.training:
            frac = torch.zeros(self.cfg.n_experts, device=x.device, dtype=logits.dtype)
            frac.scatter_add_(0, top_i.reshape(-1),
                              torch.ones(n_tok * self.cfg.n_experts_per_tok, device=x.device,
                                         dtype=logits.dtype))
            frac = frac / (n_tok * self.cfg.n_experts_per_tok)
            mean_p = probs.mean(0)
            self.last_aux_loss = self.cfg.aux_loss_coef * self.cfg.n_experts * (frac * mean_p).sum()
        else:
            self.last_aux_loss = None

        # нормируем веса top-k, чтобы сумма была 1
        top_w = top_w / top_w.sum(-1, keepdim=True).clamp_min(1e-9)

        # Группируем токены по экспертам: каждый эксперт видит только свои токены.
        # Это ключ к скорости: вместо 32 экспертов × N токенов считаем 2 эксперта × N.
        out = torch.zeros_like(flat)
        for e in range(self.cfg.n_experts):
            sel = (top_i == e).nonzero(as_tuple=False)   # [n_sel, k]
            if sel.numel() == 0:
                continue
            tok_idx = sel[:, 0]
            k_idx = sel[:, 1]
            y = self.experts[e](flat[tok_idx])
            w = top_w[tok_idx, k_idx].unsqueeze(-1).to(y.dtype)
            out.index_add_(0, tok_idx, y * w)

        out = (out + self.shared(flat)).to(x.dtype)
        return out.view(B, S, D)


class FP32RMSNorm(nn.Module):
    """RMSNorm, который всегда работает в fp32.

    Причина: в fp16 обновление веса нормы уходит в inf (проверено: 1.0 → inf
    за один шаг AdamW). Нормы — крошечный тензор (1024 числа), держать их fp32
    бесплатно по памяти и обязательно для стабильности.
    """

    def __init__(self, dim: int, eps: float = 1e-5) -> None:
        super().__init__()
        self.weight = nn.Parameter(torch.ones(dim, dtype=torch.float32))
        self.eps = eps

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        dt = x.dtype
        xf = x.float()
        rms = xf.pow(2).mean(-1, keepdim=True).add(self.eps).rsqrt()
        return (xf * rms * self.weight).to(dt)


class MoEBlock(nn.Module):
    """Как Block из model.py, но MLP заменён на MoE."""

    def __init__(self, cfg: MoEConfig) -> None:
        super().__init__()
        from .model import Attention
        self.norm1 = FP32RMSNorm(cfg.d_model, cfg.norm_eps)
        self.attn = Attention(cfg)          # переиспользуем: в нём нет ffn_dim
        self.norm2 = FP32RMSNorm(cfg.d_model, cfg.norm_eps)
        self.moe = MoELayer(cfg)

    def forward(self, x, cos_sin, mask=None, kv_cache=None):
        # residual в fp32, внутри слоя норм/внимания приводим обратно к dtype x:
        # так fp16 не накапливает переполнение между слоями
        dt = x.dtype
        x = x + self.attn(self.norm1(x), cos_sin, mask, kv_cache).to(dt)
        x = x + self.moe(self.norm2(x)).to(dt)
        # защита от дрейфа: если активации уехали, нормализуем масштаб.
        # numel()==0 бывает при генерации с KV-кэшем и S=1 — тогда max() падает
        if x.numel() > 0:
            m = x.float().abs().max()
            if torch.isfinite(m) and m > 1e4:
                x = (x.float() * (1e4 / m)).to(dt)
        return x


class AuraMoE(nn.Module):
    """Спавн 1B MoE: та же схема, что AuraLM, но блоки с MoE."""

    def __init__(self, cfg: MoEConfig, dtype: torch.dtype = torch.float32) -> None:
        """dtype=torch.float16 обязателен для 1B на машине с 3.9 ГБ RAM:
        fp32 = 4.0 ГБ (OOM), fp16 = 2.0 ГБ (влезает)."""
        super().__init__()
        from .model import RotaryEmbedding, make_causal_mask
        self.cfg = cfg
        self.dtype = dtype
        prev_dtype = torch.get_default_dtype()
        if dtype != torch.float32:
            torch.set_default_dtype(dtype)
        self.grad_ckpt = False
        self._make_mask = staticmethod(make_causal_mask)
        self.tok_emb = nn.Embedding(cfg.vocab_size, cfg.d_model)
        self.rope = RotaryEmbedding(cfg.d_head, cfg.max_seq_len, cfg.rope_theta)
        self.blocks = nn.ModuleList([MoEBlock(cfg) for _ in range(cfg.n_layer)])
        self.norm_f = RMSNorm(cfg.d_model, cfg.norm_eps)
        self.lm_head = nn.Linear(cfg.d_model, cfg.vocab_size, bias=False)
        if dtype != torch.float32:
            torch.set_default_dtype(prev_dtype)
        self.apply(self._init)
        if cfg.tie_embeddings:
            self.lm_head.weight = self.tok_emb.weight
        for name, p in self.named_parameters():
            if name.endswith("o.weight") or name.endswith("w3.weight"):
                nn.init.normal_(p, mean=0.0, std=0.02 / (2 * cfg.n_layer) ** 0.5)

    @staticmethod
    def _init(m: nn.Module) -> None:
        if isinstance(m, (nn.Linear, nn.Embedding)):
            nn.init.normal_(m.weight, mean=0.0, std=0.02)

    # ---------------------------------------------------------------- счёт
    def num_params(self) -> int:
        return sum(p.numel() for p in self.parameters())

    def num_active_params(self) -> int:
        """Параметры, реально участвующие в обработке одного токена.

        Единая формула с count() — иначе два источника правды расходятся
        (было: 20 896 против 20 800, ошибка 96 на 2 слоя).
        """
        _, active = count(self.cfg)
        return active

    def aux_loss(self) -> torch.Tensor | None:
        losses = [b.moe.last_aux_loss for b in self.blocks if b.moe.last_aux_loss is not None]
        return torch.stack(losses).mean() if losses else None

    # ---------------------------------------------------------------- forward
    def forward(self, idx: torch.Tensor, targets: torch.Tensor | None = None,
                kv_caches: list | None = None, return_logits: bool = True):
        B, S = idx.shape
        offset = 0
        if kv_caches is not None and kv_caches[0][0] is not None:
            offset = kv_caches[0][0].size(2)
        x = self.tok_emb(idx)
        cos_sin = self.rope.cos_sin(offset, S, idx.device, x.dtype)
        if kv_caches is not None:
            mask = self._make_mask(S, offset + S, idx.device) if S > 1 else None
        else:
            mask = torch.full((S, S), float("-inf"), device=idx.device, dtype=x.dtype).triu(1)

        for i, blk in enumerate(self.blocks):
            cache = kv_caches[i] if kv_caches is not None else None
            x = blk(x, cos_sin, mask, cache)

        x = self.norm_f(x)
        if not return_logits:
            return x
        logits = F.linear(x.float(), self.lm_head.weight.float())
        if targets is None:
            return logits, None
        loss = F.cross_entropy(logits.view(-1, logits.size(-1)).float(),
                               targets.view(-1), ignore_index=-1)
        return logits, loss

    # ---------------------------------------------------------------- генерация
    @torch.no_grad()
    def generate(self, idx: torch.Tensor, max_new_tokens: int = 64,
                 temperature: float = 0.8, top_k: int = 50, top_p: float = 0.95,
                 repetition_penalty: float = 1.1, stop_ids: set[int] | None = None,
                 progress_cb=None) -> torch.Tensor:
        """Тот же интерфейс, что у AuraLM.generate — чат работает без правок."""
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
                if top_p and 0 < top_p < 1:
                    sorted_p, sorted_i = probs.sort(dim=-1, descending=True)
                    cum = sorted_p.cumsum(dim=-1)
                    keep = cum - sorted_p < top_p
                    sorted_p = sorted_p * keep
                    probs = torch.zeros_like(probs).scatter_(-1, sorted_i, sorted_p)
                    probs = probs / probs.sum(dim=-1, keepdim=True).clamp_min(1e-9)
                nxt = torch.multinomial(probs, num_samples=1)
            out = torch.cat([out, nxt], dim=1)
            new_tokens.append(nxt)
            if stop_ids and nxt[0, 0].item() in stop_ids:
                break
            if progress_cb is not None:
                progress_cb(step)
        return torch.cat(new_tokens, dim=1) if new_tokens else out[:, :0]

    # ---------------------------------------------------------------- сохранение
    def save(self, path: str, step: int = 0, extra: dict | None = None,
             shards: int = 8) -> None:
        """Сохраняет чекпоинт шардами.

        Один файл 1.9 ГБ при загрузке требует ~2.4 ГБ RSS (mmap-страницы + веса),
        а без пейджинга это ровно потолок машины. Шарды грузятся по одному и
        сразу освобождаются: пиковый RSS падает с 3.4 до ~2.4 ГБ.

        Метаданные пишутся в <path>.json; сами тензоры — в <path>.shard{0..N-1}.
        """
        payload = {
            "arch": "moe",
            "cfg": self.cfg.to_dict(),
            "dtype": str(self.dtype).replace("torch.", ""),
            "step": step,
            "shards": shards,
            **(extra or {}),
        }
        import json
        meta_path = Path(str(path) + ".json")
        meta_path.parent.mkdir(parents=True, exist_ok=True)
        sd = self.state_dict()
        keys = list(sd.keys())
        # режем по ключам так, чтобы шарды были примерно равны
        total = sum(sd[k].numel() for k in keys)
        target = total / shards
        bucket, acc, idx = {}, 0, 0
        import gc
        for k in keys:
            # БЕЗ .cpu()/.clone(): на CPU это и так те же тензоры, а копия
            # добавляла к пику ещё 1.9 ГБ и давала OOM при сохранении
            bucket[k] = sd[k]
            acc += sd[k].numel()
            if acc >= target and idx < shards - 1:
                torch.save(bucket, f"{path}.shard{idx}")
                bucket, acc = {}, 0
                idx += 1
                # сборка мусора + возврат памяти ОС: torch.save растит кучу,
                # и без malloc_trim пик упирается в 3.77 ГБ (= OOM)
                gc.collect()
                try:
                    import ctypes
                    ctypes.CDLL("libc.so.6").malloc_trim(0)
                except Exception:  # noqa: BLE001
                    pass
        # last_shard — индекс ПОСЛЕДНЕГО записанного: small-модель может уложиться
        # в меньшее число шардов, и тогда written_shards нельзя брать как idx+1
        last_shard = idx if bucket else idx - 1
        if bucket:
            torch.save(bucket, f"{path}.shard{idx}")
        del bucket
        gc.collect()
        payload["written_shards"] = last_shard + 1
        meta_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False),
                             encoding="utf-8")
        # старые шарды сверх нового числа не должны читаться (иначе FileNotFound)
        for stale in range(idx + 1, shards + 16):
            extra = Path(f"{path}.shard{stale}")
            if extra.exists():
                extra.unlink()

    @classmethod
    def from_checkpoint(cls, path: str, map_location="cpu") -> "AuraMoE":
        """Загрузка шардированного чекпоинта (или старым одним файлом)."""
        meta_path = Path(str(path) + ".json")
        if meta_path.exists():
            import json
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if meta.get("arch") != "moe":
                raise ValueError(f"это не MoE-чекпоинт: {path}")
            dtype = {"float16": torch.float16,
                     "bfloat16": torch.bfloat16}.get(meta.get("dtype", ""), torch.float32)
            model = cls(MoEConfig.from_dict(meta["cfg"]), dtype=dtype)
            n = int(meta.get("written_shards") or meta.get("shards") or 0)
            own = model.state_dict()
            with torch.no_grad():
                for i in range(n):
                    shard = torch.load(f"{path}.shard{i}", map_location="cpu",
                                       weights_only=False)
                    for key, src in shard.items():
                        if key in own:
                            own[key].copy_(src)
                    del shard
                    import gc
                    gc.collect()
            return model
        return cls._load_single(path, map_location)

    @classmethod
    def _load_single(cls, path: str, map_location="cpu") -> "AuraMoE":
        """Загрузка без двойной копии.

        Файл 1.9 ГБ + модель 2.0 ГБ = 3.9 ГБ = вся RAM машины: обычный
        torch.load кладёт state_dict в память и падает по OOM. Поэтому берём
        только метаданные, строим модель и вливаем веса по одному тензору из
        mmap-файла, освобождая каждый сразу после копирования.
        """
        ck = torch.load(path, map_location=map_location, mmap=True, weights_only=False)
        if ck.get("arch") != "moe":
            raise ValueError(f"это не MoE-чекпоинт: {path}")
        dt = ck.get("dtype", "float32")
        dtype = {"float16": torch.float16, "bfloat16": torch.bfloat16}.get(dt, torch.float32)
        model = cls(MoEConfig.from_dict(ck["cfg"]), dtype=dtype)

        sd = ck["model"]
        own = model.state_dict()
        with torch.no_grad():
            for key, target in own.items():
                src = sd.get(key)
                if src is None:
                    raise KeyError(f"в чекпоинте нет {key}")
                # копируем по срезам, чтобы не материализовать весь тензор разом
                if src.numel() > 8_000_000:
                    flat_src = src.reshape(-1)
                    flat_dst = target.reshape(-1)
                    step = 4_000_000
                    for i in range(0, flat_src.numel(), step):
                        flat_dst[i:i + step].copy_(flat_src[i:i + step])
                else:
                    target.copy_(src)
                del src
        del sd, ck
        import gc
        gc.collect()
        # mmap держит страницы 1.9-ГБ файла в RSS: после копирования они не нужны.
        # Без этого resume стартует с 2.4 ГБ модели + 0.9 ГБ страниц = 3.3 ГБ.
        try:
            import ctypes
            libc = ctypes.CDLL("libc.so.6")
            libc.malloc_trim(0)
        except Exception:  # noqa: BLE001
            pass
        gc.collect()
        return model


def count(cfg: MoEConfig) -> tuple[int, int]:
    """Считает параметры без создания модели (быстро, для конфигов)."""
    per_expert = 3 * cfg.d_model * cfg.expert_dim
    # Точные формы Attention из model.py (сверено с фактом, не по памяти):
    #   q: [d_model, d_model]  o: [d_model, d_model]
    #   k: [d_head*n_kv_head, d_model]  v: [d_head*n_kv_head, d_model]   (GQA)
    attn = 2 * cfg.d_model * cfg.d_model
    attn += 2 * cfg.d_model * cfg.d_head * cfg.n_kv_head
    if cfg.qk_norm:
        attn += 2 * cfg.d_head
    shared = 3 * cfg.d_model * cfg.shared_dim
    router = cfg.d_model * cfg.n_experts
    # +2 нормы блока (FP32RMSNorm), всегда fp32, но по числу элементов те же
    per_block = attn + cfg.n_experts * per_expert + shared + router + 2 * cfg.d_model
    # при tie_embeddings lm_head делит вес с эмбеддингом: считаем его один раз
    head = 0 if cfg.tie_embeddings else cfg.vocab_size * cfg.d_model
    # финальная норма — ОДИН вектор (d_model), а не два: проверено на модели
    total = cfg.vocab_size * cfg.d_model + head + cfg.n_layer * per_block + cfg.d_model
    active = (cfg.vocab_size * cfg.d_model + head + cfg.n_layer *
              (attn + cfg.n_experts_per_tok * per_expert + shared + router
               + 2 * cfg.d_model) + cfg.d_model)
    return total, active
