"""Prepared ordinary-user PeMS validation file adapter; no scheduler submission.

The existing numerical shard/merge functions are reused unchanged. Only fixed
validation inputs are consumed. This is not an OS data-isolation implementation.
"""

from __future__ import annotations

from dataclasses import asdict
import json
import os
from pathlib import Path
import re
import socket
import time
from typing import Any, Iterator, Mapping, Sequence

import numpy as np

from scripts.revision import stage2_pems_l1_validation_resample_file_worker as files
from scripts.revision import stage2_validation_curve_resample_bundle as core
from scripts.revision import stage2_validation_curve_resample_shards as shards

SCHEMA = "stage2_pems_l1_ordinary_user_validation_work_order_v1"
SHARD_SCHEMA = "stage2_pems_l1_verified_validation_file_shard_v1"
ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
PAIRED_PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
PAIRED_PYTHON_VERSION = "3.10.14"
PAIRED_NUMPY_VERSION = "2.1.3"
FIRST_RESOURCE_ALLOCATION = dict(cpu_cores=12, ram_mib=168 * 1024,
    process_memory_limit_bytes=160 * 1024**3,
    decoder_id="train_only_sample_lmmse", start=0, stop=54,
    remaining_59_released=False, global_scheduler_headroom_changed=False)
PLAN_RELATIVE = "configs/stage2_pems_l1_validation_resample_plan_20260930.json"
DECODERS = {
    "train_only_sample_lmmse": [0], "train_only_laplacian_tikhonov": [0],
    "true_none": list(range(5)), "spectral_only": list(range(5)),
    "train_only_graph_support": list(range(5)),
}
SHARED_PAYLOADS = ("true_original", "observation_mask", "training_reference_mean_original")
SHARED_EXPECTATIONS = (
    "ranking_sha256", "sealed_holdout_index_sha256", "service_manifest_identity_sha256",
    "service_plan_identity_sha256", "source_identity_sha256", "split_identity_sha256",
    "stage1_guidance_identity_sha256", "validation_time_axis_sha256",
)


class UserValidationError(files.ResampleWorkerError):
    pass


def assert_scheduleurm_context(task_id: str, *, hostname: str | None = None,
                              uid: int | None = None, gid: int | None = None,
                              environment: Mapping[str, str] | None = None) -> str:
    env = os.environ if environment is None else environment
    node = (socket.gethostname() if hostname is None else hostname).split(".", 1)[0]
    account = (os.getuid() if uid is None else uid, os.getgid() if gid is None else gid)
    if (re.fullmatch(r"node00[1-6]", node) is None or account != (1004, 1008)
            or re.fullmatch(r"t\d+", task_id or "") is None
            or env.get("SCHEDULEURM_TASK_ID") != task_id
            or not env.get("SCHEDULEURM_LAUNCH_TOKEN")):
        raise UserValidationError("a matching real Scheduleurm CPU/user launch is required")
    return node


def balanced_ranges(count: int, pieces: int) -> list[tuple[int, int]]:
    if type(pieces) is not int or not 1 <= pieces <= count:
        raise UserValidationError("candidate shard count is outside the replicate design")
    width, extra = divmod(count, pieces)
    start = 0
    result = []
    for index in range(pieces):
        stop = start + width + (index < extra)
        result.append((start, stop))
        start = stop
    return result


def expected_prediction_directory(decoder: str, seed: int) -> str:
    if decoder == "train_only_sample_lmmse":
        suffix = "stage2_pems_l1_sample_lmmse_predictions_formal_20260912_r1"
    elif decoder == "train_only_laplacian_tikhonov":
        suffix = "stage2_pems_l1_graph_signal_predictions_formal_20260913_r2"
    else:
        date = ("20260929_r3" if seed < 2 else "20260930_extension") if decoder == "train_only_graph_support" else (
            "20260923_r1" if seed == 0 else "20260930_baseline_extension")
        suffix = f"stage2_pems_l1_transformer_all_{decoder}_seed{seed}_formal_{date}"
    return ROOT + "/data/" + suffix


