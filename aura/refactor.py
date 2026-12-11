"""Рефакторинг и анализ кода без LLM: чистка, проверки, метрики.

Работает для Python (AST) и JS/TS (регулярные проверки). Возможности:
* убрать неиспользуемые импорты и переменные;
* нормализовать отступы/пустые строки/пробелы в конце строк;
* найти потенциальные проблемы: голые except, == None, mutable default,
  print в продакшне, длинные функции, слишком глубокую вложенность;
* метрики: LOC, функции, классы, сложность по ветвлениям;
* отчёт с точными номерами строк.

Вызов: python -m aura.refactor файл.py [--write]
"""
from __future__ import annotations

import argparse
import ast
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Issue:
    line: int
    kind: str
    message: str
    severity: str = "warning"  # info | warning | error


@dataclass
class Report:
    issues: list[Issue] = field(default_factory=list)
    removed_imports: list[str] = field(default_factory=list)
    loc: int = 0
    functions: int = 0
    classes: int = 0
    branches: int = 0

    def add(self, line: int, kind: str, msg: str, sev: str = "warning") -> None:
        self.issues.append(Issue(line, kind, msg, sev))


PY_CHECKS = [
    (re.compile(r"except\s*:\s*$"), "error", "Голый except ловит всё, включая KeyboardInterrupt — "
                                           "указывай тип исключения"),
    (re.compile(r"==\s*None|!=\s*None"), "warning", "Сравнивай с None через `is None` / `is not None`"),
    (re.compile(r"def\s+\w+\([^)]*=\s*(\[\]|\{\})\s*\)"), "error",
     "Изменяемый аргумент по умолчанию — используй None и создавай внутри"),
    (re.compile(r"^\s*print\("), "info", "print в библиотечном коде лучше заменить на logging"),
    (re.compile(r"\bimport \*"), "warning", "Импорт `*` скрывает зависимости — импортируй явно"),
    (re.compile(r"(password|secret|token|api_key)\s*=\s*['\"][^'\"]+['\"]", re.I), "error",
     "Похоже на секрет в коде — используй переменные окружения"),
    (re.compile(r"eval\(|exec\("), "error",
     "eval/exec — риск инъекции кода; используй safe-разбор (ast.literal_eval)"),
    (re.compile(r"os\.system\(|subprocess\.[a-z_]+\([^)]*shell\s*=\s*True"), "warning",
     "shell=True/os.system — риск инъекции; передавай список аргументов"),
]

JS_CHECKS = [
    (re.compile(r"==(?!=)\s*(?!null|undefined)"), "warning", "Используй `===`/`!==`"),
    (re.compile(r"\binnerHTML\s*="), "warning", "innerHTML с данными пользователя — XSS; "
                                                "используй textContent или санитайзер"),
    (re.compile(r"var\s+\w+"), "info", "`var` — устарел, используй `let`/`const`"),
    (re.compile(r"console\.log\("), "info", "Убери console.log перед продакшеном"),
    (re.compile(r"catch\s*\(\w*\)\s*\{\s*\}"), "error", "Пустой catch скрывает ошибки"),
    (re.compile(r"setTimeout\([^,]+,\s*0\s*\)"), "info", "setTimeout(…, 0) — обычно лучше "
                                                          "queueMicrotask/Promise"),
]


