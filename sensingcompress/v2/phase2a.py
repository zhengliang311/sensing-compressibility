"""Training-only selection, prospective service forecasts and held-site evaluation."""
from collections import defaultdict
from contextlib import contextmanager
from copy import copy
from time import perf_counter
from types import SimpleNamespace

import numpy as np
from scipy import sparse

from . import data_loading as dl, placement as pl, prior_forecast as pf, representation as rep
from .decoders import conditional_predict
from .receipts import peak_rss_mb


PERCENT = (5, 10, 20, 30, 50, 70)
THRESHOLDS = (.10, .15, .20, .25, .30, .35, .40, .45, .50, .60, .75, 1.)
LAYOUTS = ("P2_phys", "MI", "random")
D4_PERCENT = (10, 20, 50)
MIN_SUPPORT_COVERAGE = .05


@contextmanager
def measured(records, operation, **details):
    start = perf_counter()
    yield
    records.append(dict(operation=operation, **details, seconds=perf_counter() - start,
                        peak_rss_mb=peak_rss_mb()))


def pattern_count(mask):
    return len(np.unique(np.packbits(mask, axis=1), axis=0))


def _prepare_prefix(train, stop):
    """Fit the window statistics before allocating the standardized panel."""
    y, mask = train.y[:stop], train.mask[:stop]
    max_gap_steps = max(4, min(36, stop // 20))
    filled, mu, sd = dl.fit_window(y, mask, observed_scale=True, max_gap_steps=max_gap_steps)
    support = dl.supported_inputs(y, mask, min_coverage=MIN_SUPPORT_COVERAGE,
                                  min_active_blocks=3 if stop >= 25 else 1)
    target_var = np.where(support, sd**2, 0.)
    sd[~support] = 1.
    filled[:, ~support] = mu[~support]
    # Carry-forward can shift the sample mean. Center covariance and layer
    # inputs on the filled prefix, retaining the observed mean for service.
    center = np.where(support, filled.mean(0), mu)
    gap_age = dl.trailing_gaps(mask & np.isfinite(y), max_gap_steps)
    return SimpleNamespace(filled=filled, mu=mu, center=center, sd=sd, support=support,
                           target_var=target_var, last=filled[-1].copy(), gap_age=gap_age,
                           max_gap_steps=max_gap_steps, nonnegative=train.nonnegative)


def _prefix(train, stop):
    fit = _prepare_prefix(train, stop)
    fit.z = rep.standardize_window(fit.filled, fit.center, fit.sd)
    return fit


def _later(fit, y, mask):
    filled = dl.causal_fill(y, mask, fit.mu, fit.max_gap_steps,
                            initial_last=fit.last, initial_gap_age=fit.gap_age)
    return rep.standardize_window(filled, fit.mu, fit.sd)


def _selected_laplacian(z, W_phys, selection):
    """Rebuild a prefix graph with the layer weights and backend chosen in CV."""
    if selection.get("sparse_graph_layers", False):
        return rep.combine_sparse(rep.sparse_layers(z, W_phys), selection["weights"])
    return rep.combine(rep.layers(z, W_phys), selection["weights"])


def select_models(train, candidates, stops, *, sparse_graph_layers: bool = False):
    """Choose layer weights, then tune both covariances on two later expanding folds."""
    def fold(start, end):
        fit = _prefix(train, start)
        hold = _later(fit, train.y[start:end], train.mask[start:end])
        return fit, hold

    first, hold = fold(*stops[:2])
    if sparse_graph_layers:
        # Keep the original degrees for component modes in the single-layer comparisons.
        graphs = rep.sparse_layer_adjacencies(first.z, train.W_phys)
        layers = [rep.sparse_laplacian(graph) for graph in graphs]
    else:
        graphs = None
        layers = rep.layers(first.z, train.W_phys)
    weights, best = rep.choose_weights(layers, first.z, hold, supported_mask=first.support,
                                       graphs=graphs)
    selection = dict(weights=weights, best_single=best, selection_stops=stops,
                     sparse_graph_layers=sparse_graph_layers,
                     realized_backend="sparse_csr" if sparse.isspmatrix_csr(layers[0]) else "dense")
    del first, hold, layers, graphs

    # Use the fixed sentinel draw before filtering the installation pool by support.
    held = np.setdiff1d(np.arange(train.y.shape[1]), candidates)

    def arguments(start, end):
        fit, hold = fold(start, end)
        lap = _selected_laplacian(fit.z, train.W_phys, selection)
        valid = train.mask[start:end] & np.isfinite(train.y[start:end])
        return (fit.z, hold, valid, fit.sd, lap, candidates,
                fit.mu, train.nonnegative, fit.support, fit.target_var, held if held.size else None)

    decoder, placement, rows = pl.tune_decoupled_covariance(
        *arguments(*stops[1:3]), extra_folds=[arguments(*stops[2:4])])
    return dict(**selection, decoder_covariance=decoder, placement_covariance=placement, cv=rows)


def _refit(train, stop, selection, final=False):
    f = _prefix(train, stop)
    if final:
        f.basis = rep.fit_representation(
            f.filled, train.W_phys, selection["weights"], selection["best_single"], mu=f.center, sd=f.sd,
            sparse_graph_layers=selection.get("sparse_graph_layers", False),
            W_phys_directed=train.W_phys_directed if train.domain == "hydrology" else None)
        lap = f.basis.L
    else:
        lap = _selected_laplacian(f.z, train.W_phys, selection)
    dec, placement = selection["decoder_covariance"], selection["placement_covariance"]
    f.cov = pl.fit_covariance(f.z, lap, dec)
    f.placement = f.cov.std if placement == dec else pl.fit_covariance(f.z, lap, placement).std
    del f.filled, f.z
    return f


def _rank(fit, pool, requested, *, final=False, layouts=LAYOUTS):
    candidates = pl.eligible_candidates(pool, fit.support)
    sizes = [pl.budget_record(req, len(candidates)) for req in requested]
    b = sizes[-1]["effective_b"]
    A = fit.placement
    orders = {}
    if "P2_phys" in layouts:
        orders["P2_phys"] = pl.a_optimal(A, candidates, max_budget=b, target_weights=fit.target_var)
    if "MI" in layouts:
        orders["MI"] = pl.mi_greedy(A, candidates, max_budget=b)
    if "random" in layouts:
        orders["random"] = np.random.default_rng(20261223).permutation(candidates)[:b]
    if final or "P2_std" in layouts:
        orders["P2_std"] = pl.a_optimal(A, candidates, max_budget=b,
                                         target_weights=fit.support.astype(float))
    if final:
        orders["legacy_qr"] = pl._legacy_qr(fit.basis.U_raw[:, :fit.basis.K_raw], candidates)[:b]
    return dict(capacity=len(candidates), budgets=sizes, orders=orders)


def _hazards(train, fit, pool, rotation):
    design, evaluation = pl.disjoint_hazards(train.coords, train.site_ids)
    candidates = pl.eligible_candidates(pool, fit.support)
    b = rotation["budgets"][-1]["effective_b"]
    orders = rotation["orders"]
    A = fit.placement
    failures = [[]] + [disk for _, _, disk in design]
    probabilities = [.5] + [.5 / len(design)] * len(design)
    orders["P5_block_a_opt"] = pl.block_a_optimal(
        A, candidates, failures, probabilities, max_budget=b, target_weights=fit.target_var)
    for rate in (.05, .20):
        orders[f"P4({rate:.2f})"] = pl.a_optimal(
            A, candidates, rate, max_budget=b, target_weights=fit.target_var)
    distance = pl.distances(None, train.coords)
    orders["spatial_coverage"] = pl._coverage(distance, candidates)[:b]
    centers = [j for j, _, _ in design + evaluation]
    separation = min(distance[i, j] for i in centers for j in centers if i != j)
    return dict(design=design, evaluation=evaluation, min_separation_km=separation,
                non_overlapping=separation > 16, probabilities=probabilities)


def _service(f, y, mask, held, sites):
    """Report physical loss and give each resolved site equal weight in standardized loss."""
    live = mask[:, sites] & np.isfinite(y[:, sites])
    z = (y[:, sites] - f.mu[sites]) / f.sd[sites]
    pred = conditional_predict(f.decoder, sites, z, live, targets=held)
    target_sd = np.sqrt(f.target_var[held])
    pred = pred * target_sd + f.mu[held]
    if f.nonnegative:
        np.maximum(pred, 0., out=pred)
    valid = mask[:, held] & np.isfinite(y[:, held])
    err = np.where(valid, pred - y[:, held], 0.)
    counts = valid.sum(0)
    site_sse = np.einsum("ij,ij->j", err, err)
    sse, cells = float(site_sse.sum()), int(counts.sum())
    resolved = (counts > 0) & (target_sd > 0)
    scaled = site_sse[resolved] / counts[resolved] / f.target_var[held][resolved]
    return dict(sse=sse, cells=cells, rmse=np.sqrt(sse / cells) if cells else None,
                equal_site_standardized_rmse=np.sqrt(scaled.mean()) if scaled.size else None,
                standardized_sites=int(scaled.size),
                unique_missing_patterns=pattern_count(live))


def _curve(f, y, mask, held, order, budgets):
    order = np.asarray(order, dtype=int)
    if np.intersect1d(order, held).size or not f.support[order].all():
        raise ValueError("Invalid retained input in sealed order")
    unique = {b: _service(f, y, mask, held, order[:b]) for b in dict.fromkeys(budgets)}
    return [unique[b] for b in budgets]


def _budgets(rotation):
    return [row["effective_b"] for row in rotation["budgets"]]


def _replay(history, name, budgets):
    """Pool observed cells once per origin at the same achieved size."""
    rmse = {}
    for b in dict.fromkeys(budgets):
        scores = [origin[name][sizes.index(b)] for sizes, origin in history if b in sizes]
        cells = sum(s["cells"] for s in scores)
        rmse[b] = np.sqrt(sum(s["sse"] for s in scores) / cells) if cells else None
    values = np.array([rmse[b] for b in budgets], dtype=float)
    # A newly attainable size has no earlier replay. Keep the gap as JSON null.
    return np.ma.masked_invalid(values) if None in rmse.values() else values


def _predict(f, mask, held, rotation, history, *, layouts=LAYOUTS):
    """Use the same empirical mask draws for all competing layout policies."""
    draws = np.random.default_rng(314159).choice(len(mask), min(25, len(mask)), replace=False)
    if not mask[np.ix_(draws, held)].any():
        draws = np.arange(len(mask))
    budgets = _budgets(rotation)
    predictions = {}
    target_sd = np.sqrt(f.target_var)
    for name in layouts:
        curves = pf.risk_curves(f.cov, target_sd, mask, rotation["orders"][name], held, budgets, draws)
        curves[pf.REPLAY] = _replay(history, name, budgets)
        predictions[name] = curves
    return predictions, draws


def _calibrate(train, stops, selection, pool, held, requested, resources):
    """Roll forward within training. The first block supplies the initial replay."""
    history, records = [], []
    observed = defaultdict(float)
    theoretical = defaultdict(float)
    for start, end in zip(stops[:-1], stops[1:], strict=True):
        with measured(resources, "calibration_origin", fit_end=start, hold_end=end):
            f = _refit(train, start, selection)
            rotation = _rank(f, pool, requested)
            budgets = _budgets(rotation)
            record = dict(fit_end=start, hold_end=end, budgets=rotation["budgets"])
            if history:
                raw, draws = _predict(f, train.mask[:start], held, rotation, history)
                record.update(raw=raw, mask_draws=draws)
            f.decoder = f.cov.std
            scores = {name: _curve(f, train.y[start:end], train.mask[start:end], held,
                                   rotation["orders"][name], budgets) for name in LAYOUTS}
            if history:
                for name in LAYOUTS:
                    losses = scores[name]
                    sse = np.array([row["sse"] for row in losses])
                    for predictor, curve in raw[name].items():
                        keep = ~np.ma.getmaskarray(curve)
                        if not keep.any():
                            continue
                        sizes = np.asarray(budgets)[keep]
                        observed[predictor] += pf.curve_mean(sizes, sse[keep])[0]
                        theory = pf.curve_mean(sizes, curve[keep]**2)[0]
                        theoretical[predictor] += theory * losses[0]["cells"]
            history.append((budgets, scores))
            records.append(dict(**record, actual=scores))
            del f
    kappa = {name: np.sqrt(observed[name] / loss) for name, loss in theoretical.items() if loss > 0}
    return history, records, kappa


def _forecast(f, mask, held, rotation, history, records, kappa):
    raw, draws = _predict(f, mask, held, rotation, history)
    budgets = _budgets(rotation)
    rms = np.sqrt(np.average(f.target_var[held], weights=mask[:, held].sum(axis=0)))
    decisions, layouts = [], []
    for predictor, factor in kappa.items():
        keep = ~np.ma.getmaskarray(raw[LAYOUTS[0]][predictor])
        if not keep.any():
            continue
        available = np.asarray(budgets)[keep]
        risks = {p: raw[p][predictor] * factor for p in LAYOUTS}
        for name, risk in risks.items():
            for ratio in THRESHOLDS:
                b = pf.first_feasible(available, risk[keep], ratio * rms)
                size = (rotation["budgets"][budgets.index(b)] if b is not None else
                        dict(requested_b=None, effective_b=None, capacity_capped=False))
                decisions.append(dict(predictor=predictor, placement=name, ratio=ratio,
                                      epsilon=ratio * rms, **size))
        for i, size in enumerate(rotation["budgets"]):
            if not keep[i]:
                continue
            chosen = min(LAYOUTS, key=lambda p: risks[p][i])
            layouts.append(dict(predictor=predictor, chosen=chosen, **size))
    return dict(raw=raw, mask_draws=draws, rms_train=rms, calibration=kappa,
                origins=records, calibrated_decisions=decisions, calibrated_layouts=layouts)


def fit_panel(panel, train, config, resources, *, sparse_graph_layers: bool = False):
    """Reserve the latter half of training for forward calibration before final refit."""
    train = copy(train)
    train.mask = train.mask & np.isfinite(train.y)
    t, n = train.y.shape
    requested = [(q * n + 99) // 100 for q in PERCENT]
    rotations = pl.sentinel_rotations(train.site_ids, train.W_phys, train.coords, stratify_all=True,
                                      group_ids=train.metadata.get("group_ids"))
    pool, held = rotations[0]
    # Entirely missing days in the observed-only tier carry no holdout information.
    active = np.flatnonzero(train.mask[:, held].any(1))
    if len(active) < 24:
        raise ValueError("Too few reporting times for chronological selection and calibration")
    stops = [int(active[len(active) * i // 12]) for i in (3, 4, 5, 6, 8, 10)] + [t]
    with measured(resources, "chronological_cv"):
        selection = select_models(train, pool, stops[:4], sparse_graph_layers=sparse_graph_layers)
    history, records, kappa = _calibrate(train, stops[3:], selection, pool, held, requested, resources)
    with measured(resources, "representation_and_covariance"):
        f = _refit(train, t, selection, final=True)
    design = dict(site_ids=train.site_ids, rotations=[])
    for i, (candidates, targets) in enumerate(rotations):
        with measured(resources, "placements", rotation=i):
            ranked = _rank(f, candidates, requested, final=True)
            design["rotations"].append(dict(held=targets, **ranked))
    first = design["rotations"][0]
    if panel == dl.PHASE2A[0]:
        with measured(resources, "geographic_placements"):
            design["hazards"] = _hazards(train, f, pool, first)
    with measured(resources, "service_forecasts"):
        forecast = _forecast(f, train.mask, held, first, history, records, kappa)
    params = dict(**selection, spectral=f.basis.spectral,
                  n=n, n_supported=int(f.support.sum()), support_fraction=f.support.mean(),
                  min_support_coverage=MIN_SUPPORT_COVERAGE, observed_scale=True,
                  max_gap_steps=f.max_gap_steps, min_active_blocks=3 if t >= 25 else 1,
                  unit=train.unit, train_rows=t, train_end=train.dates[-1].isoformat(),
                  unique_missing_patterns=pattern_count(train.mask))
    f.decoder = f.cov.std
    del f.cov, f.placement
    f.d4 = []
    if not config["skip_d4"]:
        from .transformer_d4 import fit_smoke
        budgets = sorted({size["effective_b"] for pct, size in zip(PERCENT, first["budgets"], strict=True)
                          if pct in D4_PERCENT})
        with measured(resources, "d4_fit"):
            f.d4 = fit_smoke(train, f.mu, f.sd, f.basis.L, first["orders"]["P2_phys"],
                             budgets=budgets, device=config["device"], threads=config["threads"])
    return params, design, forecast, f


def _score_forecast(forecast, rotation, actual):
    """Keep raw point errors separate from outcomes of the sealed calibrated actions."""
    budgets = _budgets(rotation)
    truth = {p: np.array([x["rmse"] for x in actual[p]]) for p in LAYOUTS}
    points, decisions, layouts = [], [], []
    for name, curves in forecast["raw"].items():
        for predictor, curve in curves.items():
            # Newly attainable budgets have null replay predictions in the saved forecast.
            values = np.asarray(curve, dtype=float)
            keep = np.isfinite(values)
            if not keep.any():
                continue
            errors = np.abs(values[keep] - truth[name][keep])
            mae, discrete = pf.curve_mean(np.asarray(budgets)[keep], errors)
            points.append(dict(placement=name, predictor=predictor, forecast=curve,
                               actual=truth[name], width_weighted_mae=mae, discrete_mae=discrete,
                               width_weighted_abs_nrmse=mae / forecast["rms_train"]
                               if forecast["rms_train"] else None))
    for call in forecast["calibrated_decisions"]:
        observed = truth[call["placement"]]
        eps, b = call["epsilon"], call["effective_b"]
        needed = pf.first_feasible(budgets, observed, eps)
        realized = observed[budgets.index(b)] if b is not None else None
        success = b is not None and realized <= eps
        decisions.append(dict(**call, actual_min=needed, realized=realized, success=success,
                              false_feasible=b is not None and not success,
                              correct_abstention=b is None and needed is None,
                              excess_sensors=b - needed if success else None))
    for call in forecast["calibrated_layouts"]:
        i = budgets.index(call["effective_b"])
        oracle = min(LAYOUTS, key=lambda p: truth[p][i])
        regret = truth[call["chosen"]][i] - truth[oracle][i]
        layouts.append(dict(**call, oracle=oracle, rmse_regret=regret))
    return dict(raw_point_forecasts=points, calibrated_decisions=decisions,
                calibrated_layouts=layouts)


def _score_hazards(f, val, design, actual):
    rotation = design["rotations"][0]
    held = np.asarray(rotation["held"])
    rows = []
    for name in ("P2_phys", "P4(0.05)", "P4(0.20)", "P5_block_a_opt",
                 "spatial_coverage", "legacy_qr"):
        order = np.asarray(rotation["orders"][name])
        for size, normal in zip(rotation["budgets"], actual[name], strict=True):
            sites = order[:size["effective_b"]]
            for center, radius, failed in design["hazards"]["evaluation"]:
                live = sites[~np.isin(sites, failed)]
                score = (normal if len(live) == len(sites) else
                         _service(f, val.y, val.mask, held, live))
                rows.append(dict(placement=name, **size, center=design["site_ids"][center],
                                 radius_km=radius, lost=len(sites) - len(live), **score,
                                 normal_rmse=normal["rmse"], degradation=score["rmse"] - normal["rmse"]))
    return rows


def score_panel(f, val, design, forecast, config, resources):
    val = copy(val)
    val.mask = val.mask & np.isfinite(val.y)
    with measured(resources, "validation_energy"):
        energy = rep.retention(f.basis, _later(f, val.y, val.mask), supported_mask=f.support)
    result = dict(retention=energy, validation_rows=len(val.y), rotations=[],
                  unique_missing_patterns=pattern_count(val.mask))
    for i, rotation in enumerate(design["rotations"]):
        held = np.asarray(rotation["held"])
        actual = {}
        for name, order in rotation["orders"].items():
            with measured(resources, "d1_score", rotation=i, placement=name):
                scores = _curve(f, val.y, val.mask, held, order, _budgets(rotation))
            actual[name] = scores
            for size, score in zip(rotation["budgets"], scores, strict=True):
                result["rotations"].append(dict(rotation=i, placement=name, **size, **score))
        if i:
            continue
        if not val.mask[:, held].any():
            raise ValueError("No observed validation cells for the forecast sentinel rotation")
        result["q3"] = _score_forecast(forecast, rotation, actual)
        if "hazards" in design:
            with measured(resources, "geographic_outages"):
                result["hazards"] = _score_hazards(f, val, design, actual)
        if f.d4:
            from .transformer_d4 import score_smoke
            with measured(resources, "d4_score"):
                rows = score_smoke(f.d4, val, f.mu, f.sd, f.basis.L, rotation["orders"]["P2_phys"],
                                   held, nonnegative=f.nonnegative, device=config["device"],
                                   threads=config["threads"])
            for row in rows:
                cost = {key: row.pop(key) for key in ("train_seconds", "train_high_water_mb",
                                                      "score_seconds", "score_high_water_mb", "latency_ms")}
                resources.append(dict(operation="d4_variant", model=row["model"], b=row["b"], **cost))
                index = _budgets(rotation).index(row["b"])
                row.update(d1_rmse=actual["P2_phys"][index]["rmse"],
                           unique_missing_patterns=actual["P2_phys"][index]["unique_missing_patterns"])
            result["d4"] = rows
    return result


def summarize_rotations(rows):
    """Integrate over each draw's distinct achieved sizes, then weight draws equally."""
    groups = defaultdict(list)
    curves = defaultdict(dict)
    for row in rows:
        groups[row["placement"], row["requested_b"]].append(row)
        if row["cells"]:
            curves[row["placement"], row["rotation"]][row["effective_b"]] = row["rmse"]
    areas = defaultdict(list)
    for (name, _), curve in curves.items():
        sizes = sorted(curve)
        areas[name].append(pf.curve_mean(sizes, [curve[b] for b in sizes])[0])
    results = []
    for (name, request), group in groups.items():
        scored = [x for x in group if x["cells"]]
        cells = sum(x["cells"] for x in scored)
        sse = sum(x["sse"] for x in scored)
        results.append(dict(placement=name, requested_b=request,
                            effective_b=[x["effective_b"] for x in group],
                            capacity_capped=any(x["capacity_capped"] for x in group),
                            rotations=len(group), scored_rotations=len(scored), cells=cells, sse=sse,
                            achieved_width_rmse=np.mean(areas[name]) if areas[name] else None,
                            equal_weight_rmse=np.mean([x["rmse"] for x in scored]) if scored else None,
                            pooled_observed_cell_rmse=np.sqrt(sse / cells) if cells else None))
    return results
