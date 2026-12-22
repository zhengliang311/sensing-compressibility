"""Publish the PeMS L1 Stage 1-guided validation service definition.

The publisher reads only the materialized training detector/time axes, the
validation-visible time axis, and training-only spectral guidance.  It derives
the sealed future indices from the fixed chronological split commitment; no
future observation array is accepted or read.  Without ``--run`` the CLI only
prints its plan.  Publication is restricted to node001 through node007 and is
exclusive.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import socket
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from scripts.revision import stage2_actionable_node_bandwidth as actionable
from scripts.revision import stage2_retention_service_validation as service
from scripts.revision import stage2_stage1_guided_complete_ranking as ranking_core
from scripts.revision import stage2_validation_curve_resample_bundle as bundle_core

SCHEMA = "stage2_pems_l1_stage1_guided_service_publisher_v1"
SERVICE_BINDING_SCHEMA = "stage2_validation_prediction_service_binding_v1"
GUIDANCE_SCHEMA = "stage2_train_only_guidance_bundle_v1"
RAW_BOUNDARY_CONTRACT = "stage2_pems_l1_raw_boundary_materialization_v1"
TRAINING_MANIFEST_SCHEMA = f"{RAW_BOUNDARY_CONTRACT}_training_graph_input"
VALIDATION_MANIFEST_SCHEMA = f"{RAW_BOUNDARY_CONTRACT}_validation_visible"
SCALE_ID = "pems_d4_all_mainline_L1"
PLACEMENT_ID = "stage1_guided_primary"
SERVICE_MANIFEST_FILENAME = "service_manifest.json"
SERVICE_BINDING_FILENAME = "service_binding.json"
NODE_PATTERN = re.compile(r"node00[1-7]\Z")
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}\Z")

EXPECTED_SPLIT_POLICY = {
    "schema": "fixed_chronological_2_1_1_weeks_v1",
    "scale_id": SCALE_ID,
    "sampling_seconds": 300,
    "train_dates_inclusive": ["2026-04-13", "2026-04-26"],
    "validation_dates_inclusive": ["2026-04-27", "2026-05-03"],
    "future_dates_inclusive": ["2026-05-04", "2026-05-10"],
    "train_rows": 4032,
    "validation_rows": 2016,
    "future_rows": 2016,
}
GUIDANCE_ARRAYS = {
    "node_ids",
    "low_frequency_basis",
    "complete_ranking",
    "ranked_node_ids",
    "K_op",
    "deployable_capacity",
}


class PublisherError(RuntimeError):
    """The PeMS L1 inputs cannot define the requested formal service curve."""


@dataclass(frozen=True, slots=True)
class ServiceInputs:
    scale_id: str
    split: service.ValidationSplitContract
    ranking_result: ranking_core.CompleteRankingResult
    low_frequency_basis: np.ndarray
    expected_node_order_sha256: str
    expected_actionable_bandwidth_sha256: str
    train_graph_identity_sha256: str
    train_spectral_feature_identity_sha256: str
    sentinel: service.SentinelInterface | None
    source_identity_sha256: str


def _sha256(value: object, *, label: str) -> str:
    if type(value) is not str or SHA256_PATTERN.fullmatch(value) is None:
        raise PublisherError(f"{label} must be a lower-case SHA-256 digest")
    return value


def _mapping(value: object, *, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise PublisherError(f"{label} must be a JSON object")
    return value


def _load_json(path: Path, *, label: str) -> tuple[dict[str, Any], bytes]:
    try:
        raw = path.read_bytes()
        value = json.loads(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PublisherError(f"cannot read {label}: {path}") from exc
    if type(value) is not dict:
        raise PublisherError(f"{label} must contain one JSON object")
    return value, raw


def _load_materializer_manifest(
    path: Path,
    *,
    expected_schema: str,
    label: str,
) -> tuple[dict[str, Any], str]:
    manifest, raw = _load_json(path, label=label)
    if manifest.get("schema") != expected_schema:
        raise PublisherError(f"{label} schema differs")
    claimed = _sha256(manifest.get("manifest_payload_sha256"), label=f"{label} identity")
    body = dict(manifest)
    del body["manifest_payload_sha256"]
    # The materializer's canonical writer terminates JSON with one newline, as
    # does the service contract used here.
    if service.canonical_sha256(body) != claimed:
        raise PublisherError(f"{label} identity differs from its content")
    return manifest, hashlib.sha256(raw).hexdigest()


def _load_bound_array(
    directory: Path,
    records: Mapping[str, Any],
    filename: str,
    *,
    dtype: np.dtype[Any],
    ndim: int,
    expected_directory: str,
) -> np.ndarray:
    try:
        value = np.load(directory / filename, allow_pickle=False)
    except (OSError, ValueError) as exc:
        raise PublisherError(f"cannot load {directory / filename}") from exc
    if type(value) is not np.ndarray or value.dtype != dtype or value.ndim != ndim:
        raise PublisherError(f"{filename} has the wrong dtype or rank")
    value = np.ascontiguousarray(value)
    record = _mapping(records.get(filename), label=f"artifact record for {filename}")
    if record.get("path") != f"{expected_directory}/{filename}":
        raise PublisherError(f"artifact path differs for {filename}")
    expected = _sha256(record.get("semantic_sha256"), label=f"{filename} identity")
    observed = bundle_core.array_sha256(value, domain=f"{RAW_BOUNDARY_CONTRACT}:{filename}")
    if observed != expected:
        raise PublisherError(f"artifact content differs for {filename}")
    return value


def _expected_timestamps(date_range: object, *, sampling_seconds: int) -> np.ndarray:
    if (
        type(date_range) is not list
        or len(date_range) != 2
        or any(type(value) is not str for value in date_range)
    ):
        raise PublisherError("split date range is invalid")
    try:
        start = int(np.datetime64(date_range[0], "D").astype("datetime64[us]").astype(np.int64))
        stop = int(
            (np.datetime64(date_range[1], "D") + np.timedelta64(1, "D"))
            .astype("datetime64[us]")
            .astype(np.int64)
        )
    except ValueError as exc:
        raise PublisherError("split date range is invalid") from exc
    step = sampling_seconds * 1_000_000
    if stop <= start or (stop - start) % step:
        raise PublisherError("split date range is not aligned to the sampling interval")
    return np.arange(start, stop, step, dtype=np.int64)


def _load_guidance(
    guidance_npz: Path,
    guidance_manifest_path: Path,
    *,
    node_ids: np.ndarray,
    train_indices: np.ndarray,
    training_manifest_file_sha256: str,
) -> tuple[
    ranking_core.CompleteRankingResult,
    np.ndarray,
    str,
    str,
    str,
    str,
    service.SentinelInterface | None,
]:
    manifest, _ = _load_json(guidance_manifest_path, label="guidance manifest")
    if manifest.get("schema") != GUIDANCE_SCHEMA or manifest.get("scale_id") != SCALE_ID:
        raise PublisherError("guidance manifest schema or scale differs")
    graph_artifact = _mapping(manifest.get("graph_artifact"), label="guidance graph artifact")
    if graph_artifact.get("training_graph_input_manifest_sha256") != (
        training_manifest_file_sha256
    ):
        raise PublisherError("guidance refers to a different training manifest")
    try:
        with np.load(guidance_npz, allow_pickle=False) as archive:
            if set(archive.files) != GUIDANCE_ARRAYS:
                raise PublisherError("guidance.npz array inventory differs")
            arrays = {name: np.array(archive[name], copy=True, order="C") for name in archive.files}
    except (OSError, ValueError) as exc:
        raise PublisherError(f"cannot load guidance bundle: {guidance_npz}") from exc

    guidance_node_ids = arrays["node_ids"]
    basis = arrays["low_frequency_basis"]
    complete_ranking = arrays["complete_ranking"]
    ranked_node_ids = arrays["ranked_node_ids"]
    k_array = arrays["K_op"]
    capacity_array = arrays["deployable_capacity"]
    if (
        guidance_node_ids.dtype != np.dtype(np.int64)
        or guidance_node_ids.ndim != 1
        or not np.array_equal(guidance_node_ids, node_ids)
        or basis.dtype != np.dtype(np.float64)
        or basis.ndim != 2
        or complete_ranking.dtype != np.dtype(np.int64)
        or complete_ranking.ndim != 1
        or ranked_node_ids.dtype != np.dtype(np.int64)
        or ranked_node_ids.ndim != 1
        or k_array.dtype != np.dtype(np.int64)
        or k_array.shape != ()
        or capacity_array.dtype != np.dtype(np.int64)
        or capacity_array.shape != ()
    ):
        raise PublisherError("guidance arrays have the wrong dtype, rank, or detector order")
    k_op = int(k_array)
    deployable_capacity = int(capacity_array)
    if (
        basis.shape != (len(node_ids), k_op)
        or complete_ranking.shape != node_ids.shape
        or not np.array_equal(np.sort(complete_ranking), np.arange(len(node_ids)))
        or not np.array_equal(ranked_node_ids, node_ids[complete_ranking])
        or not k_op <= deployable_capacity <= len(node_ids)
    ):
        raise PublisherError("guidance dimensions, ranking, or deployable capacity differ")

    placement = _mapping(manifest.get("detector_placement"), label="guidance detector placement")
    if placement.get("coordinate_system") != "zero_based_row_index_into_node_ids":
        raise PublisherError("guidance detector coordinate system differs")
    ranking_manifest = _mapping(
        placement.get("ranking_manifest"), label="guidance ranking manifest"
    )
    identities = _mapping(
        ranking_manifest.get("identities"), label="guidance scientific identities"
    )
    expected_node_order = actionable.array_sha256(node_ids)
    expected_training_partition = service.index_sha256(train_indices, domain="training_indices_v2")
    if identities.get("scale_id") != SCALE_ID:
        raise PublisherError("guidance scale identity differs")
    if identities.get("node_order_sha256") != expected_node_order:
        raise PublisherError("guidance node-order identity differs")
    if identities.get("training_partition_sha256") != expected_training_partition:
        raise PublisherError("guidance training-partition identity differs from the split")
    basis_identity = ranking_core.basis_content_sha256(basis)
    if identities.get("basis_content_sha256") != basis_identity:
        raise PublisherError("guidance basis identity differs")
    graph_identity = _sha256(identities.get("graph_sha256"), label="training graph identity")
    actionable_identity = _sha256(
        identities.get("actionable_bandwidth_sha256"),
        label="actionable bandwidth identity",
    )
    actionable_record = _mapping(
        manifest.get("actionable_bandwidth"), label="guidance actionable bandwidth"
    )
    node_policy = _mapping(ranking_manifest.get("node_policy"), label="guidance node policy")
    basis_record = _mapping(ranking_manifest.get("basis"), label="guidance basis record")
    reserved = np.asarray(node_policy.get("reserved_nodes", ()), dtype=np.int64)
    if (
        actionable_record.get("identity_sha256") != actionable_identity
        or actionable_record.get("K_op") != k_op
        or basis_record.get("K_op") != k_op
        or basis_record.get("node_count") != len(node_ids)
        or node_policy.get("deployable_count") != deployable_capacity
        or placement.get("deployable_capacity") != deployable_capacity
        or reserved.ndim != 1
        or np.any((reserved < 0) | (reserved >= len(node_ids)))
        or placement.get("reserved_detector_ids") != node_ids[reserved].tolist()
    ):
        raise PublisherError("guidance manifest differs from its arrays or node policy")
    result = ranking_core.CompleteRankingResult(
        ranking=np.ascontiguousarray(complete_ranking, dtype=np.int64),
        manifest=dict(ranking_manifest),
    )
    sentinel = (
        service.SentinelInterface(tuple(int(value) for value in reserved))
        if len(reserved)
        else None
    )
    return (
        result,
        np.ascontiguousarray(basis, dtype=np.float64),
        expected_node_order,
        actionable_identity,
        graph_identity,
        basis_identity,
        sentinel,
    )


def load_service_inputs(
    training_graph_input: Path,
    validation_visible: Path,
    guidance_npz: Path,
    guidance_manifest: Path,
) -> ServiceInputs:
    """Load only the axes and training-only guidance needed by the service plan."""

    if training_graph_input.name != "training_graph_input":
        raise PublisherError("training input directory must be named training_graph_input")
    if validation_visible.name != "validation_visible":
        raise PublisherError("validation input directory must be named validation_visible")
    training_manifest, training_file_sha = _load_materializer_manifest(
        training_graph_input / "manifest.json",
        expected_schema=TRAINING_MANIFEST_SCHEMA,
        label="training manifest",
    )
    validation_manifest, _ = _load_materializer_manifest(
        validation_visible / "manifest.json",
        expected_schema=VALIDATION_MANIFEST_SCHEMA,
        label="validation manifest",
    )
    if (
        training_manifest.get("scale_id") != SCALE_ID
        or validation_manifest.get("scale_id") != SCALE_ID
    ):
        raise PublisherError("materialized scale differs from PeMS L1")
    training_link = _mapping(
        validation_manifest.get("training_graph_input_manifest"),
        label="validation training-manifest link",
    )
    if training_link.get("file_sha256") != training_file_sha:
        raise PublisherError("validation view refers to a different training manifest")
    training_records = _mapping(training_manifest.get("artifacts"), label="training artifacts")
    validation_training_records = _mapping(
        validation_manifest.get("training_artifacts"),
        label="validation-linked training artifacts",
    )
    validation_records = _mapping(
        validation_manifest.get("validation_artifacts"), label="validation artifacts"
    )
    for filename in ("detector_ids.npy", "train_timestamps_us.npy"):
        left = _mapping(training_records.get(filename), label=f"training {filename}")
        right = _mapping(
            validation_training_records.get(filename),
            label=f"validation-linked {filename}",
        )
        if left.get("semantic_sha256") != right.get("semantic_sha256"):
            raise PublisherError(f"validation-linked training artifact differs for {filename}")
    node_ids = _load_bound_array(
        training_graph_input,
        training_records,
        "detector_ids.npy",
        dtype=np.dtype(np.int64),
        ndim=1,
        expected_directory="training_graph_input",
    )
    train_timestamps = _load_bound_array(
        training_graph_input,
        training_records,
        "train_timestamps_us.npy",
        dtype=np.dtype(np.int64),
        ndim=1,
        expected_directory="training_graph_input",
    )
    validation_timestamps = _load_bound_array(
        validation_visible,
        validation_records,
        "validation_timestamps_us.npy",
        dtype=np.dtype(np.int64),
        ndim=1,
        expected_directory="validation_visible",
    )
    if len(node_ids) < 2 or np.any(np.diff(node_ids) <= 0):
        raise PublisherError("detector IDs must be unique and strictly increasing")
    detector_contract = _mapping(
        training_manifest.get("detector_contract"), label="detector contract"
    )
    detector_identity = bundle_core.array_sha256(
        node_ids, domain="stage2_pems_l1_training_selected_detector_ids_v1"
    )
    if (
        detector_contract.get("count") != len(node_ids)
        or detector_contract.get("detector_ids_semantic_sha256") != detector_identity
        or validation_manifest.get("detector_contract") != detector_contract
    ):
        raise PublisherError("materialized detector contract differs from the detector axis")

    split_commitment = _mapping(training_manifest.get("split_commitment"), label="split commitment")
    if validation_manifest.get("split_commitment") != split_commitment:
        raise PublisherError("training and validation split commitments differ")
    policy = _mapping(split_commitment.get("policy"), label="split policy")
    if dict(policy) != EXPECTED_SPLIT_POLICY:
        raise PublisherError("split policy differs from the fixed PeMS L1 chronology")
    policy_sha = _sha256(split_commitment.get("policy_sha256"), label="split policy identity")
    if policy_sha != service.canonical_sha256(EXPECTED_SPLIT_POLICY):
        raise PublisherError("split policy identity differs")
    expected_train = _expected_timestamps(
        policy["train_dates_inclusive"], sampling_seconds=policy["sampling_seconds"]
    )
    expected_validation = _expected_timestamps(
        policy["validation_dates_inclusive"], sampling_seconds=policy["sampling_seconds"]
    )
    expected_future_count = len(
        _expected_timestamps(
            policy["future_dates_inclusive"], sampling_seconds=policy["sampling_seconds"]
        )
    )
    if not np.array_equal(train_timestamps, expected_train):
        raise PublisherError("training timestamps differ from the fixed PeMS L1 split")
    if not np.array_equal(validation_timestamps, expected_validation):
        raise PublisherError("validation timestamps differ from the fixed PeMS L1 split")
    if split_commitment.get("train_timestamp_semantic_sha256") != (
        bundle_core.array_sha256(train_timestamps, domain="stage2_pems_l1_train_timestamps_us_v1")
    ):
        raise PublisherError("training timestamp split identity differs")
    validation_commitment = _mapping(
        split_commitment.get("validation_index_commitment"),
        label="validation index commitment",
    )
    future_commitment = _mapping(
        split_commitment.get("future_index_commitment"), label="future index commitment"
    )
    if validation_commitment != {
        "row_count": len(expected_validation),
        "start": policy["validation_dates_inclusive"][0],
        "end": policy["validation_dates_inclusive"][1],
    }:
        raise PublisherError("validation index commitment differs from its timestamps")
    if future_commitment != {
        "row_count": expected_future_count,
        "start": policy["future_dates_inclusive"][0],
        "end": policy["future_dates_inclusive"][1],
    }:
        raise PublisherError("future index commitment differs from the fixed split")
    train_count = len(train_timestamps)
    validation_count = len(validation_timestamps)
    if (
        train_count != policy["train_rows"]
        or validation_count != policy["validation_rows"]
        or expected_future_count != policy["future_rows"]
    ):
        raise PublisherError("materialized row counts differ from the fixed split")
    train_indices = np.arange(train_count, dtype=np.int64)
    validation_indices = np.arange(train_count, train_count + validation_count, dtype=np.int64)
    future_indices = np.arange(
        train_count + validation_count,
        train_count + validation_count + expected_future_count,
        dtype=np.int64,
    )
    split = service.ValidationSplitContract(
        source_row_count=train_count + validation_count + expected_future_count,
        policy_id=str(policy["schema"]),
        policy_sha256=policy_sha,
        train_indices=train_indices,
        validation_indices=validation_indices,
        future_holdout_indices=future_indices,
    )
    (
        ranking_result,
        basis,
        expected_node_order,
        expected_actionable,
        graph_identity,
        spectral_identity,
        sentinel,
    ) = _load_guidance(
        guidance_npz,
        guidance_manifest,
        node_ids=node_ids,
        train_indices=train_indices,
        training_manifest_file_sha256=training_file_sha,
    )
    return ServiceInputs(
        scale_id=SCALE_ID,
        split=split,
        ranking_result=ranking_result,
        low_frequency_basis=basis,
        expected_node_order_sha256=expected_node_order,
        expected_actionable_bandwidth_sha256=expected_actionable,
        train_graph_identity_sha256=graph_identity,
        train_spectral_feature_identity_sha256=spectral_identity,
        sentinel=sentinel,
        source_identity_sha256=_sha256(
            validation_manifest.get("manifest_payload_sha256"),
            label="validation-visible source identity",
        ),
    )


def build_service_package(inputs: ServiceInputs) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build the formal validation-only service manifest and decoder binding."""

    try:
        manifest = service.build_validation_manifest(
            scale_id=inputs.scale_id,
            ranking=inputs.ranking_result.ranking,
            placement_method=PLACEMENT_ID,
            ranking_seed=None,
            split=inputs.split,
            source_identity_sha256=inputs.source_identity_sha256,
            stage1_guided_result=inputs.ranking_result,
            stage1_guided_basis=inputs.low_frequency_basis,
            expected_node_order_sha256=inputs.expected_node_order_sha256,
            expected_actionable_bandwidth_sha256=(inputs.expected_actionable_bandwidth_sha256),
            budget_design=service.FORMAL_BUDGET_DESIGN,
            decoder_ids=tuple(service.DECODER_CONTRACTS),
            sentinel=inputs.sentinel,
            train_graph_identity_sha256=inputs.train_graph_identity_sha256,
            train_spectral_feature_identity_sha256=(inputs.train_spectral_feature_identity_sha256),
            validation_data=None,
        )
    except (service.ContractError, ranking_core.RankingContractError) as exc:
        raise PublisherError("formal Stage 1-guided service construction failed") from exc
    binding = {
        "schema": SERVICE_BINDING_SCHEMA,
        "placement_id": PLACEMENT_ID,
        "service_manifest_identity_sha256": manifest["manifest_identity_sha256"],
        "service_plan_identity_sha256": manifest["plan_identity_sha256"],
        "sealed_holdout_index_sha256": manifest["split"]["sealed_holdout_index_sha256"],
    }
    return manifest, binding


