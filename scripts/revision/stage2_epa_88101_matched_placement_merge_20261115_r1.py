"""Pure EPA placement-score join and simultaneous inference, not a launcher."""
from __future__ import annotations

import numpy as np


VIEWS = ("all_network", "fixed_sentinel")
CASES = {
    "L1__full_training": (2, 4, 8, 11, 15, 23, 32, 38, 47, 53, 63),
    "L2__full_training": (6, 16, 31, 47, 62, 94, 136, 156, 204, 218, 272),
}
PRIMARY = "multilayer_informed_primary"
DETERMINISTIC = (PRIMARY, "physical_degree", "spatial_coverage", "physical_only_QR")
RANDOM = tuple(f"uniform_random_{index:02d}" for index in range(99))
CONTROLS = DETERMINISTIC[1:] + ("uniform_random_mean",)
REPLICATES = 9999
CRITICAL_RANK = 9500
DAYS = np.arange(np.datetime64("2022-01-01"), np.datetime64("2023-01-01")).astype("datetime64[us]").astype("int64")


def coordinate_key(case, order, budget):
    return f"{case}/{order}/k{budget}"


def score_columns(days, arrays, columns, totals):
    """Validate a shard's `(key, view)` columns and independent point totals."""
    if not np.array_equal(days, DAYS) or np.asarray(days).dtype != np.dtype("int64"):
        raise ValueError("daily scores do not cover the frozen GMT calendar")
    model, ref, count = (np.asarray(a) for a in arrays)
    shape = (len(DAYS), len(columns))
    if any(a.shape != shape for a in (model, ref, count)) or (
        model.dtype, ref.dtype, count.dtype
    ) != (np.dtype("float64"), np.dtype("float64"), np.dtype("int64")):
        raise ValueError("daily statistic shapes or dtypes differ")
    unique = set(columns)
    if len(unique) != len(columns) or unique != set(totals):
        raise ValueError("duplicate, missing, or unexpected daily score column")
    if (not np.all(np.isfinite(model)) or not np.all(np.isfinite(ref))
            or np.any(model < 0) or np.any(ref < 0) or np.any(count < 0)
            or np.any((count == 0) & ((model != 0) | (ref != 0)))):
        raise ValueError("invalid daily losses or counts")
    for j, identity in enumerate(columns):
        if identity[1] not in VIEWS:
            raise ValueError("unexpected truth view")
        point_model, point_ref, point_count = totals[identity]
        daily_count = int(count[:, j].sum())
        if (daily_count != point_count or daily_count <= 0
                or not np.isclose(model[:, j].sum(), point_model, rtol=1e-12, atol=0)
                or not np.isclose(ref[:, j].sum(), point_ref, rtol=1e-12, atol=0)):
            raise ValueError(f"daily totals and point score disagree: {identity}")
    return {col: (model[:, j], ref[:, j], count[:, j]) for j, col in enumerate(columns)}


def new_score_block(rows, column_rows, point_rows, arrays):
    """Adapt one original worker block after its identity and exit are checked."""
    columns = [(row["coordinate_key"], row["view"]) for row in column_rows]
    totals = {(row["coordinate_key"], row["view"]):
              (row["model_sse"], row["matched_reference_sse"], row["valid_count"]) for row in point_rows}
    if len(totals) != len(point_rows):
        raise ValueError("duplicate pooled point row")
    owner_columns = []
    for row in rows:
        mapping = row["daily_columns"]
        if row["status"] == "computed":
            if not isinstance(mapping, dict) or set(mapping) != set(VIEWS):
                raise ValueError("computed row does not bind its two original columns")
            owner_columns.extend((mapping[view], (row["coordinate_key"], view)) for view in VIEWS)
        elif mapping is not None:
            raise ValueError("alias or unavailable coordinate cannot own daily data")
    if sorted(owner_columns) != list(enumerate(columns)):
        raise ValueError("worker ledger and daily column order differ")
    return score_columns(arrays["day_start_us"],
                         (arrays["model_sse"], arrays["matched_reference_sse"], arrays["valid_count"]),
                         columns, totals)


