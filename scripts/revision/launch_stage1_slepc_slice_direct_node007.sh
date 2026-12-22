#!/usr/bin/env bash

set -Eeuo pipefail

if (($# != 0)); then
  printf 'This launcher accepts no positional arguments.\n' >&2
  exit 64
fi

ROOT="${ROOT:-/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007}"
PYTHON_BIN="${PYTHON_BIN:-/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python}"
: "${BUNDLE_SHA256:?BUNDLE_SHA256 is required}"
: "${RUNNER_SHA256:?RUNNER_SHA256 is required}"
: "${RUN_ID:?RUN_ID is required}"
: "${PREFIX:?PREFIX is required}"
: "${LOWER:?LOWER is required}"
: "${UPPER:?UPPER is required}"
: "${EXPECTED_NODE:?EXPECTED_NODE is required}"
: "${CPU_SET:?CPU_SET is required}"

for digest in "$BUNDLE_SHA256" "$RUNNER_SHA256"; do
  if [[ ! "$digest" =~ ^[0-9a-f]{64}$ ]]; then
    printf 'Invalid SHA-256 value: %s\n' "$digest" >&2
    exit 64
  fi
done

BUNDLE_DIR="$ROOT/.direct_code/stage1_v10k/$BUNDLE_SHA256"
RUNNER="$BUNDLE_DIR/stage1_v10k_direct_runner.py"
SOLVER="$BUNDLE_DIR/stage1_slepc_spectrum_slice.py"

[[ -f "$RUNNER" && -f "$SOLVER" && -f "$BUNDLE_DIR/bundle.complete.json" ]]
[[ "$(sha256sum "$RUNNER" | awk '{print $1}')" == "$RUNNER_SHA256" ]]

cd "$ROOT"
export DIRECT_EXECUTION_MODE=guarded_direct_ssh
exec "$PYTHON_BIN" -u "$RUNNER" \
  --run-id "$RUN_ID" \
  --prefix "$PREFIX" \
  --lower "$LOWER" \
  --upper "$UPPER" \
  --expected-node "$EXPECTED_NODE" \
  --cpu-set "$CPU_SET" \
  --expected-runner-sha256 "$RUNNER_SHA256"
