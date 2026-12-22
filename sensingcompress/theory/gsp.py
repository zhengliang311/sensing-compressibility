"""Graph signal processing primitives for Theorem 1 (compressibility lower bound).

References
----------
Chen, Varma, Sandryhaila & Kovacevic (2015) "Discrete signal processing on
graphs: Sampling theory", IEEE T-SP.
"""

from __future__ import annotations

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla


def graph_laplacian(W: np.ndarray | sp.spmatrix, normalized: bool = True) -> np.ndarray:
    """Symmetric (normalized) graph Laplacian from weighted adjacency W."""
    if sp.issparse(W):
        W = W.toarray()
    W = np.asarray(W, dtype=np.float64)
    np.fill_diagonal(W, 0.0)
    d = W.sum(axis=1)
    if normalized:
        inv_sqrt = np.where(d > 0, 1.0 / np.sqrt(d), 0.0)
        L = np.eye(W.shape[0]) - (inv_sqrt[:, None] * W) * inv_sqrt[None, :]
    else:
        L = np.diag(d) - W
    return 0.5 * (L + L.T)


def laplacian_spectrum(L: np.ndarray, k: int | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Return (eigenvalues, eigenvectors) sorted ascending.

    If k is given and small relative to N, uses sparse eigsh for efficiency.
    """
    N = L.shape[0]
    if k is None or k >= N - 1:
        return np.linalg.eigh(L)
    w, U = spla.eigsh(sp.csr_matrix(L), k=k, which="SM")
    order = np.argsort(w)
    return w[order], U[:, order]


def bandlimited_reconstruct(
    x_S: np.ndarray, S: np.ndarray, U_r: np.ndarray
) -> np.ndarray:
    """Reconstruct r-bandlimited signal from k >= r samples via least squares.

    x_hat = U_r (U_r[S])^+ x_S  (Chen 2015, eq. 17).
    """
    alpha, *_ = np.linalg.lstsq(U_r[S], x_S, rcond=None)
    return U_r @ alpha


def generate_bandlimited_signal(
    U_r: np.ndarray,
    rng: np.random.Generator | None = None,
    scale: float = 1.0,
) -> np.ndarray:
    """Draw x = U_r @ alpha with alpha ~ N(0, scale^2 I_r)."""
    rng = rng or np.random.default_rng()
    alpha = rng.standard_normal(U_r.shape[1]) * scale
    return U_r @ alpha
