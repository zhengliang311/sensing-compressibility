"""Consume final PeMS L1 paired packages without rebuilding their bootstrap.

The approved selector owns the scientific formulas.  This entry binds its ten
independent arguments to the published service, requirements and prediction
inventories, then exclusively publishes all five records and an inventory last.
It neither constructs a selector snapshot nor provisions a numerical runtime.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import os
import re
import socket
import types
from collections.abc import Sequence
from pathlib import Path
from typing import Any

SCHEMA = "stage2_pems_l1_minimum_deployment_file_worker_20261001_v1"
INVENTORY_SCHEMA = "stage2_pems_l1_minimum_deployment_inventory_v1"
APPROVED_SELECTOR_SHA256 = "20bb3e61bf56ff7cc00c397578c61aeecc3f1c0b9826768591347f838cbd34a8"
SELECTOR_RELATIVE = "scripts/revision/stage2_service_constrained_minimum_deployment.py"
CANONICAL_ROOT_ASSIGNMENT = (
    'REPOSITORY_ROOT = Path(r"D:\\FFFFFFFFFFFFFFF\\NaturePaper_SensorCompress'
    '\\sensing-compressibility")'
)
REQUIRED_DECODERS = frozenset(
    {
        "train_only_sample_lmmse",
        "train_only_laplacian_tikhonov",
        "true_none",
        "spectral_only",
        "train_only_graph_support",
    }
)
INDEPENDENT_ARGUMENTS = (
    "expected_service_manifest_identity_sha256",
    "expected_service_plan_identity_sha256",
    "expected_stage1_guidance_identity_sha256",
    "expected_ranking_sha256",
    "expected_split_identity_sha256",
    "expected_source_identity_sha256",
    "expected_sealed_holdout_index_sha256",
    "expected_resample_plan_sha256",
    "expected_evaluation_identity_collection_sha256",
)


class MinimumDeploymentWorkerError(RuntimeError):
    """A required upstream publication or runtime binding is unavailable."""


def assert_cpu_compute_context() -> str:
    from scripts.revision.hpc_compute_guard import assert_slurm_compute_context

    node = assert_slurm_compute_context()
    host = socket.gethostname().split(".", 1)[0]
    if re.fullmatch(r"node00[1-6]", node) is None or host != node:
        raise MinimumDeploymentWorkerError("selection execution requires CPU node001-node006")
    return node


def load_approved_selector(snapshot_root: Path) -> types.ModuleType:
    """Adapt only the approved root assignment in memory, before module import."""

    root = snapshot_root.resolve(strict=True)
    path = root / SELECTOR_RELATIVE
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != APPROVED_SELECTOR_SHA256:
        raise MinimumDeploymentWorkerError("selector snapshot is not the approved source")
    source = payload.decode("utf-8")
    if source.count(CANONICAL_ROOT_ASSIGNMENT) != 1:
        raise MinimumDeploymentWorkerError("selector canonical root assignment differs")
    source = source.replace(CANONICAL_ROOT_ASSIGNMENT, f"REPOSITORY_ROOT = Path({str(root)!r})")
    module = types.ModuleType("scripts.revision._approved_minimum_deployment_hpc_20261001")
    module.__file__ = str(path)
    module.__package__ = "scripts.revision"
    # The unchanged import validates approved service/ranking bytes and NumPy 2.4.4.
    exec(compile(source, str(path), "exec"), module.__dict__)
    return module


def load_paired_api() -> types.ModuleType:
    return importlib.import_module(
        "scripts.revision.stage2_pems_l1_validation_resample_file_worker"
    )


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise MinimumDeploymentWorkerError(message)


def _package_records(inventory: dict[str, Any], requirements: Any, service: Any) -> dict[str, Any]:
    plan = requirements.resample_plan
    expected_decoders = [item.decoder_id for item in requirements.decoder_bundles]
    _require(
        len(expected_decoders) == 5 and set(expected_decoders) == REQUIRED_DECODERS,
        "scientific requirements do not define the five PeMS L1 decoder bundles",
    )
    _require(
        inventory.get("schema") == "stage2_pems_l1_validation_resample_inventory_v1"
        and inventory.get("status") == "complete"
        and inventory.get("partition") == "validation"
        and inventory.get("inventory_published_last") is True
        and inventory.get("expected_package_count") == 5
        and inventory.get("completed_package_count") == 5
        and inventory.get("missing_decoder_ids") == []
        and inventory.get("failed_decoder_ids") == [],
        "paired inventory is not a complete validation publication",
    )
    for field, expected in (
        ("scale_id", service.scale_id),
        ("placement_id", service.placement_id),
        ("service_manifest_identity_sha256", service.service_manifest_identity_sha256),
        ("service_plan_identity_sha256", service.service_plan_identity_sha256),
        ("resample_plan_sha256", plan["resample_plan_sha256"]),
        ("cross_bundle_scope_sha256", plan["cross_bundle_scope_sha256"]),
        ("replicate_count", plan["replicate_count"]),
        ("service_requirements", list(requirements.service_requirements)),
    ):
        _require(inventory.get(field) == expected, f"paired inventory {field} differs")
    expected_runs = [
        {
            "decoder_id": item.decoder_id,
            "decoder_stochasticity": item.decoder_stochasticity,
            "model_seeds": list(item.model_seeds),
        }
        for item in requirements.decoder_bundles
    ]
    _require(inventory.get("decoder_bundles") == expected_runs, "paired decoder coordinates differ")
    records = inventory.get("packages")
    _require(type(records) is list and len(records) == 5, "paired package list is incomplete")
    by_decoder: dict[str, Any] = {}
    for record in records:
        _require(type(record) is dict, "paired package record is not an object")
        decoder = record.get("decoder_id")
        _require(
            decoder in REQUIRED_DECODERS and decoder not in by_decoder, "paired decoder duplicates"
        )
        _require(
            record.get("path") == f"{decoder}.resample_package.json",
            "paired package path differs from the published decoder filename",
        )
        by_decoder[decoder] = record
    return by_decoder


def _write_exclusive(path: Path, payload: bytes) -> str:
    with path.open("xb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    return hashlib.sha256(payload).hexdigest()


def execute(
    *,
    selector_snapshot: Path,
    service_manifest: Path,
    service_binding: Path,
    scientific_requirements: Path,
    prediction_directories: Sequence[Path],
    paired_directory: Path,
    output_directory: Path,
    scheduler_task_id: str | None = None,
) -> dict[str, Any]:
    """Select from final packages; retain any incomplete exclusive publication."""

    if scheduler_task_id is None:
        node = assert_cpu_compute_context()
    else:
        from scripts.revision.stage2_pems_l1_user_validation_files_20261017 import assert_scheduleurm_context

        node = assert_scheduleurm_context(scheduler_task_id)
    _require(not output_directory.exists(), f"output directory already exists: {output_directory}")
    selector = load_approved_selector(selector_snapshot)
    paired = load_paired_api()
    service = paired.load_service_inputs(service_manifest, service_binding)
    requirements = paired.load_scientific_requirements(scientific_requirements, service=service)
    observed = paired.scan_prediction_directories(prediction_directories)
    inventory, inventory_raw = paired._load_canonical_json(
        paired_directory / "inventory.json", label="paired inventory"
    )
    records = _package_records(inventory, requirements, service)
    pending: list[tuple[str, bytes, dict[str, Any], dict[str, Any]]] = []
    for decoder in requirements.decoder_bundles:
        decoder_id = decoder.decoder_id
        _require(decoder_id in observed, f"missing accepted prediction inventory: {decoder_id}")
        # This established API consumes only inventories/metadata; no artifact arrays.
        contract = paired._bundle_contract(
            sources=list(observed[decoder_id].values()),
            bundle=decoder,
            service=service,
            requirements=requirements,
        )
        package_record = records[decoder_id]
        package, raw = paired._load_canonical_json(
            paired_directory / package_record["path"], label=f"paired package {decoder_id}"
        )
        _require(
            hashlib.sha256(raw).hexdigest() == package_record.get("file_sha256"),
            f"paired package file identity differs: {decoder_id}",
        )
        _require(
            set(package) == {"schema", "bundle", "construction_evidence"}
            and package["schema"] == "stage2_validation_curve_resample_package_v1"
            and type(package["bundle"]) is dict
            and type(package["construction_evidence"]) is dict,
            f"paired package schema differs: {decoder_id}",
        )
        bundle = package["bundle"]
        evidence = dict(package["construction_evidence"])
        evidence_identity = evidence.pop("evidence_identity_sha256", None)
        _require(
            evidence_identity == package_record.get("construction_evidence_identity_sha256")
            and selector.canonical_sha256(evidence) == evidence_identity,
            f"construction evidence identity differs: {decoder_id}",
        )
        for field, expected in (
            ("bundle_identity_sha256", package_record["bundle_identity_sha256"]),
            ("resample_plan_sha256", requirements.resample_plan["resample_plan_sha256"]),
            ("cross_bundle_scope_sha256", requirements.resample_plan["cross_bundle_scope_sha256"]),
            ("model_seed_order", list(decoder.model_seeds)),
            ("decoder_stochasticity", decoder.decoder_stochasticity),
            ("partition", "validation"),
        ):
            _require(evidence.get(field) == expected, f"construction evidence {field} differs")
        _require(
            bundle.get("decoder_id") == decoder_id
            and bundle.get("scale_id") == service.scale_id
            and bundle.get("placement_id") == service.placement_id
            and bundle.get("requirements") == list(requirements.service_requirements),
            f"paired package scientific coordinates differ: {decoder_id}",
        )
        arguments = {name: contract[name] for name in INDEPENDENT_ARGUMENTS}
        arguments["expected_bundle_identity_sha256"] = package_record["bundle_identity_sha256"]
        result = selector.select_minimum_sufficient_deployment(bundle, **arguments)
        _require(
            result.get("selection", {}).get("status") in {"selected", "not_identified"},
            "selector returned an unknown selection status",
        )
        pending.append((decoder_id, selector.canonical_json_bytes(result), result, package_record))

    # Finish every input/selection check before creating the result directory.
    output_directory.mkdir(parents=True, exist_ok=False)
    outputs = []
    for decoder_id, payload, result, package_record in pending:
        filename = f"{decoder_id}.minimum_deployment.json"
        file_sha = _write_exclusive(output_directory / filename, payload)
        outputs.append(
            {
                "decoder_id": decoder_id,
                "path": filename,
                "file_sha256": file_sha,
                "record_identity_sha256": result["record_identity_sha256"],
                "selection_status": result["selection"]["status"],
                "selected_k": result["selection"]["k"],
                "input_bundle_identity_sha256": package_record["bundle_identity_sha256"],
            }
        )
    output_inventory = {
        "schema": INVENTORY_SCHEMA,
        "status": "complete",
        "partition": "validation",
        "scale_id": service.scale_id,
        "placement_id": service.placement_id,
        "compute_node": node,
        "paired_inventory_file_sha256": hashlib.sha256(inventory_raw).hexdigest(),
        "completed_record_count": len(outputs),
        "records": outputs,
        "inventory_published_last": True,
        "future_observations_accessed": False,
        "bootstrap_recomputed": False,
    }
    _write_exclusive(
        output_directory / "inventory.json", selector.canonical_json_bytes(output_inventory)
    )
    return output_inventory


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scheduler-task-id")
    for option in (
        "selector-snapshot",
        "service-manifest",
        "service-binding",
        "scientific-requirements",
        "paired-directory",
        "output-directory",
    ):
        parser.add_argument(f"--{option}", type=Path)
    parser.add_argument("--prediction-directory", type=Path, action="append", default=[])
    parser.add_argument("--run", action="store_true")
    return parser


def run(argv: Sequence[str] | None = None) -> int:
    parser = make_parser()
    args = parser.parse_args(argv)
    plan = {
        "schema": SCHEMA,
        "action": "run" if args.run else "plan",
        "input_read": False,
        "write_performed": False,
        "scientific_computation_performed": False,
        "required_nodes": "node001-node006",
        "required_numpy_version": "2.4.4",
        "snapshot_construction_performed": False,
        "runtime_installation_performed": False,
    }
    if not args.run:
        print(json.dumps(plan, sort_keys=True))
        return 0
    required = (
        "selector_snapshot",
        "service_manifest",
        "service_binding",
        "scientific_requirements",
        "prediction_directory",
        "paired_directory",
        "output_directory",
    )
    missing = [f"--{name.replace('_', '-')}" for name in required if not getattr(args, name)]
    if missing:
        parser.error("--run requires " + ", ".join(missing))
    inventory = execute(
        selector_snapshot=args.selector_snapshot,
        service_manifest=args.service_manifest,
        service_binding=args.service_binding,
        scientific_requirements=args.scientific_requirements,
        prediction_directories=args.prediction_directory,
        paired_directory=args.paired_directory,
        output_directory=args.output_directory,
        scheduler_task_id=args.scheduler_task_id,
    )
    print(
        json.dumps(
            {
                **plan,
                "input_read": True,
                "write_performed": True,
                "scientific_computation_performed": True,
                "completed_record_count": inventory["completed_record_count"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
