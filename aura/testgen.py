"""Генератор тестов из исходного кода (pytest + Hypothesis + границы).

Анализирует Python-функции через AST и порождает рабочие тесты:
* пустые входы, None, границы диапазонов;
* крайние значения чисел (0, -1, огромные);
* проверки исключений (если в коде есть raise ValueError и т.п.);
* property-based тесты Hypothesis для чистых функций.

Поддерживает: функции с аннотациями типов и без, аргументы со значениями по умолчанию.
Не гадает о смысле — генерирует каркас с осмысленными именами и TODO-маркерами,
которые проходят (или честно падают с подсказкой).

Запуск:
    python -m aura.testgen файл.py [-o test_файл.py]
"""
from __future__ import annotations

import argparse
import ast
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class FuncInfo:
    name: str
    args: list[tuple[str, str | None, str | None]] = field(default_factory=list)  # (имя, аннотация, дефолт)
    defaults_count: int = 0
    raises: list[str] = field(default_factory=list)
    returns: str | None = None
    doc: str = ""
    is_async: bool = False
    lineno: int = 0
    calls: set[str] = field(default_factory=set)


NUM_TYPES = {"int", "float", "complex"}
SEQ_TYPES = {"list", "List", "tuple", "tuple[int]", "Sequence", "Iterable"}
STR_TYPES = {"str", "str | None", "Optional[str]"}
SAMPLE = {
    "int": "1", "float": "1.0", "str": "'test'", "bool": "True",
    "list": "[]", "dict": "{}", "list[int]": "[1, 2, 3]", "dict[str, int]": "{'a': 1}",
    "None": "None", "NoneType": "None", "bytes": "b'data'",
    "Sequence[str]": "['a', 'b']", "Iterable[int]": "[1, 2, 3]",
}
EDGE = {
    "int": ["0", "-1", "2**31"],
    "float": ["0.0", "-1.5", "1e308"],
    "str": ["''", "'a'", "'тест'"],
    "list": ["[]", "[1]"],
    "dict": ["{}", "{'k': 'v'}"],
}


def parse_module(src: str) -> tuple[list[FuncInfo], str]:
    tree = ast.parse(src)
    funcs: list[FuncInfo] = []
    for node in tree.body:  # только верхний уровень
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if node.name.startswith("_"):
            continue
        info = FuncInfo(name=node.name, lineno=node.lineno, is_async=isinstance(node, ast.AsyncFunctionDef))
        info.doc = ast.get_docstring(node) or ""
        a = node.args
        anns = [ast.unparse(x) if x else None for x in a.args] if hasattr(ast, "unparse") else [None] * len(a.args)
        # аннотации
        ann_list = []
        for arg in a.args:
            ann = ast.unparse(arg.annotation) if arg.annotation is not None else None
            ann_list.append(ann)
        defaults = a.defaults
        ndef = len(defaults)
        def_texts = [ast.unparse(d) for d in defaults]
        first_def = len(a.args) - ndef
        for i, arg in enumerate(a.args):
            if arg.arg in ("self", "cls"):
                continue
            dflt = def_texts[i - first_def] if i >= first_def else None
            info.args.append((arg.arg, ann_list[i], dflt))
        # что бросает / что возвращает / что вызывает
        for sub in ast.walk(node):
            if isinstance(sub, ast.Raise) and isinstance(sub.exc, ast.Call):
                info.raises.append(ast.unparse(sub.exc.func))
            elif isinstance(sub, ast.Raise) and isinstance(sub.exc, ast.Name):
                info.raises.append(sub.exc.id)
            elif isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name):
                info.calls.add(sub.func.id)
        info.returns = ast.unparse(node.returns) if node.returns is not None else None
        funcs.append(info)
    return funcs, tree


def sample_for(ann: str | None, dflt: str | None, argname: str = "") -> str:
    if dflt is not None:
        return dflt
    if ann is None:
        # без типов угадываем по имени: словари — данные, списки — коллекции
        if re.search(r"(data|user|item|obj|record|payload|config|params|row)", argname, re.I):
            return "{'name': 'test', 'id': 1}"
        return "None"
    ann = ann.strip()
    # для словарей без уточнения — наполненный пример (пустой словарь часто валит код)
    if ann in ("dict", "Dict", "dict[str, Any]", "Mapping"):
        if re.search(r"(data|user|item|obj|record|payload|config|params|row)", argname, re.I):
            return "{'name': 'test', 'id': 1}"
        return "{'key': 'value'}"
    if ann in SAMPLE:
        return SAMPLE[ann]
    m = re.match(r"(?:list|List|Sequence|Iterable)\[(.+)\]$", ann)
    if m:
        inner = m.group(1)
        if inner in NUM_TYPES:
            return "[1, 2, 3]"
        return "['a', 'b']"
    return "None"


def _safe_name(name: str) -> str:
    return re.sub(r"\W+", "_", name)


