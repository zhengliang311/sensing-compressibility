"""Run the train-only sample-LMMSE baseline from Stage 2 file assets.

The numerical estimator remains in ``stage2_train_only_sample_lmmse_validation``.
This module only loads the materialized training/validation-visible arrays, joins
them to one training-only Stage 1 guidance bundle, and publishes one prediction
artifact per formal deployment budget.  Running without ``--run`` is a zero-I/O
plan; scientific execution is restricted to ``node001`` through ``node007``.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import socket
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.revision import stage2_actionable_node_bandwidth as actionable
from scripts.revision import stage2_stage1_guided_complete_ranking as ranking_core
from scripts.revision import stage2_train_only_sample_lmmse_validation as lmmse
from scripts.revision import stage2_validation_curve_resample_bundle as bundle_core

SCHEMA = "stage2_train_only_sample_lmmse_file_worker_v1"
INVENTORY_SCHEMA = "stage2_validation_prediction_artifact_inventory_v1"
SERVICE_BINDING_SCHEMA = "stage2_validation_prediction_service_binding_v1"
GUIDANCE_SCHEMA = "stage2_train_only_guidance_bundle_v1"
RAW_BOUNDARY_CONTRACT = "stage2_pems_l1_raw_boundary_materialization_v1"
TRAINING_MANIFEST_SCHEMA = f"{RAW_BOUNDARY_CONTRACT}_training_graph_input"
VALIDATION_MANIFEST_SCHEMA = f"{RAW_BOUNDARY_CONTRACT}_validation_visible"
MODEL_SEED = 0
NODE_PATTERN = re.compile(r"node00[1-7]\Z")
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}\Z")

TRAINING_ARRAYS = {
    "detector_ids.npy": (np.dtype(np.int64), 1),
    "train_timestamps_us.npy": (np.dtype(np.int64), 1),
    "train_target_flow.npy": (np.dtype(np.float64), 2),
    "train_observation_mask.npy": (np.dtype(np.bool_), 2),
    "train_model_input_z.npy": (np.dtype(np.float64), 2),
    "train_impute_log1p.npy": (np.dtype(np.float64), 1),
    "train_center_log1p.npy": (np.dtype(np.float64), 1),
    "train_scale_log1p.npy": (np.dtype(np.float64), 1),
}
VALIDATION_ARRAYS = {
    "validation_timestamps_us.npy": (np.dtype(np.int64), 1),
    "validation_target_flow.npy": (np.dtype(np.float64), 2),
    "validation_observation_mask.npy": (np.dtype(np.bool_), 2),
    "validation_model_input_z.npy": (np.dtype(np.float64), 2),
}
GUIDANCE_ARRAYS = {
    "node_ids",
    "low_frequency_basis",
    "complete_ranking",
    "ranked_node_ids",
    "K_op",
    "deployable_capacity",
}
SERVICE_BINDING_KEYS = {
    "schema",
    "placement_id",
    "service_manifest_identity_sha256",
    "service_plan_identity_sha256",
    "sealed_holdout_index_sha256",
}

# The in-memory numerical core requires a verifier identity through its ABI.
# This identifies this small semantic verifier; it is not a source-file pin.
INPUT_BINDING_VERIFIER_IDENTITY_SHA256 = hashlib.sha256(
    b"stage2_sample_lmmse_file_worker_semantic_input_binding_verifier_v1"
).hexdigest()


class FileWorkerError(RuntimeError):
    """One input or output differs from the supported Stage 2 file contract."""


@dataclass(frozen=True, slots=True)
class LoadedInputs:
    scale_id: str
    node_ids: np.ndarray
    training_time_axis: np.ndarray
    validation_time_axis: np.ndarray
    training_target_original: np.ndarray
    validation_target_original: np.ndarray
    training_observation_mask: np.ndarray
    validation_observation_mask: np.ndarray
    training_model_input_z: np.ndarray
    validation_model_input_z: np.ndarray
    training_impute_transformed: np.ndarray
    training_center_transformed: np.ndarray
    training_scale_transformed: np.ndarray
    low_frequency_basis: np.ndarray
    complete_ranking: np.ndarray
    K_op: int
    deployable_capacity: int
    identity_payload: dict[str, Any]
    stage1_guidance_identity_sha256: str
    validation_time_axis_sha256: str


def _sha256(value: object, *, label: str) -> str:
    if type(value) is not str or SHA256_PATTERN.fullmatch(value) is None:
        raise FileWorkerError(f"{label} must be a lower-case SHA-256 digest")
    return value


def _label(value: object, *, label: str) -> str:
    if type(value) is not str or not value.strip() or value != value.strip():
        raise FileWorkerError(f"{label} must be a non-empty trimmed string")
    return value


def _load_json(path: Path, *, label: str) -> tuple[dict[str, Any], bytes]:
    try:
        raw = path.read_bytes()
        value = json.loads(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise FileWorkerError(f"cannot read {label}: {path}") from exc
    if type(value) is not dict:
        raise FileWorkerError(f"{label} must contain one JSON object")
    return value, raw


def _load_materializer_manifest(
    path: Path,
    *,
    expected_schema: str,
    label: str,
) -> tuple[dict[str, Any], str]:
    manifest, raw = _load_json(path, label=label)
    if manifest.get("schema") != expected_schema:
        raise FileWorkerError(f"{label} schema differs")
    claimed = _sha256(manifest.get("manifest_payload_sha256"), label=f"{label} identity")
    body = dict(manifest)
    del body["manifest_payload_sha256"]
    if ranking_core.canonical_sha256(body) != claimed:
        raise FileWorkerError(f"{label} identity differs from its content")
    return manifest, hashlib.sha256(raw).hexdigest()


def _raw_array_identity(value: np.ndarray, filename: str) -> str:
    return bundle_core.array_sha256(value, domain=f"{RAW_BOUNDARY_CONTRACT}:{filename}")


def _artifact_record(
    manifest: Mapping[str, Any],
    *,
    filename: str,
    expected_directory: str,
    value: np.ndarray,
) -> None:
    record = manifest.get(filename)
    if not isinstance(record, Mapping):
        raise FileWorkerError(f"manifest is missing artifact record for {filename}")
    if record.get("path") != f"{expected_directory}/{filename}":
        raise FileWorkerError(f"artifact path differs for {filename}")
    expected = _sha256(record.get("semantic_sha256"), label=f"{filename} semantic identity")
    if _raw_array_identity(value, filename) != expected:
        raise FileWorkerError(f"artifact content differs for {filename}")


def _load_array_group(
    directory: Path,
    records: Mapping[str, Any],
    specification: Mapping[str, tuple[np.dtype[Any], int]],
    *,
    expected_directory: str,
) -> dict[str, np.ndarray]:
    result: dict[str, np.ndarray] = {}
    for filename, (dtype, ndim) in specification.items():
        try:
            value = np.load(directory / filename, allow_pickle=False)
        except (OSError, ValueError) as exc:
            raise FileWorkerError(f"cannot load {directory / filename}") from exc
        if type(value) is not np.ndarray or value.dtype != dtype or value.ndim != ndim:
            raise FileWorkerError(f"{filename} has the wrong dtype or rank")
        value = np.ascontiguousarray(value)
        _artifact_record(
            records,
            filename=filename,
            expected_directory=expected_directory,
            value=value,
        )
        result[filename] = value
    return result


def _manifest_mapping(value: object, *, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise FileWorkerError(f"{label} must be a JSON object")
    return value


def _validate_time_axes(
    training_time_axis: np.ndarray,
    validation_time_axis: np.ndarray,
    *,
    sampling_seconds: int,
) -> dict[str, Any]:
    if type(sampling_seconds) is not int or sampling_seconds <= 0:
        raise FileWorkerError("split sampling_seconds must be a positive integer")
    if min(len(training_time_axis), len(validation_time_axis)) == 0:
        raise FileWorkerError("training and validation time axes must be non-empty")
    nominal_step = sampling_seconds * 1_000_000
    if (
        np.any(np.diff(training_time_axis) != nominal_step)
        or np.any(np.diff(validation_time_axis) != nominal_step)
        or int(training_time_axis[-1]) >= int(validation_time_axis[0])
    ):
        raise FileWorkerError("training/validation timestamps violate the chronological split")
    return bundle_core.make_validation_time_axis_structure(
        [int(value) for value in validation_time_axis],
        nominal_step=nominal_step,
    )


def _validate_observation_arrays(
    *,
    target: np.ndarray,
    mask: np.ndarray,
    model_input_z: np.ndarray,
    impute: np.ndarray,
    center: np.ndarray,
    scale: np.ndarray,
    label: str,
) -> None:
    if target.shape != mask.shape or target.shape != model_input_z.shape:
        raise FileWorkerError(f"{label} target, mask, and model input shapes differ")
    if target.shape[1] != len(center) or len(impute) != len(center) or len(scale) != len(center):
        raise FileWorkerError(f"{label} node dimension differs from preprocessing arrays")
    if (
        np.any(mask & (~np.isfinite(target) | (target < 0.0)))
        or np.any(~mask & ~np.isnan(target))
        or not np.all(np.isfinite(model_input_z))
        or not np.all(np.isfinite(impute))
        or not np.all(np.isfinite(center))
        or not np.all(np.isfinite(scale))
        or np.any(scale <= 0.0)
    ):
        raise FileWorkerError(f"{label} observation or preprocessing values are invalid")
    transformed = np.empty_like(target)
    transformed[mask] = np.log1p(target[mask])
    transformed[~mask] = np.broadcast_to(impute, target.shape)[~mask]
    expected_z = (transformed - center[None, :]) / scale[None, :]
    if not np.array_equal(model_input_z, expected_z):
        raise FileWorkerError(f"{label} model input is not derived from frozen training statistics")


def _load_guidance(
    guidance_npz: Path,
    guidance_manifest_path: Path,
    *,
    scale_id: str,
    detector_ids: np.ndarray,
    training_manifest_file_sha256: str,
    node_order_identity_sha256: str,
) -> tuple[dict[str, np.ndarray], Mapping[str, Any], str]:
    manifest, _ = _load_json(guidance_manifest_path, label="guidance manifest")
    if manifest.get("schema") != GUIDANCE_SCHEMA or manifest.get("scale_id") != scale_id:
        raise FileWorkerError("guidance manifest schema or scale differs")
    graph_artifact = _manifest_mapping(manifest.get("graph_artifact"), label="graph artifact")
    if graph_artifact.get("training_graph_input_manifest_sha256") != training_manifest_file_sha256:
        raise FileWorkerError("guidance and training arrays refer to different manifests")
    try:
        with np.load(guidance_npz, allow_pickle=False) as archive:
            if set(archive.files) != GUIDANCE_ARRAYS:
                raise FileWorkerError("guidance.npz array inventory differs")
            arrays = {name: np.array(archive[name], copy=True, order="C") for name in archive.files}
    except (OSError, ValueError) as exc:
        raise FileWorkerError(f"cannot load guidance bundle: {guidance_npz}") from exc

    node_ids = arrays["node_ids"]
    basis = arrays["low_frequency_basis"]
    complete_ranking = arrays["complete_ranking"]
    ranked_node_ids = arrays["ranked_node_ids"]
    K_op_array = arrays["K_op"]
    capacity_array = arrays["deployable_capacity"]
    if (
        node_ids.dtype != np.dtype(np.int64)
        or node_ids.ndim != 1
        or not np.array_equal(node_ids, detector_ids)
        or basis.dtype != np.dtype(np.float64)
        or basis.ndim != 2
        or complete_ranking.dtype != np.dtype(np.int64)
        or complete_ranking.ndim != 1
        or ranked_node_ids.dtype != np.dtype(np.int64)
        or ranked_node_ids.ndim != 1
        or K_op_array.dtype != np.dtype(np.int64)
        or K_op_array.shape != ()
        or capacity_array.dtype != np.dtype(np.int64)
        or capacity_array.shape != ()
    ):
        raise FileWorkerError("guidance arrays have the wrong dtype, rank, or node order")
    K_op = int(K_op_array)
    deployable_capacity = int(capacity_array)
    if (
        basis.shape != (len(node_ids), K_op)
        or complete_ranking.shape != node_ids.shape
        or not np.array_equal(np.sort(complete_ranking), np.arange(len(node_ids)))
        or not np.array_equal(ranked_node_ids, node_ids[complete_ranking])
        or not K_op <= deployable_capacity <= len(node_ids)
    ):
        raise FileWorkerError("guidance dimensions, ranking, or deployable capacity differ")

    placement = _manifest_mapping(
        manifest.get("detector_placement"), label="guidance detector placement"
    )
    ranking_manifest = _manifest_mapping(
        placement.get("ranking_manifest"), label="guidance ranking manifest"
    )
    ranking_identity = _sha256(
        ranking_manifest.get("manifest_identity_sha256"), label="guidance ranking identity"
    )
    ranking_body = dict(ranking_manifest)
    del ranking_body["manifest_identity_sha256"]
    if ranking_core.canonical_sha256(ranking_body) != ranking_identity:
        raise FileWorkerError("guidance ranking manifest identity differs from its content")
    identities = _manifest_mapping(
        ranking_manifest.get("identities"), label="guidance scientific identities"
    )
    if (
        identities.get("scale_id") != scale_id
        or identities.get("node_order_sha256") != node_order_identity_sha256
        or identities.get("basis_content_sha256") != ranking_core.basis_content_sha256(basis)
    ):
        raise FileWorkerError("guidance basis or node-order identity differs")
    ranking_record = _manifest_mapping(
        ranking_manifest.get("ranking"), label="guidance ranking record"
    )
    node_policy = _manifest_mapping(
        ranking_manifest.get("node_policy"), label="guidance node policy"
    )
    basis_record = _manifest_mapping(ranking_manifest.get("basis"), label="guidance basis record")
    if (
        ranking_record.get("ranking_sha256") != ranking_core.ranking_sha256(complete_ranking)
        or basis_record.get("K_op") != K_op
        or basis_record.get("node_count") != len(node_ids)
        or node_policy.get("deployable_count") != deployable_capacity
        or placement.get("deployable_capacity") != deployable_capacity
    ):
        raise FileWorkerError("guidance manifest differs from guidance arrays")
    actionable = _manifest_mapping(
        manifest.get("actionable_bandwidth"), label="guidance actionable bandwidth"
    )
    if actionable.get("K_op") != K_op or actionable.get("identity_sha256") != identities.get(
        "actionable_bandwidth_sha256"
    ):
        raise FileWorkerError("guidance actionable bandwidth differs")
    return arrays, identities, bundle_core.canonical_sha256(manifest)


def _load_service_binding(path: Path) -> dict[str, str]:
    binding, _ = _load_json(path, label="service binding")
    if set(binding) != SERVICE_BINDING_KEYS or binding.get("schema") != SERVICE_BINDING_SCHEMA:
        raise FileWorkerError("service binding schema differs")
    return {
        "placement_id": _label(binding["placement_id"], label="placement id"),
        "service_manifest_identity_sha256": _sha256(
            binding["service_manifest_identity_sha256"], label="service manifest identity"
        ),
        "service_plan_identity_sha256": _sha256(
            binding["service_plan_identity_sha256"], label="service plan identity"
        ),
        "sealed_holdout_index_sha256": _sha256(
            binding["sealed_holdout_index_sha256"], label="sealed index identity"
        ),
    }


def load_inputs(
    training_graph_input: Path,
    validation_visible: Path,
    guidance_npz: Path,
    guidance_manifest: Path,
) -> LoadedInputs:
    """Load and join one materialized validation-visible Stage 2 input set."""

    if training_graph_input.name != "training_graph_input":
        raise FileWorkerError("training input directory must be named training_graph_input")
    if validation_visible.name != "validation_visible":
        raise FileWorkerError("validation input directory must be named validation_visible")
    training_manifest, training_manifest_file_sha = _load_materializer_manifest(
        training_graph_input / "manifest.json",
        expected_schema=TRAINING_MANIFEST_SCHEMA,
        label="training manifest",
    )
    validation_manifest, _ = _load_materializer_manifest(
        validation_visible / "manifest.json",
        expected_schema=VALIDATION_MANIFEST_SCHEMA,
        label="validation manifest",
    )
    scale_id = _label(training_manifest.get("scale_id"), label="scale id")
    if validation_manifest.get("scale_id") != scale_id:
        raise FileWorkerError("training and validation scale IDs differ")
    training_records = _manifest_mapping(
        training_manifest.get("artifacts"), label="training artifact records"
    )
    validation_training_records = _manifest_mapping(
        validation_manifest.get("training_artifacts"), label="validation training records"
    )
    validation_records = _manifest_mapping(
        validation_manifest.get("validation_artifacts"), label="validation artifact records"
    )
    training_link = _manifest_mapping(
        validation_manifest.get("training_graph_input_manifest"),
        label="validation training-manifest link",
    )
    if training_link.get("file_sha256") != training_manifest_file_sha:
        raise FileWorkerError("validation view refers to a different training manifest")
    for filename in TRAINING_ARRAYS:
        left = _manifest_mapping(training_records.get(filename), label=f"training {filename}")
        right = _manifest_mapping(
            validation_training_records.get(filename), label=f"validation-linked {filename}"
        )
        if left.get("semantic_sha256") != right.get("semantic_sha256"):
            raise FileWorkerError(f"validation-linked training artifact differs for {filename}")

    training = _load_array_group(
        training_graph_input,
        training_records,
        TRAINING_ARRAYS,
        expected_directory="training_graph_input",
    )
    validation = _load_array_group(
        validation_visible,
        validation_records,
        VALIDATION_ARRAYS,
        expected_directory="validation_visible",
    )
    detector_ids = training["detector_ids.npy"]
    if len(detector_ids) < 2 or np.any(np.diff(detector_ids) <= 0):
        raise FileWorkerError("detector IDs must be unique and strictly increasing")
    n_nodes = len(detector_ids)
    train_time = training["train_timestamps_us.npy"]
    validation_time = validation["validation_timestamps_us.npy"]
    train_target = training["train_target_flow.npy"]
    train_mask = training["train_observation_mask.npy"]
    train_z = training["train_model_input_z.npy"]
    validation_target = validation["validation_target_flow.npy"]
    validation_mask = validation["validation_observation_mask.npy"]
    validation_z = validation["validation_model_input_z.npy"]
    impute = training["train_impute_log1p.npy"]
    center = training["train_center_log1p.npy"]
    scale = training["train_scale_log1p.npy"]
    if train_target.shape != (len(train_time), n_nodes) or validation_target.shape != (
        len(validation_time),
        n_nodes,
    ):
        raise FileWorkerError("observation matrices differ from their time/node axes")
    _validate_observation_arrays(
        target=train_target,
        mask=train_mask,
        model_input_z=train_z,
        impute=impute,
        center=center,
        scale=scale,
        label="training",
    )
    _validate_observation_arrays(
        target=validation_target,
        mask=validation_mask,
        model_input_z=validation_z,
        impute=impute,
        center=center,
        scale=scale,
        label="validation",
    )
    split = _manifest_mapping(training_manifest.get("split_commitment"), label="training split")
    if split != validation_manifest.get("split_commitment"):
        raise FileWorkerError("training and validation split commitments differ")
    policy = _manifest_mapping(split.get("policy"), label="split policy")
    time_structure = _validate_time_axes(
        train_time,
        validation_time,
        sampling_seconds=policy.get("sampling_seconds"),
    )
    detector_contract = _manifest_mapping(
        training_manifest.get("detector_contract"), label="detector contract"
    )
    materialized_node_order_identity = _sha256(
        detector_contract.get("detector_ids_semantic_sha256"),
        label="detector order identity",
    )
    if materialized_node_order_identity != bundle_core.array_sha256(
        detector_ids, domain="stage2_pems_l1_training_selected_detector_ids_v1"
    ):
        raise FileWorkerError("detector order differs from its training manifest")
    guidance_node_order_identity = actionable.array_sha256(detector_ids)
    guidance, guidance_identities, guidance_identity = _load_guidance(
        guidance_npz,
        guidance_manifest,
        scale_id=scale_id,
        detector_ids=detector_ids,
        training_manifest_file_sha256=training_manifest_file_sha,
        node_order_identity_sha256=guidance_node_order_identity,
    )
    preprocessing = _manifest_mapping(
        training_manifest.get("preprocessing_contract"), label="preprocessing contract"
    )
    if preprocessing != validation_manifest.get("preprocessing_contract"):
        raise FileWorkerError("training and validation preprocessing contracts differ")
    _sha256(split.get("policy_sha256"), label="split policy identity")
    split_identity = bundle_core.canonical_sha256(dict(split))
    identity_payload = {
        "schema": lmmse.VISIBLE_IDENTITY_SCHEMA,
        "scale_id": scale_id,
        "training_source_identity_sha256": training_manifest["manifest_payload_sha256"],
        "validation_visible_source_identity_sha256": validation_manifest["manifest_payload_sha256"],
        "split_identity_sha256": split_identity,
        "validation_time_axis_identity_sha256": time_structure["identity_sha256"],
        "node_order_identity_sha256": guidance_node_order_identity,
        "training_graph_identity_sha256": _sha256(
            guidance_identities.get("graph_sha256"), label="training graph identity"
        ),
        "actionable_bandwidth_identity_sha256": _sha256(
            guidance_identities.get("actionable_bandwidth_sha256"),
            label="actionable bandwidth identity",
        ),
        "preprocessing_identity_sha256": bundle_core.canonical_sha256(dict(preprocessing)),
    }
    return LoadedInputs(
        scale_id=scale_id,
        node_ids=detector_ids,
        training_time_axis=train_time,
        validation_time_axis=validation_time,
        training_target_original=train_target,
        validation_target_original=validation_target,
        training_observation_mask=train_mask,
        validation_observation_mask=validation_mask,
        training_model_input_z=train_z,
        validation_model_input_z=validation_z,
        training_impute_transformed=impute,
        training_center_transformed=center,
        training_scale_transformed=scale,
        low_frequency_basis=guidance["low_frequency_basis"],
        complete_ranking=guidance["complete_ranking"],
        K_op=int(guidance["K_op"]),
        deployable_capacity=int(guidance["deployable_capacity"]),
        identity_payload=identity_payload,
        stage1_guidance_identity_sha256=guidance_identity,
        validation_time_axis_sha256=time_structure["identity_sha256"],
    )


def _input_binding_verifier(
    receipt: Mapping[str, Any],
    expected_receipt_identity_sha256: str,
    expected_verifier_identity_sha256: str,
) -> dict[str, Any]:
    if (
        receipt.get("receipt_identity_sha256") != expected_receipt_identity_sha256
        or receipt.get("verifier_identity_sha256") != expected_verifier_identity_sha256
        or expected_verifier_identity_sha256 != INPUT_BINDING_VERIFIER_IDENTITY_SHA256
    ):
        raise FileWorkerError("sample-LMMSE input-binding receipt differs")
    return {
        "schema": lmmse.INPUT_BINDING_VERIFIER_RECEIPT_SCHEMA,
        "verifier_abi": lmmse.INPUT_BINDING_VERIFIER_ABI,
        "verification_status": "verified",
        "input_binding_receipt_identity_sha256": expected_receipt_identity_sha256,
        "verifier_identity_sha256": expected_verifier_identity_sha256,
    }


def _training_reference_mean(target: np.ndarray, mask: np.ndarray) -> np.ndarray:
    counts = np.sum(mask, axis=0, dtype=np.int64)
    if np.any(counts == 0):
        raise FileWorkerError("each detector needs at least one observed training target")
    total = np.sum(np.where(mask, target, 0.0), axis=0, dtype=np.float64)
    result = np.ascontiguousarray(total / counts, dtype=np.float64)
    if not np.all(np.isfinite(result)):
        raise FileWorkerError("training reference mean is non-finite")
    return result


def _write_exclusive(path: Path, payload: bytes) -> None:
    try:
        with path.open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError as exc:
        raise FileWorkerError(f"output already exists: {path}") from exc


def _npz_bytes(artifact: Mapping[str, Any]) -> bytes:
    stream = io.BytesIO()
    np.savez_compressed(
        stream,
        observation_mask=artifact["observation_mask"],
        prediction_original=artifact["prediction_original"],
        training_reference_mean_original=artifact["training_reference_mean_original"],
        true_original=artifact["true_original"],
    )
    return stream.getvalue()


def run_file_worker(
    *,
    training_graph_input: Path,
    validation_visible: Path,
    guidance_npz: Path,
    guidance_manifest: Path,
    service_binding: Path,
    output_directory: Path,
) -> dict[str, Any]:
    """Execute and exclusively publish one deterministic sample-LMMSE curve."""

    host = socket.gethostname().split(".", 1)[0]
    if NODE_PATTERN.fullmatch(host) is None:
        raise FileWorkerError("scientific execution requires node001 through node007")
    if output_directory.exists():
        raise FileWorkerError(f"output directory already exists: {output_directory}")
    inputs = load_inputs(
        training_graph_input,
        validation_visible,
        guidance_npz,
        guidance_manifest,
    )
    service = _load_service_binding(service_binding)
    points, _ = lmmse.formal_budget_design(
        inputs.complete_ranking,
        K_op=inputs.K_op,
        deployable_capacity=inputs.deployable_capacity,
    )
    bundle_points = bundle_core.formal_budget_grid(
        inputs.complete_ranking,
        K_op=inputs.K_op,
        deployable_capacity=inputs.deployable_capacity,
    )
    if [point["k"] for point in points] != [point["k"] for point in bundle_points]:
        raise FileWorkerError("sample-LMMSE and bundle formal budget grids differ")
    budgets = tuple(
        lmmse.ValidationBudgetInput(
            k=point["k"],
            selected_model_input_z=inputs.validation_model_input_z[
                :, inputs.complete_ranking[: point["k"]]
            ],
            selected_observation_mask=inputs.validation_observation_mask[
                :, inputs.complete_ranking[: point["k"]]
            ],
        )
        for point in points
    )
    work_order_arguments = {
        "identity_payload": inputs.identity_payload,
        "K_op": inputs.K_op,
        "deployable_capacity": inputs.deployable_capacity,
        "inverse_transform": "expm1",
        "node_ids": inputs.node_ids,
        "training_time_axis": inputs.training_time_axis,
        "validation_time_axis": inputs.validation_time_axis,
        "stage1_basis": inputs.low_frequency_basis,
        "complete_ranking": inputs.complete_ranking,
        "training_model_input_z": inputs.training_model_input_z,
        "training_observation_mask": inputs.training_observation_mask,
        "training_impute_transformed": inputs.training_impute_transformed,
        "training_center_transformed": inputs.training_center_transformed,
        "training_scale_transformed": inputs.training_scale_transformed,
        "budgets": budgets,
    }
    receipt_bytes = lmmse.construct_untrusted_input_binding_receipt(
        verifier_identity_sha256=INPUT_BINDING_VERIFIER_IDENTITY_SHA256,
        **work_order_arguments,
    )
    receipt = lmmse.load_canonical_json_bytes(receipt_bytes)
    trust_arguments = {
        "expected_input_binding_receipt_identity_sha256": receipt["receipt_identity_sha256"],
        "expected_input_binding_verifier_identity_sha256": (INPUT_BINDING_VERIFIER_IDENTITY_SHA256),
        "input_binding_verifier": _input_binding_verifier,
    }
    work_order = lmmse.build_work_order(
        input_binding_receipt_bytes=receipt_bytes,
        **trust_arguments,
        **work_order_arguments,
    )
    result = lmmse.run_formal_validation(work_order, **trust_arguments)
    predictions = {prediction.k: prediction for prediction in result.predictions}
    training_reference = _training_reference_mean(
        inputs.training_target_original,
        inputs.training_observation_mask,
    )
    ranking_sha = bundle_core.index_sha256(
        inputs.complete_ranking,
        domain=bundle_core.COMPLETE_RANKING_DOMAIN,
    )

    try:
        output_directory.mkdir(parents=True, exist_ok=False)
    except FileExistsError as exc:
        raise FileWorkerError(f"output directory already exists: {output_directory}") from exc
    records: list[dict[str, Any]] = []
    try:
        for point in bundle_points:
            k = point["k"]
            prediction = predictions.get(k)
            if prediction is None:
                raise FileWorkerError(f"sample-LMMSE result is missing budget k={k}")
            artifact = bundle_core.make_validation_prediction_artifact(
                true_original=inputs.validation_target_original,
                prediction_original=prediction.prediction_original,
                observation_mask=inputs.validation_observation_mask,
                training_reference_mean_original=training_reference,
                scale_id=inputs.scale_id,
                placement_id=service["placement_id"],
                decoder_id=lmmse.DECODER_ID,
                model_seed=MODEL_SEED,
                k=k,
                prefix_sha256=point["prefix_sha256"],
                service_manifest_identity_sha256=service["service_manifest_identity_sha256"],
                service_plan_identity_sha256=service["service_plan_identity_sha256"],
                stage1_guidance_identity_sha256=inputs.stage1_guidance_identity_sha256,
                ranking_sha256=ranking_sha,
                split_identity_sha256=inputs.identity_payload["split_identity_sha256"],
                source_identity_sha256=inputs.identity_payload[
                    "validation_visible_source_identity_sha256"
                ],
                sealed_holdout_index_sha256=service["sealed_holdout_index_sha256"],
                validation_time_axis_sha256=inputs.validation_time_axis_sha256,
            )
            stem = f"{lmmse.DECODER_ID}_k{k:05d}_seed{MODEL_SEED}"
            metadata_path = output_directory / f"{stem}.metadata.json"
            payload_path = output_directory / f"{stem}.payload.npz"
            metadata_bytes = bundle_core.canonical_json_bytes(artifact["metadata"])
            payload_bytes = _npz_bytes(artifact)
            _write_exclusive(metadata_path, metadata_bytes)
            _write_exclusive(payload_path, payload_bytes)
            metadata = artifact["metadata"]
            records.append(
                {
                    "artifact_identity_sha256": metadata["artifact_identity_sha256"],
                    "k": k,
                    "metadata_file_sha256": hashlib.sha256(metadata_bytes).hexdigest(),
                    "metadata_path": metadata_path.name,
                    "model_seed": MODEL_SEED,
                    "payload_file_sha256": hashlib.sha256(payload_bytes).hexdigest(),
                    "payload_path": payload_path.name,
                }
            )
        inventory = {
            "schema": INVENTORY_SCHEMA,
            "scientific_operation": "train_only_sample_lmmse_validation_prediction",
            "scale_id": inputs.scale_id,
            "placement_id": service["placement_id"],
            "decoder_id": lmmse.DECODER_ID,
            "model_seeds": [MODEL_SEED],
            "K_op": inputs.K_op,
            "deployable_capacity": inputs.deployable_capacity,
            "ranking": inputs.complete_ranking.tolist(),
            "ranking_sha256": ranking_sha,
            "stage1_guidance_identity_sha256": inputs.stage1_guidance_identity_sha256,
            "service_manifest_identity_sha256": service["service_manifest_identity_sha256"],
            "service_plan_identity_sha256": service["service_plan_identity_sha256"],
            "split_identity_sha256": inputs.identity_payload["split_identity_sha256"],
            "source_identity_sha256": inputs.identity_payload[
                "validation_visible_source_identity_sha256"
            ],
            "sealed_holdout_index_sha256": service["sealed_holdout_index_sha256"],
            "validation_time_axis_sha256": inputs.validation_time_axis_sha256,
            "work_order_identity_sha256": work_order.work_order_identity_sha256,
            "result_identity_sha256": result.manifest["result_identity_sha256"],
            "artifacts": records,
        }
        _write_exclusive(
            output_directory / "inventory.json",
            bundle_core.canonical_json_bytes(inventory),
        )
    except BaseException as exc:
        if isinstance(exc, FileWorkerError):
            raise
        raise FileWorkerError(
            f"prediction publication is incomplete; preserve {output_directory}"
        ) from exc
    return inventory


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training-graph-input", type=Path)
    parser.add_argument("--validation-visible", type=Path)
    parser.add_argument("--guidance-npz", type=Path)
    parser.add_argument("--guidance-manifest", type=Path)
    parser.add_argument("--service-binding", type=Path)
    parser.add_argument("--output-directory", type=Path)
    parser.add_argument(
        "--run",
        action="store_true",
        help="run the estimator and publish prediction artifacts on node001-node007",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = make_parser()
    args = parser.parse_args(argv)
    plan = {
        "schema": SCHEMA,
        "mode": "run" if args.run else "plan",
        "scientific_execution": bool(args.run),
        "required_node_pattern": "node001-node007",
        "decoder_id": lmmse.DECODER_ID,
        "model_seeds": [MODEL_SEED],
        "inputs": {
            "training_graph_input": str(args.training_graph_input)
            if args.training_graph_input is not None
            else None,
            "validation_visible": str(args.validation_visible)
            if args.validation_visible is not None
            else None,
            "guidance_npz": str(args.guidance_npz) if args.guidance_npz is not None else None,
            "guidance_manifest": str(args.guidance_manifest)
            if args.guidance_manifest is not None
            else None,
            "service_binding": str(args.service_binding)
            if args.service_binding is not None
            else None,
        },
        "output_directory": str(args.output_directory)
        if args.output_directory is not None
        else None,
    }
    if not args.run:
        print(bundle_core.canonical_json_bytes(plan).decode("utf-8"), end="")
        return 0
    required = {
        "training_graph_input": args.training_graph_input,
        "validation_visible": args.validation_visible,
        "guidance_npz": args.guidance_npz,
        "guidance_manifest": args.guidance_manifest,
        "service_binding": args.service_binding,
        "output_directory": args.output_directory,
    }
    missing = [name for name, value in required.items() if value is None]
    if missing:
        parser.error(
            "--run requires " + ", ".join(f"--{name.replace('_', '-')}" for name in missing)
        )
    inventory = run_file_worker(**required)
    summary = {
        "schema": SCHEMA,
        "mode": "completed",
        "output_directory": str(args.output_directory),
        "artifact_count": len(inventory["artifacts"]),
        "result_identity_sha256": inventory["result_identity_sha256"],
    }
    print(bundle_core.canonical_json_bytes(summary).decode("utf-8"), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
