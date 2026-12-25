"""Train-only multilayer spectra and out-of-window energy transfer (Q1–Q2)."""

import gc
from contextlib import nullcontext
from dataclasses import dataclass

import numpy as np
from scipy import linalg, sparse
from scipy.special import softmax, xlogy

from .data_loading import _column_blocks, window_stats


# Covers L0/L1 through SimBench L1 (5,477 sites). At 6,144 each float64 matrix is 288 MiB.
DENSE_FALLBACK_MAX_N = 6144


def standardize_window(filled, mu=None, sd=None, *, out=None):
    """Use the fit window's scale before centering, including on later windows."""
    if mu is None:
        mu, sd = window_stats(filled)
    if out is None and filled.size < 1_000_000:
        return (filled - mu) / sd
    mu, sd = np.broadcast_to(mu, filled.shape), np.broadcast_to(sd, filled.shape)
    if out is None:
        dtype = np.result_type(filled, mu, sd)
        out = np.empty_like(filled, dtype=dtype if dtype.kind == "f" else float)
    for cols in _column_blocks(filled):
        block = out[:, cols]
        np.subtract(filled[:, cols], mu[:, cols], out=block)
        np.divide(block, sd[:, cols], out=block)
    return out


def _unit_columns(x):
    # Centering a constant carry-forward block can leave roundoff in every row.
    constant = np.ptp(x, axis=0) == 0
    tolerance = 1e-12 * np.maximum(1.0, np.max(np.abs(x), axis=0))
    centered = x - x.mean(axis=0)
    norm = np.linalg.norm(centered, axis=0)
    return np.divide(centered, norm, out=np.zeros_like(centered), where=~constant & (norm > tolerance))


def _laplacian(w):
    # Reduce the same nonzero neighbors in site order as the CSR path. Tiny
    # differences in degree can rotate a repeated low-frequency eigenspace.
    w = np.asarray(w, dtype=float)
    degree = np.array([row[row != 0].sum() for row in w])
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


def _neighbor_indices(scores, start, k):
    """Rank on a 1e-12 grid, then by increasing site index within each tie."""
    rows, n = scores.shape
    rank = np.round(-scores, 12)
    rank[np.arange(rows), start + np.arange(rows)] = np.inf
    return np.argsort(rank, axis=1, kind="stable")[:, :min(k, n - 1)]


def _neighbors(scores, k):
    idx = _neighbor_indices(scores, 0, k)
    keep = np.zeros_like(scores, dtype=bool)
    np.put_along_axis(keep, idx, True, axis=1)
    return keep


def _adjacency(scores):
    keep = _neighbors(scores, 8)
    # A rounded zero is absent, even when a dot product leaves a positive ULP.
    w = np.where(keep & (scores > 5e-13), scores, 0)
    return np.maximum(w, w.T)


def _histogram_tables(z, block_size):
    t, n = z.shape
    bins = np.empty((n, t), dtype=np.uint8)
    for start in range(0, n, block_size):
        block = z[:, start:start + block_size]
        cut = np.quantile(block, np.arange(1, 16) / 16, axis=0)
        for i, q in enumerate(cut.T, start):
            bins[i] = np.searchsorted(q, z[:, i])
    # Lookup tables turn each entropy calculation into sums over integer counts.
    p = np.arange(t + 1) / t
    entropy = -xlogy(p, p)
    marginal = np.array([entropy[np.bincount(x)].sum() for x in bins])
    return bins, entropy, marginal


def _pair_mi(i, j, bins, entropy, marginal):
    codes = (bins[i] << 4) + bins[j]
    ids = codes + (np.arange(j.size) << 8)[:, None]
    counts = np.bincount(ids.ravel(), minlength=j.size * 256)
    joint = entropy[counts].reshape(-1, 256).sum(axis=1)
    return marginal[i] + marginal[j] - joint


def _mutual_information(z, screen):
    """Histogram MI in nats. Ties stay together, even for zero-heavy counts."""
    n = z.shape[1]
    tables = _histogram_tables(z, n)
    mi = np.zeros((n, n))
    for i, row in enumerate(np.triu(screen, 1)):
        j = np.flatnonzero(row)
        if j.size:
            mi[i, j] = _pair_mi(i, j, *tables)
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


def _unit_rows(z, block_size):
    """Keep one contiguous time series per site, limiting normalization workspace."""
    t, n = z.shape
    rows = np.empty((n, t), dtype=z.dtype if z.dtype.kind == "f" else float)
    for start in range(0, n, block_size):
        rows[start:start + block_size] = _unit_columns(z[:, start:start + block_size]).T
    return rows


def _neighbor_block(scores, start, k, *, binary=False):
    idx = _neighbor_indices(scores, start, k)
    rows, k = idx.shape
    data = np.ones(idx.size, dtype=bool) if binary else np.take_along_axis(scores, idx, 1).ravel()
    out = sparse.csr_matrix((data, idx.ravel(), np.arange(rows + 1) * k), shape=scores.shape)
    if not binary:
        out.data[out.data <= 5e-13] = 0
        out.eliminate_zeros()
    return out


