"""Cross-city consistency evaluation across 4 PeMS districts (Module E ④).

For each district {D4, D5, D6, D7}:
  Stage 1: layer-subset evaluation (15 subsets × 3 ω = 45 configs)
           reports ρ(ε=0.05/0.10/0.20/0.50) for single-layer best vs multi-layer best
  Stage 2: mi_greedy + gsp_qr_pivot evaluation at 6 k_frac values
           reports R²_unsel curves
  Stage 3: 30-seed random failure robustness  + α_actual / α_ceiling fit (M24 framework)

Output:
  figures/cross_city/cross_city_summary.csv
  figures/cross_city/cross_city_stage1.csv     (ρ per (district, ε))
  figures/cross_city/cross_city_stage2.csv     (R² per (district, k_frac, algo))
  figures/cross_city/cross_city_robustness.csv (R² per (district, fail_rate))

Then `figure_cross_city.py` consumes these for the comparison plots.
"""

from __future__ import annotations

import itertools
import pickle
import time
from pathlib import Path

import numpy as np
import pandas as pd

from sensingcompress.selection import (
    gsp_qr_pivot_select,
    mi_greedy,
)
from sensingcompress.selection.gsp_optimal import _top_K_eigenvectors
from sensingcompress.selection.reconstruction import (
    blue_reconstruct,
    random_baseline,
    reconstruction_r2,
)
from sensingcompress.theory import (
    effective_bandwidth,
    lift_node_signal_to_super,
    spectral_energy_distribution,
    super_eigendecompose,
    super_laplacian,
)
from sensingcompress.theory.gsp import graph_laplacian, laplacian_spectrum

REPO_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"
OUT_DIR   = REPO_ROOT / "figures" / "cross_city"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# 4 districts
DISTRICTS = [
    ("d04", "pems_d4_L1_N2291.pkl",          2291),
    ("d05", "pems_d05_mainline_N439.pkl",     439),
    ("d06", "pems_d06_mainline_N651.pkl",     651),
    ("d07", "pems_d07_mainline_N1916.pkl",   1916),  # filled in by main once cache built
]

EPSILONS = (0.05, 0.10, 0.20, 0.50)
OMEGAS   = (1.0, 5.0, 10.0)
K_FRACS  = [0.05, 0.10, 0.20, 0.30, 0.50, 0.70]
FAIL_RATES = [0.0, 0.05, 0.10, 0.20, 0.30, 0.50]
N_RAND_SEEDS = 30


# ==========================================================================
# Stage 1 — multilayer subset search
# ==========================================================================

def evaluate_super(layer_laplacians, X, omega, n_modes_max=800):
    if len(layer_laplacians) == 1:
        L = layer_laplacians[0]
        _, U = laplacian_spectrum(L, k=None)
        cum = spectral_energy_distribution(X.T, U)
        return {eps: effective_bandwidth(cum, eps) for eps in EPSILONS}
    L_super = super_laplacian(layer_laplacians,
                                layer_grid_shape=(len(layer_laplacians), 1),
                                inter_layer_omega=omega, inter_time_tau=0.0,
                                normalized=False)
    n_modes = min(L_super.shape[0] - 1, n_modes_max)
    _, U = super_eigendecompose(L_super, n_modes=n_modes)
    X_super = np.array([
        lift_node_signal_to_super(X[t], L_count=len(layer_laplacians), T_count=1)
        for t in range(X.shape[0])
    ]).T
    cum = spectral_energy_distribution(X_super, U)
    return {eps: effective_bandwidth(cum, eps) for eps in EPSILONS}


def stage1_subset_search(cache: dict, district: str) -> list[dict]:
    X = cache["X"]
    N = X.shape[1]
    layer_dict = {
        "L1": graph_laplacian(cache["W_road"].toarray(), normalized=True),
        "L2": graph_laplacian(cache["W_corr"].toarray(), normalized=True),
        "L3": graph_laplacian(cache["W_mi"].toarray(),   normalized=True),
        "L4": graph_laplacian(cache["W_gran"].toarray(), normalized=True),
    }
    layers = list(layer_dict.keys())
    rows = []
    n_total = sum(1 for k in range(1, 5) for _ in itertools.combinations(layers, k))
    n_total *= len(OMEGAS)
    print(f"    [{district}] {n_total} subset×ω configs ...", flush=True)
    t0 = time.time()
    for size in range(1, 5):
        for combo in itertools.combinations(layers, size):
            laps = [layer_dict[k] for k in combo]
            for omega in OMEGAS:
                if size == 1 and omega != OMEGAS[0]:
                    continue
                rs = evaluate_super(laps, X, omega)
                row = {"district": district, "N": N,
                       "subset": "+".join(combo), "size": size, "omega": omega}
                for eps in EPSILONS:
                    r = rs[eps]
                    row[f"comp@{eps}"] = (N - r) / N
                    row[f"r@{eps}"] = r
                rows.append(row)
    print(f"      done ({time.time()-t0:.1f}s)", flush=True)
    return rows


# ==========================================================================
# Stage 2 — mi_greedy + gsp_qr_pivot evaluation
# ==========================================================================

