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


def _fused(lw, precision, graph, fusion, weight, beta):
    if fusion == "lw":
        return lw
    prior = graph + beta * np.eye(len(graph))
    if fusion == "covariance":
        return (1 - weight) * lw + weight * _corr(_inverse(prior))
    if fusion == "precision":
        scale_match = np.trace(precision) / np.trace(prior)
        fused_prec = (1 - weight) * precision + weight * scale_match * prior
        return _corr(_inverse(fused_prec))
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
    medoid = np.lexsort((candidates, np.where(finite, d, 0).sum(1), -finite.sum(1)))[0]
    closest = np.full(len(candidates), np.inf)
    order = np.empty_like(candidates)
    v = medoid
    for t in range(len(order)):
        order[t] = candidates[v]
        np.minimum(closest, d[v], out=closest)
        closest[v] = -np.inf
        v = np.argmax(closest)
    return order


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


def a_optimal(cov_phys, candidate_idx, p_fail=0.):
    """Exact posterior trace gains for noiseless or variance-inflated sensing.

    Noise p/(1-p) times the *initial* variance leaves p times that variance
    after a first direct observation. This approximates Bernoulli dropout.
    """
    R = np.array(cov_phys, dtype=float, order="F", copy=True)
    noise = R.diagonal().copy() * (p_fail / (1 - p_fail))
    available = np.zeros(len(R), dtype=bool)
    available[candidate_idx] = True
    order = np.empty_like(candidate_idx)
    for t in range(len(order)):
        denom = R.diagonal() + noise
        gain = np.einsum("ij,ij->j", R, R)
        np.divide(gain, denom, out=gain, where=denom > 0)
        gain[~available] = -np.inf
        v = order[t] = np.argmax(gain)
        available[v] = False
        if denom[v] > 0:
            col = R[:, v].copy()
            dger(-1 / denom[v], col, col, a=R, overwrite_a=True)
    return order


def mi_greedy(cov_std, candidate_idx):
    """Krause Gaussian MI. Track both conditional variance and complement precision."""
    R = np.array(cov_std[np.ix_(candidate_idx, candidate_idx)], order="F", dtype=float)
    P = np.asfortranarray(_inverse(R))
    order = np.empty_like(candidate_idx)
    available = np.ones(len(order), dtype=bool)
    for t in range(len(order)):
        # Maximizing the ratio of conditional variances is equivalent to maximizing MI.
        gain = R.diagonal() * P.diagonal()
        gain[~available] = -np.inf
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
