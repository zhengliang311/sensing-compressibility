"""Theorem 1 verification on REAL EPA California PM2.5 data.

This is the first time real-world data hits the GSP pipeline.

Pipeline:
  1. Load cached EPA Q1 2024 California PM2.5 daily data.
  2. Filter to canonical 24-hour FRM measurements, dedupe.
  3. Pivot to (T x N) matrix: T=90 days, N~120 stations.
  4. Drop sites with > 30% missing days; impute the rest with linear interp.
  5. Build K-NN graph (K=8) on station lat/lon (Haversine).
  6. Compute normalized Laplacian + first 200 eigenvectors.
  7. Project signal onto graph spectrum to estimate effective bandwidth r.
  8. Sweep K in {r/4, r/2, r, 1.5r, 2r, ...}: random / E-optimal / D-optimal
     selectors, then bandlimited reconstruction via least squares.
  9. Plot:
     (a) spectral energy decay,
     (b) reconstruction relative-RMSE vs K (the universal "S-curve").
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.neighbors import BallTree

from sensingcompress.selectors.gsp import d_optimal_selection, e_optimal_selection
from sensingcompress.theory.gsp import (
    bandlimited_reconstruct,
    graph_laplacian,
    laplacian_spectrum,
)
from sensingcompress.viz.style import OKABE_ITO, set_nature_style

REPO_ROOT = Path(__file__).resolve().parents[1]
CACHE = REPO_ROOT / "data" / "epa" / "ca_pm25_2024_daily.pkl"
OUT_DIR = REPO_ROOT / "figures" / "epa_real_theorem1"
OUT_DIR.mkdir(parents=True, exist_ok=True)

K_NN = 8                # K-nearest-neighbour graph degree
SIGMA_KM = 50.0         # Gaussian-kernel bandwidth on Haversine distance
MIN_COVERAGE = 0.7      # drop sites with < 70% non-null days
N_EIGEN = 200           # truncated eigenbasis size
RAND_REPEATS = 30       # random selector Monte-Carlo


def haversine_km(lat: np.ndarray, lon: np.ndarray) -> np.ndarray:
    lat_r = np.deg2rad(lat); lon_r = np.deg2rad(lon)
    d_lat = lat_r[:, None] - lat_r[None, :]
    d_lon = lon_r[:, None] - lon_r[None, :]
    a = np.sin(d_lat / 2) ** 2 + np.cos(lat_r)[:, None] * np.cos(lat_r)[None, :] * np.sin(d_lon / 2) ** 2
    return 2 * 6371.0 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def main() -> None:
    rng = np.random.default_rng(0)
    set_nature_style()

    # ---- 1. Load + filter ----
    df = pd.read_pickle(CACHE)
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

    # ---- 2. Pivot to (T x N) ----
    pm = df.pivot(index="date_local", columns="skey", values="pm25").sort_index()
    coords = (
        df.drop_duplicates("skey").set_index("skey")[["latitude", "longitude"]].loc[pm.columns]
    )
    coverage = pm.notna().mean(axis=0)
    keep = coverage[coverage >= MIN_COVERAGE].index
    pm = pm[keep]
    coords = coords.loc[keep]
    pm = pm.interpolate(axis=0, limit_direction="both").bfill().ffill()
    print(f"Final matrix: T={pm.shape[0]} days, N={pm.shape[1]} stations "
          f"(after >= {MIN_COVERAGE:.0%} coverage filter)")

    X = pm.to_numpy(dtype=np.float64)        # (T, N)
    X = X - X.mean(axis=0, keepdims=True)    # remove temporal mean per site

    # ---- 3. Two graph constructions to compare ----
    lat = coords["latitude"].to_numpy()
    lon = coords["longitude"].to_numpy()
    N = len(lat)

    # 3a. Distance-based K-NN with Gaussian weights (the obvious choice that fails)
    coords_rad = np.column_stack([np.deg2rad(lat), np.deg2rad(lon)])
    tree = BallTree(coords_rad, metric="haversine")
    dist_rad, idx = tree.query(coords_rad, k=K_NN + 1)
    dist_km = dist_rad[:, 1:] * 6371.0
    nbr_idx = idx[:, 1:]

    W_dist = np.zeros((N, N))
    for i in range(N):
        for j_pos, j in enumerate(nbr_idx[i]):
            w = np.exp(-(dist_km[i, j_pos] ** 2) / (2 * SIGMA_KM ** 2))
            W_dist[i, j] = max(W_dist[i, j], w)
    W_dist = np.maximum(W_dist, W_dist.T)
    print(f"K-NN distance graph: K={K_NN}, sigma={SIGMA_KM} km, "
          f"avg degree = {(W_dist > 0).sum(axis=1).mean():.2f}")

    # 3b. Correlation-based K-NN: top-K positive Pearson correlations per node
    C = np.corrcoef(X.T)               # N x N station-station correlations
    np.fill_diagonal(C, 0.0)
    W_corr = np.zeros((N, N))
    for i in range(N):
        order = np.argsort(C[i])[::-1]
        keep = order[:K_NN]
        for j in keep:
            w = max(0.0, C[i, j])      # only positive correlations
            W_corr[i, j] = max(W_corr[i, j], w)
    W_corr = np.maximum(W_corr, W_corr.T)
    print(f"Correlation graph: K={K_NN}, "
          f"avg degree = {(W_corr > 0).sum(axis=1).mean():.2f}")

    # ---- 4. Run experiment for each graph ----
    snapshot_idx = pm.shape[0] // 2
    x_true = X[snapshot_idx]
    x_norm = np.linalg.norm(x_true)

    results: dict[str, dict] = {}
    for label, W in [("distance", W_dist), ("correlation", W_corr)]:
        L = graph_laplacian(W, normalized=True)
        evals, U = laplacian_spectrum(L, k=None)
        n_eig = len(evals)
        coeffs = U.T @ X.T
        energy = (coeffs ** 2).sum(axis=1)
        cum = np.cumsum(energy) / energy.sum()
        r = max(int(np.searchsorted(cum, 0.90) + 1), 5)
        print(f"  [{label}] r (90%) = {r} / N = {N}  "
              f"-> compression ratio = {(N - r) / N:.1%}")
        U_r = U[:, :r]

        Ks = sorted(set([max(2, r // 4), r // 2, int(0.8 * r), r, int(1.2 * r),
                         int(1.5 * r), 2 * r, 3 * r, min(N - 1, 4 * r)]))
        Ks = [k for k in Ks if k <= N - 1]

        rmse: dict[str, list[float]] = {"Random": [], "E-optimal": [], "D-optimal": []}
        for K in Ks:
            if K < r:
                rmse["Random"].append(np.nan)
                rmse["E-optimal"].append(np.nan)
                rmse["D-optimal"].append(np.nan)
                continue
            S_e = e_optimal_selection(U_r, K)
            S_d = d_optimal_selection(U_r, K)
            x_hat_e = bandlimited_reconstruct(x_true[S_e], S_e, U_r)
            x_hat_d = bandlimited_reconstruct(x_true[S_d], S_d, U_r)
            rmse["E-optimal"].append(float(np.linalg.norm(x_true - x_hat_e) / x_norm))
            rmse["D-optimal"].append(float(np.linalg.norm(x_true - x_hat_d) / x_norm))

            rand_errs = []
            for _ in range(RAND_REPEATS):
                S_r = rng.choice(N, size=K, replace=False)
                x_hat_r = bandlimited_reconstruct(x_true[S_r], S_r, U_r)
                rand_errs.append(float(np.linalg.norm(x_true - x_hat_r) / x_norm))
            rmse["Random"].append(float(np.mean(rand_errs)))

        results[label] = {"r": r, "Ks": Ks, "rmse": rmse, "cum": cum, "n_eig": n_eig}

    # ---- 5. Plot two graphs side by side ----
    fig, axes = plt.subplots(2, 2, figsize=(7.2, 5.4), constrained_layout=True)

    palette = {"Random": OKABE_ITO[5], "E-optimal": OKABE_ITO[0], "D-optimal": OKABE_ITO[1]}
    for col, label in enumerate(["distance", "correlation"]):
        res = results[label]
        ax = axes[0, col]
        ax.plot(np.arange(1, res["n_eig"] + 1), res["cum"], color=OKABE_ITO[0], lw=1.4)
        ax.axhline(0.90, color="k", lw=0.5, ls=":")
        ax.axvline(res["r"], color="k", lw=0.5, ls=":")
        ax.text(res["r"], 0.5, f" r = {res['r']}", fontsize=6)
        ax.set_xlabel("Eigenvalue index")
        ax.set_ylabel("Cumulative spectral energy")
        ax.set_title(f"a{col + 1} · {label.capitalize()} graph")
        ax.set_ylim(0, 1.05)

        ax = axes[1, col]
        for name, errs in res["rmse"].items():
            ax.semilogy(res["Ks"], errs, "-o", color=palette[name], lw=1.2, ms=3, label=name)
        ax.axvline(res["r"], color="k", lw=0.5, ls=":")
        ax.set_xlabel("Number of selected stations $K$")
        ax.set_ylabel("Relative reconstruction RMSE")
        ax.set_title(f"b{col + 1} · {label.capitalize()} graph (N = {N})")
        ax.legend(loc="upper right", fontsize=6)

    out_pdf = OUT_DIR / "epa_real_theorem1.pdf"
    out_png = OUT_DIR / "epa_real_theorem1.png"
    fig.savefig(out_pdf)
    fig.savefig(out_png, dpi=300)
    print(f"\nSaved: {out_pdf}")
    print(f"Saved: {out_png}")

    for label in results:
        print(f"\n=== Reconstruction RMSE ({label} graph, r = {results[label]['r']}) ===")
        table = pd.DataFrame(results[label]["rmse"], index=results[label]["Ks"])
        table.index.name = "K"
        print(table.to_string(float_format=lambda v: f"{v:.4f}" if pd.notna(v) else "    n/a"))


if __name__ == "__main__":
    main()
