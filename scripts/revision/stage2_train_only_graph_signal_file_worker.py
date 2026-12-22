"""Run Stage 2 graph-signal decoders from published train/validation files.

The worker consumes the training-only boundary, validation-visible boundary,
compact Stage 1 guidance, and the exact normalized node Laplacian.  It runs the
strict graph-bandlimited least-squares decoder and the independently tuned
train-only Laplacian/Tikhonov decoder at every point in the common dual budget
grid.  Available predictions are written in the four-array format consumed by
the validation resample bundle; a non-identifiable strict point is recorded as
unavailable and never replaced by a pseudoinverse prediction.

The default command only prints a plan and reads no input.  ``--run`` is
restricted to node001--node007, applies a process address-space limit before
loading arrays, and publishes into a new output directory without replacement.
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
import scipy.sparse as sp

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.revision import stage2_actionable_node_bandwidth as actionable
from scripts.revision import stage2_stage1_guided_complete_ranking as ranking_core
from scripts.revision import stage2_train_only_graph_signal_validation as core
from scripts.revision import stage2_train_only_multilayer_v2 as multilayer
from scripts.revision import stage2_validation_curve_resample_bundle as validation_bundle

SCHEMA = "stage2_train_only_graph_signal_file_worker_v1"
INVENTORY_SCHEMA = "stage2_validation_prediction_artifact_inventory_v1"
DIAGNOSTICS_SCHEMA = "stage2_train_only_graph_signal_file_diagnostics_v1"
SERVICE_BINDING_SCHEMA = "stage2_validation_prediction_service_binding_v1"
GUIDANCE_SCHEMA = "stage2_train_only_guidance_bundle_v1"
NORMALIZED_LAPLACIAN_FILENAME = "normalized_laplacian.npz"
VALIDATION_SCHEMA = "stage2_pems_l1_raw_boundary_materialization_v1_validation_visible"
MODEL_SEED = 0
DEFAULT_PROCESS_MEMORY_LIMIT_BYTES = 64 * 1024**3
EXECUTION_NODE = re.compile(r"node00[1-7]\Z")
SHA256 = re.compile(r"[0-9a-f]{64}\Z")

GUIDANCE_ARRAY_KEYS = {
    "node_ids",
    "low_frequency_basis",
    "complete_ranking",
    "ranked_node_ids",
    "K_op",
    "deployable_capacity",
}
VALIDATION_ARRAY_FILES = {
    "validation_timestamps_us.npy",
    "validation_target_flow.npy",
    "validation_observation_mask.npy",
    "validation_model_input_z.npy",
    "validation_percent_observed.npy",
}
VALIDATION_MODEL_ARRAY_FILES = VALIDATION_ARRAY_FILES - {"validation_percent_observed.npy"}
SERVICE_BINDING_KEYS = {
    "schema",
    "placement_id",
    "service_manifest_identity_sha256",
    "service_plan_identity_sha256",
    "sealed_holdout_index_sha256",
}


class WorkerError(RuntimeError):
    """A published input, numerical run, or output violates the worker contract."""


@dataclass(frozen=True, slots=True)
class GuidanceInput:
    node_ids: np.ndarray
    low_frequency_basis: np.ndarray
    complete_ranking: np.ndarray
    K_op: int  # noqa: N815 - mathematical notation
    deployable_capacity: int
    manifest: dict[str, Any]
    identity_sha256: str
    spectral_boundary: dict[str, Any]


@dataclass(frozen=True, slots=True)
class ValidationInput:
    timestamps_us: np.ndarray
    target_original: np.ndarray
    observation_mask: np.ndarray
    model_input_z: np.ndarray
    manifest: dict[str, Any]
    source_identity_sha256: str


def _sha256(value: object, *, label: str) -> str:
    if type(value) is not str or SHA256.fullmatch(value) is None:
        raise WorkerError(f"{label} must be a lower-case SHA-256 digest")
    return value


def _load_json(path: Path, *, label: str) -> tuple[dict[str, Any], bytes]:
    try:
        raw = path.read_bytes()
        value = json.loads(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise WorkerError(f"{label} could not be read as JSON") from exc
    if type(value) is not dict:
        raise WorkerError(f"{label} must contain a JSON object")
    return value, raw


def _verify_payload_identity(manifest: Mapping[str, Any], *, label: str) -> str:
    if type(manifest) is not dict:
        raise WorkerError(f"{label} must be a plain object")
    body = dict(manifest)
    claimed = _sha256(body.pop("manifest_payload_sha256", None), label=f"{label} identity")
    # The raw-boundary producer signs its newline-terminated canonical JSON.
    if multilayer.canonical_sha256(body) != claimed:
        raise WorkerError(f"{label} payload identity differs")
    return claimed


def _read_manifested_npy(
    directory: Path,
    *,
    name: str,
    record: object,
) -> np.ndarray:
    if type(record) is not dict or set(record) != {
        "path",
        "bytes",
        "file_sha256",
        "semantic_sha256",
    }:
        raise WorkerError(f"validation artifact record differs for {name}")
    if record["path"] != f"validation_visible/{name}":
        raise WorkerError(f"validation artifact path differs for {name}")
    expected_bytes = record["bytes"]
    if type(expected_bytes) is not int or expected_bytes <= 0:
        raise WorkerError(f"validation artifact byte count is invalid for {name}")
    expected_sha = _sha256(record["file_sha256"], label=f"validation artifact {name}")
    _sha256(record["semantic_sha256"], label=f"validation artifact {name} semantic identity")
    path = directory / name
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise WorkerError(f"validation artifact could not be read: {name}") from exc
    if len(raw) != expected_bytes or hashlib.sha256(raw).hexdigest() != expected_sha:
        raise WorkerError(f"validation artifact bytes differ for {name}")
    try:
        value = np.load(io.BytesIO(raw), allow_pickle=False)
    except (OSError, ValueError) as exc:
        raise WorkerError(f"validation artifact is not a portable NPY array: {name}") from exc
    if type(value) is not np.ndarray:
        raise WorkerError(f"validation artifact is not a base ndarray: {name}")
    return np.ascontiguousarray(value)


def load_validation_visible(
    directory: Path | str,
    *,
    training_boundary: multilayer.TrainingBoundary,
) -> ValidationInput:
    directory = Path(directory)
    if directory.name != "validation_visible" or not directory.is_dir():
        raise WorkerError("validation input directory must be named validation_visible")
    manifest, _raw = _load_json(directory / "manifest.json", label="validation manifest")
    if manifest.get("schema") != VALIDATION_SCHEMA:
        raise WorkerError("validation manifest schema differs")
    source_identity = _verify_payload_identity(manifest, label="validation manifest")
    records = manifest.get("validation_artifacts")
    if type(records) is not dict or set(records) != VALIDATION_ARRAY_FILES:
        raise WorkerError("validation artifact inventory is not exact")
    training_record = manifest.get("training_graph_input_manifest")
    if type(training_record) is not dict or training_record.get("file_sha256") != (
        training_boundary.manifest_file_sha256
    ):
        raise WorkerError("validation and training views refer to different training manifests")
    if manifest.get("training_artifacts") != training_boundary.manifest.get("artifacts"):
        raise WorkerError("validation view carries a different training artifact inventory")
    for field in ("scale_id", "detector_contract", "preprocessing_contract", "split_commitment"):
        if manifest.get(field) != training_boundary.manifest.get(field):
            raise WorkerError(f"validation and training views differ for {field}")

    arrays = {
        name: _read_manifested_npy(directory, name=name, record=records[name])
        for name in sorted(VALIDATION_MODEL_ARRAY_FILES)
    }
    timestamps = arrays["validation_timestamps_us.npy"]
    target = arrays["validation_target_flow.npy"]
    mask = arrays["validation_observation_mask.npy"]
    model_input = arrays["validation_model_input_z.npy"]
    node_count = len(training_boundary.arrays["detector_ids.npy"])
    if timestamps.dtype != np.dtype(np.int64) or timestamps.ndim != 1 or len(timestamps) < 2:
        raise WorkerError("validation timestamps must be a non-empty increasing int64 axis")
    if np.any(timestamps[1:] <= timestamps[:-1]):
        raise WorkerError("validation timestamps are not strictly increasing")
    expected_shape = (len(timestamps), node_count)
    if (
        target.dtype != np.dtype(np.float64)
        or model_input.dtype != np.dtype(np.float64)
        or mask.dtype != np.dtype(np.bool_)
        or target.shape != expected_shape
        or model_input.shape != expected_shape
        or mask.shape != expected_shape
    ):
        raise WorkerError("validation arrays have inconsistent dtype or [time,node] shape")
    if np.any(mask & (~np.isfinite(target) | (target < 0.0))):
        raise WorkerError("observed validation target contains an invalid value")
    if np.any(~mask & ~np.isnan(target)):
        raise WorkerError("unobserved validation target must be NaN")
    if not np.all(np.isfinite(model_input)):
        raise WorkerError("validation model input contains a non-finite value")
    return ValidationInput(
        timestamps_us=timestamps,
        target_original=target,
        observation_mask=mask,
        model_input_z=model_input,
        manifest=manifest,
        source_identity_sha256=source_identity,
    )


def load_guidance(guidance_npz: Path | str, guidance_manifest: Path | str) -> GuidanceInput:
    npz_path = Path(guidance_npz)
    manifest_path = Path(guidance_manifest)
    if npz_path.name != "guidance.npz" or manifest_path.name != "manifest.json":
        raise WorkerError("guidance files must be named guidance.npz and manifest.json")
    if npz_path.parent != manifest_path.parent:
        raise WorkerError("guidance NPZ and manifest must share one directory")
    manifest, _raw = _load_json(manifest_path, label="guidance manifest")
    if manifest.get("schema") != GUIDANCE_SCHEMA:
        raise WorkerError("guidance manifest schema differs")
    try:
        with np.load(npz_path, allow_pickle=False) as archive:
            if set(archive.files) != GUIDANCE_ARRAY_KEYS:
                raise WorkerError("guidance NPZ array inventory is not exact")
            arrays = {name: np.array(archive[name], copy=True, order="C") for name in archive.files}
    except (OSError, ValueError) as exc:
        raise WorkerError("guidance NPZ could not be loaded") from exc
    node_ids = arrays["node_ids"]
    basis = arrays["low_frequency_basis"]
    ranking = arrays["complete_ranking"]
    ranked_ids = arrays["ranked_node_ids"]
    k_value = arrays["K_op"]
    capacity_value = arrays["deployable_capacity"]
    if (
        node_ids.dtype != np.dtype(np.int64)
        or ranking.dtype != np.dtype(np.int64)
        or ranked_ids.dtype != np.dtype(np.int64)
        or basis.dtype != np.dtype(np.float64)
        or k_value.dtype != np.dtype(np.int64)
        or capacity_value.dtype != np.dtype(np.int64)
        or node_ids.ndim != 1
        or ranking.shape != node_ids.shape
        or ranked_ids.shape != node_ids.shape
        or basis.ndim != 2
        or basis.shape[0] != len(node_ids)
        or k_value.shape != ()
        or capacity_value.shape != ()
    ):
        raise WorkerError("guidance arrays have inconsistent dtype or shape")
    k_op = int(k_value)
    capacity = int(capacity_value)
    if not 1 <= k_op < len(node_ids) or basis.shape[1] != k_op:
        raise WorkerError("guidance K_op must be smaller than N and match the basis")
    if not k_op <= capacity <= len(node_ids):
        raise WorkerError("guidance deployable capacity is inconsistent")
    if len(np.unique(node_ids)) != len(node_ids):
        raise WorkerError("guidance node IDs contain duplicates")
    if not np.array_equal(np.sort(ranking), np.arange(len(node_ids), dtype=np.int64)):
        raise WorkerError("guidance ranking is not a complete node-index permutation")
    if not np.array_equal(ranked_ids, node_ids[ranking]):
        raise WorkerError("guidance ranked node IDs disagree with the ranking")
    if not np.all(np.isfinite(basis)):
        raise WorkerError("guidance low-frequency basis contains a non-finite value")

    bandwidth = manifest.get("actionable_bandwidth")
    placement = manifest.get("detector_placement")
    graph_record = manifest.get("graph_artifact")
    if type(bandwidth) is not dict or type(placement) is not dict or type(graph_record) is not dict:
        raise WorkerError("guidance manifest scientific records are incomplete")
    if bandwidth.get("K_op") != k_op or placement.get("deployable_capacity") != capacity:
        raise WorkerError("guidance manifest dimensions differ from its arrays")
    ranking_manifest = placement.get("ranking_manifest")
    if type(ranking_manifest) is not dict:
        raise WorkerError("guidance manifest lacks the complete-ranking record")
    try:
        ranking_core.verify_complete_ranking_result(
            ranking_core.CompleteRankingResult(ranking=ranking, manifest=ranking_manifest),
            low_frequency_basis=basis,
        )
    except ranking_core.RankingContractError as exc:
        raise WorkerError("guidance ranking or basis differs from its manifest") from exc
    ranking_identities = ranking_manifest.get("identities")
    if (
        type(ranking_identities) is not dict
        or ranking_identities.get("scale_id") != manifest.get("scale_id")
        or ranking_identities.get("actionable_bandwidth_sha256") != bandwidth.get("identity_sha256")
        or ranking_identities.get("node_order_sha256") != actionable.array_sha256(node_ids)
    ):
        raise WorkerError("guidance ranking scientific identities differ")
    evidence = bandwidth.get("spectral_boundary_evidence")
    if type(evidence) is not dict:
        raise WorkerError("guidance manifest lacks spectral boundary evidence")
    return GuidanceInput(
        node_ids=node_ids,
        low_frequency_basis=basis,
        complete_ranking=ranking,
        K_op=k_op,
        deployable_capacity=capacity,
        manifest=manifest,
        identity_sha256=validation_bundle.canonical_sha256(manifest),
        spectral_boundary=dict(evidence),
    )


def load_service_binding(path: Path | str) -> dict[str, Any]:
    binding, _raw = _load_json(Path(path), label="service binding")
    if set(binding) != SERVICE_BINDING_KEYS or binding.get("schema") != SERVICE_BINDING_SCHEMA:
        raise WorkerError("service binding schema or field set differs")
    placement_id = binding.get("placement_id")
    if type(placement_id) is not str or not placement_id.strip():
        raise WorkerError("service binding placement_id must be non-empty")
    for field in SERVICE_BINDING_KEYS - {"schema", "placement_id"}:
        _sha256(binding[field], label=f"service binding {field}")
    return binding


def load_normalized_laplacian(
    path: Path | str,
    *,
    guidance: GuidanceInput,
) -> sp.csr_matrix:
    try:
        value = sp.load_npz(Path(path))
    except (OSError, ValueError) as exc:
        raise WorkerError("Laplacian NPZ could not be loaded") from exc
    if type(value) is not sp.csr_matrix or value.dtype != np.dtype(np.float64):
        raise WorkerError("Laplacian NPZ must contain an exact float64 CSR matrix")
    bandwidth = guidance.manifest["actionable_bandwidth"]
    expected = _sha256(bandwidth.get("operator_sha256"), label="guidance operator identity")
    evidence_operator = _sha256(
        guidance.spectral_boundary.get("operator_sha256"),
        label="guidance spectral-boundary operator identity",
    )
    observed = actionable.sparse_matrix_sha256(value)
    if expected != evidence_operator or observed != expected:
        raise WorkerError("Laplacian differs from the guidance operator")
    return value


def _validate_training_arrays(
    boundary: multilayer.TrainingBoundary,
    guidance: GuidanceInput,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    required = (
        "detector_ids.npy",
        "train_timestamps_us.npy",
        "train_target_flow.npy",
        "train_observation_mask.npy",
        "train_model_input_z.npy",
        "train_center_log1p.npy",
        "train_scale_log1p.npy",
    )
    if any(name not in boundary.arrays for name in required):
        raise WorkerError("training boundary lacks a graph-signal input array")
    node_ids = np.asarray(boundary.arrays["detector_ids.npy"])
    timestamps = np.asarray(boundary.arrays["train_timestamps_us.npy"])
    target = np.asarray(boundary.arrays["train_target_flow.npy"])
    mask = np.asarray(boundary.arrays["train_observation_mask.npy"])
    model_input = np.asarray(boundary.arrays["train_model_input_z.npy"])
    center = np.asarray(boundary.arrays["train_center_log1p.npy"])
    scale = np.asarray(boundary.arrays["train_scale_log1p.npy"])
    if not np.array_equal(node_ids, guidance.node_ids):
        raise WorkerError("training boundary and guidance use different node order")
    if timestamps.dtype != np.dtype(np.int64) or timestamps.ndim != 1 or len(timestamps) < 4:
        raise WorkerError("training timestamps must be an int64 axis with at least four rows")
    if np.any(timestamps[1:] <= timestamps[:-1]):
        raise WorkerError("training timestamps are not strictly increasing")
    shape = (len(timestamps), len(node_ids))
    if (
        target.dtype != np.dtype(np.float64)
        or model_input.dtype != np.dtype(np.float64)
        or mask.dtype != np.dtype(np.bool_)
        or center.dtype != np.dtype(np.float64)
        or scale.dtype != np.dtype(np.float64)
        or target.shape != shape
        or model_input.shape != shape
        or mask.shape != shape
        or center.shape != (len(node_ids),)
        or scale.shape != (len(node_ids),)
    ):
        raise WorkerError("training arrays have inconsistent dtype or shape")
    if np.any(mask & (~np.isfinite(target) | (target < 0.0))):
        raise WorkerError("observed training target contains an invalid value")
    if not np.all(np.isfinite(model_input)) or not np.all(np.isfinite(center)):
        raise WorkerError("training model input or center contains a non-finite value")
    if not np.all(np.isfinite(scale)) or np.any(scale <= 0.0):
        raise WorkerError("training scale is not finite and positive")
    return timestamps, target, mask, model_input, center, scale


def _training_reference_mean(target: np.ndarray, mask: np.ndarray) -> np.ndarray:
    counts = np.sum(mask, axis=0, dtype=np.int64)
    if np.any(counts == 0):
        raise WorkerError("training reference mean is undefined for an unobserved node")
    total = np.sum(np.where(mask, target, 0.0), axis=0, dtype=np.float64)
    result = np.ascontiguousarray(total / counts, dtype=np.float64)
    if not np.all(np.isfinite(result)):
        raise WorkerError("training reference mean contains a non-finite value")
    return result


def _sampling_step_us(manifest: Mapping[str, Any]) -> int:
    split = manifest.get("split_commitment")
    policy = split.get("policy") if type(split) is dict else None
    seconds = policy.get("sampling_seconds") if type(policy) is dict else None
    if type(seconds) is not int or seconds <= 0:
        raise WorkerError("split policy lacks a positive sampling_seconds value")
    return seconds * 1_000_000


def _context(
    boundary: multilayer.TrainingBoundary,
    validation: ValidationInput,
    guidance: GuidanceInput,
    laplacian: sp.csr_matrix,
) -> tuple[core.GraphSignalContext, np.ndarray]:
    train_axis, train_target, train_mask, train_z, center, scale = _validate_training_arrays(
        boundary, guidance
    )
    if validation.manifest.get("scale_id") != guidance.manifest.get("scale_id"):
        raise WorkerError("validation and guidance scale IDs differ")
    graph_record = guidance.manifest["graph_artifact"]
    if graph_record.get("training_graph_input_manifest_sha256") != (boundary.manifest_file_sha256):
        raise WorkerError("guidance and training boundary refer to different manifests")
    if validation.model_input_z.shape[1] != len(guidance.node_ids):
        raise WorkerError("validation node count differs from guidance")
    nominal_step = _sampling_step_us(validation.manifest)
    if np.any(np.diff(train_axis) != nominal_step) or np.any(
        np.diff(validation.timestamps_us) != nominal_step
    ):
        raise WorkerError("training or validation time axis differs from the split cadence")

    evidence = guidance.spectral_boundary
    required_evidence = {
        "low_frequency_mode_count",
        "cutoff_eigenvalue",
        "next_eigenvalue",
        "count_method",
        "spectrum_complete",
        "low_frequency_prefix_certified",
        "operator_sha256",
    }
    if set(evidence) != required_evidence:
        raise WorkerError("guidance spectral boundary evidence field set differs")
    if (
        evidence["low_frequency_mode_count"] != guidance.K_op
        or evidence["spectrum_complete"] is not True
        or evidence["low_frequency_prefix_certified"] is not True
        or evidence["next_eigenvalue"] is None
    ):
        raise WorkerError("guidance spectral boundary is not a complete K_op < N boundary")
    split = validation.manifest["split_commitment"]
    preprocessing = validation.manifest["preprocessing_contract"]
    identity_payload = {
        "schema": "stage2_graph_signal_visible_identities_v1",
        "scale_id": str(validation.manifest["scale_id"]),
        "training_source_identity_sha256": boundary.manifest_payload_sha256,
        "validation_visible_source_identity_sha256": validation.source_identity_sha256,
        "split_identity_sha256": validation_bundle.canonical_sha256(split),
        "validation_time_axis_identity_sha256": core.array_sha256(
            validation.timestamps_us,
            domain="stage2_graph_signal_validation_time_axis_v1",
        ),
        "node_order_identity_sha256": core.array_sha256(
            guidance.node_ids,
            domain="stage2_graph_signal_node_ids_v1",
        ),
        "training_graph_identity_sha256": _sha256(
            graph_record.get("graph_fingerprint"), label="training graph identity"
        ),
        "actionable_bandwidth_identity_sha256": _sha256(
            guidance.manifest["actionable_bandwidth"].get("identity_sha256"),
            label="actionable bandwidth identity",
        ),
        "preprocessing_identity_sha256": validation_bundle.canonical_sha256(preprocessing),
    }
    midpoint = len(train_axis) // 2
    folds = (
        core.TrainingTuningFold("training_early", np.arange(midpoint, dtype=np.int64)),
        core.TrainingTuningFold(
            "training_late", np.arange(midpoint, len(train_axis), dtype=np.int64)
        ),
    )
    try:
        boundary_evidence = core.Stage1SpectralBoundaryEvidence(
            low_frequency_mode_count=guidance.K_op,
            cutoff_eigenvalue=evidence["cutoff_eigenvalue"],
            next_eigenvalue=evidence["next_eigenvalue"],
            count_method=evidence["count_method"],
            laplacian_sha256=core.sparse_csr_sha256(
                laplacian,
                domain="stage2_graph_signal_laplacian_csr_v1",
            ),
            basis_sha256=core.array_sha256(
                guidance.low_frequency_basis,
                domain="stage2_graph_signal_low_frequency_basis_v1",
            ),
        )
        context = core.build_context(
            identity_payload=identity_payload,
            K_op=guidance.K_op,
            deployable_capacity=guidance.deployable_capacity,
            inverse_transform="expm1",
            node_ids=guidance.node_ids,
            training_time_axis=np.ascontiguousarray(train_axis, dtype=np.int64),
            validation_time_axis=validation.timestamps_us,
            stage1_low_frequency_basis=guidance.low_frequency_basis,
            stage1_spectral_boundary_evidence=boundary_evidence,
            laplacian=laplacian,
            laplacian_type=core.COLLAPSED_NORMALIZED_LAPLACIAN_TYPE,
            complete_ranking=guidance.complete_ranking,
            training_model_input_z=np.ascontiguousarray(train_z, dtype=np.float64),
            training_observation_mask=np.ascontiguousarray(train_mask, dtype=np.bool_),
            training_center_transformed=np.ascontiguousarray(center, dtype=np.float64),
            training_scale_transformed=np.ascontiguousarray(scale, dtype=np.float64),
            training_tuning_folds=folds,
        )
    except (core.ContractError, core.NumericalGateError) as exc:
        raise WorkerError("graph-signal context failed its scientific contract") from exc
    return context, _training_reference_mean(train_target, train_mask)


def _write_exclusive(path: Path, payload: bytes) -> str:
    try:
        with path.open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError as exc:
        raise WorkerError(f"exclusive output write failed: {path}") from exc
    return hashlib.sha256(payload).hexdigest()


def _prediction_payload_bytes(artifact: Mapping[str, Any]) -> bytes:
    stream = io.BytesIO()
    np.savez_compressed(
        stream,
        observation_mask=artifact["observation_mask"],
        prediction_original=artifact["prediction_original"],
        training_reference_mean_original=artifact["training_reference_mean_original"],
        true_original=artifact["true_original"],
    )
    return stream.getvalue()


def _publish_prediction(
    output: Path,
    *,
    artifact: Mapping[str, Any],
    decoder_id: str,
    k: int,
) -> dict[str, Any]:
    stem = f"{decoder_id}_k{k:05d}_seed0"
    metadata_name = f"{stem}.metadata.json"
    payload_name = f"{stem}.payload.npz"
    metadata_bytes = validation_bundle.canonical_json_bytes(artifact["metadata"])
    payload_bytes = _prediction_payload_bytes(artifact)
    metadata_sha = _write_exclusive(output / metadata_name, metadata_bytes)
    payload_sha = _write_exclusive(output / payload_name, payload_bytes)
    return {
        "artifact_identity_sha256": artifact["metadata"]["artifact_identity_sha256"],
        "k": k,
        "metadata_file_sha256": metadata_sha,
        "metadata_path": metadata_name,
        "model_seed": MODEL_SEED,
        "payload_file_sha256": payload_sha,
        "payload_path": payload_name,
    }


def execute(
    *,
    training_graph_input: Path,
    validation_visible: Path,
    guidance_npz: Path,
    guidance_manifest: Path,
    service_binding: Path,
    output_directory: Path,
) -> dict[str, Any]:
    """Validate inputs, run every formal budget, and publish inventory last."""

    if output_directory.exists():
        raise WorkerError(f"output directory already exists: {output_directory}")
    try:
        boundary = multilayer.load_training_boundary(training_graph_input)
    except (multilayer.ContractError, OSError, ValueError) as exc:
        raise WorkerError("training graph input could not be loaded") from exc
    validation = load_validation_visible(validation_visible, training_boundary=boundary)
    guidance = load_guidance(guidance_npz, guidance_manifest)
    service = load_service_binding(service_binding)
    laplacian = load_normalized_laplacian(
        guidance_npz.parent / NORMALIZED_LAPLACIAN_FILENAME,
        guidance=guidance,
    )
    context, training_reference = _context(boundary, validation, guidance, laplacian)
    points = validation_bundle.formal_budget_grid(
        guidance.complete_ranking,
        K_op=guidance.K_op,
        deployable_capacity=guidance.deployable_capacity,
    )
    if tuple(point["k"] for point in points) != context.allowed_budget_ks:
        raise WorkerError("core and validation bundle dual budget grids differ")
    time_axis = validation_bundle.make_validation_time_axis_structure(
        validation.timestamps_us.tolist(),
        nominal_step=_sampling_step_us(validation.manifest),
    )
    ranking_sha = validation_bundle.index_sha256(
        guidance.complete_ranking,
        domain=validation_bundle.COMPLETE_RANKING_DOMAIN,
    )
    split_sha = validation_bundle.canonical_sha256(validation.manifest["split_commitment"])

    try:
        output_directory.mkdir(parents=True, exist_ok=False)
    except OSError as exc:
        raise WorkerError(f"could not create output directory: {output_directory}") from exc
    artifact_records: dict[str, list[dict[str, Any]]] = {
        core.TIKHONOV_DECODER_ID: [],
        core.STRICT_DECODER_ID: [],
    }
    unavailable_strict: list[dict[str, Any]] = []
    diagnostic_records: list[dict[str, Any]] = []
    try:
        for point in points:
            k = int(point["k"])
            prefix = guidance.complete_ranking[:k]
            budget = core.ValidationBudgetInput(
                k=k,
                selected_node_indices=np.ascontiguousarray(prefix, dtype=np.int64),
                selected_model_input_z=np.ascontiguousarray(
                    validation.model_input_z[:, prefix], dtype=np.float64
                ),
                selected_observation_mask=np.ascontiguousarray(
                    validation.observation_mask[:, prefix], dtype=np.bool_
                ),
            )
            result = core.run_budget(context, budget)
            common = {
                "true_original": validation.target_original,
                "observation_mask": validation.observation_mask,
                "training_reference_mean_original": training_reference,
                "scale_id": str(validation.manifest["scale_id"]),
                "placement_id": service["placement_id"],
                "model_seed": MODEL_SEED,
                "k": k,
                "prefix_sha256": point["prefix_sha256"],
                "service_manifest_identity_sha256": service["service_manifest_identity_sha256"],
                "service_plan_identity_sha256": service["service_plan_identity_sha256"],
                "stage1_guidance_identity_sha256": guidance.identity_sha256,
                "ranking_sha256": ranking_sha,
                "split_identity_sha256": split_sha,
                "source_identity_sha256": validation.source_identity_sha256,
                "sealed_holdout_index_sha256": service["sealed_holdout_index_sha256"],
                "validation_time_axis_sha256": time_axis["identity_sha256"],
            }
            tikhonov_artifact = validation_bundle.make_validation_prediction_artifact(
                prediction_original=result.tikhonov_prediction_original,
                decoder_id=core.TIKHONOV_DECODER_ID,
                **common,
            )
            artifact_records[core.TIKHONOV_DECODER_ID].append(
                _publish_prediction(
                    output_directory,
                    artifact=tikhonov_artifact,
                    decoder_id=core.TIKHONOV_DECODER_ID,
                    k=k,
                )
            )
            if result.strict_prediction_original is None:
                strict = result.diagnostics["strict_graph_bandlimited"]
                unavailable_strict.append(
                    {
                        "decoder_id": core.STRICT_DECODER_ID,
                        "k": k,
                        "model_seed": MODEL_SEED,
                        "prefix_sha256": point["prefix_sha256"],
                        "status": "unavailable",
                        "unavailable_reasons": strict["unavailable_reasons"],
                    }
                )
            else:
                strict_artifact = validation_bundle.make_validation_prediction_artifact(
                    prediction_original=result.strict_prediction_original,
                    decoder_id=core.STRICT_DECODER_ID,
                    **common,
                )
                artifact_records[core.STRICT_DECODER_ID].append(
                    _publish_prediction(
                        output_directory,
                        artifact=strict_artifact,
                        decoder_id=core.STRICT_DECODER_ID,
                        k=k,
                    )
                )
            diagnostics_name = f"graph_signal_k{k:05d}.diagnostics.json"
            diagnostics_payload = validation_bundle.canonical_json_bytes(
                {
                    "schema": DIAGNOSTICS_SCHEMA,
                    "k": k,
                    "core_diagnostics": result.diagnostics,
                    "core_result_manifest": result.manifest,
                }
            )
            diagnostic_records.append(
                {
                    "k": k,
                    "path": diagnostics_name,
                    "file_sha256": _write_exclusive(
                        output_directory / diagnostics_name, diagnostics_payload
                    ),
                }
            )
    except BaseException as exc:
        if isinstance(exc, WorkerError):
            raise
        raise WorkerError(
            f"graph-signal publication is incomplete; preserve {output_directory}"
        ) from exc

    inventory = {
        "schema": INVENTORY_SCHEMA,
        "scale_id": str(validation.manifest["scale_id"]),
        "placement_id": service["placement_id"],
        "partition": "validation",
        "scientific_operation": "train_only_graph_signal_validation_prediction",
        "decoder_stochasticity": validation_bundle.DETERMINISTIC_DECODER,
        "model_seed": MODEL_SEED,
        "K_op": guidance.K_op,
        "deployable_capacity": guidance.deployable_capacity,
        "laplacian_type": core.COLLAPSED_NORMALIZED_LAPLACIAN_TYPE,
        "budget_grid": list(points),
        "ranking": guidance.complete_ranking.tolist(),
        "ranking_sha256": ranking_sha,
        "stage1_guidance_identity_sha256": guidance.identity_sha256,
        "service_manifest_identity_sha256": service["service_manifest_identity_sha256"],
        "service_plan_identity_sha256": service["service_plan_identity_sha256"],
        "split_identity_sha256": split_sha,
        "source_identity_sha256": validation.source_identity_sha256,
        "sealed_holdout_index_sha256": service["sealed_holdout_index_sha256"],
        "validation_visible_source_identity_sha256": validation.source_identity_sha256,
        "validation_time_axis_sha256": time_axis["identity_sha256"],
        "decoder_ids": [core.STRICT_DECODER_ID, core.TIKHONOV_DECODER_ID],
        "artifacts": [
            record
            for decoder_id in (core.STRICT_DECODER_ID, core.TIKHONOV_DECODER_ID)
            for record in artifact_records[decoder_id]
        ],
        "strict_unavailable": unavailable_strict,
        "diagnostic_files": diagnostic_records,
        "retained_truth_substitution_performed": False,
        "service_metric_evaluation_performed": False,
        "inventory_published_last": True,
    }
    _write_exclusive(
        output_directory / "inventory.json",
        validation_bundle.canonical_json_bytes(inventory),
    )
    return inventory


def _require_execution_node() -> str:
    host = socket.gethostname().split(".", 1)[0]
    if EXECUTION_NODE.fullmatch(host) is None:
        raise WorkerError("--run is restricted to node001--node007")
    return host


def _apply_process_memory_limit(limit_bytes: int) -> None:
    if type(limit_bytes) is not int or limit_bytes <= 0:
        raise WorkerError("process memory limit must be a positive integer")
    try:
        import resource

        _soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        if hard != resource.RLIM_INFINITY and limit_bytes > hard:
            raise WorkerError("requested process memory limit exceeds the system hard limit")
        resource.setrlimit(resource.RLIMIT_AS, (limit_bytes, hard))
    except ImportError as exc:
        raise WorkerError("--run requires POSIX process memory limits") from exc
    except OSError as exc:
        raise WorkerError("process memory limit could not be applied") from exc


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training-graph-input", type=Path)
    parser.add_argument("--validation-visible", type=Path)
    parser.add_argument("--guidance-npz", type=Path)
    parser.add_argument("--guidance-manifest", type=Path)
    parser.add_argument("--service-binding", type=Path)
    parser.add_argument("--output-directory", type=Path)
    parser.add_argument(
        "--process-memory-limit-bytes",
        type=int,
        default=DEFAULT_PROCESS_MEMORY_LIMIT_BYTES,
    )
    parser.add_argument("--run", action="store_true")
    return parser


def run(argv: Sequence[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    plan = {
        "schema": SCHEMA,
        "action": "run" if args.run else "plan",
        "training_graph_input": (
            str(args.training_graph_input) if args.training_graph_input is not None else None
        ),
        "validation_visible": (
            str(args.validation_visible) if args.validation_visible is not None else None
        ),
        "guidance_npz": str(args.guidance_npz) if args.guidance_npz is not None else None,
        "guidance_manifest": (
            str(args.guidance_manifest) if args.guidance_manifest is not None else None
        ),
        "service_binding": (
            str(args.service_binding) if args.service_binding is not None else None
        ),
        "output_directory": (
            str(args.output_directory) if args.output_directory is not None else None
        ),
        "process_memory_limit_bytes": args.process_memory_limit_bytes,
        "input_read": False,
        "write_performed": False,
        "scientific_computation_performed": False,
    }
    if not args.run:
        print(json.dumps(plan, ensure_ascii=False, sort_keys=True))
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
        make_parser().error(
            "--run requires " + ", ".join(f"--{name.replace('_', '-')}" for name in missing)
        )
    node = _require_execution_node()
    _apply_process_memory_limit(args.process_memory_limit_bytes)
    inventory = execute(
        training_graph_input=args.training_graph_input,
        validation_visible=args.validation_visible,
        guidance_npz=args.guidance_npz,
        guidance_manifest=args.guidance_manifest,
        service_binding=args.service_binding,
        output_directory=args.output_directory,
    )
    print(
        json.dumps(
            {
                **plan,
                "execution_node": node,
                "input_read": True,
                "write_performed": True,
                "scientific_computation_performed": True,
                "budget_count": len(inventory["budget_grid"]),
                "inventory": str(args.output_directory / "inventory.json"),
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    try:
        return run(argv)
    except WorkerError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "DEFAULT_PROCESS_MEMORY_LIMIT_BYTES",
    "DIAGNOSTICS_SCHEMA",
    "INVENTORY_SCHEMA",
    "MODEL_SEED",
    "SCHEMA",
    "SERVICE_BINDING_SCHEMA",
    "GuidanceInput",
    "ValidationInput",
    "WorkerError",
    "execute",
    "load_guidance",
    "load_normalized_laplacian",
    "load_service_binding",
    "load_validation_visible",
    "main",
    "make_parser",
    "run",
]
