"""Multi-layer graph construction per 立项书 §5.1 (line 194-206).

Each layer prescribed by the proposal is implemented as a separate function returning
a sparse symmetric (or directed) adjacency. Layers are then stacked into a
supra-adjacency / super-Laplacian elsewhere (see ``sensingcompress.theory.multilayer_gsp``).

Prescribed layers (立项书 §5.1):
  Layer 1 (line 198): 物理拓扑层 — road / power line / (for EPA: geographic distance)
  Layer 2 (line 199): Pearson 相关层
  Layer 3 (line 200): 互信息层
  Layer 4 (line 201): Granger 因果层
  Layer 5 (line 202): 动态时变层 (time-varying slices)

EPA-specific addition (立项书 §10.4 line 455):
  - geographic distance (== Layer 1 substitute)
  - wind correlation (this module's ``wind_correlation``, requires ERA5 data)
  - historical concentration correlation (== Layer 2)

HDF5 storage spec (执行方案 §8.2 line 439-443) uses these exact group names:
  graph/physical, graph/correlation, graph/mi, graph/granger, graph/temporal
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import scipy.sparse as sp


def _require_ball_tree():
    try:
        from sklearn.neighbors import BallTree
    except ModuleNotFoundError as exc:
        raise ModuleNotFoundError(
            "scikit-learn is required to build physical distance KNN graph layers. "
            "Install scikit-learn or use cached graph layers for this experiment."
        ) from exc
    return BallTree


def _require_mutual_info_regression():
    try:
        from sklearn.feature_selection import mutual_info_regression
    except ModuleNotFoundError as exc:
        raise ModuleNotFoundError(
            "scikit-learn is required to build mutual-information graph layers. "
            "Install scikit-learn or use precomputed/screened MI graph caches."
        ) from exc
    return mutual_info_regression


# ---------------------------------------------------------------------------
# Layer 1 — physical / distance topology
# ---------------------------------------------------------------------------

def freeway_topology(
    fwy: np.ndarray,
    direction: np.ndarray,
    abs_pm: np.ndarray,
    k: int = 4,
    sigma_pm: float = 1.0,
) -> sp.csr_matrix:
    """Layer 1 for transportation networks: along-freeway road topology.

    Per 立项书 §5.1 line 198: "层 1：物理拓扑层（**道路连接**、电网线路）".
    Per 执行方案 §10.1 line 434 the canonical PeMS implementation builds the
    road graph via OSMnx; here we use a simpler equivalent that requires no
    external geocoding: detectors on the same (Freeway, Direction) are
    connected to their k nearest **along-freeway** neighbours by post-mile
    (Abs_PM). Stations on different freeways or different directions are
    NOT connected at this layer (interchanges and ramps are handled in the
    metadata's FF / OR / FR detector types, which are excluded by the
    mainline filter).

    The resulting graph is a union of one chain per (Fwy, Dir) — a faithful
    discretisation of the physical road network for mainline traffic.

    Parameters
    ----------
    fwy, direction : (N,) arrays of freeway number (int-like) and direction
        ('N' / 'S' / 'E' / 'W') strings.
    abs_pm : (N,) absolute post-mile (real, monotonic along each freeway).
    k : per-station, connect to k nearest along-freeway neighbours
        (default 4 = two upstream, two downstream).
    sigma_pm : Gaussian-kernel bandwidth in post-mile units (typically miles).
    """
    fwy = np.asarray(fwy)
    direction = np.asarray(direction)
    abs_pm = np.asarray(abs_pm, dtype=np.float64)
    N = len(fwy)
    rows, cols, data = [], [], []
    for f in np.unique(fwy):
        for d in np.unique(direction[fwy == f]):
            idx = np.where((fwy == f) & (direction == d))[0]
            if len(idx) < 2:
                continue
            order = idx[np.argsort(abs_pm[idx])]
            for i_pos, i in enumerate(order):
                lo = max(0, i_pos - k)
                hi = min(len(order), i_pos + k + 1)
                for j in order[lo:hi]:
                    if j == i:
                        continue
                    dist = abs(abs_pm[i] - abs_pm[j])
                    if dist == 0:
                        w = 1.0
                    else:
                        w = float(np.exp(-(dist ** 2) / (2 * sigma_pm ** 2)))
                    rows.append(int(i)); cols.append(int(j)); data.append(w)
    W = sp.csr_matrix((data, (rows, cols)), shape=(N, N))
    W = W.maximum(W.T)
    W.setdiag(0.0); W.eliminate_zeros()
    return W.tocsr()


def physical_distance_knn(
    lat: np.ndarray,
    lon: np.ndarray,
    k: int = 8,
    sigma_km: float = 50.0,
    symmetrize: bool = True,
) -> sp.csr_matrix:
    """K-NN with Haversine distance + Gaussian kernel weights.

    Used as Layer 1 substitute for EPA (立项书 §10.4 line 455 — stations have no
    physical connection). For PeMS / power-grid systems, replace with the actual
    network adjacency.

    Parameters
    ----------
    lat, lon : (N,) arrays in degrees, WGS84.
    k        : number of nearest neighbours per node.
    sigma_km : Gaussian kernel bandwidth in km. Pairs at distance d get weight
               exp(-d^2 / 2 sigma^2). Default 50 km targets sub-state correlations.
    symmetrize : if True, take elementwise max of W and W.T so the graph is symmetric.

    Returns
    -------
    W : (N, N) CSR sparse, non-negative weights, zero diagonal.
    """
    N = len(lat)
    coords_rad = np.column_stack([np.deg2rad(lat), np.deg2rad(lon)])
    BallTree = _require_ball_tree()
    tree = BallTree(coords_rad, metric="haversine")
    dist_rad, idx = tree.query(coords_rad, k=min(k + 1, N))
    dist_km = dist_rad[:, 1:] * 6371.0
    nbr = idx[:, 1:]

    rows, cols, data = [], [], []
    for i in range(N):
        for jp, j in enumerate(nbr[i]):
            w = float(np.exp(-(dist_km[i, jp] ** 2) / (2 * sigma_km ** 2)))
            rows.append(i); cols.append(int(j)); data.append(w)
    W = sp.csr_matrix((data, (rows, cols)), shape=(N, N))
    if symmetrize:
        W = W.maximum(W.T)
    W.setdiag(0.0)
    W.eliminate_zeros()
    return W.tocsr()


# ---------------------------------------------------------------------------
# Layer 2 — Pearson correlation
# ---------------------------------------------------------------------------

def correlation_pearson(
    X: np.ndarray,
    k: int | None = None,
    threshold: float | None = None,
    keep_negative: bool = False,
) -> sp.csr_matrix:
    """Pearson correlation graph (立项书 §5.1 line 199).

    Parameters
    ----------
    X : (T, N) signal matrix; columns are nodes.
    k : if given, keep top-K positive correlations per row (mutual K-NN-corr).
    threshold : if given, keep all pairs with |corr| >= threshold.
                If both k and threshold are None, return the dense |corr| with diagonal zeroed.
    keep_negative : if True, edge weight is |corr|; else weight is max(0, corr).
    """
    if X.ndim != 2:
        raise ValueError("X must be (T, N)")
    N = X.shape[1]
    C = np.corrcoef(X.T)            # (N, N)
    C = np.nan_to_num(C, nan=0.0, posinf=0.0, neginf=0.0)
    np.fill_diagonal(C, 0.0)
    W_dense = np.abs(C) if keep_negative else np.maximum(0.0, C)

    if k is not None:
        keep_mask = np.zeros_like(W_dense, dtype=bool)
        for i in range(N):
            order = np.argsort(W_dense[i])[::-1][:k]
            keep_mask[i, order] = True
        W_dense = np.where(keep_mask, W_dense, 0.0)
    if threshold is not None:
        W_dense = np.where(W_dense >= threshold, W_dense, 0.0)

    W = sp.csr_matrix(W_dense)
    W = W.maximum(W.T)              # symmetrise top-K asymmetry
    W.setdiag(0.0)
    W.eliminate_zeros()
    return W.tocsr()


# ---------------------------------------------------------------------------
# Layer 3 — mutual information (Kraskov-style, via sklearn)
# ---------------------------------------------------------------------------

def mutual_information(
    X: np.ndarray,
    k_neighbors: int = 5,
    k: int | None = None,
    threshold: float | None = None,
    random_state: int | None = 0,
    n_jobs: int = -1,
) -> sp.csr_matrix:
    """MI graph (立项书 §5.1 line 200) using a k-NN estimator (Kraskov 2004).

    sklearn's ``mutual_info_regression`` implements Kraskov's estimator;
    we run it row-wise (each node as target, all others as features) and
    symmetrise the resulting MI matrix. Rows are processed in parallel via
    joblib threading (sklearn's MI releases the GIL).

    Cost: O(N^2 T log T). For N ~ 100, T ~ 366 this is ~5-10 s; with
    n_jobs=-1 on 8 cores the row loop scales near-linearly.

    Parameters
    ----------
    X : (T, N).
    k_neighbors : Kraskov's k (typical 3-10).
    k, threshold : same sparsification semantics as ``correlation_pearson``.
    n_jobs : passed to joblib; -1 = all cores. 1 disables parallelism.
    """
    from joblib import Parallel, delayed

    N = X.shape[1]
    mutual_info_regression = _require_mutual_info_regression()

    def _mi_row(i: int) -> tuple[int, np.ndarray]:
        Y = X[:, i]
        Xrest = np.delete(X, i, axis=1)
        mi = mutual_info_regression(
            Xrest, Y, n_neighbors=k_neighbors, random_state=random_state,
        )
        return i, mi

    rows = Parallel(n_jobs=n_jobs, backend="threading")(
        delayed(_mi_row)(i) for i in range(N)
    )

    M = np.zeros((N, N))
    for i, mi in rows:
        M[i, :i] = mi[:i]
        M[i, i + 1:] = mi[i:]
    M = 0.5 * (M + M.T)
    np.fill_diagonal(M, 0.0)

    if k is not None:
        keep_mask = np.zeros_like(M, dtype=bool)
        for i in range(N):
            order = np.argsort(M[i])[::-1][:k]
            keep_mask[i, order] = True
        M = np.where(keep_mask, M, 0.0)
    if threshold is not None:
        M = np.where(M >= threshold, M, 0.0)

    W = sp.csr_matrix(M)
    W = W.maximum(W.T)
    W.setdiag(0.0)
    W.eliminate_zeros()
    return W.tocsr()


# ---------------------------------------------------------------------------
# Layer 4 — Granger causality
# ---------------------------------------------------------------------------

def granger_causality(
    X: np.ndarray,
    max_lag: int = 5,
    alpha: float = 0.05,
    standardize: bool = True,
) -> sp.csr_matrix:
    """Pairwise Granger-causality graph (立项书 §5.1 line 201).

    Edge i -> j present iff series i Granger-causes series j at significance
    ``alpha`` over lags 1..max_lag (joint F-test). Edge weight is
    ``-log10(p_value)`` so larger means more significant.

    The result is **directed** (asymmetric). Caller decides whether to symmetrise
    (e.g., via ``W = (W + W.T) / 2`` or ``W.maximum(W.T)``) before passing into
    a Laplacian.

    Implementation is a custom vectorised OLS (no statsmodels) to avoid the
    per-pair Python overhead that makes statsmodels' ``grangercausalitytests``
    unusable beyond N ~ 200. For each target j we (1) fit the lag-only
    "restricted" model once, (2) for each candidate cause i compute the F-test
    incrementally via the partial-residual / orthogonalisation identity:

        e_r = y - Z_r @ beta_r                   (restricted residuals)
        rss_r = ||e_r||^2
        Z_i_perp = Z_i - Z_r (Z_r^T Z_r)^-1 Z_r^T Z_i   (Z_i orthogonal to Z_r)
        e_f = e_r - Z_i_perp (Z_i_perp^T Z_i_perp)^-1 Z_i_perp^T e_r
        rss_f = ||e_f||^2
        F = ((rss_r - rss_f) / p) / (rss_f / (T - 2p - 1))

    where Z_r holds p lagged copies of y_j and Z_i holds p lagged copies of x_i.
    Cost is ~O(N^2 p^3) with a small constant — practical up to N ~ 2000.
    """
    from scipy.stats import f as f_dist

    T, N = X.shape
    if standardize:
        X = (X - X.mean(axis=0, keepdims=True)) / (X.std(axis=0, keepdims=True) + 1e-12)

    p = max_lag
    n = T - p                                            # rows in design matrix
    if n <= 2 * p + 1:
        raise ValueError(f"T={T} too small for max_lag={p}")

    # Lagged tensor: X_lag[t, l, j] = X[p-l-1+t, j]  (l=0 is lag-1, l=p-1 is lag-p)
    X_lag = np.empty((n, p, N), dtype=np.float64)
    for l in range(p):
        X_lag[:, l, :] = X[p - 1 - l : T - 1 - l, :]
    Y = X[p:, :]                                          # (n, N) targets

    df1 = p
    df2 = n - 2 * p - 1
    log10_eps = 1e-300

    rows, cols, data = [], [], []
    for j in range(N):
        Z_r = X_lag[:, :, j]                              # (n, p)
        ZrT_Zr = Z_r.T @ Z_r                              # (p, p)
        try:
            ZrT_Zr_inv = np.linalg.inv(ZrT_Zr + 1e-12 * np.eye(p))
        except np.linalg.LinAlgError:
            continue
        beta_r = ZrT_Zr_inv @ (Z_r.T @ Y[:, j])            # (p,)
        e_r = Y[:, j] - Z_r @ beta_r                       # (n,)
        rss_r = float(e_r @ e_r)
        if rss_r <= 0:
            continue

        # Project all candidate Z_i onto subspace orthogonal to Z_r in one shot
        # P_perp = I - Z_r (Z_r^T Z_r)^-1 Z_r^T
        # X_lag_perp[:, :, i] = P_perp @ X_lag[:, :, i]
        ZrT_X = np.einsum("nl,nki->lki", Z_r, X_lag)       # (p, p, N)
        proj  = np.einsum("lki,jl->jki", ZrT_X, Z_r @ ZrT_Zr_inv)  # (n, p, N)
        X_perp = X_lag - proj                              # (n, p, N)

        for i in range(N):
            if i == j:
                continue
            Zi_perp = X_perp[:, :, i]                       # (n, p)
            ZpT_Zp = Zi_perp.T @ Zi_perp
            try:
                ZpT_Zp_inv = np.linalg.inv(ZpT_Zp + 1e-12 * np.eye(p))
            except np.linalg.LinAlgError:
                continue
            beta_i = ZpT_Zp_inv @ (Zi_perp.T @ e_r)         # (p,)
            e_f = e_r - Zi_perp @ beta_i                    # (n,)
            rss_f = float(e_f @ e_f)
            if rss_f <= 0:
                continue
            F = ((rss_r - rss_f) / df1) / (rss_f / df2)
            if F <= 0 or not np.isfinite(F):
                continue
            pval = 1.0 - f_dist.cdf(F, df1, df2)
            if pval < alpha:
                rows.append(i); cols.append(j)
                data.append(-float(np.log10(pval + log10_eps)))
    return sp.csr_matrix((data, (rows, cols)), shape=(N, N))


# ---------------------------------------------------------------------------
# Layer 5 — time-varying slices
# ---------------------------------------------------------------------------

def temporal_slices(
    X: np.ndarray,
    window: int = 30,
    stride: int = 7,
    layer_fn: Callable[[np.ndarray], sp.csr_matrix] | None = None,
    **layer_kwargs,
) -> list[sp.csr_matrix]:
    """Sliding-window time-varying graph (立项书 §5.1 line 202).

    Slides a window of length ``window`` along the time axis with given ``stride``;
    on each window applies ``layer_fn`` (default: ``correlation_pearson``) to
    produce one (N, N) snapshot.

    Returns a list of CSR matrices, one per window position, in temporal order.
    """
    layer_fn = layer_fn or correlation_pearson
    T, N = X.shape
    snapshots: list[sp.csr_matrix] = []
    for t0 in range(0, T - window + 1, stride):
        chunk = X[t0:t0 + window]
        W = layer_fn(chunk, **layer_kwargs)
        snapshots.append(W)
    return snapshots


# ---------------------------------------------------------------------------
# EPA-specific — wind correlation (requires ERA5)
# ---------------------------------------------------------------------------

def wind_correlation(
    lat: np.ndarray,
    lon: np.ndarray,
    era5_path: str,
    method: str = "vector_corr",
    k: int | None = None,
    threshold: float | None = None,
) -> sp.csr_matrix:
    """Wind-based functional connectivity for EPA stations.

    立项书 §10.4 line 455: '构造功能性网络——基于地理距离 + **风场相关性** +
    历史浓度相关性'.

    Parameters
    ----------
    lat, lon  : (N,) station coordinates (degrees).
    era5_path : path to NetCDF with ``u10``, ``v10`` variables on a (time, lat, lon)
                grid covering all stations.
    method    : how to define inter-station wind similarity.
        - 'vector_corr' : Pearson correlation of (u, v) concatenated time series.
        - 'cosine'      : cosine similarity of mean wind vector at each station.
        - 'transport'   : asymmetric — fraction of timesteps when wind blows from
                          i toward j. (For directed transport graph.)
    k, threshold : sparsification semantics matching other layers.
    """
    import xarray as xr  # local import; xarray is heavy
    ds = xr.open_dataset(era5_path)
    if "u10" not in ds.data_vars or "v10" not in ds.data_vars:
        raise ValueError(f"ERA5 file missing u10/v10: have {list(ds.data_vars)}")

    # Interpolate ERA5 grid to each station location, building (T, N) for u and v
    # ERA5 longitudes are [-180, 180] in our request; xarray handles via .sel(method='nearest')
    lat_da = xr.DataArray(lat, dims="station")
    lon_da = xr.DataArray(lon, dims="station")
    u_st = ds["u10"].interp(latitude=lat_da, longitude=lon_da, method="linear")
    v_st = ds["v10"].interp(latitude=lat_da, longitude=lon_da, method="linear")
    U = u_st.values  # (T, N)
    V = v_st.values  # (T, N)
    N = U.shape[1]

    if method == "vector_corr":
        # Stack [u; v] vertically -> (2T, N), correlate columns
        Z = np.vstack([U, V])
        Z = Z - Z.mean(axis=0, keepdims=True)
        norm = np.linalg.norm(Z, axis=0, keepdims=True) + 1e-12
        Cmat = (Z / norm).T @ (Z / norm)
        np.fill_diagonal(Cmat, 0.0)
        W = np.maximum(0.0, Cmat)
    elif method == "cosine":
        u_bar = U.mean(axis=0); v_bar = V.mean(axis=0)
        speed = np.sqrt(u_bar ** 2 + v_bar ** 2) + 1e-12
        W = (u_bar[:, None] * u_bar[None, :] + v_bar[:, None] * v_bar[None, :]) / (
            speed[:, None] * speed[None, :]
        )
        W = np.maximum(0.0, W)
        np.fill_diagonal(W, 0.0)
    elif method == "transport":
        # For each pair (i, j), fraction of t where wind at i points toward j.
        # Bearing from i to j (radians):
        bearing = np.arctan2(
            (lon[None, :] - lon[:, None]) * np.cos(np.deg2rad(0.5 * (lat[:, None] + lat[None, :]))),
            (lat[None, :] - lat[:, None]),
        )
        bearing[np.eye(N, dtype=bool)] = 0.0
        # Wind direction at each station, each time: arctan2(v, u) but cardinal convention
        # We use math convention here (atan2(v, u)); both sides consistent.
        wind_angle = np.arctan2(V, U)              # (T, N)
        diff = wind_angle[:, :, None] - bearing[None, :, :]   # (T, N, N)
        cos_align = np.cos(diff)
        # Transport: fraction of timesteps with cos > 0 (within +/-90 deg of toward-j)
        W = (cos_align > 0).mean(axis=0)
        np.fill_diagonal(W, 0.0)
    else:
        raise ValueError(f"unknown method: {method!r}")

    if k is not None:
        keep_mask = np.zeros_like(W, dtype=bool)
        for i in range(N):
            order = np.argsort(W[i])[::-1][:k]
            keep_mask[i, order] = True
        W = np.where(keep_mask, W, 0.0)
    if threshold is not None:
        W = np.where(W >= threshold, W, 0.0)

    Wsp = sp.csr_matrix(W)
    if method != "transport":
        Wsp = Wsp.maximum(Wsp.T)
    Wsp.setdiag(0.0)
    Wsp.eliminate_zeros()
    return Wsp.tocsr()


__all__ = [
    "physical_distance_knn",
    "correlation_pearson",
    "mutual_information",
    "granger_causality",
    "temporal_slices",
    "wind_correlation",
]
