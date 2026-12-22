"""EPA CA PM2.5 evaluation under Theorem 1' (multi-layer super-Laplacian).

Strict implementation of the proposal's prescribed methodology for the EPA system.
Every step references a specific clause in 立项书 / 执行方案_v1.

Proposal sections this script implements:
  §5.1 line 196-204  ->  multi-layer construction (5 layers)
  §10.4 line 455     ->  EPA functional network: distance + wind + correlation
  §4.2 line 146-156  ->  Theorem 1' super-Laplacian
  §4.1 line 122      ->  formal k*(epsilon) definition
  §5.5 line 260-265  ->  6-dim evaluation (this script: dimension 1 only,
                          retention rates {5%, 10%, 20%, 50%}; remaining 5
                          dimensions are scope of subsequent commits)

Wind layer (Layer 6 = §10.4 wind correlation):
  If data/era5/era5_ca_2024_uv10.nc exists, the wind layer is included.
  Otherwise it is skipped with a clear notice -- the rest of the pipeline
  still runs on the 4 prescribed data-derived layers.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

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
from sensingcompress.theory.gsp import graph_laplacian, laplacian_spectrum
from sensingcompress.viz.style import OKABE_ITO, set_nature_style

REPO_ROOT = Path(__file__).resolve().parents[1]
EPA_CACHE = REPO_ROOT / "data" / "epa" / "ca_pm25_2024_daily.pkl"
ERA5_CACHE = REPO_ROOT / "data" / "era5" / "era5_ca_2024_uv10.nc"
OUT_DIR = REPO_ROOT / "figures" / "epa_theorem1prime"
OUT_DIR.mkdir(parents=True, exist_ok=True)

EPSILONS = (0.05, 0.10, 0.20, 0.50)   # 立项书 §5.5 line 261 prescription
INTER_LAYER_OMEGA = 1.0
MIN_COVERAGE = 0.7
DISTANCE_K = 8
SIGMA_KM = 50.0
CORR_K = 8
MI_K = 8
GRANGER_LAG = 3   # smaller lag keeps the N^2 lag-test matrix tractable on N=103


def load_epa_signal_matrix() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Replay the EPA filter chain used in Phase 3 M1 baseline so the comparison
    is apples-to-apples (same N, same X)."""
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
    keep = coverage[coverage >= MIN_COVERAGE].index
    pm = pm[keep].interpolate(axis=0, limit_direction="both").bfill().ffill()
    coords = coords.loc[keep]
    X = pm.to_numpy(dtype=np.float64)
    X = X - X.mean(axis=0, keepdims=True)
    return X, coords["latitude"].to_numpy(), coords["longitude"].to_numpy()


def build_layers(
    X: np.ndarray, lat: np.ndarray, lon: np.ndarray
) -> dict[str, "scipy.sparse.spmatrix"]:
    """Build the multi-layer graph collection per 立项书 §5.1.

    Returns a dict keyed by layer name with the same names used in
    执行方案 §8.2 HDF5 schema (line 439-443) plus EPA-specific 'wind'.
    """
    layers: dict = {}
    print("[Layer 1] physical / distance K-NN (§10.4 line 455)...")
    layers["physical"] = physical_distance_knn(lat, lon, k=DISTANCE_K, sigma_km=SIGMA_KM)

    print("[Layer 2] Pearson correlation (§5.1 line 199)...")
    layers["correlation"] = correlation_pearson(X, k=CORR_K)

    print("[Layer 3] mutual information / Kraskov (§5.1 line 200)...")
    layers["mi"] = mutual_information(X, k_neighbors=5, k=MI_K)

    print("[Layer 4] Granger causality (§5.1 line 201)...")
    granger_dir = granger_causality(X, max_lag=GRANGER_LAG, alpha=0.05)
    layers["granger"] = granger_dir.maximum(granger_dir.T)   # symmetrise for Laplacian

    if ERA5_CACHE.exists():
        print(f"[Layer 5*] wind correlation (§10.4 line 455)... {ERA5_CACHE.name}")
        layers["wind"] = wind_correlation(
            lat, lon, str(ERA5_CACHE), method="vector_corr", k=CORR_K
        )
    else:
        print(f"[Layer 5*] wind correlation SKIPPED -- {ERA5_CACHE.name} not yet downloaded")
        print("           (rerun this script after ERA5 background job completes)")

    return layers


