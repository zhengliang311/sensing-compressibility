#!/usr/bin/env bash
#SBATCH --job-name=s2-pems-gs-r2
#SBATCH --partition=gpu
#SBATCH --nodelist=node007
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=12
#SBATCH --mem=32G
#SBATCH --gres=gpu:1
#SBATCH --array=0-1%2
#SBATCH --time=2-00:00:00
#SBATCH --no-requeue
#SBATCH --output=/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/logs/s2_pems_gs_r2_%A_%a.out
#SBATCH --error=/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/logs/s2_pems_gs_r2_%A_%a.err

set -euo pipefail

readonly ROOT=/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2
readonly MANIFEST="$ROOT/code_snapshots/stage2_pems_l1_transformer_graph_recovery_20260927_r2/configs/stage2_pems_l1_transformer_graph_recovery_20260927_r2.json"
readonly MANIFEST_SHA256=a876d54812608d5f6849fd9805f9314de7b7e5eb05ec2ec461d50f7e4877fbfd
readonly PYTHON=/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python
readonly WORKER="$ROOT/code_snapshots/stage2_pems_l1_transformer_graph_restore_diagnostic_20260924_r1/scripts/revision/stage2_train_only_transformer_file_worker.py"
readonly WORKER_SHA256=075735aabf8fe73bb28bac833ed3c3aa1ad4565a4e1c4a25a701ae9a720bc0db
readonly TRAINING="$ROOT/data/stage2_pems_l1_raw_boundary_v1/training_graph_input"
readonly VALIDATION="$ROOT/data/stage2_pems_l1_raw_boundary_v1/validation_visible"
readonly GUIDANCE_ROOT="$ROOT/data/stage2_train_only_guidance_pems_l1_deployment_dense_audit_r3"
readonly SERVICE_BINDING="$ROOT/data/stage2_pems_l1_stage1_guided_service_py310_r1/service_binding.json"

: "${SLURM_ARRAY_TASK_ID:?Slurm array task ID is required}"
[[ "$(hostname -s)" == "node007" ]] || { echo "expected node007" >&2; exit 20; }
printf '%s  %s\n' "$MANIFEST_SHA256" "$MANIFEST" | sha256sum --check --strict -
printf '%s  %s\n' "$WORKER_SHA256" "$WORKER" | sha256sum --check --strict -

export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1
export PYTHONHASHSEED=0
export PYTHONUNBUFFERED=1
export PYTHONDONTWRITEBYTECODE=1

"$PYTHON" -B -c '
import os, torch
visible = os.environ.get("CUDA_VISIBLE_DEVICES", "")
count = torch.cuda.device_count()
if not visible or count != 1:
    raise SystemExit(f"expected exactly one Slurm-visible GPU; CUDA_VISIBLE_DEVICES={visible!r}, count={count}")
print(f"logical_cuda_device=0 visible={visible} name={torch.cuda.get_device_name(0)}", flush=True)
'

case "$SLURM_ARRAY_TASK_ID" in
  0)
    readonly SEED=0
    readonly OUTPUT="$ROOT/data/stage2_pems_l1_transformer_all_train_only_graph_support_seed0_formal_20260927_r2"
    ;;
  1)
    readonly SEED=1
    readonly OUTPUT="$ROOT/data/stage2_pems_l1_transformer_all_train_only_graph_support_seed1_formal_20260927_r2"
    ;;
  *)
    echo "unsupported array index: $SLURM_ARRAY_TASK_ID" >&2
    exit 21
    ;;
esac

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
  --model-seed "$SEED" \
  --budget-mode all \
  --device-index 0 \
  --run
