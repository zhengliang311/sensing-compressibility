"""Tests for magnetic Laplacian and directed super-Laplacian.

Each test cites the property it validates. The mathematical core is the
Hermitian magnetic Laplacian of Furutani 2020 / Zhang 2021 (MagNet).
"""

from __future__ import annotations

import numpy as np
import pytest

from sensingcompress.theory import (
    complex_spectral_energy,
    directed_super_laplacian,
    hermitian_eigh,
    magnetic_laplacian,
)
from sensingcompress.theory.gsp import graph_laplacian


def _is_hermitian(M: np.ndarray, atol: float = 1e-10) -> bool:
    return np.allclose(M, M.conj().T, atol=atol)


# ---------------------------------------------------------------------------
# Magnetic Laplacian properties
# ---------------------------------------------------------------------------

def test_magnetic_is_hermitian():
    """L^(q) is Hermitian for any q."""
    rng = np.random.default_rng(0)
    N = 8
    W = rng.uniform(0, 1, (N, N))
    np.fill_diagonal(W, 0.0)
    for q in [0.0, 0.05, 0.15, 0.25]:
        L = magnetic_laplacian(W, q=q)
        assert _is_hermitian(L), f"q={q} produced non-Hermitian L"


def test_magnetic_q0_reduces_to_symmetric():
    """At q=0, the magnetic Laplacian equals the standard symmetric Laplacian
    of the symmetrised adjacency."""
    rng = np.random.default_rng(1)
    N = 6
    W = rng.uniform(0, 1, (N, N))
    np.fill_diagonal(W, 0.0)
    L_q0 = magnetic_laplacian(W, q=0.0)
    A_s = 0.5 * (W + W.T)
    L_sym = graph_laplacian(A_s, normalized=False)
    np.testing.assert_allclose(L_q0.real, L_sym, atol=1e-10)
    # And L_q0 has zero imaginary part since q=0 -> phase=1 everywhere
    np.testing.assert_allclose(L_q0.imag, 0.0, atol=1e-10)


def test_magnetic_eigenvalues_real():
    """Hermitian matrices have real eigenvalues."""
    rng = np.random.default_rng(2)
    N = 7
    W = rng.uniform(0, 1, (N, N))
    np.fill_diagonal(W, 0.0)
    L = magnetic_laplacian(W, q=0.25)
    evals, _ = hermitian_eigh(L)
    assert np.allclose(np.imag(evals), 0.0)
    assert evals[0] >= -1e-10                       # PSD: smallest eigenvalue >= 0
    assert np.all(np.diff(evals) >= -1e-10)         # ascending


def test_magnetic_zero_for_symmetric_input():
    """If W is already symmetric, the imaginary part of L^(q) vanishes."""
    rng = np.random.default_rng(3)
    N = 5
    A = rng.uniform(0, 1, (N, N))
    A = 0.5 * (A + A.T); np.fill_diagonal(A, 0)
    L = magnetic_laplacian(A, q=0.25)
    np.testing.assert_allclose(L.imag, 0.0, atol=1e-10)


def test_magnetic_encodes_direction():
    """For two graphs differing only by edge direction, the magnetic Laplacian
    differs in the OFF-diagonal phase (not magnitude)."""
    N = 4
    W_fwd = np.zeros((N, N))
    W_fwd[0, 1] = 1.0       # 0 -> 1
    W_rev = np.zeros((N, N))
    W_rev[1, 0] = 1.0       # 1 -> 0
    L_fwd = magnetic_laplacian(W_fwd, q=0.25)
    L_rev = magnetic_laplacian(W_rev, q=0.25)
    # Magnitudes equal (both edges have same weight after symmetrisation)
    np.testing.assert_allclose(np.abs(L_fwd), np.abs(L_rev), atol=1e-10)
    # But phases differ: L_fwd[0,1] is conjugate of L_rev[0,1]
    assert not np.isclose(L_fwd[0, 1], L_rev[0, 1])
    np.testing.assert_allclose(L_fwd[0, 1], L_rev[0, 1].conj(), atol=1e-10)


# ---------------------------------------------------------------------------
# Directed super-Laplacian
# ---------------------------------------------------------------------------

