"""Path B Experiment 3: heterogeneous ω (per-layer-pair coupling).

The uniform ω scan in Experiment 1 used a single coupling weight applied to
all adjacent layer pairs. The proposal §4.2 line 150 introduces a generic
coupling C without prescribing it to be uniform. Maybe pairwise heterogeneous
ω lets the strong layers (L1+L2+L3) couple to each other tightly while
isolating Granger (L4).

Approach: extend super_laplacian to accept a per-pair ω matrix (here we
implement that locally rather than refactoring the library). Search a small
grid: each of the C(4,2)=6 pair couplings ∈ {0, 1, 5} → 3^6 = 729 configs
in principle; we prune early via single-pair scanning around the {L1+L2+L3}
optimum from Experiment 2.

Specifically: from Experiment 2 we know {L1+L2+L3} ω=10 is the cross-system
winner. This script asks: with all 4 layers included, can we set ω(L1,L4),
ω(L2,L4), ω(L3,L4) low enough to "isolate" Granger while keeping ω(L1,L2),
ω(L1,L3), ω(L2,L3) high?
"""

from __future__ import annotations

import argparse
import pickle
import time
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.sparse as sp

from sensingcompress.theory import (
    effective_bandwidth,
    lift_node_signal_to_super,
    spectral_energy_distribution,
)
from sensingcompress.theory.gsp import graph_laplacian, laplacian_spectrum

REPO_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"

EPSILONS = (0.05, 0.10, 0.20, 0.50)


def hetero_super_laplacian(
    layer_laplacians, omega_matrix
):
    """Build super-Laplacian with heterogeneous inter-layer coupling.

    omega_matrix is (L, L), symmetric, non-negative, with omega_matrix[l, l']
    = coupling weight between block l and block l'. Diagonal entries unused.
    Inter-time coupling is fixed to 0 here.
    """
    L_blocks = [sp.csr_matrix(L) for L in layer_laplacians]
    N = L_blocks[0].shape[0]
    L = len(L_blocks)
    L_super_diag = sp.block_diag(L_blocks, format="csr")
    eye_N = sp.eye(N, format="csr")
    coupling = sp.lil_matrix(L_super_diag.shape)
    for a in range(L):
        for b in range(a + 1, L):
            w = float(omega_matrix[a, b])
            if w == 0:
                continue
            ai, bi = a * N, b * N
            coupling[ai:ai + N, ai:ai + N] += w * eye_N
            coupling[bi:bi + N, bi:bi + N] += w * eye_N
            coupling[ai:ai + N, bi:bi + N] -= w * eye_N
            coupling[bi:bi + N, ai:ai + N] -= w * eye_N
    return (L_super_diag + coupling).tocsr()


def evaluate(layer_laplacians, X, omega_matrix, n_modes_max=800):
    L_super = hetero_super_laplacian(layer_laplacians, omega_matrix)
    N_super = L_super.shape[0]
    n_modes = min(N_super - 1, n_modes_max)
    if n_modes >= N_super - 1:
        evals, U = np.linalg.eigh(L_super.toarray())
    else:
        from scipy.sparse.linalg import eigsh
        evals, U = eigsh(L_super, k=n_modes, which="SM")
        order = np.argsort(evals)
        evals, U = evals[order], U[:, order]
    n_layers = len(layer_laplacians)
    X_super = np.array([
        lift_node_signal_to_super(X[t], L_count=n_layers, T_count=1)
        for t in range(X.shape[0])
    ]).T
    cum = spectral_energy_distribution(X_super, U)
    return {eps: effective_bandwidth(cum, eps) for eps in EPSILONS}


def run(cache_path: Path):
    print(f"\n--- {cache_path.name} ---")
    with open(cache_path, "rb") as f:
        cache = pickle.load(f)
    X = cache["X"]; N = X.shape[1]; sys = cache["meta"]["system"]
    print(f"  N={N}, system={sys}")

    layer1 = cache["W_road"] if cache["W_road"] is not None else cache["W_dist"]
    laps = [
        graph_laplacian(layer1.toarray(),       normalized=True),
        graph_laplacian(cache["W_corr"].toarray(), normalized=True),
        graph_laplacian(cache["W_mi"].toarray(),   normalized=True),
        graph_laplacian(cache["W_gran"].toarray(), normalized=True),
    ]

    rows = []

    # Baseline 1: Best single-layer
    print("  baselines:")
    for i, name in enumerate(["L1", "L2_corr", "L3_mi", "L4_gran"]):
        _, U = laplacian_spectrum(laps[i], k=None)
        cum = spectral_energy_distribution(X.T, U)
        rs = {eps: effective_bandwidth(cum, eps) for eps in EPSILONS}
        row = {"system": sys, "config": f"single {name}"}
        for eps in EPSILONS:
            row[f"comp@{eps}"] = (N - rs[eps]) / N
        rows.append(row)

    # Baseline 2: Uniform ω from Experiment 2 best
    for omega_uniform in (1.0, 5.0, 10.0):
        Omega = np.full((4, 4), omega_uniform)
        rs = evaluate(laps, X, Omega)
        row = {"system": sys, "config": f"4-layer uniform ω={omega_uniform}"}
        for eps in EPSILONS:
            row[f"comp@{eps}"] = (N - rs[eps]) / N
        rows.append(row)

    # Heterogeneous: isolate Granger (L4)
    print("  heterogeneous: isolate Granger (low ω(*, L4)) ...")
    for w_strong in (5.0, 10.0):
        for w_gran in (0.0, 0.1, 0.5, 1.0):
            Omega = np.full((4, 4), w_strong)
            Omega[3, :] = w_gran
            Omega[:, 3] = w_gran
            np.fill_diagonal(Omega, 0)
            rs = evaluate(laps, X, Omega)
            row = {
                "system": sys,
                "config": f"hetero strong={w_strong}, ω(*,L4)={w_gran}",
            }
            for eps in EPSILONS:
                row[f"comp@{eps}"] = (N - rs[eps]) / N
            rows.append(row)

    # Drop L4 entirely (= 3-layer subset, for direct comparison)
    print("  3-layer {L1+L2+L3} reference ...")
    for omega_uniform in (5.0, 10.0):
        Omega3 = np.full((3, 3), omega_uniform)
        np.fill_diagonal(Omega3, 0)
        rs = evaluate(laps[:3], X, Omega3)
        row = {"system": sys, "config": f"3-layer L1+L2+L3 ω={omega_uniform}"}
        for eps in EPSILONS:
            row[f"comp@{eps}"] = (N - rs[eps]) / N
        rows.append(row)

    df = pd.DataFrame(rows)
    return df


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", action="append", default=None)
    args = parser.parse_args()
    if args.cache is None:
        caches = [
            CACHE_DIR / "epa_ca_2024_N103.pkl",
            CACHE_DIR / "pems_fwy101_N300.pkl",
        ]
        caches = [c for c in caches if c.exists()]
    else:
        caches = [Path(c) for c in args.cache]

    dfs = [run(c) for c in caches]
    full = pd.concat(dfs, ignore_index=True)
    print("\n" + "=" * 78)
    print("  Path B Experiment 3 results: heterogeneous ω vs uniform vs 3-layer drop")
    print("=" * 78)
    pivot = full.pivot_table(index="config", columns="system",
                             values=[f"comp@{e}" for e in EPSILONS])
    print(pivot.to_string(float_format=lambda v: f"{v:.0%}" if not np.isnan(v) else " n/a"))


if __name__ == "__main__":
    main()
