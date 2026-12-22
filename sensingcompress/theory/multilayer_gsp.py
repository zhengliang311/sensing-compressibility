"""Super-Laplacian construction and spectrum per 立项书 §4.2 Theorem 1'.

Theorem 1' (立项书 line 146-156, the proposal's claimed *core contribution*):

    Given L layers and T time steps, with Laplacian L^(l,t) at layer l, time t,
    the super-Laplacian is
        𝓛 = block-diag(L^(1,1), …, L^(L,T)) + C
    where C is the inter-layer / inter-time coupling block. The compressibility
    lower bound is governed by the effective bandwidth r*(ε) of 𝓛:
        k*(ε) ≥ r*(ε) − O(coupling strength)

Key reference (立项书 §11.1 line 505):
    Grassi, Loukas, Perraudin & Ricaud (2018) "A time-vertex signal processing
    framework", IEEE T-SP.  -- the time-vertex special case (L = 1).

Key reference (立项书 §11.4 line 542):
    Boccaletti et al. (2014) "The structure and dynamics of multilayer networks"
    -- the supra-adjacency formalism (T = 1 special case).

We unify both into a single supra-Laplacian here. Coupling structure follows
the **categorical multilayer** convention (De Domenico 2013): each physical node
n in block (l, t) connects to its replica n in adjacent blocks with constant
weight, no cross-node coupling.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla


# ---------------------------------------------------------------------------
# Supra-Laplacian builders
# ---------------------------------------------------------------------------

def super_laplacian(
    layer_laplacians: Sequence[sp.spmatrix],
    layer_grid_shape: tuple[int, int] | None = None,
    inter_layer_omega: float = 1.0,
    inter_time_tau: float = 1.0,
    normalized: bool = False,
) -> sp.csr_matrix:
    """Assemble super-Laplacian 𝓛 per 立项书 line 148-150.

    The L*T input Laplacians are arranged block-diagonal in the order matching
    ``layer_grid_shape`` (row-major: layer outer, time inner). Inter-layer and
    inter-time couplings are **categorical**: node n in block (l, t) connects to
    its replica n in block (l+1, t) with weight omega, and to (l, t+1) with
    weight tau.

    Parameters
    ----------
    layer_laplacians : sequence of L*T sparse (N, N) Laplacians, ordered
        ``(l=0,t=0), (l=0,t=1), ..., (l=0,t=T-1), (l=1,t=0), ...``.
        All Laplacians must share the same N.
    layer_grid_shape : (L, T). If None and len(layers) > 1, treated as (L, 1)
        with T = 1 (pure multilayer, no time).
    inter_layer_omega : coupling weight between block (l, t) and (l+1, t).
        Set to 0 to disable inter-layer coupling.
    inter_time_tau : coupling weight between block (l, t) and (l, t+1).
        Set to 0 to disable inter-time coupling.
    normalized : if True, return symmetric normalized super-Laplacian
        I − D^{-1/2} W D^{-1/2}, otherwise unnormalized D − W.

    Returns
    -------
    L_super : (N*L*T, N*L*T) CSR sparse super-Laplacian.

    Notes on the coupling structure (categorical replicas):
        For each pair of adjacent blocks (b1, b2) we add an N×N identity-times-
        weight to the *adjacency* W (not directly to L). The diagonal of L is
        then re-aggregated so that 𝓛 = D − W is a valid Laplacian (row sums = 0).
    """
    if not layer_laplacians:
        raise ValueError("layer_laplacians must be non-empty")
    L_blocks = [sp.csr_matrix(L) for L in layer_laplacians]
    N = L_blocks[0].shape[0]
    if any(b.shape != (N, N) for b in L_blocks):
        raise ValueError("all layer Laplacians must share shape (N, N)")
    n_blocks = len(L_blocks)

    if layer_grid_shape is None:
        L_count, T_count = n_blocks, 1
    else:
        L_count, T_count = layer_grid_shape
        if L_count * T_count != n_blocks:
            raise ValueError(
                f"layer_grid_shape {layer_grid_shape} (= {L_count*T_count}) "
                f"!= len(layer_laplacians) ({n_blocks})"
            )

    # 𝓛 = block-diag(L^(l,t)) + C, where C is the categorical coupling Laplacian
    # (line 148-150 of 立项书). C is itself a Laplacian, defined edge-wise: for
    # each pair of adjacent blocks (b1, b2) and replica node n we add an edge
    # of weight w; the contribution to L is +w·I on the diagonal blocks of b1
    # and b2, and -w·I on the off-diagonal blocks. This direct assembly avoids
    # the W-extract / D-rebuild round-trip used previously, which silently
    # corrupted normalised input Laplacians (1-layer wrap should be the
    # identity but was not).
    L_super_diag = sp.block_diag(L_blocks, format="csr")

    def block_idx(l: int, t: int) -> int:
        return l * T_count + t

    eye_N = sp.eye(N, format="csr")
    coupling = sp.lil_matrix(L_super_diag.shape)

    # Inter-layer (omega): bridge (l, t) -- (l+1, t)
    if inter_layer_omega and L_count > 1:
        for t in range(T_count):
            for l in range(L_count - 1):
                a = block_idx(l, t) * N
                b = block_idx(l + 1, t) * N
                w = inter_layer_omega
                coupling[a:a + N, a:a + N] += w * eye_N
                coupling[b:b + N, b:b + N] += w * eye_N
                coupling[a:a + N, b:b + N] -= w * eye_N
                coupling[b:b + N, a:a + N] -= w * eye_N

    # Inter-time (tau): bridge (l, t) -- (l, t+1)
    if inter_time_tau and T_count > 1:
        for l in range(L_count):
            for t in range(T_count - 1):
                a = block_idx(l, t) * N
                b = block_idx(l, t + 1) * N
                w = inter_time_tau
                coupling[a:a + N, a:a + N] += w * eye_N
                coupling[b:b + N, b:b + N] += w * eye_N
                coupling[a:a + N, b:b + N] -= w * eye_N
                coupling[b:b + N, a:a + N] -= w * eye_N

    L_super = (L_super_diag + coupling).tocsr()

    if normalized:
        # Symmetric normalisation of the supra-Laplacian using the supra-
        # adjacency W_super = diag(L_super) - L_super, which is correctly
        # off-diagonal-only because each block Laplacian has its true diagonal.
        diag = sp.diags(L_super.diagonal())
        W_super = diag - L_super
        deg = np.asarray(diag.diagonal()).ravel()
        with np.errstate(divide="ignore"):
            inv_sqrt = np.where(deg > 0, 1.0 / np.sqrt(deg), 0.0)
        D_inv_half = sp.diags(inv_sqrt)
        L_super = sp.eye(W_super.shape[0]) - D_inv_half @ W_super @ D_inv_half

    return L_super.tocsr()


# ---------------------------------------------------------------------------
# Spectrum and effective bandwidth
# ---------------------------------------------------------------------------

def super_eigendecompose(
    L_super: sp.spmatrix,
    n_modes: int | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Truncated eigendecomposition of the super-Laplacian.

    For ``n_modes is None`` and L_super.shape[0] <= 2000 -> dense eigh.
    Otherwise use Lanczos (eigsh, which='SM') for the smallest n_modes eigenpairs,
    which is what ``r*`` cares about (low-frequency = compressible).

    Returns
    -------
    evals : (n_modes,) ascending eigenvalues
    U     : (N_super, n_modes) eigenvectors as columns
    """
    L = sp.csr_matrix(L_super)
    N_super = L.shape[0]
    if n_modes is None or n_modes >= N_super - 1:
        evals, U = np.linalg.eigh(L.toarray())
        return evals, U
    evals, U = spla.eigsh(L, k=n_modes, which="SM")
    order = np.argsort(evals)
    return evals[order], U[:, order]