def accepted_primary_columns(ledger, arrays):
    """Adapt only the original t30919 sample-LMMSE columns, after original binding."""
    if not np.array_equal(arrays["day_start_us"], DAYS):
        raise ValueError("original primary GMT calendar differs")
    selected = [row for row in ledger if row[1] == "sample_lmmse"]
    required = {(case, budget, view) for case, budgets in CASES.items() for budget in budgets for view in VIEWS}
    actual = {(row[0], row[2], row[3]) for row in selected}
    if len(selected) != len(required) or actual != required or any(row[4] != "available" for row in selected):
        raise ValueError("original sample-LMMSE primary comparison columns do not close")
    scores = {}
    for case, _, budget, view, _, j, *_ in selected:
        scores[(coordinate_key(case, PRIMARY, budget), view)] = tuple(
            arrays[field][:, j] for field in ("model_sse", "matched_reference_sse", "valid_count"))
    return scores


def join_ledger(rows, computed_blocks, reused_primary, expected):
    """Join the new rows to the training-only ledger before resolving any alias.

    Expected is the per-coordinate immutable training ledger, not inferred from
    scored files. Computed blocks must follow verified original task receipts.
    """
    keys = {coordinate_key(case, order, budget) for case, budgets in CASES.items()
            for order in DETERMINISTIC + RANDOM for budget in budgets}
    by_key = {entry["coordinate_key"]: entry for entry in rows}
    if len(rows) != len(by_key) or keys != set(by_key) or keys != set(expected):
        raise ValueError("placement ledger missing coordinates, has duplicates, or changed scope")
    fields = ("case", "order_name", "replicate_id", "budget", "status", "owner_key", "selected_rows")
    if any(any(row[field] != expected[key][field] for field in fields) for key, row in by_key.items()):
        raise ValueError("returned placement does not match training ledger")
    computed = {}
    for block in computed_blocks:
        if computed.keys() & block.keys():
            raise ValueError("multiple shards own a score column")
        computed.update(block)
    needed_computed, needed_primary = set(), set()
    for key, row in by_key.items():
        status = row["status"]
        if status in ("computed", "primary_reuse"):
            target = needed_computed if status == "computed" else needed_primary
            target.update((key, view) for view in VIEWS)
        elif status == "exact_set_alias":
            owner = by_key.get(row["owner_key"])
            if (not owner or owner["status"] not in ("computed", "primary_reuse")
                    or (owner["case"], owner["budget"]) != (row["case"], row["budget"])
                    or sorted(owner["selected_rows"]) != sorted(row["selected_rows"])):
                raise ValueError("alias is not the same retained set at this case/budget")
        elif status != "unavailable":
            raise ValueError("unknown placement outcome")
    if set(computed) != needed_computed or set(reused_primary) != needed_primary:
        raise ValueError("returned daily columns do not close the computed/primary ledger")
    available = computed | reused_primary
    canonical_counts = {}
    for key, row in by_key.items():
        if row["status"] == "unavailable":
            continue
        owner_key = row["owner_key"] if row["status"] == "exact_set_alias" else key
        for view in VIEWS:
            col = (key, view)
            available[col] = available[(owner_key, view)]
            counts = available[col][2]
            same_view = (row["case"], view)
            if not np.array_equal(counts, canonical_counts.setdefault(same_view, counts)):
                raise ValueError("raw-valid day counts changed across placements or budgets")
    return by_key, available


