#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-$PWD}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
SEEDS="${SEEDS:-0-4}"
CUDA_DEVICES="${CUDA_DEVICES:-0,1,2}"
SCALE_ID="${SCALE_ID:-webtris_major_motorways_L1}"
PARALLEL_JOBS="${PARALLEL_JOBS:-3}"

cd "$PROJECT_DIR"
mkdir -p logs figures/revision/stage2_masked_st_transformer/shards
export PYTHONPATH="$PROJECT_DIR:${PYTHONPATH:-}"

parse_seeds() {
  local text="$1"
  local out=()
  IFS=',' read -ra parts <<< "$text"
  for part in "${parts[@]}"; do
    part="${part// /}"
    if [[ -z "$part" ]]; then
      continue
    fi
    if [[ "$part" == *-* ]]; then
      local lo="${part%-*}"
      local hi="${part#*-}"
      for ((s=lo; s<=hi; s++)); do
        out+=("$s")
      done
    else
      out+=("$part")
    fi
  done
  printf '%s\n' "${out[@]}"
}

mapfile -t SEED_ARGS < <(parse_seeds "$SEEDS")
IFS=',' read -ra GPU_LIST <<< "$CUDA_DEVICES"
if [[ "${#GPU_LIST[@]}" -lt 1 ]]; then
  GPU_LIST=("0")
fi

stamp="$(date +%Y%m%d_%H%M%S)"
master_log="logs/stage2_masked_st_transformer_webtris_l1_${stamp}.log"
pid_file="logs/stage2_masked_st_transformer_webtris_l1.pid"
echo "$$" > "$pid_file"

variants=(
  "true_none none 0"
  "spectral_only none 16"
  "stage1_graph stage1 16"
)

run_variant() {
  local label="$1"
  local graph_mode="$2"
  local node_dim="$3"
  local gpu="$4"
  local out="shards/webtris_l1__${label}.csv"
  local log="logs/stage2_masked_st_transformer_webtris_l1__${label}.log"
  echo "launch variant=${label} gpu=${gpu} graph_mode=${graph_mode} node_dim=${node_dim}"
  (
    export CUDA_VISIBLE_DEVICES="$gpu"
    "$PYTHON_BIN" scripts/revision/stage2_masked_st_transformer.py \
      --scale-id "$SCALE_ID" \
      --selection-method stage1_guided_gsp_qr \
      --k-frac 0.20 \
      --graph-mode "$graph_mode" \
      --node-embedding-dim "$node_dim" \
      --seed "${SEED_ARGS[@]}" \
      --stage1-l5-summary figures/revision/stage1_l5_ablation/stage1_l5_ablation_best_summary.csv \
      --stage1-l5-all-configs figures/revision/stage1_l5_ablation/stage1_l5_ablation_all_configs.csv \
      --out "$out" \
      --device cuda \
      --no-tqdm
  ) > "$log" 2>&1
}

{
  echo "started: $(date '+%F %T %Z')"
  echo "host: $(hostname)"
  echo "project: $PROJECT_DIR"
  echo "python: $PYTHON_BIN"
  echo "scale: $SCALE_ID"
  echo "seeds: ${SEED_ARGS[*]}"
  echo "CUDA_DEVICES=$CUDA_DEVICES"
  nvidia-smi || true

  pids=()
  idx=0
  for item in "${variants[@]}"; do
    read -r label graph_mode node_dim <<< "$item"
    gpu="${GPU_LIST[$((idx % ${#GPU_LIST[@]}))]}"
    run_variant "$label" "$graph_mode" "$node_dim" "$gpu" &
    pids+=("$!")
    idx=$((idx + 1))
    while [[ "${#pids[@]}" -ge "$PARALLEL_JOBS" ]]; do
      wait "${pids[0]}"
      pids=("${pids[@]:1}")
    done
  done
  if ((${#pids[@]} > 0)); then
    for pid in "${pids[@]}"; do
      wait "$pid"
    done
  fi

  "$PYTHON_BIN" - <<'PY'
from pathlib import Path
import pandas as pd

out_dir = Path("figures/revision/stage2_masked_st_transformer")
paths = [p for p in sorted((out_dir / "shards").glob("webtris_l1__*.csv")) if p.stat().st_size > 0]
if paths:
    df = pd.concat([pd.read_csv(p) for p in paths], ignore_index=True).drop_duplicates()
    dest = out_dir / "stage2_masked_st_transformer_webtris_l1.csv"
    df.to_csv(dest, index=False)
    print(f"combined {len(paths)} shards -> {dest} rows={len(df)}")
else:
    print("no WebTRIS L1 shards found")
PY

  echo "finished: $(date '+%F %T %Z')"
} 2>&1 | tee "$master_log"
