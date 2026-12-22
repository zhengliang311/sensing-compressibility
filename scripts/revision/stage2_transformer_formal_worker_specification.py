"""Fail-closed specification for a formal Stage 2 Transformer worker.

The module binds a fully verified validation plan to explicit temporal,
masking, optimization, determinism, architecture, and output semantics.  It is
deliberately not a trainer or launcher: importing it or invoking its default
CLI cannot initialize PyTorch, read a request, write a file, or start science.

Several choices were not uniquely fixed by the research plan (for example,
concurrent reconstruction versus forecasting, boundary context, AdamW beta
values, and the concrete architecture).  They therefore have no defaults and
must be supplied as explicit materialization objects.  A missing or internally
inconsistent choice fails closed.
"""

from __future__ import annotations

import argparse
import builtins
import hashlib
import json
import math
import os
import re
import stat
import sys
import types
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np

SPECIFICATION_SCHEMA = "stage2_transformer_formal_worker_specification_v3"
TRAINING_TRAJECTORY_RECEIPT_SCHEMA = "stage2_transformer_training_trajectory_receipt_v2"
CHECKPOINT_SELECTION_RECEIPT_SCHEMA = "stage2_transformer_checkpoint_selection_receipt_v2"
INFERENCE_PROVENANCE_RECEIPT_SCHEMA = "stage2_transformer_inference_provenance_receipt_v2"
TRAINING_BATCH_EXECUTION_RECORD_SCHEMA = "stage2_transformer_training_batch_execution_record_v1"
EXECUTION_RECEIPT_SET_SCHEMA = "stage2_transformer_execution_receipt_set_v3"
LOCAL_DEFAULT_SCHEMA = "stage2_transformer_formal_worker_specification_local_default_v3"
DECODER_COORDINATE_SOURCE_PATH = Path("scripts/revision/stage2_decoder_run_coordinate_contract.py")

EXPECTED_UPSTREAM_SHA256 = {
    "complete_ranking_source": "3227c0732aa94139c8f9913142e813381929f9ac9bad028819eb1ed568178b1d",
    "retention_service_source": "6941c6dfd0a3a200fe63d8c3736c9cae942394c10faf2b37be32b71325954c68",
    "transformer_validation_contract_source": (
        "a5ee7b23cc8cc6d3246395dab48afcc8047c64d5a7647faf71268584765fc98e"
    ),
    "validation_resample_bundle_source": (
        "f6750d102d2f00c10b0ef674ba71e05d0c4b999ae5a4c37aeba006bfffc302bc"
    ),
}

_REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
_MAX_FROZEN_SOURCE_BYTES = 8 * 2**20
_UPSTREAM_PATHS = {
    "complete_ranking_source": Path("scripts/revision/stage2_stage1_guided_complete_ranking.py"),
    "retention_service_source": Path("scripts/revision/stage2_retention_service_validation.py"),
    "transformer_validation_contract_source": Path(
        "scripts/revision/stage2_transformer_validation_contract.py"
    ),
    "validation_resample_bundle_source": Path(
        "scripts/revision/stage2_validation_curve_resample_bundle.py"
    ),
}


def _stable_frozen_source_bytes(relative_path: Path, expected_sha256: str) -> bytes:
    """Read one regular source exactly once and reject link/replacement races."""

    path = _REPOSITORY_ROOT / relative_path
    if path.is_symlink():
        raise RuntimeError(f"frozen source is a symbolic link: {relative_path.as_posix()}")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:  # pragma: no cover - platform/permission dependent
        raise RuntimeError(f"cannot open frozen source: {relative_path.as_posix()}") from exc
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size > _MAX_FROZEN_SOURCE_BYTES:
            raise RuntimeError(f"frozen source is not an admissible file: {relative_path}")
        chunks: list[bytes] = []
        remaining = before.st_size
        while remaining:
            chunk = os.read(descriptor, min(1024 * 1024, remaining))
            if not chunk:
                raise RuntimeError(f"short read from frozen source: {relative_path}")
            chunks.append(chunk)
            remaining -= len(chunk)
        if os.read(descriptor, 1):
            raise RuntimeError(f"frozen source grew during read: {relative_path}")
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    path_after = os.stat(path, follow_symlinks=False)
    identity_fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns")
    if any(getattr(before, key) != getattr(after, key) for key in identity_fields) or any(
        getattr(after, key) != getattr(path_after, key) for key in identity_fields
    ):
        raise RuntimeError(f"frozen source changed during stable read: {relative_path}")
    payload = b"".join(chunks)
    if hashlib.sha256(payload).hexdigest() != expected_sha256:
        raise RuntimeError(f"frozen source identity differs: {relative_path.as_posix()}")
    return payload


def _load_frozen_module(
    *,
    logical_name: str,
    relative_path: Path,
    expected_sha256: str,
    revision_dependencies: Mapping[str, types.ModuleType],
) -> types.ModuleType:
    """Execute authenticated source with project imports resolved to trusted modules."""

    payload = _stable_frozen_source_bytes(relative_path, expected_sha256)
    module_name = f"_s2fw_{logical_name}_{expected_sha256[:16]}"
    module = types.ModuleType(module_name)
    module.__file__ = str((_REPOSITORY_ROOT / relative_path).resolve())
    module.__package__ = "scripts.revision"
    revision_proxy = types.ModuleType("scripts.revision")
    for dependency_name, dependency in revision_dependencies.items():
        setattr(revision_proxy, dependency_name, dependency)
    original_import = builtins.__import__

    def frozen_import(
        name: str,
        globals_: Mapping[str, Any] | None = None,
        locals_: Mapping[str, Any] | None = None,
        fromlist: Sequence[str] = (),
        level: int = 0,
    ) -> Any:
        if name == "scripts.revision" and fromlist:
            missing = [item for item in fromlist if item not in revision_dependencies]
            if not missing:
                return revision_proxy
        dependency = revision_dependencies.get(name.rsplit(".", 1)[-1])
        if dependency is not None and name.startswith("scripts.revision."):
            return dependency
        return original_import(name, globals_, locals_, fromlist, level)

    frozen_builtins = dict(vars(builtins))
    frozen_builtins["__import__"] = frozen_import
    module.__dict__["__builtins__"] = frozen_builtins
    sys.modules[module_name] = module
    try:
        exec(compile(payload, module.__file__, "exec"), module.__dict__)
    except Exception:
        sys.modules.pop(module_name, None)
        raise
    return module


_TRUSTED_RANKING = _load_frozen_module(
    logical_name="ranking",
    relative_path=_UPSTREAM_PATHS["complete_ranking_source"],
    expected_sha256=EXPECTED_UPSTREAM_SHA256["complete_ranking_source"],
    revision_dependencies={},
)
_TRUSTED_SERVICE = _load_frozen_module(
    logical_name="service",
    relative_path=_UPSTREAM_PATHS["retention_service_source"],
    expected_sha256=EXPECTED_UPSTREAM_SHA256["retention_service_source"],
    revision_dependencies={"stage2_stage1_guided_complete_ranking": _TRUSTED_RANKING},
)
_TRUSTED_TRANSFORMER = _load_frozen_module(
    logical_name="transformer",
    relative_path=_UPSTREAM_PATHS["transformer_validation_contract_source"],
    expected_sha256=EXPECTED_UPSTREAM_SHA256["transformer_validation_contract_source"],
    revision_dependencies={
        "stage2_retention_service_validation": _TRUSTED_SERVICE,
        "stage2_stage1_guided_complete_ranking": _TRUSTED_RANKING,
    },
)
_TRUSTED_BUNDLE = _load_frozen_module(
    logical_name="bundle",
    relative_path=_UPSTREAM_PATHS["validation_resample_bundle_source"],
    expected_sha256=EXPECTED_UPSTREAM_SHA256["validation_resample_bundle_source"],
    revision_dependencies={},
)


def _load_authenticated_module_bytes(
    *,
    logical_name: str,
    source_bytes: bytes,
    source_path: Path,
    expected_sha256: str,
    revision_dependencies: Mapping[str, types.ModuleType],
) -> types.ModuleType:
    """Load caller-supplied source only after external and on-disk identity agreement."""

    expected = _sha256(expected_sha256, label=f"{logical_name} source identity")
    if type(source_bytes) is not bytes or hashlib.sha256(source_bytes).hexdigest() != expected:
        raise WorkerSpecificationError(f"{logical_name} source bytes differ from expectation")
    try:
        stable = _stable_frozen_source_bytes(source_path, expected)
    except RuntimeError as exc:
        raise WorkerSpecificationError(str(exc)) from exc
    if stable != source_bytes:
        raise WorkerSpecificationError(f"{logical_name} source changed before loading")
    module_name = f"_s2fw_external_{logical_name}_{expected[:16]}"
    module = types.ModuleType(module_name)
    module.__file__ = str((_REPOSITORY_ROOT / source_path).resolve())
    module.__package__ = "scripts.revision"
    revision_proxy = types.ModuleType("scripts.revision")
    for dependency_name, dependency in revision_dependencies.items():
        setattr(revision_proxy, dependency_name, dependency)
    original_import = builtins.__import__

    def frozen_import(
        name: str,
        globals_: Mapping[str, Any] | None = None,
        locals_: Mapping[str, Any] | None = None,
        fromlist: Sequence[str] = (),
        level: int = 0,
    ) -> Any:
        if name == "scripts.revision" and fromlist:
            if all(item in revision_dependencies for item in fromlist):
                return revision_proxy
        dependency = revision_dependencies.get(name.rsplit(".", 1)[-1])
        if dependency is not None and name.startswith("scripts.revision."):
            return dependency
        return original_import(name, globals_, locals_, fromlist, level)

    frozen_builtins = dict(vars(builtins))
    frozen_builtins["__import__"] = frozen_import
    module.__dict__["__builtins__"] = frozen_builtins
    sys.modules[module_name] = module
    try:
        exec(compile(source_bytes, module.__file__, "exec"), module.__dict__)
    except Exception:
        sys.modules.pop(module_name, None)
        raise
    return module


DECODER_IDS = _TRUSTED_TRANSFORMER.DECODER_IDS
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
PRIMARY_TRAINING_REGIME = "deployment_specific_one_model_per_decoder_seed_budget"
SECONDARY_TRAINING_REGIME = "multi_budget_one_model_per_decoder_seed"
SPLIT_SEMANTICS = "time_out_of_sample_validation_distinct_from_prediction_task"
GAP_POLICY = "split_at_non_nominal_step_no_window_crossing"
CORE_TARGET_SEMANTICS = "concurrent_state_reconstruction_on_later_time_blocks"
SECONDARY_TARGET_SEMANTICS = "causal_h_step_forecast"
CORE_ESTIMAND_TRACK = "core_v1_later_block_concurrent_reconstruction"
SECONDARY_ESTIMAND_TRACK = "v2_secondary_forecast_separate_curve_and_minimum_budget"
CONCURRENT_TARGET_POLICY = "same_tick_real_retained_measurements_only"
FORECAST_TARGET_POLICY = "no_target_tick_measurements"
CONCURRENT_HISTORY_CUTOFF = "through_target_tick_retained_measurements_only"
FORECAST_HISTORY_CUTOFF = "strictly_before_first_target_tick"
CONCURRENT_HORIZON_OPERATOR = "causal_sequence_each_target_sees_no_later_tick"
FORECAST_HORIZON_OPERATOR = "direct_multi_horizon_from_pre_target_context"
PREDICTION_SEMANTICS = _TRUSTED_BUNDLE.PREDICTION_SEMANTICS
CONCURRENT_TARGET_INPUT_RULE = (
    "for_each_target_j_use_exactly_history_steps_rows_ending_at_j_inclusive_"
    "within_segment_with_explicit_left_padding"
)
FORECAST_TARGET_INPUT_RULE = (
    "for_each_direct_horizon_block_use_exactly_history_steps_rows_ending_"
    "immediately_before_anchor_with_explicit_left_padding"
)

# This verifier is intentionally embedded and independently source-pinned.  It
# is loaded into a fresh private module only by the release-verification ABI;
# the nonexecuting specification never treats caller-provided verifier code as
# authority.  The literal source digest below is updated only after review.
EXECUTION_VERIFIER_IMPLEMENTATION_IDENTITY_SHA256 = (
    "278ce5ceb997377a91cf74dd238098408c337bada7a485dbb7ba32aa9c0745e0"
)
EXECUTION_VERIFIER_SOURCE_BYTES = b"""from __future__ import annotations

import hashlib
import json
import math
import re

SCHEMA = "stage2_transformer_execution_receipt_verifier_v3"
IMPLEMENTATION_IDENTITY_SHA256 = "278ce5ceb997377a91cf74dd238098408c337bada7a485dbb7ba32aa9c0745e0"
_SHA256_RE = re.compile(r"[0-9a-f]{64}\\Z")


class VerificationError(ValueError):
    pass


def _plain(value, path="$"):
    if value is None or type(value) in (str, bool, int):
        return
    if type(value) is float:
        if not math.isfinite(value):
            raise VerificationError(f"non-finite value at {path}")
        return
    if type(value) is list:
        for index, item in enumerate(value):
            _plain(item, f"{path}[{index}]")
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise VerificationError(f"non-string key at {path}")
            _plain(item, f"{path}.{key}")
        return
    raise VerificationError(f"non-plain JSON value at {path}")


def _canonical(value):
    _plain(value)
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                       allow_nan=False) + "\\n").encode("utf-8")


def _sha(value, label):
    if type(value) is not str or _SHA256_RE.fullmatch(value) is None:
        raise VerificationError(f"{label} is not a lowercase SHA-256")
    return value


def _receipt(record, schema):
    if type(record) is not dict or record.get("schema") != schema:
        raise VerificationError(f"{schema} receipt schema differs")
    claimed = _sha(record.get("receipt_identity_sha256"), f"{schema} receipt identity")
    basis = dict(record)
    del basis["receipt_identity_sha256"]
    if hashlib.sha256(_canonical(basis)).hexdigest() != claimed:
        raise VerificationError(f"{schema} receipt identity mismatch")


def verify_execution_receipt_manifest(
    manifest_bytes,
    *,
    expected_file_sha256,
    expected_receipt_set_identity_sha256,
    expected_implementation_identity_sha256,
    context,
):
    if type(manifest_bytes) is not bytes or not manifest_bytes:
        raise VerificationError("execution manifest must be nonempty immutable bytes")
    if hashlib.sha256(manifest_bytes).hexdigest() != _sha(
        expected_file_sha256, "execution manifest file identity"
    ):
        raise VerificationError("execution manifest file identity mismatch")
    if expected_implementation_identity_sha256 != IMPLEMENTATION_IDENTITY_SHA256:
        raise VerificationError("execution verifier implementation identity mismatch")
    try:
        manifest = json.loads(manifest_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise VerificationError("execution manifest is not canonical UTF-8 JSON") from exc
    if _canonical(manifest) != manifest_bytes:
        raise VerificationError("execution manifest is not canonical UTF-8 JSON with LF")
    required_root = {
        "checkpoint_selection",
        "execution_verifier_implementation_identity_sha256",
        "inference_provenance",
        "production_execution_attested",
        "receipt_set_identity_sha256",
        "release_authority",
        "schema",
        "training_trajectory",
        "validation_plan_identity_sha256",
    }
    if type(manifest) is not dict or set(manifest) != required_root:
        raise VerificationError("execution receipt-set schema differs")
    if manifest["schema"] != "stage2_transformer_execution_receipt_set_v3":
        raise VerificationError("execution receipt-set version differs")
    if (
        manifest["execution_verifier_implementation_identity_sha256"]
        != IMPLEMENTATION_IDENTITY_SHA256
    ):
        raise VerificationError("execution receipt-set verifier binding differs")
    if (
        manifest["production_execution_attested"] is not False
        or manifest["release_authority"] is not False
    ):
        raise VerificationError(
            "nonexecuting receipt set cannot claim execution or release authority"
        )
    claimed = _sha(manifest["receipt_set_identity_sha256"], "execution receipt-set identity")
    basis = dict(manifest)
    del basis["receipt_set_identity_sha256"]
    if hashlib.sha256(_canonical(basis)).hexdigest() != claimed:
        raise VerificationError("execution receipt-set identity mismatch")
    if claimed != _sha(expected_receipt_set_identity_sha256, "expected execution identity"):
        raise VerificationError("execution receipt set differs from independent content identity")
    trajectory = manifest["training_trajectory"]
    checkpoint = manifest["checkpoint_selection"]
    inference = manifest["inference_provenance"]
    _receipt(trajectory, "stage2_transformer_training_trajectory_receipt_v2")
    _receipt(checkpoint, "stage2_transformer_checkpoint_selection_receipt_v2")
    _receipt(inference, "stage2_transformer_inference_provenance_receipt_v2")
    if trajectory.get("production_training_execution_attested") is not False:
        raise VerificationError("reference trajectory cannot attest production training")
    if checkpoint.get("checkpoint_restoration_execution_attested") is not False:
        raise VerificationError("reference checkpoint receipt cannot attest restoration")
    if (
        inference.get("inference_execution_attested") is not False
        or inference.get("runtime_selected_input_consumption_attested") is not False
    ):
        raise VerificationError("reference inference receipt cannot attest runtime execution")
    required_context = {
        "best_checkpoint_file_record",
        "best_checkpoint_validation_prediction_record",
        "final_prediction_record",
        "run_identity_sha256",
        "selected_input_receipt_identity_sha256",
        "specification_identity_sha256",
        "v3_checkpoint_artifact_identity_sha256",
        "v3_prediction_artifact_identity_sha256",
        "validation_plan_identity_sha256",
    }
    if type(context) is not dict or set(context) != required_context:
        raise VerificationError("execution verification context differs from exact ABI")
    if manifest["validation_plan_identity_sha256"] != _sha(
        context["validation_plan_identity_sha256"], "expected validation-plan identity"
    ):
        raise VerificationError("execution receipt set differs from independent plan identity")
    if trajectory.get("specification_identity_sha256") != context["specification_identity_sha256"]:
        raise VerificationError("trajectory specification binding differs")
    if trajectory.get("run_identity_sha256") != context["run_identity_sha256"]:
        raise VerificationError("trajectory run binding differs")
    if trajectory.get("selected_input_receipt_identity_sha256") != context[
        "selected_input_receipt_identity_sha256"
    ]:
        raise VerificationError("trajectory selected-input binding differs")
    if checkpoint.get("training_trajectory_receipt_identity_sha256") != trajectory[
        "receipt_identity_sha256"
    ]:
        raise VerificationError("checkpoint trajectory binding differs")
    if checkpoint.get("v3_checkpoint_artifact_identity_sha256") != context[
        "v3_checkpoint_artifact_identity_sha256"
    ]:
        raise VerificationError("checkpoint v3 coordinate binding differs")
    if checkpoint.get("checkpoint_file") != context["best_checkpoint_file_record"]:
        raise VerificationError("best checkpoint file record differs")
    if checkpoint.get("best_validation_prediction") != context[
        "best_checkpoint_validation_prediction_record"
    ]:
        raise VerificationError("best-checkpoint validation prediction record differs")
    if inference.get("checkpoint_selection_receipt_identity_sha256") != checkpoint[
        "receipt_identity_sha256"
    ]:
        raise VerificationError("inference checkpoint-selection binding differs")
    if inference.get("v3_prediction_artifact_identity_sha256") != context[
        "v3_prediction_artifact_identity_sha256"
    ]:
        raise VerificationError("inference v3 coordinate binding differs")
    if inference.get("restored_checkpoint_file") != context["best_checkpoint_file_record"]:
        raise VerificationError("inference restored-checkpoint record differs")
    if inference.get("prediction") != context["final_prediction_record"]:
        raise VerificationError("inference full prediction record differs")
    if checkpoint["best_validation_prediction"].get("raw_bytes_sha256") != inference[
        "prediction"
    ].get("raw_bytes_sha256"):
        raise VerificationError("final prediction differs from best-checkpoint validation output")
    return manifest
"""
# Replaced with the exact SHA-256 of EXECUTION_VERIFIER_SOURCE_BYTES after the
# embedded verifier is edited; never derive an authority pin from caller input.
EXECUTION_VERIFIER_SOURCE_SHA256 = (
    "708db8408761a1236e4f3370bc3072fdd7722101e0326cffc35e71ea14a42e02"
)

