"""Join separately accepted V3 tables within a single panel, without I/O or refitting."""
from math import isfinite
from statistics import fmean

import sensing_v3_fold_handoff_20261213_r1 as route


MODELS = {"common": route.score.COMMON, "full": route.score.FULL}
SHAPES = ("predictions", "nonincreasing")
VIEWS = route.score.VIEWS
REAL = route.score.REAL
SENSITIVITY = {**REAL, **route.score.SYNTHETIC}


def _bind(family, panel, cases, first_copy, main, independent, report):
    """Original checker handoff, not a forecast, a candidate or a scheduler observation."""
    originals = report["originals"]
    decision = ("PASS_ACCEPTED_SINGLE_OPERATIONAL_HOLDOUT_ONLY" if panel == "operational"
                else "PASS_ACCEPTED_SINGLE_SENSITIVITY_HOLDOUT_ONLY")
    if panel == "with_synthetic":
        kind = "operational" if family in REAL else "synthetic"
        if (report["holdout_type"] != kind or main["panel"] != panel
                or report["schema"] != "sensing_v3_sensitivity_check_20261213_r1"
                or report["panel_merge"] is not False):
            raise ValueError("wrong sensitivity source or holdout type")
    if (main["decision"] != decision
            or independent["independent"] != "PASS" or main["checker"] != first_copy
            or main["original_inputs"] != originals or independent["panel"] != panel
            or report["panel"] != panel or report["verified_against_stored_curves"] is not True
            or report["state"] != "V3_STORED_PAIR_CHECKED_PENDING_ACCEPTANCE"
            or any(x["family"] != family for x in (main, independent, originals))
            or any(x["verified_cases"] != list(cases) or x["future_read"] is not False
                   for x in (main, independent, report))):
        raise ValueError("need separate matching single-family acceptances")
    if (first_copy["state"] != "FIRST_ORIGINAL_SMALL_COPIED_PENDING_ACCEPTANCE"
            or first_copy["original_exit_code"] != 0 or first_copy["original_exit_token_matches"] is not True
            or first_copy["first_copy_bytes_compared"] is not True or first_copy["original_bytes"] <= 0
            or first_copy["task_id"] != report["scheduler_task_id"] or first_copy["node"] != report["node"]
            or any(independent[k] != first_copy[k] for k in
                   ("task_id", "node", "original", "original_bytes", "original_exit_code"))
            or independent["prediction_task"] != originals["predict"]["task_id"]
            or independent["evaluation_task"] != originals["evaluate"]["task_id"]):
        raise ValueError("wrong checker, forecast or evaluation identity")
    return first_copy["task_id"], independent["prediction_task"], independent["evaluation_task"]


def _fold(plan, panel, family, cases, table):
    """Restore only the parts consumed by summarize_panel; no raw curves are needed."""
    if set(table["cases"]) != set(cases):
        raise ValueError("missing case or mixed holdout")
    held = {}
    for case in cases:
        item, = [p for p in plan["cases"] if p["case_id"] == case]
        grid, meta = route.predict.GRID[case], table["cases"][case]
        full = item["full_budgets"]
        if (item["holdout_family"] != family or meta["unit"] != item["unit"]
                or meta["full"] != full or len(full) != grid.full_grid_n
                or meta["common"] != [full[i] for i in item["common_indices_0based"]]
                or tuple(meta["common"]) != grid.common):
            raise ValueError("common support must be the original subset of the full grid")
        held[case] = [p["scheduler_task_id"] for p in item["files"]]

    rows = {}
    for values in table["rows"]:
        row = dict(zip(table["columns"], values, strict=True))
        key = tuple(row[k] for k in ("case", "view", "grid", "shape", "model"))
        if key in rows or not isfinite(row["E"]) or row["E"] < 0:
            raise ValueError("duplicate or invalid metric")
        rows[key] = row
    expected = {(k,v,g,s,m) for k in cases for v in VIEWS for g in MODELS
                for s in SHAPES for m in MODELS[g]}
    if rows.keys() != expected:
        raise ValueError("missing or foreign metric")

    pair = dict(panel=panel, holdout_family=family, held_tasks=held, views={})
    for v in VIEWS:
        cells = {k: {} for k in cases}
        paired = {}
        for g, models in MODELS.items():
            paired[g] = {}
            for k in cases:
                cells[k][g] = {}
            for s in SHAPES:
                for k in cases:
                    metrics = {m: rows[k,v,g,s,m] for m in models}
                    for m, row in metrics.items():
                        delta = None if m == "S" else row["E"] - metrics["S"]["E"]
                        if delta != row["paired_minus_S"]:
                            raise ValueError("wrong reference minus S")
                    cells[k][g][s] = dict(metrics=metrics)
                paired[g][s] = {m:fmean(rows[k,v,g,s,m]["paired_minus_S"] for k in cases)
                                for m in models if m != "S"}
        if paired != table["family_reference_minus_S"][v]:
            raise ValueError("wrong family pairing or case weights")
        pair["views"][v] = dict(panel=panel, holdout_family=family, view=v,
                                cases=cells, paired=paired)
    return pair


def join(plan, records, *, panel="operational"):
    """Caller binds each first_copy, main, independent and report to its original files.

    Operational: 64 common coordinates within 100 full. Sensitivity: 96 within 154.
    The 128 or 192 model error rows are not samples. Only the former panel screens S.
    """
    expected = {"operational":REAL, "with_synthetic":SENSITIVITY}[panel]
    records = list(records)
    families = [r["report"]["holdout_family"] for r in records]
    if len(families) != len(expected) or set(families) != set(expected) or plan["method"] != "sample_lmmse":
        raise ValueError("need exactly one fold for every family in " + panel)
    pairs, identities = [], {}
    for family, record in zip(families, records):
        cases = expected[family]
        ids = _bind(family, panel, cases, **record)
        identities[family] = dict(zip(("checker","predict","evaluate"), ids))
        report = record["report"]
        coordinates = (16*len(cases), 2*sum(route.predict.GRID[k].full_grid_n for k in cases),
                       32*len(cases))
        if (report["common_coordinates"],report["full_coordinates"],report["checked_metric_sets"]) != coordinates:
            raise ValueError("wrong view or metric coverage")
        pairs.append(_fold(plan, panel, family, cases, report["table"]))
    if len({task for row in identities.values() for task in row.values()}) != 3*len(expected):
        raise ValueError("overlapping task identities")
    result = route.summarize_panel(pairs, panel)
    result.update(identities=identities, common_subset_of_full=True)
    for key in ("common_coordinates","full_coordinates","checked_metric_sets"):
        result[key] = sum(r["report"][key] for r in records)
    return result
