"""Check one stored EPA owner range in memory, without refitting or predicting.

The caller binds the task/exit, worker.expected, accepted map and original
2022 GMT target counts. The shard's own counts cannot serve as that reference.
"""
import math

import numpy as np


VIEWS = ("all_network", "fixed_sentinel")
DAY = np.arange(1640995200000000, 1672531200000000, 86400000000, dtype=np.int64)
LOSSES = ("model_sse", "matched_reference_sse")
TABLES = ("owner_records", "columns", "references")
LIMITS = {"maximum_normalized_backward_error": 1e-10,
          "maximum_conservative_forward_error_bound": 1e-4}


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _range(request, mapping, report):
    m = request["map_report"]
    budget, lo, hi = (request[k] for k in ("budget", "start", "stop"))
    pool = mapping["new_by_budget"][str(budget)]
    row, = [r for r in m["by_budget"] if r["budget"] == budget]
    _require(report["case"] == mapping["case"] == m["case"]
             and report["map_task_id"] == m["scheduler_task_id"]
             and report["pilot_task_id"] == m["pilot_task_id"] == mapping["pilot_task"]
             and report["verification_task_id"] == m["verification_task_id"]
             and report["source_tasks"] == mapping["pilot_source_tasks"]
             and report["method"] == mapping["method"] == m["method"] == "sample_lmmse"
             and report["views"] == mapping["views"] == m["views"] == list(VIEWS)
             and all(x["future_read"] is False for x in (report, mapping, m))
             and m["nominal_weights_exact"] is True, "map lineage differs")
    _require((report["budget"], report["start"], report["stop"]) == (budget, lo, hi)
             and report["shard"] == f"k{budget:04d}_{lo:04d}_{hi:04d}"
             and budget in m["budgets"][:-1] and 0 <= lo < hi <= len(pool)
             and len(set(pool)) == len(pool) == row["new_owners"]
             and (report["computed_owner_coordinates"], report["daily_columns"], report["calendar_days"])
             == (hi-lo, 2*(hi-lo), 365), "different owner range")
    return pool[lo:hi]


def _references(mapping, report, keys, stored):
    # Filter in original ledger order, including aliases outside an owner's
    # first priority or rate. Never use a set of surviving IDs as the join key.
    pool = set(keys)
    expected = [dict(ledger_row=i, **r) for i, r in enumerate(mapping["ledger"])
                if r["control_fault_owner"] in pool]
    _require(stored == expected, "missing or changed nominal reference")
    direct = set()
    directed = 0
    k = report["budget"]
    for r in expected:
        owner = r["control_fault_owner"]
        if r["control_key"] == owner:
            direct.add(owner)
        leverage = r["priority"] == "leverage"
        directed += int(leverage)
        pct = r["nominal_percent"]
        count = (k*pct + 99)//100
        _require(r["original_budget"] == k and r["full_set_alias"] is False
                 and pct in (5, 10, 20, 30) and r["failed_count"] == count
                 and len(mapping["owners"][owner]["failed_rows"]) == count
                 and (leverage or r["priority"] in RANDOM)
                 and (r["weight_numerator"], r["weight_denominator"]) == (1, 1 if leverage else 99),
                 "reference budget, failure count or weight differs")
    _require(direct == pool and len({r["control_key"] for r in expected}) == len(expected),
             "missing direct owner or duplicate control")
    counts = dict(nominal_reference_rows=len(expected), random_reference_rows=len(expected)-directed,
                  leverage_reference_rows=directed, alias_rows=len(expected)-len(keys))
    _require(all(report[k] == n for k, n in counts.items()), "reference totals differ")
    return counts


RANDOM = frozenset(f"random{i:02d}" for i in range(99))


def verify_values(request, mapping, report, arrays, tables, expected_counts):
    """expected_counts: independent int64 (365, 2), all network then fixed sentinel."""
    keys = _range(request, mapping, report)
    width = 2*len(keys)
    _require(set(tables) == set(TABLES) and report["json_outputs"] == [k+".json" for k in TABLES]
             and len(tables["owner_records"]) == len(keys) and len(tables["columns"]) == width,
             "stored table coverage differs")
    refs = _references(mapping, report, keys, tables["references"])
    fields = {"day_start_us": ((365,), "int64"), "valid_count": ((365, width), "int64"),
              **{name: ((365, width), "float64") for name in LOSSES}}
    _require(set(arrays) == set(fields) and report["artifacts"] == {
        name+".npy": dict(shape=list(shape), dtype=dtype) for name, (shape, dtype) in fields.items()
    }, "array declarations differ")
    for name, (shape, dtype) in fields.items():
        a = arrays[name]
        _require(a.shape == shape and a.dtype == np.dtype(dtype), "array axes: "+name)
    _require(np.array_equal(arrays["day_start_us"], DAY), "2022 GMT calendar differs")
    _require(expected_counts.shape == (365, 2) and expected_counts.dtype == np.int64
             and np.all(expected_counts >= 0) and np.all(expected_counts[:, 1] <= expected_counts[:, 0])
             and expected_counts.sum(axis=0).tolist() == report["valid_counts"], "target counts differ")

    maxima = dict.fromkeys(LIMITS, 0.)
    for i, key in enumerate(keys):
        row, owner = tables["owner_records"][i], mapping["owners"][key]
        cols = [2*i, 2*i+1]
        _require((owner["source"], owner["owner_key"], owner["original_budget"])
                 == ("new", key, report["budget"]) and all(row[k] == v for k, v in owner.items())
                 and row["daily_columns"] == cols, "owner, failed rows or survivors differ")
        diag = row["diagnostics"]
        _require(diag["fixed_time_block_rows"] == 256 and diag["original_fit_reused"] is True
                 and diag["original_primary_binding_mutated"] is False, "original fit reuse differs")
        for field, limit in LIMITS.items():
            _require(0 <= diag[field] <= limit, "numerical limit: "+field)
            maxima[field] = max(maxima[field], diag[field])
        for j, view in enumerate(VIEWS):
            col = cols[j]
            _require(tables["columns"][col] == dict(column=col, owner_key=key, view=view),
                     "stored view or column differs")
            n = arrays["valid_count"][:, col]
            total = row["totals"][view]
            _require(np.array_equal(n, expected_counts[:, j])
                     and total["valid_count"] == report["valid_counts"][j], "daily or annual count differs")
            for name in LOSSES:
                x = arrays[name][:, col]
                _require(np.isfinite(x).all() and np.all(x >= 0) and np.all(x[n == 0] == 0)
                         and math.isfinite(total[name]) and total[name] >= 0
                         and math.isclose(float(x.sum()), total[name], rel_tol=1e-12, abs_tol=1e-8),
                         "daily or pooled "+name+" differs")
    _require(maxima == report["diagnostic_maxima"], "diagnostic maxima differ")
    return dict(case=report["case"], shard=report["shard"], map_task_id=report["map_task_id"],
                task_id=report["scheduler_task_id"], computed_owner_coordinates=len(keys),
                daily_columns=width, calendar_days=365, valid_counts=report["valid_counts"],
                diagnostic_maxima=maxima, **refs, prediction_recomputed=False, future_read=False,
                scientific_acceptance=False)
