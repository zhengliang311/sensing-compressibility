#!/usr/bin/env bash
#SBATCH --job-name=scomp-selector-software-install
#SBATCH --partition=cpu
#SBATCH --nodelist=node004
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
#SBATCH --time=00:30:00
#SBATCH --no-requeue

set -euo pipefail
readonly TOOL=/home/zhengliang01/scheduleurm_work/runtime_tools/scomp-selector-offline-20261001-r1
readonly SOURCE="$TOOL/install-source-20261006-r1"
readonly PYTHON=/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python
: "${SLURM_JOB_ID:?software Slurm allocation is required}"
: "${SELECTOR_SOFTWARE_MANIFEST_SHA256:?one-shot software manifest identity is required}"
cd "$TOOL"
exec "$PYTHON" -B -u "$SOURCE/stage2_pems_l1_selector_offline_install_worker_20261006.py" \
  --expected-manifest-sha256 "$SELECTOR_SOFTWARE_MANIFEST_SHA256"
