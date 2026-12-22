"""Path B foundation: build + cache per-layer Laplacians for fast experiments.

The slow part of every multilayer experiment is computing MI / Granger /
temporal-Pearson layers. They depend ONLY on (X, station list, hyperparams)
and are stable across the parameter sweeps Path B explores (ω, layer subset,
N=300 vs N=673). Caching them once turns every downstream experiment into
"load + assemble super-Laplacian + eigendecompose", a sub-30-second loop.

Cache contents (one HDF5-equivalent pickle per system × N):
  X            (T, N) signal matrix (already mean-centered, log1p where applied)
  coords       station metadata DataFrame (lat, lon, fwy, dir, abs_pm, ...)
  W_road       freeway road topology (PeMS) or None
  W_dist       Haversine K-NN distance graph
  W_corr       Pearson correlation graph
  W_mi         mutual information graph
  W_gran       Granger causality graph (symmetrized for Laplacian use)
  W_layer5     list of N x N temporal slices (daily for PeMS, monthly for EPA)
  meta         {'system': str, 'N': int, 'T': int, 'epsilon_grid': tuple}

Run via:
    uv run python scripts/path_b_layer_cache.py --system pems --n-target 300
    uv run python scripts/path_b_layer_cache.py --system pems --n-target 673
    uv run python scripts/path_b_layer_cache.py --system epa
"""

from __future__ import annotations

import argparse
import pickle
import time
from pathlib import Path

import numpy as np
import pandas as pd

from sensingcompress.data.loaders import (
    EPAAQSLoader,  # noqa: F401 (kept for symmetry)
    load_pems_5min_range,
    load_pems_metadata,
    pems_mainline_stations,
)
from sensingcompress.graphs import (
    correlation_pearson,
    freeway_topology,
    granger_causality,
    mutual_information,
    physical_distance_knn,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PEMS_DIR  = REPO_ROOT / "data" / "pems"
EPA_DIR   = REPO_ROOT / "data" / "epa"
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)


def cache_pems(n_target: int) -> Path:
    print(f"\n=== caching PeMS Fwy 101 N={n_target} ===")
    t0 = time.time()
    meta = load_pems_metadata(PEMS_DIR / "d04_text_meta_2026_04_08.txt")
    ml = pems_mainline_stations(meta)
    sub = ml[ml["Fwy"] == 101]
    if n_target is not None and len(sub) > n_target:
        sub_sorted = sub.sort_values("Abs_PM")
        step = len(sub_sorted) / n_target
        idx = np.round(np.arange(n_target) * step).astype(int)
        sub = sub_sorted.iloc[idx]
    print(f"  N = {len(sub)} mainline stations on US-101")

    daily_files = sorted(PEMS_DIR.glob("d04_text_station_5min_2026_04_*.txt.gz"))
    pm = load_pems_5min_range(
        [str(p) for p in daily_files], metric="total_flow",
        station_filter=[int(s) for s in sub.index.astype("Int64").dropna().tolist()],
    )
    pm = pm.dropna(axis=1, thresh=int(0.7 * pm.shape[0]))
    pm = pm.interpolate(axis=0, limit_direction="both").bfill().ffill()
    coords = sub.loc[pm.columns, ["Latitude", "Longitude", "Fwy", "Dir", "Abs_PM"]].copy()
    coords["Latitude"]  = coords["Latitude"].astype(float)
    coords["Longitude"] = coords["Longitude"].astype(float)
    coords["Abs_PM"]    = coords["Abs_PM"].astype(float)
    coords["Fwy"]       = coords["Fwy"].astype("Int64").astype(int)
    coords["Dir"]       = coords["Dir"].astype(str)
    X = np.log1p(pm.to_numpy(dtype=np.float64))
    X = X - X.mean(axis=0, keepdims=True)
    dates = pd.DatetimeIndex(pm.index)
    print(f"  loaded ({time.time()-t0:.1f}s); X shape {X.shape}")

    print("  building layers ...")
    t1 = time.time()
    W_road = freeway_topology(
        coords["Fwy"].to_numpy(), coords["Dir"].to_numpy(),
        coords["Abs_PM"].to_numpy(), k=4, sigma_pm=1.0,
    )
    W_dist = physical_distance_knn(
        coords["Latitude"].to_numpy(), coords["Longitude"].to_numpy(),
        k=8, sigma_km=2.0,
    )
    W_corr = correlation_pearson(X, k=8)
    print(f"    road + dist + corr ({time.time()-t1:.1f}s)")
    W_mi = mutual_information(X, k_neighbors=5, k=8)
    print(f"    + MI ({time.time()-t1:.1f}s)")
    Wg_dir = granger_causality(X, max_lag=3, alpha=0.05)
    W_gran = Wg_dir.maximum(Wg_dir.T)
    print(f"    + Granger ({time.time()-t1:.1f}s)")

    # Layer 5: 7 daily Pearson snapshots
    by_day = pd.Series(dates.date).reset_index(drop=True)
    days = sorted(by_day.unique())
    W_layer5 = []
    for d in days:
        chunk = X[(by_day == d).to_numpy()]
        if chunk.shape[0] < 50:
            continue
        W_layer5.append(correlation_pearson(chunk, k=8))
    print(f"    + Layer 5 ({len(W_layer5)} daily slices, {time.time()-t1:.1f}s)")

    cache = {
        "X": X, "coords": coords, "dates": dates,
        "W_road": W_road, "W_dist": W_dist,
        "W_corr": W_corr, "W_mi": W_mi, "W_gran": W_gran,
        "W_layer5": W_layer5,
        "meta": {"system": "pems", "N": X.shape[1], "T": X.shape[0]},
    }
    out = CACHE_DIR / f"pems_fwy101_N{X.shape[1]}.pkl"
    with open(out, "wb") as f:
        pickle.dump(cache, f)
    print(f"  cached: {out} ({out.stat().st_size/1024/1024:.1f} MB)")
    print(f"  total wall time: {time.time()-t0:.1f}s")
    return out


