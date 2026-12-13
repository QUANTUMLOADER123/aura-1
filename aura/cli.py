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


def cmd_tools(args) -> None:
    from .toolbox import ToolBox
    tb = ToolBox()
    if args.query:
        out = tb.try_answer(args.query)
        print(out or "не нашёл — уточни категорию или название инструмента")
    elif args.category:
        print(tb.list_category(args.category, args.lang, top=args.top) or "нет такой категории")
    else:
        print("Категории и количество инструментов:")
        for k, v in tb.catalog.items():
            print(f"  {k:15s} {len(v):3d}")
        print("\nПример: aura tools --query 'какие линтеры для JS' --lang javascript")


def cmd_tests(args) -> None:
    from pathlib import Path
    from .testgen import gen_tests
    p = Path(args.file)
    code = gen_tests(p.read_text(encoding="utf-8"), p.stem)
    out = Path(args.out or p.with_name(f"test_{p.stem}.py"))
    out.write_text(code, encoding="utf-8")
    print(f"Тесты записаны: {out}\n")
    print(code)


def cmd_do(args) -> None:
    """Агентский режим: выполняет задачу инструментами и показывает результат."""
    from .chat import AuraChat
    chat = AuraChat(checkpoint=args.checkpoint, tokenizer_path=args.tokenizer)
    out = chat.answer(args.task, use_kb=not args.no_kb)
    print(out)


def cmd_agent(args) -> None:
    """Прямые инструменты агента без модели: файлы, поиск, git, команды."""
    from .agent import ProjectTools
    t = ProjectTools(args.root)
    act = args.action
    if act == "read":
        r = t.read_file(args.target or "", start=args.start, limit=args.limit)
    elif act == "find":
        r = t.search(args.query or args.target or "")
    elif act == "ls":
        r = t.list_dir(args.target or ".", depth=args.depth)
    elif act == "run":
        r = t.run(args.target or "")
    elif act == "status":
        r = t.git_status()
    elif act == "log":
        r = t.git_log()
    elif act == "diff":
        r = t.git_diff(args.target)
    elif act == "test":
        r = t.run_tests(args.target or "tests/")
    else:
        print("неизвестное действие; доступно: read/find/ls/run/status/log/diff/test")
        return
    print(r.render())


def cmd_ci(args) -> None:
    import sys as _sys
    from . import cigen
    _sys.exit(cigen.main(["--path", args.path] + (["--write"] if args.write else [])))


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="aura", description="Aura — локальный ИИ-ассистент")
    sub = p.add_subparsers(dest="cmd", required=True)

    tp = sub.add_parser("tools", help="каталог инструментов разработки (GitHub)")
    tp.add_argument("--query", default=None)
    tp.add_argument("--category", default=None)
    tp.add_argument("--lang", default=None)
    tp.add_argument("--top", type=int, default=12)
    tp.set_defaults(func=cmd_tools)

    tg = sub.add_parser("tests", help="сгенерировать pytest-тесты")
    tg.add_argument("file")
    tg.add_argument("-o", "--out", default=None)
    tg.set_defaults(func=cmd_tests)

    ci = sub.add_parser("ci", help="сгенерировать CI/Docker")
    ci.add_argument("--path", default=".")
    ci.add_argument("--write", action="store_true")
    ci.set_defaults(func=cmd_ci)

    p_do = sub.add_parser("do", help="выполнить задачу агентским способом")
    p_do.add_argument("task", help="что сделать")
    p_do.add_argument("--checkpoint", default=None)
    p_do.add_argument("--tokenizer", default=None)
    p_do.add_argument("--no-kb", action="store_true")
    p_do.set_defaults(func=cmd_do)

    p_ag = sub.add_parser("agent", help="прямые инструменты: read/find/ls/run/status/log/diff/test")
    p_ag.add_argument("action", choices=["read", "find", "ls", "run", "status", "log", "diff", "test"])
    p_ag.add_argument("target", nargs="?", default=None, help="файл/команда/путь")
    p_ag.add_argument("--query", default=None, help="что искать (find)")
    p_ag.add_argument("--root", default=None, help="корень проекта")
    p_ag.add_argument("--start", type=int, default=1)
    p_ag.add_argument("--limit", type=int, default=200)
    p_ag.add_argument("--depth", type=int, default=2)
    p_ag.set_defaults(func=cmd_agent)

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
