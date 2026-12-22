#!/usr/bin/env bash
#SBATCH -J scomp_wtris_l2_s1
#SBATCH -p gpu
#SBATCH -w node007
#SBATCH --cpus-per-task=32
#SBATCH --mem=120G
#SBATCH -t 48:00:00
#SBATCH -o logs/slurm_stage1_webtris_l2_%j.out

set -euo pipefail
cd /home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris
export PYTHONPATH="$PWD:${PYTHONPATH:-}"
export OMP_NUM_THREADS=8
export OPENBLAS_NUM_THREADS=8
export MKL_NUM_THREADS=8
PY=/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python
LOG=logs/stage1_webtris_l2_$(date +%Y%m%d_%H%M%S).log
{
  echo "started: $(date '+%F %T %Z')"
  echo "host: $(hostname)"
  echo "pwd: $PWD"
  echo "python: $PY"
  echo "cache: $(ls -lh data/path_b_cache_external/webtris_all_active_L2_20240101_20240324.pkl)"
  free -h || true

  "$PY" scripts/revision/stage1_fullscale_sweep.py \
    --scale-id webtris_all_active_L2 \
    --n-modes-max 800 \
    --solver eigsh-sm \
    --out-prefix stage1_fullscale_webtris_l2

  "$PY" scripts/revision/stage1_l5_ablation.py \
    --scale-id webtris_all_active_L2 \
    --best-summary figures/revision/stage1_fullscale/stage1_fullscale_webtris_l2_best_summary.csv \
    --n-modes-max 800 \
    --layer5-collapse stable \
    --solver eigsh-sm \
    --summary-prefix stage1_l5_webtris_l2_stable

  echo "finished: $(date '+%F %T %Z')"
} 2>&1 | tee "$LOG"
