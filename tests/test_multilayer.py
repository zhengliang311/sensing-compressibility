"""Tests for multilayer graph + super-Laplacian (proposal §5.1, §4.2 Theorem 1').

Each test cites the proposal section it validates. Wind correlation skipped here
because it requires ERA5 NetCDF; tested separately in scripts/.
"""

from __future__ import annotations

import numpy as np
import pytest
import scipy.sparse as sp

from sensingcompress.graphs import (
    correlation_pearson,
    granger_causality,
    mutual_information,
    physical_distance_knn,
    temporal_slices,
)
from sensingcompress.theory import (
    effective_bandwidth,
    lift_node_signal_to_super,
    spectral_energy_distribution,
    super_eigendecompose,
    super_laplacian,
)
from sensingcompress.theory.gsp import graph_laplacian


# ---------------------------------------------------------------------------
# Layer 1 — physical distance (proposal §5.1 line 198, EPA-substitute §10.4)
# ---------------------------------------------------------------------------

def test_physical_distance_knn_basic():
    rng = np.random.default_rng(0)
    N = 30
    lat = 37.0 + 0.3 * rng.standard_normal(N)
    lon = -122.0 + 0.3 * rng.standard_normal(N)
    W = physical_distance_knn(lat, lon, k=5, sigma_km=20.0)
    assert sp.issparse(W) and W.shape == (N, N)
    # Symmetric, non-negative, zero diagonal
    assert (W != W.T).nnz == 0
    assert (W < 0).nnz == 0
    assert np.all(W.diagonal() == 0)
    # Each node has at least k mutual edges (after symmetrise -> at least k)
    deg = (W > 0).sum(axis=1).A1
    assert deg.min() >= 5


# ---------------------------------------------------------------------------
# Layer 2 — Pearson correlation (proposal §5.1 line 199)
# ---------------------------------------------------------------------------

def test_correlation_pearson_keeps_strong_pairs():
    rng = np.random.default_rng(1)
    T = 200
    z = rng.standard_normal(T)
    # Two clusters: nodes 0..4 follow z, nodes 5..9 follow -z
    X = np.column_stack([
        z + 0.05 * rng.standard_normal(T) for _ in range(5)
    ] + [
        -z + 0.05 * rng.standard_normal(T) for _ in range(5)
    ])
    W = correlation_pearson(X, threshold=0.5)
    A = W.toarray()
    # Within-cluster edges should be present
    assert A[0, 1] > 0.5
    assert A[5, 6] > 0.5
    # Cross-cluster edges blocked by max(0, corr) (corr ≈ -1)
    assert A[0, 5] == 0


# ---------------------------------------------------------------------------
# Layer 3 — mutual information (proposal §5.1 line 200)
# ---------------------------------------------------------------------------

def test_mutual_information_recovers_dependence():
    rng = np.random.default_rng(2)
    T = 300
    z = rng.standard_normal(T)
    # X[0] linear with z, X[1] = sign(z) (non-linear), X[2] independent
    X = np.column_stack([z, np.sign(z), rng.standard_normal(T)])
    W = mutual_information(X, k_neighbors=3)
    M = W.toarray()
    assert M[0, 1] > 0.05      # non-linear dep is detected
    assert M[0, 1] > M[0, 2]   # MI(0,1) > MI(0,2 independent)


# ---------------------------------------------------------------------------
# Layer 4 — Granger causality (proposal §5.1 line 201)
# ---------------------------------------------------------------------------

def test_granger_causality_detects_lag():
    rng = np.random.default_rng(3)
    T = 200
    e1 = rng.standard_normal(T)
    e2 = rng.standard_normal(T)
    x1 = np.zeros(T); x2 = np.zeros(T)
    for t in range(1, T):
        x1[t] = 0.6 * x1[t - 1] + e1[t]
        x2[t] = 0.5 * x1[t - 1] + e2[t]   # x2 lags x1
    X = np.column_stack([x1, x2])
    W = granger_causality(X, max_lag=2, alpha=0.05)
    A = W.toarray()
    assert A[0, 1] > 0       # 0 -> 1 detected
    assert A[1, 0] == 0      # 1 -> 0 should NOT be flagged


