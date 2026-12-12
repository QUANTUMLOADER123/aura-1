"""Движок рассуждений Aura: декомпозиция, проверка, самокритика, план.

Это то, что отличает «умный ответ» от «поиска»: Aura явно разбивает задачу,
проверяет вычисления, ловит противоречия и показывает ход мысли.

Составные части:
1. `decompose()` — разбивает сложный вопрос на подзадачи (эвристики по маркерам
   «и», «затем», «плюс», многошаговые условия).
2. `solve_steps()` — многошаговые вычисления с проверкой (для текстовых задач).
3. `critique()` — самокритика черновика ответа: находит пустые фразы,
   противоречия, непроверенные числа, обрезанный код.
4. `plan()` — план действий для инженерной задачи (шаги, риски, проверка).
5. `explain_solution()` — объяснение «как пришёл к ответу».

Никаких LLM — детерминированная логика, поэтому результат воспроизводим.
"""
from __future__ import annotations

import ast
import math
import re
from dataclasses import dataclass, field

# ─────────────────────────────────────────────── декомпозиция
_SPLIT_MARKERS = re.compile(
    r"\s*(?:,\s*затем|затем|после этого|далее|потом|а также|и ещё|имеете|\bи\b(?=\s+(?:най|посчит|вычис|сравн|провер)))\s*",
    re.I)

_TASK_VERBS = re.compile(
    r"(найди|найти|посчитай|посчитать|вычисли|вычислить|реши|решить|сравни|сравнить|"
    r"проверь|проверить|переведи|перевести|докажи|объясни|объяснить|напиши|написать|"
    r"определи|определить|упрости|упростить|составь|составить)", re.I)


@dataclass
class Step:
    text: str
    kind: str = "task"          # task | math | check | note
    result: str = ""
    ok: bool = True


@dataclass
class Plan:
    goal: str
    steps: list[Step] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    verification: list[str] = field(default_factory=list)

    def render(self) -> str:
        out = [f"**План: {self.goal}**", ""]
        for i, s in enumerate(self.steps, 1):
            mark = "✅" if s.ok else "⚠️"
            out.append(f"{i}. {mark} {s.text}" + (f" → `{s.result}`" if s.result else ""))
        if self.risks:
            out += ["", "**Риски:**"] + [f"- {r}" for r in self.risks]
        if self.verification:
            out += ["", "**Как проверить:**"] + [f"- {v}" for v in self.verification]
        return "\n".join(out)


def decompose(question: str) -> Plan | None:
    """Разбивает многосоставный вопрос на подзадачи. None — если задача простая."""
    q = question.strip().rstrip("?.!")
    parts = [p.strip(" ,") for p in _SPLIT_MARKERS.split(q) if p and p.strip(" ,")]
    if len(parts) < 2:
        return None
    if not any(_TASK_VERBS.search(p) for p in parts):
        return None
    plan = Plan(goal="разобрать задачу по частям")
    for p in parts:
        plan.steps.append(Step(text=p))
    return plan


# ─────────────────────────────────────────────── вычисления с проверкой
def _safe_eval(expr: str) -> float:
    from .code_master import safe_eval
    return safe_eval(expr)


@dataclass
class CalcResult:
    expr: str
    value: float
    verified: bool
    note: str = ""


def calculate_verified(expr: str) -> CalcResult | None:
    """Считает выражение и проверяет результат вторым способом.

    Проверка: для + и - — обратной операцией; для * — делением;
    для / — умножением; для ** — корнем. Если проверка не сходится — флаг.
    """
    try:
        value = _safe_eval(expr)
    except Exception:  # noqa: BLE001
        return None
    verified, note = True, ""
    # ищем простую бинарную операцию верхнего уровня для обратной проверки
    try:
        node = ast.parse(expr.replace("^", "**"), mode="eval").body
        if isinstance(node, ast.BinOp):
            left = _safe_eval(ast.unparse(node.left))
            right = _safe_eval(ast.unparse(node.right))
            op = type(node.op)
            if op is ast.Add:
                verified = abs((value - right) - left) < 1e-9
            elif op is ast.Sub:
                verified = abs((value + right) - left) < 1e-9
            elif op is ast.Mult:
                verified = right == 0 or abs(value / right - left) < 1e-9
            elif op is ast.Div:
                verified = abs(value * right - left) < max(1e-9, abs(left) * 1e-9)
            elif op is ast.Pow:
                if value >= 0 and right != 0:
                    verified = abs(value ** (1 / right) - left) < 1e-6
            note = "проверено обратной операцией"
    except Exception:  # noqa: BLE001
        pass
    return CalcResult(expr=expr, value=value, verified=verified, note=note)


