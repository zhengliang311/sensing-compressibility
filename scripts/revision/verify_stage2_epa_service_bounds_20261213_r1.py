"""Independent, on-node storage checks for t46039. No daily inputs or new draws."""
from collections import Counter
from itertools import product
import json
import math
import os
from pathlib import Path
import re
import socket
import sys

import numpy as np


NAME = "stage2_epa_service_bounds_20261213_r1"
ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
BUDGETS = {"L1__full_training": (2, 4, 8, 11, 15, 23, 32, 38, 47, 53, 63),
           "L2__full_training": (6, 16, 31, 47, 62, 94, 136, 156, 204, 218, 272)}
METHODS = ("sample_lmmse", "tikhonov")
VIEWS = ("all_network", "fixed_sentinel")
FAULTS = tuple(product(("random", "leverage"), (5, 10, 20, 30)))
ARTIFACTS = {"global_replicate_ids.npy": dict(shape=[9999], dtype="int64"),
             "paired_service_estimates.npy": dict(shape=[9999, 1496], dtype="float64")}


def require(condition, label):
    if not condition:
        raise ValueError(label)


def check_original(request, complete):
    task, node = request["task_id"], request["node"]
    require(task == "t46039" and re.fullmatch(r"node00[1-6]", node)
            and type(request["original_exit_code"]) is int and request["original_exit_code"] == 0
            and request["original_exit_token_matches"] is True and request["first_copy_bytes_compared"] is True,
            "original successful exit and verified first copy required")
    expected = dict(schema=NAME, state="EPA_1496_SERVICE_BOUNDS_PUBLISHED_NOT_DEPLOYMENT",
                    scheduler_task_id=task, node=node, uid=1004, gid=1008, calendar_days=365, unit="ug/m3",
                    joint_coordinates=1496, rmse_coordinates=792, degradation_coordinates=704,
                    normal_coordinates=88, nominal_endpoint_aliases=128, frontier_rows=44,
                    accepted_input_owner_alias_counts=dict(L1=2912, L2=1002), artifacts=ARTIFACTS,
                    seed=20261109, replicates=9999, replicate_ids_complete_unique=True,
                    quarter_days=[90, 91, 92, 92], block_days=[28, 21, 21, 35],
                    critical_order_one_based=9500, one_sided_joint_upper_probability=0.95,
                    future_read=False, prediction_or_training=False, daily_statistics_recomputed=False,
                    scenario_distribution=False, minimum_resilient_budget_selected=False,
                    final_deployment_selected=False)
    require(complete == request["expected"] and all(complete[k] == v for k, v in expected.items()),
            "service family, first copy or original task differs")
    sources = complete["accepted_inputs"]["inputs"]
    require({k: r["task_id"] for k, r in sources.items()} ==
            dict(normal="t30919", l1_fault="t39084", l2_fault="t44730"), "upstream task differs")