def load_work_order(path: Path, *, repository_root: Path) -> tuple[dict, dict]:
    order = json.loads(path.read_text(encoding="utf-8"))
    if (order.get("schema") != SCHEMA
            or order.get("execution_mode") != "ordinary_user_validation_only"
            or order.get("partition") != "validation"
            or order.get("future_confirmation_authorized") is not False
            or order.get("remote_root") != ROOT
            or order.get("source_plan_relative") != PLAN_RELATIVE
            or order.get("accepted_input_records_relative") != "logs/stage2_pems_l1_paired_input_file_identity_fragment_20261009_r4.json"
            or type(order.get("actual_execution_authorized")) is not bool
            or order.get("execution_authority_scope") != "HUMAN_AUTHORIZED_VALIDATION_ONLY_NOT_PRODUCTION_READINESS"
            or order.get("production_preparation_relative") != "ordinary_preparation.json"
            or order.get("process_memory_limit_bytes") != 160 * 1024**3
            or not str(order.get("output_directory", "")).startswith(ROOT + "/data/stage2_pems_l1_validation_resample_user_")):
        raise UserValidationError("work order is not this fixed validation-only route")
    plan = json.loads((repository_root / PLAN_RELATIVE).read_text(encoding="utf-8"))
    if ({row["decoder_id"]: row["model_seeds"] for row in plan["decoder_bundles"]} != DECODERS
            or plan["required_prediction_coordinate_count"] != 272
            or plan["formal_budget_ks"] != [19, 47, 73, 94, 109, 140, 145, 181, 187, 218, 281, 290, 435, 468, 580, 655]
            or plan["resampling"] != dict(scheme="paired_spatiotemporal_block_bootstrap",
                replicate_count=639, root_seed=20260912, time_block_length=288,
                definition_source="existing_scientific_requirements_unchanged")):
        raise UserValidationError("source plan differs from the frozen PeMS design")
    inputs = plan["inputs"]
    expected_base = ROOT + "/data/"
    if (inputs != dict(service_manifest=expected_base + "stage2_pems_l1_stage1_guided_service_py310_r1/service_manifest.json",
            service_binding=expected_base + "stage2_pems_l1_stage1_guided_service_py310_r1/service_binding.json",
            scientific_requirements=expected_base + "stage2_pems_l1_scientific_requirements_formal_20260913_r2/scientific_requirements.json")):
        raise UserValidationError("fixed service or validation requirements paths differ")
    directories = [run["prediction_directory"] for bundle in plan["decoder_bundles"] for run in bundle["runs"]]
    expected_directories = [expected_prediction_directory(decoder, seed)
                            for decoder, seeds in DECODERS.items() for seed in seeds]
    if (directories != expected_directories
            or any([run["model_seed"] for run in row["runs"]] != DECODERS[row["decoder_id"]]
                   for row in plan["decoder_bundles"])):
        raise UserValidationError("the fixed 17 validation directories differ")
    balanced_ranges(639, order["candidate_shard_count"])
    return order, plan


def preparation_plan(order: dict, plan: dict) -> dict:
    ranges = balanced_ranges(639, order["candidate_shard_count"])
    return {
        "state": "LOCAL_FILE_ADAPTER_PREPARATION_ONLY_NOT_SUBMITTED",
        "execution_mode": order["execution_mode"],
        "actual_execution_authorized": order["actual_execution_authorized"],
        "actual_preparation_receipt_required_before_inputs": True,
        "candidate_shards": [dict(decoder_id=decoder, start=start, stop=stop)
                             for decoder in DECODERS for start, stop in ranges],
        "replicate_count": 639, "required_prediction_coordinates": 272,
        "candidate_layout_requires_current_resource_measurement": True,
        "input_files": dict(plan["inputs"]),
        "prediction_directories": [run["prediction_directory"] for row in plan["decoder_bundles"] for run in row["runs"]],
        "output_directory": order["output_directory"],
        "completion_records": order["output_directory"] + "/completion_records.json",
        "unique_merge_required": True, "ordinary_user_os_invisibility_claimed": False,
        "future_confirmation_authorized": False,
        "submission_implemented": True,
        "paired_snapshot_relative": order["snapshot_relative"],
        "selector_approved_source_root": order["selector_approved_source_root"],
        "selector_approved_source_root_bound": order["selector_approved_source_root"] is not None,
        "paired_execution_requires_selector_source_root": False,
        "paired_worker_module": "scripts.revision.stage2_pems_l1_validation_resample_file_worker",
        "selection_worker_module": "scripts.revision.stage2_pems_l1_minimum_deployment_file_worker_20261001",
        "selection_requires_its_accepted_py313_numpy244_environment": True,
    }


def build_source_bundles(order: dict, *, repository_root: Path) -> dict[str, dict[str, bytes]]:
    """Prepare changed execution sources only; never copy the approved assets."""
    members = {relative: (repository_root / relative).read_bytes() for relative in order["source_members"]}
    for relative in (PLAN_RELATIVE, order["accepted_input_records_relative"],
                     "configs/stage2_pems_l1_ordinary_validation_20261017_r1.json"):
        members[relative] = (repository_root / relative).read_bytes()
    return {order["snapshot_relative"]: members}


