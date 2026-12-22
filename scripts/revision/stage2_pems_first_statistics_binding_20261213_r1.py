"""First PeMS output binding, for a later separately admitted server check.

The two small inputs are the coordinator's saved first_shard_receipt and
first_resource_release, not its abbreviated replies. No CLI or delivery route.
The validation modules must come from the original installed eight-file source.
"""
import json
from pathlib import Path

from scripts.revision import stage2_pems_first_statistics_check_20261213_r1 as check
from scripts.revision import stage2_pems_l1_scheduleurm_interfaces_20261017 as layout

validation = check.validation
files = validation.files
ATTEMPT = Path(layout.WORK_ORDER_RELATIVE).stem
SNAPSHOT = Path(validation.ROOT) / "code_snapshots" / ATTEMPT
OUTPUT = Path(validation.ROOT) / "data" / "stage2_pems_l1_validation_resample_user_20261017_r1"
FIRST = (check.DECODER, 0, check.STOP)


def _first_contract(order, plan):
    # The original _load_inputs reads only the listed inventories and metadata;
    # keep its service/requirements and accepted-file checks, not all 17 runs.
    bundle, = [item for item in plan["decoder_bundles"] if item["decoder_id"] == check.DECODER]
    run, = bundle["runs"]
    if (run["model_seed"] != 0 or run["prediction_directory"] !=
            validation.expected_prediction_directory(check.DECODER, 0)):
        raise ValueError("not the original sample-LMMSE validation directory")
    service, requirements, observed = validation._load_inputs(
        order, dict(plan, decoder_bundles=[bundle]), SNAPSHOT)
    contract, sources = validation._contract(check.DECODER, service, requirements, observed)
    if [source.coordinate for source in sources] != [(k, 0) for k in check.BUDGETS]:
        raise ValueError("first validation coordinates differ")
    # Same header construction as execute_merge; never use shard.header as the reference.
    first = sources[0].metadata
    common = {key: first["payloads"][key] for key in validation.SHARED_PAYLOADS}
    if any(source.metadata["payloads"][key] != item
           for source in sources[1:] for key, item in common.items()):
        raise ValueError("common validation records differ between sample-LMMSE budgets")
    header = {key: first[key] for key in ("scale_id", "placement_id", "decoder_id")}
    header.update(common_payload_records=common, observation_count=common["true_original"]["shape"][0])
    return contract, header


def bind_first_statistics(*, verification_task_id, first_receipt, first_resource_release):
    """Read only the original first pair and fixed design metadata. Return a small review candidate."""
    node = validation.assert_scheduleurm_context(verification_task_id)
    if verification_task_id == first_receipt["scheduler_task_id"]:
        raise ValueError("verification task cannot be the first task")
    if any(Path(module.__file__).resolve().parents[2] != SNAPSHOT
           for module in (layout, validation, files, validation.core, validation.shards)):
        raise ValueError("original paired modules not loaded from the installed snapshot")
    order, plan = validation.load_work_order(SNAPSHOT / layout.WORK_ORDER_RELATIVE, repository_root=SNAPSHOT)
    if (order["actual_execution_authorized"] is not True or order["attempt_id"] != ATTEMPT
            or Path(order["remote_root"]) / order["snapshot_relative"] != SNAPSHOT
            or Path(order["output_directory"]) != OUTPUT or order["candidate_shard_count"] != 12
            or first_receipt["signature"] != layout.shard_signature(order, FIRST)
            or first_receipt["command"] != layout.worker_command(order, phase="shard", coordinate=FIRST)):
        raise ValueError("not the approved first task and output")
    observation = first_resource_release
    original = check._receipt(first_receipt, observation, observation["resource_observation"])
    preparation = SNAPSHOT / order["production_preparation_relative"]
    if preparation.stat().st_size > 65536:
        raise ValueError("original preparation exceeds its bound")
    validation.validate_preparation_receipt(order, plan, json.loads(preparation.read_text(encoding="utf-8")),
                                            repository_root=SNAPSHOT, node=original["node"])
    path = validation._shard_path(OUTPUT, *FIRST)
    resource_path = path.parent / "resource.json"
    if resource_path.stat().st_size > 4096:
        raise ValueError("original resource exceeds its bound")
    usage, _ = files._load_canonical_json(resource_path, label="original first-shard resource")
    if usage != observation["resource_observation"]:
        raise ValueError("stored resource differs from the original successful observation")
    contract, header = _first_contract(order, plan)
    record, _ = files._load_canonical_json(path, label="original first-shard statistics")
    summary = check.check_first_statistics(record, usage, contract=contract, expected_header=header,
        first_receipt=first_receipt, first_observation=observation)
    return dict(summary, verification_task_id=verification_task_id, verification_node=node,
                original_shard_path=path.as_posix(), original_resource_path=resource_path.as_posix(),
                original_finished_epoch=observation["original_exit"]["original_finished_epoch"],
                prediction_payloads_read=False)