def publish_service_package(
    *,
    training_graph_input: Path,
    validation_visible: Path,
    guidance_npz: Path,
    guidance_manifest: Path,
    output_directory: Path,
) -> dict[str, Any]:
    """Exclusively publish one formal service manifest and its decoder binding."""

    host = socket.gethostname().split(".", 1)[0]
    if NODE_PATTERN.fullmatch(host) is None:
        raise PublisherError("scientific publication requires node001 through node007")
    service_path = output_directory / SERVICE_MANIFEST_FILENAME
    binding_path = output_directory / SERVICE_BINDING_FILENAME
    if service_path.exists() or binding_path.exists():
        raise PublisherError("service output already exists")
    inputs = load_service_inputs(
        training_graph_input,
        validation_visible,
        guidance_npz,
        guidance_manifest,
    )
    manifest, binding = build_service_package(inputs)
    output_directory.mkdir(parents=True, exist_ok=True)
    try:
        service_file_sha = service.write_validation_manifest(
            service_path,
            manifest,
            stage1_guided_basis=inputs.low_frequency_basis,
            expected_node_order_sha256=inputs.expected_node_order_sha256,
            expected_actionable_bandwidth_sha256=(inputs.expected_actionable_bandwidth_sha256),
        )
        binding_file_sha = service.write_o_excl_bytes(
            binding_path,
            service.canonical_json_bytes(binding),
        )
    except (OSError, service.ContractError) as exc:
        raise PublisherError(
            f"service publication is incomplete; preserve {output_directory}"
        ) from exc
    return {
        "schema": SCHEMA,
        "scale_id": inputs.scale_id,
        "placement_id": PLACEMENT_ID,
        "service_manifest_path": service_path.name,
        "service_manifest_file_sha256": service_file_sha,
        "service_manifest_identity_sha256": manifest["manifest_identity_sha256"],
        "service_plan_identity_sha256": manifest["plan_identity_sha256"],
        "service_binding_path": binding_path.name,
        "service_binding_file_sha256": binding_file_sha,
        "sealed_holdout_index_sha256": binding["sealed_holdout_index_sha256"],
        "formal_budget_count": len(manifest["retention_grid"]),
    }


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training-graph-input", type=Path)
    parser.add_argument("--validation-visible", type=Path)
    parser.add_argument("--guidance-npz", type=Path)
    parser.add_argument("--guidance-manifest", type=Path)
    parser.add_argument("--output-directory", type=Path)
    parser.add_argument(
        "--run",
        action="store_true",
        help="publish the formal service definition on node001-node007",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = make_parser()
    args = parser.parse_args(argv)
    plan = {
        "schema": SCHEMA,
        "mode": "run" if args.run else "plan",
        "scientific_execution": bool(args.run),
        "scale_id": SCALE_ID,
        "placement_id": PLACEMENT_ID,
        "budget_design": service.FORMAL_BUDGET_DESIGN,
        "inputs": {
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
        },
        "output_directory": (
            str(args.output_directory) if args.output_directory is not None else None
        ),
    }
    if not args.run:
        print(service.canonical_json_bytes(plan).decode("utf-8"), end="")
        return 0
    required = {
        "training_graph_input": args.training_graph_input,
        "validation_visible": args.validation_visible,
        "guidance_npz": args.guidance_npz,
        "guidance_manifest": args.guidance_manifest,
        "output_directory": args.output_directory,
    }
    missing = [name for name, value in required.items() if value is None]
    if missing:
        parser.error(
            "--run requires " + ", ".join(f"--{name.replace('_', '-')}" for name in missing)
        )
    summary = publish_service_package(**required)
    print(service.canonical_json_bytes(summary).decode("utf-8"), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
