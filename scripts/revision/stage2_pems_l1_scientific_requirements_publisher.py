"""Publish the prespecified PeMS L1 retention--service requirements.

The artifact fixes the service thresholds, decoder ensemble, and paired
spatiotemporal resampling design before validation predictions or validation
targets are read.  Its spatial clusters are derived only from the training
boundary's static freeway and direction labels; the validation view contributes
only its timestamp vector.

Running without ``--run`` prints a zero-I/O plan.  Publication is restricted to
``node001`` through ``node006`` and creates exactly one canonical
``scientific_requirements.json`` without replacement.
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
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.revision import stage2_pems_l1_validation_resample_file_worker as consumer
from scripts.revision import stage2_retention_service_validation as service_core
from scripts.revision import stage2_train_only_multilayer_v2 as multilayer
from scripts.revision import stage2_validation_curve_resample_bundle as resample_core

SCHEMA = "stage2_pems_l1_scientific_requirements_publisher_v1"
OUTPUT_FILENAME = "scientific_requirements.json"
VALIDATION_MANIFEST_SCHEMA = f"{multilayer.RAW_CONTRACT}_validation_visible"
VALIDATION_TIMESTAMP_FILENAME = "validation_timestamps_us.npy"
VALIDATION_ARTIFACT_NAMES = frozenset(
    {
        VALIDATION_TIMESTAMP_FILENAME,
        "validation_target_flow.npy",
        "validation_observation_mask.npy",
        "validation_percent_observed.npy",
        "validation_model_input_z.npy",
    }
)
NODE_PATTERN = re.compile(r"node00[1-6]\Z")
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}\Z")

REPLICATE_COUNT = 639
ROOT_SEED = 20260912
TIME_BLOCK_LENGTH = 288
NOMINAL_STEP_US = multilayer.SAMPLING_SECONDS * 1_000_000
FORMAL_BUDGET_COUNT = 16

SERVICE_REQUIREMENTS = (
    {"direction": "at_least", "metric": "r2_pooled", "threshold": 0.90},
    {"direction": "at_most", "metric": "negative_r2_fraction", "threshold": 0.10},
)
DECODER_BUNDLES = (
    {
        "decoder_id": "train_only_sample_lmmse",
        "decoder_stochasticity": resample_core.DETERMINISTIC_DECODER,
        "model_seeds": [0],
    },
    {
        "decoder_id": "train_only_laplacian_tikhonov",
        "decoder_stochasticity": resample_core.DETERMINISTIC_DECODER,
        "model_seeds": [0],
    },
    *(
        {
            "decoder_id": decoder_id,
            "decoder_stochasticity": resample_core.STOCHASTIC_DECODER,
            "model_seeds": [0, 1, 2, 3, 4],
        }
        for decoder_id in ("true_none", "spectral_only", "train_only_graph_support")
    ),
)


class RequirementsPublisherError(RuntimeError):
    """A formal input or the exclusive requirements publication is invalid."""


def _canonical_object(path: Path, *, label: str) -> dict[str, Any]:
    try:
        raw = path.read_bytes()
        value = json.loads(raw.decode("utf-8", errors="strict"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RequirementsPublisherError(f"cannot load {label}: {path}") from exc
    if type(value) is not dict or multilayer.canonical_json_bytes(value) != raw:
        raise RequirementsPublisherError(f"{label} is not a canonical JSON object")
    return value


def _sha256(value: object, *, label: str) -> str:
    if type(value) is not str or SHA256_PATTERN.fullmatch(value) is None:
        raise RequirementsPublisherError(f"{label} must be a lowercase SHA-256")
    return value


def _validated_artifact_record(value: object, *, name: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != {
        "path",
        "bytes",
        "file_sha256",
        "semantic_sha256",
    }:
        raise RequirementsPublisherError(f"validation artifact record differs for {name}")
    if value.get("path") != f"validation_visible/{name}":
        raise RequirementsPublisherError(f"validation artifact path differs for {name}")
    if type(value.get("bytes")) is not int or value["bytes"] <= 0:
        raise RequirementsPublisherError(f"validation artifact byte count is invalid for {name}")
    _sha256(value.get("file_sha256"), label=f"validation artifact {name} file identity")
    _sha256(value.get("semantic_sha256"), label=f"validation artifact {name} semantic identity")
    return value


def load_validation_timestamps(
    directory: Path,
    *,
    boundary: multilayer.TrainingBoundary,
    service: consumer.ServiceInputs,
) -> np.ndarray:
    """Load only the visible validation timestamp artifact and its manifest."""

    directory = Path(directory).absolute()
    if directory.name != "validation_visible":
        raise RequirementsPublisherError("validation directory must be named validation_visible")
    manifest = _canonical_object(directory / "manifest.json", label="validation manifest")
    if manifest.get("schema") != VALIDATION_MANIFEST_SCHEMA:
        raise RequirementsPublisherError("validation manifest schema differs")
    claimed = _sha256(
        manifest.get("manifest_payload_sha256"), label="validation manifest payload identity"
    )
    unsigned = dict(manifest)
    unsigned.pop("manifest_payload_sha256", None)
    if multilayer.canonical_sha256(unsigned) != claimed:
        raise RequirementsPublisherError("validation manifest identity differs from its content")
    if claimed != service.source_identity_sha256:
        raise RequirementsPublisherError("service definition refers to another validation view")
    if (
        manifest.get("scale_id") != service.scale_id
        or boundary.manifest.get("scale_id") != service.scale_id
    ):
        raise RequirementsPublisherError("training, validation, and service scales differ")
    if (
        manifest.get("future_observation_identity_included") is not False
        or manifest.get("future_evaluation_permitted") is not False
    ):
        raise RequirementsPublisherError("validation view crosses the sealed-future boundary")
    for key in ("detector_contract", "preprocessing_contract", "split_commitment"):
        if manifest.get(key) != boundary.manifest.get(key):
            raise RequirementsPublisherError(f"validation {key} differs from training")
    if manifest.get("training_artifacts") != boundary.manifest.get("artifacts"):
        raise RequirementsPublisherError("validation view refers to different training artifacts")
    training_manifest_record = manifest.get("training_graph_input_manifest")
    if type(training_manifest_record) is not dict or (
        training_manifest_record.get("path") != "training_graph_input/manifest.json"
        or training_manifest_record.get("file_sha256") != boundary.manifest_file_sha256
        or training_manifest_record.get("semantic_sha256") != boundary.manifest_file_sha256
    ):
        raise RequirementsPublisherError("validation view refers to another training manifest")

    records = manifest.get("validation_artifacts")
    if type(records) is not dict or set(records) != VALIDATION_ARTIFACT_NAMES:
        raise RequirementsPublisherError("validation artifact inventory is not exact")
    record = _validated_artifact_record(
        records[VALIDATION_TIMESTAMP_FILENAME], name=VALIDATION_TIMESTAMP_FILENAME
    )
    path = directory / VALIDATION_TIMESTAMP_FILENAME
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise RequirementsPublisherError("validation timestamp artifact cannot be read") from exc
    if len(raw) != record["bytes"] or hashlib.sha256(raw).hexdigest() != record["file_sha256"]:
        raise RequirementsPublisherError("validation timestamp artifact bytes differ")
    try:
        timestamps = np.load(io.BytesIO(raw), allow_pickle=False)
    except BaseException as exc:
        raise RequirementsPublisherError("validation timestamp artifact cannot be decoded") from exc
    if (
        not isinstance(timestamps, np.ndarray)
        or timestamps.dtype != np.dtype(np.int64)
        or timestamps.shape != (multilayer.WEEK_ROWS,)
    ):
        raise RequirementsPublisherError(
            "validation timestamp axis has an unexpected shape or dtype"
        )
    timestamps = np.ascontiguousarray(timestamps)
    try:
        semantic = multilayer.raw_semantic_array_sha256(
            timestamps, name=VALIDATION_TIMESTAMP_FILENAME
        )
    except multilayer.ContractError as exc:
        raise RequirementsPublisherError(
            "validation timestamp identity cannot be constructed"
        ) from exc
    if semantic != record["semantic_sha256"]:
        raise RequirementsPublisherError("validation timestamp semantic identity differs")
    expected_start = int(np.datetime64("2026-04-27T00:00:00", "us").astype(np.int64))
    if int(timestamps[0]) != expected_start or not np.all(np.diff(timestamps) == NOMINAL_STEP_US):
        raise RequirementsPublisherError("validation timestamps differ from the fixed PeMS week")
    return timestamps


def stable_spatial_cluster_labels(boundary: multilayer.TrainingBoundary) -> list[int]:
    """Map each training detector to its sorted freeway-by-direction cluster."""

    arrays = boundary.arrays
    detector_ids = arrays["detector_ids.npy"]
    freeways = arrays["detector_freeway.npy"]
    directions = arrays["detector_direction.npy"]
    if (
        detector_ids.ndim != 1
        or freeways.shape != detector_ids.shape
        or directions.shape != (len(detector_ids),)
    ):
        raise RequirementsPublisherError("training detector cluster axes do not align")
    pairs = [
        (int(freeway), str(direction))
        for freeway, direction in zip(freeways, directions, strict=True)
    ]
    ordered_pairs = sorted(set(pairs))
    if not ordered_pairs:
        raise RequirementsPublisherError("training detector cluster set is empty")
    label_by_pair = {pair: index for index, pair in enumerate(ordered_pairs)}
    return [label_by_pair[pair] for pair in pairs]


def build_requirements(
    *,
    boundary: multilayer.TrainingBoundary,
    service: consumer.ServiceInputs,
    validation_timestamps: np.ndarray,
) -> dict[str, Any]:
    """Construct the exact requirements artifact without validation responses."""

    node_ids = boundary.arrays["detector_ids.npy"]
    if len(service.ranking) != len(node_ids):
        raise RequirementsPublisherError("service ranking and training detector counts differ")
    expected_training_partition = service_core.index_sha256(
        np.arange(multilayer.TRAINING_ROWS, dtype=np.int64), domain="training_indices_v2"
    )
    if service.training_partition_identity_sha256 != expected_training_partition:
        raise RequirementsPublisherError("service training partition differs from the PeMS split")
    try:
        time_axis = resample_core.make_validation_time_axis_structure(
            validation_timestamps.tolist(), nominal_step=NOMINAL_STEP_US
        )
        budget_count = len(
            resample_core.formal_budget_grid(
                service.ranking,
                K_op=service.K_op,
                deployable_capacity=service.deployable_capacity,
            )
        )
    except resample_core.ResampleBundleError as exc:
        raise RequirementsPublisherError(
            "formal service or validation time axis is invalid"
        ) from exc
    if budget_count != FORMAL_BUDGET_COUNT:
        raise RequirementsPublisherError("service definition does not contain the 16 PeMS budgets")
    required_replicates = budget_count * len(SERVICE_REQUIREMENTS) * 20 - 1
    if REPLICATE_COUNT < required_replicates:
        raise RequirementsPublisherError(
            "fixed replicate count is insufficient for simultaneous inference"
        )
    return {
        "schema": consumer.REQUIREMENTS_SCHEMA,
        "scale_id": service.scale_id,
        "service_manifest_identity_sha256": service.service_manifest_identity_sha256,
        "service_plan_identity_sha256": service.service_plan_identity_sha256,
        "decoder_bundles": [dict(record) for record in DECODER_BUNDLES],
        "service_requirements": [dict(record) for record in SERVICE_REQUIREMENTS],
        "resampling": {
            "scheme": consumer.SPATIOTEMPORAL_SCHEME,
            "replicate_count": REPLICATE_COUNT,
            "root_seed": ROOT_SEED,
            "time_block_length": TIME_BLOCK_LENGTH,
            "spatial_cluster_labels": stable_spatial_cluster_labels(boundary),
            "validation_time_axis_structure": time_axis,
        },
    }


def _write_exclusive(path: Path, payload: bytes) -> str:
    if path.name != OUTPUT_FILENAME:
        raise RequirementsPublisherError(f"output file must be named {OUTPUT_FILENAME}")
    if not path.parent.is_dir():
        raise RequirementsPublisherError("output parent directory does not exist")
    try:
        with path.open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError as exc:
        raise RequirementsPublisherError(f"exclusive output write failed: {path}") from exc
    return hashlib.sha256(payload).hexdigest()


def publish_requirements(
    *,
    training_graph_input: Path,
    validation_visible: Path,
    service_manifest: Path,
    service_binding: Path,
    output_file: Path,
) -> dict[str, Any]:
    """Validate the permitted inputs and exclusively publish the requirements."""

    host = socket.gethostname().split(".", 1)[0]
    if NODE_PATTERN.fullmatch(host) is None:
        raise RequirementsPublisherError("scientific publication requires node001 through node006")
    if output_file.name != OUTPUT_FILENAME:
        raise RequirementsPublisherError(f"output file must be named {OUTPUT_FILENAME}")
    if not output_file.parent.is_dir():
        raise RequirementsPublisherError("output parent directory does not exist")
    if output_file.exists():
        raise RequirementsPublisherError(f"output file already exists: {output_file}")
    try:
        boundary = multilayer.load_training_boundary(training_graph_input)
        service = consumer.load_service_inputs(service_manifest, service_binding)
    except (multilayer.ContractError, consumer.ResampleWorkerError) as exc:
        raise RequirementsPublisherError("training or service input is invalid") from exc
    timestamps = load_validation_timestamps(validation_visible, boundary=boundary, service=service)
    requirements = build_requirements(
        boundary=boundary,
        service=service,
        validation_timestamps=timestamps,
    )
    payload = resample_core.canonical_json_bytes(requirements)
    file_sha256 = _write_exclusive(output_file, payload)
    return {
        "schema": SCHEMA,
        "mode": "completed",
        "output_file": str(output_file),
        "file_sha256": file_sha256,
        "scale_id": service.scale_id,
        "decoder_bundle_count": len(DECODER_BUNDLES),
        "service_requirement_count": len(SERVICE_REQUIREMENTS),
        "replicate_count": REPLICATE_COUNT,
        "spatial_cluster_count": len(set(requirements["resampling"]["spatial_cluster_labels"])),
        "validation_observation_count": len(timestamps),
        "validation_target_read": False,
        "prediction_read": False,
        "future_read": False,
    }


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training-graph-input", type=Path)
    parser.add_argument("--validation-visible", type=Path)
    parser.add_argument("--service-manifest", type=Path)
    parser.add_argument("--service-binding", type=Path)
    parser.add_argument("--output-file", type=Path)
    parser.add_argument("--run", action="store_true")
    return parser


def run(argv: Sequence[str] | None = None) -> int:
    parser = make_parser()
    args = parser.parse_args(argv)
    plan = {
        "schema": SCHEMA,
        "mode": "run" if args.run else "plan",
        "scientific_execution": bool(args.run),
        "required_nodes": "node001-node006",
        "inputs": {
            "training_graph_input": str(args.training_graph_input)
            if args.training_graph_input is not None
            else None,
            "validation_visible": str(args.validation_visible)
            if args.validation_visible is not None
            else None,
            "service_manifest": str(args.service_manifest)
            if args.service_manifest is not None
            else None,
            "service_binding": str(args.service_binding)
            if args.service_binding is not None
            else None,
        },
        "output_file": str(args.output_file) if args.output_file is not None else None,
        "replicate_count": REPLICATE_COUNT,
        "root_seed": ROOT_SEED,
        "time_block_length": TIME_BLOCK_LENGTH,
    }
    if not args.run:
        print(resample_core.canonical_json_bytes(plan).decode("utf-8"), end="")
        return 0
    required = {
        "training_graph_input": args.training_graph_input,
        "validation_visible": args.validation_visible,
        "service_manifest": args.service_manifest,
        "service_binding": args.service_binding,
        "output_file": args.output_file,
    }
    missing = [name for name, value in required.items() if value is None]
    if missing:
        parser.error(
            "--run requires " + ", ".join(f"--{name.replace('_', '-')}" for name in missing)
        )
    summary = publish_requirements(**required)
    print(resample_core.canonical_json_bytes(summary).decode("utf-8"), end="")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    try:
        return run(argv)
    except RequirementsPublisherError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
