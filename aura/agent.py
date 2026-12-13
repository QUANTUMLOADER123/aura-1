"""Агентские инструменты Aura: работа с реальным проектом на диске.

Маленькая модель не может «знать всё», но может **делать** — как агент:
прочитать файл, найти по коду, поправить, запустить тесты, посмотреть git.
Здесь собраны безопасные инструменты с границами (корень проекта, лимиты,
белый список команд) и единый интерфейс для чата.

Ключевая идея: модель/правила выбирают инструмент по намерению пользователя,
а исполняет его проверенный код здесь. Так Aura работает с твоим репозиторием,
а не выдумывает ответ.
"""
from __future__ import annotations

import os
import re
import shlex
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Что можно запускать: только безопасные команды разработки.
ALLOWED_CMDS = {
    "pytest", "python", "python3", "ruff", "black", "mypy", "flake8", "isort",
    "git", "npm", "node", "go", "cargo", "make", "ls", "cat", "head", "tail",
    "wc", "grep", "find", "tree", "du", "df", "which", "pip",
}
# Опасные подкоманды/флаги, которые запрещены даже внутри разрешённых
FORBIDDEN_PATTERNS = [
    r"\brm\b", r"\bmv\b", r"\bdd\b", r"\bmkfs", r"\bshutdown", r"\breboot",
    r"\bcurl\b", r"\bwget\b", r"\bssh\b", r"\bscp\b", r">\s*/dev/",
    r"git\s+push", r"git\s+reset\s+--hard", r"git\s+clean", r"git\s+checkout\s+\.",
    r"pip\s+install", r"npm\s+install", r"--force", r"sudo",
    # произвольное исполнение кода в обход песочницы
    r"python\d?\s+-c\b", r"python\d?\s+-m\s+(?!pytest\b|ruff\b|black\b|mypy\b|flake8\b|isort\b)\w",
    r"node\s+-e\b", r"\beval\b", r"\bexec\b", r"bash\s+-c", r"sh\s+-c",
    r">\s*\S+", r"\|\s*\S+",
]
MAX_OUTPUT = 12000
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", "dist",
             "build", ".pytest_cache", ".mypy_cache", ".ruff_cache", "data",
             "checkpoints", "logs"}


@dataclass
class ToolResult:
    ok: bool
    title: str
    body: str
    duration_ms: float = 0.0

    def render(self) -> str:
        icon = "✅" if self.ok else "❌"
        return f"{icon} **{self.title}**\n\n{self.body}"