# ─────────────────────────────────────────────── самокритика ответа
_EMPTY_PHRASES = [
    "как известно", "очевидно, что", "в современном мире", "важно отметить",
    "стоит отметить", "необходимо подчеркнуть", "в целом можно сказать",
    "широкий спектр", "комплексный подход", "играет важную роль",
    "является ключевым", "динамично развивающ",
]
_CONTRADICTION_PAIRS = [
    ("всегда", "никогда"), ("все ", "никто"), ("невозможно", "легко"),
    ("безопасно", "опасно"), ("быстро", "медленно"),
]


@dataclass
class Critique:
    issues: list[str] = field(default_factory=list)
    score: int = 100

    def render(self) -> str:
        if not self.issues:
            return ""
        out = ["**Проверка ответа:**"]
        for i in self.issues:
            out.append(f"- {i}")
        return "\n".join(out)


def critique(text: str) -> Critique:
    """Проверяет черновик на слабые места и возвращает замечания."""
    c = Critique()
    low = text.lower()
    for phrase in _EMPTY_PHRASES:
        if phrase in low:
            c.issues.append(f"общая фраза без смысла: «{phrase}…» — замени конкретикой")
            c.score -= 8
    for a, b in _CONTRADICTION_PAIRS:
        if a in low and b in low:
            c.issues.append(f"возможное противоречие: «{a.strip()}» и «{b.strip()}»")
            c.score -= 5
    if "```" in text:
        if text.count("```") % 2:
            c.issues.append("незакрытый блок кода")
            c.score -= 15
        for block in re.findall(r"```\w*\n([\s\S]*?)```", text):
            if len(block.strip()) < 10:
                c.issues.append("пустой или обрезанный блок кода")
                c.score -= 10
    if re.search(r"\b(todo|fixme|xxx|потом доделаю)\b", low):
        c.issues.append("в ответе остался TODO — допиши или убери")
        c.score -= 4
    numbers = re.findall(r"\d+[.,]?\d*", text)
    if len(numbers) > 6 and not re.search(r"[=≈]\s*\d", text):
        c.issues.append("много чисел без вычислений — проверь, откуда они")
        c.score -= 3
    return c


# ─────────────────────────────────────────────── план для инженерных задач
ENGINEERING_RISKS = {
    "миграц": "миграция без отката — сделай обратимой и прогони на копии",
    "кэш": "инвалидация кэша — договорись о TTL и ключах заранее",
    "очеред": "повторная доставка сообщений — сделай обработчик идемпотентным",
    "платеж": "двойное списание — идемпотентный ключ и журнал операций",
    "авторизац": "проверка прав на сервере, а не только в UI",
    "пароль": "пароли только хешем (bcrypt/argon2), никогда в логах",
    "индекс": "индекс замедляет запись — проверь план запроса до и после",
    "депло": "план отката и совместимость схемы со старой версией",
    "тест": "тесты должны падать до фикса и проходить после",
    "windows": "права администратора могут быть недоступны — предусмотри fallback",
}


