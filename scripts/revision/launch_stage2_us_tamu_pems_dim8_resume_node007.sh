#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-$PWD}"
PYTHON_BIN="${PYTHON_BIN:-python3}"

cd "$PROJECT_DIR"
mkdir -p logs
export PYTHONPATH="$PROJECT_DIR:${PYTHONPATH:-}"
export PYTORCH_CUDA_ALLOC_CONF="${PYTORCH_CUDA_ALLOC_CONF:-expandable_segments:True}"

STAMP="$(date +%Y%m%d_%H%M%S)"
MASTER_LOG="logs/stage2_us_tamu_pems_dim8_resume_${STAMP}.log"
OUT_DIR="figures/revision/stage2_masked_st_transformer_us_tamu_pems_dim8_refresh"
FINAL_OUT="stage2_masked_st_transformer_us_tamu_pems_dim8_refresh.csv"
AUDIT_DIR="figures/revision/stage2_metric_diagnostics_us_tamu_pems_dim8_refresh"

common_args() {
  printf '%s\n' \
    --out-dir "$OUT_DIR" \
    --device cuda \
    --k-frac 0.20 \
    --window 48 \
    --train-stride 24 \
    --eval-stride 48 \
    --epochs 30 \
    --patience 10
}

run_tamu_v10k_missing() {
  export CUDA_VISIBLE_DEVICES=0
  "$PYTHON_BIN" scripts/revision/stage2_masked_st_transformer.py \
    $(common_args) \
    --out "shards/us_tamu_pems_dim8_refresh__tamu__graphstage1_node8.csv" \
    --scale-id tamu_voltage_N10000 \
    --seed 0 1 2 \
    --batch-size 1 \
    --graph-mode stage1 \
    --node-embedding-dim 8
}

run_pems_l2_missing() {
  export CUDA_VISIBLE_DEVICES=1
  "$PYTHON_BIN" scripts/revision/stage2_masked_st_transformer.py \
    $(common_args) \
    --out "shards/us_tamu_pems_dim8_refresh__pems__graphstage1_node8.csv" \
    --scale-id pems_d4d7_mainline_L2 \
    --seed 0 1 2 \
    --batch-size 2 \
    --graph-mode stage1 \
    --node-embedding-dim 8
}

{
  echo "resume started: $(date '+%F %T %Z')"
  echo "host: $(hostname)"
  echo "project: $PROJECT_DIR"
  echo "python: $PYTHON_BIN"
  echo "out_dir: $OUT_DIR"
  echo "PYTORCH_CUDA_ALLOC_CONF=$PYTORCH_CUDA_ALLOC_CONF"

  run_tamu_v10k_missing > "logs/stage2_us_tamu_v10k_stage1_resume_${STAMP}.log" 2>&1 &
  pid_tamu=$!
  run_pems_l2_missing > "logs/stage2_us_pems_l2_stage1_resume_${STAMP}.log" 2>&1 &
  pid_pems=$!
  wait "$pid_tamu"
  wait "$pid_pems"

  "$PYTHON_BIN" - <<'PY'
from pathlib import Path
import pandas as pd

out_dir = Path("figures/revision/stage2_masked_st_transformer_us_tamu_pems_dim8_refresh")
paths = sorted((out_dir / "shards").glob("us_tamu_pems_dim8_refresh__*.csv"))
frames = [pd.read_csv(p) for p in paths if p.exists() and p.stat().st_size > 0]
if not frames:
    raise SystemExit("no shard CSV files found")
df = pd.concat(frames, ignore_index=True).drop_duplicates()
dest = out_dir / "stage2_masked_st_transformer_us_tamu_pems_dim8_refresh.csv"
df.to_csv(dest, index=False)
print(f"combined {len(paths)} shards -> {dest} rows={len(df)}")
print(df.groupby(["scale_id", "graph_mode", "node_embedding_dim"]).size().to_string())
expected = 6 * 3 * 3
if len(df) != expected:
    raise SystemExit(f"expected {expected} rows, got {len(df)}")
PY

  "$PYTHON_BIN" scripts/revision/stage2_metric_distribution_audit.py \
    --results "${OUT_DIR}/${FINAL_OUT}" \
    --scale-id tamu_load_N1125 \
    --scale-id tamu_voltage_N2000 \
    --scale-id tamu_voltage_N10000 \
    --scale-id pems_d4_us101_L0 \
    --scale-id pems_d4_all_mainline_L1 \
    --scale-id pems_d4d7_mainline_L2 \
    --include-linear \
    --include-transformer \
    --out-dir "$AUDIT_DIR"

  echo "resume finished: $(date '+%F %T %Z')"
} 2>&1 | tee "$MASTER_LOG"
