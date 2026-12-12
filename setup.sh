#!/usr/bin/env bash
# Aura — установка на ПК (Linux / WSL). Windows: используйте setup.bat
# Проверено для: Xeon 8 ядер, GTX 1660 Super 6 ГБ, 32 ГБ RAM.
set -euo pipefail
cd "$(dirname "$0")"

echo "══════════════════════════════════════════════"
echo "  Aura — установка"
echo "══════════════════════════════════════════════"

PY=${PYTHON:-python3}
$PY -m venv .venv
source .venv/bin/activate
pip install -q --upgrade pip

echo "[1/3] PyTorch..."
if command -v nvidia-smi >/dev/null 2>&1; then
  echo "  GPU найден — ставлю CUDA-сборку (cu121)"
  pip install -q torch --index-url https://download.pytorch.org/whl/cu121
else
  echo "  GPU не найден — CPU-сборка"
  pip install -q torch
fi
pip install -q numpy

echo "[2/3] База знаний..."
python scripts/build_knowledge.py

echo "[3/3] Ollama для гибридного режима (рекомендуется)..."
if command -v ollama >/dev/null 2>&1; then
  echo "  Ollama есть. Скачиваю Qwen2.5-Coder-7B (~4.7 ГБ в Q4, влезает в 6 ГБ VRAM)..."
  ollama pull qwen2.5-coder:7b
else
  cat <<'EOF'
  Ollama не установлен.
  Для «чёткого кодера» установи: https://ollama.com  затем:
      ollama pull qwen2.5-coder:7b
  Aura автоматически подхватит её (гибридный режим).
EOF
fi

echo
echo "Готово! Запуск чата:"
echo "    source .venv/bin/activate && python server.py"
echo "    → http://localhost:8000"
echo
echo "Обучение своей модели:"
echo "    python scripts/auto_train.py --plan     # посмотреть план под железо"
echo "    python scripts/auto_train.py            # запустить (данные → токенизатор → обучение)"