def selector_dependency_reference(order: dict) -> dict:
    """Keep the two existing service-source versions distinct without recovery."""
    return dict(actual_approved_source_root=order["selector_approved_source_root"],
        policy="REUSE_EXISTING_APPROVED_SOURCE_IN_PLACE", approved_assets_copied_or_reinstalled=False,
        paired_current_service_source="2db0a86ef16ff97c7a68db98ed81b3c7db6b2ecd0bf95ecd42dc52f556359730",
        selector_approved_service_source="6941c6dfd0a3a200fe63d8c3736c9cae942394c10faf2b37be32b71325954c68",
        selector_approved_source="20bb3e61bf56ff7cc00c397578c61aeecc3f1c0b9826768591347f838cbd34a8",
        values_reused_from="configs/stage2_pems_l1_minimum_deployment_hpc_20261001.json")


def input_reference_closure(order: dict, plan: dict, *, repository_root: Path) -> dict:
    """Use recorded artifact pins, not the unavailable historical inventory pin."""
    accepted = json.loads((repository_root / order["accepted_input_records_relative"]).read_text(encoding="utf-8"))
    pins = {row["source_path"]: row for row in accepted["files"]}
    required = []
    inventories = []
    for bundle in plan["decoder_bundles"]:
        for run in bundle["runs"]:
            directory = run["prediction_directory"]
            inventories.append(directory + "/inventory.json")
            for k in plan["formal_budget_ks"]:
                stem = f"{bundle['decoder_id']}_k{k:05d}_seed{run['model_seed']}"
                required += [directory + "/" + stem + suffix for suffix in (".metadata.json", ".payload.npz")]
    for path in [*required, *plan["inputs"].values()]:
        row = pins.get(path, {})
        if (re.fullmatch(r"[0-9a-f]{64}", row.get("sha256", "")) is None
                or type(row.get("byte_count")) is not int or row["byte_count"] <= 0):
            raise UserValidationError("required validation artifact or service file lacks its recorded pin: " + path)
    missing = [path for path in inventories if path not in pins]
    known_missing = expected_prediction_directory("train_only_graph_support", 1) + "/inventory.json"
    if len(required) != 544 or missing != [known_missing]:
        raise UserValidationError("recorded input closure differs from the reviewed 272-artifact route")
    return dict(required_prediction_coordinates=272, required_artifact_file_records=544,
        required_service_file_records=3, historical_inventory_reference_not_reconstructed=known_missing,
        current_inventory_and_per_artifact_verification_retained=True)


def validate_preparation_receipt(order: dict, plan: dict, receipt: dict, *, repository_root: Path,
                                 node: str | None = None) -> list[str]:
    """Bind real first-copy/control observations before scientific input access."""
    snapshot = order["remote_root"] + "/" + order["snapshot_relative"]
    installed = receipt.get("installation", {})
    expected = dict(schema="stage2_pems_l1_ordinary_production_preparation_v1", attempt_id=order["attempt_id"],
        snapshot=snapshot, output_directory=order["output_directory"],
        source_plan_relative=order["source_plan_relative"], first_resource_allocation=FIRST_RESOURCE_ALLOCATION,
        input_closure=input_reference_closure(
            order, plan, repository_root=repository_root))
    if (any(receipt.get(key) != value for key, value in expected.items())
            or installed.get("state") != "NEW_ORDINARY_SOURCE_BUNDLE_EXCLUSIVELY_INSTALLED"
            or installed.get("snapshot") != snapshot or installed.get("first_copy_bytes_compared") is not True):
        raise UserValidationError("ordinary production preparation differs from this source/input work order")
    members = installed.get("members", [])
    required_members = set(order["source_members"]) | {PLAN_RELATIVE, order["accepted_input_records_relative"],
        "configs/stage2_pems_l1_ordinary_validation_20261017_r1.json"}
    if ({row.get("relative_path") for row in members} != required_members or len(members) != len(required_members)
            or any(type(row.get("byte_count")) is not int or row["byte_count"] <= 0 for row in members)):
        raise UserValidationError("ordinary source installation closure is incomplete")
    nodes = []
    for observed in receipt.get("node_observations", []):
        actual_node = observed.get("node")
        if (re.fullmatch(r"node00[1-6]", actual_node or "") is None or actual_node in nodes
                or (observed.get("uid"), observed.get("gid")) != (1004, 1008)
                or observed.get("python") != PAIRED_PYTHON
                or observed.get("python_version") != PAIRED_PYTHON_VERSION
                or observed.get("numpy_version") != PAIRED_NUMPY_VERSION or observed.get("snapshot") != snapshot
                or observed.get("members") != members or observed.get("ordinary_module_imported") is not True
                or type(observed.get("post_import_vmsize_bytes")) is not int
                or not 0 < observed["post_import_vmsize_bytes"] < 160 * 1024**3
                or observed.get("input_directories_readable") is not True or observed.get("output_exists") is not False):
            raise UserValidationError("ordinary CPU runtime/source/control observation is incomplete")
        nodes.append(actual_node)
    if not nodes or (node is not None and node not in nodes):
        raise UserValidationError("this compute node has no actual ordinary preparation observation")
    return nodes


