"""Directed-graph signal processing via magnetic (Hermitian) Laplacian.

Used to extend Theorem 1' (立项书 §4.2 line 146-156) to handle directed graph
layers. The core motivation comes from §10.4 line 455 which prescribes EPA's
"functional network" to include wind-field correlation; physical wind transport
is intrinsically *directional* (i toward j is not the same as j toward i), so a
faithful representation needs a directed adjacency rather than a symmetrised one.

References (cited per the proposal's reading list):
  - 立项书 §11.1 line 505: Grassi, Loukas, Perraudin, Ricaud (2018) "A
    time-vertex signal processing framework", IEEE T-SP.
  - Furutani, Shibahara, Akiyama, Hato, Aida (2020) "Graph signal processing
    for directed graphs based on the Hermitian Laplacian", ECML PKDD. -- the
    canonical magnetic Laplacian for GSP.
  - Zhang, Chen, Han, Lim (2021) "MagNet: A neural network for directed
    graphs", NeurIPS. -- popularised the q-charge formulation.

Mathematical core
-----------------
Given a directed adjacency W ∈ ℝ^{N×N}_{≥0} (W_ij is the weight of edge i→j;
W_ij ≠ W_ji in general), define:

  A_s          = (W + W^T) / 2                       # symmetric adjacency
  Θ_ij          = sign(W_ij - W_ji)                  # ±1 for direction, 0 if symmetric
  A^(q)_ij     = (A_s)_ij · exp(i · 2πq · Θ_ij)      # complex Hermitian adjacency
  D_s          = diag(A_s @ 1)                        # symmetric degree (real)
  L^(q)        = D_s − A^(q)                          # **Hermitian** complex Laplacian

L^(q) is Hermitian: L^(q)_ji = (L^(q)_ij)^* — therefore np.linalg.eigh applies
and returns real eigenvalues with complex eigenvectors. q ∈ [0, 0.25]:
  q = 0     → symmetric Laplacian (direction discarded)
  q = 0.25  → maximal direction encoding (Furutani's preferred default)

For GSP with real signals x ∈ ℝ^N: project via complex coefficients
α_k = ⟨u_k, x⟩ = u_k^* @ x  ∈  ℂ, energy = Σ_k |α_k|^2 (real, ≥0).
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla


# ---------------------------------------------------------------------------
# Magnetic Laplacian
# ---------------------------------------------------------------------------

def magnetic_laplacian(
    W: np.ndarray | sp.spmatrix,
    q: float = 0.25,
    normalized: bool = False,
) -> np.ndarray:
    """Magnetic (Hermitian) Laplacian of a directed weighted graph.

    Parameters
    ----------
    W : (N, N) directed adjacency, real, non-negative. Off-diagonal only;
        diagonal is zeroed internally.
    q : charge parameter in [0, 0.25]. q=0 reduces to the symmetric Laplacian.
    normalized : if True, return the symmetric-normalised form
        I − D_s^{−1/2} A^(q) D_s^{−1/2}; otherwise the combinatorial form
        D_s − A^(q).

    Returns
    -------
    L : (N, N) complex Hermitian dense ndarray.
    """
    if sp.issparse(W):
        W = W.toarray()
    W = np.asarray(W, dtype=np.float64)
    np.fill_diagonal(W, 0.0)
    N = W.shape[0]

    A_s = 0.5 * (W + W.T)                         # real symmetric
    diff = W - W.T                                 # asymmetry
    theta = np.sign(diff).astype(np.float64)       # {-1, 0, +1}
    phase = np.exp(1j * 2.0 * np.pi * q * theta)   # complex unit-modulus
    A_q = A_s.astype(np.complex128) * phase        # Hermitian: A_q_ji = A_q_ij*
    np.fill_diagonal(A_q, 0.0)

    d_s = A_s.sum(axis=1).real
    if normalized:
        with np.errstate(divide="ignore"):
            inv_sqrt = np.where(d_s > 0, 1.0 / np.sqrt(d_s), 0.0)
        L = np.eye(N, dtype=np.complex128) - inv_sqrt[:, None] * A_q * inv_sqrt[None, :]
    else:
        L = np.diag(d_s.astype(np.complex128)) - A_q
    # Enforce numerical Hermiticity
    L = 0.5 * (L + L.conj().T)
    return L


# ---------------------------------------------------------------------------
# Directed super-Laplacian (Hermitian-preserving)
# ---------------------------------------------------------------------------

def _block_idx(l: int, t: int, T_count: int) -> int:
    return l * T_count + t


def _coupling_laplacian(
    N: int,
    L_count: int,
    T_count: int,
    inter_layer_omega: float,
    inter_time_tau: float,
    dtype,
) -> sp.csr_matrix:
    """Categorical replica coupling Laplacian (real, symmetric, Hermitian).

    For each adjacent pair of blocks (b1, b2) in the (L, T) grid and each replica
    node n, add an edge of weight w on the super-graph: this contributes
        diag(b1)+= w·I, diag(b2)+= w·I, off(b1,b2)= -w·I, off(b2,b1)= -w·I.
    The result is a valid Laplacian.
    """
    M = N * L_count * T_count
    coupling = sp.lil_matrix((M, M), dtype=dtype)
    eye_N = sp.eye(N, format="csr", dtype=dtype)

    if inter_layer_omega and L_count > 1:
        for t in range(T_count):
            for l in range(L_count - 1):
                a = _block_idx(l, t, T_count) * N
                b = _block_idx(l + 1, t, T_count) * N
                w = inter_layer_omega
                coupling[a:a + N, a:a + N] += w * eye_N
                coupling[b:b + N, b:b + N] += w * eye_N
                coupling[a:a + N, b:b + N] -= w * eye_N
                coupling[b:b + N, a:a + N] -= w * eye_N

    if inter_time_tau and T_count > 1:
        for l in range(L_count):
            for t in range(T_count - 1):
                a = _block_idx(l, t, T_count) * N
                b = _block_idx(l, t + 1, T_count) * N
                w = inter_time_tau
                coupling[a:a + N, a:a + N] += w * eye_N
                coupling[b:b + N, b:b + N] += w * eye_N
                coupling[a:a + N, b:b + N] -= w * eye_N
                coupling[b:b + N, a:a + N] -= w * eye_N

    return coupling.tocsr()


def directed_super_laplacian(
    layer_laplacians: Sequence[np.ndarray | sp.spmatrix],
    layer_grid_shape: tuple[int, int] | None = None,
    inter_layer_omega: float = 1.0,
    inter_time_tau: float = 1.0,
) -> np.ndarray:
    """Hermitian super-Laplacian permitting per-layer magnetic Laplacian blocks.

    Each input block must be Hermitian (real-symmetric is a valid special case).
    Inter-block coupling is real symmetric (categorical replica Laplacian); the
    super-Laplacian therefore stays Hermitian and numpy's eigh suffices.

    Parameters
    ----------
    layer_laplacians : list of (N, N) Hermitian Laplacians. Real-symmetric or
        complex-Hermitian both accepted; the result is complex if any block is.
    layer_grid_shape : (L, T). Default is (n_blocks, 1).

    Returns
    -------
    L_super : (N·L·T, N·L·T) Hermitian dense ndarray.
    """
    if not layer_laplacians:
        raise ValueError("layer_laplacians must be non-empty")
    L_blocks = [np.asarray(L.toarray() if sp.issparse(L) else L) for L in layer_laplacians]
    N = L_blocks[0].shape[0]
    if any(B.shape != (N, N) for B in L_blocks):
        raise ValueError("all layer Laplacians must share shape (N, N)")
    n_blocks = len(L_blocks)

    is_complex = any(np.iscomplexobj(B) for B in L_blocks)
    dtype = np.complex128 if is_complex else np.float64
    L_blocks = [B.astype(dtype) for B in L_blocks]

    # Hermiticity sanitation (defensive — caller should already supply Hermitian)
    for k, B in enumerate(L_blocks):
        L_blocks[k] = 0.5 * (B + B.conj().T)

    if layer_grid_shape is None:
        L_count, T_count = n_blocks, 1
    else:
        L_count, T_count = layer_grid_shape
        if L_count * T_count != n_blocks:
            raise ValueError(
                f"layer_grid_shape {layer_grid_shape} (= {L_count*T_count}) "
                f"!= len(layer_laplacians) ({n_blocks})"
            )

    L_super_diag = sp.block_diag(L_blocks, format="csr", dtype=dtype)
    coupling = _coupling_laplacian(
        N, L_count, T_count, inter_layer_omega, inter_time_tau, dtype
    )
    L_super = L_super_diag + coupling
    L_super = L_super.toarray()
    L_super = 0.5 * (L_super + L_super.conj().T)
    return L_super


# ---------------------------------------------------------------------------
# Hermitian eigendecomposition + complex spectral energy
# ---------------------------------------------------------------------------

def hermitian_eigh(
    L: np.ndarray | sp.spmatrix,
    n_modes: int | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Eigendecomposition of a Hermitian matrix (real or complex).

    Returns ascending real eigenvalues and the corresponding eigenvectors as
    columns of U. Uses dense ``numpy.linalg.eigh`` for tractable sizes; for
    very large matrices we drop to sparse Lanczos via ``eigsh``.
    """
    if sp.issparse(L):
        N = L.shape[0]
        if n_modes is None or n_modes >= N - 1:
            L = L.toarray()
        else:
            evals, U = spla.eigsh(L.astype(np.complex128), k=n_modes, which="SM")
            order = np.argsort(evals.real)
            return evals.real[order], U[:, order]
    Larr = np.asarray(L)
    Larr = 0.5 * (Larr + Larr.conj().T)            # numerical Hermitian
    evals, U = np.linalg.eigh(Larr)
    return evals, U


def complex_spectral_energy(
    X: np.ndarray,
    U: np.ndarray,
) -> np.ndarray:
    """Cumulative |⟨u_k, x⟩|² distribution for one or more signal samples.

    X : (N_super, M) real or complex; M signal samples.
    U : (N_super, n_modes) Hermitian eigenvectors (columns), ascending eigenvalues.

    Returns the cumulative fraction of total |⟨u_k, x⟩|² in the first k modes.
    """
    coeffs = U.conj().T @ X                # (n_modes, M)
    energy = np.sum(np.abs(coeffs) ** 2, axis=1)   # (n_modes,) real ≥ 0
    total = energy.sum()
    if total <= 0:
        raise ValueError("zero total complex-spectral energy")
    return np.cumsum(energy) / total


__all__ = [
    "magnetic_laplacian",
    "directed_super_laplacian",
    "hermitian_eigh",
    "complex_spectral_energy",
]
