#!/usr/bin/env bash
#SBATCH --job-name=s1v2cont
#SBATCH --partition=gpu
#SBATCH --nodelist=node007
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=12
#SBATCH --mem=48G
#SBATCH --time=7-00:00:00
#SBATCH --output=logs/s1v2cont_%j.out
#SBATCH --error=logs/s1v2cont_%j.err

set -euo pipefail

ROOT="${ROOT:-/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007}"
PYTHON_BIN="${PYTHON_BIN:-/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python}"
SCALE_ID="${SCALE_ID:?set SCALE_ID}"
OUT_DIR="${OUT_DIR:?set OUT_DIR relative to ROOT}"
N_MODES_MAX="${N_MODES_MAX:?set N_MODES_MAX}"
ONLY_CONFIGS="${ONLY_CONFIGS:?set ONLY_CONFIGS}"
SOLVER="${SOLVER:-eigsh-sm}"
CONFIG_TIMEOUT_S="${CONFIG_TIMEOUT_S:-0}"

cd "$ROOT"
mkdir -p logs "$OUT_DIR"
export OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:-12}"
export MKL_NUM_THREADS="${SLURM_CPUS_PER_TASK:-12}"
export OPENBLAS_NUM_THREADS="${SLURM_CPUS_PER_TASK:-12}"

only_args=()
IFS=',' read -ra configs <<< "$ONLY_CONFIGS"
for config in "${configs[@]}"; do
  only_args+=(--only-config "${SCALE_ID}:${config}")
done

"$PYTHON_BIN" -u scripts/revision/stage1_parseval_continuation.py \
  --registry configs/fullscale_systems_registry.csv \
  --scale-id "$SCALE_ID" \
  --out-dir "$OUT_DIR" \
  --n-modes-max "$N_MODES_MAX" \
  --solver "$SOLVER" \
  --config-timeout-s "$CONFIG_TIMEOUT_S" \
  "${only_args[@]}"
