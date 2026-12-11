"""Чат-движок Aura: системная персона, память диалога, RAG, генерация.

Два режима:
  1. Neural — своя обученная модель (aura chat).
  2. Knowledge — быстрый ответ из базы знаний (без генерации) для слабых ПК.
Пользовательский ввод форматируется спецтокенами:
  <|system|>персона<|user|>вопрос<|assistant|>ответ<|eos|>
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import torch

from .model import AuraLM
from .rag import KnowledgeBase
from .tokenizer import BPETokenizer
from .tools import maybe_run_tools

SYSTEM_PERSONA = """Ты Aura — умный русскоязычный ассистент, эксперт по дизайну, разработке и обучению.
Отвечай по делу, структурированно, без воды. Используй факты из базы знаний, если они есть.
Если чего-то не знаешь — честно скажи. Пиши на языке пользователя."""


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


class AuraChat:
    def __init__(self, checkpoint: str | None = None, tokenizer_path: str | None = None,
                 kb_path: str | None = None, device: str | None = None) -> None:
        self.device = torch.device(device) if device else self._auto_device()
        root = Path(__file__).resolve().parent.parent
        self.tokenizer = BPETokenizer.load(tokenizer_path or root / "checkpoints" / "tokenizer.json")
        self.model: AuraLM | None = None
        if checkpoint:
            self.model, self._step, _ = AuraLM.from_checkpoint(checkpoint, map_location=self.device)
            self.model.to(self.device).eval()
        self.kb: KnowledgeBase | None = None
        kb_path = kb_path or KnowledgeBase.default_path()
        if Path(kb_path).exists():
            try:
                self.kb = KnowledgeBase.load(kb_path)
            except Exception as e:  # noqa: BLE001
                print(f"[chat] не удалось загрузить индекс базы знаний: {e}")
        self.session = ChatSession()
        self.persona = SYSTEM_PERSONA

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
        max_ctx = self.model.cfg.max_seq_len - 256 if self.model else 2048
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

    # ------------------------------------------------------------ основной ответ
    def answer(self, user: str, use_kb: bool = True, max_new_tokens: int = 400,
               temperature: float = 0.7) -> str:
        # вычислимые запросы (контраст, палитра, шкалы) — считаем, а не ищем
        tool_answer = maybe_run_tools(user)
        if tool_answer is not None:
            self.session.add("user", user)
            self.session.add("assistant", tool_answer)
            return tool_answer
        kb_ctx = self.retrieve(user) if use_kb else ""
        if self.model is None:
            # режим «только база знаний»: аккуратная выдача с источниками
            return self._kb_answer(user)
        prompt = self.session.render(self.persona, user, kb_ctx)
        text = self.generate(prompt, max_new_tokens=max_new_tokens, temperature=temperature)
        # обрезка на случай утечки кадра диалога
        text = re.split(r"<\|(?:user|system|bos)\|>", text)[0].strip()
        if kb_ctx and len(text) < 20:
            text = kb_ctx[:1500]
        self.session.add("user", user)
        self.session.add("assistant", text)
        return text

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
