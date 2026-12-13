"""Статистика по тексту: строки, слова, символы, частые слова."""
import re
import sys
from collections import Counter


def text_stats(text: str) -> dict:
    lines = text.splitlines()
    words = re.findall(r"\w+", text.lower())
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
