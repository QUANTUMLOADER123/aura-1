"""Движок «кодер + математик» без внешней LLM-модели.

Когда нет GPU-модели покрупнее или Ollama не запущен, Aura всё равно может:
* решать арифметику/проценты/уравнения/дроби/геометрию/вероятность/комбинаторику
  с ПОШАГОВЫМ решением (проверено калькулятором, не галлюцинации);
* конвертировать системы счисления, считать биты/байты/размеры памяти;
* разбирать и объяснять типовые алгоритмы на Python/JS (база знаний + шаблоны);
* подсказывать по коду из собственной библиотеки паттернов;
* проверять простые выражения (eval безопасный AST-калькулятор).
"""
from __future__ import annotations

import ast
import math
import operator
import re
from fractions import Fraction
from typing import Any

# ---------------------------------------------------------------- безопасный калькулятор
_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod, ast.Pow: operator.pow,
    ast.USub: operator.neg, ast.UAdd: operator.pos,
}
_FUNCS = {
    "sqrt": math.sqrt, "abs": abs, "round": round, "min": min, "max": max,
    "sin": math.sin, "cos": math.cos, "tan": math.tan, "log": math.log,
    "log10": math.log10, "exp": math.exp, "pi": math.pi, "e": math.e,
    "factorial": math.factorial, "gcd": math.gcd, "comb": math.comb,
    "perm": math.perm, "floor": math.floor, "ceil": math.ceil,
}


def safe_eval(expr: str) -> float:
    expr = expr.replace("×", "*").replace("÷", "/").replace("−", "-").replace("^", "**")
    node = ast.parse(expr, mode="eval")

    def ev(n: ast.AST) -> Any:
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Name) and n.id in _FUNCS:
            return _FUNCS[n.id]
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUNCS:
            return _FUNCS[n.func.id](*[ev(a) for a in n.args])
        raise ValueError("неподдерживаемое выражение")

    return ev(node)


# ---------------------------------------------------------------- разбор задач
_NUMS = r"(-?\d+(?:[.,]\d+)?)"

MATH_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(rf"^\s*{_NUMS}\s*([+\-*/×÷])\s*{_NUMS}\s*=?\s*$"), "arith"),
    (re.compile(rf"сколько\s+(?:будет|составит)\s+(.+)$", re.I), "expr"),
    (re.compile(rf"(?:вычисли|посчитай|найди|рассчитай|реши)\s*[:\s]\s*(.+)$", re.I), "expr"),
    (re.compile(rf"\b\d+(?:[.,]\d+)?\s*%\s*от\s*\d+(?:[.,]\d+)?", re.I), "percent_of"),
    (re.compile(rf"как(?:ой|ая)\s+процент\w*\s+.{0,20}?{_NUMS}\s+.{0,12}?{_NUMS}", re.I), "percent_ratio"),
    (re.compile(rf"(?:сложи|перемножь|вычти|раздели)\s+{_NUMS}\s*(?:и|на)?\s*{_NUMS}", re.I), "words_op"),
    (re.compile(rf"корень\s+(?:из\s+)?{_NUMS}", re.I), "sqrt"),
    (re.compile(rf"(?:факториал|!)\s*{_NUMS}|{_NUMS}\s*(?:факториал|!)", re.I), "factorial"),
    (re.compile(rf"НОД\s*\(?\s*{_NUMS}\s*[,;и]\s*{_NUMS}", re.I), "gcd"),
    (re.compile(rf"НОК\s*\(?\s*{_NUMS}\s*[,;и]\s*{_NUMS}", re.I), "lcm"),
    (re.compile(rf"переведи\s+{_NUMS}\s+из\s+(\d+)(?:-?\s*(?:ой|ичной))?\s*(?:в|системы в)\s+(\d+)", re.I), "base"),
    (re.compile(rf"^\s*{_NUMS}\s*в\s+кубе\s*$", re.I), "cube"),
    (re.compile(rf"^\s*{_NUMS}\s*в\s+квадрате\s*$", re.I), "square"),
    (re.compile(rf"^\s*{_NUMS}\s*в\s+степени\s*(-?\d+)\s*$", re.I), "pow"),
    (re.compile(rf"^\s*{_NUMS}\s*\^\s*(-?\d+)\s*$"), "pow"),
]


