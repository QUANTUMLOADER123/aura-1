"""Строит индекс базы знаний из markdown-файлов knowledge/.

Запуск: python scripts/build_knowledge.py
Выход:  knowledge/index.pkl
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aura.rag import KnowledgeBase  # noqa: E402


def main() -> int:
    kb = KnowledgeBase()
    t0 = time.time()
    kb.build_from_dir(str(ROOT / "knowledge"))
    print(f"[kb] время: {time.time() - t0:.2f} с")
    out = ROOT / "knowledge" / "index.pkl"
    kb.save(str(out))

    # самопроверка
    tests = [
        ("закон Хика", "Закон Хика"),
        ("цвет контраст доступность", "Контраст"),
        ("как проектировать API", "REST"),
        ("что такое RAG", "RAG"),
        ("типографика", "Типографика"),
    ]
    ok = 0
    for q, expect in tests:
        hits = kb.search(q, top_k=3)
        top = (hits[0][0].title if hits else "")
        src = " ".join([ch.title for ch, _ in hits])
        if expect.lower() in src.lower():
            ok += 1
        print(f"  {q!r} -> {top}")
    print(f"[kb] самопроверка: {ok}/{len(tests)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