def verified_coordinate_stream(sources: Sequence[files.ArtifactSource], contract: dict
                              ) -> Iterator[tuple[dict, dict[str, np.ndarray]]]:
    """Keep the original verifier and common-observation checks while streaming."""
    points = core.formal_budget_grid(contract["ranking"], K_op=contract["K_op"],
                                    deployable_capacity=contract["deployable_capacity"])
    ordered = [(point["k"], seed) for point in points for seed in contract["model_seeds"]]
    if [source.coordinate for source in sources] != ordered:
        raise UserValidationError("stream coordinate order differs from the full contract")
    receipts, _receipt_identity, verifier_identity = core._validated_artifact_receipt_manifest(
        contract["artifact_receipt_manifest"], ordered_coordinates=ordered,
        expected_artifact_identities=contract["expected_artifact_identities"],
        expected_manifest_identity_sha256=contract["expected_artifact_receipt_manifest_sha256"],
        expected_verifier_identity_sha256=contract["expected_artifact_verifier_identity_sha256"])
    prefix = {point["k"]: point["prefix_sha256"] for point in points}
    common: dict[str, np.ndarray] | None = None
    common_records = None
    bundle_identity = None
    for source in sources:
        artifact = files._load_artifact(source)
        metadata, payloads = core._snapshot_and_verify_artifact(
            artifact, artifact_verifier=contract["artifact_verifier"],
            expected_artifact_identity_sha256=contract["expected_artifact_identities"][source.coordinate],
            expected_external_receipt=receipts[source.coordinate],
            expected_verifier_identity_sha256=verifier_identity)
        del artifact
        if (metadata["prefix_sha256"] != prefix[source.coordinate[0]]
                or any(metadata[field] != contract["expected_" + field] for field in SHARED_EXPECTATIONS)):
            raise UserValidationError("stream metadata differs from the fixed service design")
        identity = tuple(metadata[field] for field in ("scale_id", "placement_id", "decoder_id"))
        records = {name: metadata["payloads"][name] for name in SHARED_PAYLOADS}
        if common is None:
            common = {name: payloads[name] for name in SHARED_PAYLOADS}
            common_records, bundle_identity = records, identity
        elif (identity != bundle_identity or records != common_records
                or any(not np.array_equal(payloads[name], common[name]) for name in SHARED_PAYLOADS)):
            raise UserValidationError("stream common truth, mask, reference, or decoder differs")
        yield metadata, payloads
        del payloads


def compute_file_shard(sources: Sequence[files.ArtifactSource], contract: dict,
                       *, start: int, stop: int) -> tuple[shards.ReplicateShard, dict]:
    iterator = iter(verified_coordinate_stream(sources, contract))
    metadata, payloads = next(iterator)
    common = {name: payloads[name] for name in SHARED_PAYLOADS}
    header = {name: metadata[name] for name in ("scale_id", "placement_id", "decoder_id")}
    header["common_payload_records"] = {name: metadata["payloads"][name] for name in SHARED_PAYLOADS}
    header["observation_count"] = common["true_original"].shape[0]
    first = [(metadata, payloads)]
    del metadata, payloads

    def predictions():
        meta, arrays = first.pop()
        yield meta["k"], meta["model_seed"], arrays["prediction_original"]
        del arrays
        for meta, arrays in iterator:
            yield meta["k"], meta["model_seed"], arrays["prediction_original"]
            del arrays

    result = shards.compute_replicate_shard(
        true_original=common["true_original"], observation_mask=common["observation_mask"],
        training_reference_mean_original=common["training_reference_mean_original"],
        predictions=predictions(), ranking=contract["ranking"], K_op=contract["K_op"],
        deployable_capacity=contract["deployable_capacity"], requirements=contract["requirements"],
        model_seeds=contract["model_seeds"], decoder_stochasticity=contract["decoder_stochasticity"],
        resample_plan=contract["resample_plan"],
        input_scope_identity=contract["expected_evaluation_identity_collection_sha256"],
        start=start, stop=stop)
    return result, header


