#!/usr/bin/env bash
set -euo pipefail

# Phase N2a launcher: PeMS L1 masked ST transformer stability completion.
# It runs graph-mode=none and graph-mode=stage1 for seeds 0..4 on a four-GPU
# node, writing one CSV per graph-mode/seed to avoid concurrent file writes.

PROJECT_DIR="${PROJECT_DIR:-$HOME/sensing-compressibility-node007}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
LOG_DIR="${LOG_DIR:-$PROJECT_DIR/logs}"
OUT_DIR="${OUT_DIR:-figures/revision/stage2_masked_st_transformer}"
SEEDS="${SEEDS:-0 1 2 3 4}"
GPUS="${GPUS:-0 1 2 3}"

mkdir -p "$LOG_DIR"
cd "$PROJECT_DIR"

echo "Phase N2a four-GPU launch started $(date '+%F %T %Z')"
echo "host=$(hostname)"
echo "project=$PROJECT_DIR"
echo "python=$PYTHON_BIN"
echo "seeds=$SEEDS"
echo "gpus=$GPUS"
nvidia-smi --query-gpu=index,name,memory.total --format=csv,noheader,nounits || true

read -r -a GPU_LIST <<< "$GPUS"
if [[ "${#GPU_LIST[@]}" -lt 1 ]]; then
  echo "No GPUs listed in GPUS" >&2
  exit 2
fi

run_one() {
  local mode="$1"
  local seed="$2"
  local gpu="$3"
  local tag="pems_l1_${mode}_seed${seed}"
  local pid_file="$LOG_DIR/stage2_masked_st_transformer_${tag}.pid"
  local log_file="$LOG_DIR/stage2_masked_st_transformer_${tag}_$(date +%Y%m%d_%H%M%S).log"
  local out_file="stage2_masked_st_transformer_${tag}.csv"

  if [[ -f "$pid_file" ]]; then
    local old_pid
    old_pid="$(cat "$pid_file" || true)"
    if [[ -n "${old_pid:-}" ]] && ps -p "$old_pid" >/dev/null 2>&1; then
      echo "already running tag=$tag pid=$old_pid"
      return 0
    fi
  fi

  (
    cd "$PROJECT_DIR"
    export PYTHONUNBUFFERED=1
    export CUDA_VISIBLE_DEVICES="$gpu"
    export OPENBLAS_NUM_THREADS="${OPENBLAS_NUM_THREADS:-2}"
    export MKL_NUM_THREADS="${MKL_NUM_THREADS:-2}"
    export OMP_NUM_THREADS="${OMP_NUM_THREADS:-2}"
    export NUMEXPR_NUM_THREADS="${NUMEXPR_NUM_THREADS:-2}"
    "$PYTHON_BIN" scripts/revision/stage2_masked_st_transformer.py \
      --scale-id pems_d4_all_mainline_L1 \
      --selection-method stage1_guided_gsp_qr \
      --k-frac 0.20 \
      --graph-mode "$mode" \
      --seed "$seed" \
      --window 48 \
      --train-stride 24 \
      --eval-stride 48 \
      --batch-size 2 \
      --epochs 30 \
      --patience 10 \
      --val-every 1 \
      --d-model 64 \
      --n-layers 2 \
      --n-heads 4 \
      --d-ff 128 \
      --node-embedding-dim 8 \
      --graph-topk 12 \
      --out-dir "$OUT_DIR" \
      --out "$out_file" \
      --checkpoint-dir "$OUT_DIR/selection_checkpoints_${tag}"
  ) > "$log_file" 2>&1 &

  local pid="$!"
  echo "$pid" > "$pid_file"
  echo "started tag=$tag mode=$mode seed=$seed gpu=$gpu pid=$pid log=$log_file out=$OUT_DIR/$out_file"
}

job_index=0
batch_pids=()
for seed in $SEEDS; do
  for mode in none stage1; do
    gpu="${GPU_LIST[$((job_index % ${#GPU_LIST[@]}))]}"
    run_one "$mode" "$seed" "$gpu"
    pid_file="$LOG_DIR/stage2_masked_st_transformer_pems_l1_${mode}_seed${seed}.pid"
    if [[ -f "$pid_file" ]]; then
      batch_pids+=("$(cat "$pid_file")")
    fi
    job_index=$((job_index + 1))
    if [[ "${#batch_pids[@]}" -ge "${#GPU_LIST[@]}" ]]; then
      echo "waiting for batch: ${batch_pids[*]}"
      wait "${batch_pids[@]}" || true
      batch_pids=()
      echo "batch finished $(date '+%F %T %Z')"
    fi
  done
done

if [[ "${#batch_pids[@]}" -gt 0 ]]; then
  echo "waiting for final batch: ${batch_pids[*]}"
  wait "${batch_pids[@]}" || true
fi

echo "Phase N2a four-GPU launch finished $(date '+%F %T %Z')"
