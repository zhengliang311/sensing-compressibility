"""Exact-recovery tests for Theorem 1 at k = r."""

from __future__ import annotations

import networkx as nx
import numpy as np
import pytest

from sensingcompress.selectors.gsp import d_optimal_selection, e_optimal_selection
from sensingcompress.theory.gsp import (
    bandlimited_reconstruct,
    generate_bandlimited_signal,
    graph_laplacian,
    laplacian_spectrum,
)


@pytest.fixture(scope="module")
def setup():
    G = nx.erdos_renyi_graph(80, 0.1, seed=1)
    W = nx.to_numpy_array(G)
    # guard against disconnected ER graphs under this seed
    if not nx.is_connected(G):
        giant = max(nx.connected_components(G), key=len)
        G = G.subgraph(giant).copy()
        W = nx.to_numpy_array(G)
    L = graph_laplacian(W, normalized=True)
    _, U = laplacian_spectrum(L)
    r = 8
    return U[:, :r], r


def test_e_optimal_exact_recovery_at_k_equals_r(setup):
    U_r, r = setup
    rng = np.random.default_rng(0)
    x = generate_bandlimited_signal(U_r, rng=rng)
    S = e_optimal_selection(U_r, r)
    x_hat = bandlimited_reconstruct(x[S], S, U_r)
    rel = np.linalg.norm(x - x_hat) / np.linalg.norm(x)
    assert rel < 1e-8, f"E-optimal failed: rel RMSE = {rel:.2e}"


def test_d_optimal_exact_recovery_at_k_equals_r(setup):
    U_r, r = setup
    rng = np.random.default_rng(1)
    x = generate_bandlimited_signal(U_r, rng=rng)
    S = d_optimal_selection(U_r, r)
    x_hat = bandlimited_reconstruct(x[S], S, U_r)
    rel = np.linalg.norm(x - x_hat) / np.linalg.norm(x)
    assert rel < 1e-8, f"D-optimal failed: rel RMSE = {rel:.2e}"


def test_random_selection_distinct(setup):
    _, r = setup
    rng = np.random.default_rng(2)
    from sensingcompress.selectors.random import random_selection

    S = random_selection(80, r, rng=rng)
    assert len(set(S.tolist())) == r