# ---------------------------------------------------------------------------
# Layer 5 — temporal slices (proposal §5.1 line 202)
# ---------------------------------------------------------------------------

def test_temporal_slices_count():
    rng = np.random.default_rng(4)
    T, N = 100, 8
    X = rng.standard_normal((T, N))
    snapshots = temporal_slices(X, window=30, stride=10)
    expected = (T - 30) // 10 + 1
    assert len(snapshots) == expected
    for W in snapshots:
        assert W.shape == (N, N)


# ---------------------------------------------------------------------------
# Super-Laplacian — Theorem 1' (proposal §4.2 line 146-156)
# ---------------------------------------------------------------------------

def test_super_laplacian_block_diag_when_uncoupled():
    """If omega = tau = 0, super-Laplacian is block-diagonal of input Laplacians."""
    rng = np.random.default_rng(5)
    N = 6
    A = sp.random(N, N, density=0.5, random_state=rng).toarray()
    A = np.maximum(A, A.T); np.fill_diagonal(A, 0)
    L1 = graph_laplacian(A, normalized=False)
    L2 = graph_laplacian(0.5 * A, normalized=False)

    L_super = super_laplacian([L1, L2], inter_layer_omega=0, inter_time_tau=0)
    LS = L_super.toarray()
    assert LS.shape == (2 * N, 2 * N)
    # block-diagonal
    np.testing.assert_allclose(LS[:N, :N], L1)
    np.testing.assert_allclose(LS[N:, N:], L2)
    np.testing.assert_allclose(LS[:N, N:], 0)


def test_super_laplacian_couples_replicas():
    """With omega > 0, replicas of node n in adjacent layers are connected."""
    N = 4
    L0 = graph_laplacian(np.zeros((N, N)), normalized=False)  # empty graph -> L = 0
    L1 = graph_laplacian(np.zeros((N, N)), normalized=False)
    L_super = super_laplacian([L0, L1], inter_layer_omega=2.0, inter_time_tau=0)
    LS = L_super.toarray()
    # Off-diagonal block should be -2 * I_N (since L = D - W, coupling lowers off-block)
    np.testing.assert_allclose(LS[:N, N:], -2.0 * np.eye(N))
    # Diagonal block degree should equal coupling weight per node = 2
    assert np.allclose(LS[:N, :N], 2.0 * np.eye(N))


def test_super_laplacian_one_layer_no_coupling_is_identity_normalized():
    """Regression: super_laplacian([L_norm], 1 layer, no coupling) must equal
    L_norm exactly. The previous round-trip implementation silently transformed
    normalized Laplacians into a different (but valid) Laplacian, breaking
    apples-to-apples comparison between single-layer baseline and multilayer
    super-Laplacian. After fix (block_diag + categorical coupling), 1-layer
    wrap is the identity for any input."""
    rng = np.random.default_rng(42)
    N = 7
    A = rng.uniform(0, 1, (N, N))
    A = 0.5 * (A + A.T); np.fill_diagonal(A, 0)
    L_norm = graph_laplacian(A, normalized=True)

    L_super = super_laplacian(
        [L_norm], layer_grid_shape=(1, 1),
        inter_layer_omega=0, inter_time_tau=0,
    )
    np.testing.assert_allclose(L_super.toarray(), L_norm, atol=1e-12)


def test_super_laplacian_one_layer_no_coupling_is_identity_unnormalized():
    rng = np.random.default_rng(43)
    N = 6
    A = rng.uniform(0, 1, (N, N))
    A = 0.5 * (A + A.T); np.fill_diagonal(A, 0)
    L_un = graph_laplacian(A, normalized=False)

    L_super = super_laplacian(
        [L_un], layer_grid_shape=(1, 1),
        inter_layer_omega=0, inter_time_tau=0,
    )
    np.testing.assert_allclose(L_super.toarray(), L_un, atol=1e-12)


