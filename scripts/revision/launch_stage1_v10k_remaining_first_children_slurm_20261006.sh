#!/usr/bin/env bash
#SBATCH --job-name=s1-v10k-postpilot-firstchild
#SBATCH --partition=cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=24
#SBATCH --mem=64G
#SBATCH --time=1-00:00:00
#SBATCH --no-requeue

set -euo pipefail
readonly SCIENCE_ROOT=/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007
readonly PYTHON=/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python
: "${SLURM_JOB_ID:?Slurm allocation is required}"
: "${S1_V10K_SEQUENCE:?fixed first-child sequence is required}"
: "${S1_V10K_RUN_ID:?one-shot run identity is required}"
: "${S1_MANIFEST_SHA256:?frozen execution manifest identity is required}"
case "$S1_V10K_SEQUENCE" in 9|11|13|15|17|19) ;; *) exit 2 ;; esac
readonly CODE_ROOT="$SCIENCE_ROOT/code_snapshots/stage1_v10k_remaining_first_child_seq${S1_V10K_SEQUENCE}_20261006"
cd "$SCIENCE_ROOT"
exec "$PYTHON" -B -u "$CODE_ROOT/scripts/revision/stage1_v10k_remaining_first_children_slurm_runner_20261006.py" \
  --sequence "$S1_V10K_SEQUENCE" --expected-manifest-sha256 "$S1_MANIFEST_SHA256"
