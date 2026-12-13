"""Тесты новых движков фазы 3: toolbox, testgen, cigen, code_master."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aura import cigen, testgen, toolbox  # noqa: E402
from aura.code_master import small_talk, try_answer  # noqa: E402


# ─────────────────────────────── математика
def test_math_percent():
    assert "36" in try_answer("15% от 240")


def test_math_equation():
    out = try_answer("Реши уравнение 3x + 5 = 20")
    assert "5" in out and "x" in out and "Ответ" in out


def test_math_base_conversion():
    assert "11111111" in try_answer("Переведи 255 из 10 в 2 систему счисления")


def test_math_power():
    assert "1024" in try_answer("2 в степени 10")


def test_no_false_math():
    # не должно пытаться «решать» обычный текст
    assert try_answer("что такое дизайн-система") is None


def test_small_talk():
    assert "Aura" in small_talk("Привет!")
    assert small_talk("Расскажи про BFS") is None


# ─────────────────────────────── toolbox
def test_toolbox_catalog_loaded():
    tb = toolbox.ToolBox()
    assert sum(len(v) for v in tb.catalog.values()) > 100, "каталог GitHub не собран"


def test_toolbox_card():
    tb = toolbox.ToolBox()
    rec = tb.find("pytest")
    assert rec is not None
    assert "pytest" in tb.card(rec)


def test_toolbox_compare_stdlib():
    tb = toolbox.ToolBox()
    out = tb.try_answer("Что лучше: pytest или unittest?")
    assert out is not None and "unittest" in out


def test_toolbox_advise_tests():
    tb = toolbox.ToolBox()
    out = tb.try_answer("Какие библиотеки для тестирования в Python?")
    assert out is not None and "pytest" in out.lower()


# ─────────────────────────────── testgen
def test_testgen_generates_runnable_code():
    src = '''
def add(a: int, b: int) -> int:
    """Складывает."""
    return a + b

def divide(a: float, b: float) -> float:
    if b == 0:
        raise ZeroDivisionError("b=0")
    return a / b
'''
    code = testgen.gen_tests(src, "calc")
    assert "def test_add_smoke" in code
    assert "pytest.raises(ZeroDivisionError)" in code
    # сгенерированный код должен быть валидным Python
    compile(code, "<tests>", "exec")


def test_testgen_empty_module():
    code = testgen.gen_tests("x = 1\n", "mod")
    assert "публичных функций" in code


# ─────────────────────────────── cigen
def test_cigen_detect_python(tmp_path):
    (tmp_path / "requirements.txt").write_text("fastapi\npsycopg\nredis\n")
    st = cigen.detect(tmp_path)
    assert st["python"] and st["fastapi"] and st["postgres"] and st["redis"]


def test_cigen_compose_no_duplicate_depends_on():
    import yaml
    d = yaml.safe_load(cigen.compose({"postgres": True, "redis": True}))
    deps = d["services"]["app"]["depends_on"]
    assert set(deps) == {"db", "redis"}


def test_cigen_ci_is_valid_yaml():
    import yaml
    yaml.safe_load(cigen.gh_actions_python({"python": True}))
    yaml.safe_load(cigen.gh_actions_node({"node": True, "package_manager": "npm"}))


# ─────────────────────────────── practices
def test_practices_solid_not_solidjs():
    from aura import practices
    out = practices.answer("Что такое SOLID?")
    assert out is not None and "Single Responsibility" in out
    assert "solidjs" not in out.lower()


def test_practices_topics_cover_key_areas():
    from aura import practices
    for q in ["flaky тесты", "мокнуть базу", "оптимизировать SQL", "SOLID",
              "Dockerfile", "монолит или микросервисы", "безопасность API"]:
        assert practices.answer(q) is not None, f"нет ответа на: {q}"


def test_practices_no_false_positive():
    from aura import practices
    assert practices.answer("сколько будет 2+2") is None


def test_chat_routes_solid_to_practices():
    from aura.chat import AuraChat
    c = AuraChat(checkpoint=None, tokenizer_path=ROOT / "checkpoints" / "tokenizer.json")
    out = c.answer("Что такое SOLID?")
    assert "Single Responsibility" in out


def test_big_number_formatting():
    # раньше выдавало 7.00665e+06 вместо точного числа
    assert "7006652" in try_answer("Сколько будет 1234*5678?")
    assert "e+" not in try_answer("1234*5678")


def test_float_formatting():
    out = try_answer("10/4")
    assert "2.5" in out


# ─────────────────────────────── reasoning
def test_reasoning_decompose():
    from aura.reasoning import decompose
    p = decompose("Найди сумму 5 и 7, затем умножь на 2")
    assert p is not None and len(p.steps) == 2


def test_reasoning_verified_calc():
    from aura.reasoning import calculate_verified
    r = calculate_verified("1234*5678")
    assert r is not None and r.value == 7006652 and r.verified


def test_reasoning_word_problem():
    from aura.reasoning import try_reason
    out = try_reason("В корзине было 15 яблок, добавили ещё 8, потом съели 3")
    assert out is not None and "20" in out and "Ответ" in out


def test_reasoning_plan():
    from aura.reasoning import plan
    p = plan("Добавить API для экспорта заказов")
    assert len(p.steps) >= 5 and any("API" in s.text or "ресурс" in s.text for s in p.steps)


def test_reasoning_critique_finds_issues():
    from aura.reasoning import critique
    c = critique("Как известно, это важно. ```python\nprint(1)")
    assert c.score < 100 and "незакрытый" in " ".join(c.issues)


def test_reasoning_review_code():
    from aura.reasoning import review_code
    out = review_code("def f(x, c=[]):\n  try: pass\n  except: pass\n")
    assert "изменяемый" in out and "except" in out and "/100" in out


def test_reasoning_review_syntax_error():
    from aura.reasoning import review_code
    out = review_code("def f(:\n  pass\n")
    assert "Синтаксическая ошибка" in out


def test_reasoning_sequence_ops():
    """Поток операций: порядок глаголов в тексте = порядок вычислений."""
    from aura.reasoning import try_reason
    # сначала потратил, потом заработал — порядок важен
    out = try_reason("Было 100 рублей, потратил 35, потом заработал 50. Сколько стало?")
    assert out is not None and "115" in out
    # удвоение
    out2 = try_reason("Было 12 литров, вылили 5, добавили 3, удвоили. Сколько стало?")
    assert out2 is not None and "20" in out2


def test_reasoning_no_false_positive():
    """На обычных вопросах решатель задач не должен срабатывать."""
    from aura.reasoning import try_reason
    for q in ["Как устроен event sourcing?", "Что такое Docker?", "Напиши функцию"]:
        assert try_reason(q) is None


def test_reasoning_ast_metrics():
    """AST-метрики: функции без docstring и с многими параметрами."""
    from aura.reasoning import review_code
    code = "def f(a, b, c, d, e, f2, g, h):\n    return a\n"
    out = review_code(code)
    assert "параметров" in out and "docstring" in out


def test_execute_sandbox_runs_code():
    """Песочница выполняет код и возвращает вывод."""
    from aura.execute import verify_function
    code = "def sq(x):\n    return x * x\n"
    r = verify_function(code, ["sq(5)", "sq(9)"])
    assert r.ok and "sq(5) = 25" in r.stdout and "sq(9) = 81" in r.stdout


def test_execute_blocks_dangerous():
    """Опасные конструкции отсекаются."""
    from aura.execute import run_python
    assert not run_python("import os\nos.system('rm -rf /')").ok
    assert not run_python("eval('1+1')").ok
    assert not run_python("while True:\n    pass", timeout=1).ok


def test_execute_reports_errors():
    """Ошибки исполнения возвращаются понятным текстом."""
    from aura.execute import run_python
    r = run_python("print(1/0)")
    assert not r.ok and "ZeroDivisionError" in r.error


def test_execute_in_thread():
    """Песочница работает в рабочем потоке (как на HTTP-сервере)."""
    import threading
    from aura.execute import run_python
    res = {}
    def worker():
        res["ok"] = run_python("print(2 + 2)").ok
        res["timeout"] = not run_python("while True:\n    pass", timeout=1).ok
    th = threading.Thread(target=worker); th.start(); th.join()
    assert res == {"ok": True, "timeout": True}


def test_agent_tools_files(tmp_path):
    """Агент читает/пишет файлы и не выходит за корень проекта."""
    from aura.agent import ProjectTools
    t = ProjectTools(tmp_path)
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    r = t.read_file("a.py")
    assert r.ok and "x = 1" in r.body
    w = t.write_file("sub/b.py", "print('hi')\n")
    assert w.ok and (tmp_path / "sub" / "b.py").exists()
    # выход за корень запрещён
    assert not t.read_file("../etc/passwd").ok


def test_agent_tools_search(tmp_path):
    from aura.agent import ProjectTools
    (tmp_path / "m.py").write_text("def target():\n    pass\n", encoding="utf-8")
    t = ProjectTools(tmp_path)
    r = t.search("target")
    assert r.ok and "m.py:1" in r.body


def test_agent_tools_blocks_dangerous():
    """Опасные команды не запускаются."""
    from aura.agent import ProjectTools
    t = ProjectTools()
    assert not t.run("rm -rf /").ok
    assert not t.run("git push").ok
    assert not t.run("sudo apt install").ok
    assert not t.run("curl http://evil").ok


def test_agent_tools_run_safe_command():
    from aura.agent import ProjectTools
    t = ProjectTools()
    r = t.run("python -c print(1)") if False else t.run("ls")
    assert r.ok


def test_chat_handles_project_requests():
    """Чат направляет запросы про проект в инструменты."""
    from aura.chat import AuraChat
    c = AuraChat(checkpoint=None, tokenizer_path="checkpoints/tokenizer_v2.json")
    out = c.answer("Что изменилось?", use_kb=True)
    assert "git status" in out or "изменен" in out.lower()


def test_solver_writes_and_runs_programs():
    """Решатель пишет программу и подтверждает её запуском."""
    from aura.solver import can_solve, solve
    assert can_solve("Напиши скрипт проверки JSON")
    rep = solve("Напиши скрипт проверки JSON", allow_save=False)
    assert rep.ok and rep.attempts and rep.attempts[-1].result.ok


def test_solver_rejects_unknown():
    from aura.solver import can_solve, solve
    assert not can_solve("Расскажи анекдот про кота")
    assert not solve("Расскажи анекдот про кота").attempts


def test_execute_extended_modules():
    """csv/io/pathlib разрешены, но опасные операции — нет."""
    from aura.execute import run_python
    assert run_python("import csv, io\nprint(len(list(csv.DictReader(io.StringIO('a\\n1\\n'))) ))").ok
    assert not run_python("import os\nos.system('id')").ok
    assert not run_python("import shutil\nshutil.rmtree('/tmp')").ok


def test_cli_agent_commands():
    """CLI: agent ls/status и do выполняются без ошибок."""
    import subprocess
    def run(*a):
        return subprocess.run([sys.executable, "-m", "aura.cli", *a], cwd=ROOT,
                              capture_output=True, text=True, timeout=120)
    r = run("agent", "ls", ".", "--depth", "1")
    assert r.returncode == 0 and "aura/" in r.stdout
    r = run("agent", "status")
    assert r.returncode == 0 and "git status" in r.stdout
    r = run("do", "--no-kb", "Найди ProjectTools")
    assert r.returncode == 0 and "agent.py" in r.stdout


def test_agent_continue_reading(tmp_path):
    """«продолжи» читает следующую порцию и корректно говорит о конце."""
    from aura.agent import ProjectTools
    (tmp_path / "big.py").write_text("\n".join(f"x{i} = {i}" for i in range(500)), encoding="utf-8")
    t = ProjectTools(tmp_path)
    r1 = t.try_handle("Покажи файл big.py")
    assert r1.ok and "x0 = 0" in r1.body
    r2 = t.try_handle("продолжи")
    assert r2.ok and "x200 = 200" in r2.body
    # третий раз — уже конец (500 строк, читаем 201..400, потом 401..500, потом конец)
    t.read_file("big.py", start=401)
    r3 = t.try_handle("продолжи")
    assert r3.ok and "конец" in r3.title.lower()


def test_agent_case_insensitive_paths(tmp_path):
    from aura.agent import ProjectTools
    (tmp_path / "README.md").write_text("# hello\n", encoding="utf-8")
    t = ProjectTools(tmp_path)
    assert t.try_handle("Покажи файл readme.md").ok


def test_agent_readonly_mode():
    """Веб-режим: чтение и безопасный git — можно; запись, тесты, процессы — нет."""
    from aura.agent import ProjectTools
    t = ProjectTools(readonly=True)
    assert t.read_file("README.md").ok
    assert t.run("git status --short").ok          # чтение состояния разрешено
    assert not t.write_file("x.txt", "data").ok    # запись запрещена
    assert not t.run("python -m pytest tests/ -q").ok  # запуск тестов запрещён
    assert not t.run("ls > /tmp/x").ok             # редирект запрещён всегда


def test_agent_blocks_code_injection():
    """Обход песочницы через python -c / node -e / bash -c / пайпы запрещён."""
    from aura.agent import ProjectTools
    t = ProjectTools()
    attacks = [
        "python -c 'import os; os.system(\"id\")'",
        "python3 -c print(1)",
        "node -e 'process.exit()'",
        "bash -c 'ls'",
        "ls > /tmp/out",
        "ls | grep aura",
        "python -m http.server",
    ]
    for a in attacks:
        assert not t.run(a).ok, f"пропущена инъекция: {a}"
    # легитимное не сломано
    assert t.run("git log --oneline -1").ok


def test_agent_write_via_chat(tmp_path):
    """«создай файл X» пишет файл и показывает дифф; в readonly — отказ."""
    from aura.agent import ProjectTools
    t = ProjectTools(tmp_path)
    r = t.try_handle("Создай файл notes.md с содержимым: # Заметки")
    assert r.ok and (tmp_path / "notes.md").read_text(encoding="utf-8").startswith("# Заметки")
    assert "```diff" in r.body
    ro = ProjectTools(tmp_path, readonly=True)
    assert not ro.try_handle("Создай файл x.txt с содержимым: hi").ok


def test_agent_project_facts(tmp_path):
    """Вопросы о проекте отвечаются фактами из файлов, а не догадками."""
    from aura.agent import ProjectTools
    (tmp_path / "pyproject.toml").write_text('[project]\nrequires-python = ">=3.11"\n', encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_x.py").write_text(
        "def test_a():\n    pass\n\ndef test_b():\n    pass\n", encoding="utf-8")
    t = ProjectTools(tmp_path)
    r = t.try_handle("Сколько тестов в проекте?")
    assert r.ok and "2" in r.title
    r = t.try_handle("Какая версия Python нужна?")
    assert r.ok and ">=3.11" in r.body
    (tmp_path / "src.py").write_text("def run_python(code):\n    pass\n", encoding="utf-8")
    r = t.try_handle("Где в проекте обрабатывается исполнение кода?")
    assert r.ok and "src.py" in r.body


def test_agent_explains_file(tmp_path):
    """«объясни файл» разбирает структуру: классы, методы, функции."""
    from aura.agent import ProjectTools
    (tmp_path / "mod.py").write_text(
        '"""Модуль-пример."""\n\nimport os\n\n\nclass A:\n    def m(self):\n        pass\n\n\n'
        'def f(x, y):\n    return x + y\n', encoding="utf-8")
    t = ProjectTools(tmp_path)
    r = t.try_handle("Объясни файл mod.py")
    assert r.ok and "class A" in r.body and "def f(x, y)" in r.body
    assert "Модуль-пример" in r.body


def test_web_mode_does_not_write_sandbox():
    """Веб-режим решает задачи, но не пишет файлы в sandbox/."""
    import os
    from aura.chat import AuraChat
    c = AuraChat(checkpoint=None, tokenizer_path="checkpoints/tokenizer_v2.json", readonly_tools=True)
    before = set(os.listdir(ROOT / "sandbox")) if (ROOT / "sandbox").exists() else set()
    out = c.answer("Напиши скрипт чтения CSV", use_kb=True)
    after = set(os.listdir(ROOT / "sandbox")) if (ROOT / "sandbox").exists() else set()
    assert after == before, f"веб-режим создал файлы: {after - before}"
    assert "работает" in out or "Задача" in out


def test_knowledge_core_exact_answers():
    """Фундаментальные темы отвечаются точно, а не похожим чанком."""
    from aura import knowledge_core
    cases = {
        "Как устроен TCP?": "рукопожат",
        "Что такое DNS?": "резолв",
        "Как работает HTTPS?": "TLS",
        "Что такое мьютекс?": "дедлок",
        "Что такое CAP-теорема?": "разделен",
        "Как работает garbage collector?": "подсчёт ссылок",
        "Что такое замыканиe?": "окружени",
        "Что такое индекс в базе данных?": "B+tree",
        "Как работает JWT?": "подпись",
        "Что такое алгоритм Дейкстры?": "куч",
    }
    for q, needle in cases.items():
        out = knowledge_core.answer(q)
        assert out and needle.lower() in out.lower(), f"нет '{needle}' в ответе на {q}"


def test_knowledge_core_topics_count():
    from aura import knowledge_core
    assert len(knowledge_core.topics()) >= 19


def test_agent_project_stats(tmp_path):
    """Статистика проекта считает реальные файлы и строки."""
    from aura.agent import ProjectTools
    (tmp_path / "a.py").write_text("x = 1\ny = 2\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("# t\n\n# TODO: fix\n", encoding="utf-8")
    t = ProjectTools(tmp_path)
    r = t.try_handle("Покажи статистику проекта")
    assert r.ok and "2 файлов" in r.body or ".py" in r.body
    r2 = t.try_handle("Какие TODO остались?")
    assert r2.ok and "TODO" in (r2.body + r2.title).upper()


def test_agent_check_syntax(tmp_path):
    from aura.agent import ProjectTools
    (tmp_path / "good.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    t = ProjectTools(tmp_path)
    assert t.check_syntax(".").ok
    (tmp_path / "bad.py").write_text("def f(:\n", encoding="utf-8")
    assert not t.check_syntax(".").ok


def test_agent_make_tests(tmp_path):
    """Генерация каркаса тестов по сигнатурам файла."""
    from aura.agent import ProjectTools
    (tmp_path / "tests").mkdir()
    (tmp_path / "lib.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    t = ProjectTools(tmp_path)
    r = t.try_handle("Напиши тесты для файла lib.py")
    assert r.ok
    out = (tmp_path / "tests" / "test_lib_auto.py").read_text(encoding="utf-8")
    assert "test_add_smoke" in out and "import pytest" in out


def test_knowledge_core_architecture_topics():
    """Архитектура, данные и безопасность отвечаются точно."""
    from aura import knowledge_core
    cases = {
        "Что такое идемпотентность?": "повтор операции",
        "Какие стратегии кэширования?": "cache-aside",
        "Что такое transactional outbox?": "outbox",
        "Когда нужны микросервисы?": "граница",
        "Как защититься от SQL-инъекций?": "параметр",
        "Как хранить пароли?": "argon2",
        "Как работает rate limiting?": "token bucket",
        "Как делать миграции без даунтайма?": "expand",
    }
    for q, needle in cases.items():
        out = knowledge_core.answer(q)
        assert out and needle.lower() in out.lower(), f"нет '{needle}' в ответе на {q}"
    assert len(knowledge_core.topics()) >= 28


def test_knowledge_core_data_ml_topics():
    """ML/данные/алгоритмы отвечаются точно."""
    from aura import knowledge_core
    cases = {
        "Что такое переобучение?": "валидац",
        "Что такое precision и recall?": "TP",
        "Как работают эмбеддинги?": "косинус",
        "Как устроен трансформер?": "attention",
        "Что такое токенизация?": "BPE",
        "Как работает хеш-таблица?": "коллиз",
        "Что такое динамическое программирование?": "подзадач",
        "Когда жадный алгоритм не работает?": "рюкзак",
    }
    for q, needle in cases.items():
        out = knowledge_core.answer(q)
        assert out and needle.lower() in out.lower(), f"нет '{needle}' в ответе на {q}"
    assert len(knowledge_core.topics()) >= 37


def test_agent_json_and_diff_tools(tmp_path):
    """Валидация JSON с точной позицией ошибки, сравнение файлов."""
    from aura.agent import ProjectTools
    import json
    (tmp_path / "ok.json").write_text('{"a": 1, "b": [2]}', encoding="utf-8")
    (tmp_path / "bad.json").write_text('{"a": 1,}', encoding="utf-8")
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("x = 2\n", encoding="utf-8")
    t = ProjectTools(tmp_path)
    assert t.try_handle("Проверь json ok.json").ok
    bad = t.try_handle("Проверь json bad.json")
    assert not bad.ok and "колонка" in bad.body
    d = t.try_handle("Сравни файлы a.py и b.py")
    assert d.ok and "```diff" in d.body and "x = 2" in d.body


def test_agent_find_duplicates(tmp_path):
    """Поиск копипасты находит одинаковые блоки."""
    from aura.agent import ProjectTools
    block = "    a = compute()\n    b = transform(a)\n    c = validate(b)\n    d = persist(c)\n" \
            "    e = notify(d)\n    f = log(e)\n    g = audit(f)\n    return g\n"
    (tmp_path / "x.py").write_text("def f1():\n" + block, encoding="utf-8")
    (tmp_path / "y.py").write_text("def f2():\n" + block, encoding="utf-8")
    t = ProjectTools(tmp_path)
    r = t.try_handle("Найди дубликаты кода")
    assert r.ok and "≡" in r.body


def test_knowledge_core_web_topics():
    """Веб/фронтенд отвечаются точно."""
    from aura import knowledge_core
    cases = {
        "Как работает CORS?": "origin",
        "Что такое CSP?": "Content-Security-Policy",
        "Что такое Core Web Vitals?": "LCP",
        "Как работает React?": "state",
        "Как работает flexbox?": "flex",
        "Что такое доступность a11y?": "WCAG",
        "Зачем нужен бандлер?": "tree-shaking",
    }
    for q, needle in cases.items():
        out = knowledge_core.answer(q)
        assert out and needle.lower() in out.lower(), f"нет '{needle}' в ответе на {q}"
    assert len(knowledge_core.topics()) >= 44


def test_knowledge_core_process_topics():
    """Процессы разработки и инфраструктура отвечаются точно."""
    from aura import knowledge_core
    cases = {
        "Как делать код-ревью?": "Blocker",
        "Как настроить CI/CD?": "пайплайн",
        "Как уменьшить размер docker-образа?": "слой",
        "Как правильно логировать?": "уровн",
        "Что такое SLO?": "бюджет",
        "Сколько тестов писать?": "пирамид",
        "Что такое DDD?": "bounded context",
    }
    for q, needle in cases.items():
        out = knowledge_core.answer(q)
        assert out and needle.lower() in out.lower(), f"нет '{needle}' в ответе на {q}"
    assert len(knowledge_core.topics()) >= 52


def test_knowledge_precedence_over_action():
    """Теория — знание, действие — генератор."""
    from aura.chat import AuraChat
    c = AuraChat(checkpoint=None, tokenizer_path="checkpoints/tokenizer_v2.json")
    theory = c.answer("Как настроить CI/CD?", use_kb=True)
    assert "пайплайн" in theory.lower() or "CI" in theory[:100]
    action = c.answer("Сделай CI для проекта", use_kb=True)
    assert "```" in action  # генератор вернул конфиг


def test_no_regressions_after_knowledge_expansion():
    """Страж: знания не сломали базовые умения."""
    from aura.chat import AuraChat
    c = AuraChat(checkpoint=None, tokenizer_path="checkpoints/tokenizer_v2.json")
    checks = [
        ("Привет!", ["привет", "aura"]),
        ("Сколько будет 156 * 23?", ["3588"]),
        ("Напиши функцию проверки простого числа", ["is_prime"]),
        ("Запусти код: print(sum(range(1, 101)))", ["5050"]),
        ("Покажи структуру проекта", ["aura/"]),
        ("Что изменилось?", ["git status"]),
        ("Что такое SOLID?", ["solid"]),
        ("Какие линтеры для JS?", ["eslint"]),
    ]
    for q, needles in checks:
        a = c.answer(q, use_kb=True).lower()
        assert any(n in a for n in needles), f"регрессия: {q} → {a[:80]}"


def test_knowledge_core_network_topics():
    """Сеть/протоколы/масштаб отвечаются точно."""
    from aura import knowledge_core
    cases = {
        "Как работает CDN?": "cache-control",
        "Как работает балансировщик?": "round-robin",
        "Что такое monorepo?": "workspaces",
        "Как защитить API от брутфорса?": "MFA",
        "Что такое партиционирование?": "партици",
        "Что такое WebSocket?": "SSE",
        "Что такое gRPC?": "protobuf",
        "Как работает OAuth2?": "PKCE",
        "Что такое GraphQL?": "N+1",
    }
    for q, needle in cases.items():
        out = knowledge_core.answer(q)
        assert out and needle.lower() in out.lower(), f"нет '{needle}' в ответе на {q}"
    assert len(knowledge_core.topics()) >= 61


def test_knowledge_core_tools_cards():
    """Карточки конкретных инструментов из реальных README."""
    from aura import knowledge_core
    cases = {
        "Расскажи про Redis": "sorted set",
        "Что такое Kubernetes?": "pod",
        "Как работает Terraform?": "state",
        "Что такое Prometheus?": "counter",
        "Как настроить nginx?": "proxy_pass",
        "Что такое PostgreSQL?": "mvcc",
        "Что такое MongoDB?": "документ",
        "Как работает полнотекстовый поиск?": "инвертирован",
    }
    for q, needle in cases.items():
        out = knowledge_core.answer(q)
        assert out and needle.lower() in out.lower(), f"нет '{needle}' в ответе на {q}"
    assert len(knowledge_core.topics()) >= 70


def test_kb_expanded_after_docs_fetch():
    """База знаний выросла после загрузки документации."""
    from aura.rag import KnowledgeBase
    kb = KnowledgeBase.load(str(ROOT / "knowledge" / "index.pkl"))
    assert len(kb.chunks) >= 4400, f"чанков: {len(kb.chunks)}"
    hits = kb.search("redis структуры данных", top_k=3)
    assert hits and any("redis" in h[0].source.lower() for h in hits)