def shard_record(shard: shards.ReplicateShard, header: dict, contract: dict,
                 *, task_id: str, node: str) -> dict:
    value = asdict(shard)
    for name in ("ranking", "budget_ks", "model_seeds", "requirement_metrics", "replicate_ids", "projection_records"):
        value[name] = list(value[name])
    value["point_seed_metrics"] = shard.point_seed_metrics.tolist()
    value["bootstrap_seed_metrics"] = shard.bootstrap_seed_metrics.tolist()
    return dict(schema=SHARD_SCHEMA, partition="validation", header=header, shard=value,
                artifact_receipt_manifest_sha256=contract["expected_artifact_receipt_manifest_sha256"],
                scheduler_task_id=task_id, node=node, scientific_payloads_exported=False)


def load_shard_record(record: dict) -> shards.ReplicateShard:
    if (record.get("schema") != SHARD_SCHEMA or record.get("partition") != "validation"
            or record.get("scientific_payloads_exported") is not False):
        raise UserValidationError("shard publication is not validation statistics only")
    value = dict(record["shard"])
    for name in ("ranking", "budget_ks", "model_seeds", "requirement_metrics", "replicate_ids", "projection_records"):
        value[name] = tuple(value[name])
    for name in ("point_seed_metrics", "bootstrap_seed_metrics"):
        value[name] = np.asarray(value[name], dtype="<f8")
    return shards.ReplicateShard(**value)


def package_from_merged(merged: dict, contract: dict, header: dict) -> dict:
    """Use the original package schema, with no statistical recomputation."""
    plan = contract["resample_plan"]
    points = core.formal_budget_grid(contract["ranking"], K_op=contract["K_op"],
                                    deployable_capacity=contract["deployable_capacity"])
    seeds = contract["model_seeds"]
    budget_points = [dict(point, point_metrics=metric,
        ordered_evaluation_identity_sha256s=[contract["expected_artifact_identities"][(point["k"], seed)] for seed in seeds])
        for point, metric in zip(points, merged["point_metrics"], strict=True)]
    evaluation_identity = core.evaluation_identity_collection_sha256(budget_points)
    if evaluation_identity != contract["expected_evaluation_identity_collection_sha256"]:
        raise UserValidationError("merged evaluation coordinate identity differs")
    bundle = dict(schema=core.BUNDLE_SCHEMA, K_op=contract["K_op"],
        bootstrap_metric_tensor=merged["bootstrap_metric_tensor"],
        budget_design=dict(mode=core.FORMAL_BUDGET_DESIGN, n_s_over_K_op_grid=list(core.FORMAL_K_RATIO_GRID),
            q_grid=list(core.FORMAL_Q_GRID), rounding_policy=core.BUDGET_ROUNDING_POLICY),
        budget_points=budget_points, decoder_id=header["decoder_id"],
        deployable_capacity=contract["deployable_capacity"], n_nodes=len(contract["ranking"]),
        ordered_evaluation_identity_collection_sha256=evaluation_identity, partition="validation",
        placement_id=header["placement_id"], scale_id=header["scale_id"], ranking=list(contract["ranking"]),
        requirements=contract["requirements"], resampling=dict(
            block_definition_sha256=plan["block_definition_sha256"], paired_across_all_budgets=True,
            replicate_count=plan["replicate_count"], replicate_ids=merged["replicate_ids"],
            replicate_ids_sha256=core.canonical_sha256(dict(domain="paired_validation_bootstrap_replicate_ids_v1", ids=merged["replicate_ids"])),
            resample_plan_sha256=plan["resample_plan_sha256"], resampling_unit=plan["block_definition"]["resampling_unit"],
            scheme=plan["block_definition"]["scheme"], seed_estimand=core.SEED_ESTIMAND))
    for field in SHARED_EXPECTATIONS[:-1]:
        bundle[field] = contract["expected_" + field]
    bundle["bundle_identity_sha256"] = core.canonical_sha256(bundle)
    deterministic = contract["decoder_stochasticity"] == core.DETERMINISTIC_DECODER
    dispersion = core.DETERMINISTIC_DISPERSION if deterministic else core.SEED_DISPERSION_ESTIMAND
    evidence = dict(schema=core.CONSTRUCTION_EVIDENCE_SCHEMA,
        artifact_receipt_manifest_sha256=contract["expected_artifact_receipt_manifest_sha256"],
        artifact_verifier_identity_sha256=contract["expected_artifact_verifier_identity_sha256"],
        base_draw_schedule_sha256=plan["base_draw_schedule_sha256"], block_definition_sha256=plan["block_definition_sha256"],
        bootstrap_all_service_metric_tensor=merged["bootstrap_all_service_metric_tensor"],
        bootstrap_seed_metric_population_sd_tensor=merged["bootstrap_seed_metric_population_sd_tensor"],
        bundle_identity_sha256=bundle["bundle_identity_sha256"], cross_bundle_scope_sha256=plan["cross_bundle_scope_sha256"],
        decoder_stochasticity=contract["decoder_stochasticity"], model_seed_order=list(seeds), partition="validation",
        point_seed_metric_population_sd=merged["point_seed_metric_population_sd"], primary_service_domain=core.PRIMARY_SERVICE_DOMAIN,
        resample_projection_records=merged["resample_projection_records"], resample_plan_sha256=plan["resample_plan_sha256"],
        seed_dispersion_estimand=dispersion, seed_dispersion_applicability=dispersion,
        seed_dispersion_values_are_structural_zero=deterministic, seed_estimand=core.SEED_ESTIMAND,
        spatial_repeated_node_weighting=plan["block_definition"]["spatial_repeated_node_weighting"],
        validation_time_axis_sha256=contract["expected_validation_time_axis_sha256"],
        model_run_coordinate_semantics=("model_seed_is_schema_coordinate_only_not_a_random_repeat" if deterministic
            else "model_seed_identifies_a_frozen_stochastic_training_run"),
        selector_seed_estimand_bridge=("fixed_seed_ensemble_mean_is_the_singleton_deterministic_run;the_model_run_axis_is_not_a_bootstrap_axis"
            if deterministic else "fixed_seed_ensemble_mean_over_frozen_stochastic_training_runs;the_model_seed_axis_is_not_a_bootstrap_axis"),
        metric_computation=dict(coordinate_count=len(points) * len(seeds), full_matrix_draw_materialization_count=0,
            legacy_service_metrics_main_loop_call_count=0,
            per_coordinate_bootstrap_sufficient_statistic_shape=[639, len(contract["ranking"])],
            scheme="time_multiplicity_per_node_sufficient_statistics_v1",
            time_multiplicity_shape=[639, header["observation_count"]]))
    evidence["evidence_identity_sha256"] = core.canonical_sha256(evidence)
    package = dict(schema=core.PACKAGE_SCHEMA, bundle=bundle, construction_evidence=evidence)
    core._reject_protected_payload(package)
    core.canonical_json_bytes(package)
    return package


