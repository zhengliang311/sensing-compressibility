#!/usr/bin/env bash
#SBATCH --job-name=s1-v10k-p0975
#SBATCH --partition=cpu
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=24
#SBATCH --mem=64G
#SBATCH --time=1-00:00:00
#SBATCH --dependency=singleton
#SBATCH --no-requeue
#SBATCH --output=/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/logs/s1_v10k_slurm_%j.out
#SBATCH --error=/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/logs/s1_v10k_slurm_%j.err

set -euo pipefail

readonly SCIENCE_ROOT=/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007
readonly CODE_ROOT="$SCIENCE_ROOT/code_snapshots/stage1_v10k_slurm_r4_upper_20260927"
readonly PYTHON=/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python
readonly WRAPPER_SHA256=31141f75d9a379022dc25f9d7ab33609d1260ea340d709e105bafbcbef4e73ea
readonly R4_LINEAGE_SHA256=c64e204c303c912863c8a454f30cf8a6fc9295ae4110aa9ef8cc31d69fb3dbf4
readonly R5_LINEAGE_SHA256=f148bb13ae083415267d8266ccc5b2fd4b16d7bfc047c88d5353844f1698bfe2
readonly ENGINE_SHA256=380215ad0d828cef2bf01981e4bb888db32c08c768043ae5f578a2694e153167
readonly HELPER_SHA256=79213ab96763aea48d267dae53d435a4810674d49800bf75946cbfadb7c9925f
readonly SOLVER_SHA256=450459815d115f22a819183c1c8420529ab4c75b51083eea831d62e787d81390

: "${SLURM_JOB_ID:?Slurm job ID is required}"
: "${S1_V10K_RUN_ID:?submitter run ID is required}"

cd "$SCIENCE_ROOT"
printf '%s  %s\n' "$WRAPPER_SHA256" \
  "$CODE_ROOT/scripts/revision/stage1_v10k_slurm_runner_r4_upper.py" | sha256sum --check --strict -
printf '%s  %s\n' "$R4_LINEAGE_SHA256" \
  "$CODE_ROOT/scripts/revision/stage1_v10k_slurm_runner_r4.py" | sha256sum --check --strict -
printf '%s  %s\n' "$R5_LINEAGE_SHA256" \
  "$CODE_ROOT/scripts/revision/stage1_v10k_slurm_runner_r5_upper.py" | sha256sum --check --strict -
printf '%s  %s\n' "$ENGINE_SHA256" \
  "$CODE_ROOT/scripts/revision/stage1_v10k_slurm_runner_v1.py" | sha256sum --check --strict -
printf '%s  %s\n' "$HELPER_SHA256" \
  "$CODE_ROOT/scripts/revision/stage1_v10k_parallel_runner_v3.py" | sha256sum --check --strict -
printf '%s  %s\n' "$SOLVER_SHA256" \
  "$CODE_ROOT/scripts/revision/stage1_slepc_spectrum_slice.py" | sha256sum --check --strict -
exec "$PYTHON" -B -u "$CODE_ROOT/scripts/revision/stage1_v10k_slurm_runner_r4_upper.py" \
  --expected-runner-sha256 "$ENGINE_SHA256"
