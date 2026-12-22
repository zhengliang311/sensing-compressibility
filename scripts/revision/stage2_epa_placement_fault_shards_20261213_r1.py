"""EPA: compute new deterministic placement owners only, one original budget per shard.

The node caller supplies a reviewed case map, the original validation binding and
installed pilot dependencies. Nominal 99-draw weights belong to the later join,
never to the number of stored columns. No fit, disk I/O or submission here.
"""
import numpy as np


VIEWS = ("all_network", "fixed_sentinel")


def partition(mapping, limits):
    """Use measured owner limits per budget. Empty and entirely reused budgets have no task."""
    work = mapping["new_by_budget"]
    if set(limits) != {k for k, keys in work.items() if keys}:
        raise ValueError("provide one measured capacity per nonempty budget")
    shards, assigned = [], set()
    for k, keys in work.items():
        if not keys:
            continue
        n = limits[k]
        if type(n) is not int or n < 1:
            raise ValueError("positive owner capacity required")
        for start in range(0, len(keys), n):
            stop = min(start+n, len(keys))
            piece = dict(case=mapping["case"], budget=int(k), start=start, stop=stop,
                         shard=f"k{int(k):04d}_{start:04d}_{stop:04d}", keys=keys[start:stop])
            _owners(mapping, piece)
            if assigned.intersection(piece["keys"]):
                raise ValueError("duplicate owner assignment")
            assigned.update(piece["keys"])
            shards.append(piece)
    pending = {key for key,val in mapping["owners"].items() if val["source"] == "new"}
    referenced = {r["control_fault_owner"] for r in mapping["ledger"]}
    if assigned != pending or not pending <= referenced or not referenced <= mapping["owners"].keys():
        raise ValueError("missing or unreferenced control owner")
    return shards


def _owners(mapping, piece):
    k, start, stop, keys = (piece[x] for x in ("budget", "start", "stop", "keys"))
    pool = mapping["new_by_budget"][str(k)]
    if (mapping["case"] != piece["case"] or mapping["method"] != "sample_lmmse"
            or tuple(mapping["views"]) != VIEWS or mapping["future_read"] is not False
            or piece["shard"] != f"k{k:04d}_{start:04d}_{stop:04d}"
            or not 0 <= start < stop <= len(pool) or keys != pool[start:stop] or len(set(keys)) != stop-start):
        raise ValueError("case or original work range differs")
    rows = []
    for key in keys:
        row = mapping["owners"][key]
        if (row["source"], row["owner_key"], row["original_budget"]) != ("new", key, k):
            raise ValueError("only new control owners can run")
        selected, failed = row["selected_rows"], set(row["failed_rows"])
        if (len(set(selected)) != k or len(selected) != k or len(failed) != len(row["failed_rows"])
                or not failed or not failed < set(selected)
                or row["survivors"] != [i for i in selected if i not in failed]):
            raise ValueError("selected, failed or surviving rows differ")
        rows.append(row)
    return rows


def evaluate(mapping, piece, cfg, loaded, *, fault, placement, kernel, scoring, truth_loader):
    rows = _owners(mapping, piece)
    mask, binding = loaded.raw_mask, loaded.binding
    counts = np.column_stack([m.reshape(365, -1).sum(axis=1, dtype=np.int64)
                              for m in (mask, mask[:, binding.sentinel_rows])])
    if (mask.shape != (8760, cfg["N"]) or counts.sum(axis=0).tolist() != cfg["valid_counts"]
            or len(binding.physical_ids) != cfg["N"]):
        raise ValueError("original validation targets differ")
    arrays = {name:np.empty((365, 2*len(rows)), dtype=np.int64 if name=="valid_count" else np.float64)
              for name in ("valid_count","model_sse","matched_reference_sse")}
    records = []
    truth = None
    for i, row in enumerate(rows):
        available = fault.persistent_input_availability(mask, row["failed_rows"])
        pred, diag = placement.predict_selected(binding, row["selected_rows"], loaded.model_input_z, available, kernel)
        if (not 0 <= diag["maximum_normalized_backward_error"] <= 1e-10
                or not 0 <= diag["maximum_conservative_forward_error_bound"] <= 1e-4):
            raise ValueError("sample-LMMSE numerical limit exceeded")
        if truth is None:
            truth = truth_loader()
        # Only survivors may substitute measurements; failed stations are still targets.
        daily, totals = placement.daily_statistics(
            truth, pred, mask, binding.training_center_transformed, row["survivors"],
            binding.sentinel_rows, loaded.timestamps_us, scoring)
        del pred, available
        if not np.array_equal(daily["valid_count"], counts):
            raise ValueError("different daily targets")
        for name, array in arrays.items():
            a = daily[name]
            if not np.isfinite(a).all() or np.any(a < 0) or np.any(a[counts==0] != 0):
                raise ValueError("invalid daily statistic")
            array[:, 2*i:2*i+2] = a
        records.append(dict(row, daily_columns=[2*i,2*i+1], diagnostics=diag, totals=totals))
    arrays["day_start_us"] = placement.DAY_START_US
    return arrays, records
