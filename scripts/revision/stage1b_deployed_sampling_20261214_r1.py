"""Sampling of the fitted spatial basis at the sites actually used for reconstruction.

One previously aligned physical axis, basis and validation mask per call. Only
the observation mask and counts are needed, never the measured signals.
"""


def profile(basis, original, deployed, sentinels, mask, service_rows, points, patterns, sampling, *, np):
    """Return time-weighted summaries and the unique count-sufficient row sets.

    Static metrics belong to the *original* prefixes. Prior mask results can be
    used only for the very same rows, not for a prefix of equal length. A bound
    alone does not supply the singular value needed for this comparison.
    """
    n, k = basis.shape
    axis = np.arange(n)
    if (basis.dtype != np.float64 or not np.isfinite(basis).all() or not 0 < k <= n
            or mask.dtype != np.bool_ or mask.ndim != 2 or mask.shape[1] != n
            or not len(mask) or original.dtype != np.int64 or not np.array_equal(np.sort(original), axis)
            or sentinels.dtype != np.int64 or sentinels.ndim != 1 or not 0 < len(sentinels) < n
            or len(np.unique(sentinels)) != len(sentinels) or not np.isin(sentinels, axis).all()):
        raise ValueError("basis, mask or physical positions differ")
    excluded = np.isin(original, sentinels)
    order = np.concatenate((original[~excluded], original[excluded]))
    if deployed.dtype != np.int64 or not np.array_equal(deployed, order):
        raise ValueError("deployment is not the stable training ranking after sentinel exclusion")

    budgets = [r["budget"] for r in service_rows]
    if not budgets or budgets != sorted(set(budgets)) or budgets[0] < 1 or budgets[-1] > n - len(sentinels):
        raise ValueError("invalid deployment grid")
    total, fixed = int(mask.sum()), int(mask[:, sentinels].sum())
    # Check the joint axes for every budget before performing any new decomposition.
    available = []
    for row in service_rows:
        counts = mask[:, deployed[:row["budget"]]].sum(axis=1)
        views = row["views"]
        if (views["all_network"]["target_observation_count"] != total
                or views["fixed_sentinel"]["target_observation_count"] != fixed
                or views["dynamic_unretained"]["target_observation_count"] != total - int(counts.sum())):
            raise ValueError("valid counts do not match the reconstruction at this deployment")
        available.append(counts)

    saved = {}
    for size, point in points.items():
        if size >= k:
            saved[tuple(sorted(original[:size].tolist()))] = ("static", point)
    for pattern in patterns:
        point = pattern.get("exact_metrics")
        if point is not None:
            key = tuple(sorted(pattern["physical_row_positions"]))
            saved.setdefault(key, ("pattern", point))

    # The cache is local to this fitted basis. Multiplicity belongs to time,
    # not to the number of distinct patterns or of new SVDs.
    cache, summaries = {}, []
    for b, counts in zip(budgets, available):
        selected = deployed[:b]
        below = int(np.count_nonzero(counts < k))
        passed = reused = 0
        smallest = None
        for t in np.flatnonzero(counts >= k):
            key = tuple(sorted(selected[mask[t, selected]].tolist()))
            if key not in cache:
                if key in saved:
                    origin, point = saved[key]
                    if (point["sensor_count"], point["K"]) != (len(key), k):
                        raise ValueError("inconsistent saved pattern dimensions")
                else:
                    origin = "new"
                    sv = np.linalg.svd(basis[list(key), :], compute_uv=False)
                    point = sampling.point_from_singular_values(
                        len(key), k, float(sv[-1]), float(sv[0]), "deployed_observed_row_set")
                cache[key] = dict(physical_row_positions=list(key), origin=origin, exact_metrics=point,
                                  times_by_budget={})
            item = cache[key]
            item["times_by_budget"].setdefault(str(b), []).append(int(t))
            point = item["exact_metrics"]
            reused += item["origin"] != "new"
            passed += int(point["strict_numerical_gate_passed"])
            sigma = point["sigma_min_column_rank"]
            smallest = sigma if smallest is None else min(smallest, sigma)
        sufficient = len(mask) - below
        summaries.append(dict(budget=b, below_K=below, passed=passed, numerical_hold=sufficient-passed,
                              reused=reused, new=sufficient-reused,
                              min_sigma_among_count_sufficient=smallest,
                              valid_retained=int(counts.sum())))
    return summaries, list(cache.values())
