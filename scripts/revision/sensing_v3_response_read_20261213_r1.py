"""Extract one V3 view from its accepted small summaries, without file access.

The caller supplies the frozen response source plan and only this case's
reports. Fold construction and saving predictions precede any held-out scoring.
"""
from math import isfinite, sqrt
from typing import NamedTuple


class Source(NamedTuple):
    tasks: tuple
    n: int
    sentinels: int
    unit: str
    counts: tuple
    fit: str = ""
    partition: str = ""


VIEWS = ("all_network", "fixed_sentinel")
# Same raw-valid denominators as the accepted EPA, EEA and WebTRIS comparisons.
# Both power cases have a complete validation grid.
SOURCES = {
    "epa_88101_L1": Source(("t30797", "t30802"), 76, 13, "ug/m3", (628980, 110248)),
    "epa_88101_L2": Source(("t30798", "t30803"), 312, 40, "ug/m3", (2561885, 328882)),
    "eea_germany_L0": Source(("t30944",), 146, 15, "ug/m3", (1259446, 129892), "t30920", "t30932"),
    "webtris_m25_L0": Source(("t30945",), 743, 75, "vehicles_per_15_minute_reporting_interval",
                             (1326638, 135669), "t30921", "t30932"),
    "tamu_load_N1125": Source(("t30946",), 1125, 113, "MW",
                             (2208 * 1125, 2208 * 113), "t30922", "t30932"),
    "simbench_power_L0": Source(("t30954",), 1942, 195, "voltage_pu",
                                (3514 * 1942, 3514 * 195), "t30930", "t30949"),
}


def _expect(record, values, where):
    for key, expected in values.items():
        actual = record.get(key)
        if type(actual) is not type(expected) or actual != expected:
            raise ValueError(f"{where}: wrong or missing {key}")


def _rows(plan, case, source, file, report):
    """Check report and budget identities only. Do not scan loss branches."""
    layout = plan["layouts"][case["layout"]]
    task = file["scheduler_task_id"]
    directory = plan["data_root"] + "/" + file["remote_directory"]
    budgets = file["expected_budgets"]
    expected = dict(layout["report_requirements"], schema=layout["schema"], state=layout["state"],
                    scheduler_task_id=task, case=case["source_case"], method="sample_lmmse",
                    output=directory, expected_budgets=budgets, validation_rows=case["validation_rows"],
                    formal_inference_or_count_selection=False, uid=1004, gid=1008)
    if case["layout"] == "epa":
        # The EPA compact report has neither unit nor coverage fields. Its
        # fixed producer scores PM2.5 in ug/m3 and publishes prediction scope.
        expected.update(shard=file["shard"], validation_GMT=case["validation_GMT"], retraining=False,
                        prediction_semantics="decoder_output_before_retained_observed_truth_substitution")
    else:
        expected.update(N=source.n, unit=source.unit, sentinel_count=source.sentinels,
                        candidate_capacity=source.n - source.sentinels, time_basis=case["time_basis"],
                        fit_task=source.fit, partition_task=source.partition, training_or_ID_redraw=False,
                        five_placement_comparison=False)
        if case["layout"] == "simbench":
            expected.update({k: case[k] for k in ("validation_first_timestamp_us",
                             "validation_last_timestamp_us", "sampling_seconds")})
        else:
            expected.update(validation_interval=case["validation_interval"],
                            original_above_capacity_requests=case["original_above_capacity_requests"])
    _expect(report, expected, task)
    rows = report.get("results")
    if (not isinstance(rows, list) or any(type(r.get("budget")) is not int for r in rows)
            or [r["budget"] for r in rows] != budgets):
        raise ValueError(f"{task}: missing, duplicate or misplaced budget")
    if case["layout"] == "epa":
        for row in rows:
            path = directory + "/k%04d" % row["budget"]
            _expect(row, dict(layout["row_requirements"], prediction_shape=[8760, source.n],
                              prediction_dtype="float64", prediction_path=path + "/prediction_original.npy",
                              score_path=path + "/score.json", selected_lambda=None), task)
    return rows


def _rmse(row, source, view, epa):
    branch = "hourly" if epa else "views"
    values = row.get(branch, {}).get(view)
    if not isinstance(values, dict):
        raise ValueError(f"missing {branch} {view} at {row['budget']}")
    count = source.counts[VIEWS.index(view)]
    _expect(values, {"target_observation_count": count}, view)
    if epa:
        sites = source.n if view == "all_network" else source.sentinels
        _expect(values, {"requested_target_count": 8760 * sites}, view)
    elif values.get("prediction_coverage_given_observed_truth") != 1.0:
        raise ValueError("incomplete prediction coverage on raw-valid targets")
    sse = values.get("sum_squared_error")
    if type(sse) not in (int, float) or not isfinite(sse) or sse < 0:
        raise ValueError("missing or invalid pooled squared error")
    return sqrt(sse / count)


def extract_case(plan, case_id, reports, view, *, common_only):
    """Return ordered original-unit RMSEs. No out-of-grid or other-view labels enter."""
    matches = [s for s in plan["cases"] if s["case_id"] == case_id]
    if (case_id not in SOURCES or len(matches) != 1 or view not in VIEWS or type(common_only) is not bool
            or plan["views"] != list(VIEWS) or plan["method"] != "sample_lmmse"):
        raise ValueError("expected one frozen V3 case, method, view and grid")
    case, source = matches[0], SOURCES[case_id]
    files = case["files"]
    if (case["unit"] != source.unit or case["missing_source_budgets"]
            or tuple(f["scheduler_task_id"] for f in files) != source.tasks
            or set(reports) != set(source.tasks)):
        raise ValueError("case units or accepted source set differ")
    full, common = case["full_budgets"], case["common_indices_0based"]
    if (not full or any(type(b) is not int or not 1 <= b <= source.n - source.sentinels for b in full)
            or full != sorted(set(full)) or full != [b for f in files for b in f["expected_budgets"]]
            or len(common) != 8 or any(type(i) is not int or not 0 <= i < len(full) for i in common)
            or common != sorted(set(common))):
        raise ValueError("invalid full or common grid")
    epa = case["layout"] == "epa"
    if epa and ([f["shard"] for f in files] != ["low6", "high5"]
                or [len(f["expected_budgets"]) for f in files] != [6, 5]):
        raise ValueError("EPA original budget shard ownership differs")
    rows = [row for f in files for row in _rows(plan, case, source, f, reports[f["scheduler_task_id"]])]
    chosen = [rows[i] for i in common] if common_only else rows
    return dict(view=view, budgets=[row["budget"] for row in chosen],
                rmse=[_rmse(row, source, view, epa) for row in chosen])