def _symmetric_max(blocks):
    w = sparse.vstack(blocks, format="csr")
    return w.maximum(w.T).tocsr()


def _sparse_pearson(z, block_size, *, screen=False):
    x = _unit_rows(z, block_size)
    pearson, neighbors = [], []
    for start in range(0, len(x), block_size):
        corr = x[start:start + block_size] @ x.T
        if screen:
            neighbors.append(_neighbor_block(np.abs(corr), start, 64, binary=True))
        pearson.append(_neighbor_block(corr, start, 8))
    return _symmetric_max(pearson), _symmetric_max(neighbors) if screen else None


def _screened_adjacency(scores, block_size):
    n = scores.shape[0]
    blocks = []
    for start in range(0, n, block_size):
        part = scores[start:start + block_size]
        values = np.zeros(part.shape)
        values[np.repeat(np.arange(part.shape[0]), np.diff(part.indptr)), part.indices] = part.data
        blocks.append(_neighbor_block(values, start, 8))
    return _symmetric_max(blocks)


def _sparse_mi(z, screen, block_size):
    tables = _histogram_tables(z, block_size)
    upper = sparse.triu(screen, 1, format="csr").astype(float)
    # Bound joint histogram IDs even for long records and high-degree hubs.
    batch = max(1, 2**20 // len(z))
    for i, (lo, hi) in enumerate(zip(upper.indptr[:-1], upper.indptr[1:], strict=True)):
        for start in range(lo, hi, batch):
            section = slice(start, min(start + batch, hi))
            upper.data[section] = _pair_mi(i, upper.indices[section], *tables)
    return _screened_adjacency(upper + upper.T, block_size)


def _sparse_lag(z, screen, block_size):
    prev = _unit_rows(z[:-1], block_size)
    scores = screen.astype(float)
    batch = max(1, 2**20 // len(z))
    for start in range(0, len(prev), block_size):
        curr = _unit_columns(z[1:, start:start + block_size]).T
        auto = np.einsum("ij,ij->i", curr, prev[start:start + block_size])
        for i, (observed, a) in enumerate(zip(curr, auto, strict=True), start):
            lo, hi = scores.indptr[i:i + 2]
            for offset in range(lo, hi, batch):
                section = slice(offset, min(offset + batch, hi))
                neighbors = prev[scores.indices[section]]
                lag, corr = neighbors @ observed, neighbors @ prev[i]
                denom = (1 - a**2) * (1 - corr**2)
                num = (lag - a * corr)**2
                scores.data[section] = np.divide(num, denom, out=np.zeros_like(num),
                                                 where=denom > 1e-12)
    return _screened_adjacency(scores, block_size)


def sparse_layer_adjacencies(Z, W_phys, *, block_size=512):
    """Build all five undirected graphs using bounded row blocks and screened pairs."""
    n = Z.shape[1]
    physical = sparse.csr_matrix(W_phys, dtype=float)
    if n == 1:
        return (physical, *(sparse.csr_matrix((1, 1)) for _ in range(4)))
    if block_size < 1:
        raise ValueError("block_size must be positive")
    block_size = min(block_size, n - 1)
    pearson, screen = _sparse_pearson(Z, block_size, screen=True)
    screen = screen.maximum(physical > 0)
    screen = screen.maximum(screen.T).tocsr()
    nonlinear = _sparse_mi(Z, screen, block_size)
    lagged = _sparse_lag(Z, screen, block_size)
    stability = sparse.csr_matrix((n, n))
    for block in np.array_split(Z, 5):
        adjacency, _ = _sparse_pearson(block, block_size)
        stability += (adjacency > 0).astype(float) / 5.
    return physical, pearson, nonlinear, lagged, stability


def sparse_laplacian(W_csr):
    """Symmetric normalized Laplacian with a unit diagonal at isolated sites."""
    w = sparse.csr_matrix(W_csr, dtype=float, copy=True)
    w.eliminate_zeros()
    w.sort_indices()
    degree = np.array([w.data[i:j].sum() for i, j in zip(w.indptr[:-1], w.indptr[1:], strict=True)])
    d = np.sqrt(np.where(degree > 0, degree, 1))
    w.data /= np.repeat(d, np.diff(w.indptr))
    w.data /= d[w.indices]
    return sparse.eye(w.shape[0], format="csr") - w


def sparse_layers(Z, W_phys, *, block_size=512):
    return [sparse_laplacian(w) for w in sparse_layer_adjacencies(Z, W_phys, block_size=block_size)]


def combine_sparse(Ls_csr, w):
    if np.all(np.asarray(w) == 1 / len(Ls_csr)):
        return sum(Ls_csr) / len(Ls_csr)
    return sum(a * lap for a, lap in zip(w, Ls_csr, strict=True))


def rewire_degree_preserving_sparse(W_csr, rng):
    """Replay the dense double-edge switches using paired CSR slots for each edge."""
    out = sparse.csr_matrix(W_csr, copy=True)
    out.eliminate_zeros()
    out.sort_indices()
    n, m = out.shape[0], out.nnz // 2
    if m < 2 or 2 * m == n * (n - 1):
        return out
    cols, ptr = out.indices, out.indptr
    # Transposing the slot numbers pairs u->v with v->u in row-major edge order.
    slots = np.arange(out.nnz, dtype=cols.dtype)
    twin = sparse.csr_matrix((slots, cols, ptr), shape=out.shape).T.tocsr().data
    first = slots[slots < twin]
    second = twin[first]
    del slots, twin
    for start in range(0, 3 * m, 4096):
        count = min(4096, 3 * m - start)
        for i, j, flip in rng.integers((m, m, 2), size=(count, 3)):
            ui, vi, xj, yj = first[i], second[i], first[j], second[j]
            if flip:
                xj, yj = yj, xj
            u, v, x, y = cols[vi], cols[ui], cols[yj], cols[xj]
            if u == x or v == y or u == y or v == x:
                continue
            if y in cols[ptr[u]:ptr[u + 1]] or v in cols[ptr[x]:ptr[x + 1]]:
                continue
            cols[ui], cols[yj], cols[xj], cols[vi] = y, u, v, x
            out.data[vi], out.data[yj] = out.data[yj], out.data[vi]
            second[i], first[j], second[j] = yj, xj, vi
    out.has_sorted_indices = False
    out.sort_indices()
    return out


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


def choose_weights(inner_layers, Z_fit, Z_hold, supported_mask=None, *, graphs=None):
    """Maximize inner holdout retention at the fit-only equal-weight bandwidth."""
    if supported_mask is not None:
        keep = np.asarray(supported_mask, dtype=bool)
        if keep.shape != (Z_fit.shape[1],):
            raise ValueError("Expected one support flag per site")
        Z_fit = np.where(keep, Z_fit, 0.)
        Z_hold = np.where(keep, Z_hold, 0.)
    csr = sparse.issparse(inner_layers[0])
    blend = combine_sparse if csr else combine
    singles = np.eye(len(inner_layers))
    equal = singles.mean(axis=0)
    lap = blend(inner_layers, equal)
    if csr:
        equal_basis, _, info = sparse_basis_and_bandwidth(lap, Z_fit)
        k = info["k_resolved"]
    else:
        evals, equal_basis = _eigh(lap)
        k = _k95(_energy(Z_fit.T @ Z_fit, equal_basis), evals)
    gram = Z_hold.T @ Z_hold
    loss = np.array([lap.multiply(gram).sum() if csr else np.einsum("ij,ij->", lap, gram)
                     for lap in inner_layers]) / gram.trace()
    # Use the same 1e-12 grid as layer construction for reduction-order noise.
    loss = np.round(loss, 12)

    def retained(lap, graph=None):
        # At wide ranks score the smaller complement, including its fractional block.
        n = lap.shape[0]
        if k == n:
            return 1.
        if k <= n // 2:
            return _energy(gram, _fixed_modes(lap, k, graph=graph)).sum()
        return 1 - _energy(gram, _fixed_modes(lap, n - k, highest=True)).sum()

    scores = [retained(lap, None if graphs is None else graphs[i])
              for i, lap in enumerate(inner_layers)]
    first, second = np.argsort(-np.round(scores, 12), kind="stable")[:2]
    blends = [softmax(-loss / tau) for tau in (.05, .15, .40)]
    blends += [(singles[first] + singles[second]) / 2,
               (singles[first] + equal) / 2, (singles[second] + equal) / 2]
    candidates = np.vstack((singles, equal, blends))
    scores.append(_energy(gram, equal_basis[:, :k]).sum())
    scores.extend(retained(blend(inner_layers, w)) for w in blends)
    entropy = -xlogy(candidates, candidates).sum(axis=1)
    return candidates[np.argmax(np.round(scores + 1e-4 * entropy, 12))], int(first)


def _energy(gram, u):
    power = np.einsum("ij,ij->j", u, gram @ u).clip(min=0)
    return power / gram.trace()


def _tied(evals, k, tie_tol=1e-10):
    boundary = evals[k - 1]
    return np.abs(evals - boundary) <= tie_tol * max(1., abs(boundary))


def _fixed_basis(evals, basis, k):
    """Factor of the fixed-width energy operator in ascending or descending order.

    If k takes r of m tied modes, keep all m columns with weight sqrt(r/m).
    Their squared projection then contributes r/m of the block energy under
    any orthogonal change of basis. The operator's trace remains k.
    """
    tied = np.flatnonzero(_tied(evals, k))
    start, stop = tied[0], tied[-1] + 1
    if stop == k:
        return basis[:, :k]
    scaled = basis[:, :stop].copy()
    scaled[:, start:] *= np.sqrt((k - start) / (stop - start))
    return scaled


def _valid_eigenpairs(lap, vals, vecs, count, norm_inf=None):
    if (vals.shape != (count,) or vecs.shape != (lap.shape[0], count)
            or not np.isfinite(vals).all() or not np.isfinite(vecs).all()):
        return False
    if norm_inf is None:
        norm_inf = np.linalg.norm(lap, ord=np.inf)
    residual = np.linalg.norm(lap @ vecs - vecs * vals, axis=0).max()
    return residual <= 1e-8 * max(1., norm_inf)


def _dense_fallback(lap, lo, hi):
    n = lap.shape[0]
    if n > DENSE_FALLBACK_MAX_N:
        raise RuntimeError("Subset eigensolver returned incomplete/invalid eigenpairs above dense fallback bound")
    if sparse.issparse(lap):
        lap = lap.toarray(order="F")
    vals, vecs = _eigh(lap)
    if not _valid_eigenpairs(lap, vals, vecs, n):
        raise RuntimeError("Dense fallback returned incomplete/invalid eigenpairs")
    return vals[lo:hi + 1], vecs[:, lo:hi + 1]


def _checked_eigh_subset(lap, lo, hi):
    vals, vecs = linalg.eigh(lap, subset_by_index=(lo, hi), check_finite=False)
    if not _valid_eigenpairs(lap, vals, vecs, hi - lo + 1):
        return _dense_fallback(lap, lo, hi)
    return vals, vecs


def _block_diagonal_eigh(lap, lo, hi):
    """Solve a disconnected sparse symmetric matrix above the dense bound component-by-component."""
    if not sparse.issparse(lap) or lap.shape[0] <= DENSE_FALLBACK_MAX_N:
        return None
    n = lap.shape[0]
    w = sparse.csr_matrix(lap, dtype=float, copy=True)
    w.eliminate_zeros()
    n_comp, labels = sparse.csgraph.connected_components(w, directed=False)
    if n_comp <= 1:
        return None
    counts = np.bincount(labels)
    if int(counts.max()) > DENSE_FALLBACK_MAX_N:
        return None
    groups = np.split(np.argsort(labels, kind="stable"), np.cumsum(counts)[:-1])
    comp_vals, comp_vecs = [], []
    for sites in groups:
        if len(sites) == 1:
            idx = int(sites[0])
            val = np.array([float(w[idx, idx])], dtype=float)
            vec = np.ones((1, 1), dtype=float)
        else:
            block = w[sites][:, sites].toarray(order="F")
            val, vec = _eigh(block)
            if not _valid_eigenpairs(block, val, vec, len(sites)):
                raise RuntimeError("Component dense eigensolver returned incomplete/invalid eigenpairs")
        comp_vals.append(val)
        comp_vecs.append(vec)
    all_vals = np.concatenate(comp_vals)
    comp_ids = np.repeat(np.arange(n_comp), counts)
    local_cols = np.concatenate([np.arange(c) for c in counts])
    chosen = np.argsort(all_vals, kind="mergesort")[lo:hi + 1]
    vals = all_vals[chosen]
    vecs = np.zeros((n, len(chosen)), dtype=float)
    for out_j, pos in enumerate(chosen):
        c = comp_ids[pos]
        vecs[groups[c], out_j] = comp_vecs[c][:, local_cols[pos]]
    return vals, vecs


def _fixed_spectrum(lap, k, *, graph=None, highest=False):
    """Look beyond the requested rank until its entire tied block is available."""
    n = lap.shape[0]
    count = min(n, k + 1)
    while True:
        if sparse.issparse(lap) and not highest and _prefer_partial(n, count):
            u, _, values = _low_modes(lap, count, graph=graph)
        else:
            subset = (n - count, n - 1) if highest else (0, count - 1)
            blocked = _block_diagonal_eigh(lap, *subset)
            if blocked is not None:
                values, u = blocked
            else:
                if sparse.issparse(lap):
                    lap = lap.toarray(order="F")
                if count == n:
                    values, u = _eigh(lap)
                else:
                    values, u = _checked_eigh_subset(lap, *subset)
            if highest:
                values, u = values[::-1], u[:, ::-1]
        if len(values) == n or not _tied(values, k)[-1]:
            return values, u
        count = min(n, len(values) + max(8, count // 2))


def _fixed_modes(lap, k, *, graph=None, highest=False):
    values, u = _fixed_spectrum(lap, k, graph=graph, highest=highest)
    return _fixed_basis(values, u, k)


def _k95(p, evals=None):
    if evals is None:
        return int(np.searchsorted(p.cumsum(), .95) + 1)
    return _k95_with_ties(p, evals)


def _k95_with_ties(energy, evals, tie_tol=1e-8, *, target_energy=.95, diagnostics=None):
    """Close the passband at the end of the first-hit eigenvalue's entire block."""
    evals = np.asarray(evals)
    # An explicit cap can leave a lookahead eigenvalue outside the energy budget.
    raw = min(int(np.searchsorted(np.cumsum(energy), target_energy)) + 1, len(energy))
    boundary = evals[raw - 1]
    tied = np.flatnonzero(_tied(evals, raw, tie_tol))
    resolved = int(tied[-1]) + 1
    if diagnostics is not None:
        following = float(evals[resolved]) if resolved < len(evals) else None
        gap = None if following is None else following - float(evals[resolved - 1])
        diagnostics.update(k_raw_before_tie=raw, k_resolved=resolved,
                           boundary_multiplicity=len(tied), expanded_for_tie=resolved > raw,
                           boundary_eigenvalue=float(boundary), next_eigenvalue=following,
                           boundary_gap=gap)
    return resolved


def _eigh(lap):
    return linalg.eigh(lap, driver="evd", check_finite=False)


def _basis(lap):
    return _eigh(lap)[1]


def _prefer_partial(n, k):
    # ARPACK stores at least 2k Lanczos vectors. Orthogonalization quickly
    # dominates the sparse matvecs once the requested basis gets wide.
    return 3 * k < n and k <= 1024


def _component_nullspace(lap, graph=None):
    """Build one disjoint, unit-norm column per component with a zero mode.

    A normalized layer supplies W and hence sqrt(degree). With only L available,
    D-W and regular components have constant modes. For nonuniform normalized
    components recover the relative square roots by fixing one entry and solving
    the remaining equations of L u = 0. A blend of normalized operators may
    have no common null vector, even on a connected component.
    """
    w = sparse.csr_matrix(lap if graph is None else graph, dtype=float, copy=True)
    w.eliminate_zeros()
    _, labels = sparse.csgraph.connected_components(w, directed=False)
    root = np.ones(len(labels))
    constant = np.bincount(labels, weights=(lap @ root)**2) < 1e-26
    if graph is not None:
        degree = np.asarray(w.sum(axis=1)).ravel()
        root = np.sqrt(np.where((degree > 0) & ~constant[labels], degree, 1.))
    elif not constant.all():
        # Pin one node per component. Singletons need no linear solve.
        free = ~constant[labels]
        free[np.unique(labels, return_index=True)[1]] = False
        if free.any():
            grounded = lap[free][:, free]
            rhs = -(lap[free][:, ~free] @ root[~free])
            # Avoid fill-in from a direct factorization on large multilayer graphs.
            root[free], status = sparse.linalg.cg(grounded, rhs, rtol=1e-14)
            if status:
                raise ValueError("Could not resolve the component nullspace")
    root /= np.sqrt(np.bincount(labels, weights=root**2)[labels])
    # The project's normalized Laplacian has L_ii=1 at a degree-zero site.
    # In contrast, a zero diagonal singleton in D-W is itself a null mode.
    residual = lap @ root  # Disjoint supports, so this checks every column at once.
    valid = np.bincount(labels, weights=residual**2) < 1e-24
    if graph is not None and not valid[labels[degree > 0]].all():
        raise ValueError("Component modes do not match the normalized Laplacian")
    if np.linalg.norm(residual[valid[labels]]) >= 1e-12:
        raise ValueError("Component nullspace residual exceeds tolerance")
    groups = np.split(np.argsort(labels, kind="stable"), np.cumsum(np.bincount(labels))[:-1])
    return groups, root, valid


def _deflated_dense_fallback(lap, k, zero):
    n = lap.shape[0]
    if n > DENSE_FALLBACK_MAX_N:
        raise RuntimeError("Subset eigensolver returned incomplete/invalid eigenpairs above dense fallback bound")
    dense = lap.toarray(order="F") if sparse.issparse(lap) else np.array(lap, dtype=float, copy=True, order="F")
    norm_inf = float(np.linalg.norm(dense, ord=np.inf))
    target = dense
    if zero is not None:
        shift = 1. + norm_inf
        target = dense + shift * np.outer(zero, zero)
    vals, vecs = _eigh(target)
    vals_k, vecs_k = vals[:k], vecs[:, :k]
    if not _valid_eigenpairs(dense, vals_k, vecs_k, k, norm_inf):
        raise RuntimeError("Dense fallback returned incomplete/invalid eigenpairs")
    if zero is not None and k > 0 and np.max(np.abs(zero @ vecs_k)) > 1e-10:
        raise RuntimeError("Deflated dense fallback lost orthogonality to component nullspace")
    return vals_k, vecs_k


def _positive_modes(lap, k, zero):
    """Complete the low spectrum of one component, including repeated frequencies."""
    n = lap.shape[0]
    skip = int(zero is not None)
    if not _prefer_partial(n, k):
        return _deflated_dense_fallback(lap, k, zero)
    rng = np.random.default_rng(20261222)
    # The maximum absolute row sum bounds the spectrum of both D-W and
    # normalized layers, including their weighted combinations.
    norm_inf = np.max(np.asarray(abs(lap).sum(axis=1)))
    shift = 1. + norm_inf
    operator = lap
    if zero is not None:
        operator = sparse.linalg.LinearOperator(
            lap.shape, matvec=lambda x: lap @ x + shift * zero * (zero @ x), dtype=float)
    try:
        values, u = sparse.linalg.eigsh(operator, k=k, which="SA", v0=rng.normal(size=n))
    except sparse.linalg.ArpackError:
        return _deflated_dense_fallback(lap, k, zero)
    if not _valid_eigenpairs(lap, values, u, k, norm_inf):
        return _deflated_dense_fallback(lap, k, zero)
    if values.min() <= np.finfo(float).eps:
        return _deflated_dense_fallback(lap, k, zero)

    # A gap among Lanczos Ritz values can hide a missing vector even below
    # the gap. Check the minimum on the orthogonal complement of *all* modes
    # through the requested width, using the wider of the two tie tolerances.
    bound = values.max()
    cutoff = bound + 1e-8 * max(1., abs(bound))
    if zero is not None:
        u = np.column_stack((zero, u))
    found, _ = linalg.qr(u, mode="economic", check_finite=False)

    def deflated(x):
        parallel = found @ (found.T @ x)
        y = lap @ (x - parallel)
        return y - found @ (found.T @ y) + shift * parallel

    complement = sparse.linalg.LinearOperator(lap.shape, matvec=deflated, dtype=float)
    while found.shape[1] < n:
        try:
            extra, vector = sparse.linalg.eigsh(
                complement, k=1, which="SA", v0=rng.normal(size=n), tol=0.)
        except sparse.linalg.ArpackError:
            return _deflated_dense_fallback(lap, k, zero)
        if not _valid_eigenpairs(lap, extra, vector, 1, norm_inf):
            return _deflated_dense_fallback(lap, k, zero)
        if extra[0] > cutoff:
            break
        vector -= found @ (found.T @ vector)
        found = np.column_stack((found, vector / np.linalg.norm(vector)))

    # Rayleigh–Ritz in the completed span. Its analytic zero block is already
    # diagonal, so preserve it exactly even for very weakly connected graphs.
    positive = found[:, skip:]
    values, rotation = _eigh(positive.T @ (lap @ positive))
    return values[:k], positive @ rotation[:, :k]


def _low_modes(lap, k, *, graph=None):
    """Return ordered eigenvectors, partial-solver flag and matching eigenvalues."""
    n = lap.shape[0]
    if _prefer_partial(n, k):
        groups, root, valid = _component_nullspace(lap, graph)
        c = int(valid.sum())
        if k < c:
            k = min(n, c + 1)
        values, u = np.zeros(k), np.zeros((n, k))
        for j, i in enumerate(np.flatnonzero(valid)):
            sites = groups[i]
            u[sites, j] = root[sites]
        # Equal positive frequencies on disconnected components can also
        # disappear in a single Krylov solve. Merge their local spectra.
        positive = []
        if k > c:
            for sites, has_zero in zip(groups, valid, strict=True):
                width = min(k - c, len(sites) - int(has_zero))
                if not width:
                    continue
                block = lap if len(groups) == 1 else lap[sites][:, sites]
                vals, vectors = _positive_modes(block, width, root[sites] if has_zero else None)
                positive.extend((val, sites, v) for val, v in zip(vals, vectors.T, strict=True))
            positive.sort(key=lambda item: item[0])
            for j, (value, sites, vector) in enumerate(positive[:k - c], c):
                values[j] = value
                u[sites, j] = vector
        return u, True, values
    blocked = _block_diagonal_eigh(lap, 0, k - 1)
    if blocked is not None:
        return blocked[1], False, blocked[0]
    dense = lap.toarray(order="F") if sparse.issparse(lap) else np.array(lap, dtype=float, copy=False, order="F")
    if k == n or n <= DENSE_FALLBACK_MAX_N:
        values, u = _eigh(dense)
        if not _valid_eigenpairs(dense, values, u, n):
            raise RuntimeError("Dense eigensolver returned incomplete/invalid eigenpairs")
        return u if k == n else u[:, :k].copy(), False, values[:k]
    values, u = _checked_eigh_subset(dense, 0, k - 1)
    return u, False, values


def _projected_energy(z, u, *, center=None):
    """Normalize by the whole signal, including energy outside a partial basis."""
    total = np.einsum("ij,ij->", z, z) if center is None else 0.
    power = np.zeros(u.shape[1])
    for start in range(0, len(z), 512):
        block = z[start:start + 512]
        if center is not None:
            block = block - center
            total += np.einsum("ij,ij->", block, block)
        projection = block @ u
        power += np.einsum("ij,ij->j", projection, projection)
    if total <= 0:
        raise ValueError("No training energy")
    return power / total


def sparse_basis_and_bandwidth(L_csr, Z_fit, *, target_energy=.95, k_init=512,
                               k_step=256, k_max=None, graph=None):
    """Return (basis, per-mode energy, diagnostics) for the training passband.

    Supply graph=W for an individual layer to construct its modes from the
    original degrees. k_requested counts eigenpairs returned by the final solve,
    including the complete kernel. k_resolved closes the
    target-frequency block, or reports the explicit cap if insufficient. At
    k_max a single lookahead mode tests whether the cap splits a tied block.
    """
    return _adaptive_spectrum(L_csr, Z_fit, k_init, target_energy, k_step, k_max, graph=graph)[:3]


def _adaptive_spectrum(L_csr, Z_fit, k_init, target_energy=.95, k_step=256, k_max=None, *,
                       graph=None, min_width=0):
    n = L_csr.shape[0]
    limit = n if k_max is None else min(k_max, n)
    if min(k_init, k_step, limit) < 1 or not 0 < target_energy <= 1:
        raise ValueError("Require positive mode counts and target energy in (0, 1]")
    k = min(k_init, limit)
    requests = []
    while True:
        if k < limit and not _prefer_partial(n, k):
            k = limit  # A full solve need only run once.
        if k == limit < n:
            k += 1  # Inspect the next frequency even if the cap misses the target.
        requests.append(k)
        u, used_sparse, evals = _low_modes(L_csr, k, graph=graph)
        k = len(evals)  # The analytic kernel can exceed the initial request.
        energy = _projected_energy(Z_fit, u[:, :limit])
        cumulative = energy.cumsum()
        if k == n == limit:
            cumulative[-1] = 1.  # Complete orthonormal basis, up to roundoff.
        below = bool(cumulative[-1] < target_energy)
        info = dict(k_requested=k, requests=requests, used_sparse=used_sparse,
                    truncated_below_target=below)
        resolved = _k95_with_ties(energy, evals, target_energy=target_energy, diagnostics=info)
        # The first mode *outside* the block establishes that the block is complete.
        if resolved > limit or (k > limit and _tied(evals, limit, 1e-8)[limit]):
            raise ValueError("k_max cuts the boundary eigenspace; increase k_max")
        fixed_complete = not min_width or (k > min_width and not _tied(evals, min_width)[-1])
        if k == n or k > limit or (k < limit and fixed_complete and resolved < k):
            info["energy_captured"] = float(cumulative[resolved - 1])
            info["boundary_residual"] = _boundary_residual(L_csr, u, evals, resolved)
            return u[:, :limit], energy, info, evals[:limit]
        del u
        # Avoid successive near-identical ARPACK solves for high bandwidths.
        k = min(k + max(k_step, k // 2), limit)


def _boundary_residual(lap, basis, evals, k):
    v = basis[:, k - 1]
    return float(np.linalg.norm(lap @ v - evals[k - 1] * v))


def _dense_bandwidth(lap, basis, evals, energy):
    info = dict(k_requested=len(evals), used_sparse=False, truncated_below_target=False)
    k = _k95_with_ties(energy, evals, diagnostics=info)
    info["energy_captured"] = float(energy[:k].sum())
    info["boundary_residual"] = _boundary_residual(lap, basis, evals, k)
    return info


@dataclass
class Representation:
    U_raw: np.ndarray
    K_raw: int
    U: np.ndarray
    energy: np.ndarray
    L: np.ndarray | sparse.csr_matrix
    metrics: dict
    controls: dict
    spectral: dict | None = None


def _fit_sparse(filled, physical, w, best, mu, sd, directed, stage):
    """Fit the same controls, releasing each combined operator after its solve."""
    z = standardize_window(filled, mu, sd)
    with stage("layers") as report:
        graphs = sparse_layer_adjacencies(z, physical)
        laps = [sparse_laplacian(g) for g in graphs]
        if report is not None:
            report["layer_nnz"] = [lap.nnz for lap in laps]
    uniform = np.all(w == w[0])
    equal = np.full(len(laps), 1 / len(laps))
    if not uniform:
        layer = graphs[np.argmax(w)] if np.max(w) == 1 else None
        u, energy, opt = sparse_basis_and_bandwidth(combine_sparse(laps, w), z, graph=layer)
    # R1 is scored at the *weighted* bandwidth even when K_std is smaller.
    width = 0 if uniform else opt["k_resolved"]
    start = max(512, width)
    with stage("combine"):
        lap = combine_sparse(laps, equal)
    with stage("spectral") as report:
        base, std_energy, std, evals = _adaptive_spectrum(lap, z, start, min_width=width)
        if report is not None:
            report["spectral"] = std
            if not uniform:
                report["spectral_weighted"] = opt
    k_raw = _k95(_projected_energy(filled, base, center=mu), evals)
    if k_raw == base.shape[1] < lap.shape[0]:
        # Raw-scale power or its boundary tie can require additional modes.
        start = base.shape[1] + 256
        del base
        base, _, raw_info, evals = _adaptive_spectrum(lap, filled - mu, start, min_width=width)
        k_raw = raw_info["k_resolved"]
        std_energy = _projected_energy(z, base)
    del lap
    if uniform:
        u, energy, opt = base, std_energy, std
    k = opt["k_resolved"]

    gram = z.T @ z
    del z
    trace = gram.trace()
    values, pca = linalg.eigh(gram.T, driver="evd", overwrite_a=True, check_finite=False)
    p = values[::-1].clip(min=0) / trace
    metrics = dict(K_raw=k_raw, K_std=std["k_resolved"], K_optw=k,
                   d_eff=float(np.exp(-xlogy(p, p).sum())), d95=_k95(p))
    controls = dict(R1_std_eq=_fixed_basis(evals, base, k),
                    train_pca=_fixed_basis(values[::-1], pca[:, ::-1], k).copy())
    del pca, gram
    gc.collect()

    controls["physical_only"] = _fixed_modes(laps[0], k, graph=graphs[0])
    controls["best_train_single_layer"] = (
        u[:, :k] if w[best] == 1 else
        controls["physical_only"] if best == 0 else _fixed_modes(laps[best], k, graph=graphs[best]))
    rng = np.random.default_rng(20261222)
    rewired = [sparse_laplacian(rewire_degree_preserving_sparse(g, rng)) for g in graphs]
    del graphs
    controls["degree_rewired"] = _fixed_modes(combine_sparse(rewired, w), k)
    del rewired
    if directed is not None:
        routing = sparse.csr_matrix(directed)
        if routing.nnz and (routing != routing.T).nnz:
            controls["directed_routing"] = _fixed_modes(directed_routing_laplacian(routing), k)
    weighted = combine_sparse(laps, equal if uniform else w)
    del laps
    gc.collect()
    return Representation(base, k_raw, u, energy, weighted, metrics, controls,
                          spectral=dict(K_std=std, K_optw=opt))


def fit_representation(filled_train, W_phys, w, best_single, *, mu=None, sd=None,
                       W_phys_directed=None, sparse_graph_layers=False, stage=lambda _: nullcontext()):
    """Fit all controls. An optional stage context records layer and bandwidth diagnostics."""
    if mu is None or sd is None:
        mu, sd = window_stats(filled_train)
    if sparse_graph_layers:
        return _fit_sparse(filled_train, W_phys, np.asarray(w), best_single, mu, sd,
                           W_phys_directed, stage)
    raw = filled_train - mu
    z = standardize_window(filled_train, mu, sd)
    with stage("layers") as report:
        graphs = _layer_adjacencies(z, W_phys)
        laps = [_laplacian(g) for g in graphs]
        if report is not None:
            report["layer_nnz"] = [np.count_nonzero(lap) for lap in laps]
    with stage("combine"):
        equal = np.mean(laps, axis=0)
    with stage("spectral") as report:
        equal_evals, equal_basis = _eigh(equal)
    if np.all(w == w[0]):
        weighted, evals, u = equal, equal_evals, equal_basis
    else:
        weighted = combine(laps, w)
        evals, u = _eigh(weighted)
    gram = z.T @ z
    energy = _energy(gram, u)
    eigenvalues, pca = linalg.eigh(gram, driver="evd", check_finite=False)
    p = eigenvalues[::-1].clip(min=0) / gram.trace()
    k_raw = _k95(_energy(raw.T @ raw, equal_basis), equal_evals)
    opt = _dense_bandwidth(weighted, u, evals, energy)
    k = opt["k_resolved"]
    std = opt if weighted is equal else _dense_bandwidth(
        equal, equal_basis, equal_evals, _energy(gram, equal_basis))
    metrics = dict(K_raw=k_raw, K_std=std["k_resolved"], K_optw=k,
                   d_eff=float(np.exp(-xlogy(p, p).sum())), d95=_k95(p))
    if report is not None:
        report["spectral"] = std
        if weighted is not equal:
            report["spectral_weighted"] = opt
    physical = _fixed_modes(laps[0], k)
    if w[best_single] == 1:
        single = u[:, :k]
    else:
        single = physical if best_single == 0 else _fixed_modes(laps[best_single], k)
    rng = np.random.default_rng(20261222)
    rewired = combine([_laplacian(rewire_degree_preserving(g, rng)) for g in graphs], w)
    controls = dict(physical_only=physical, best_train_single_layer=single,
                    R1_std_eq=_fixed_basis(equal_evals, equal_basis, k),
                    train_pca=_fixed_basis(eigenvalues[::-1], pca[:, ::-1], k),
                    degree_rewired=_fixed_modes(rewired, k))
    if W_phys_directed is not None:
        routing = sparse.csr_matrix(W_phys_directed)
        if routing.nnz and (routing != routing.T).nnz:
            controls["directed_routing"] = _fixed_modes(directed_routing_laplacian(routing), k)
    return Representation(equal_basis, k_raw, u, energy, weighted, metrics, controls,
                          spectral=dict(K_std=std, K_optw=opt))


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
    evals, basis = _eigh(supra)
    k_sup = _k95(_energy(lifted, basis), evals)
    evals, basis = _eigh(np.mean(laps, axis=0))
    k_node = _k95(_energy(gram, basis), evals)
    return dict(N=n, n_layers=count, omega=omega, K_supra=k_sup, K_collapsed=k_node,
                rho_supra=1 - k_sup / (n * count), rho_collapsed=1 - k_node / n,
                floor=1 - 1 / count)
