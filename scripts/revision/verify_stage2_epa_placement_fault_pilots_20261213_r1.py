"""Read-only, on-node verification of one stored EPA location/outage pilot.

The caller supplies the original exit and first-copy metadata to verify_stored().
No prediction, service decision, resampling or task management is performed.
"""
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import socket
import sys
from types import SimpleNamespace

import numpy as np


NAME = "stage2_epa_placement_fault_pilots_20261213_r1"
ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
CASES = ("L1__full_training", "L2__full_training")
VIEWS = ("all_network", "fixed_sentinel")
DAY = np.arange(1640995200000000, 1672531200000000, 86400000000, dtype=np.int64)
LOSSES = ("model_sse", "matched_reference_sse")
DIFFS = ("position_delta_sse", "degradation_delta_sse")
TABLES = ("owner_records", "columns", "pairs", "contrasts")


def _require(ok, label):
    if not ok:
        raise ValueError(label)


def _json(path, limit=32768):
    _require(0 < path.stat().st_size <= limit, "invalid JSON size: " + path.name)
    return json.loads(path.read_text(encoding="utf-8"))


def _daily(directory, report, width, paired=None):
    """Read the published six arrays or only the three required reference arrays."""
    shapes = dict(day_start_us=(365,), valid_count=(365, width), model_sse=(365, width))
    if paired is not None:
        shapes["matched_reference_sse"] = (365, width)
        shapes.update({key: (365, paired) for key in DIFFS})
        _require(set(report["artifacts"]) == {f"{key}.npy" for key in shapes}, "published array set differs")
    arrays = {}
    for key, shape in shapes.items():
        path = directory / (key + ".npy")
        dtype = "int64" if key in ("day_start_us", "valid_count") else "float64"
        _require(report["artifacts"][path.name] == dict(shape=list(shape), dtype=dtype)
                 and 0 < path.stat().st_size <= math.prod(shape) * 8 + 512, "array declaration: " + key)
        a = np.load(path, mmap_mode="r", allow_pickle=False)
        _require(a.shape == shape and str(a.dtype) == dtype, "array axes: " + key)
        arrays[key] = a
    _require(np.array_equal(arrays["day_start_us"], DAY), "2022 GMT calendar differs")
    return arrays


def _one(rows, label):
    matches = list(rows)
    _require(len(matches) == 1, "expected one " + label)
    return matches[0]