def main() -> None:
    set_nature_style()
    print(f"\n=== EPA Theorem 1' evaluation ===")
    print(f"立项书 §4.2 (Theorem 1'), §5.1 (5-layer construction), §10.4 (EPA functional network)")
    print()

    X, lat, lon = load_epa_signal_matrix()
    T, N = X.shape
    print(f"Signal: T={T} days, N={N} stations")
    print()

    layers = build_layers(X, lat, lon)
    layer_names = list(layers.keys())
    n_layers = len(layer_names)

    # Compute per-layer Laplacian (single-layer baseline numbers)
    # and assemble super-Laplacian (Theorem 1').
    L_per_layer = []
    print("\n[Per-layer single-Laplacian baseline] (Chen 2015 / Theorem 1)")
    baseline_rows = []
    for name in layer_names:
        L = graph_laplacian(layers[name].toarray(), normalized=True)
        L_per_layer.append(L)
        evals, U = laplacian_spectrum(L, k=None)
        cum = spectral_energy_distribution(X.T, U)
        for eps in EPSILONS:
            r = effective_bandwidth(cum, eps)
            baseline_rows.append({
                "layer": name, "epsilon": eps, "r/N": f"{r}/{N}",
                "compression": f"{(N - r) / N:.0%}", "r": r, "N": N,
            })
    baseline_df = pd.DataFrame(baseline_rows)
    print(baseline_df.to_string(index=False))

    # Theorem 1' super-Laplacian (proposal §4.2 line 148-150)
    print(f"\n[Super-Laplacian, omega = {INTER_LAYER_OMEGA}] (Theorem 1')")
    L_super = super_laplacian(
        L_per_layer,
        layer_grid_shape=(n_layers, 1),
        inter_layer_omega=INTER_LAYER_OMEGA,
        inter_time_tau=0.0,
        normalized=False,
    )
    n_modes_request = min(L_super.shape[0] - 1, 600)
    print(f"  super-graph size: {L_super.shape[0]}  (= N x L = {N} x {n_layers})")
    print(f"  requesting {n_modes_request} smallest eigenpairs ...")
    evals_s, U_s = super_eigendecompose(L_super, n_modes=n_modes_request)
    print(f"  eigenvalue range: [{evals_s[0]:.3e}, {evals_s[-1]:.3f}]")

    # Lift each daily snapshot to the super-graph and compute spectrum
    X_super_T = np.array([
        lift_node_signal_to_super(X[t], L_count=n_layers, T_count=1)
        for t in range(T)
    ]).T                              # (N*L, T)
    cum_super = spectral_energy_distribution(X_super_T, U_s)

    print(f"\n[Theorem 1' bandwidth in super-graph spectrum]")
    super_rows = []
    for eps in EPSILONS:
        r_s = effective_bandwidth(cum_super, eps)
        super_rows.append({
            "epsilon": eps,
            "r*_super": r_s,
            "N*L": L_super.shape[0],
            "r*_super / N (per-node compression)": f"{r_s}/{N} = {r_s / N:.2%}",
            "compression vs N": f"{(N - r_s) / N:.0%}" if r_s <= N else "negative",
        })
    super_df = pd.DataFrame(super_rows)
    print(super_df.to_string(index=False))

    # ---- plot ----
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.0), constrained_layout=True)
    palette = OKABE_ITO

    ax = axes[0]
    for i, name in enumerate(layer_names):
        L = L_per_layer[i]
        evals, U = laplacian_spectrum(L, k=None)
        cum = spectral_energy_distribution(X.T, U)
        ax.plot(np.arange(1, len(cum) + 1) / N, cum, color=palette[i % len(palette)],
                lw=1.0, label=f"L{i+1} {name}")
    ax.axhline(0.90, color="k", lw=0.5, ls=":")
    ax.set_xlabel("eigenvalue index / N")
    ax.set_ylabel("cumulative energy")
    ax.set_title("a · single-layer baselines")
    ax.set_ylim(0, 1.05)
    ax.legend(fontsize=5, loc="lower right")

    ax = axes[1]
    ax.plot(np.arange(1, len(cum_super) + 1) / N, cum_super, color="black", lw=1.4,
            label=f"super (omega={INTER_LAYER_OMEGA})")
    for eps in EPSILONS:
        r_s = effective_bandwidth(cum_super, eps)
        ax.axvline(r_s / N, color="k", lw=0.4, ls=":")
        ax.text(r_s / N, 0.05, f" eps={eps}", fontsize=5, rotation=90)
    ax.axhline(0.90, color="k", lw=0.5, ls=":")
    ax.set_xlabel("super-graph eigenvalue index / N")
    ax.set_ylabel("cumulative energy")
    ax.set_title(f"b · Theorem 1' super-spectrum (L={n_layers})")
    ax.set_ylim(0, 1.05)
    ax.legend(fontsize=5, loc="lower right")

    out_pdf = OUT_DIR / "epa_theorem1prime.pdf"
    out_png = OUT_DIR / "epa_theorem1prime.png"
    fig.savefig(out_pdf)
    fig.savefig(out_png, dpi=300)
    print(f"\nSaved: {out_pdf}")
    print(f"Saved: {out_png}")


if __name__ == "__main__":
    main()