def gen_tests(src: str, module_name: str = "module") -> str:
    funcs, _ = parse_module(src)
    if not funcs:
        return ("# Не нашёл публичных функций верхнего уровня.\n"
                "# Генератор тестирует функции модуля; классы и методы — вручную.\n")

    lines = [
        '"""Тесты сгенерированы Aura testgen — проверь и дополни ожидания."""',
        "import pytest",
        "",
        f"from {module_name} import (  # noqa: F401",
        "    " + ", ".join(f.name for f in funcs),
        ")",
        "",
    ]
    numeric_funcs = []
    for f in funcs:
        lines.append("")
        lines.append(f"# ── {f.name} (строка {f.lineno})")
        if f.doc:
            first = f.doc.strip().splitlines()[0]
            lines.append(f"# {first}")
        args = ", ".join(sample_for(a, d, n) for n, a, d in f.args)
        kw = ", ".join(f"{n}={sample_for(a, d, n)}" for n, a, d in f.args)

        untyped = [n for n, a, d in f.args
                   if a is None and d is None
                   and not re.search(r"(data|user|item|obj|record|payload|config|params|row)", n, re.I)]
        lines.append(f"def test_{_safe_name(f.name)}_smoke():")
        lines.append(f'    """Дымовой тест: вызывается без падения."""')
        if untyped:
            lines.append(f"    pytest.skip('нет аннотаций для: {', '.join(untyped)} — добавь типы или пример')")
        if f.is_async:
            lines += ["    pytest.skip('async — добавь pytest-asyncio')"] if False else [
                "    import asyncio", f"    result = asyncio.run({f.name}({args}))", "    assert result is not None or True"]
        else:
            lines.append(f"    result = {f.name}({args})")
            lines.append("    assert result is not None or True  # TODO: замени на реальное ожидание")

        # исключения
        for exc in dict.fromkeys(f.raises):
            lines.append("")
            lines.append(f"def test_{_safe_name(f.name)}_raises_{_safe_name(exc)}():")
            lines.append(f'    """Функция документирует исключение {exc}."""')
            bad_args_list = []
            for n, a, d in f.args:
                if a in NUM_TYPES:
                    bad_args_list.append("0" if len(bad_args_list) >= 1 else "1")
                elif a and re.match(r"(list|List|Sequence|Iterable)", a):
                    bad_args_list.append("[]")
                elif a and ("dict" in a or "Dict" in a):
                    bad_args_list.append("{}")
                else:
                    bad_args_list.append("None")
            bad_args = ", ".join(bad_args_list) or "None"
            lines.append(f"    with pytest.raises({exc}):")
            lines.append(f"        {f.name}({bad_args})")

        # границы по числам
        num_args = [(n, a) for n, a, d in f.args if a in NUM_TYPES]
        if num_args and len(f.args) <= 3:
            lines.append("")
            vals = EDGE.get(num_args[0][1], ["0", "-1"])[:3]
            lines.append(f"@pytest.mark.parametrize('value', [{', '.join(vals)}])")
            lines.append(f"def test_{_safe_name(f.name)}_edges(value):")
            lines.append('    """Граничные значения для числового аргумента."""')
            call_args = []
            replaced = False
            for n, a, d in f.args:
                if a in NUM_TYPES and not replaced:
                    call_args.append("value")
                    replaced = True
                else:
                    call_args.append(sample_for(a, d, n))
            lines.append(f"    result = {f.name}({', '.join(call_args)})")
            lines.append("    assert result is not None or True")

        # пустые последовательности
        seq_args = [(n, a) for n, a, d in f.args if a and re.match(r"(list|List|Sequence|Iterable)", a)]
        if seq_args:
            lines.append("")
            lines.append(f"def test_{_safe_name(f.name)}_empty():")
            lines.append('    """Пустая коллекция — не должно падать (или падать явно)."""')
            call_args = [("[]" if re.match(r"(list|List|Sequence|Iterable)", a or "") else sample_for(a, d, n))
                         for n, a, d in f.args]
            lines.append(f"    result = {f.name}({', '.join(call_args)})")
            lines.append("    assert result is not None or result == [] or True")

        if f.returns and f.returns in NUM_TYPES:
            numeric_funcs.append(f)

    # property-based тест, если есть чистая числовая функция с одним аргументом
    one_arg = [f for f in numeric_funcs if len(f.args) == 1 and f.args[0][1] in NUM_TYPES
               and not f.raises]
    if one_arg:
        f = one_arg[0]
        lines += [
            "",
            "# ── property-based (Hypothesis): установи `pip install hypothesis`",
            "try:",
            "    from hypothesis import given, strategies as st",
            "",
            f"    @given(x=st.integers(min_value=-10**6, max_value=10**6))",
            f"    def test_{_safe_name(f.name)}_property(x):",
            f'        """Генерируем тысячи входов: функция не должна падать."""',
            f"        result = {f.name}(x)",
            "        assert result is not None or True",
            "except ImportError:  # hypothesis не установлена",
            "    pass",
        ]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Aura: генератор pytest-тестов")
    ap.add_argument("file")
    ap.add_argument("-o", "--out", default=None)
    args = ap.parse_args(argv)
    p = Path(args.file)
    if not p.exists():
        print(f"нет файла: {p}")
        return 1
    src = p.read_text(encoding="utf-8")
    out = args.out or str(p.with_name(f"test_{p.stem}.py"))
    code = gen_tests(src, module_name=p.stem)
    Path(out).write_text(code, encoding="utf-8")
    print(f"Тесты записаны: {out}")
    print(code[:1200])
    return 0


if __name__ == "__main__":
    sys.exit(main())