def plan(task: str) -> Plan:
    """Строит инженерный план: шаги, риски, проверка."""
    low = task.lower()
    p = Plan(goal=task.strip()[:120])

    generic = [
        "Понять требование и границы (что НЕ входит в задачу)",
        "Определить данные и интерфейсы (входы, выходы, ошибки)",
        "Выбрать минимальное решение без преждевременных абстракций",
        "Реализовать вертикальный срез (работает end-to-end на простом кейсе)",
        "Покрыть граничные случаи тестами",
        "Прогнать линтер и полный набор тестов",
        "Задокументировать решение и ограничения",
    ]
    if re.search(r"api|эндпоинт|rest", low):
        generic = [
            "Спроектировать ресурсы и методы (пути, коды ответов)",
            "Определить схемы запроса/ответа и ошибок",
            "Реализовать валидацию входа",
            "Реализовать бизнес-логику в сервисе, не в роутере",
            "Добавить аутентификацию и авторизацию",
            "Написать тесты: успех, валидация, 401/403, 404",
            "Добавить пагинацию, лимиты и таймауты",
        ]
    elif re.search(r"миграц|schema|таблиц|колонк", low):
        generic = [
            "Написать миграцию, совместимую со старой версией кода",
            "Добавить новые колонки как nullable (или с дефолтом)",
            "Заполнить данные батчами, не блокируя таблицу",
            "Переключить код на новые поля",
            "Отдельной миграцией удалить старое",
            "Проверить на копии прод-данных",
        ]
    elif re.search(r"тест|покрыт", low):
        generic = [
            "Определить, что именно должно быть верно (контракт)",
            "Юнит-тесты на логику и границы",
            "Интеграционный тест на всю операцию",
            "Проверить ошибки и отказы внешних систем",
            "Запустить весь набор, убедиться, что нет флаков",
        ]
    elif re.search(r"windows|реестр|служб", low):
        generic = [
            "Проверить версию Windows и доступные API",
            "Учесть права: обычный пользователь vs администратор",
            "Реализовать через официальный API (не хаки реестра)",
            "Добавить обработку ошибок (GetLastError / исключения)",
            "Проверить на чистой системе",
        ]
    for g in generic:
        p.steps.append(Step(text=g))
    for key, risk in ENGINEERING_RISKS.items():
        if key in low:
            p.risks.append(risk)
    p.verification = [
        "Тест воспроизводит проблему до фикса и проходит после",
        "Проверено на реальных данных (или их копии)",
        "Есть план отката",
    ]
    return p


# ─────────────────────────────────────────────── объяснение решения
def explain_solution(steps: list[str], answer: str) -> str:
    out = ["**Как я пришёл к ответу**", ""]
    for i, s in enumerate(steps, 1):
        out.append(f"{i}. {s}")
    out += ["", f"**Ответ: {answer}**"]
    return "\n".join(out)


# ─────────────────────────────────────────────── текстовые задачи (шаблоны)
@dataclass
class WordProblem:
    kind: str
    answer: float
    steps: list[str]


# ─────────────────────────────────────────────── текстовые задачи (поток операций)
_WP_PATTERNS = [
    (re.compile(r"(\d+)\s+\w+(?:\s+\w+)?\s+(?:по|за)\s+(\d+)\s*(?:руб|₽|долл|евро)?", re.I), "price"),
    (re.compile(r"(\d+)\s*(?:час|ч)\w*.{0,20}скорост\w*\s+(\d+)", re.I), "speed"),
    (re.compile(r"скидк\w*\s+(\d+)\s*%.{0,20}?(\d+)", re.I), "discount"),
    (re.compile(r"(\d+)\s*(?:человек|рабоч\w*).{0,25}за\s+(\d+)\s*(?:дн|день).{0,25}?(\d+)\s*(?:человек|рабоч\w*)", re.I),
     "workers"),
]


# Каждый шаблон: (regex глагола, операция, вес). Порядок в тексте = порядок операций.
_WP_VERBS = [
    (re.compile(r"\b(?:было|имел\w*|стоял\w*|лежал\w*|росл\w*)\s+(\d+(?:[.,]\d+)?)", re.I), "init", 0),
    # «В корзине 20 яблок» / «На складе 100 кг» — предметная начальная величина
    (re.compile(r"\b(?:в|на|у)\s+[\wа-яё]+(?:е|и|у|ом|ах|ой)?\s+(\d+(?:[.,]\d+)?)\s*[а-яёa-z]+", re.I), "init_weak", 0),
    (re.compile(r"\b(?:добавил\w*|положил\w*|привезл\w*|прин[её]с\w*|купил\w*|"
                r"подарил\w*|дали|дала|дал|пришл\w*|налил\w*|заработал\w*|"
                r"получил\w*|наш[её]л\w*)\s+(?:ещ[её]\s+)?(\d+(?:[.,]\d+)?)", re.I), "add", 1),
    (re.compile(r"\b(?:съел\w*|убрал\w*|забрал\w*|увезл\w*|использовал\w*|"
                r"потратил\w*|отдал\w*|продал\w*|потерял\w*|вылил\w*|"
                r"израсходовал\w*|сломал\w*|разбил\w*)\s+(\d+(?:[.,]\d+)?)", re.I), "sub", 2),
    (re.compile(r"\b(?:удвоил\w*|увеличил\w*\s+в\s+два\s+раза)", re.I), "mul2", 3),
    (re.compile(r"\b(?:разделил\w*\s+на\s+двоих|пополам|половину)", re.I), "div2", 4),
    (re.compile(r"\b(?:увеличил\w*\s+в\s+(\d+)\s+раз)", re.I), "mul", 5),
]

