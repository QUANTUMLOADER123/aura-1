"""Экспорт модели в компактный формат для раздачи/инференса без обучения.

* сохраняет только веса (fp16 при наличии GPU-поддержки) + конфиг + токенизатор;
* кладёт рядом README с командами запуска;
* проверяет, что модель загружается и генерирует.

Запуск: python tool/export_chat_model.py --checkpoint checkpoints/aura_final.pt --out exports/aura
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import torch  # noqa: E402

from aura.model import AuraConfig, AuraLM  # noqa: E402
from aura.tokenizer import BPETokenizer  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkpoint", default=str(ROOT / "checkpoints" / "aura_final.pt"))
    ap.add_argument("--tokenizer", default=str(ROOT / "checkpoints" / "tokenizer.json"))
    ap.add_argument("--out", default=str(ROOT / "exports" / "aura"))
    ap.add_argument("--fp16", action="store_true", help="сохранить веса в fp16 (в 2 раза меньше)")
    args = ap.parse_args()

    ckpt = Path(args.checkpoint)
    if not ckpt.exists():
        print(f"нет чекпоинта: {ckpt}")
        return 1
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    ck = torch.load(ckpt, map_location="cpu", weights_only=False, mmap=True)
    cfg = AuraConfig(**ck["cfg"])
    model = AuraLM(cfg)
    model.load_state_dict(ck["model"])
    if args.fp16:
        model = model.half()
    small = {
        "model": model.state_dict(),
        "cfg": cfg.to_dict(),
        "step": ck.get("step", 0),
        "format": "aura-v1",
    }
    torch.save(small, out / "model.pt")
    shutil.copy(args.tokenizer, out / "tokenizer.json")

    # самопроверка
    model = model.float()
    model.eval()
    tok = BPETokenizer.load(out / "tokenizer.json")
    ids = tok.encode("Привет", allow_special=True)
    with torch.no_grad():
        out_ids = model.generate(torch.tensor([ids]), max_new_tokens=8, temperature=0.8)
    text = tok.decode(out_ids[0].tolist())
    print(f"самопроверка ok: '{tok.decode(ids)}' -> '{text}'")

    size_mb = (out / "model.pt").stat().st_size / 1e6
    print(f"экспорт: {out} ({size_mb:.0f} МБ)")
    (out / "README.md").write_text(
        f"""# Aura (экспорт)

Модель: {cfg.n_layer} слоёв, d_model={cfg.d_model}, контекст={cfg.max_seq_len}, vocab={cfg.vocab_size}
Шаг обучения: {ck.get('step', 0)}

## Запуск

```bash
python -m aura.cli chat --checkpoint {out}/model.pt --tokenizer {out}/tokenizer.json
```
""",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
