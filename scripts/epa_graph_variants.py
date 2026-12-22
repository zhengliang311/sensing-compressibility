"""Compare 5 graph constructions on EPA CA 2024 PM2.5 data.

Q: Is PM2.5 genuinely high-bandwidth on California, or is it a graph-design issue?
This script tries 5 graph variants and reports r/N (90% energy bandwidth).

Variants:
  A. Distance K-NN (K=8) ............ physical neighbours, Gaussian weights
  B. Correlation K-NN (K=8) ......... top-8 most-correlated neighbours
  C. Correlation K-NN (K=20) ........ denser, more long-range edges
  D. Threshold correlation .......... all pairs with Pearson r >= 0.5
  E. Mutual distance K-NN ........... only edges where i in NN(j) AND j in NN(i)
  F. Distance x correlation ......... K=8 distance neighbours weighted by Pearson

Reports:
  - r at the 90% energy threshold (lower = more compressible)
  - reconstruction RMSE (averaged over 30 random snapshots) at K = r, 1.5r, 2r
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.neighbors import BallTree

from sensingcompress.selectors.gsp import e_optimal_selection
from sensingcompress.theory.gsp import (
    bandlimited_reconstruct,
    graph_laplacian,
    laplacian_spectrum,
)
from sensingcompress.viz.style import OKABE_ITO, set_nature_style

REPO_ROOT = Path(__file__).resolve().parents[1]
CACHE = REPO_ROOT / "data" / "epa" / "ca_pm25_2024_daily.pkl"
OUT_DIR = REPO_ROOT / "figures" / "epa_graph_variants"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def load_signal_matrix() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    df = pd.read_pickle(CACHE)
    df = df[
        (df["sample_duration"] == "24-HR BLK AVG")
        & (df["event_type"] == "No Events")
        & (df["validity_indicator"] == "Y")
    ]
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


def graph_distance_knn(lat, lon, k: int = 8, sigma_km: float = 50.0) -> np.ndarray:
    rad = np.column_stack([np.deg2rad(lat), np.deg2rad(lon)])
    tree = BallTree(rad, metric="haversine")
    dist_rad, idx = tree.query(rad, k=k + 1)
    dist_km = dist_rad[:, 1:] * 6371.0
    nbr = idx[:, 1:]
    N = len(lat)
    W = np.zeros((N, N))
    for i in range(N):
        for jp, j in enumerate(nbr[i]):
            w = float(np.exp(-(dist_km[i, jp] ** 2) / (2 * sigma_km ** 2)))
            W[i, j] = max(W[i, j], w)
    return np.maximum(W, W.T)


def graph_corr_knn(C: np.ndarray, k: int = 8) -> np.ndarray:
    np.fill_diagonal(C, 0.0)
    N = C.shape[0]
    W = np.zeros((N, N))
    for i in range(N):
        order = np.argsort(C[i])[::-1][:k]
        for j in order:
            w = max(0.0, float(C[i, j]))
            W[i, j] = max(W[i, j], w)
    return np.maximum(W, W.T)


def graph_corr_threshold(C: np.ndarray, threshold: float = 0.5) -> np.ndarray:
    np.fill_diagonal(C, 0.0)
    W = np.where(C >= threshold, C, 0.0)
    return np.maximum(W, W.T)


def graph_mutual_distance_knn(lat, lon, k: int = 8, sigma_km: float = 50.0) -> np.ndarray:
    """Symmetric mutual K-NN: keep edge i-j only if both directions have it."""
    rad = np.column_stack([np.deg2rad(lat), np.deg2rad(lon)])
    tree = BallTree(rad, metric="haversine")
    dist_rad, idx = tree.query(rad, k=k + 1)
    dist_km = dist_rad[:, 1:] * 6371.0
    nbr = idx[:, 1:]
    N = len(lat)
    fwd = np.zeros((N, N), dtype=bool)
    for i in range(N):
        for j in nbr[i]:
            fwd[i, j] = True
    mutual = fwd & fwd.T
    W = np.zeros((N, N))
    for i in range(N):
        for jp, j in enumerate(nbr[i]):
            if mutual[i, j]:
                w = float(np.exp(-(dist_km[i, jp] ** 2) / (2 * sigma_km ** 2)))
                W[i, j] = max(W[i, j], w)
    return np.maximum(W, W.T)


def graph_distance_corr(lat, lon, C: np.ndarray, k: int = 8, sigma_km: float = 50.0) -> np.ndarray:
    """Distance K-NN topology, edge weight = Gaussian(distance) * max(0, corr)."""
    rad = np.column_stack([np.deg2rad(lat), np.deg2rad(lon)])
    tree = BallTree(rad, metric="haversine")
    dist_rad, idx = tree.query(rad, k=k + 1)
    dist_km = dist_rad[:, 1:] * 6371.0
    nbr = idx[:, 1:]
    N = len(lat)
    W = np.zeros((N, N))
    for i in range(N):
        for jp, j in enumerate(nbr[i]):
            wd = float(np.exp(-(dist_km[i, jp] ** 2) / (2 * sigma_km ** 2)))
            wc = max(0.0, float(C[i, j]))
            W[i, j] = max(W[i, j], wd * wc)
    return np.maximum(W, W.T)


def evaluate(W: np.ndarray, X: np.ndarray, rng: np.random.Generator,
             n_snapshots: int = 30) -> dict:
    L = graph_laplacian(W, normalized=True)
    evals, U = laplacian_spectrum(L, k=None)
    coeffs = U.T @ X.T
    energy = (coeffs ** 2).sum(axis=1)
    cum = np.cumsum(energy) / energy.sum()
    r_90 = max(int(np.searchsorted(cum, 0.90) + 1), 5)
    r_99 = max(int(np.searchsorted(cum, 0.99) + 1), 5)
    N = X.shape[1]
    U_r = U[:, :r_90]

    snapshot_idx = rng.choice(X.shape[0], size=n_snapshots, replace=False)
    rmse_at_K: dict[int, list[float]] = {}
    for mult in (1.0, 1.5, 2.0):
        K = min(N - 1, int(round(r_90 * mult)))
        if K < r_90:
            continue
        S_e = e_optimal_selection(U_r, K)
        errs = []
        for ti in snapshot_idx:
            x = X[ti]
            x_hat = bandlimited_reconstruct(x[S_e], S_e, U_r)
            denom = np.linalg.norm(x)
            if denom > 0:
                errs.append(float(np.linalg.norm(x - x_hat) / denom))
        rmse_at_K[K] = errs

    return {
        "r_90": r_90,
        "r_99": r_99,
        "N": N,
        "compression_90": (N - r_90) / N,
        "rmse_at_K": {k: float(np.mean(v)) for k, v in rmse_at_K.items()},
        "avg_degree": float((W > 0).sum(axis=1).mean()),
        "evals": evals,
        "cum": cum,
    }


def main() -> None:
    set_nature_style()
    rng = np.random.default_rng(0)

    X, lat, lon = load_signal_matrix()
    N = X.shape[1]
    T = X.shape[0]
    print(f"Loaded: T={T} days, N={N} stations\n")

    C = np.corrcoef(X.T)

    variants: list[tuple[str, np.ndarray]] = [
        ("A. Distance K=8",          graph_distance_knn(lat, lon, k=8)),
        ("B. Correlation K=8",       graph_corr_knn(C.copy(), k=8)),
        ("C. Correlation K=20",      graph_corr_knn(C.copy(), k=20)),
        ("D. Threshold corr>=0.5",   graph_corr_threshold(C.copy(), threshold=0.5)),
        ("E. Mutual distance K=8",   graph_mutual_distance_knn(lat, lon, k=8)),
        ("F. Distance x corr K=8",   graph_distance_corr(lat, lon, C.copy(), k=8)),
    ]

    rows = []
    spectra = {}
    for label, W in variants:
        res = evaluate(W, X, rng)
        spectra[label] = res
        row = {
            "graph": label,
            "avg_deg": f"{res['avg_degree']:.2f}",
            "r_90 / N": f"{res['r_90']} / {res['N']}",
            "compression": f"{res['compression_90']:.0%}",
            "r_99 / N": f"{res['r_99']} / {res['N']}",
        }
        for k, v in res["rmse_at_K"].items():
            row[f"RMSE @ K={k}"] = f"{v:.3f}"
        rows.append(row)

    df_summary = pd.DataFrame(rows)
    print(df_summary.to_string(index=False))

    fig, ax = plt.subplots(figsize=(7.2, 4.0), constrained_layout=True)
    palette = OKABE_ITO + ["#999999"]
    for (label, _), color in zip(variants, palette, strict=False):
        cum = spectra[label]["cum"]
        ax.plot(np.arange(1, len(cum) + 1) / N, cum, color=color, lw=1.4, label=label)
    ax.axhline(0.90, color="k", lw=0.5, ls=":")
    ax.set_xlabel("Eigenvalue index / N (relative bandwidth)")
    ax.set_ylabel("Cumulative spectral energy")
    ax.set_title(f"CA PM$_{{2.5}}$ 2024 (T={T} days, N={N} sites): bandwidth across graph variants")
    ax.set_ylim(0, 1.05)
    ax.legend(loc="lower right", fontsize=6)
    fig.savefig(OUT_DIR / "epa_graph_variants.pdf")
    fig.savefig(OUT_DIR / "epa_graph_variants.png", dpi=300)
    print(f"\nSaved: {OUT_DIR / 'epa_graph_variants.pdf'}")


if __name__ == "__main__":
    main()
