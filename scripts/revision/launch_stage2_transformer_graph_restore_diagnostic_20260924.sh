#!/usr/bin/env bash
#SBATCH --job-name=s2-pems-grestore-d1
#SBATCH --partition=gpu
#SBATCH --nodelist=node007
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=12
#SBATCH --mem=32G
#SBATCH --gres=gpu:1
#SBATCH --time=06:00:00
#SBATCH --no-requeue
#SBATCH --output=/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/logs/s2_pems_grestore_d1_%j.out
#SBATCH --error=/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/logs/s2_pems_grestore_d1_%j.err

set -euo pipefail

readonly ROOT=/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2
readonly SNAPSHOT="$ROOT/code_snapshots/stage2_pems_l1_transformer_graph_restore_diagnostic_20260924_r1"
readonly CONFIG="$SNAPSHOT/configs/stage2_pems_l1_transformer_graph_restore_diagnostic_20260924.json"
readonly CONFIG_SHA256=af00461e4cc12315d657bc567c17ac78199c6a540767e44286688298a5ba4711
readonly PYTHON=/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python
readonly ENTRY="$SNAPSHOT/scripts/revision/stage2_transformer_graph_restore_diagnostic.py"
readonly TRAINING="$ROOT/data/stage2_pems_l1_raw_boundary_v1/training_graph_input"
readonly VALIDATION="$ROOT/data/stage2_pems_l1_raw_boundary_v1/validation_visible"
readonly GUIDANCE_ROOT="$ROOT/data/stage2_train_only_guidance_pems_l1_deployment_dense_audit_r3"
readonly SERVICE_BINDING="$ROOT/data/stage2_pems_l1_stage1_guided_service_py310_r1/service_binding.json"
readonly OUTPUT="$ROOT/data/stage2_pems_l1_transformer_graph_restore_diagnostic_seed0_k00019_20260924_r1"

[[ "$(hostname -s)" == "node007" ]] || { echo "expected node007" >&2; exit 20; }
[[ ! -e "$OUTPUT" ]] || { echo "diagnostic output already exists: $OUTPUT" >&2; exit 21; }
printf '%s  %s\n' "$CONFIG_SHA256" "$CONFIG" | sha256sum --check --strict -

export OMP_NUM_THREADS=1
export MKL_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1
export PYTHONHASHSEED=0
export PYTHONUNBUFFERED=1
export PYTHONDONTWRITEBYTECODE=1

"$PYTHON" -B - "$CONFIG" "$SNAPSHOT" <<'PY'
import hashlib
import inspect
import io
import json
import os
import pathlib
import sys

import torch

config = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
snapshot = pathlib.Path(sys.argv[2])

probe = io.BytesIO()
torch.save({"value": torch.arange(3)}, probe)
restored = torch.load(io.BytesIO(probe.getvalue()), map_location="cpu", weights_only=True)
runtime = {
    "torch": torch.__version__,
    "cuda": torch.version.cuda,
    "weights_only": bool(torch.equal(restored["value"], torch.arange(3))),
}
if runtime != config["runtime"]:
    raise SystemExit(f"runtime identity differs: {runtime!r}")

for relative, expected in config["code"]["files"].items():
    path = snapshot / relative
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise SystemExit(f"code identity differs: {relative}")

for name, value in config["inputs"].items():
    if not pathlib.Path(value).exists():
        raise SystemExit(f"input is missing: {name}")
for value, expected in config["input_identity_files"].items():
    path = pathlib.Path(value)
    if (
        not path.is_file()
        or path.stat().st_size != expected["size_bytes"]
        or hashlib.sha256(path.read_bytes()).hexdigest() != expected["sha256"]
    ):
        raise SystemExit(f"input identity differs: {value}")

visible = os.environ.get("CUDA_VISIBLE_DEVICES", "")
if not visible or torch.cuda.device_count() != 1:
    raise SystemExit(
        f"expected exactly one Slurm-visible GPU; CUDA_VISIBLE_DEVICES={visible!r}, "
        f"count={torch.cuda.device_count()}"
    )
print(
    f"logical_cuda_device=0 visible={visible} name={torch.cuda.get_device_name(0)}",
    flush=True,
)
PY

cd "$SNAPSHOT"
exec "$PYTHON" -B -u "$ENTRY" \
  --training-graph-input "$TRAINING" \
  --validation-visible "$VALIDATION" \
  --guidance-npz "$GUIDANCE_ROOT/guidance.npz" \
  --guidance-manifest "$GUIDANCE_ROOT/manifest.json" \
  --normalized-laplacian "$GUIDANCE_ROOT/normalized_laplacian.npz" \
  --service-binding "$SERVICE_BINDING" \
  --output-directory "$OUTPUT" \
  --device-index 0 \
  --run
