"""Recover the fixed 99-scenario empirical distributions for the original EPA arms.

Inputs: accepted case-specific nominal_owner_join.json and descriptive.json;
sources yields (bound directory, accepted task ID, owner_records) once per
source, using complete.records for the original full-budget pilots. No daily
array reads, refitting, bootstrap or extrapolation to a failure probability.
"""
from collections import defaultdict
from math import fsum, isclose, isfinite, sqrt


L1, L2 = "L1__full_training", "L2__full_training"
BUDGETS = {L1: (2, 4, 8, 11, 15, 23, 32, 38, 47, 53, 63),
           L2: (6, 16, 31, 47, 62, 94, 136, 156, 204, 218, 272)}
COUNTS = {L1: (628980, 110248), L2: (2561885, 328882)}
PILOTS = {L1: "t38209", L2: "t38232"}
VIEWS = ("all_network", "fixed_sentinel")
METHODS = ("sample_lmmse", "tikhonov")
RATES = (5, 10, 20, 30)


def summarize(mses, keys, expected_rmse):
    """Index i is the original nominal draw i. Duplicate sets keep their mass."""
    if len(mses) != 99 or len(keys) != 99 or any(not isfinite(x) or x < 0 for x in mses):
        raise ValueError("99 finite nonnegative scenario losses required")
    pooled = sqrt(fsum(mses) / 99)
    if not isclose(pooled, expected_rmse, rel_tol=1e-11, abs_tol=1e-12):
        raise ValueError("nominal mixture disagrees with original joined RMSE")
    values = [sqrt(x) for x in mses]
    worst = max(values)
    return dict(rmse_by_replicate=values, rmse_original=pooled, unique_owners=len(set(keys)),
                worst_replicates=[i for i, value in enumerate(values) if value == worst])


def _index(case, nominal_join):
    if case not in BUDGETS or nominal_join["future_read"] is not False:
        raise ValueError("original EPA validation panel required")
    groups, direct, coordinates, self_owned = defaultdict(dict), {}, set(), set()
    for row in nominal_join["nominal_coordinates"]:
        k, method, p = row["original_budget"], row["method"], row["nominal_percent"]
        family, i = row["family"], row["replicate"]
        if (row["case"] != case or k not in BUDGETS[case]
                or method not in METHODS or p not in RATES
                or not ((family == "random" and i in range(99)) or (family == "leverage" and i is None))):
            raise ValueError("unrecognized outage coordinate")
        priority = "leverage" if i is None else f"random{i:02d}"
        coord = f"{case}/k{k:04d}/{priority}/p{p}/{method}"
        failed = (k*p + 99)//100
        if (row["coordinate_key"] != coord or coord in coordinates
                or (row["weight_numerator"], row["weight_denominator"]) != (1, 1 if i is None else 99)
                or row["failed_count"] != failed or row["realized_fraction"] != failed/k):
            raise ValueError("duplicate coordinate, failure count or weight mismatch")
        coordinates.add(coord)
        key = row["owner_key"]
        ref = (row["source_directory"], tuple(row["source_daily_columns"]), k, method, failed)
        if direct.setdefault(key, ref) != ref:
            raise ValueError("inconsistent source for one owner")
        if key == coord:
            self_owned.add(key)
        if family == "random":
            groups[k, method, p][i] = key
    if len(coordinates) != 8800 or self_owned != set(direct) or len(direct) != {L1: 5888, L2: 7798}[case]:
        raise ValueError("incomplete nominal or direct-owner coverage")
    return groups, direct


def _losses(case, direct, sources):
    """Read both methods together, resolving legacy pilot keys by original column."""
    by_source = defaultdict(dict)
    for key, (directory, cols, k, method, failed) in direct.items():
        if cols in by_source[directory]:
            raise ValueError("two owners point to one daily pair")
        by_source[directory][cols] = key, k, method, failed
    seen, losses = set(), {}
    for directory, task, records in sources:
        if task in seen or directory not in by_source:
            raise ValueError("duplicate or unbound source")
        seen.add(task)
        expected = by_source.pop(directory)
        legacy = task == PILOTS[case]
        for index, record in enumerate(records):
            cols = (2*index, 2*index+1)
            if tuple(record["daily_columns"]) != cols or cols not in expected:
                raise ValueError("unexpected owner columns")
            key, k, method, failed = expected.pop(cols)
            source_key = key
            if legacy:
                _, _, label, rate, _ = key.split("/")
                if k != BUDGETS[case][-1] or label not in ("random00", "leverage"):
                    raise ValueError("wrong full-budget pilot")
                if case == L1:
                    label = {"random00": "uniform_random_fixed_count", "leverage": "highest_training_leverage"}[label]
                source_key = f"{label}/{rate}/{method}"
            if ((not legacy and record["original_budget"] != k)
                    or (record["owner_key"], record["method"], record["failed_count"]) != (source_key, method, failed)):
                raise ValueError("owner record differs from the nominal source")
            for view, n in zip(VIEWS, COUNTS[case]):
                totals = record["totals"][view]
                sse = totals["model_sse"]
                if totals["valid_count"] != n or not isfinite(sse) or sse < 0:
                    raise ValueError("annual count or loss differs")
                losses[key, view] = sse/n
        if expected:
            raise ValueError("missing direct records")
    if by_source or PILOTS[case] not in seen:
        raise ValueError("missing original sources")
    return losses


def restore(case, nominal_join, descriptive, sources):
    """Return 176 empirical distributions in original draw order, one case at a time."""
    groups, direct = _index(case, nominal_join)
    losses = _losses(case, direct, sources)
    means = {(d["original_budget"], d["method"], d["nominal_percent"], d["view"]): d
             for d in descriptive if d["family"] == "random"}
    if len(descriptive) != 352 or len(means) != 176 or sum(d["family"] == "random" for d in descriptive) != 176:
        raise ValueError("original descriptive grid differs")
    result = []
    for (k, method, p), draws in sorted(groups.items()):
        keys = [draws[i] for i in range(99)]
        failed = (k*p+99)//100
        for view, n in zip(VIEWS, COUNTS[case]):
            row = means.get((k, method, p, view))
            if not row or (row["valid_count"], row["nominal_replicates"], row["failed_count"]) != (n, 99, failed):
                raise ValueError("different descriptive reference")
            panel = summarize([losses[key, view] for key in keys], keys, row["rmse_original"])
            result.append(dict(case=case, original_budget=k, method=method, nominal_percent=p, view=view,
                               failed_count=failed, realized_fraction=failed/k, valid_count=n, **panel))
    return result
