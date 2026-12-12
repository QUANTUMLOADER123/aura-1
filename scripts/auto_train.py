"""Автозапуск: определяет железо, подбирает конфиг модели и пресет, запускает обучение.

Поддерживает 32 ГБ RAM / 6 ГБ VRAM (и любое другое железо), CPU-fallback.

    python scripts/auto_train.py            # полный цикл: tokenizer -> shards -> train
    python scripts/auto_train.py --plan     # только показать план, без запуска
    python scripts/auto_train.py --tokens 100000000
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def detect() -> dict:
    info = {"vram_gb": 0.0, "ram_gb": 0.0, "gpu": None, "cores": 0}
    try:
        import torch
        if torch.cuda.is_available():
            free, total = torch.cuda.mem_get_info()
            info["vram_gb"] = round(free / 1e9, 1)
            info["gpu"] = torch.cuda.get_device_name(0)
    except Exception:  # noqa: BLE001
        pass
    try:
        import os
        info["ram_gb"] = round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e9, 1)
        info["cores"] = os.cpu_count() or 1
    except Exception:  # noqa: BLE001
        pass
    return info


def pick(info: dict, want_vram: float | None) -> tuple[str, str, str]:
    vram = want_vram if want_vram else info["vram_gb"]
    if vram >= 20:
        return "configs/aura-70m.json", "24gb", "70M @ 24 ГБ VRAM"
    if vram >= 10:
        return "configs/aura-36m.json", "12gb", "99M @ 12 ГБ VRAM"
    if vram >= 8:
        return "configs/aura-36m.json", "8gb", "99M @ 8 ГБ VRAM"
    if vram >= 5.5:
        return "configs/aura-36m.json", "6gb", "99M @ 6 ГБ VRAM"
    if vram >= 3.5:
        return "configs/aura-16m.json", "6gb", "41M @ 4 ГБ VRAM (grad ckpt)"
    if vram >= 1.5:
        return "configs/aura-16m.json", "6gb", "41M @ 4 ГБ VRAM (малый батч)"
    if info["ram_gb"] >= 24:
        return "configs/aura-36m.json", "6gb", "99M @ CPU (32 ГБ RAM)"
    return "configs/aura-10m.json", "cpu", "13M @ CPU (мало RAM)"


def run(cmd: list[str]) -> None:
    print("$", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--tokens", type=int, default=150_000_000,
                    help="сколько токенов корпуса упаковать (по умолчанию 150M)")
    ap.add_argument("--steps", type=int, default=None)
    ap.add_argument("--vram", type=float, default=None, help="указать VRAM вручную, ГБ")
    args = ap.parse_args()

    info = detect()
    cfg, preset, desc = pick(info, args.vram)
    print("=" * 64)
    print(f"GPU: {info['gpu'] or 'нет'} | VRAM: {info['vram_gb']} ГБ | "
          f"RAM: {info['ram_gb']} ГБ | ядер: {info['cores']}")
    print(f"План: {desc}")
    print(f"  конфиг: {cfg}")
    print(f"  пресет: --preset {preset}")
    if args.tokens:
        print(f"  корпус: {args.tokens / 1e6:.0f}M токенов")
    print("=" * 64)
    if args.plan:
        return 0

    py = sys.executable
    # 1) данные
    if not (ROOT / "data" / "processed_raw").exists() or not list((ROOT / "data" / "processed_raw").glob("*.txt")):
        run([py, "scripts/download_data.py"])
        run([py, "scripts/prepare_corpus.py"])
    # 2) токенизатор
    if not (ROOT / "checkpoints" / "tokenizer.json").exists():
        run([py, "scripts/train_tokenizer.py", "--vocab", "16384", "--sample-docs", "4000"])
    # 3) шарды
    if not (ROOT / "data" / "processed" / "manifest.json").exists():
        run([py, "scripts/prepare_shards.py", "--max-tokens", str(args.tokens)])
    # 4) обучение
    cmd = [py, "scripts/train.py", "--config", cfg, "--preset", preset]
    if args.steps:
        cmd += ["--steps", str(args.steps)]
    run(cmd)
    print("\nГотово. Чат: python server.py  |  CLI: python -m aura.cli chat")
    return 0


if __name__ == "__main__":
    sys.exit(main())
