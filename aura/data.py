"""Подготовка корпуса и упаковка токенов в шарды для потокового обучения.

Формат корпуса: каталог с .txt файлами. Документы разделяются EOS-токеном
(и <|bos|> в начале), токены упаковываются в бинарные шарды uint16/uint32.
"""
from __future__ import annotations

import json
import os
import random
import re
from pathlib import Path

import numpy as np

from .tokenizer import BPETokenizer

# Белый список символов: кириллица, латиница, базовая пунктуация, цифры.
# Вырезаем «мусор» (управляющие символы, нестандартные глифы), оставляем
# только то, что реально влияет на качество.
_ALLOWED = re.compile(
    r"[^0-9A-Za-zА-Яа-яЁё\u0400-\u04FF \n\t.,!?;:'\"()\[\]{}<>—–\-«»„“”‘’…*&%$#@/\\+=|~^_№°©®™`]"
)
# Для программистов: *, &, +++, /// — отдельные символы
_ALLOWED = re.compile(
    r"[^0-9A-Za-zА-Яа-яЁё\u0400-\u04FF \n\t.,!?;:'\"()\[\]{}<>—–\-«»„“”‘’…*&%$#@/\\+=|~^_№°©®™`]"
)
_MULTI_SPACE = re.compile(r"[ \t]{2,}")
_MULTI_NL = re.compile(r"\n{3,}")


def clean_text(text: str, max_chars: int | None = None) -> str:
    """Лёгкая чистка: нормализация переводов строк, удаление мусорных символов."""
    if max_chars:
        text = text[:max_chars]
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\ufeff", "")
    text = _MULTI_SPACE.sub(" ", text)
    text = _ALLOWED.sub("", text)
    text = _MULTI_NL.sub("\n\n", text)
    return text.strip()


def iter_documents(corpus_dir: str, ext: str = ".txt", max_chars: int = 200_000,
                   shuffle_seed: int = 0) -> list[str]:
    """Читает все .txt из каталога, чистит и возвращает список документов"""
    root = Path(corpus_dir)
    files = sorted(root.rglob(f"*{ext}"))
    docs: list[str] = []
    for f in files:
        try:
            t = f.read_text(encoding="utf-8", errors="replace")
        except Exception as e:  # noqa: BLE001
            print(f"[data] пропуск {f}: {e}")
            continue
        if len(t) < 200:
            continue
        # крупные книги режем на части по абзацам
        if len(t) > max_chars:
            parts, cur = [], []
            size = 0
            for para in t.split("\n\n"):
                cur.append(para)
                size += len(para) + 2
                if size >= max_chars:
                    parts.append("\n\n".join(cur))
                    cur, size = [], 0
            if cur:
                parts.append("\n\n".join(cur))
            docs.extend(parts)
        else:
            docs.append(t)
    rng = random.Random(shuffle_seed)
    rng.shuffle(docs)
    return docs


class ShardWriter:
    """Пишет токены в бинарные шарды .npy (uint16 или uint32)."""

    def __init__(self, out_dir: str, dtype: str = "uint16", tokens_per_shard: int = 16_000_000) -> None:
        self.out = Path(out_dir)
        self.out.mkdir(parents=True, exist_ok=True)
        self.dtype = np.dtype(dtype)
        self.per_shard = tokens_per_shard
        self.buf: list[np.ndarray] = []
        self.buf_len = 0
        self.shard_idx = 0
        self.manifest: list[dict] = []

    def add(self, ids: list[int]) -> None:
        if not ids:
            return
        arr = np.asarray(ids, dtype=self.dtype)
        self.buf.append(arr)
        self.buf_len += arr.size
        if self.buf_len >= self.per_shard:
            self._flush()

    def _flush(self) -> None:
        if not self.buf_len:
            return
        data = np.concatenate(self.buf)
        path = self.out / f"shard_{self.shard_idx:05d}.npy"
        np.save(path, data)
        self.manifest.append({"file": path.name, "tokens": int(data.size)})
        self.buf, self.buf_len = [], 0
        self.shard_idx += 1

    def close(self, total_target: int | None = None) -> None:
        if total_target is not None:
            # подрезаем последний шард до нужного объёма
            have = sum(m["tokens"] for m in self.manifest)
            if self.buf_len and have < total_target:
                need = total_target - have
                data = np.concatenate(self.buf)[:need]
                path = self.out / f"shard_{self.shard_idx:05d}.npy"
                np.save(path, data)
                self.manifest.append({"file": path.name, "tokens": int(data.size)})
                self.buf, self.buf_len = [], 0
                self.shard_idx += 1
            elif have >= total_target:
                self.buf, self.buf_len = [], 0
            else:
                self._flush()
        else:
            self._flush()
        with open(self.out / "manifest.json", "w", encoding="utf-8") as f:
            json.dump({"dtype": str(self.dtype), "shards": self.manifest}, f, indent=2)
        print(f"[data] шардов: {len(self.manifest)}, токенов: {sum(m['tokens'] for m in self.manifest):,}")


