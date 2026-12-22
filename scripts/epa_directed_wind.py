"""EPA Theorem 1' with directed wind-transport graph (config E).

Adds a fifth configuration to the Layer-1 reading test (cf.
``epa_layer1_composite.py``):

    E. dist | corr | MI | granger | wind^transport(magnetic q=0.25)

The wind layer is now a *directed* transport graph (wind at i blows toward j a
fraction of the time), encoded via a magnetic Hermitian Laplacian (Furutani
2020 / Zhang 2021 MagNet); the super-Laplacian is also Hermitian, supporting a
mix of real-symmetric and Hermitian blocks.

Maps to proposal sections:
  §10.4 line 455  -- EPA functional network includes wind-field correlation;
                     this script honours the *directional* nature of physical
                     wind transport rather than symmetrising it away.
  §4.2  line 146-156 -- Theorem 1' super-Laplacian, here generalised to
                     Hermitian blocks (the block-diag + categorical coupling
                     formula is unchanged; only the spectral analysis goes
                     complex).
  §11.1 line 505    -- time-vertex GSP (Grassi 2018) is the reference for
                     extending GSP beyond static undirected graphs; magnetic
                     Laplacian is the natural directed analogue.

Comparison configurations carried over for reference:
    A. dist | corr | MI | granger              (4-layer, no wind)
    B. dist | corr | MI | granger | wind_sym   (5-layer, wind symmetrised)
    C. dist*wind | corr | MI | granger          (Layer 1 = composite)
    D. dist*wind*corr | corr | MI | granger    (Layer 1 = triple composite)
    E. dist | corr | MI | granger | wind_dir   <-- this script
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
    complex_spectral_energy,
    directed_super_laplacian,
    effective_bandwidth,
    hermitian_eigh,
    lift_node_signal_to_super,
    magnetic_laplacian,
    spectral_energy_distribution,
    super_eigendecompose,
    super_laplacian,
)
from sensingcompress.theory.gsp import graph_laplacian
from sensingcompress.viz.style import OKABE_ITO, set_nature_style

REPO_ROOT = Path(__file__).resolve().parents[1]
EPA_CACHE = REPO_ROOT / "data" / "epa" / "ca_pm25_2024_daily.pkl"
ERA5_CACHE = REPO_ROOT / "data" / "era5" / "era5_ca_2024_uv10.nc"
OUT_DIR = REPO_ROOT / "figures" / "epa_directed_wind"
OUT_DIR.mkdir(parents=True, exist_ok=True)

EPSILONS = (0.05, 0.10, 0.20, 0.50)
INTER_LAYER_OMEGA = 1.0
MAGNETIC_Q = 0.25      # Furutani's preferred default; q=0.25 is maximal direction encoding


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


def normalised_real_laplacian(W: sp.spmatrix) -> np.ndarray:
    return graph_laplacian(W.toarray(), normalized=True)


def main() -> None:
    set_nature_style()
    t0 = time.time()
    print("Loading EPA + building per-layer graphs...")
    X, lat, lon = load_epa()
    T, N = X.shape
    print(f"  T={T} days, N={N} stations")

    W_dist = physical_distance_knn(lat, lon, k=8, sigma_km=50.0)
    W_corr = correlation_pearson(X, k=8)
    W_mi   = mutual_information(X, k_neighbors=5, k=8)
    W_gran_dir = granger_causality(X, max_lag=3, alpha=0.05)
    W_gran = W_gran_dir.maximum(W_gran_dir.T)
    W_wind_sym = wind_correlation(lat, lon, str(ERA5_CACHE), method="vector_corr", k=8)
    print(f"  symmetric layers built ({time.time() - t0:.1f}s)")

    # Wind transport (directed, asymmetric) -- not symmetrised
    print("  building directed wind-transport graph (method='transport') ...")
    W_wind_dir = wind_correlation(lat, lon, str(ERA5_CACHE), method="transport", k=None)
    print(f"  -> dense directed adjacency, shape {W_wind_dir.shape}, "
          f"asymmetry-fraction = "
          f"{(np.abs(W_wind_dir.toarray() - W_wind_dir.toarray().T) > 1e-6).mean():.2%}")
    print()

    # Build per-layer Laplacians:
    #   Real symmetric: dist, corr, MI, granger, wind_sym
    L_dist  = normalised_real_laplacian(W_dist)
    L_corr  = normalised_real_laplacian(W_corr)
    L_mi    = normalised_real_laplacian(W_mi)
    L_gran  = normalised_real_laplacian(W_gran)
    L_winds = normalised_real_laplacian(W_wind_sym)

    # Magnetic Laplacian for directed wind transport (Hermitian complex)
    L_windD = magnetic_laplacian(W_wind_dir.toarray(), q=MAGNETIC_Q, normalized=True)

    print("Running 5 configurations under (real or directed) super-Laplacian:")
    print()

    def eval_real(name, layers):
        L_super = super_laplacian(
            layers,
            layer_grid_shape=(len(layers), 1),
            inter_layer_omega=INTER_LAYER_OMEGA,
            inter_time_tau=0,
            normalized=False,
        )
        n_modes = min(L_super.shape[0] - 1, 600)
        _, U = super_eigendecompose(L_super, n_modes=n_modes)
        X_super = np.array([
            lift_node_signal_to_super(X[t], L_count=len(layers), T_count=1)
            for t in range(T)
        ]).T
        cum = spectral_energy_distribution(X_super, U)
        rs = {eps: effective_bandwidth(cum, eps) for eps in EPSILONS}
        print(f"  [{name}] L={len(layers)} super-size={L_super.shape[0]}: "
              f"r* = {rs}")
        return {"name": name, "n_layers": len(layers), "rs": rs, "cum": cum, "kind": "real"}

    def eval_directed(name, layers):
        L_super = directed_super_laplacian(
            layers,
            layer_grid_shape=(len(layers), 1),
            inter_layer_omega=INTER_LAYER_OMEGA,
            inter_time_tau=0,
        )
        evals, U = hermitian_eigh(L_super)
        X_super = np.array([
            lift_node_signal_to_super(X[t], L_count=len(layers), T_count=1)
            for t in range(T)
        ]).T.astype(np.complex128)
        cum = complex_spectral_energy(X_super, U)
        rs = {eps: effective_bandwidth(cum, eps) for eps in EPSILONS}
        print(f"  [{name}] L={len(layers)} super-size={L_super.shape[0]} (Hermitian): "
              f"r* = {rs}")
        return {"name": name, "n_layers": len(layers), "rs": rs, "cum": cum, "kind": "directed"}

    results = [
        eval_real(
            "A. dist | corr | MI | granger              (no wind)",
            [L_dist, L_corr, L_mi, L_gran],
        ),
        eval_real(
            "B. dist | corr | MI | granger | wind_sym  (5 sym)",
            [L_dist, L_corr, L_mi, L_gran, L_winds],
        ),
        eval_directed(
            "E. dist | corr | MI | granger | wind_DIR  (Hermitian, q=0.25)",
            [L_dist, L_corr, L_mi, L_gran, L_windD],
        ),
    ]

    # Pretty table
    print("\n=== Per-N compression at different epsilon ===")
    rows = []
    for r in results:
        row = {"config": r["name"]}
        for eps in EPSILONS:
            r_star = r["rs"][eps]
            row[f"eps={eps}"] = f"{(N - r_star) / N:.0%} (r={r_star})"
        rows.append(row)
    summary = pd.DataFrame(rows)
    print(summary.to_string(index=False))

    # Plot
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
    ax.set_ylabel("cumulative (complex) spectral energy")
    ax.set_title(f"EPA directed wind test (omega={INTER_LAYER_OMEGA}, q={MAGNETIC_Q})")
    ax.set_ylim(0, 1.05)
    ax.legend(fontsize=5, loc="lower right")

    out_pdf = OUT_DIR / "epa_directed_wind.pdf"
    out_png = OUT_DIR / "epa_directed_wind.png"
    fig.savefig(out_pdf)
    fig.savefig(out_png, dpi=300)
    print(f"\nSaved: {out_pdf}\nSaved: {out_png}")
    print(f"Total: {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
