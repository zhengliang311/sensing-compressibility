"""Cache PeMS D4 ALL mainline (L1) — drop-in replacement for L0 (US-101 only).

L0 = US-101 only         N=673    (existing in pems_fwy101_N673.pkl)
L1 = D4 all mainline     N≈2291   (this script — no Fwy filter)
L2 = D4+D5+D6+D7         N≈10k    (future, requires more downloads)
L3 = full California     N≈13k    (future)

Same 5-layer pipeline as L0 (path_b_layer_cache.py cache_pems function),
SAME 7-day window 2026-04-13 to 2026-04-19, SAME hyperparameters
(k=8, sigma_pm=1.0 along-freeway, sigma_km=2.0 Haversine, MI k_neighbors=5,
Granger max_lag=3 alpha=0.05, 7 daily Layer-5 slices). The only delta from
L0 is NOT filtering to Fwy=101 — we keep all 30 D4 freeways.

After our standard 70% non-NaN completeness filter the active N ranges
between ~1700 and ~2000 depending on the week's data quality.
"""

from __future__ import annotations

import pickle
import time
from pathlib import Path

import numpy as np
import pandas as pd

from sensingcompress.data.loaders import (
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
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)


def main() -> None:
    print("=== caching PeMS D4 ALL mainline (L1) — same pipeline as L0 ===",
          flush=True)
    t0 = time.time()
    meta = load_pems_metadata(PEMS_DIR / "d04_text_meta_2026_04_08.txt")
    ml = pems_mainline_stations(meta)
    print(f"  D4 mainline stations: {len(ml)}  "
          f"({ml['Fwy'].nunique()} freeways)", flush=True)

    daily_files = sorted(PEMS_DIR.glob("d04_text_station_5min_2026_04_*.txt.gz"))
    print(f"  daily files: {len(daily_files)}  ({daily_files[0].name} ... {daily_files[-1].name})",
          flush=True)

    # Pull ALL mainline stations for the 7-day window
    pm = load_pems_5min_range(
        [str(p) for p in daily_files],
        metric="total_flow",
        station_filter=[int(s) for s in ml.index.astype("Int64").dropna().tolist()],
    )
    print(f"  raw matrix: {pm.shape}", flush=True)

    # Same 70% completeness filter as L0
    pm = pm.dropna(axis=1, thresh=int(0.7 * pm.shape[0]))
    pm = pm.interpolate(axis=0, limit_direction="both").bfill().ffill()
    print(f"  after >=70% completeness + interpolate: {pm.shape}", flush=True)

    coords = ml.loc[pm.columns, ["Latitude", "Longitude", "Fwy", "Dir", "Abs_PM"]].copy()
    coords["Latitude"]  = coords["Latitude"].astype(float)
    coords["Longitude"] = coords["Longitude"].astype(float)
    coords["Abs_PM"]    = coords["Abs_PM"].astype(float)
    coords["Fwy"]       = coords["Fwy"].astype("Int64").astype(int)
    coords["Dir"]       = coords["Dir"].astype(str)
    X = np.log1p(pm.to_numpy(dtype=np.float64))
    X = X - X.mean(axis=0, keepdims=True)
    dates = pd.DatetimeIndex(pm.index)
    print(f"  X: {X.shape}  T={X.shape[0]}, N={X.shape[1]}", flush=True)
    print(f"  prep ({time.time()-t0:.1f}s)", flush=True)

    # Layer 1: along-freeway K-NN (road topology)
    print("  building Layer 1 (freeway K-NN by Abs_PM) ...", flush=True)
    t1 = time.time()
    W_road = freeway_topology(
        coords["Fwy"].to_numpy(), coords["Dir"].to_numpy(),
        coords["Abs_PM"].to_numpy(), k=8, sigma_pm=1.0,
    )
    # Layer 1b: Haversine fallback
    W_dist = physical_distance_knn(
        coords["Latitude"].to_numpy(), coords["Longitude"].to_numpy(),
        k=8, sigma_km=2.0,
    )
    print(f"    L1 road + L1b dist ({time.time()-t1:.1f}s)", flush=True)

    print("  Layer 2 Pearson ...", flush=True)
    t2 = time.time()
    W_corr = correlation_pearson(X, k=8)
    print(f"    Pearson ({time.time()-t2:.1f}s)", flush=True)

    print("  Layer 3 MI (sklearn KSG, the long step) ...", flush=True)
    t3 = time.time()
    W_mi = mutual_information(X, k_neighbors=5, k=8)
    print(f"    MI ({time.time()-t3:.1f}s)", flush=True)

    print("  Layer 4 Granger ...", flush=True)
    t4 = time.time()
    Wg_dir = granger_causality(X, max_lag=3, alpha=0.05)
    W_gran = Wg_dir.maximum(Wg_dir.T)
    print(f"    Granger ({time.time()-t4:.1f}s)", flush=True)

    # Layer 5: 7 daily Pearson snapshots (same as L0)
    print("  Layer 5 (7 daily Pearson snapshots) ...", flush=True)
    by_day = pd.Series(dates.date).reset_index(drop=True)
    days = sorted(by_day.unique())
    W_layer5 = []
    for d in days:
        chunk = X[(by_day == d).to_numpy()]
        if chunk.shape[0] < 50:
            continue
        W_layer5.append(correlation_pearson(chunk, k=8))
    print(f"    L5 ({len(W_layer5)} daily slices)", flush=True)

    cache = {
        "X": X,
        "coords": coords,
        "dates": dates,
        "W_road":  W_road,
        "W_dist":  W_dist,
        "W_corr":  W_corr,
        "W_mi":    W_mi,
        "W_gran":  W_gran,
        "W_layer5": W_layer5,
        "meta": {
            "system":  "pems",
            "scope":   "d4_all_mainline_L1",
            "N":       X.shape[1],
            "T":       X.shape[0],
            "level":   "L1",
            "fwys":    int(coords.Fwy.nunique()),
        },
    }
    out = CACHE_DIR / f"pems_d4_L1_N{X.shape[1]}.pkl"
    with open(out, "wb") as f:
        pickle.dump(cache, f)
    print(f"  cached: {out}  ({out.stat().st_size/1024/1024:.1f} MB)", flush=True)
    print(f"  total wall time: {(time.time()-t0)/60:.1f} min", flush=True)


if __name__ == "__main__":
    main()
