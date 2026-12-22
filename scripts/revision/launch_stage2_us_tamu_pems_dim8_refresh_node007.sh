#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-$PWD}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
SEEDS="${SEEDS:-0-2}"

cd "$PROJECT_DIR"
mkdir -p logs
export PYTHONPATH="$PROJECT_DIR:${PYTHONPATH:-}"

STAMP="$(date +%Y%m%d_%H%M%S)"
MASTER_LOG="logs/stage2_us_tamu_pems_dim8_refresh_${STAMP}.log"
PID_FILE="logs/stage2_us_tamu_pems_dim8_refresh.pid"
echo "$$" > "$PID_FILE"

OUT_DIR="figures/revision/stage2_masked_st_transformer_us_tamu_pems_dim8_refresh"
SHARD_DIR="${OUT_DIR}/shards"
FINAL_OUT="stage2_masked_st_transformer_us_tamu_pems_dim8_refresh.csv"
AUDIT_DIR="figures/revision/stage2_metric_diagnostics_us_tamu_pems_dim8_refresh"
mkdir -p "$SHARD_DIR" "$AUDIT_DIR"

COMMON_ARGS=(
  --out-dir "$OUT_DIR"
  --device cuda
  --seed 0 1 2
  --k-frac 0.20
  --window 48
  --train-stride 24
  --eval-stride 48
  --batch-size 2
  --epochs 30
  --patience 10
)

TAMU_SCALES=(
  tamu_load_N1125
  tamu_voltage_N2000
  tamu_voltage_N10000
)

PEMS_SCALES=(
  pems_d4_us101_L0
  pems_d4_all_mainline_L1
  pems_d4d7_mainline_L2
)

scale_args() {
  local scale
  for scale in "$@"; do
    printf '%s\n' --scale-id "$scale"
  done
}

run_group() {
  local label="$1"
  local gpu="$2"
  shift 2
  local scales=("$@")
  local graph
  local dim
  local out

  export CUDA_VISIBLE_DEVICES="$gpu"
  echo "group=${label} gpu=${gpu} scales=${scales[*]}"
  nvidia-smi || true

  for spec in "none 0" "none 8" "stage1 8"; do
    graph="${spec% *}"
    dim="${spec#* }"
    out="shards/us_tamu_pems_dim8_refresh__${label}__graph${graph}_node${dim}.csv"
    echo
    echo "===== ${label}: graph=${graph} node_dim=${dim} | $(date '+%F %T %Z') ====="
    "$PYTHON_BIN" scripts/revision/stage2_masked_st_transformer.py \
      "${COMMON_ARGS[@]}" \
      --out "$out" \
      $(scale_args "${scales[@]}") \
      --graph-mode "$graph" \
      --node-embedding-dim "$dim"
    echo "===== completed ${label}: graph=${graph} node_dim=${dim} | $(date '+%F %T %Z') ====="
  done
}

{
  echo "started: $(date '+%F %T %Z')"
  echo "host: $(hostname)"
  echo "project: $PROJECT_DIR"
  echo "python: $PYTHON_BIN"
  echo "seeds: $SEEDS"
  echo "out_dir: $OUT_DIR"

  run_group tamu 0 "${TAMU_SCALES[@]}" > "logs/stage2_us_tamu_dim8_refresh_${STAMP}.log" 2>&1 &
  pid_tamu=$!
  run_group pems 1 "${PEMS_SCALES[@]}" > "logs/stage2_us_pems_dim8_refresh_${STAMP}.log" 2>&1 &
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

  echo "finished: $(date '+%F %T %Z')"
} 2>&1 | tee "$MASTER_LOG"
