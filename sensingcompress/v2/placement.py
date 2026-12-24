"""Training-only covariance selection and nested sensor placements."""

from contextlib import nullcontext
from dataclasses import dataclass

import numpy as np
from scipy import linalg, sparse
from scipy.linalg.blas import dger, dsyr
from scipy.sparse.csgraph import shortest_path

from .decoders import conditional_predict


def sentinels(n):
    rng = np.random.default_rng(20261222)
    held = np.sort(rng.choice(n, size=(n + 9) // 10, replace=False))
    return np.setdiff1d(np.arange(n), held), held


def ledoit_wolf(X):
    """Empirical ML and spherical Ledoit-Wolf covariance of a centered matrix."""
    t, n = X.shape
    sample = (X.T @ X) / t
    target = np.trace(sample) / n
    norm2 = np.einsum("ij,ij->", sample, sample)
    row2 = np.einsum("ij,ij->i", X, X)
    beta = (row2 @ row2 / t - norm2) / t
    delta = norm2 - n * target**2
    shrink = np.clip(beta / delta, 0, 1) if delta > 0 else 1.0
    lw = (1 - shrink) * sample
    lw.flat[:: n + 1] += shrink * target
    return sample, lw


@dataclass
class Covariance:
    sample: np.ndarray
    lw: np.ndarray
    std: np.ndarray


def _inverse(A):
    if sparse.issparse(A):
        factor = linalg.cholesky(A.toarray(order="F"), overwrite_a=True, check_finite=False)
    else:
        factor = linalg.cholesky(A, check_finite=False)
    upper, info = linalg.lapack.dpotri(factor, overwrite_c=True)
    if info:
        raise np.linalg.LinAlgError("singular covariance factor")
    return upper + np.triu(upper, 1).T


def _corr(A):
    std = np.sqrt(A.diagonal())
    return A / std[:, None] / std


def _fused(lw, precision, graph, fusion, weight, beta, normalize=True):
    if fusion == "lw":
        return lw
    n = graph.shape[0]
    prior = graph + beta * (sparse.eye(n, format="csr") if sparse.issparse(graph) else np.eye(n))
    if fusion == "covariance":
        return (1 - weight) * lw + weight * _corr(_inverse(prior))
    if fusion in ("precision", "precision_raw", "precision_corr"):
        scale_match = np.trace(precision) / prior.diagonal().sum()
        fused_prec = (1 - weight) * precision
        if sparse.issparse(prior):
            # Add only graph entries to the already dense empirical precision.
            edges = prior.tocoo()
            fused_prec[edges.row, edges.col] += weight * scale_match * edges.data
        else:
            fused_prec += weight * scale_match * prior
        covariance = _inverse(fused_prec)
        if fusion != "precision":
            normalize = fusion == "precision_corr"
        return _corr(covariance) if normalize else covariance
    raise ValueError(fusion)


def fit_covariance(Z, L, params, *, stage=nullcontext):
    """Fit a dense decoder using a dense or sparse graph prior."""
    with stage("ledoit_wolf"):
        sample, lw = ledoit_wolf(Z)
    with stage("fusion"):
        precision = _inverse(lw) if params["fusion"].startswith("precision") else None
        return Covariance(sample, lw, _fused(lw, precision, L, **params))


def tune_covariance(Zfit, Zhold, mask_hold, scale, L_inner, candidate_idx, mu, nonnegative):
    """Compare both graph fusions and pure LW on the same random training prefixes."""
    _, lw = ledoit_wolf(Zfit)
    precision = _inverse(lw)
    n = len(scale)
    target = Zhold * scale
    rng = np.random.default_rng(20261224)
    layouts = []
    for _ in range(2):
        order = rng.permutation(candidate_idx)
        for q in (0.1, 0.2):
            S = order[:int(np.ceil(n * q))]
            excluded = ~mask_hold
            excluded[:, S] = True
            count = excluded.size - excluded.sum()
            layouts.append((S, Zhold[:, S], mask_hold[:, S], excluded, count))
    grid = [dict(fusion="lw", weight=0., beta=0.)]
    betas = (.01, .25)
    grid += [dict(fusion="precision", weight=w, beta=b)
             for w in (.005, .02, .05, .15, .4) for b in betas]
    grid += [dict(fusion="covariance", weight=w, beta=b)
             for w in (.01, .05, .15, .4) for b in betas]
    # Only beta changes the graph covariance in a covariance-space blend.
    priors = {b: _fused(lw, precision, L_inner, "covariance", 1., b) for b in betas}
    scores = []
    for params in grid:
        if params["fusion"] == "covariance":
            w = params["weight"]
            cov = (1 - w) * lw + w * priors[params["beta"]]
        else:
            cov = _fused(lw, precision, L_inner, **params)
        errors = []
        for S, z, mask, excluded, count in layouts:
            pred = conditional_predict(cov, S, z, mask)
            pred *= scale
            if nonnegative:
                np.maximum(pred, -mu, out=pred)
            pred -= target
            pred[excluded] = 0.
            errors.append(np.einsum("ij,ij->", pred, pred) / count)
        scores.append(dict(**params, mse=float(np.mean(errors))))
    return grid[np.argmin([row["mse"] for row in scores])], scores


CV_GRID = (
    dict(fusion="lw", weight=0., beta=0.),
    *(dict(fusion="covariance", weight=w, beta=.01) for w in (.15, .40, .50)),
    *(dict(fusion="precision_raw", weight=w, beta=.01) for w in (.15, .40)),
    dict(fusion="precision_corr", weight=.40, beta=.01),
)


def _cv_matrices(Zfit, L_inner):
    """Share expensive inversions within a fold without retaining the whole grid."""
    lw = ledoit_wolf(Zfit)[1]
    precision = _inverse(lw)
    graph_cov = _fused(lw, precision, L_inner, "covariance", 1., .01)
    raw = {}
    for params in CV_GRID:
        fusion, w = params["fusion"], params["weight"]
        if fusion == "covariance":
            yield (1 - w) * lw + w * graph_cov
        elif fusion == "precision_corr":
            yield _corr(raw[w])
        elif fusion == "precision_raw":
            raw[w] = _fused(lw, precision, L_inner, **params)
            yield raw[w]
        else:
            yield lw


@dataclass
class _CVFold:
    z: np.ndarray
    hold: np.ndarray
    mask: np.ndarray
    sd: np.ndarray
    lap: np.ndarray | sparse.csr_matrix
    pool: np.ndarray
    mu: np.ndarray
    nonnegative: bool
    support_mask: np.ndarray | None = None
    target_var: np.ndarray | None = None
    eval_targets: np.ndarray | None = None

    def __post_init__(self):
        self.mask = np.asarray(self.mask, dtype=bool) & np.isfinite(self.hold)
        self.observed = self.mask.sum()
        self.pool = np.asarray(self.pool, dtype=int)
        if self.support_mask is None:
            self.support_mask = np.ptp(self.z, axis=0) > 0
        else:
            self.support_mask = np.asarray(self.support_mask, dtype=bool)
            self.pool = eligible_candidates(self.pool, self.support_mask)
        if self.target_var is None:
            self.target_var = np.where(self.support_mask, self.sd**2, 0.)
        if self.eval_targets is not None:
            self.eval_targets = np.unique(np.asarray(self.eval_targets, dtype=int))
            self.pool = self.pool[~np.isin(self.pool, self.eval_targets)]
            self.common_cells = self.mask[:, self.eval_targets].sum()
            if not self.common_cells:
                raise ValueError("Inner holdout has no observed common targets")

    def losses(self, cov, order, budgets, *, standardized: bool = False):
        """Score physical cells or equally weighted, observed, supported sites."""
        unretained, common = [], []
        if standardized:
            counts = self.mask.sum(axis=0)
            resolved = self.support_mask & (counts > 0)
        for b in budgets:
            sensors = order[:b]
            live = self.mask[:, sensors]
            count = self.observed - live.sum()
            if not count:
                raise ValueError("Inner holdout has no observed unretained targets")
            pred = conditional_predict(cov, sensors, self.hold[:, sensors], live)
            # Unsupported sites have only a fitted mean in physical units.
            pred[:, ~self.support_mask] = 0.
            if self.nonnegative:
                np.maximum(pred, -self.mu / self.sd, out=pred)
            pred -= self.hold
            if standardized:
                pred[~self.mask] = 0.
                site_mse = np.einsum("ij,ij->j", pred, pred) / np.maximum(counts, 1)
                available = resolved.copy()
                available[sensors] = False
                if available.any():
                    unretained.append(site_mse[available].mean())
                if self.eval_targets is not None:
                    targets = self.eval_targets[resolved[self.eval_targets]]
                    if targets.size:
                        common.append(site_mse[targets].mean())
                continue
            pred *= self.sd
            pred[~self.mask] = 0.
            pred[:, sensors] = 0.
            unretained.append(np.einsum("ij,ij->", pred, pred) / count)
            if self.eval_targets is not None:
                residual = pred[:, self.eval_targets]
                common.append(np.einsum("ij,ij->", residual, residual) / self.common_cells)
        return (float(np.mean(unretained)) if unretained else None,
                float(np.mean(common)) if common else None)


def select_standardized_p2_cv(folds, decoder_params, budgets, candidates=None):
    """Select a P2_std placement covariance with the same fixed decoder and CV targets."""
    grid = [p for p in CV_GRID if p["fusion"] != "precision_corr"] if candidates is None else candidates
    rows = [dict(**p, fold_mse=[]) for p in grid]
    for fold in folds:
        decoder = fit_covariance(fold.z, fold.lap, decoder_params).std
        weights = fold.support_mask.astype(float)
        if candidates is None:
            matrices = (m for m, p in zip(_cv_matrices(fold.z, fold.lap), CV_GRID, strict=True)
                        if p["fusion"] != "precision_corr")
        else:
            matrices = (fit_covariance(fold.z, fold.lap, p).std for p in grid)
        for row, matrix in zip(rows, matrices, strict=True):
            order = a_optimal(matrix, fold.pool, max_budget=max(budgets), target_weights=weights)
            remaining, common = fold.losses(decoder, order, budgets, standardized=True)
            # Never substitute a different evaluation population for an unresolved sentinel fold.
            row["fold_mse"].append(remaining if fold.eval_targets is None else common)
    for row in rows:
        losses = [value for value in row["fold_mse"] if value is not None]
        row["P2_std_true_std_mse"] = float(np.mean(losses)) if losses else None
    eligible = [i for i, row in enumerate(rows) if row["P2_std_true_std_mse"] is not None]
    if not eligible:
        return None, rows
    best = min(eligible, key=lambda i: rows[i]["P2_std_true_std_mse"])
    return grid[best].copy(), rows


def tune_decoupled_covariance(Zfit, Zhold, mask_hold, scale, L_inner, candidate_idx,
                              mu, nonnegative, support_mask=None, target_var=None,
                              eval_targets=None, *, fractions=(.05, .10), seed=20261224, extra_folds=()):
    """Select a decoder on shared random prefixes, then placements with that decoder.

    Each fold accepts the original eight arguments, optionally followed by its
    support mask, physical variances and common target indices. The decoder
    uses unretained MSE on shared layouts. Placement uses common targets when
    supplied and retains unretained MSE for comparison. Folds have equal weight.
    """
    budgets = np.ceil(len(scale) * np.asarray(fractions)).astype(int)
    rows = [dict(**p, ablation=p["fusion"] == "precision_corr", folds=[]) for p in CV_GRID]
    first = _CVFold(Zfit, Zhold, mask_hold, scale, L_inner, candidate_idx, mu, nonnegative,
                    support_mask, target_var, eval_targets)
    folds = [first, *(_CVFold(*args) for args in extra_folds)]
    placements = []
    for fold in folds:
        rng = np.random.default_rng(seed)
        shared = [rng.permutation(fold.pool) for _ in range(2)]
        weights = dict(P2_phys=fold.target_var, P2_std=fold.support_mask.astype(float))
        orders = []
        for matrix, row in zip(_cv_matrices(fold.z, fold.lap), rows, strict=True):
            score = np.mean([fold.losses(matrix, order, budgets)[0] for order in shared])
            record = dict(fit_rows=len(fold.z), hold_rows=len(fold.hold), decoder_mse=float(score))
            if fold.eval_targets is not None:
                record.update(eval_targets=fold.eval_targets.tolist(), common_cells=int(fold.common_cells))
            row["folds"].append(record)
            orders.append({name: a_optimal(matrix, fold.pool, max_budget=max(budgets),
                                           target_weights=w) for name, w in weights.items()})
        placements.append(orders)

    eligible = [i for i, row in enumerate(rows) if not row["ablation"]]
    for row in rows:
        row["decoder_mse"] = float(np.mean([f["decoder_mse"] for f in row["folds"]]))
    decoder_idx = min(eligible, key=lambda i: rows[i]["decoder_mse"])
    for i, fold in enumerate(folds):
        decoder = fit_covariance(fold.z, fold.lap, CV_GRID[decoder_idx]).std
        for row, layouts in zip(rows, placements[i], strict=True):
            record = row["folds"][i]
            for name, order in layouts.items():
                unretained, common = fold.losses(decoder, order, budgets)
                record[name + "_unretained_mse"] = unretained
                record[name + "_mse"] = common if common is not None else unretained
            record["unretained_mse"] = (record["P2_phys_unretained_mse"] +
                                        record["P2_std_unretained_mse"]) / 2
    for row in rows:
        for key in ("P2_phys_mse", "P2_std_mse", "unretained_mse"):
            row[key] = float(np.mean([f[key] for f in row["folds"]]))
        row["placement_mse"] = (row["P2_phys_mse"] + row["P2_std_mse"]) / 2
    placement_idx = min(eligible, key=lambda i: rows[i]["placement_mse"])
    for i, row in enumerate(rows):
        row.update(decoder_selected=i == decoder_idx, placement_selected=i == placement_idx)
    return CV_GRID[decoder_idx].copy(), CV_GRID[placement_idx].copy(), rows


def distances(W_phys, coords):
    """Great-circle km from lat/lon, or graph hop distances without coordinates."""
    if coords is None:
        return shortest_path(W_phys, directed=False, unweighted=True)
    lat, lon = np.radians(coords).T
    a = np.sin((lat[:, None] - lat) / 2) ** 2
    a += np.outer(np.cos(lat), np.cos(lat)) * np.sin((lon[:, None] - lon) / 2) ** 2
    return 12742 * np.arcsin(np.sqrt(np.minimum(a, 1.)))


def _coverage(distance, candidates):
    d = distance[np.ix_(candidates, candidates)]
    # In disconnected graphs prefer the medoid with the most reachable nodes.
    finite = np.isfinite(d)
    medoid = np.lexsort((np.where(finite, d, 0).sum(1), -finite.sum(1)))[0]
    closest = np.full(len(candidates), np.inf)
    order = np.empty_like(candidates)
    v = medoid
    for t in range(len(order)):
        order[t] = candidates[v]
        np.minimum(closest, d[v], out=closest)
        closest[v] = -np.inf
        v = np.argmax(closest)
    return order


def sentinel_rotations(site_ids, W_phys, coords=None, *, stratify_all=False, group_ids=None):
    """Keep the original ID draw and sample two disjoint spatially stratified sets.

    The historical panels were sorted by site ID. For the additional draws,
    order the remaining sites by their nearest coverage centre and distance
    to that centre (graph hops on the power grid). Each equal-count stratum
    supplies one site to each draw, without replacement. With stratify_all,
    use all sites in the strata and draw all three rotations in one pass.
    For grouped sites, draw 10% of groups (rounded up), stratifying on the
    lowest-ID site in each group. All members follow their representative.
    """
    ids = np.asarray(site_ids, dtype=str)
    canonical = np.argsort(ids)
    if len(np.unique(ids)) != len(ids):
        raise ValueError("Sentinel site IDs must be unique")
    units = canonical
    if group_ids is not None:
        group_ids = np.asarray(group_ids)
        if group_ids.shape != ids.shape:
            raise ValueError("Expected one group ID per site")
        _, first = np.unique(group_ids[canonical], return_index=True)
        units = canonical[np.sort(first)]
        if len(units) < 3:
            raise ValueError("Three disjoint rotations require at least three groups")
    remaining, original = sentinels(len(units))
    distance = distances(W_phys, coords)
    centers = _coverage(distance, units)[:12]
    others = units if stratify_all else units[remaining]
    d = distance[np.ix_(others, centers)]
    groups = np.lexsort((d.min(axis=1), d.argmin(axis=1)))
    rng = np.random.default_rng(20261223)
    samples = np.array([rng.choice(group, size=3 if stratify_all else 2, replace=False)
                        for group in np.array_split(others[groups], len(original))])
    draws = samples.T if stratify_all else [units[original], *samples.T]
    if group_ids is not None:
        draws = [np.flatnonzero(np.isin(group_ids, group_ids[held])) for held in draws]
    return [(canonical[~np.isin(canonical, held)], np.sort(held)) for held in draws]


def geographic_hazards(coords, site_ids):
    """Greedy maximin centres on the road network, chosen before placement.

    Starting from the medoid, maximize separation from all earlier centres.
    Thus the last six are spread among the gaps in the first six.
    """
    distance = distances(None, coords)
    canonical = np.argsort(np.asarray(site_ids, dtype=str))
    centers = _coverage(distance, canonical)[:12]

    def footprints(indices):
        return [(int(j), r, np.flatnonzero(distance[j] <= r))
                for j in indices for r in (8, 15)]

    return footprints(centers[:6]), footprints(centers[6:])


def disjoint_hazards(coords, site_ids):
    """Alternate 8 km design and evaluation disks, independent of placement.

    Start at the most distant pair so even a small panel has separate disks
    whenever possible. If the entire network spans at most 16 km, retain that
    pair as the least-overlapping comparison and add no further disks.
    """
    sites = np.argsort(np.asarray(site_ids, dtype=str))
    d = distances(None, np.asarray(coords)[sites])
    i, j = np.unravel_index(d.argmax(), d.shape)
    centers = [i, j if i != j else 1]
    nearest = d[centers].min(axis=0)
    while len(centers) < 12 and nearest.max() > 16:
        centers.append(nearest.argmax())
        np.minimum(nearest, d[centers[-1]], out=nearest)
    disks = [(int(sites[c]), 8, np.sort(sites[d[c] <= 8])) for c in centers]
    return disks[::2], disks[1::2]


def _legacy_qr(basis, candidates):
    """Pivot on the eligible rows and freeze the seed at their numerical rank."""
    candidates = np.sort(np.asarray(candidates, dtype=int))
    B = np.asarray(basis[candidates], dtype=float)
    if not B.size:
        return candidates
    R, pivots = linalg.qr(B.T, mode="r", pivoting=True)
    tol = np.finfo(float).eps * max(B.shape) * abs(R[0, 0])
    eff_rank = np.count_nonzero(np.abs(R.diagonal()) > tol)
    if not eff_rank:
        return candidates
    order = candidates[pivots]
    if eff_rank == len(order):
        return order
    # In row-basis notation R[:r] = Q[:r] @ B[pivots].T. The triangular
    # seed gives the frozen D-optimal gains without forming a Gram matrix
    # in the original, possibly rank-deficient, mode space.
    projected = R[:eff_rank]
    tail = projected[:, eff_rank:]
    whitened = linalg.solve_triangular(projected[:, :eff_rank], tail)
    gains = np.log1p(np.einsum("ij,ij->j", whitened, whitened))
    gains[np.linalg.norm(tail, axis=0) <= tol] = 0.
    remaining = order[eff_rank:]
    return np.concatenate((order[:eff_rank], remaining[np.lexsort((remaining, -gains))]))


def eligible_candidates(candidates, input_supported):
    """Filter an existing installation pool without changing its sentinel draw."""
    candidates = np.asarray(candidates, dtype=int)
    return candidates[input_supported[candidates]]


def budget_record(requested_b, capacity: int):
    """Record the requested and achievable sizes of a nested layout."""
    if requested_b < 0:
        raise ValueError("Budget must be nonnegative")
    effective_b = min(requested_b, capacity)
    return dict(requested_b=int(requested_b), effective_b=int(effective_b),
                capacity_capped=bool(effective_b < requested_b))


def _budget(candidate_idx, max_budget):
    capacity = len(candidate_idx)
    return capacity if max_budget is None else budget_record(max_budget, capacity)["effective_b"]


class _Residual:
    """Schur columns for still-available sensors, with all sites as targets."""

    def __init__(self, cov, candidates, failed, probability):
        self.r = np.asfortranarray(cov[:, candidates], dtype=float)
        self.live = np.ones(len(cov), dtype=bool)
        footprint = np.asarray(list(failed))
        if footprint.size:
            self.live[footprint] = False
        self.probability = probability
        self.rows = np.arange(len(cov))
        self.position = self.rows.copy()

    def compact(self, selected):
        # A successful noiseless observation zeros its target row permanently.
        # Drop these rows in batches so BLAS keeps contiguous column storage.
        keep = ~(self.live[self.rows] & selected[self.rows])
        self.rows = self.rows[keep]
        self.position[self.rows] = np.arange(len(self.rows))
        self.r = np.asfortranarray(self.r[keep])

    def gains(self, pool, weights, noise):
        self.denom = self.r[self.position[pool], np.arange(len(pool))] + noise[pool]
        valid = self.live[pool] & (self.denom > 1e-12)
        self.denom[~valid] = np.inf
        if weights is None:
            norm = np.einsum("ij,ij->j", self.r, self.r)
        else:
            norm = np.einsum("ij,ij,i->j", self.r, self.r, weights[self.rows])
        return self.probability * norm / self.denom

    def observe(self, pool, j):
        if np.isfinite(self.denom[j]):
            col = self.r[:, j].copy()
            dger(-1 / self.denom[j], col, col[self.position[pool]],
                 a=self.r, overwrite_a=True)
        else:
            self.live[pool[j]] = False  # skip means retain its target row
        self.r[:, j] = self.r[:, -1]
        self.r = self.r[:, :-1]


def _best_gain(gain, pool):
    # Repeated signals can leave equivalent gains a few ULPs apart across
    # dense and sparse fits. Break numerical ties by site, not pool order.
    best = gain.max()
    ties = np.flatnonzero(gain >= best - 1e-12 * max(1., best))
    return ties[0] if len(ties) == 1 else ties[pool[ties].argmin()]


def _schur_order(cov, candidate_idx, footprints, probabilities, max_budget, weights, p_fail):
    pool = np.array(candidate_idx, dtype=int)
    order = np.empty(_budget(pool, max_budget), dtype=int)
    if weights is not None:
        weights = np.asarray(weights, dtype=float)
        if weights.shape != (len(cov),) or np.any(weights < 0):
            raise ValueError("Expected one nonnegative weight per target site")
    noise = cov.diagonal() * (p_fail / (1 - p_fail))
    selected = np.zeros(len(cov), dtype=bool)
    cases = [_Residual(cov, pool, failed, p)
             for failed, p in zip(footprints, probabilities, strict=True) if p]
    for t in range(len(order)):
        gain = np.zeros(len(pool))
        for case in cases:
            if not p_fail and t and t % 128 == 0:
                case.compact(selected)
            gain += case.gains(pool, weights, noise)
        j = _best_gain(gain, pool)
        order[t] = pool[j]
        selected[pool[j]] = True
        for case in cases:
            case.observe(pool, j)
        pool[j] = pool[-1]
        pool = pool[:-1]
    return order


def a_optimal(cov_phys, candidate_idx, p_fail=0., max_budget: int | None = None,
              target_weights: np.ndarray | None = None):
    """Exact posterior trace gains for noiseless or variance-inflated sensing.

    Noise p/(1-p) times the *initial* variance leaves p times that variance
    after a first direct observation. This approximates Bernoulli dropout.
    The default trace in physical units is equivalent to weighting the
    standardized covariance by the squared site scales.
    """
    return _schur_order(cov_phys, candidate_idx, [[]], [1.], max_budget,
                        target_weights, p_fail)


def block_a_optimal(cov_phys, candidate_idx, footprints, scenario_weights,
                    max_budget: int | None = None, target_weights: np.ndarray | None = None):
    """Exact expected trace reduction over fixed, possibly overlapping failures.

    Each footprint indexes failed candidates in the full site universe. Failed
    sites still count as prediction targets. Include an empty normal-service set.
    """
    p = np.asarray(scenario_weights, dtype=float)
    if np.any(p < 0) or not np.isclose(p.sum(), 1.0):
        raise ValueError("Expected nonnegative scenario weights summing to one")
    return _schur_order(cov_phys, candidate_idx, footprints, p, max_budget,
                        target_weights, 0.)


def mi_greedy(cov_std, candidate_idx, max_budget: int | None = None, target_idx=None):
    """Gaussian MI with the remaining candidates or a fixed disjoint target.

    For a fixed H, the conditional MI increment is half the log ratio of
    variances of j given S and given S union H. Update both by Schur steps.
    """
    candidate_idx = np.asarray(candidate_idx)
    order = np.empty(_budget(candidate_idx, max_budget), dtype=int)
    if not len(order):
        return order
    R = np.array(cov_std[np.ix_(candidate_idx, candidate_idx)], order="F", dtype=float)
    if target_idx is None:
        P = np.asfortranarray(_inverse(R))
    else:
        if np.intersect1d(candidate_idx, target_idx).size:
            raise ValueError("Targeted MI requires disjoint targets and candidates")
        cross = cov_std[np.ix_(target_idx, candidate_idx)]
        target = cov_std[np.ix_(target_idx, target_idx)]
        P = np.asfortranarray(R - cross.T @ linalg.solve(target, cross, assume_a="pos"))
    available = np.ones(len(candidate_idx), dtype=bool)
    for t in range(len(order)):
        if t and t % 128 == 0:
            # Keeping the surviving order also preserves the stored upper triangle.
            keep = np.ix_(available, available)
            R, P = np.asfortranarray(R[keep]), np.asfortranarray(P[keep])
            candidate_idx = candidate_idx[available]
            available = np.ones(len(candidate_idx), dtype=bool)
        # Maximizing the ratio of conditional variances is equivalent to maximizing MI.
        if target_idx is None:
            gain = R.diagonal() * P.diagonal()
            gain[~available] = -np.inf
        else:
            gain = np.full(len(candidate_idx), -np.inf)
            np.divide(R.diagonal(), P.diagonal(), out=gain, where=available)
        v = _best_gain(gain, candidate_idx)
        order[t] = candidate_idx[v]
        available[v] = False
        for A in (R, P):
            col = np.concatenate((A[:v, v], A[v, v:]))
            dsyr(-1 / col[v], col, a=A, overwrite_a=True)
    return order


def orders(rep, cov, scale, W_phys, coords, candidate_idx):
    candidates = np.sort(candidate_idx)
    rng = np.random.default_rng(20261223)
    degree = np.asarray(W_phys.sum(axis=1)).ravel()
    V = rep.U[candidates] * np.sqrt(rep.energy)
    pivots = linalg.qr(V.T, mode="r", pivoting=True, check_finite=False)[1]
    physical = cov.std * scale[:, None] * scale
    rankings = {
        "random_mean": np.stack([rng.permutation(candidates) for _ in range(20)]),
        "physical_degree": candidates[np.argsort(-degree[candidates], kind="stable")],
        "spatial_coverage": _coverage(distances(W_phys, coords), candidates),
        "legacy_unweighted_uk_qr": _legacy_qr(rep.U_raw[:, :rep.K_raw], candidates),
        "weighted_spectral_qr": candidates[pivots],
        "graph_bayes_a_optimal": a_optimal(physical, candidates),
        "mi_greedy": mi_greedy(cov.std, candidates),
        "fault_resilient_a_optimal": a_optimal(physical, candidates, p_fail=.2),
    }
    return {name: np.atleast_2d(order) for name, order in rankings.items()}
