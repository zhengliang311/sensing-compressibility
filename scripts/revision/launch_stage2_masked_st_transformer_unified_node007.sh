#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-$PWD}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
SEEDS="${SEEDS:-0-4}"
CUDA_DEVICES="${CUDA_DEVICES:-0,1,2,3}"
PARALLEL_JOBS="${PARALLEL_JOBS:-4}"

cd "$PROJECT_DIR"
mkdir -p logs
export PYTHONPATH="$PROJECT_DIR:${PYTHONPATH:-}"
export CUDA_VISIBLE_DEVICES="$CUDA_DEVICES"

stamp="$(date +%Y%m%d_%H%M%S)"
master_log="logs/stage2_masked_st_transformer_unified_${stamp}.log"
pid_file="logs/stage2_masked_st_transformer_unified.pid"
echo "$$" > "$pid_file"

{
  echo "started: $(date '+%F %T %Z')"
  echo "host: $(hostname)"
  echo "project: $PROJECT_DIR"
  echo "python: $PYTHON_BIN"
  echo "seeds: $SEEDS"
  echo "CUDA_VISIBLE_DEVICES=$CUDA_VISIBLE_DEVICES"
  echo "parallel_jobs=$PARALLEL_JOBS"
  nvidia-smi || true

  for phase in current5_true_none pems_l5_ablation remaining4; do
    echo
    echo "===== phase: ${phase} | $(date '+%F %T %Z') ====="
    "$PYTHON_BIN" scripts/revision/run_stage2_masked_st_transformer_unified_batch.py \
      --phase "$phase" \
      --python "$PYTHON_BIN" \
      --device cuda \
      --seeds "$SEEDS" \
      --shard-output \
      --parallel "$PARALLEL_JOBS" \
      --cuda-devices "$CUDA_DEVICES" \
      --run
    echo "===== completed: ${phase} | $(date '+%F %T %Z') ====="
  done

  "$PYTHON_BIN" - <<'PY'
from pathlib import Path
import pandas as pd

out_dir = Path("figures/revision/stage2_masked_st_transformer")
shard_dir = out_dir / "shards"
targets = [
    ("current5_true_none__*.csv", "stage2_masked_st_transformer_current5_true_none.csv"),
    ("pems_l5_decoder_ablation__*.csv", "stage2_masked_st_transformer_pems_l5_decoder_ablation.csv"),
    ("remaining4_unified__*.csv", "stage2_masked_st_transformer_remaining4_unified.csv"),
]
for pattern, name in targets:
    paths = [p for p in sorted(shard_dir.glob(pattern)) if p.stat().st_size > 0]
    if not paths:
        print(f"no shards for {pattern}")
        continue
    df = pd.concat([pd.read_csv(p) for p in paths], ignore_index=True)
    df = df.drop_duplicates()
    dest = out_dir / name
    df.to_csv(dest, index=False)
    print(f"combined {len(paths)} shards -> {dest} rows={len(df)}")
PY

  echo "finished: $(date '+%F %T %Z')"
} 2>&1 | tee "$master_log"