def reconstruct(spec, case, orders, plan, normal_ledger, control_ledger, control_cols, primary_cols):
    """Recover pair keys from the original orders and plan, independently of the worker ledger."""
    cfg, method = spec["cases"][case], spec["method"]
    k = cfg["budget"]
    ids, primary = plan["physical_ids"], orders[spec["primary"]]
    source = cfg["primary_fault"]
    normal, controls = {}, {}
    for view in VIEWS:
        row = _one((r for r in normal_ledger if r[:4] == [case, method, k, view]), "normal primary")
        _require(row[4] == "available", "unavailable primary")
        normal[view] = row[5]
    for arm in cfg["controls"]:
        key = f"{case}/{arm}/k{k}"
        row = _one((r for r in control_ledger if r["coordinate_key"] == key), "normal control")
        _require((row["owner_key"], row["status"], row["selected_rows"]) == (key, "computed", orders[arm][:k]),
                 "normal retained rows differ")
        controls[arm] = {}
        for view in VIEWS:
            i = _one((i for i, col in enumerate(control_cols) if (col["coordinate_key"], col["view"]) == (key, view)),
                     "control column")
            _require(i == row["daily_columns"][view], "normal control column")
            controls[arm][view] = i
    index, owners, pairs = {}, [], []
    for priority in spec["priorities"]:
        ranking = plan["full_candidate_priorities"][priority]
        _require(sorted(ranking) == sorted(primary), "fault priority axis")
        for pct, count in zip(spec["nominal_percent"], cfg["failed_counts"], strict=True):
            _require(count == (k * pct + 99) // 100, "failure rounding")
            suffix = f"k{k:04d}/{priority}/p{pct}/{method}"
            row = _one((r for r in plan["ledger"] if r["coordinate_key"] == f"{case}/{suffix}"), "fault plan row")
            original = plan["owners"][row["owner_key"]]
            failed = [i for i in ranking if i in primary[:k]][:count]
            _require((row["failed_count"], row["weight_numerator"], row["weight_denominator"]) ==
                     (count, 1, 99 if priority == "random00" else 1)
                     and (original["case"], original["method"], original["original_budget"]) == (case, method, k)
                     and original[source["owner_field"]] == source["owner_group"]
                     and original["source_directory"] == spec["data_root"] + "/" + source["directory"]
                     and original["failed_physical_ids"] == sorted(ids[i] for i in failed), "primary fault provenance")
            cols = {}
            for view in VIEWS:
                i = _one((i for i, col in enumerate(primary_cols)
                          if col["owner_key"] == row["owner_key"] and col["view"] == view), "primary fault column")
                col = primary_cols[i]
                _require((col["column"], col["case"], col["method"], col["original_budget"], col["normal_daily_column"])
                         == (i, case, method, k, normal[view]), "original primary fault to normal column")
                cols[view] = i
            for arm in cfg["controls"]:
                key = f"{case}/{arm}/{suffix}"
                selected = orders[arm][:k]
                failed = [i for i in ranking if i in selected][:count]
                identity = (frozenset(ids[i] for i in selected), frozenset(ids[i] for i in failed))
                if identity not in index:
                    index[identity] = key
                    owners.append(dict(owner_key=key, selected_rows=selected, failed_rows=failed,
                                       survivors=[i for i in selected if i not in failed]))
                pairs.append(dict(control_key=key, control_fault_owner=index[identity], control_normal=controls[arm],
                                  primary_normal=normal, primary_fault=cols, primary_fault_owner=row["owner_key"],
                                  priority=priority, nominal_percent=pct, failed_count=count, original_budget=k))
    _require(len(pairs) == cfg["nominal_new_controls"], "incomplete nominal coverage")
    return owners, pairs


def _close(actual, expected, label):
    _require(math.isfinite(actual) and math.isfinite(expected)
             and math.isclose(actual, expected, rel_tol=1e-12, abs_tol=1e-8), "pooled statistic differs: " + label)


def verify_values(cfg, owners, pairs, arrays, tables, refs):
    _require(tables["pairs"] == pairs, "four-cell reference or alias differs")
    _require(len(tables["owner_records"]) == len(owners) and len(tables["columns"]) == 2 * len(owners)
             and len(tables["contrasts"]) == 2 * len(pairs), "stored coverage differs")
    limits = {"maximum_normalized_backward_error": 1e-10, "maximum_conservative_forward_error_bound": 1e-4}
    maxima = {key: 0.0 for key in limits}
    owner_start = {}
    for idx, (owner, record) in enumerate(zip(owners, tables["owner_records"])):
        start = idx * 2
        owner_start[owner["owner_key"]] = start
        _require(all(record[key] == val for key, val in owner.items()) and record["daily_columns"] == [start, start+1],
                 "stored owner, failed rows or survivors differ")
        diag = record["diagnostics"]
        _require(diag["fixed_time_block_rows"] == 256 and diag["original_fit_reused"] is True
                 and diag["original_primary_binding_mutated"] is False, "sample fit reuse differs")
        for key, limit in limits.items():
            _require(0 <= diag[key] <= limit, "numerical limit exceeded: " + key)
            maxima[key] = max(maxima[key], diag[key])
        for j, view in enumerate(VIEWS):
            col = start + j
            _require(tables["columns"][col] == dict(column=col, owner_key=owner["owner_key"], view=view),
                     "stored view or column differs")
            n = arrays["valid_count"][:, col]
            total = record["totals"][view]
            _require(np.all(n >= 0) and int(n.sum()) == cfg["valid_counts"][j] == total["valid_count"],
                     "annual count differs")
            for key in LOSSES:
                loss = arrays[key][:, col]
                _require(np.all(loss >= 0) and np.all(loss[n == 0] == 0), "invalid daily " + key)
                _close(float(loss.sum()), total[key], key)

    signs = {name: dict(positive=0, negative=0, zero=0) for name in ("position_gain", "degradation_difference")}
    for i, pair in enumerate(pairs):
        for j, view in enumerate(VIEWS):
            col = owner_start[pair["control_fault_owner"]] + j
            q = i * 2 + j
            record = tables["contrasts"][q]
            count = arrays["valid_count"][:, col]
            n = int(count.sum())
            _require((record["column"], record["control_key"], record["view"], record["control_fault_column"],
                      record["valid_count"]) == (q, pair["control_key"], view, col, n), "stored contrast axis")
            cells = {"control_fault": arrays["model_sse"][:, col]}
            for cell, role in (("primary_fault", "primary_fault"), ("control_normal", "normal_controls"),
                               ("primary_normal", "normal_primary")):
                ref, k = refs[role], pair[cell][view]
                _require(type(k) is int and 0 <= k < ref["model_sse"].shape[1]
                         and np.array_equal(ref["valid_count"][:, k], count), "daily count differs: " + cell)
                cells[cell] = ref["model_sse"][:, k]
                _require(np.all(cells[cell] >= 0) and np.all(cells[cell][count == 0] == 0), "invalid reference SSE")
            pos = cells["control_fault"] - cells["primary_fault"]
            deg = pos - (cells["control_normal"] - cells["primary_normal"])
            for field, expected in zip(DIFFS, (pos, deg)):
                _require(np.array_equal(arrays[field][:, q], expected), "daily four-cell difference: " + field)
            mse = {key: float(val.sum()) / n for key, val in cells.items()}
            rmse = {key: math.sqrt(val) for key, val in mse.items()}
            for cell in mse:
                _close(record["mse"][cell], mse[cell], cell + " MSE")
                _close(record["rmse"][cell], rmse[cell], cell + " RMSE")
            for arm in ("control", "primary"):
                f, base = arm + "_fault", arm + "_normal"
                _close(record[arm + "_fault_increment"], mse[f] - mse[base], arm + " MSE increment")
                _close(record[arm + "_rmse_increment"], rmse[f] - rmse[base], arm + " RMSE increment")
            for name, delta in (("position_gain", pos), ("degradation_difference", deg)):
                point = float(delta.sum()) / n
                _close(record[name], point, name)
                signs[name]["positive" if point > 0 else "negative" if point < 0 else "zero"] += 1
    return dict(computed_owner_coordinates=len(owners), nominal_conditions=len(pairs),
                aliases=len(pairs)-len(owners), paired_columns=2*len(pairs), calendar_days=len(DAY),
                valid_counts=cfg["valid_counts"], diagnostic_maxima=maxima, nominal_point_directions=signs)


def check_original(request, complete):
    case, task, node = request["case"], request["task_id"], request["node"]
    _require(case in CASES and re.fullmatch(r"t\d+", task) and re.fullmatch(r"node00[1-6]", node)
             and type(request["original_exit_code"]) is int and request["original_exit_code"] == 0
             and request["original_exit_token_matches"] is True and request["first_copy_bytes_compared"] is True,
             "original successful exit and verified first copy required")
    _require(complete == request["expected"] and complete["schema"] == NAME
             and complete["state"] == "PLACEMENT_FAULT_PILOT_DAILY_PUBLISHED_PENDING_STORED_ACCEPTANCE"
             and (complete["case"], complete["scheduler_task_id"], complete["node"], complete["uid"], complete["gid"])
             == (case, task, node, 1004, 1008) and complete["output"] == (ROOT / "data" / NAME / case).as_posix()
             and all(complete[field] is False for field in ("future_read", "inference_or_selection", "scientific_acceptance")),
             "original task identity or first-copy report differs")


def verify_stored(request):
    """Run on the original node only, after the caller obtains the verified small first copy."""
    case, node = request["case"], request["node"]
    check_original(request, request["expected"])
    _require((socket.gethostname().split(".", 1)[0], os.getuid(), os.getgid()) == (node, 1004, 1008)
             and Path(sys.executable).resolve() == (ROOT.parent / "conda_envs/scomp-py310/bin/python").resolve()
             and (sys.version.split()[0], np.__version__) == ("3.10.14", "2.1.3"), "verification node or runtime differs")
    directory = ROOT / "data" / NAME / case
    complete = _json(directory / "complete.json")
    check_original(request, complete)
    snapshot = ROOT / "code_snapshots" / NAME
    source = importlib.util.spec_from_file_location(NAME, snapshot / (NAME + ".py"))
    worker = importlib.util.module_from_spec(source)
    source.loader.exec_module(worker)
    spec = _json(snapshot / (NAME + ".json"), 65536)
    worker.validate_spec(spec)
    cfg, bindings = spec["cases"][case], worker._references(case, spec)
    expected = dict(method=spec["method"], original_budget=cfg["budget"], controls=cfg["controls"],
                    priorities=spec["priorities"], nominal_percent=spec["nominal_percent"],
                    failed_counts=cfg["failed_counts"], realized_fractions=[n / cfg["budget"] for n in cfg["failed_counts"]],
                    views=list(VIEWS), valid_counts=cfg["valid_counts"], calendar_days=365,
                    source_tasks={role: info["task"] for role, info in bindings.items()},
                    runtime=dict(python="3.10.14", numpy="2.1.3", scipy="1.13.1"))
    _require(all(complete[key] == v for key, v in expected.items()), "pilot or upstream source identity")
    locations = {role: ROOT / "data" / info["directory"] for role, info in bindings.items()}
    reports = {role: _json(path / "complete.json") for role, path in locations.items()}
    worker._bind_sources(case, spec, reports)
    plan = _json(locations["priority_plan"] / "owner_plan.json", 16777216)
    ids, ranking, sentinels = plan["physical_ids"], plan["complete_training_ranking"], plan["fixed_sentinel_rows"]
    _require(plan["case"] == case and plan["future_read"] is False and len(set(ids)) == len(ids) == cfg["N"]
             and sorted(ranking) == list(range(cfg["N"])) and ranking[cfg["K"]:] == sentinels,
             "original partition or physical station axis")
    placement = worker._module(worker.source_modules()["placement"])
    axis = SimpleNamespace(physical_ids=np.asarray(ids), complete_ranking=np.asarray(ranking),
                           sentinel_rows=np.asarray(sentinels))
    orders = placement.bind_orders(case, reports["placement"],
                                   _json(locations["placement"] / "placement_orders.json", 524288), axis)
    owners, pairs = reconstruct(spec, case, orders, plan, reports["normal_primary"]["ledger_rows"],
                                _json(locations["normal_controls"] / "ledger.json", 1048576),
                                _json(locations["normal_controls"] / "columns.json", 1048576),
                                _json(locations["primary_fault"] / "columns.json", 1048576))
    _require((complete["computed_owner_coordinates"], complete["nominal_conditions"], complete["aliases"],
              complete["daily_columns"], complete["paired_columns"])
             == (len(owners), len(pairs), len(pairs)-len(owners), 2*len(owners), 2*len(pairs))
             and complete["json_outputs"] == [key + ".json" for key in TABLES], "pilot publication coverage")
    refs = {role: _daily(locations[role], reports[role], width)
            for role, width in worker._widths(case, spec).items()}
    arrays = _daily(directory, complete, 2*len(owners), 2*len(pairs))
    tables = {key: _json(directory / (key + ".json"), 262144) for key in TABLES}
    result = verify_values(cfg, owners, pairs, arrays, tables, refs)
    return dict(result, state="PLACEMENT_FAULT_PILOT_STORED_VERIFIED_PENDING_ACCEPTANCE",
                task_id=request["task_id"], case=case, node=node, uid=1004, gid=1008, budget=cfg["budget"],
                prediction_recomputed=False, future_read=False, scientific_acceptance=False)