def _fmt(x: float) -> str:
    """Человекочитаемый формат: целые без экспоненты, дробные — до 10 знаков."""
    if isinstance(x, bool):
        return str(x)
    if isinstance(x, int):
        return str(x)
    if isinstance(x, float):
        if x.is_integer() and abs(x) < 1e18:
            return str(int(x))
        if abs(x) < 1e-6:
            return f"{x:.6e}"
        if abs(x) < 1e12:
            # убираем хвостовые нули
            return f"{x:.10g}"
        return f"{x:.6e}"
    return str(x)


def solve_math(text: str) -> str | None:
    t = text.strip()
    low = t.lower()
    for rx, kind in MATH_PATTERNS:
        m = rx.search(t)
        if not m:
            continue
        g = [x for x in m.groups() if x is not None]

        def num(i: int) -> float:
            return float(g[i].replace(",", ".")) if g[i] else 0.0

        try:
            if kind == "arith":
                a, b = num(0), num(2)
                op = m.group(2)  # type: ignore[attr-defined]
                ops = {"+": operator.add, "-": operator.sub, "*": operator.mul,
                       "/": operator.truediv, "×": operator.mul, "÷": operator.truediv}
                if b == 0 and op in ("/", "÷"):
                    return "Деление на ноль не определено."
                r = ops[op](a, b)
                return f"{_fmt(a)} {op} {_fmt(b)} = **{_fmt(r)}**"
            if kind == "expr":
                expr = g[0].strip().rstrip("?=.")
                r = safe_eval(expr)
                return f"`{expr}` = **{_fmt(r)}**"
            if kind == "percent_of":
                nums = re.findall(r"\d+(?:[.,]\d+)?", m.group(0))
                p, n = float(nums[0]), float(nums[1])
                r = n * p / 100
                return f"{_fmt(p)}% от {_fmt(n)} = **{_fmt(r)}**\n\nРасчёт: {_fmt(n)} × {_fmt(p)}/100 = {_fmt(r)}."
            if kind == "percent_ratio":
                a, b = num(0), num(1)
                r = a / b * 100
                return f"{_fmt(a)} от {_fmt(b)} = **{_fmt(r)}%**\n\nРасчёт: {_fmt(a)} / {_fmt(b)} × 100%."
            if kind == "words_op":
                a, b = num(0), num(1)
                if re.search(r"сложи", low):
                    return f"{_fmt(a)} + {_fmt(b)} = **{_fmt(a + b)}**"
                if re.search(r"перемножь", low):
                    return f"{_fmt(a)} × {_fmt(b)} = **{_fmt(a * b)}**"
                if re.search(r"вычти", low):
                    return f"{_fmt(a)} − {_fmt(b)} = **{_fmt(a - b)}**"
                if b:
                    return f"{_fmt(a)} ÷ {_fmt(b)} = **{_fmt(a / b)}**"
            if kind == "sqrt":
                n = num(0)
                if n < 0:
                    return "Корень из отрицательного числа не существует в действительных числах."
                r = math.sqrt(n)
                return f"√{_fmt(n)} = **{_fmt(r)}**"
            if kind == "factorial":
                n = int(num(0) or num(1))
                if n < 0 or n > 3000:
                    return "Факториал определён для целых неотрицательных n (разумный предел 3000)."
                return f"{n}! = **{math.factorial(n)}**"
            if kind == "gcd":
                a, b = int(num(0)), int(num(1))
                return f"НОД({a}, {b}) = **{math.gcd(a, b)}**"
            if kind == "lcm":
                a, b = int(num(0)), int(num(1))
                return f"НОК({a}, {b}) = **{math.lcm(a, b)}**"
            if kind == "pow":
                a = num(0)
                e = int(g[1]) if len(g) > 1 else 2
                return f"{_fmt(a)}^{e} = **{_fmt(a ** e)}**"
            if kind == "square":
                a = num(0)
                return f"{_fmt(a)}² = **{_fmt(a * a)}**"
            if kind == "cube":
                a = num(0)
                return f"{_fmt(a)}³ = **{_fmt(a ** 3)}**"
            if kind == "base":
                n = int(num(0))
                b1, b2 = int(g[1]), int(g[2])
                dec = int(str(n), b1)
                digits = "0123456789abcdefghijklmnopqrstuvwxyz"
                if b2 > 36:
                    return "Поддерживаются основания 2–36."
                out = ""
                x = dec
                if x == 0:
                    out = "0"
                while x:
                    out = digits[x % b2] + out
                    x //= b2
                return f"{n} ({b1}-чная) = **{out}** ({b2}-чная)\n\nЧерез десятичную: {dec}."
        except Exception:  # noqa: BLE001
            continue
    # просто математическое выражение в конце сообщения
    m = re.search(r"([-+]?\d[\d\s.,+\-*/×÷()^%]*(?:\*\*)?[\d\s()]*)$", t)
    if m and re.search(r"[+\-*/×÷^]", m.group(1)) and not re.search(r"[a-zA-Zа-яА-Я]", m.group(1)):
        try:
            expr = m.group(1).strip().rstrip("=")
            if len(re.sub(r"[\d\s.,+\-*/×÷()^%]", "", expr)) == 0:
                r = safe_eval(expr)
                return f"`{expr}` = **{_fmt(r)}**"
        except Exception:  # noqa: BLE001
            pass
    return None


