"""Local decision records only. No array, service result or scheduler reads."""
import json
from pathlib import Path

import stage1b_deployed_sampling_visibility_20261214_r1 as admission


ROOT = Path(__file__).resolve().parents[2]
BASE = "logs/stage1b_deployed_sampling"
CORE = BASE + "_20261214_r1_preparation_0549.json"
INPUTS = BASE + "_inputs_20261214_r1_preparation_0549.json"
WORKER = BASE + "_worker_20261214_r1_preparation_0619.json"
VISIBILITY = BASE + "_visibility_20261214_r1_preparation_0619.json"
MASK = "logs/stage1b_two_actual_mask_sampling_stability_scientific_"
PARTITION = "logs/stage2_three_mature_random_sentinel_ids_20261111_r1_terminal_"
CURVE = "logs/stage2_three_mature_retained_service_"


def _read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _one(rows, case):
    (row,) = [r for r in rows if r["case"] == case]
    return row


def _preparation():
    core, inputs, worker, visibility = map(_read, (CORE, INPUTS, WORKER, VISIBILITY))
    # The first integration run hit WinError 5 in the temporary fixture.
    # Its publication case was resolved separately, not a clean first exit.
    if (core["status"] != "PREPARED_SYNTHETIC_ONLY"
            or core["independent_method_review"]["decision"] != "PASS_FOR_SYNTHETIC_TESTS"
            or core["synthetic_first"]["exit_code"] != 0
            or inputs["mathematics"] != CORE or inputs["status"] != "LOCAL_INPUT_BINDING_ONLY"
            or inputs["independent_review"]["decision"] != "PASS_TO_FIRST_LOCAL_METADATA_TEST"
            or inputs["first"]["exit_code"] != 0 or worker["prior"] != [CORE, INPUTS]
            or worker["state"] != "LOCAL_WORKER_AND_ASSEMBLY_TESTS_ONLY"
            or worker["summary_review"]["independent"] != "PASS_SYNTHETIC_SCOPE"
            or worker["summary_tests"]["exit"] != 0
            or worker["worker_review"]["independent"] != "PASS_TO_SYNTHETIC_INTEGRATION"
            or worker["publication_new_temp_only"]["exit"] != 0
            or visibility["worker"] != WORKER or visibility["state"] != "PASS_NEW_LOCAL_VISIBILITY_CONTRACT_ONLY"
            or visibility["independent"]["decision"] != "PASS_TO_LOCAL_TESTS"
            or visibility["synthetic_only"]["exit_code"] != 0):
        raise ValueError("sampling preparation reviews or focused tests differ")


def accepted(case):
    """Return the case identity and ordered budgets, not permission to dispatch."""
    if case not in admission.worker.inputs.TASKS:
        raise ValueError("unsupported deployed sampling case")
    _preparation()
    study, curve, patterns = admission.worker.inputs.TASKS[case]
    graph, spec = admission.study.CASES[case], admission.service.CASES[case]
    grid, n, fixed = spec["budgets"], spec["N"], spec["sentinel_count"]
    main = _read(MASK + "main_20261107_r1.json")
    independent = _read(MASK + "independent_qualification_20261107_r1.json")
    a, b = _one(main["cases"], case), _one(independent["rows"], case)
    if (main["main"] != "PASS_FIXED_ACTUAL_MASK_SAMPLING_DIAGNOSTICS_ONLY"
            or independent["independent"] != "PASS_FIXED_ACTUAL_MASK_SAMPLING_STABILITY_ONLY"
            or independent["scoped_scientific_acceptance"] is not True
            or any((r["task_id"], r["N"], r["K"], r["unique_count_sufficient_patterns"])
                   != (study, n, graph["K"], patterns) for r in (a, b))
            or a["node"] != b["node"] or a["time_rows"] != b["time_intervals"]
            or b["time_intervals"] != spec["rows"] or b["original_budgets"] != grid
            or a["unique_original_budgets"] != len(grid)):
        raise ValueError("original mask study decisions differ")

    main = _read(PARTITION + "acceptance.json")
    independent = _read(PARTITION + "independent_qualification.json")
    a, b = _one(main["partitions"], case), _one(independent["accepted_partitions"], case)
    decision = "PASS_FIXED_RANDOM_SENTINEL_PARTITIONS_ONLY"
    if (main["main"] != decision or independent["independent"] != decision
            or main["independent"] != PARTITION + "independent_qualification.json"
            or main["task_id"] != "t30932" or independent["task_id"] != "t30932"
            or main["original"] != independent["original"] or b["ranking_task"] != graph["ranking_task"]
            or (a["N"], a["unique_sentinel_ids"], a["candidate_capacity"]) != (n, fixed, n - fixed)
            or (b["N"], b["sentinels"], b["candidate_capacity"]) != (n, fixed, n - fixed)
            or a["original_budget_count"] != len(grid) or a["maximum_budget"] != grid[-1]):
        raise ValueError("fixed sentinel partition decisions differ")

    if case == "eea_l0":
        stem = CURVE + "eea_l0_20261112_r1_"
        primary = _read(stem + "main_acceptance.json")
        info = primary["identity_and_scope"]
        if primary["main"] != "PASS" or primary["case"] != case or info["fixed_partition"] != "t30932":
            raise ValueError("German curve decision differs")
    else:
        stem = CURVE + "webtris_l0_20261113_r1_"
        panel = _read("logs/sensing_stage2_tamu_webtris_terminal_acceptance_20261113_r1.json")
        primary = info = panel[case]
        if (panel["main"] != "PASS_COMPLETE_REPORTED_POINT_RESULTS_NOT_UNIVERSAL_SERVICE_SUCCESS"
                or info["independent"] != "PASS_COMPLETE_POINT_CURVE_WITH_ADVERSE"
                or info["independent_acceptance"] != stem + "independent_acceptance.json"
                or info["partition"] != "t30932"):
            raise ValueError("M25 curve decision differs")
    independent = _read(stem + "independent_acceptance.json")
    binding = independent["actual_binding"]
    if (independent["independent"] != "PASS" or independent["case"] != case
            or primary["task_id"] != curve or independent["task_id"] != curve
            or primary["node"] != independent["node"] or primary["original"] != independent["original"]
            or binding["partition_task"] != "t30932" or binding["N"] != n
            or info["fixed_sentinels"] != fixed or binding["fixed_sentinels"] != fixed
            or info["own_training_fit"] != spec["fit_task"] or binding["fit_task"] != spec["fit_task"]
            or info["budgets"] != grid or binding["expected_budgets"] != grid
            or any(r["validation_interval"] != [spec["start"], spec["stop"]]
                   or r["validation_rows"] != spec["rows"] for r in (info, binding))):
        raise ValueError("service decisions or deployed grid differ")
    return dict(case=case, study_task=study, partition_task="t30932", service_task=curve,
                budgets=grid.copy())