def test_super_laplacian_row_sums_zero():
    """A valid Laplacian has row sums = 0 (unnormalized form)."""
    rng = np.random.default_rng(6)
    N = 5
    layers = []
    for _ in range(3):
        A = rng.uniform(0, 1, (N, N))
        A = (A + A.T) / 2; np.fill_diagonal(A, 0)
        layers.append(graph_laplacian(A, normalized=False))
    L_super = super_laplacian(layers, inter_layer_omega=0.5)
    rsum = np.asarray(L_super.sum(axis=1)).ravel()
    np.testing.assert_allclose(rsum, 0, atol=1e-10)


def test_effective_bandwidth_tracks_threshold():
    cum = np.array([0.5, 0.8, 0.95, 0.99, 1.0])
    assert effective_bandwidth(cum, epsilon=0.05) == 3   # need >= 0.95: idx 2 -> r = 3
    assert effective_bandwidth(cum, epsilon=0.10) == 3   # need >= 0.90: 0.8 < 0.9, 0.95 ok at idx 2 -> r = 3
    assert effective_bandwidth(cum, epsilon=0.20) == 2   # need >= 0.80: idx 1 -> r = 2
    assert effective_bandwidth(cum, epsilon=0.50) == 1   # need >= 0.50: idx 0 -> r = 1


def test_super_eigen_first_eigenvalue_zero():
    """Connected supra-graph -> first eigenvalue == 0."""
    rng = np.random.default_rng(7)
    N = 6
    A = rng.uniform(0, 1, (N, N))
    A = (A + A.T) / 2; np.fill_diagonal(A, 0)
    L = graph_laplacian(A, normalized=False)
    L_super = super_laplacian([L, L], inter_layer_omega=1.0)
    evals, _ = super_eigendecompose(L_super, n_modes=4)
    assert abs(evals[0]) < 1e-8


def test_lift_signal_to_super():
    x = np.array([1.0, 2.0, 3.0, 4.0])
    y = lift_node_signal_to_super(x, L_count=3, T_count=1)
    assert y.shape == (12,)
    np.testing.assert_array_equal(y[:4], x)
    np.testing.assert_array_equal(y[4:8], x)
    np.testing.assert_array_equal(y[8:12], x)


def test_spectral_energy_monotone():
    rng = np.random.default_rng(8)
    N = 12
    A = rng.uniform(0, 1, (N, N))
    A = (A + A.T) / 2; np.fill_diagonal(A, 0)
    L = graph_laplacian(A, normalized=False)
    evals, U = np.linalg.eigh(L)
    X = rng.standard_normal((N, 50))
    cum = spectral_energy_distribution(X, U)
    assert np.all(np.diff(cum) >= -1e-12)        # non-decreasing
    assert abs(cum[-1] - 1.0) < 1e-10            # totals to 1


# ---------------------------------------------------------------------------
# Theorem 1' end-to-end sanity: bandlimited multilayer signal recovers exactly
# ---------------------------------------------------------------------------

def test_bandlimited_signal_on_super_graph_is_recoverable():
    """If signal lies in span(first r eigenvectors of 𝓛), spectral truncation
    at r modes captures 100% of energy. This validates Theorem 1's necessary
    direction lifted to the multilayer super-graph (Theorem 1')."""
    rng = np.random.default_rng(9)
    N = 8
    A = rng.uniform(0, 1, (N, N))
    A = (A + A.T) / 2; np.fill_diagonal(A, 0)
    L_layer = graph_laplacian(A, normalized=False)
    L_super = super_laplacian([L_layer, L_layer], inter_layer_omega=0.5)
    evals, U = super_eigendecompose(L_super, n_modes=None)

    r = 4
    alpha = rng.standard_normal(r)
    x_super = U[:, :r] @ alpha          # bandlimited at r modes
    cum = spectral_energy_distribution(x_super[:, None], U)
    # 100% of energy should be in first r modes
    assert cum[r - 1] > 1 - 1e-8
