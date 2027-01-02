"""Train-only Q5 layouts and paired, persistent outages on fixed sentinel cohorts."""

from collections import defaultdict
from copy import copy
from decimal import Decimal
from itertools import permutations
from math import ceil
from time import perf_counter
from types import SimpleNamespace

import numpy as np
from scipy import linalg, sparse
from scipy.sparse.csgraph import shortest_path

from . import phase2a, phase2b, phase2c_controls as controls
from . import placement as pl, prior_forecast, receipts, representation as rep

FRACTIONS = (.05, .10, .20, .30, .50)
DENSE_LIMIT = 3000
DEFAULT_PARAMS = dict(fusion="precision_raw", weight=.15, beta=.01)
METRICS = ("physical_rmse", "equal_site_standardized_rmse")
ROBUST = ("P4_010", "P4_020", "P4_030", "P5_block_a_opt")


def _profiles(W_phys, coords):
    """One symmetric distance row at a time, including on disconnected graphs."""
    if coords is not None and np.isfinite(coords).all():
        lat, lon = np.radians(coords).T
        cos_lat = np.cos(lat)

        def km(c):
            a = np.sin((lat[c] - lat) / 2) ** 2
            a += cos_lat[c] * cos_lat * np.sin((lon[c] - lon) / 2) ** 2
            return 12742 * np.arcsin(np.sqrt(np.minimum(a, 1.)))

        return km, "km"

    graph = sparse.csr_matrix(W_phys)

    def hops(c):
        return shortest_path(graph, directed=False, unweighted=True, indices=[c])[0]

    return hops, "hops"


def _maximin(profile, sites, count, *, medoid=True):
    """Stream placement._coverage, optionally starting at the first canonical site."""
    def centrality(c):
        d = profile(c)[sites]
        finite = np.isfinite(d)
        return -finite.sum(), np.where(finite, d, 0.).sum()

    nearest = np.full(len(sites), np.inf)
    i = min(range(len(sites)), key=lambda j: centrality(sites[j])) if medoid and count else 0
    for _ in range(count):
        c = sites[i]
        row = profile(c)
        yield int(c), row
        np.minimum(nearest, row[sites], out=nearest)
        nearest[i] = -np.inf
        i = nearest.argmax()