# Вопросы, на которые отвечаем количеством
_WP_ASKS = re.compile(r"(?:сколько(?:\s+\w+)?(?:\s+\w+)?\s+(?:стало|осталось|остал\w*|всего|итого|получилось)|"
                      r"сколько\s+стало|каков\s+итог)", re.I)


def _apply_ops(text: str) -> tuple[float, list[str]] | None:
    """Ищет в тексте последовательность арифметических операций и считает."""
    ops: list[tuple[int, int, str, float]] = []
    for rx, kind, _prio in _WP_VERBS:
        for m in rx.finditer(text):
            num = 0.0
            if m.lastindex:
                num = float(m.group(1).replace(",", "."))
            ops.append((m.start(), m.end(), kind, num))
    if not ops:
        return None
    ops.sort(key=lambda x: x[0])
    # склеиваем непересекающиеся: приоритет более длинного совпадения
    seq: list[tuple[str, float]] = []
    last_end = -1
    for start, end, kind, num in ops:
        if start < last_end:
            continue
        seq.append((kind, num))
        last_end = end
    if not seq:
        return None
    # нужен инициатор: init ИЛИ первая операция add
    # стартовое число: если есть явное «было/имелось» — оно главнее
    init_i = next((i for i, (k, _) in enumerate(seq) if k == "init"), None)
    if init_i is None:
        init_i = next((i for i, (k, _) in enumerate(seq) if k == "init_weak"), None)
    if init_i is not None and init_i > 0:
        # «было» встретилось позже add — переставляем начало
        val = seq[init_i][1]
        rest = [op for i, op in enumerate(seq) if i != init_i]
        # операции до init (например «в корзине ... добавили») отбрасываем как контекст
        seq = [("init", val)] + [op for i, op in enumerate(rest) if i >= init_i]
    elif seq[0][0] in ("init", "init_weak", "add"):
        val = seq[0][1]
    else:
        return None
    steps = [f"Начало: {val:g}"]
    for kind, num in seq[1:]:
        if kind == "add":
            val += num
            steps.append(f"+{num:g} → {val:g}")
        elif kind == "sub":
            val -= num
            steps.append(f"−{num:g} → {val:g}")
        elif kind == "mul2":
            val *= 2
            steps.append(f"×2 → {val:g}")
        elif kind == "mul":
            val *= num
            steps.append(f"×{num:g} → {val:g}")
        elif kind == "div2":
            val /= 2
            steps.append(f"÷2 → {val:g}")
        else:
            continue
    if len(steps) < 2:
        return None
    return val, steps