class ProjectTools:
    """Инструменты над репозиторием: файлы, поиск, тесты, git, команды."""

    def __init__(self, root: str | Path | None = None, readonly: bool = False) -> None:
        """readonly=True — запрещает запись файлов и запуск команд.

        Веб-интерфейс работает в readonly: браузер не должен уметь
        править файлы или запускать процессы на машине пользователя.
        """
        self.root = Path(root).resolve() if root else ROOT
        self.readonly = readonly
        self._last_file: str | None = None
        self._last_offset: int = 1

    # ------------------------------------------------------------- границы
    def _resolve(self, path: str) -> Path | None:
        """Путь внутри проекта; выйти за корень нельзя."""
        p = (self.root / path).resolve() if not Path(path).is_absolute() else Path(path).resolve()
        try:
            p.relative_to(self.root)
        except ValueError:
            return None
        if p.exists():
            return p
        # пользователь мог написать ReadMe.md вместо README.md — ищем без учёта регистра
        target = p.name.lower()
        try:
            for cand in p.parent.iterdir():
                if cand.name.lower() == target:
                    return cand.resolve()
        except OSError:
            pass
        return p

    def _rel(self, p: Path) -> str:
        try:
            return str(p.relative_to(self.root))
        except ValueError:
            return str(p)

    # ------------------------------------------------------------- файлы
    def read_file(self, path: str, start: int = 1, limit: int = 200) -> ToolResult:
        t0 = time.perf_counter()
        self._last_file, self._last_offset = path, start + limit
        p = self._resolve(path)
        if p is None:
            return ToolResult(False, "Чтение файла", f"`{path}` вне корня проекта.")
        if not p.exists() or not p.is_file():
            return ToolResult(False, "Чтение файла", f"Файл `{path}` не найден.")
        try:
            lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as e:
            return ToolResult(False, "Чтение файла", f"Ошибка: {e}")
        chunk = lines[start - 1:start - 1 + limit]
        body = "\n".join(f"{start + i:>4} │ {ln}" for i, ln in enumerate(chunk))
        more = "" if start - 1 + limit >= len(lines) else \
            f"\n\n… ещё {len(lines) - (start - 1 + limit)} строк"
        return ToolResult(True, f"`{self._rel(p)}` — строки {start}–{start - 1 + len(chunk)} из {len(lines)}",
                          f"```\n{body}{more}\n```", (time.perf_counter() - t0) * 1000)

    def write_file(self, path: str, content: str) -> ToolResult:
        if self.readonly:
            return ToolResult(False, "Запись файла",
                              "В этом режиме запись запрещена (только чтение).")
        p = self._resolve(path)
        if p is None:
            return ToolResult(False, "Запись файла", f"`{path}` вне корня проекта.")
        old = p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        diff = _simple_diff(old, content)
        return ToolResult(True, f"Записан `{self._rel(p)}` ({len(content)} симв.)",
                          diff or "(содержимое не изменилось)")

    def list_dir(self, path: str = ".", depth: int = 1) -> ToolResult:
        p = self._resolve(path)
        if p is None or not p.is_dir():
            return ToolResult(False, "Список файлов", f"`{path}` — не папка в проекте.")
        rows: list[str] = []
        base_depth = len(p.parts)

        def walk(d: Path, level: int) -> None:
            if level > depth:
                return
            try:
                entries = sorted(d.iterdir(), key=lambda x: (x.is_file(), x.name.lower()))
            except OSError:
                return
            for e in entries:
                if e.name in SKIP_DIRS or e.name.startswith("."):
                    continue
                rel = e.relative_to(p)
                if e.is_dir():
                    rows.append("  " * (len(rel.parts) - 1) + f"📁 {rel.name}/")
                    walk(e, level + 1)
                else:
                    size = e.stat().st_size
                    rows.append("  " * (len(rel.parts) - 1) + f"· {rel.name} ({_human(size)})")

        walk(p, 1)
        if not rows:
            return ToolResult(False, "Список файлов", "Пусто.")
        shown = rows[:200]
        more = "" if len(rows) <= 200 else f"\n… и ещё {len(rows) - 200} объектов"
        return ToolResult(True, f"`{self._rel(p)}/` — {len(rows)} объектов",
                          "```\n" + "\n".join(shown) + more + "\n```")

    def explain_file(self, path: str) -> ToolResult:
        """Структурный разбор файла: что объявлено и что делает."""
        import ast as _ast
        p = self._resolve(path)
        if p is None or not p.is_file():
            return ToolResult(False, "Разбор файла", f"Файл `{path}` не найден.")
        text = p.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        out: list[str] = [f"Строк: {len(lines)}, символов: {len(text)}"]

        doc = _ast.get_docstring(_ast.parse(text)) if path.endswith(".py") else None
        if path.endswith(".py"):
            try:
                tree = _ast.parse(text)
            except SyntaxError as e:
                return ToolResult(False, "Разбор файла", f"Синтаксическая ошибка: {e}")
            if doc:
                out.append(f"Назначение: {doc.splitlines()[0]}")
            imports, classes, funcs = [], [], []
            for node in tree.body:
                if isinstance(node, _ast.Import):
                    imports += [a.name for a in node.names]
                elif isinstance(node, _ast.ImportFrom):
                    imports.append(f"{node.module or ''}")
                elif isinstance(node, _ast.ClassDef):
                    methods = [n.name for n in node.body if isinstance(n, _ast.FunctionDef)]
                    classes.append(f"class {node.name} — методов: {len(methods)}"
                                   + (f" ({', '.join(methods[:6])})" if methods else ""))
                elif isinstance(node, (_ast.FunctionDef, _ast.AsyncFunctionDef)):
                    args = ", ".join(a.arg for a in node.args.args)
                    ret = f" -> {_ast.unparse(node.returns)}" if node.returns else ""
                    funcs.append(f"def {node.name}({args}){ret}")
            if imports:
                out.append("Импорты: " + ", ".join(sorted(set(imports))[:12]))
            if classes:
                out.append("Классы:\n  " + "\n  ".join(classes))
            if funcs:
                out.append(f"Функции ({len(funcs)}):\n  " + "\n  ".join(funcs[:25]))
            if not (classes or funcs):
                out.append("Объявлений нет — скрипт/данные.")
        else:
            out.append(f"Тип: {p.suffix or 'без расширения'}. Первые строки:")
            out.extend("  " + ln for ln in lines[:5])
        return ToolResult(True, f"Разбор `{self._rel(p)}`", "\n".join(out))

    # ------------------------------------------------------------- поиск
    def search(self, query: str, pattern: str | None = None, max_hits: int = 40) -> ToolResult:
        """Поиск строки/регекса по файлам проекта."""
        rx = re.compile(pattern or re.escape(query), re.I)
        hits: list[str] = []
        files = 0
        for base, dirs, names in os.walk(self.root):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
            for name in names:
                if not name.endswith((".py", ".md", ".txt", ".json", ".toml", ".yaml", ".yml",
                                      ".js", ".ts", ".go", ".rs", ".html", ".css", ".sh")):
                    continue
                fp = Path(base) / name
                if fp.stat().st_size > 1_500_000:
                    continue
                files += 1
                try:
                    for i, line in enumerate(fp.read_text(encoding="utf-8", errors="replace")
                                             .splitlines(), 1):
                        if rx.search(line):
                            hits.append(f"{self._rel(fp)}:{i}: {line.strip()[:160]}")
                            if len(hits) >= max_hits:
                                break
                except OSError:
                    continue
                if len(hits) >= max_hits:
                    break
            if len(hits) >= max_hits:
                break
        if not hits:
            return ToolResult(False, f"Поиск «{query}»", f"В {files} файлах ничего не найдено.")
        return ToolResult(True, f"Поиск «{query}» — {len(hits)} совпадений",
                          "```\n" + "\n".join(hits) + "\n```")

    # ------------------------------------------------------------- команды
    def run(self, command: str, timeout: float = 120.0) -> ToolResult:
        """Запускает безопасную команду разработки в корне проекта."""
        if self.readonly:
            if not _is_readonly_safe(command):
                return ToolResult(False, "Запуск команды",
                                  "В этом режиме разрешено только чтение: "
                                  "файлы, поиск и git status/log/diff.")
        t0 = time.perf_counter()
        lowered = command.lower()
        for bad in FORBIDDEN_PATTERNS:
            if re.search(bad, lowered):
                return ToolResult(False, "Запуск команды",
                                  f"Команда отклонена: содержит запрещённое `{bad}`.")
        try:
            parts = shlex.split(command)
        except ValueError as e:
            return ToolResult(False, "Запуск команды", f"Не разобрать команду: {e}")
        if not parts:
            return ToolResult(False, "Запуск команды", "Пустая команда.")
        first = Path(parts[0]).name
        if first not in ALLOWED_CMDS:
            return ToolResult(False, "Запуск команды",
                              f"`{first}` не в списке разрешённых ({', '.join(sorted(ALLOWED_CMDS))}).")
        try:
            proc = subprocess.run(parts, cwd=self.root, capture_output=True, text=True,
                                  timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            return ToolResult(False, "Запуск команды", f"Таймаут {timeout:.0f} с.")
        except FileNotFoundError:
            return ToolResult(False, "Запуск команды", f"`{first}` не установлен.")
        out = (proc.stdout or "") + (("\n" + proc.stderr) if proc.stderr else "")
        out = out.strip()
        if len(out) > MAX_OUTPUT:
            out = out[:MAX_OUTPUT // 2] + "\n… (обрезано) …\n" + out[-MAX_OUTPUT // 2:]
        dt = (time.perf_counter() - t0) * 1000
        ok = proc.returncode == 0
        title = f"`{command}` — код {proc.returncode}"
        return ToolResult(ok, title, f"```\n{out or '(пусто)'}\n```", dt)

    # ------------------------------------------------------------- анализ проекта
    def stats(self) -> ToolResult:
        """Статистика проекта: файлы, строки, самый большой файл, TODO."""
        by_ext: dict[str, tuple[int, int]] = {}
        total_lines = total_files = todos = 0
        biggest: tuple[str, int] = ("", 0)
        for base, dirs, names in os.walk(self.root):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
            for name in names:
                ext = Path(name).suffix or "(без)"
                fp = Path(base) / name
                try:
                    if fp.stat().st_size > 3_000_000:
                        continue
                    text = fp.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                n = text.count("\n") + 1
                f, l = by_ext.get(ext, (0, 0))
                by_ext[ext] = (f + 1, l + n)
                total_files += 1
                total_lines += n
                todos += len(re.findall(r"\b(TODO|FIXME|XXX|HACK)\b", text))
                if n > biggest[1]:
                    biggest = (self._rel(fp), n)
        rows = sorted(by_ext.items(), key=lambda kv: -kv[1][1])[:12]
        body = ["| расширение | файлов | строк |", "|---|---|---|"]
        body += [f"| {e} | {f} | {l:,} |".replace(",", " ") for e, (f, l) in rows]
        body += ["", f"**Всего:** {total_files} файлов, {total_lines:,} строк".replace(",", " "),
                 f"**Самый большой:** `{biggest[0]}` ({biggest[1]} строк)",
                 f"**TODO/FIXME/HACK:** {todos}"]
        return ToolResult(True, "Статистика проекта", "\n".join(body))

    def find_todos(self, limit: int = 40) -> ToolResult:
        """Ищет TODO/FIXME/HACK по коду с контекстом."""
        hits: list[str] = []
        rx = re.compile(r"\b(TODO|FIXME|XXX|HACK)\b[^\n]{0,120}")
        for base, dirs, names in os.walk(self.root):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
            for name in names:
                if not name.endswith((".py", ".js", ".ts", ".go", ".rs", ".md", ".sh")):
                    continue
                fp = Path(base) / name
                try:
                    for i, line in enumerate(fp.read_text(encoding="utf-8", errors="replace")
                                             .splitlines(), 1):
                        if rx.search(line):
                            hits.append(f"{self._rel(fp)}:{i}: {line.strip()[:140]}")
                except OSError:
                    continue
                if len(hits) >= limit:
                    break
            if len(hits) >= limit:
                break
        if not hits:
            return ToolResult(True, "Задачи в коде", "TODO/FIXME не найдено — чисто.")
        return ToolResult(True, f"Задачи в коде: {len(hits)}",
                          "```\n" + "\n".join(hits) + "\n```")

    def check_syntax(self, path: str = ".") -> ToolResult:
        """Проверяет синтаксис всех .py файлов проекта без импорта."""
        import ast as _ast
        bad: list[str] = []
        checked = 0
        target = self._resolve(path)
        files = [target] if target and target.is_file() else (
            sorted(target.rglob("*.py")) if target and target.is_dir() else [])
        for fp in files:
            if any(part in SKIP_DIRS for part in fp.parts):
                continue
            checked += 1
            try:
                _ast.parse(fp.read_text(encoding="utf-8", errors="replace"))
            except SyntaxError as e:
                bad.append(f"{self._rel(fp)}:{e.lineno}: {e.msg}")
        if not bad:
            return ToolResult(True, f"Синтаксис: {checked} файлов — ошибок нет", "✅ Все .py файлы парсятся.")
        return ToolResult(False, f"Синтаксис: {len(bad)} ошибок в {checked} файлах",
                          "```\n" + "\n".join(bad[:30]) + "\n```")

    def dependencies(self) -> ToolResult:
        """Что импортируют модули проекта и какие внешние пакеты используются."""
        import ast as _ast
        stdlib = set(sys_mod := __import__("sys").stdlib_module_names) if hasattr(
            __import__("sys"), "stdlib_module_names") else set()
        ext: dict[str, set[str]] = {}
        for fp in sorted(self.root.glob("aura/*.py")) + sorted(self.root.glob("scripts/*.py")):
            try:
                tree = _ast.parse(fp.read_text(encoding="utf-8", errors="replace"))
            except SyntaxError:
                continue
            for node in _ast.walk(tree):
                names: list[str] = []
                if isinstance(node, _ast.Import):
                    names = [a.name.split(".")[0] for a in node.names]
                elif isinstance(node, _ast.ImportFrom) and node.module and node.level == 0:
                    names = [node.module.split(".")[0]]
                for n in names:
                    if n in ("aura", "__future__") or n in stdlib:
                        continue
                    ext.setdefault(n, set()).add(self._rel(fp))
        if not ext:
            return ToolResult(True, "Зависимости", "Внешних пакетов не найдено.")
        rows = ["| пакет | где используется |", "|---|---|"]
        for pkg, files in sorted(ext.items(), key=lambda kv: -len(kv[1])):
            rows.append(f"| {pkg} | {len(files)} файл(ов) |")
        return ToolResult(True, f"Внешние зависимости: {len(ext)}", "\n".join(rows))

    def tree_view(self, path: str = ".", depth: int = 3) -> ToolResult:
        return self.list_dir(path, depth=depth)

    def make_tests(self, path: str) -> ToolResult:
        """Генерирует pytest-тесты по реальной сигнатуре функций файла."""
        import ast as _ast
        p = self._resolve(path)
        if p is None or not p.is_file():
            return ToolResult(False, "Генерация тестов", f"Файл `{path}` не найден.")
        try:
            tree = _ast.parse(p.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError as e:
            return ToolResult(False, "Генерация тестов", f"Не распарсить: {e}")
        funcs = [(n.name, [a.arg for a in n.args.args])
                 for n in tree.body if isinstance(n, _ast.FunctionDef)
                 and not n.name.startswith("_")]
        methods: list[tuple[str, str, list[str]]] = []
        if not funcs:
            # нет функций в корне — берём публичные методы классов
            for cls in tree.body:
                if isinstance(cls, _ast.ClassDef):
                    for m in cls.body:
                        if isinstance(m, _ast.FunctionDef) and not m.name.startswith("_"):
                            methods.append((cls.name, m.name, [a.arg for a in m.args.args if a.arg != "self"]))
        if not funcs and not methods:
            return ToolResult(False, "Генерация тестов",
                              "Публичных функций и методов нет — нечего тестировать автоматически.")
        module = p.stem
        lines = [f'"""Автотесты для {self._rel(p)} — сгенерированы Aura по сигнатурам."""',
                 f"import pytest", "", f"from {module} import " + ", ".join(n for n, _ in funcs),
                 "", ""]
        for cls_name, meth, margs in methods:
            sig = ", ".join(margs) if margs else ""
            lines += [f"def test_{cls_name.lower()}_{meth}_exists():",
                      f"    \"\"\"Убеждаемся, что метод {meth} присутствует и вызываем.\"\"\"",
                      f"    from {module} import {cls_name}",
                      f"    assert callable(getattr({cls_name}, '{meth}', None))",
                      "", ""]
        for name, args in funcs:
            if not args:
                lines += [f"def test_{name}_smoke():",
                          f"    \"\"\"Проверяет, что {name}() вызывается без падения.\"\"\"",
                          f"    try:",
                          f"        {name}()",
                          f"    except TypeError:",
                          f"        pytest.skip('функция требует аргументов со смыслом')",
                          "", ""]
            else:
                params = ", ".join(f"{a}=None" for a in args)
                lines += [f"def test_{name}_smoke():",
                          f"    \"\"\"Заглушка: подставь осмысленные данные для {', '.join(args)}.\"\"\"",
                          f"    pytest.skip('нужны реальные данные для {', '.join(args)}')",
                          "", ""]
        code = "\n".join(lines)
        out_rel = f"tests/test_{module}_auto.py"
        res = self.write_file(out_rel, code)
        if not res.ok:
            return res
        what = (f"Функции: {', '.join(n for n, _ in funcs)}" if funcs else
                f"Методы классов: " + ", ".join(f"{c}.{m}" for c, m, _ in methods))
        return ToolResult(True, f"Тесты для `{self._rel(p)}` → `{out_rel}`",
                          f"{what}\n\n"
                          f"Запуск: `python -m pytest {out_rel} -q`\n\n"
                          f"⚠️ Это каркас: реальные случаи должен подтвердить человек — "
                          f"тест без данных только ловит падения, а не логику.")

    # ------------------------------------------------------------- данные
    def json_tool(self, path: str, action: str = "validate") -> ToolResult:
        """Проверяет/форматирует JSON-файл или строку."""
        import json as _json
        raw = text = None
        if path.startswith("{") or path.startswith("["):
            text = path
            label = "строка"
        else:
            p = self._resolve(path)
            if p is None or not p.is_file():
                return ToolResult(False, "JSON", f"Файл `{path}` не найден.")
            text = p.read_text(encoding="utf-8", errors="replace")
            label = self._rel(p)
        try:
            data = _json.loads(text)
        except _json.JSONDecodeError as e:
            return ToolResult(False, f"JSON: {label} — ошибка",
                              f"Строка {e.lineno}, колонка {e.colno}: {e.msg}")
        if action == "format":
            out = _json.dumps(data, ensure_ascii=False, indent=2)
            if label != "строка":
                self.write_file(path, out + "\n")
            return ToolResult(True, f"JSON: {label} — отформатирован",
                              "```json\n" + out[:3000] + "\n```")
        kind = type(data).__name__
        n = len(data) if hasattr(data, "__len__") else "—"
        keys = list(data)[:8] if isinstance(data, dict) else None
        body = f"Валидный JSON: **{kind}**, элементов: {n}"
        if keys:
            body += "\nКлючи: " + ", ".join(f"`{k}`" for k in keys)
        return ToolResult(True, f"JSON: {label} — валиден", body)

    def diff_files(self, a: str, b: str) -> ToolResult:
        """Сравнивает два файла проекта."""
        pa, pb = self._resolve(a), self._resolve(b)
        if pa is None or not pa.is_file() or pb is None or not pb.is_file():
            return ToolResult(False, "Сравнение файлов", f"Нужны два существующих файла: `{a}`, `{b}`.")
        d = _simple_diff(pa.read_text(encoding="utf-8", errors="replace"),
                         pb.read_text(encoding="utf-8", errors="replace"))
        if not d:
            return ToolResult(True, f"`{self._rel(pa)}` и `{self._rel(pb)}`",
                              "Файлы идентичны.")
        return ToolResult(True, f"Различия `{self._rel(pa)}` ↔ `{self._rel(pb)}`", d)

    def find_duplicates(self, ext: str = ".py", min_lines: int = 8) -> ToolResult:
        """Ищет похожие блоки кода (кандидаты на рефакторинг)."""
        import hashlib
        blocks: dict[str, list[str]] = {}
        for base, dirs, names in os.walk(self.root):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".")]
            for name in names:
                if not name.endswith(ext):
                    continue
                fp = Path(base) / name
                try:
                    lines = [ln.strip() for ln in fp.read_text(encoding="utf-8", errors="replace")
                             .splitlines()]
                except OSError:
                    continue
                for i in range(0, len(lines) - min_lines + 1):
                    window = [ln for ln in lines[i:i + min_lines] if ln]
                    if len(window) < min_lines or window[0].startswith(("#", "//", "@")):
                        continue
                    h = hashlib.sha1("\n".join(window).encode()).hexdigest()[:12]
                    blocks.setdefault(h, []).append(f"{self._rel(fp)}:{i + 1}")
        dups = {h: locs for h, locs in blocks.items() if len(locs) > 1}
        if not dups:
            return ToolResult(True, f"Дубликаты ({ext})", "Похожих блоков не найдено.")
        rows = [f"{locs[0]}  ≡  " + ", ".join(locs[1:]) for locs in list(dups.values())[:15]]
        return ToolResult(True, f"Похожие блоки: {len(dups)} (по {min_lines} строк)",
                          "```\n" + "\n".join(rows) + "\n```\n\n"
                          "Кандидаты на вынос в функцию — проверь глазами.")

    # ------------------------------------------------------------- git
    def git_status(self) -> ToolResult:
        return self.run("git status --short --branch")

    def git_diff(self, path: str | None = None) -> ToolResult:
        cmd = f"git diff --stat {path}" if path else "git diff --stat"
        return self.run(cmd)

    def git_log(self, n: int = 10) -> ToolResult:
        return self.run(f"git log --oneline -{n}")

    # ------------------------------------------------------------- тесты
    def run_tests(self, target: str = "tests/", extra: str = "-q") -> ToolResult:
        return self.run(f"python -m pytest {target} {extra}".strip(), timeout=300)

    # ------------------------------------------------------------- намерения
    def try_handle(self, text: str) -> ToolResult | None:
        """Понимает намерение пользователя и выполняет соответствующий инструмент.

        Возвращает None, если запрос не про работу с проектом.
        """
        low = text.lower().strip()

        # «найди дубликаты кода» — до общего поиска, иначе фраза уйдёт в search()
        if re.search(r"(дубликат\w*|повторяющ\w* (код|блок)|копипаст)", low):
            return self.find_duplicates()

        # «объясни файл X» / «что делает X» — структурный разбор кода
        m = re.search(r"(?:объясни|опиши|разбери)\s+(?:файл\s+)?([\w./-]+\.\w+)", text, re.I)
        if m:
            return self.explain_file(m.group(1))

        # «продолжи» / «дальше» — следующая порция последнего файла
        if self._last_file and re.fullmatch(r"(продолжи|дальше|ещё|еще|покажи дальше)[.!]?", low):
            p_last = self._resolve(self._last_file)
            total = len(p_last.read_text(encoding="utf-8", errors="replace").splitlines()) \
                if p_last and p_last.is_file() else 0
            if self._last_offset > total:
                return ToolResult(True, f"`{self._last_file}` — конец файла",
                                  f"Всего {total} строк, всё уже показано.")
            return self.read_file(self._last_file, start=self._last_offset, limit=200)

        # «покажи файл X» / «что в файле X» (путь берём из исходного текста — важен регистр)
        m = re.search(r"(?:покажи|прочитай|открой|что в|посмотри)\s+(?:файл\s+)?"
                      r"([\w./-]+\.\w+)", text, re.I)
        if m:
            return self.read_file(m.group(1))

        # «найди X» / «где используется X» / «поиск X»
        m = re.search(r"(?:найди|где используется|где определён|поищи|поиск)\s+[«\"']?([^»\"'\n]+)", text, re.I)
        if m and not re.search(r"(в интернете|в сети|в базе|в знаниях|в документации)", low):
            q = m.group(1).strip()
            return self.search(q)

        # «создай файл X с ...» / «запиши в X: ...» — с показом диффа
        m = re.search(r"(?:создай|запиши|сохрани)\s+(?:файл\s+|в\s+файл\s+|в\s+)?([\w./-]+\.\w+)[ \t]*"
                      r"(?:(?:с\s+)?(?:содержимым|текстом|кодом)[ \t]*)?[:—-]?[ \t]*(.+)$",
                      text, re.I | re.DOTALL)
        if m:
            if self.readonly:
                return ToolResult(False, "Запись файла",
                                  "В этом режиме запись запрещена (только чтение).")
            path, body = m.group(1), m.group(2)
            mb = re.search(r"```\w*\n([\s\S]+?)```", body)
            if mb:
                body = mb.group(1)
            return self.write_file(path, body if body.endswith("\n") else body + "\n")

        # «статистика проекта» / «сколько строк кода»
        if re.search(r"(статистик\w*\s+(проект|кода|репозитор)|сколько\s+строк|размер\s+кода|"
                     r"loc\b|lines of code)", low):
            return self.stats()

        # «какие TODO» / «что осталось сделать»
        if re.search(r"(todo|fixme|что\s+(осталось|не\s+сделано)|задач\w*\s+в\s+коде)", low):
            return self.find_todos()

        # «проверь json» / «отформатируй json X»
        m = re.search(r"(?:проверь|валидируй)\s+json\s+(?:файл\s+)?([\w./-]+\.json)", text, re.I)
        if m:
            return self.json_tool(m.group(1))
        m = re.search(r"(?:отформатируй|форматируй|pretty)\s+(?:json\s+)?(?:файл\s+)?([\w./-]+\.json)",
                      text, re.I)
        if m:
            return self.json_tool(m.group(1), action="format")

        # «сравни файлы A и B»
        m = re.search(r"(?:сравни|diff|разница)\s+(?:файлы?\s+)?([\w./-]+\.\w+)\s+(?:и|с|vs\.?)\s+"
                      r"([\w./-]+\.\w+)", text, re.I)
        if m:
            return self.diff_files(m.group(1), m.group(2))

        # «напиши тесты для файла X»
        m = re.search(r"(?:напиши|сгенерируй|создай|сделай)\s+тест\w*\s+(?:для|к)\s+(?:файл\w*\s+)?"
                      r"([\w./-]+\.py)", text, re.I)
        if m:
            return self.make_tests(m.group(1))

        # «проверь синтаксис» / «весь код парсится?»
        if re.search(r"(проверь\s+синтаксис|синтаксис\w*\s+проект|все\s+файлы\s+парсятся|"
                     r"есть\s+ли\s+синтаксическ)", low):
            return self.check_syntax()

        # «какие зависимости» / «какие пакеты используются»
        if re.search(r"(зависимост\w*|какие\s+пакеты|какие\s+библиотеки\s+использ|requirements)", low):
            return self.dependencies()

        # «сколько тестов в проекте» — реальный подсчёт по файлам
        # «сколько тестов писать» — это теория, не подсчёт по проекту
        if re.search(r"сколько\s+тестов\s+(писать|нужно|надо|делать|считать)", low):
            return None
        if re.search(r"(сколько\s+тестов\s+в\s+проект|число\s+тестов|count.*test)", low):
            total = 0
            for fp in self.root.glob("tests/test_*.py"):
                try:
                    total += sum(1 for ln in fp.read_text(encoding="utf-8", errors="replace")
                                 .splitlines() if ln.lstrip().startswith("def test_"))
                except OSError:
                    continue
            return ToolResult(True, f"Тестов в проекте: {total}",
                              "Посчитано по `def test_*` в `tests/test_*.py`. "
                              "Запуск: `python -m pytest tests/ -q`.")

        # «какая версия Python нужна» — из конфигурации проекта
        if re.search(r"(версия\s+python|python\s+версия|requires-python|какой\s+python)", low):
            for cfg in ("pyproject.toml", "setup.py", "requirements.txt", "runtime.txt"):
                p_cfg = self.root / cfg
                if not p_cfg.exists():
                    continue
                text = p_cfg.read_text(encoding="utf-8", errors="replace")
                m = re.search(r"requires-python\s*=\s*[\"']([^\"']+)", text)
                if m:
                    return ToolResult(True, "Версия Python (pyproject.toml)",
                                      f"`requires-python = {m.group(1)}`")
                m = re.search(r"python_requires\s*=\s*[\"']([^\"']+)", text)
                if m:
                    return ToolResult(True, "Версия Python (setup.py)",
                                      f"`python_requires = {m.group(1)}`")
            import sys as _sys
            return ToolResult(True, "Версия Python",
                              f"В конфигурации не зафиксирована. Текущая: "
                              f"{_sys.version.split()[0]}.")

        # «где в проекте обрабатывается X» — ищем по ключевым словам
        m = re.search(r"где\s+(?:в\s+проекте\s+)?(?:обрабатывается|реализован\w*|находится|лежит|"
                      r"определ[её]н\w*)\s+(.+)$", low)
        if m:
            kw = m.group(1).strip(" ?.!")
            syn = {"исполнение кода": "run_python", "песочница": "run_python",
                   "поиск по коду": "def search", "тесты": "def run_tests",
                   "чат": "def answer", "токенизатор": "BPETokenizer",
                   "база знаний": "KnowledgeBase"}
            query = syn.get(kw, kw)
            return self.search(query, max_hits=15)

        # «запусти тесты»
        if re.search(r"(запусти|прогони|проверь)\s+(все\s+)?тест", low) or low in ("тесты", "pytest"):
            return self.run_tests()

        # справочные вопросы «что такое git status» — это про объяснение, не про запуск
        if re.search(r"(что такое|что значит|как работает|что делает|зачем нужен)\s+git", low):
            return None
        if re.search(r"(что такое|что значит|как работает|что делает)\s+(тест|pytest|поиск)", low):
            return None

        # «git status» / «что изменилось» / «последние коммиты»
        if re.search(r"(git\s+status|что изменилось|какие изменения|статус git|git\s+статус)", low):
            return self.git_status()
        if re.search(r"(последние коммиты|git\s+log|история коммитов|что коммитил)", low):
            return self.git_log()
        if re.search(r"(git\s+diff|покажи diff|дифф|что поменялось в коде)", low):
            return self.git_diff()

        # «покажи структуру» / «дерево проекта»
        if re.search(r"(структур\w+\s+(проекта|репозитория|папки|каталога)|дерево\s+(проекта|файлов)|"
                     r"список файлов|что в проекте)", low):
            target = "."
            m2 = re.search(r"(?:в|папк[еи]\s+)([\w./-]+)", low)
            if m2:
                target = m2.group(1)
            return self.list_dir(target, depth=2)

        # «запусти <разрешённую команду>»
        m = re.search(r"(?:запусти|выполни)\s+`?([a-z][\w./-]*(?:\s+[-\w./=]+)*)`?$", low)
        if m and Path(m.group(1).split()[0]).name in ALLOWED_CMDS:
            return self.run(m.group(1))

        return None


def _is_readonly_safe(command: str) -> bool:
    """Безопасные для веба команды: только чтение состояния."""
    parts = command.strip().split()
    if not parts:
        return False
    if parts[0] == "git" and len(parts) > 1 and parts[1] in {"status", "log", "diff", "show", "branch"}:
        return True
    return parts[0] in {"ls", "cat", "head", "tail", "wc", "du", "df", "which", "tree"}


def _human(size: int) -> str:
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if size < 1024:
            return f"{size:.0f} {unit}"
        size //= 1024
    return f"{size} ТБ"


def _simple_diff(old: str, new: str, context: int = 2) -> str:
    """Короткий unified-дифф без внешних зависимостей."""
    import difflib
    if old == new:
        return ""
    diff = list(difflib.unified_diff(old.splitlines(), new.splitlines(),
                                     fromfile="было", tofile="стало", lineterm="", n=context))
    if not diff:
        return ""
    return "```diff\n" + "\n".join(diff[:120]) + ("\n…" if len(diff) > 120 else "") + "\n```"
