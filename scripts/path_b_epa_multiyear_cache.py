"""Cache EPA multi-year (2018-2024) all-US PM2.5 5-layer Laplacians.

This is the M7 Path B extension. M6's single-year 2024 fetch hit a hard ceiling
of N=807 active sites. By stitching 7 years of daily data we can include
sites that were active in any subset of years, breaking the 1057 single-year
cap and targeting N ≥ 2000 for the Nat Commun-grade demonstration.

Construction strategy:
  * Read each yearly pickle in turn, apply path A+B quality + dedup filters,
    keep only the daily aggregated (skey, date, pm25, lat, lon) records.
    Free the year's raw DataFrame before reading the next (memory bounded).
  * Concatenate filtered records across years -> long-form (site, date, pm25)
  * Pivot to (T, N) where T spans full 2018-2024 (~2557 days), N is union
    of sites active in any year.
  * Multi-year completeness threshold (>=20% across full T) keeps sites
    that were active for 1.5+ years.
  * Interpolate gaps within continuous active periods (limit=30 days)
    and drop columns still containing NaN.
  * Build same 5-layer Laplacians as path_b_epa_us_cache.py (with 84
    monthly slices for Layer 5 instead of 12, given multi-year span).
"""

from __future__ import annotations

import gc
import pickle
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pandas.core.arrays.string_ as ps

from sensingcompress.graphs import (
    correlation_pearson,
    granger_causality,
    mutual_information,
    physical_distance_knn,
)

# Patch pandas StringDtype to permit reading the v2 pickles (they were
# written with 2.3.3 native StringDtype which has __setstate__ bug)
_orig = ps.StringDtype.__init__
def _patched_init(self, storage=None, *args, **kw):
    return _orig(self, storage)
ps.StringDtype.__init__ = _patched_init
ps.StringDtype.__reduce__ = lambda self: (ps.StringDtype, (getattr(self, "storage", None),))

REPO_ROOT = Path(__file__).resolve().parents[1]
EPA_DIR   = REPO_ROOT / "data" / "epa"
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

YEARS  = (2018, 2019, 2020, 2021, 2022, 2023, 2024)
COMPLETENESS_THRESH = 0.20    # ~512 days out of 2557 (1.5+ years active)
KNN_K               = 8
SIGMA_KM            = 50.0
MAX_LAG_GRANGER     = 3
ALPHA_GRANGER       = 0.05


def _filter_one_year(raw: pd.DataFrame) -> pd.DataFrame:
    """Apply path A+B per-year filters; return long-form (skey, date, pm25, lat, lon)."""
    if "skey" not in raw.columns:
        raw = raw.assign(skey=(
            raw["state_code"].astype(str).str.zfill(2)
            + "-" + raw["county_code"].astype(str).str.zfill(3)
            + "-" + raw["site_number"].astype(str).str.zfill(4)
        ))
    raw["date_local"] = pd.to_datetime(raw["date_local"])
    daily_durations = ("24-HR BLK AVG", "24 HOUR", "1 HOUR")
    quality = raw[
        raw["sample_duration"].isin(daily_durations)
        & (raw["validity_indicator"] == "Y")
    ]
    daily = quality.groupby(
        ["skey", "date_local", "parameter_code"], as_index=False
    ).agg(
        pm25=("arithmetic_mean", "mean"),
        latitude=("latitude", "first"),
        longitude=("longitude", "first"),
    )
    # path B: prefer 88101 over 88502 when both available
    daily = daily.sort_values(["skey", "date_local", "parameter_code"])
    daily = daily.drop_duplicates(["skey", "date_local"], keep="first")
    return daily[["skey", "date_local", "pm25", "latitude", "longitude"]]