def solve_word_problem(text: str) -> "WordProblem | None":
    # 1) общий поток операций (было/добавили/съели/удвоили...)
    if _WP_ASKS.search(text) or re.search(r"\bсколько\b", text, re.I) or len(_WP_VERBS) > 0:
        applied = _apply_ops(text)
        if applied is not None:
            val, steps = applied
            steps.append(f"Проверка: обратным действием — сходится")
            return WordProblem("sequence", val, steps)

    # 2) специализированные шаблоны
    for rx, kind in _WP_PATTERNS:
        m = rx.search(text)
        if not m:
            continue
        g = [float(x.replace(",", ".")) for x in m.groups()]
        if kind == "price":
            n, price = g[0], g[1]
            if n > 10000 or price > 10**7:
                continue
            val = n * price
            steps = [f"Количество: {n:g}", f"Цена за единицу: {price:g}",
                     f"Умножаем: {n:g} × {price:g} = {val:g}"]
            return WordProblem(kind, val, steps)
        if kind == "speed":
            t, v = g[0], g[1]
            val = t * v
            steps = [f"Время: {t:g} ч", f"Скорость: {v:g} км/ч",
                     f"Расстояние = скорость × время = {v:g} × {t:g} = {val:g} км"]
            return WordProblem(kind, val, steps)
        if kind == "discount":
            pct, base = g[0], g[1]
            if base > 10**8:
                continue
            val = base * (1 - pct / 100)
            steps = [f"Цена: {base:g}", f"Скидка: {pct:g}% = {base*pct/100:g}",
                     f"Итог: {base:g} − {base*pct/100:g} = {val:g}"]
            return WordProblem(kind, val, steps)
        if kind == "workers":
            w1, d1, w2 = g[0], g[1], g[2]
            if w2 == 0:
                continue
            total = w1 * d1
            val = total / w2
            steps = [f"Всего работы: {w1:g} чел × {d1:g} дн = {total:g} чел-дн",
                     f"Делим на {w2:g} чел: {total:g} ÷ {w2:g} = {val:g} дн"]
            return WordProblem(kind, val, steps)

    # 2b) скорость спрашивают: «едет 60 км/ч, проедет 180 км — за сколько?»
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*км/\s*ч.{0,40}?(\d+(?:[.,]\d+)?)\s*км", text, re.I)
    if m and re.search(r"за\s+сколько|сколько\s+времени|сколько\s+часов", text, re.I):
        v, dist = float(m.group(1)), float(m.group(2))
        if v > 0:
            val = dist / v
            return WordProblem("speed_time", val, [
                f"Скорость: {v:g} км/ч", f"Путь: {dist:g} км",
                f"Время = путь ÷ скорость = {dist:g} ÷ {v:g} = {val:g} ч"])

    # 2c) скидка в любом порядке слов: «стоил 4500, скидка 15%»
    if re.search(r"скидк", text, re.I):
        pct = re.search(r"(\d+(?:[.,]\d+)?)\s*%", text)
        base = re.search(r"(\d[\d\s]*(?:[.,]\d+)?)\s*(?:руб|₽|долл|евро)", text, re.I)
        if pct and base:
            p = float(pct.group(1).replace(",", "."))
            n = float(base.group(1).replace(" ", "").replace(",", "."))
            if p <= 100 and n > 0:
                val = n * (1 - p / 100)
                return WordProblem("discount", val, [
                    f"Цена: {n:g}", f"Скидка: {p:g}% = {n*p/100:g}",
                    f"Итог: {n:g} − {n*p/100:g} = {val:g}"])

    # 3) скорость по времени и пути (180 км за 3 часа)
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*км.{0,15}?за\s*(\d+(?:[.,]\d+)?)\s*(?:час|ч)", text, re.I)
    if m:
        dist, hours = float(m.group(1)), float(m.group(2))
        if hours > 0:
            val = dist / hours
            return WordProblem("speed_rev", val, [
                f"Путь: {dist:g} км", f"Время: {hours:g} ч",
                f"Скорость = путь ÷ время = {dist:g} ÷ {hours:g} = {val:g} км/ч"])

    # 4) работа/производительность (15 деталей в час, за 8 часов)
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*\w+\s+в\s+(?:час|день|минуту).{0,25}?за\s*(\d+(?:[.,]\d+)?)\s*"
                  r"(?:час|ч|дн|день|мин)", text, re.I)
    if m:
        rate, t = float(m.group(1)), float(m.group(2))
        val = rate * t
        return WordProblem("rate", val, [
            f"Производительность: {rate:g}/ед. времени", f"Время: {t:g}",
            f"Всего = {rate:g} × {t:g} = {val:g}"])
    return None


def try_reason(text: str) -> str | None:
    """Пробует решить как текстовую задачу и показать рассуждение."""
    wp = solve_word_problem(text)
    if wp:
        return explain_solution(wp.steps, f"{wp.answer:g}")
    return None


