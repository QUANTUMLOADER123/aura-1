"""Инструменты Aura: реальные вычисления, а не галлюцинации.

* контраст WCAG (проверка AA/AAA);
* палитра из базового цвета (нейтрали + семантические состояния);
* размеры сетки/типографики;
* оценка скорости обучения (сколько времени займёт обучение модели).
"""
from __future__ import annotations

import math
import re


# ---------------------------------------------------------------- цвет
def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6 or not re.fullmatch(r"[0-9a-fA-F]{6}", h):
        raise ValueError(f"неверный hex: {hex_color}")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#" + "".join(f"{max(0, min(255, int(round(c)))):02x}" for c in rgb)


def _srgb_to_lin(c: float) -> float:
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_color: str) -> float:
    r, g, b = hex_to_rgb(hex_color)
    return 0.2126 * _srgb_to_lin(r) + 0.7152 * _srgb_to_lin(g) + 0.0722 * _srgb_to_lin(b)


def contrast_ratio(fg: str, bg: str) -> float:
    l1, l2 = relative_luminance(fg), relative_luminance(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def wcag_report(fg: str, bg: str) -> dict:
    r = contrast_ratio(fg, bg)
    return {
        "ratio": round(r, 2),
        "aa_text": r >= 4.5,
        "aaa_text": r >= 7.0,
        "aa_large": r >= 3.0,
        "aa_ui": r >= 3.0,
        "verdict": "AA" if r >= 4.5 else ("только крупный текст" if r >= 3 else "не проходит"),
    }


def rgb_to_hsl(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    r, g, b = [c / 255 for c in rgb]
    mx, mn = max(r, g, b), min(r, g, b)
    l = (mx + mn) / 2
    if mx == mn:
        return 0.0, 0.0, l * 100
    d = mx - mn
    s = d / (2 - mx - mn) if l > 0.5 else d / (mx + mn)
    if mx == r:
        h = (g - b) / d + (6 if g < b else 0)
    elif mx == g:
        h = (b - r) / d + 2
    else:
        h = (r - g) / d + 4
    return h * 60, s * 100, l * 100


def hsl_to_rgb(h: float, s: float, l: float) -> tuple[int, int, int]:
    h, s, l = h % 360, s / 100, l / 100

    def f(p: float, q: float, t: float) -> float:
        t %= 1
        if t < 1 / 6:
            return p + (q - p) * 6 * t
        if t < 1 / 2:
            return q
        if t < 2 / 3:
            return p + (q - p) * (2 / 3 - t) * 6
        return p

    if s == 0:
        return (round(l * 255),) * 3
    q = l * (1 + s) if l < 0.5 else l + s - l * s
    p = 2 * l - q
    return tuple(round(f(p, q, t) * 255) for t in (h / 360 + 1 / 3, h / 360, h / 360 - 1 / 3))


def palette(base_hex: str) -> dict:
    """Строит рабочую палитру вокруг базового цвета: шкала 50–900, статусы, текст."""
    rgb = hex_to_rgb(base_hex)
    h, s, l = rgb_to_hsl(rgb)
    scale = {}
    hsl_light = l
    L500 = min(52.0, max(38.0, hsl_light))  # основной оттенок в комфортном диапазоне
    steps = {"50": 97, "100": 94, "200": 86, "300": 76, "400": L500 + 10,
             "500": L500, "600": L500 - 8, "700": L500 - 16,
             "800": L500 - 24, "900": L500 - 32}
    for name, light in steps.items():
        # плавно снижаем насыщенность к полюсам шкалы, сохраняя hue
        rel = abs(light - 52) / 44.0  # 0 на 500, 1 на краях
        sat = min(100, s * (1.0 - 0.45 * rel))
        # основной (500) должен быть максимально близок к исходному цвету
        if name == "500":
            scale[name] = rgb_to_hex(rgb)
        else:
            scale[name] = rgb_to_hex(hsl_to_rgb(h, sat, light))
    # нейтрали с лёгким оттенком бренда
    neutral = {}
    for name, light in steps.items():
        neutral[name] = rgb_to_hex(hsl_to_rgb(h, min(10, s * 0.12), light))
    return {
        "base": base_hex,
        "scale": scale,
        "neutral": neutral,
        "on_primary": "#ffffff" if contrast_ratio("#ffffff", scale["500"]) < 4.5 else "#111111",
        "primary": scale["500"],
        "primary_hover": scale["600"],
        "danger": "#dc2626", "success": "#16a34a", "warning": "#d97706", "info": "#2563eb",
        "bg": "#ffffff", "surface": neutral["50"], "text": neutral["900"], "text_muted": neutral["600"],
    }


# ---------------------------------------------------------------- сетка/типографика
def type_scale(base_px: int = 16, ratio: float = 1.25) -> dict:
    names = ["xs", "sm", "base", "lg", "xl", "2xl", "3xl", "4xl"]
    factors = [0.75, 0.875, 1.0, 1.25, 1.5, 1.875, 2.25, 3.0]
    return {n: round(base_px * f, 1) for n, f in zip(names, factors)}


def spacing_scale(base_px: int = 4) -> dict:
    steps = [1, 2, 3, 4, 6, 8, 12, 16, 24]
    return {str(s * base_px): s * base_px for s in steps}


# ---------------------------------------------------------------- планировщик обучения
def training_estimate(params_m: float, tokens_m: float, flops_per_tok_per_param: float = 6.0,
                      tflops: float = 15.0, mfu: float = 0.35) -> dict:
    """Оценка времени обучения для модели params_m млн и tokens_m млн токенов."""
    flops = flops_per_tok_per_param * params_m * 1e6 * tokens_m * 1e6
    eff = tflops * 1e12 * mfu
    sec = flops / eff
    return {
        "flops": f"{flops:.2e}",
        "hours": round(sec / 3600, 2),
        "days": round(sec / 86400, 2),
        "assumption": f"{tflops} TFLOPS × {mfu:.0%} утилизации",
    }


# ---------------------------------------------------------------- детекторы намерений
_COLOR_RE = re.compile(r"#?([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")


def maybe_run_tools(text: str) -> str | None:
    """Если запрос — вычислимая задача, отвечаем вычислением, а не поиском."""
    low = text.lower()
    colors = _COLOR_RE.findall(text)
    colors = ["#" + c for c in colors if len(c) in (3, 6)]
    if colors and ("контраст" in low or "доступ" in low or "wcag" in low or "чита" in low):
        if len(colors) >= 2:
            rep = wcag_report(colors[0], colors[1])
            ok = "✅" if rep["aa_text"] else "❌"
            return (f"Контраст {colors[0]} на {colors[1]}: **{rep['ratio']}:1**.\n\n"
                    f"- AA обычный текст (≥4.5:1): {ok}\n"
                    f"- AAA (≥7:1): {'✅' if rep['aaa_text'] else '❌'}\n"
                    f"- Крупный текст/UI (≥3:1): {'✅' if rep['aa_large'] else '❌'}\n\n"
                    f"Вердикт: {rep['verdict']}.")
    if colors and ("палитр" in low or "палитра" in low or "схем" in low):
        p = palette(colors[0])
        rows = "\n".join(f"| {k} | `{v}` |" for k, v in p["scale"].items())
        return (f"Палитра вокруг {colors[0]} (primary = {p['primary']}):\n\n"
                f"| Шаг | HEX |\n|---|---|\n{rows}\n\n"
                f"Текст на primary: `{p['on_primary']}`. Нейтрали — в файле knowledge/design/02-color.md.")
    if "типографик" in low and ("шкал" in low or "размер" in low):
        ts = type_scale()
        return ("Модульная шкала (база 16 px, шаг 1.25):\n\n" +
                "\n".join(f"- {k}: {v} px" for k, v in ts.items()))
    return None
