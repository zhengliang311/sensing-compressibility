#!/usr/bin/env bash
#SBATCH --job-name=s1solverval
#SBATCH --partition=gpu
#SBATCH --nodelist=node007
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=12
#SBATCH --mem=48G
#SBATCH --time=1-00:00:00
#SBATCH --output=logs/s1solverval_%j.out
#SBATCH --error=logs/s1solverval_%j.err

set -euo pipefail

ROOT="${ROOT:-/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007}"
PYTHON_BIN="${PYTHON_BIN:-/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python}"
SCALE_ID="${SCALE_ID:?set SCALE_ID}"
SUBSET="${SUBSET:?set SUBSET}"
OMEGA="${OMEGA:?set OMEGA}"
N_MODES="${N_MODES:?set N_MODES}"
OUT_PATH="${OUT_PATH:?set OUT_PATH relative to ROOT}"

cd "$ROOT"
mkdir -p logs "$(dirname "$OUT_PATH")"
export OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:-12}"
export MKL_NUM_THREADS="${SLURM_CPUS_PER_TASK:-12}"
export OPENBLAS_NUM_THREADS="${SLURM_CPUS_PER_TASK:-12}"

"$PYTHON_BIN" -u scripts/revision/validate_stage1_solver_equivalence.py \
  --registry configs/fullscale_systems_registry.csv \
  --scale-id "$SCALE_ID" \
  --subset "$SUBSET" \
  --omega "$OMEGA" \
  --n-modes "$N_MODES" \
  --solver-a eigsh-sm \
  --solver-b shift-invert \
  --out "$OUT_PATH"