def cache_epa() -> Path:
    print(f"\n=== caching EPA CA 2024 PM2.5 ===")
    t0 = time.time()
    df = pd.read_pickle(EPA_DIR / "ca_pm25_2024_daily.pkl")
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
        df.drop_duplicates("skey").set_index("skey")[["latitude", "longitude"]]
        .loc[pm.columns]
    )
    keep = pm.notna().mean(axis=0)
    keep = keep[keep >= 0.7].index
    pm = pm[keep].interpolate(axis=0, limit_direction="both").bfill().ffill()
    coords = coords.loc[keep]
    X = pm.to_numpy(dtype=np.float64)
    X = X - X.mean(axis=0, keepdims=True)
    dates = pd.DatetimeIndex(pm.index)
    print(f"  loaded ({time.time()-t0:.1f}s); X shape {X.shape}")

    print("  building layers ...")
    t1 = time.time()
    W_dist = physical_distance_knn(
        coords["latitude"].to_numpy(), coords["longitude"].to_numpy(),
        k=8, sigma_km=50.0,
    )
    W_corr = correlation_pearson(X, k=8)
    print(f"    dist + corr ({time.time()-t1:.1f}s)")
    W_mi = mutual_information(X, k_neighbors=5, k=8)
    print(f"    + MI ({time.time()-t1:.1f}s)")
    Wg_dir = granger_causality(X, max_lag=3, alpha=0.05)
    W_gran = Wg_dir.maximum(Wg_dir.T)
    print(f"    + Granger ({time.time()-t1:.1f}s)")

    # Layer 5: 12 monthly Pearson snapshots
    W_layer5 = []
    for m in range(1, 13):
        mask = dates.month == m
        if mask.sum() < 14:
            continue
        chunk = X[mask]
        W_layer5.append(correlation_pearson(chunk, k=8))
    print(f"    + Layer 5 ({len(W_layer5)} monthly slices, {time.time()-t1:.1f}s)")

    cache = {
        "X": X, "coords": coords, "dates": dates,
        "W_road": None, "W_dist": W_dist,
        "W_corr": W_corr, "W_mi": W_mi, "W_gran": W_gran,
        "W_layer5": W_layer5,
        "meta": {"system": "epa", "N": X.shape[1], "T": X.shape[0]},
    }
    out = CACHE_DIR / f"epa_ca_2024_N{X.shape[1]}.pkl"
    with open(out, "wb") as f:
        pickle.dump(cache, f)
    print(f"  cached: {out} ({out.stat().st_size/1024/1024:.1f} MB)")
    print(f"  total wall time: {time.time()-t0:.1f}s")
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--system", choices=["pems", "epa", "both"], default="both")
    parser.add_argument("--n-target", type=int, default=300,
                        help="PeMS subsample size (None = full); ignored for EPA")
    args = parser.parse_args()

    if args.system in ("pems", "both"):
        cache_pems(n_target=args.n_target)
    if args.system in ("epa", "both"):
        cache_epa()


if __name__ == "__main__":
    main()
