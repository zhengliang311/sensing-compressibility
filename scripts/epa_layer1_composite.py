"""Test alternative Layer-1 (EPA functional network) constructions.

立项书 §10.4 line 455 prescribes EPA's Layer 1 as a **functional network**
combining "地理距离 + 风场相关性 + 历史浓度相关性". The 2026-04-25 first run
implemented these as three SEPARATE supra-Laplacian blocks (config A/B in this
script). User flagged that the proposal's wording suggests ONE composite layer.
This script benchmarks four alternative readings and lets the data decide.

Configurations
--------------
A. 4-layer baseline (no wind)   :  Layer 1 = dist;  L2 corr, L3 MI, L4 Granger
B. 5-layer wind-as-separate     :  Layer 1 = dist;  L2 corr, L3 MI, L4 Granger, L5 wind
C. 4-layer dist x wind composite:  Layer 1 = dist*wind;  L2 corr, L3 MI, L4 Granger
D. 4-layer triple composite     :  Layer 1 = dist*wind*corr;  L2 corr, L3 MI, L4 Granger
                                   (D double-counts corr in L1+L2; literal reading of §10.4)

Each configuration is evaluated with the same super-Laplacian assembly
(omega = 1.0) and the same epsilon set {0.05, 0.10, 0.20, 0.50}.
"""

from __future__ import annotations

import time
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import scipy.sparse as sp

from sensingcompress.graphs import (
    correlation_pearson,
    granger_causality,
    mutual_information,
    physical_distance_knn,
    wind_correlation,
)
from sensingcompress.theory import (
    effective_bandwidth,
    lift_node_signal_to_super,
    spectral_energy_distribution,
    super_eigendecompose,
    super_laplacian,
)
from sensingcompress.theory.gsp import graph_laplacian
from sensingcompress.viz.style import OKABE_ITO, set_nature_style

REPO_ROOT = Path(__file__).resolve().parents[1]
EPA_CACHE = REPO_ROOT / "data" / "epa" / "ca_pm25_2024_daily.pkl"
ERA5_CACHE = REPO_ROOT / "data" / "era5" / "era5_ca_2024_uv10.nc"
OUT_DIR = REPO_ROOT / "figures" / "epa_layer1_composite"
OUT_DIR.mkdir(parents=True, exist_ok=True)

EPSILONS = (0.05, 0.10, 0.20, 0.50)
INTER_LAYER_OMEGA = 1.0


def load_epa() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    df = pd.read_pickle(EPA_CACHE)
    df = df[
        (df["sample_duration"] == "24-HR BLK AVG")
        & (df["event_type"] == "No Events")
        & (df["validity_indicator"] == "Y")
    ].copy()
    df = df.groupby(["skey", "date_local"], as_index=False).agg(
        pm25=("arithmetic_mean", "mean"),
        latitude=("latitude", "first"),
        longitude=("longitude", "first"),
    )
    pm = df.pivot(index="date_local", columns="skey", values="pm25").sort_index()
    coords = (
        df.drop_duplicates("skey").set_index("skey")[["latitude", "longitude"]].loc[pm.columns]
    )
    coverage = pm.notna().mean(axis=0)
    keep = coverage[coverage >= 0.7].index
    pm = pm[keep].interpolate(axis=0, limit_direction="both").bfill().ffill()
    coords = coords.loc[keep]
    X = pm.to_numpy(dtype=np.float64)
    X = X - X.mean(axis=0, keepdims=True)
    return X, coords["latitude"].to_numpy(), coords["longitude"].to_numpy()


def evaluate_config(
    name: str,
    layers: list[sp.spmatrix],
    X: np.ndarray,
) -> dict:
    """Build super-Laplacian, decompose, return r* per epsilon."""
    n_layers = len(layers)
    N = X.shape[1]
    L_per_layer = [graph_laplacian(W.toarray(), normalized=True) for W in layers]
    L_super = super_laplacian(
        L_per_layer,
        layer_grid_shape=(n_layers, 1),
        inter_layer_omega=INTER_LAYER_OMEGA,
        inter_time_tau=0.0,
        normalized=False,
    )
    n_modes = min(L_super.shape[0] - 1, 600)
    evals_s, U_s = super_eigendecompose(L_super, n_modes=n_modes)
    X_super_T = np.array([
        lift_node_signal_to_super(X[t], L_count=n_layers, T_count=1)
        for t in range(X.shape[0])
    ]).T
    cum = spectral_energy_distribution(X_super_T, U_s)
    rs = {eps: effective_bandwidth(cum, eps) for eps in EPSILONS}
    print(f"  [{name}] N={N} L={n_layers} super-size={L_super.shape[0]}: "
          f"r* = {rs}, "
          f"compression = "
          f"{ {eps: f'{(N - r) / N:.0%}' for eps, r in rs.items()} }")
    return {"name": name, "n_layers": n_layers, "rs": rs, "cum": cum, "N": N}