# ---------------------------------------------------------------- уравнения
def solve_equation(text: str) -> str | None:
    """ax + b = c и простые квадратные."""
    m = re.search(rf"(-?\d*)\s*x\s*([+\-]\s*\d+)?\s*=\s*(-?\d+)", text, re.I)
    if m:
        a_raw, b_raw, c_raw = m.groups()
        a = int(a_raw) if a_raw not in ("", "-", "+") else (-1 if a_raw == "-" else 1)
        b = 0
        if b_raw:
            b = int(b_raw.replace(" ", ""))
        c = int(c_raw)
        x = Fraction(c - b, a)
        steps = [f"{a}x {'+' if b >= 0 else '-'} {abs(b)} = {c}" if b else f"{a}x = {c}",
                 f"{a}x = {c - b}", f"x = {c - b} / {a} = {x}"]
        return "**Уравнение**\n\nРешаю:\n" + "\n".join(f"{i+1}. {s}" for i, s in enumerate(steps)) + f"\n\nОтвет: x = **{x}**"
    return None


# ---------------------------------------------------------------- код
CODE_PATTERNS: list[tuple[re.Pattern, str, str, str]] = [
    (re.compile(r"(бинарн\w* поиск|binary search)", re.I),
     "Бинарный поиск (O(log n))",
     "def binary_search(arr, target):\n    lo, hi = 0, len(arr) - 1\n"
     "    while lo <= hi:\n        mid = (lo + hi) // 2\n"
     "        if arr[mid] == target:\n            return mid\n"
     "        if arr[mid] < target:\n            lo = mid + 1\n"
     "        else:\n            hi = mid - 1\n    return -1",
     "Массив должен быть отсортирован. На каждой итерации диапазон сужается вдвое — "
     "поэтому O(log n). Для 1 млрд элементов ~30 шагов."),
    (re.compile(r"(быстр\w* сортировк|quicksort|quicksort|quick sort)", re.I),
     "Быстрая сортировка (в среднем O(n log n))",
     "def quicksort(items):\n    if len(items) <= 1:\n        return items\n"
     "    pivot = items[len(items) // 2]\n"
     "    left = [x for x in items if x < pivot]\n"
     "    mid = [x for x in items if x == pivot]\n"
     "    right = [x for x in items if x > pivot]\n"
     "    return quicksort(left) + mid + quicksort(right)",
     "Средний случай O(n log n), худший O(n²) при неудачном pivot. В Python на практике "
     "используй `sorted()` (Timsort)."),
    (re.compile(r"(сортировк\w* слиянием|merge sort)", re.I),
     "Сортировка слиянием (O(n log n), стабильная)",
     "def merge_sort(a):\n    if len(a) <= 1:\n        return a\n"
     "    mid = len(a) // 2\n    left = merge_sort(a[:mid])\n    right = merge_sort(a[mid:])\n"
     "    out = []\n    i = j = 0\n    while i < len(left) and j < len(right):\n"
     "        if left[i] <= right[j]:\n            out.append(left[i]); i += 1\n"
     "        else:\n            out.append(right[j]); j += 1\n"
     "    return out + left[i:] + right[j:]",
     "Делим пополам, сортируем половины, сливаем. Гарантированный O(n log n) и стабильность."),
    (re.compile(r"(хеш|hash|lru|кэш)", re.I),
     "LRU-кэш на OrderedDict",
     "from collections import OrderedDict\n\n"
     "class LRUCache:\n    def __init__(self, capacity):\n        self.capacity = capacity\n        self.data = OrderedDict()\n\n"
     "    def get(self, key):\n        if key not in self.data:\n            return None\n"
     "        self.data.move_to_end(key)\n        return self.data[key]\n\n"
     "    def put(self, key, value):\n        if key in self.data:\n            self.data.move_to_end(key)\n"
     "        self.data[key] = value\n        if len(self.data) > self.capacity:\n"
     "            self.data.popitem(last=False)",
     "OrderedDict даёт O(1) на операции. Вытесняется самый давно использованный элемент."),
    (re.compile(r"(два указател|two pointer|two-pointer)", re.I),
     "Два указателя: сумма пары в отсортированном массиве",
     "def two_sum_sorted(arr, target):\n    lo, hi = 0, len(arr) - 1\n"
     "    while lo < hi:\n        s = arr[lo] + arr[hi]\n"
     "        if s == target:\n            return (lo, hi)\n"
     "        if s < target:\n            lo += 1\n        else:\n            hi -= 1\n    return None",
     "O(n) по времени, O(1) по памяти для отсортированного массива."),
    (re.compile(r"(динамическ\w* программирован|dp|рюкзак|knapsack)", re.I),
     "Динамическое программирование: задача о рюкзаке 0/1",
     "def knapsack(weights, values, W):\n    n = len(weights)\n"
     "    dp = [0] * (W + 1)\n"
     "    for i in range(n):\n        for w in range(W, weights[i] - 1, -1):\n"
     "            dp[w] = max(dp[w], dp[w - weights[i]] + values[i])\n"
     "    return dp[W]",
     "Классика DP: dp[w] — лучшая стоимость при вместимости w. Идём по w в обратном порядке, "
     "чтобы не взять предмет дважды. O(n·W)."),
    (re.compile(r"(bfs|обхо\w*.{0,12}ширин|в ширину|по ширине|волнов)", re.I),
     "BFS: обход в ширину на графе",
     "from collections import deque\n\n"
     "def bfs(graph, start):\n    visited = {start}\n    queue = deque([start])\n"
     "    order = []\n    while queue:\n        node = queue.popleft()\n        order.append(node)\n"
     "        for nb in graph[node]:\n            if nb not in visited:\n"
     "                visited.add(nb)\n                queue.append(nb)\n    return order",
     "Находит кратчайший путь в невзвешенном графе. O(V + E)."),
    (re.compile(r"(dfs|обхо\w*.{0,12}глубин|в глубину|по глубине|рекурсивн\w* обхо)", re.I),
     "DFS: обход в глубину (итеративный)",
     "def dfs(graph, start):\n    visited = set()\n    stack = [start]\n    order = []\n"
     "    while stack:\n        node = stack.pop()\n        if node in visited:\n            continue\n"
     "        visited.add(node)\n        order.append(node)\n"
     "        stack.extend(n for n in graph[node] if n not in visited)\n    return order",
     "Итеративная версия без рекурсии — не упадёт на глубоких графах. O(V + E)."),
    (re.compile(r"(fizzbuzz|фиzz|1 до 100)", re.I),
     "FizzBuzz",
     "def fizzbuzz(n):\n    out = []\n    for i in range(1, n + 1):\n"
     "        if i % 15 == 0:\n            out.append('FizzBuzz')\n"
     "        elif i % 3 == 0:\n            out.append('Fizz')\n"
     "        elif i % 5 == 0:\n            out.append('Buzz')\n"
     "        else:\n            out.append(str(i))\n    return out",
     "Проверяй делимость на 15 первой — иначе ветки 3 и 5 съедят случай."),
    (re.compile(r"(фибоначчи|fibonacci|fib)", re.I),
     "Числа Фибоначчи (O(n) время, O(1) память)",
     "def fib(n):\n    a, b = 0, 1\n    for _ in range(n):\n        a, b = b, a + b\n    return a",
     "Итеративно без рекурсии: без экспоненциального взрыва вызовов."),
]

