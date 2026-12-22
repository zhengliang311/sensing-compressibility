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
#SBATCH --output=/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/logs/s2_pems_l1_paired639_%j.out
#SBATCH --error=/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/logs/s2_pems_l1_paired639_%j.err

set -euo pipefail
readonly ROOT=/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2
readonly CODE="$ROOT/code_snapshots/stage2_pems_l1_validation_resample_hpc_20261001"
readonly DATA="$ROOT/data"
readonly PYTHON=/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python
readonly OUTPUT="$DATA/stage2_pems_l1_validation_resample_formal_20260930_r1"

: "${SLURM_JOB_ID:?Slurm job ID is required}"
[[ ! -e "$OUTPUT" ]] || { echo "output already exists: $OUTPUT" >&2; exit 20; }
export OMP_NUM_THREADS=12 MKL_NUM_THREADS=12 OPENBLAS_NUM_THREADS=12 NUMEXPR_NUM_THREADS=12
export PYTHONHASHSEED=0 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
cd "$CODE"
[[ "$(hostname -s)" == "node004" ]] || { echo "expected CPU node004" >&2; exit 21; }
"$PYTHON" -B -c 'from scripts.revision.hpc_compute_guard import assert_slurm_compute_context; print("slurm_compute_node=" + assert_slurm_compute_context(), flush=True)'
exec "$PYTHON" -B -u -m scripts.revision.stage2_pems_l1_validation_resample_file_worker \
  --service-manifest "$DATA/stage2_pems_l1_stage1_guided_service_py310_r1/service_manifest.json" \
  --service-binding "$DATA/stage2_pems_l1_stage1_guided_service_py310_r1/service_binding.json" \
  --scientific-requirements "$DATA/stage2_pems_l1_scientific_requirements_formal_20260913_r2/scientific_requirements.json" \
  --prediction-directory "$DATA/stage2_pems_l1_sample_lmmse_predictions_formal_20260912_r1" \
  --prediction-directory "$DATA/stage2_pems_l1_graph_signal_predictions_formal_20260913_r2" \
  --prediction-directory "$DATA/stage2_pems_l1_transformer_all_true_none_seed0_formal_20260923_r1" \
  --prediction-directory "$DATA/stage2_pems_l1_transformer_all_true_none_seed1_formal_20260930_baseline_extension" \
  --prediction-directory "$DATA/stage2_pems_l1_transformer_all_true_none_seed2_formal_20260930_baseline_extension" \
  --prediction-directory "$DATA/stage2_pems_l1_transformer_all_true_none_seed3_formal_20260930_baseline_extension" \
  --prediction-directory "$DATA/stage2_pems_l1_transformer_all_true_none_seed4_formal_20260930_baseline_extension" \
  --prediction-directory "$DATA/stage2_pems_l1_transformer_all_spectral_only_seed0_formal_20260923_r1" \
  --prediction-directory "$DATA/stage2_pems_l1_transformer_all_spectral_only_seed1_formal_20260930_baseline_extension" \
  --prediction-directory "$DATA/stage2_pems_l1_transformer_all_spectral_only_seed2_formal_20260930_baseline_extension" \
  --prediction-directory "$DATA/stage2_pems_l1_transformer_all_spectral_only_seed3_formal_20260930_baseline_extension" \
  --prediction-directory "$DATA/stage2_pems_l1_transformer_all_spectral_only_seed4_formal_20260930_baseline_extension" \
  --prediction-directory "$DATA/stage2_pems_l1_transformer_all_train_only_graph_support_seed0_formal_20260929_r3" \
  --prediction-directory "$DATA/stage2_pems_l1_transformer_all_train_only_graph_support_seed1_formal_20260929_r3" \
  --prediction-directory "$DATA/stage2_pems_l1_transformer_all_train_only_graph_support_seed2_formal_20260930_extension" \
  --prediction-directory "$DATA/stage2_pems_l1_transformer_all_train_only_graph_support_seed3_formal_20260930_extension" \
  --prediction-directory "$DATA/stage2_pems_l1_transformer_all_train_only_graph_support_seed4_formal_20260930_extension" \
  --output-directory "$OUTPUT" --process-memory-limit-bytes 171798691840 --run
