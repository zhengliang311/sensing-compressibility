"""Pull ERA5 10m u/v wind over California for 2024.

Spec, traceable to 立项书 §10.4 line 455 ("功能性网络: 距离 + 风场相关性 + 浓度相关性"):
  - Variables: 10m_u_component_of_wind, 10m_v_component_of_wind
  - Region: California envelope, 32-43 N, -125 to -114 E (covers all 125 EPA sites)
  - Year: 2024 (matches EPA cache window)
  - Time: 4 daily timesteps (00, 06, 12, 18 UTC) -> aggregate to daily mean offline
  - Spatial resolution: 0.25 deg native (~28 km)
  - Format: NetCDF4

Cache path: data/era5/era5_ca_2024_uv10.nc  (~10-20 MB compressed)

CDS queue time: typically 30 min - 4 h. This script runs synchronously - run in background.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import cdsapi
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(REPO_ROOT / ".env")

OUT = REPO_ROOT / "data" / "era5" / "era5_ca_2024_uv10.nc"
OUT.parent.mkdir(parents=True, exist_ok=True)


def main() -> None:
    if OUT.exists():
        sz = OUT.stat().st_size / 1024 / 1024
        print(f"Cache hit: {OUT} ({sz:.1f} MB) -- skipping CDS request")
        return

    url = os.environ["CDSAPI_URL"]
    key = os.environ["CDSAPI_KEY"]
    client = cdsapi.Client(url=url, key=key, quiet=False)

    request = {
        "product_type": ["reanalysis"],
        "variable": [
            "10m_u_component_of_wind",
            "10m_v_component_of_wind",
        ],
        "year": "2024",
        "month": [f"{m:02d}" for m in range(1, 13)],
        "day": [f"{d:02d}" for d in range(1, 32)],
        "time": ["00:00", "06:00", "12:00", "18:00"],
        # bbox order is N, W, S, E
        "area": [43, -125, 32, -114],
        "data_format": "netcdf",
    }

    print(f"Submitting full-year CA request to ERA5 ...")
    print(f"  region: 43N..32N, 125W..114W  (~11 deg x 11 deg)")
    print(f"  time:   2024-01-01 00 UTC .. 2024-12-31 18 UTC, 4x daily")
    print(f"  output: {OUT}")
    print()

    t0 = time.time()
    client.retrieve("reanalysis-era5-single-levels", request, str(OUT))
    dt = time.time() - t0
    sz = OUT.stat().st_size / 1024 / 1024
    print(f"Done in {dt / 60:.1f} min, {sz:.1f} MB.")


if __name__ == "__main__":
    main()
