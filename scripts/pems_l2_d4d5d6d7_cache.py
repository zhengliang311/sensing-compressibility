"""Cache PeMS L2 — D4 + D5 + D6 + D7 mainline (West-coast corridor).

Drop-in extension of the L1 (D4 mainline N≈2,291) pipeline:

  L0 = US-101 mainline (D4 fwy=101)             N=673
  L1 = D4 all mainline                          N≈2,291
  L2 = D4 + D5 + D6 + D7 mainline (this script) N≈5,297
  L3 = full California 12 districts             N≈15k    (future)

Same 5-layer pipeline as L1 (pems_d4_l1_cache.py), SAME 7-day window
2026-04-13..19, SAME hyperparameters (k=8, sigma_pm=1.0 along-freeway,
sigma_km=2.0 Haversine, MI k_neighbors=5, Granger max_lag=3 alpha=0.05,
7 daily Layer-5 slices). Only delta from L1: load 4 districts of metadata
+ 28 daily files (7 days × 4 districts), concatenate ML stations, then
proceed identically.

Caltrans Abs_PM is monotonic per (Fwy, Dir) along the entire route, so a
single (Fwy, Dir) chain spans the full corridor across district boundaries.
Station IDs are unique across districts (D4=4xxxxx, D5=5xxxxx, etc.).

Compute estimates on the server (BELOW_NORMAL priority, ~16 cores):
  Layer 1 along-freeway K-NN  : ~5 min
  Layer 1b Haversine fallback : ~3 min
  Layer 2 Pearson             : ~2 min
  Layer 3 MI (sklearn KSG)    : ~25-50 hr  (the long step at N≈5k)
  Layer 4 Granger fast OLS    : ~30-60 min
  Layer 5 7 daily Pearson slices : ~15 min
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

DISTRICTS = ("d04", "d05", "d06", "d07")
META_FILES = {
    "d04": "d04_text_meta_2026_04_08.txt",
    "d05": "d05_text_meta_2026_03_27.txt",
    "d06": "d06_text_meta_2024_10_30.txt",
    "d07": "d07_text_meta_2023_12_22.txt",
}


def _district_mainline(district: str) -> pd.DataFrame:
    meta_path = PEMS_DIR / META_FILES[district]
    meta = load_pems_metadata(meta_path)
    ml = pems_mainline_stations(meta)
    print(f"  {district} mainline: {len(ml):>5d} stations  "
          f"({ml['Fwy'].nunique()} freeways) "
          f"[meta={meta_path.name}]", flush=True)
    return ml


def _district_daily_files(district: str) -> list[Path]:
    pattern = f"{district}_text_station_5min_2026_04_*.txt.gz"
    return sorted(PEMS_DIR.glob(pattern))


def main() -> None:
    print("=== caching PeMS L2 (D4+D5+D6+D7 mainline) — same pipeline as L1 ===",
          flush=True)
    t0 = time.time()

    ml_parts = [_district_mainline(d) for d in DISTRICTS]
    ml = pd.concat(ml_parts, axis=0)
    print(f"\n  combined mainline N={len(ml)}  "
          f"({ml['Fwy'].nunique()} unique freeways across 4 districts)",
          flush=True)

    daily_files: list[Path] = []
    for d in DISTRICTS:
        files = _district_daily_files(d)
        print(f"  {d} daily files: {len(files)}", flush=True)
        daily_files.extend(files)
    print(f"  total daily files: {len(daily_files)}  "
          f"(7 days × 4 districts = 28 expected)", flush=True)
    if len(daily_files) != 28:
        raise SystemExit(f"expected 28 daily files (7 × 4 districts), "
                         f"found {len(daily_files)}")

    # Pull all mainline IDs across the corridor for the 7-day window
    pm = load_pems_5min_range(
        [str(p) for p in daily_files],
        metric="total_flow",
        station_filter=[int(s) for s in ml.index.astype("Int64").dropna().tolist()],
    )
    print(f"  raw matrix: {pm.shape}", flush=True)

    # Same 70% completeness filter as L0/L1
    pm = pm.dropna(axis=1, thresh=int(0.7 * pm.shape[0]))
    pm = pm.interpolate(axis=0, limit_direction="both").bfill().ffill()
    print(f"  after >=70% completeness + interpolate: {pm.shape}", flush=True)

    coords = ml.loc[pm.columns, ["Latitude", "Longitude", "Fwy", "Dir",
                                  "Abs_PM", "District"]].copy()
    coords["Latitude"]  = coords["Latitude"].astype(float)
    coords["Longitude"] = coords["Longitude"].astype(float)
    coords["Abs_PM"]    = coords["Abs_PM"].astype(float)
    coords["Fwy"]       = coords["Fwy"].astype("Int64").astype(int)
    coords["Dir"]       = coords["Dir"].astype(str)
    coords["District"]  = coords["District"].astype("Int64").astype(int)
    X = np.log1p(pm.to_numpy(dtype=np.float64))
    X = X - X.mean(axis=0, keepdims=True)
    dates = pd.DatetimeIndex(pm.index)
    print(f"  X: {X.shape}  T={X.shape[0]}, N={X.shape[1]}", flush=True)
    print(f"  per-district active N: "
          + ", ".join(f"D{d}={(coords.District==d).sum()}"
                      for d in [4, 5, 6, 7]),
          flush=True)
    print(f"  prep ({time.time()-t0:.1f}s)", flush=True)

    # Layer 1: along-freeway K-NN (road topology) — Caltrans Abs_PM is
    # monotonic per (Fwy, Dir) across all districts, so a single chain
    # spans the full corridor for routes like I-5, US-101.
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

    print("  Layer 3 MI (sklearn KSG, the long step at N=5k) ...", flush=True)
    t3 = time.time()
    W_mi = mutual_information(X, k_neighbors=5, k=8)
    print(f"    MI ({time.time()-t3:.1f}s)", flush=True)

    print("  Layer 4 Granger ...", flush=True)
    t4 = time.time()
    Wg_dir = granger_causality(X, max_lag=3, alpha=0.05)
    W_gran = Wg_dir.maximum(Wg_dir.T)
    print(f"    Granger ({time.time()-t4:.1f}s)", flush=True)

    # Layer 5: 7 daily Pearson snapshots (same as L0/L1)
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
            "scope":   "d4d5d6d7_mainline_L2",
            "N":       X.shape[1],
            "T":       X.shape[0],
            "level":   "L2",
            "fwys":    int(coords.Fwy.nunique()),
            "districts": [4, 5, 6, 7],
        },
    }
    out = CACHE_DIR / f"pems_l2_d4567_N{X.shape[1]}.pkl"
    with open(out, "wb") as f:
        pickle.dump(cache, f)
    print(f"  cached: {out}  ({out.stat().st_size/1024/1024:.1f} MB)", flush=True)
    print(f"  total wall time: {(time.time()-t0)/60:.1f} min", flush=True)


if __name__ == "__main__":
    main()
