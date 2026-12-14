"""Чат-движок Aura: системная персона, память диалога, RAG, генерация.

Два режима:
  1. Neural — своя обученная модель (aura chat).
  2. Knowledge — быстрый ответ из базы знаний (без генерации) для слабых ПК.
Пользовательский ввод форматируется спецтокенами:
  <|system|>персона<|user|>вопрос<|assistant|>ответ<|eos|>
"""
from __future__ import annotations

import os
import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

import torch

from .backend import BackendError, OllamaBackend, OpenAICompatBackend
from .cigen import try_answer as ci_answer
from .agent import ProjectTools
from .code_master import small_talk
from .code_master import try_answer as code_answer
from . import knowledge_core, practices, reasoning, winsdk
from .refactor import refactor_code
from .toolbox import ToolBox
from .model import AuraLM
from .rag import KnowledgeBase
from .tokenizer import BPETokenizer
from .tools import maybe_run_tools

SYSTEM_PERSONA = """Ты Aura — умный русскоязычный ассистент: программист (Python, JS/TS, SQL),
эксперт по дизайну, разработке и обучению, хорошо считаешь.
Отвечай по делу, структурированно, без воды. Код — в блоках ``` с языком и краткими пояснениями.
Используй факты из базы знаний, если они есть. Если чего-то не знаешь — честно скажи.
Пиши на языке пользователя."""

CODER_PERSONA = """Ты Aura — senior-разработчик и наставник. Пиши корректный, читаемый код с обработкой
краевых случаев, тестами и разбором сложности. Объясняй решения по шагам. Математику решай пошагово,
проверяй результат. Отвечай на языке пользователя, без воды."""


@dataclass
class ChatMessage:
    role: str  # system | user | assistant
    content: str


@dataclass
class ChatSession:
    history: list[ChatMessage] = field(default_factory=list)
    max_turns: int = 12  # сколько реплик держать в контексте

    def add(self, role: str, content: str) -> None:
        self.history.append(ChatMessage(role, content))
        if len(self.history) > self.max_turns * 2:
            self.history = self.history[-self.max_turns * 2:]

    def render(self, system: str, user: str, kb_context: str = "") -> str:
        sys_txt = system
        if kb_context:
            sys_txt += "\n\n### База знаний (факты):\n" + kb_context
        parts = [f"<|system|>{sys_txt}\n"]
        for m in self.history:
            tag = "<|user|>" if m.role == "user" else "<|assistant|>"
            parts.append(f"{tag}{m.content}\n")
        parts.append(f"<|user|>{user}\n<|assistant|>")
        return "".join(parts)


_TASK_FN_NAMES = [
    (re.compile(r"прост\w+ числ|prime"), "is_prime"),
    (re.compile(r"факториал|factorial"), "factorial"),
    (re.compile(r"палиндром|palindrome"), "is_palindrome"),
    (re.compile(r"реверс|переверн\w* строк|обратн\w* строк|reverse"), "reverse_string"),
    (re.compile(r"сумм\w* цифр|сумм\w* чисел|digit.*sum|sum.*digit"), "sum_digits"),
    (re.compile(r"фибоначчи|fibonacci|fib\b"), "fib"),
    (re.compile(r"сортировк|sort"), "sort_list"),
    (re.compile(r"гласн|vowel"), "count_vowels"),
    (re.compile(r"максимум|наибольш\w*|max"), "find_max"),
    (re.compile(r"минимум|наименьш\w*|min"), "find_min"),
    (re.compile(r"длин\w* слов|length.*word"), "word_lengths"),
    (re.compile(r"частот\w* слов|count.*word|word.*count"), "count_words"),
    (re.compile(r"НОД|gcd|наибольш\w* общ"), "gcd"),
    (re.compile(r"степен|power|возвед"), "power"),
    (re.compile(r"средн\w*|average|avg"), "average"),
    (re.compile(r"уникальн|unique"), "unique_items"),
    (re.compile(r"бинарн\w* поиск|binary.search"), "binary_search"),
    (re.compile(r"пузырьк|bubble"), "bubble_sort"),
    (re.compile(r"чётн\w*|even\b"), "is_even"),
    (re.compile(r"сумм\w* (?:чисел|элементов|списка)|sum.*list"), "sum_list"),
]

