#!/usr/bin/env bash
# PREPARATION_ONLY: this launcher does not allocate or submit a job.
set -euo pipefail
[[ $# -eq 3 ]] || { echo "expected explicit Python, source snapshot and new run directory" >&2; exit 2; }
readonly PYTHON="$1" SNAPSHOT="$2" RUN_DIR="$3"
readonly EXPECTED_PYTHON="/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
[[ "$PYTHON" == "$EXPECTED_PYTHON" ]] || { echo "fixed scomp-py310 Python required" >&2; exit 2; }
for path in "$PYTHON" "$SNAPSHOT" "$RUN_DIR"; do
  [[ "$path" == /* ]] || { echo "explicit absolute paths required" >&2; exit 2; }
done
: "${SLURM_JOB_ID:?Slurm allocation is required}"
cd -- "$SNAPSHOT"
exec "$PYTHON" -B -s -u -m scripts.revision.stage1_v10k_parent_runtime_identity_worker_20261007 \
  --run-dir "$RUN_DIR"
