"""Sampling of the original multilayer bases at the two fixed power deployments.

The service counts prove complete observation on the entire validation grid.
There is just one physical row set per budget, not one decomposition per time.
"""

CASES = {
    "tamu_load_l0": dict(N=1125, K=951, validation_rows=2208, sentinel_count=113,
        scheduler_task_id="t30946", partition_task="t30932", fit_task="t30922",
        expected_budgets=[23, 56, 113, 169, 225, 338, 476, 563, 713, 788, 951]),
    "simbench_l0": dict(N=1942, K=81, validation_rows=3514, sentinel_count=195,
        scheduler_task_id="t30954", partition_task="t30949", fit_task="t30930",
        expected_budgets=[39, 41, 61, 81, 97, 101, 122, 162, 194, 243, 291, 324, 388, 583, 971, 1359]),
}


def _complete_grid(case, service):
    spec = CASES[case]
    n, steps, fixed = spec["N"], spec["validation_rows"], spec["sentinel_count"]
    expected = dict(spec, case=case, candidate_capacity=n-fixed, method="sample_lmmse",
                    placement="accepted_stage1_ranking_excluding_fixed_sentinels",
                    raw_valid_truth_only=True, future_read=False)
    del expected["K"]  # K is bound to the basis, not stored in the service report.
    if (any(service.get(key) != value for key, value in expected.items())
            or [r["budget"] for r in service["results"]] != spec["expected_budgets"]):
        raise ValueError("service identity or budget grid differs")
    for row in service["results"]:
        counts = dict(all_network=n, fixed_sentinel=fixed, dynamic_unretained=n-row["budget"])
        if any(row["views"][view]["target_observation_count"] != steps * width
               for view, width in counts.items()):
            raise ValueError("the original complete observation assumption does not hold")
    return spec


def profile(case, basis, ids, service_ids, original, deployed, sentinels, sentinel_ids,
            service, points, sampling, *, np):
    """Use accepted original-order points indexed by sensor_count, never physical QR.

    Texas uses the t11470 K-op scalars converted by sampling.point_from_singular_values;
    SimBench uses the t28572 sampling_points. Both must belong to the supplied basis.
    The caller binds their sources before passing arrays and the original service report.
    """
    spec = _complete_grid(case, service)
    n, k, steps = spec["N"], spec["K"], spec["validation_rows"]
    if (basis.shape != (n, k) or basis.dtype != np.float64 or not np.isfinite(basis).all()
            or any(a.dtype != np.int64 or a.ndim != 1
                   for a in (ids, service_ids, original, deployed, sentinels, sentinel_ids))
            or len(ids) != n or len(np.unique(ids)) != n or not np.array_equal(ids, service_ids)
            or not np.array_equal(np.sort(original), np.arange(n))
            or len(sentinels) != spec["sentinel_count"] or not (np.diff(sentinels) > 0).all()
            or sentinels[0] < 0 or sentinels[-1] >= n or not np.array_equal(ids[sentinels], sentinel_ids)):
        raise ValueError("physical basis, bus axis or sentinel IDs differ")
    excluded = np.isin(original, sentinels)
    if not np.array_equal(deployed, np.concatenate((original[~excluded], original[excluded]))):
        raise ValueError("deployment differs from the stable sentinel-excluded order")

    # Every sampled operator has norm at most the full Frobenius norm. A smaller
    # prefix supplies a lower bound only on sigma_min, not on relative conditioning.
    upper = float(np.linalg.norm(basis, "fro"))
    lower, witness, new = 0.0, None, 0
    rows = []
    for b in spec["expected_budgets"]:
        row = dict(budget=b, valid_retained=b*steps, below_K=steps if b < k else 0,
                   passed=0, numerical_hold=0, origin="dimension", exact_metrics=None)
        rows.append(row)
        if b < k:
            continue
        if np.array_equal(np.sort(original[:b]), np.sort(deployed[:b])):
            point = points[b]
            if (point["sensor_count"], point["K"]) != (b, k):
                raise ValueError("original point dimensions differ")
            row["origin"] = "static"
        elif lower > sampling.SEED_MIN and upper > 0 and lower / upper >= sampling.RCOND_MIN:
            row.update(origin="nested_bound", passed=steps, witness_budget=witness,
                       sigma_min_lower_bound=lower, sigma_max_upper_bound=upper,
                       rcond_lower_bound=lower / upper)
            continue
        else:
            sv = np.linalg.svd(basis[deployed[:b]], compute_uv=False)
            point = sampling.point_from_singular_values(
                b, k, float(sv[-1]), float(sv[0]), "deployed_power_prefix_SVD")
            row["origin"] = "new"
            new += 1
        low, high = point["sigma_min_column_rank"], point["sigma_max"]
        passed = low > sampling.SEED_MIN and high > 0 and low / high >= sampling.RCOND_MIN
        if not 0 <= low <= high <= upper or passed != point["strict_numerical_gate_passed"]:
            raise ValueError("invalid original singular values or numerical verdict")
        row.update(exact_metrics=point, passed=steps if passed else 0,
                   numerical_hold=0 if passed else steps)
        if low > lower:
            lower, witness = low, b

    return dict(case=case, N=n, K=k, rows=steps, by_budget=rows, new_svd_count=new,
                reconstruction_performed=False)