# тесты: (вызов, ожидаемый результат). Неверный результат = модель не справилась.
_FN_TESTS = {
    "is_prime": [("{f}(7)", "True"), ("{f}(8)", "False"), ("{f}(13)", "True"), ("{f}(1)", "False")],
    "factorial": [("{f}(0)", "1"), ("{f}(1)", "1"), ("{f}(5)", "120"), ("{f}(6)", "720")],
    "is_palindrome": [("{f}('шалаш')", "True"), ("{f}('привет')", "False")],
    "fib": [("{f}(0)", "0"), ("{f}(1)", "1"), ("{f}(10)", "55")],
    "gcd": [("{f}(12, 8)", "4"), ("{f}(17, 5)", "1"), ("{f}(100, 75)", "25")],
    "is_even": [("{f}(4)", "True"), ("{f}(7)", "False")],
    "reverse_string": [("{f}('abc')", "'cba'"), ("{f}('Aura')", "'aruA'")],
    "sum_digits": [("{f}(123)", "6"), ("{f}(9999)", "36")],
}

# Как проверить сгенерированную функцию для имени: (аргументы, ожидаемый тип проверки)
_FN_ARGS = {
    "is_prime": "n", "factorial": "n", "is_palindrome": "s", "fib": "n", "gcd": "a, b",
    "is_even": "n", "reverse_string": "s", "sum_digits": "n",
}

# эти функции модель выучила на реальном коде и воспроизводит корректно
_MODEL_READY_FNS = {"is_prime", "factorial", "is_palindrome", "fib", "gcd",
                    "is_even", "reverse_string", "sum_digits"}