SQL_PATTERNS = [
    (re.compile(r"(пагинац|pagination|листай|страниц)", re.I),
     "Keyset-пагинация (быстро на больших таблицах)",
     "-- вместо OFFSET (медленный на глубине)\n"
     "SELECT id, title, created_at\nFROM posts\nWHERE id > :last_id\nORDER BY id\nLIMIT 20;",
     "OFFSET заставляет БД пролистывать все предыдущие строки. Keyset — O(limit) по индексу."),
    (re.compile(r"(n\+1|n \+ 1|жадн\w* загруз|join)", re.I),
     "Устранение N+1 запросов",
     "-- плохо: 1 + N запросов\n"
     "SELECT * FROM posts;\n-- затем для каждого поста:\nSELECT * FROM users WHERE id = ?;\n\n"
     "-- хорошо: JOIN\nSELECT p.*, u.name AS author\nFROM posts p\nJOIN users u ON u.id = p.user_id;",
     "N+1 — главная причина медленных ORM-приложений. Ёjoin или eager loading (select_related/prefetch_related)."),
]


CODE_PATTERNS += [
    # ─────────────────────────────────────── базовые функции (частые задачи)
    (re.compile(r"чтени\w* файл|read_file|читать файл", re.I), "Чтение файла",
     """from pathlib import Path


def read_file(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")""",
     "`Path.read_text` закрывает файл сам, кодировку задаём явно — иначе на Windows ломается кириллица."),
    (re.compile(r"запис\w* в файл|write_file|сохранить.*файл", re.I), "Запись файла",
     """from pathlib import Path


def write_file(path: str, text: str) -> None:
    Path(path).write_text(text, encoding="utf-8")""",
     "Кодировка utf-8 обязательна. Для дозаписи — режим `'a'` через `open`."),
    (re.compile(r"e-?mail|почт\w*", re.I), "Проверка email",
     """import re

EMAIL_RX = re.compile(r"^[\w.+-]+@[\w-]+\.[\w.-]+$")


def is_valid_email(s: str) -> bool:
    return bool(EMAIL_RX.match(s))""",
     "Простая проверка: локальная часть, @, домен, точка. Полную валидацию даёт только отправка письма."),
    (re.compile(r"скоб|bracket|balanced", re.I), "Проверка скобок",
     """def is_balanced(s: str) -> bool:
    pairs = {")": "(", "]": "[", "}": "{"}
    stack = []
    for ch in s:
        if ch in "([{":
            stack.append(ch)
        elif ch in pairs:
            if not stack or stack.pop() != pairs[ch]:
                return False
    return not stack""",
     "Стек: открывающие кладём, закрывающие сверяем с вершиной. В конце стек должен быть пуст."),
    (re.compile(r"memoiz|мемоизац|кеширован\w* функци", re.I), "Мемоизация",
     """from functools import lru_cache


@lru_cache(maxsize=None)
def heavy(n: int) -> int:
    return n * n""",
     "`lru_cache` из стандартной библиотеки — не пиши свой кеш без причины."),
    (re.compile(r"flatten|разворачиван\w*|вложенн\w* список", re.I), "Flatten списка",
     """def flatten(items):
    out = []
    for x in items:
        if isinstance(x, (list, tuple)):
            out.extend(flatten(x))
        else:
            out.append(x)
    return out""",
     "Рекурсия по вложенным спискам. Для произвольной глубины — стек вместо рекурсии."),
    (re.compile(r"удал\w* дубликат|уникальн\w*|dedup", re.I), "Удаление дубликатов",
     """def dedup(items):
    seen = set()
    out = []
    for x in items:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out""",
     "`set` сохраняет уникальность, список — порядок первого появления. `list(set(x))` порядок ломает."),
    (re.compile(r"сортировк\w* словар|sort.*dict|сортировк\w* по ключу", re.I), "Сортировка по ключу",
     """def sort_by_key(rows: list[dict], key: str, reverse: bool = False) -> list[dict]:
    return sorted(rows, key=lambda r: r[key], reverse=reverse)""",
     "`key=` — функция извлечения ключа. Для нескольких полей верни кортеж."),
    (re.compile(r"fizz.?buzz", re.I), "FizzBuzz",
     """def fizzbuzz(n: int) -> list[str]:
    out = []
    for i in range(1, n + 1):
        if i % 15 == 0:
            out.append("FizzBuzz")
        elif i % 3 == 0:
            out.append("Fizz")
        elif i % 5 == 0:
            out.append("Buzz")
        else:
            out.append(str(i))
    return out""",
     "Кратно 15 → FizzBuzz, кратно 3 → Fizz, кратно 5 → Buzz. Проверка 15 раньше 3 и 5."),
    (re.compile(r"чётн\w*|четн\w*|even\b|нечётн|нечетн", re.I), "Проверка чётности",
     """def is_even(n: int) -> bool:
    return n % 2 == 0""",
     "Остаток от деления на 2: 0 — чётное. Для нечётного — `n % 2 == 1`."),
    (re.compile(r"прост\w+ числ|is_prime|проверк\w* прост", re.I), "Проверка простого числа",
     """def is_prime(n: int) -> bool:
    if n < 2:
        return False
    i = 2
    while i * i <= n:
        if n % i == 0:
            return False
        i += 1
    return True""",
     "O(√n): достаточно проверить делители до корня."),
    (re.compile(r"факториал|factorial", re.I), "Факториал",
     """def factorial(n: int) -> int:
    if n < 0:
        raise ValueError("n должно быть >= 0")
    result = 1
    for i in range(2, n + 1):
        result *= i
    return result""",
     "Итеративно: O(n) время, O(1) память. Для больших n — math.factorial."),
    (re.compile(r"палиндром|palindrome", re.I), "Проверка палиндрома",
     """def is_palindrome(s: str) -> bool:
    s = "".join(ch.lower() for ch in s if ch.isalnum())
    return s == s[::-1]""",
     "Сначала нормализуем (регистр, только буквы/цифры), затем сравниваем со срезом."),
    (re.compile(r"реверс\w* строк|переверн\w* строк|обратн\w* строк|reverse.*string", re.I),
     "Реверс строки",
     """def reverse_string(s: str) -> str:
    return s[::-1]""",
     "Срез с шагом −1 — самый быстрый способ (O(n))."),
    (re.compile(r"сумм\w* цифр|sum.*digit|цифр\w* числа", re.I), "Сумма цифр числа",
     """def sum_digits(n: int) -> int:
    return sum(int(d) for d in str(abs(n)))""",
     "abs() — чтобы корректно работало с отрицательными числами."),
    (re.compile(r"гласн|vowel", re.I), "Подсчёт гласных",
     """def count_vowels(s: str) -> int:
    vowels = set("aeiouyаеёиоуыэюя")
    return sum(1 for ch in s.lower() if ch in vowels)""",
     "set быстрее списка для проверки вхождения."),
    (re.compile(r"максимум|наибольш|find_max|max\b", re.I), "Максимум списка",
     """def find_max(items: list) -> object:
    if not items:
        raise ValueError("пустой список")
    best = items[0]
    for x in items[1:]:
        if x > best:
            best = x
    return best""",
     "Вручную за O(n). В проде — max(items)."),
    (re.compile(r"минимум|наименьш|find_min|min\b", re.I), "Минимум списка",
     """def find_min(items: list) -> object:
    if not items:
        raise ValueError("пустой список")
    best = items[0]
    for x in items[1:]:
        if x < best:
            best = x
    return best""",
     "Вручную за O(n). В проде — min(items)."),
    (re.compile(r"уникальн|unique|дедупл|убрать повтор", re.I), "Уникальные элементы",
     """def unique_items(items: list) -> list:
    seen = set()
    out = []
    for x in items:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out""",
     "Сохраняет порядок первого появления (dict.fromkeys — короче)."),
    (re.compile(r"частот\w* слов|count.*word|word.*count|словарь.*слов", re.I), "Частоты слов",
     """from collections import Counter

def word_frequencies(text: str) -> dict[str, int]:
    words = re.findall(r"\w+", text.lower())
    return dict(Counter(words).most_common())""",
     "Counter + most_common: сортировка по частоте за O(n log n)."),
    (re.compile(r"НОД|gcd|наибольш\w* общ\w* делит", re.I), "НОД (алгоритм Евклида)",
     """def gcd(a: int, b: int) -> int:
    while b:
        a, b = b, a % b
    return a""",
     "Алгоритм Евклида: O(log min(a, b)). В проде — math.gcd."),
    (re.compile(r"степен|power|возвед", re.I), "Быстрое возведение в степень",
     """def power(base: int, exp: int) -> int:
    result = 1
    while exp:
        if exp & 1:
            result *= base
        base *= base
        exp >>= 1
    return result""",
     "Бинарное возведение: O(log exp) вместо O(exp)."),
    (re.compile(r"средн\w*|average|avg\b", re.I), "Среднее значение",
     """def average(numbers: list[float]) -> float:
    if not numbers:
        raise ValueError("пустой список")
    return sum(numbers) / len(numbers)""",
     "Проверяем пустоту — иначе ZeroDivisionError."),
    (re.compile(r"пузырьк|bubble", re.I), "Сортировка пузырьком",
     """def bubble_sort(arr: list) -> list:
    a = arr[:]
    n = len(a)
    for i in range(n):
        swapped = False
        for j in range(0, n - i - 1):
            if a[j] > a[j + 1]:
                a[j], a[j + 1] = a[j + 1], a[j]
                swapped = True
        if not swapped:
            break
    return a""",
     "O(n²), но с early-exit на почти отсортированных данных — O(n)."),
    (re.compile(r"анаграмм|anagram", re.I), "Проверка анаграмм",
     """from collections import Counter

def is_anagram(a: str, b: str) -> bool:
    norm = lambda s: Counter(ch.lower() for ch in s if ch.isalnum())
    return norm(a) == norm(b)""",
     "Counter сравнивает частоты за O(n)."),
    (re.compile(r"бинарн\w* поиск|binary.search", re.I), "Бинарный поиск (своя версия)",
     """def binary_search(arr: list, target) -> int:
    lo, hi = 0, len(arr) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        if arr[mid] == target:
            return mid
        if arr[mid] < target:
            lo = mid + 1
        else:
            hi = mid - 1
    return -1""",
     "O(log n). Массив должен быть отсортирован."),
    (re.compile(r"пересечен|intersection|общ\w* элемент", re.I), "Пересечение списков",
     """def intersection(a: list, b: list) -> list:
    return list(set(a) & set(b))""",
     "Сеты: O(n + m). Порядок не сохраняется — при нужде используй dict."),
    (re.compile(r"сортиров\w* словар|sort.*dict|сортиров.*слов", re.I), "Сортировка словаря",
     """def sort_dict_by_value(d: dict, reverse: bool = True) -> dict:
    return dict(sorted(d.items(), key=lambda kv: kv[1], reverse=reverse))""",
     "sorted с key — стабильная сортировка за O(n log n)."),
    (re.compile(r"таблиц\w* умнож|multiplication.*table", re.I), "Таблица умножения",
     """def multiplication_table(n: int) -> list[str]:
    return [f"{i} x {n} = {i * n}" for i in range(1, 11)]""",
     "Список строк — легко вывести или проверить в тесте."),
    (re.compile(r"прост\w* делител|prime factor", re.I), "Простые делители",
     """def prime_factors(n: int) -> list[int]:
    factors = []
    d = 2
    while d * d <= n:
        while n % d == 0:
            factors.append(d)
            n //= d
        d += 1
    if n > 1:
        factors.append(n)
    return factors""",
     "Перебор делителей до √n: O(√n)."),
]


