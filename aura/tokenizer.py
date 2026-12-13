"""BPE-токенизатор уровня байтов (GPT-2 style byte-level BPE).

Собственная реализация без внешних зависимостей:
* base vocabulary = 256 байтов — гарантирует кодирование любого текста;
* обучение BPE на массиве документов с поддержкой многоядерного подсчёта пар;
* специальные токены <|unk|>, <|bos|>, <|eos|>, <|user|>, <|assistant|>, <|system|>.
"""
from __future__ import annotations

import heapq
import json
import os
import re
from collections import Counter
from typing import Sequence
from pathlib import Path

# Спецтокены. Первые 256 id зарезервированы под байты.
SPECIAL_TOKENS = ["<|unk|>", "<|bos|>", "<|eos|>", "<|user|>", "<|assistant|>", "<|system|>"]

PATTERN_V1 = re.compile(
    # спецтокены диалога не разрезаются; код (```), числа, слова, пунктуация
    # ВАЖНО: подчёркивание входит в «слово» ([^\W\d] = буквы + _).
    # Раньше было [^\W\d_], и отдельного правила для _ не было: символ
    # ВЫПАДАЛ при кодировании (is_prime -> isprime). Для кода это потеря данных.
    r"""<\|[a-z]+\|>|'s|'t|'re|'ve|'m|'ll|'d|```| ?[^\W\d]+| ?\d{1,3}| ?[^\s\w]+|\s+(?!\S)|\s+""",
    re.UNICODE,
)

PATTERN_V2 = re.compile(
    # подчёркивание — часть слова (см. комментарий у PATTERN_V1)
    r"""'(?:[sdmt]|ll|ve|re)| ?[^\W\d]{1,}| ?\d{1,3}| ?[^\s\w]+|[\r\n]+|\s+""",
    re.UNICODE,
)


def _merge_word(w: tuple[int, ...], a: int, b: int, new_id: int) -> tuple[int, ...]:
    out = []
    i, n = 0, len(w)
    while i < n:
        if i < n - 1 and w[i] == a and w[i + 1] == b:
            out.append(new_id)
            i += 2
        else:
            out.append(w[i])
            i += 1
    return tuple(out)


def _pair_stats(chunk: Sequence[int]) -> Counter:
    c: Counter = Counter()
    for i in range(len(chunk) - 1):
        c[(chunk[i], chunk[i + 1])] += 1
    return c


