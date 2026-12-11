@echo off
REM Aura — установка на Windows (GTX 1660 Super 6 ГБ и др.)
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo Python не найден. Установи с https://python.org (галочка Add to PATH^)
  pause
  exit /b 1
)

echo [1/3] Создаю окружение...
python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install -q --upgrade pip

echo [2/3] PyTorch...
where nvidia-smi >nul 2>nul
if errorlevel 1 (
  python -m pip install -q torch numpy
) else (
  echo   GPU найден — ставлю CUDA-сборку cu121
  python -m pip install -q torch --index-url https://download.pytorch.org/whl/cu121
  python -m pip install -q numpy
)

echo [3/3] База знаний...
python scripts\build_knowledge.py

echo.
echo Проверка Ollama (гибридный режим, Qwen2.5-Coder-7B^)...
where ollama >nul 2>nul
if errorlevel 1 (
  echo   Ollama не установлен: https://ollama.com
  echo   После установки: ollama pull qwen2.5-coder:7b
) else (
  ollama pull qwen2.5-coder:7b
)

echo.
echo Готово! Запуск: .venv\Scripts\activate ^&^& python server.py
echo Открой http://localhost:8000
pause
