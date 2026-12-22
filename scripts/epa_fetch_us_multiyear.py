"""Fetch multi-year all-US daily PM2.5 (88101 + 88502) from EPA AQS.

This is the M6→M7 Path B extension: 2024 single-year fetch hit a hard ceiling
of N=1057 unique active sites (N=807 after our 50% completeness filter), well
below the user-set N≥2000 floor for Nat Commun-grade demonstration. Multi-year
2018-2024 should accumulate ~3,000-3,500 unique sites since EPA AQS retires
~5-10% of monitors annually as compliance is achieved.

Each (year) is saved as its own pickle:
  data/epa/us_pm25_{year}_daily_v2.pkl  (StringDtype-cleaned at write time)

The 2024 file already exists from epa_fetch_us_2024.py (`us_pm25_2024_daily_v2.pkl`);
this script defaults to the 6 missing years 2018-2023.

Rate limit: ~6.5 s sleep between API calls -> 51 states × 2 params × 6.5s ≈ 11 min
sleep alone, plus ~20-30 s/state for fetch -> ~70 min/year × 6 years ≈ 7 hours.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

from sensingcompress.data.loaders import EPAAQSLoader
from sensingcompress.data.loaders.epa_aqs import PM25_FRM, PM25_NRT

load_dotenv()

REPO_ROOT = Path(__file__).resolve().parents[1]
EPA_DIR   = REPO_ROOT / "data" / "epa"
EPA_DIR.mkdir(parents=True, exist_ok=True)

US_STATES = [
    "01", "02", "04", "05", "06", "08", "09", "10", "11",
    "12", "13", "15", "16", "17", "18", "19", "20", "21",
    "22", "23", "24", "25", "26", "27", "28", "29", "30",
    "31", "32", "33", "34", "35", "36", "37", "38", "39",
    "40", "41", "42", "44", "45", "46", "47", "48", "49",
    "50", "51", "53", "54", "55", "56",
]
PARAMS  = [PM25_FRM, PM25_NRT]
SLEEP_S = 6.5


def fetch_one(loader: EPAAQSLoader, state: str, param: str,
              bdate: str, edate: str, retries: int = 3) -> pd.DataFrame:
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            return loader.daily_by_state(param=param, bdate=bdate, edate=edate, state=state)
        except Exception as e:
            last_err = e
            print(f"      retry {attempt+1}/{retries}: {type(e).__name__}", flush=True)
            time.sleep(15.0 * (attempt + 1))
    raise RuntimeError(f"failed state={state} param={param}") from last_err


def fetch_year(year: int, loader: EPAAQSLoader) -> Path:
    bdate = f"{year}0101"
    edate = f"{year}1231"
    out = EPA_DIR / f"us_pm25_{year}_daily_v2.pkl"
    if out.exists():
        print(f"  [{year}] already exists -> {out.name} (skipping)", flush=True)
        return out
    print(f"\n=== year {year} ({bdate}-{edate}) ===", flush=True)

    chunks: list[pd.DataFrame] = []
    t_year = time.time()
    for i, state in enumerate(US_STATES):
        for param in PARAMS:
            t = time.time()
            try:
                df = fetch_one(loader, state, param, bdate, edate)
            except Exception as e:
                print(f"  [{i+1:>2}/{len(US_STATES)}] state={state} param={param}  FAILED: {e}", flush=True)
                continue
            n_rows = len(df)
            if n_rows > 0:
                df["state_code"]    = state
                df["parameter_code"] = param
                # Force string columns to plain object (avoids StringDtype pickle bug
                # we hit in M6 when pandas was upgraded mid-fetch by pandapower)
                for c in df.select_dtypes(include=["string", "object"]).columns:
                    df[c] = df[c].astype("object")
                chunks.append(df)
            print(f"  [{i+1:>2}/{len(US_STATES)}] state={state} param={param}  "
                  f"rows={n_rows:>6d} ({time.time()-t:.1f}s)", flush=True)
            time.sleep(SLEEP_S)

    if not chunks:
        print(f"  year {year}: no data; skipping save", flush=True)
        return out
    full = pd.concat(chunks, ignore_index=True)
    full.to_pickle(out)
    print(f"  year {year} done: {len(full):,} rows -> {out} ({out.stat().st_size/1024/1024:.0f} MB; "
          f"{(time.time()-t_year)/60:.1f} min)", flush=True)
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--years", nargs="+", type=int,
                        default=[2018, 2019, 2020, 2021, 2022, 2023],
                        help="years to fetch (default: 2018-2023; 2024 already done)")
    args = parser.parse_args()
    print(f"=== EPA multi-year fetch: years={args.years} ===", flush=True)
    print(f"  states={len(US_STATES)} × params={len(PARAMS)} × years={len(args.years)} = "
          f"{len(US_STATES)*len(PARAMS)*len(args.years)} API calls; "
          f"~{len(US_STATES)*len(PARAMS)*len(args.years)*SLEEP_S/60:.0f} min sleep alone", flush=True)
    loader = EPAAQSLoader()

    t0 = time.time()
    for y in args.years:
        fetch_year(y, loader)
    print(f"\n=== all years done in {(time.time()-t0)/60:.1f} min ===", flush=True)


if __name__ == "__main__":
    main()