def _load_inputs(order: dict, plan: dict, repository_root: Path):
    # Reuse already recorded file values; do not rescan/hash accepted archives.
    accepted = json.loads((repository_root / order["accepted_input_records_relative"]).read_text(encoding="utf-8"))
    pins = {record["source_path"]: record["sha256"] for record in accepted["files"]}
    for path in plan["inputs"].values():
        if path not in pins or files._file_sha256(Path(path)) != pins[path]:
            raise UserValidationError("fixed small service/requirements input differs from its recorded value")
    service = files.load_service_inputs(Path(plan["inputs"]["service_manifest"]), Path(plan["inputs"]["service_binding"]))
    requirements = files.load_scientific_requirements(Path(plan["inputs"]["scientific_requirements"]), service=service)
    directories = [Path(run["prediction_directory"]) for row in plan["decoder_bundles"] for run in row["runs"]]
    observed = files.scan_prediction_directories(directories)
    for decoder in DECODERS:
        for source in observed.get(decoder, {}).values():
            if (pins.get(str(source.metadata_path)) != source.metadata_file_sha256
                    or pins.get(str(source.payload_path)) != source.payload_file_sha256):
                raise UserValidationError("required artifact metadata/payload references differ from accepted records")
            inventory_path = str(source.metadata_path.parent / "inventory.json")
            if inventory_path in pins and pins[inventory_path] != source.inventory_file_sha256:
                raise UserValidationError("recorded prediction inventory differs")
    return service, requirements, observed


def _contract(decoder: str, service, requirements, observed):
    bundle = next(row for row in requirements.decoder_bundles if row.decoder_id == decoder)
    contract = files._bundle_contract(sources=list(observed[decoder].values()), bundle=bundle,
                                     service=service, requirements=requirements)
    sources = contract.pop("ordered_sources")
    return contract, sources


def _shard_path(output: Path, decoder: str, start: int, stop: int) -> Path:
    return output / "shards" / f"{decoder}__r{start:04d}_{stop:04d}" / "shard.json"


