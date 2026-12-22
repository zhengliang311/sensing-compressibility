"""Pure preparation mapping from published selections to future intentions.

Original selection records and historical paired-plan claims are preserved,
not recomputed or treated as accepted-model evidence. This mapping supplies no
runtime, model state, checkpoint paths, observations or execution authority.
Actual acceptance of all 17 runs, complete file/runtime/model binding and
same-namespace integration with allocation-local authority remain pending.
"""

from __future__ import annotations

import math
import re
from copy import deepcopy

GRID = (19, 47, 73, 94, 109, 140, 145, 181, 187, 218, 281, 290, 435, 468, 580, 655)
DECODERS = (
    "train_only_sample_lmmse", "train_only_laplacian_tikhonov",
    "true_none", "spectral_only", "train_only_graph_support",
)
COMMON_IDENTITIES = (
    "ranking_sha256", "reviewed_guided_source_sha256", "reviewed_service_source_sha256",
    "resample_plan_sha256", "service_manifest_identity_sha256", "service_plan_identity_sha256",
    "source_identity_sha256", "split_identity_sha256", "stage1_guidance_identity_sha256",
)
ASSET_KINDS = {
    "train_only_sample_lmmse": "sample_lmmse_fitted_state",
    "train_only_laplacian_tikhonov": "tikhonov_original_graph_preprocessing_published_lambda",
    **{decoder: "frozen_neural_checkpoint" for decoder in DECODERS[2:]},
}


