#!/usr/bin/env bash
# Prepared launcher; allocation and one-shot admission belong to a future reviewed scheduler.
set -euo pipefail
[[ $# -eq 3 ]] || { echo "expected explicit Python, snapshot and binding paths" >&2; exit 2; }
readonly PYTHON="$1" SNAPSHOT="$2" BINDING="$3"
for path in "$PYTHON" "$SNAPSHOT" "$BINDING"; do
  [[ "$path" == /* ]] || { echo "explicit absolute paths required" >&2; exit 2; }
done
: "${SLURM_JOB_ID:?Slurm allocation is required}"
cd -- "$SNAPSHOT"
exec "$PYTHON" -B -s -u -m scripts.revision.stage1_v10k_postpilot_parent_hpc_entry_20261007 \
  --binding "$BINDING"