def execute_shard(order: dict, plan: dict, *, decoder: str, start: int, stop: int,
                  task_id: str, node: str, repository_root: Path) -> dict:
    import resource

    started = time.monotonic()
    if decoder not in DECODERS or (start, stop) not in balanced_ranges(639, order["candidate_shard_count"]):
        raise UserValidationError("requested shard is outside the fixed work order")
    output = _shard_path(Path(order["output_directory"]), decoder, start, stop)
    if output.parent.exists():
        raise UserValidationError("shard output identity already exists")
    service, requirements, observed = _load_inputs(order, plan, repository_root)
    contract, sources = _contract(decoder, service, requirements, observed)
    shard, header = compute_file_shard(sources, contract, start=start, stop=stop)
    record = shard_record(shard, header, contract, task_id=task_id, node=node)
    output.parent.mkdir(parents=True, exist_ok=False)
    files._write_exclusive(output, core.canonical_json_bytes(record))
    io = {line.split(":", 1)[0]: int(line.split(":", 1)[1])
          for line in Path("/proc/self/io").read_text().splitlines()}
    usage = dict(scheduler_task_id=task_id, node=node, decoder_id=decoder, start=start, stop=stop,
        elapsed_seconds=time.monotonic() - started,
        maximum_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
        read_bytes=io["read_bytes"], write_bytes=io["write_bytes"], read_characters=io["rchar"])
    with (output.parent / "resource.json").open("xb") as stream:
        stream.write(core.canonical_json_bytes(usage))
    return dict(state="SHARD_STATISTICS_PUBLISHED_ONLY", decoder_id=decoder, start=start, stop=stop,
                scheduler_task_id=task_id, node=node, output=str(output))


def validate_completion_records(records: list[dict], expected: list[tuple[str, int, int]]) -> dict:
    by_coordinate = {}
    tasks = set()
    for record in records:
        coordinate = (record["decoder_id"], record["start"], record["stop"])
        task_id = record.get("scheduler_task_id", "")
        if (coordinate in by_coordinate or coordinate not in expected or task_id in tasks
                or re.fullmatch(r"t\d+", task_id) is None or record.get("exit_code") != 0
                or record.get("original_exit_identity_matches") is not True
                or re.fullmatch(r"node00[1-6]", record.get("node", "")) is None):
            raise UserValidationError("original scheduler completions do not match the unique shard work")
        by_coordinate[coordinate] = record
        tasks.add(task_id)
    if set(by_coordinate) != set(expected):
        raise UserValidationError("original successful scheduler completions are incomplete")
    return by_coordinate


def validate_shard_binding(record: dict, receipt: dict, *, decoder: str, start: int, stop: int,
                           contract: dict, expected_header: dict) -> shards.ReplicateShard:
    value = record["shard"]
    points = core.formal_budget_grid(contract["ranking"], K_op=contract["K_op"],
                                    deployable_capacity=contract["deployable_capacity"])
    expected = dict(start=start, stop=stop, replicate_count=639, ranking=list(contract["ranking"]),
        budget_ks=[point["k"] for point in points], model_seeds=list(contract["model_seeds"]),
        requirement_metrics=[row["metric"] for row in contract["requirements"]],
        decoder_stochasticity=contract["decoder_stochasticity"],
        input_scope_identity=contract["expected_evaluation_identity_collection_sha256"],
        resample_plan_identity=contract["resample_plan"]["resample_plan_sha256"])
    if (record["scheduler_task_id"] != receipt["scheduler_task_id"] or record["node"] != receipt["node"]
            or record["header"] != expected_header or record["header"]["decoder_id"] != decoder
            or record["artifact_receipt_manifest_sha256"] != contract["expected_artifact_receipt_manifest_sha256"]
            or any(value.get(name) != expected_value for name, expected_value in expected.items())):
        raise UserValidationError("shard differs from its actual task coordinate, observations, or accepted input design")
    return load_shard_record(record)