def hadamard_normalised(*Ws: sp.spmatrix) -> sp.csr_matrix:
    """Hadamard (element-wise) product of sparse adjacency matrices.

    Each input is row-max normalised first so the product doesn't collapse to
    near-zero. The output is symmetrised and zero-diagonal.
    """
    if not Ws:
        raise ValueError("need at least one matrix")
    norms = []
    for W in Ws:
        Wd = sp.csr_matrix(W).toarray()
        m = Wd.max()
        if m > 0:
            Wd = Wd / m
        norms.append(Wd)
    out = norms[0]
    for nW in norms[1:]:
        out = out * nW
    out = 0.5 * (out + out.T)
    np.fill_diagonal(out, 0.0)
    return sp.csr_matrix(out)


def main() -> None:
    set_nature_style()
    t0 = time.time()
    print("Loading EPA + building per-layer graphs (one-time)...")
    X, lat, lon = load_epa()
    T, N = X.shape
    print(f"  T={T} days, N={N} stations")

    W_dist = physical_distance_knn(lat, lon, k=8, sigma_km=50.0)
    W_corr = correlation_pearson(X, k=8)
    W_mi   = mutual_information(X, k_neighbors=5, k=8)
    W_gran_dir = granger_causality(X, max_lag=3, alpha=0.05)
    W_gran = W_gran_dir.maximum(W_gran_dir.T)
    W_wind = wind_correlation(lat, lon, str(ERA5_CACHE), method="vector_corr", k=8)
    print(f"  built: dist, corr, MI, granger, wind  ({time.time() - t0:.1f}s elapsed)")
    print()

    # Composite layers
    W_layer1_C = hadamard_normalised(W_dist, W_wind)              # dist x wind
    W_layer1_D = hadamard_normalised(W_dist, W_wind, W_corr)      # dist x wind x corr

    print("Running 4 configurations under Theorem 1' super-Laplacian:")
    print()
    results = []
    results.append(evaluate_config(
        "A. dist | corr | MI | granger          (4-layer no wind)",
        [W_dist, W_corr, W_mi, W_gran], X,
    ))
    results.append(evaluate_config(
        "B. dist | corr | MI | granger | wind   (5-layer wind separate)",
        [W_dist, W_corr, W_mi, W_gran, W_wind], X,
    ))
    results.append(evaluate_config(
        "C. dist*wind | corr | MI | granger    (Layer 1 = composite)",
        [W_layer1_C, W_corr, W_mi, W_gran], X,
    ))
    results.append(evaluate_config(
        "D. dist*wind*corr | corr | MI | granger (literal §10.4 reading)",
        [W_layer1_D, W_corr, W_mi, W_gran], X,
    ))

    # Pretty summary table
    print("\n=== Summary: per-N compression at different epsilon ===")
    rows = []
    for r in results:
        row = {"config": r["name"]}
        for eps in EPSILONS:
            r_star = r["rs"][eps]
            row[f"eps={eps}"] = f"{(N - r_star) / N:.0%} (r={r_star})"
        rows.append(row)
    summary = pd.DataFrame(rows)
    print(summary.to_string(index=False))

    # Plot cumulative spectral energy
    fig, ax = plt.subplots(figsize=(7.2, 3.4), constrained_layout=True)
    palette = OKABE_ITO
    for i, r in enumerate(results):
        cum = r["cum"]
        ax.plot(np.arange(1, len(cum) + 1) / N, cum,
                color=palette[i % len(palette)], lw=1.4,
                label=r["name"][:60])
    ax.axhline(0.90, color="k", lw=0.5, ls=":")
    ax.axhline(0.80, color="k", lw=0.4, ls=":")
    ax.set_xlabel("super-graph eigenvalue index / N")
    ax.set_ylabel("cumulative spectral energy")
    ax.set_title("EPA Layer-1 reading test (Theorem 1', omega=1.0)")
    ax.set_ylim(0, 1.05)
    ax.legend(fontsize=5, loc="lower right")

    out_pdf = OUT_DIR / "epa_layer1_composite.pdf"
    out_png = OUT_DIR / "epa_layer1_composite.png"
    fig.savefig(out_pdf)
    fig.savefig(out_png, dpi=300)
    print(f"\nSaved: {out_pdf}\nSaved: {out_png}")
    print(f"Total: {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