class AuraChat:
    def __init__(self, checkpoint: str | None = None, tokenizer_path: str | None = None,
                 kb_path: str | None = None, device: str | None = None,
                 readonly_tools: bool = False) -> None:
        self.device = torch.device(device) if device else self._auto_device()
        root = Path(__file__).resolve().parent.parent
        self.tokenizer: BPETokenizer | None = None
        self.model: AuraLM | None = None
        if checkpoint:
            self._load_any_checkpoint(checkpoint)
        self.tokenizer = BPETokenizer.load(
            tokenizer_path or self._pick_tokenizer(root, checkpoint))
        self.kb: KnowledgeBase | None = None
        kb_path = kb_path or KnowledgeBase.default_path()
        if Path(kb_path).exists():
            try:
                self.kb = KnowledgeBase.load(kb_path)
            except Exception as e:  # noqa: BLE001
                print(f"[chat] не удалось загрузить индекс базы знаний: {e}")
        self.session = ChatSession()
        self.persona = SYSTEM_PERSONA
        # гибридный режим: локальная LLM через Ollama (Qwen2.5-Coder-7B и др.)
        self.toolbox = ToolBox()
        self.backend = None
        self.backend_name = None
        self.project = ProjectTools(root, readonly=readonly_tools)
        self._init_backend(root)

    @staticmethod
    def _pick_tokenizer(root: Path, checkpoint: str | None) -> str:
        """Подбирает токенизатор ПОД vocab модели.

        В проекте три словаря (8192/16384/16384) и они НЕ взаимозаменяемы:
        совпадает 0.4% merges. Раньше чат всегда брал tokenizer.json (8192),
        и с моделями 16384 токены превращались в шум — ответы были бы мусором.
        """
        ckdir = root / "checkpoints"
        default = ckdir / "tokenizer.json"
        if checkpoint:
            vocab = None
            meta = Path(str(checkpoint) + ".json")
            try:
                if meta.exists():
                    import json
                    m = json.loads(meta.read_text(encoding="utf-8"))
                    vocab = m.get("cfg", {}).get("vocab_size")
                    # самое надёжное: чекпоинт сам пишет свой токенизатор
                    tname = m.get("tokenizer")
                    if tname and (ckdir / tname).exists():
                        return str(ckdir / tname)
                else:
                    ck = torch.load(checkpoint, map_location="cpu", mmap=True,
                                    weights_only=False)
                    cfg = ck.get("cfg") if isinstance(ck, dict) else None
                    vocab = (cfg.get("vocab_size") if isinstance(cfg, dict)
                             else getattr(cfg, "vocab_size", None))
                    del ck
            except Exception:  # noqa: BLE001
                vocab = None
            if vocab == 16384:
                # Оба словаря 16384 несовместимы (совпадает 0.4% merges).
                # MoE переучена на v3 (дистилляция учителем aura41_v3):
                # loss 8.397 с v3 против 8.397 с v2 — выровнена по v3.
                # 41M aura_best.pt — на v2, поэтому для dense-чекпоинтов v2.
                order = ("tokenizer_v3.json", "tokenizer_v2.json") if meta.exists() \
                    else ("tokenizer_v2.json", "tokenizer_v3.json")
                for name in order:
                    cand = ckdir / name
                    if cand.exists():
                        return str(cand)
            if vocab == 8192 and default.exists():
                return str(default)
        return str(default)

    def _load_any_checkpoint(self, checkpoint: str) -> None:
        """Загружает и dense-чекпоинт, и MoE — по полю arch в файле.

        MoE 0.99B весит 1.98 ГБ; на 3.9 ГБ RAM его можно держать в чате только
        если рядом нет второй модели, поэтому dense при этом не грузим.
        """
        # шардированный MoE описывает себя в <path>.json — крупный файл не трогаем
        meta_path = Path(str(checkpoint) + ".json")
        if meta_path.exists():
            import json
            arch = json.loads(meta_path.read_text(encoding="utf-8")).get("arch", "dense")
        else:
            ck = torch.load(checkpoint, map_location="cpu", mmap=True, weights_only=False)
            arch = ck.get("arch", "dense") if isinstance(ck, dict) else "dense"
            del ck
            import gc
            gc.collect()
        if arch == "moe":
            from .moe import AuraMoE
            self.model = AuraMoE.from_checkpoint(checkpoint, map_location=self.device)
            self.model.to(self.device).eval()
            self._step = 0
            self._ckpt_meta = {"arch": "moe", "params": self.model.num_params(),
                               "active": self.model.num_active_params()}
            print(f"[chat] MoE: {self.model.num_params() / 1e9:.3f}B "
                  f"({self.model.num_active_params() / 1e6:.0f}M активных)")
        else:
            self.model, self._step, self._ckpt_meta = AuraLM.from_checkpoint(
                checkpoint, map_location=self.device)
            self.model.to(self.device).eval()

    def _init_backend(self, root: Path) -> None:
        mode = os.environ.get("AURA_BACKEND", "auto").lower()
        if mode in ("off", "none", "local"):
            return
        ollama_model = os.environ.get("AURA_OLLAMA_MODEL", "qwen2.5-coder:7b")
        host = os.environ.get("AURA_OLLAMA_HOST", "http://127.0.0.1:11434")
        if mode in ("auto", "ollama"):
            ob = OllamaBackend(model=ollama_model, host=host)
            if ob.available() and ob.has_model():
                self.backend, self.backend_name = ob, f"ollama:{ollama_model}"
                print(f"[chat] гибрид: {self.backend_name}")
                return
            if mode == "ollama":
                print("[chat] Ollama недоступен или модель не скачана "
                      f"(ollama pull {ollama_model}) — остаюсь на встроенном движке")
        if mode in ("auto", "openai"):
            oa = OpenAICompatBackend(model=os.environ.get("AURA_OPENAI_MODEL", "local"),
                                     host=os.environ.get("AURA_OPENAI_HOST", "http://127.0.0.1:1234"),
                                     api_key=os.environ.get("AURA_OPENAI_KEY", ""),
                                     timeout=240)
            try:
                # лёгкая проба: пустой список моделей
                import urllib.request
                urllib.request.urlopen(oa.host + "/v1/models", timeout=2)
                self.backend, self.backend_name = oa, f"openai:{oa.model}"
                print(f"[chat] гибрид: {self.backend_name}")
            except Exception:  # noqa: BLE001
                pass

    @staticmethod
    def _auto_device() -> torch.device:
        if torch.cuda.is_available():
            return torch.device("cuda")
        if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            return torch.device("mps")
        return torch.device("cpu")

    # ------------------------------------------------------------ RAG
    def retrieve(self, query: str, top_k: int = 3) -> str:
        if self.kb is None:
            return ""
        return self.kb.context(query, top_k=top_k, max_chars=2500)

    # ------------------------------------------------------------ генерация
    def _encode_prompt(self, text: str) -> torch.Tensor:
        ids = self.tokenizer.encode(text, allow_special=True)
        # ограничение контекста
        max_ctx = max(32, self.model.cfg.max_seq_len - 256) if self.model else 2048
        if len(ids) > max_ctx:
            ids = ids[-max_ctx:]
        return torch.tensor([ids], dtype=torch.long, device=self.device)

    @torch.no_grad()
    def generate(self, prompt: str, max_new_tokens: int = 400, temperature: float = 0.7,
                 top_k: int = 50, top_p: float = 0.92, repetition_penalty: float = 1.15) -> str:
        assert self.model is not None, "модель не загружена"
        ids = self._encode_prompt(prompt)
        out = self.model.generate(
            ids, max_new_tokens=max_new_tokens, temperature=temperature, top_k=top_k,
            top_p=top_p, repetition_penalty=repetition_penalty,
            stop_ids={self.tokenizer.special_ids["<|eos|>"]},
        )
        return self.tokenizer.decode(out[0].tolist()).strip()

    # ------------------------------------------------------------ маршрутизация
    def _is_code_request(self, text: str) -> bool:
        low = text.lower()
        code_words = ["код", "функци", "напиши", "реализуй", "программ", "скрипт", "класс",
                      "python", "javascript", "js", "typescript", "sql", "react", "алгоритм",
                      "ошибк", "traceback", "debug", "тест", "api", "рефактор"]
        return any(w in low for w in code_words)

    def _is_math_request(self, text: str) -> bool:
        low = text.lower()
        has_number = bool(re.search(r"\d", text))
        math_words = ["сколько", "посчитай", "вычисли", "процент", "уравнени", "корень",
                      "факториал", "степени", "дроб", "площад", "объём", "объем",
                      "вероятност", "нок", "нод", "сумм", "произведен", "раздел", "минус",
                      "плюс", "умнож", "делени"]
        return has_number and any(w in low for w in math_words)

    def _local_answer(self, user: str, use_kb: bool) -> str | None:
        """Вычисления и шаблоны кода: точные ответы без LLM."""
        # код в сообщении → статический анализ/рефакторинг
        m = re.search(r"```(\w*)\n([\s\S]+?)```", user)
        _review_ask = re.search(r"(проверь|ошибк|баг|улучши|рефактор|review|разбери|что не так|"
                                r"почему не работает|исправ|оцени)", user.lower())
        _inline_code: str | None = None
        if not m and _review_ask:
            # код без бэктиков: берём непрерывный блок строк после первого def/class/import
            lines = user.splitlines()
            start = None
            for i, ln in enumerate(lines):
                if re.match(r"\s*(?:def|class|import|from|@)\s", ln) or \
                   re.search(r"\bdef\s+\w+\s*\(", ln):
                    start = i
                    break
            if start is not None:
                block = []
                mdef = re.search(r"\b(?:def|class|import|from|@)\s", lines[start])
                head = lines[start]
                if mdef:
                    head = head[mdef.start():]     # «Проверь код: def f(...)» -> «def f(...)»
                block.append(head)
                for ln in lines[start + 1:]:
                    if ln.strip() == "" or re.match(r"\s", ln) or re.match(
                            r"\s*(?:def|class|import|from|@|return|[\w.]+\s*[=(]|#)", ln):
                        block.append(ln)
                    else:
                        break
                if block:
                    _inline_code = "\n".join(block)
        # «запусти код / что выведет» — исполняем в песочнице и показываем результат
        if re.search(r"(запусти|выполни|исполни|что выведет|что напечатает|проверь,? что работает)",
                     user.lower()):
            code_run = m.group(2) if (m is not None and m.re.groups >= 2) else (_inline_code or "")
            if not code_run:
                # код без бэктиков — берём всё после двоеточия/перевода строки
                part = re.split(r"[:\n]", user, maxsplit=1)
                if len(part) == 2 and re.search(r"(def |print\(|=\s)", part[1]):
                    code_run = part[1].strip()
            if code_run:
                from .execute import run_python
                res = run_python(code_run, timeout=6)
                return ("**Запуск в песочнице**\n\n" + res.summary())
        if (m or _inline_code) and _review_ask:
            if m is not None and m.re.groups >= 2:
                lang = (m.group(1) or "python").lower()
                code = m.group(2)
            else:
                lang, code = "python", (_inline_code or "")
            report = reasoning.review_code(code, lang)
            # для Python дополнительно структурный анализ
            if lang in ("python", "py", ""):
                try:
                    report += "\n\n" + refactor_code(code, "code.py", write=False)
                except Exception:  # noqa: BLE001
                    pass
            return report
        a = small_talk(user)
        if a is not None:
            return a
        # чистые арифметические выражения: считаем и проверяем обратной операцией
        mmath = re.fullmatch(
            r"\s*(?:сколько\s+(?:будет|это)\s*)?([-+*/^().\d\s,]+)\s*(?:=|\?|\?\s*$)?\s*",
            user, re.I)
        if mmath and re.search(r"\d\s*[-+*/^]\s*\d", mmath.group(1)):
            expr = mmath.group(1).replace(",", ".").strip()
            calc = reasoning.calculate_verified(expr)
            if calc is not None:
                v = calc.value
                val = f"{v:.0f}" if abs(v) >= 1e6 and v == int(v) else f"{v:g}"
                return (f"**Считаю: `{expr}`**\n\n"
                        f"Результат: **{val}**\n"
                        f"Проверка: {'✅ обратной операцией — сходится' if calc.verified else '⚠️ не сходится'}")
        # текстовые задачи с пошаговым рассуждением
        a = reasoning.try_reason(user)
        if a is not None:
            return a
        # «напиши функцию X» — своя обученная модель пишет рабочий код
        if self._is_code_request(user) and self.model is not None and not self._is_sft():
            code_out = self._code_gen_answer(user, max_new_tokens=220)
            if code_out is not None:
                self.session.add("user", user)
                self.session.add("assistant", code_out)
                return code_out
        # «напиши скрипт/программу, который...» — автономный решатель с проверкой запуском
        if re.search(r"(напиши|сделай|создай|нужен|нужна|нужно)\s+"
                     r"(скрипт|программ\w*|утилит\w*|инструмент)", user.lower()):
            from .solver import can_solve, solve
            if can_solve(user):
                # в веб-режиме не сохраняем файлы на диск пользователя
                rep = solve(user, allow_save=not self.project.readonly)
                self.session.add("user", user)
                self.session.add("assistant", rep.render())
                return rep.render()
        # работа с реальным проектом: файлы, поиск, тесты, git
        try:
            tool_res = self.project.try_handle(user)
        except Exception as exc:  # noqa: BLE001 - инструмент не должен ронять чат
            print(f"[chat] инструмент упал: {exc}")
            tool_res = None
        if tool_res is not None:
            out = tool_res.render()
            self.session.add("user", user)
            self.session.add("assistant", out)
            return out
        # «напиши/реализуй функцию X» — точный шаблон движка (30 проверенных функций)
        if re.search(r"(напиши|написать|реализуй|реализовать|сгенерируй|покажи|создай|"
                     r"напишите|сделай)\b", user.lower()):
            a = code_answer(user)
            if a is not None:
                self.session.add("user", user)
                self.session.add("assistant", a)
                return a
        # фундаментальные знания: TCP, DNS, TLS, GC, замыкания, мьютексы, CAP, индексы,
        # кэш, безопасность, фронтенд, процессы разработки — раньше reasoning/cigen/winsdk
        a = knowledge_core.answer(user)
        if a is not None:
            # «сделай/сгенерируй CI» — это про действие, а не теорию: отдаём генератору
            if re.search(r"(сделай|создай|сгенерируй|настрой|добавь)\s+(мне\s+)?"
                         r"(ci|cd|docker|докер|pre.?commit|workflow)", user.lower()):
                a = None
            else:
                return a
        # многосоставный вопрос → план и разбор по частям
        if re.search(r"(составь план|как сделать|как подойти|план действий|что нужно,? чтобы|"
                     r"с чего начать|спроектируй|спроектировать|реализуй|реализовать|"
                     r"внедри|внедрить|как правильно)\b", user.lower()):
            return reasoning.plan(user).render()
        # код в сообщении → генерация тестов
        mtest = re.search(r"```(\w*)\n([\s\S]+?)```", user)
        if mtest and re.search(r"(напиши|сгенерируй|создай|нужны|сделай)\s+.*тест", user.lower()):
            from .testgen import gen_tests
            lang = (mtest.group(1) or "python").lower()
            if lang in ("python", "py", ""):
                tests = gen_tests(mtest.group(2), module_name="module")
                return ("Сгенерировал pytest-тесты по твоему коду. Проверь ожидания (TODO) "
                        "и сохрани в `tests/`:\n\n```python\n" + tests + "```")
        # CI/CD, Docker, pre-commit — по реальной структуре проекта
        a = ci_answer(user)
        if a is not None:
            return a
        # Windows/системные рецепты с готовым кодом
        a = winsdk.answer(user)
        if a is not None:
            return a
        # инженерные практики: SOLID, рекурсия, тесты, SQL, безопасность, отладка…
        # идут раньше KB: точный разбор темы важнее похожего чанка из доков
        a = practices.answer(user)
        if a is not None:
            return a
        # реальные материалы с GitHub (system design, DDD, паттерны, pytest-доки…)
        if use_kb and self._kb_is_confident(user, threshold=6.0):
            return self._kb_answer(user)
        # инструменты разработки из каталога GitHub
        a = self.toolbox.try_answer(user)
        if a is not None:
            return a
        a = maybe_run_tools(user)
        if a is not None:
            return a
        a = code_answer(user)
        if a is not None:
            return a
        return None

    # --------------------------------------------------- генерация кода моделью
    _CODE_TASK_RX = re.compile(
        r"(?:напиши|реализуй|сгенерируй|покажи|нужн[аоы]?)\s+(?:мне\s+)?"
        r"(?:функци[юя]|класс|метод|код|скрипт|алгоритм)?\s*(?:на\s+python\s+)?"
        r"(?:которая\s+|который\s+|для\s+)?(.+)$", re.I | re.S)


    def _code_gen_answer(self, user: str, max_new_tokens: int = 220) -> str | None:
        """Пишет функцию обученной моделью и ПРОВЕРЯЕТ синтаксис.

        Модель — претрейн на реальном коде, поэтому продолжает `def ...` рабочим
        телом. Если код не парсится — честно возвращаем None (fallback).
        """
        if self.model is None or self._is_sft():
            return None
        # Пользователь уже дал сигнатуру «def foo(x):» — сразу продолжаем её
        sig = re.match(r"^\s*def\s+([a-z_][a-z0-9_]*)\s*\(([^)]*)\)\s*:?\s*$",
                       user.strip(), re.I)
        if sig:
            fname, fargs = sig.group(1), sig.group(2).strip()
            if fname in _MODEL_READY_FNS:
                prompt = f"def {fname}({fargs or 'n'}):"
                return self._code_from_prompt(prompt, max_new_tokens)
            return None
        m = self._CODE_TASK_RX.search(user)
        if not m:
            return None
        task = m.group(1).strip().rstrip("?.!")
        if len(task) < 3:
            return None
        name = None
        for rx, fn_name in _TASK_FN_NAMES:
            if rx.search(task.lower()):
                name = fn_name
                break
        if name is None:
            mname = re.search(r"\b([a-z_][a-z0-9_]{2,})\b", task.lower())
            if mname and mname.group(1) not in ("для", "это", "the", "and", "python", "который"):
                name = mname.group(1)
        if name not in _MODEL_READY_FNS:
            return None   # неизвестную функцию модель придумывает — лучше шаблон движка
        arg = _FN_ARGS.get(name, "n")
        prompt = f"def {name}({arg}):"
        return self._code_from_prompt(prompt, max_new_tokens)

    def _code_from_prompt(self, prompt: str, max_new_tokens: int = 220) -> str | None:
        """Генерирует тело функции по сигнатуре и проверяет синтаксис."""
        mname = re.match(r"def\s+([a-z_][a-z0-9_]*)\s*\(([^)]*)\)", prompt)
        name = mname.group(1) if mname else "f"
        arg = (mname.group(2).strip() or "n").split(",")[0].strip().split(":")[0].strip() or "n"
        ids = self.tokenizer.encode(prompt, allow_special=False)
        # max_seq_len может быть меньше резерва 300 (например 96 у MoE): тогда
        # отрицательный срез даёт пустой список — берём минимум, а не «-(-204)»
        keep = max(32, self.model.cfg.max_seq_len - 300)
        ids = ids[-keep:]
        with torch.no_grad():
            out = self.model.generate(
                torch.tensor([ids], dtype=torch.long, device=self.device),
                max_new_tokens=max_new_tokens, temperature=0.15, top_k=20,
                top_p=0.9, repetition_penalty=1.12,
                stop_ids={self.tokenizer.special_ids["<|eos|>"]},
            )
        body = self.tokenizer.decode(out[0].tolist())
        body = body.split("```")[0]
        code, tree = None, None
        for argi in (arg, "s", "n", "lst"):
            cand = f"def {name}({argi})"
            first = body.split("\n", 1)[0]
            if first.lstrip().startswith(")"):
                cand += first.split(")", 1)[0] + ")" + first.split(")", 1)[-1]
                cand += "\n" + body.split("\n", 1)[1] if "\n" in body else ""
            else:
                cand += ":\n" + body
            try:
                t = ast.parse(cand)
            except SyntaxError:
                continue
            if any(isinstance(n, ast.FunctionDef) for n in t.body):
                code, tree = cand, t
                break
        if code is None or tree is None:
            return None
        fns = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
        if not fns or len(fns[0].body) < 2:
            return None
        if all(isinstance(n, (ast.Pass, ast.Constant)) for n in fns[0].body):
            return None
        code = code.rstrip() + "\n"
        fn = fns[0]
        # эвристика «код похож на настоящий»: есть return или вызов внутри
        has_return = any(isinstance(n, ast.Return) for n in ast.walk(fn))
        has_call = any(isinstance(n, ast.Call) for n in ast.walk(fn))
        has_loop = any(isinstance(n, (ast.For, ast.While, ast.If)) for n in ast.walk(fn))
        if not (has_return or has_call) or not (has_loop or has_return):
            return None
        check = ""
        tpls = _FN_TESTS.get(name)
        if tpls:
            from .execute import verify_function
            calls = [c.format(f=fn.name) for c, _ in tpls]
            expected = [e for _, e in tpls]
            res = verify_function(code, calls)
            if not res.ok:
                return None      # модель написала нерабочий код — лучше шаблон движка
            out_lines = [ln.strip() for ln in res.stdout.strip().splitlines() if "=" in ln]
            got = [ln.rsplit("=", 1)[-1].strip() for ln in out_lines]
            if got != expected:
                return None      # код работает, но считает НЕ ТО — не отдаём
            check = "\n\n**Проверил на реальных примерах:**\n```\n" + \
                    re.sub(r"^\s+", "", res.stdout.strip()) + "\n```"
        return (f"**Функция `{fn.name}`** — написал моей обученной моделью (Aura-41M) "
                f"и проверил, что код парсится:\n\n```python\n{code}```{check}\n\n"
                f"Модель училась на 2411 реальных файлах с GitHub (12 репозиториев). "
                f"Если нужна другая сигнатура/логика — скажи, поправлю.")

    def _is_sft(self) -> bool:
        meta = getattr(self, "_ckpt_meta", None) or {}
        return meta.get("type") == "sft"

    def _sft_generate(self, user: str, kb_ctx: str, max_new_tokens: int, temperature: float) -> str:
        """Диалоговая генерация: модель после SFT знает формат <|user|>/<|assistant|>."""
        prompt = self.session.render(self.persona, user, kb_ctx)
        ids = self.tokenizer.encode(prompt, allow_special=True)
        max_ctx = max(32, self.model.cfg.max_seq_len - 256)
        ids = ids[-max_ctx:]
        with torch.no_grad():
            out = self.model.generate(  # возвращает ТОЛЬКО новые токены
                torch.tensor([ids], dtype=torch.long, device=self.device),
                max_new_tokens=max_new_tokens, temperature=temperature, top_k=40,
                top_p=0.9, repetition_penalty=1.1,
                stop_ids={self.tokenizer.special_ids["<|eos|>"]},
            )
        text = self.tokenizer.decode(out[0].tolist()).strip()
        text = re.split(r"<\|(?:user|system|bos|eos)\|>", text)[0].strip()
        return text or "(модель не ответила)"

    def _pretrain_generate(self, user: str, max_new_tokens: int, temperature: float) -> str:
        """Генерация претрейн-моделью: простой текстовый промпт, продолжение — ответ."""
        assert self.model is not None
        cons = re.search(r"(?:продолжи|допиши|продолжение)\s*[:\-]?\s*(.+)$", user, re.I | re.S)
        prompt = cons.group(1).strip() if cons else user.strip()
        ids = self.tokenizer.encode(prompt, allow_special=False)
        max_ctx = self.model.cfg.max_seq_len - 256
        ids = ids[-max_ctx:]
        input_ids = torch.tensor([ids], dtype=torch.long, device=self.device)
        out = self.model.generate(
            input_ids, max_new_tokens=max_new_tokens, temperature=temperature, top_k=50,
            top_p=0.92, repetition_penalty=1.15,
            stop_ids={self.tokenizer.special_ids["<|eos|>"]},
        )
        text = self.tokenizer.decode(out[0].tolist()).strip()
        return text or "(модель не продолжила текст)"

    def _backend_answer(self, user: str, kb_ctx: str, max_new_tokens: int,
                        temperature: float) -> str:
        """Гибридный режим: знания Aura + локальная LLM через Ollama."""
        persona = CODER_PERSONA if self._is_code_request(user) or self._is_math_request(user) else self.persona
        sys_txt = persona
        if kb_ctx:
            sys_txt += "\n\nФакты из базы знаний Aura (используй, если релевантно):\n" + kb_ctx
        messages: list[dict] = [{"role": "system", "content": sys_txt}]
        for m in self.session.history[-12:]:
            messages.append({"role": m.role, "content": m.content})
        messages.append({"role": "user", "content": user})
        try:
            return self.backend.chat(messages, temperature=temperature,
                                     max_tokens=max(max_new_tokens, 1024))
        except BackendError as e:
            print(f"[chat] backend error: {e}")
            # деградация: встроенная модель/база знаний
            if self.model is not None:
                prompt = self.session.render(persona, user, kb_ctx)
                return self.generate(prompt, max_new_tokens=max_new_tokens, temperature=temperature)
            return self._kb_answer(user)

    # ------------------------------------------------------------ основной ответ
    def answer(self, user: str, use_kb: bool = True, max_new_tokens: int = 400,
               temperature: float = 0.7) -> str:
        # 1) вычислимые запросы (контраст, палитра, математика, код-шаблоны) — точно
        local = self._local_answer(user, use_kb)
        if local is not None:
            self.session.add("user", user)
            self.session.add("assistant", local)
            return local
        kb_ctx = self.retrieve(user, top_k=3) if use_kb else ""
        # 2) гибридный режим: локальная LLM побольше
        if self.backend is not None:
            text = self._backend_answer(user, kb_ctx, max_new_tokens, temperature)
            self.session.add("user", user)
            self.session.add("assistant", text)
            return text
        # 3) своя обученная модель: отвечаем ею только на «творческие»/свободные запросы,
        #    когда база знаний не даёт точного ответа (модель претрейн — стиль она знает лучше)
        if self.model is None:
            return self._kb_answer(user)
        if kb_ctx and self._kb_is_confident(user):
            return self._kb_answer(user)
        text = (self._sft_generate(user, kb_ctx, max_new_tokens, temperature)
                if self._is_sft() else
                self._pretrain_generate(user, max_new_tokens, temperature))
        self.session.add("user", user)
        self.session.add("assistant", text)
        return text

    def _kb_is_confident(self, user: str, threshold: float = 4.0) -> bool:
        """Есть ли в базе знаний действительно релевантный ответ (порог по BM25)."""
        if self.kb is None:
            return False
        try:
            hits = self.kb.search(user, top_k=2)
        except Exception:  # noqa: BLE001
            return False
        return bool(hits) and hits[0][1] >= threshold

    def _kb_answer(self, user: str) -> str:
        """Ответ без LLM: самые релевантные фрагменты, очищенные и с источниками."""
        if self.kb is None:
            return ("Модель ещё не обучена, а индекс базы знаний не собран.\n"
                    "Запусти `python scripts/build_knowledge.py`, затем — "
                    "`python scripts/train.py` (см. README).")
        hits = self.kb.search(user, top_k=3)
        if not hits:
            return ("В моей базе знаний нет ответа на это. Я знаю дизайн, фронтенд/бэкенд, "
                    "AI-инженерию, карьеру и обучение. Переформулируй вопрос или добавь "
                    "материалы в папку knowledge/ — и пересобери индекс.")
        parts = []
        seen_titles = set()
        for ch, score in hits:
            title = ch.title
            body = re.sub(r"^#+\s*", "", ch.text, flags=re.M).strip()
            # убираем служебную строку «Категория: ...» и дублирующий заголовок
            body = re.sub(r"^Категория:[^\n]*\n+", "", body)
            for _ in range(2):
                body = re.sub(r"^\s*" + re.escape(title) + r"\s*\n+", "", body)
            if title in seen_titles:
                continue
            seen_titles.add(title)
            parts.append(f"**{title}**\n{body}")
        sources = ", ".join(sorted({ch.source.replace(".md", "") for ch, _ in hits}))
        text = "\n\n".join(parts)
        text += f"\n\n_Источники: {sources}_"
        text += "\n\n_(Подробный режим базы знаний. После обучения модели ответы станут диалоговыми.)_"
        self.session.add("user", user)
        self.session.add("assistant", text)
        return text

    # ------------------------------------------------------------ практические утилиты
    def explain(self, topic: str) -> str:
        return self.answer(f"Объясни простыми словами: {topic}")
