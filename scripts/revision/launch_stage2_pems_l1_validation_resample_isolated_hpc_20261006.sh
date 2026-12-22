#!/usr/bin/env bash
#SBATCH --job-name=s2-pems-l1-paired639
#SBATCH --partition=cpu
#SBATCH --nodelist=node004
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=12
#SBATCH --mem=176G
#SBATCH --time=2-00:00:00
#SBATCH --no-requeue
#SBATCH --output=/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/logs/s2_pems_l1_paired639_isolated_%j.out
#SBATCH --error=/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/logs/s2_pems_l1_paired639_isolated_%j.err

set -euo pipefail
readonly ROOT=/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2
readonly CONTROL="$ROOT/code_snapshots/stage2_pems_l1_validation_resample_isolated_hpc_20261006"
readonly PYTHON=/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python
readonly BINDING="$CONTROL/configs/paired_isolation_binding.json"
readonly PRIVATE_ROOT="/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/data/stage2_pems_l1_paired_isolation_private_20261006_r1"
readonly OUTPUT="/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/data/stage2_pems_l1_validation_resample_formal_20260930_r1"
: "${SLURM_JOB_ID:?Slurm allocation is required}"
: "${S2_PEMS_PAIRED_BINDING_SHA256:?final binding identity is required}"
[[ "$(hostname -s)" == "node004" ]] || { echo "expected CPU node004" >&2; exit 21; }
export OMP_NUM_THREADS=12 MKL_NUM_THREADS=12 OPENBLAS_NUM_THREADS=12 NUMEXPR_NUM_THREADS=12
export PYTHONHASHSEED=0 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
cd "$CONTROL"
# The isolated route checks root/Slurm/CPU context before reading the binding.
exec "$PYTHON" -B -s -u -m scripts.revision.stage2_pems_l1_paired_isolated_exec_20261001 \
  --binding "$BINDING" --expected-binding-sha256 "$S2_PEMS_PAIRED_BINDING_SHA256" \
  --private-root "$PRIVATE_ROOT" --output-directory "$OUTPUT" --run
