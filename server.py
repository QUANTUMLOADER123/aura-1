"""Веб-сервер Aura: чат + база знаний.

Запуск:
    python server.py                 # порт 8000
    python server.py --port 8080     # другой порт

Работает на чистой стандартной библиотеке (http.server).
Если модель ещё не обучена — отвечает из базы знаний (RAG-режим),
поэтому интерфейс полезен с первого запуска.
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

STATIC = ROOT / "web"


class Handler(BaseHTTPRequestHandler):
    chat_engine = None  # инициализируется в main
    server_version = "Aura/1.0"

    # ------------------------------------------------------------ маршруты
    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?")[0]
        if path == "/":
            path = "/index.html"
        if path == "/api/health":
            eng = self.chat_engine
            self._json({
                "ok": True,
                "model": bool(eng and (eng.model is not None or eng.backend is not None)),
                "backend": eng.backend_name if eng else None,
                "kb": bool(eng and eng.kb is not None),
                "kb_chunks": len(eng.kb.chunks) if eng and eng.kb else 0,
            })
            return
        fp = (STATIC / path.lstrip("/")).resolve()
        if not str(fp).startswith(str(STATIC.resolve())) or not fp.exists() or fp.is_dir():
            self.send_error(404)
            return
        ctype = mimetypes.guess_type(str(fp))[0] or "application/octet-stream"
        data = fp.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text/") else ""))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?")[0]
        if path == "/api/chat":
            self._handle_chat()
            return
        if path == "/api/reset":
            if self.chat_engine:
                self.chat_engine.session.history.clear()
            self._json({"ok": True})
            return
        self.send_error(404)

    # ------------------------------------------------------------ handlers
    def _handle_chat(self) -> None:
        try:
            n = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(n) or b"{}")
        except Exception:  # noqa: BLE001
            self._json({"error": "bad request"}, 400)
            return
        message = (body.get("message") or "").strip()
        use_kb = bool(body.get("use_kb", True))
        if not message:
            self._json({"error": "empty message"}, 400)
            return
        if self.chat_engine is None:
            self._json({"error": "engine not ready"}, 503)
            return
        t0 = time.time()
        try:
            answer = self.chat_engine.answer(
                message, use_kb=use_kb,
                max_new_tokens=int(body.get("max_tokens", 512)),
                temperature=float(body.get("temperature", 0.7)),
            )
        except Exception as e:  # noqa: BLE001
            answer = f"Ошибка генерации: {e}"
        sources = []
        if self.chat_engine.kb is not None and use_kb:
            try:
                for ch, s in self.chat_engine.kb.search(message, top_k=3):
                    sources.append({"title": ch.title, "source": ch.source, "score": round(s, 2)})
            except Exception:  # noqa: BLE001
                pass
        self._json({
            "answer": answer,
            "sources": sources,
            "ms": int((time.time() - t0) * 1000),
            "mode": self._mode(),
        })

    def _mode(self) -> str:
        eng = self.chat_engine
        if eng is None:
            return "none"
        if eng.backend is not None:
            return "hybrid"
        return "neural" if eng.model is not None else "knowledge"

    def _json(self, obj: dict, code: int = 200) -> None:
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt: str, *args) -> None:  # тише логи
        if os.environ.get("AURA_LOG"):
            super().log_message(fmt, *args)


def _tok_path() -> str:
    """Путь к токенизатору: AURA_TOKENIZER или checkpoints/tokenizer.json."""
    return os.environ.get("AURA_TOKENIZER") or str(ROOT / "checkpoints" / "tokenizer.json")


def build_engine(checkpoint: str | None):
    from aura.chat import AuraChat
    ck = checkpoint or os.environ.get("AURA_CHECKPOINT") or str(ROOT / "checkpoints" / "aura_final.pt")
    if not Path(ck).exists():
        sft = ROOT / "checkpoints" / "aura_sft.pt"
        if sft.exists():
            ck = str(sft)
    ck = ck if Path(ck).exists() else None
    if ck is None:
        print("[server] чекпоинт модели не найден — режим базы знаний")
    try:
        return AuraChat(checkpoint=ck, tokenizer_path=_tok_path(), readonly_tools=True)
    except Exception as e:  # noqa: BLE001
        print(f"[server] ошибка загрузки модели: {e}")
        return AuraChat(checkpoint=None, tokenizer_path=_tok_path(), readonly_tools=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8000)))
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--checkpoint", default=None)
    args = ap.parse_args()

    engine = build_engine(args.checkpoint)
    Handler.chat_engine = engine
    mode = "neural" if engine.model is not None else "knowledge"
    print(f"[server] режим: {mode}; база знаний: {len(engine.kb.chunks) if engine.kb else 0} чанков")
    print(f"[server] http://{args.host}:{args.port}")
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n[server] остановлен")


if __name__ == "__main__":
    main()