def _streamed_rotations(ids, profile, groups):
    """Reproduce sentinel_rotations(stratify_all=True) without its all-pairs matrix."""
    ids = np.asarray(ids, str)
    canonical = np.argsort(ids)
    if len(np.unique(ids)) != len(ids):
        raise ValueError("Sentinel site IDs must be unique")
    units = canonical
    if groups is not None:
        groups = np.asarray(groups)
        _, first = np.unique(groups[canonical], return_index=True)
        units = canonical[np.sort(first)]
    d = np.stack([row[units] for _, row in _maximin(profile, units, min(12, len(units)))])
    ordered = units[np.lexsort((d.min(axis=0), d.argmin(axis=0)))]
    rng = np.random.default_rng(20261223)
    strata = np.array_split(ordered, (len(units) + 9) // 10)
    draws = np.array([rng.choice(s, size=3, replace=False) for s in strata]).T
    if groups is not None:
        draws = [np.flatnonzero(np.isin(groups, groups[h])) for h in draws]
    return [(canonical[~np.isin(canonical, h)], np.sort(h)) for h in draws]


def _cohorts(train, panel, profile, weather):
    groups = train.metadata.get("voltage_group_ids", train.metadata.get("group_ids"))
    if controls.is_feederbw(train, panel):
        if groups is None:
            raise ValueError("FeederBW requires voltage_group_ids or group_ids")
        if not weather:
            raise ValueError("FeederBW requires origin-specific weather graphs")
    elif len(train.site_ids) > DENSE_LIMIT:
        return train, _streamed_rotations(train.site_ids, profile, groups)
    return controls.selection_cohort(train, weather)


def disjoint_panel_hazards(W_phys, coords, site_ids):
    """Alternate maximin centres, reserving all design sites before evaluation.

    Jaccard compares the two unions. Overlap is the fraction of evaluation
    sites also covered by a design footprint.
    """
    sites = np.argsort(np.asarray(site_ids, str))
    n = len(sites)
    if n < 12:
        raise ValueError("Six design and six evaluation centres require at least 12 sites")
    profile, kind = _profiles(W_phys, coords)
    eligible = sites
    if kind == "hops":
        _, labels = sparse.csgraph.connected_components(W_phys, directed=False)
        large = np.bincount(labels)[labels[sites]] >= 3
        if large.any():
            eligible = sites[large]
    selected = list(_maximin(profile, eligible, min(12, len(eligible)), medoid=False))
    # If fewer than twelve sites qualify, reuse centres within eligible components.
    if len(selected) < 12:
        selected = (selected * ceil(12 / len(selected)))[:12]
    centers, rows = zip(*selected)
    maximum = n // 4
    k = min(max(3, round(.10 * n)), maximum)
    if kind == "km":
        radius = float(np.median([np.partition(row, k - 1)[k - 1] for row in rows]))
    else:
        # One histogram per centre gives the exact median coverage at every integer hop.
        counts = [np.bincount(row[np.isfinite(row)].astype(int), minlength=n).cumsum()
                  for row in rows]
        coverage = np.median(counts, axis=0)
        valid = 1 + np.flatnonzero((coverage[1:] >= .06 * n) & (coverage[1:] <= .25 * n))
        if len(valid):
            radius = int(valid[np.argmin(np.abs(coverage[valid] - .10 * n))])
        else:
            kind, radius = "bfs_knn", k

    in_design = np.zeros(n, bool)
    sizes, unreachable = [0] * 12, [0] * 12

    def footprint(i):
        center, row = selected[i]
        available = sites[(np.isfinite(row) & ~in_design)[sites]]
        within = np.count_nonzero(row[available] <= radius)
        size = k if kind == "bfs_knn" or within < 3 else min(within, maximum)
        # Prefer the centre if eligible, then break equal-distance ties by site ID.
        order = np.lexsort((available != center, row[available]))
        members = np.sort(available[order[:size]])
        sizes[i] = len(members)
        unreachable[i] = int(np.count_nonzero(~np.isfinite(row[members])))
        return members.tolist()

    design = [footprint(i) for i in range(0, 12, 2)]
    for members in design:
        in_design[members] = True
    evaluation = [footprint(i) for i in range(1, 12, 2)]
    left, right = set().union(*design), set().union(*evaluation)
    overlap = len(left & right)
    return dict(centers=list(centers), radius_type=kind, radius_value=radius,
                footprint_sizes=sizes, unreachable_counts=unreachable,
                design_footprints=design, disjoint_enforced=True,
                eval_footprints=evaluation, overlap_sites=overlap,
                jaccard=overlap / len(left | right),
                overlap_fraction=overlap / len(right) if right else 0.)


def _select_covariances(early, pool, weather, sparse_layers):
    """Use the frozen layer selection and both expanding placement folds on rotation zero."""
    if (len(early.y) < 24 and len(early.site_ids) <= DENSE_LIMIT
            and not early.metadata and not weather):
        # Only metadata-free synthetic windows may lack the minimum 24 calendar rows.
        return dict(covariance_selection_mode="tiny_fold_default", selection_stops=[],
                    layer_weights=np.full(5, .2), decoder_params=DEFAULT_PARAMS,
                    placement_params=DEFAULT_PARAMS, std_placement_params=DEFAULT_PARAMS)
    stops, _ = controls.calendar_plan(len(early.y), min(weather) if weather else None)
    if issue := controls._variation_issue(early, stops[:-1]):
        raise ValueError(issue["reason"])
    selected = phase2a.select_models(early, pool, stops, sparse_graph_layers=sparse_layers)
    standard, _ = controls.tune_standardized_p2_covariance(early, pool, selected)
    if standard is None:
        raise ValueError("No observed supported common targets for standardized CV")
    return dict(covariance_selection_mode="decoupled_cv", selection_stops=stops,
                layer_weights=selected["weights"], decoder_params=selected["decoder_covariance"],
                placement_params=selected["placement_covariance"], std_placement_params=standard)


def _spectral_modes(train, fit, weights, sparse_layers, skip_qr_above):
    """Share the adaptive full-training Laplacian between QR and all three covariance fits."""
    legacy = len(fit.mu) <= skip_qr_above
    if sparse_layers:
        graphs = rep.sparse_layer_adjacencies(fit.z, train.W_phys)
        layers = [rep.sparse_laplacian(g) for g in graphs]
        weighted = rep.combine_sparse(layers, weights)
        single = graphs[np.argmax(weights)] if np.max(weights) == 1 else None
        u, energy, diagnostics = rep.sparse_basis_and_bandwidth(weighted, fit.z, graph=single)
        k = diagnostics["k_resolved"]
    else:
        layers = rep.layers(fit.z, train.W_phys)
        weighted = rep.combine(layers, weights)
        values, u = rep._eigh(weighted)
        energy = rep._energy(fit.z.T @ fit.z, u)
        k = rep._k95(energy, values)
    info = dict(basis="multilayer", modes=len(energy), K=k,
                realized_backend="sparse_csr" if sparse_layers else "dense")
    raw = None
    if legacy:
        centered = fit.filled - fit.center
        if sparse_layers:
            equal = sum(layers) / len(layers)
            base, _, raw_info = rep.sparse_basis_and_bandwidth(equal, centered)
            info["K_raw"] = raw_info["k_resolved"]
        else:
            vals, base = ((values, u) if np.all(weights == weights[0])
                          else rep._eigh(np.mean(layers, axis=0)))
            info["K_raw"] = rep._k95(rep._energy(centered.T @ centered, base), vals)
        raw = base[:, :info["K_raw"]]
    return weighted, u * np.sqrt(energy), raw, info


def _orders(fit, candidates, b, design, profile, modes, raw, rotation, timing):
    orders = {}
    cov = fit.placement_cov

    def measure(name):
        return phase2a.measured(timing, name, rotation=rotation)

    for name, rate in (("P2_phys", 0.), ("P2_std", 0.), ("P4_010", .1),
                       ("P4_020", .2), ("P4_030", .3)):
        weights = fit.support.astype(float) if name == "P2_std" else fit.target_var
        with measure(name):
            matrix = fit.std_placement_cov if name == "P2_std" else cov
            orders[name] = pl.a_optimal(matrix, candidates, p_fail=rate, max_budget=b,
                                        target_weights=weights)
    with measure("P5_block_a_opt"):
        orders["P5_block_a_opt"] = pl.block_a_optimal(
            cov, candidates, [[]] + design, [.5] + [.5 / len(design)] * len(design),
            max_budget=b, target_weights=fit.target_var)
    with measure("MI"):
        orders["MI"] = pl.mi_greedy(cov, candidates, max_budget=b)
    with measure("spatial_coverage"):
        orders["spatial_coverage"] = np.array([c for c, _ in _maximin(profile, candidates, b)],
                                              dtype=int)
    with measure("P1_weighted_qr"):
        pool = np.sort(candidates)
        pivots = linalg.qr(modes[pool].T, mode="r", pivoting=True, check_finite=False)[1]
        orders["P1_weighted_qr"] = pool[pivots[:b]]
    if raw is not None:
        with measure("legacy_qr"):
            orders["legacy_qr"] = pl._legacy_qr(raw, candidates)[:b]
    orders = {name: [order] for name, order in orders.items()}
    orders["random_5seed"] = [np.random.default_rng(20261223 + s).permutation(candidates)[:b]
                              for s in range(5)]
    return orders


def leave_one_out_leverage(cov_std, sites, target_weights):
    """All weighted trace increases from one precision and gain per retained set.

    Forming A and B costs O(b^3 + N b^2) for dense inputs. The column reduction
    costs O(N b), with O(b^2 + N b) total workspace and no per-sensor refits.
    """
    sites = np.asarray(sites, int)
    if not sites.size:
        return np.empty(0)
    precision = pl._inverse(cov_std[np.ix_(sites, sites)])
    gain = cov_std[:, sites] @ precision
    return np.einsum("ij,ij,i->j", gain, gain, target_weights) / precision.diagonal()


def _leverage_rankings(cov, orders, budgets, weights):
    return {name: [{b: np.argsort(-leave_one_out_leverage(cov, order[:b], weights), kind="stable")
                    for b in budgets} for order in draws] for name, draws in orders.items()}


def _refit_covariances(fit, lap, selection):
    """Share the final standardized matrix whenever two objectives chose the same prior."""
    matrices = {}

    def refit(params):
        key = tuple(sorted(params.items()))
        if key not in matrices:
            matrices[key] = pl.fit_covariance(fit.z, lap, params).std
        return matrices[key]

    fit.decoder_cov = refit(selection["decoder_params"])
    fit.placement_cov = refit(selection["placement_params"])
    fit.std_placement_cov = refit(selection["std_placement_params"])


def fit_panel(train, panel, *, rotations=(0,), fractions=FRACTIONS, origin_weather_graphs=None,
              sparse_layers=False, max_budget_cap=None, skip_qr_above=3500):
    """Complete every decision for every requested rotation before exposing validation."""
    timing = []
    n = len(train.site_ids)
    train = copy(train)
    train.mask = train.mask & np.isfinite(train.y)
    sparse_layers = sparse_layers and n > DENSE_LIMIT
    with phase2a.measured(timing, "cohorts_and_footprints"):
        profile, _ = _profiles(train.W_phys, train.coords)
        early, pairs = _cohorts(train, panel, profile, origin_weather_graphs)
        hazards = disjoint_panel_hazards(train.W_phys, train.coords, train.site_ids)
    with phase2a.measured(timing, "select_covariances"):
        selection = _select_covariances(early, pairs[0][0], origin_weather_graphs, sparse_layers)
    with phase2a.measured(timing, "spectral_modes"):
        fit = phase2a._prefix(train, len(train.y))
        lap, modes, raw, spectral = _spectral_modes(
            train, fit, selection["layer_weights"], sparse_layers, skip_qr_above)
        del fit.filled
    with phase2a.measured(timing, "fit_covariance"):
        _refit_covariances(fit, lap, selection)
        del fit.z, lap
    requested = [ceil(Decimal(str(f)) * n) for f in fractions]
    draws = []
    for rotation in rotations:
        pool, held = pairs[rotation]
        candidates = pl.eligible_candidates(pool, fit.support)
        limit = len(candidates) if max_budget_cap is None else min(max_budget_cap, len(candidates))
        budgets = sorted({0, *(min(b, limit) for b in requested)})
        orders = _orders(fit, candidates, budgets[-1], hazards["design_footprints"],
                         profile, modes, raw, rotation, timing)
        with phase2a.measured(timing, "leverage", rotation=rotation):
            rankings = _leverage_rankings(fit.placement_cov, orders, budgets, fit.target_var)
        draws.append(SimpleNamespace(rotation=rotation, held=held, capacity=len(candidates),
                                     budgets=budgets, orders=orders, rankings=rankings))
    return SimpleNamespace(panel=panel, fit=fit, selection=selection, draws=draws, hazards=hazards,
                           spectral=spectral, timing=timing, requested=requested,
                           train_rows=len(train.y))


def _predict_sentinels(cov_std, fit, y_val, mask_val, S_live, H):
    """Return the Phase 2B conditional mean before physical clipping, only on H."""
    decoder = SimpleNamespace(decoder=cov_std, support=fit.support, mu=fit.mu,
                              sd=fit.sd, target_var=fit.target_var)
    return phase2b._predict(decoder, y_val, mask_val, H, S_live)


def _paired_drops(b, seeds):
    """Positions, shared by all placements and permutations at this achieved budget."""
    return {p: [np.random.default_rng(20261231 + s * 1009 + round(100 * p)).choice(
                b, size=round(p * b), replace=False) for s in range(seeds)]
            for p in (.1, .2, .3)}


def _sentinel_loss(state, y, valid, H):
    fit = state.fit
    truth, observed = y[:, H], valid[:, H]
    counts = observed.sum(axis=0)
    cells = int(counts.sum())
    resolved = (counts > 0) & fit.support[H]
    if not resolved.any():
        raise ValueError("No supported observed sentinels for standardized RMSE")

    def loss(live):
        pred = _predict_sentinels(fit.decoder_cov, fit, y, valid, live, H)
        if fit.nonnegative:
            np.maximum(pred, 0., out=pred)
        err = np.where(observed, pred - truth, 0.)
        sse = np.einsum("ij,ij->j", err, err)
        scaled = sse[resolved] / counts[resolved] / fit.target_var[H[resolved]]
        return np.array([np.sqrt(sse.sum() / cells), np.sqrt(scaled.mean())])

    return loss, cells, int(resolved.sum())


def _outcomes(loss, sites, rank, drops, footprints):
    """Reuse exact duplicate live sets, especially rounded zero outages at small b."""
    b = len(sites)
    cache = {}

    def score(failed):
        key = tuple(sorted(failed))
        if key not in cache:
            cache[key] = loss(np.delete(sites, failed) if key else sites)
        return cache[key]

    normal = score([])
    random = [np.mean([score(failed) for failed in masks], axis=0) for masks in drops.values()]
    leverage = [score(rank[:round(p * b)]) for p in (.1, .2)]
    blocks = [np.flatnonzero(np.isin(sites, f)) for f in footprints]
    lost = [len(failed) / b if b else 0. for failed in blocks]
    return np.stack([normal, *random, *leverage, *(score(failed) for failed in blocks)]), lost


def _metrics(values):
    return dict(zip(METRICS, values, strict=True))


def _budget_rows(draw, name, b, loss, drops, footprints):
    results, lost = zip(*(_outcomes(loss, order[:b], ranks[b], drops, footprints)
                          for order, ranks in zip(draw.orders[name], draw.rankings[name], strict=True)))
    normal, *rest = np.mean(results, axis=0)
    block = np.array(rest[5:])
    fractions = np.mean(lost, axis=0)
    base = dict(rotation=draw.rotation, placement=name, b=b, effective_b=b,
                placement_seeds=len(results))
    yield dict(**base, regime="normal", **_metrics(normal))
    for p, values in zip(drops, rest[:3], strict=True):
        yield dict(**base, regime="random_persistent", p_out=p, n_seeds=len(drops[p]),
                   k_drop=round(p * b), **_metrics(values))
    for p, values in zip((.1, .2), rest[3:5], strict=True):
        yield dict(**base, regime="targeted_leverage", p_out=p, k_drop=round(p * b),
                   **_metrics(values))
    details = [dict(footprint=i, fraction_lost=fractions[i], **_metrics(values))
               for i, values in enumerate(block)]
    mean = block.mean(axis=0)
    yield dict(**base, regime="block_eval", per_footprint=details, **_metrics(mean),
               mean_rmse=_metrics(mean), worst_footprint_rmse=_metrics(block.max(axis=0)),
               mean_degradation=_metrics(mean - normal), mean_fraction_lost=fractions.mean())


def _integrate(rows, budgets):
    series = {}
    for row in rows:
        regime = row["regime"]
        if regime == "block_eval":
            series.setdefault("block_eval_worst", []).append(row["worst_footprint_rmse"])
            regime = "block_eval_mean"
        elif "p_out" in row:
            prefix = "random" if regime == "random_persistent" else "leverage"
            regime = f"{prefix}_{round(100 * row['p_out'])}"
        series.setdefault(regime, []).append(row)
    return {regime: {key: prior_forecast.curve_mean(budgets, [r[key] for r in points])[0]
                     for key in METRICS} for regime, points in series.items()}


def _pareto(rotations):
    """Equal rotation weight after trapezoidal integration over achieved budget widths."""
    first = rotations[0]["placements"]
    summary = {}
    for name, regimes in first.items():
        summary[name] = {
            r: {key: np.mean([d["placements"][name][r][key] for d in rotations])
                for key in METRICS} for r in regimes}
    deltas = []
    for name in ROBUST:
        for reference in ("P2_phys", "MI"):
            method, baseline = summary[name], summary[reference]
            cost = {key: method["normal"][key] - baseline["normal"][key] for key in METRICS}
            gain = {r: {key: baseline[r][key] - method[r][key] for key in METRICS}
                    for r in method if r != "normal"}
            deltas.append(dict(placement=name, reference=reference, normal_cost=cost,
                               outage_gain=gain))
    return dict(placements=summary, pairwise_deltas=deltas, by_rotation=rotations)


def aggregate_q5_portfolio(panel_jsons):
    """Pair integrated rotation means within each panel, then give each panel one vote.

    Relative deltas are (placement - reference) / reference. Zero reference
    RMSE still permits a win/loss/tie but has no defined relative change.
    """
    panels = set()
    pairs = defaultdict(list)
    tradeoffs = defaultdict(list)
    for source in panel_jsons:
        record = source if isinstance(source, dict) else receipts.load(source)
        panel = record["panel"]
        if panel in panels:
            raise ValueError(f"Duplicate Q5 panel {panel}")
        panels.add(panel)
        scores = record["pareto_summary"]["placements"]
        for name, ref in permutations(sorted(scores), 2):
            method, baseline = scores[name], scores[ref]
            for metric in METRICS:
                normal = baseline["normal"][metric]
                for regime, row in method.items():
                    base = baseline[regime][metric]
                    diff = row[metric] - base
                    pairs[metric, regime, name, ref].append((diff, base))
                    if (name in ROBUST and ref in ("P2_phys", "MI") and regime != "normal"
                            and normal > 0 and base > 0):
                        cost = (method["normal"][metric] - normal) / normal
                        tradeoffs[metric, regime, name, ref].append((cost, -diff / base))
    if not panels:
        raise ValueError("No Q5 panels to aggregate")

    matrices = {metric: {} for metric in METRICS}
    for (metric, regime, name, ref), values in pairs.items():
        diff, base = np.asarray(values).T
        positive = base > 0
        relative = diff[positive] / base[positive]
        row = matrices[metric].setdefault(regime, {}).setdefault(name, {})
        row[ref] = dict(n_panels=len(values), wins=int((diff < 0).sum()),
                        losses=int((diff > 0).sum()), ties=int((diff == 0).sum()),
                        n_relative=len(relative),
                        mean_relative_delta=float(relative.mean()) if relative.size else None,
                        median_relative_delta=float(np.median(relative)) if relative.size else None)
    pareto = []
    for (metric, regime, name, ref), values in sorted(tradeoffs.items()):
        cost, gain = np.asarray(values).T
        pareto.append(dict(metric=metric, regime=regime, placement=name, reference=ref,
                           n_panels=len(values), mean_normal_cost=float(cost.mean()),
                           median_normal_cost=float(np.median(cost)),
                           mean_outage_gain=float(gain.mean()),
                           median_outage_gain=float(np.median(gain))))
    return dict(n_panels=len(panels), panels=sorted(panels), win_matrices=matrices,
                relative_delta="(placement - reference) / reference",
                pareto_table=pareto)


def score_panel(state, val, *, outage_seeds=10):
    start = perf_counter()
    valid = val.mask & np.isfinite(val.y)
    curves, rotations = [], []
    for draw in state.draws:
        loss, cells, supported = _sentinel_loss(state, val.y, valid, draw.held)
        drops = {b: _paired_drops(b, outage_seeds) for b in draw.budgets}
        integrated = {}
        for name in draw.orders:
            with phase2a.measured(state.timing, "validation", rotation=draw.rotation, placement=name):
                rows = [row for b in draw.budgets for row in _budget_rows(
                    draw, name, b, loss, drops[b], state.hazards["eval_footprints"])]
            curves.extend(rows)
            integrated[name] = _integrate(rows, draw.budgets)
        rotations.append(dict(rotation=draw.rotation, held=draw.held, cells=cells,
                              standardized_sites=supported, capacity=draw.capacity,
                              effective_budgets=draw.budgets, placements=integrated))
    statuses = {name: dict(status="ok") for name in state.draws[0].orders}
    if "legacy_qr" not in statuses:
        statuses["legacy_qr"] = dict(status="skipped_l2_sparse")
    return dict(panel=state.panel, n_sites=len(state.fit.mu), n_supported=int(state.fit.support.sum()),
                train_rows=state.train_rows, validation_rows=len(val.y), hazards=state.hazards,
                requested_budgets=state.requested, spectral=state.spectral, placements=statuses,
                **state.selection,
                leverage_weights="target_var", curves=curves, pareto_summary=_pareto(rotations),
                resources=dict(operations=state.timing, scoring_seconds=perf_counter() - start,
                               peak_rss_mb=receipts.peak_rss_mb(), rss_scope="process_high_water"))
