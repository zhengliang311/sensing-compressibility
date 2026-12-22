#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-$PWD}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
PHASES="${PHASES:-cache,stage1,l5,stage2,metrics}"
N_JOBS="${N_JOBS:-16}"
DEPENDENCE_MAX_ROWS="${DEPENDENCE_MAX_ROWS:-20000}"
MIN_COMPLETENESS="${MIN_COMPLETENESS:-0.50}"
MAX_GAP_HOURS="${MAX_GAP_HOURS:-720}"
YEARS="${YEARS:-2018-2024}"
TIME_BASIS="${TIME_BASIS:-gmt}"
SOLVER="${SOLVER:-eigsh-sm}"
DEVICE="${DEVICE:-cuda}"
INSECURE_SSL="${INSECURE_SSL:-1}"
NO_DOWNLOAD="${NO_DOWNLOAD:-1}"

cd "$PROJECT_DIR"
mkdir -p logs data/path_b_cache_external
export PYTHONPATH="$PROJECT_DIR:${PYTHONPATH:-}"
export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1

stamp="$(date +%Y%m%d_%H%M%S)"
master_log="logs/epa_hourly_pm25_node007_${stamp}.log"
pid_file="logs/epa_hourly_pm25_node007.pid"
echo "$$" > "$pid_file"

IFS=',' read -ra PHASE_LIST <<< "$PHASES"

{
  echo "started: $(date '+%F %T %Z')"
  echo "host: $(hostname)"
  echo "project: $PROJECT_DIR"
  echo "python: $PYTHON_BIN"
  echo "phases: ${PHASE_LIST[*]}"
  echo "years=$YEARS time_basis=$TIME_BASIS"
  echo "min_completeness=$MIN_COMPLETENESS max_gap_hours=$MAX_GAP_HOURS"
  echo "dependence_max_rows=$DEPENDENCE_MAX_ROWS n_jobs=$N_JOBS"
  "$PYTHON_BIN" --version
  SSL_ARGS=()
  DOWNLOAD_ARGS=()
  if [[ "$INSECURE_SSL" == "1" || "$INSECURE_SSL" == "true" || "$INSECURE_SSL" == "yes" ]]; then
    SSL_ARGS=(--insecure-ssl)
  fi
  if [[ "$NO_DOWNLOAD" == "1" || "$NO_DOWNLOAD" == "true" || "$NO_DOWNLOAD" == "yes" ]]; then
    DOWNLOAD_ARGS=(--no-download)
  fi

  for phase in "${PHASE_LIST[@]}"; do
    phase="${phase// /}"
    if [[ -z "$phase" ]]; then
      continue
    fi
    echo
    echo "## EPA hourly phase=$phase started $(date '+%F %T %Z')"
    "$PYTHON_BIN" scripts/revision/run_epa_hourly_pipeline.py \
      --phase "$phase" \
      --years "$YEARS" \
      --time-basis "$TIME_BASIS" \
      --min-completeness "$MIN_COMPLETENESS" \
      --max-gap-hours "$MAX_GAP_HOURS" \
      --dependence-max-rows "$DEPENDENCE_MAX_ROWS" \
      --n-jobs "$N_JOBS" \
      --solver "$SOLVER" \
      --device "$DEVICE" \
      "${SSL_ARGS[@]}" \
      "${DOWNLOAD_ARGS[@]}"
    echo "## EPA hourly phase=$phase finished $(date '+%F %T %Z')"
  done

  echo
  echo "finished: $(date '+%F %T %Z')"
} 2>&1 | tee "$master_log"
