"""Pure metadata handoff for the prepared retained-only neural namespace.

The caller supplies original release/config bytes and observed file identities.
Existing r3 source pins identify the original worker's full import closure;
neither those config claims nor this mapping establish scientific acceptance.
Only the three physically released files join the static neural candidate.
Production/input reviews remain false. No I/O, numerical import, hash
computation, GPU mount, namespace action or execution authority is supplied.
"""

from __future__ import annotations

import copy
import json
from pathlib import PurePosixPath
from typing import Any

R3_CODE_FILES = frozenset({
    "scripts/revision/stage2_actionable_node_bandwidth.py",
    "scripts/revision/stage2_retention_service_validation.py",
    "scripts/revision/stage2_stage1_guided_complete_ranking.py",
    "scripts/revision/stage2_train_only_sample_lmmse_file_worker.py",
    "scripts/revision/stage2_train_only_sample_lmmse_validation.py",
    "scripts/revision/stage2_train_only_transformer_file_worker.py",
    "scripts/revision/stage2_transformer_validation_contract.py",
    "scripts/revision/stage2_validation_curve_resample_bundle.py",
    "sensingcompress/__init__.py", "sensingcompress/nn/__init__.py",
    "sensingcompress/nn/causal_graph_temporal_transformer.py",
})
CODE_FILES = R3_CODE_FILES | frozenset(f"scripts/revision/{name}" for name in (
    "stage2_pems_l1_transformer_retained_namespace_worker_20261009.py",
    "stage2_pems_l1_frozen_transformer_20261008.py",
    "stage2_pems_l1_future_retained_file_input_20261008.py",
    "stage2_pems_l1_frozen_retained_input_20261008.py", "hpc_compute_guard.py",
))
STATIC_INPUTS = {"/scope/decoder/coordinates.json": "coordinates", **{
    f"/scope/decoder/training/{name}.npy": "training_statistics" for name in
    ("train_impute_log1p", "train_center_log1p", "train_scale_log1p")},
    "/scope/decoder/model/inference.json": "frozen_inference_contract",
    "/scope/decoder/graph/spectral_node_features.npy": "spectral_node_features", **{
    f"/scope/decoder/model/seed{seed}.checkpoint.pt": "accepted_checkpoint" for seed in range(5)},
}
GRAPH_INPUT = {"/scope/decoder/graph/graph_support.npz": "graph_support"}
RETAINED_INPUTS = {f"/scope/decoder/retained/{name}": name for name in
                   ("selected_flow.npy", "selected_observation_mask.npy", "timestamps_us.npy")}
IDENTITY_FIELDS = {"role", "source_path", "virtual_path", "byte_count", "sha256", "device", "inode"}
RUNTIME_ROOT = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310"
R3_ID = "stage2_pems_l1_transformer_graph_bmm_20260929_r3"
WORKER_RELATIVE = "scripts/revision/stage2_train_only_transformer_file_worker.py"
DECODER_IDS = ("true_none", "spectral_only", "train_only_graph_support")


