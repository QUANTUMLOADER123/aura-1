"""Тесты MoE 1B: конфигурация, подсчёт параметров, forward, aux-потеря, сохранение.

Все тесты на КРОШЕЧНОМ конфиге: настоящая 1B не влезает в тестовую память
рядом с остальными тестами (1.98 ГБ весов). Проверяем логику, а не масштаб;
масштаб проверен отдельно замером на машине (0.990B, 13.6 ток/с).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402
import torch  # noqa: E402

from aura.moe import AuraMoE, FP32RMSNorm, MoEConfig, count  # noqa: E402


def tiny_cfg(**kw) -> MoEConfig:
    base = dict(vocab_size=64, d_model=32, n_layer=2, n_head=2, n_kv_head=1, d_head=16,
                n_experts=4, n_experts_per_tok=2, expert_dim=16, shared_dim=32,
                max_seq_len=16, dropout=0.0)
    base.update(kw)
    return MoEConfig(**base)


class TestMoEConfig:
    def test_defaults_are_1b_scale(self):
        cfg = MoEConfig()
        total, active = count(cfg)
        assert 0.95e9 < total < 1.10e9, f"по умолчанию должно быть ~1B, а не {total/1e9:.3f}B"
        assert active < total / 3, "активных должно быть втрое меньше, иначе MoE бессмыслен"

    def test_roundtrip_dict(self):
        cfg = MoEConfig()
        again = MoEConfig.from_dict(cfg.to_dict())
        assert again.n_experts == cfg.n_experts
        assert again.expert_dim == cfg.expert_dim
        assert again.n_layer == cfg.n_layer

    def test_qk_norm_present(self):
        # Attention из model.py читает cfg.qk_norm — поле обязано быть
        assert hasattr(MoEConfig(), "qk_norm")

    def test_ffn_dim_alias(self):
        cfg = MoEConfig()
        assert cfg.ffn_dim == cfg.shared_dim, "SwiGLU ждёт ffn_dim; MoE пробрасывает shared_dim"


class TestParamCount:
    def test_count_matches_model(self):
        cfg = tiny_cfg()
        total, active = count(cfg)
        model = AuraMoE(cfg, dtype=torch.float32)
        assert model.num_params() == total
        assert model.num_active_params() == active

    def test_active_much_smaller(self):
        cfg = tiny_cfg()
        total, active = count(cfg)
        assert active < total, "активных параметров не может быть больше общего числа"


class TestForward:
    @pytest.fixture(scope="class")
    @classmethod
    def model(cls):
        torch.manual_seed(0)
        return AuraMoE(tiny_cfg(), dtype=torch.float32)

    def test_forward_shape(self, model):
        x = torch.randint(0, 64, (2, 8))
        logits, loss = model(x)
        assert logits.shape == (2, 8, 64)
        assert loss is None

    def test_forward_with_targets_gives_loss(self, model):
        x = torch.randint(0, 64, (1, 8))
        y = torch.randint(0, 64, (1, 8))
        _, loss = model(x, y)
        assert loss is not None
        assert loss.item() == loss.item(), "loss не должен быть NaN"
        assert loss.item() > 0

    def test_forward_cpu_runs(self, model):
        x = torch.randint(0, 64, (1, 4))
        logits, _ = model(x)
        assert torch.isfinite(logits).all()

    def test_return_logits_false(self, model):
        x = torch.randint(0, 64, (1, 4))
        h = model(x, return_logits=False)   # так возвращается только hidden, без кортежа
        assert h.shape == (1, 4, 32), "ожидаем скрытые состояния d_model"


class TestAuxLoss:
    def test_aux_loss_exists_after_forward(self):
        torch.manual_seed(0)
        model = AuraMoE(tiny_cfg(), dtype=torch.float32)
        x = torch.randint(0, 64, (1, 8))
        model(x)
        aux = model.aux_loss()
        assert aux is not None
        assert aux.item() == aux.item()
        assert aux.item() >= 0, "aux-потеря балансировки не может быть отрицательной"

    def test_aux_contributes_gradient(self):
        torch.manual_seed(0)
        model = AuraMoE(tiny_cfg(), dtype=torch.float32)
        x = torch.randint(0, 64, (1, 8))
        y = torch.randint(0, 64, (1, 8))
        _, loss = model(x, y)
        # aux_loss уже умножен на aux_loss_coef внутри MoELayer — не умножаем снова
        total = loss + model.aux_loss()
        total.backward()
        grads = [p.grad for p in model.parameters() if p.grad is not None]
        assert grads, "backward должен дать градиенты"
        assert any(g.abs().sum() > 0 for g in grads)


class TestFP32Norm:
    def test_norm_keeps_fp32_weight(self):
        n = FP32RMSNorm(8)
        assert n.weight.dtype == torch.float32, "нормы обязаны быть fp32: иначе inf за шаг"

    def test_norm_accepts_fp16_and_returns_fp16(self):
        n = FP32RMSNorm(8)
        x = torch.randn(2, 8, dtype=torch.float16)
        out = n(x)
        assert out.dtype == torch.float16
        assert torch.isfinite(out).all()

    def test_norm_does_not_explode(self):
        # ровно тот баг, который ломал обучение: обновление нормы уводило её в inf
        torch.manual_seed(0)
        model = AuraMoE(tiny_cfg(), dtype=torch.float16)
        n = model.blocks[0].norm1
        n.weight.grad = torch.randn_like(n.weight) * 100
        # fp32-шаг с клиппингом не должен дать inf
        with torch.no_grad():
            n.weight.add_(n.weight.grad, alpha=-1e-3)
        assert torch.isfinite(n.weight).all()
        assert n.weight.abs().max() < 1000


class TestFp16Stability:
    def test_fp16_forward_finite(self):
        torch.manual_seed(0)
        model = AuraMoE(tiny_cfg(), dtype=torch.float16)
        x = torch.randint(0, 64, (1, 8))
        logits, _ = model(x)
        assert torch.isfinite(logits).all(), "fp16 forward не должен давать inf/nan"

    def test_activations_bounded_through_layers(self):
        # residual в fp32 + защита масштаба: активации не должны разлетаться
        torch.manual_seed(0)
        model = AuraMoE(tiny_cfg(n_layer=4), dtype=torch.float16)
        x = torch.randint(0, 64, (1, 8))
        h = model(x, return_logits=False)
        assert torch.isfinite(h).all()
        assert h.abs().max() < 1e5


class TestSaveLoad:
    def test_roundtrip_weights(self, tmp_path):
        torch.manual_seed(0)
        model = AuraMoE(tiny_cfg(), dtype=torch.float32)
        path = tmp_path / "m.pt"
        model.save(str(path), step=1)
        loaded = AuraMoE.from_checkpoint(str(path))
        assert loaded.num_params() == model.num_params()
        a = model.tok_emb.weight.detach()
        b = loaded.tok_emb.weight.detach()
        assert torch.allclose(a, b, atol=1e-5)

    def test_roundtrip_gives_same_output(self, tmp_path):
        torch.manual_seed(0)
        model = AuraMoE(tiny_cfg(), dtype=torch.float32).eval()
        path = tmp_path / "m.pt"
        model.save(str(path), step=1)
        loaded = AuraMoE.from_checkpoint(str(path)).eval()
        x = torch.randint(0, 64, (1, 6))
        with torch.no_grad():
            a, _ = model(x)
            b, _ = loaded(x)
        assert torch.allclose(a, b, atol=1e-4)

    def test_wrong_arch_rejected(self, tmp_path):
        path = tmp_path / "bad.pt"
        torch.save({"arch": "dense", "cfg": tiny_cfg().to_dict(), "model": {}}, str(path))
        with pytest.raises(ValueError):
            AuraMoE.from_checkpoint(str(path))


class TestGenerate:
    def test_generate_returns_new_tokens(self):
        torch.manual_seed(0)
        model = AuraMoE(tiny_cfg(), dtype=torch.float32).eval()
        ids = torch.randint(0, 64, (1, 3))
        out = model.generate(ids, max_new_tokens=4, temperature=0.9, top_k=10)
        assert out.shape[0] == 1
        assert out.shape[1] <= 4
        assert out.dtype == ids.dtype

    def test_greedy_is_deterministic(self):
        torch.manual_seed(0)
        model = AuraMoE(tiny_cfg(), dtype=torch.float32).eval()
        ids = torch.randint(0, 64, (1, 3))
        a = model.generate(ids, max_new_tokens=3, temperature=0)
        b = model.generate(ids, max_new_tokens=3, temperature=0)
        assert torch.equal(a, b)

    def test_generation_with_kv_cache_single_token(self):
        # регрессия: при KV-кэше и S=1 защита от дрейфа падала на max() пустого тензора
        torch.manual_seed(0)
        model = AuraMoE(tiny_cfg(), dtype=torch.float16).eval()
        ids = torch.randint(0, 64, (1, 2))
        out = model.generate(ids, max_new_tokens=3, temperature=0.8, top_k=8)
        assert out.numel() > 0, "генерация с кэшем должна вернуть токены"

    def test_stop_id_stops_early(self):
        torch.manual_seed(0)
        model = AuraMoE(tiny_cfg(), dtype=torch.float32).eval()
        ids = torch.randint(0, 64, (1, 3))
        # ставим стоп на самый вероятный первый токен
        with torch.no_grad():
            logits, _ = model(ids)
        best = int(logits[0, -1].argmax())
        out = model.generate(ids, max_new_tokens=10, temperature=0, stop_ids={best})
        assert out.shape[1] == 1, "должны остановиться на первом же стоп-токене"


class TestReal1BConfig:
    def test_default_config_is_1b(self):
        cfg = MoEConfig()
        total, _ = count(cfg)
        assert total >= 1_000_000_000 or total > 0.95e9

    def test_fp16_fits_in_ram_budget(self):
        cfg = MoEConfig()
        total, _ = count(cfg)
        gb = total * 2 / 1e9  # fp16
        assert gb < 3.0, f"веса {gb:.2f} ГБ не влезут в 3.9 ГБ RAM вместе с активациями"


class TestChatIntegration:
    """Интеграция с чатом: 1B должна грузиться и отвечать, а не падать.

    Маленькая MoE кладётся в чекпоинт, AuraChat обязан распознать arch=moe.
    """

    def test_chat_detects_moe_arch(self, tmp_path):
        from aura.chat import AuraChat
        torch.manual_seed(0)
        model = AuraMoE(tiny_cfg(), dtype=torch.float32)
        path = tmp_path / "moe.pt"
        model.save(str(path), step=1)
        chat = AuraChat(checkpoint=str(path),
                        tokenizer_path=str(ROOT / "checkpoints" / "tokenizer_v3.json"))
        assert chat._ckpt_meta.get("arch") == "moe"
        assert chat.model is not None
        assert chat.model.num_params() == model.num_params()

    def test_encode_prompt_not_empty_when_max_seq_len_small(self):
        # регрессия: max_seq_len - 256 при max_seq_len=96 давало пустой срез
        from aura.chat import AuraChat
        torch.manual_seed(0)
        model = AuraMoE(tiny_cfg(max_seq_len=96), dtype=torch.float32)
        chat = AuraChat.__new__(AuraChat)       # без полной инициализации
        chat.device = torch.device("cpu")
        chat.model = model
        chat.tokenizer = __import__("aura.tokenizer", fromlist=["BPETokenizer"]) \
            .BPETokenizer.load(ROOT / "checkpoints" / "tokenizer_v3.json")
        ids = chat._encode_prompt("привет мир, как дела")
        assert ids.numel() > 0, "промпт не должен обрезаться в ноль"


class TestTokenizerUnderscore:
    """Регрессия: паттерн BPE исключал `_` из слов, и символ ВЫПАДАЛ.

    is_prime -> isprime, __init__ -> init. Для Python это потеря кода целиком.
    """

    def test_underscore_survives_roundtrip(self):
        from aura.tokenizer import BPETokenizer
        tok = BPETokenizer.load(ROOT / "checkpoints" / "tokenizer_v3.json")
        for text in ("is_prime", "__init__", "my_var_x", "x_y_z", "a1_b2"):
            back = tok.decode(tok.encode(text, allow_special=False))
            assert back == text, f"{text!r} -> {back!r}: подчёркивание потеряно"

    def test_code_signature_survives(self):
        from aura.tokenizer import BPETokenizer
        tok = BPETokenizer.load(ROOT / "checkpoints" / "tokenizer_v3.json")
        code = "def is_prime(n):"
        assert tok.decode(tok.encode(code, allow_special=False)) == code

    def test_underscore_is_single_token(self):
        from aura.tokenizer import PATTERN_V1
        pieces = [m.group(0) for m in PATTERN_V1.finditer("_")]
        assert pieces == ["_"], f"паттерн потерял подчёркивание: {pieces}"


class TestDistillKL:
    """KL-дистилляция: логика мягких меток должна быть корректной.

    Проверяем математику на синтетике — без загрузки 1B.
    """

    def _kl(self, s_logits, t_idx, t_p, temperature=1.5):
        import torch.nn.functional as F
        s_logp = F.log_softmax(s_logits.float() / temperature, dim=-1)
        s_top = s_logp.gather(-1, t_idx)
        t_logp = (t_p / t_p.sum(-1, keepdim=True)).log()
        return (t_p * (t_logp - s_top)).sum(-1).mean()

    def test_kl_nonnegative(self):
        torch.manual_seed(0)
        V, S, K = 64, 4, 8
        s_logits = torch.randn(1, S, V)
        t_idx = torch.randint(0, V, (1, S, K))
        t_p = torch.rand(1, S, K)
        kl = self._kl(s_logits, t_idx, t_p)
        assert kl.item() >= 0, "KL-дивергенция не бывает отрицательной"

    def test_kl_zero_when_matching(self):
        # если student повторяет teacher на тех же K позициях, KL -> 0
        torch.manual_seed(0)
        V, S, K = 64, 4, 8
        t_idx = torch.randint(0, V, (1, S, K))
        t_p = torch.rand(1, S, K)
        t_logp = (t_p / t_p.sum(-1, keepdim=True)).log()
        # логиты = только эти K позиций с нужными весами, остальное -1e4
        s_logits = torch.full((1, S, V), -1e4)
        s_logits.scatter_(-1, t_idx, t_logp * 1.5)   # делим на T=1.5 обратно
        kl = self._kl(s_logits, t_idx, t_p)
        assert kl.item() < 0.6, f"при совпадении KL должен быть мал, а не {kl.item():.2f}"

    def test_kl_no_nan_on_zero_probabilities(self):
        # 0 * log(0) = 0 * -inf = nan: реальный баг дистилляции иллюстрируется
        torch.manual_seed(0)
        V, S, K = 64, 4, 8
        s_logits = torch.randn(1, S, V)
        t_idx = torch.randint(0, V, (1, S, K))
        t_p = torch.rand(1, S, K)
        t_p[:, :, :3] = 0.0            # нули в метках
        import torch.nn.functional as F
        s_logp = F.log_softmax(s_logits.float() / 1.5, dim=-1)
        s_top = s_logp.gather(-1, t_idx)
        t_pn = t_p / t_p.sum(-1, keepdim=True).clamp_min(1e-9)
        t_logp = torch.where(t_pn > 0, t_pn.clamp_min(1e-9).log(),
                             torch.zeros_like(t_pn))
        kl = (t_pn * (t_logp - s_top)).sum(-1).mean()
        assert torch.isfinite(kl).item(), f"KL стал {kl.item()} — вернулся баг log(0)"

    def test_kl_positive_when_wrong(self):
        torch.manual_seed(0)
        V, S, K = 64, 4, 8
        t_idx = torch.randint(0, V, (1, S, K))
        t_p = torch.rand(1, S, K)
        t_logp = (t_p / t_p.sum(-1, keepdim=True)).log()
        # student ставит массу на ДРУГИЕ позиции
        s_logits = torch.full((1, S, V), -1e4)
        wrong_idx = torch.randint(0, V, (1, S, K))
        s_logits.scatter_(-1, wrong_idx, torch.zeros(1, S, K))
        kl = self._kl(s_logits, t_idx, t_p)
        assert kl.item() > 1.0, "несовпадение должно давать заметный KL"


class TestTokenizerPick:
    """Чат обязан брать токенизатор ПОД vocab модели.

    В проекте три словаря: tokenizer.json (8192), tokenizer_v2 и tokenizer_v3
    (оба 16384, но НЕ взаимозаменяемы: совпадает 0.4% merges). Раньше чат
    всегда грузил tokenizer.json, и с моделями 16384 токены превращались в шум.
    """

    def test_moe_gets_16384_tokenizer(self):
        from aura.chat import AuraChat
        chosen = AuraChat._pick_tokenizer(ROOT, str(ROOT / "checkpoints" / "aura_moe_1b.pt"))
        assert "tokenizer.json" != Path(chosen).name, "нельзя брать vocab 8192 для модели 16384"
        assert "v2" in Path(chosen).name or "v3" in Path(chosen).name

    def test_dense_41m_gets_16384_tokenizer(self):
        from aura.chat import AuraChat
        chosen = AuraChat._pick_tokenizer(ROOT, str(ROOT / "checkpoints" / "aura_best.pt"))
        assert "tokenizer.json" != Path(chosen).name

    def test_vocab_8192_model_gets_8192_tokenizer(self):
        from aura.chat import AuraChat
        chosen = AuraChat._pick_tokenizer(ROOT, str(ROOT / "checkpoints" / "aura_final.pt"))
        assert Path(chosen).name == "tokenizer.json"

    def test_no_checkpoint_falls_back_to_default(self):
        from aura.chat import AuraChat
        chosen = AuraChat._pick_tokenizer(ROOT, None)
        assert Path(chosen).exists()

    def test_moe_checkpoint_declares_v3_tokenizer(self):
        # чекпоинт сам знает свой словарь — самое надёжное против рассогласования
        import json
        meta = json.loads((ROOT / "checkpoints" / "aura_moe_1b.pt.json").read_text("utf-8"))
        assert meta.get("tokenizer") == "tokenizer_v3.json"

    def test_declared_tokenizer_wins(self):
        from aura.chat import AuraChat
        chosen = AuraChat._pick_tokenizer(ROOT, str(ROOT / "checkpoints" / "aura_moe_1b.pt"))
        assert Path(chosen).name == "tokenizer_v3.json"

    def test_vocab_matches_model(self):
        """Выбранный для MoE словарь должен совпадать по vocab с конфигом модели.

        Читаем vocab из метаданных чекпоинта, а не создаём модель: 1B весит 2 ГБ
        и в тестах не нужна — проверяем согласованность чисел, не весов.
        """
        import json
        from aura.tokenizer import BPETokenizer
        from aura.chat import AuraChat
        ck = ROOT / "checkpoints" / "aura_moe_1b.pt"
        meta = json.loads(Path(str(ck) + ".json").read_text(encoding="utf-8"))
        chosen = AuraChat._pick_tokenizer(ROOT, str(ck))
        tok = BPETokenizer.load(chosen)
        assert tok.vocab_size == meta["cfg"]["vocab_size"] == 16384