DECODER_SEMANTICS = {
    "true_none": {
        "graph_message_passing": False,
        "spectral_projection_features": False,
        "semantic_role": "masked_temporal_transformer_without_spectral_or_graph_support",
    },
    "spectral_only": {
        "graph_message_passing": False,
        "spectral_projection_features": True,
        "semantic_role": "masked_temporal_transformer_with_frozen_spectral_features_only",
    },
    "train_only_graph_support": {
        "graph_message_passing": True,
        "spectral_projection_features": True,
        "semantic_role": ("masked_graph_temporal_transformer_with_training_only_graph_support"),
    },
}

DATA_VISIBILITY_CONTRACT = {
    "accessible_partitions": ["train", "validation"],
    "artificial_mask_fit_partition": "train_only",
    "checkpoint_feedback_partition": "validation_only",
    "forbidden_partitions": ["future_holdout", "test"],
    "normalization_fit_partition": "train_real_observations_only",
    "recursive_visibility_rule": (
        "all_direct_and_transitive_worker_reads_transforms_features_and_statistics_"
        "exclude_future_holdout_and_test"
    ),
    "service_requirement_or_ranking_adjustment_from_validation": False,
    "validation_role": "checkpoint_selection_early_stopping_and_validation_prediction_only",
}

MODEL_IO_CONTRACT = {
    "deployment_availability": (
        "complete_ranking_prefix_intersect_real_observation_mask_at_each_tick"
    ),
    "input_channels": [
        "training_normalized_measurement_or_zero_when_unavailable",
        "real_observation_mask",
        "deployment_retained_detector_mask",
        "frozen_time_features",
        "arm_specific_frozen_spectral_features",
    ],
    "natural_missing_values": "never_imputed_as_observed_and_never_scored",
    "retained_target_tick_measurements": (
        "visible_only_for_concurrent_reconstruction_when_real_observation_mask_is_true"
    ),
    "unretained_target_tick_measurements": "always_masked_from_model_input",
    "output": "all_nodes_original_units_before_retained_truth_substitution",
    "output_indexing": "exact_validation_time_by_complete_node_order",
}


class WorkerSpecificationError(ValueError):
    """The proposed formal worker semantics are absent or inconsistent."""


def _sha256(value: object, *, label: str) -> str:
    if type(value) is not str or SHA256_RE.fullmatch(value) is None:
        raise WorkerSpecificationError(f"{label} must be a lower-case SHA-256 digest")
    return value


def _load_execution_receipt_verifier(
    *,
    frozen_source_bytes: bytes,
    independently_expected_source_sha256: str,
    independently_expected_implementation_identity_sha256: str,
) -> types.ModuleType:
    """Load only the reviewed immutable verifier source into a fresh module."""

    source_sha = _sha256(
        independently_expected_source_sha256,
        label="independently expected execution-verifier source identity",
    )
    implementation_sha = _sha256(
        independently_expected_implementation_identity_sha256,
        label="independently expected execution-verifier implementation identity",
    )
    if (
        type(frozen_source_bytes) is not bytes
        or frozen_source_bytes != EXECUTION_VERIFIER_SOURCE_BYTES
        or hashlib.sha256(frozen_source_bytes).hexdigest() != EXECUTION_VERIFIER_SOURCE_SHA256
        or source_sha != EXECUTION_VERIFIER_SOURCE_SHA256
    ):
        raise WorkerSpecificationError(
            "execution-verifier source differs from the independently reviewed source"
        )
    if implementation_sha != EXECUTION_VERIFIER_IMPLEMENTATION_IDENTITY_SHA256:
        raise WorkerSpecificationError(
            "execution-verifier implementation identity differs from the reviewed ABI"
        )
    module = types.ModuleType(f"_s2fw_execution_verifier_{EXECUTION_VERIFIER_SOURCE_SHA256[:16]}")
    module.__file__ = "<immutable-stage2-execution-receipt-verifier>"
    # The source is immutable bytes and is compiled from that same authenticated
    # object, leaving no pathname lookup between identity verification and exec.
    exec(compile(frozen_source_bytes, module.__file__, "exec"), module.__dict__)
    if (
        getattr(module, "SCHEMA", None) != "stage2_transformer_execution_receipt_verifier_v3"
        or getattr(module, "IMPLEMENTATION_IDENTITY_SHA256", None)
        != EXECUTION_VERIFIER_IMPLEMENTATION_IDENTITY_SHA256
        or not callable(getattr(module, "verify_execution_receipt_manifest", None))
    ):
        raise WorkerSpecificationError("execution-verifier private ABI differs")
    return module


def _plain_float(value: object, *, label: str, positive: bool = False) -> float:
    if type(value) is not float or not math.isfinite(value):
        raise WorkerSpecificationError(f"{label} must be a finite plain float")
    if positive and value <= 0.0:
        raise WorkerSpecificationError(f"{label} must be positive")
    return value


def _positive_int(value: object, *, label: str) -> int:
    if type(value) is not int or value <= 0:
        raise WorkerSpecificationError(f"{label} must be a positive plain integer")
    return value


def _nonnegative_int(value: object, *, label: str) -> int:
    if type(value) is not int or value < 0:
        raise WorkerSpecificationError(f"{label} must be a non-negative plain integer")
    return value


def _plain(value: object) -> object:
    """Convert dataclass output to the strict JSON tree used by the project."""

    if value is None or type(value) in (str, bool, int, float):
        if type(value) is float and not math.isfinite(value):
            raise WorkerSpecificationError("non-finite materialization value")
        return value
    if type(value) is tuple:
        return [_plain(item) for item in value]
    if type(value) is list:
        return [_plain(item) for item in value]
    if type(value) is dict:
        if any(type(key) is not str for key in value):
            raise WorkerSpecificationError("materialization keys must be plain strings")
        return {key: _plain(item) for key, item in value.items()}
    raise WorkerSpecificationError(f"non-canonical materialization type: {type(value).__name__}")


def canonical_json_bytes(payload: Mapping[str, Any]) -> bytes:
    if type(payload) is not dict:
        raise WorkerSpecificationError("canonical payload must be a plain dictionary")
    plain = _plain(payload)
    assert type(plain) is dict
    return (
        json.dumps(
            plain, allow_nan=False, ensure_ascii=False, separators=(",", ":"), sort_keys=True
        )
        + "\n"
    ).encode("utf-8")


def canonical_sha256(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical_json_bytes(payload)).hexdigest()


def verify_frozen_upstreams() -> dict[str, str]:
    try:
        observed = {
            name: hashlib.sha256(
                _stable_frozen_source_bytes(path, EXPECTED_UPSTREAM_SHA256[name])
            ).hexdigest()
            for name, path in _UPSTREAM_PATHS.items()
        }
    except RuntimeError as exc:
        raise WorkerSpecificationError(str(exc)) from exc
    if observed != EXPECTED_UPSTREAM_SHA256:
        changed = sorted(
            name for name in observed if observed[name] != EXPECTED_UPSTREAM_SHA256[name]
        )
        raise WorkerSpecificationError(f"frozen upstream source identity mismatch: {changed}")
    if _TRUSTED_TRANSFORMER.DECODER_IDS != tuple(_TRUSTED_SERVICE.DECODER_CONTRACTS):
        raise WorkerSpecificationError("decoder order differs between frozen upstream contracts")
    if _TRUSTED_BUNDLE.PREDICTION_ARTIFACT_SCHEMA != "stage2_validation_prediction_artifact_v1":
        raise WorkerSpecificationError(
            "prediction artifact schema differs from the frozen interface"
        )
    return observed


@dataclass(frozen=True, slots=True)
class TemporalMaterialization:
    """Explicitly distinguishes temporal split semantics from the prediction task."""

    estimand_track: Literal[
        "core_v1_later_block_concurrent_reconstruction",
        "v2_secondary_forecast_separate_curve_and_minimum_budget",
    ]
    target_semantics: Literal[
        "concurrent_state_reconstruction_on_later_time_blocks",
        "causal_h_step_forecast",
    ]
    nominal_step: int
    expected_train_time_ticks_sha256: str
    expected_validation_time_axis_sha256: str
    time_feature_manifest_sha256: str
    split_semantics: str
    gap_policy: str
    boundary_context_policy: Literal[
        "require_full_contiguous_context",
        "left_pad_zero_normalized_mask_false",
    ]
    target_measurement_policy: str
    history_cutoff: str
    horizon_operator: str
    overlap_reduction: Literal[
        "minimum_lead_then_earliest_anchor",
        "float64_arithmetic_mean_then_float32",
    ]

    def __post_init__(self) -> None:
        _positive_int(self.nominal_step, label="nominal time step")
        _sha256(self.expected_train_time_ticks_sha256, label="training time-axis identity")
        _sha256(self.expected_validation_time_axis_sha256, label="validation time-axis identity")
        _sha256(self.time_feature_manifest_sha256, label="time-feature semantics identity")
        if self.split_semantics != SPLIT_SEMANTICS or self.gap_policy != GAP_POLICY:
            raise WorkerSpecificationError("split or gap semantics differ from the formal contract")
        if self.boundary_context_policy not in {
            "require_full_contiguous_context",
            "left_pad_zero_normalized_mask_false",
        }:
            raise WorkerSpecificationError(
                "boundary context policy must be explicitly materialized"
            )
        if self.overlap_reduction not in {
            "minimum_lead_then_earliest_anchor",
            "float64_arithmetic_mean_then_float32",
        }:
            raise WorkerSpecificationError("prediction overlap reduction is invalid")
        expected = {
            CORE_TARGET_SEMANTICS: (
                CONCURRENT_TARGET_POLICY,
                CONCURRENT_HISTORY_CUTOFF,
                CONCURRENT_HORIZON_OPERATOR,
            ),
            SECONDARY_TARGET_SEMANTICS: (
                FORECAST_TARGET_POLICY,
                FORECAST_HISTORY_CUTOFF,
                FORECAST_HORIZON_OPERATOR,
            ),
        }
        if self.target_semantics not in expected:
            raise WorkerSpecificationError("target semantics must be explicitly materialized")
        if (
            self.target_measurement_policy,
            self.history_cutoff,
            self.horizon_operator,
        ) != expected[self.target_semantics]:
            raise WorkerSpecificationError(
                "target alignment contradicts the selected task semantics"
            )
        expected_track = {
            CORE_TARGET_SEMANTICS: CORE_ESTIMAND_TRACK,
            SECONDARY_TARGET_SEMANTICS: SECONDARY_ESTIMAND_TRACK,
        }[self.target_semantics]
        if self.estimand_track != expected_track:
            raise WorkerSpecificationError(
                "estimand track contradicts the selected target semantics"
            )


@dataclass(frozen=True, slots=True)
class ArtificialMaskMaterialization:
    candidate_scope: Literal["retained_real_observed_target_entries_per_batch"]
    count_rounding: Literal["floor", "ceil"]
    sampling_algorithm: Literal[
        "sha256_domain_run_seed_epoch_batch_then_numpy_pcg64_without_replacement_sorted"
    ]
    seed_integer_encoding: Literal["unsigned_64_bit_little_endian"]
    deployment_mask: Literal["fixed_complete_ranking_prefix_node_block"]
    loss_scope: Literal[
        "real_observed_unretained_targets_union_artificially_hidden_retained_targets"
    ]
    validation_artificial_masking: Literal[False]
    natural_missing_policy: Literal["mask_false_zero_normalized_input_excluded_from_loss"]

    def __post_init__(self) -> None:
        expected = {
            "candidate_scope": "retained_real_observed_target_entries_per_batch",
            "sampling_algorithm": (
                "sha256_domain_run_seed_epoch_batch_then_numpy_pcg64_without_replacement_sorted"
            ),
            "seed_integer_encoding": "unsigned_64_bit_little_endian",
            "deployment_mask": "fixed_complete_ranking_prefix_node_block",
            "loss_scope": (
                "real_observed_unretained_targets_union_artificially_hidden_retained_targets"
            ),
            "natural_missing_policy": "mask_false_zero_normalized_input_excluded_from_loss",
        }
        for name, value in expected.items():
            if getattr(self, name) != value:
                raise WorkerSpecificationError(f"artificial-mask field {name} differs")
        if self.count_rounding not in {"floor", "ceil"}:
            raise WorkerSpecificationError("artificial-mask count rounding is invalid")
        if self.validation_artificial_masking is not False:
            raise WorkerSpecificationError("validation artificial masking is forbidden")


@dataclass(frozen=True, slots=True)
class NormalizationMaterialization:
    bound_observation_units: Literal["original_measurement_units"]
    estimator: Literal["per_node_training_real_observations_only"]
    standard_deviation_ddof: Literal[0]
    standard_deviation_floor: float
    normalized_missing_fill: Literal[0.0]
    inverse_transform: Literal["prediction_times_training_scale_plus_training_mean"]

    def __post_init__(self) -> None:
        _plain_float(
            self.standard_deviation_floor,
            label="normalization standard-deviation floor",
            positive=True,
        )
        if type(self.standard_deviation_ddof) is not int or self.standard_deviation_ddof != 0:
            raise WorkerSpecificationError("normalization ddof must be the plain integer zero")
        _plain_float(self.normalized_missing_fill, label="normalized missing fill")
        if self.normalized_missing_fill != 0.0:
            raise WorkerSpecificationError(
                "normalization semantics differ from the formal contract"
            )
        expected = {
            "bound_observation_units": "original_measurement_units",
            "estimator": "per_node_training_real_observations_only",
            "inverse_transform": "prediction_times_training_scale_plus_training_mean",
        }
        if any(getattr(self, name) != value for name, value in expected.items()):
            raise WorkerSpecificationError("normalization semantic label differs")


@dataclass(frozen=True, slots=True)
class AdamWMaterialization:
    beta1: float
    beta2: float
    epsilon: float
    amsgrad: Literal[False]
    maximize: Literal[False]
    foreach: Literal[False]
    capturable: Literal[False]
    fused: Literal[False]

    def __post_init__(self) -> None:
        beta1 = _plain_float(self.beta1, label="AdamW beta1")
        beta2 = _plain_float(self.beta2, label="AdamW beta2")
        _plain_float(self.epsilon, label="AdamW epsilon", positive=True)
        if not (0.0 <= beta1 < 1.0 and 0.0 <= beta2 < 1.0):
            raise WorkerSpecificationError("AdamW beta values must be in [0, 1)")
        flags = (self.amsgrad, self.maximize, self.foreach, self.capturable, self.fused)
        if any(value is not False for value in flags):
            raise WorkerSpecificationError("non-frozen AdamW execution variants are forbidden")


@dataclass(frozen=True, slots=True)
class DeterminismMaterialization:
    device_type: Literal["cpu", "cuda"]
    device_ordinal: int
    dtype: Literal["float32"]
    deterministic_algorithms: Literal[True]
    deterministic_debug_mode: Literal["error"]
    cudnn_benchmark: Literal[False]
    cudnn_deterministic: Literal[True]
    matmul_allow_tf32: Literal[False]
    cudnn_allow_tf32: Literal[False]
    cublas_workspace_config: Literal[":4096:8", ":16:8"]
    dataloader_num_workers: Literal[0]
    dataloader_persistent_workers: Literal[False]
    batch_order: Literal["epoch_specific_seeded_permutation_then_contiguous_batches"]
    batch_permutation_seed_derivation: Literal[
        "sha256_domain_run_identity_model_seed_epoch_then_numpy_pcg64_permutation"
    ]
    batch_seed_integer_encoding: Literal["unsigned_64_bit_little_endian"]
    model_initialization_seed: Literal["frozen_run_model_seed"]
    seeded_libraries: Literal["python_random_numpy_torch_cpu_torch_cuda_all"]
    initialize_seed_before_model_construction: Literal[True]
    fail_on_nonfinite: Literal["inputs_loss_gradients_parameters_metrics_predictions"]

    def __post_init__(self) -> None:
        _nonnegative_int(self.device_ordinal, label="device ordinal")
        if self.device_type == "cpu" and self.device_ordinal != 0:
            raise WorkerSpecificationError("CPU device ordinal must be zero")
        if self.device_type not in {"cpu", "cuda"}:
            raise WorkerSpecificationError("device type must be explicitly materialized")
        expected = {
            "dtype": "float32",
            "deterministic_debug_mode": "error",
            "batch_order": "epoch_specific_seeded_permutation_then_contiguous_batches",
            "batch_permutation_seed_derivation": (
                "sha256_domain_run_identity_model_seed_epoch_then_numpy_pcg64_permutation"
            ),
            "batch_seed_integer_encoding": "unsigned_64_bit_little_endian",
            "model_initialization_seed": "frozen_run_model_seed",
            "seeded_libraries": "python_random_numpy_torch_cpu_torch_cuda_all",
            "fail_on_nonfinite": "inputs_loss_gradients_parameters_metrics_predictions",
        }
        if any(getattr(self, name) != value for name, value in expected.items()):
            raise WorkerSpecificationError("deterministic runtime semantic label differs")
        if self.cublas_workspace_config not in {":4096:8", ":16:8"}:
            raise WorkerSpecificationError("CUBLAS workspace configuration is invalid")
        required_true = (
            self.deterministic_algorithms,
            self.cudnn_deterministic,
            self.initialize_seed_before_model_construction,
        )
        required_false = (
            self.cudnn_benchmark,
            self.matmul_allow_tf32,
            self.cudnn_allow_tf32,
            self.dataloader_persistent_workers,
        )
        if not all(value is True for value in required_true) or not all(
            value is False for value in required_false
        ):
            raise WorkerSpecificationError(
                "deterministic runtime switches differ from the contract"
            )
        if type(self.dataloader_num_workers) is not int or self.dataloader_num_workers != 0:
            raise WorkerSpecificationError("formal deterministic loading requires zero workers")


@dataclass(frozen=True, slots=True)
class CheckpointMaterialization:
    metric_space: Literal[
        "original_units_unretained_real_observations",
        "training_normalized_unretained_real_observations",
    ]
    minimum_improvement: float
    improvement_operator: Literal["candidate_metric_less_than_best_minus_minimum_improvement"]
    epoch_numbering: Literal["one_based_completed_epochs"]
    tie_break: Literal["earliest_epoch"]
    validation_schedule: Literal["after_completed_epoch_multiple"]
    patience_unit: Literal["completed_validation_evaluations_since_strict_improvement"]
    stop_rule: Literal["stop_when_patience_count_reaches_patience"]
    restore_rule: Literal["restore_unique_best_checkpoint_before_full_validation_prediction"]
    validation_role: Literal[
        "checkpoint_selection_and_early_stopping_only_no_service_or_ranking_adjustment"
    ]

    def __post_init__(self) -> None:
        value = _plain_float(self.minimum_improvement, label="checkpoint minimum improvement")
        if value < 0.0:
            raise WorkerSpecificationError("checkpoint minimum improvement must be non-negative")
        if self.metric_space not in {
            "original_units_unretained_real_observations",
            "training_normalized_unretained_real_observations",
        }:
            raise WorkerSpecificationError("checkpoint metric space must be materialized")
        expected = {
            "improvement_operator": ("candidate_metric_less_than_best_minus_minimum_improvement"),
            "epoch_numbering": "one_based_completed_epochs",
            "tie_break": "earliest_epoch",
            "validation_schedule": "after_completed_epoch_multiple",
            "patience_unit": "completed_validation_evaluations_since_strict_improvement",
            "stop_rule": "stop_when_patience_count_reaches_patience",
            "restore_rule": "restore_unique_best_checkpoint_before_full_validation_prediction",
            "validation_role": (
                "checkpoint_selection_and_early_stopping_only_no_service_or_ranking_adjustment"
            ),
        }
        if any(getattr(self, name) != expected_value for name, expected_value in expected.items()):
            raise WorkerSpecificationError("checkpoint semantic label differs")


@dataclass(frozen=True, slots=True)
class ArchitectureMaterialization:
    architecture_id: str
    architecture_manifest_sha256: str
    worker_source_sha256: str
    model_source_sha256: str
    input_layout: Literal["batch_time_node_feature"]
    output_layout: Literal["batch_target_time_node_scalar"]
    temporal_attention: Literal["strict_causal_attention_no_later_tick_access"]
    value_output: Literal["decoder_prediction_no_retained_truth_substitution"]
    parameter_initialization: Literal[
        "model_source_defined_reset_after_global_and_run_seed_before_construction"
    ]
    graph_operator_manifest_sha256: str

    def __post_init__(self) -> None:
        if type(self.architecture_id) is not str or not self.architecture_id.strip():
            raise WorkerSpecificationError(
                "architecture identifier must be explicitly materialized"
            )
        if self.architecture_id != self.architecture_id.strip():
            raise WorkerSpecificationError("architecture identifier has surrounding whitespace")
        expected = {
            "input_layout": "batch_time_node_feature",
            "output_layout": "batch_target_time_node_scalar",
            "temporal_attention": "strict_causal_attention_no_later_tick_access",
            "value_output": "decoder_prediction_no_retained_truth_substitution",
            "parameter_initialization": (
                "model_source_defined_reset_after_global_and_run_seed_before_construction"
            ),
        }
        if any(getattr(self, name) != expected_value for name, expected_value in expected.items()):
            raise WorkerSpecificationError("architecture semantic label differs")
        for name in (
            "architecture_manifest_sha256",
            "worker_source_sha256",
            "model_source_sha256",
            "graph_operator_manifest_sha256",
        ):
            _sha256(getattr(self, name), label=name)


