#!/bin/bash
# Продолжение обучения Aura-41M с чекпоинта (без взрыва loss).
#   ./configs/train-continue.sh checkpoints/aura41/aura_final.pt checkpoints/aura41b 6000
set -e
RESUME="${1:-checkpoints/aura41/aura_final.pt}"
OUT="${2:-checkpoints/aura41b}"
STEPS="${3:-6000}"
cd "$(dirname "$0")/.."
export AURA_THREADS="${AURA_THREADS:-2}" OMP_NUM_THREADS="${AURA_THREADS:-2}"
exec python3 -u scripts/train.py --config configs/aura-41m.json --preset cpu \
  --batch-size 3 --seq-len 256 --grad-accum 4 --steps "$STEPS" --lr 3e-5 \
  --no-eval --reset-optim --resume "$RESUME" \
  --shard-dir data/processed_v2 --out-dir "$OUT"