def test_directed_super_block_diag_zero_coupling():
    """At zero coupling, super = block-diag of inputs (real or complex)."""
    rng = np.random.default_rng(4)
    N = 5
    A = rng.uniform(0, 1, (N, N)); np.fill_diagonal(A, 0)
    L_real = graph_laplacian(0.5 * (A + A.T), normalized=False)
    L_mag = magnetic_laplacian(A, q=0.25)

    L_super = directed_super_laplacian(
        [L_real, L_mag], inter_layer_omega=0, inter_time_tau=0
    )
    assert L_super.shape == (2 * N, 2 * N)
    np.testing.assert_allclose(L_super[:N, :N], L_real, atol=1e-10)
    np.testing.assert_allclose(L_super[N:, N:], L_mag, atol=1e-10)
    np.testing.assert_allclose(L_super[:N, N:], 0.0, atol=1e-10)


def test_directed_super_is_hermitian():
    """The super-Laplacian is Hermitian for any input mix and coupling."""
    rng = np.random.default_rng(5)
    N = 4
    A = rng.uniform(0, 1, (N, N)); np.fill_diagonal(A, 0)
    L_real = graph_laplacian(0.5 * (A + A.T), normalized=False)
    L_mag = magnetic_laplacian(A, q=0.2)
    L_super = directed_super_laplacian(
        [L_real, L_mag], inter_layer_omega=1.5, inter_time_tau=0,
    )
    assert _is_hermitian(L_super, atol=1e-10)


def test_directed_super_eigenvalues_real_nonneg():
    """Hermitian PSD super-Laplacian has real non-negative eigenvalues, ascending.

    Note: unlike the standard graph Laplacian, the magnetic Laplacian's smallest
    eigenvalue is NOT necessarily 0 on a connected graph -- non-trivial magnetic
    flux around cycles blocks the constant vector from being a ground state
    (Furutani 2020). We test PSD-ness only here; the q=0 special case (which
    DOES have zero ground state) is covered by other tests that reduce to the
    symmetric Laplacian."""
    rng = np.random.default_rng(6)
    N = 6
    A = rng.uniform(0, 1, (N, N)); np.fill_diagonal(A, 0)
    L_mag1 = magnetic_laplacian(A, q=0.25)
    L_mag2 = magnetic_laplacian(A.T, q=0.25)
    L_super = directed_super_laplacian(
        [L_mag1, L_mag2], inter_layer_omega=1.0,
    )
    evals, _ = hermitian_eigh(L_super)
    assert np.allclose(np.imag(evals), 0)
    assert evals.min() >= -1e-10                      # PSD
    assert np.all(np.diff(evals) >= -1e-10)           # ascending

    # Sanity: q=0 reduction DOES recover the zero ground state
    L_q0 = magnetic_laplacian(A, q=0.0)
    L_super_q0 = directed_super_laplacian([L_q0, L_q0], inter_layer_omega=1.0)
    evals_q0, _ = hermitian_eigh(L_super_q0)
    assert abs(evals_q0[0]) < 1e-8


def test_complex_spectral_energy_monotone_and_normalised():
    """Cumulative complex spectral energy is non-decreasing and tops out at 1."""
    rng = np.random.default_rng(7)
    N = 5
    A = rng.uniform(0, 1, (N, N)); np.fill_diagonal(A, 0)
    L = magnetic_laplacian(A, q=0.2)
    _, U = hermitian_eigh(L)
    X = rng.standard_normal((N, 30))
    cum = complex_spectral_energy(X, U)
    assert np.all(np.diff(cum) >= -1e-12)
    assert abs(cum[-1] - 1.0) < 1e-10


# ---------------------------------------------------------------------------
# End-to-end Theorem 1' analogue on directed graph
# ---------------------------------------------------------------------------

def test_bandlimited_directed_signal_recoverable():
    """A signal in the span of the first r magnetic-Laplacian eigenvectors has
    100% of its complex spectral energy in the first r modes -- the analogue
    of Theorem 1's necessary direction on a directed graph."""
    rng = np.random.default_rng(8)
    N = 9
    A = rng.uniform(0, 1, (N, N)); np.fill_diagonal(A, 0)
    L = magnetic_laplacian(A, q=0.25)
    _, U = hermitian_eigh(L)
    r = 4
    alpha = rng.standard_normal(r) + 1j * rng.standard_normal(r)
    x = U[:, :r] @ alpha                            # (N,) complex bandlimited
    cum = complex_spectral_energy(x[:, None], U)
    assert cum[r - 1] > 1 - 1e-8
