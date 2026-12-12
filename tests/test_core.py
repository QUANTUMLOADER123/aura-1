"""Быстрые тесты ядра: токенизатор, модель, RAG, данные.

Запуск: python -m pytest tests/ -q
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import torch

from aura.model import AuraConfig, AuraLM, make_causal_mask
from aura.rag import KnowledgeBase, split_markdown, stem_ru, tokenize
from aura.tokenizer import BPETokenizer


def test_tokenizer_roundtrip():
    tok = BPETokenizer(vocab_size=300)
    docs = ["привет мир привет мир", "hello hello world", "тест тест тест"]
    tok.train(docs)
    for s in ["Привет, мир!", "hello world 123", "Тест: ёжик — ок"]:
        ids = tok.encode(s)
        assert tok.decode(ids) == s
        assert len(ids) > 0


def test_tokenizer_special():
    tok = BPETokenizer(vocab_size=300)
    tok.train(["a b c"])
    ids = tok.encode("<|user|>привет<|assistant|>", allow_special=True)
    assert tok.special_ids["<|user|>"] in ids
    assert tok.special_ids["<|assistant|>"] in ids
    text = tok.decode(ids)
    assert text == "привет"


def test_model_forward_backward():
    cfg = AuraConfig(vocab_size=256, n_layer=2, n_head=4, n_kv_head=2, d_model=128, d_head=32,
                     max_seq_len=64, ffn_dim=256)
    m = AuraLM(cfg)
    x = torch.randint(0, 256, (2, 16))
    y = torch.randint(0, 256, (2, 16))
    loss, logits, _ = m(x, targets=y)
    assert loss.item() > 0
    assert logits.shape == (2, 16, 256)
    loss.backward()
    assert m.tok_emb.weight.grad is not None


def test_model_generate_kv_cache():
    cfg = AuraConfig(vocab_size=256, n_layer=2, n_head=4, n_kv_head=2, d_model=128, d_head=32,
                     max_seq_len=64, ffn_dim=256)
    m = AuraLM(cfg)
    out = m.generate(torch.randint(0, 256, (1, 8)), max_new_tokens=10, temperature=0.9)
    assert out.shape == (1, 10)
    # детерминированная генерация
    o1 = m.generate(torch.tensor([[1, 2, 3]]), max_new_tokens=5, temperature=0)
    o2 = m.generate(torch.tensor([[1, 2, 3]]), max_new_tokens=5, temperature=0)
    assert torch.equal(o1, o2)


def test_causal_mask():
    mask = make_causal_mask(3, 3, "cpu")
    assert mask[0, 1] == float("-inf")
    assert mask[0, 0] == 0
    assert mask[2, 2] == 0


def test_stemmer_and_tokenize():
    assert stem_ru("собеседование") == stem_ru("собеседования")
    toks = tokenize("Как пройти собеседование?")
    assert "собеседован" in toks
    assert "как" not in toks  # стоп-слово


def test_kb_search():
    kb = KnowledgeBase()
    kb.build_from_dir(str(ROOT / "knowledge"), verbose=False)
    assert len(kb.chunks) > 100
    hits = kb.search("закон Хика", top_k=3)
    assert hits and "Хика" in hits[0][0].title
    hits = kb.search("как проектировать API", top_k=3)
    assert any("api" in c.source for c, _ in hits)


def test_split_markdown():
    md = "# Док\n\n## Часть 1\n" + "текст " * 100 + "\n\n## Часть 2\n" + "ещё текст " * 40
    chunks = split_markdown(md, "test.md")
    assert len(chunks) >= 2
    assert chunks[0].title == "Часть 1"
    assert chunks[1].title == "Часть 2"
    # чанки короче 60 символов отбрасываются
    tiny = split_markdown("# T\n\n## A\nок", "x.md")
    assert tiny == []
