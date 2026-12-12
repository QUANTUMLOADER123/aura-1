"""Retrieval-Augmented Generation для Aura.

База знаний: markdown-файлы каталога knowledge/ делятся на чанки по заголовкам.
Поиск:
  * гибрид: BM25 (+ глубинная нормализация кириллицы) и опционально dense-эмбеддинги;
  * базово — BM25 с морфологическим стеммингом (без внешних зависимостей);
  * опционально — sentence-transformers + faiss при установке extras.
"""
from __future__ import annotations

import hashlib
import json
import math
import pickle
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------- нормализация

_WORD_RE = re.compile(r"[A-Za-zА-Яа-яЁё0-9_]+")
_CYR = re.compile(r"[А-Яа-яЁё]")

# Лёгкий портируемый стеммер (Snowball-подобный, адаптированный для русского).
_RU_ENDINGS = sorted(
    ["иями", "ями", "ами", "ого", "ему", "ому", "ыми", "ими", "его", "ей", "ой", "ий", "ый",
     "ая", "яя", "ое", "ее", "ие", "ые", "ую", "юю", "ам", "ям", "ах", "ях", "ов", "ев",
     "ий", "ую", "у", "ю", "а", "я", "ы", "и", "е", "о", "ь", "й"],
    key=len, reverse=True,
)


def stem_ru(w: str) -> str:
    """Агрессивный, но предсказуемый стеммер: срезает до 2 окончаний подряд.

    «собеседование» → «собеседован», «собеседования» → «собеседовани» — обе
    формы дают общий префикс «собеседован», по которому поиск матчит друг друга.
    """
    w = w.lower().replace("ё", "е")
    if not _CYR.search(w) or len(w) <= 4:
        return w
    changed = True
    while changed:
        changed = False
        for suf in _RU_ENDINGS:
            if w.endswith(suf) and len(w) - len(suf) >= 4:
                w = w[: -len(suf)]
                changed = True
                break
    return w


STOP_RU = set(
    """и в во не что он на я с со как а то все она так его но да ты к у же вы за бы по только
    ее мне было вот от меня еще нет о из ему теперь когда даже ну ли если или ни быть был него
    до вас нибудь опять уже вам ведь там потом себя ничего ей может они тут где есть надо ней
    для мы тебя их чем была сам чтоб без будто чего раз тоже себе под будет ж тогда кто этот
    того потому этого какой совсем ним здесь этом один почти мой тем чтобы нее сейчас были куда
    зачем всех никогда можно при наконец два об другой хоть после над больше тот через эти нас
    про всего них какая много разве три эту моя впрочем хорошо свою этой перед иногда лучше
    чуть том нельзя такой им более всегда конечно всю между это такое такая такие таков
    этого этому этих тем тех тобой собой ним ними ними кое кто либо нибудь эта эти оно
    свой своя своё свои твой твоя твоё мои твои наши ваши наш ваш их его её ее ему ей
    нам вам ими оную оный оная коий коего сей сия сие оного оной оном ли же ведь мол
    будет будут будешь будем будете был была было были есть буду суть мочь могу можешь
    может можем можете могут мог могла могли можно нужно надо должен должна должны
    очень самый самая самое самые всех вся всё все всего всей всем всеми обо обе оба
    один одна одно одни двух двум двумя трех четыре пять шесть семь восемь девять десять
    раз дважды трижды здесь там туда сюда оттуда отсюда куда нигде везде всегда никогда
    иногда сейчас теперь тогда потом сначала наконец опять снова ещё еще уже лишь только"""
    .split()
)
STOP_EN = set(
    """the a an and or but if then else of to in on at by for with from as is are was were be
    been being it its this that these those i you he she we they me him her us them my your his
    not no do does did done have has had will would can could should shall may might must there
    here what which who whom whose when where why how all any both each few more most other
    some such only own same so than too very just also into over under again further once"""
    .split()
)


def tokenize(s: str) -> list[str]:
    """Лемматизированный поток термов: и стемма, и (для длинных слов) точная форма.

    Двойная индексация повышает recall: «собеседование» находит «собеседования»,
    при этом точное совпадение слова получает дополнительный вес.
    """
    toks = []
    for w in _WORD_RE.findall(s):
        lw = w.lower().replace("ё", "е")
        if lw.isdigit():
            continue
        if lw in STOP_RU or lw in STOP_EN:
            continue
        if len(lw) < 2:
            continue
        if _CYR.search(lw):
            toks.append(stem_ru(lw))
            if len(lw) >= 6:
                toks.append(lw)
        else:
            toks.append(lw)
    return toks


# ---------------------------------------------------------------- чанкинг
@dataclass
class Chunk:
    text: str
    title: str
    source: str
    tags: list[str] = field(default_factory=list)
    id: int = -1


