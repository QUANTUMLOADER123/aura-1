"""Генерирует SFT-датасет из базы знаний: вопрос → структурированный ответ.

Идея: ассистент должен уметь отвечать не только «поиском», но и в диалоговом
формате. Из каждого чанка знаний строим пару «вопрос (из заголовка) → ответ
(содержимое + рекомендации)», плюс шаблоны для типовых запросов.

Запуск: python data/make_sft_data.py
Выход:  data/sft.jsonl
"""
from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aura.rag import KnowledgeBase, tokenize  # noqa: E402

QA_TEMPLATES = [
    "Что такое {topic}?",
    "Расскажи про {topic}",
    "Объясни {topic}",
    "Как работает {topic}?",
    "Дай краткую суть: {topic}",
    "Что важно знать про {topic}?",
    "{topic} — как правильно?",
    "Подскажи про {topic}",
]

SYSTEM_ANSWERS = [
    ("Привет!", "Привет! Я Aura — ассистент по дизайну, разработке и обучению. Спроси что угодно: "
                "например, «как выбрать цвет для интерфейса» или «как спроектировать REST API»."),
    ("Кто ты?", "Я Aura — компактная локальная языковая модель, обученная с нуля, "
                "с базой знаний по дизайну, фронтенду, бэкенду, AI и обучению."),
    ("Что ты умеешь?", "Помогаю с дизайном интерфейсов (принципы, цвет, типографика, UX), "
                       "разработкой (CSS, JS, React, API, Python, БД), AI (LLM, RAG, промпты) "
                       "и обучением. Отвечаю конкретно, с примерами и шагами."),
]


def clean_title(t: str) -> str:
    t = re.sub(r"\([^)]*\)", "", t).strip()
    return t


def main() -> int:
    kb = KnowledgeBase()
    kb.build_from_dir(str(ROOT / "knowledge"), verbose=False)
    rng = random.Random(7)
    rows: list[dict] = []

    for q, a in SYSTEM_ANSWERS:
        rows.append({"messages": [{"role": "user", "content": q},
                                  {"role": "assistant", "content": a}]})

    for ch in kb.chunks:
        title = clean_title(ch.title)
        if len(title) < 4:
            continue
        body = re.sub(r"^#+\s*", "", ch.text, flags=re.M).strip()
        body = re.sub(r"^Категория:[^\n]*\n+", "", body)
        body = re.sub(r"^" + re.escape(ch.title) + r"\s*\n+", "", body)
        if len(body) < 80:
            continue
        body = body[:1800]
        qs = rng.sample(QA_TEMPLATES, k=min(3, len(QA_TEMPLATES)))
        for q in qs:
            rows.append({"messages": [
                {"role": "user", "content": q.format(topic=title.lower())},
                {"role": "assistant", "content": body},
            ]})

    # вопросы «как сделать X», «что такое X», «почему X» — по темам из базы
    topics = sorted({clean_title(c.title) for c in kb.chunks if 4 < len(c.title) < 40})
    for i in range(200):
        t = rng.choice(topics).lower()
        q = rng.choice([f"Как разобраться с {t}?", f"Почему {t} важно?", f"С чего начать: {t}?",
                        f"Что почитать про {t}?", f"Практика по {t}?"])
        hits = kb.search(t, top_k=2)
        if not hits:
            continue
        ans = "\n\n".join(re.sub(r"^#+\s*", "", h[0].text, flags=re.M).strip()[:900] for h in hits)
        rows.append({"messages": [{"role": "user", "content": q},
                                  {"role": "assistant", "content": ans}]})

    out = ROOT / "data" / "sft.jsonl"
    with open(out, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    size_mb = out.stat().st_size / 1e6
    print(f"[sft] примеров: {len(rows):,}, файл: {out} ({size_mb:.1f} МБ)")
    print(f"      диалогов: {len(rows):,} | уникальных ответов: {len({r['messages'][1]['content'][:100] for r in rows})}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
