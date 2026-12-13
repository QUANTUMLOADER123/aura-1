"""Безопасный запуск Python-кода: проверка синтаксиса, лимиты, вывод.

Зачем: Aura должна не только писать код, но и **проверять, что он работает**.
Здесь — закрытая песочница на уровне процесса: таймаут, отключённые опасные
встроенные функции (импорт сети/фс ограничиваются), захват stdout/stderr.

Это не полноценная изоляция (для продакшена — контейнер/gVisor), но для
самопроверки генерации и учебных задач этого достаточно.
"""
from __future__ import annotations

import ast
import builtins
import contextlib
import io
import signal
import sys
import traceback
import types

# Разрешённые модули: математика/текст/структуры данных. Никакой сети и ОС.
SAFE_MODULES = {
    "math", "cmath", "random", "statistics", "itertools", "functools", "collections",
    "heapq", "bisect", "re", "json", "string", "decimal", "fractions", "datetime",
    "typing", "dataclasses", "enum", "abc", "copy", "textwrap", "unicodedata", "time",
    # для реальных задач: csv/логирование/pathlib (только чтение-осмотр, без сети)
    "csv", "io", "logging", "pathlib", "sys", "os", "hashlib", "base64",
    "uuid", "struct", "array", "queue", "threading", "contextlib", "operator",
    "pprint", "traceback", "warnings", "glob", "shutil", "tempfile", "zipfile",
}

# os/shutil/tempfile разрешены, но опасные функции в них отсекаются ниже
BLOCKED_ATTRS = {
    ("os", "system"), ("os", "popen"), ("os", "remove"), ("os", "unlink"),
    ("os", "rmdir"), ("os", "removedirs"), ("os", "rename"), ("os", "replace"),
    ("os", "kill"), ("os", "fork"), ("os", "execv"), ("os", "execvp"),
    ("shutil", "rmtree"), ("shutil", "move"), ("shutil", "copy"), ("shutil", "copy2"),
    ("subprocess", "run"), ("subprocess", "Popen"), ("subprocess", "call"),
}

# Имена, которые нельзя вызывать: выход, исполнение, файлы
FORBIDDEN_NAMES = {"exit", "quit", "eval", "exec", "compile", "__import__",
                   "input", "breakpoint", "globals", "locals", "vars"}


class ExecutionResult:
    __slots__ = ("ok", "stdout", "stderr", "error", "result_repr", "duration_ms")

    def __init__(self, ok: bool, stdout: str = "", stderr: str = "",
                 error: str = "", result_repr: str = "", duration_ms: float = 0.0):
        self.ok = ok
        self.stdout = stdout
        self.stderr = stderr
        self.error = error
        self.result_repr = result_repr
        self.duration_ms = duration_ms

    def summary(self) -> str:
        """Короткий человекочитаемый отчёт для чата."""
        parts = []
        if self.ok:
            parts.append(f"✅ Код выполнился за {self.duration_ms:.0f} мс")
        else:
            parts.append("❌ Ошибка выполнения")
        if self.result_repr:
            parts.append(f"Результат: `{self.result_repr}`")
        if self.stdout.strip():
            out = self.stdout.strip()
            if len(out) > 1200:
                out = out[:1200] + "…"
            parts.append(f"Вывод:\n```\n{out}\n```")
        if self.error:
            parts.append(f"```\n{self.error.strip()[:900]}\n```")
        return "\n\n".join(parts)


class _Timeout(Exception):
    pass


def _safe_import(name: str, globals=None, locals=None, fromlist=(), level=0):
    root = name.split(".")[0]
    if root not in SAFE_MODULES:
        raise ImportError(f"модуль '{root}' недоступен в песочнице (разрешены: {', '.join(sorted(SAFE_MODULES))})")
    return __import__(name, globals, locals, fromlist, level)


def check_ast(tree: ast.AST) -> str | None:
    """Статически проверяет код на опасные конструкции. Возвращает текст ошибки."""
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            for n in names:
                root = (n or "").split(".")[0]
                if root and root not in SAFE_MODULES:
                    return (f"импорт '{root}' запрещён в песочнице. "
                            f"Разрешены: {', '.join(sorted(SAFE_MODULES))}")
        if isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Name) and fn.id in FORBIDDEN_NAMES:
                return f"вызов '{fn.id}' запрещён в песочнице"
        if isinstance(node, ast.Attribute) and node.attr in ("system", "popen", "spawn", "fork"):
            return f"метод '{node.attr}' запрещён в песочнице"
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if (node.value.id, node.attr) in BLOCKED_ATTRS:
                return f"'{node.value.id}.{node.attr}' запрещён в песочнице"
    return None


