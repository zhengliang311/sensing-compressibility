"""Bind one SimBench degree control to the original sample-LMMSE service.

The caller checks both decisions for t46059 and t30954 before use. On the
node use the original service.load_math() and load_case(), then the shared
predict_coordinate/score_coordinate on the returned control only. Open truth
through service.scoring_truth after prediction. No fit, scoring or I/O here.
"""
from copy import copy
from pathlib import PurePosixPath

import numpy as np


ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SERVICE = "stage2_simbench_l0_retained_service_20261114_r1"
PLACEMENT = "stage2_simbench_l0_placement_worker_20261213_r1"
CASE = "simbench_l0"
PRIMARY, DEGREE = "multilayer_informed_primary", "physical_degree"
N, K, CANDIDATES, TEST, ROWS = 1942, 81, 1747, 195, 3514
BUDGETS = [39,41,61,81,97,101,122,162,194,243,291,324,388,583,971,1359]
VIEWS = ("all_network", "fixed_sentinel")
SERVICE_SOURCE = ROOT/"code_snapshots"/SERVICE/(SERVICE+".py")


def source_inputs(service):
    """Extend the original declarations without reading old predictions or site scores."""
    if (service.NAME, service.ROOT, service.CASE, service.BUDGETS) != (SERVICE, ROOT, CASE, BUDGETS):
        raise ValueError("original SimBench service required")
    files = service.source_inputs(CASE)
    base = ROOT/"data"/PLACEMENT/CASE
    files.update(
        simbench_source=dict(path=str(SERVICE_SOURCE), read_phase="source", max_bytes=16275, existing_observed_size=16275),
        placement_complete=dict(path=str(base/"complete.json"), read_phase="metadata", max_bytes=32768, existing_observed_size=6337),
        placement_orders=dict(path=str(base/"placement_orders.json"), read_phase="accepted_fixed_partition", max_bytes=256*1024),
        primary_complete=dict(path=str(ROOT/"data"/SERVICE/CASE/"complete.json"),
                              read_phase="metadata", max_bytes=32768, existing_observed_size=26558))
    return files


def bind_degree(loaded, complete, record):
    """Return a separate service context and the 16 degree prefixes with exact-set reuse."""
    b = loaded.binding
    rank, ids, sentinels = b.complete_ranking, b.physical_ids, b.sentinel_rows
    candidates = rank[:CANDIDATES].tolist()
    if ((b.case, b.spec["fit_task"], b.spec["partition_task"], b.spec["unit"], b.spec["budgets"]) !=
            (CASE, "t30930", "t30949", "voltage_pu", BUDGETS)
            or len(ids) != N or not np.array_equal(np.sort(rank), np.arange(N))
            or not np.array_equal(np.sort(rank[CANDIDATES:]), sentinels)
            or loaded.mask.shape != (ROWS,N) or loaded.mask.dtype != np.bool_ or not loaded.mask.all()):
        raise ValueError("original all-finite service or training partition differs")
    fixed = dict(schema=PLACEMENT, case=CASE, scheduler_task_id="t46059", node="node001",
                 partition_task="t30949", budgets=BUDGETS, primary_order_recomputed=False,
                 validation_or_future_read=False)
    qr = complete["physical_only_QR"]
    if (any(item.get(key) != value for item in (complete,record) for key,value in fixed.items())
            or complete["state"] != "SIMBENCH_L0_TRAINING_PLACEMENTS_PUBLISHED_PENDING_ACCEPTANCE"
            or (complete["N"], complete["K"], complete["candidate_count"], complete["sentinel_count"]) !=
               (N, K, CANDIDATES, TEST)
            or complete["output"] != str(ROOT/"data"/PLACEMENT/CASE)
            or complete["degree"] != "unweighted_full_affinity_degree_descending_then_original_row_ascending"
            or complete["order_names"] != [PRIMARY, DEGREE] or complete["physical_qr_available"] is not False
            or qr["fixed_K"] != K or qr["state"] != "HOLD_K_CUTS_COMPLETE_EIGENSPACE"
            or qr["complete_block_ends"][0] != 204 or record["physical_only_QR"] != qr
            or record["held"] != complete["held"] or record["held"]["physical_only_QR"] != qr["state"]):
        raise ValueError("t46059 placement identity or held physical QR differs")
    orders = record["orders"]
    if (record["physical_node_ids"] != ids.tolist() or record["candidate_rows"] != candidates
            or record["fixed_sentinel_rows"] != sentinels.tolist() or set(orders) != {PRIMARY,DEGREE}
            or orders[PRIMARY] != candidates or any(type(i) is not int for i in orders[DEGREE])
            or sorted(orders[DEGREE]) != sorted(candidates)):
        raise ValueError("physical order, primary prefix or sentinel population differs")

    # Both original prediction and scoring consume complete_ranking. Keep the
    # original sentinel tail order (not its sorted storage order) for diagnostics.
    control = copy(loaded)
    control.binding = copy(b)
    control.binding.spec = dict(b.spec, placement=DEGREE)
    for key in ("output", "complete"):
        control.binding.spec.pop(key, None)
    control.binding.complete_ranking = np.concatenate((np.asarray(orders[DEGREE], dtype=np.int64),
                                                     rank[CANDIDATES:]))
    ledger = []
    for k in BUDGETS:
        selected = orders[DEGREE][:k]
        alias = set(selected) == set(candidates[:k])
        ledger.append(dict(budget=k, selected_rows=selected, selected_physical_ids=ids[selected].tolist(),
                           status="exact_set_alias" if alias else "new_degree",
                           owner=PRIMARY if alias else DEGREE))
    return control, ledger


