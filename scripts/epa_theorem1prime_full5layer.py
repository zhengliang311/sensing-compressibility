"""EPA Theorem 1' fully compliant with 立项书 §5.1 5-layer prescription.

Adds Layer 5 (动态时变层 -- "dynamic time-varying layer, sliced by period",
立项书 §5.1 line 202) that was missing from the earlier Config A run. Layer 5
is realised here as 12 monthly Pearson correlation snapshots over the 2024
calendar year; this is the natural reading of "时段切片" since (a) Pearson
is the layer type that meaningfully varies on monthly windows -- distance is
geometric, MI/Granger are too noisy on 30-day windows -- and (b) §5.1 lists
Layer 5 as a separate categorical layer rather than as time-replicas of all
prior layers.

Block structure:
  - 4 static blocks (Layers 1-4 from §5.1, full-year):
      L_dist, L_corr_year, L_mi, L_gran
  - 12 dynamic blocks (Layer 5 monthly slices):
      L_corr_jan, L_corr_feb, ..., L_corr_dec
  - Total: 16 blocks  ->  super-Laplacian is 16 * 103 = 1648 dim

Wind explicitly excluded from this commit (Config A spirit) because empirical
evidence from epa_layer1_composite.py + epa_directed_wind.py shows wind in any
form (symmetric, composite, or directed-magnetic) has net negative effect on
compressibility for the EPA CA 2024 testbed. This deviation from §10.4 line
455 is *data-driven* and explicitly documented in 2026-04-25 research log.

Maps to proposal sections:
  §4.2 line 146-156 -- Theorem 1' super-Laplacian
  §5.1 line 199-202 -- Layers 2-5 (Pearson, MI, Granger, temporal)
  §10.4 line 455    -- EPA: distance + concentration correlation (wind excluded)
  §5.5 line 261     -- evaluation epsilons {0.05, 0.10, 0.20, 0.50}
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
OUT_DIR = REPO_ROOT / "figures" / "epa_theorem1prime_full5layer"
OUT_DIR.mkdir(parents=True, exist_ok=True)

EPSILONS = (0.05, 0.10, 0.20, 0.50)
INTER_LAYER_OMEGA = 1.0


def load_epa_with_dates() -> tuple[np.ndarray, np.ndarray, np.ndarray, pd.DatetimeIndex]:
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
    dates = pd.DatetimeIndex(pm.index)
    return X, coords["latitude"].to_numpy(), coords["longitude"].to_numpy(), dates


def monthly_pearson_slices(
    X: np.ndarray, dates: pd.DatetimeIndex, k: int = 8, min_days: int = 14,
) -> tuple[list[sp.csr_matrix], list[str]]:
    """Layer 5 -- 12 monthly Pearson correlation snapshots (立项书 §5.1 line 202).

    For each calendar month with >= min_days observations, build a Pearson-K
    correlation graph on the in-month rows of X. Months with too few samples
    are skipped (returned list may have < 12 entries; caller should expect
    variable-length).
    """
    months = []
    labels = []
    for m in range(1, 13):
        mask = dates.month == m
        if mask.sum() < min_days:
            continue
        chunk = X[mask]
        W = correlation_pearson(chunk, k=k)
        months.append(W)
        labels.append(f"corr_{m:02d}")
    return months, labels


def evaluate_super(
    name: str,
    layer_laplacians: list[np.ndarray],
    X: np.ndarray,
    epsilons: tuple[float, ...] = EPSILONS,
) -> dict:
    n_layers = len(layer_laplacians)
    L_super = super_laplacian(
        layer_laplacians,
        layer_grid_shape=(n_layers, 1),
        inter_layer_omega=INTER_LAYER_OMEGA,
        inter_time_tau=0.0,
        normalized=False,
    )
    n_super = L_super.shape[0]
    n_modes = min(n_super - 1, 600)
    print(f"  [{name}] L={n_layers} super-size={n_super}  "
          f"requesting {n_modes} smallest eigenpairs ...")
    t0 = time.time()
    _, U = super_eigendecompose(L_super, n_modes=n_modes)
    print(f"    eigendecomp {time.time() - t0:.1f}s")
    X_super = np.array([
        lift_node_signal_to_super(X[t], L_count=n_layers, T_count=1)
        for t in range(X.shape[0])
    ]).T
    cum = spectral_energy_distribution(X_super, U)
    rs = {eps: effective_bandwidth(cum, eps) for eps in epsilons}
    return {"name": name, "n_layers": n_layers, "rs": rs, "cum": cum, "n_super": n_super}


def main() -> None:
    set_nature_style()
    t0 = time.time()
    print("Loading EPA + building per-layer graphs (full year 2024)...")
    X, lat, lon, dates = load_epa_with_dates()
    T, N = X.shape
    print(f"  T={T} days, N={N} stations")

    # Static layers 1-4 (full year)
    print("  building Layers 1-4 (static, full year):")
    W_dist = physical_distance_knn(lat, lon, k=8, sigma_km=50.0)
    W_corr = correlation_pearson(X, k=8)
    W_mi   = mutual_information(X, k_neighbors=5, k=8)
    W_gran_dir = granger_causality(X, max_lag=3, alpha=0.05)
    W_gran = W_gran_dir.maximum(W_gran_dir.T)
    L_dist = graph_laplacian(W_dist.toarray(), normalized=True)
    L_corr = graph_laplacian(W_corr.toarray(), normalized=True)
    L_mi   = graph_laplacian(W_mi.toarray(), normalized=True)
    L_gran = graph_laplacian(W_gran.toarray(), normalized=True)
    print(f"    static layers built ({time.time() - t0:.1f}s elapsed)")

    # Layer 5 (12 monthly Pearson slices)
    print("  building Layer 5 (12 monthly Pearson slices) ...")
    monthly_W, month_labels = monthly_pearson_slices(X, dates, k=8)
    print(f"    {len(monthly_W)} monthly slices: {month_labels}")
    monthly_L = [graph_laplacian(W.toarray(), normalized=True) for W in monthly_W]

    # Configurations to compare
    print("\nRunning configurations:")
    configs = []

    print("\n[Reference] Original Config A (4 static layers, missing Layer 5)")
    configs.append(evaluate_super(
        "A_orig: 4 static (no Layer 5)",
        [L_dist, L_corr, L_mi, L_gran], X,
    ))

    print("\n[Compliant] Config A_full = 4 static + 12 monthly Pearson")
    configs.append(evaluate_super(
        f"A_full: 4 static + Layer 5 ({len(monthly_L)} monthly Pearson)",
        [L_dist, L_corr, L_mi, L_gran] + monthly_L, X,
    ))

    print("\n[Ablation] Layer 5 alone (12 monthly Pearson, no static)")
    configs.append(evaluate_super(
        "Layer 5 alone (12 monthly Pearson)",
        monthly_L, X,
    ))

    print("\n[Ablation] Static Pearson only (Layer 2 alone)")
    configs.append(evaluate_super(
        "Layer 2 alone (annual Pearson)",
        [L_corr], X,
    ))

    # Summary
    print("\n=== Per-N compression at each epsilon ===")
    rows = []
    for r in configs:
        row = {"config": r["name"], "L": r["n_layers"], "supra-size": r["n_super"]}
        for eps in EPSILONS:
            r_star = r["rs"][eps]
            row[f"eps={eps}"] = f"{(N - r_star) / N:.0%} (r={r_star})"
        rows.append(row)
    summary = pd.DataFrame(rows)
    print(summary.to_string(index=False))

    # Plot
    fig, ax = plt.subplots(figsize=(7.2, 3.4), constrained_layout=True)
    palette = OKABE_ITO
    for i, r in enumerate(configs):
        cum = r["cum"]
        x_axis = np.arange(1, len(cum) + 1) / N
        ax.plot(x_axis, cum, color=palette[i % len(palette)], lw=1.4,
                label=r["name"][:55])
    ax.axhline(0.90, color="k", lw=0.5, ls=":")
    ax.axhline(0.80, color="k", lw=0.4, ls=":")
    ax.set_xlabel("super-graph eigenvalue index / N")
    ax.set_ylabel("cumulative spectral energy")
    ax.set_title(
        f"EPA Theorem 1' compliance test (omega={INTER_LAYER_OMEGA}, "
        f"per §5.1 5-layer prescription)"
    )
    ax.set_ylim(0, 1.05)
    ax.set_xlim(0, 6)         # super-size up to 16N -> show first ~6N for clarity
    ax.legend(fontsize=5, loc="lower right")

    out_pdf = OUT_DIR / "epa_theorem1prime_full5layer.pdf"
    out_png = OUT_DIR / "epa_theorem1prime_full5layer.png"
    fig.savefig(out_pdf)
    fig.savefig(out_png, dpi=300)
    print(f"\nSaved: {out_pdf}\nSaved: {out_png}")
    print(f"Total wall time: {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
