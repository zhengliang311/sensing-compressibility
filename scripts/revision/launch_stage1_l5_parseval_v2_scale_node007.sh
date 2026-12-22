#!/usr/bin/env bash
#SBATCH --job-name=s1l5v2scale
#SBATCH --partition=gpu
#SBATCH --nodelist=node007
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=12
#SBATCH --mem=48G
#SBATCH --time=7-00:00:00
#SBATCH --output=logs/s1l5v2scale_%j.out
#SBATCH --error=logs/s1l5v2scale_%j.err

set -euo pipefail

ROOT="${ROOT:?set ROOT}"
PYTHON_BIN="${PYTHON_BIN:-/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python}"
SCALE_ID="${SCALE_ID:?set SCALE_ID}"
REGISTRY="${REGISTRY:-configs/fullscale_systems_registry.csv}"
BEST_SUMMARY="${BEST_SUMMARY:?set BEST_SUMMARY relative to ROOT}"
OUT_DIR="${OUT_DIR:?set OUT_DIR relative to ROOT}"
OUT_PREFIX="${OUT_PREFIX:-stage1_l5_parseval_v2}"
N_MODES_MAX="${N_MODES_MAX:-1600}"

cd "$ROOT"
mkdir -p logs "$OUT_DIR"
export OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:-12}"
export MKL_NUM_THREADS="${SLURM_CPUS_PER_TASK:-12}"
export OPENBLAS_NUM_THREADS="${SLURM_CPUS_PER_TASK:-12}"

"$PYTHON_BIN" -u scripts/revision/stage1_l5_ablation.py \
  --registry "$REGISTRY" \
  --best-summary "$BEST_SUMMARY" \
  --scale-id "$SCALE_ID" \
  --out-dir "$OUT_DIR" \
  --summary-prefix "$OUT_PREFIX" \
  --n-modes-max "$N_MODES_MAX"