@dataclass(frozen=True, slots=True)
class SelectedInputProvenanceMaterialization:
    slicer_receipt_schema: Literal["stage2_selected_input_slicer_receipt_v1"]
    slicer_receipt_set_schema: Literal["stage2_selected_input_slicer_receipt_set_v2"]
    slicer_contract_identity_sha256: str
    slicer_source_sha256: str
    slicer_verifier_source_sha256: str
    expected_receipt_manifest_file_sha256: str
    expected_receipt_set_identity_sha256: str
    receipt_manifest_encoding: Literal["canonical_json_utf8_lf"]
    column_order_rule: Literal["exact_complete_ranking_prefix_order"]
    value_binding_rule: Literal[
        "selected_values_and_real_masks_sliced_from_frozen_full_source_by_exact_columns"
    ]
    release_verification_rule: Literal[
        "release_abi_rechecks_exact_arrays_but_does_not_attest_runtime_consumption"
    ]
    slicer_verifier_execution_status: Literal[
        "identity_only_not_executed_by_nonexecuting_specification"
    ]

    def __post_init__(self) -> None:
        expected = {
            "slicer_receipt_schema": "stage2_selected_input_slicer_receipt_v1",
            "slicer_receipt_set_schema": "stage2_selected_input_slicer_receipt_set_v2",
            "receipt_manifest_encoding": "canonical_json_utf8_lf",
            "column_order_rule": "exact_complete_ranking_prefix_order",
            "value_binding_rule": (
                "selected_values_and_real_masks_sliced_from_frozen_full_source_by_exact_columns"
            ),
            "release_verification_rule": (
                "release_abi_rechecks_exact_arrays_but_does_not_attest_runtime_consumption"
            ),
            "slicer_verifier_execution_status": (
                "identity_only_not_executed_by_nonexecuting_specification"
            ),
        }
        if any(getattr(self, name) != value for name, value in expected.items()):
            raise WorkerSpecificationError("selected-input provenance semantics differ")
        for name in (
            "slicer_contract_identity_sha256",
            "slicer_source_sha256",
            "slicer_verifier_source_sha256",
            "expected_receipt_manifest_file_sha256",
            "expected_receipt_set_identity_sha256",
        ):
            _sha256(getattr(self, name), label=name)


@dataclass(frozen=True, slots=True)
class DecoderCoordinateMaterialization:
    contract_schema: Literal["stage2_decoder_run_coordinate_contract_v3"]
    source_sha256: str
    contract_file_sha256: str
    contract_identity_sha256: str
    plan_identity_sha256: str
    service_manifest_file_sha256: str
    service_manifest_identity_sha256: str
    service_plan_identity_sha256: str
    required_additional_decoder_id: Literal["train_only_sample_lmmse"]
    required_additional_decoder_stochasticity: Literal["deterministic_single_run"]
    required_additional_model_run_coordinate: Literal[0]

    def __post_init__(self) -> None:
        if (
            type(self.required_additional_model_run_coordinate) is not int
            or self.required_additional_model_run_coordinate != 0
        ):
            raise WorkerSpecificationError("sample-LMMSE run coordinate must be plain zero")
        expected = {
            "contract_schema": "stage2_decoder_run_coordinate_contract_v3",
            "required_additional_decoder_id": "train_only_sample_lmmse",
            "required_additional_decoder_stochasticity": "deterministic_single_run",
        }
        if any(getattr(self, name) != value for name, value in expected.items()):
            raise WorkerSpecificationError("decoder-coordinate semantics differ")
        for name in (
            "source_sha256",
            "contract_file_sha256",
            "contract_identity_sha256",
            "plan_identity_sha256",
            "service_manifest_file_sha256",
            "service_manifest_identity_sha256",
            "service_plan_identity_sha256",
        ):
            _sha256(getattr(self, name), label=f"decoder-coordinate {name}")


@dataclass(frozen=True, slots=True)
class WorkerMaterialization:
    """Every unresolved scientific/implementation choice is mandatory here."""

    training_regime: Literal["deployment_specific_one_model_per_decoder_seed_budget"]
    temporal: TemporalMaterialization
    artificial_mask: ArtificialMaskMaterialization
    normalization: NormalizationMaterialization
    adamw: AdamWMaterialization
    determinism: DeterminismMaterialization
    checkpoint: CheckpointMaterialization
    architecture: ArchitectureMaterialization
    selected_input_provenance: SelectedInputProvenanceMaterialization
    decoder_coordinate: DecoderCoordinateMaterialization

    def __post_init__(self) -> None:
        if self.training_regime != PRIMARY_TRAINING_REGIME:
            raise WorkerSpecificationError(
                "the frozen validation plan authorizes only deployment-specific primary models"
            )
        expected_types = {
            "temporal": TemporalMaterialization,
            "artificial_mask": ArtificialMaskMaterialization,
            "normalization": NormalizationMaterialization,
            "adamw": AdamWMaterialization,
            "determinism": DeterminismMaterialization,
            "checkpoint": CheckpointMaterialization,
            "architecture": ArchitectureMaterialization,
            "selected_input_provenance": SelectedInputProvenanceMaterialization,
            "decoder_coordinate": DecoderCoordinateMaterialization,
        }
        for name, expected in expected_types.items():
            if type(getattr(self, name)) is not expected:
                raise WorkerSpecificationError(f"{name} materialization has the wrong type")


def _load_materialization(value: object) -> WorkerMaterialization:
    """Reparse a strict JSON materialization so rehashed semantic attacks fail."""

    if type(value) is not dict or set(value) != {
        "training_regime",
        "temporal",
        "artificial_mask",
        "normalization",
        "adamw",
        "determinism",
        "checkpoint",
        "architecture",
        "selected_input_provenance",
        "decoder_coordinate",
    }:
        raise WorkerSpecificationError("worker materialization differs from the exact schema")

    def instantiate(kind: type[Any], name: str) -> Any:
        record = value[name]
        if type(record) is not dict:
            raise WorkerSpecificationError(f"{name} materialization must be a plain dictionary")
        try:
            return kind(**record)
        except TypeError as exc:
            raise WorkerSpecificationError(f"{name} materialization schema is invalid") from exc

    return WorkerMaterialization(
        training_regime=value["training_regime"],
        temporal=instantiate(TemporalMaterialization, "temporal"),
        artificial_mask=instantiate(ArtificialMaskMaterialization, "artificial_mask"),
        normalization=instantiate(NormalizationMaterialization, "normalization"),
        adamw=instantiate(AdamWMaterialization, "adamw"),
        determinism=instantiate(DeterminismMaterialization, "determinism"),
        checkpoint=instantiate(CheckpointMaterialization, "checkpoint"),
        architecture=instantiate(ArchitectureMaterialization, "architecture"),
        selected_input_provenance=instantiate(
            SelectedInputProvenanceMaterialization, "selected_input_provenance"
        ),
        decoder_coordinate=instantiate(DecoderCoordinateMaterialization, "decoder_coordinate"),
    )


def _array_record(values: np.ndarray, *, domain: str) -> dict[str, Any]:
    array = np.ascontiguousarray(values)
    return {
        "byte_count": int(array.nbytes),
        "dtype": array.dtype.str,
        "shape": [int(item) for item in array.shape],
        "sha256": _TRUSTED_SERVICE.array_sha256(array, domain=domain),
    }


def derive_selected_input_receipt_set(
    *,
    plan: Mapping[str, Any],
    train_observations: np.ndarray,
    train_real_observation_mask: np.ndarray,
    validation_observations: np.ndarray,
    validation_real_observation_mask: np.ndarray,
    slicer_source_sha256: str,
    slicer_verifier_source_sha256: str,
    slicer_contract_identity_sha256: str,
) -> dict[str, Any]:
    """Bind every budget slice to frozen full arrays and exact ranking-prefix order."""

    if type(plan) is not dict:
        raise WorkerSpecificationError("selected-input slicing requires a plain plan")
    data = plan.get("data_binding")
    guidance = plan.get("stage1_guidance")
    if type(data) is not dict or type(guidance) is not dict:
        raise WorkerSpecificationError("selected-input source or guidance binding is absent")
    train = _assert_bound_array(
        train_observations,
        data["train_observations"],
        domain="training_observations_v1",
        label="selected-input full training observations",
    )
    train_mask = _assert_bound_array(
        train_real_observation_mask,
        data["train_real_observation_mask"],
        domain="training_observation_mask_v1",
        label="selected-input full training real-observation mask",
        require_bool=True,
    )
    validation = _assert_bound_array(
        validation_observations,
        data["validation_observations"],
        domain="validation_observations_v1",
        label="selected-input full validation observations",
    )
    validation_mask = _assert_bound_array(
        validation_real_observation_mask,
        data["validation_real_observation_mask"],
        domain="validation_observation_mask_v1",
        label="selected-input full validation real-observation mask",
        require_bool=True,
    )
    try:
        complete = _TRUSTED_RANKING.validate_complete_ranking(guidance["complete_ranking"])
        complete_sha = _TRUSTED_SERVICE.index_sha256(complete, domain="complete_ranking_v2")
    except (KeyError, _TRUSTED_RANKING.RankingContractError) as exc:
        raise WorkerSpecificationError("selected-input complete ranking is invalid") from exc
    if complete_sha != guidance.get("complete_ranking_sha256"):
        raise WorkerSpecificationError("selected-input complete-ranking identity mismatch")
    if len(complete) != plan.get("n_nodes"):
        raise WorkerSpecificationError("selected-input ranking does not cover all nodes")
    runs = plan.get("runs")
    if type(runs) is not list or not runs:
        raise WorkerSpecificationError("selected-input plan contains no budgets")
    budgets = sorted({record["k"] for record in runs})
    source_binding = {
        "node_order_sha256": guidance["node_order_sha256"],
        "source_identity_sha256": data["source_identity_sha256"],
        "split_identity_sha256": data["split_identity_sha256"],
        "train_index_sha256": data["train_index_sha256"],
        "validation_index_sha256": data["validation_index_sha256"],
        "train_observations_sha256": data["train_observations"]["sha256"],
        "train_real_observation_mask_sha256": data["train_real_observation_mask"]["sha256"],
        "validation_observations_sha256": data["validation_observations"]["sha256"],
        "validation_real_observation_mask_sha256": data["validation_real_observation_mask"][
            "sha256"
        ],
    }
    receipts: list[dict[str, Any]] = []
    for k in budgets:
        _positive_int(k, label="selected-input budget")
        selected = np.asarray(complete[:k], dtype="<i8")
        try:
            prefix_sha = _TRUSTED_RANKING.ordered_prefix_sha256(complete, k)
        except _TRUSTED_RANKING.RankingContractError as exc:
            raise WorkerSpecificationError("selected-input prefix is invalid") from exc
        plan_prefixes = {record["prefix_sha256"] for record in runs if record["k"] == k}
        if plan_prefixes != {prefix_sha}:
            raise WorkerSpecificationError("selected-input prefix differs across decoder runs")
        receipt_basis: dict[str, Any] = {
            "column_order_rule": "exact_complete_ranking_prefix_order",
            "complete_ranking_sha256": complete_sha,
            "k": k,
            "prefix_sha256": prefix_sha,
            "schema": "stage2_selected_input_slicer_receipt_v1",
            "selected_node_indices": selected.astype(int).tolist(),
            "selected_node_indices_sha256": _TRUSTED_SERVICE.index_sha256(
                selected, domain="stage2_selected_input_node_indices_v1"
            ),
            "selected_train_observations": _array_record(
                np.ascontiguousarray(train[:, selected]),
                domain="stage2_selected_training_observations_v1",
            ),
            "selected_train_real_observation_mask": _array_record(
                np.ascontiguousarray(train_mask[:, selected]),
                domain="stage2_selected_training_real_observation_mask_v1",
            ),
            "selected_validation_observations": _array_record(
                np.ascontiguousarray(validation[:, selected]),
                domain="stage2_selected_validation_observations_v1",
            ),
            "selected_validation_real_observation_mask": _array_record(
                np.ascontiguousarray(validation_mask[:, selected]),
                domain="stage2_selected_validation_real_observation_mask_v1",
            ),
            "source_binding": source_binding,
            "value_binding_rule": (
                "selected_values_and_real_masks_sliced_from_frozen_full_source_by_exact_columns"
            ),
        }
        receipts.append(
            {
                **receipt_basis,
                "receipt_identity_sha256": canonical_sha256(receipt_basis),
            }
        )
    set_basis = {
        "receipts": receipts,
        "schema": "stage2_selected_input_slicer_receipt_set_v2",
        "slicer_contract_identity_sha256": _sha256(
            slicer_contract_identity_sha256,
            label="selected-input slicer contract identity",
        ),
        "slicer_source_sha256": _sha256(
            slicer_source_sha256, label="selected-input slicer source identity"
        ),
        "slicer_verifier_source_sha256": _sha256(
            slicer_verifier_source_sha256,
            label="selected-input slicer verifier source identity",
        ),
    }
    return {
        **set_basis,
        "receipt_set_identity_sha256": canonical_sha256(set_basis),
    }


def _verify_selected_input_receipt_set_structure(
    *,
    plan: Mapping[str, Any],
    receipt_set: object,
    materialization: SelectedInputProvenanceMaterialization,
    independently_expected_identity_sha256: str,
    frozen_receipt_manifest_bytes: bytes,
    independently_expected_manifest_file_sha256: str,
    frozen_slicer_source_bytes: bytes,
    independently_expected_slicer_source_sha256: str,
    frozen_slicer_verifier_source_bytes: bytes,
    independently_expected_slicer_verifier_source_sha256: str,
    independently_expected_slicer_contract_identity_sha256: str,
    train_observations: np.ndarray,
    train_real_observation_mask: np.ndarray,
    validation_observations: np.ndarray,
    validation_real_observation_mask: np.ndarray,
) -> None:
    def verify_frozen_bytes(
        value: object, *, expected_sha256: str, materialized_sha256: str, label: str
    ) -> bytes:
        if type(value) is not bytes or not value or len(value) > _MAX_FROZEN_SOURCE_BYTES:
            raise WorkerSpecificationError(f"{label} must be bounded immutable bytes")
        externally_expected = _sha256(expected_sha256, label=f"expected {label} identity")
        observed = hashlib.sha256(value).hexdigest()
        if observed != externally_expected or observed != materialized_sha256:
            raise WorkerSpecificationError(f"{label} differs from independent identity")
        return value

    slicer_source = verify_frozen_bytes(
        frozen_slicer_source_bytes,
        expected_sha256=independently_expected_slicer_source_sha256,
        materialized_sha256=materialization.slicer_source_sha256,
        label="selected-input slicer source",
    )
    slicer_verifier_source = verify_frozen_bytes(
        frozen_slicer_verifier_source_bytes,
        expected_sha256=independently_expected_slicer_verifier_source_sha256,
        materialized_sha256=materialization.slicer_verifier_source_sha256,
        label="selected-input slicer verifier source",
    )
    del slicer_source, slicer_verifier_source
    if materialization.slicer_contract_identity_sha256 != _sha256(
        independently_expected_slicer_contract_identity_sha256,
        label="independently expected selected-input slicer contract identity",
    ):
        raise WorkerSpecificationError(
            "selected-input slicer contract lacks an independent identity"
        )
    if (
        type(frozen_receipt_manifest_bytes) is not bytes
        or not frozen_receipt_manifest_bytes
        or len(frozen_receipt_manifest_bytes) > 64 * 2**20
    ):
        raise WorkerSpecificationError(
            "selected-input receipt manifest must be immutable canonical bytes"
        )
    manifest_file_sha256 = hashlib.sha256(frozen_receipt_manifest_bytes).hexdigest()
    expected_manifest_file_sha256 = _sha256(
        independently_expected_manifest_file_sha256,
        label="expected selected-input receipt manifest file identity",
    )
    if (
        manifest_file_sha256 != expected_manifest_file_sha256
        or manifest_file_sha256 != materialization.expected_receipt_manifest_file_sha256
    ):
        raise WorkerSpecificationError(
            "selected-input receipt manifest differs from independent file identity"
        )
    try:
        parsed_receipt_set = _TRUSTED_TRANSFORMER.load_canonical_json_bytes(
            frozen_receipt_manifest_bytes
        )
    except _TRUSTED_TRANSFORMER.ContractError as exc:
        raise WorkerSpecificationError(
            "selected-input receipt manifest is not canonical JSON"
        ) from exc
    if parsed_receipt_set != receipt_set:
        raise WorkerSpecificationError(
            "selected-input receipt set differs from the independent canonical manifest"
        )
    if type(receipt_set) is not dict or set(receipt_set) != {
        "receipts",
        "schema",
        "slicer_contract_identity_sha256",
        "slicer_source_sha256",
        "slicer_verifier_source_sha256",
        "receipt_set_identity_sha256",
    }:
        raise WorkerSpecificationError("selected-input receipt set differs from exact schema")
    claimed = _sha256(
        receipt_set["receipt_set_identity_sha256"],
        label="selected-input receipt-set identity",
    )
    basis = dict(receipt_set)
    del basis["receipt_set_identity_sha256"]
    if canonical_sha256(basis) != claimed:
        raise WorkerSpecificationError("selected-input receipt-set identity mismatch")
    external_claimed = _sha256(
        independently_expected_identity_sha256,
        label="independently expected selected-input receipt-set identity",
    )
    if (
        claimed != materialization.expected_receipt_set_identity_sha256
        or claimed != external_claimed
    ):
        raise WorkerSpecificationError(
            "selected-input receipt set lacks the independent expected identity"
        )
    if (
        receipt_set["schema"] != materialization.slicer_receipt_set_schema
        or receipt_set["slicer_source_sha256"] != materialization.slicer_source_sha256
        or receipt_set["slicer_verifier_source_sha256"]
        != materialization.slicer_verifier_source_sha256
        or receipt_set["slicer_contract_identity_sha256"]
        != materialization.slicer_contract_identity_sha256
    ):
        raise WorkerSpecificationError("selected-input slicer provenance differs")
    guidance = plan["stage1_guidance"]
    data = plan["data_binding"]
    complete = _TRUSTED_RANKING.validate_complete_ranking(guidance["complete_ranking"])
    budgets = sorted({record["k"] for record in plan["runs"]})
    receipts = receipt_set["receipts"]
    if type(receipts) is not list or len(receipts) != len(budgets):
        raise WorkerSpecificationError("selected-input receipts do not cover every budget")
    source_binding = {
        "node_order_sha256": guidance["node_order_sha256"],
        "source_identity_sha256": data["source_identity_sha256"],
        "split_identity_sha256": data["split_identity_sha256"],
        "train_index_sha256": data["train_index_sha256"],
        "validation_index_sha256": data["validation_index_sha256"],
        "train_observations_sha256": data["train_observations"]["sha256"],
        "train_real_observation_mask_sha256": data["train_real_observation_mask"]["sha256"],
        "validation_observations_sha256": data["validation_observations"]["sha256"],
        "validation_real_observation_mask_sha256": data["validation_real_observation_mask"][
            "sha256"
        ],
    }
    receipt_fields = {
        "column_order_rule",
        "complete_ranking_sha256",
        "k",
        "prefix_sha256",
        "schema",
        "selected_node_indices",
        "selected_node_indices_sha256",
        "selected_train_observations",
        "selected_train_real_observation_mask",
        "selected_validation_observations",
        "selected_validation_real_observation_mask",
        "source_binding",
        "value_binding_rule",
        "receipt_identity_sha256",
    }

    def verify_array_record(
        record: object, *, rows: int, columns: int, dtype: str, label: str
    ) -> None:
        if type(record) is not dict or set(record) != {
            "byte_count",
            "dtype",
            "shape",
            "sha256",
        }:
            raise WorkerSpecificationError(f"{label} receipt array schema differs")
        if (
            record["dtype"] != dtype
            or record["shape"] != [rows, columns]
            or record["byte_count"] != rows * columns * np.dtype(dtype).itemsize
        ):
            raise WorkerSpecificationError(f"{label} receipt array layout differs")
        _sha256(record["sha256"], label=f"{label} selected-array identity")

    observed_budgets: list[int] = []
    for expected_k, receipt in zip(budgets, receipts, strict=True):
        if type(receipt) is not dict or set(receipt) != receipt_fields:
            raise WorkerSpecificationError("selected-input receipt differs from exact schema")
        receipt_basis = dict(receipt)
        receipt_claimed = _sha256(
            receipt_basis.pop("receipt_identity_sha256"),
            label="selected-input budget receipt identity",
        )
        if canonical_sha256(receipt_basis) != receipt_claimed:
            raise WorkerSpecificationError("selected-input budget receipt identity mismatch")
        if receipt["k"] != expected_k:
            raise WorkerSpecificationError("selected-input receipts are not in budget order")
        selected = np.asarray(complete[:expected_k], dtype="<i8")
        if (
            receipt["schema"] != materialization.slicer_receipt_schema
            or receipt["column_order_rule"] != materialization.column_order_rule
            or receipt["value_binding_rule"] != materialization.value_binding_rule
            or receipt["complete_ranking_sha256"] != guidance["complete_ranking_sha256"]
            or receipt["prefix_sha256"]
            != _TRUSTED_RANKING.ordered_prefix_sha256(complete, expected_k)
            or receipt["selected_node_indices"] != selected.astype(int).tolist()
            or receipt["selected_node_indices_sha256"]
            != _TRUSTED_SERVICE.index_sha256(
                selected, domain="stage2_selected_input_node_indices_v1"
            )
            or receipt["source_binding"] != source_binding
        ):
            raise WorkerSpecificationError(
                "selected-input receipt is not bound to the exact ranking prefix and source"
            )
        verify_array_record(
            receipt["selected_train_observations"],
            rows=data["train_observations"]["shape"][0],
            columns=expected_k,
            dtype=data["train_observations"]["dtype"],
            label="training observations",
        )
        verify_array_record(
            receipt["selected_train_real_observation_mask"],
            rows=data["train_real_observation_mask"]["shape"][0],
            columns=expected_k,
            dtype=data["train_real_observation_mask"]["dtype"],
            label="training real-observation mask",
        )
        verify_array_record(
            receipt["selected_validation_observations"],
            rows=data["validation_observations"]["shape"][0],
            columns=expected_k,
            dtype=data["validation_observations"]["dtype"],
            label="validation observations",
        )
        verify_array_record(
            receipt["selected_validation_real_observation_mask"],
            rows=data["validation_real_observation_mask"]["shape"][0],
            columns=expected_k,
            dtype=data["validation_real_observation_mask"]["dtype"],
            label="validation real-observation mask",
        )
        observed_budgets.append(expected_k)
    if observed_budgets != budgets:
        raise WorkerSpecificationError("selected-input budget receipt coverage differs")
    independently_rederived = derive_selected_input_receipt_set(
        plan=plan,
        train_observations=train_observations,
        train_real_observation_mask=train_real_observation_mask,
        validation_observations=validation_observations,
        validation_real_observation_mask=validation_real_observation_mask,
        slicer_source_sha256=materialization.slicer_source_sha256,
        slicer_verifier_source_sha256=materialization.slicer_verifier_source_sha256,
        slicer_contract_identity_sha256=materialization.slicer_contract_identity_sha256,
    )
    if independently_rederived != receipt_set:
        raise WorkerSpecificationError(
            "selected-input receipt manifest differs from full-array prefix reslicing"
        )


