"""Train-only multilayer spectra and out-of-window energy transfer (Q1–Q2)."""

from dataclasses import dataclass

import numpy as np
from scipy import linalg, sparse
from scipy.special import softmax, xlogy

from .data_loading import window_stats


def standardize_window(filled, mu=None, sd=None):
    """Use the fit window's scale before centering, including on later windows."""
    if mu is None:
        mu, sd = window_stats(filled)
    return (filled - mu) / sd


def _unit_columns(x):
    # Centering a constant carry-forward block can leave roundoff in every row.
    constant = np.ptp(x, axis=0) == 0
    tolerance = 1e-12 * np.maximum(1.0, np.max(np.abs(x), axis=0))
    centered = x - x.mean(axis=0)
    norm = np.linalg.norm(centered, axis=0)
    return np.divide(centered, norm, out=np.zeros_like(centered), where=~constant & (norm > tolerance))


def _laplacian(w):
    degree = w.sum(axis=1)
    d = np.sqrt(np.where(degree > 0, degree, 1))
    return np.eye(len(w)) - w / d[:, None] / d


def directed_routing_laplacian(W_phys_directed):
    """Chung normalized Laplacian for edges from upstream rows to downstream columns.

    The walk follows routing weights with probability 0.85 and restarts uniformly
    otherwise. Outlets always restart, giving every site positive stationary mass.
    """
    w = sparse.csr_matrix(W_phys_directed, dtype=float)
    n = w.shape[0]
    if not n or w.shape[1] != n or not np.isfinite(w.data).all() or (w.data < 0).any():
        raise ValueError("Expected a nonempty square matrix of finite nonnegative routing weights")
    damping = .85
    degree = np.asarray(w.sum(axis=1)).ravel()
    scale = np.divide(damping, degree, out=np.zeros(n), where=degree > 0)
    routing = w.multiply(scale[:, None]).tocsr()

    # The uniform restart term in the stationary equation is a scalar times ones.
    # Solve for its direction on the sparse network before normalizing the mass.
    mass = sparse.linalg.spsolve(sparse.eye(n, format="csc") - routing.T, np.ones(n))
    root = np.sqrt(mass / mass.sum())
    walk = routing.toarray()
    walk += np.where(degree > 0, 1 - damping, 1.)[:, None] / n
    balanced = root[:, None] * walk / root
    return np.eye(n) - (balanced + balanced.T) / 2


def _neighbors(scores, k):
    k = min(k, len(scores) - 1)
    np.fill_diagonal(scores, -np.inf)
    idx = np.argpartition(scores, -k, axis=1)[:, -k:]
    keep = np.zeros_like(scores, dtype=bool)
    np.put_along_axis(keep, idx, True, axis=1)
    return keep


def _adjacency(scores):
    keep = _neighbors(scores, 8)
    w = np.where(keep & (scores > 0), scores, 0)
    return np.maximum(w, w.T)


def _mutual_information(z, screen):
    """Histogram MI in nats. Ties stay together, even for zero-heavy counts."""
    t, n = z.shape
    cut = np.quantile(z, np.arange(1, 16) / 16, axis=0)
    bins = np.array([np.searchsorted(q, x) for q, x in zip(cut.T, z.T)], dtype=np.uint8)
    # Lookup tables turn each entropy calculation into sums over integer counts.
    p = np.arange(t + 1) / t
    entropy = -xlogy(p, p)
    marginal = np.array([entropy[np.bincount(x)].sum() for x in bins])
    mi = np.zeros((n, n))
    for i, row in enumerate(np.triu(screen, 1)):
        j = np.flatnonzero(row)
        if j.size:
            codes = (bins[i] << 4) + bins[j]
            ids = codes + (np.arange(j.size) << 8)[:, None]
            counts = np.bincount(ids.ravel(), minlength=j.size * 256)
            joint = entropy[counts].reshape(-1, 256).sum(axis=1)
            mi[i, j] = marginal[i] + marginal[j] - joint
    return mi + mi.T


def _lag_scores(z, screen):
    """Partial R² for predicting i(t) from j(t-1) given i(t-1)."""
    prev = _unit_columns(z[:-1])
    lag = _unit_columns(z[1:]).T @ prev
    auto = lag.diagonal()[:, None]
    corr = prev.T @ prev
    denom = (1 - auto**2) * (1 - corr**2)
    num = (lag - auto * corr) ** 2
    return np.divide(num, denom, out=np.zeros_like(num), where=screen & (denom > 1e-12))


