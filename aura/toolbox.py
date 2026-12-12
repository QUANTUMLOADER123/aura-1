"""Toolbox Aura: ответы про инструменты разработки по реальному каталогу GitHub.

Использует `data/tools_catalog.json` (собирается `scripts/fetch_github_tools.py`):
звёзды, язык, описание, лицензия, дата последнего пуша, ссылки.

Умеет:
* «какие библиотеки для тестов в Python?» → подборка по категории/языку;
* «что лучше: pytest или unittest?» → сравнение двух инструментов по фактам;
* «расскажи про ruff» → карточка инструмента;
* «посоветуй линтер для JS» → топ по звёздам с рекомендацией;
* «что использовать для тестирования API?» → рекомендация под задачу (задача→инструмент).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = ROOT / "data" / "tools_catalog.json"

# Задача → (категория, приоритетные инструменты)
TASKS: list[tuple[re.Pattern, str, list[str]]] = [
    (re.compile(r"(юнит.?тест|unit.?test|тестир\w+|написать тест|pytest|какие.*тест|"
                r"библиотек\w*.*тест|инструмент\w*.*тест)", re.I),
     "testing", ["pytest-dev/pytest", "hypothesisWorks/hypothesis", "nedbat/coveragepy"]),
    (re.compile(r"(e2e|end.?to.?end|браузерн\w+ тест|сквозн\w+ тест|ui.?тест|playwright|cypress)", re.I),
     "testing", ["microsoft/playwright", "cypress-io/cypress", "microsoft/playwright-python"]),
    (re.compile(r"(api.?тест|тестир\w+\s+api|контрактн\w+ тест|postman)", re.I),
     "testing", ["kevin1024/vcrpy", "mswjs/msw", "encode/httpx"]),
    (re.compile(r"(линтинг|lint|линтер|форматтер|код.?стайл|стиль кода)", re.I),
     "linting", ["astral-sh/ruff", "psf/black", "pre-commit/pre-commit"]),
    (re.compile(r"(типизац|type.?check|mypy|типы в)", re.I),
     "linting", ["python/mypy", "microsoft/pyright"]),
    (re.compile(r"(ci.?cd|пайплайн|pipeline|github actions|gitlab ci|деплой)", re.I),
     "cicd", ["actions/checkout", "actions/cache", "nektos/act"]),
    (re.compile(r"(версир\w+|changelog|semver|релиз)", re.I),
     "cicd", ["semantic-release/semantic-release", "goreleaser/goreleaser"]),
    (re.compile(r"(rest api|бэкенд|backend|серверн\w+ прилож)", re.I),
     "backend", ["fastapi/fastapi", "django/django", "pydantic/pydantic"]),
    (re.compile(r"(orm|база данных.*python|sqlalchemy|миграц)", re.I),
     "backend", ["sqlalchemy/sqlalchemy", "sqlalchemy/alembic", "psycopg/psycopg"]),
    (re.compile(r"(асинхронн|async|await|asyncio)", re.I),
     "backend", ["encode/starlette", "encode/httpx", "aio-libs/aiohttp"]),
    (re.compile(r"(реакт|react|vue|svelte|angular|фронтенд|frontend|верстк)", re.I),
     "frontend", ["facebook/react", "vuejs/core", "sveltejs/svelte"]),
    (re.compile(r"(css|tailwind|стили|дизайн.?систем.*код)", re.I),
     "frontend", ["tailwindlabs/tailwindcss", "shadcn-ui/ui", "unocss/unocss"]),
    (re.compile(r"(кэш серверн|react.?query|state.?management|redux|zustand)", re.I),
     "frontend", ["tanstack/query", "pmndrs/zustand", "reduxjs/redux-toolkit"]),
    (re.compile(r"(векторн\w+.*(поиск|база|бд)|rag|эмбеддинг)", re.I),
     "databases", ["qdrant/qdrant", "pgvector/pgvector", "facebookresearch/faiss"]),
    (re.compile(r"(реляционн|postgres|база данных|бд)", re.I),
     "databases", ["postgres/postgres", "duckdb/duckdb", "redis/redis"]),
    (re.compile(r"(докер|docker|контейнер)", re.I),
     "devops", ["docker/compose", "moby/moby", "wagoodman/dive"]),
    (re.compile(r"(куберн|k8s|kubernetes|helm)", re.I),
     "devops", ["kubernetes/kubernetes", "helm/helm", "derailed/k9s"]),
    (re.compile(r"(llm|нейросет|нейронк|gpt|fine.?tun|дообучен|инференс)", re.I),
     "ai", ["huggingface/transformers", "huggingface/peft", "ggml-org/llama.cpp"]),
    (re.compile(r"(мониторинг|observability|метрик|трейс|логи)", re.I),
     "observability", ["prometheus/prometheus", "grafana/grafana", "open-telemetry/opentelemetry-python"]),
    (re.compile(r"(безопасн|уязвим|xss|csrf|секрет|аутентификац)", re.I),
     "security", ["OWASP/CheatSheetSeries", "cure53/DOMPurify", "gitleaks/gitleaks"]),
    (re.compile(r"(cli|консольн\w+ утилит|командн\w+ строка|терминал)", re.I),
     "cli", ["tiangolo/typer", "pallets/click", "Textualize/rich"]),
]

LANG_HINTS = {
    "python": re.compile(r"\bpython|пайтон\b", re.I),
    "javascript": re.compile(r"\bjs|javascript|нод|node\b", re.I),
    "typescript": re.compile(r"\bts|typescript\b", re.I),
    "go": re.compile(r"\bgo\b|голанг", re.I),
    "rust": re.compile(r"\brust\b|раст", re.I),
}


class ToolBox:
    def __init__(self, path: str | Path | None = None) -> None:
        self.catalog: dict[str, list[dict]] = {}
        p = Path(path or CATALOG_PATH)
        if p.exists():
            try:
                self.catalog = json.loads(p.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                self.catalog = {}
        # встроенные средства stdlib — не репозитории, но знать надо
        self.builtin = {
            "unittest": {"full_name": "python/unittest (stdlib)", "stars": 0, "language": "Python",
                         "description": "Встроенный фреймворк тестирования Python: TestCase, assertEqual, mock, discovery.",
                         "topics": ["stdlib", "testing"], "url": "https://docs.python.org/3/library/unittest.html",
                         "updated_at": None, "license": "PSF-2.0", "archived": False,
                         "forks": 0, "open_issues": 0},
            "doctest": {"full_name": "python/doctest (stdlib)", "stars": 0, "language": "Python",
                        "description": "Тесты прямо в docstring: примеры исполняются как тесты.",
                        "topics": ["stdlib", "testing"], "url": "https://docs.python.org/3/library/doctest.html",
                        "updated_at": None, "license": "PSF-2.0", "archived": False, "forks": 0, "open_issues": 0},
        }
        self.by_name = {r["full_name"].lower(): r for v in self.catalog.values() for r in v}
        self._alias = {}
        for full in self.by_name:
            self._alias[full.split("/")[-1].lower()] = full

    # ------------------------------------------------------------ поиск
    def find(self, name: str) -> dict | None:
        n = name.lower().strip()
        # короткие/нерелевантные строки не должны матчить инструменты
        if len(n) < 2 or n in {"n", "1", "2", "0", "none", "null", "что", "как", "это"}:
            return None
        for bname, rec in self.builtin.items():
            if n == bname:
                return rec
        if n in self.by_name:
            return self.by_name[n]
        if n in self._alias:
            return self.by_name[self._alias[n]]
        # частичное совпадение имени
        for full, rec in self.by_name.items():
            if n == full.split("/")[-1]:
                return rec
        return None

    def card(self, rec: dict) -> str:
        star = rec["stars"]
        stars = f"{star/1000:.1f}k" if star >= 1000 else str(star)
        lang = rec.get("language") or "—"
        lic = rec.get("license") or "—"
        upd = (rec.get("updated_at") or "")[:10]
        desc = (rec.get("description") or "").strip()
        topics = [t for t in (rec.get("topics") or [])[:6]]
        out = [f"**{rec['full_name']}** — {desc}", "",
               f"- ★ {stars} · язык: {lang} · лицензия: {lic} · обновлён: {upd}",
               f"- ссылка: {rec['url']}"]
        if topics:
            out.append(f"- темы: {', '.join(topics)}")
        if rec.get("archived"):
            out.append("- ⚠️ репозиторий заархивирован — не используй в новых проектах")
        return "\n".join(out)

    def advise(self, task_text: str, lang: str | None = None, top: int = 5) -> str | None:
        for rx, cat, priority in TASKS:
            if not rx.search(task_text):
                continue
            pool = self.catalog.get(cat, [])
            if not pool:
                continue
            if lang:
                lang_items = [r for r in pool if (r.get("language") or "").lower() == lang]
                if len(lang_items) >= 2:
                    pool = lang_items
            picks: list[dict] = []
            for name in priority:
                rec = self.find(name)
                if rec and rec in pool and rec not in picks:
                    picks.append(rec)
            rest = sorted([r for r in pool if r not in picks], key=lambda x: x["stars"], reverse=True)
            picks = (picks + rest)[:top]
            lines = [f"**Инструменты для этой задачи** (категория: {cat}):", ""]
            for r in picks:
                stars = r["stars"]
                stars_s = f"{stars/1000:.1f}k" if stars >= 1000 else str(stars)
                lines.append(f"- **`{r['full_name']}`** (★ {stars_s}, {r.get('language') or '—'}) — "
                             f"{(r.get('description') or '')[:130]}")
            lines.append("")
            lines.append("Рекомендую начать с первого — он самый популярный и живой "
                         "(проверь дату последнего пуша).")
            return "\n".join(lines)
        return None

    def compare(self, a: str, b: str) -> str | None:
        ra, rb = self.find(a), self.find(b)
        if not ra or not rb:
            return None
        lines = [f"**Сравнение: {ra['full_name']} vs {rb['full_name']}**", "",
                 "| | " + ra["full_name"] + " | " + rb["full_name"] + " |",
                 "|---|---|---|"]
        for key, label in [("stars", "★"), ("language", "Язык"), ("license", "Лицензия"),
                           ("updated_at", "Обновлён"), ("archived", "Архив")]:
            va, vb = ra.get(key), rb.get(key)
            if key == "updated_at":
                va, vb = (va or "")[:10], (vb or "")[:10]
            lines.append(f"| {label} | {va} | {vb} |")
        lines.append("")
        lines.append(f"- {ra['full_name']}: {(ra.get('description') or '')[:150]}")
        lines.append(f"- {rb['full_name']}: {(rb.get('description') or '')[:150]}")
        more = ra if ra["stars"] > rb["stars"] else rb
        lines.append("")
        if ra["stars"] == 0 or rb["stars"] == 0:
            extern = ra if ra["stars"] > 0 else rb
            std = rb if rb["stars"] == 0 else ra
            lines.append(f"`{std['full_name']}` — встроенный модуль Python (без установки), "
                         f"`{extern['full_name']}` — сторонняя библиотека (★{extern['stars']:,}). "
                         "На практике их комбинируют: unittest-стиль внутри pytest-раннера.")
        else:
            lines.append(f"По популярности лидирует **{more['full_name']}** (★{more['stars']:,}). "
                         "Но выбирай по задаче, экосистеме и дате последнего обновления.")
        return "\n".join(lines)

    def list_category(self, cat: str, lang: str | None = None, top: int = 12) -> str | None:
        pool = self.catalog.get(cat)
        if not pool:
            return None
        if lang:
            f = [r for r in pool if (r.get("language") or "").lower() == lang]
            pool = f or pool
        if cat == "testing":
            # для тестов важнее базовый инструментарий, а не e2e-гиганты
            prio = {"pytest-dev/pytest": 0, "hypothesisWorks/hypothesis": 1,
                    "nedbat/coveragepy": 2, "pytest-dev/pytest-cov": 3,
                    "microsoft/playwright": 4, "cypress-io/cypress": 5,
                    "vitest-dev/vitest": 6, "jestjs/jest": 7, "mswjs/msw": 8}
            pool = sorted(pool, key=lambda r: (prio.get(r["full_name"], 100), -r["stars"]))[:top]
        else:
            pool = sorted(pool, key=lambda r: r["stars"], reverse=True)[:top]
        names = {"testing": "тестирования", "linting": "линтинга", "cicd": "CI/CD",
                 "backend": "бэкенда", "frontend": "фронтенда", "databases": "баз данных",
                 "devops": "DevOps", "ai": "AI/ML", "observability": "наблюдаемости",
                 "security": "безопасности", "cli": "CLI"}
        lines = [f"**Инструменты {names.get(cat, cat)}** — топ по звёздам GitHub:", ""]
        for r in pool:
            s = r["stars"]
            lines.append(f"- **`{r['full_name']}`** (★ {s/1000:.1f}k, {r.get('language') or '—'}) — "
                         f"{(r.get('description') or '')[:120]}")
        return "\n".join(lines)

    # ------------------------------------------------------------ вход
    def try_answer(self, text: str) -> str | None:
        if not self.catalog:
            return None
        low = text.lower()
        lang = next((l for l, rx in LANG_HINTS.items() if rx.search(text)), None)

        # сравнение «A или B», «что лучше A vs B»
        for pat in (
            r"что\s+(?:лучше|выбрать|взять)[:,]?\s+([\w.\-]+)\s*(?:или|vs\.?|против)\s+([\w.\-]+)",
            r"сравни\s+([\w.\-]+)\s*(?:и|с|vs\.?|против)\s+([\w.\-]+)",
            r"разница\s+между\s+([\w.\-]+)\s*(?:и|vs\.?)\s+([\w.\-]+)",
            r"([\w.\-]{3,})\s+(?:или|vs\.?)\s+([\w.\-]{3,})",
        ):
            m = re.search(pat, low)
            if m:
                res = self.compare(m.group(1), m.group(2))
                if res:
                    return res

        # карточка инструмента
        m = re.search(r"(?:расскажи|что такое|карточка|подробнее)\s+(?:про\s+|о\s+)?([\w.\-]{2,})", low)
        if m:
            rec = self.find(m.group(1))
            if rec:
                return self.card(rec)

        # подбор под задачу
        res = self.advise(text, lang)
        if res:
            return res

        # «какие инструменты для тестирования?»
        m = re.search(r"(?:инструмент\w*|библиотек\w*|фреймворк\w*|что использовать|"
                      r"что взять|подбери|посоветуй).{0,40}?"
                      r"(тест\w*|лининг|линтинг|линтер\w*|ci|cd|backend|бэкенд|фронтенд|"
                      r"react|vue|баз\w* данных|docker|kubernetes|llm|мониторинг|"
                      r"безопасн\w*|cli)", text, re.I)
        if m:
            word = m.group(1).lower()
            cat = ("testing" if "тест" in word else
                   "linting" if "лин" in word else
                   "cicd" if word in ("ci", "cd") else
                   "backend" if "бэк" in word else
                   "frontend" if ("фронт" in word or word in ("react", "vue")) else
                   "databases" if "данн" in word else
                   "devops" if word in ("docker", "kubernetes") else
                   "ai" if word == "llm" else
                   "observability" if "монито" in word else
                   "security" if "безопас" in word else "cli")
            return self.list_category(cat, lang)
        return None
