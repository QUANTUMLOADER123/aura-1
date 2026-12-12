"""Генерирует корпус для кодинга и математики (полностью офлайн).

Что создаётся:
1. Задачи по математике с пошаговыми решениями (арифметика, проценты, дроби,
   уравнения, геометрия, вероятность, комбинаторика). Сотни тысяч примеров.
2. Задачи по программированию с решениями (Python, JS): алгоритмы, структуры
   данных, типовые паттерны — шаблоны с вариациями и корректным кодом.
3. Мини-«учебник» по математике и программированию — формулы, правила, примеры.

Всё детерминировано (seed) и генерируется за минуты. Это даёт модели:
числа, арифметику, структуру решений, стиль кода, комментарии.

Запуск: python scripts/make_code_corpus.py --math 40000 --code 15000 --out data/processed_raw
"""
from __future__ import annotations

import argparse
import math
import random
import sys
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- математика
def gen_arith(rng: random.Random) -> str:
    a, b = rng.randint(2, 999), rng.randint(2, 999)
    op = rng.choice(["+", "-", "*"])
    if op == "+":
        r = a + b
        s = f"{a} + {b} = {r}"
    elif op == "-":
        r = a - b
        s = f"{a} - {b} = {r}"
    else:
        a, b = rng.randint(2, 99), rng.randint(2, 99)
        r = a * b
        s = f"{a} × {b} = {r}"
    return (f"Задача: Вычисли {a} {op} {b}.\n"
            f"Решение: {s}.\n"
            f"Ответ: {r}.")


def gen_percent(rng: random.Random) -> str:
    p = rng.choice([5, 10, 12, 15, 20, 25, 30, 40, 50, 60, 75, 80, 90])
    n = rng.randint(100, 5000) // 10 * 10
    r = n * p / 100
    if rng.random() < 0.5:
        return (f"Задача: Найди {p}% от числа {n}.\n"
                f"Решение: {p}% = {p}/100. {n} × {p}/100 = {n * p}/100 = {r:g}.\n"
                f"Ответ: {r:g}.")
    return (f"Задача: Сколько процентов составляет число {r:g} от {n}?\n"
            f"Решение: ({r:g} / {n}) × 100% = {p}%.\n"
            f"Ответ: {p}%.")


def gen_fraction(rng: random.Random) -> str:
    a = Fraction(rng.randint(1, 9), rng.randint(2, 12))
    b = Fraction(rng.randint(1, 9), rng.randint(2, 12))
    op = rng.choice(["+", "-", "*", "/"])
    if op == "+":
        r = a + b
    elif op == "-":
        r = a - b
    elif op == "*":
        r = a * b
    else:
        if b == 0:
            b = Fraction(1, 2)
        r = a / b
    return (f"Задача: Вычисли {a} {op} {b}.\n"
            f"Решение: приводим к общему знаменателю и {op} числители/числитель-знаменатель.\n"
            f"Ответ: {r}.")


def gen_linear(rng: random.Random) -> str:
    a, x0, b = rng.randint(2, 12), rng.randint(-20, 20), rng.randint(-30, 30)
    c = a * x0 + b
    sign = "+" if b >= 0 else "-"
    return (f"Задача: Реши уравнение {a}x {sign} {abs(b)} = {c}.\n"
            f"Решение:\n"
            f"  {a}x = {c} {'-' if b >= 0 else '+'} {abs(b)}\n"
            f"  {a}x = {c - b}\n"
            f"  x = {c - b} / {a} = {x0}\n"
            f"Ответ: x = {x0}.")


def gen_quadratic(rng: random.Random) -> str:
    r1, r2 = rng.randint(-9, 9), rng.randint(-9, 9)
    b = -(r1 + r2)
    c = r1 * r2
    D = b * b - 4 * c
    s = math.isqrt(D) if D >= 0 else 0
    return (f"Задача: Реши x² {('+' if b >= 0 else '-')} {abs(b)}x "
            f"{('+' if c >= 0 else '-')} {abs(c)} = 0.\n"
            f"Решение: D = b² - 4ac = {b*b} - 4·1·({c}) = {D}.\n"
            f"корни: x = (-b ± √D)/2 = ({-b} ± {math.sqrt(D):.0f})/2 → x₁={r1}, x₂={r2}.\n"
            f"Ответ: x₁ = {r1}, x₂ = {r2}.")


