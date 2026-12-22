"""Local evidence for the two deployed power cases. No arrays, queue or execution."""
import json
from pathlib import Path

import stage1b_power_deployed_sampling_20261214_r1 as core
import stage1b_power_deployed_sampling_inputs_20261214_r1 as inputs

ROOT = Path(__file__).resolve().parents[2]
GRAPH = "logs/stage1b_tamu_load_training_graph_"
RANK = "logs/stage1b_full_training_complete_ranking_"
AXIS = "logs/stage1b_three_saved_cohort_validation_inputs_20261104_r1_input_"
PARTITION = "logs/stage2_three_mature_random_sentinel_ids_20261111_r1_terminal_"
TEXAS_CURVE = "logs/stage2_three_mature_retained_service_tamu_load_l0_20261113_r1_independent_acceptance.json"
STATIC = "logs/stage1b_four_saved_sampling_stability_independent_acceptance_20261103_r1.json"
FIXED = "logs/stage2_simbench_l0_random_sentinel_ids_"
VOLTAGE_CURVE = "logs/stage2_simbench_l0_retained_service_20261114_r1_terminal_independent_acceptance_20261115_r1.json"


def _read(path):
    return json.loads((ROOT/path).read_text(encoding="utf-8"))


def _one(rows, case):
    result, = [r for r in rows if r["case"] == case]
    return result


def _texas(spec):
    case, grid = inputs.TEXAS, spec["expected_budgets"]
    graph_review = GRAPH + "independent_qualification_20261019_r1.json"
    main, other = _read(GRAPH + "scientific_acceptance_20261019_r1.json"), _read(graph_review)
    if (main["main_disposition"]!="PASS" or main["independent_qualification"]!=graph_review
            or other["verdict"]!="PASS_THREE_TAMU_FITTING_GRAPHS_AND_PHYSICAL_NODE_BASES_ONLY"
            or other["common_settings"]["physical_retained_buses"]!=spec["N"]):
        raise ValueError("accepted Texas graph required")
    for decision in (main, other):
        full, = [r for r in decision["graphs"] if r["view"]=="full_training"]
        if (full["task_id"],full["fitting_rows"],full["K_op"])!=("t10578",4368,spec["K"]):
            raise ValueError("different Texas fitting view")
    rank_review = RANK + "independent_qualification_20261020_r1.json"
    main, other = _read(RANK + "scientific_acceptance_20261020_r1.json"), _read(rank_review)
    a,b = _one(main["results"],"tamu_load"), _one(other["cases"],"tamu_load")
    identity = ("t11470","t10578",spec["N"],spec["K"])
    if (main["state"]!="SCIENTIFICALLY_ACCEPTED_FIVE_FULL_TRAINING_COMPLETE_NODE_ORDERS_ONLY"
            or main["independent_qualification"]!=rank_review or main["independent_review_passed"] is not True
            or other["verdict"]!="PASS_FIVE_FULL_TRAINING_COMPLETE_NODE_ORDERS_ONLY"
            or (a["task_id"],a["original_graph_task"],a["N"],a["K"])!=identity
            or (b["task_id"],b["accepted_full_graph_task"],b["N"],b["K_op"])!=identity):
        raise ValueError("different original Texas ranking")
    main, other = _read(AXIS+"main_acceptance.json"), _read(AXIS+"independent_acceptance.json")
    axis, check = _one(main["cases"],case), other["cases"][case]
    shape = [spec["validation_rows"],spec["N"]]
    n_all, n_fixed = shape[0]*shape[1], shape[0]*spec["sentinel_count"]
    if (main["main"]!="PASS_FIXED_COHORT_VALIDATION_INPUTS_ONLY" or other["independent"]!="PASS_INPUTS_ONLY"
            or check["decision"]!="INPUT_ACCEPTED" or (axis["task_id"],check["task_id"])!=("t28706",)*2
            or axis["shape"]!=shape or check["validation"]["shape"]!=shape
            or axis["raw_observed_count"]!=n_all or check["observed"]["count"]!=n_all):
        raise ValueError("accepted complete Texas observation axis required")
    part_review = PARTITION+"independent_qualification.json"
    main,other = _read(PARTITION+"acceptance.json"), _read(part_review)
    a,b = _one(main["partitions"],case), _one(other["accepted_partitions"],case)
    if ((main["main"],other["independent"])!=("PASS_FIXED_RANDOM_SENTINEL_PARTITIONS_ONLY",)*2
            or main["independent"]!=part_review or main["original"]!=other["original"]
            or any(r["task_id"]!=spec["partition_task"] for r in (main,other))
            or any((r["N"],r["candidate_capacity"],r["seed_sequence"])!=(1125,1012,[20261111,103,0]) for r in (a,b))
            or (a["unique_sentinel_ids"],a["original_budget_count"],a["maximum_budget"])!=(113,len(grid),grid[-1])
            or (b["ranking_task"],b["K_op"],b["sentinels"])!=("t11470",951,113)):
        raise ValueError("different Texas sentinel partition")
    panel, other = _read("logs/sensing_stage2_tamu_webtris_terminal_acceptance_20261113_r1.json"), _read(TEXAS_CURVE)
    main,scope,counts = panel[case],other["accepted_scope"],other["new_summary_verification"]
    original = "logs/"+inputs.SERVICES[case]+"_originals/"+case+"/complete.json"
    if (panel["main"]!="PASS_COMPLETE_REPORTED_POINT_RESULTS_NOT_UNIVERSAL_SERVICE_SUCCESS"
            or main["independent_acceptance"]!=TEXAS_CURVE or panel["future_observations_read"] is not False
            or any((r["independent"],r["task_id"],r["original"])!=("PASS",spec["scheduler_task_id"],original)
                   for r in (main,other))
            or (main["own_training_fit"],main["partition"])!=(spec["fit_task"],spec["partition_task"])
            or (scope["fit_task"],scope["partition_task"],scope["method"])!=(spec["fit_task"],spec["partition_task"],"sample_lmmse")
            or any((r["budgets"],r["validation_rows"],r["unit"],r["validation_interval"])!=
                   (grid,shape[0],"MW",axis["window"]) for r in (main,scope))
            or scope["original_above_capacity_requests_preserved"]!=5
            or main["observed_truth_counts"]!=dict(all_network=n_all,fixed_sentinel=n_fixed)
            or (counts["all_network_observed_count_each_budget"],counts["fixed_sentinel_observed_count_each_budget"])
            != (n_all,n_fixed) or counts["all_33_unique_coordinates_present"] is not True):
        raise ValueError("different Texas validation population, fit or grid")
    return dict(study_task="t11470",graph_task="t10578",ranking_task="t11470",observation_task="t28706")


