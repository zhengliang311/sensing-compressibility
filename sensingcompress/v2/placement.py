"""Training-only covariance selection and nested sensor placements."""

from dataclasses import dataclass

import numpy as np
from scipy import linalg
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
    prior = graph + beta * np.eye(len(graph))
    if fusion == "covariance":
        return (1 - weight) * lw + weight * _corr(_inverse(prior))
    if fusion == "precision":
        scale_match = np.trace(precision) / np.trace(prior)
        fused_prec = (1 - weight) * precision + weight * scale_match * prior
        covariance = _inverse(fused_prec)
        return _corr(covariance) if normalize else covariance
    raise ValueError(fusion)


def fit_covariance(Z, L, params):
    sample, lw = ledoit_wolf(Z)
    precision = _inverse(lw) if params["fusion"] == "precision" else None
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


def sentinel_rotations(site_ids, W_phys, coords=None):
    """Keep the original ID draw and sample two disjoint spatially stratified sets.

    The historical panels were sorted by site ID. For the additional draws,
    order the remaining sites by their nearest coverage centre and distance
    to that centre (graph hops on the power grid). Each equal-count stratum
    supplies one site to each draw, without replacement.
    """
    ids = np.asarray(site_ids, dtype=str)
    canonical = np.argsort(ids)
    if len(np.unique(ids)) != len(ids):
        raise ValueError("Sentinel site IDs must be unique")
    remaining, original = sentinels(len(ids))
    distance = distances(W_phys, coords)
    centers = _coverage(distance, canonical)[:12]
    others = canonical[remaining]
    d = distance[np.ix_(others, centers)]
    groups = np.lexsort((d.min(axis=1), d.argmin(axis=1)))
    rng = np.random.default_rng(20261223)
    pairs = np.array([rng.choice(group, size=2, replace=False)
                      for group in np.array_split(others[groups], len(original))])
    draws = [canonical[original], *pairs.T]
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


def _legacy_qr(basis, candidates):
    """Row QR with the original index tie rule and fixed-seed D-optimal tail."""
    B = np.ascontiguousarray(basis[candidates])
    m, k = B.shape
    rank = min(k, m)
    Q = np.empty((rank, k))
    scores = np.einsum("ij,ij->i", B, B)
    order = np.empty(m, dtype=int)
    tol = 256 * np.finfo(float).eps
    for t in range(rank):
        best = scores.max()
        v = np.argmax(scores >= best - tol * (1 + abs(best)))
        order[t] = v
        r = B[v].copy()
        for _ in range(2):
            r -= (Q[:t] @ r) @ Q[:t]
        Q[t] = r / np.linalg.norm(r)
        scores -= (B @ Q[t]) ** 2
        scores[v] = -np.inf
    if rank < m:
        seed = B[order[:rank]]
        factor = linalg.cholesky(seed.T @ seed, lower=True)
        whitened = linalg.solve_triangular(factor, B.T, lower=True)
        gains = np.log1p(np.einsum("ij,ij->j", whitened, whitened))
        gains[~np.isfinite(scores)] = -np.inf
        for t in range(rank, m):
            best = gains.max()
            v = np.argmax(gains >= best - tol * (1 + abs(best)))
            order[t] = v
            gains[v] = -np.inf
    return candidates[order]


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
        ties = np.flatnonzero(gain == gain.max())
        j = ties[0] if len(ties) == 1 else ties[pool[ties].argmin()]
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
        v = np.argmax(gain)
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