def gen_geometry(rng: random.Random) -> str:
    kind = rng.choice(["circle", "rect", "triangle", "box"])
    if kind == "circle":
        r = rng.randint(2, 30)
        return (f"Задача: Найди площадь круга радиуса {r}.\n"
                f"Решение: S = πr² = π·{r}² ≈ {math.pi * r * r:.2f}.\n"
                f"Ответ: {math.pi * r * r:.2f}.")
    if kind == "rect":
        a, b = rng.randint(2, 40), rng.randint(2, 40)
        return (f"Задача: Найди площадь и периметр прямоугольника {a}×{b}.\n"
                f"Решение: S = a·b = {a*b}; P = 2(a+b) = {2*(a+b)}.\n"
                f"Ответ: S = {a*b}, P = {2*(a+b)}.")
    if kind == "triangle":
        a, h = rng.randint(2, 30), rng.randint(2, 30)
        return (f"Задача: Площадь треугольника с основанием {a} и высотой {h}.\n"
                f"Решение: S = ½·a·h = ½·{a}·{h} = {a*h/2:g}.\n"
                f"Ответ: {a*h/2:g}.")
    a, b, c = rng.randint(2, 20), rng.randint(2, 20), rng.randint(2, 20)
    return (f"Задача: Объём прямоугольного параллелепипеда {a}×{b}×{c}.\n"
            f"Решение: V = a·b·c = {a*b*c}.\n"
            f"Ответ: {a*b*c}.")


def gen_probability(rng: random.Random) -> str:
    m = rng.randint(2, 6)
    k = rng.randint(1, m)
    n, f = rng.randint(20, 200), rng.randint(1, 20)
    if rng.random() < 0.5:
        return (f"Задача: В урне {m} шаров, из них {k} красных. Вероятность вытащить красный.\n"
                f"Решение: P = {k}/{m} ≈ {k/m:.3f}.\n"
                f"Ответ: {k}/{m} ≈ {k/m:.3f}.")
    return (f"Задача: Вероятность попадания {f}%. Сколько попаданий в {n} попытках в среднем?\n"
            f"Решение: {n} × {f}/100 = {n*f/100:g}.\n"
            f"Ответ: ≈ {n*f/100:g}.")


def gen_combinatorics(rng: random.Random) -> str:
    n = rng.randint(5, 15)
    k = rng.randint(2, min(6, n))
    C = math.comb(n, k)
    A = math.perm(n, k)
    if rng.random() < 0.5:
        return (f"Задача: Сколькими способами выбрать {k} элементов из {n} (без учёта порядка)?\n"
                f"Решение: C({n},{k}) = {n}!/({k}!·({n}-{k})!) = {C}.\n"
                f"Ответ: {C}.")
    return (f"Задача: Сколько упорядоченных наборов из {k} элементов по {n}?\n"
            f"Решение: A({n},{k}) = {n}!/({n}-{k})! = {A}.\n"
            f"Ответ: {A}.")


MATH_GENS = [gen_arith, gen_percent, gen_fraction, gen_linear, gen_quadratic,
             gen_geometry, gen_probability, gen_combinatorics]


