"""Pure post-release candidate mapping for the fixed retained-only LMMSE entry.

Caller-supplied observations must come from the actual completed release; this
constructor neither observes files nor proves child completion. It preserves
the original inventory bytes and static binding, joins only three observed
retained FileIdentity records, and leaves production/input reviews false.
The static coordinate file is only an identity: final independent review must
compare its small JSON content with the inventory k/prefix/time axis. Actual
sequential execution remains separate. No array, filesystem, hash, runtime,
namespace or scientific action occurs.
"""

from __future__ import annotations

import copy
import json
from pathlib import PurePosixPath
from typing import Any

CODE_FILES = frozenset({
    "stage2_pems_l1_lmmse_retained_namespace_worker_20261008.py", "stage2_pems_l1_frozen_lmmse_20261008.py",
    "stage2_sample_lmmse_fitted_state_20261008.py", "stage2_pems_l1_future_retained_file_input_20261008.py",
    "stage2_pems_l1_frozen_retained_input_20261008.py", "stage2_train_only_sample_lmmse_validation.py", "hpc_compute_guard.py",
})
STATIC_INPUTS = {"/scope/decoder/coordinates.json": "coordinates", **{
    f"/scope/decoder/training/{name}.npy": "training_statistics" for name in
    ("train_impute_log1p", "train_center_log1p", "train_scale_log1p")}, **{
    f"/scope/decoder/model/fitted_state.{suffix}": "fitted_state" for suffix in ("json", "npz")},
}
RETAINED_INPUTS = {f"/scope/decoder/retained/{name}": name for name in
                   ("selected_flow.npy", "selected_observation_mask.npy", "timestamps_us.npy")}
IDENTITY_FIELDS = {"role", "source_path", "virtual_path", "byte_count", "sha256", "device", "inode"}
RUNTIME_ROOT = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310"


class RetainedHandoffError(ValueError):
    """Supplied post-release metadata does not map to the fixed decoder closure."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RetainedHandoffError(message)


def _absolute(value: object) -> str:
    _require(type(value) is str and PurePosixPath(value).is_absolute()
             and ".." not in PurePosixPath(value).parts, "explicit absolute file path is required")
    return value


def _identity(record: object) -> tuple[str, str]:
    _require(type(record) is dict and set(record) == IDENTITY_FIELDS, "existing FileIdentity fields differ")
    _require(type(record["byte_count"]) is int and record["byte_count"] > 0
             and type(record["device"]) is int and type(record["inode"]) is int
             and type(record["sha256"]) is str and len(record["sha256"]) == 64
             and all(char in "0123456789abcdef" for char in record["sha256"]), "observed FileIdentity is incomplete")
    return _absolute(record["source_path"]), _absolute(record["virtual_path"])


def build_post_release_decoder_candidate(
    release_result: dict[str, Any],
    original_inventory_bytes: bytes,
    observed_retained_file_identities: list[dict[str, Any]],
    decoder_static_candidate: dict[str, Any],
) -> dict[str, Any]:
    """Join supplied actual output identities, without producing final review."""
    _require(type(release_result) is dict and set(release_result) == {"status", "retained_directory"}
             and release_result["status"] == "RELEASED_NOT_REVIEWED", "original release result is required")
    directory = _absolute(release_result["retained_directory"])
    _require(type(original_inventory_bytes) is bytes, "original inventory bytes are required")
    try:
        inventory = json.loads(original_inventory_bytes)
    except (ValueError, UnicodeDecodeError) as exc:
        raise RetainedHandoffError("original retained inventory JSON differs") from exc
    _require(type(inventory) is dict and inventory.get("status") == "RETAINED_INPUT_FILES_PUBLISHED_NOT_REVIEWED"
             and inventory.get("inventory_published_last") is True, "original completed publisher inventory is required")
    k, prefix, time_count = inventory.get("k"), inventory.get("selected_node_indices"), inventory.get("time_count")
    _require(type(k) is int and 0 < k < 935 and type(prefix) is list and len(prefix) == k
             and all(type(value) is int and 0 <= value < 935 for value in prefix)
             and len(set(prefix)) == k, "original retained k/prefix differs")
    _require(type(time_count) is int and time_count > 0, "original retained time count differs")
    expected = {"selected_flow.npy": ([time_count, k], "<f8"),
                "selected_observation_mask.npy": ([time_count, k], "|b1"), "timestamps_us.npy": ([time_count], "<i8")}
    records = inventory.get("files")
    _require(type(records) is list and len(records) == 3 and all(type(record) is dict for record in records), "three original inventory records are required")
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
                 "observed identity differs from the released directory/name/bytes")
        observed[virtual] = record
    _require(type(decoder_static_candidate) is dict, "supplied static decoder candidate is required")
    static_files = decoder_static_candidate.get("files")
    _require(type(static_files) is list and bool(static_files), "static file closure is missing")
    code, static_inputs, runtime, occupied = set(), {}, {}, set()
    for record in static_files:
        _source, virtual = _identity(record)
        _require(virtual not in occupied, "duplicate static virtual path")
        occupied.add(virtual)
        role = record["role"]
        if role == "code":
            name = PurePosixPath(virtual).name
            _require(name in CODE_FILES and virtual == f"/scope/code/scripts/revision/{name}", "fixed seven-code static closure differs")
            code.add(name)
        elif role == "runtime":
            _require(not any(PurePosixPath(virtual).is_relative_to(path) for path in
                            ("/scope/code", "/scope/decoder", "/scope/output", "/proc")), "runtime overlaps decoder scope")
            runtime[virtual] = record
        else:
            _require(STATIC_INPUTS.get(virtual) == role, "static input differs or contains a retained placeholder")
            static_inputs[virtual] = role
    _require(code == CODE_FILES and static_inputs == STATIC_INPUTS and bool(runtime), "complete seven-code/six-input/explicit-runtime static closure is required")
    python = decoder_static_candidate.get("python_virtual_path")
    _require(type(python) is str and python in runtime and runtime[python]["source_path"] == RUNTIME_ROOT + "/bin/python"
             and decoder_static_candidate.get("runtime_source_root") == RUNTIME_ROOT, "fixed dedicated runtime executable is required")
    _require(all(type(decoder_static_candidate.get(name)) is str and bool(decoder_static_candidate[name])
                 for name in ("runtime_python_version", "runtime_numpy_version")), "explicit observed runtime versions are required")
    candidate = copy.deepcopy(decoder_static_candidate)
    candidate["files"].extend(copy.deepcopy(observed_retained_file_identities))
    candidate["reviewed_for_lmmse_production"] = False
    candidate["input_file_closure_reviewed"] = False
    return {"candidate": candidate, "original_inventory_bytes": original_inventory_bytes,
            "preparation_record": {"state": "PREPARATION_ONLY", "scientific_execution_authorized": False,
                                   "retained_file_count": 3,
                                   "remaining_review": "Final independent review must compare original inventory with the small frozen coordinate JSON."}}