def verify_geometry(rows, draws):
    """Use the original normal (method first) and fault (view last) publication orders."""
    require(len(rows) == 1496 and draws.shape[1] == 1496, "incomplete service axis")
    normal_cols = {key: i for i, key in enumerate((c, m, b, v) for c in BUDGETS
                   for m, b, v in product(METHODS, BUDGETS[c], VIEWS))}
    faults, normals, aliases = [], [], []
    j = 0
    for case, budgets in BUDGETS.items():
        fault_cols = {key: i for i, key in enumerate(product(budgets, METHODS, FAULTS, VIEWS))}
        for b, method, view in product(budgets, METHODS, VIEWS):
            base, nc = j, normal_cols[case, method, b, view]
            previous = {}
            for family, pct in (("normal", 0), *FAULTS):
                failed = (b * pct + 99) // 100
                role, col = "normal", nc
                if pct:
                    role = case[:2].lower() + "_fault"
                    col = fault_cols[b, method, (family, pct), view]
                    faults.append(j)
                    normals.append(base)
                alias = previous.get((family, failed))
                facts = dict(case=case, method=method, view=view, original_budget=b, family=family,
                             nominal_percent=pct, failed_count=failed, realized_fraction=failed / b,
                             nominal_replicates=99 if family == "random" else 1, normal_daily_column=nc,
                             source_role=role, source_daily_column=col, coordinate=j, normal_coordinate=base,
                             same_count_condition_alias_of=alias[0] if alias else None)
                idx = [j, 791 + len(faults)] if pct else [j]
                for k, i in enumerate(idx):
                    endpoint = "fault_minus_normal_rmse" if k else "rmse"
                    expected = dict(facts, service_coordinate=i, endpoint=endpoint,
                                    service_alias_of=alias[k] if alias else None)
                    require(all(rows[i][name] == value for name, value in expected.items()),
                            f"service axis or ownership differs: {i}")
                    if alias:
                        aliases.append((i, alias[k]))
                previous.setdefault((family, failed), idx)
                j += 1
    require((j, len(faults), len(aliases)) == (792, 704, 128), "nominal coverage differs")
    points = np.array([r["point"] for r in rows], dtype=float)
    require(np.all(np.isfinite(points)) and np.all(points[:792] >= 0), "invalid annual RMSE or difference")
    require(np.array_equal(points[792:], points[faults] - points[normals]), "signed point degradation differs")
    copied, owners = zip(*aliases)
    require(np.array_equal(points[list(copied)], points[list(owners)]), "aliased points differ")
    for start in range(0, len(draws), 256):
        block = draws[start:start + 256]
        require(not np.isinf(block).any() and not (block[:, :792] < 0).any(), "invalid stored RMSE")
        require(np.array_equal(block[:, 792:], block[:, faults] - block[:, normals], equal_nan=True),
                "paired stored degradation differs")
        require(np.array_equal(block[:, copied], block[:, owners], equal_nan=True), "aliased draws differ")
    delta = points[792:]
    return dict(positive=int((delta > 0).sum()), negative=int((delta < 0).sum()), zero=int((delta == 0).sum()),
                largest_point=float(delta.max()), largest_coordinate=int(delta.argmax()) + 792)


def _close(value, expected, label):
    if expected is None:
        require(value is None, label)
    else:
        require(value is not None and math.isclose(value, expected, rel_tol=1e-12, abs_tol=1e-14), label)


def verify_bounds(rows, draws, order):
    """Reconstruct the one-sided maximum from stored estimates, using bounded column blocks."""
    maxima = np.full(len(draws), -np.inf)
    undefined = Counter()
    valid = {}
    for start in range(0, len(rows), 64):
        block = np.ascontiguousarray(draws[:, start:start + 64].T)
        for i, sample in enumerate(block, start):
            row, reason = rows[i], None
            if row["point"] is None or not np.isfinite(sample).all():
                reason = "undefined_point_or_replicate"
            else:
                sigma = float(sample.std(ddof=1))
                if np.ptp(sample) == 0 or not math.isfinite(sigma) or sigma == 0:
                    reason = "zero_or_nonfinite_bootstrap_sd"
            require(row["undefined_reason"] == reason, f"undefined reason differs: {i}")
            if reason:
                undefined[reason] += 1
                require(row["bootstrap_sd"] is None and row["simultaneous_upper"] is None, "spurious bound")
            else:
                _close(row["bootstrap_sd"], sigma, f"stored bootstrap SD differs: {i}")
                valid[i] = sigma
                np.maximum(maxima, (row["point"] - sample) / sigma, out=maxima)
    critical = float(np.sort(maxima)[order - 1]) if valid else None
    for i, sigma in valid.items():
        _close(rows[i]["simultaneous_upper"], rows[i]["point"] + critical * sigma,
               f"one-sided upper bound differs: {i}")
    return critical, len(valid), dict(undefined)


