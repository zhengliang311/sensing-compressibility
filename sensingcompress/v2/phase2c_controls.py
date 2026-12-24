"""Phase 2C controls. Fit all policies and calibration rules before opening validation."""
from copy import copy
from types import SimpleNamespace

import networkx as nx
import numpy as np
from scipy import linalg, sparse, stats
from scipy.special import xlogy

from . import data_loading as dl, exposure_ledger, phase2a as a, phase2b as b, placement as pl
from . import prior_forecast as pf, representation as spectral
from .decoders import conditional_predict
from .scaling_protocol import (CANONICAL_BUDGET_CONVENTION, LEGACY_BUDGET_CONVENTION,
                               canonical_budget_grid, canonical_sha256)


ALPHAS = (0., .25, .5, .75, 1.)
PREDICTORS = (pf.GRAPH, pf.LW, pf.MISMATCH, pf.MASKED, pf.REPLAY)
NO_ROUTING = "unavailable_no_routing"


def variance_concentration(scale, supported_mask=None):
    """Return concentration for supported scales, or all diagnostics given a support mask."""
    sd = np.asarray(scale, float)
    sd = np.sort(sd if supported_mask is None else sd[np.asarray(supported_mask, bool)])
    n = len(sd)
    if not n or sd[-1] == 0:
        if supported_mask is None:
            return None
        return dict(n_supported=n, h_sigma_entropy=None, c_sigma=None, gini_var=None,
                    top10_var_share=None, sd_log10_iqr=None, sd_p95_p05_ratio=None)
    sd = sd / sd[-1]
    p = sd**2 / (sd @ sd)
    entropy = -xlogy(p, p).sum() / np.log(n) if n > 1 else 0.
    # Suppress unit-conversion roundoff in the reported dimensionless statistics.
    h = round(float(np.clip(entropy, 0., 1.)), 14)
    concentration = round(1 - h, 14)
    if supported_mask is None:
        return concentration
    gini = (2 * np.arange(1, n + 1) - n - 1) @ p / n
    lo, hi = np.percentile(sd, [5, 95])
    return dict(n_supported=n, h_sigma_entropy=h, c_sigma=concentration,
                gini_var=round(float(max(0., gini)), 14),
                top10_var_share=round(float(p[-((n + 9) // 10):].sum()), 14),
                sd_log10_iqr=round(float(stats.iqr(np.log10(sd[sd > 0]))), 14),
                sd_p95_p05_ratio=float(f"{hi / lo:.14g}") if lo else None)


def alpha_objective_sweep(cov_std, scale, supported_mask, candidate_idx, max_budget, alphas=ALPHAS):
    """Greedy trace reduction with relative SD raised to 2 alpha on supported sites."""
    keep = np.asarray(supported_mask, bool)
    candidates = pl.eligible_candidates(candidate_idx, keep)
    sd = np.asarray(scale, float)[keep]
    ref = (np.median(sd) if sd.size else 0.) or 1.
    orders = {}
    for alpha in alphas:
        weights = np.zeros(len(keep))
        weights[keep] = (sd / ref) ** (2 * alpha)
        orders[alpha] = pl.a_optimal(cov_std, candidates, p_fail=0., max_budget=max_budget,
                                     target_weights=weights)
    return orders


def variance_weight_permutation_control(fit, val, rotations, cov_std, *, n_perms=10, seed=20261223):
    """Permute only the supported placement weights, sharing each draw across all rotations.

    The observed scales in the decoder and the physical validation targets remain fixed.
    Alpha zero is invariant to permutation, so its curve needs just one evaluation.
    """
    trial = _variance_designs(fit, rotations, cov_std, n_perms, seed)
    return _score_variance_designs(fit, val, rotations, trial)


def _variance_designs(fit, rotations, cov_std, n_perms=10, seed=20261223):
    if n_perms < 1:
        raise ValueError("At least one variance permutation is required")
    rng = np.random.default_rng(seed)
    keep = fit.support
    scales = [fit.sd]
    permutations = []
    for i in range(n_perms):
        shuffled = fit.sd.copy()
        shuffled[keep] = rng.permutation(fit.sd[keep])
        scales.append(shuffled)
        c_sigma = variance_concentration(shuffled, keep)["c_sigma"]
        permutations.append(dict(permutation=i, c_sigma=c_sigma))

    designs = []
    for rotation in rotations:
        pool = np.setdiff1d(np.flatnonzero(keep), rotation["held"])
        limit = max(a._budgets(rotation))
        designs.append([alpha_objective_sweep(cov_std, sd, keep, pool,
                                               rotation.get("order_limit", limit) if i == 0 else limit,
                                               ALPHAS if i == 0 else ALPHAS[1:])
                        for i, sd in enumerate(scales)])

    return SimpleNamespace(orders=designs, seed=seed, permutations=permutations,
                           c_sigma=variance_concentration(fit.sd, keep)["c_sigma"])


def _score_variance_designs(fit, val, rotations, trial):
    n_perms = len(trial.permutations)
    comparisons = []
    for i, (rotation, orders) in enumerate(zip(rotations, trial.orders, strict=True)):
        held, sizes = np.asarray(rotation["held"]), a._budgets(rotation)
        for alpha in ALPHAS:
            curves = [a._curve(fit, val.y, val.mask, held, order[alpha], sizes)
                      for order in orders if alpha in order]
            real = curves[0]
            null = curves[1:] if alpha else [real] * n_perms
            for j, size in enumerate(rotation["budgets"]):
                observed = real[j]["rmse"]
                values = [curve[j]["rmse"] for curve in null]
                mean = observed if alpha == 0 or observed is None else np.mean(values)
                comparisons.append(dict(rotation=i, alpha=alpha, **size, cells=real[j]["cells"],
                                        real_rmse=observed, permuted_rmse=values,
                                        permuted_mean_rmse=mean,
                                        delta_rmse=observed - mean if observed is not None else None))
    return dict(c_sigma=trial.c_sigma, seed=trial.seed, n_perms=n_perms,
                permutations=trial.permutations, comparisons=comparisons)


def _area_stats(area, eligible, sites):
    """Percentiles within the installation pool, with all unselected sites tied last."""
    known = eligible[np.isfinite(area[eligible]) & (area[eligible] > 0)]
    priority = np.zeros(len(area))
    priority[sites] = np.arange(len(sites), 0, -1)
    retained = priority[known] > 0
    ranks = stats.rankdata(area[known])
    mean = ranks[retained].mean() / len(known) if retained.any() else None
    rho = None
    if len(known) > 1 and np.ptp(ranks) and np.ptp(priority[known]):
        rho = stats.spearmanr(priority[known], ranks).statistic
    return dict(mean_area_percentile=mean, area_priority_spearman=rho)


def _alpha_service(fit, val, valid, held, sites, q95, area):
    truth, observed = val.y[:, held], valid[:, held]
    pred = b._predict(fit, val.y, valid, held, sites)
    if fit.nonnegative:
        np.maximum(pred, 0., out=pred)
    error = pred - truth
    scaled = observed & fit.support[held]
    result = dict(cells=int(observed.sum()), sse=np.sum(error[observed]**2),
                  rmse=b._rmse(error, observed),
                  equal_site_standardized_rmse=b._equal_site_rmse(error / fit.sd[held], scaled))
    if area is not None:
        known = np.isfinite(area[held]) & (area[held] > 0)
        mask = observed[:, known]
        specific = 86.4 * error[:, known] / area[held][known]
        result.update(specific_discharge_cells=int(mask.sum()),
                      specific_discharge_rmse_mm_day=b._rmse(specific, mask),
                      equal_site_specific_discharge_rmse_mm_day=b._equal_site_rmse(specific, mask))
    if q95 is not None:
        tail = observed & (truth >= q95[held])
        result.update(flood_cells=int(tail.sum()), flood_rmse=b._rmse(error, tail))
    if not fit.nonnegative:
        export = observed & (truth < 0)
        result.update(reverse_export_cells=int(export.sum()), reverse_export_rmse=b._rmse(error, export))
    return result


def score_alpha_sweep(fit, val, rotations, meta=None, train_q95=None):
    """Score sealed alpha prefixes. Integrate over distinct achieved sizes per rotation."""
    area = (meta or {}).get("drainage_area_km2")
    if area is not None:
        area = np.asarray(area, float)
    valid = val.mask & np.isfinite(val.y)
    rows = []
    for i, rotation in enumerate(rotations):
        held = np.asarray(rotation["held"], int)
        eligible = np.setdiff1d(np.flatnonzero(fit.support), held)
        orders = {float(k): np.asarray(v, int) for k, v in rotation["alpha_orders"].items()}
        for alpha, order in orders.items():
            curve = []
            for size in rotation["budgets"]:
                count = size["effective_b"]
                sites = order[:count]

                def overlap(endpoint):
                    common = np.intersect1d(sites, orders[endpoint][:count]).size
                    return common / (2 * count - common) if count else 1.

                result = _alpha_service(fit, val, valid, held, sites, train_q95, area)
                if area is not None:
                    result.update(_area_stats(area, eligible, sites))
                curve.append(dict(rotation=i, alpha=alpha, **size, **result,
                                  jaccard_std=overlap(0.), jaccard_phys=overlap(1.)))
            width = None
            if curve[0]["cells"]:
                width = pf.curve_mean(a._budgets(rotation), [r["rmse"] for r in curve])[0]
            rows.extend(dict(**r, achieved_width_rmse=width) for r in curve)
    return rows


def _activity(train, stop, width):
    """Ratio of recent observed RMS to cumulative RMS, available at the forecast origin."""
    def rms(start):
        values = train.y[start:stop][train.mask[start:stop]]
        return np.sqrt(np.mean(np.square(values))) if len(values) else 0.

    return rms(max(0, stop - width)) / (rms(0) or 1.)


def _distinct(budgets):
    return np.r_[True, np.diff(budgets) != 0]


def partial_pool_layout(residuals, shrinkage_tau=2., alpha_upper=.10):
    """Shrink both location and a one-sided centered residual quantile for one predictor."""
    pooled = np.mean(np.concatenate(list(residuals.values())))
    estimates, centered = {}, {}
    for name, r in residuals.items():
        weight = len(r) / (len(r) + shrinkage_tau)
        mu = weight * np.mean(r) + (1 - weight) * pooled
        estimates[name] = dict(n=len(r), weight=weight, mu=mu)
        centered[name] = np.asarray(r) - mu
    global_q = np.quantile(np.concatenate(list(centered.values())), 1 - alpha_upper)
    for name, params in estimates.items():
        local_q = np.quantile(centered[name], 1 - alpha_upper)
        weight = params["weight"]
        params["q_upper"] = max(0., weight * local_q + (1 - weight) * global_q)
    return estimates


def regime_envelope(log_ratios, activity, current):
    """Per-budget empirical median and upper multiplier in the pre-origin activity stratum."""
    activity = np.asarray(activity)
    selected = np.ones(len(activity), bool)
    regime = "all"
    if len(activity) >= 4:
        split = np.median(activity)
        high = activity > split
        if high.any() and not high.all():
            selected = high if current > split else ~high
            regime = "high" if current > split else "baseline"
    ratios = np.exp(np.asarray(log_ratios)[selected])
    return dict(stratum=regime, origins=np.flatnonzero(selected),
                median=np.median(ratios, axis=0), upper=np.max(ratios, axis=0))


def _policy(method, predictor, budgets, rms_train, point, upper):
    """Seal point choices and threshold decisions independently of realized service."""
    layouts = [name for name in (*a.LAYOUTS, "P2_std") if name in point]
    choices = [min(layouts, key=lambda name: point[name][i]) for i in range(len(budgets))]
    calls = []
    keep = _distinct(budgets)
    sizes = np.asarray(budgets)[keep]
    for name, curve in point.items():
        nominal_curve = np.asarray(curve)[keep]
        bound = np.asarray(upper[name])[keep]
        for ratio in a.THRESHOLDS:
            eps = rms_train * ratio
            nominal = pf.first_feasible(sizes, nominal_curve, eps)
            chosen = pf.first_feasible(sizes, bound, eps)
            # For the envelope upper >= point everywhere, so a later crossing is escalation.
            calls.append(dict(placement=name, ratio=ratio, epsilon=eps, nominal_b=nominal,
                              effective_b=chosen, escalated=bool(nominal is not None and
                                                                chosen is not None and chosen > nominal)))
    return dict(method=method, predictor=predictor, point=point, upper=upper,
                chosen_layouts=choices, decisions=calls)


def _origin_id(records, i):
    return records[i].get("origin_id", int(i))


def _budget_alignment(records, indices, budgets, predictor=None):
    """Match one residual per scored origin and achieved size, using the first capped occurrence."""
    matches = {int(b): {} for b in budgets}
    for i in indices:
        missing = records[i].get("unmatched_replay_budgets", ()) if predictor == pf.REPLAY else ()
        for j, b in enumerate(records[i]["budgets"]):
            if b in matches and b not in missing:
                matches[b].setdefault(i, j)
    audit = []
    for b, positions in matches.items():
        matched = [_origin_id(records, i) for i in positions]
        missing = [_origin_id(records, i) for i in indices if i not in positions]
        audit.append(dict(effective_b=b, matched_origins=matched, missing_origins=missing,
                          matched_count=len(matched), missing_count=len(missing)))
    return matches, audit


def _envelope_policy(method, records, matches, raw, predictor, budgets, rms_train, activity):
    """Select activity strata and recent origins among the matches for each achieved size."""
    groups, selection, selected = {}, [], set()
    for b, positions in matches.items():
        indices = list(positions)
        if method == "latest_three_max":
            indices = indices[-3:]
        residuals = [[records[i]["log_ratio"][name][predictor][positions[i]] for name in raw]
                     for i in indices]
        if method == "option_b_regime_envelope":
            group = regime_envelope(residuals, [records[i]["activity"] for i in indices], activity)
            indices = [indices[j] for j in group["origins"]]
        else:
            ratios = np.exp(residuals)
            group = dict(stratum="all", median=np.median(ratios, axis=0), upper=ratios.max(axis=0))
        groups[b] = group
        selected.update(indices)
        selection.append(dict(effective_b=b, stratum=group["stratum"],
                              origins=[_origin_id(records, i) for i in indices]))
    strata_names = {row["stratum"] for row in selection}
    shared = dict(origins=[_origin_id(records, i) for i in sorted(selected)],
                  stratum=next(iter(strata_names)) if len(strata_names) == 1 else "by_budget",
                  by_budget=selection)
    point, upper, strata = {}, {}, {}
    for j, (name, curves) in enumerate(raw.items()):
        median = np.array([groups[b]["median"][j] for b in budgets])
        maximum = np.array([groups[b]["upper"][j] for b in budgets])
        strata[name] = dict(**shared, median=median, upper=maximum)
        baseline = np.asarray(curves[predictor])
        point[name] = baseline * median
        upper[name] = baseline * maximum
    return _policy(method, predictor, budgets, rms_train, point, upper), strata


def _fit_policies(origins, raw, budgets, rms_train, activity, shrinkage_tau, alpha_upper, capacity):
    """Pool distinct origin-budget pairs with an available ex-ante prediction."""
    records = origins
    scored = np.flatnonzero([o["cells"] for o in records])
    origins = [records[i] for i in scored]
    if not origins:
        return dict(status="unestimable_no_calibration_targets", origins=records,
                    reason="No observed calibration targets after the replay warmup")
    matches, alignment = _budget_alignment(records, scored, budgets)
    unmatched = [b for b, positions in matches.items() if not positions]
    if unmatched:
        return dict(status="unestimable_unmatched_achieved_budget", origins=records,
                    budget_alignment=alignment,
                    reason=f"No scored calibration origin achieved budgets {unmatched}")
    layouts = tuple(raw)
    policies, calibration = [], {}
    for predictor in PREDICTORS:
        available = matches
        if predictor == pf.REPLAY:
            available, replay_alignment = _budget_alignment(records, scored, budgets, predictor)
            if not all(available.values()):
                calibration[predictor] = dict(status="unestimable_unmatched_achieved_budget",
                                               budget_alignment=replay_alignment)
                continue
        distinct = []
        for o in origins:
            keep = _distinct(o["budgets"])
            if predictor == pf.REPLAY:
                keep &= ~np.isin(o["budgets"], o.get("unmatched_replay_budgets", ()))
            if keep.any():
                distinct.append((o, keep))
        residuals = {name: np.concatenate([np.asarray(o["log_ratio"][name][predictor])[keep]
                                           for o, keep in distinct]) for name in layouts}
        params = partial_pool_layout(residuals, shrinkage_tau, alpha_upper)
        observed = theory = 0.
        for o, keep in distinct:
            sizes = np.asarray(o["budgets"])[keep]
            for name in layouts:
                actual = np.asarray(o["actual"][name])[keep]
                predicted = np.asarray(o["raw"][name][predictor])[keep]
                observed += o["cells"] * pf.curve_mean(sizes, actual**2)[0]
                theory += o["cells"] * pf.curve_mean(sizes, predicted**2)[0]
        kappa = np.sqrt(observed / theory) if theory else 1.
        pooled, points, upper = {}, {}, {}
        for name in layouts:
            baseline = np.asarray(raw[name][predictor])
            pooled[name] = baseline * kappa
            mu = params[name]["mu"]
            points[name] = baseline * np.exp(mu)
            upper[name] = baseline * np.exp(mu + params[name]["q_upper"])
        calibration[predictor] = dict(kappa=kappa, partial_pool_layout=params)
        if predictor == pf.REPLAY:
            calibration[predictor]["budget_alignment"] = replay_alignment
        policies.append(_policy("pooled_legacy", predictor, budgets, rms_train, pooled, pooled))
        policies.append(_policy("option_a_partial_pool", predictor, budgets, rms_train, points, upper))
        for method in ("option_b_regime_envelope", "latest_three_max", "all_six_max"):
            policy, strata = _envelope_policy(method, records, available, raw, predictor,
                                               budgets, rms_train, activity)
            calibration[predictor][method.removeprefix("option_b_")] = strata
            policies.append(policy)
    replay = {name: raw[name][pf.REPLAY] for name in layouts}
    policies.append(_policy(pf.REPLAY, pf.REPLAY, budgets, rms_train, replay, replay))
    for name in ("P2_phys", "MI"):
        if name in replay:
            fixed = {name: replay[name]}
            policies.append(_policy("fixed_" + name, pf.REPLAY, budgets, rms_train, fixed, fixed))
    return dict(budgets=budgets, rms_train=rms_train, activity=activity, raw=raw, capacity=capacity,
                calibration=calibration, policies=policies, origins=records, budget_alignment=alignment)


def _forecast_policies(origins, raw, budgets, rms_train, activity, shrinkage_tau=2., alpha_upper=.10,
                       *, capacity=None, dates=None, horizon_steps=None):
    """Freeze pre-issue shift diagnostics with the decisions, before validation is read."""
    args = raw, budgets, rms_train, activity, shrinkage_tau, alpha_upper, capacity
    forecast = _fit_policies(origins, *args)
    if "status" in forecast:
        return forecast
    scored = [i for i, o in enumerate(origins) if o["cells"]]
    blocks = [origins[i] for i in scored]
    levels = [o["activity"] for o in blocks]
    # Midrank percentiles use only pre-issue activity through that origin.
    shift = dict(
        origin_ids=[_origin_id(origins, i) for i in scored],
        origin_activity_percentiles=[float(stats.percentileofscore(levels[:i + 1], x, kind="mean"))
                                     for i, x in enumerate(levels)],
        issue_activity_percentile=float(stats.percentileofscore(levels, activity, kind="mean")),
        calibration_block_count=len(blocks),
        block_length_steps=[o["hold_end"] - o["fit_end"] if "hold_end" in o else None for o in blocks],
        origin_months=None, origin_seasons=None, issue_month=None, issue_season=None,
        horizon_step_ratio=None, horizon_matched=None)
    if dates is not None and all("fit_end" in o and "hold_end" in o for o in blocks):
        # Exclusive stops make the last observed instant the issue time at each origin.
        def season(month):
            return ("DJF", "MAM", "JJA", "SON")[month % 12 // 3]

        months = [dates[o["fit_end"] - 1].month for o in blocks]
        issue = dates[-1].month
        lengths = shift["block_length_steps"]
        if horizon_steps is None:
            horizon_steps = lengths[0]
        shift.update(origin_months=months, origin_seasons=[season(m) for m in months],
                     issue_month=issue, issue_season=season(issue),
                     horizon_step_ratio=[length / horizon_steps for length in lengths],
                     horizon_matched=all(length == horizon_steps for length in lengths))

    def actions(fit):
        return {(p["predictor"], p["method"]): [c["effective_b"] for c in p["decisions"]]
                for p in fit.get("policies", ())}

    # Hold the raw forecast fixed as in delete_one_block_sensitivity. Compare every
    # threshold action, including abstentions, instead of comparing realized errors.
    full = actions(forecast)
    stable = set(full)
    for i in scored:
        reduced = actions(_fit_policies(origins[:i] + origins[i + 1:], *args))
        stable = {key for key in stable if reduced.get(key) == full[key]}
    for p in forecast["policies"]:
        key = p["predictor"], p["method"]
        p["shift_stratification"] = dict(shift, delete_one_decision_stable=key in stable)
    return forecast


def _origin_stops(train, held, stops, n_origins):
    """Reserve the first interval for historical replay and use at most six scored intervals."""
    stops = list(map(int, stops))
    if len(stops) < 2 or stops[0] < 1 or min(np.diff(stops)) <= 0 or stops[-1] > len(train.y):
        raise ValueError("Expected increasing calibration stops inside training")
    count = min(6, n_origins if n_origins is not None else max(2, len(stops) - 2))
    # Preserve the supplied chronological boundaries, splitting long blocks only
    # when additional origins are requested or the schedule lacks a warm-up.
    stops = stops[-(count + 2):]
    while len(stops) < count + 2:
        j = int(np.argmax(np.diff(stops)))
        if stops[j + 1] - stops[j] < 2:
            break
        stops.insert(j + 1, (stops[j] + stops[j + 1]) // 2)
    if len(stops) < 3:
        raise ValueError("Need reporting times for replay and a later calibration block")
    return stops


def _support_issue(stop, support):
    count = int(support.sum())
    if count < 2:
        return dict(status="unestimable_insufficient_supported_variation",
                    fit_end=stop, n_supported=count,
                    reason=f"Fewer than two supported varying sites in the first {stop} rows")


def _variation_issue(train, offsets):
    """Apply the same support rule as Phase 2A's prefix fit before any spectral work."""
    for stop in offsets:
        support = dl.supported_inputs(train.y[:stop], train.mask[:stop],
                                      min_coverage=a.MIN_SUPPORT_COVERAGE,
                                      min_active_blocks=3 if stop >= 25 else 1)
        if issue := _support_issue(stop, support):
            return issue


def _rolling_history(train, stops, selection, pool, held, requested, layouts):
    history, origins = [], []
    warmup = None
    weather = getattr(train, "origin_weather_graphs", None)
    if stops[0] < selection.get("selection_stops", [0])[-1]:
        raise ValueError("Selection must end before rolling calibration")
    if weather and min(weather) > stops[0]:
        raise ValueError("No weather graph available at the first replay origin")
    width = stops[1] - stops[0]
    for start, end in zip(stops[:-1], stops[1:], strict=True):
        prefix = copy(train)
        weather_stop = None
        if weather:
            weather_stop = max(s for s in weather if s <= start)
            prefix.W_phys = weather[weather_stop]
        fit = a._refit(prefix, start, selection)
        fit.decoder = fit.cov.std
        rotation = a._rank(fit, pool, requested, layouts=layouts)
        sizes = a._budgets(rotation)
        record = dict(fit_end=start, hold_end=end, weather_stop=weather_stop, budgets=sizes,
                      activity=_activity(train, start, width))
        if history:
            raw, draws = a._predict(fit, train.mask[:start], held, rotation, history, layouts=layouts)
            record.update(raw={name: {p: raw[name][p] for p in PREDICTORS} for name in layouts},
                          mask_draws=draws)
            missing = np.ma.getmaskarray(raw[layouts[0]][pf.REPLAY])
            if missing.any():
                record["unmatched_replay_budgets"] = np.unique(np.asarray(sizes)[missing]).tolist()
        scores = {name: a._curve(fit, train.y[start:end], train.mask[start:end], held,
                                 rotation["orders"][name], sizes) for name in layouts}
        cells = next(iter(scores.values()))[0]["cells"]
        if not cells:
            # A calendar block can be empty. Keep its ex-ante forecast, but it
            # contributes neither a residual nor observations for later replay.
            if history:
                origins.append(dict(record, cells=0, actual=None))
            continue
        observed = {name: np.array([s["rmse"] for s in scores[name]]) for name in layouts}
        record.update(actual=observed, cells=cells)
        if history:
            record["log_ratio"] = {
                name: {p: np.log((observed[name] + 1e-12) / (raw[name][p] + 1e-12)) for p in PREDICTORS}
                for name in layouts}
            origins.append(record)
        else:
            warmup = record
        history.append((sizes, scores))
    return history, warmup, origins


def calibrate_q3_decision_aware(train, stops, selection, pool, held, requested_budgets, *,
                                n_origins=None, shrinkage_tau=2.0, alpha_upper=.10,
                                layouts=a.LAYOUTS, sparse_graph_layers: bool = False):
    """Learn all actions from expanding training prefixes, with a separate initial replay block."""
    train = copy(train)
    train.mask = train.mask & np.isfinite(train.y)
    held = np.asarray(held, int)
    requested = sorted(set(requested_budgets))
    stops = _origin_stops(train, held, stops, n_origins)
    issue = _variation_issue(train, [len(train.y), *stops[:-1]])
    if issue:
        return issue
    if sparse_graph_layers:
        selection = dict(selection, sparse_graph_layers=True)
    final = a._refit(train, len(train.y), selection)
    rotation = a._rank(final, pool, requested, layouts=layouts)
    return _calibrate(train, stops, selection, pool, held, requested, layouts, final, rotation,
                      shrinkage_tau, alpha_upper)


def _calibrate(train, stops, selection, pool, held, requested, layouts, final, rotation,
               shrinkage_tau=2., alpha_upper=.10):
    history, warmup, origins = _rolling_history(train, stops, selection, pool, held, requested, layouts)
    if not history:
        return dict(status="unestimable_no_calibration_targets", origins=origins,
                    reason="No observed targets for the replay warmup")
    raw, draws = a._predict(final, train.mask, held, rotation, history, layouts=layouts)
    raw = {name: {p: raw[name][p] for p in PREDICTORS} for name in layouts}
    rms = np.sqrt(np.average(final.target_var[held], weights=train.mask[:, held].sum(0)))
    width = stops[1] - stops[0]
    activity = _activity(train, len(train.y), width)
    forecast = _forecast_policies(origins, raw, a._budgets(rotation), rms, activity,
                                  shrinkage_tau, alpha_upper, capacity=rotation["capacity"],
                                  dates=getattr(train, "dates", None), horizon_steps=width)
    forecast.update(warmup=warmup, requested_budgets=requested, mask_draws=draws,
                    shrinkage_tau=shrinkage_tau, alpha_upper=alpha_upper)
    return forecast


def _sufficiency(calls, budgets, truth):
    """Partition failed declarations by attainability on the observed, possibly nonmonotone grid."""
    declarations = achievable = ff = fa = abstentions = infeasible = earlier_only = 0
    boundary = boundary_declared = boundary_ff = 0
    excess = []
    for call in calls:
        curve = truth[call["placement"]]
        eps, chosen = call["epsilon"], call["effective_b"]
        needed = pf.first_feasible(budgets, curve, eps)
        inside = bool(min(curve) < eps < max(curve))
        boundary += inside
        achievable += needed is not None
        if chosen is None:
            fa += needed is not None
            abstentions += needed is None
        else:
            declarations += 1
            boundary_declared += inside
            if curve[budgets.index(chosen)] > eps:
                ff += 1
                infeasible += needed is None
                # A reversal with no later success cannot be fixed by adding sensors.
                if needed is not None and needed < chosen:
                    earlier_only += not any(b > chosen and error <= eps
                                            for b, error in zip(budgets, curve, strict=True))
                boundary_ff += inside
            else:
                excess.append(chosen - needed)
    return dict(queries=len(calls), declarations=declarations, achievable=achievable,
                successes=declarations - ff, declarations_all_rate=declarations / len(calls) if calls else None,
                infeasible_errors=infeasible, underbudget_errors=ff - infeasible - earlier_only,
                earlier_only_errors=earlier_only,
                false_feasible=ff, ff_rate_given_declared=ff / declarations if declarations else None,
                false_abstain=fa, fa_rate_given_achievable=fa / achievable if achievable else None,
                correct_abstention=abstentions, avg_excess_sensors=np.mean(excess) if excess else None,
                boundary_queries=boundary, boundary_declarations=boundary_declared,
                boundary_false_feasible=boundary_ff,
                boundary_ff_rate=boundary_ff / boundary_declared if boundary_declared else None)


def delete_one_block_sensitivity(forecast, actual, predictor=pf.MASKED):
    """Recalibrate Option B without each scored block, keeping every raw forecast fixed."""
    records = forecast["origins"]
    valid = np.flatnonzero([o["cells"] for o in records])
    budgets = list(forecast["budgets"])
    blocks = []
    for dropped in valid:
        remaining = valid[valid != dropped]
        matches, alignment = _budget_alignment(records, remaining, budgets, predictor)
        block = dict(dropped_origin=_origin_id(records, dropped), budget_alignment=alignment)
        if not remaining.size or not all(matches.values()):
            status = ("unestimable_unmatched_achieved_budget" if remaining.size else "no_remaining_origins")
            blocks.append(dict(**block, status=status,
                               ff=None, declarations=None, fa=None, achievable=None))
            continue
        policy, strata = _envelope_policy(
            "option_b_regime_envelope", records, matches, forecast["raw"], predictor,
            budgets, forecast["rms_train"], forecast["activity"])
        score = _sufficiency(policy["decisions"], budgets, actual)
        group = next(iter(strata.values()))  # Activity and hence the split are shared by layouts.
        blocks.append(dict(**block, stratum=group["stratum"], by_budget=group["by_budget"],
                           origins=group["origins"], ff=score["false_feasible"],
                           declarations=score["declarations"], fa=score["false_abstain"],
                           achievable=score["achievable"]))
    return dict(blocks=blocks, max_delete_one_ff=max(
        (b["ff"] for b in blocks if b["ff"] is not None), default=None))


def paired_excess(calls_b, calls_a, budgets, actual, capacity):
    """Difference in sensors among shared successes, with separate coverage changes."""
    sizes = list(budgets)

    def successes(calls):
        result = {}
        for call in calls:
            name, eps, k = call["placement"], call["epsilon"], call["effective_b"]
            if k is not None and actual[name][sizes.index(k)] <= eps:
                result[name, eps] = k
        return result

    b, a = successes(calls_b), successes(calls_a)
    shared = b.keys() & a.keys()
    mean = float(np.mean([b[key] - a[key] for key in shared])) if shared else None
    return dict(mean_paired_excess=mean, n_shared_successes=len(shared),
                newly_served_by_b=len(b.keys() - a.keys()), lost_vs_a=len(a.keys() - b.keys()),
                paired_excess_pct_of_capacity=100 * mean / capacity if shared and capacity else None)


def _recency_equivalence(option_b, other, distinct):
    """Compare upper bounds, threshold actions and median-optimal layouts directly."""
    differences = np.array([np.abs(np.asarray(curve)[distinct] - np.asarray(other["upper"][name])[distinct])
                            for name, curve in option_b["upper"].items()])
    calls = {(c["placement"], c["ratio"]): c["effective_b"] for c in other["decisions"]}
    actions = sum(c["effective_b"] == calls[c["placement"], c["ratio"]] for c in option_b["decisions"])
    layouts = sum(option_b["chosen_layouts"][i] == other["chosen_layouts"][i] for i in distinct)
    return dict(upper_bound_exact_match_count=int(np.count_nonzero(differences == 0)),
                upper_bound_total=differences.size, max_abs_upper_diff=float(differences.max()),
                decision_exact_match_count=actions, decision_total=len(calls),
                median_layout_exact_match_count=layouts, median_layout_total=len(distinct))


def score_q3_three_endpoints(forecast, actual):
    """Compare point errors, layout regret per achieved budget, and layout-threshold queries."""
    budgets = list(forecast["budgets"])
    rms = forecast["rms_train"]
    truth = {name: np.asarray(actual[name], float) for name in (*a.LAYOUTS, "P2_std")
             if name in forecast["raw"]}
    distinct = np.flatnonzero(_distinct(budgets))
    oracle = [min(truth, key=lambda name: truth[name][i]) for i in distinct]
    points, choices, sufficiency = [], [], []
    policies = {(p["predictor"], p["method"]): p for p in forecast["policies"]}
    for policy in forecast["policies"]:
        key = dict(method=policy["method"], predictor=policy["predictor"])
        calls = policy["decisions"]
        by_layout = {name: _sufficiency([c for c in calls if c["placement"] == name], budgets, truth)
                     for name in policy["point"]}
        summary = dict(**key, **_sufficiency(calls, budgets, truth), by_layout=by_layout,
                       shift_stratification=policy.get("shift_stratification", dict(
                           origin_activity_percentiles=[], calibration_block_count=0,
                           block_length_steps=[], delete_one_decision_stable=False)))
        sufficiency.append(summary)
        if policy["method"] == "option_b_regime_envelope":
            predictor = policy["predictor"]
            summary["recency_equivalence"] = {
                method: _recency_equivalence(policy, policies[predictor, method], distinct)
                for method in ("latest_three_max", "all_six_max") if (predictor, method) in policies}
            for label, method in (("option_a", "option_a_partial_pool"), ("pooled", "pooled_legacy")):
                if (predictor, method) in policies:
                    summary["paired_excess_vs_" + label] = paired_excess(
                        calls, policies[predictor, method]["decisions"], budgets, truth, forecast.get("capacity"))
            if "origins" in forecast:
                summary["delete_one_block_sensitivity"] = delete_one_block_sensitivity(
                    forecast, truth, predictor)
        # The maximum controls benchmark threshold decisions only.
        if policy["method"] in ("latest_three_max", "all_six_max"):
            continue
        for name, curve in policy["point"].items():
            error = np.abs(np.asarray(curve) - truth[name])
            width, discrete = pf.curve_mean(budgets, error)
            points.append(dict(**key, placement=name, wMAE=width, discrete_mae=discrete,
                               wNRMSE=width / rms if rms else None, forecast=curve, actual=truth[name]))
        chosen = [policy["chosen_layouts"][i] for i in distinct]
        realized = np.array([truth[name][i] for i, name in zip(distinct, chosen, strict=True)])
        best = np.array([truth[name][i] for i, name in zip(distinct, oracle, strict=True)])
        row = dict(**key, budgets=len(distinct), chosen=chosen, oracle=oracle,
                   exact_oracle=sum(x == y for x, y in zip(chosen, oracle, strict=True)),
                   mean_regret=np.mean(realized - best))
        for name in ("P2_phys", "MI"):
            row["regret_vs_fixed_" + name] = (np.mean(realized - truth[name][distinct])
                                              if name in truth else None)
        choices.append(row)
    return dict(point_forecasts=points, layout_selection=choices, budget_sufficiency=sufficiency)


def rewire_physical_preserving_components(W_sym, rng, swaps_per_edge=10):
    """Attempt a fixed number of double-edge switches per component, keeping edge weights."""
    w = W_sym.toarray() if sparse.issparse(W_sym) else np.asarray(W_sym)
    return _physical_swaps(w, rng, swaps_per_edge)[0]


def _physical_swaps(W_sym, rng, swaps_per_edge=10):
    csr = sparse.issparse(W_sym)
    if csr:
        invalid = (W_sym != W_sym.T).nnz or (W_sym.data < 0).any()
    else:
        invalid = not np.array_equal(W_sym, W_sym.T) or np.any(W_sym < 0)
    if invalid:
        raise ValueError("Expected a symmetric nonnegative physical layer")
    graph = nx.from_scipy_sparse_array(W_sym) if csr else nx.from_numpy_array(W_sym)
    graph.remove_edges_from(list(nx.selfloop_edges(graph)))
    accepted = attempts = 0
    for nodes in list(nx.connected_components(graph)):
        edges = list(graph.subgraph(nodes).edges())
        m = len(edges)
        if m < 2 or 2 * m == len(nodes) * (len(nodes) - 1):
            continue
        attempts += swaps_per_edge * m
        for i, j, flip in rng.integers((m, m, 2), size=(swaps_per_edge * m, 3)):
            u, v = edges[i]
            x, y = edges[j]
            if flip:
                x, y = y, x
            if len({u, v, x, y}) < 4 or graph.has_edge(u, y) or graph.has_edge(x, v):
                continue
            weights = graph[u][v], graph[x][y]
            new = [(u, y), (x, v)]
            graph.remove_edges_from([edges[i], edges[j]])
            graph.add_edges_from([(u, y, weights[0]), (x, v, weights[1])])
            # The two new links connect all four endpoints iff u still reaches v.
            if not nx.has_path(graph, u, v):
                graph.remove_edges_from(new)
                graph.add_edges_from([(u, v, weights[0]), (x, y, weights[1])])
                continue
            edges[i], edges[j] = new
            accepted += 1
    out = (sparse.csr_matrix(nx.to_scipy_sparse_array(graph, format="csr")) if csr
           else nx.to_numpy_array(graph, dtype=W_sym.dtype))
    return out, accepted, attempts


def _rewiring_trials(W_phys, n_seeds, seed):
    if n_seeds < 1:
        raise ValueError("At least one rewiring is required")
    if sparse.issparse(W_phys):
        w = sparse.csr_matrix(W_phys, copy=True)
        w.setdiag(0)
        w.eliminate_zeros()
        w.sort_indices()
        u, v = sparse.triu(w, 1).nonzero()
    else:
        w = np.array(W_phys, copy=True)
        np.fill_diagonal(w, 0)
        u, v = np.nonzero(np.triu(w, 1))
    strength = w.sum(1)
    for trial in np.random.SeedSequence(seed).spawn(n_seeds):
        draw, accepted, attempts = _physical_swaps(w, np.random.default_rng(trial))
        turnover = np.mean(draw[u, v] == 0) if len(u) else 0.
        shift = np.abs(draw.sum(1) - strength).sum() / strength.sum() if len(u) else 0.
        yield draw, (accepted, attempts, turnover, shift)


def _rewiring_summary(trials):
    accepted, attempts, turnover, shift = zip(*trials, strict=True)
    accepted, attempts = sum(accepted), sum(attempts)
    return dict(n_seeds=len(trials), swaps_accepted=accepted, swaps_attempted=attempts,
                swap_acceptance_rate=accepted / attempts if attempts else None,
                edge_turnover_fraction=np.mean(turnover), weighted_strength_shift=np.mean(shift))


def rewiring_diagnostics(W_phys, n_seeds=25, seed=20261223):
    """Acceptance per proposal, fraction of original edges lost and relative L1 strength change."""
    return _rewiring_summary([stats for _, stats in _rewiring_trials(W_phys, n_seeds, seed)])


def physical_only_bandwidth(Z_train, W_phys, *, sparse_graph_layers: bool = False):
    """95% energy bandwidth of the standardized training signals on the physical layer alone."""
    if not _has_routing(W_phys):
        return None
    if sparse_graph_layers:
        lap = spectral.sparse_laplacian(W_phys)
        return spectral.sparse_basis_and_bandwidth(lap, Z_train, graph=W_phys)[2]["k_resolved"]
    w = W_phys.toarray() if sparse.issparse(W_phys) else W_phys
    evals, basis = spectral._eigh(spectral._laplacian(w))
    return spectral._k95(spectral._energy(Z_train.T @ Z_train, basis), evals)


def _validation_grams(Z_val, supported_mask):
    """Use Phase 2A's primary Q1 definition and retain its supported-only sensitivity."""
    gram = Z_val.T @ Z_val
    grams = [gram]
    keep = np.asarray(supported_mask, bool)
    if not keep.all():
        grams.append(np.where(keep[:, None] & keep, gram, 0.))
    if grams[-1].trace() <= 0:
        raise ValueError("No validation energy on training-supported sites")
    return grams


def matched_physical_rewiring_control(rep, W_sym, Z_val, supported_mask, n_seeds=25, seed=20261223,
                                      *, sparse_graph_layers: bool = False):
    """Share physical null draws across bandwidths. K_phys retains its legacy K_std meaning."""
    if not _has_routing(W_sym):
        return dict(status=NO_ROUTING, n_edges=0, K_phys_only=None)
    grams = _validation_grams(Z_val, supported_mask)
    k, k_phys = (rep.metrics[key] for key in ("K_optw", "K_std"))
    k_only = rep.metrics.get("K_phys_only")
    width = max(k, k_phys, k_only or 0)

    def retention(w):
        lap = spectral.sparse_laplacian(w) if sparse_graph_layers else spectral._laplacian(w)
        values, basis = spectral._fixed_spectrum(lap, width, graph=w)
        energy = np.array([spectral._energy(g, basis) for g in grams])
        # Use one eigensolve and one projection per view for all three ranks.
        for rank in {k, k_phys, k_only} - {None}:
            tied = spectral._tied(values, rank)
            if rank < len(values) and tied[rank]:
                energy[:, tied] = energy[:, tied].mean(axis=1, keepdims=True)
        return energy[:, :width].cumsum(axis=1)

    w = sparse.csr_matrix(W_sym) if sparse_graph_layers else (
        W_sym.toarray() if sparse.issparse(W_sym) else W_sym)
    original = retention(w)
    samples = _rewiring_trials(w, n_seeds, seed)
    draws, trials = zip(*((retention(w), info) for w, info in samples), strict=True)
    draws = np.array(draws)

    def summary(width, view):
        observed, null = original[view, width - 1], draws[:, view, width - 1]
        if width == len(grams[view]):
            observed, null = 1., np.ones(n_seeds)
        return dict(K=width, physical_only_retention=observed, rewired_1layer_mean=null.mean(),
                    rewired_1layer_std=null.std(), rewired_1layer_q05=np.quantile(null, .05),
                    rewired_1layer_q95=np.quantile(null, .95), delta_mean=observed - null.mean(),
                    # Equal projectors count as ties despite eigensolver roundoff.
                    empirical_p_value=(1 + np.count_nonzero(null >= observed - 1e-12)) / (n_seeds + 1),
                    n_seeds=n_seeds, component_preserved=True)

    def at_widths(view):
        result = dict(K_optw=k, K_phys=k_phys, **summary(k, view))
        if k_phys != k:
            result["at_K_phys"] = summary(k_phys, view)
        if k_only is not None:
            result.update(K_phys_only=k_only, at_K_phys_only=summary(k_only, view))
        return result

    result = at_widths(0)
    result["rewiring_diagnostics"] = _rewiring_summary(trials)
    if len(grams) > 1:
        result["supported_only"] = at_widths(1)
    return result


def _has_routing(graph):
    return graph is not None and (graph.nnz > 0 if sparse.issparse(graph) else np.any(graph))


def directed_operator_laplacians(W_phys_directed, W_phys_sym, *, sparse_graph_layers: bool = False):
    """Global scaling retains distance weights at single outlets. Keep the legacy output key."""
    if not _has_routing(W_phys_directed):
        return {}
    w = sparse.csr_matrix(W_phys_directed, dtype=float, copy=True)
    positive = w.data[w.data > 0]
    if positive.size:
        w /= np.median(positive)
    total = w + w.T
    n = w.shape[0]
    lap = sparse.diags(np.asarray(total.sum(1)).ravel()) - total
    residual = sparse.eye(n, format="csr") - w / (w.sum(1).max() or 1.)
    if sparse_graph_layers:
        symmetric = spectral.sparse_laplacian(W_phys_sym)
        if positive.size:
            lap /= sparse.linalg.eigsh(lap, k=1, which="LA", return_eigenvectors=False,
                                       v0=np.random.default_rng(20261222).normal(size=n))[0]
    else:
        sym = W_phys_sym.toarray() if sparse.issparse(W_phys_sym) else np.asarray(W_phys_sym)
        symmetric = spectral._laplacian(sym)
        lap, residual = lap.toarray(), residual.toarray()
        if positive.size:
            lap /= linalg.eigvalsh(lap, subset_by_index=(n - 1, n - 1))[0]
    distance = .5 * (lap + residual.T @ residual)
    # Uniform restart makes the two Chung routing operators dense.
    return dict(symmetric=symmetric,
                forward_directed=spectral.directed_routing_laplacian(W_phys_directed),
                reversed_directed=spectral.directed_routing_laplacian(W_phys_directed.T),
                travel_time_weighted_directed=distance)


def crossed_directed_factorial(train, fit, val, rotations, *, weight=.25, fusion="covariance",
                               beta=.01):
    """Cross symmetric and forward priors at fixed fusion. Contrasts are forward minus symmetric.

    Share each placement order across decoders. The reversed, distance-weighted and graph-free
    reference cells each use the same prior for placement and decoding.
    """
    trial = _directed_designs(train, fit, rotations, weight, fusion, beta)
    if trial is None:
        return dict(directed_controls_status=NO_ROUTING)
    return _score_directed_designs(fit, val, rotations, trial)


def _directed_designs(train, fit, rotations, weight=.25, fusion="covariance", beta=.01):
    if not 0 < weight <= 1 or fusion == "lw":
        raise ValueError("The crossed operators require nonzero graph fusion")
    laps = directed_operator_laplacians(
        train.W_phys_directed, train.W_phys,
        sparse_graph_layers=getattr(fit, "realized_backend", "dense") == "sparse_csr")
    if not laps:
        return None
    laps["distance_weighted_directed"] = laps.pop("travel_time_weighted_directed")
    _, lw = pl.ledoit_wolf(fit.z)
    precision = pl._inverse(lw) if fusion.startswith("precision") else None
    covs = {name: pl._fused(lw, precision, lap, fusion, weight, beta) for name, lap in laps.items()}
    covs["graph_free"] = lw
    weights = {"P2_phys": fit.target_var, "P2_std": fit.support.astype(float)}
    designs = []
    for rotation in rotations:
        pool = np.setdiff1d(np.flatnonzero(fit.support), rotation["held"])
        limit = max(a._budgets(rotation))
        designs.append({layout: {op: pl.a_optimal(cov, pool, max_budget=limit, target_weights=w)
                                 for op, cov in covs.items()}
                        for layout, w in weights.items()})

    return SimpleNamespace(orders=designs, covs=covs, params=dict(weight=weight, fusion=fusion, beta=beta))


def _score_directed_designs(fit, val, rotations, trial):
    main = ("symmetric", "forward_directed")
    symmetric, forward = main
    cells, contrasts = [], []
    model = copy(fit)
    for i, (rotation, layouts) in enumerate(zip(rotations, trial.orders, strict=True)):
        held, sizes = np.asarray(rotation["held"]), a._budgets(rotation)
        for layout, orders in layouts.items():
            curves = {}
            for placement_op, order in orders.items():
                decoders = main if placement_op in main else (placement_op,)
                for decoder_op in decoders:
                    model.decoder = trial.covs[decoder_op]
                    scores = a._curve(model, val.y, val.mask, held, order, sizes)
                    curves[placement_op, decoder_op] = scores
                    cells.extend(dict(placement_op=placement_op, decoder_op=decoder_op, rotation=i,
                                      placement=layout, **size, **score)
                                 for size, score in zip(rotation["budgets"], scores, strict=True))
            for fixed in main:
                for axis, base, changed in (
                        ("placement", curves[symmetric, fixed], curves[forward, fixed]),
                        ("decoder", curves[fixed, symmetric], curves[fixed, forward])):
                    for size, old, new in zip(rotation["budgets"], base, changed, strict=True):
                        row = dict(axis=axis, fixed_op=fixed, rotation=i, placement=layout, **size)
                        for metric in ("rmse", "equal_site_standardized_rmse"):
                            row["delta_" + metric] = (new[metric] - old[metric]
                                                      if old[metric] is not None else None)
                        contrasts.append(row)
    return dict(**trial.params, cells=cells, contrasts=contrasts)


def _fit_directed(train, fit, selection, rotations):
    """Use each physical operator directly as the graph prior at the two frozen fusion settings."""
    controls = {}
    k = fit.basis.metrics["K_optw"]
    laps = directed_operator_laplacians(train.W_phys_directed, train.W_phys,
                                       sparse_graph_layers=selection.get("sparse_graph_layers", False))
    for name, lap in laps.items():
        decoder = pl.fit_covariance(fit.z, lap, selection["decoder_covariance"]).std
        placement = decoder
        if selection["placement_covariance"] != selection["decoder_covariance"]:
            placement = pl.fit_covariance(fit.z, lap, selection["placement_covariance"]).std
        basis = spectral._fixed_modes(lap, k, graph=train.W_phys if name == "symmetric" else None)
        controls[name] = dict(decoder=decoder, basis=basis, K_optw=k)
        for rotation in rotations:
            candidates = np.setdiff1d(np.flatnonzero(fit.support), rotation["held"])
            rotation["directed_orders"][name] = {
                layout: pl.a_optimal(placement, candidates, max_budget=max(a._budgets(rotation)),
                                     target_weights=weights)
                for layout, weights in (("P2_phys", fit.target_var), ("P2_std", fit.support.astype(float)))}
    return controls


def evaluate_directed_operators(fit, val, rotations, Z_val=None):
    """Q1 and D1 validation for all pre-fitted physical operators and sentinel draws."""
    if not fit.directed:
        return {}
    if Z_val is None:
        Z_val = a._later(fit, val.y, val.mask)
    grams = _validation_grams(Z_val, fit.support)
    results = {}
    for name, op in fit.directed.items():
        model = copy(fit)
        model.decoder = op["decoder"]
        rows = []
        for i, rotation in enumerate(rotations):
            for layout, order in rotation["directed_orders"][name].items():
                curve = a._curve(model, val.y, val.mask, np.asarray(rotation["held"]), order,
                                 a._budgets(rotation))
                rows.extend(dict(rotation=i, placement=layout, **size, **score)
                            for size, score in zip(rotation["budgets"], curve, strict=True))
        energy = [spectral._energy(gram, op["basis"]).sum() for gram in grams]
        results[name] = dict(K_optw=op["K_optw"], retention=energy[0],
                             retention_supported_only=energy[-1], rotations=rows)
    return results


def _params(row):
    return {k: row[k] for k in ("fusion", "weight", "beta")}


def select_objective_specific_covariances(cv_records):
    """Preserve Phase 2A's common-target loss for each placement and its joint criterion."""
    eligible = [row for row in cv_records if not row.get("ablation", False)]
    return {name: _params(min(eligible, key=lambda row: row[metric]))
            for name, metric in (("P2_phys_only_cv", "P2_phys_mse"),
                                 ("P2_std_only_cv", "P2_std_mse"), ("joint_cv", "placement_mse"))}


def tune_standardized_p2_covariance(train, candidates, selection):
    """Recreate the two Phase 2A placement folds, including their fixed common targets."""
    stops = selection["selection_stops"]
    n = train.y.shape[1]
    held = np.setdiff1d(np.arange(n), candidates)
    budgets = np.ceil(n * np.array([.05, .10])).astype(int)

    def folds():
        for start, end in zip(stops[1:3], stops[2:4], strict=True):
            fit = a._prefix(train, start)
            lap = a._selected_laplacian(fit.z, train.W_phys, selection)
            valid = train.mask[start:end] & np.isfinite(train.y[start:end])
            hold = a._later(fit, train.y[start:end], valid)
            yield pl._CVFold(fit.z, hold, valid, fit.sd, lap, candidates, fit.mu,
                             train.nonnegative, fit.support, fit.target_var, held)

    return pl.select_standardized_p2_cv(folds(), selection["decoder_covariance"], budgets)


def tune_independent_mi_covariance(train, candidates, selection):
    """Search the non-ablation grid with MI layouts, holding the Phase 2A D1 decoder fixed."""
    stops = selection["selection_stops"]
    n = train.y.shape[1]
    held = np.setdiff1d(np.arange(n), candidates)
    budgets = np.ceil(n * np.array([.05, .10])).astype(int)
    rows = [dict(**params, folds=[]) for params in pl.CV_GRID]
    for start, end in zip(stops[1:3], stops[2:4], strict=True):
        fit = a._prefix(train, start)
        if issue := _support_issue(start, fit.support):
            return issue
        lap = a._selected_laplacian(fit.z, train.W_phys, selection)
        decoder = pl.fit_covariance(fit.z, lap, selection["decoder_covariance"]).std
        valid = train.mask[start:end] & np.isfinite(train.y[start:end])
        hold = a._later(fit, train.y[start:end], valid)
        pool = pl.eligible_candidates(candidates, fit.support)
        observed = valid[:, held]
        scaled = observed & fit.support[held]
        for matrix, row, cv in zip(pl._cv_matrices(fit.z, lap), rows, selection["cv"], strict=True):
            if cv["ablation"]:
                continue
            order = pl.mi_greedy(matrix, pool, max_budget=max(budgets))
            physical, standard = [], []
            for size in budgets:
                sites = order[:size]
                pred = conditional_predict(decoder, sites, hold[:, sites], valid[:, sites], targets=held)
                pred[:, ~fit.support[held]] = 0.
                if train.nonnegative:
                    np.maximum(pred, -fit.mu[held] / fit.sd[held], out=pred)
                error = pred - hold[:, held]
                physical.append(np.mean((error * fit.sd[held])[observed]**2))
                if scaled.any():
                    standard.append(b._equal_site_rmse(error, scaled)**2)
            row["folds"].append(dict(fit_rows=start, hold_rows=end - start,
                                     eval_targets=held.tolist(), common_cells=int(observed.sum()),
                                     MI_phys_mse=np.mean(physical),
                                     MI_std_mse=np.mean(standard) if standard else None))
    rows = [row for row in rows if row["folds"]]
    result = dict(cv=rows)
    for objective in ("phys", "std"):
        key = f"MI_{objective}_mse"
        for row in rows:
            losses = [f[key] for f in row["folds"] if f[key] is not None]
            row[key] = np.mean(losses) if losses else None
        result[f"MI_indep_{objective}_cv"] = (_params(min(rows, key=lambda r: r[key]))
                                              if rows[0][key] is not None else None)
    return result


def fair_placement_orders(cov_std, scale, supported_mask, candidate_idx, held, max_budget, meta,
                          *, n_random_seeds=10, seed=20261223):
    """Two declared-H upper bounds and train-only heuristics on the eligible pool."""
    eligible = pl.eligible_candidates(candidate_idx, supported_mask)
    eligible = eligible[~np.isin(eligible, held)]
    limit = min(max_budget, len(eligible))
    weights = np.zeros(len(scale))
    weights[held] = np.square(scale[held]) * supported_mask[held]

    def descending(values):
        scores = np.asarray(values, float)[eligible]
        return eligible[np.lexsort((eligible, -scores))[:limit]]

    orders = dict(MI_target_sentinel=pl.mi_greedy(cov_std, eligible, limit, target_idx=held),
                  P2_target_phys=pl.a_optimal(cov_std, eligible, max_budget=limit, target_weights=weights),
                  top_var=descending(np.square(scale)))
    if meta.get("drainage_area_km2") is not None:
        area = np.asarray(meta["drainage_area_km2"], float)
        known = np.isfinite(area) & (area > 0)
        if np.count_nonzero(known[eligible]) >= 2:
            orders["top_area"] = descending(np.where(known, area, -np.inf))
    for i in range(n_random_seeds):
        orders[f"random_repeated_{i}"] = np.random.default_rng(seed + i).permutation(eligible)[:limit]
    return orders


def _fit_rotations(train, fit, pairs, requested, choices, n_random_seeds):
    """Cross both P2 objectives with each covariance choice using one decoder throughout."""
    rotations = []
    matrices, cache = {}, {}
    for key, params in choices.items():
        if params is None:
            continue
        identity = tuple(params[k] for k in ("fusion", "weight", "beta"))
        if identity not in cache:
            cache[identity] = pl.fit_covariance(fit.z, fit.basis.L, params).std
        matrices[key] = cache[identity]
    joint = matrices["joint_cv"]
    for pool, held in pairs:
        eligible = pl.eligible_candidates(pool, fit.support)
        sizes = [pl.budget_record(req, len(eligible)) for req in requested]
        limit = sizes[-1]["effective_b"]
        alpha = alpha_objective_sweep(joint, fit.sd, fit.support, pool, limit)
        orders = fair_placement_orders(joint, fit.sd, fit.support, pool, held, limit,
                                       train.metadata, n_random_seeds=n_random_seeds)
        orders.update(P2_phys=alpha[1.], P2_std=alpha[0.],
                      MI=pl.mi_greedy(joint, eligible, limit), random=orders["random_repeated_0"])
        cv = {name: "joint_cv" for name in ("P2_phys", "P2_std", "MI", "MI_target_sentinel",
                                            "P2_target_phys")}
        for objective in ("phys", "std"):
            mi = f"MI_indep_{objective}"
            if mi + "_cv" in matrices:
                cv[mi] = mi + "_cv"
                matrix = matrices[cv[mi]]
                orders[mi] = orders["MI"] if matrix is joint else pl.mi_greedy(matrix, eligible, limit)
            key = f"P2_{objective}_only_cv"
            for layout, w in (("P2_phys", fit.target_var), ("P2_std", fit.support.astype(float))):
                name = f"{layout}__{key}"
                cv[name] = key
                orders[name] = (orders[layout] if matrices[key] is joint else
                                pl.a_optimal(matrices[key], eligible, max_budget=limit, target_weights=w))
        rotations.append(dict(held=held, capacity=len(eligible), budgets=sizes, orders=orders,
                              covariance_cv=cv, alpha_orders={str(k): v for k, v in alpha.items()},
                              directed_orders={}))
    # Compare placements over the same sentinel draws, including for sparse area records.
    if any("top_area" not in r["orders"] for r in rotations):
        for rotation in rotations:
            rotation["orders"].pop("top_area", None)
    return rotations


def _random_summary(curves, rotation, index):
    trials = [scores for name, scores in curves.items() if name.startswith("random_repeated_")]
    rows = []
    for j, size in enumerate(rotation["budgets"]):
        row = dict(rotation=index, **size, n_random_seeds=len(trials))
        for metric in ("rmse", "equal_site_standardized_rmse"):
            values = [trial[j][metric] for trial in trials if trial[j][metric] is not None]
            row[metric] = (dict(mean=np.mean(values), std=np.std(values), min=min(values), max=max(values))
                           if values else None)
        rows.append(row)
    return rows


def calendar_plan(t, first_weather_stop=None):
    """Exclusive offsets shared by graph materialization, selection and replay."""
    if t < 24:
        raise ValueError("Too few calendar rows for chronological selection and calibration")
    cv = [t * i // 12 for i in (3, 4, 5, 6)]
    if first_weather_stop is not None and first_weather_stop > cv[0]:
        start = int(first_weather_stop)
        end = max(t // 2, start + 3)
        if end > t - 3:
            raise ValueError("Insufficient history after the first weather cutoff")
        cv = [start + (end - start) * i // 3 for i in range(4)]
    remaining = t - cv[-1]
    intervals = min(7, max(3, remaining // 4))
    stops = [cv[-1] + remaining * i // intervals for i in range(intervals + 1)]
    return cv, stops


def _training_plan(train, held, origin_weather_graphs):
    return calendar_plan(len(train.y), min(origin_weather_graphs) if origin_weather_graphs else None)


def scaling_metadata(train, panel, meta=None, roster=None):
    """Normalize native cutoff metadata before replacing grid-specific counts and status."""
    info = {**train.metadata, **(meta or {})}
    info.setdefault("panel_id", panel or info.get("panel"))
    panel = panel or info["panel_id"]
    target = roster.get("prior_use_crosswalk", {}).get(panel, {}) if roster is not None else {}
    raw = info.get("raw_roster_count", info.get("n_candidates"))
    if raw is None:
        # Hydrology keeps inventory counts in the manifest rather than meta.npz.
        raw = info.get("calendar_audit", {}).get("candidate_sites")
    if raw is None:
        raw = info.get("raw_sites", info.get("inventory_ml", target.get("raw_roster_count", len(train.site_ids))))
    start, end = info.get("val_date_range", (info.get("window_start", info.get("val_start")),
                                              info.get("window_end", info.get("val_end"))))
    info.update(domain=train.domain, unit=train.unit, raw_roster_count=raw,
                window_start=start, window_end=end)
    info.setdefault("provider", next(exposure_ledger._providers(info), info.get("dataset", info.get("source"))))
    info.setdefault("parent_group", info["provider"])
    thinning = info.get("is_l2_derived_thinning", target.get("is_l2_derived_thinning", False))
    if not isinstance(thinning, (bool, np.bool_)):
        raise ValueError(f"{panel}: expected boolean is_l2_derived_thinning")
    info["is_l2_derived_thinning"] = bool(thinning)
    if info.get("status") not in (None, "ok"):
        info.setdefault("exposure_status", info["status"])
    if target:
        info.update(roster_sha256=roster["roster_sha256"], role=target["role"])
        for field in ("level", "partition_commitment_sha256", "window_id", "exposure_status",
                      "embargo_status", "original_embargo_status"):
            if field in target:
                info.setdefault(field, target[field])
    return info


def resolve_committed_rotations(train, panel, roster, *, meta=None):
    """Validate the full station partition before support filtering the installation pool."""
    info = scaling_metadata(train, panel, meta, roster)
    ids = np.asarray(train.site_ids, str)
    target = roster.get("prior_use_crosswalk", {}).get(panel)
    if (not target or target.get("panel_id") != panel or target.get("eligible_site_count") != len(ids)
            or target.get("site_ids") != ids.tolist()
            or [site["station_id"] for site in target["sites"]] != ids.tolist()
            or any(target.get(k) != info.get(k) for k in (
                "panel_id", "variable", "window_start", "window_end", "raw_roster_count",
                "level", "is_l2_derived_thinning"))):
        raise ValueError(f"{panel}: roster does not match the target panel and window")
    novel = target["role"] == "incremental_novel_target"
    key = "novel_sentinel_rotations" if novel else "sentinel_rotations"
    draws = roster.get(key, {}).get(panel)
    if not draws or [draw.get("rotation") for draw in draws] != [0, 1, 2]:
        raise ValueError(f"{panel}: expected three committed rotations")
    unused = set(target["novel_target_site_ids"] if novel else ids)
    groups = info.get("voltage_group_ids", info.get("group_ids"))
    committed_groups = [site.get("group_id") for site in target["sites"]]
    if groups is not None and not np.array_equal(groups, committed_groups):
        raise ValueError(f"{panel}: group membership differs from roster")
    if any(g is not None for g in committed_groups):
        groups = committed_groups
    pairs = []
    for draw in draws:
        held = np.asarray(draw.get("held_indices", []))
        pool = np.asarray(draw.get("pool_indices", []))
        if (held.ndim != 1 or pool.ndim != 1 or not held.size or not pool.size
                or held.dtype.kind not in "iu" or pool.dtype.kind not in "iu"
                or not np.array_equal(np.sort(np.r_[pool, held]), np.arange(len(ids)))
                or ids[held].tolist() != draw.get("held_site_ids")
                or ids[pool].tolist() != draw.get("candidate_site_ids")
                or not unused.issuperset(ids[held])):
            raise ValueError(f"{panel}: invalid or reused committed sentinel assignment")
        if groups is not None and np.intersect1d(np.asarray(groups)[held], np.asarray(groups)[pool]).size:
            raise ValueError(f"{panel}: committed sentinel assignment splits a group")
        unused.difference_update(ids[held])
        pairs.append((pool, held))
    return pairs


def check_roster_support(fit, panel, roster):
    if roster is not None:
        target = roster["prior_use_crosswalk"][panel]
        if not np.array_equal(fit.support, [site["supported"] for site in target["sites"]]):
            raise ValueError(f"{panel}: training support changed since roster commitment")


def selection_cohort(train, origin_weather_graphs, *, panel=None, roster=None, meta=None):
    """Use the same early graph and grouped sentinel draws for selection and diagnostics."""
    selection_train = copy(train)
    if origin_weather_graphs:
        selection_train.W_phys = origin_weather_graphs[min(origin_weather_graphs)]
    if roster is not None:
        return selection_train, resolve_committed_rotations(train, panel, roster, meta=meta)
    groups = train.metadata.get("voltage_group_ids", train.metadata.get("group_ids"))
    pairs = pl.sentinel_rotations(train.site_ids, selection_train.W_phys, train.coords,
                                  stratify_all=True, group_ids=groups)
    return selection_train, pairs


def _final_fit(train, selection):
    fit = a._prefix(train, len(train.y))
    fit.directed_controls_status = "not_applicable"
    if train.domain == "hydrology":
        fit.directed_controls_status = "available" if _has_routing(train.W_phys_directed) else NO_ROUTING
    sparse_graph_layers = selection.get("sparse_graph_layers", False)
    fit.basis = spectral.fit_representation(fit.filled, train.W_phys, selection["weights"],
                                            selection["best_single"], mu=fit.center, sd=fit.sd,
                                            sparse_graph_layers=sparse_graph_layers)
    fit.realized_backend = "sparse_csr" if sparse.isspmatrix_csr(fit.basis.L) else "dense"
    k_only = physical_only_bandwidth(fit.z, train.W_phys, sparse_graph_layers=sparse_graph_layers)
    fit.physical_topology_status = "available" if k_only is not None else NO_ROUTING
    fit.basis.metrics.update(K_phys_only=k_only, physical_topology_status=fit.physical_topology_status)
    fit.cov = pl.fit_covariance(fit.z, fit.basis.L, selection["decoder_covariance"])
    fit.decoder = fit.cov.std
    return fit


def _topology_status(fit):
    return dict(directed_controls_status=fit.directed_controls_status,
                physical_topology_status=fit.physical_topology_status,
                K_phys_only=fit.basis.metrics["K_phys_only"])


def is_feederbw(train, panel=None):
    """Identify FeederBW by panel name or the source recorded in its training split."""
    meta = train.metadata
    name = (panel or getattr(train, "panel", None) or meta.get("panel_id")
            or meta.get("panel") or meta.get("dataset"))
    if name:
        return name.lower() == "feederbw" or name.lower().startswith("feederbw_")
    return "voltage_grouping_cutoff_utc" in meta or meta.get("source") == "Netze BW, Zenodo 17831177"


def scaling_descriptors(train, fit, pairs, rotations, meta):
    """Build the same train-only descriptors for blind export and prospective evaluation."""
    ids = np.asarray(train.site_ids, str)
    scales = fit.sd[fit.support]
    denominator = len(train.y) * len(scales)
    missing = denominator - int(train.mask.sum(axis=0)[fit.support].sum())
    shared = {k: meta[k] for k in (
        "panel_id", "variable", "window_start", "window_end", "domain", "level", "dataset",
        "provider", "family", "parent_group", "ladder_id", "window_id", "raw_roster_count",
        "is_l2_derived_thinning", "partition_commitment_sha256") if k in meta}
    for k in ("role", "roster_sha256", "exposure_status", "embargo_status", "original_embargo_status"):
        shared[k] = meta.get(k)
    if shared.get("level") in ("L0", "L1"):
        shared["site_ids"] = ids.tolist()
    shared.update(unit=train.unit, t_train=len(train.y), supported_site_ids=ids[fit.support].tolist(),
                  d_eff=fit.basis.metrics["d_eff"], c_sigma=float(variance_concentration(scales)),
                  scale_cv=float(scales.std() / scales.mean()), missing_cells=missing,
                  missing_denominator=denominator, missing_rate=missing / denominator,
                  mask_rule_id=meta.get("mask_rule_id", "observed_finite_sentinels_supported_standardized"),
                  budget_convention=CANONICAL_BUDGET_CONVENTION)
    rows = []
    for i, ((pool, held), rotation) in enumerate(zip(pairs, rotations, strict=True)):
        candidates = pl.eligible_candidates(pool, fit.support)
        grid = rotation.get("scaling_grid")
        if grid is None:
            grid = canonical_budget_grid(len(candidates))
        cap = grid["max_budget_cap"]
        baseline = a._service(fit, train.y, train.mask, held, np.empty(0, dtype=int))
        row = dict(shared, **grid)
        row.update(rotation=i, n_nominal=len(ids), n_supported=len(scales), n_candidates=len(candidates),
                   installation_capacity=len(candidates), budgets=[0, *grid["effective_budgets"]],
                   baseline_scale=baseline["rmse"],
                   standardized_baseline_scale=baseline["equal_site_standardized_rmse"],
                   standardized_baseline_sites=baseline["standardized_sites"],
                   unsupported_targets=int((~fit.support[held]).sum()),
                   held_site_ids=ids[held].tolist(), candidate_site_ids=ids[candidates].tolist(),
                   installation_order={name: ids[rotation["orders"][name][:cap]].tolist()
                                       for name in ("P2_phys", "P2_std", "MI")})
        if row.get("partition_commitment_sha256"):
            row["descriptor_sha256"] = canonical_sha256(row)
        rows.append(row)
    return rows


def fit_prescale_mechanisms(train, origin_weather_graphs=None, *, panel=None, scaling_grid=None,
                            sparse_graph_layers: bool = False, roster=None, meta=None):
    """Build the new designs and all calibration forecasts before reading validation."""
    train = copy(train)
    train.mask = train.mask & np.isfinite(train.y)
    train.origin_weather_graphs = origin_weather_graphs
    if is_feederbw(train, panel) and not origin_weather_graphs:
        raise ValueError("FeederBW requires origin-specific weather graphs")
    t, n = train.y.shape
    meta = scaling_metadata(train, panel, meta, roster)
    panel = panel or meta["panel_id"]
    early, pairs = selection_cohort(train, origin_weather_graphs, panel=panel, roster=roster, meta=meta)
    pool, held = pairs[0]
    cv_stops, stops = _training_plan(train, held, origin_weather_graphs)
    if issue := _variation_issue(train, [t, *cv_stops[:-1], *stops[:-1]]):
        raise ValueError(issue["reason"])
    selection = a.select_models(early, pool, cv_stops, sparse_graph_layers=sparse_graph_layers)
    standard, cv_scores = tune_standardized_p2_covariance(early, pool, selection)
    if standard is None:
        raise ValueError("No observed supported common targets for standardized CV")
    fit = _final_fit(train, selection)
    check_roster_support(fit, panel, roster)
    joint_params = selection["placement_covariance"]
    joint = pl.fit_covariance(fit.z, fit.basis.L, joint_params).std
    tuned = joint if standard == joint_params else pl.fit_covariance(fit.z, fit.basis.L, standard).std
    requested = [(q * n + 99) // 100 for q in a.PERCENT]
    rotations = []
    for candidates, targets in pairs:
        eligible = pl.eligible_candidates(candidates, fit.support)
        sizes = [pl.budget_record(b, len(eligible)) for b in requested]
        rotation = dict(held=targets, capacity=len(eligible), budgets=sizes,
                        order_limit=sizes[-1]["effective_b"])
        if scaling_grid is not None:
            grid = scaling_grid(len(eligible))
            rotation["order_limit"] = max([rotation["order_limit"], *grid["effective_budgets"]])
            rotation["scaling_grid"] = grid
        rotations.append(rotation)
    permutations = _variance_designs(fit, rotations, joint)
    for i, (rotation, (candidates, _), draws) in enumerate(zip(rotations, pairs, permutations.orders,
                                                              strict=True)):
        eligible = pl.eligible_candidates(candidates, fit.support)
        limit = rotation["order_limit"]
        # The first draw is the unpermuted design. Share its endpoints across all controls.
        orders = dict(P2_phys=draws[0][1.], P2_std=draws[0][0.])
        orders["P2_std__true_std_cv"] = (orders["P2_std"] if tuned is joint else
            pl.a_optimal(tuned, eligible, max_budget=limit, target_weights=fit.support.astype(float)))
        if i == 0 or scaling_grid is not None:
            orders.update(MI=pl.mi_greedy(joint, eligible, limit),
                          random=np.random.default_rng(20261223 + i).permutation(eligible)[:limit])
        rotation["orders"] = orders
    if scaling_grid is not None:
        rows = scaling_descriptors(train, fit, pairs, rotations, meta)
        for rotation, row in zip(rotations, rows, strict=True):
            rotation["scaling_grid"] = row
    first = rotations[0]
    forecast = _calibrate(train, stops, selection, pool, held, requested, a.LAYOUTS, fit, first)
    directed = (_directed_designs(train, fit, rotations)
                if fit.directed_controls_status == "available" else None)
    params = dict(joint_cv=joint_params, true_std_cv=standard, decoder=selection["decoder_covariance"],
                  **_topology_status(fit),
                  realized_backend=fit.realized_backend, spectral=fit.basis.spectral,
                  weights=selection["weights"], best_single=selection["best_single"],
                  standardized_cv_scores=cv_scores, selection_stops=cv_stops, calibration_stops=stops)
    return SimpleNamespace(fit=fit, rotations=rotations, params=params, forecast=forecast,
                           permutations=permutations, directed=directed, W_phys=train.W_phys,
                           site_ids=np.asarray(train.site_ids, str))


def score_prescale_mechanisms(trial, val):
    """Compare the frozen designs on the same physical targets and validation masks."""
    fit, rotations = trial.fit, trial.rotations
    result = dict(parameters=trial.params, realized_backend=fit.realized_backend,
                  **_topology_status(fit),
                  standardized_placement=[], legacy_curves=[], canonical_curves=[],
                  variance_weight_permutation_control=_score_variance_designs(
                      fit, val, rotations, trial.permutations),
                  matched_rewiring=matched_physical_rewiring_control(
                      fit.basis, trial.W_phys, a._later(fit, val.y, val.mask), fit.support,
                      sparse_graph_layers=fit.realized_backend == "sparse_csr"))
    if trial.directed is not None:
        result["crossed_directed_factorial"] = _score_directed_designs(fit, val, rotations, trial.directed)
    for i, rotation in enumerate(rotations):
        actual = {}
        legacy = a._budgets(rotation)
        grid = rotation.get("scaling_grid")
        held = rotation["held"]
        positive = grid["effective_budgets"] if grid is not None else []
        sizes = sorted(set(legacy).union(positive))
        if grid is not None:
            climatology = a._service(fit, val.y, val.mask, held, np.empty(0, dtype=int))
        for name, order in rotation["orders"].items():
            # Evaluate overlapping counts once, preserving capped requests in the historical curve.
            if len(order) < max(sizes):
                raise ValueError(f"{name} order does not reach the largest evaluated budget")
            by_size = dict(zip(sizes, a._curve(fit, val.y, val.mask, held, order, sizes), strict=True))
            curve = [by_size[b] for b in legacy]
            errors = [row["rmse"] for row in curve]
            result["legacy_curves"].append(dict(
                budget_convention=LEGACY_BUDGET_CONVENTION, rotation=i, placement=name,
                requested_budgets=[s["requested_b"] for s in rotation["budgets"]],
                effective_budgets=legacy, errors=errors))
            if grid is not None:
                # The validation mask and training support are fixed across all budgets.
                rows = [climatology, *(by_size[b] for b in positive)]
                physical = [row["rmse"] for row in rows]
                result["canonical_curves"].append(dict(
                    grid, budget_convention=CANONICAL_BUDGET_CONVENTION, rotation=i, placement=name,
                    installation_order=trial.site_ids[order[:grid["max_budget_cap"]]].tolist(),
                    budgets=[0, *positive], errors=physical, physical_errors=physical,
                    standardized_errors=[row["equal_site_standardized_rmse"] for row in rows],
                    standardized_sites=climatology["standardized_sites"],
                    physical_cells=climatology["cells"]))
            if name in a.LAYOUTS:
                actual[name] = errors
            else:
                result["standardized_placement"].extend(
                    dict(rotation=i, placement=name, **size, **score)
                    for size, score in zip(rotation["budgets"], curve, strict=True))
        if i == 0:
            if "status" in trial.forecast:
                result["q3"] = {key: trial.forecast[key] for key in ("status", "reason", "budget_alignment")
                                if key in trial.forecast}
            elif actual["P2_phys"][0] is None:
                result["q3"] = dict(status="unestimable_no_validation_targets",
                                    reason="No observed validation targets for Q3",
                                    budget_alignment=trial.forecast["budget_alignment"])
            else:
                scores = score_q3_three_endpoints(trial.forecast, actual)
                result["q3"] = dict(capacity=rotation["capacity"], primary_predictor=pf.MASKED,
                                    budget_alignment=trial.forecast["budget_alignment"],
                                    challenger=pf.REPLAY, budget_sufficiency=scores["budget_sufficiency"])
    return result


def fit_panel(train, *, n_random_seeds=10, origin_weather_graphs=None, panel=None,
              allow_fixed_power_weather=False, sparse_graph_layers: bool = False, roster=None, meta=None):
    """Fit once on training and seal every rotation, model and deployment decision."""
    train = copy(train)
    train.mask = train.mask & np.isfinite(train.y)
    train.origin_weather_graphs = origin_weather_graphs
    t, n = train.y.shape
    params = dict(n=n, unit=train.unit, domain=train.domain, train_rows=t,
                  weather_stops=sorted(origin_weather_graphs or {}))
    if is_feederbw(train, panel):
        four_channel = (panel or "").startswith("feederbw_4ch_") or (
            panel is None and "voltage_grouping_cutoff_utc" in train.metadata)
        if four_channel and not origin_weather_graphs and not allow_fixed_power_weather:
            raise ValueError("FeederBW 4-channel replay requires origin_weather_graphs.json "
                             "or an explicit --allow-fixed-power-weather")
        params["replay_graph_mode"] = ("origin_specific_strict" if origin_weather_graphs
                                       else "fixed_training_graph_non_strict")

    def unestimable(issue):
        design = dict(site_ids=train.site_ids, rotations=[])
        return dict(**params, **issue), design, issue, SimpleNamespace(**issue)

    issue = _variation_issue(train, [t])
    if issue:
        return unestimable(issue)
    if roster is not None:
        meta = scaling_metadata(train, panel, meta, roster)
        panel = panel or meta["panel_id"]
    selection_train, pairs = selection_cohort(train, origin_weather_graphs, panel=panel,
                                               roster=roster, meta=meta)
    pool, held = pairs[0]
    cv_stops, stops = _training_plan(train, held, origin_weather_graphs)
    issue = _variation_issue(train, [*cv_stops[:-1], *stops[:-1]])
    if issue:
        return unestimable(issue)
    selection = a.select_models(selection_train, pool, cv_stops, sparse_graph_layers=sparse_graph_layers)
    mi = tune_independent_mi_covariance(selection_train, pool, selection)
    choices = select_objective_specific_covariances(selection["cv"])
    choices.update({key: mi[key] for key in ("MI_indep_phys_cv", "MI_indep_std_cv")})
    requested = [(q * n + 99) // 100 for q in a.PERCENT]
    fit = _final_fit(train, selection)
    check_roster_support(fit, panel, roster)
    rotations = _fit_rotations(train, fit, pairs, requested, choices, n_random_seeds)
    if roster is not None:
        rows = scaling_descriptors(train, fit, pairs, rotations, meta)
        for rotation, row in zip(rotations, rows, strict=True):
            rotation["scaling_grid"] = row
    fit.directed = {}
    params.update(_topology_status(fit))
    fit.q95 = None
    fit.meta = {}
    if train.domain == "hydrology":
        if fit.directed_controls_status == "available":
            fit.directed = _fit_directed(train, fit, selection, rotations)
        fit.q95 = np.nanpercentile(np.where(train.mask, train.y, np.nan), 95, axis=0)
        if "drainage_area_km2" in train.metadata:
            fit.meta["drainage_area_km2"] = train.metadata["drainage_area_km2"]
    fit.W_sym = train.W_phys
    params["spectral"] = fit.basis.spectral
    fit.basis = SimpleNamespace(metrics=fit.basis.metrics)
    del fit.filled, fit.z
    forecast = _calibrate(train, stops, selection, pool, held, requested, a.LAYOUTS, fit, rotations[0])
    del fit.cov
    params.update(**selection, n_supported=int(fit.support.sum()),
                  variance_concentration=variance_concentration(fit.sd, fit.support),
                  mi_cv=mi["cv"], covariance_choices=choices)
    params["realized_backend"] = fit.realized_backend
    return params, dict(site_ids=train.site_ids, rotations=rotations), forecast, fit


def _placement_curves(state, val, mask, rotation, index, rows):
    held = np.asarray(rotation["held"], int)
    cache, curves = {}, {}
    for name, order in rotation["orders"].items():
        key = tuple(order)
        if key not in cache:
            cache[key] = a._curve(state, val.y, mask, held, order, a._budgets(rotation))
        curves[name] = cache[key]
        targeted = name in ("MI_target_sentinel", "P2_target_phys")
        for size, score in zip(rotation["budgets"], curves[name], strict=True):
            rows.append(dict(rotation=index, placement=name, **size, **score,
                             covariance_cv=rotation["covariance_cv"].get(name),
                             target_aware_upper_bound=targeted))
    return curves


def score_panel(state, val, design, forecast, *, n_rewire_seeds=25, qc_clean_mask=None):
    """Score sealed policies with validation readings and training-only normalization."""
    rotations = design["rotations"]
    if not rotations:
        return dict(**forecast, rotations=[])
    z = a._later(state, val.y, val.mask)
    result = dict(alpha_sweep=score_alpha_sweep(state, val, rotations, state.meta, state.q95),
                  **_topology_status(state),
                  matched_rewiring=matched_physical_rewiring_control(
                      state.basis, state.W_sym, z, state.support, n_seeds=n_rewire_seeds,
                      sparse_graph_layers=getattr(state, "realized_backend", "dense") == "sparse_csr"),
                  directed_operators=evaluate_directed_operators(state, val, rotations, z),
                  rotations=[], random_repeated=[])
    for i, rotation in enumerate(rotations):
        curves = _placement_curves(state, val, val.mask, rotation, i, result["rotations"])
        result["random_repeated"].extend(_random_summary(curves, rotation, i))
        if i == 0:
            if "status" in forecast:
                result["q3"] = {key: forecast[key] for key in ("status", "reason", "budget_alignment")
                                if key in forecast}
                continue
            if not curves["P2_phys"][0]["cells"]:
                raise ValueError("No validation cells on the Q3 sentinel draw")
            actual = {name: [score["rmse"] for score in curves[name]] for name in a.LAYOUTS}
            result["q3"] = score_q3_three_endpoints(forecast, actual)
    if qc_clean_mask is not None:
        if qc_clean_mask.shape != val.mask.shape:
            raise ValueError("QC mask shape differs from validation")
        clean = val.mask & qc_clean_mask
        matched = result["rotations"]
        if not np.array_equal(clean, val.mask):
            matched = []
            for i, rotation in enumerate(rotations):
                _placement_curves(state, val, clean, rotation, i, matched)
        result["matched_qc_clean_rotations"] = matched
    return result
