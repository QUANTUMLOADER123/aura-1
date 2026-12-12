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
