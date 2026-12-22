#!/usr/bin/env bash
#SBATCH --job-name=s2trainprior
#SBATCH --partition=gpu
#SBATCH --nodelist=node007
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=12
#SBATCH --mem=48G
#SBATCH --time=7-00:00:00
#SBATCH --output=logs/s2trainprior_%j.out
#SBATCH --error=logs/s2trainprior_%j.err

set -euo pipefail

ROOT="${ROOT:-/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007}"
PYTHON_BIN="${PYTHON_BIN:-/home/zhengliang01/scheduleurm_work/conda_envs/freqduet-cpu-py310/bin/python}"
SCALE_IDS="${SCALE_IDS:?set SCALE_IDS to a comma-separated list}"
PHASES="${PHASES:-build}"
N_MODES_MAX="${N_MODES_MAX:-1600}"

cd "$ROOT"
mkdir -p logs figures/revision/stage2_train_only data/stage2_train_only_graphs

scale_args=()
IFS=',' read -ra scales <<< "$SCALE_IDS"
for scale_id in "${scales[@]}"; do
  scale_args+=(--scale-id "$scale_id")
done

read -ra phase_args <<< "$PHASES"

export OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:-12}"
export MKL_NUM_THREADS="${SLURM_CPUS_PER_TASK:-12}"
export OPENBLAS_NUM_THREADS="${SLURM_CPUS_PER_TASK:-12}"

"$PYTHON_BIN" -u scripts/revision/run_stage2_train_only_prior_pipeline.py \
  "${scale_args[@]}" \
  --phase "${phase_args[@]}" \
  --n-jobs "${SLURM_CPUS_PER_TASK:-12}" \
  --batch-size 12 \
  --n-modes-max "$N_MODES_MAX"