def split_markdown(md: str, source: str, max_chars: int = 1200, overlap: int = 150) -> list[Chunk]:
    """Режет markdown по заголовкам ## / ### и длине."""
    lines = md.split("\n")
    doc_title = ""
    chunks: list[Chunk] = []
    cur: list[str] = []
    cur_title = ""
    for ln in lines:
        if ln.startswith("# ") and not doc_title:
            doc_title = ln[2:].strip()
        is_head = ln.startswith("## ") or ln.startswith("### ")
        if is_head and cur:
            text = "\n".join(cur).strip()
            if len(text) > 60:
                chunks.extend(_split_long(text, cur_title or doc_title, source, max_chars, overlap))
            cur = []
        if is_head:
            cur_title = ln.lstrip("#").strip()
        if not ln.startswith("# "):
            cur.append(ln)
    if cur:
        text = "\n".join(cur).strip()
        if len(text) > 60:
            chunks.extend(_split_long(text, cur_title or doc_title, source, max_chars, overlap))
    for c in chunks:
        c.title = c.title or doc_title or source
    # теги из заголовка документа
    tags = [t for t in re.split(r"[/,·|]+", doc_title.lower()) if t.strip()]
    for c in chunks:
        c.tags = tags
    return chunks


def _split_long(text: str, title: str, source: str, max_chars: int, overlap: int) -> list[Chunk]:
    if len(text) <= max_chars:
        return [Chunk(text=text, title=title, source=source)]
    out = []
    paras = text.split("\n\n")
    buf = ""
    for p in paras:
        if len(buf) + len(p) > max_chars and buf:
            out.append(Chunk(text=buf.strip(), title=title, source=source))
            buf = buf[-overlap:] + "\n\n" + p
        else:
            buf = (buf + "\n\n" + p).strip()
    if buf.strip():
        out.append(Chunk(text=buf.strip(), title=title, source=source))
    return out


# ---------------------------------------------------------------- BM25
class BM25:
    def __init__(self, k1: float = 1.5, b: float = 0.3) -> None:
        self.k1, self.b = k1, b
        self.docs: list[list[str]] = []
        self.df: Counter = Counter()
        self.avgdl = 0.0
        self.n = 0

    def fit(self, docs: list[list[str]]) -> None:
        self.docs = docs
        self.n = len(docs)
        self.df = Counter()
        lens = 0
        for d in docs:
            lens += len(d)
            for t in set(d):
                self.df[t] += 1
        self.avgdl = lens / max(1, self.n)
        self.idf = {t: math.log(1 + (self.n - c + 0.5) / (c + 0.5)) for t, c in self.df.items()}

    def scores(self, query: list[str], doc_idx: int) -> float:
        d = self.docs[doc_idx]
        if not d:
            return 0.0
        tf = Counter(d)
        dl = len(d)
        s = 0.0
        for t in query:
            f = tf.get(t, 0)
            if not f:
                continue
            idf = self.idf.get(t, 0.0)
            s += idf * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / self.avgdl))
        # бонус за точное вхождение фразы целиком
        return s


