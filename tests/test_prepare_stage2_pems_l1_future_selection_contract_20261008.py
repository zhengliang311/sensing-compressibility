from __future__ import annotations

import ast
import inspect
from copy import deepcopy

import pytest

from scripts.revision import prepare_stage2_pems_l1_future_selection_contract_20261008 as api


def case():
    plan = {
        "schema": "stage2_pems_l1_validation_resample_preparation_plan_v1",
        "status": "NOT_RUN", "dependencies": {"all_required_prediction_inventories": "NOT_YET_COMPLETE"},
        "formal_budget_ks": list(api.GRID), "required_decoder_bundle_count": 5,
        "required_decoder_seed_run_count": 17, "required_budget_count_per_run": 16,
        "required_prediction_coordinate_count": 272, "decoder_bundles": [],
    }
    records, entries = {}, []
    common = {field: "a" * 64 for field in api.COMMON_IDENTITIES}
    for index, decoder in enumerate(api.DECODERS):
        seeds = [0] if index < 2 else list(range(5))
        plan["decoder_bundles"].append({
            "decoder_id": decoder, "model_seeds": seeds,
            "decoder_stochasticity": "deterministic_single_run" if index < 2 else "stochastic_fixed_seed_ensemble",
            "runs": [{"model_seed": seed, "status": "ACCEPTED_EXISTING", "prediction_directory": f"/original/{decoder}/seed{seed}"} for seed in seeds],
        })
        bundle = str(index + 1) * 64
        records[decoder] = {
            "schema": "stage2_service_constrained_minimum_deployment_v1", "partition": "validation",
            "scale_id": "pems_d4_all_mainline_L1", "placement_id": "stage1_guided",
            "decoder_id": decoder, "record_identity_sha256": bundle,
            "identities": {**common, "input_bundle_sha256": bundle, "ordered_evaluation_identity_collection_sha256": "b" * 64},
            "selection": {"status": "selected", "k": 94, "prefix_sha256": "c" * 64, "continuous_minimum_claimed": False},
            "future_confirmation_commitment": {
                "decision_rule": "single_locked_evaluation_no_reselection", "future_budget_reselection_allowed": False,
                "future_error_guarantee": False, "k": 94, "prefix_sha256": "c" * 64, "status": "frozen",
                "sealed_holdout_index_sha256": "d" * 64,
                "requirements": [{"direction": "at_most", "metric": "rmse", "threshold": 0.5}],
            },
            "curve": [{"k": k, "nonmonotone_service": (-1) ** point} for point, k in enumerate(api.GRID)],
            "curve_axis": {"n_nodes": 935, "budget_count": 16}, "raw_nonmonotone_curve_preserved": True,
            "scientific_claim_limits": {"future_observations_accessed": False},
        }
        entries.append({
            "decoder_id": decoder, "path": f"{decoder}.minimum_deployment.json", "file_sha256": "e" * 64,
            "record_identity_sha256": bundle, "selection_status": "selected", "selected_k": 94,
            "input_bundle_identity_sha256": bundle,
        })
    inventory = {
        "schema": "stage2_pems_l1_minimum_deployment_inventory_v1", "status": "complete", "partition": "validation",
        "scale_id": "pems_d4_all_mainline_L1", "placement_id": "stage1_guided", "completed_record_count": 5,
        "inventory_published_last": True, "future_observations_accessed": False, "records": entries,
    }
    return inventory, records, plan


def not_identified(inventory, records, decoder):
    record = records[decoder]
    record["selection"].update(status="not_identified", k=None, prefix_sha256=None)
    record["future_confirmation_commitment"].update(status="not_available", k=None, prefix_sha256=None)
    next(item for item in inventory["records"] if item["decoder_id"] == decoder).update(selection_status="not_identified", selected_k=None)


def test_five_selected_maps_only_original_intended_coordinates():
    inventory, records, plan = case()
    output = api.build_future_selection_contract(inventory, records, plan)
    assert output["state"] == "PREPARATION_ONLY"
    assert output["accepted_models_bound"] is output["actual_acceptance_reconciled"] is output["scientific_execution_authorized"] is False
    assert output["intended_decoder_count"] == 5
    assert output["intended_seed_run_count"] == output["intended_prediction_coordinate_count"] == 17
    expected = [(bundle["decoder_id"], run["model_seed"], run["prediction_directory"]) for bundle in plan["decoder_bundles"] for run in bundle["runs"]]
    assert [(run["decoder_id"], run["model_seed"], run["prediction_directory"]) for run in output["intended_runs"]] == expected
    assert {item["required_asset_kind"] for item in output["decoder_contracts"]} == set(api.ASSET_KINDS.values())
    assert all(run["selected_k"] == 94 and "checkpoint_path" not in run and "status" not in run for run in output["intended_runs"])