def _verify_decoder_coordinate_binding(
    *,
    plan: Mapping[str, Any],
    materialization: DecoderCoordinateMaterialization,
    frozen_source_bytes: bytes,
    frozen_contract_bytes: bytes,
    independently_expected_source_sha256: str,
    independently_expected_contract_file_sha256: str,
    independently_expected_contract_identity_sha256: str,
    independently_expected_plan_identity_sha256: str,
    verification_inputs: Mapping[str, Any],
) -> dict[str, Any]:
    """Authenticate the source externally and rebuild its non-authorizing core record."""

    source_sha = _sha256(
        independently_expected_source_sha256,
        label="independently expected decoder-coordinate source identity",
    )
    if source_sha != materialization.source_sha256:
        raise WorkerSpecificationError("decoder-coordinate source lacks an independent pin")
    module = _load_authenticated_module_bytes(
        logical_name="decoder_coordinate_v3",
        source_bytes=frozen_source_bytes,
        source_path=DECODER_COORDINATE_SOURCE_PATH,
        expected_sha256=source_sha,
        revision_dependencies={
            "stage2_retention_service_validation": _TRUSTED_SERVICE,
            "stage2_stage1_guided_complete_ranking": _TRUSTED_RANKING,
        },
    )
    if getattr(module, "SCHEMA", None) != materialization.contract_schema:
        raise WorkerSpecificationError("decoder-coordinate source schema differs")
    if (
        type(frozen_contract_bytes) is not bytes
        or not frozen_contract_bytes
        or len(frozen_contract_bytes) > 64 * 2**20
    ):
        raise WorkerSpecificationError("decoder-coordinate contract must be immutable bytes")
    file_sha = hashlib.sha256(frozen_contract_bytes).hexdigest()
    expected_file_sha = _sha256(
        independently_expected_contract_file_sha256,
        label="independently expected decoder-coordinate file identity",
    )
    if file_sha != expected_file_sha or file_sha != materialization.contract_file_sha256:
        raise WorkerSpecificationError("decoder-coordinate contract file identity differs")
    try:
        contract = _TRUSTED_TRANSFORMER.load_canonical_json_bytes(frozen_contract_bytes)
    except _TRUSTED_TRANSFORMER.ContractError as exc:
        raise WorkerSpecificationError("decoder-coordinate contract is not canonical JSON") from exc
    contract_identity = _sha256(
        independently_expected_contract_identity_sha256,
        label="independently expected decoder-coordinate content identity",
    )
    plan_identity = _sha256(
        independently_expected_plan_identity_sha256,
        label="independently expected decoder-coordinate plan identity",
    )
    if (
        contract.get("contract_identity_sha256") != contract_identity
        or contract_identity != materialization.contract_identity_sha256
        or contract.get("plan_identity_sha256") != plan_identity
        or plan_identity != materialization.plan_identity_sha256
    ):
        raise WorkerSpecificationError("decoder-coordinate content or plan identity differs")
    required_inputs = {
        "service_manifest_bytes",
        "fixed_v3_source_bytes",
        "expected_v3_source_sha256",
        "expected_service_manifest_file_sha256",
        "expected_service_manifest_identity_sha256",
        "expected_service_plan_identity_sha256",
        "stage1_guided_basis",
        "expected_node_order_sha256",
        "expected_actionable_bandwidth_sha256",
        "decoder_run_specifications",
        "additional_decoder_contracts",
    }
    if type(verification_inputs) is not dict or set(verification_inputs) != required_inputs:
        raise WorkerSpecificationError(
            "decoder-coordinate independent reconstruction inputs differ from exact schema"
        )
    service_manifest_bytes = verification_inputs["service_manifest_bytes"]
    if type(service_manifest_bytes) is not bytes:
        raise WorkerSpecificationError("v3 service manifest must be immutable bytes")
    arguments = dict(verification_inputs)
    del arguments["service_manifest_bytes"]
    if (
        type(arguments["fixed_v3_source_bytes"]) is not bytes
        or arguments["fixed_v3_source_bytes"] != frozen_source_bytes
    ):
        raise WorkerSpecificationError(
            "decoder-coordinate reconstruction must execute the authenticated v3 source bytes"
        )
    if (
        _sha256(
            arguments["expected_v3_source_sha256"],
            label="v3 reconstruction source identity",
        )
        != source_sha
    ):
        raise WorkerSpecificationError(
            "decoder-coordinate reconstruction uses another source identity"
        )
    # The coordinate core intentionally cannot authorize itself.  This consumer
    # has already authenticated the exact source bytes above, so it uses the
    # source-assertion reconstruction path and keeps that external authority out
    # of the core record.
    del arguments["fixed_v3_source_bytes"]
    del arguments["expected_v3_source_sha256"]
    try:
        module._verify_decoder_run_coordinate_contract_from_source_assertion(
            contract,
            service_manifest_bytes,
            asserted_v3_source_sha256=source_sha,
            source_assertion_origin="external_fixed_source_consumer",
            **arguments,
        )
    except Exception as exc:
        if isinstance(exc, getattr(module, "ContractError", ())):
            raise WorkerSpecificationError(
                f"decoder-coordinate independent reconstruction failed: {exc}"
            ) from exc
        raise
    service_binding = contract.get("service_manifest")
    if contract.get("formal_source_execution") != {
        "asserted_v3_source_sha256": source_sha,
        "assertion_origin": "external_fixed_source_consumer",
        "authenticated": False,
        "authority_scope": "external_consumer_required",
        "mode": "unprivileged_core_contract_generation",
        "submission_eligible": False,
    }:
        raise WorkerSpecificationError(
            "decoder-coordinate core record differs from the required non-authorizing form"
        )
    expected_service_binding = {
        "schema": _TRUSTED_SERVICE.CONTRACT,
        "file_sha256": materialization.service_manifest_file_sha256,
        "manifest_identity_sha256": materialization.service_manifest_identity_sha256,
        "plan_identity_sha256": materialization.service_plan_identity_sha256,
    }
    if service_binding != expected_service_binding:
        raise WorkerSpecificationError("decoder-coordinate service binding differs")
    if (
        plan.get("service_manifest_bytes_sha256") != materialization.service_manifest_file_sha256
        or plan.get("service_manifest_identity_sha256")
        != materialization.service_manifest_identity_sha256
        or plan.get("service_plan_identity_sha256") != materialization.service_plan_identity_sha256
    ):
        raise WorkerSpecificationError(
            "decoder-coordinate contract is not bound to the Transformer service plan"
        )
    decoder_contracts = contract.get("decoder_contracts")
    if type(decoder_contracts) is not list:
        raise WorkerSpecificationError("decoder-coordinate decoder registry is absent")
    additional = [
        item
        for item in decoder_contracts
        if type(item) is dict
        and item.get("decoder_id") == materialization.required_additional_decoder_id
    ]
    if len(additional) != 1:
        raise WorkerSpecificationError(
            "decoder-coordinate registry must contain exactly train_only_sample_lmmse"
        )
    lmmse = additional[0]
    if (
        lmmse.get("decoder_stochasticity")
        != materialization.required_additional_decoder_stochasticity
        or lmmse.get("model_run_coordinates")
        != [materialization.required_additional_model_run_coordinate]
        or lmmse.get("provenance", {}).get("kind") != "fixed_additional_decoder"
    ):
        raise WorkerSpecificationError("sample-LMMSE decoder coordinate differs")
    v3_runs = contract.get("runs")
    if type(v3_runs) is not list:
        raise WorkerSpecificationError("decoder-coordinate run table is absent")
    transformer_coordinates = {
        decoder_id: sorted(
            {record["model_seed"] for record in plan["runs"] if record["decoder_id"] == decoder_id}
        )
        for decoder_id in DECODER_IDS
    }
    v3_transformer_coordinates = {
        decoder_id: next(
            item["model_run_coordinates"]
            for item in decoder_contracts
            if item["decoder_id"] == decoder_id
        )
        for decoder_id in DECODER_IDS
    }
    if v3_transformer_coordinates != transformer_coordinates:
        raise WorkerSpecificationError(
            "v3 Transformer coordinates differ from the frozen validation plan"
        )
    mappings: list[dict[str, Any]] = []
    for run in plan["runs"]:
        matches = [
            item
            for item in v3_runs
            if item.get("decoder_id") == run["decoder_id"]
            and item.get("model_run_coordinate") == run["model_seed"]
            and item.get("k") == run["k"]
            and item.get("prefix_sha256") == run["prefix_sha256"]
        ]
        if len(matches) != 1:
            raise WorkerSpecificationError(
                "a Transformer validation run lacks one exact v3 run coordinate"
            )
        match = matches[0]
        mappings.append(
            {
                "decoder_id": run["decoder_id"],
                "k": run["k"],
                "model_run_coordinate": run["model_seed"],
                "v2_run_identity_sha256": run["run_identity_sha256"],
                "v3_checkpoint_artifact_identity_sha256": match[
                    "checkpoint_artifact_identity_sha256"
                ],
                "v3_prediction_artifact_identity_sha256": match[
                    "prediction_artifact_identity_sha256"
                ],
            }
        )
    return {
        "contract_file_sha256": file_sha,
        "contract_identity_sha256": contract_identity,
        "plan_identity_sha256": plan_identity,
        "source_sha256": source_sha,
        "required_additional_decoder_id": "train_only_sample_lmmse",
        "required_additional_model_run_coordinate": 0,
        "transformer_run_mappings": mappings,
    }


def _ticks(
    value: object,
    *,
    expected_count: int,
    expected_sha256: str,
    domain: str,
    label: str,
) -> np.ndarray:
    if type(value) is not np.ndarray:
        raise WorkerSpecificationError(f"{label} ticks must be a base NumPy array")
    if value.ndim != 1 or value.dtype != np.dtype("<i8") or len(value) != expected_count:
        raise WorkerSpecificationError(f"{label} ticks must be exact signed-int64 rows")
    ticks = np.array(value, dtype="<i8", copy=True, order="C", subok=False)
    for index in range(1, len(ticks)):
        if int(ticks[index]) <= int(ticks[index - 1]):
            raise WorkerSpecificationError(f"{label} ticks must be strictly increasing")
    observed = _TRUSTED_SERVICE.array_sha256(ticks, domain=domain)
    if observed != _sha256(expected_sha256, label=f"expected {label} time identity"):
        raise WorkerSpecificationError(f"{label} time ticks differ from the external identity")
    ticks.setflags(write=False)
    return ticks


def _segments(ticks: np.ndarray, nominal_step: int) -> list[tuple[int, int]]:
    starts = [0]
    for index in range(1, len(ticks)):
        gap = int(ticks[index]) - int(ticks[index - 1])
        if gap != nominal_step:
            starts.append(index)
    stops = starts[1:] + [len(ticks)]
    return list(zip(starts, stops, strict=True))


def _window_schedule(
    ticks: np.ndarray,
    *,
    target_begin: int,
    target_end: int,
    history_steps: int,
    prediction_horizon: int,
    stride: int,
    temporal: TemporalMaterialization,
    require_full_coverage: bool,
) -> dict[str, Any]:
    """Derive a no-wrap schedule; records use indices into ``ticks``."""

    for name, value in (
        ("target begin", target_begin),
        ("target end", target_end),
        ("history steps", history_steps),
        ("prediction horizon", prediction_horizon),
        ("window stride", stride),
    ):
        if type(value) is not int:
            raise WorkerSpecificationError(f"{name} must be a plain integer")
    if not 0 <= target_begin < target_end <= len(ticks):
        raise WorkerSpecificationError("window target interval is invalid")
    prior = (
        history_steps - 1 if temporal.target_semantics == CORE_TARGET_SEMANTICS else history_steps
    )
    input_rule = (
        CONCURRENT_TARGET_INPUT_RULE
        if temporal.target_semantics == CORE_TARGET_SEMANTICS
        else FORECAST_TARGET_INPUT_RULE
    )
    records: list[dict[str, int]] = []
    coverage = np.zeros(target_end - target_begin, dtype=np.bool_)
    for segment_start, segment_stop in _segments(ticks, temporal.nominal_step):
        left = max(segment_start, target_begin)
        right = min(segment_stop, target_end)
        if left >= right:
            continue
        if temporal.boundary_context_policy == "require_full_contiguous_context":
            first_target = max(left, segment_start + prior)
        else:
            first_target = left
        for target_start in range(first_target, right, stride):
            target_stop = min(target_start + prediction_horizon, right)
            context_start = max(segment_start, target_start - prior)
            pad_count = max(0, prior - (target_start - context_start))
            if temporal.boundary_context_policy == "require_full_contiguous_context" and pad_count:
                raise WorkerSpecificationError(
                    "a full-context schedule unexpectedly requires padding"
                )
            target_inputs: list[dict[str, int]] = []
            for target_index in range(target_start, target_stop):
                if temporal.target_semantics == CORE_TARGET_SEMANTICS:
                    input_stop = target_index + 1
                    input_start = max(segment_start, input_stop - history_steps)
                    target_pad_count = history_steps - (input_stop - input_start)
                else:
                    input_stop = target_start
                    input_start = max(segment_start, input_stop - history_steps)
                    target_pad_count = history_steps - (input_stop - input_start)
                if input_stop > target_index + 1:
                    raise WorkerSpecificationError("a temporal input reaches beyond its target")
                target_inputs.append(
                    {
                        "input_start": int(input_start),
                        "input_stop_exclusive": int(input_stop),
                        "left_pad_count": int(target_pad_count),
                        "target_index": int(target_index),
                    }
                )
            record: dict[str, Any] = {
                "context_start": int(context_start),
                "left_pad_count": int(pad_count),
                "segment_start": int(segment_start),
                "segment_stop": int(segment_stop),
                "target_start": int(target_start),
                "target_stop": int(target_stop),
                "target_inputs": target_inputs,
            }
            records.append(record)
            coverage[target_start - target_begin : target_stop - target_begin] = True
    if not records:
        raise WorkerSpecificationError("temporal policy produces no usable windows")
    if require_full_coverage and not bool(np.all(coverage)):
        missing = np.flatnonzero(~coverage).astype(int).tolist()
        raise WorkerSpecificationError(
            f"temporal policy does not cover every validation row: first missing {missing[:8]}"
        )
    basis = {
        "gap_policy": GAP_POLICY,
        "history_steps": history_steps,
        "input_rule": input_rule,
        "left_padding_availability_mask": False,
        "left_padding_normalized_value": 0.0,
        "overlap_reduction": temporal.overlap_reduction,
        "records": records,
        "target_begin": target_begin,
        "target_end": target_end,
        "target_semantics": temporal.target_semantics,
    }
    return {
        "covered_target_count": int(np.sum(coverage)),
        "history_steps": history_steps,
        "input_rule": input_rule,
        "latest_input_offset_from_each_target": (
            0 if temporal.target_semantics == CORE_TARGET_SEMANTICS else -1
        ),
        "left_padding_availability_mask": False,
        "left_padding_normalized_value": 0.0,
        "overlap_reduction": temporal.overlap_reduction,
        "record_count": len(records),
        "records": records,
        "schedule_identity_sha256": canonical_sha256(basis),
    }