def stage2_evaluate(cache: dict, district: str) -> tuple[list[dict], dict]:
    X = cache["X"]
    T, N = X.shape
    Sigma = (X.T @ X) / max(T - 1, 1)
    k_grid = sorted(set(max(1, int(round(N * f))) for f in K_FRACS))

    print(f"    [{district}] Stage 2 mi_greedy(k_max={max(k_grid)}) ...", flush=True)
    t0 = time.time()
    S_mi_full = mi_greedy(X, max(k_grid), ridge=1e-6)
    print(f"      mi_greedy {time.time()-t0:.1f}s", flush=True)

    L = graph_laplacian(cache["W_corr"].toarray(), normalized=True)
    K_basis = max(max(k_grid), 32)
    U_K = _top_K_eigenvectors(L, K=min(K_basis, L.shape[0] - 1))
    S_gsp_full = gsp_qr_pivot_select(U_K, max(k_grid))

    rows = []
    selections = {"mi_greedy": np.asarray(S_mi_full, dtype=int),
                   "gsp_qr_pivot": np.asarray(S_gsp_full, dtype=int)}
    for alg, S_full in selections.items():
        for k in k_grid:
            S_k = S_full[:k]
            notS = np.setdiff1d(np.arange(N), S_k)
            X_hat = blue_reconstruct(X, S_k, Sigma=Sigma, ridge=1e-6)
            r2 = reconstruction_r2(X, X_hat, indices=notS)
            rows.append({"district": district, "N": N, "algorithm": alg,
                         "k": int(k), "k_frac": k / N,
                         "r2_unsel": float(r2)})
    # random 3-seed
    for seed in range(3):
        S = np.asarray(random_baseline(X, max(k_grid), seed=seed), dtype=int)
        for k in k_grid:
            S_k = S[:k]
            notS = np.setdiff1d(np.arange(N), S_k)
            X_hat = blue_reconstruct(X, S_k, Sigma=Sigma, ridge=1e-6)
            r2 = reconstruction_r2(X, X_hat, indices=notS)
            rows.append({"district": district, "N": N,
                         "algorithm": f"random_seed{seed}",
                         "k": int(k), "k_frac": k / N,
                         "r2_unsel": float(r2)})
    return rows, selections


# ==========================================================================
# Stage 3 — robustness (random failure 30 seeds × 6 fail rates, mi_greedy only)
# ==========================================================================

def stage3_robustness(cache: dict, district: str, S_mi: np.ndarray) -> list[dict]:
    X = cache["X"]; T, N = X.shape
    Sigma = (X.T @ X) / max(T - 1, 1)
    k = int(round(0.20 * N))
    S = S_mi[:k]

    rows = []
    print(f"    [{district}] robustness 6 fail rates × {N_RAND_SEEDS} seeds ...",
          flush=True)
    t0 = time.time()
    for fail_rate in FAIL_RATES:
        n_keep = max(1, int(round(k * (1 - fail_rate))))
        r2_list = []
        for seed in range(N_RAND_SEEDS):
            rng = np.random.default_rng(seed)
            keep_idx = rng.permutation(k)[:n_keep]
            S_rem = S[keep_idx]
            notS_rem = np.setdiff1d(np.arange(N), S_rem)
            X_hat = blue_reconstruct(X, S_rem, Sigma=Sigma, ridge=1e-6)
            r2_list.append(reconstruction_r2(X, X_hat, indices=notS_rem))
        arr = np.asarray(r2_list)
        rows.append({"district": district, "N": N, "k": k,
                     "fail_rate": fail_rate, "n_keep": n_keep,
                     "r2_mean": float(arr.mean()),
                     "r2_std":  float(arr.std(ddof=1)) if len(arr) > 1 else 0.0})
    print(f"      done ({time.time()-t0:.1f}s)", flush=True)
    return rows


# ==========================================================================
# Main pipeline
# ==========================================================================

def main() -> None:
    # Discover D7 cache filename (N varies)
    d7_candidates = list(CACHE_DIR.glob("pems_d07_mainline_N*.pkl"))
    if d7_candidates:
        d7_cache = d7_candidates[0]
        DISTRICTS[3] = ("d07", d7_cache.name, int(d7_cache.stem.split("N")[-1]))

    stage1_rows = []
    stage2_rows = []
    stage3_rows = []
    selections_per_district = {}

    for district, cname, N_meta in DISTRICTS:
        cpath = CACHE_DIR / cname
        if not cpath.exists():
            print(f"SKIP {district}: cache not found at {cpath}", flush=True)
            continue
        print(f"\n=== {district.upper()} ({cname}, N={N_meta}) ===", flush=True)
        with open(cpath, "rb") as f:
            cache = pickle.load(f)
        X = cache["X"] - cache["X"].mean(axis=0, keepdims=True)
        cache["X"] = X
        T, N = X.shape

        # Stage 1
        s1_rows = stage1_subset_search(cache, district)
        stage1_rows.extend(s1_rows)

        # Stage 2
        s2_rows, sels = stage2_evaluate(cache, district)
        stage2_rows.extend(s2_rows)
        selections_per_district[district] = sels

        # Stage 3 robustness (mi_greedy at k_frac=0.20)
        S_mi = sels["mi_greedy"]
        s3_rows = stage3_robustness(cache, district, S_mi)
        stage3_rows.extend(s3_rows)

    # Save tables
    pd.DataFrame(stage1_rows).to_csv(OUT_DIR / "cross_city_stage1.csv", index=False)
    pd.DataFrame(stage2_rows).to_csv(OUT_DIR / "cross_city_stage2.csv", index=False)
    pd.DataFrame(stage3_rows).to_csv(OUT_DIR / "cross_city_robustness.csv", index=False)

    # Save the selection vectors (for cross-city transfer experiment later)
    with open(OUT_DIR / "selections_per_district.pkl", "wb") as f:
        pickle.dump(selections_per_district, f)

    print(f"\nsaved to {OUT_DIR}", flush=True)
    print(f"  stage1: {len(stage1_rows)} rows")
    print(f"  stage2: {len(stage2_rows)} rows")
    print(f"  stage3: {len(stage3_rows)} rows")


if __name__ == "__main__":
    main()