def execute_merge(order: dict, plan: dict, *, task_id: str, node: str, repository_root: Path) -> dict:
    output = Path(order["output_directory"])
    final = output / "final"
    if final.exists():
        raise UserValidationError("the unique final output already exists")
    ranges = balanced_ranges(639, order["candidate_shard_count"])
    expected = [(decoder, start, stop) for decoder in DECODERS for start, stop in ranges]
    completions, _ = files._load_canonical_json(output / "completion_records.json", label="original scheduler completions")
    successful = validate_completion_records(completions["records"], expected)
    service, requirements, observed = _load_inputs(order, plan, repository_root)
    pending = []
    shared_records = None
    for decoder in DECODERS:
        contract, sources = _contract(decoder, service, requirements, observed)
        metadata = sources[0].metadata
        expected_header = {name: metadata[name] for name in ("scale_id", "placement_id", "decoder_id")}
        expected_header["common_payload_records"] = {name: metadata["payloads"][name] for name in SHARED_PAYLOADS}
        expected_header["observation_count"] = metadata["payloads"]["true_original"]["shape"][0]
        records = []
        verified_shards = []
        for start, stop in ranges:
            record, _ = files._load_canonical_json(_shard_path(output, decoder, start, stop), label="validation statistics shard")
            receipt = successful[(decoder, start, stop)]
            verified_shards.append(validate_shard_binding(record, receipt, decoder=decoder,
                start=start, stop=stop, contract=contract, expected_header=expected_header))
            if shared_records is None:
                shared_records = record["header"]["common_payload_records"]
            if record["header"]["common_payload_records"] != shared_records:
                raise UserValidationError("decoder shards do not share validation truth, mask and training reference")
            records.append(record)
        if any(record["header"] != records[0]["header"] for record in records):
            raise UserValidationError("shard observation headers differ")
        merged = shards.merge_replicate_shards(verified_shards)
        if (records[0]["shard"]["input_scope_identity"] != contract["expected_evaluation_identity_collection_sha256"]
                or records[0]["shard"]["resample_plan_identity"] != requirements.resample_plan["resample_plan_sha256"]):
            raise UserValidationError("merged shard input or paired plan differs")
        package = package_from_merged(merged, contract, records[0]["header"])
        pending.append((decoder, package))
    final.mkdir(parents=True, exist_ok=False)
    published = []
    for decoder, package in pending:
        filename = decoder + ".resample_package.json"
        identity = files._write_exclusive(final / filename, core.canonical_json_bytes(package))
        published.append(dict(decoder_id=decoder, path=filename, file_sha256=identity,
            bundle_identity_sha256=package["bundle"]["bundle_identity_sha256"],
            construction_evidence_identity_sha256=package["construction_evidence"]["evidence_identity_sha256"]))
    inventory = dict(schema=files.INVENTORY_SCHEMA, status="complete", partition="validation",
        scientific_operation="validation_retention_service_spatiotemporal_resampling", scale_id=service.scale_id,
        placement_id=service.placement_id, service_manifest_identity_sha256=service.service_manifest_identity_sha256,
        service_plan_identity_sha256=service.service_plan_identity_sha256,
        resample_plan_sha256=requirements.resample_plan["resample_plan_sha256"],
        cross_bundle_scope_sha256=requirements.resample_plan["cross_bundle_scope_sha256"], replicate_count=639,
        service_requirements=list(requirements.service_requirements),
        decoder_bundles=[dict(decoder_id=row.decoder_id, decoder_stochasticity=row.decoder_stochasticity,
                             model_seeds=list(row.model_seeds)) for row in requirements.decoder_bundles],
        expected_package_count=5, completed_package_count=5, missing_decoder_ids=[], failed_decoder_ids=[],
        unused_decoder_ids=sorted(set(observed) - set(DECODERS)), packages=published, inventory_published_last=True)
    files._write_exclusive(final / "inventory.json", core.canonical_json_bytes(inventory))
    return dict(state="COMPLETE_PAIRED_PACKAGES_PUBLISHED_NOT_YET_SELECTED", scheduler_task_id=task_id,
                node=node, output=str(final), completed_package_count=5)


def run_from_arguments(args, *, repository_root: Path) -> int:
    order, plan = load_work_order(args.ordinary_user_work_order, repository_root=repository_root)
    if not args.run:
        print(json.dumps(preparation_plan(order, plan), sort_keys=True))
        return 0
    if order["actual_execution_authorized"] is not True:
        raise UserValidationError("ordinary-user work order is not released for execution; stop before scientific input reads")
    node = assert_scheduleurm_context(args.scheduler_task_id)
    receipt_path = repository_root / order["production_preparation_relative"]
    if not receipt_path.is_file() or receipt_path.stat().st_size > 65536:
        raise UserValidationError("actual ordinary production preparation is absent; stop before scientific input reads")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    validate_preparation_receipt(order, plan, receipt, repository_root=repository_root, node=node)
    files._apply_process_memory_limit(order["process_memory_limit_bytes"])
    if args.ordinary_phase == "shard":
        result = execute_shard(order, plan, decoder=args.decoder_id, start=args.start, stop=args.stop,
                               task_id=args.scheduler_task_id, node=node, repository_root=repository_root)
    elif args.ordinary_phase == "merge":
        result = execute_merge(order, plan, task_id=args.scheduler_task_id, node=node, repository_root=repository_root)
    else:
        raise UserValidationError("ordinary-user execution requires a fixed shard or unique merge phase")
    print(json.dumps(result, sort_keys=True))
    return 0
