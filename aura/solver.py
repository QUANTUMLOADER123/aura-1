"""Автономный решатель задач: план → код → запуск → исправление ошибок.

Это «руки» Aura для настоящей работы: получив задачу вида
«напиши скрипт, который считает статистику по файлу», она:
1. строит план,
2. пишет файл в отдельной папке (`sandbox/`),
3. запускает его в песочнице исполнения (aura/execute.py),
4. если упало — читает ошибку и **пробует исправление** по известным шаблонам,
5. показывает историю попыток и результат.

Главное отличие от «болтовни»: результат проверяется запуском, а не обещанием.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from .execute import ExecutionResult, run_python

ROOT = Path(__file__).resolve().parent.parent
SANDBOX = ROOT / "sandbox"


@dataclass
class Attempt:
    n: int
    code: str
    result: ExecutionResult


@dataclass
class SolveReport:
    task: str
    attempts: list[Attempt] = field(default_factory=list)
    saved_path: Path | None = None

    @property
    def ok(self) -> bool:
        return bool(self.attempts) and self.attempts[-1].result.ok

    def render(self) -> str:
        if not self.attempts:
            return "Не удалось построить программу по задаче."
        last = self.attempts[-1]
        head = (f"{'✅' if self.ok else '❌'} **Задача:** {self.task}\n\n"
                f"Попыток: **{len(self.attempts)}** · "
                f"{'работает' if self.ok else 'не заработало'}")
        body = ["", "```python", last.code.rstrip(), "```"]
        if self.ok:
            out = last.result.stdout.strip()
            if out:
                body += ["", "**Вывод:**", "```", out[:2000], "```"]
        else:
            err = (last.result.error or last.result.stdout or "нет деталей")[-1500:]
            body += ["", "**Последняя ошибка:**", "```", err, "```"]
        if self.saved_path is not None:
            body += ["", f"Файл сохранён: `{self.saved_path}`"]
        if len(self.attempts) > 1:
            body += ["", "**Как исправлялось:**"]
            for a in self.attempts[:-1]:
                r = a.result
                reason = "ошибка" if not r.ok else "выполнилось"
                short = (r.error or "").strip().splitlines()[-1][:100] if not r.ok else \
                        (r.stdout or "").strip().splitlines()[0][:100] if r.stdout else ""
                body.append(f"- попытка {a.n}: {reason} — {short}")
        return head + "\n" + "\n".join(body)


# ---------------------------------------------------------------- шаблоны
@dataclass
class Template:
    rx: re.Pattern
    name: str
    code: str
    notes: str = ""


TEMPLATES: list[Template] = [
    Template(
        re.compile(r"(статистик|кол\\w*во строк|сколько строк|word.?count|подсч[её]т.*файл)", re.I),
        "статистика по тексту",
        '''"""Статистика по тексту: строки, слова, символы, частые слова."""
import re
import sys
from collections import Counter


def text_stats(text: str) -> dict:
    lines = text.splitlines()
    words = re.findall(r"\\w+", text.lower())
    return {
        "строк": len(lines),
        "непустых строк": sum(1 for ln in lines if ln.strip()),
        "слов": len(words),
        "символов": len(text),
        "частые": Counter(words).most_common(5),
    }


SAMPLE = """Aura учится на реальном коде.
Она проверяет свой код запуском.
Код — это доказательство."""

if __name__ == "__main__":
    if sys.argv[1:]:
        data = open(sys.argv[1], encoding="utf-8").read()
    else:
        data = sys.stdin.read() or SAMPLE
    for k, v in text_stats(data).items():
        print(f"{k}: {v}")
''',
    ),
    Template(
        re.compile(r"(json.*(формат|провер|валид)|провер.*json)", re.I),
        "проверка JSON",
        '''import json
import sys


def validate_json(text: str) -> tuple[bool, str]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        return False, f"ошибка на строке {e.lineno}, колонке {e.colno}: {e.msg}"
    return True, f"валидный JSON: {type(data).__name__}, элементов: {len(data) if hasattr(data, '__len__') else '—'}"


SAMPLE = '{"name": "Aura", "версия": 1, "готово": true}'

if __name__ == "__main__":
    raw = sys.stdin.read() or SAMPLE
    ok, msg = validate_json(raw)
    print(("✅ " if ok else "❌ ") + msg)
''',
    ),
    Template(
        re.compile(r"(файл\\w*.*(размер|больш|список)|найти.*файл|walk|дерево файл)", re.I),
        "обход файлов",
        '''from pathlib import Path


def find_files(root: str = ".", pattern: str = "*", max_files: int = 100) -> list[tuple[str, int]]:
    out = []
    for p in sorted(Path(root).rglob(pattern)):
        if p.is_file():
            out.append((str(p), p.stat().st_size))
            if len(out) >= max_files:
                break
    return out


if __name__ == "__main__":
    for path, size in find_files(".", "*.py"):
        print(f"{size:>8}  {path}")
''',
    ),
    Template(
        re.compile(r"(csv|таблиц\\w*|разобрать.*строк\\w*|парсинг.*данных)", re.I),
        "чтение CSV",
        '''import csv
import io


def read_csv(text: str) -> list[dict]:
    return list(csv.DictReader(io.StringIO(text)))


if __name__ == "__main__":
    sample = "name,age\\nАня,25\\nБорис,31\\n"
    rows = read_csv(sample)
    print(f"строк: {len(rows)}")
    for r in rows:
        print(r)
''',
    ),
    Template(
        re.compile(r"(логир|logging|лог\\w*)", re.I),
        "настройка логирования",
        '''import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
)
log = logging.getLogger("app")

if __name__ == "__main__":
    log.info("приложение запущено")
    log.warning("это предупреждение")
    try:
        1 / 0
    except ZeroDivisionError:
        log.exception("поймали деление на ноль")
''',
    ),
    Template(
        re.compile(r"(таймер|замер\\w* время|сколько времени|benchmark|замер производительност)", re.I),
        "замер времени",
        '''import time
from functools import wraps


def timed(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        t0 = time.perf_counter()
        result = fn(*args, **kwargs)
        dt = (time.perf_counter() - t0) * 1000
        print(f"{fn.__name__}: {dt:.1f} мс")
        return result
    return wrapper


@timed
def slow_sum(n: int) -> int:
    return sum(i * i for i in range(n))


if __name__ == "__main__":
    print(slow_sum(100_000))
''',
    ),
    Template(
        re.compile(r"(retry|повтор\\w*|попытк\\w*.*сеть|надёжн\\w* вызов)", re.I),
        "повтор с backoff",
        '''import time


def retry(times: int = 3, delay: float = 0.5, backoff: float = 2.0):
    def deco(fn):
        def wrapper(*args, **kwargs):
            wait = delay
            for attempt in range(1, times + 1):
                try:
                    return fn(*args, **kwargs)
                except Exception as exc:
                    if attempt == times:
                        raise
                    print(f"попытка {attempt} упала: {exc}; ждём {wait:.1f} с")
                    time.sleep(wait)
                    wait *= backoff
        return wrapper
    return deco


calls = 0


@retry(times=3, delay=0.01)
def flaky():
    global calls
    calls += 1
    if calls < 3:
        raise RuntimeError("временная ошибка")
    return "успех"


if __name__ == "__main__":
    print(flaky())
''',
    ),
]


def _fix_common(code: str, error: str) -> str | None:
    """Пытается исправить известную ошибку в коде. Возвращает новый код или None."""
    err_low = error.lower()
    # забыли import re, но используем re.
    if "name 're' is not defined" in error and "import re" not in code:
        return "import re\n" + code
    if "name 'sys' is not defined" in error and "import sys" not in code:
        return "import sys\n" + code
    if "name 'json' is not defined" in error and "import json" not in code:
        return "import json\n" + code
    if "name 'time' is not defined" in error and "import time" not in code:
        return "import time\n" + code
    if "name 'Path' is not defined" in error and "from pathlib import Path" not in code:
        return "from pathlib import Path\n" + code
    # деление на ноль в демо — оборачиваем
    if "zerodivisionerror" in err_low and "try:" not in code:
        return None  # не правим логику вслепую
    return None


def solve(task: str, allow_save: bool = True, timeout: float = 8.0) -> SolveReport:
    """Решает задачу по шаблону, проверяя результат запуском (до 3 попыток)."""
    report = SolveReport(task=task)
    tpl = next((t for t in TEMPLATES if t.rx.search(task)), None)
    if tpl is None:
        return report

    code = tpl.code
    for n in (1, 2, 3):
        res = run_python(code, timeout=timeout)
        report.attempts.append(Attempt(n, code, res))
        if res.ok:
            if allow_save:
                SANDBOX.mkdir(exist_ok=True)
                slug = re.sub(r"[^\w]+", "_", tpl.name)[:40].strip("_")
                path = SANDBOX / f"{slug}.py"
                path.write_text(code, encoding="utf-8")
                report.saved_path = path.relative_to(ROOT)
            break
        fixed = _fix_common(code, res.error)
        if fixed is None or fixed == code:
            break
        code = fixed
    return report


def can_solve(task: str) -> bool:
    return any(t.rx.search(task) for t in TEMPLATES)