def _voltage(spec):
    case,grid = inputs.GERMANY,spec["expected_budgets"]
    main,other = _read("logs/stage1ab_evidence_increment_main_scientific_acceptance_20261103_r1.json"),_read(STATIC)
    a,b = _one(main["sampling"]["cases"],case),_one(other["cases"],case)
    if (main["main"]!="PASS" or other["independent"]!="PASS"
            or other["worker"]!="scripts/revision/"+inputs.SAMPLING+".py"
            or other["originals_root"]!=main["originals_root"]+"/sampling"
            or (a["task_id"],b["task_id"],b["N"],b["K"])!=("t28572","t28572",spec["N"],spec["K"])
            or (a["new_points"],b["new_prefix_count"],b["reused_K_points"],b["below_K_dimension_only_points"])!=(12,12,1,3)
            or b["new_sensor_counts"]!=[m for m in grid if m>spec["K"]]):
        raise ValueError("different SimBench saved subspace or original prefixes")
    main = _read(FIXED+"20261113_r1_terminal_acceptance.json")
    other = _read(FIXED+"20261112_r1_independent_acceptance_20261113_r1.json")
    a,b = main["population"],other["new_fixed_partition"]
    if ((main["main"],other["independent"])!=("PASS","PASS") or main["original"]!=other["original"]
            or any(r["task_id"]!=spec["partition_task"] for r in (main,other))
            or (a["N"],a["unique_sentinel_ids"],a["candidate_capacity"])!=(1942,195,1747)
            or (b["physical_axis_size"],b["K_op"],b["sentinel_count"],b["candidate_capacity"])!=(1942,81,195,1747)
            or main["draw"]["seed_sequence"]!=b["seed_sequence"] or b["seed_sequence"]!=[20261112,104,0]
            or main["budgets"]!=grid or b["budgets"]!=grid or b["server_reported_candidate_relative_order_preserved"] is not True):
        raise ValueError("different SimBench fixed buses or grid")
    panel,other = _read("logs/sensing_epa_simbench_terminal_acceptance_20261115_r1.json"),_read(VOLTAGE_CURVE)
    main,scope,counts = panel[case],other["fixed_case"],other["completeness"]
    original = "logs/"+inputs.SERVICES[case]+"_originals/complete.json"
    totals = spec["validation_rows"]*spec["N"],spec["validation_rows"]*spec["sentinel_count"]
    if (panel["state"]!="THREE_ORIGINAL_EXIT_ZERO_LIMITED_RESULTS_QUALIFIED_WITH_EPA_L2_PHYSICAL_QR_UNAVAILABLE"
            or panel["future_data_read"] is not False or main["independent"]!=VOLTAGE_CURVE
            or any((r["task_id"],r["original"])!=(spec["scheduler_task_id"],original) for r in (main,other))
            or other["independent"]!="PASS" or other["scientific_acceptance"] is not True
            or other["acceptance_scope"]!="FIXED_GUIDANCE_SAMPLE_LMMSE_VALIDATION_POINT_CURVE_ONLY"
            or (main["training_fit"],main["fixed_partition"])!=(spec["fit_task"],spec["partition_task"])
            or any((r["physical_buses"],r["fixed_sentinel_buses"],r["validation_rows"])!=(1942,195,3514) for r in (main,scope))
            or (scope["unit"],scope["budgets"],main["budget_count"],main["view_coordinates"])!=("voltage_pu",grid,16,48)
            or (main["whole_network_valid_count"],main["fixed_sentinel_valid_count"])!=totals
            or (counts["all_network_observed_cells_each_budget"],counts["fixed_sentinel_observed_cells_each_budget"])!=totals
            or counts["missing_or_duplicate_coordinates"]!=0):
        raise ValueError("different SimBench validation population, fit or grid")
    return dict(study_task="t28572",guidance="stage2_simbench_power_l0_guidance_deployment_formal_20260913_r2")


def accepted(case):
    """Case-local dependencies, not software review, dispatch authority or deployed-rank results."""
    if case not in inputs.TASKS:
        raise ValueError("only the two power cases")
    s = core.CASES[case]
    if (s["partition_task"],s["scheduler_task_id"])!=inputs.TASKS[case]:
        raise ValueError("sampling inputs and profile differ")
    source = _texas(s) if case == inputs.TEXAS else _voltage(s)
    return dict(source,case=case,partition_task=s["partition_task"],service_task=s["scheduler_task_id"],
                fit_task=s["fit_task"],budgets=s["expected_budgets"].copy())