class RetainedHandoffError(ValueError):
    """Supplied metadata differs from the fixed neural retained closure."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RetainedHandoffError(message)


def _absolute(value: object) -> str:
    _require(type(value) is str and PurePosixPath(value).is_absolute()
             and ".." not in PurePosixPath(value).parts, "explicit absolute file path is required")
    return value


def _digest(value: object) -> bool:
    return type(value) is str and len(value) == 64 and all(char in "0123456789abcdef" for char in value)


def _identity(record: object) -> tuple[str, str]:
    _require(type(record) is dict and set(record) == IDENTITY_FIELDS, "existing FileIdentity fields differ")
    _require(type(record["byte_count"]) is int and record["byte_count"] > 0
             and type(record["device"]) is int and type(record["inode"]) is int
             and _digest(record["sha256"]), "observed FileIdentity is incomplete")
    return _absolute(record["source_path"]), _absolute(record["virtual_path"])


def _supplied_json(body: object, label: str) -> dict[str, Any]:
    _require(type(body) is bytes, f"original immutable {label} bytes are required")
    try:
        value = json.loads(body)
    except (ValueError, UnicodeDecodeError) as exc:
        raise RetainedHandoffError(f"original {label} JSON differs") from exc
    _require(type(value) is dict, f"original {label} must be a JSON object")
    return value


def _r3_config(body: bytes) -> dict[str, Any]:
    config = _supplied_json(body, "r3 source config")
    _require(config.get("schema") == "stage2_pems_l1_transformer_graph_bmm_source_config_v1"
             and config.get("attempt_id") == R3_ID
             and config.get("snapshot_relative") == f"code_snapshots/{R3_ID}", "original r3 source scope differs")
    code = config.get("code")
    _require(type(code) is dict and code.get("entrypoint") == code.get("worker") == WORKER_RELATIVE,
             "original r3 worker interface differs")
    files = code.get("files")
    _require(type(files) is dict and set(files) == R3_CODE_FILES and all(_digest(pin) for pin in files.values()),
             "original eleven-path r3 code closure differs")
    runtime = config.get("runtime")
    _require(config.get("python") == RUNTIME_ROOT + "/bin/python"
             and type(runtime) is dict and set(runtime) == {"torch", "cuda", "weights_only"}
             and runtime["torch"] == "2.5.1+cu121" and runtime["cuda"] == "12.1"
             and runtime["weights_only"] is True,
             "original r3 runtime binding differs")
    return config


def build_post_release_decoder_candidate(
    release_result: dict[str, Any],
    original_inventory_bytes: bytes,
    observed_retained_file_identities: list[dict[str, Any]],
    decoder_static_candidate: dict[str, Any],
    original_r3_source_config_bytes: bytes,
) -> dict[str, Any]:
    """Map supplied metadata only; final actual production review remains required."""
    config = _r3_config(original_r3_source_config_bytes)
    _require(type(release_result) is dict and set(release_result) == {"status", "retained_directory"}
             and release_result["status"] == "RELEASED_NOT_REVIEWED", "original release result is required")
    directory = _absolute(release_result["retained_directory"])
    inventory = _supplied_json(original_inventory_bytes, "retained inventory")
    _require(inventory.get("status") == "RETAINED_INPUT_FILES_PUBLISHED_NOT_REVIEWED"
             and inventory.get("inventory_published_last") is True, "original publisher inventory is incomplete")
    k, prefix, time_count = inventory.get("k"), inventory.get("selected_node_indices"), inventory.get("time_count")
    _require(type(k) is int and 0 < k < 935 and type(prefix) is list and len(prefix) == k
             and all(type(value) is int and 0 <= value < 935 for value in prefix)
             and len(set(prefix)) == k, "original retained k/prefix differs")
    _require(type(time_count) is int and time_count > 0, "original retained time count differs")
    expected = {"selected_flow.npy": ([time_count, k], "<f8"),
                "selected_observation_mask.npy": ([time_count, k], "|b1"), "timestamps_us.npy": ([time_count], "<i8")}
    records = inventory.get("files")
    _require(type(records) is list and len(records) == 3 and all(type(record) is dict for record in records),
             "three original inventory records are required")
    originals: dict[str, Any] = {}
    for record in records:
        name = record.get("path")
        _require(type(name) is str and name in expected and name not in originals
                 and set(record) == {"path", "shape", "dtype", "bytes"}, "original retained names/fields differ")
        shape, dtype = expected[name]
        _require(type(record["shape"]) is list and all(type(value) is int for value in record["shape"])
                 and record["shape"] == shape and record["dtype"] == dtype
                 and type(record["bytes"]) is int and record["bytes"] > 0, "original retained shape/dtype/bytes differ")
        originals[name] = record
    _require(type(observed_retained_file_identities) is list and len(observed_retained_file_identities) == 3,
             "three observed retained identities are required")
    observed: dict[str, Any] = {}
    for record in observed_retained_file_identities:
        source, virtual = _identity(record)
        _require(record["role"] == "retained_input" and virtual in RETAINED_INPUTS and virtual not in observed,
                 "observed retained role/virtual mapping differs")
        name = RETAINED_INPUTS[virtual]
        _require(source == str(PurePosixPath(directory) / name) and record["byte_count"] == originals[name]["bytes"],
                 "observed identity differs from released directory/name/bytes")
        observed[virtual] = record
    _require(type(decoder_static_candidate) is dict and decoder_static_candidate.get("decoder_id") in DECODER_IDS,
             "supplied static neural candidate is required")
    decoder = decoder_static_candidate["decoder_id"]
    expected_inputs = {**STATIC_INPUTS, **(GRAPH_INPUT if decoder == "train_only_graph_support" else {})}
    files = decoder_static_candidate.get("files")
    _require(type(files) is list and bool(files), "static file closure is missing")
    code, inputs, runtime, occupied = set(), {}, {}, set()
    for record in files:
        _source, virtual = _identity(record)
        _require(virtual not in occupied, "duplicate static virtual path")
        occupied.add(virtual)
        role = record["role"]
        if role == "code":
            relative = virtual.removeprefix("/scope/code/")
            _require(relative in CODE_FILES and virtual == f"/scope/code/{relative}", "fixed sixteen-path code closure differs")
            if relative in R3_CODE_FILES:
                _require(record["sha256"] == config["code"]["files"][relative], "supplied original r3 source pin differs")
            code.add(relative)
        elif role == "runtime":
            _require(not any(PurePosixPath(virtual).is_relative_to(path) for path in
                            ("/scope/code", "/scope/decoder", "/scope/output", "/proc")), "runtime overlaps scientific scope")
            runtime[virtual] = record
        else:
            _require(expected_inputs.get(virtual) == role, "static neural input differs or contains a retained placeholder")
            inputs[virtual] = role
    _require(code == CODE_FILES and inputs == expected_inputs and bool(runtime),
             "complete sixteen-code/static-neural/explicit-runtime closure is required")
    python = decoder_static_candidate.get("python_virtual_path")
    _require(type(python) is str and python in runtime and runtime[python]["source_path"] == RUNTIME_ROOT + "/bin/python"
             and decoder_static_candidate.get("runtime_source_root") == RUNTIME_ROOT, "fixed dedicated executable is required")
    _require(all(type(decoder_static_candidate.get(name)) is str and bool(decoder_static_candidate[name])
                 for name in ("runtime_python_version", "runtime_numpy_version")), "explicit direct runtime versions are required")
    _require(decoder_static_candidate.get("runtime_torch_version") == config["runtime"]["torch"]
             and decoder_static_candidate.get("runtime_cuda_version") == config["runtime"]["cuda"]
             and decoder_static_candidate.get("runtime_weights_only") is True, "supplied original Torch/CUDA binding differs")
    candidate = copy.deepcopy(decoder_static_candidate)
    candidate["files"].extend(copy.deepcopy(observed_retained_file_identities))
    candidate["reviewed_for_transformer_production"] = False
    candidate["input_file_closure_reviewed"] = False
    return {"candidate": candidate, "original_inventory_bytes": original_inventory_bytes,
            "original_r3_source_config_bytes": original_r3_source_config_bytes,
            "original_release_result": copy.deepcopy(release_result),
            "preparation_record": {"state": "PREPARATION_ONLY", "scientific_execution_authorized": False,
                                   "retained_file_count": 3, "runtime_observation_performed": False,
                                   "gpu_device_runtime_mounts_provided": False, "allocation_root_authority_provided": False,
                                   "remaining_review": "Final independent review must compare original release inventory, frozen coordinate/settings/checkpoint content and actual model/source/runtime/GPU binding; assigned-device mounts and administrator allocation authority remain unprovided."}}