def tokenize_corpus(corpus_dir: str, tokenizer: BPETokenizer, out_dir: str,
                    max_chars: int = 200_000, dtype: str = "uint16",
                    tokens_per_shard: int = 16_000_000, total_tokens: int | None = None,
                    limit_docs: int | None = None) -> None:
    eos = tokenizer.special_ids["<|eos|>"]
    bos = tokenizer.special_ids["<|bos|>"]
    docs = iter_documents(corpus_dir, max_chars=max_chars)
    if limit_docs:
        docs = docs[:limit_docs]
    print(f"[data] документов: {len(docs):,}")
    writer = ShardWriter(out_dir, dtype=dtype, tokens_per_shard=tokens_per_shard)
    total = 0
    for i, doc in enumerate(docs):
        ids = [bos] + tokenizer.encode(doc) + [eos]
        writer.add(ids)
        total += len(ids)
        if (i + 1) % 2000 == 0:
            print(f"[data] {i + 1}/{len(docs)} док., {total:,} токенов", flush=True)
        if total_tokens and total >= total_tokens + tokens_per_shard // 2:
            break
    writer.close(total_target=total_tokens)


class TokenDataset:
    """Непрерывный поток токенов из шардов (для обучения)."""

    def __init__(self, shard_dir: str) -> None:
        self.dir = Path(shard_dir)
        with open(self.dir / "manifest.json", encoding="utf-8") as f:
            man = json.load(f)
        self.shards = man["shards"]
        self.dtype = np.dtype(man["dtype"])
        if not self.shards:
            raise ValueError(f"нет шардов в {shard_dir}")
        self.total_tokens = sum(s["tokens"] for s in self.shards)
        self._cur_shard = -1
        self._cur: np.ndarray | None = None
        self._pos = 0

    def _load(self, idx: int) -> None:
        self._cur = np.load(self.dir / self.shards[idx]["file"], mmap_mode="r")
        self._cur_shard = idx
        self._pos = 0

    def next_batch_np(self, batch_size: int, seq_len: int) -> tuple[np.ndarray, np.ndarray]:
        """Случайные окна: (B, S) вход и (B, S) цели (сдвиг на 1)."""
        S1 = seq_len + 1
        xs = np.empty((batch_size, S1), dtype=np.int64)
        for b in range(batch_size):
            for _ in range(64):
                if self._cur is None or self._pos + S1 > self._cur.size:
                    self._load(random.randrange(len(self.shards)))
                if self._cur.size >= S1:
                    start = random.randrange(0, self._cur.size - S1)
                    xs[b] = self._cur[start:start + S1]
                    break
            else:
                raise RuntimeError("шард меньше seq_len+1")
        x = xs[:, :-1]
        y = xs[:, 1:]
        return x, y

    def sequential_epoch_batches(self, batch_size: int, seq_len: int):
        """Последовательный обход (для валидации): все непересекающиеся окна."""
        S1 = seq_len + 1
        step_windows = batch_size * S1
        for shard in self.shards:
            data = np.load(self.dir / shard["file"], mmap_mode="r")
            if data.size < step_windows:
                continue
            n = data.size // step_windows
            for w in range(n):
                window = data[w * step_windows:(w + 1) * step_windows]
                xs = window.reshape(batch_size, S1).astype(np.int64)
                yield xs[:, :-1], xs[:, 1:]
