"""Fetch all-US 2024 daily PM2.5 (parameter codes 88101 + 88502) from EPA AQS.

Per 立项书 §10.4 line 454 "全美约 4,000 监测站。建议主聚焦 PM2.5". The CA-only
pickle (`ca_pm25_2024_daily.pkl`) covers parameter 88101 for state 06 → ~127
unique sites → ~103 after our 70% completeness filter. To reach the N≥2000
floor for Nat Commun-grade demonstration, we pull all 50 states + DC, with
both 88101 (regulatory FRM/FEM) and 88502 (non-regulatory continuous).

The /dailyData/byState endpoint accepts one (state, parameter, year) bundle
at a time. EPA AQS rate-limit is roughly 10 req/min. We add 6.5 s sleep
between calls (safer than the documented limit) and a transient-error retry.
"""

from __future__ import annotations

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
OUT       = EPA_DIR / "us_pm25_2024_daily.pkl"

# US state codes (FIPS, 2-digit zero-padded). 50 states + DC = 51.
US_STATES = [
    "01", "02", "04", "05", "06", "08", "09", "10", "11",  # AL AK AZ AR CA CO CT DE DC
    "12", "13", "15", "16", "17", "18", "19", "20", "21",  # FL GA HI ID IL IN IA KS KY
    "22", "23", "24", "25", "26", "27", "28", "29", "30",  # LA ME MD MA MI MN MS MO MT
    "31", "32", "33", "34", "35", "36", "37", "38", "39",  # NE NV NH NJ NM NY NC ND OH
    "40", "41", "42", "44", "45", "46", "47", "48", "49",  # OK OR PA RI SC SD TN TX UT
    "50", "51", "53", "54", "55", "56",                    # VT VA WA WV WI WY
]

PARAMS = [PM25_FRM, PM25_NRT]                                       # 88101, 88502
BDATE  = "20240101"
EDATE  = "20241231"
SLEEP_S = 6.5                                                       # respect 10-req/min


def fetch_one(loader: EPAAQSLoader, state: str, param: str, retries: int = 3) -> pd.DataFrame:
    """Fetch one (state, param) bundle for 2024 with simple retry."""
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            df = loader.daily_by_state(param=param, bdate=BDATE, edate=EDATE, state=state)
            return df
        except Exception as e:
            last_err = e
            print(f"      retry {attempt+1}/{retries} after error: {type(e).__name__}")
            time.sleep(15.0 * (attempt + 1))
    raise RuntimeError(f"failed state={state} param={param}") from last_err


def main() -> None:
    print(f"=== fetching all-US 2024 PM2.5 daily (params {PARAMS}) ===")
    print(f"  states: {len(US_STATES)} (FIPS {US_STATES[0]}–{US_STATES[-1]})")
    print(f"  date range: {BDATE} – {EDATE}")
    print(f"  sleep between calls: {SLEEP_S}s  (≈ {len(US_STATES)*len(PARAMS)*SLEEP_S/60:.1f} min minimum)")
    loader = EPAAQSLoader()

    chunks: list[pd.DataFrame] = []
    t0 = time.time()
    for i, state in enumerate(US_STATES):
        for param in PARAMS:
            t = time.time()
            try:
                df = fetch_one(loader, state, param)
            except Exception as e:
                print(f"  [{i+1:>2}/{len(US_STATES)}] state={state} param={param}  FAILED: {e}")
                continue
            n_sites = df["skey"].nunique() if "skey" in df.columns and not df.empty else 0
            print(f"  [{i+1:>2}/{len(US_STATES)}] state={state} param={param}  "
                  f"rows={len(df):>6d} sites={n_sites:>4d} ({time.time()-t:.1f}s)")
            if not df.empty:
                df["state_code"]    = state
                df["parameter_code"] = param
                chunks.append(df)
            time.sleep(SLEEP_S)

    if not chunks:
        print("  no data collected; aborting save.")
        return

    full = pd.concat(chunks, ignore_index=True)
    print(f"\n  total rows: {len(full):,}; unique sites: {full['skey'].nunique() if 'skey' in full.columns else '?'}")
    full.to_pickle(OUT)
    print(f"  saved: {OUT} ({OUT.stat().st_size/1024/1024:.1f} MB)")
    print(f"  total wall time: {(time.time()-t0)/60:.1f} min")


if __name__ == "__main__":
    main()