def _layer_adjacencies(Z, W_phys):
    physical = W_phys.toarray() if sparse.issparse(W_phys) else np.asarray(W_phys)
    x = _unit_columns(Z)
    corr = x.T @ x
    screen = _neighbors(np.abs(corr), 64) | (physical > 0)
    screen |= screen.T
    pearson = _adjacency(corr)
    nonlinear = _adjacency(_mutual_information(Z, screen))
    lagged = _adjacency(_lag_scores(Z, screen))
    stability = np.zeros_like(pearson)
    for block in np.array_split(Z, 5):
        b = _unit_columns(block)
        stability += (_adjacency(b.T @ b) > 0) / 5
    return physical, pearson, nonlinear, lagged, stability


def layers(Z, W_phys):
    """Five symmetric normalized Laplacians from a single fit window."""
    return [_laplacian(w) for w in _layer_adjacencies(Z, W_phys)]


def rewire_degree_preserving(w, rng):
    """Double-edge switches preserve undirected degrees and the edge-weight multiset.

    The null preserves counts of incident edges, not weighted node strengths.
    Use a fixed number of attempts, including rejected swaps on dense graphs.
    """
    out = w.toarray() if sparse.issparse(w) else np.array(w, copy=True)
    a, b = np.nonzero(np.triu(out, 1))
    m = len(a)
    if m < 2 or 2 * m == len(out) * (len(out) - 1):
        return out
    for i, j, flip in rng.integers((m, m, 2), size=(3 * m, 3)):
        u, v, x, y = a[i], b[i], a[j], b[j]
        if flip:
            x, y = y, x
        if u == x or v == y or u == y or v == x or out[u, y] or out[x, v]:
            continue
        out[u, y] = out[y, u] = out[u, v]
        out[x, v] = out[v, x] = out[x, y]
        out[u, v] = out[v, u] = out[x, y] = out[y, x] = 0
        b[i], a[j], b[j] = y, x, v
    return out


def combine(Ls, w):
    if np.all(np.asarray(w) == 1 / len(Ls)):
        return np.mean(Ls, axis=0)
    return sum(a * lap for a, lap in zip(w, Ls, strict=True))


def choose_weights(inner_layers, Z_fit, Z_hold, supported_mask=None):
    """Maximize inner holdout retention at the fit-only equal-weight bandwidth."""
    if supported_mask is not None:
        keep = np.asarray(supported_mask, dtype=bool)
        if keep.shape != (Z_fit.shape[1],):
            raise ValueError("Expected one support flag per site")
        Z_fit = np.where(keep, Z_fit, 0.)
        Z_hold = np.where(keep, Z_hold, 0.)
    equal_basis = _basis(np.mean(inner_layers, axis=0))
    k = _k95(_energy(Z_fit.T @ Z_fit, equal_basis))
    gram = Z_hold.T @ Z_hold
    loss = np.array([np.einsum("ij,ij->", lap, gram) for lap in inner_layers]) / gram.trace()
    singles = np.eye(len(loss))
    equal = singles.mean(axis=0)

    def retained(lap):
        # For a wide passband, measure the smaller orthogonal complement.
        n = len(lap)
        if k == n:
            return 1.
        low = k <= n // 2
        subset = (0, k - 1) if low else (k, n - 1)
        u = linalg.eigh(lap, subset_by_index=subset, check_finite=False)[1]
        fraction = _energy(gram, u).sum()
        return fraction if low else 1 - fraction

    scores = [retained(lap) for lap in inner_layers]
    first, second = np.argsort(-np.array(scores), kind="stable")[:2]
    blends = [softmax(-loss / tau) for tau in (.05, .15, .40)]
    blends += [(singles[first] + singles[second]) / 2,
               (singles[first] + equal) / 2, (singles[second] + equal) / 2]
    candidates = np.vstack((singles, equal, blends))
    scores.append(_energy(gram, equal_basis[:, :k]).sum())
    scores.extend(retained(combine(inner_layers, w)) for w in blends)
    entropy = -xlogy(candidates, candidates).sum(axis=1)
    return candidates[np.argmax(scores + 1e-4 * entropy)], int(first)


def _energy(gram, u):
    power = np.einsum("ij,ij->j", u, gram @ u).clip(min=0)
    return power / gram.trace()


def _k95(p):
    return int(np.searchsorted(p.cumsum(), .95) + 1)


def _basis(lap):
    return linalg.eigh(lap, driver="evd", check_finite=False)[1]


@dataclass
class Representation:
    U_raw: np.ndarray
    K_raw: int
    U: np.ndarray
    energy: np.ndarray
    L: np.ndarray
    metrics: dict
    controls: dict


