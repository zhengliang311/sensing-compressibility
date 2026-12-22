"""Retrospective TAMU bus decomposition of the complete accepted 11-budget panel.

No data loader or scorer. Positive differences favor the multilayer primary.
The caller binds the original tasks and files. Full output stays on compute.
"""
from math import fsum, isclose, isfinite


CASE = "tamu_load_l0"
N, FIXED, HOURS = 1125, 113, 2208
BUDGETS = [23, 56, 113, 169, 225, 338, 476, 563, 713, 788, 951]
PRIMARY = "multilayer_informed_primary"
ARMS = (PRIMARY, "physical_degree", "electrical_coverage", "physical_only_QR")
VIEWS = ("all_network", "fixed_sentinel")
GROUPS = ("retained_both", "retained_multilayer_only", "retained_control_only",
          "unretained_both_non_sentinel", "fixed_sentinels")


def _panel(joined, placement, reports, prefixes):
    ids, fixed = placement["physical_node_ids"], placement["fixed_sentinel_rows"]
    candidates, orders = placement["candidate_rows"], placement["orders"]
    if ((placement["case"], placement["scheduler_task_id"], placement["partition_task"]) !=
            (CASE, "t46114", "t30932") or placement["budgets"] != BUDGETS
            or len(ids) != N or ids != sorted(set(ids)) or len(fixed) != FIXED
            or sorted(fixed+candidates) != list(range(N)) or set(orders) != set(ARMS)
            or orders[PRIMARY] != candidates or any(sorted(v) != sorted(candidates) for v in orders.values())):
        raise ValueError("wrong TAMU physical axis, eligible orders or fixed sentinels")
    if (joined["case"] != CASE or joined["budgets"] != BUDGETS or joined["paired_point_count"] != 66
            or len(reports) != 6 or reports.keys() != prefixes.keys() or reports.keys() != joined["sources"].keys()
            or [(p["budget"], p["control"], p["view"]) for p in joined["points"]] !=
               [(k, a, v) for k in BUDGETS for a in ARMS[1:] for v in VIEWS]):
        raise ValueError("complete accepted TAMU panel required")
    rows, aliases = {}, {}
    for group, report in reports.items():
        if (joined["sources"][group] != dict(task=report["scheduler_task_id"], node=report["node"])
                or (report["group"], report["case"], report["unit"], report["validation_rows"],
                    report["primary_task"], report["placement_task"]) != (group, CASE, "MW", HOURS, "t30946", "t46114")):
            raise ValueError("wrong paired source")
        owners = {}
        for entry, row in zip(prefixes[group], report["results"], strict=True):
            k, name = row["budget"], row["order_name"]
            selected = orders[name][:k]
            buses = [ids[i] for i in selected]
            key = f"{CASE}/{name}/k{k}"
            owner = owners.setdefault((k, frozenset(buses)), key)
            status = "primary_reuse" if name == PRIMARY else ("new_owner_required" if owner == key else "exact_set_alias")
            expected = dict(case=CASE, budget=k, order_name=name, coordinate_key=key, owner_key=owner,
                            status=status, selected_rows=selected, selected_physical_ids=buses)
            if (entry != expected or (k, name) in rows or (row["coordinate_key"], row["owner_key"]) != (key, owner)
                    or row["status"] != ("new_prediction" if status == "new_owner_required" else status)):
                raise ValueError("TAMU prefix or direct owner differs")
            if k == 23:
                if row["selected_rows"] != selected or row["selected_physical_ids"] != buses:
                    raise ValueError("pilot prefix differs")
            elif (row["last_row"], row["last_bus_id"]) != (selected[-1], buses[-1]):
                raise ValueError("TAMU paired endpoint differs")
            if owner != key:
                aliases[key] = owner
            rows[k, name] = row
    if (set(rows) != {(k, a) for k in BUDGETS for a in ARMS} or aliases != joined["aliases"]
            or len(rows)-len(aliases) != joined["distinct_owners"]):
        raise ValueError("TAMU grid or aliases differ")
    return ids, fixed, orders, rows


def _losses(score, row, ids, fixed, selected):
    sites = score["sites"]
    if ((score["case"], score["unit"], score["budget"]) != (CASE, "MW", row["budget"])
            or score["selected_physical_ids"] != [ids[i] for i in selected]
            or score["fixed_sentinel_physical_ids"] != [ids[i] for i in fixed]
            or [r["physical_id"] for r in sites] != ids or any(r["observed_count"] != HOURS for r in sites)):
        raise ValueError("different score owner, site order, unit or count")
    for field, metric in (("matched_reference_sum_squared_error", "matched_reference_sse"),
                          ("sum_squared_error", "model_sse")):
        losses = [r[field] for r in sites]
        if any(not isfinite(x) or x < 0 for x in losses) or any(losses[i] != 0 for i in selected):
            raise ValueError("invalid site SSE or nonzero retained error")
        for view, group in zip(VIEWS, (range(N), fixed)):
            saved, point = score["views"][view], row["points"][view]
            total = fsum(losses[i] for i in group)
            if (saved["target_observation_count"] != point["n"] or point["n"] != HOURS*len(group)
                    or saved["prediction_coverage_given_observed_truth"] != 1.
                    or any(not isclose(total, x, rel_tol=1e-12, abs_tol=1e-8)
                           for x in (saved[field], point[metric]))):
                raise ValueError("site errors or valid counts differ from paired point")
    return losses  # model SSE is the paired estimand


