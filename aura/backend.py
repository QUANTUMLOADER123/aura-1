"""Бэкенды генерации для гибридного режима.

Aura может работать в трёх режимах:
1. `aura`    — только своя обученная модель (LLM из checkpoints/).
2. `hybrid`  — обвязка Aura (знания, инструменты, вычисления) + локальная модель
               побольше через Ollama (Qwen2.5-Coder-7B и т.п.) как «мозг».
               Это даёт «чёткого кодера» и нормальную беседу на 6 ГБ VRAM:
               Qwen2.5-Coder-7B в Q4 занимает ~4.7 ГБ.
3. `knowledge` — только база знаний (без LLM, мгновенно).

Ollama — локальный сервер, обычно http://127.0.0.1:11434.
Установка: https://ollama.com → `ollama pull qwen2.5-coder:7b`.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request


class BackendError(RuntimeError):
    pass


class OllamaBackend:
    """HTTP-клиент Ollama (stdlib, без зависимостей)."""

    def __init__(self, model: str = "qwen2.5-coder:7b",
                 host: str = "http://127.0.0.1:11434", timeout: int = 240) -> None:
        self.model = model
        self.host = host.rstrip("/")
        self.timeout = timeout

    # ------------------------------------------------------------ служебное
    def _get(self, path: str) -> dict:
        req = urllib.request.Request(self.host + path, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            raise BackendError(f"Ollama недоступен ({self.host}): {e}") from e

    def available(self) -> bool:
        try:
            self._get("/api/tags")
            return True
        except BackendError:
            return False

    def models(self) -> list[str]:
        try:
            data = self._get("/api/tags")
            return [m["name"] for m in data.get("models", [])]
        except BackendError:
            return []

    def has_model(self) -> bool:
        name = self.model.split(":")[0]
        return any(m.split(":")[0] == name for m in self.models())

    # ------------------------------------------------------------ генерация
    def chat(self, messages: list[dict], temperature: float = 0.4,
             max_tokens: int = 1024, stop: list[str] | None = None) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
                "top_p": 0.9,
                "repeat_penalty": 1.05,
                "num_ctx": 8192,
            },
        }
        if stop:
            payload["options"]["stop"] = stop
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.host + "/api/chat", data=body, method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")[:300]
            if e.code == 404:
                raise BackendError(
                    f"модель '{self.model}' не найдена в Ollama. "
                    f"Выполни: ollama pull {self.model}") from e
            raise BackendError(f"Ollama HTTP {e.code}: {detail}") from e
        except Exception as e:  # noqa: BLE001
            raise BackendError(f"Ollama не ответил: {e}") from e
        msg = data.get("message", {})
        return msg.get("content", "").strip()


class OpenAICompatBackend:
    """any local server with OpenAI-compatible API (LM Studio, vLLM, llama.cpp server)."""

    def __init__(self, model: str = "local", host: str = "http://127.0.0.1:1234",
                 api_key: str = "", timeout: int = 240) -> None:
        self.model = model
        self.host = host.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout

    def chat(self, messages: list[dict], temperature: float = 0.4,
             max_tokens: int = 1024, stop: list[str] | None = None) -> str:
        payload = {"model": self.model, "messages": messages,
                   "temperature": temperature, "max_tokens": max_tokens}
        if stop:
            payload["stop"] = stop
        req = urllib.request.Request(
            self.host + "/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"), method="POST",
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.api_key or 'local'}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            raise BackendError(f"OpenAI-совместимый сервер недоступен: {e}") from e
        return data["choices"][0]["message"]["content"].strip()