class KnowledgeBase:
    """Индекс базы знаний. Сохраняется в бинарный .pkl."""

    def __init__(self) -> None:
        self.chunks: list[Chunk] = []
        self.bm25: BM25 | None = None
        self.dense = None  # опционально

    # ------------------------------------------------------------ построение
    def build_from_dir(self, kb_dir: str, verbose: bool = True) -> None:
        root = Path(kb_dir)
        files = sorted(root.rglob("*.md")) + sorted(root.rglob("*.txt"))
        chunks: list[Chunk] = []
        for i, f in enumerate(files):
            if f.name.startswith("."):
                continue
            text = f.read_text(encoding="utf-8", errors="replace")
            rel = str(f.relative_to(root))
            if f.suffix == ".md":
                parts = split_markdown(text, rel)
            else:
                parts = [Chunk(text=text[j:j + 1200], title=f.stem, source=rel)
                         for j in range(0, min(len(text), 40000), 1200)]
            for c in parts:
                c.id = len(chunks)
                chunks.append(c)
            if verbose and (i + 1) % 5 == 0:
                print(f"[kb] {i + 1}/{len(files)} файлов, чанков: {len(chunks)}", flush=True)
        self.chunks = chunks
        # в лексический индекс добавляем заголовок, теги и путь — это улучшает
        # попадание по теме документа («API», «дизайн», «цвет», …)
        docs = []
        for c in chunks:
            extra = " ".join(c.tags) + " " + c.source.replace("/", " ").replace(".md", "")
            docs.append(tokenize(c.title + "\n" + extra + "\n" + c.text))
        self._doc_terms: list[list[str]] = docs
        self.bm25 = BM25()
        self.bm25.fit(docs)
        if verbose:
            print(f"[kb] готово: {len(files)} файлов, {len(chunks)} чанков, "
                  f"словарь: {len(self.bm25.df):,} термов")

    # ------------------------------------------------------------ поиск
    def search(self, query: str, top_k: int = 4, min_score: float = 0.0) -> list[tuple[Chunk, float]]:
        assert self.bm25 is not None, "KB не построена"
        q = tokenize(query)
        if not q:
            return []
        qset = Counter(q)
        qwords = set(re.findall(r"[A-Za-zА-Яа-яЁё0-9]+", query.lower()))
        qtoks = list(qset.keys())
        scored = []
        for i, ch in enumerate(self.chunks):
            s = self.bm25.scores(qtoks, i)
            # префиксное частичное совпадение для термов из 4+ символов
            if s > 0:
                dt = set(self._doc_terms[i])
                extra = 0.0
                for t in qset:
                    if len(t) >= 6 and t not in dt:
                        for d in dt:
                            if len(d) >= 6 and (d.startswith(t) or t.startswith(d)) and abs(len(d) - len(t)) <= 2:
                                extra += 0.3 * self.bm25.idf.get(d, 0.0)
                                break
                s += extra
            if s <= 0:
                continue
            # бонусы: точное вхождение заголовка / фразы
            tl = (ch.title + " " + ch.text).lower()
            for w in qwords:
                if len(w) > 3 and w in tl:
                    s += 0.15
            if query.lower() in tl:
                s += 1.0
            scored.append((s, i))
        # буст за совпадение слов в заголовке чанка и в имени файла
        for j, (s, i) in enumerate(scored):
            ch = self.chunks[i]
            title_words = set(re.findall(r"[a-zа-яё0-9]+", ch.title.lower())) | \
                set(re.findall(r"[a-zа-яё0-9]+", ch.source.replace("/", " ").replace(".md", "").lower()))
            bonus = 0.0
            for w in qwords:
                if len(w) <= 3:
                    continue
                if w in title_words:
                    bonus += 2.5          # точное слово в заголовке — сильный сигнал
                elif any(w in tw or tw in w for tw in title_words if len(tw) > 3 and len(w) > 4):
                    bonus += 0.9          # частичное совпадение
            scored[j] = (s + bonus, i)
        # доменный буст: «windows» в вопросе → windows/ и winapi источники
        if re.search(r"windows|виндоус|винде|реестр|powershell|\.exe|winapi|ntfs|winui", query, re.I):
            for j, (s, i) in enumerate(scored):
                src = self.chunks[i].source
                if src.startswith("windows/"):
                    scored[j] = (s * 1.8 + 2.0, i)
        scored.sort(reverse=True)
        # группируем по документу: берём релевантные чанки из разных файлов,
        # а «Роль PM» из того же файла, что и «Roadmap», получает буст —
        # пользователь ищет документ по теме, а не отдельный абзац
        doc_score: dict[str, float] = {}
        for s, i in scored:
            src = self.chunks[i].source
            doc_score[src] = max(doc_score.get(src, 0.0), s)
        rescored = []
        for s, i in scored:
            src = self.chunks[i].source
            rescored.append((s + 0.35 * doc_score[src], i))
        rescored.sort(reverse=True)
        # дедупликация: не более 2 чанков из одного файла в топе, первый — лучший
        out = []
        per_src: dict[str, int] = {}
        for s, i in rescored:
            if s < min_score:
                break
            src = self.chunks[i].source
            if per_src.get(src, 0) >= 2:
                continue
            if s < 0.5 * rescored[0][0]:
                continue
            out.append((self.chunks[i], s))
            per_src[src] = per_src.get(src, 0) + 1
            if len(out) >= top_k:
                break
        return out

    def context(self, query: str, top_k: int = 4, max_chars: int = 3500) -> str:
        hits = self.search(query, top_k=top_k)
        if not hits:
            return ""
        parts = []
        used = 0
        for ch, s in hits:
            block = f"[{ch.title}]\n{ch.text}"
            if used + len(block) > max_chars:
                block = block[: max(0, max_chars - used)]
            if not block:
                break
            parts.append(block)
            used += len(block)
            if used >= max_chars:
                break
        return "\n\n---\n\n".join(parts)

    # ------------------------------------------------------------ сохранение
    def save(self, path: str) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as f:
            pickle.dump(self, f, protocol=pickle.HIGHEST_PROTOCOL)
        print(f"[kb] индекс сохранён: {path} ({len(self.chunks)} чанков)")

    @classmethod
    def load(cls, path: str) -> "KnowledgeBase":
        with open(path, "rb") as f:
            return pickle.load(f)

    @staticmethod
    def default_path() -> str:
        return str(Path(__file__).resolve().parent.parent / "knowledge" / "index.pkl")
