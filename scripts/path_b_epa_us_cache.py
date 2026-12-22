"""Cache EPA all-US 2024 PM2.5 5-layer Laplacians for Path B large-N validation.

Per 立项书 §10.4 line 454, EPA AQS aggregates ~4,000 PM2.5 monitors
nationwide (historical), of which ~2,000-2,200 actively report in 2024 across
parameter codes 88101 (FRM/FEM regulatory) and 88502 (non-regulatory).

This script applies "path A + path B" filters (decided 2026-04-27 with the PI):
  path A : relax row-completeness threshold from 70% to 50% (more sites pass)
  path B : merge 88101 + 88502 into one signal per site
            - if a site has both, prefer the FRM 88101 (more validated)
            - else use the 88502 series

Reads:  data/epa/us_pm25_2024_daily.pkl   (raw API response from epa_fetch_us_2024.py)
Writes: data/path_b_cache/epa_us_2024_N{N}.pkl  with the same key layout as
        the existing CA pickle (used by path_b_layer_subset.py without changes).

Target N ≥ 2000 to clear the Nat Commun-grade "large-N" floor set by the PI.
"""

from __future__ import annotations

import pickle
import time
from pathlib import Path

import numpy as np
import pandas as pd

from sensingcompress.graphs import (
    correlation_pearson,
    granger_causality,
    mutual_information,
    physical_distance_knn,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
EPA_DIR   = REPO_ROOT / "data" / "epa"
RAW_PKL   = EPA_DIR / "us_pm25_2024_daily_v2.pkl"   # _v2 = StringDtype-cleaned
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

COMPLETENESS_THRESH = 0.50    # path A: relaxed from 0.70
KNN_K               = 8
SIGMA_KM            = 50.0    # same as CA cache; appropriate for continental US
MAX_LAG_GRANGER     = 3
ALPHA_GRANGER       = 0.05


def filter_and_aggregate(raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apply EPA AQS quality filters and aggregate to (T=days, N=sites).

    Returns (pm_pivot, coords) where pm_pivot is daily PM2.5 (μg/m³) indexed
    by date and columned by skey, and coords is a (N, 2) lat/lon table.
    """
    # 1) ensure skey column (state-county-site composite ID); some API responses lack it
    if "skey" not in raw.columns:
        raw = raw.assign(skey=(
            raw["state_code"].astype(str).str.zfill(2)
            + "-" + raw["county_code"].astype(str).str.zfill(3)
            + "-" + raw["site_number"].astype(str).str.zfill(4)
        ))

    # 2) Quality filter — broadened from CA pipeline:
    #    - include any daily-equivalent sample_duration (24-HR BLK AVG, 24 HOUR, 1 HOUR)
    #    - keep ALL events (even wildfire / fireworks): for compressibility analysis,
    #      extreme-event signals are real and informative; dropping them biases the
    #      spectral characterization. Regulatory analysis would drop these.
    #    - keep validity_indicator == "Y" (drop "N" = invalidated)
    raw["date_local"] = pd.to_datetime(raw["date_local"])
    daily_durations = ("24-HR BLK AVG", "24 HOUR", "1 HOUR")
    quality = raw[
        raw["sample_duration"].isin(daily_durations)
        & (raw["validity_indicator"] == "Y")
    ].copy()
    print(f"  after quality filter (sample_duration ∈ {daily_durations}, Y validity, all events): {len(quality):,} rows")

    # 3) path B: prefer 88101 over 88502 when both available at a site
    #    aggregate to daily mean per (site, date, parameter)
    daily = quality.groupby(
        ["skey", "date_local", "parameter_code"], as_index=False
    ).agg(
        pm25=("arithmetic_mean", "mean"),
        latitude=("latitude", "first"),
        longitude=("longitude", "first"),
    )
    # for each (site, date), pick the FRM (88101) row if exists, else the NRT (88502)
    daily = daily.sort_values(["skey", "date_local", "parameter_code"])
    daily = daily.drop_duplicates(["skey", "date_local"], keep="first")
    print(f"  after path-B param dedup (88101>88502): {len(daily):,} (site, date) rows")

    # 4) pivot to (T, N) and apply path A 50% completeness
    pm = daily.pivot(index="date_local", columns="skey", values="pm25").sort_index()
    coverage = pm.notna().mean(axis=0)
    keep = coverage[coverage >= COMPLETENESS_THRESH].index
    pm = pm[keep]
    print(f"  after >=50% completeness filter: {pm.shape[1]} sites kept "
          f"(from {coverage.shape[0]}; coverage 5/95 percentiles "
          f"{coverage.quantile(0.05):.0%} / {coverage.quantile(0.95):.0%})")

    # 5) interp / bfill / ffill remaining gaps
    pm = pm.interpolate(axis=0, limit_direction="both").bfill().ffill()

    # 6) coords table for kept sites (one row per skey)
    coords = (
        daily.drop_duplicates("skey").set_index("skey")[["latitude", "longitude"]]
        .loc[pm.columns]
    )
    return pm, coords


def main() -> None:
    if not RAW_PKL.exists():
        raise SystemExit(f"raw pickle not found: {RAW_PKL}\nrun scripts/epa_fetch_us_2024.py first")

    print(f"=== caching EPA all-US 2024 PM2.5 (path B large-N) ===")
    t0 = time.time()
    raw = pd.read_pickle(RAW_PKL)
    print(f"  raw rows: {len(raw):,}; columns: {len(raw.columns)}")
    print(f"  states present: {raw['state_code'].nunique() if 'state_code' in raw.columns else '?'}")
    print(f"  parameter codes: {sorted(raw['parameter_code'].dropna().unique().tolist())}")

    pm, coords = filter_and_aggregate(raw)
    X = pm.to_numpy(dtype=np.float64)
    X = X - X.mean(axis=0, keepdims=True)
    dates = pd.DatetimeIndex(pm.index)
    N = X.shape[1]
    print(f"  X: {X.shape}  (T={X.shape[0]}, N={N})")
    print(f"  prep done ({time.time()-t0:.1f}s)")

    print(f"  building 5 layers ...")
    t1 = time.time()
    W_dist = physical_distance_knn(
        coords["latitude"].to_numpy(), coords["longitude"].to_numpy(),
        k=KNN_K, sigma_km=SIGMA_KM,
    )
    W_corr = correlation_pearson(X, k=KNN_K)
    print(f"    dist + corr ({time.time()-t1:.1f}s)")
    W_mi = mutual_information(X, k_neighbors=5, k=KNN_K)
    print(f"    + MI ({time.time()-t1:.1f}s; this is the expensive layer)")
    Wg_dir = granger_causality(X, max_lag=MAX_LAG_GRANGER, alpha=ALPHA_GRANGER)
    W_gran = Wg_dir.maximum(Wg_dir.T)
    print(f"    + Granger ({time.time()-t1:.1f}s)")

    # Layer 5: 12 monthly slices
    W_layer5 = []
    for m in range(1, 13):
        mask = dates.month == m
        if mask.sum() < 14:
            continue
        chunk = X[mask]
        W_layer5.append(correlation_pearson(chunk, k=KNN_K))
    print(f"    + Layer 5 ({len(W_layer5)} monthly slices, {time.time()-t1:.1f}s)")

    cache = {
        "X": X,
        "coords": coords,
        "dates": dates,
        "W_road": None,                     # EPA has no road topology
        "W_dist": W_dist,
        "W_corr": W_corr,
        "W_mi": W_mi,
        "W_gran": W_gran,
        "W_layer5": W_layer5,
        "meta": {
            "system": "epa",
            "scope": "us_all_states",
            "year": 2024,
            "params_merged": ["88101", "88502"],
            "completeness_thresh": COMPLETENESS_THRESH,
            "N": N,
            "T": X.shape[0],
        },
    }
    out = CACHE_DIR / f"epa_us_2024_N{N}.pkl"
    with open(out, "wb") as f:
        pickle.dump(cache, f)
    print(f"  cached: {out} ({out.stat().st_size/1024/1024:.1f} MB)")
    print(f"  total wall time: {(time.time()-t0)/60:.1f} min")


if __name__ == "__main__":
    main()