def effective_bandwidth(
    cumulative_energy: np.ndarray,
    epsilon: float = 0.10,
) -> int:
    """Smallest r such that 1 - cumulative_energy[r-1] <= epsilon.

    Implements the formal bandwidth definition from 立项书 §4.1 line 122
    ``k*(ε) = min { k : reconstruction error <= ε }`` translated into the
    spectral domain: at least (1-ε) of the energy must lie in the first r modes.

    Parameters
    ----------
    cumulative_energy : (n_modes,) array, monotone non-decreasing in [0, 1].
    epsilon : tolerance.

    Returns
    -------
    r : minimal bandwidth (>= 1).
    """
    if cumulative_energy.size == 0:
        raise ValueError("cumulative_energy must be non-empty")
    threshold = 1.0 - epsilon
    above = np.where(cumulative_energy >= threshold)[0]
    if len(above) == 0:
        return int(cumulative_energy.size)
    return int(above[0] + 1)


def spectral_energy_distribution(
    X_super: np.ndarray,
    U: np.ndarray,
) -> np.ndarray:
    """Cumulative energy of signal X_super expressed in basis U.

    X_super : (N_super, M) — M signal samples on the super-graph.
        For the static-layer-only case, X_super = tile(X_node, L_count) since the
        same physical signal appears on every layer's replica.
    U : (N_super, n_modes) — eigenvectors as columns, ascending in eigenvalue.

    Returns the cumulative fraction of total energy contained in modes
    [0, 1, ..., k] for k = 1..n_modes.
    """
    coeffs = U.T @ X_super                          # (n_modes, M)
    energy = (coeffs ** 2).sum(axis=1)              # (n_modes,)
    total = energy.sum()
    if total <= 0:
        raise ValueError("zero total energy in the truncated basis")
    return np.cumsum(energy) / total


def lift_node_signal_to_super(
    x_nodes: np.ndarray,
    L_count: int,
    T_count: int = 1,
) -> np.ndarray:
    """Replicate a per-node signal across all (layer, time) blocks.

    For a static signal x ∈ R^N evaluated under a multilayer-only super-Laplacian,
    the corresponding super-graph signal is the tile [x; x; ...; x] of length L*T*N.
    For genuinely time-varying signals (T_count > 1), use ``lift_spatiotemporal``.
    """
    N = x_nodes.shape[-1]
    out = np.tile(x_nodes, L_count * T_count)
    return out.reshape(-1) if x_nodes.ndim == 1 else out.reshape(L_count * T_count * N, -1)


def lift_spatiotemporal_signal(
    X_TN: np.ndarray,
    L_count: int,
    T_count: int,
) -> np.ndarray:
    """Map a (T, N) time-series signal onto an (L*T_count*N,) super-graph signal.

    Convention: the super-graph block ordering is (l=0,t=0), (l=0,t=1), ...,
    (l=L_count-1, t=T_count-1) with N nodes each. Time-varying signals reuse
    the same X[t] in every layer's t-th block.

    Parameters
    ----------
    X_TN : (T, N) signal. Must satisfy T == T_count.
    """
    T, N = X_TN.shape
    if T != T_count:
        raise ValueError(f"X.T = {T} != T_count = {T_count}")
    # Per layer, the signal (X[0]; X[1]; ...; X[T-1]) flattens to (T*N,)
    per_layer = X_TN.reshape(T * N)
    return np.tile(per_layer, L_count)


__all__ = [
    "super_laplacian",
    "super_eigendecompose",
    "effective_bandwidth",
    "spectral_energy_distribution",
    "lift_node_signal_to_super",
    "lift_spatiotemporal_signal",
]