def fit_representation(filled_train, W_phys, w, best_single, *, mu=None, sd=None,
                       W_phys_directed=None):
    if mu is None or sd is None:
        mu, sd = window_stats(filled_train)
    raw = filled_train - mu
    z = standardize_window(filled_train, mu, sd)
    graphs = _layer_adjacencies(z, W_phys)
    laps = [_laplacian(g) for g in graphs]
    equal = np.mean(laps, axis=0)
    equal_basis = _basis(equal)
    if np.all(w == w[0]):
        weighted, u = equal, equal_basis
    else:
        weighted = combine(laps, w)
        u = _basis(weighted)
    gram = z.T @ z
    energy = _energy(gram, u)
    eigenvalues, pca = linalg.eigh(gram, driver="evd", check_finite=False)
    p = eigenvalues[::-1].clip(min=0) / gram.trace()
    k_raw = _k95(_energy(raw.T @ raw, equal_basis))
    k = _k95(energy)
    metrics = dict(K_raw=k_raw, K_std=_k95(_energy(gram, equal_basis)), K_optw=k,
                   d_eff=float(np.exp(-xlogy(p, p).sum())), d95=_k95(p))
    physical = _basis(laps[0])[:, :k]
    if w[best_single] == 1:
        single = u[:, :k]
    else:
        single = physical if best_single == 0 else _basis(laps[best_single])[:, :k]
    rng = np.random.default_rng(20261222)
    rewired = combine([_laplacian(rewire_degree_preserving(g, rng)) for g in graphs], w)
    controls = dict(physical_only=physical, best_train_single_layer=single,
                    R1_std_eq=equal_basis[:, :k], train_pca=pca[:, ::-1][:, :k],
                    degree_rewired=_basis(rewired)[:, :k])
    if W_phys_directed is not None:
        routing = sparse.csr_matrix(W_phys_directed)
        if routing.nnz and (routing != routing.T).nnz:
            controls["directed_routing"] = _basis(directed_routing_laplacian(routing))[:, :k]
    return Representation(equal_basis, k_raw, u, energy, weighted, metrics, controls)


def retention(rep, Z_val, supported_mask=None):
    """Fraction of validation energy retained at the training bandwidth.

    The sensitivity zeroes unsupported input columns before projection.
    Restricting both factors to supported rows computes this ratio without
    refitting any basis, changing the bandwidth or drawing new controls.
    """
    gram = Z_val.T @ Z_val
    if gram.trace() <= 0:
        raise ValueError("No validation energy")
    n, k = len(gram), rep.metrics["K_optw"]
    bases = dict(R2_std_optw=rep.U[:, :k], **rep.controls)
    result = {name: float(_energy(gram, u).sum()) for name, u in bases.items()}
    supported_gram = None
    if supported_mask is not None:
        keep = np.asarray(supported_mask, dtype=bool)
        if keep.shape != (n,):
            raise ValueError("Expected one support flag per site")
        if not keep.all():
            supported_gram = gram[np.ix_(keep, keep)]
            if supported_gram.trace() <= 0:
                raise ValueError("No validation energy on training-supported sites")
        for name, basis in bases.items():
            result[name + "_supported_only"] = (
                result[name] if supported_gram is None
                else float(_energy(supported_gram, basis[keep]).sum())
            )
    rng = np.random.default_rng(20261222)
    random, supported_random = [], []
    for _ in range(20):
        # A Haar random subspace's orthogonal complement is also Haar.
        q = linalg.qr(rng.normal(size=(n, min(k, n - k))), mode="economic")[0]
        prop = _energy(gram, q).sum()
        random.append(prop if k <= n / 2 else 1 - prop)
        if supported_gram is not None:
            prop = _energy(supported_gram, q[keep]).sum()
            supported_random.append(prop if k <= n / 2 else 1 - prop)
    result["random_subspace_mean"] = float(np.mean(random))
    if supported_mask is not None:
        result["random_subspace_mean_supported_only"] = float(np.mean(supported_random or random))
        for short, name in (("R2", "R2_std_optw"), ("R1", "R1_std_eq"),
                            ("physical", "physical_only"), ("random", "random_subspace_mean")):
            if name in result:
                result[short + "_supported_only"] = result[name + "_supported_only"]
    return result


def proposition_one():
    """Measure the strong-coupling floor using independent white-noise signals."""
    rng = np.random.default_rng(20261222)
    n, count, omega = 60, 5, 10.0
    laps = [_laplacian(_adjacency(rng.random((n, n)))) for _ in range(count)]
    coupling = count * np.eye(count) - np.ones((count, count))
    supra = linalg.block_diag(*laps) + omega * np.kron(coupling, np.eye(n))
    x = rng.standard_normal((4096, n))
    gram = x.T @ x
    lifted = np.tile(gram, (count, count))
    k_sup = _k95(_energy(lifted, _basis(supra)))
    k_node = _k95(_energy(gram, _basis(np.mean(laps, axis=0))))
    return dict(N=n, n_layers=count, omega=omega, K_supra=k_sup, K_collapsed=k_node,
                rho_supra=1 - k_sup / (n * count), rho_collapsed=1 - k_node / n,
                floor=1 - 1 / count)
