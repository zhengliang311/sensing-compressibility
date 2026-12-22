"""Check the complete-grid power sampling report without performing an SVD."""
from math import isfinite


def check(report, spec):
    """A stable exclusion first changes the prefix at the first removed bus."""
    k, steps = spec["K"], spec["validation_rows"]
    common = report["original_prefix_before_first_sentinel"]
    upper = report["basis_frobenius_norm"]
    if ((report["N"], report["K"], report["rows"]) != (spec["N"], k, steps)
            or report["reconstruction_performed"] is not False
            or type(common) is not int or not 0 <= common <= spec["N"] - spec["sentinel_count"]
            or not isfinite(upper) or upper <= 0
            or [r["budget"] for r in report["by_budget"]] != spec["expected_budgets"]):
        raise ValueError("power sampling dimensions, budget grid or basis differ")
    exact, new = {}, 0
    for row in report["by_budget"]:
        b, origin, p = row["budget"], row["origin"], row["exact_metrics"]
        if b < k:
            if origin != "dimension" or p is not None:
                raise ValueError("below-K row reports numerical evidence")
            passed = False
        elif origin == "nested_bound":
            low = exact.get(row["witness_budget"])
            if (b <= common or p is not None or low is None
                    or row["sigma_min_lower_bound"] != low or row["sigma_max_upper_bound"] != upper
                    or row["rcond_lower_bound"] != low / upper
                    or not (low > 1e-12 and low / upper >= 1e-10)):
                raise ValueError("insufficient or unrelated nested-prefix bound")
            passed = True
        else:
            if (origin != ("static" if b <= common else "new") or p is None
                    or (p["sensor_count"], p["K"]) != (b, k)):
                raise ValueError("different physical prefix or missing singular values")
            low, high = p["sigma_min_column_rank"], p["sigma_max"]
            if not 0 <= low <= high <= upper:
                raise ValueError("invalid singular values")
            ratio = low / high if high > 0 else 0.
            passed = low > 1e-12 and ratio >= 1e-10
            if p["sampled_basis_rcond"] != ratio or p["strict_numerical_gate_passed"] is not passed:
                raise ValueError("numerical sampling decision differs")
            exact[b] = low
            new += origin == "new"
        counts = dict(valid_retained=b*steps, below_K=steps if b < k else 0,
                      passed=steps if passed else 0, numerical_hold=steps if b >= k and not passed else 0)
        if any(type(row[name]) is not int or row[name] != value for name, value in counts.items()):
            raise ValueError("power sampling time counts differ")
    if type(report["new_svd_count"]) is not int or report["new_svd_count"] != new:
        raise ValueError("incorrect count of new decompositions")