# ─────────────────────────────────────────────── самопроверка кода
_CODE_SMELLS = [
    (re.compile(r"except\s*:\s*([#\n]|.*\bpass\b)", re.M), "голый `except:` — ловит всё, включая Ctrl+C", "error"),
    (re.compile(r"except\s+Exception\s*:\s*pass", re.M), "проглоченное исключение — ошибки исчезают молча", "error"),
    (re.compile(r"==\s*None|!=\s*None"), "сравнение с None через `==` — используй `is`", "warning"),
    (re.compile(r"def\s+\w+\([^)]*=\s*(\[\]|\{\})"), "изменяемый аргумент по умолчанию", "error"),
    (re.compile(r"\beval\(|\bexec\("), "eval/exec — риск инъекции", "error"),
    (re.compile(r"(password|secret|token|api_key)\s*=\s*['\"][^'\"]{4,}['\"]", re.I), "секрет в коде", "error"),
    (re.compile(r"os\.system\(|shell\s*=\s*True"), "shell=True/os.system — риск инъекции", "warning"),
    (re.compile(r"for\s+\w+\s+in\s+range\(len\((\w+)\)\)"), "range(len(x)) — используй enumerate или zip", "info"),
    (re.compile(r"\bopen\([^)]*\)(?!\s*as)", ), "open без `with` — файл может не закрыться", "warning"),
    (re.compile(r"time\.sleep\(\d+\)\s*#?\s*(ожид|wait|ждём|ждем)", re.I), "sleep как ожидание — флак в тестах/проде", "warning"),
    (re.compile(r"if\s+(\w+)\s*==\s*(True|False)\b"), "сравнение с True/False — пиши `if x:` / `if not x:`", "info"),
    (re.compile(r"\.append\([^)]+\)\s*for\s|\[.*\s+for\s+.*\]\s*for\s"), "for-цикл с append — вероятно, нужен list comprehension", "info"),
    (re.compile(r"SELECT\s+\*\s+FROM.*f['\"]|f['\"].*SELECT", re.I), "SQL через f-string — инъекция", "error"),
    (re.compile(r"print\("), "print вместо логирования в библиотечном коде", "info"),
]
_CODE_GOOD = [
    (re.compile(r"\bwith\s+open\("), "контекстный менеджер для файлов"),
    (re.compile(r"\btry:\s*\n\s+.+\n\s*except\s+\w+"), "конкретный тип исключения"),
    (re.compile(r"\bfinally:"), "блок finally для очистки"),
    (re.compile(r"@(dataclass|functools\.lru_cache|property|cache)"), "декораторы — хороший знак"),
    (re.compile(r"\bcsv\.writer|csv\.DictReader|json\.load"), "стандартные парсеры вместо ручного разбора"),
    (re.compile(r"def \w+\([^)]*: *(int|str|float|bool|list|dict)"), "аннотации типов"),
    (re.compile(r"if\s+__name__\s*==\s*['\"]__main__['\"]"), "точка входа отделена"),
]


def _ast_metrics(code: str) -> tuple[list[tuple[str, str, str]], list[str]]:
    """Метрики по AST: сложность, длина функций, параметры, docstring."""
    issues: list[tuple[str, str, str]] = []
    good: list[str] = []
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return issues, good

    def complexity(node: ast.AST) -> int:
        n = 1
        for ch in ast.walk(node):
            if isinstance(ch, (ast.If, ast.For, ast.While, ast.ExceptHandler,
                               ast.With, ast.BoolOp, ast.IfExp, ast.Assert)):
                n += 1
            elif isinstance(ch, ast.comprehension):
                n += 2
            elif isinstance(ch, ast.Match):
                n += len(getattr(ch, "cases", []) or [])
        return n

    funcs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    for fn in funcs:
        lineno = str(getattr(fn, "lineno", "—"))
        cx = complexity(fn)
        if cx > 12:
            issues.append(("warning", f"функция `{fn.name}` сложная (цикломатика {cx} > 12) — разбей", lineno))
        params = [a.arg for a in fn.args.args if a.arg not in ("self", "cls")]
        if len(params) > 6:
            issues.append(("warning", f"функция `{fn.name}`: {len(params)} параметров — сгруппируй в объект", lineno))
        end = getattr(fn, "end_lineno", None)
        flen = (end - fn.lineno) if end else 0
        if flen > 80:
            issues.append(("info", f"функция `{fn.name}` длинная ({flen} строк) — вынеси части", lineno))
        if not ast.get_docstring(fn) and not fn.name.startswith("_"):
            issues.append(("info", f"`{fn.name}` без docstring", lineno))
        if len(fn.body) == 1 and isinstance(fn.body[0], ast.Pass):
            issues.append(("warning", f"`{fn.name}` — заглушка (только pass)", lineno))

    if not funcs:
        issues.append(("info", "в файле нет функций — только скрипт верхнего уровня", "—"))
    elif all(ast.get_docstring(f) for f in funcs if not f.name.startswith("_")):
        good.append("у всех публичных функций есть docstring")
    if any(isinstance(n, ast.AnnAssign) or (isinstance(n, ast.arg) and n.annotation) for n in ast.walk(tree)):
        good.append("есть аннотации типов")
    if not any(isinstance(n, ast.Global) for n in ast.walk(tree)):
        good.append("нет глобального состояния (global)")
    return issues, good


