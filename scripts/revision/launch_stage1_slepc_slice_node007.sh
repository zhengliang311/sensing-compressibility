#!/usr/bin/env bash
#SBATCH --job-name=s1slepcslice
#SBATCH --partition=gpu
#SBATCH --nodelist=node007
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=12
#SBATCH --mem=64G
#SBATCH --time=1-00:00:00
#SBATCH --output=logs/s1slepcslice_%j.out
#SBATCH --error=logs/s1slepcslice_%j.err

set -euo pipefail

ROOT="${ROOT:-/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007}"
PYTHON_BIN="${PYTHON_BIN:-/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python}"
PETSC_DIR="${PETSC_DIR:-/cm/shared/apps/petsc-3.14.0}"
PETSC_ARCH="${PETSC_ARCH:-test}"
SLEPC_DIR="${SLEPC_DIR:-/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2}"
SLEPC_PYTHON="${SLEPC_PYTHON:-/home/zhengliang01/scheduleurm_work/python_pkgs/slepc314-current}"
SCALE_ID="${SCALE_ID:?set SCALE_ID}"
SUBSET="${SUBSET:?set SUBSET}"
OMEGA="${OMEGA:?set OMEGA}"
LOWER="${LOWER:?set LOWER}"
UPPER="${UPPER:?set UPPER}"
OUT_PREFIX="${OUT_PREFIX:?set OUT_PREFIX relative to ROOT}"
VALIDATE_SCIPY="${VALIDATE_SCIPY:-0}"
TOL="${TOL:-1e-9}"
MAX_RELATIVE_RESIDUAL="${MAX_RELATIVE_RESIDUAL:-1e-7}"
HEARTBEAT_SECONDS="${HEARTBEAT_SECONDS:-300}"
WATCHDOG_SECONDS="${WATCHDOG_SECONDS:-82800}"

cd "$ROOT"
mkdir -p logs "$(dirname "$OUT_PREFIX")"

export PETSC_DIR PETSC_ARCH SLEPC_DIR
export PYTHONPATH="$SLEPC_PYTHON${PYTHONPATH:+:$PYTHONPATH}"
export PATH="$PETSC_DIR/$PETSC_ARCH/bin:$PATH"
export LD_LIBRARY_PATH="$SLEPC_DIR/$PETSC_ARCH/lib:$PETSC_DIR/$PETSC_ARCH/lib:${LD_LIBRARY_PATH:-}"
export MPICH_CC=/usr/bin/gcc
export MPICH_CXX=/usr/bin/g++
export MPICH_FC=/usr/bin/gfortran
export OMP_NUM_THREADS="${SLURM_CPUS_PER_TASK:-12}"
export MKL_NUM_THREADS="${SLURM_CPUS_PER_TASK:-12}"
export OPENBLAS_NUM_THREADS="${SLURM_CPUS_PER_TASK:-12}"

timestamp() {
  date --iso-8601=seconds
}

log() {
  printf '[%s] %s\n' "$(timestamp)" "$*"
}

runner_pid=""
heartbeat_pid=""
watchdog_pid=""

terminate_runner() {
  local signal_name="$1"
  log "received signal=$signal_name"
  if [[ -n "$runner_pid" ]] && kill -0 "$runner_pid" 2>/dev/null; then
    kill -TERM -- "-$runner_pid" 2>/dev/null || true
  fi
}

trap 'terminate_runner TERM' TERM
trap 'terminate_runner INT' INT

command=(
  "$PYTHON_BIN" -u scripts/revision/stage1_slepc_spectrum_slice.py
  --registry configs/fullscale_systems_registry.csv
  --scale-id "$SCALE_ID"
  --subset "$SUBSET"
  --omega "$OMEGA"
  "--lower=$LOWER"
  "--upper=$UPPER"
  --tol "$TOL"
  --max-relative-residual "$MAX_RELATIVE_RESIDUAL"
  --out-prefix "$OUT_PREFIX"
)
if [[ "$VALIDATE_SCIPY" == "1" ]]; then
  command+=(--validate-scipy)
fi

time_log="${OUT_PREFIX}.time.txt"
log "job_start host=$(hostname) job_id=${SLURM_JOB_ID:-unset} node_list=${SLURM_JOB_NODELIST:-unset}"
log "resources ntasks=${SLURM_NTASKS:-unset} cpus_per_task=${SLURM_CPUS_PER_TASK:-unset} mem_per_node=${SLURM_MEM_PER_NODE:-unset}"
log "interval lower=$LOWER upper=$UPPER tol=$TOL max_relative_residual=$MAX_RELATIVE_RESIDUAL"
log "heartbeat_seconds=$HEARTBEAT_SECONDS watchdog_seconds=$WATCHDOG_SECONDS out_prefix=$OUT_PREFIX"
sha256sum "$0" scripts/revision/stage1_slepc_spectrum_slice.py
printf 'command='
printf ' %q' "${command[@]}"
printf '\n'

setsid /usr/bin/time -v -o "$time_log" "${command[@]}" &
runner_pid=$!
log "runner_started pid=$runner_pid session_id=$runner_pid"

(
  while kill -0 "$runner_pid" 2>/dev/null; do
    log "heartbeat runner_pid=$runner_pid"
    ps -s "$runner_pid" -o pid,ppid,etime,time,%cpu,rss,vsz,state,cmd --no-headers || true
    sleep "$HEARTBEAT_SECONDS"
  done
) &
heartbeat_pid=$!

(
  sleep "$WATCHDOG_SECONDS"
  if kill -0 "$runner_pid" 2>/dev/null; then
    log "watchdog_timeout runner_pid=$runner_pid seconds=$WATCHDOG_SECONDS"
    kill -TERM -- "-$runner_pid" 2>/dev/null || true
  fi
) &
watchdog_pid=$!

set +e
wait "$runner_pid"
status=$?
set -e

kill "$heartbeat_pid" "$watchdog_pid" 2>/dev/null || true
wait "$heartbeat_pid" 2>/dev/null || true
wait "$watchdog_pid" 2>/dev/null || true
log "job_end status=$status time_log=$time_log"
exit "$status"