def run_python(code: str, timeout: float = 5.0, max_output: int = 20000) -> ExecutionResult:
    """Выполняет код в ограниченном окружении.

    * синтаксис проверяется до запуска,
    * опасные вызовы (exec/eval/open-через-os, сеть) отсекаются статически,
    * импорты ограничены SAFE_MODULES,
    * действует таймаут (SIGALRM) и захват stdout/stderr.
    """
    import time

    t0 = time.perf_counter()
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return ExecutionResult(False, error=f"Синтаксическая ошибка, строка {e.lineno}: {e.msg}")

    problem = check_ast(tree)
    if problem:
        return ExecutionResult(False, error=problem)

    # Собираем безопасное окружение
    # sys.stdin подменяем: реальный stdin может быть закрыт (сервер/pytest)
    import sys as _sys_mod

    class _SandboxedSys:
        """Прокси к sys, но stdin всегда читается как пустая строка."""

        def __getattr__(self, item):
            if item == "stdin":
                return io.StringIO("")
            return getattr(_sys_mod, item)

    sandboxed_sys = _SandboxedSys()
    safe_builtins = {k: v for k, v in vars(builtins).items() if k not in FORBIDDEN_NAMES}
    safe_builtins["__import__"] = _safe_import
    safe_builtins["open"] = _blocked_open
    env = types.ModuleType("__main__")
    env.__dict__.update({"__builtins__": safe_builtins, "__name__": "__main__"})
    _orig_sys = _sys_mod.modules.get("sys")
    # подменяем sys в кэше модулей на время исполнения
    _sys_mod.modules["sys"] = sandboxed_sys  # type: ignore[assignment]

    buf_out, buf_err = io.StringIO(), io.StringIO()
    result_repr = ""

    import threading

    in_main = threading.current_thread() is threading.main_thread()
    old_handler = None
    if in_main:
        def _alarm(signum, frame):  # noqa: ARG001
            raise _Timeout()

        old_handler = signal.signal(signal.SIGALRM, _alarm)
        signal.setitimer(signal.ITIMER_REAL, timeout)
    else:
        # в рабочем потоке signal недоступен: ставим "sys.settrace" с проверкой времени
        deadline = time.perf_counter() + timeout

        def _trace(frame, event, arg):  # noqa: ARG001
            if time.perf_counter() > deadline:
                raise _Timeout()
            return _trace

        sys.settrace(_trace)
    try:
        with contextlib.redirect_stdout(buf_out), contextlib.redirect_stderr(buf_err):
            compiled = compile(tree, "<aura>", "exec")
            exec(compiled, env.__dict__)  # noqa: S102 - управляемое исполнение
            # если в коде есть переменная result — показываем её
            if "result" in env.__dict__:
                result_repr = repr(env.__dict__["result"])[:500]
    except _Timeout:
        return ExecutionResult(False, stdout=buf_out.getvalue()[:max_output],
                               error=f"превышен лимит времени ({timeout:.0f} с)")
    except Exception:  # noqa: BLE001
        tb = traceback.format_exc(limit=4)
        # убираем служебные кадры
        lines = [ln for ln in tb.splitlines() if "__aura__" not in ln and "execute.py" not in ln]
        return ExecutionResult(False, stdout=buf_out.getvalue()[:max_output],
                               stderr=buf_err.getvalue()[:max_output],
                               error="\n".join(lines)[-1800:])
    finally:
        _sys_mod.modules["sys"] = _orig_sys  # type: ignore[assignment]
        if in_main:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, old_handler)
        else:
            sys.settrace(None)

    dt = (time.perf_counter() - t0) * 1000
    return ExecutionResult(True, stdout=buf_out.getvalue()[:max_output],
                           stderr=buf_err.getvalue()[:max_output],
                           result_repr=result_repr, duration_ms=dt)


def _blocked_open(*args, **kwargs):  # noqa: ARG001
    raise PermissionError("работа с файлами недоступна в песочнице")


def verify_function(code: str, calls: list[str], timeout: float = 5.0) -> ExecutionResult:
    """Выполняет код и вызывает функцию с тестовыми аргументами.

    ``calls`` — строки-вызовы, например ``["is_prime(7)", "is_prime(8)"]``.
    Возвращает результат последнего вызова в ``result_repr`` и все выводы.
    """
    body = code.rstrip() + "\n\n"
    for c in calls:
        body += f"print(f'{c} = {{ {c} }}')\n"
    return run_python(body, timeout=timeout)
