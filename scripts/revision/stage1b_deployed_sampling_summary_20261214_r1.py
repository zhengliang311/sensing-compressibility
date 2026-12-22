"""Reconcile a deployed-sampling report against its physical axis and mask."""
import math


def summarize(summaries, details, mask, deployed, k, *, np):
    """Check the supplied grid, without recomputing any singular values."""
    if mask.ndim != 2 or mask.dtype != np.bool_ or not len(mask):
        raise ValueError("invalid observation mask")
    steps, n = mask.shape
    budgets = [s["budget"] for s in summaries]
    if (not 0 < k <= n or deployed.dtype != np.int64
            or not np.array_equal(np.sort(deployed), np.arange(n))
            or not budgets or budgets != sorted(set(budgets))
            or budgets[0] < 1 or budgets[-1] > n):
        raise ValueError("invalid deployment axis or budget grid")

    rank = np.argsort(deployed)
    counts = {str(b): mask[:, deployed[:b]].sum(axis=1) for b in budgets}
    visits = {b: np.zeros(steps, dtype=np.int32) for b in counts}
    rows = {b: dict(budget=int(b), below_K=int((c < k).sum()), passed=0,
                    numerical_hold=0, reused=0, new=0, min_sigma_among_count_sufficient=None,
                    valid_retained=int(c.sum())) for b, c in counts.items()}
    unique = set()
    new_svd_count = 0
    for detail in details:
        key = tuple(sorted(detail["physical_row_positions"]))
        origin, point = detail["origin"], detail["exact_metrics"]
        times = detail["times_by_budget"]
        if (len(key) < k or len(set(key)) != len(key) or key[0] < 0 or key[-1] >= n
                or key in unique or not times or origin not in ("static", "pattern", "new")
                or (point["sensor_count"], point["K"]) != (len(key), k)):
            raise ValueError("duplicate, unused or inconsistent physical pattern")
        unique.add(key)
        new_svd_count += origin == "new"
        low, high = point["sigma_min_column_rank"], point["sigma_max"]
        if not (math.isfinite(low) and math.isfinite(high) and 0 <= low <= high):
            raise ValueError("invalid singular value range")
        # Original four_saved_sampling_stability gate, independently applied.
        passed = low > 1e-12 and low / high >= 1e-10
        if point["strict_numerical_gate_passed"] != passed:
            raise ValueError("singular values and numerical verdict differ")
        last = rank[list(key)].max()
        for b, indices in times.items():
            t = np.asarray(indices)
            # Membership in the prefix + all rows observed + equal cardinality
            # proves the exact physical set, not just the number of sites.
            if (b not in counts or last >= int(b) or t.ndim != 1 or t.dtype.kind not in "iu"
                    or not len(t) or t.min() < 0 or t.max() >= steps
                    or not (counts[b][t] == len(key)).all() or not mask[np.ix_(t, key)].all()):
                raise ValueError("pattern does not match the observed prefix at these times")
            np.add.at(visits[b], t, 1)
            row = rows[b]
            row["passed" if passed else "numerical_hold"] += len(t)
            row["new" if origin == "new" else "reused"] += len(t)
            minimum = row["min_sigma_among_count_sufficient"]
            row["min_sigma_among_count_sufficient"] = low if minimum is None else min(low, minimum)

    for source in summaries:
        b = str(source["budget"])
        if not np.array_equal(visits[b], counts[b] >= k):
            raise ValueError("count-sufficient times missing or repeated")
        if rows[b] != source:
            raise ValueError("weighted counts or minimum singular value differ")
    return dict(by_budget=list(rows.values()), unique_patterns=len(unique), new_svd_count=new_svd_count)