def test_not_identified_has_no_runs_or_fallback():
    inventory, records, plan = case()
    not_identified(inventory, records, "true_none")
    output = api.build_future_selection_contract(inventory, records, plan)
    item = next(item for item in output["decoder_contracts"] if item["decoder_id"] == "true_none")
    assert item["selected_k"] is item["prefix_sha256"] is None
    assert "intended_runs" not in item and "required_asset_kind" not in item
    assert output["intended_seed_run_count"] == 12


def test_all_not_identified_is_zero_intention_not_failure():
    inventory, records, plan = case()
    for decoder in api.DECODERS:
        not_identified(inventory, records, decoder)
    output = api.build_future_selection_contract(inventory, records, plan)
    assert output["intended_decoder_count"] == output["intended_seed_run_count"] == output["intended_prediction_coordinate_count"] == 0
    assert output["intended_runs"] == []


def test_original_nonmonotone_records_and_old_statuses_are_independent_copies():
    inputs = case()
    original = deepcopy(inputs)
    output = api.build_future_selection_contract(*inputs)
    assert inputs == original
    assert output["selection_records"] == original[1] and output["paired_plan"] == original[2]
    inputs[1][api.DECODERS[0]]["curve"][0]["nonmonotone_service"] = 999
    output["paired_plan"]["dependencies"]["all_required_prediction_inventories"] = "changed"
    assert output["selection_records"][api.DECODERS[0]]["curve"][0]["nonmonotone_service"] == 1
    assert inputs[2]["dependencies"]["all_required_prediction_inventories"] == "NOT_YET_COMPLETE"
    assert not output["accepted_models_bound"]


@pytest.mark.parametrize("mutation", [
    "inventory_incomplete", "inventory_future", "missing_record", "duplicate_entry", "wrong_filename",
    "record_identity", "bundle_identity", "inventory_k_type", "record_partition", "common_identity",
    "holdout_identity", "requirements", "commitment_k", "future_reselection", "notid_fallback",
])
def test_selection_reference_and_commitment_mismatches_hold(mutation):
    inventory, records, plan = case()
    record = records[api.DECODERS[0]]
    entry = inventory["records"][0]
    if mutation == "inventory_incomplete": inventory["status"] = "pending"
    elif mutation == "inventory_future": inventory["future_observations_accessed"] = True
    elif mutation == "missing_record": records.pop(api.DECODERS[0])
    elif mutation == "duplicate_entry": inventory["records"][0] = inventory["records"][1]
    elif mutation == "wrong_filename": entry["path"] = "other.json"
    elif mutation == "record_identity": entry["record_identity_sha256"] = "f" * 64
    elif mutation == "bundle_identity": entry["input_bundle_identity_sha256"] = "f" * 64
    elif mutation == "inventory_k_type": entry["selected_k"] = 94.0
    elif mutation == "record_partition": record["partition"] = "future"
    elif mutation == "common_identity": record["identities"]["ranking_sha256"] = "f" * 64
    elif mutation == "holdout_identity": record["future_confirmation_commitment"]["sealed_holdout_index_sha256"] = "f" * 64
    elif mutation == "requirements": record["future_confirmation_commitment"]["requirements"][0]["threshold"] = 0.6
    elif mutation == "commitment_k": record["future_confirmation_commitment"]["k"] = 109
    elif mutation == "future_reselection": record["future_confirmation_commitment"]["future_budget_reselection_allowed"] = True
    else:
        not_identified(inventory, records, api.DECODERS[0])
        record["selection"]["k"] = entry["selected_k"] = 94
        record["future_confirmation_commitment"]["k"] = 94
    with pytest.raises(api.FutureSelectionContractError):
        api.build_future_selection_contract(inventory, records, plan)


@pytest.mark.parametrize("mutation", ["plan_count", "plan_grid", "duplicate_seed", "deterministic_ensemble", "missing_directory"])
def test_original_plan_coordinates_hold_on_mismatch(mutation):
    inventory, records, plan = case()
    if mutation == "plan_count": plan["required_prediction_coordinate_count"] = 273
    elif mutation == "plan_grid": plan["formal_budget_ks"][0] = 20
    elif mutation == "duplicate_seed": plan["decoder_bundles"][2]["runs"][4]["model_seed"] = 3
    elif mutation == "deterministic_ensemble": plan["decoder_bundles"][0]["model_seeds"] = list(range(5))
    else: plan["decoder_bundles"][2]["runs"][4].pop("prediction_directory")
    with pytest.raises(api.FutureSelectionContractError):
        api.build_future_selection_contract(inventory, records, plan)


def test_pure_mapping_has_no_imported_numerics_selector_or_io():
    source = inspect.getsource(api)
    tree = ast.parse(source)
    imports = [ast.unparse(node) for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]
    assert not any(token in text for text in imports for token in ("numpy", "torch", "hashlib", "pathlib", "selector", "minimum_deployment"))
    calls = [ast.unparse(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)]
    assert not any(name in {"open", "print", "exec", "eval"} or name.endswith(("read_bytes", "read_text", "write_bytes", "write_text", "sha256")) for name in calls)
