#!/usr/bin/env bash
#SBATCH --job-name=s1v2scale
#SBATCH --partition=gpu
#SBATCH --nodelist=node007
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=12
#SBATCH --mem=48G
#SBATCH --time=7-00:00:00
#SBATCH --output=logs/s1v2scale_%j.out
#SBATCH --error=logs/s1v2scale_%j.err

set -euo pipefail

ROOT="${ROOT:-/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007}"
PYTHON_BIN="${PYTHON_BIN:-/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python}"
SCALE_ID="${SCALE_ID:?set SCALE_ID}"
OUT_DIR="${OUT_DIR:?set OUT_DIR relative to ROOT}"
OUT_PREFIX="${OUT_PREFIX:-stage1_parseval_v2}"
N_MODES_MAX="${N_MODES_MAX:-1600}"
ONLY_CONFIGS="${ONLY_CONFIGS:-}"

cd "$ROOT"
mkdir -p logs "$OUT_DIR"
export OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:-12}"
export MKL_NUM_THREADS="${SLURM_CPUS_PER_TASK:-12}"
export OPENBLAS_NUM_THREADS="${SLURM_CPUS_PER_TASK:-12}"

only_args=()
if [[ -n "$ONLY_CONFIGS" ]]; then
  IFS=',' read -ra configs <<< "$ONLY_CONFIGS"
  for config in "${configs[@]}"; do
    only_args+=(--only-config "${SCALE_ID}:${config}")
  done
fi

"$PYTHON_BIN" -u scripts/revision/stage1_fullscale_sweep.py \
  --registry configs/fullscale_systems_registry.csv \
  --scale-id "$SCALE_ID" \
  --out-dir "$OUT_DIR" \
  --out-prefix "$OUT_PREFIX" \
  --n-modes-max "$N_MODES_MAX" \
  "${only_args[@]}"