def daily_contrasts(rows, scores):
    """Return the frozen family and only the columns needing paired inference."""
    family, differences, counts = [], [], []
    for case, budgets in CASES.items():
        for budget in budgets:
            primary = coordinate_key(case, PRIMARY, budget)
            for control in CONTROLS:
                matched = tuple(coordinate_key(case, order, budget) for order in
                                (RANDOM if control == "uniform_random_mean" else (control,)))
                for view in VIEWS:
                    row = dict(case=case, budget=budget, control=control, view=view, column=None)
                    family.append(row)
                    statuses = [rows[key]["status"] for key in matched]
                    if "unavailable" in statuses:
                        if control != "physical_only_QR" or case != "L2__full_training":
                            raise ValueError("unexpectedly unavailable control in frozen EPA family")
                        row.update(status="unavailable")
                    elif all(rows[key]["owner_key"] == primary for key in matched):
                        row.update(status="identical_retained_set")
                    else:
                        if budget == budgets[-1]:
                            raise ValueError("maximum budget has unexpectedly nonidentical retained sets")
                        mse_numerator = np.mean([scores[(key, view)][0] for key in matched], axis=0)
                        baseline, _, count = scores[(primary, view)]
                        row.update(status="paired", column=len(differences))
                        differences.append(mse_numerator - baseline)
                        counts.append(count)
    return family, np.column_stack(differences) if differences else np.empty((365, 0)), (
        np.column_stack(counts) if counts else np.empty((365, 0), dtype=np.int64))


def paired_estimates(difference, count, replicate_ids, day_indices):
    """Use one common draw across every column, with a pooled valid-cell denominator."""
    ids = np.asarray(list(replicate_ids))
    if (ids.ndim != 1 or ids.dtype.kind not in "iu" or len(set(ids)) != len(ids)
            or np.any(ids < 0) or np.any(ids >= REPLICATES)):
        raise ValueError("invalid or duplicated global replicate ID")
    estimates = np.empty((len(ids), difference.shape[1]))
    for i, replicate_id in enumerate(ids):
        draw = day_indices(int(replicate_id))
        numerator, denominator = difference[draw].sum(axis=0), count[draw].sum(axis=0)
        estimates[i] = np.divide(numerator, denominator, out=np.full(numerator.shape, np.nan), where=denominator > 0)
    return ids, estimates


def summarize(family, difference, count, shards):
    """Require the complete replicate family and calculate one shared lower bound."""
    ids = np.concatenate([part[0] for part in shards])
    estimates = np.concatenate([part[1] for part in shards], axis=0)
    if (ids.dtype.kind not in "iu" or not np.array_equal(np.sort(ids), np.arange(REPLICATES))
            or estimates.shape != (REPLICATES, difference.shape[1])):
        raise ValueError("complete unique replicate IDs and paired coordinates required")
    denominator = count.sum(axis=0)
    observed = np.divide(difference.sum(axis=0), denominator,
                         out=np.full(denominator.shape, np.nan), where=denominator > 0)
    valid = np.isfinite(observed) & np.all(np.isfinite(estimates), axis=0)
    sd = np.full(observed.shape, np.nan)
    sd[valid] = estimates[:, valid].std(axis=0, ddof=1)
    valid &= (sd > 0) & np.isfinite(sd)
    critical, lower = None, np.full(observed.shape, np.nan)
    if np.any(valid):
        maxima = ((estimates[:, valid] - observed[valid]) / sd[valid]).max(axis=1)
        critical = max(0.0, float(np.partition(maxima, CRITICAL_RANK - 1)[CRITICAL_RANK - 1]))
        lower[valid] = observed[valid] - critical * sd[valid]
    output = []
    for row in family:
        j = row["column"]
        if j is None:
            exact = row["status"] == "identical_retained_set"
            output.append(dict(row, mse_advantage=0.0 if exact else None,
                               simultaneous_lower=0.0 if exact else None, positive=False))
            continue
        output.append(dict(row, mse_advantage=float(observed[j]) if np.isfinite(observed[j]) else None,
                           simultaneous_lower=float(lower[j]) if valid[j] else None,
                           bootstrap_sd=float(sd[j]) if valid[j] else None,
                           positive=bool(valid[j] and lower[j] > 0),
                           undefined_reason=None if valid[j] else "undefined_draw_or_nonpositive_sd"))
    return dict(joint_critical_value=critical, inferential_coordinates=int(valid.sum()),
                estimates=output, available_case_budget_count_selected=False)
