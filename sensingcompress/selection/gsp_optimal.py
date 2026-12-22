"""Plan B: GSP-based optimal sampling (Chen et al. 2015).

Per 立项书 §5.4 line 246-248:

  > 利用定理 1，求图 Laplacian 的前 k 个特征向量，用 E-optimal / D-optimal
  > 采样集选择算法（Chen et al. 2015）。理论保证强但对图构造敏感。

Reference:
  Chen, S., Varma, R., Sandryhaila, A., & Kovacevic, J. (2015).
  "Discrete signal processing on graphs: Sampling theory." IEEE TSP 63(24).

Setup. Let L be a graph Laplacian (N x N) and U_K = the (N, K) matrix whose
columns are the K eigenvectors associated with the smallest K eigenvalues
(low-frequency / bandlimited subspace). A K-bandlimited graph signal x in
span(U_K) is uniquely recoverable from k samples iff the (k, K) sub-matrix
U_K[S, :] has full column rank.

The optimal sampling set S* of size k=K (or larger) is the one for which
U_K[S*, :] is "most invertible". Chen 2015 proposes three classical criteria:

  E-optimal : maximize sigma_min( U_K[S, :] )
  D-optimal : maximize det( U_K[S, :]^T U_K[S, :] )           (volume)
  A-optimal : minimize trace( (U_K[S, :]^T U_K[S, :])^{-1} )  (mean variance)

All three admit greedy approximations with theoretical guarantees. The
canonical fast algorithm is QR-pivoting, which is equivalent to D-optimal
greedy and a strong proxy for E-optimal:

  Initialize residual R = U_K (N x K).
  For step t = 1..k:
      v_t = argmax_v  ||R[v, :]||
      Append v_t to S.
      Update R by projecting out the v_t-th row's direction:
          u = R[v_t, :] / ||R[v_t, :]||
          R <- R - (R @ u) outer u

Total cost: O(k * N * K). For typical sizes (k <= 1000, N <= 5000, K <= 500)
this is < 1 second.
"""

from __future__ import annotations

import numpy as np

try:
    from tqdm.auto import tqdm as _tqdm
except Exception:  # pragma: no cover
    _tqdm = None


def _progress(iterable, *, enabled: bool, **kwargs):
    if enabled and _tqdm is not None:
        return _tqdm(iterable, **kwargs)
    return iterable


def _top_K_eigenvectors(L, K: int):
    """Return (N, K) matrix of eigenvectors with the smallest eigenvalues.

    Dense subset eigensolves are more reliable than ARPACK when K is a large
    fraction of N; sparse shift-free eigsh is kept for genuinely small K on
    larger graphs.
    """
    import scipy.linalg as la
    import scipy.sparse as sp
    import scipy.sparse.linalg as spla

    N = L.shape[0]
    K = int(min(max(K, 1), N - 1))
    use_dense_subset = (not sp.issparse(L)) or N <= 3000 or K >= 0.30 * N

    if use_dense_subset:
        A = L.toarray() if sp.issparse(L) else np.asarray(L)
        evals, U = la.eigh(A, subset_by_index=[0, K - 1], check_finite=False)
        order = np.argsort(evals)
        return U[:, order[:K]]

    evals, U = spla.eigsh(L, k=K, which="SM")
    order = np.argsort(evals)
    return U[:, order]


def gsp_qr_pivot_select(U_K: np.ndarray, k: int, progress: bool = False, desc: str | None = None) -> np.ndarray:
    """Greedy QR-pivoting (D-optimal) sampling on top-K eigenvectors.

    U_K : (N, K) ndarray
        Row v gives the "spectral footprint" of node v in the bandlimited
        subspace.
    k : int
        Number of sensors to pick.

    Returns
    -------
    S : ndarray (k,)
        Selected sensor indices in greedy order.
    """
    N, K = U_K.shape
    if k > N:
        raise ValueError(f"k={k} > N={N}")

    R = U_K.astype(np.float64).copy()
    selected: list[int] = []
    available = np.ones(N, dtype=bool)

    for t in _progress(range(k), enabled=progress, total=k, desc=desc or "gsp_qr", unit="step"):
        norms = np.einsum("nk,nk->n", R, R)
        norms[~available] = -1.0
        v = int(np.argmax(norms))
        if norms[v] < 1e-14:
            # residual exhausted (k > rank); break
            break
        selected.append(v)
        available[v] = False
        # Gram-Schmidt: project out the unit vector along R[v, :]
        u = R[v, :].copy()
        u_norm = np.sqrt(norms[v])
        if u_norm < 1e-14:
            break
        u_unit = u / u_norm
        proj_coeffs = R @ u_unit                       # (N,)
        R = R - np.outer(proj_coeffs, u_unit)

    return np.array(selected, dtype=int)


def gsp_e_optimal_select(U_K: np.ndarray, k: int, progress: bool = False, desc: str | None = None) -> np.ndarray:
    """Greedy E-optimal sampling: at each step add v that maximizes
    the smallest singular value of U_K[S U {v}, :].

    Slower than QR-pivoting (each candidate evaluation does an SVD or
    rank-1 update), but theoretically the most direct E-optimal greedy.
    Falls back to QR-pivoting when |S| < K (singular value of a thin
    matrix is identically 0 until |S| >= K).
    """
    N, K = U_K.shape
    if k > N:
        raise ValueError(f"k={k} > N={N}")

    selected: list[int] = []
    available = np.ones(N, dtype=bool)

    # Phase 1: while |S| < K, full E-optimal is degenerate; use QR-pivot
    if k <= K:
        return gsp_qr_pivot_select(U_K, k, progress=progress, desc=desc)

    # Bootstrap with K rows via QR pivot
    pre = gsp_qr_pivot_select(U_K, K, progress=progress, desc=desc)
    selected = list(pre.tolist())
    available[pre] = False

    # Phase 2: greedy E-optimal
    for t in _progress(range(K, k), enabled=progress, total=max(k - K, 0), desc=desc or "gsp_e_optimal", unit="step"):
        best_v = -1
        best_sigma = -np.inf
        S_arr = np.array(selected, dtype=int)
        U_S = U_K[S_arr, :]
        for v in np.where(available)[0]:
            U_test = np.vstack([U_S, U_K[v:v+1, :]])
            sv = np.linalg.svd(U_test, compute_uv=False).min()
            if sv > best_sigma:
                best_sigma = sv
                best_v = int(v)
        if best_v < 0:
            break
        selected.append(best_v)
        available[best_v] = False

    return np.array(selected, dtype=int)


def select_via_laplacian(L, K: int, k: int, criterion: str = "qr_pivot", progress: bool = False, desc: str | None = None) -> np.ndarray:
    """High-level wrapper: take Laplacian L, top-K eigenvectors, greedy select k.

    criterion : "qr_pivot" (default; D-optimal-ish, fast) or "e_optimal".
    """
    U_K = _top_K_eigenvectors(L, K)
    if criterion == "qr_pivot":
        return gsp_qr_pivot_select(U_K, k, progress=progress, desc=desc)
    if criterion == "e_optimal":
        return gsp_e_optimal_select(U_K, k, progress=progress, desc=desc)
    raise ValueError(f"unknown criterion: {criterion}")
