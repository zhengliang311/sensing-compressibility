#!/usr/bin/env bash
set -euo pipefail

# Launch the controlled local masked spatio-temporal transformer pilot only
# after the current hybrid graph reconstruction run has finished and the GPU is
# not occupied by other compute jobs.

PROJECT_DIR="${PROJECT_DIR:-/home/erzhu419/sensing-compressibility-v10k}"
PYTHON_BIN="${PYTHON_BIN:-/home/erzhu419/miniconda3/envs/csbapr/bin/python}"
LOG_DIR="${LOG_DIR:-$PROJECT_DIR/logs}"
OUT_DIR="${OUT_DIR:-figures/revision/stage2_masked_st_transformer}"
OUT_FILE="${OUT_FILE:-stage2_masked_st_transformer_pems_l1_pilot.csv}"
SLEEP_SECONDS="${SLEEP_SECONDS:-300}"
CUDA_DEVICE="${CUDA_DEVICE:-0}"

mkdir -p "$LOG_DIR"
cd "$PROJECT_DIR"

echo "started waiter $(date '+%F %T %Z')"
echo "project=$PROJECT_DIR"
echo "python=$PYTHON_BIN"
echo "cuda_device=$CUDA_DEVICE"

while pgrep -f "stage2_hybrid_graph_reconstruction.py" >/dev/null 2>&1; do
  echo "waiting for hybrid graph reconstruction to finish: $(date '+%F %T %Z')"
  sleep "$SLEEP_SECONDS"
done

while true; do
  if ! nvidia-smi --query-compute-apps=pid --format=csv,noheader,nounits 2>/dev/null | grep -Eq '[0-9]'; then
    break
  fi
  echo "waiting for GPUs to become compute-idle: $(date '+%F %T %Z')"
  nvidia-smi --query-gpu=index,name,utilization.gpu,memory.used,memory.total --format=csv,noheader,nounits || true
  nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader,nounits || true
  sleep "$SLEEP_SECONDS"
done

export PYTHONUNBUFFERED=1
export CUDA_VISIBLE_DEVICES="$CUDA_DEVICE"
export OPENBLAS_NUM_THREADS="${OPENBLAS_NUM_THREADS:-4}"
export MKL_NUM_THREADS="${MKL_NUM_THREADS:-4}"
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-4}"
export NUMEXPR_NUM_THREADS="${NUMEXPR_NUM_THREADS:-4}"

COMMON_ARGS=(
  scripts/revision/stage2_masked_st_transformer.py
  --scale-id pems_d4_all_mainline_L1
  --selection-method stage1_guided_gsp_qr
  --k-frac 0.20
  --seed 0 1
  --window 48
  --train-stride 24
  --eval-stride 48
  --batch-size 2
  --epochs 30
  --patience 10
  --val-every 1
  --d-model 64
  --n-layers 2
  --n-heads 4
  --d-ff 128
  --node-embedding-dim 8
  --graph-topk 12
  --out-dir "$OUT_DIR"
  --out "$OUT_FILE"
)

echo "launching graph-mode=none $(date '+%F %T %Z')"
"$PYTHON_BIN" "${COMMON_ARGS[@]}" --graph-mode none

echo "launching graph-mode=stage1 $(date '+%F %T %Z')"
"$PYTHON_BIN" "${COMMON_ARGS[@]}" --graph-mode stage1

echo "finished masked ST transformer PeMS L1 pilot $(date '+%F %T %Z')"