# ---------------------------------------------------------------- код
CODE_SNIPPETS = [
    ("Чётность числа", "def is_even(n):\n    return n % 2 == 0", "return n % 2 == 0"),
    ("Факториал", "def factorial(n):\n    result = 1\n    for i in range(2, n + 1):\n        result *= i\n    return result", "цикл от 2 до n"),
    ("Числа Фибоначчи", "def fib(n):\n    a, b = 0, 1\n    for _ in range(n):\n        a, b = b, a + b\n    return a", "O(n) по времени, O(1) по памяти"),
    ("Палиндром", "def is_palindrome(s):\n    s = ''.join(ch.lower() for ch in s if ch.isalnum())\n    return s == s[::-1]", "фильтрация и срез"),
    ("Максимум в списке", "def find_max(items):\n    if not items:\n        raise ValueError('пустой список')\n    best = items[0]\n    for x in items[1:]:\n        if x > best:\n            best = x\n    return best", "линейный поиск"),
    ("Сортировка пузырьком", "def bubble_sort(a):\n    a = a[:]\n    n = len(a)\n    for i in range(n):\n        for j in range(0, n - i - 1):\n            if a[j] > a[j + 1]:\n                a[j], a[j + 1] = a[j + 1], a[j]\n    return a", "O(n²)"),
    ("Бинарный поиск", "def binary_search(arr, target):\n    lo, hi = 0, len(arr) - 1\n    while lo <= hi:\n        mid = (lo + hi) // 2\n        if arr[mid] == target:\n            return mid\n        if arr[mid] < target:\n            lo = mid + 1\n        else:\n            hi = mid - 1\n    return -1", "O(log n)"),
    ("Частоты элементов", "from collections import Counter\n\ndef frequencies(items):\n    return Counter(items)", "подсчёт через Counter"),
    ("Сумма цифр", "def digit_sum(n):\n    return sum(int(d) for d in str(abs(n)))", "через строку"),
    ("Переворот строки", "def reverse_string(s):\n    return s[::-1]", "срез"),
    ("НОД", "def gcd(a, b):\n    a, b = abs(a), abs(b)\n    while b:\n        a, b = b, a % b\n    return a", "алгоритм Евклида"),
    ("Проверка простого числа", "def is_prime(n):\n    if n < 2:\n        return False\n    i = 2\n    while i * i <= n:\n        if n % i == 0:\n            return False\n        i += 1\n    return True", "проверка до √n"),
    ("Уникальные элементы", "def unique(items):\n    seen = set()\n    out = []\n    for x in items:\n        if x not in seen:\n            seen.add(x)\n            out.append(x)\n    return out", "сохранение порядка"),
    ("Слияние словарей", "def merge_dicts(*dicts):\n    result = {}\n    for d in dicts:\n        result.update(d)\n    return result", "update"),
    ("Разбиение на пары", "def pairs(items):\n    return [(items[i], items[i + 1]) for i in range(0, len(items) - 1, 2)]", "шаг 2"),
]

CODE_TEMPLATES = [
    'Задача: Напиши функцию на Python: {desc}.\n\nРешение:\n```python\n{code}\n```\nПояснение: {note}.',
    'Задача: Реализуй на Python — {desc}.\n\n```python\n{code}\n```\n\nПочему так: {note}.',
    'Вопрос: как реализовать «{desc}» на Python?\n\nОтвет:\n```python\n{code}\n```\n\nРаботает за счёт: {note}.',
]

JS_SNIPPETS = [
    ("Проверка на массив", "const isArray = (x) => Array.isArray(x);"),
    ("Дебаунс", "function debounce(fn, ms) {\n  let t;\n  return (...args) => {\n    clearTimeout(t);\n    t = setTimeout(() => fn(...args), ms);\n  };\n}"),
    ("Глубокое копирование", "const clone = (obj) => structuredClone(obj);"),
    ("Сумма массива", "const sum = (arr) => arr.reduce((acc, x) => acc + x, 0);"),
    ("Уникальные элементы", "const unique = (arr) => [...new Set(arr)];"),
    ("Группировка", "const groupBy = (arr, key) =>\n  arr.reduce((acc, x) => {\n    (acc[x[key]] ||= []).push(x);\n    return acc;\n  }, {});"),
]

JS_TEMPLATES = [
    'Задача: Напиши на JavaScript: {desc}.\n\nРешение:\n```js\n{code}\n```',
    'Вопрос: как на JS сделать «{desc}»?\n\n```js\n{code}\n```',
]


def gen_code_doc(rng: random.Random) -> str:
    if rng.random() < 0.25:
        desc, code = rng.choice(JS_SNIPPETS)
        return rng.choice(JS_TEMPLATES).format(desc=desc, code=code)
    desc, code, note = rng.choice(CODE_SNIPPETS)
    return rng.choice(CODE_TEMPLATES).format(desc=desc, code=code, note=note)