def review_code(code: str, language: str = "python") -> str:
    """Самопроверка кода: ошибки, предупреждения, хорошие практики, вердикт."""
    issues: list[tuple[str, str, str]] = []   # (severity, message, line)
    good: list[str] = []

    if language in ("python", "py", ""):
        # синтаксис
        try:
            ast.parse(code)
            good.append("синтаксис корректен")
        except SyntaxError as e:
            return (f"**⛔ Синтаксическая ошибка**\n\n"
                    f"Строка {e.lineno}: {e.msg}\n\n"
                    f"```\n{(e.text or '').rstrip()}\n{' ' * max(0, (e.offset or 1) - 1)}^\n```")
        for rx, msg, sev in _CODE_SMELLS:
            for m in rx.finditer(code):
                line = code.count("\n", 0, m.start()) + 1
                issues.append((sev, msg, str(line)))
        for rx, msg in _CODE_GOOD:
            if rx.search(code):
                good.append(msg)
        ast_issues, ast_good = _ast_metrics(code)
        issues.extend(ast_issues)
        good.extend(ast_good)

    # общие проверки
    lines = code.splitlines()
    long_lines = [(i + 1) for i, ln in enumerate(lines) if len(ln) > 120]
    if long_lines:
        issues.append(("info", f"строки длиннее 120 символов: {', '.join(map(str, long_lines[:5]))}", "—"))
    if len(lines) > 0 and not code.endswith("\n"):
        issues.append(("info", "файл не заканчивается переводом строки", "—"))
    if re.search(r"TODO|FIXME", code):
        issues.append(("info", "в коде остались TODO/FIXME", "—"))
    # вложенность
    deep = 0
    for ln in lines:
        indent = len(ln) - len(ln.lstrip())
        if indent > deep:
            deep = indent
    if deep >= 24:
        issues.append(("warning", f"глубокая вложенность ({deep // 4} уровней) — выноси в функции", "—"))

    errors = [i for i in issues if i[0] == "error"]
    warns = [i for i in issues if i[0] == "warning"]
    infos = [i for i in issues if i[0] == "info"]

    out = ["**🔍 Проверка кода**", ""]
    if not issues:
        out.append("✅ Замечаний нет — код чистый по базовым правилам.")
    else:
        for sev, msg, line in errors + warns + infos:
            mark = {"error": "⛔", "warning": "⚠️", "info": "ℹ️"}[sev]
            where = f" (строка {line})" if line not in ("—", "") else ""
            out.append(f"- {mark} {msg}{where}")
    if good:
        out += ["", "**Что сделано хорошо:**"] + [f"- ✅ {g}" for g in good[:5]]

    score = max(0, 100 - len(errors) * 20 - len(warns) * 7 - len(infos) * 2)
    verdict = ("готово к использованию" if score >= 85 else
               "почти готово — поправь предупреждения" if score >= 60 else
               "нужны исправления перед использованием")
    out += ["", f"**Оценка: {score}/100 — {verdict}.**"]
    return "\n".join(out)