def verify_frontier(rows, complete, table):
    """Rebuild each suffix directly over all relevant arms, including later adverse points."""
    keys = [(c, m, b) for c in BUDGETS for m, b in product(METHODS, BUDGETS[c])]
    columns = complete["frontier_columns"]
    require(len(complete["frontier"]) == len(table) == 44 and len(set(columns)) == len(columns) == 15,
            "incomplete frontier axes")
    for (case, method, b), item, compact in zip(keys, table, complete["frontier"]):
        expected = dict(case=case, method=method, budget=b)
        later = [r for r in rows if r["case"] == case and r["method"] == method and r["original_budget"] >= b]
        for name, predicate in (("normal", lambda r: r["family"] == "normal"),
                                ("rmse", lambda r: r["endpoint"] == "rmse"),
                                ("degradation", lambda r: r["endpoint"] == "fault_minus_normal_rmse")):
            suffix = [r for r in later if predicate(r)]
            current = [r for r in suffix if r["original_budget"] == b]
            expected[name + "_point"] = max(r["point"] for r in current)
            for group, field in ((current, "_upper"), (suffix, "_suffix_upper")):
                limits = [r["simultaneous_upper"] for r in group]
                expected[name + field] = None if None in limits else max(limits)
            maximum = expected[name + "_upper"]
            expected[name + "_limiting_coordinate"] = None if maximum is None else next(
                r["service_coordinate"] for r in current if r["simultaneous_upper"] == maximum)
        require(item == expected == dict(zip(columns, compact, strict=True)), "frontier or suffix differs")


def verify_values(complete, intervals, ids, draws):
    require(ids.dtype == np.int64 and np.array_equal(ids, np.arange(9999)), "replicate axis differs")
    require(draws.dtype == np.float64 and draws.shape == (9999, 1496), "estimate axis differs")
    require(intervals["future_read"] is False and intervals["unit"] == "ug/m3", "wrong interval scope")
    rows = intervals["coordinates"]
    directions = verify_geometry(rows, draws)
    critical, count, undefined = verify_bounds(rows, draws, 9500)
    _close(intervals["critical_value"], critical, "intervals critical value differs")
    _close(complete["critical_value"], critical, "first-copy critical value differs")
    require(count == complete["eligible_defined_coordinates"] and
            directions["positive"] == complete["positive_degradation_points"], "coverage or adverse count differs")
    verify_frontier(rows, complete, intervals["frontier"])
    return dict(critical_value=critical, eligible_defined_coordinates=count, undefined_reasons=undefined,
                degradation_points=directions, nominal_endpoint_aliases=128, frontier_rows=44,
                replicates=9999, joint_coordinates=1496, source_daily_inputs_read=False,
                future_read=False, resampled=False, scientific_acceptance=False)


def verify_stored(request):
    check_original(request, request["expected"])
    node = request["node"]
    require((socket.gethostname().split(".", 1)[0], os.getuid(), os.getgid()) == (node, 1004, 1008)
            and Path(sys.executable).resolve() == (ROOT.parent / "conda_envs/scomp-py310/bin/python").resolve()
            and (sys.version.split()[0], np.__version__) == ("3.10.14", "2.1.3"), "verification runtime differs")
    directory = ROOT / "data" / NAME / "two_cases"

    def checked(name, limit):
        path = directory / name
        require(0 < path.stat().st_size <= limit, "invalid service artifact size: " + name)
        return path

    complete = json.loads(checked("complete.json", 32768).read_text(encoding="utf-8"))
    check_original(request, complete)
    intervals = json.loads(checked("intervals.json", 2 * 1024**2).read_text(encoding="utf-8"))
    arrays = [np.load(checked(k, 8 * math.prod(v["shape"]) + 512), allow_pickle=False, mmap_mode="r")
              for k, v in ARTIFACTS.items()]
    return dict(verify_values(complete, intervals, *arrays), node=node, uid=1004, gid=1008, task_id=request["task_id"],
                state="EPA_1496_STORED_VERIFIED_PENDING_ACCEPTANCE")
