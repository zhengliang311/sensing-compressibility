"""Train-only Q5 layouts and paired, persistent outages on fixed sentinel cohorts."""

from decimal import Decimal
from math import ceil
from time import perf_counter
from types import SimpleNamespace

import numpy as np
from scipy import linalg, sparse
from scipy.sparse.csgraph import laplacian, shortest_path

from . import phase2a, phase2b, phase2c_controls as controls
from . import placement as pl, prior_forecast, receipts, representation as rep

FRACTIONS = (.05, .10, .20, .30, .50)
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


def _cohorts(train, panel, profile, kind):
    groups = train.metadata.get("voltage_group_ids", train.metadata.get("group_ids"))
    if controls.is_feederbw(train, panel) and groups is None:
        raise ValueError("FeederBW requires voltage_group_ids or group_ids")
    if len(train.site_ids) > 3000:
        return _streamed_rotations(train.site_ids, profile, groups)
    coords = train.coords if kind == "km" else None
    return pl.sentinel_rotations(train.site_ids, train.W_phys, coords,
                                 stratify_all=True, group_ids=groups)


def disjoint_panel_hazards(W_phys, coords, site_ids):
    """Alternate 12 distinct maximin centres.

    Jaccard compares the two unions. Overlap is the fraction of evaluation
    sites also covered by a design footprint.
    """
    sites = np.argsort(np.asarray(site_ids, str))
    n = len(sites)
    if n < 12:
        raise ValueError("Six design and six evaluation centres require at least 12 sites")
    profile, kind = _profiles(W_phys, coords)
    centers, rows = zip(*_maximin(profile, sites, 12, medoid=False))
    maximum = n // 4
    k = min(max(3, round(.10 * n)), maximum)
    if kind == "km":
        radius = float(np.median([np.partition(row, k - 1)[k - 1] for row in rows]))
    else:
        # One histogram per centre gives the exact median coverage at every integer hop.
        counts = [np.bincount(row[np.isfinite(row)].astype(int), minlength=n).cumsum()
                  for row in rows]
        coverage = np.median(counts, axis=0) / n
        valid = np.flatnonzero((coverage[1:] >= .06) & (coverage[1:] <= .25))
        if len(valid):
            radius = int(valid[0] + 1)
        else:
            kind, radius = "bfs_knn", k

    footprints, unreachable = [], []
    for center, row in zip(centers, rows, strict=True):
        size = k if kind == "bfs_knn" else int(np.clip((row <= radius).sum(), 3, maximum))
        # Keep the centre even for colocated sites. Break distance ties by site ID.
        order = np.lexsort((sites != center, row[sites]))
        members = np.sort(sites[order[:size]])
        footprints.append(members.tolist())
        unreachable.append(int(np.isinf(row[members]).sum()))
    design, evaluation = footprints[::2], footprints[1::2]
    left, right = set().union(*design), set().union(*evaluation)
    overlap = len(left & right)
    return dict(centers=list(centers), radius_type=kind, radius_value=radius,
                footprint_sizes=list(map(len, footprints)), unreachable_counts=unreachable,
                design_footprints=design,
                eval_footprints=evaluation, overlap_sites=overlap,
                jaccard=overlap / len(left | right), overlap_fraction=overlap / len(right))


