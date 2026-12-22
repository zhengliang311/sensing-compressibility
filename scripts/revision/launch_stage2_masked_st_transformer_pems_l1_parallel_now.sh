#!/usr/bin/env bash
set -euo pipefail

# Launch the controlled local masked spatio-temporal transformer PeMS L1 pilot
# immediately on two GPUs. This is an orchestration script only; it does not
# change the reconstruction algorithm.

PROJECT_DIR="${PROJECT_DIR:-/home/erzhu419/sensing-compressibility-v10k}"
PYTHON_BIN="${PYTHON_BIN:-/home/erzhu419/miniconda3/envs/csbapr/bin/python}"
LOG_DIR="${LOG_DIR:-$PROJECT_DIR/logs}"
OUT_DIR="${OUT_DIR:-figures/revision/stage2_masked_st_transformer}"
WAITER_PID_FILE="${WAITER_PID_FILE:-$PROJECT_DIR/logs/stage2_masked_st_transformer_pems_l1_wait.pid}"

mkdir -p "$LOG_DIR"
cd "$PROJECT_DIR"

echo "parallel launch started $(date '+%F %T %Z')"
echo "project=$PROJECT_DIR"
echo "python=$PYTHON_BIN"

if [[ -f "$WAITER_PID_FILE" ]]; then
  waiter_pid="$(cat "$WAITER_PID_FILE" || true)"
  if [[ -n "${waiter_pid:-}" ]] && ps -p "$waiter_pid" >/dev/null 2>&1; then
    echo "stopping previous waiter pid=$waiter_pid to avoid duplicate pilot runs"
    kill "$waiter_pid" || true
  fi
fi

launch_mode() {
  local mode="$1"
  local cuda_device="$2"
  local out_file="$3"
  local pid_file="$LOG_DIR/stage2_masked_st_transformer_pems_l1_${mode}.pid"
  local log_file="$LOG_DIR/stage2_masked_st_transformer_pems_l1_${mode}_$(date +%Y%m%d_%H%M%S).log"

  if [[ -f "$pid_file" ]]; then
    local old_pid
    old_pid="$(cat "$pid_file" || true)"
    if [[ -n "${old_pid:-}" ]] && ps -p "$old_pid" >/dev/null 2>&1; then
      echo "mode=$mode already running pid=$old_pid"
      return 0
    fi
  fi

  (
    cd "$PROJECT_DIR"
    export PYTHONUNBUFFERED=1
    export CUDA_VISIBLE_DEVICES="$cuda_device"
    export OPENBLAS_NUM_THREADS="${OPENBLAS_NUM_THREADS:-2}"
    export MKL_NUM_THREADS="${MKL_NUM_THREADS:-2}"
    export OMP_NUM_THREADS="${OMP_NUM_THREADS:-2}"
    export NUMEXPR_NUM_THREADS="${NUMEXPR_NUM_THREADS:-2}"
    "$PYTHON_BIN" scripts/revision/stage2_masked_st_transformer.py \
      --scale-id pems_d4_all_mainline_L1 \
      --selection-method stage1_guided_gsp_qr \
      --k-frac 0.20 \
      --graph-mode "$mode" \
      --seed 0 1 \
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
      --checkpoint-dir "$OUT_DIR/selection_checkpoints_${mode}"
  ) > "$log_file" 2>&1 &

  local pid="$!"
  echo "$pid" > "$pid_file"
  echo "started mode=$mode cuda=$cuda_device pid=$pid log=$log_file out=$OUT_DIR/$out_file"
}

launch_mode "none" "0" "stage2_masked_st_transformer_pems_l1_pilot_graph_none.csv"
launch_mode "stage1" "1" "stage2_masked_st_transformer_pems_l1_pilot_graph_stage1.csv"

echo "parallel launch finished $(date '+%F %T %Z')"