def _factorial_binding(plan: Mapping[str, Any]) -> dict[str, Any]:
    runs = plan.get("runs")
    if type(runs) is not list or not runs:
        raise WorkerSpecificationError("validation plan contains no run factorial")
    run_fields = {
        "schema",
        "plan_identity_sha256",
        "service_run_checkpoint_identity_sha256",
        "service_run_output_identity_sha256",
        "decoder_id",
        "model_seed",
        "q",
        "k",
        "prefix_sha256",
        "dependency_identity_sha256",
        "hyperparameter_identity_sha256",
        "run_identity_sha256",
        "checkpoint_filename",
        "validation_result_filename",
    }
    for record in runs:
        if type(record) is not dict or set(record) != run_fields:
            raise WorkerSpecificationError("validation run differs from the exact schema")
        if record["decoder_id"] not in DECODER_IDS:
            raise WorkerSpecificationError("validation run has an unknown decoder")
        _nonnegative_int(record["model_seed"], label="model seed")
        _positive_int(record["k"], label="retention budget")
        _plain_float(record["q"], label="retention fraction")
        for name in (
            "plan_identity_sha256",
            "service_run_checkpoint_identity_sha256",
            "service_run_output_identity_sha256",
            "prefix_sha256",
            "dependency_identity_sha256",
            "hyperparameter_identity_sha256",
            "run_identity_sha256",
        ):
            _sha256(record[name], label=f"run {name}")
        if (
            type(record["checkpoint_filename"]) is not str
            or not record["checkpoint_filename"].endswith(".pt")
            or type(record["validation_result_filename"]) is not str
            or not record["validation_result_filename"].endswith(".json")
        ):
            raise WorkerSpecificationError("validation run artifact filename is invalid")
    budgets = tuple(sorted({record["k"] for record in runs}))
    seeds = tuple(sorted({record["model_seed"] for record in runs}))
    expected = {
        (decoder_id, seed, k) for decoder_id in DECODER_IDS for seed in seeds for k in budgets
    }
    observed = {(record["decoder_id"], record["model_seed"], record["k"]) for record in runs}
    if observed != expected or len(runs) != len(expected):
        raise WorkerSpecificationError(
            "validation plan is not the complete decoder/seed/budget factorial"
        )
    prefixes: dict[int, str] = {}
    run_ids: set[str] = set()
    checkpoint_names: set[str] = set()
    result_names: set[str] = set()
    for record in runs:
        k = record["k"]
        prefix = record["prefix_sha256"]
        if k in prefixes and prefixes[k] != prefix:
            raise WorkerSpecificationError("decoder arms do not share the same physical prefix")
        prefixes[k] = prefix
        run_ids.add(record["run_identity_sha256"])
        checkpoint_names.add(record["checkpoint_filename"])
        result_names.add(record["validation_result_filename"])
    if (
        len(run_ids) != len(runs)
        or len(checkpoint_names) != len(runs)
        or len(result_names) != len(runs)
    ):
        raise WorkerSpecificationError(
            "deployment-specific models lack unique run/checkpoint/result identities"
        )
    dependencies = plan.get("decoder_dependencies")
    if type(dependencies) is not dict or set(dependencies) != set(DECODER_IDS):
        raise WorkerSpecificationError("decoder dependencies are incomplete")
    dependency_fields = {
        "true_none": {
            "time_features_sha256",
            "spectral_feature_sha256",
            "low_frequency_basis_sha256",
            "graph_support_sha256",
            "graph_messages",
        },
        "spectral_only": {
            "time_features_sha256",
            "spectral_feature_sha256",
            "spectral_manifest_identity_sha256",
            "low_frequency_basis_sha256",
            "graph_support_sha256",
            "graph_messages",
        },
        "train_only_graph_support": {
            "time_features_sha256",
            "spectral_feature_sha256",
            "spectral_manifest_identity_sha256",
            "low_frequency_basis_sha256",
            "graph_support_sha256",
            "graph_manifest_identity_sha256",
            "graph_messages",
        },
    }
    for decoder_id in DECODER_IDS:
        dependency = dependencies[decoder_id]
        if type(dependency) is not dict or set(dependency) != dependency_fields[decoder_id]:
            raise WorkerSpecificationError(f"{decoder_id} dependency schema is invalid")
        expected_semantics = DECODER_SEMANTICS[decoder_id]
        if dependency["graph_messages"] is not expected_semantics["graph_message_passing"]:
            raise WorkerSpecificationError(f"{decoder_id} graph-message semantics differ")
        for name, digest in dependency.items():
            if name == "graph_messages" or digest is None:
                continue
            _sha256(digest, label=f"{decoder_id} {name}")
    none = dependencies["true_none"]
    spectral = dependencies["spectral_only"]
    graph = dependencies["train_only_graph_support"]
    if any(
        none[name] is not None
        for name in (
            "spectral_feature_sha256",
            "low_frequency_basis_sha256",
            "graph_support_sha256",
        )
    ):
        raise WorkerSpecificationError("true-none arm received spectral or graph information")
    if spectral["graph_support_sha256"] is not None:
        raise WorkerSpecificationError("spectral-only arm received graph support")
    if (
        len(
            {
                none["time_features_sha256"],
                spectral["time_features_sha256"],
                graph["time_features_sha256"],
            }
        )
        != 1
    ):
        raise WorkerSpecificationError("decoder arms do not share the same time features")
    for name in (
        "spectral_feature_sha256",
        "spectral_manifest_identity_sha256",
        "low_frequency_basis_sha256",
    ):
        if spectral[name] != graph[name]:
            raise WorkerSpecificationError("spectral and graph arms use different spectra")
    if graph["graph_support_sha256"] is None:
        raise WorkerSpecificationError("graph arm lacks fixed training-only graph support")
    hparams = plan.get("hyperparameters")
    if type(hparams) is not dict or set(hparams) != set(DECODER_IDS):
        raise WorkerSpecificationError("decoder hyperparameters are incomplete")
    artificial_mask_fraction_by_decoder: dict[str, float] = {}
    for decoder_id in DECODER_IDS:
        fraction = _plain_float(
            hparams[decoder_id].get("artificial_mask_fraction"),
            label=f"{decoder_id} artificial-mask fraction",
        )
        if not 0.0 < fraction < 1.0:
            raise WorkerSpecificationError("artificial-mask fraction is outside (0, 1)")
        artificial_mask_fraction_by_decoder[decoder_id] = fraction
    for record in runs:
        decoder_id = record["decoder_id"]
        if record["dependency_identity_sha256"] != canonical_sha256(dependencies[decoder_id]):
            raise WorkerSpecificationError("run dependency identity differs from its arm")
        if record["hyperparameter_identity_sha256"] != canonical_sha256(hparams[decoder_id]):
            raise WorkerSpecificationError("run hyperparameter identity differs from its arm")
        if record["plan_identity_sha256"] != plan.get("plan_identity_sha256"):
            raise WorkerSpecificationError("run plan identity differs from its parent plan")
    decoder_order = {decoder_id: index for index, decoder_id in enumerate(DECODER_IDS)}
    ordered_runs = sorted(
        runs,
        key=lambda record: (
            decoder_order[record["decoder_id"]],
            record["model_seed"],
            record["k"],
        ),
    )
    return {
        "artificial_mask_fraction_by_decoder": artificial_mask_fraction_by_decoder,
        "budget_count": len(budgets),
        "budgets": list(budgets),
        "decoder_dependencies": dependencies,
        "decoder_ids": list(DECODER_IDS),
        "decoder_semantics": DECODER_SEMANTICS,
        "model_count": len(runs),
        "model_seeds": list(seeds),
        "one_model_per_decoder_seed_budget": True,
        "physical_prefixes": [{"k": k, "prefix_sha256": prefixes[k]} for k in budgets],
        "run_bindings": ordered_runs,
        "shared_physical_prefix_across_arms": True,
        "training_regime": PRIMARY_TRAINING_REGIME,
        "warm_start_or_parameter_sharing_across_budgets": False,
    }


def _validate_materialization(plan: Mapping[str, Any], value: WorkerMaterialization) -> None:
    if type(value) is not WorkerMaterialization:
        raise WorkerSpecificationError("all worker choices must be explicitly materialized")
    if (
        value.temporal.estimand_track != CORE_ESTIMAND_TRACK
        or value.temporal.target_semantics != CORE_TARGET_SEMANTICS
    ):
        raise WorkerSpecificationError(
            "Core v1 authorizes only later-block concurrent state reconstruction; "
            "forecasting requires a distinct v2 specification, curve, and minimum budget"
        )
    code = plan.get("code_environment")
    if type(code) is not dict:
        raise WorkerSpecificationError("validation plan lacks code/environment identities")
    if code.get("worker_source_sha256") != value.architecture.worker_source_sha256:
        raise WorkerSpecificationError("materialized worker source differs from the frozen plan")
    if code.get("model_source_sha256") != value.architecture.model_source_sha256:
        raise WorkerSpecificationError("materialized model source differs from the frozen plan")
    hparams = plan.get("hyperparameters")
    if type(hparams) is not dict or set(hparams) != set(DECODER_IDS):
        raise WorkerSpecificationError("validation plan hyperparameters are incomplete")
    for decoder_id in DECODER_IDS:
        record = hparams[decoder_id]
        if record.get("precision") != value.determinism.dtype:
            raise WorkerSpecificationError("runtime dtype differs from the frozen hyperparameters")
        if record.get("deterministic_algorithms") is not value.determinism.deterministic_algorithms:
            raise WorkerSpecificationError("deterministic algorithms differ from the frozen plan")
        if record.get("optimizer") != "adamw" or record.get("scheduler") != "none":
            raise WorkerSpecificationError("optimizer/scheduler differ from the formal worker")
        if record.get("artificial_mask_policy") != "uniform_observed_targets_without_replacement":
            raise WorkerSpecificationError("artificial-mask policy differs from the frozen plan")
        if record.get("artificial_mask_seed_derivation") != "sha256_run_seed_epoch_batch":
            raise WorkerSpecificationError(
                "artificial-mask seed family differs from the frozen plan"
            )
        if record.get("artificial_mask_scope") != "training_inputs_only":
            raise WorkerSpecificationError("artificial masking escaped the training partition")
        if record.get("normalization") != "training_observed_nodewise_zscore":
            raise WorkerSpecificationError("normalization differs from the training-only rule")
        if record.get("validation_target_scope") != "real_observation_mask_only":
            raise WorkerSpecificationError("validation target missingness semantics differ")
        if record.get("loss") != "observed_target_mse":
            raise WorkerSpecificationError("training loss differs from observed-target MSE")
        if record.get("checkpoint_selection_metric") != "validation_observed_rmse":
            raise WorkerSpecificationError("checkpoint metric differs from the frozen plan")


def _plan_from_frozen_bytes(raw: bytes) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise WorkerSpecificationError("frozen validation plan must be immutable bytes")
    try:
        plan = _TRUSTED_TRANSFORMER.load_canonical_json_bytes(raw)
    except _TRUSTED_TRANSFORMER.ContractError as exc:
        raise WorkerSpecificationError(f"invalid frozen validation plan bytes: {exc}") from exc
    if plan.get("schema") != _TRUSTED_TRANSFORMER.CONTRACT:
        raise WorkerSpecificationError("worker received a non-Transformer validation plan")
    return plan


def _independently_verify_validation_plan(
    *,
    frozen_validation_plan_bytes: bytes,
    expected_contract_identity_sha256: str,
    validation_plan_verification_inputs: Mapping[str, Any],
) -> dict[str, Any]:
    if type(validation_plan_verification_inputs) is not dict:
        raise WorkerSpecificationError("validation verification inputs must be a plain dictionary")
    trusted_inputs = dict(validation_plan_verification_inputs)
    expected_hparams = trusted_inputs.get("expected_hyperparameters")
    if type(expected_hparams) is dict:
        converted_hparams: dict[str, Any] = {}
        for decoder_id, value in expected_hparams.items():
            try:
                fields = asdict(value) if hasattr(value, "__dataclass_fields__") else value
                converted_hparams[decoder_id] = _TRUSTED_TRANSFORMER.TransformerHyperparameters(
                    **fields
                )
            except (TypeError, ValueError) as exc:
                raise WorkerSpecificationError(
                    "expected Transformer hyperparameters cannot be authenticated"
                ) from exc
        trusted_inputs["expected_hyperparameters"] = converted_hparams
    expected_environment = trusted_inputs.get("expected_code_environment")
    if expected_environment is not None:
        try:
            environment_fields = (
                asdict(expected_environment)
                if hasattr(expected_environment, "__dataclass_fields__")
                else expected_environment
            )
            trusted_inputs["expected_code_environment"] = (
                _TRUSTED_TRANSFORMER.CodeEnvironmentIdentity(**environment_fields)
            )
        except (TypeError, ValueError) as exc:
            raise WorkerSpecificationError(
                "expected code/environment identity cannot be authenticated"
            ) from exc
    try:
        return _TRUSTED_TRANSFORMER.verify_frozen_validation_plan(
            frozen_validation_plan_bytes,
            expected_contract_identity_sha256=_sha256(
                expected_contract_identity_sha256,
                label="expected validation contract identity",
            ),
            **trusted_inputs,
        )
    except (_TRUSTED_TRANSFORMER.ContractError, TypeError) as exc:
        raise WorkerSpecificationError(
            f"formal validation plan verification failed: {exc}"
        ) from exc


def build_worker_specification(
    *,
    frozen_validation_plan_bytes: bytes,
    expected_validation_contract_identity_sha256: str,
    independently_expected_selected_input_receipt_set_identity_sha256: str,
    frozen_selected_input_receipt_manifest_bytes: bytes,
    independently_expected_selected_input_receipt_manifest_file_sha256: str,
    frozen_selected_input_slicer_source_bytes: bytes,
    independently_expected_selected_input_slicer_source_sha256: str,
    frozen_selected_input_slicer_verifier_source_bytes: bytes,
    independently_expected_selected_input_slicer_verifier_source_sha256: str,
    independently_expected_selected_input_slicer_contract_identity_sha256: str,
    frozen_decoder_coordinate_source_bytes: bytes,
    frozen_decoder_coordinate_contract_bytes: bytes,
    independently_expected_decoder_coordinate_source_sha256: str,
    independently_expected_decoder_coordinate_contract_file_sha256: str,
    independently_expected_decoder_coordinate_contract_identity_sha256: str,
    independently_expected_decoder_coordinate_plan_identity_sha256: str,
    decoder_coordinate_verification_inputs: Mapping[str, Any],
    validation_plan_verification_inputs: Mapping[str, Any],
    materialization: WorkerMaterialization,
    train_time_ticks: np.ndarray,
    validation_time_ticks: np.ndarray,
) -> dict[str, Any]:
    """Build a non-executing worker specification after full upstream verification."""

    upstreams = verify_frozen_upstreams()
    plan = _independently_verify_validation_plan(
        frozen_validation_plan_bytes=frozen_validation_plan_bytes,
        expected_contract_identity_sha256=expected_validation_contract_identity_sha256,
        validation_plan_verification_inputs=validation_plan_verification_inputs,
    )
    _validate_materialization(plan, materialization)
    provenance = materialization.selected_input_provenance
    selected_input_receipts = derive_selected_input_receipt_set(
        plan=plan,
        train_observations=validation_plan_verification_inputs["train_observations"],
        train_real_observation_mask=validation_plan_verification_inputs["train_observation_mask"],
        validation_observations=validation_plan_verification_inputs["validation_observations"],
        validation_real_observation_mask=validation_plan_verification_inputs[
            "validation_observation_mask"
        ],
        slicer_source_sha256=provenance.slicer_source_sha256,
        slicer_verifier_source_sha256=provenance.slicer_verifier_source_sha256,
        slicer_contract_identity_sha256=provenance.slicer_contract_identity_sha256,
    )
    external_slice_identity = _sha256(
        independently_expected_selected_input_receipt_set_identity_sha256,
        label="independently expected selected-input receipt-set identity",
    )
    if (
        selected_input_receipts["receipt_set_identity_sha256"]
        != provenance.expected_receipt_set_identity_sha256
        or selected_input_receipts["receipt_set_identity_sha256"] != external_slice_identity
    ):
        raise WorkerSpecificationError(
            "selected-input slices differ from the independently fixed receipt set"
        )
    _verify_selected_input_receipt_set_structure(
        plan=plan,
        receipt_set=selected_input_receipts,
        materialization=provenance,
        independently_expected_identity_sha256=external_slice_identity,
        frozen_receipt_manifest_bytes=frozen_selected_input_receipt_manifest_bytes,
        independently_expected_manifest_file_sha256=(
            independently_expected_selected_input_receipt_manifest_file_sha256
        ),
        frozen_slicer_source_bytes=frozen_selected_input_slicer_source_bytes,
        independently_expected_slicer_source_sha256=(
            independently_expected_selected_input_slicer_source_sha256
        ),
        frozen_slicer_verifier_source_bytes=(frozen_selected_input_slicer_verifier_source_bytes),
        independently_expected_slicer_verifier_source_sha256=(
            independently_expected_selected_input_slicer_verifier_source_sha256
        ),
        independently_expected_slicer_contract_identity_sha256=(
            independently_expected_selected_input_slicer_contract_identity_sha256
        ),
        train_observations=validation_plan_verification_inputs["train_observations"],
        train_real_observation_mask=validation_plan_verification_inputs["train_observation_mask"],
        validation_observations=validation_plan_verification_inputs["validation_observations"],
        validation_real_observation_mask=validation_plan_verification_inputs[
            "validation_observation_mask"
        ],
    )
    decoder_coordinate_binding = _verify_decoder_coordinate_binding(
        plan=plan,
        materialization=materialization.decoder_coordinate,
        frozen_source_bytes=frozen_decoder_coordinate_source_bytes,
        frozen_contract_bytes=frozen_decoder_coordinate_contract_bytes,
        independently_expected_source_sha256=(
            independently_expected_decoder_coordinate_source_sha256
        ),
        independently_expected_contract_file_sha256=(
            independently_expected_decoder_coordinate_contract_file_sha256
        ),
        independently_expected_contract_identity_sha256=(
            independently_expected_decoder_coordinate_contract_identity_sha256
        ),
        independently_expected_plan_identity_sha256=(
            independently_expected_decoder_coordinate_plan_identity_sha256
        ),
        verification_inputs=decoder_coordinate_verification_inputs,
    )
    split = validation_plan_verification_inputs["validation_manifest"]["split"]
    train_ticks = _ticks(
        train_time_ticks,
        expected_count=split["train_count"],
        expected_sha256=materialization.temporal.expected_train_time_ticks_sha256,
        domain="stage2_transformer_training_time_ticks_v1",
        label="training",
    )
    validation_axis = _TRUSTED_BUNDLE.make_validation_time_axis_structure(
        validation_time_ticks.tolist(), nominal_step=materialization.temporal.nominal_step
    )
    if (
        validation_axis["identity_sha256"]
        != materialization.temporal.expected_validation_time_axis_sha256
    ):
        raise WorkerSpecificationError("validation time axis differs from the external identity")
    validation_ticks = _ticks(
        validation_time_ticks,
        expected_count=split["validation_count"],
        expected_sha256=_TRUSTED_SERVICE.array_sha256(
            np.asarray(validation_time_ticks, dtype="<i8"),
            domain="stage2_transformer_validation_time_ticks_v1",
        ),
        domain="stage2_transformer_validation_time_ticks_v1",
        label="validation",
    )
    if np.intersect1d(train_ticks, validation_ticks).size:
        raise WorkerSpecificationError("training and validation time axes overlap")
    if int(train_ticks[-1]) >= int(validation_ticks[0]):
        raise WorkerSpecificationError("formal worker requires training to precede validation")

    combined = np.concatenate((train_ticks, validation_ticks)).astype("<i8", copy=False)
    schedules: dict[str, Any] = {}
    for decoder_id in DECODER_IDS:
        hp = plan["hyperparameters"][decoder_id]
        train_schedule = _window_schedule(
            train_ticks,
            target_begin=0,
            target_end=len(train_ticks),
            history_steps=hp["history_steps"],
            prediction_horizon=hp["prediction_horizon"],
            stride=hp["train_stride"],
            temporal=materialization.temporal,
            require_full_coverage=False,
        )
        validation_schedule = _window_schedule(
            combined,
            target_begin=len(train_ticks),
            target_end=len(combined),
            history_steps=hp["history_steps"],
            prediction_horizon=hp["prediction_horizon"],
            stride=hp["validation_stride"],
            temporal=materialization.temporal,
            require_full_coverage=True,
        )
        schedules[decoder_id] = {
            "history_steps": hp["history_steps"],
            "prediction_horizon": hp["prediction_horizon"],
            "train": train_schedule,
            "training_stride": hp["train_stride"],
            "validation": validation_schedule,
            "validation_stride": hp["validation_stride"],
        }

    materialized = _plain(asdict(materialization))
    assert type(materialized) is dict
    plan_bytes_sha = hashlib.sha256(frozen_validation_plan_bytes).hexdigest()
    basis: dict[str, Any] = {
        "architecture_and_training": materialized,
        "artifact_contract": {
            "artifact_schema": _TRUSTED_BUNDLE.PREDICTION_ARTIFACT_SCHEMA,
            "artifact_publication_status": (
                "disabled_until_external_worker_checkpoint_restore_is_independently_attested"
            ),
            "complete_original_unit_shape": [split["validation_count"], plan["n_nodes"]],
            "observation_indexed": True,
            "prediction_semantics": PREDICTION_SEMANTICS,
            "retained_truth_substitution_location": "downstream_service_evaluator_only",
            "scalar_validation_result_remains_separate": True,
            "one_prediction_artifact_and_receipt_per_run": True,
            "execution_receipt_verifier_implementation_identity_sha256": (
                EXECUTION_VERIFIER_IMPLEMENTATION_IDENTITY_SHA256
            ),
            "execution_receipt_verifier_source_sha256": EXECUTION_VERIFIER_SOURCE_SHA256,
            "stage1_guidance_identity_sha256": canonical_sha256(plan["stage1_guidance"]),
            "training_reference": "per_node_training_real_observation_mean_original_units",
        },
        "data_binding": {
            "sealed_holdout_index_sha256": split["sealed_holdout_index_sha256"],
            "train_time_ticks": _array_record(
                train_ticks, domain="stage2_transformer_training_time_ticks_v1"
            ),
            "validation_time_axis": validation_axis,
            "validation_time_ticks": _array_record(
                validation_ticks, domain="stage2_transformer_validation_time_ticks_v1"
            ),
            "visibility_contract": DATA_VISIBILITY_CONTRACT,
        },
        "decoder_coordinate_binding": decoder_coordinate_binding,
        "factorial_binding": _factorial_binding(plan),
        "frozen_upstream_sources": upstreams,
        "network_access": False,
        "phase": "validation_only",
        "scientific_launch": False,
        "schema": SPECIFICATION_SCHEMA,
        "model_io_contract": MODEL_IO_CONTRACT,
        "selected_input_provenance": selected_input_receipts,
        "secondary_boundary": {
            "authorized_by_this_specification": False,
            "curve_mixing_with_primary_forbidden": True,
            "minimum_budget_must_be_selected_separately": True,
            "required_regime": SECONDARY_TRAINING_REGIME,
            "required_target_semantics": SECONDARY_TARGET_SEMANTICS,
            "requires_distinct_plan_and_specification_identity": True,
            "status": "separate_secondary_contract_required",
        },
        "temporal_schedules": schedules,
        "validation_plan_bytes_sha256": plan_bytes_sha,
        "validation_plan_contract_identity_sha256": plan["contract_identity_sha256"],
        "validation_plan_identity_sha256": plan["plan_identity_sha256"],
    }
    specification = {**basis, "specification_identity_sha256": canonical_sha256(basis)}
    verify_worker_specification(
        specification,
        expected_specification_identity_sha256=specification["specification_identity_sha256"],
        frozen_validation_plan_bytes=frozen_validation_plan_bytes,
        validation_plan_verification_inputs=validation_plan_verification_inputs,
        independently_expected_selected_input_receipt_set_identity_sha256=(external_slice_identity),
        frozen_selected_input_receipt_manifest_bytes=(frozen_selected_input_receipt_manifest_bytes),
        independently_expected_selected_input_receipt_manifest_file_sha256=(
            independently_expected_selected_input_receipt_manifest_file_sha256
        ),
        frozen_selected_input_slicer_source_bytes=frozen_selected_input_slicer_source_bytes,
        independently_expected_selected_input_slicer_source_sha256=(
            independently_expected_selected_input_slicer_source_sha256
        ),
        frozen_selected_input_slicer_verifier_source_bytes=(
            frozen_selected_input_slicer_verifier_source_bytes
        ),
        independently_expected_selected_input_slicer_verifier_source_sha256=(
            independently_expected_selected_input_slicer_verifier_source_sha256
        ),
        independently_expected_selected_input_slicer_contract_identity_sha256=(
            independently_expected_selected_input_slicer_contract_identity_sha256
        ),
        selected_input_verification_arrays={
            "train_observations": validation_plan_verification_inputs["train_observations"],
            "train_real_observation_mask": validation_plan_verification_inputs[
                "train_observation_mask"
            ],
            "validation_observations": validation_plan_verification_inputs[
                "validation_observations"
            ],
            "validation_real_observation_mask": validation_plan_verification_inputs[
                "validation_observation_mask"
            ],
        },
        frozen_decoder_coordinate_source_bytes=frozen_decoder_coordinate_source_bytes,
        frozen_decoder_coordinate_contract_bytes=frozen_decoder_coordinate_contract_bytes,
        independently_expected_decoder_coordinate_source_sha256=(
            independently_expected_decoder_coordinate_source_sha256
        ),
        independently_expected_decoder_coordinate_contract_file_sha256=(
            independently_expected_decoder_coordinate_contract_file_sha256
        ),
        independently_expected_decoder_coordinate_contract_identity_sha256=(
            independently_expected_decoder_coordinate_contract_identity_sha256
        ),
        independently_expected_decoder_coordinate_plan_identity_sha256=(
            independently_expected_decoder_coordinate_plan_identity_sha256
        ),
        decoder_coordinate_verification_inputs=decoder_coordinate_verification_inputs,
        train_time_ticks=train_ticks,
        validation_time_ticks=validation_ticks,
    )
    return specification