# ---------------------------------------------------------------- учебник
TEXTBOOK = """# Краткий справочник: математика

## Арифметика
a + b — сложение, a - b — вычитание, a × b — умножение, a / b — деление.
Порядок операций: скобки → степени → умножение/деление → сложение/вычитание.
Признаки делимости: на 2 — чётность; на 3 — сумма цифр делится на 3; на 5 — оканчивается на 0 или 5.

## Дроби и проценты
a/b + c/d = (ad + bc)/(bd). a/b × c/d = ac/bd. a/b ÷ c/d = ad/bc.
Проценты: p% от N = N·p/100. Доля: часть/целое × 100%.

## Степени и корни
aᵐ·aⁿ = aᵐ⁺ⁿ; aᵐ/aⁿ = aᵐ⁻ⁿ; (aᵐ)ⁿ = aᵐⁿ; a⁰ = 1; a⁻ⁿ = 1/aⁿ.
√(ab) = √a·√b; √(a/b) = √a/√b.

## Уравнения
Линейное ax + b = c → x = (c − b)/a.
Квадратное ax² + bx + c = 0 → D = b² − 4ac; x = (−b ± √D)/(2a).
Теорема Виета: x₁ + x₂ = −b/a; x₁x₂ = c/a.

## Геометрия
Площадь: круг S = πr²; треугольник S = ½ah; прямоугольник S = ab; трапеция S = (a+b)h/2.
Периметр круга: C = 2πr. Объём шара V = 4/3·πr³; цилиндра V = πr²h.
Пифагор: c² = a² + b².

## Вероятность и комбинаторика
P = благоприятные/все исходы (0 ≤ P ≤ 1). P(A и B) = P(A)·P(B) для независимых.
Перестановки: n!; сочетания: C(n,k) = n!/(k!(n−k)!); размещения: A(n,k) = n!/(n−k)!.
Среднее: сумма/n; медиана — центральное значение упорядоченного ряда.

## Программирование: база
Алгоритм — конечная последовательность шагов. Сложность O(1) < O(log n) < O(n) < O(n log n) < O(n²) < O(2ⁿ).
Структуры данных: массив (доступ O(1), вставка O(n)), связный список (вставка O(1), доступ O(n)),
стек (LIFO), очередь (FIFO), хеш-таблица (в среднем O(1)), дерево поиска (O(log n) сбалансированное).
Алгоритмы: бинарный поиск, сортировки (быстрая O(n log n) в среднем, слиянием стабильная), BFS/DFS, динамическое программирование.

## Отладка
1. Воспроизведи ошибку минимальным примером.
2. Прочитай сообщение и стек ошибки.
3. Проверь входные данные и границы (пусто, 0, отрицательное, большое).
4. Упрости код до места ошибки. Добавь print/лог. Исправь и добавь тест.
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--math", type=int, default=40_000)
    ap.add_argument("--code", type=int, default=15_000)
    ap.add_argument("--out", default=str(ROOT / "data" / "processed_raw"))
    ap.add_argument("--seed", type=int, default=11)
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)

    (out / "textbook_math_programming.txt").write_text(TEXTBOOK, encoding="utf-8")

    # задачи по математике группируем в файлы по 100 задач
    per_file = 100
    total_math = 0
    for fi in range(0, (args.math + per_file - 1) // per_file):
        docs = [rng.choice(MATH_GENS)(rng) for _ in range(per_file)]
        (out / f"math_{fi:05d}.txt").write_text("\n\n".join(docs), encoding="utf-8")
        total_math += len(docs)
    print(f"[code-corpus] математика: {total_math:,} задач")

    for fi in range(0, (args.code + per_file - 1) // per_file):
        docs = [gen_code_doc(rng) for _ in range(per_file)]
        (out / f"prog_{fi:05d}.txt").write_text("\n\n".join(docs), encoding="utf-8")
    print(f"[code-corpus] код: {args.code:,} примеров")
    print(f"[code-corpus] готово -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