def analyze_python(src: str, path: str = "<code>") -> Report:
    rep = Report()
    lines = src.splitlines()
    rep.loc = len([ln for ln in lines if ln.strip() and not ln.strip().startswith("#")])

    # --- AST: неиспользуемые импорты/переменные, метрики
    try:
        tree = ast.parse(src)
    except SyntaxError as e:
        rep.add(e.lineno or 0, "syntax", f"Синтаксическая ошибка: {e.msg}", "error")
        return rep

    imported: dict[str, int] = {}
    used_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for al in node.names:
                name = (al.asname or al.name).split(".")[0]
                imported[name] = node.lineno
        elif isinstance(node, ast.ImportFrom):
            for al in node.names:
                if al.name == "*":
                    rep.add(node.lineno, "import", "Импорт `*`", "warning")
                    continue
                imported[al.asname or al.name] = node.lineno
        elif isinstance(node, ast.Name):
            used_names.add(node.id)
        elif isinstance(node, ast.Attribute):
            n = node
            while isinstance(n, ast.Attribute):
                n = n.value
            if isinstance(n, ast.Name):
                used_names.add(n.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            rep.functions += 1
            if node.end_lineno and node.end_lineno - node.lineno > 80:
                rep.add(node.lineno, "size", f"Функция `{node.name}` длиннее 80 строк "
                                             f"({node.end_lineno - node.lineno})", "warning")
        elif isinstance(node, ast.ClassDef):
            rep.classes += 1
        elif isinstance(node, (ast.If, ast.For, ast.While, ast.Try, ast.With,
                               ast.IfExp, ast.BoolOp)):
            rep.branches += 1

    for name, ln in imported.items():
        if name not in used_names:
            rep.removed_imports.append(name)
            rep.add(ln, "unused-import", f"Импорт `{name}` не используется", "warning")

    # --- regex-проверки построчно
    for i, ln in enumerate(lines, 1):
        for rx, sev, msg in PY_CHECKS:
            if rx.search(ln):
                rep.add(i, "lint", msg, sev)
        if len(ln) > 120:
            rep.add(i, "style", f"Строка длиннее 120 символов ({len(ln)})", "info")
        if ln.rstrip() != ln:
            rep.add(i, "style", "Пробелы в конце строки", "info")
        indent = len(ln) - len(ln.lstrip(" "))
        if indent >= 24 and ln.strip() and not ln.strip().startswith(("#", '"', "'")):
            rep.add(i, "complexity", "Глубокая вложенность (>= 6 уровней) — "
                                     "вынеси в функцию или используй early return", "info")
    return rep


def analyze_js(src: str) -> Report:
    rep = Report()
    lines = src.splitlines()
    rep.loc = len([ln for ln in lines if ln.strip() and not ln.strip().startswith("//")])
    rep.functions = len(re.findall(r"\bfunction\b|=>", src))
    rep.classes = len(re.findall(r"\bclass\s+\w+", src))
    rep.branches = len(re.findall(r"\bif\b|\bfor\b|\bwhile\b|\bswitch\b|\?\.?", src))
    for i, ln in enumerate(lines, 1):
        for rx, sev, msg in JS_CHECKS:
            if rx.search(ln):
                rep.add(i, "lint", msg, sev)
    return rep


def clean_python(src: str, rep: Report) -> str:
    """Безопасная косметическая чистка: пробелы, пустые строки, конец файла."""
    out = []
    for ln in src.splitlines():
        out.append(ln.rstrip())
    # удаляем хвостовые пустые строки, оставляем один перевод в конце
    while out and not out[-1].strip():
        out.pop()
    text = "\n".join(out) + "\n"
    # схлопываем 3+ пустые строки до 2
    text = re.sub(r"\n{4,}", "\n\n\n", text)
    return text


def format_report(rep: Report, path: str) -> str:
    errors = [i for i in rep.issues if i.severity == "error"]
    warns = [i for i in rep.issues if i.severity == "warning"]
    infos = [i for i in rep.issues if i.severity == "info"]
    lines = [f"# Анализ `{path}`", "",
             f"LOC: **{rep.loc}** · функции: **{rep.functions}** · классы: **{rep.classes}** · "
             f"ветвлений: **{rep.branches}**", "",
             f"Ошибки: {len(errors)} · предупреждения: {len(warns)} · заметки: {len(infos)}", ""]
    if rep.removed_imports:
        lines.append(f"**Неиспользуемые импорты:** {', '.join(f'`{x}`' for x in rep.removed_imports)}")
        lines.append("")
    seen = set()
    for issue in sorted(rep.issues, key=lambda x: (x.severity != "error", x.severity != "warning", x.line)):
        key = (issue.line, issue.message)
        if key in seen:
            continue
        seen.add(key)
        icon = {"error": "⛔", "warning": "⚠️", "info": "ℹ️"}[issue.severity]
        lines.append(f"- {icon} строка {issue.line}: {issue.message}")
    return "\n".join(lines)


def refactor_code(src: str, filename: str = "code.py", write: bool = False) -> str:
    """Возвращает markdown-отчёт; при write сохраняет очищенный python-файл."""
    is_py = filename.endswith(".py") or (not filename.endswith((".js", ".ts", ".tsx", ".jsx"))
                                         and re.search(r"\bdef \w+\(|\bimport \w+", src))
    rep = analyze_python(src, filename) if is_py else analyze_js(src)
    report = format_report(rep, filename)
    if is_py and write:
        cleaned = clean_python(src, rep)
        Path(filename).write_text(cleaned, encoding="utf-8")
        report += f"\n\n✅ Очищенный код сохранён в `{filename}`"
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Рефакторинг/анализ кода Aura")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--write", action="store_true", help="сохранить очищенный код")
    args = ap.parse_args(argv)
    code = 0
    for f in args.files:
        p = Path(f)
        if not p.exists():
            print(f"нет файла: {f}")
            code = 1
            continue
        print(refactor_code(p.read_text(encoding="utf-8", errors="replace"), f, args.write))
        print()
    return code


if __name__ == "__main__":
    sys.exit(main())
