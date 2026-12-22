#!/usr/bin/env bash
#SBATCH --job-name=s2-pems-gs-seeds234
#SBATCH --partition=gpu
#SBATCH --nodelist=node007
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=12
#SBATCH --mem=32G
#SBATCH --gres=gpu:1
#SBATCH --array=0-2%2
#SBATCH --time=2-00:00:00
#SBATCH --no-requeue
#SBATCH --output=/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/logs/s2_pems_gs_seeds234_%A_%a.out
#SBATCH --error=/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/logs/s2_pems_gs_seeds234_%A_%a.err

set -euo pipefail
readonly ROOT=/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2
readonly BATCH="$ROOT/code_snapshots/stage2_pems_l1_transformer_graph_seed_extension_20260930"
readonly MANIFEST="$BATCH/configs/stage2_pems_l1_transformer_graph_seed_extension_20260930.json"
readonly MANIFEST_SHA256=32cd2ab9043e19f201dfe457251898d1bb9492d6b6388d33421de43ae69c086f
readonly PYTHON=/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python
readonly WORKER="$ROOT/code_snapshots/stage2_pems_l1_transformer_graph_bmm_20260929_r3/scripts/revision/stage2_train_only_transformer_file_worker.py"
readonly WORKER_SHA256=075735aabf8fe73bb28bac833ed3c3aa1ad4565a4e1c4a25a701ae9a720bc0db
readonly GUARD="$BATCH/scripts/revision/hpc_compute_guard.py"
readonly GUARD_SHA256=dc1156abc0d37deae3a570a960a000b54a189998d6014a3fca474800ba8f5ba2
readonly TRAINING="$ROOT/data/stage2_pems_l1_raw_boundary_v1/training_graph_input"
readonly VALIDATION="$ROOT/data/stage2_pems_l1_raw_boundary_v1/validation_visible"
readonly GUIDANCE_ROOT="$ROOT/data/stage2_train_only_guidance_pems_l1_deployment_dense_audit_r3"
readonly SERVICE_BINDING="$ROOT/data/stage2_pems_l1_stage1_guided_service_py310_r1/service_binding.json"

: "${SLURM_ARRAY_TASK_ID:?Slurm array task ID is required}"
[[ "$(hostname -s)" == "node007" ]] || { echo "expected node007" >&2; exit 20; }
printf '%s  %s\n' "$MANIFEST_SHA256" "$MANIFEST" | sha256sum --check --strict -
printf '%s  %s\n' "$WORKER_SHA256" "$WORKER" | sha256sum --check --strict -
printf '%s  %s\n' "$GUARD_SHA256" "$GUARD" | sha256sum --check --strict -
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export PYTHONHASHSEED=0 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

"$PYTHON" -B -c 'import sys; sys.path.insert(0, sys.argv[1]); from hpc_compute_guard import assert_slurm_compute_context; print("slurm_compute_node=" + assert_slurm_compute_context(), flush=True)' "$BATCH/scripts/revision"
"$PYTHON" -B -c '
import os, torch
visible = os.environ.get("CUDA_VISIBLE_DEVICES", "")
if not visible or torch.cuda.device_count() != 1:
    raise SystemExit("expected exactly one Slurm-visible GPU")
print(f"logical_cuda_device=0 visible={visible} name={torch.cuda.get_device_name(0)}", flush=True)
'
case "$SLURM_ARRAY_TASK_ID" in
  0) readonly SEED=2 ;;
  1) readonly SEED=3 ;;
  2) readonly SEED=4 ;;
  *) echo "unsupported array index: $SLURM_ARRAY_TASK_ID" >&2; exit 21 ;;
esac
readonly OUTPUT="$ROOT/data/stage2_pems_l1_transformer_all_train_only_graph_support_seed${SEED}_formal_20260930_extension"
[[ ! -e "$OUTPUT" ]] || { echo "output already exists: $OUTPUT" >&2; exit 22; }
cd "$ROOT"
exec "$PYTHON" -B -u "$WORKER" \
  --training-graph-input "$TRAINING" \
  --validation-visible "$VALIDATION" \
  --guidance-npz "$GUIDANCE_ROOT/guidance.npz" \
  --guidance-manifest "$GUIDANCE_ROOT/manifest.json" \
  --normalized-laplacian "$GUIDANCE_ROOT/normalized_laplacian.npz" \
  --service-binding "$SERVICE_BINDING" \
  --output-directory "$OUTPUT" \
  --decoder-id train_only_graph_support \
  --model-seed "$SEED" --budget-mode all --device-index 0 --run
