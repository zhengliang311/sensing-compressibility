#!/usr/bin/env bash
#SBATCH --job-name=s2-pems-tf-r1
#SBATCH --partition=gpu
#SBATCH --nodelist=node007
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=12
#SBATCH --mem=32G
#SBATCH --gres=gpu:1
#SBATCH --array=0-3%4
#SBATCH --time=2-00:00:00
#SBATCH --no-requeue
#SBATCH --output=/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/logs/s2_pems_tf_r1_%A_%a.out
#SBATCH --error=/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/logs/s2_pems_tf_r1_%A_%a.err

set -euo pipefail

readonly ROOT=/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2
readonly PYTHON=/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python
readonly WORKER="$ROOT/code_snapshots/stage2_formal_20260913_r3/scripts/revision/stage2_train_only_transformer_file_worker.py"
readonly WORKER_SHA256=d0b5315ab5e919926c73ecc8daefcf6adbc486c528ead451020b48bf204028a0
readonly TRAINING="$ROOT/data/stage2_pems_l1_raw_boundary_v1/training_graph_input"
readonly VALIDATION="$ROOT/data/stage2_pems_l1_raw_boundary_v1/validation_visible"
readonly GUIDANCE_ROOT="$ROOT/data/stage2_train_only_guidance_pems_l1_deployment_dense_audit_r3"
readonly SERVICE_BINDING="$ROOT/data/stage2_pems_l1_stage1_guided_service_py310_r1/service_binding.json"

: "${SLURM_ARRAY_TASK_ID:?Slurm array task ID is required}"
[[ "$(hostname -s)" == "node007" ]] || { echo "expected node007" >&2; exit 20; }
printf '%s  %s\n' "$WORKER_SHA256" "$WORKER" | sha256sum --check --strict -

export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1
export PYTHONHASHSEED=0
export PYTHONUNBUFFERED=1
export PYTHONDONTWRITEBYTECODE=1

"$PYTHON" -B -c '
import os, sys, torch
visible = os.environ.get("CUDA_VISIBLE_DEVICES", "")
count = torch.cuda.device_count()
if not visible or count != 1:
    raise SystemExit(f"expected exactly one Slurm-visible GPU; CUDA_VISIBLE_DEVICES={visible!r}, count={count}")
print(f"logical_cuda_device=0 visible={visible} name={torch.cuda.get_device_name(0)}", flush=True)
'

reuse=()
case "$SLURM_ARRAY_TASK_ID" in
  0)
    readonly DECODER=true_none
    readonly SEED=0
    readonly OUTPUT="$ROOT/data/stage2_pems_l1_transformer_all_true_none_seed0_formal_20260923_r1"
    reuse=(--reuse-from-coarse-directory "$ROOT/data/stage2_pems_l1_transformer_coarse_q_true_none_seed0_formal_20260913_r1")
    ;;
  1)
    readonly DECODER=spectral_only
    readonly SEED=0
    readonly OUTPUT="$ROOT/data/stage2_pems_l1_transformer_all_spectral_only_seed0_formal_20260923_r1"
    reuse=(--reuse-from-coarse-directory "$ROOT/data/stage2_pems_l1_transformer_coarse_q_spectral_only_seed0_formal_20260913_r1")
    ;;
  2)
    readonly DECODER=train_only_graph_support
    readonly SEED=0
    readonly OUTPUT="$ROOT/data/stage2_pems_l1_transformer_all_train_only_graph_support_seed0_formal_20260923_r1"
    ;;
  3)
    readonly DECODER=train_only_graph_support
    readonly SEED=1
    readonly OUTPUT="$ROOT/data/stage2_pems_l1_transformer_all_train_only_graph_support_seed1_formal_20260923_r1"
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
  --decoder-id "$DECODER" \
  --model-seed "$SEED" \
  --budget-mode all \
  --device-index 0 \
  "${reuse[@]}" \
  --run