def check_views(views, k):
    """Shared by the saved primary and new per-budget scores; dynamic is secondary."""
    counts = dict(all_network=N*ROWS, fixed_sentinel=TEST*ROWS, dynamic_unretained=(N-k)*ROWS)
    if k not in BUDGETS or set(views) != set(counts):
        raise ValueError("wrong original budget or views")
    for name, count in counts.items():
        row = views[name]
        if (row["target_observation_count"] != count or row["prediction_coverage_given_observed_truth"] != 1
                or row["zero_observation_node_count"] != 0
                or not all(np.isfinite(row[key]) and row[key] >= 0 for key in
                           ("sum_squared_error", "matched_reference_sum_squared_error"))):
            raise ValueError("incomplete original-unit score: "+name)


def bind_primary(report):
    """Reuse pooled t30954 points only. No time-block estimates can be inferred here."""
    expected = dict(schema=SERVICE, state="SIMBENCH_FIXED_RANKING_VALIDATION_SERVICE_PUBLISHED_NOT_SELECTION",
                    case=CASE, scheduler_task_id="t30954", node="node002", fit_task="t30930", partition_task="t30949",
                    method="sample_lmmse", placement="accepted_stage1_ranking_excluding_fixed_sentinels",
                    expected_budgets=BUDGETS, candidate_capacity=CANDIDATES, sentinel_count=TEST,
                    N=N, validation_rows=ROWS, unit="voltage_pu", sampling_seconds=900,
                    validation_first_timestamp_us=1470580200000000, validation_last_timestamp_us=1473741900000000,
                    time_basis="original_simulated_calendar_no_timezone_conversion",
                    output=str(ROOT/"data"/SERVICE/CASE), raw_valid_truth_only=True,
                    all_finite_mask_from_original_boundary_semantics=True, same_information_reference=True,
                    training_or_ID_redraw=False, future_read=False)
    if (any(report.get(key) != value for key,value in expected.items())
            or [r["budget"] for r in report["results"]] != BUDGETS):
        raise ValueError("original t30954 primary point curve differs")
    points = {}
    for row in report["results"]:
        k = row["budget"]
        check_views(row["views"], k)
        points[k] = row["views"]
    return points


def check_degree_score(control, entry, selected_ids, score):
    """Bind an actual new degree prediction/score pair, not an exact-set alias."""
    b = control.binding
    k = entry["budget"]
    if (entry["owner"] != DEGREE or entry["selected_rows"] != b.complete_ranking[:k].tolist()
            or not np.array_equal(selected_ids, entry["selected_physical_ids"])
            or score["selected_physical_ids"] != selected_ids.tolist()
            or score["fixed_sentinel_physical_ids"] != b.physical_ids[b.sentinel_rows].tolist()
            or (score["case"], score["budget"], score["unit"]) != (CASE, k, "voltage_pu")):
        raise ValueError("degree prediction, score or sentinel IDs differ")
    check_views(score["views"], k)
    if ([site["physical_id"] for site in score["sites"]] != b.physical_ids.tolist()
            or any(site["observed_count"] != ROWS for site in score["sites"])):
        raise ValueError("per-bus axis or coverage differs")
