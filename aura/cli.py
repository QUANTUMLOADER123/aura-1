"""CLI Aura.

    python -m aura.cli chat            # интерактивный чат
    python -m aura.cli ask "вопрос"    # один вопрос
    python -m aura.cli search "запрос"  # поиск только по базе знаний
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path


def _root() -> Path:
    return Path(__file__).resolve().parent.parent


def cmd_ask(args) -> None:
    from .chat import AuraChat
    ckpt = args.checkpoint or str(_root() / "checkpoints" / "aura_final.pt")
    chat = AuraChat(checkpoint=ckpt if Path(ckpt).exists() else None,
                    tokenizer_path=args.tokenizer,
                    kb_path=args.kb)
    print(chat.answer(args.question, use_kb=not args.no_kb,
                      max_new_tokens=args.max_tokens, temperature=args.temperature))


def cmd_chat(args) -> None:
    from .chat import AuraChat
    ckpt = args.checkpoint or str(_root() / "checkpoints" / "aura_final.pt")
    ck = ckpt if Path(ckpt).exists() else None
    if ck is None:
        print("[chat] чекпоинт модели не найден — работаю в режиме базы знаний.")
    chat = AuraChat(checkpoint=ck, tokenizer_path=args.tokenizer, kb_path=args.kb)
    print("Aura на связи. /выход — выйти, /kb — поиск по знаниям, /clear — очистить контекст.")
    while True:
        try:
            q = input("\nвы › ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nпока!")
            break
        if not q:
            continue
        if q in {"выход", "exit", "quit", "/выход", "/exit"}:
            print("пока!")
            break
        if q == "/clear":
            chat.session.history.clear()
            print("[контекст очищен]")
            continue
        if q.startswith("/kb "):
            q = q[4:]
            ctx = chat.retrieve(q, top_k=5)
            print(ctx if ctx else "ничего не найдено")
            continue
        ans = chat.answer(q, max_new_tokens=args.max_tokens, temperature=args.temperature)
        print(f"\nAura › {ans}")


def cmd_search(args) -> None:
    from .rag import KnowledgeBase
    path = args.kb or KnowledgeBase.default_path()
    kb = KnowledgeBase.load(path)
    hits = kb.search(args.query, top_k=args.top_k)
    if not hits:
        print("ничего не найдено")
        return
    for ch, s in hits:
        print(f"\n=== {ch.title} ({ch.source}, score={s:.2f}) ===")
        print(ch.text[:800])


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="aura", description="Aura — локальный ИИ-ассистент")
    sub = p.add_subparsers(dest="cmd", required=True)

    for name, fn in [("chat", cmd_chat), ("ask", cmd_ask), ("search", cmd_search)]:
        sp = sub.add_parser(name)
        sp.add_argument("--checkpoint", default=None)
        sp.add_argument("--tokenizer", default=None)
        sp.add_argument("--kb", default=None)
        sp.add_argument("--max-tokens", type=int, default=400)
        sp.add_argument("--temperature", type=float, default=0.7)
        if name == "ask":
            sp.add_argument("question")
            sp.add_argument("--no-kb", action="store_true")
        if name == "search":
            sp.add_argument("query")
            sp.add_argument("--top-k", type=int, default=4)
        sp.set_defaults(func=fn)
    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