_SPECIFICATION_FIELDS = {
    "architecture_and_training",
    "artifact_contract",
    "data_binding",
    "decoder_coordinate_binding",
    "factorial_binding",
    "frozen_upstream_sources",
    "network_access",
    "phase",
    "scientific_launch",
    "schema",
    "model_io_contract",
    "selected_input_provenance",
    "secondary_boundary",
    "specification_identity_sha256",
    "temporal_schedules",
    "validation_plan_bytes_sha256",
    "validation_plan_contract_identity_sha256",
    "validation_plan_identity_sha256",
}


def verify_worker_specification(
    specification: Mapping[str, Any],
    *,
    expected_specification_identity_sha256: str,
    frozen_validation_plan_bytes: bytes,
    validation_plan_verification_inputs: Mapping[str, Any],
    independently_expected_selected_input_receipt_set_identity_sha256: str,
    frozen_selected_input_receipt_manifest_bytes: bytes,
    independently_expected_selected_input_receipt_manifest_file_sha256: str,
    frozen_selected_input_slicer_source_bytes: bytes,
    independently_expected_selected_input_slicer_source_sha256: str,
    frozen_selected_input_slicer_verifier_source_bytes: bytes,
    independently_expected_selected_input_slicer_verifier_source_sha256: str,
    independently_expected_selected_input_slicer_contract_identity_sha256: str,
    selected_input_verification_arrays: Mapping[str, np.ndarray],
    frozen_decoder_coordinate_source_bytes: bytes,
    frozen_decoder_coordinate_contract_bytes: bytes,
    independently_expected_decoder_coordinate_source_sha256: str,
    independently_expected_decoder_coordinate_contract_file_sha256: str,
    independently_expected_decoder_coordinate_contract_identity_sha256: str,
    independently_expected_decoder_coordinate_plan_identity_sha256: str,
    decoder_coordinate_verification_inputs: Mapping[str, Any],
    train_time_ticks: np.ndarray,
    validation_time_ticks: np.ndarray,
) -> dict[str, Any]:
    """Recheck immutable identities and derived schedules without training."""

    if type(specification) is not dict or set(specification) != _SPECIFICATION_FIELDS:
        raise WorkerSpecificationError("worker specification differs from the exact schema")
    claimed = _sha256(
        specification.get("specification_identity_sha256"),
        label="worker specification identity",
    )
    if claimed != _sha256(
        expected_specification_identity_sha256,
        label="independently expected worker specification identity",
    ):
        raise WorkerSpecificationError("worker specification differs from the expected identity")
    basis = dict(specification)
    del basis["specification_identity_sha256"]
    if canonical_sha256(basis) != claimed:
        raise WorkerSpecificationError("worker specification identity mismatch")
    if (
        specification["schema"] != SPECIFICATION_SCHEMA
        or specification["phase"] != "validation_only"
    ):
        raise WorkerSpecificationError("worker specification schema or partition is invalid")
    if (
        specification["scientific_launch"] is not False
        or specification["network_access"] is not False
    ):
        raise WorkerSpecificationError(
            "a local specification cannot authorize execution or network"
        )
    if verify_frozen_upstreams() != specification["frozen_upstream_sources"]:
        raise WorkerSpecificationError("worker specification upstream binding mismatch")
    if type(frozen_validation_plan_bytes) is not bytes:
        raise WorkerSpecificationError("frozen validation plan must be immutable bytes")
    if (
        hashlib.sha256(frozen_validation_plan_bytes).hexdigest()
        != specification["validation_plan_bytes_sha256"]
    ):
        raise WorkerSpecificationError("worker specification is bound to other plan bytes")
    plan = _independently_verify_validation_plan(
        frozen_validation_plan_bytes=frozen_validation_plan_bytes,
        expected_contract_identity_sha256=specification["validation_plan_contract_identity_sha256"],
        validation_plan_verification_inputs=validation_plan_verification_inputs,
    )
    if (
        plan["contract_identity_sha256"]
        != specification["validation_plan_contract_identity_sha256"]
        or plan["plan_identity_sha256"] != specification["validation_plan_identity_sha256"]
    ):
        raise WorkerSpecificationError("worker specification plan identity mismatch")
    materialization = _load_materialization(specification["architecture_and_training"])
    _validate_materialization(plan, materialization)
    selected_array_fields = {
        "train_observations",
        "train_real_observation_mask",
        "validation_observations",
        "validation_real_observation_mask",
    }
    if (
        type(selected_input_verification_arrays) is not dict
        or set(selected_input_verification_arrays) != selected_array_fields
    ):
        raise WorkerSpecificationError(
            "selected-input verification arrays differ from exact schema"
        )
    _verify_selected_input_receipt_set_structure(
        plan=plan,
        receipt_set=specification["selected_input_provenance"],
        materialization=materialization.selected_input_provenance,
        independently_expected_identity_sha256=(
            independently_expected_selected_input_receipt_set_identity_sha256
        ),
        frozen_receipt_manifest_bytes=frozen_selected_input_receipt_manifest_bytes,
        independently_expected_manifest_file_sha256=(
            independently_expected_selected_input_receipt_manifest_file_sha256
        ),
        frozen_slicer_source_bytes=frozen_selected_input_slicer_source_bytes,
        independently_expected_slicer_source_sha256=(
            independently_expected_selected_input_slicer_source_sha256
        ),
        frozen_slicer_verifier_source_bytes=(frozen_selected_input_slicer_verifier_source_bytes),
        independently_expected_slicer_verifier_source_sha256=(
            independently_expected_selected_input_slicer_verifier_source_sha256
        ),
        independently_expected_slicer_contract_identity_sha256=(
            independently_expected_selected_input_slicer_contract_identity_sha256
        ),
        train_observations=selected_input_verification_arrays["train_observations"],
        train_real_observation_mask=selected_input_verification_arrays[
            "train_real_observation_mask"
        ],
        validation_observations=selected_input_verification_arrays["validation_observations"],
        validation_real_observation_mask=selected_input_verification_arrays[
            "validation_real_observation_mask"
        ],
    )
    decoder_binding = _verify_decoder_coordinate_binding(
        plan=plan,
        materialization=materialization.decoder_coordinate,
        frozen_source_bytes=frozen_decoder_coordinate_source_bytes,
        frozen_contract_bytes=frozen_decoder_coordinate_contract_bytes,
        independently_expected_source_sha256=(
            independently_expected_decoder_coordinate_source_sha256
        ),
        independently_expected_contract_file_sha256=(
            independently_expected_decoder_coordinate_contract_file_sha256
        ),
        independently_expected_contract_identity_sha256=(
            independently_expected_decoder_coordinate_contract_identity_sha256
        ),
        independently_expected_plan_identity_sha256=(
            independently_expected_decoder_coordinate_plan_identity_sha256
        ),
        verification_inputs=decoder_coordinate_verification_inputs,
    )
    if decoder_binding != specification["decoder_coordinate_binding"]:
        raise WorkerSpecificationError("decoder-coordinate binding mismatch")
    temporal = materialization.temporal
    train = _ticks(
        train_time_ticks,
        expected_count=plan["data_binding"]["train_observations"]["shape"][0],
        expected_sha256=temporal.expected_train_time_ticks_sha256,
        domain="stage2_transformer_training_time_ticks_v1",
        label="training",
    )
    validation_axis = _TRUSTED_BUNDLE.make_validation_time_axis_structure(
        validation_time_ticks.tolist(), nominal_step=temporal.nominal_step
    )
    if validation_axis["identity_sha256"] != temporal.expected_validation_time_axis_sha256:
        raise WorkerSpecificationError(
            "validation time axis differs from its independently materialized identity"
        )
    if validation_axis != specification["data_binding"]["validation_time_axis"]:
        raise WorkerSpecificationError("validation time-axis structure mismatch")
    validation = _ticks(
        validation_time_ticks,
        expected_count=plan["data_binding"]["validation_observations"]["shape"][0],
        expected_sha256=specification["data_binding"]["validation_time_ticks"]["sha256"],
        domain="stage2_transformer_validation_time_ticks_v1",
        label="validation",
    )
    if specification["data_binding"]["train_time_ticks"] != _array_record(
        train, domain="stage2_transformer_training_time_ticks_v1"
    ):
        raise WorkerSpecificationError("training time-axis record mismatch")
    if specification["data_binding"]["validation_time_ticks"] != _array_record(
        validation, domain="stage2_transformer_validation_time_ticks_v1"
    ):
        raise WorkerSpecificationError("validation time-axis record mismatch")
    if specification["data_binding"]["visibility_contract"] != DATA_VISIBILITY_CONTRACT:
        raise WorkerSpecificationError("train/validation visibility contract was weakened")
    if set(specification["data_binding"]) != {
        "sealed_holdout_index_sha256",
        "train_time_ticks",
        "validation_time_axis",
        "validation_time_ticks",
        "visibility_contract",
    }:
        raise WorkerSpecificationError("worker data binding differs from exact schema")
    combined = np.concatenate((train, validation)).astype("<i8", copy=False)
    expected_schedules: dict[str, Any] = {}
    for decoder_id in DECODER_IDS:
        hp = plan["hyperparameters"][decoder_id]
        expected_schedules[decoder_id] = {
            "history_steps": hp["history_steps"],
            "prediction_horizon": hp["prediction_horizon"],
            "train": _window_schedule(
                train,
                target_begin=0,
                target_end=len(train),
                history_steps=hp["history_steps"],
                prediction_horizon=hp["prediction_horizon"],
                stride=hp["train_stride"],
                temporal=temporal,
                require_full_coverage=False,
            ),
            "training_stride": hp["train_stride"],
            "validation": _window_schedule(
                combined,
                target_begin=len(train),
                target_end=len(combined),
                history_steps=hp["history_steps"],
                prediction_horizon=hp["prediction_horizon"],
                stride=hp["validation_stride"],
                temporal=temporal,
                require_full_coverage=True,
            ),
            "validation_stride": hp["validation_stride"],
        }
    if expected_schedules != specification["temporal_schedules"]:
        raise WorkerSpecificationError(
            "worker temporal schedules differ from the materialized axes"
        )
    if _factorial_binding(plan) != specification["factorial_binding"]:
        raise WorkerSpecificationError("worker factorial binding mismatch")
    expected_artifact_contract = {
        "artifact_schema": _TRUSTED_BUNDLE.PREDICTION_ARTIFACT_SCHEMA,
        "artifact_publication_status": (
            "disabled_until_external_worker_checkpoint_restore_is_independently_attested"
        ),
        "complete_original_unit_shape": [
            plan["data_binding"]["validation_observations"]["shape"][0],
            plan["n_nodes"],
        ],
        "observation_indexed": True,
        "prediction_semantics": PREDICTION_SEMANTICS,
        "retained_truth_substitution_location": "downstream_service_evaluator_only",
        "scalar_validation_result_remains_separate": True,
        "one_prediction_artifact_and_receipt_per_run": True,
        "execution_receipt_verifier_implementation_identity_sha256": (
            EXECUTION_VERIFIER_IMPLEMENTATION_IDENTITY_SHA256
        ),
        "execution_receipt_verifier_source_sha256": EXECUTION_VERIFIER_SOURCE_SHA256,
        "stage1_guidance_identity_sha256": canonical_sha256(plan["stage1_guidance"]),
        "training_reference": "per_node_training_real_observation_mean_original_units",
    }
    if specification["artifact_contract"] != expected_artifact_contract:
        raise WorkerSpecificationError("prediction artifact contract was changed")
    if specification["model_io_contract"] != MODEL_IO_CONTRACT:
        raise WorkerSpecificationError("model input/output contract was changed")
    secondary = specification["secondary_boundary"]
    if secondary != {
        "authorized_by_this_specification": False,
        "curve_mixing_with_primary_forbidden": True,
        "minimum_budget_must_be_selected_separately": True,
        "required_regime": SECONDARY_TRAINING_REGIME,
        "required_target_semantics": SECONDARY_TARGET_SEMANTICS,
        "requires_distinct_plan_and_specification_identity": True,
        "status": "separate_secondary_contract_required",
    }:
        raise WorkerSpecificationError("multi-budget secondary boundary was weakened")
    return plan


_ARTIFICIAL_MASK_CANDIDATE_DOMAIN = (
    "c_order_batch_target_rows_by_complete_node_order_intersect_"
    "ranking_prefix_and_training_real_observation_mask"
)


