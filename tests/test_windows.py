"""Тесты Windows-справочника и dev-навыков Aura."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aura import winsdk  # noqa: E402


def test_winsdk_recipes_loaded():
    assert len(winsdk.titles()) >= 20


def test_winsdk_architecture():
    out = winsdk.answer("Расскажи про архитектуру Windows")
    assert out is not None and "ntoskrnl" in out and "Object Manager" in out


def test_winsdk_processes():
    out = winsdk.answer("Как перечислить процессы?")
    assert out is not None and "Process.GetProcesses" in out


def test_winsdk_registry():
    out = winsdk.answer("Как записать в реестр?")
    assert out is not None and "Registry.CurrentUser" in out


def test_winsdk_service():
    out = winsdk.answer("Как создать службу Windows?")
    assert out is not None and "UseWindowsService" in out


def test_winsdk_sign():
    out = winsdk.answer("как подписать exe")
    assert out is not None and "signtool" in out


def test_winsdk_wpf_compare():
    out = winsdk.answer("что лучше WinForms или WPF")
    assert out is not None and "WPF" in out and "```" not in out[:20]


def test_winsdk_admin_rights():
    out = winsdk.answer("Как проверить права администратора?")
    assert out is not None and "WindowsPrincipal" in out


def test_windows_knowledge_indexed():
    from aura.rag import KnowledgeBase
    kb = KnowledgeBase.load(ROOT / "knowledge" / "index.pkl")
    hits = kb.search("архитектура windows", top_k=1)
    assert hits and hits[0][0].source.startswith("windows/")


def test_dev_knowledge_indexed():
    from aura.rag import KnowledgeBase
    kb = KnowledgeBase.load(ROOT / "knowledge" / "index.pkl")
    for q, expect in [("алгоритмы сложность", "dev/"), ("docker образ", None)]:
        hits = kb.search(q, top_k=1)
        assert hits
        src = hits[0][0].source
        if expect:
            assert src.startswith(expect), f"{q} → {src}"


def test_chat_windows_routing():
    from aura.chat import AuraChat
    c = AuraChat(checkpoint=None, tokenizer_path=ROOT / "checkpoints" / "tokenizer.json")
    assert "ntoskrnl" in c.answer("Расскажи про архитектуру Windows")
    assert "Process.GetProcesses" in c.answer("Как перечислить процессы?")
