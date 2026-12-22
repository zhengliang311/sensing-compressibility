"""Build PeMS L1 validation retention--service resample packages on CPU nodes.

The worker joins one published Stage 1-guided service definition with one or
more directories of observation-indexed validation predictions.  A separate
scientific-requirements file predeclares decoder runs, service thresholds, and
one common training-frozen spatiotemporal block-bootstrap design.  Every
decoder bundle is passed to ``stage2_validation_curve_resample_bundle``; this
module does not use the older disabled file driver.

Plan mode performs no input reads.  Scientific execution is restricted to
node001--node006.  Per-decoder packages are created without replacement and a
single ``inventory.json`` is the final completion marker.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import socket
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any, NoReturn

import numpy as np

from scripts.revision import stage2_retention_service_validation as service_core
from scripts.revision import stage2_validation_curve_resample_bundle as resample_core

SCHEMA = "stage2_pems_l1_validation_resample_file_worker_v1"
INVENTORY_SCHEMA = "stage2_pems_l1_validation_resample_inventory_v1"
REQUIREMENTS_SCHEMA = "stage2_pems_l1_validation_resample_requirements_v1"
SERVICE_BINDING_SCHEMA = "stage2_validation_prediction_service_binding_v1"
PREDICTION_INVENTORY_SCHEMA = "stage2_validation_prediction_artifact_inventory_v1"
SPATIOTEMPORAL_SCHEME = "paired_spatiotemporal_block_bootstrap"
DEFAULT_PROCESS_MEMORY_LIMIT_BYTES = 160 * 1024**3
EXECUTION_NODE = re.compile(r"node00[1-6]\Z")
DECODER_ID = re.compile(r"[a-z0-9][a-z0-9_.-]*\Z")
SHA256 = re.compile(r"[0-9a-f]{64}\Z")

PREDICTION_PAYLOAD_KEYS = {
    "observation_mask",
    "prediction_original",
    "training_reference_mean_original",
    "true_original",
}
PREDICTION_RECORD_KEYS = {
    "artifact_identity_sha256",
    "k",
    "metadata_file_sha256",
    "metadata_path",
    "model_seed",
    "payload_file_sha256",
    "payload_path",
}
SERVICE_BINDING_KEYS = {
    "placement_id",
    "schema",
    "sealed_holdout_index_sha256",
    "service_manifest_identity_sha256",
    "service_plan_identity_sha256",
}
REQUIREMENTS_KEYS = {
    "decoder_bundles",
    "resampling",
    "scale_id",
    "schema",
    "service_manifest_identity_sha256",
    "service_plan_identity_sha256",
    "service_requirements",
}
RESAMPLING_KEYS = {
    "replicate_count",
    "root_seed",
    "scheme",
    "spatial_cluster_labels",
    "time_block_length",
    "validation_time_axis_structure",
}
DECODER_BUNDLE_KEYS = {"decoder_id", "decoder_stochasticity", "model_seeds"}
REQUIREMENT_KEYS = {"direction", "metric", "threshold"}

VERIFIER_IDENTITY_SHA256 = hashlib.sha256(
    b"stage2_pems_l1_prediction_file_receipt_verifier_v1"
).hexdigest()
EXTERNAL_RECEIPT_DOMAIN = "stage2_pems_l1_prediction_file_receipt_v1"


class ResampleWorkerError(RuntimeError):
    """A published input or scientific resample package is inconsistent."""


def _reject_constant(value: str) -> NoReturn:
    raise ResampleWorkerError(f"non-finite JSON token is forbidden: {value}")


def _reject_duplicate_key(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ResampleWorkerError(f"duplicate JSON key is forbidden: {key}")
        result[key] = value
    return result


def _load_canonical_json(path: Path, *, label: str) -> tuple[dict[str, Any], bytes]:
    try:
        raw = path.read_bytes()
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_reject_duplicate_key,
            parse_constant=_reject_constant,
        )
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ResampleWorkerError(f"cannot load {label}: {path}") from exc
    if type(value) is not dict:
        raise ResampleWorkerError(f"{label} must be a JSON object")
    try:
        canonical = resample_core.canonical_json_bytes(value)
    except resample_core.ResampleBundleError as exc:
        raise ResampleWorkerError(f"{label} is not canonical JSON") from exc
    if raw != canonical:
        raise ResampleWorkerError(f"{label} is not canonical JSON")
    return value, raw


def _load_service_canonical_json(path: Path, *, label: str) -> tuple[dict[str, Any], bytes]:
    """Load JSON emitted by the frozen service-manifest serializer.

    The service contract deliberately terminates its canonical JSON with one
    line feed, whereas the resampling artifact contract does not.  Keep those
    two byte-level formats distinct instead of silently normalizing either.
    """

    try:
        raw = path.read_bytes()
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_reject_duplicate_key,
            parse_constant=_reject_constant,
        )
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ResampleWorkerError(f"cannot load {label}: {path}") from exc
    if type(value) is not dict:
        raise ResampleWorkerError(f"{label} must be a JSON object")
    try:
        canonical = service_core.canonical_json_bytes(value)
    except service_core.ContractError as exc:
        raise ResampleWorkerError(f"{label} is not canonical service JSON") from exc
    if raw != canonical:
        raise ResampleWorkerError(f"{label} is not canonical service JSON")
    return value, raw


def _sha256(value: object, *, label: str) -> str:
    if type(value) is not str or SHA256.fullmatch(value) is None:
        raise ResampleWorkerError(f"{label} must be a lowercase SHA-256")
    return value


def _positive_int(value: object, *, label: str) -> int:
    if type(value) is not int or value <= 0:
        raise ResampleWorkerError(f"{label} must be a positive integer")
    return value


def _nonnegative_int(value: object, *, label: str) -> int:
    if type(value) is not int or value < 0:
        raise ResampleWorkerError(f"{label} must be a non-negative integer")
    return value


def _mapping(value: object, *, label: str) -> dict[str, Any]:
    if type(value) is not dict:
        raise ResampleWorkerError(f"{label} must be a JSON object")
    return value


def _file_sha256(path: Path) -> str:
    try:
        with path.open("rb") as stream:
            digest = hashlib.sha256()
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
            return digest.hexdigest()
    except OSError as exc:
        raise ResampleWorkerError(f"cannot read prediction payload: {path}") from exc


@dataclass(frozen=True, slots=True)
class ServiceInputs:
    scale_id: str
    placement_id: str
    ranking: tuple[int, ...]
    K_op: int
    deployable_capacity: int
    service_manifest_identity_sha256: str
    service_plan_identity_sha256: str
    source_identity_sha256: str
    sealed_holdout_index_sha256: str
    training_partition_identity_sha256: str
    service_requirements: tuple[dict[str, Any], ...]


@dataclass(frozen=True, slots=True)
class DecoderBundle:
    decoder_id: str
    decoder_stochasticity: str
    model_seeds: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class ScientificRequirements:
    decoder_bundles: tuple[DecoderBundle, ...]
    service_requirements: tuple[dict[str, Any], ...]
    resample_plan: dict[str, Any]
    validation_time_axis_sha256: str


@dataclass(frozen=True, slots=True)
class ArtifactSource:
    inventory_file_sha256: str
    metadata: dict[str, Any]
    metadata_file_sha256: str
    metadata_path: Path
    payload_file_sha256: str
    payload_path: Path

    @property
    def coordinate(self) -> tuple[int, int]:
        return int(self.metadata["k"]), int(self.metadata["model_seed"])

    @property
    def decoder_id(self) -> str:
        return str(self.metadata["decoder_id"])

    @property
    def artifact_identity_sha256(self) -> str:
        return str(self.metadata["artifact_identity_sha256"])

    @property
    def external_receipt_sha256(self) -> str:
        return resample_core.canonical_sha256(
            {
                "artifact_identity_sha256": self.artifact_identity_sha256,
                "domain": EXTERNAL_RECEIPT_DOMAIN,
                "inventory_file_sha256": self.inventory_file_sha256,
                "metadata_file_sha256": self.metadata_file_sha256,
                "metadata_path": self.metadata_path.name,
                "payload_file_sha256": self.payload_file_sha256,
                "payload_path": self.payload_path.name,
            }
        )


def load_service_inputs(service_manifest_path: Path, service_binding_path: Path) -> ServiceInputs:
    """Load the published service definition and its compact decoder binding."""

    manifest, _ = _load_service_canonical_json(service_manifest_path, label="service manifest")
    binding, _ = _load_service_canonical_json(service_binding_path, label="service binding")
    try:
        service_core.assert_validation_only_schema(manifest)
    except service_core.ContractError as exc:
        raise ResampleWorkerError("service manifest crosses the validation-only boundary") from exc

    claimed_manifest = _sha256(
        manifest.get("manifest_identity_sha256"), label="service manifest identity"
    )
    manifest_body = dict(manifest)
    del manifest_body["manifest_identity_sha256"]
    if service_core.canonical_sha256(manifest_body) != claimed_manifest:
        raise ResampleWorkerError("service manifest identity differs from its content")
    claimed_plan = _sha256(manifest.get("plan_identity_sha256"), label="service plan identity")
    plan_body = dict(manifest_body)
    plan_body.pop("plan_identity_sha256", None)
    plan_body.pop("runs", None)
    if service_core.canonical_sha256(plan_body) != claimed_plan:
        raise ResampleWorkerError("service plan identity differs from its content")

    if set(binding) != SERVICE_BINDING_KEYS or binding.get("schema") != SERVICE_BINDING_SCHEMA:
        raise ResampleWorkerError("service binding schema differs")
    if (
        binding.get("service_manifest_identity_sha256") != claimed_manifest
        or binding.get("service_plan_identity_sha256") != claimed_plan
    ):
        raise ResampleWorkerError("service binding refers to a different service definition")
    placement = _mapping(manifest.get("placement"), label="service placement")
    budget = _mapping(manifest.get("budget_design"), label="service budget design")
    split = _mapping(manifest.get("split"), label="service split")
    if (
        manifest.get("schema") != service_core.CONTRACT
        or manifest.get("phase") != "validation_only"
        or budget.get("mode") != service_core.FORMAL_BUDGET_DESIGN
        or budget.get("submission_eligible") is not True
        or placement.get("method") != "stage1_guided_primary"
    ):
        raise ResampleWorkerError("service definition is not the formal Stage 1-guided design")
    scale_id = manifest.get("scale_id")
    placement_id = binding.get("placement_id")
    if type(scale_id) is not str or not scale_id or type(placement_id) is not str:
        raise ResampleWorkerError("service scale or placement identifier is invalid")
    ranking_raw = placement.get("ranking")
    if type(ranking_raw) is not list or any(type(item) is not int for item in ranking_raw):
        raise ResampleWorkerError("service ranking is not an integer list")
    ranking = tuple(ranking_raw)
    K_op = _positive_int(budget.get("reference_K_op"), label="service K_op")
    capacity = _positive_int(budget.get("deployable_capacity"), label="service deployable capacity")
    points = resample_core.formal_budget_grid(ranking, K_op=K_op, deployable_capacity=capacity)
    grid = manifest.get("retention_grid")
    if type(grid) is not list or len(grid) != len(points):
        raise ResampleWorkerError("service retention grid differs from the formal dual grid")
    for observed, expected in zip(grid, points, strict=True):
        if type(observed) is not dict or any(
            observed.get(field) != expected[field]
            for field in ("k", "prefix_sha256", "realized_q", "realized_n_s_over_K_op")
        ):
            raise ResampleWorkerError("service retention grid differs from the formal dual grid")
    ranking_sha = resample_core.index_sha256(ranking, domain=resample_core.COMPLETE_RANKING_DOMAIN)
    if placement.get("ranking_sha256") != ranking_sha:
        raise ResampleWorkerError("service ranking identity differs from its content")
    sealed = _sha256(
        binding.get("sealed_holdout_index_sha256"), label="sealed holdout index identity"
    )
    if split.get("sealed_holdout_index_sha256") != sealed:
        raise ResampleWorkerError("service binding sealed index differs from the service manifest")
    source = _sha256(manifest.get("source_identity_sha256"), label="validation source identity")
    training_partition = _sha256(
        split.get("train_index_sha256"), label="training partition identity"
    )
    manifest_requirements = manifest.get("service_requirements")
    if type(manifest_requirements) is not list:
        raise ResampleWorkerError("service manifest requirements are invalid")
    return ServiceInputs(
        scale_id=scale_id,
        placement_id=placement_id,
        ranking=ranking,
        K_op=K_op,
        deployable_capacity=capacity,
        service_manifest_identity_sha256=claimed_manifest,
        service_plan_identity_sha256=claimed_plan,
        source_identity_sha256=source,
        sealed_holdout_index_sha256=sealed,
        training_partition_identity_sha256=training_partition,
        service_requirements=tuple(dict(item) for item in manifest_requirements),
    )


def _normalize_service_requirements(value: object) -> tuple[dict[str, Any], ...]:
    if type(value) is not list or not value:
        raise ResampleWorkerError("service requirements must be a non-empty list")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for record in value:
        if type(record) is not dict or set(record) != REQUIREMENT_KEYS:
            raise ResampleWorkerError("service requirement schema differs")
        metric = record.get("metric")
        direction = record.get("direction")
        threshold = record.get("threshold")
        if type(metric) is not str or metric not in resample_core.SERVICE_METRIC_NAMES:
            raise ResampleWorkerError("service requirement metric is unsupported")
        expected_direction = "at_least" if metric in resample_core.AT_LEAST_METRICS else "at_most"
        if direction != expected_direction or metric in seen:
            raise ResampleWorkerError("service requirement direction or uniqueness differs")
        if type(threshold) not in {int, float} or not math.isfinite(float(threshold)):
            raise ResampleWorkerError("service requirement threshold must be finite")
        seen.add(metric)
        normalized.append({"direction": direction, "metric": metric, "threshold": float(threshold)})
    return tuple(normalized)


def _normalize_decoder_bundles(value: object) -> tuple[DecoderBundle, ...]:
    if type(value) is not list or not value:
        raise ResampleWorkerError("decoder bundles must be a non-empty list")
    result: list[DecoderBundle] = []
    seen: set[str] = set()
    for record in value:
        if type(record) is not dict or set(record) != DECODER_BUNDLE_KEYS:
            raise ResampleWorkerError("decoder bundle schema differs")
        decoder_id = record.get("decoder_id")
        stochasticity = record.get("decoder_stochasticity")
        seeds_raw = record.get("model_seeds")
        if type(decoder_id) is not str or DECODER_ID.fullmatch(decoder_id) is None:
            raise ResampleWorkerError("decoder identifier is invalid")
        if decoder_id in seen:
            raise ResampleWorkerError("decoder bundles contain a duplicate decoder")
        if stochasticity not in {
            resample_core.DETERMINISTIC_DECODER,
            resample_core.STOCHASTIC_DECODER,
        }:
            raise ResampleWorkerError("decoder stochasticity is unsupported")
        if (
            type(seeds_raw) is not list
            or not seeds_raw
            or any(type(seed) is not int or seed < 0 for seed in seeds_raw)
            or seeds_raw != sorted(set(seeds_raw))
        ):
            raise ResampleWorkerError("model seeds must be unique increasing integers")
        seeds = tuple(seeds_raw)
        if stochasticity == resample_core.DETERMINISTIC_DECODER and seeds != (0,):
            raise ResampleWorkerError("deterministic decoder requires model_seed=0 only")
        if stochasticity == resample_core.STOCHASTIC_DECODER and len(seeds) < 2:
            raise ResampleWorkerError("stochastic decoder requires at least two model seeds")
        seen.add(decoder_id)
        result.append(DecoderBundle(decoder_id, stochasticity, seeds))
    return tuple(result)


def load_scientific_requirements(
    path: Path,
    *,
    service: ServiceInputs,
) -> ScientificRequirements:
    """Load thresholds and construct their common paired resampling plan."""

    value, _ = _load_canonical_json(path, label="scientific requirements")
    if set(value) != REQUIREMENTS_KEYS or value.get("schema") != REQUIREMENTS_SCHEMA:
        raise ResampleWorkerError("scientific requirements schema differs")
    if (
        value.get("scale_id") != service.scale_id
        or value.get("service_manifest_identity_sha256") != service.service_manifest_identity_sha256
        or value.get("service_plan_identity_sha256") != service.service_plan_identity_sha256
    ):
        raise ResampleWorkerError("scientific requirements refer to a different service design")
    decoder_bundles = _normalize_decoder_bundles(value.get("decoder_bundles"))
    requirements = _normalize_service_requirements(value.get("service_requirements"))

    if service.service_requirements and service.service_requirements != requirements:
        raise ResampleWorkerError("scientific requirements differ from the service manifest")

    design = _mapping(value.get("resampling"), label="resampling design")
    if set(design) != RESAMPLING_KEYS or design.get("scheme") != SPATIOTEMPORAL_SCHEME:
        raise ResampleWorkerError("PeMS L1 requires the paired spatiotemporal block design")
    replicate_count = _positive_int(design.get("replicate_count"), label="replicate count")
    root_seed = _nonnegative_int(design.get("root_seed"), label="root seed")
    if root_seed >= 2**63:
        raise ResampleWorkerError("root seed exceeds signed int64 range")
    time_block_length = _positive_int(design.get("time_block_length"), label="time block length")
    raw_time_axis = _mapping(
        design.get("validation_time_axis_structure"), label="validation time axis"
    )
    try:
        expected_time_axis = resample_core.make_validation_time_axis_structure(
            raw_time_axis.get("ordered_time_ticks"),
            nominal_step=raw_time_axis.get("nominal_step"),
        )
    except (resample_core.ResampleBundleError, TypeError) as exc:
        raise ResampleWorkerError("validation time-axis structure is invalid") from exc
    if raw_time_axis != expected_time_axis:
        raise ResampleWorkerError("validation time-axis structure differs from recomputation")
    observation_count = len(expected_time_axis["ordered_time_ticks"])
    if time_block_length > observation_count:
        raise ResampleWorkerError("time block is longer than the validation partition")
    ticks = expected_time_axis["ordered_time_ticks"]
    step = expected_time_axis["nominal_step"]
    valid_starts = [
        start
        for start in range(observation_count - time_block_length + 1)
        if all(
            ticks[index + 1] - ticks[index] == step
            for index in range(start, start + time_block_length - 1)
        )
    ]
    if not valid_starts:
        raise ResampleWorkerError("time block has no contiguous validation start")
    labels = design.get("spatial_cluster_labels")
    if (
        type(labels) is not list
        or len(labels) != len(service.ranking)
        or any(type(item) is not int or item < 0 for item in labels)
    ):
        raise ResampleWorkerError("spatial clusters must label every detector")
    unique_labels = sorted(set(labels))
    if unique_labels != list(range(len(unique_labels))) or not unique_labels:
        raise ResampleWorkerError("spatial cluster labels must be dense zero-based integers")

    block = {
        "definition_source_partition": "training",
        "n_nodes": len(service.ranking),
        "resampling_unit": resample_core.ALLOWED_RESAMPLING[SPATIOTEMPORAL_SCHEME],
        "schema": resample_core.BLOCK_DEFINITION_SCHEMA,
        "scheme": SPATIOTEMPORAL_SCHEME,
        "spatial_base_draw_count": len(unique_labels),
        "spatial_cluster_expansion_order": resample_core.SPATIAL_EXPANSION_ORDER,
        "spatial_cluster_labels": labels,
        "spatial_repeated_node_weighting": resample_core.SPATIAL_REPEATED_NODE_WEIGHTING,
        "time_block_construction": resample_core.TIME_BLOCK_CONSTRUCTION,
        "time_block_length": time_block_length,
        "training_partition_identity_sha256": service.training_partition_identity_sha256,
        "validation_time_axis_sha256": expected_time_axis["identity_sha256"],
        "validation_time_axis_structure": expected_time_axis,
        "validation_observation_count": observation_count,
        "valid_time_block_starts": valid_starts,
        "valid_time_block_starts_sha256": resample_core.index_sha256(
            valid_starts, domain="stage2_validation_valid_time_block_starts_v1"
        ),
        "valid_time_block_starts_source": resample_core.VALID_TIME_STARTS_SOURCE,
    }
    plan = resample_core.seal_resample_plan(
        {
            "block_definition": block,
            "block_definition_sha256": resample_core.canonical_sha256(block),
            "generator": resample_core.GENERATOR,
            "paired_across_all_budgets": True,
            "paired_across_bundles": True,
            "partition": "validation",
            "replicate_count": replicate_count,
            "root_seed": root_seed,
            "schema": resample_core.RESAMPLE_PLAN_SCHEMA,
        }
    )
    budget_count = len(
        resample_core.formal_budget_grid(
            service.ranking,
            K_op=service.K_op,
            deployable_capacity=service.deployable_capacity,
        )
    )
    minimum = (
        math.ceil(Fraction(budget_count * len(requirements), 1) / resample_core.FAMILYWISE_ALPHA)
        - 1
    )
    if replicate_count < minimum:
        raise ResampleWorkerError(
            f"replicate count {replicate_count} is below the simultaneous-bound minimum {minimum}"
        )
    return ScientificRequirements(
        decoder_bundles=decoder_bundles,
        service_requirements=requirements,
        resample_plan=plan,
        validation_time_axis_sha256=expected_time_axis["identity_sha256"],
    )


def _safe_child(directory: Path, value: object, *, label: str) -> Path:
    if type(value) is not str or not value or Path(value).name != value:
        raise ResampleWorkerError(f"{label} must be a file name in its prediction directory")
    return directory / value


def scan_prediction_directories(
    directories: Sequence[Path],
) -> dict[str, dict[tuple[int, int], ArtifactSource]]:
    """Read prediction inventories and metadata without loading array payloads."""

    if not directories:
        raise ResampleWorkerError("at least one prediction directory is required")
    observed: dict[str, dict[tuple[int, int], ArtifactSource]] = {}
    for directory_index, directory in enumerate(directories):
        inventory, inventory_raw = _load_canonical_json(
            directory / "inventory.json", label=f"prediction inventory {directory_index}"
        )
        if inventory.get("schema") != PREDICTION_INVENTORY_SCHEMA:
            raise ResampleWorkerError("prediction inventory schema differs")
        records = inventory.get("artifacts")
        if type(records) is not list:
            raise ResampleWorkerError("prediction inventory has no artifact list")
        inventory_sha = hashlib.sha256(inventory_raw).hexdigest()
        for record in records:
            if type(record) is not dict or not PREDICTION_RECORD_KEYS.issubset(record):
                raise ResampleWorkerError("prediction artifact record schema differs")
            metadata_path = _safe_child(
                directory, record.get("metadata_path"), label="prediction metadata path"
            )
            payload_path = _safe_child(
                directory, record.get("payload_path"), label="prediction payload path"
            )
            metadata, metadata_raw = _load_canonical_json(
                metadata_path, label="prediction metadata"
            )
            metadata_file_sha = hashlib.sha256(metadata_raw).hexdigest()
            expected_metadata_sha = _sha256(
                record.get("metadata_file_sha256"), label="metadata file identity"
            )
            if metadata_file_sha != expected_metadata_sha:
                raise ResampleWorkerError("prediction metadata differs from its inventory")
            artifact_sha = _sha256(
                record.get("artifact_identity_sha256"), label="prediction artifact identity"
            )
            if (
                metadata.get("schema") != resample_core.PREDICTION_ARTIFACT_SCHEMA
                or metadata.get("partition") != "validation"
                or metadata.get("scientific_result") is not True
                or metadata.get("artifact_identity_sha256") != artifact_sha
                or metadata.get("k") != record.get("k")
                or metadata.get("model_seed") != record.get("model_seed")
            ):
                raise ResampleWorkerError("prediction metadata differs from its inventory record")
            decoder_id = metadata.get("decoder_id")
            if type(decoder_id) is not str or DECODER_ID.fullmatch(decoder_id) is None:
                raise ResampleWorkerError("prediction decoder identifier is invalid")
            coordinate = metadata.get("k"), metadata.get("model_seed")
            if any(type(item) is not int or item < 0 for item in coordinate):
                raise ResampleWorkerError("prediction coordinate is invalid")
            source = ArtifactSource(
                inventory_file_sha256=inventory_sha,
                metadata=metadata,
                metadata_file_sha256=metadata_file_sha,
                metadata_path=metadata_path,
                payload_file_sha256=_sha256(
                    record.get("payload_file_sha256"), label="prediction payload file identity"
                ),
                payload_path=payload_path,
            )
            decoder_records = observed.setdefault(decoder_id, {})
            if source.coordinate in decoder_records:
                raise ResampleWorkerError(
                    f"duplicate prediction coordinate for {decoder_id}: {source.coordinate}"
                )
            decoder_records[source.coordinate] = source
    return observed


def _load_artifact(source: ArtifactSource) -> dict[str, Any]:
    if _file_sha256(source.payload_path) != source.payload_file_sha256:
        raise ResampleWorkerError("prediction payload differs from its inventory")
    try:
        with np.load(source.payload_path, allow_pickle=False) as archive:
            if set(archive.files) != PREDICTION_PAYLOAD_KEYS:
                raise ResampleWorkerError("prediction payload array inventory differs")
            arrays = {name: np.array(archive[name], copy=True, order="C") for name in archive.files}
    except (OSError, ValueError) as exc:
        raise ResampleWorkerError(f"cannot load prediction payload: {source.payload_path}") from exc
    return {"metadata": dict(source.metadata), **arrays}


class _FileReceiptVerifier:
    def __init__(self, sources: Sequence[ArtifactSource]) -> None:
        self._receipts = {
            source.artifact_identity_sha256: source.external_receipt_sha256 for source in sources
        }

    def __call__(
        self,
        metadata: Mapping[str, Any],
        payloads: Mapping[str, np.ndarray],
        receipt: Mapping[str, Any],
    ) -> dict[str, Any]:
        identity = metadata.get("artifact_identity_sha256")
        if type(identity) is not str or self._receipts.get(identity) != receipt.get(
            "external_receipt_sha256"
        ):
            raise ResampleWorkerError("prediction file receipt differs")
        if metadata.get("payloads") != resample_core.prediction_payload_records(dict(payloads)):
            raise ResampleWorkerError("prediction payload records differ from file content")
        return {
            "artifact_identity_sha256": identity,
            "external_receipt_sha256": receipt["external_receipt_sha256"],
            "schema": resample_core.ARTIFACT_VERIFIER_RECEIPT_SCHEMA,
            "verifier_identity_sha256": VERIFIER_IDENTITY_SHA256,
        }


def _bundle_contract(
    *,
    sources: Sequence[ArtifactSource],
    bundle: DecoderBundle,
    service: ServiceInputs,
    requirements: ScientificRequirements,
) -> dict[str, Any]:
    points = resample_core.formal_budget_grid(
        service.ranking,
        K_op=service.K_op,
        deployable_capacity=service.deployable_capacity,
    )
    expected_coordinates = [
        (int(point["k"]), seed) for point in points for seed in bundle.model_seeds
    ]
    by_coordinate = {source.coordinate: source for source in sources}
    if set(by_coordinate) != set(expected_coordinates):
        missing = sorted(set(expected_coordinates) - set(by_coordinate))
        extra = sorted(set(by_coordinate) - set(expected_coordinates))
        raise ResampleWorkerError(
            f"prediction matrix differs for {bundle.decoder_id}; missing={missing}, extra={extra}"
        )
    ordered_sources = [by_coordinate[coordinate] for coordinate in expected_coordinates]
    first = ordered_sources[0].metadata
    ranking_sha = resample_core.index_sha256(
        service.ranking, domain=resample_core.COMPLETE_RANKING_DOMAIN
    )
    common_expectations = {
        "placement_id": service.placement_id,
        "ranking_sha256": ranking_sha,
        "scale_id": service.scale_id,
        "sealed_holdout_index_sha256": service.sealed_holdout_index_sha256,
        "service_manifest_identity_sha256": service.service_manifest_identity_sha256,
        "service_plan_identity_sha256": service.service_plan_identity_sha256,
        "source_identity_sha256": service.source_identity_sha256,
        "validation_time_axis_sha256": requirements.validation_time_axis_sha256,
    }
    for source in ordered_sources:
        metadata = source.metadata
        if metadata.get("decoder_id") != bundle.decoder_id or any(
            metadata.get(field) != expected for field, expected in common_expectations.items()
        ):
            raise ResampleWorkerError(
                f"prediction lineage differs from the service design for {bundle.decoder_id}"
            )
    for field in ("split_identity_sha256", "stage1_guidance_identity_sha256"):
        _sha256(first.get(field), label=f"prediction {field}")
        if any(source.metadata.get(field) != first[field] for source in ordered_sources):
            raise ResampleWorkerError(f"prediction {field} differs within {bundle.decoder_id}")
    expected_identities = {
        source.coordinate: source.artifact_identity_sha256 for source in ordered_sources
    }
    receipts = resample_core.seal_artifact_receipt_manifest(
        [
            {
                "artifact_identity_sha256": source.artifact_identity_sha256,
                "external_receipt_sha256": source.external_receipt_sha256,
                "k": source.coordinate[0],
                "model_seed": source.coordinate[1],
            }
            for source in ordered_sources
        ],
        verifier_identity_sha256=VERIFIER_IDENTITY_SHA256,
    )
    evaluation_identity = resample_core.evaluation_identity_collection_sha256(
        [
            {
                "k": int(point["k"]),
                "ordered_evaluation_identity_sha256s": [
                    by_coordinate[(int(point["k"]), seed)].artifact_identity_sha256
                    for seed in bundle.model_seeds
                ],
            }
            for point in points
        ]
    )
    plan = requirements.resample_plan
    return {
        "ranking": list(service.ranking),
        "K_op": service.K_op,
        "deployable_capacity": service.deployable_capacity,
        "requirements": list(requirements.service_requirements),
        "model_seeds": list(bundle.model_seeds),
        "decoder_stochasticity": bundle.decoder_stochasticity,
        "resample_plan": plan,
        "artifact_verifier": _FileReceiptVerifier(ordered_sources),
        "artifact_receipt_manifest": receipts,
        "expected_artifact_identities": expected_identities,
        "expected_artifact_receipt_manifest_sha256": receipts["manifest_identity_sha256"],
        "expected_artifact_verifier_identity_sha256": VERIFIER_IDENTITY_SHA256,
        "expected_service_manifest_identity_sha256": service.service_manifest_identity_sha256,
        "expected_service_plan_identity_sha256": service.service_plan_identity_sha256,
        "expected_stage1_guidance_identity_sha256": first["stage1_guidance_identity_sha256"],
        "expected_ranking_sha256": ranking_sha,
        "expected_split_identity_sha256": first["split_identity_sha256"],
        "expected_source_identity_sha256": service.source_identity_sha256,
        "expected_sealed_holdout_index_sha256": service.sealed_holdout_index_sha256,
        "expected_block_definition_sha256": plan["block_definition_sha256"],
        "expected_resample_plan_sha256": plan["resample_plan_sha256"],
        "expected_cross_bundle_scope_sha256": plan["cross_bundle_scope_sha256"],
        "expected_evaluation_identity_collection_sha256": evaluation_identity,
        "expected_validation_time_axis_sha256": requirements.validation_time_axis_sha256,
        "ordered_sources": ordered_sources,
    }


def _write_exclusive(path: Path, payload: bytes) -> str:
    try:
        with path.open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError as exc:
        raise ResampleWorkerError(f"exclusive output write failed: {path}") from exc
    return hashlib.sha256(payload).hexdigest()


def execute(
    *,
    service_manifest: Path,
    service_binding: Path,
    scientific_requirements: Path,
    prediction_directories: Sequence[Path],
    output_directory: Path,
) -> dict[str, Any]:
    """Build every expected decoder package and publish inventory last."""

    host = socket.gethostname().split(".", 1)[0]
    if EXECUTION_NODE.fullmatch(host) is None:
        raise ResampleWorkerError("scientific execution requires node001 through node006")
    if output_directory.exists():
        raise ResampleWorkerError(f"output directory already exists: {output_directory}")
    service = load_service_inputs(service_manifest, service_binding)
    requirements = load_scientific_requirements(
        scientific_requirements,
        service=service,
    )
    observed = scan_prediction_directories(prediction_directories)
    expected_ids = [bundle.decoder_id for bundle in requirements.decoder_bundles]
    missing_decoder_ids = [decoder_id for decoder_id in expected_ids if decoder_id not in observed]
    if missing_decoder_ids:
        raise ResampleWorkerError(f"missing expected decoder predictions: {missing_decoder_ids}")

    # Construct all packages before creating the output directory.  A scientific
    # inconsistency therefore cannot leave a partly published result tree.
    pending: list[tuple[str, bytes, str, str]] = []
    for bundle in requirements.decoder_bundles:
        contract = _bundle_contract(
            sources=list(observed[bundle.decoder_id].values()),
            bundle=bundle,
            service=service,
            requirements=requirements,
        )
        ordered_sources = contract.pop("ordered_sources")
        artifacts = [_load_artifact(source) for source in ordered_sources]
        try:
            package = resample_core.build_validation_curve_resample_package(artifacts, **contract)
        except resample_core.ResampleBundleError as exc:
            raise ResampleWorkerError(
                f"resample core rejected decoder {bundle.decoder_id}: {exc}"
            ) from exc
        payload = resample_core.canonical_json_bytes(package)
        pending.append(
            (
                bundle.decoder_id,
                payload,
                package["bundle"]["bundle_identity_sha256"],
                package["construction_evidence"]["evidence_identity_sha256"],
            )
        )

    try:
        output_directory.mkdir(parents=True, exist_ok=False)
    except OSError as exc:
        raise ResampleWorkerError(f"could not create output directory: {output_directory}") from exc
    package_records: list[dict[str, Any]] = []
    try:
        for decoder_id, payload, bundle_identity, evidence_identity in pending:
            filename = f"{decoder_id}.resample_package.json"
            file_sha = _write_exclusive(output_directory / filename, payload)
            package_records.append(
                {
                    "bundle_identity_sha256": bundle_identity,
                    "construction_evidence_identity_sha256": evidence_identity,
                    "decoder_id": decoder_id,
                    "file_sha256": file_sha,
                    "path": filename,
                }
            )
        unused_decoder_ids = sorted(set(observed) - set(expected_ids))
        inventory = {
            "schema": INVENTORY_SCHEMA,
            "status": "complete",
            "scientific_operation": "validation_retention_service_spatiotemporal_resampling",
            "scale_id": service.scale_id,
            "placement_id": service.placement_id,
            "partition": "validation",
            "service_manifest_identity_sha256": service.service_manifest_identity_sha256,
            "service_plan_identity_sha256": service.service_plan_identity_sha256,
            "resample_plan_sha256": requirements.resample_plan["resample_plan_sha256"],
            "cross_bundle_scope_sha256": requirements.resample_plan["cross_bundle_scope_sha256"],
            "replicate_count": requirements.resample_plan["replicate_count"],
            "service_requirements": list(requirements.service_requirements),
            "decoder_bundles": [
                {
                    "decoder_id": bundle.decoder_id,
                    "decoder_stochasticity": bundle.decoder_stochasticity,
                    "model_seeds": list(bundle.model_seeds),
                }
                for bundle in requirements.decoder_bundles
            ],
            "expected_package_count": len(requirements.decoder_bundles),
            "completed_package_count": len(package_records),
            "missing_decoder_ids": [],
            "failed_decoder_ids": [],
            "unused_decoder_ids": unused_decoder_ids,
            "packages": package_records,
            "inventory_published_last": True,
        }
        _write_exclusive(
            output_directory / "inventory.json",
            resample_core.canonical_json_bytes(inventory),
        )
    except BaseException as exc:
        if isinstance(exc, ResampleWorkerError):
            raise
        raise ResampleWorkerError(
            f"resample publication is incomplete; preserve {output_directory}"
        ) from exc
    return inventory


def _apply_process_memory_limit(limit_bytes: int) -> None:
    if type(limit_bytes) is not int or limit_bytes <= 0:
        raise ResampleWorkerError("process memory limit must be a positive integer")
    try:
        import resource

        _soft, hard = resource.getrlimit(resource.RLIMIT_AS)
        if hard != resource.RLIM_INFINITY and limit_bytes > hard:
            raise ResampleWorkerError("process memory limit exceeds the system hard limit")
        resource.setrlimit(resource.RLIMIT_AS, (limit_bytes, hard))
    except ImportError as exc:
        raise ResampleWorkerError("--run requires POSIX process memory limits") from exc
    except OSError as exc:
        raise ResampleWorkerError("process memory limit could not be applied") from exc


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ordinary-user-work-order", type=Path)
    parser.add_argument("--ordinary-phase", choices=("shard", "merge"))
    parser.add_argument("--decoder-id")
    parser.add_argument("--start", type=int)
    parser.add_argument("--stop", type=int)
    parser.add_argument("--scheduler-task-id")
    parser.add_argument("--service-manifest", type=Path)
    parser.add_argument("--service-binding", type=Path)
    parser.add_argument("--scientific-requirements", type=Path)
    parser.add_argument("--prediction-directory", type=Path, action="append", default=[])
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
    if args.ordinary_user_work_order is not None:
        from scripts.revision import stage2_pems_l1_user_validation_files_20261017 as ordinary

        return ordinary.run_from_arguments(args, repository_root=Path(__file__).resolve().parents[2])
    plan = {
        "schema": SCHEMA,
        "action": "run" if args.run else "plan",
        "scientific_computation_performed": False,
        "input_read": False,
        "write_performed": False,
        "required_nodes": "node001-node006",
        "service_manifest": str(args.service_manifest)
        if args.service_manifest is not None
        else None,
        "service_binding": str(args.service_binding) if args.service_binding is not None else None,
        "scientific_requirements": str(args.scientific_requirements)
        if args.scientific_requirements is not None
        else None,
        "prediction_directories": [str(path) for path in args.prediction_directory],
        "output_directory": str(args.output_directory)
        if args.output_directory is not None
        else None,
        "process_memory_limit_bytes": args.process_memory_limit_bytes,
    }
    if not args.run:
        print(json.dumps(plan, ensure_ascii=False, sort_keys=True))
        return 0
    missing = [
        option
        for option, value in (
            ("--service-manifest", args.service_manifest),
            ("--service-binding", args.service_binding),
            ("--scientific-requirements", args.scientific_requirements),
            ("--prediction-directory", args.prediction_directory),
            ("--output-directory", args.output_directory),
        )
        if not value
    ]
    if missing:
        make_parser().error("--run requires " + ", ".join(missing))
    host = socket.gethostname().split(".", 1)[0]
    if EXECUTION_NODE.fullmatch(host) is None:
        raise ResampleWorkerError("scientific execution requires node001 through node006")
    _apply_process_memory_limit(args.process_memory_limit_bytes)
    inventory = execute(
        service_manifest=args.service_manifest,
        service_binding=args.service_binding,
        scientific_requirements=args.scientific_requirements,
        prediction_directories=args.prediction_directory,
        output_directory=args.output_directory,
    )
    print(
        json.dumps(
            {
                **plan,
                "scientific_computation_performed": True,
                "input_read": True,
                "write_performed": True,
                "completed_package_count": inventory["completed_package_count"],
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
    except ResampleWorkerError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
