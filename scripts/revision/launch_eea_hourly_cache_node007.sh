#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-$PWD}"
PYTHON_BIN="${PYTHON_BIN:-python3}"
SCALES="${SCALES:-L0,L1,L2}"
N_JOBS="${N_JOBS:-16}"
DEPENDENCE_MAX_ROWS="${DEPENDENCE_MAX_ROWS:-20000}"
MIN_COMPLETENESS="${MIN_COMPLETENESS:-0.50}"
MAX_GAP_HOURS="${MAX_GAP_HOURS:-720}"
STATION_AGGREGATION="${STATION_AGGREGATION:-station_mean}"
SENSITIVITY_THRESHOLDS="${SENSITIVITY_THRESHOLDS:-0.70,0.50,0.20}"

cd "$PROJECT_DIR"
mkdir -p logs data/path_b_cache_external
export PYTHONPATH="$PROJECT_DIR:${PYTHONPATH:-}"
export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1

stamp="$(date +%Y%m%d_%H%M%S)"
master_log="logs/eea_hourly_cache_node007_${stamp}.log"
pid_file="logs/eea_hourly_cache_node007.pid"
echo "$$" > "$pid_file"

IFS=',' read -ra SCALE_LIST <<< "$SCALES"

{
  echo "started: $(date '+%F %T %Z')"
  echo "host: $(hostname)"
  echo "project: $PROJECT_DIR"
  echo "python: $PYTHON_BIN"
  echo "scales: ${SCALE_LIST[*]}"
  echo "station_aggregation=$STATION_AGGREGATION"
  echo "min_completeness=$MIN_COMPLETENESS"
  echo "max_gap_hours=$MAX_GAP_HOURS"
  echo "dependence_max_rows=$DEPENDENCE_MAX_ROWS"
  "$PYTHON_BIN" --version

  for scale in "${SCALE_LIST[@]}"; do
    scale="${scale// /}"
    if [[ -z "$scale" ]]; then
      continue
    fi
    echo
    echo "## EEA cache scale=$scale started $(date '+%F %T %Z')"
    "$PYTHON_BIN" scripts/revision/eea_pm25_hourly_cache.py \
      --scale "$scale" \
      --years 2018-2024 \
      --station-aggregation "$STATION_AGGREGATION" \
      --min-completeness "$MIN_COMPLETENESS" \
      --max-gap-hours "$MAX_GAP_HOURS" \
      --sensitivity-thresholds "$SENSITIVITY_THRESHOLDS" \
      --dependence-max-rows "$DEPENDENCE_MAX_ROWS" \
      --n-jobs "$N_JOBS" \
      --download-jobs 1 \
      --update-registry \
      --skip-query \
      --no-download
    echo "## EEA cache scale=$scale finished $(date '+%F %T %Z')"
  done

  echo
  echo "finished: $(date '+%F %T %Z')"
} 2>&1 | tee "$master_log"