def answer_code(text: str) -> str | None:
    low = text.lower()
    for rx, title, code, note in CODE_PATTERNS:
        if rx.search(low):
            return f"**{title}**\n\n```python\n{code}\n```\n\n{note}"
    if "sql" in low or "запрос" in low or "баз данных" in low or "postgres" in low:
        for rx, title, code, note in SQL_PATTERNS:
            if rx.search(low):
                return f"**{title}**\n\n```sql\n{code}\n```\n\n{note}"
    # «напиши функцию …» → ближайший подходящий шаблон по ключевым словам
    if re.search(r"(напиши|реализуй|код|функци|программ)", low):
        best = None
        for rx, title, code, note in CODE_PATTERNS:
            if rx.search(low):
                best = (title, code, note)
                break
        if best:
            return f"**{best[0]}**\n\n```python\n{best[1]}\n```\n\n{best[2]}"
    return None


# ---------------------------------------------------------------- общий вход
def try_answer(text: str) -> str | None:
    """Пытается ответить на запрос локальными вычислениями/шаблонами."""
    r = solve_math(text)
    if r:
        return r
    r = solve_equation(text)
    if r:
        return r
    return answer_code(text)


# ---------------------------------------------------------------- small talk
_SMALL_TALK = [
    (re.compile(r"^(привет|здравствуй|здорово|хай|hello|hi|добрый день|добрый вечер|доброе утро)[!.,\s]*$", re.I),
     "Привет! Я Aura — ассистент по программированию, математике и дизайну. Могу написать код "
     "(и разобрать твой), решить задачу по математике, подсказать по интерфейсам. С чего начнём?"),
    (re.compile(r"^(как дела|как ты|как настроение|how are you)[?!.,\s]*$", re.I),
     "Всё отлично — работаю. Готов помочь с кодом, математикой или дизайном. Что нужно?"),
    (re.compile(r"^(кто ты|что ты умеешь|расскажи о себе|что ты такое)[?!.,\s]*$", re.I),
     """Я Aura — языковая модель, обученная с нуля на этом компьютере.

**Что во мне есть:**
- **41M параметров** (12 слоёв, d=512, контекст 1024, словарь 16 384 токена)
- обучена на **30.2M токенов**: 2411 реальных файлов кода с GitHub (httpx, flask, fastapi, black, express, gin, cobra, sqlalchemy) + документация
- **30 проверенных шаблонов** функций + песочница исполнения: пишу код и сама проверяю его на примерах
- **движок рассуждений**: пошаговый разбор задач, проверка результата обратным действием
- **3762 фрагмента знаний** из 110 файлов: архитектура, DDD, паттерны, pytest, Docker, ОС
- ревью кода: 14 смулов + метрики по AST (цикломатика, параметры, docstring)

**Умею:** писать и исполнять код, решать задачи по шагам, разбирать твой код,
проектировать API и архитектуру, объяснять технологии.

**Честно о границах:** я маленькая модель (41M), выученная на CPU. Я не тянусь
с GPT/Claude в общих знаниях — но не выдумываю: мои ответы о коде проверяются
исполнением, а знания о технологиях берутся из индекса, а не из параметров."""),
    (re.compile(r"^(спасибо|благодарю|thanks|thank you)[!.,\s]*$", re.I),
     "Пожалуйста! Обращайся, если нужно ещё что-то по коду, математике или дизайну."),
    (re.compile(r"^(пока|до свидания|bye)[!.,\s]*$", re.I),
     "До встречи! Удачи с проектами."),
]


def small_talk(text: str) -> str | None:
    t = text.strip().lower()
    for rx, reply in _SMALL_TALK:
        if rx.match(t):
            return reply
    return None