class BPETokenizer:
    """Byte-level BPE. vocab_size включает базовые байты и спецтокены."""

    def __init__(self, vocab_size: int = 16384, pattern: int = 1) -> None:
        self.vocab_size = vocab_size
        self.pattern = PATTERN_V1 if pattern == 1 else PATTERN_V2
        self.merges: dict[tuple[int, int], int] = {}
        self.ranks: dict[tuple[int, int], int] = {}
        # байтовый алфавит: id 0..255 = байт
        self.byte_ids = {bytes([i]): i for i in range(256)}
        self.id_tokens: dict[int, bytes] = {i: bytes([i]) for i in range(256)}
        self.special_ids: dict[str, int] = {}
        for tok in SPECIAL_TOKENS:
            self.special_ids[tok] = len(self.id_tokens)
            self.id_tokens[self.special_ids[tok]] = tok.encode("utf-8")
        self._cache: dict[str, list[int]] = {}
        self._max_cache = 65536

    # ---------------------------------------------------------------- свойства
    @property
    def num_base_tokens(self) -> int:
        return 256 + len(SPECIAL_TOKENS)

    @property
    def token_bytes(self) -> dict[int, bytes]:
        return self.id_tokens

    # ---------------------------------------------------------------- обучение
    @staticmethod
    def _gpt2_byte_chars() -> dict[int, str]:
        """Байт -> unicode-символ (маппинг GPT-2 ByteLevel)."""
        bs = (list(range(ord("!"), ord("~") + 1))
              + list(range(ord("\u00a1"), ord("\u00ac") + 1))
              + list(range(ord("\u00ae"), ord("\u00ff") + 1)))
        cs = bs[:]
        n = 0
        for b in range(256):
            if b not in bs:
                bs.append(b)
                cs.append(256 + n)
                n += 1
        return dict(zip(bs, (chr(c) for c in cs)))

    def _train_fast(self, docs: list[str], min_freq: int = 2) -> "BPETokenizer":
        """Обучение через Rust-BPE: секунды вместо десятков минут."""
        import json as _json
        import time as _time

        from tokenizers import Tokenizer, decoders, models, pre_tokenizers, trainers

        t0 = _time.time()
        tok = Tokenizer(models.BPE(unk_token=None))
        tok.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False, use_regex=True)
        tok.decoder = decoders.ByteLevel()
        trainer = trainers.BpeTrainer(
            vocab_size=self.vocab_size,
            special_tokens=SPECIAL_TOKENS,
            initial_alphabet=pre_tokenizers.ByteLevel.alphabet(),
            min_frequency=min_freq,
            show_progress=False,
        )
        tok.train_from_iterator(docs, trainer=trainer)
        print(f"[tokenizer] Rust-BPE обучен за {_time.time() - t0:.1f}s", flush=True)

        payload = _json.loads(tok.to_str())
        vocab: dict[str, int] = payload["model"]["vocab"]
        merge_list: list[list[str]] = payload["model"]["merges"]

        byte_of_char = {c: b for b, c in self._gpt2_byte_chars().items()}

        def token_bytes(piece: str) -> bytes:
            return bytes(byte_of_char[ch] for ch in piece if ch in byte_of_char)

        # id, назначенные нами: 0..255 байты, 256..261 спецтокены, далее слияния
        our_id: dict[str, int] = {}
        for piece in vocab:
            raw = token_bytes(piece)
            if len(raw) == 1:
                our_id[piece] = raw[0]
        for name in SPECIAL_TOKENS:
            our_id[name] = self.special_ids[name]

        self.merges = {}
        self.ranks = {}
        self.id_tokens = {i: bytes([i]) for i in range(256)}
        for name, sid in self.special_ids.items():
            self.id_tokens[sid] = name.encode("utf-8")

        nid = self.num_base_tokens
        skipped = 0
        for left, right in merge_list:
            merged = left + right
            if left in our_id and right in our_id:
                a, b = our_id[left], our_id[right]
                self.merges[(a, b)] = nid
                self.ranks[(a, b)] = len(self.ranks)
                self.id_tokens[nid] = self.id_tokens[a] + self.id_tokens[b]
                our_id[merged] = nid
                nid += 1
            else:
                skipped += 1
        self.vocab_size = nid
        print(f"[tokenizer] merges перенесено: {len(self.merges):,} "
              f"(пропущено {skipped}), vocab={self.vocab_size}", flush=True)
        return self

    @staticmethod
    def _encode_base(text: str) -> bytes:
        return text.encode("utf-8", errors="replace")

    def _pretoken_batch(self, text: str) -> list[list[int]]:
        out = []
        for m in self.pattern.finditer(text):
            out.append(list(self._encode_base(m.group(0))))
        return out

    def train(self, docs: list[str], workers: int = 0, min_freq: int = 2) -> "BPETokenizer":
        """Обучает BPE. Быстрый путь — Rust-библиотека ``tokenizers``.

        Таблица слияний переносится в собственный формат, поэтому encode/decode
        остаются нашими (byte-level, детерминированные).
        """
        try:
            return self._train_fast(docs, min_freq=min_freq)
        except Exception as exc:  # pragma: no cover - fallback на чистый Python
            print(f"[tokenizer] Rust-BPE недоступен ({exc}); чистый Python", flush=True)
        freq: Counter = Counter()
        for d in docs:
            for w in self._pretoken_batch(d):
                freq[tuple(w)] += 1
        del docs
        print(f"[tokenizer] уникальных претокенов: {len(freq):,}", flush=True)

        words: list[tuple[int, ...]] = list(freq.keys())
        word_freq: list[int] = [freq[w] for w in words]
        del freq

        pair_counts: Counter = Counter()
        pair_words: dict[tuple[int, int], set[int]] = {}
        for wi, w in enumerate(words):
            f = word_freq[wi]
            if f <= 0 or len(w) < 2:
                continue
            for j in range(len(w) - 1):
                p = (w[j], w[j + 1])
                pair_counts[p] += f
                s = pair_words.get(p)
                if s is None:
                    pair_words[p] = {wi}
                else:
                    s.add(wi)

        heap = [(-c, p) for p, c in pair_counts.items()]
        heapq.heapify(heap)
        import time as _time
        _t0 = _time.time()
        target = self.vocab_size - self.num_base_tokens
        step = 0
        while step < target:
            best = None
            while heap:
                negc, p = heapq.heappop(heap)
                c = pair_counts.get(p, 0)
                if c == -negc and c > 0:
                    best = (p, c)
                    break
                if c > 0:
                    heapq.heappush(heap, (-c, p))
            if best is None or best[1] < min_freq:
                print(f"[tokenizer] частоты пар ниже {min_freq}, "
                      f"остановка на {self.num_base_tokens + step}", flush=True)
                break
            pair, _ = best
            if step % 2000 == 0 and step > 0:
                import time as _t
                print(f"[tokenizer] слияний: {step:,}/{target:,} | "
                      f"{_t.time() - _t0:.0f}s | RAM-слов: {len(words):,}", flush=True)
            new_id = self.num_base_tokens + step
            self.merges[pair] = new_id
            self.ranks[pair] = step
            self.id_tokens[new_id] = self.id_tokens[pair[0]] + self.id_tokens[pair[1]]
            a, b = pair
            affected = pair_words.pop(pair, set())
            del pair_counts[pair]
            for wi in affected:
                w = words[wi]
                f = word_freq[wi]
                for j in range(len(w) - 1):
                    q = (w[j], w[j + 1])
                    pc = pair_counts.get(q)
                    if pc is not None:
                        npc = pc - f
                        if npc <= 0:
                            del pair_counts[q]
                            s = pair_words.get(q)
                            if s is not None:
                                s.discard(wi)
                        else:
                            pair_counts[q] = npc
                            heapq.heappush(heap, (-npc, q))
                nw = _merge_word(w, a, b, new_id)
                words[wi] = nw
                for j in range(len(nw) - 1):
                    q = (nw[j], nw[j + 1])
                    nc = pair_counts.get(q, 0) + f
                    pair_counts[q] = nc
                    s = pair_words.get(q)
                    if s is None:
                        pair_words[q] = {wi}
                    else:
                        s.add(wi)
                    heapq.heappush(heap, (-nc, q))
            step += 1
            if step % 1000 == 0 or step == target:
                print(f"[tokenizer] merge {step}/{target}", flush=True)
        self._cache.clear()
        return self

    # ---------------------------------------------------------------- кодирование
    def _encode_chunk(self, raw: bytes) -> list[int]:
        ids = list(raw)
        while len(ids) >= 2:
            best_rank = None
            best_pos = -1
            for i in range(len(ids) - 1):
                r = self.ranks.get((ids[i], ids[i + 1]))
                if r is not None and (best_rank is None or r < best_rank):
                    best_rank = r
                    best_pos = i
            if best_rank is None:
                break
            a, b = ids[best_pos], ids[best_pos + 1]
            new_id = self.merges[(a, b)]
            out = []
            i = 0
            n = len(ids)
            while i < n:
                if i < n - 1 and ids[i] == a and ids[i + 1] == b:
                    out.append(new_id)
                    i += 2
                else:
                    out.append(ids[i])
                    i += 1
            ids = out
        return ids

    def encode(self, text: str, allow_special: bool = False) -> list[int]:
        """Кодирует текст. Спецтокены распознаются как строки, если allow_special."""
        if not text:
            return []
        out: list[int] = []
        pieces = [text]
        if allow_special:
            pat = "(" + "|".join(re.escape(t) for t in SPECIAL_TOKENS) + ")"
            pieces = re.split(pat, text)
        for piece in pieces:
            if not piece:
                continue
            if piece in self.special_ids:
                out.append(self.special_ids[piece])
                continue
            for m in self.pattern.finditer(piece):
                w = m.group(0)
                cached = self._cache.get(w)
                if cached is not None:
                    out.extend(cached)
                    continue
                ids = self._encode_chunk(self._encode_base(w))
                if len(self._cache) < self._max_cache:
                    self._cache[w] = ids
                out.extend(ids)
        return out

    def decode(self, ids: list[int], skip_special: bool = True) -> str:
        buf = bytearray()
        for i in ids:
            tok = self.id_tokens.get(i)
            if tok is None:
                continue
            if skip_special and i >= 256 and i < self.num_base_tokens:
                continue
            buf.extend(tok)
        return buf.decode("utf-8", errors="replace")

    # ---------------------------------------------------------------- сохранение
    def save(self, path: str | os.PathLike) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        data = {
            "version": 1,
            "vocab_size": self.vocab_size,
            "pattern": 1 if self.pattern is PATTERN_V1 else 2,
            "merges": [[a, b, nid] for (a, b), nid in self.merges.items()],
            "special_ids": self.special_ids,
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        print(f"[tokenizer] сохранён: {path} ({len(self.merges)} merges)", flush=True)

    @classmethod
    def load(cls, path: str | os.PathLike) -> "BPETokenizer":
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        tok = cls(vocab_size=data["vocab_size"], pattern=data.get("pattern", 1))
        tok.special_ids = {k: int(v) for k, v in data["special_ids"].items()}
        tok.id_tokens = {i: bytes([i]) for i in range(256)}
        for s, i in tok.special_ids.items():
            tok.id_tokens[i] = s.encode("utf-8")
        for a, b, nid in data["merges"]:
            tok.merges[(a, b)] = nid
            tok.ranks[(a, b)] = len(tok.ranks)
            tok.id_tokens[nid] = tok.id_tokens[a] + tok.id_tokens[b]
        return tok