def _paired_units(primary, control):
    # All saved binary64 SSEs have power-of-two denominators. One common
    # denominator makes both the subtraction and each leave-one-out sum exact
    # for the stored values, even if a dominant bus cancels the entire sum.
    ratios = [x.as_integer_ratio() for x in primary+control]
    scale = max(q for _, q in ratios)
    units = [p*(scale//q) for p, q in ratios]
    return [b-a for a, b in zip(units[:len(primary)], units[len(primary):], strict=True)], scale


def _view(delta, scale, gain, total_sse, recovered):
    n, omit_n = HOURS*len(delta), HOURS*(len(delta)-1)
    total = sum(delta)
    from_sites = total/(scale*n)
    # Compare absolute discrepancies on the original, nonnegative loss scale.
    if not all(abs(x-gain)*n <= 2e-8 + 1e-12*total_sse for x in (from_sites, recovered)):
        raise ValueError("bus decomposition does not recover the published contrast")
    sign = lambda x: (x > 0)-(x < 0)
    aligned = sign(total) == sign(gain)
    omitted = [total-d for d in delta]
    largest = max(map(abs, delta))
    return dict(n=n, omit_n=omit_n, gain_mw2=gain, site_gain_mw2=from_sites,
                direction=("primary" if gain > 0 else "control" if gain < 0 else "tie") if aligned else "unresolved",
                multilayer_lower=sum(d > 0 for d in delta), control_lower=sum(d < 0 for d in delta),
                equal=delta.count(0), positive_sse=sum(d for d in delta if d > 0)/scale,
                negative_sse=sum(d for d in delta if d < 0)/scale,
                largest_absolute_mw2=largest/(scale*n), largest_ties=sum(abs(d)==largest for d in delta),
                omit_min_mw2=min(omitted)/(scale*omit_n), omit_max_mw2=max(omitted)/(scale*omit_n),
                omit_zero_ties=omitted.count(0),
                strict_reversals=sum(sign(x)*sign(total)<0 for x in omitted) if aligned else None)


def analyze(joined, placement, reports, prefixes, scores_by_budget):
    """Use summarize(), t46114 placement_orders and original group-keyed reports/prefixes.

    scores_by_budget yields (budget, {direct coordinate_key: score.json}) in
    budget order. Only the primary uses t30946; aliases have no score file.
    """
    ids, fixed, orders, rows = _panel(joined, placement, reports, prefixes)
    points = iter(joined["points"])
    contrasts = []
    for k, (budget, scores) in zip(BUDGETS, scores_by_budget, strict=True):
        direct = {rows[k,a]["coordinate_key"]:a for a in ARMS if rows[k,a]["coordinate_key"] == rows[k,a]["owner_key"]}
        if budget != k or scores.keys() != direct.keys():
            raise ValueError("one score per direct owner in the correct budget required")
        losses = {key:_losses(scores[key], rows[k,a], ids, fixed, orders[a][:k]) for key,a in direct.items()}
        primary = rows[k,PRIMARY]
        left = set(orders[PRIMARY][:k])
        for name in ARMS[1:]:
            row = rows[k,name]
            owner = row["owner_key"]
            right = set(orders[name][:k])
            groups = (left & right, left-right, right-left, set(range(N))-left-right-set(fixed), fixed)
            delta, scale = _paired_units(losses[primary["owner_key"]], losses[owner])
            sums = [sum(delta[i] for i in g) for g in groups]
            parts = [x/(scale*N*HOURS) for x in sums]
            views = {}
            for j, (view, values) in enumerate(zip(VIEWS, (delta, [delta[i] for i in fixed]))):
                point = next(points)
                ref, arm = primary["points"][view], row["points"][view]
                gain = row["contrasts"][view]["gain_mw2"]
                if ((point["owner"], point["n"], point["gain_mw2"], point["primary_rmse_mw"], point["control_rmse_mw"])
                        != (direct[owner], arm["n"], gain, ref["rmse_mw"], arm["rmse_mw"])
                        or arm != rows[k,direct[owner]]["points"][view]):
                    raise ValueError("joined point and original numerical owner differ")
                reconstructed = fsum(parts) if j == 0 else parts[-1]*N/FIXED
                views[view] = _view(values, scale, gain, ref["model_sse"]+arm["model_sse"], reconstructed)
            contrasts.append(dict(budget=k, control=name, owner_key=owner, group_buses=list(map(len,groups)),
                                  group_contribution_mw2=parts, direct_retention_mw2=sum(sums[1:3])/(scale*N*HOURS),
                                  shared_unretained_mw2=sum(sums[3:])/(scale*N*HOURS), views=views))
    return dict(metric="control_minus_multilayer_MSE_MW2", group_order=list(GROUPS), group_denominator=N*HOURS,
                distinct_owners=joined["distinct_owners"], contrasts=contrasts, retrospective_descriptive_only=True)