def _derive_artificial_mask_evidence_from_verified(
    *,
    plan: Mapping[str, Any],
    run: Mapping[str, Any],
    training_real_observation_mask: np.ndarray,
    batch_target_row_indices: np.ndarray,
    epoch_index: int,
    batch_index: int,
    materialization: ArtificialMaskMaterialization,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Derive one exact batch mask and its canonical, fully inspectable record."""

    run_sha = _sha256(run.get("run_identity_sha256"), label="run identity")
    model_seed = run.get("model_seed")
    coordinates = (model_seed, epoch_index, batch_index)
    for label, value in zip(("model seed", "epoch", "batch"), coordinates, strict=True):
        _nonnegative_int(value, label=label)
        if value >= 2**64:
            raise WorkerSpecificationError(f"{label} exceeds unsigned 64-bit range")
    real_mask = training_real_observation_mask
    if type(real_mask) is not np.ndarray or real_mask.dtype != np.bool_ or real_mask.ndim != 2:
        raise WorkerSpecificationError("artificial-mask source must be an exact boolean matrix")
    if (
        type(batch_target_row_indices) is not np.ndarray
        or batch_target_row_indices.ndim != 1
        or batch_target_row_indices.dtype != np.dtype("<i8")
        or len(batch_target_row_indices) == 0
    ):
        raise WorkerSpecificationError(
            "artificial-mask batch target rows must be nonempty signed-int64 indices"
        )
    target_rows = np.array(batch_target_row_indices, dtype="<i8", copy=True, order="C", subok=False)
    if (
        int(target_rows[0]) < 0
        or int(target_rows[-1]) >= real_mask.shape[0]
        or any(
            int(target_rows[index]) <= int(target_rows[index - 1])
            for index in range(1, len(target_rows))
        )
    ):
        raise WorkerSpecificationError(
            "artificial-mask batch target rows must be strictly increasing in training"
        )
    try:
        complete = _TRUSTED_RANKING.validate_complete_ranking(
            plan["stage1_guidance"]["complete_ranking"]
        )
    except (KeyError, _TRUSTED_RANKING.RankingContractError) as exc:
        raise WorkerSpecificationError("artificial-mask ranking is invalid") from exc
    retained_nodes = np.asarray(complete[: run["k"]], dtype="<i8")
    prefix_sha = _TRUSTED_RANKING.ordered_prefix_sha256(complete, run["k"])
    if prefix_sha != run.get("prefix_sha256"):
        raise WorkerSpecificationError("artificial-mask run prefix differs")
    candidate_mask = np.zeros((len(target_rows), plan["n_nodes"]), dtype=np.bool_)
    candidate_mask[:, retained_nodes] = real_mask[target_rows][:, retained_nodes]
    candidates = np.flatnonzero(candidate_mask.reshape(-1, order="C")).astype("<i8")
    fraction = _plain_float(
        plan["hyperparameters"][run["decoder_id"]]["artificial_mask_fraction"],
        label="verified artificial-mask fraction",
    )
    if not 0.0 <= fraction <= 1.0:
        raise WorkerSpecificationError("verified artificial-mask fraction is outside [0,1]")
    exact = fraction * len(candidates)
    count = math.floor(exact) if materialization.count_rounding == "floor" else math.ceil(exact)
    preimage = bytearray(b"stage2_transformer_artificial_mask_v1\0")
    preimage.extend(run_sha.encode("ascii"))
    for value in coordinates:
        preimage.extend(int(value).to_bytes(8, "little", signed=False))
    seed = int.from_bytes(hashlib.sha256(preimage).digest()[:8], "little", signed=False)
    if count:
        rng = np.random.Generator(np.random.PCG64(seed))
        selected = np.sort(rng.choice(candidates, size=count, replace=False)).astype("<i8")
    else:
        selected = np.empty(0, dtype="<i8")
    selected.setflags(write=False)
    evidence_basis = {
        "artificial_mask_flat_indices": selected.astype(int).tolist(),
        "artificial_mask_flat_indices_sha256": _TRUSTED_SERVICE.index_sha256(
            selected, domain="stage2_transformer_batch_artificial_mask_flat_indices_v1"
        ),
        "artificial_mask_fraction": fraction,
        "artificial_mask_seed_uint64": seed,
        "candidate_count": int(len(candidates)),
        "candidate_domain": _ARTIFICIAL_MASK_CANDIDATE_DOMAIN,
        "count_rounding": materialization.count_rounding,
        "masked_count": int(count),
        "target_row_indices": target_rows.astype(int).tolist(),
        "target_row_indices_sha256": _TRUSTED_SERVICE.index_sha256(
            target_rows, domain="stage2_transformer_batch_target_row_indices_v1"
        ),
    }
    return selected, evidence_basis


def derive_artificial_mask_flat_indices(
    *,
    specification: Mapping[str, Any],
    expected_specification_identity_sha256: str,
    frozen_validation_plan_bytes: bytes,
    worker_verification_inputs: Mapping[str, Any],
    run_identity_sha256: str,
    training_real_observation_mask: np.ndarray,
    batch_target_row_indices: np.ndarray,
    epoch_index: int,
    batch_index: int,
) -> np.ndarray:
    """Derive candidates only from a verified run, prefix, batch and real mask."""

    if type(worker_verification_inputs) is not dict:
        raise WorkerSpecificationError("worker verification inputs must be a plain dictionary")
    try:
        plan = verify_worker_specification(
            specification,
            expected_specification_identity_sha256=expected_specification_identity_sha256,
            frozen_validation_plan_bytes=frozen_validation_plan_bytes,
            **dict(worker_verification_inputs),
        )
    except TypeError as exc:
        raise WorkerSpecificationError("worker verification input schema is invalid") from exc
    run_sha = _sha256(run_identity_sha256, label="run identity")
    matches = [run for run in plan["runs"] if run["run_identity_sha256"] == run_sha]
    if len(matches) != 1:
        raise WorkerSpecificationError("artificial masking requires one verified plan run")
    run = matches[0]
    data = plan["data_binding"]
    real_mask = _assert_bound_array(
        training_real_observation_mask,
        data["train_real_observation_mask"],
        domain="training_observation_mask_v1",
        label="artificial-mask training real-observation mask",
        require_bool=True,
    )
    materialization = _load_materialization(
        specification["architecture_and_training"]
    ).artificial_mask
    selected, _ = _derive_artificial_mask_evidence_from_verified(
        plan=plan,
        run=run,
        training_real_observation_mask=real_mask,
        batch_target_row_indices=batch_target_row_indices,
        epoch_index=epoch_index,
        batch_index=batch_index,
        materialization=materialization,
    )
    return selected


def derive_training_batch_permutation(
    *,
    sample_count: int,
    run_identity_sha256: str,
    model_seed: int,
    epoch_index: int,
    materialization: DeterminismMaterialization,
) -> np.ndarray:
    """Reference the exact deterministic per-epoch training sample order."""

    if type(materialization) is not DeterminismMaterialization:
        raise WorkerSpecificationError("determinism materialization is missing")
    count = _positive_int(sample_count, label="training sample count")
    run_sha = _sha256(run_identity_sha256, label="run identity")
    for label, value in (("model seed", model_seed), ("epoch", epoch_index)):
        _nonnegative_int(value, label=label)
        if value >= 2**64:
            raise WorkerSpecificationError(f"{label} exceeds unsigned 64-bit range")
    preimage = bytearray(b"stage2_transformer_batch_permutation_v1\0")
    preimage.extend(run_sha.encode("ascii"))
    preimage.extend(model_seed.to_bytes(8, "little", signed=False))
    preimage.extend(epoch_index.to_bytes(8, "little", signed=False))
    seed = int.from_bytes(hashlib.sha256(preimage).digest()[:8], "little", signed=False)
    rng = np.random.Generator(np.random.PCG64(seed))
    permutation = np.asarray(rng.permutation(count), dtype="<i8")
    permutation.setflags(write=False)
    return permutation


def _assert_bound_array(
    value: object,
    record: Mapping[str, Any],
    *,
    domain: str,
    label: str,
    require_bool: bool = False,
) -> np.ndarray:
    if type(value) is not np.ndarray:
        raise WorkerSpecificationError(f"{label} must be a base NumPy array")
    array = np.array(value, copy=True, order="C", subok=False)
    if require_bool and array.dtype != np.bool_:
        raise WorkerSpecificationError(f"{label} must have exact boolean dtype")
    if _TRUSTED_SERVICE.array_sha256(array, domain=domain) != record.get("sha256"):
        raise WorkerSpecificationError(f"{label} differs from the frozen validation plan")
    array.setflags(write=False)
    return array


def _verify_runtime_selected_inputs(
    *,
    plan: Mapping[str, Any],
    run: Mapping[str, Any],
    certified_selected_inputs: Mapping[str, np.ndarray],
    train: np.ndarray,
    train_mask: np.ndarray,
    validation: np.ndarray,
    validation_mask: np.ndarray,
    receipt: Mapping[str, Any],
) -> dict[str, np.ndarray]:
    fields = {
        "selected_train_observations",
        "selected_train_real_observation_mask",
        "selected_validation_observations",
        "selected_validation_real_observation_mask",
    }
    if type(certified_selected_inputs) is not dict or set(certified_selected_inputs) != fields:
        raise WorkerSpecificationError("runtime selected inputs differ from exact schema")
    complete = _TRUSTED_RANKING.validate_complete_ranking(
        plan["stage1_guidance"]["complete_ranking"]
    )
    selected = np.asarray(complete[: run["k"]], dtype="<i8")
    expected = {
        "selected_train_observations": (
            np.ascontiguousarray(train[:, selected]),
            "stage2_selected_training_observations_v1",
        ),
        "selected_train_real_observation_mask": (
            np.ascontiguousarray(train_mask[:, selected]),
            "stage2_selected_training_real_observation_mask_v1",
        ),
        "selected_validation_observations": (
            np.ascontiguousarray(validation[:, selected]),
            "stage2_selected_validation_observations_v1",
        ),
        "selected_validation_real_observation_mask": (
            np.ascontiguousarray(validation_mask[:, selected]),
            "stage2_selected_validation_real_observation_mask_v1",
        ),
    }
    verified: dict[str, np.ndarray] = {}
    for name, (expected_array, domain) in expected.items():
        supplied = certified_selected_inputs[name]
        if type(supplied) is not np.ndarray:
            raise WorkerSpecificationError(f"runtime {name} must be a base NumPy array")
        observed = np.ascontiguousarray(supplied)
        if (
            observed.dtype != expected_array.dtype
            or observed.shape != expected_array.shape
            or not np.array_equal(observed, expected_array, equal_nan=True)
            or _array_record(observed, domain=domain) != receipt[name]
        ):
            raise WorkerSpecificationError(
                f"runtime {name} differs from certified full-array prefix reslicing"
            )
        copied = np.array(observed, copy=True, order="C", subok=False)
        copied.setflags(write=False)
        verified[name] = copied
    return verified


_TRAINING_EPOCH_INPUT_FIELDS = {
    "epoch",
    "training_loss",
}


def _checkpoint_file_record(value: object, *, label: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != {"byte_count", "sha256"}:
        raise WorkerSpecificationError(f"{label} checkpoint file record differs from exact schema")
    byte_count = _positive_int(value["byte_count"], label=f"{label} checkpoint byte count")
    sha256 = _sha256(value["sha256"], label=f"{label} checkpoint file identity")
    return {"byte_count": byte_count, "sha256": sha256}


def _execution_array_record(values: np.ndarray, *, domain: str) -> dict[str, Any]:
    array = np.ascontiguousarray(values)
    return {
        **_array_record(array, domain=domain),
        "raw_bytes_sha256": hashlib.sha256(array.tobytes(order="C")).hexdigest(),
    }


def _derive_training_batch_records(
    *,
    specification: Mapping[str, Any],
    plan: Mapping[str, Any],
    run: Mapping[str, Any],
    training_real_observation_mask: np.ndarray,
    epoch_index: int,
    materialization: WorkerMaterialization,
) -> list[dict[str, Any]]:
    """Materialize every batch coordinate, permutation and artificial mask exactly."""

    schedule = specification["temporal_schedules"][run["decoder_id"]]["train"]
    records = schedule["records"]
    if type(records) is not list or not records:
        raise WorkerSpecificationError("training schedule contains no canonical samples")
    permutation = derive_training_batch_permutation(
        sample_count=len(records),
        run_identity_sha256=run["run_identity_sha256"],
        model_seed=run["model_seed"],
        epoch_index=epoch_index,
        materialization=materialization.determinism,
    )
    batch_size = _positive_int(
        plan["hyperparameters"][run["decoder_id"]]["batch_size"],
        label="training batch size",
    )
    batches: list[dict[str, Any]] = []
    for batch_index, start in enumerate(range(0, len(permutation), batch_size)):
        sample_indices = np.ascontiguousarray(permutation[start : start + batch_size])
        target_rows_set: set[int] = set()
        for raw_sample_index in sample_indices:
            sample_index = int(raw_sample_index)
            if not 0 <= sample_index < len(records):
                raise WorkerSpecificationError("training permutation sample is out of range")
            record = records[sample_index]
            if type(record) is not dict:
                raise WorkerSpecificationError("training schedule record is not canonical")
            target_start = record.get("target_start")
            target_stop = record.get("target_stop")
            if (
                type(target_start) is not int
                or type(target_stop) is not int
                or not 0 <= target_start < target_stop <= training_real_observation_mask.shape[0]
            ):
                raise WorkerSpecificationError("training schedule target interval is invalid")
            target_rows_set.update(range(target_start, target_stop))
        target_rows = np.asarray(sorted(target_rows_set), dtype="<i8")
        _, mask_evidence = _derive_artificial_mask_evidence_from_verified(
            plan=plan,
            run=run,
            training_real_observation_mask=training_real_observation_mask,
            batch_target_row_indices=target_rows,
            epoch_index=epoch_index,
            batch_index=batch_index,
            materialization=materialization.artificial_mask,
        )
        basis = {
            **mask_evidence,
            "batch_index": batch_index,
            "sample_indices": sample_indices.astype(int).tolist(),
            "sample_indices_sha256": _TRUSTED_SERVICE.index_sha256(
                sample_indices, domain="stage2_transformer_training_batch_sample_indices_v1"
            ),
            "schema": TRAINING_BATCH_EXECUTION_RECORD_SCHEMA,
        }
        batches.append({**basis, "record_identity_sha256": canonical_sha256(basis)})
    flattened = [sample for batch in batches for sample in batch["sample_indices"]]
    if flattened != permutation.astype(int).tolist():
        raise WorkerSpecificationError("training batch records do not reproduce the permutation")
    return batches


def derive_execution_provenance_receipts(
    *,
    specification: Mapping[str, Any],
    plan: Mapping[str, Any],
    run: Mapping[str, Any],
    selected_input_receipt: Mapping[str, Any],
    train_observations_original: np.ndarray,
    train_real_observation_mask: np.ndarray,
    validation_observations_original: np.ndarray,
    validation_real_observation_mask: np.ndarray,
    prediction_original: np.ndarray,
    training_epoch_records: list[dict[str, Any]],
    checkpoint_validation_predictions_by_epoch: Mapping[int, np.ndarray],
    checkpoint_file_records_by_epoch: Mapping[int, Mapping[str, Any]],
) -> dict[str, Any]:
    """Reference-derive a receipt manifest; this function grants no release authority."""

    if type(training_epoch_records) is not list or not training_epoch_records:
        raise WorkerSpecificationError("training trajectory must contain completed epochs")
    if type(specification) is not dict or type(plan) is not dict or type(run) is not dict:
        raise WorkerSpecificationError("execution receipt derivation requires verified objects")
    matching_runs = [
        item
        for item in plan.get("runs", [])
        if item.get("run_identity_sha256") == run.get("run_identity_sha256")
    ]
    if len(matching_runs) != 1 or matching_runs[0] != run:
        raise WorkerSpecificationError("execution receipt run differs from the frozen plan")
    matching_selected = [
        item
        for item in specification.get("selected_input_provenance", {}).get("receipts", [])
        if item.get("k") == run.get("k")
    ]
    if len(matching_selected) != 1 or matching_selected[0] != selected_input_receipt:
        raise WorkerSpecificationError(
            "execution receipt selected input differs from the verified specification"
        )
    hp = plan["hyperparameters"][run["decoder_id"]]
    materialization = _load_materialization(specification["architecture_and_training"])
    validation_every = _positive_int(hp["validation_every_epochs"], label="validation interval")
    max_epochs = _positive_int(hp["max_epochs"], label="maximum epochs")
    patience = _positive_int(hp["early_stopping_patience"], label="early-stop patience")
    normalized_records: list[dict[str, Any]] = []
    best_epoch: int | None = None
    best_metric = math.inf
    best_checkpoint_file: dict[str, Any] | None = None
    best_validation_prediction: np.ndarray | None = None
    best_validation_prediction_record: dict[str, Any] | None = None
    stale = 0
    triggered_epoch: int | None = None
    train = _assert_bound_array(
        train_observations_original,
        plan["data_binding"]["train_observations"],
        domain="training_observations_v1",
        label="trajectory training observations",
    )
    train_mask = _assert_bound_array(
        train_real_observation_mask,
        plan["data_binding"]["train_real_observation_mask"],
        domain="training_observation_mask_v1",
        label="trajectory training real-observation mask",
        require_bool=True,
    )
    validation_truth = _assert_bound_array(
        validation_observations_original,
        plan["data_binding"]["validation_observations"],
        domain="validation_observations_v1",
        label="trajectory validation observations",
    )
    validation_mask = _assert_bound_array(
        validation_real_observation_mask,
        plan["data_binding"]["validation_real_observation_mask"],
        domain="validation_observation_mask_v1",
        label="trajectory validation real-observation mask",
        require_bool=True,
    )
    if (
        type(checkpoint_validation_predictions_by_epoch) is not dict
        or type(checkpoint_file_records_by_epoch) is not dict
    ):
        raise WorkerSpecificationError(
            "checkpoint predictions and externally fixed file records must be plain mappings"
        )
    checkpoint_predictions = dict(checkpoint_validation_predictions_by_epoch)
    checkpoint_file_records = dict(checkpoint_file_records_by_epoch)
    if any(type(epoch) is not int for epoch in checkpoint_predictions) or any(
        type(epoch) is not int for epoch in checkpoint_file_records
    ):
        raise WorkerSpecificationError(
            "checkpoint evidence epoch coordinates must be plain integers"
        )
    due_epochs = {
        epoch
        for epoch in range(1, len(training_epoch_records) + 1)
        if epoch % validation_every == 0
    }
    if set(checkpoint_predictions) != due_epochs or set(checkpoint_file_records) != due_epochs:
        raise WorkerSpecificationError(
            "checkpoint evidence must exactly cover scheduled validation epochs"
        )
    complete = _TRUSTED_RANKING.validate_complete_ranking(
        plan["stage1_guidance"]["complete_ranking"]
    )
    retained = np.zeros(plan["n_nodes"], dtype=np.bool_)
    retained[np.asarray(complete[: run["k"]], dtype="<i8")] = True
    target_mask = validation_mask & ~retained[np.newaxis, :]
    if not bool(np.any(target_mask)):
        raise WorkerSpecificationError("checkpoint metric has no unretained validation targets")
    normalization_scale: np.ndarray | None = None
    if materialization.checkpoint.metric_space.startswith("training_normalized"):
        normalization_scale = np.empty(train.shape[1], dtype=np.float64)
        for node in range(train.shape[1]):
            values = np.asarray(train[:, node], dtype=np.float64)[train_mask[:, node]]
            if not len(values) or not np.all(np.isfinite(values)):
                raise WorkerSpecificationError("checkpoint normalization is undefined")
            normalization_scale[node] = max(
                float(np.std(values, ddof=0)),
                materialization.normalization.standard_deviation_floor,
            )
    for expected_epoch, raw in enumerate(training_epoch_records, start=1):
        if type(raw) is not dict or set(raw) != _TRAINING_EPOCH_INPUT_FIELDS:
            raise WorkerSpecificationError("training epoch receipt differs from exact schema")
        if raw["epoch"] != expected_epoch or expected_epoch > max_epochs:
            raise WorkerSpecificationError("training trajectory epoch order differs")
        training_loss = _plain_float(raw["training_loss"], label="training loss")
        if training_loss < 0.0:
            raise WorkerSpecificationError("training loss cannot be negative")
        batch_records = _derive_training_batch_records(
            specification=specification,
            plan=plan,
            run=run,
            training_real_observation_mask=train_mask,
            epoch_index=expected_epoch,
            materialization=materialization,
        )
        batch_order_aggregate = canonical_sha256(
            {
                "batch_order": [
                    {
                        "batch_index": batch["batch_index"],
                        "sample_indices": batch["sample_indices"],
                        "sample_indices_sha256": batch["sample_indices_sha256"],
                    }
                    for batch in batch_records
                ],
                "epoch": expected_epoch,
                "run_identity_sha256": run["run_identity_sha256"],
                "schema": "stage2_transformer_batch_order_aggregate_v1",
            }
        )
        artificial_mask_aggregate = canonical_sha256(
            {
                "batch_masks": [
                    {
                        key: batch[key]
                        for key in (
                            "artificial_mask_flat_indices",
                            "artificial_mask_flat_indices_sha256",
                            "artificial_mask_fraction",
                            "artificial_mask_seed_uint64",
                            "batch_index",
                            "candidate_count",
                            "candidate_domain",
                            "count_rounding",
                            "masked_count",
                            "target_row_indices",
                            "target_row_indices_sha256",
                        )
                    }
                    for batch in batch_records
                ],
                "epoch": expected_epoch,
                "run_identity_sha256": run["run_identity_sha256"],
                "schema": "stage2_transformer_artificial_mask_aggregate_v1",
            }
        )
        due = expected_epoch % validation_every == 0
        if due:
            validation_prediction = checkpoint_predictions[expected_epoch]
            if type(validation_prediction) is not np.ndarray:
                raise WorkerSpecificationError(
                    "checkpoint validation prediction must be a base NumPy array"
                )
            checked_prediction = np.array(validation_prediction, copy=True, order="C", subok=False)
            if (
                checked_prediction.dtype != np.dtype("<f4")
                or checked_prediction.shape != validation_truth.shape
                or not np.all(np.isfinite(checked_prediction))
            ):
                raise WorkerSpecificationError(
                    "checkpoint validation prediction must be complete finite float32"
                )
            residual = np.asarray(checked_prediction, dtype=np.float64) - np.asarray(
                validation_truth, dtype=np.float64
            )
            if normalization_scale is not None:
                residual = residual / normalization_scale[np.newaxis, :]
            metric = float(np.sqrt(np.mean(np.square(residual[target_mask]), dtype=np.float64)))
            checkpoint_file = _checkpoint_file_record(
                checkpoint_file_records[expected_epoch], label=f"epoch {expected_epoch}"
            )
            validation_prediction_record = _execution_array_record(
                checked_prediction,
                domain="stage2_transformer_checkpoint_validation_prediction_v1",
            )
            if metric < best_metric - materialization.checkpoint.minimum_improvement:
                best_epoch = expected_epoch
                best_metric = metric
                best_checkpoint_file = checkpoint_file
                best_validation_prediction = checked_prediction
                best_validation_prediction_record = validation_prediction_record
                stale = 0
            else:
                stale += 1
                if stale >= patience and triggered_epoch is None:
                    triggered_epoch = expected_epoch
        else:
            metric = None
            checkpoint_file = None
            validation_prediction_record = None
        normalized_records.append(
            {
                "artificial_mask_aggregate_sha256": artificial_mask_aggregate,
                "batch_order_aggregate_sha256": batch_order_aggregate,
                "batch_records": batch_records,
                "checkpoint_file": checkpoint_file,
                "derived_training_batch_count": len(batch_records),
                "epoch": expected_epoch,
                "training_loss": training_loss,
                "validation_metric": metric,
                "validation_prediction": validation_prediction_record,
            }
        )
    stopped_epoch = len(normalized_records)
    if (
        best_epoch is None
        or best_checkpoint_file is None
        or best_validation_prediction is None
        or best_validation_prediction_record is None
    ):
        raise WorkerSpecificationError("training trajectory contains no selected checkpoint")
    required_stop = triggered_epoch if triggered_epoch is not None else max_epochs
    if stopped_epoch != required_stop:
        raise WorkerSpecificationError(
            "training trajectory does not stop at patience exhaustion or maximum epochs"
        )
    mapping = [
        item
        for item in specification["decoder_coordinate_binding"]["transformer_run_mappings"]
        if item["v2_run_identity_sha256"] == run["run_identity_sha256"]
    ]
    if len(mapping) != 1:
        raise WorkerSpecificationError("training trajectory lacks one exact v3 run mapping")
    trajectory_basis = {
        "decoder_id": run["decoder_id"],
        "epoch_records": normalized_records,
        "k": run["k"],
        "model_run_coordinate": run["model_seed"],
        "production_training_execution_attested": False,
        "run_identity_sha256": run["run_identity_sha256"],
        "schema": TRAINING_TRAJECTORY_RECEIPT_SCHEMA,
        "selected_input_receipt_identity_sha256": selected_input_receipt["receipt_identity_sha256"],
        "specification_identity_sha256": specification["specification_identity_sha256"],
        "stop_reason": (
            "early_stopping_patience_exhausted"
            if triggered_epoch is not None
            else "maximum_epochs_completed"
        ),
        "v3_checkpoint_artifact_identity_sha256": mapping[0][
            "v3_checkpoint_artifact_identity_sha256"
        ],
    }
    trajectory = {
        **trajectory_basis,
        "receipt_identity_sha256": canonical_sha256(trajectory_basis),
    }
    checkpoint_basis = {
        "best_epoch": best_epoch,
        "best_validation_prediction": best_validation_prediction_record,
        "best_validation_metric": best_metric,
        "checkpoint_file": best_checkpoint_file,
        "checkpoint_filename": run["checkpoint_filename"],
        "metric_space": materialization.checkpoint.metric_space,
        "checkpoint_restoration_execution_attested": False,
        "schema": CHECKPOINT_SELECTION_RECEIPT_SCHEMA,
        "selection_rule": materialization.checkpoint.improvement_operator,
        "tie_break": materialization.checkpoint.tie_break,
        "training_trajectory_receipt_identity_sha256": trajectory["receipt_identity_sha256"],
        "v3_checkpoint_artifact_identity_sha256": mapping[0][
            "v3_checkpoint_artifact_identity_sha256"
        ],
    }
    checkpoint = {
        **checkpoint_basis,
        "receipt_identity_sha256": canonical_sha256(checkpoint_basis),
    }
    if type(prediction_original) is not np.ndarray:
        raise WorkerSpecificationError("inference provenance prediction must be a base array")
    prediction = np.array(prediction_original, copy=True, order="C", subok=False)
    if (
        prediction.dtype != np.dtype("<f4")
        or prediction.shape != validation_truth.shape
        or not np.all(np.isfinite(prediction))
    ):
        raise WorkerSpecificationError(
            "inference provenance requires a complete finite float32 prediction"
        )
    if (
        prediction.dtype != best_validation_prediction.dtype
        or prediction.shape != best_validation_prediction.shape
        or prediction.tobytes(order="C") != best_validation_prediction.tobytes(order="C")
    ):
        raise WorkerSpecificationError(
            "final prediction must be byte-identical to the best-checkpoint validation output"
        )
    inference_batch_size = _positive_int(hp["batch_size"], label="inference batch size")
    batches: list[dict[str, Any]] = []
    for batch_index, start in enumerate(range(0, prediction.shape[0], inference_batch_size)):
        stop = min(start + inference_batch_size, prediction.shape[0])
        chunk = np.ascontiguousarray(prediction[start:stop])
        batches.append(
            {
                "batch_index": batch_index,
                "checkpoint_file": best_checkpoint_file,
                "prediction_chunk": _array_record(
                    chunk, domain="stage2_transformer_inference_prediction_chunk_v1"
                ),
                "row_start": start,
                "row_stop": stop,
                "selected_input_receipt_identity_sha256": selected_input_receipt[
                    "receipt_identity_sha256"
                ],
            }
        )
    inference_basis = {
        "architecture_manifest_sha256": materialization.architecture.architecture_manifest_sha256,
        "checkpoint_selection_receipt_identity_sha256": checkpoint["receipt_identity_sha256"],
        "checkpoint_restoration_evidence_status": (
            "array_equality_only_no_production_execution_attestation"
        ),
        "inference_batches": batches,
        "inference_execution_attested": False,
        "model_source_sha256": materialization.architecture.model_source_sha256,
        "prediction": _execution_array_record(
            prediction, domain="stage2_transformer_full_validation_prediction_v1"
        ),
        "release_verification_semantics": (
            "supplied_arrays_match_certified_slices_no_runtime_consumption_claim"
        ),
        "restored_checkpoint_file": best_checkpoint_file,
        "runtime_selected_input_consumption_attested": False,
        "schema": INFERENCE_PROVENANCE_RECEIPT_SCHEMA,
        "selected_input_receipt_identity_sha256": selected_input_receipt["receipt_identity_sha256"],
        "v3_prediction_artifact_identity_sha256": mapping[0][
            "v3_prediction_artifact_identity_sha256"
        ],
        "worker_source_sha256": materialization.architecture.worker_source_sha256,
    }
    inference = {
        **inference_basis,
        "receipt_identity_sha256": canonical_sha256(inference_basis),
    }
    set_basis = {
        "checkpoint_selection": checkpoint,
        "execution_verifier_implementation_identity_sha256": (
            EXECUTION_VERIFIER_IMPLEMENTATION_IDENTITY_SHA256
        ),
        "inference_provenance": inference,
        "production_execution_attested": False,
        "release_authority": False,
        "schema": EXECUTION_RECEIPT_SET_SCHEMA,
        "training_trajectory": trajectory,
        "validation_plan_identity_sha256": plan["plan_identity_sha256"],
    }
    return {
        **set_basis,
        "receipt_set_identity_sha256": canonical_sha256(set_basis),
    }


def verify_prediction_artifact_release_inputs(
    *,
    specification: Mapping[str, Any],
    expected_specification_identity_sha256: str,
    frozen_validation_plan_bytes: bytes,
    worker_verification_inputs: Mapping[str, Any],
    run_identity_sha256: str,
    train_observations_original: np.ndarray,
    train_real_observation_mask: np.ndarray,
    validation_observations_original: np.ndarray,
    validation_real_observation_mask: np.ndarray,
    certified_selected_inputs: Mapping[str, np.ndarray],
    prediction_original: np.ndarray,
    checkpoint_validation_predictions_by_epoch: Mapping[int, np.ndarray],
    checkpoint_file_records_by_epoch: Mapping[int, Mapping[str, Any]],
    frozen_execution_receipt_manifest_bytes: bytes,
    independently_expected_execution_receipt_manifest_file_sha256: str,
    independently_expected_execution_receipt_set_identity_sha256: str,
    independently_expected_execution_plan_identity_sha256: str,
    frozen_execution_verifier_source_bytes: bytes,
    independently_expected_execution_verifier_source_sha256: str,
    independently_expected_execution_verifier_implementation_identity_sha256: str,
) -> dict[str, Any]:
    """Verify release evidence without authorizing or constructing an artifact."""

    if type(worker_verification_inputs) is not dict:
        raise WorkerSpecificationError("worker verification inputs must be a plain dictionary")
    try:
        plan = verify_worker_specification(
            specification,
            expected_specification_identity_sha256=expected_specification_identity_sha256,
            frozen_validation_plan_bytes=frozen_validation_plan_bytes,
            **dict(worker_verification_inputs),
        )
    except TypeError as exc:
        raise WorkerSpecificationError("worker verification input schema is invalid") from exc
    run_sha = _sha256(run_identity_sha256, label="prediction run identity")
    matches = [run for run in plan["runs"] if run["run_identity_sha256"] == run_sha]
    if len(matches) != 1:
        raise WorkerSpecificationError("prediction run is not unique in the frozen plan")
    run = matches[0]
    data = plan["data_binding"]
    train = _assert_bound_array(
        train_observations_original,
        data["train_observations"],
        domain="training_observations_v1",
        label="release-verification training observations",
    )
    train_mask = _assert_bound_array(
        train_real_observation_mask,
        data["train_real_observation_mask"],
        domain="training_observation_mask_v1",
        label="release-verification training real-observation mask",
        require_bool=True,
    )
    validation = _assert_bound_array(
        validation_observations_original,
        data["validation_observations"],
        domain="validation_observations_v1",
        label="release-verification validation observations",
    )
    validation_mask = _assert_bound_array(
        validation_real_observation_mask,
        data["validation_real_observation_mask"],
        domain="validation_observation_mask_v1",
        label="release-verification validation real-observation mask",
        require_bool=True,
    )
    if type(prediction_original) is not np.ndarray:
        raise WorkerSpecificationError("release-verification prediction must be a base array")
    prediction = np.array(prediction_original, copy=True, order="C", subok=False)
    if (
        prediction.dtype != np.dtype("<f4")
        or prediction.shape != validation.shape
        or not np.all(np.isfinite(prediction))
    ):
        raise WorkerSpecificationError(
            "release-verification prediction must be complete finite float32"
        )
    selected_receipts = [
        receipt
        for receipt in specification["selected_input_provenance"]["receipts"]
        if receipt["k"] == run["k"]
    ]
    if len(selected_receipts) != 1:
        raise WorkerSpecificationError("run lacks one exact selected-input receipt")
    _verify_runtime_selected_inputs(
        plan=plan,
        run=run,
        certified_selected_inputs=certified_selected_inputs,
        train=train,
        train_mask=train_mask,
        validation=validation,
        validation_mask=validation_mask,
        receipt=selected_receipts[0],
    )
    if (
        type(frozen_execution_receipt_manifest_bytes) is not bytes
        or not frozen_execution_receipt_manifest_bytes
        or len(frozen_execution_receipt_manifest_bytes) > 64 * 2**20
    ):
        raise WorkerSpecificationError(
            "execution receipt manifest must be bounded immutable canonical bytes"
        )
    observed_manifest_file_sha = hashlib.sha256(frozen_execution_receipt_manifest_bytes).hexdigest()
    if observed_manifest_file_sha != _sha256(
        independently_expected_execution_receipt_manifest_file_sha256,
        label="independently expected execution manifest file identity",
    ):
        raise WorkerSpecificationError(
            "execution receipt manifest differs from independent file identity"
        )
    try:
        manifest = _TRUSTED_TRANSFORMER.load_canonical_json_bytes(
            frozen_execution_receipt_manifest_bytes
        )
    except _TRUSTED_TRANSFORMER.ContractError as exc:
        raise WorkerSpecificationError(
            "execution receipt manifest is not canonical UTF-8 JSON"
        ) from exc
    expected_receipt_set_sha = _sha256(
        independently_expected_execution_receipt_set_identity_sha256,
        label="independently expected execution receipt-set content identity",
    )
    if manifest.get("receipt_set_identity_sha256") != expected_receipt_set_sha:
        raise WorkerSpecificationError(
            "execution receipt manifest differs from independent content identity"
        )
    expected_execution_plan_sha = _sha256(
        independently_expected_execution_plan_identity_sha256,
        label="independently expected execution validation-plan identity",
    )
    if (
        expected_execution_plan_sha != plan["plan_identity_sha256"]
        or manifest.get("validation_plan_identity_sha256") != expected_execution_plan_sha
    ):
        raise WorkerSpecificationError(
            "execution receipt manifest differs from independent validation-plan identity"
        )
    if type(checkpoint_validation_predictions_by_epoch) is not dict:
        raise WorkerSpecificationError("checkpoint predictions must be a plain mapping")
    checkpoint_predictions = dict(checkpoint_validation_predictions_by_epoch)
    trajectory = manifest.get("training_trajectory")
    inference = manifest.get("inference_provenance")
    if type(trajectory) is not dict or type(inference) is not dict:
        raise WorkerSpecificationError("execution receipt manifest lacks exact receipts")
    try:
        raw_training_epochs = [
            {name: record[name] for name in _TRAINING_EPOCH_INPUT_FIELDS}
            for record in trajectory["epoch_records"]
        ]
        expected_manifest = derive_execution_provenance_receipts(
            specification=specification,
            plan=plan,
            run=run,
            selected_input_receipt=selected_receipts[0],
            train_observations_original=train,
            train_real_observation_mask=train_mask,
            validation_observations_original=validation,
            validation_real_observation_mask=validation_mask,
            prediction_original=prediction,
            training_epoch_records=raw_training_epochs,
            checkpoint_validation_predictions_by_epoch=checkpoint_predictions,
            checkpoint_file_records_by_epoch=checkpoint_file_records_by_epoch,
        )
    except (KeyError, TypeError) as exc:
        raise WorkerSpecificationError("execution receipt fields are invalid") from exc
    if expected_manifest != manifest:
        raise WorkerSpecificationError(
            "execution manifest differs from deterministic batch/mask/checkpoint recomputation"
        )
    checkpoint = manifest["checkpoint_selection"]
    best_epoch = checkpoint["best_epoch"]
    best_prediction = checkpoint_predictions.get(best_epoch)
    if type(best_prediction) is not np.ndarray:
        raise WorkerSpecificationError("best-checkpoint validation prediction is absent")
    checked_best = np.array(best_prediction, copy=True, order="C", subok=False)
    if (
        checked_best.dtype != prediction.dtype
        or checked_best.shape != prediction.shape
        or checked_best.tobytes(order="C") != prediction.tobytes(order="C")
    ):
        raise WorkerSpecificationError(
            "final prediction differs bytewise from best-checkpoint validation prediction"
        )
    mapping = [
        item
        for item in specification["decoder_coordinate_binding"]["transformer_run_mappings"]
        if item["v2_run_identity_sha256"] == run_sha
    ]
    if len(mapping) != 1:
        raise WorkerSpecificationError("release evidence lacks one v3 run-coordinate mapping")
    verifier = _load_execution_receipt_verifier(
        frozen_source_bytes=frozen_execution_verifier_source_bytes,
        independently_expected_source_sha256=(
            independently_expected_execution_verifier_source_sha256
        ),
        independently_expected_implementation_identity_sha256=(
            independently_expected_execution_verifier_implementation_identity_sha256
        ),
    )
    context = {
        "best_checkpoint_file_record": checkpoint["checkpoint_file"],
        "best_checkpoint_validation_prediction_record": _execution_array_record(
            checked_best,
            domain="stage2_transformer_checkpoint_validation_prediction_v1",
        ),
        "final_prediction_record": _execution_array_record(
            prediction, domain="stage2_transformer_full_validation_prediction_v1"
        ),
        "run_identity_sha256": run_sha,
        "selected_input_receipt_identity_sha256": selected_receipts[0]["receipt_identity_sha256"],
        "specification_identity_sha256": specification["specification_identity_sha256"],
        "v3_checkpoint_artifact_identity_sha256": mapping[0][
            "v3_checkpoint_artifact_identity_sha256"
        ],
        "v3_prediction_artifact_identity_sha256": mapping[0][
            "v3_prediction_artifact_identity_sha256"
        ],
        "validation_plan_identity_sha256": expected_execution_plan_sha,
    }
    try:
        privately_verified = verifier.verify_execution_receipt_manifest(
            frozen_execution_receipt_manifest_bytes,
            expected_file_sha256=observed_manifest_file_sha,
            expected_receipt_set_identity_sha256=expected_receipt_set_sha,
            expected_implementation_identity_sha256=(
                independently_expected_execution_verifier_implementation_identity_sha256
            ),
            context=context,
        )
    except Exception as exc:
        if isinstance(exc, getattr(verifier, "VerificationError", ())):
            raise WorkerSpecificationError(
                f"private execution receipt verification failed: {exc}"
            ) from exc
        raise
    if privately_verified != manifest:
        raise WorkerSpecificationError("private execution verifier returned another manifest")
    return {
        "artifact_publication_authorized": False,
        "execution_receipt_manifest_matches_supplied_arrays_and_contract": True,
        "execution_receipt_manifest_file_sha256": observed_manifest_file_sha,
        "execution_receipt_set_identity_sha256": expected_receipt_set_sha,
        "execution_verifier_implementation_identity_sha256": (
            EXECUTION_VERIFIER_IMPLEMENTATION_IDENTITY_SHA256
        ),
        "execution_verifier_source_sha256": EXECUTION_VERIFIER_SOURCE_SHA256,
        "final_prediction_equals_best_checkpoint_validation_prediction": True,
        "production_checkpoint_restoration_execution_attested": False,
        "runtime_selected_input_consumption_attested": False,
        "selected_inputs_match_certified_slices_for_release_verification": True,
        "status": "contract_consistency_verified_no_execution_attestation_no_release",
    }


def make_prediction_artifact_and_receipt(
    *,
    specification: Mapping[str, Any],
    expected_specification_identity_sha256: str,
    frozen_validation_plan_bytes: bytes,
    worker_verification_inputs: Mapping[str, Any],
    run_identity_sha256: str,
    train_observations_original: np.ndarray,
    train_real_observation_mask: np.ndarray,
    validation_observations_original: np.ndarray,
    validation_real_observation_mask: np.ndarray,
    certified_selected_inputs: Mapping[str, np.ndarray],
    prediction_original: np.ndarray,
    checkpoint_validation_predictions_by_epoch: Mapping[int, np.ndarray],
    checkpoint_file_records_by_epoch: Mapping[int, Mapping[str, Any]],
    frozen_execution_receipt_manifest_bytes: bytes,
    independently_expected_execution_receipt_manifest_file_sha256: str,
    independently_expected_execution_receipt_set_identity_sha256: str,
    independently_expected_execution_plan_identity_sha256: str,
    frozen_execution_verifier_source_bytes: bytes,
    independently_expected_execution_verifier_source_sha256: str,
    independently_expected_execution_verifier_implementation_identity_sha256: str,
) -> dict[str, Any]:
    """Fail closed until a reviewed production worker can attest restore-to-prediction."""

    verify_prediction_artifact_release_inputs(
        specification=specification,
        expected_specification_identity_sha256=expected_specification_identity_sha256,
        frozen_validation_plan_bytes=frozen_validation_plan_bytes,
        worker_verification_inputs=worker_verification_inputs,
        run_identity_sha256=run_identity_sha256,
        train_observations_original=train_observations_original,
        train_real_observation_mask=train_real_observation_mask,
        validation_observations_original=validation_observations_original,
        validation_real_observation_mask=validation_real_observation_mask,
        certified_selected_inputs=certified_selected_inputs,
        prediction_original=prediction_original,
        checkpoint_validation_predictions_by_epoch=(checkpoint_validation_predictions_by_epoch),
        checkpoint_file_records_by_epoch=checkpoint_file_records_by_epoch,
        frozen_execution_receipt_manifest_bytes=frozen_execution_receipt_manifest_bytes,
        independently_expected_execution_receipt_manifest_file_sha256=(
            independently_expected_execution_receipt_manifest_file_sha256
        ),
        independently_expected_execution_receipt_set_identity_sha256=(
            independently_expected_execution_receipt_set_identity_sha256
        ),
        independently_expected_execution_plan_identity_sha256=(
            independently_expected_execution_plan_identity_sha256
        ),
        frozen_execution_verifier_source_bytes=frozen_execution_verifier_source_bytes,
        independently_expected_execution_verifier_source_sha256=(
            independently_expected_execution_verifier_source_sha256
        ),
        independently_expected_execution_verifier_implementation_identity_sha256=(
            independently_expected_execution_verifier_implementation_identity_sha256
        ),
    )
    raise WorkerSpecificationError(
        "artifact publication is disabled until a reviewed production worker and "
        "external checkpoint-restoration receipt are available"
    )


def default_local_status() -> dict[str, Any]:
    """Return a deterministic no-action status; no materialization defaults exist."""

    basis = {
        "artifact_publication": (
            "disabled_until_reviewed_production_worker_checkpoint_restore_attestation"
        ),
        "files_written": False,
        "materialization_status": "blocked_until_all_explicit_inputs_are_supplied",
        "network_access": False,
        "required_materializations": [
            "target_semantics_and_temporal_axis",
            "boundary_context_and_overlap_reduction",
            "artificial_mask_rounding_and_rng",
            "normalization_floor",
            "adamw_betas_and_epsilon",
            "deterministic_device_runtime",
            "checkpoint_metric_space_and_tie_break",
            "architecture_and_worker_source_identities",
            "independent_canonical_selected_input_manifest_and_identity_only_reference_sources",
            "authenticated_decoder_specific_v3_contract_with_train_only_sample_lmmse",
            "external_canonical_execution_receipt_manifest_and_fixed_private_verifier",
            "reviewed_production_worker_checkpoint_restore_execution_attestation",
        ],
        "schema": LOCAL_DEFAULT_SCHEMA,
        "scientific_launch": False,
        "training_started": False,
        "validation_started": False,
    }
    return {**basis, "status_identity_sha256": canonical_sha256(basis)}


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    print(canonical_json_bytes(default_local_status()).decode("utf-8"), end="")


if __name__ == "__main__":
    main()