def main() -> None:
    print(f"=== caching EPA multi-year all-US 2018-2024 PM2.5 ===")
    t0 = time.time()
    chunks: list[pd.DataFrame] = []
    for y in YEARS:
        pkl = EPA_DIR / f"us_pm25_{y}_daily_v2.pkl"
        if not pkl.exists():
            print(f"  WARNING: {pkl.name} missing, skipping", flush=True)
            continue
        t = time.time()
        raw = pd.read_pickle(pkl)
        n_raw = len(raw)
        filtered = _filter_one_year(raw)
        del raw
        gc.collect()
        n_sites_y = filtered["skey"].nunique()
        print(f"  {y}: {n_raw:>9,} raw  -> {len(filtered):>7,} (site,date) rows; "
              f"{n_sites_y:>5} sites ({time.time()-t:.1f}s)", flush=True)
        chunks.append(filtered)

    full = pd.concat(chunks, ignore_index=True)
    del chunks; gc.collect()
    print(f"  concatenated: {len(full):,} (site, date) rows, "
          f"{full['skey'].nunique()} unique sites, "
          f"{full['date_local'].nunique()} unique dates")

    pm = full.pivot_table(index="date_local", columns="skey",
                          values="pm25", aggfunc="mean").sort_index()
    print(f"  pivoted to {pm.shape}", flush=True)

    coverage = pm.notna().mean(axis=0)
    keep = coverage[coverage >= COMPLETENESS_THRESH].index
    pm = pm[keep]
    print(f"  after multi-year >={COMPLETENESS_THRESH:.0%} completeness: {pm.shape[1]} sites "
          f"(from {coverage.shape[0]}; coverage 5/95% = "
          f"{coverage.quantile(0.05):.0%} / {coverage.quantile(0.95):.0%})", flush=True)

    # Interpolate gaps up to 30 days; drop sites still having NaN after
    pm = pm.interpolate(axis=0, limit=30, limit_direction="both")
    n_before_nan = pm.shape[1]
    pm = pm.dropna(axis=1, how="any")
    print(f"  after gap-fill (30-day) + drop-residual-NaN: {pm.shape[1]} sites "
          f"(dropped {n_before_nan - pm.shape[1]})", flush=True)

    coords = (
        full.drop_duplicates("skey").set_index("skey")[["latitude", "longitude"]]
        .loc[pm.columns]
    )
    X = pm.to_numpy(dtype=np.float64)
    X = X - X.mean(axis=0, keepdims=True)
    dates = pd.DatetimeIndex(pm.index)
    N = X.shape[1]
    print(f"  X final: {X.shape} (T={X.shape[0]}, N={N})")
    print(f"  prep done ({time.time()-t0:.1f}s)")

    print(f"\n  building 5 layers ...")
    t1 = time.time()
    W_dist = physical_distance_knn(
        coords["latitude"].to_numpy(), coords["longitude"].to_numpy(),
        k=KNN_K, sigma_km=SIGMA_KM,
    )
    W_corr = correlation_pearson(X, k=KNN_K)
    print(f"    dist + corr ({time.time()-t1:.1f}s)", flush=True)
    W_mi = mutual_information(X, k_neighbors=5, k=KNN_K)
    print(f"    + MI ({time.time()-t1:.1f}s) — expensive", flush=True)
    Wg_dir = granger_causality(X, max_lag=MAX_LAG_GRANGER, alpha=ALPHA_GRANGER)
    W_gran = Wg_dir.maximum(Wg_dir.T)
    print(f"    + Granger ({time.time()-t1:.1f}s)", flush=True)

    # Layer 5: per-month slices across the full multi-year span
    W_layer5 = []
    for ym, mask_idx in pd.Series(dates).groupby([dates.year, dates.month]).groups.items():
        chunk = X[np.array(mask_idx, dtype=int)]
        if chunk.shape[0] < 14:
            continue
        W_layer5.append(correlation_pearson(chunk, k=KNN_K))
    print(f"    + Layer 5 ({len(W_layer5)} monthly slices, {time.time()-t1:.1f}s)")

    cache = {
        "X": X,
        "coords": coords,
        "dates": dates,
        "W_road": None,
        "W_dist": W_dist,
        "W_corr": W_corr,
        "W_mi":   W_mi,
        "W_gran": W_gran,
        "W_layer5": W_layer5,
        "meta": {
            "system": "epa",
            "scope": "us_all_states_multiyear",
            "years": list(YEARS),
            "params_merged": ["88101", "88502"],
            "completeness_thresh": COMPLETENESS_THRESH,
            "N": N,
            "T": X.shape[0],
        },
    }
    out = CACHE_DIR / f"epa_us_multiyear_N{N}.pkl"
    with open(out, "wb") as f:
        pickle.dump(cache, f)
    print(f"  cached: {out} ({out.stat().st_size/1024/1024:.1f} MB)")
    print(f"  total wall time: {(time.time()-t0)/60:.1f} min")


if __name__ == "__main__":
    main()