def _spectral_modes(train, fit, L, sparse_layers, skip_qr_above):
    """Fit just the two QR inputs used by placement.orders."""
    n = len(fit.mu)
    legacy = n <= skip_qr_above
    if sparse_layers and not legacy:
        u, energy, diagnostics = rep.sparse_basis_and_bandwidth(L, fit.z, graph=train.W_phys)
        return u * np.sqrt(energy), None, dict(basis="physical", modes=len(energy),
                                              K=diagnostics["k_resolved"])

    start, stop = controls.calendar_plan(len(train.y))[0][:2]
    inner = phase2a._prefix(train, start)
    hold = phase2a._later(inner, train.y[start:stop], train.mask[start:stop])
    weights, _ = rep.choose_weights(rep.layers(inner.z, train.W_phys), inner.z, hold,
                                    supported_mask=inner.support)
    del inner, hold
    layers = rep.layers(fit.z, train.W_phys)
    weighted = rep.combine(layers, weights)
    values, u = rep._eigh(weighted)
    energy = rep._energy(fit.z.T @ fit.z, u)
    info = dict(basis="multilayer", weights=weights, modes=len(energy), K=rep._k95(energy, values))
    raw = None
    if legacy:
        vals, base = ((values, u) if np.all(weights == weights[0])
                      else rep._eigh(np.mean(layers, axis=0)))
        centered = fit.filled - fit.center
        info["K_raw"] = rep._k95(rep._energy(centered.T @ centered, base), vals)
        raw = base[:, :info["K_raw"]]
    return u * np.sqrt(energy), raw, info


def _orders(cov, fit, candidates, b, design, profile, modes, raw, rotation, timing):
    orders = {}

    def measure(name):
        return phase2a.measured(timing, name, rotation=rotation)

    for name, rate in (("P2_phys", 0.), ("P2_std", 0.), ("P4_010", .1),
                       ("P4_020", .2), ("P4_030", .3)):
        weights = fit.support.astype(float) if name == "P2_std" else fit.target_var
        with measure(name):
            orders[name] = pl.a_optimal(cov, candidates, p_fail=rate, max_budget=b,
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


def fit_panel(train, panel, *, rotations=(0,), fractions=FRACTIONS, params=None,
              sparse_layers=False, max_budget_cap=None, skip_qr_above=3500):
    """Complete every decision for every requested rotation before exposing validation."""
    timing = []
    n = len(train.site_ids)
    with phase2a.measured(timing, "cohorts_and_footprints"):
        profile, kind = _profiles(train.W_phys, train.coords)
        pairs = _cohorts(train, panel, profile, kind)
        hazards = disjoint_panel_hazards(train.W_phys, train.coords, train.site_ids)
    with phase2a.measured(timing, "fit_covariance"):
        fit = phase2a._prefix(train, len(train.y))
        L = laplacian(train.W_phys, normed=True).tocsr()
        cov = pl.fit_covariance(fit.z, L if sparse_layers else L.toarray(),
                                params or DEFAULT_PARAMS).std
    with phase2a.measured(timing, "spectral_modes"):
        modes, raw, spectral = _spectral_modes(train, fit, L, sparse_layers, skip_qr_above)
    del fit.z, fit.filled
    requested = [ceil(Decimal(str(f)) * n) for f in fractions]
    draws = []
    for rotation in rotations:
        pool, held = pairs[rotation]
        candidates = pl.eligible_candidates(pool, fit.support)
        limit = len(candidates) if max_budget_cap is None else min(max_budget_cap, len(candidates))
        budgets = sorted({0, *(min(b, limit) for b in requested)})
        orders = _orders(cov, fit, candidates, budgets[-1], hazards["design_footprints"],
                         profile, modes, raw, rotation, timing)
        with phase2a.measured(timing, "leverage", rotation=rotation):
            rankings = _leverage_rankings(cov, orders, budgets, fit.target_var)
        draws.append(SimpleNamespace(rotation=rotation, held=held, capacity=len(candidates),
                                     budgets=budgets, orders=orders, rankings=rankings))
    return SimpleNamespace(panel=panel, fit=fit, cov=cov, draws=draws, hazards=hazards,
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
        pred = _predict_sentinels(state.cov, fit, y, valid, live, H)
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
                leverage_weights="target_var", curves=curves, pareto_summary=_pareto(rotations),
                resources=dict(operations=state.timing, scoring_seconds=perf_counter() - start,
                               peak_rss_mb=receipts.peak_rss_mb(), rss_scope="process_high_water"))