class FutureSelectionContractError(ValueError):
    """Existing selection references or intended coordinates disagree."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise FutureSelectionContractError(message)


def _reference(record: dict, field: str) -> str:
    value = record.get(field)
    _require(type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None, f"existing {field} reference differs")
    return value


def _plan_runs(plan: dict) -> dict[str, list[dict]]:
    _require(type(plan) is dict, "paired plan must be a dictionary")
    _require(plan.get("schema") == "stage2_pems_l1_validation_resample_preparation_plan_v1", "paired plan schema differs")
    for field, expected in (("required_decoder_bundle_count", 5), ("required_decoder_seed_run_count", 17),
                            ("required_budget_count_per_run", 16), ("required_prediction_coordinate_count", 272)):
        _require(type(plan.get(field)) is int and plan[field] == expected, f"paired {field} differs")
    grid = plan.get("formal_budget_ks")
    _require(type(grid) is list and tuple(grid) == GRID and all(type(k) is int for k in grid), "paired frozen grid differs")
    bundles = plan.get("decoder_bundles")
    _require(type(bundles) is list and len(bundles) == 5, "paired bundles are incomplete")
    result = {}
    for bundle in bundles:
        _require(type(bundle) is dict, "paired decoder bundle must be a dictionary")
        decoder = bundle.get("decoder_id")
        _require(type(decoder) is str and decoder in DECODERS and decoder not in result, "paired decoder mapping differs")
        seeds = [0] if decoder in DECODERS[:2] else list(range(5))
        stochasticity = "deterministic_single_run" if len(seeds) == 1 else "stochastic_fixed_seed_ensemble"
        _require(bundle.get("decoder_stochasticity") == stochasticity, "paired stochasticity differs")
        _require(bundle.get("model_seeds") == seeds and all(type(seed) is int for seed in bundle["model_seeds"]), "paired seed coordinates differ")
        runs = bundle.get("runs")
        _require(type(runs) is list and len(runs) == len(seeds), "paired run coordinates are incomplete")
        by_seed = {}
        for run in runs:
            _require(type(run) is dict and type(run.get("model_seed")) is int, "paired run seed differs")
            seed = run["model_seed"]
            _require(seed in seeds and seed not in by_seed, "paired run seed mapping differs")
            directory = run.get("prediction_directory")
            _require(type(directory) is str and directory.startswith("/"), "original prediction directory is missing")
            by_seed[seed] = {"model_seed": seed, "prediction_directory": directory}
        result[decoder] = [by_seed[seed] for seed in seeds]
    _require(set(result) == set(DECODERS), "paired decoder set differs")
    return result


def build_future_selection_contract(
    selection_inventory: dict,
    selection_records: dict[str, dict],
    paired_plan: dict,
) -> dict:
    """Return intended coordinates only, without deciding readiness or science."""

    runs = _plan_runs(paired_plan)
    inventory = selection_inventory
    _require(type(inventory) is dict and type(selection_records) is dict, "selection inputs must be dictionaries")
    _require(inventory.get("schema") == "stage2_pems_l1_minimum_deployment_inventory_v1", "selection inventory schema differs")
    _require(inventory.get("status") == "complete" and inventory.get("partition") == "validation", "selection inventory is not complete validation")
    _require(type(inventory.get("completed_record_count")) is int and inventory["completed_record_count"] == 5, "selection inventory count differs")
    _require(inventory.get("inventory_published_last") is True and inventory.get("future_observations_accessed") is False, "selection publication or partition flags differ")
    scale, placement = inventory.get("scale_id"), inventory.get("placement_id")
    _require(scale == "pems_d4_all_mainline_L1" and type(placement) is str and bool(placement), "selection scale/placement differs")
    entries = inventory.get("records")
    _require(type(entries) is list and len(entries) == 5 and set(selection_records) == set(DECODERS), "five selection records are required")
    references = {}
    for entry in entries:
        _require(type(entry) is dict, "selection inventory entry must be a dictionary")
        decoder = entry.get("decoder_id")
        _require(type(decoder) is str and decoder in DECODERS and decoder not in references, "selection inventory decoder set differs")
        _require(entry.get("path") == f"{decoder}.minimum_deployment.json", "selection inventory filename differs")
        _reference(entry, "file_sha256")
        references[decoder] = entry
    common = None
    shared_commitment = None
    decoder_contracts, intended_runs = [], []
    for decoder in DECODERS:
        record = selection_records[decoder]
        _require(type(record) is dict and record.get("schema") == "stage2_service_constrained_minimum_deployment_v1", "selection record schema differs")
        _require(record.get("partition") == "validation" and record.get("scale_id") == scale and record.get("placement_id") == placement and record.get("decoder_id") == decoder, "selection record scope differs")
        identity = record.get("identities")
        _require(type(identity) is dict, "selection identities are missing")
        identities = {field: _reference(identity, field) for field in COMMON_IDENTITIES}
        bundle_identity = _reference(identity, "input_bundle_sha256")
        _reference(identity, "ordered_evaluation_identity_collection_sha256")
        if common is None:
            common = identities
        _require(identities == common, "selection common identities differ")
        entry = references[decoder]
        _require(_reference(entry, "record_identity_sha256") == _reference(record, "record_identity_sha256") and _reference(entry, "input_bundle_identity_sha256") == bundle_identity, "selection inventory identity references differ")
        curve, axis = record.get("curve"), record.get("curve_axis")
        _require(type(curve) is list and len(curve) == 16, "original curve record count differs")
        _require(type(axis) is dict and type(axis.get("n_nodes")) is int and axis["n_nodes"] == 935 and type(axis.get("budget_count")) is int and axis["budget_count"] == 16, "selection curve axis differs")
        _require(record.get("raw_nonmonotone_curve_preserved") is True and type(record.get("scientific_claim_limits")) is dict and record["scientific_claim_limits"].get("future_observations_accessed") is False, "selection curve/partition claims differ")
        selection, commitment = record.get("selection"), record.get("future_confirmation_commitment")
        _require(type(selection) is dict and type(commitment) is dict, "selection or future commitment is missing")
        _require({"k", "prefix_sha256"} <= selection.keys() and {"k", "prefix_sha256"} <= commitment.keys(), "nullable selection coordinates are missing")
        status, k, prefix = selection.get("status"), selection["k"], selection["prefix_sha256"]
        _require(type(status) is str and status in {"selected", "not_identified"} and selection.get("continuous_minimum_claimed") is False, "selection status/claim differs")
        _require("selected_k" in entry and type(entry["selected_k"]) is type(k) and entry["selected_k"] == k and entry.get("selection_status") == status, "inventory selection coordinates differ")
        _require(commitment.get("decision_rule") == "single_locked_evaluation_no_reselection" and commitment.get("future_budget_reselection_allowed") is False and commitment.get("future_error_guarantee") is False, "future decision rule differs")
        _require(type(commitment["k"]) is type(k) and commitment["k"] == k and commitment["prefix_sha256"] == prefix, "future commitment coordinates differ")
        requirements = commitment.get("requirements")
        _require(type(requirements) is list and bool(requirements), "future requirements are missing")
        for requirement in requirements:
            _require(type(requirement) is dict and type(requirement.get("direction")) is str and requirement["direction"] in {"at_least", "at_most"} and type(requirement.get("metric")) is str and bool(requirement["metric"]) and type(requirement.get("threshold")) in {int, float} and math.isfinite(requirement["threshold"]), "future requirement fields differ")
        shared = {"requirements": requirements, "sealed_holdout_index_sha256": _reference(commitment, "sealed_holdout_index_sha256")}
        if shared_commitment is None:
            shared_commitment = shared
        _require(shared == shared_commitment, "future common holdout/requirements differ")
        intention = {"decoder_id": decoder, "selection_status": status, "selected_k": k, "prefix_sha256": prefix}
        if status == "selected":
            _require(type(k) is int and k in GRID and commitment.get("status") == "frozen", "selected frozen budget differs")
            _reference(selection, "prefix_sha256")
            intention["required_asset_kind"] = ASSET_KINDS[decoder]
            intention["intended_runs"] = [{"decoder_id": decoder, "selected_k": k, **run} for run in runs[decoder]]
            intended_runs.extend(intention["intended_runs"])
        else:
            _require(k is None and prefix is None and commitment.get("status") == "not_available", "not_identified must not supply a fallback")
        decoder_contracts.append(intention)
    return deepcopy({
        "state": "PREPARATION_ONLY", "scale_id": scale, "placement_id": placement,
        "accepted_models_bound": False, "actual_acceptance_reconciled": False,
        "scientific_execution_authorized": False,
        "selection_inventory": inventory, "selection_records": selection_records,
        "paired_plan": paired_plan, "common_identities": common,
        "decoder_contracts": decoder_contracts, "intended_runs": intended_runs,
        "intended_decoder_count": sum(item["selection_status"] == "selected" for item in decoder_contracts),
        "intended_seed_run_count": len(intended_runs),
        "intended_prediction_coordinate_count": len(intended_runs),
    })


__all__ = ["FutureSelectionContractError", "build_future_selection_contract"]
