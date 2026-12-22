"""PeMS (Caltrans Performance Measurement System) loader.

PeMS has no public API. Metadata and time-series files are exported from
https://pems.dot.ca.gov -> Data Clearinghouse as tab-separated text (.txt)
and read directly from disk.

Station metadata file schema (from d04_text_meta_*.txt):
  ID         int    unique station id
  Fwy        int    freeway number (e.g. 101, 880)
  Dir        str    N / S / E / W
  District   int    Caltrans district (4 = Bay Area)
  County     int    FIPS-like county code
  City       int    city code (may be empty)
  State_PM   str    post-mile in state format
  Abs_PM     float  absolute post-mile (monotonic along freeway)
  Latitude   float  WGS84
  Longitude  float  WGS84
  Length    float  station length in miles
  Type       str    ML, HV, FF, FR, OR, etc.
  Lanes      int    number of instrumented lanes
  Name       str    human-readable description
  User_ID_{1..4}  internal Caltrans identifiers
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

_SCHEMA: dict[str, str] = {
    "ID": "Int64",
    "Fwy": "Int64",
    "Dir": "string",
    "District": "Int64",
    "County": "Int64",
    "City": "Int64",
    "State_PM": "string",
    "Abs_PM": "Float64",
    "Latitude": "Float64",
    "Longitude": "Float64",
    "Length": "Float64",
    "Type": "string",
    "Lanes": "Int64",
    "Name": "string",
}


def load_station_metadata(path: str | Path) -> pd.DataFrame:
    """Read a PeMS station metadata file (d04_text_meta_YYYY_MM_DD.txt).

    Returns one row per station with lat/lon/freeway/type/lanes, indexed by ID.
    Stations without coordinates or without a valid station ID are dropped.
    """
    df = pd.read_csv(
        Path(path),
        sep="\t",
        dtype={k: "string" for k in _SCHEMA},
    )
    for col, dtype in _SCHEMA.items():
        if col in df.columns:
            df[col] = df[col].astype(dtype)
    df = df.dropna(subset=["ID", "Latitude", "Longitude"])
    return df.set_index("ID").sort_index()


def mainline_stations(meta: pd.DataFrame) -> pd.DataFrame:
    """Filter to mainline detectors only (Type == 'ML').

    Ramp and HOV detectors are excluded — they're useful later but the
    universal compression story (Figure 1) rides on the mainline backbone.
    """
    return meta[meta["Type"] == "ML"]


# ---------------------------------------------------------------------------
# 5-Minute time-series files
# ---------------------------------------------------------------------------
#
# Per PeMS user guide (https://pems.dot.ca.gov -> Help), the Station 5-Minute
# raw files are *header-less* CSVs with columns:
#   0  Timestamp       MM/DD/YYYY HH:MM:SS
#   1  Station         int (matches metadata ID)
#   2  District        int
#   3  Freeway #       int
#   4  Direction       str
#   5  Lane Type       str
#   6  Station Length  float (miles)
#   7  Samples         int
#   8  % Observed      int 0..100
#   9  Total Flow      int (vehicles per 5 min, summed across lanes)
#  10  Avg Occupancy   float 0..1
#  11  Avg Speed       float (mph)
#  12+ per-lane: Samples, Flow, Avg Occupancy, Avg Speed, Observed (5 columns
#       per lane, up to 8 lanes -> 40 more columns)
#
# Files are .txt or .txt.gz, one per District per day; e.g.
#   d04_text_station_5min_2024_10_07.txt.gz
# pandas read_csv handles gzip transparently when the suffix is .gz.

_5MIN_BASE_COLS = [
    "timestamp", "station", "district", "fwy", "dir",
    "lane_type", "station_length", "samples", "pct_observed",
    "total_flow", "avg_occupancy", "avg_speed",
]


def load_station_5min_day(
    path: str | Path,
    keep_cols: tuple[str, ...] = ("timestamp", "station", "total_flow",
                                  "avg_occupancy", "avg_speed", "pct_observed"),
) -> pd.DataFrame:
    """Read one ``d04_text_station_5min_YYYY_MM_DD[.txt[.gz]]`` file.

    Per-lane sub-columns (12..51) are dropped by default; aggregate Total Flow,
    Avg Occupancy and Avg Speed are kept. Returns a long-format DataFrame.
    """
    path = Path(path)
    df = pd.read_csv(
        path,
        header=None,
        names=_5MIN_BASE_COLS + [f"_lane_extra_{i}" for i in range(40)],
        usecols=range(len(_5MIN_BASE_COLS)),
        compression="gzip" if path.suffix == ".gz" else "infer",
        low_memory=False,
    )
    df["timestamp"] = pd.to_datetime(df["timestamp"], format="%m/%d/%Y %H:%M:%S")
    return df[list(keep_cols)]


def load_station_5min_range(
    paths: list[str | Path],
    metric: str = "total_flow",
    station_filter: list[int] | None = None,
) -> pd.DataFrame:
    """Read multiple daily 5-min files, pivot to wide (timestamp x station).

    Parameters
    ----------
    paths : list of file paths (.txt or .txt.gz), one per day.
    metric : which column to pivot ('total_flow' | 'avg_speed' | 'avg_occupancy').
    station_filter : if given, drop stations not in this list (by station ID).

    Returns
    -------
    pm : (T, N) DataFrame indexed by timestamp, columns = station IDs.
    """
    parts = []
    for p in paths:
        df = load_station_5min_day(p)
        if station_filter is not None:
            df = df[df["station"].isin(station_filter)]
        parts.append(df[["timestamp", "station", metric]])
    long = pd.concat(parts, ignore_index=True)
    wide = long.pivot_table(
        index="timestamp", columns="station", values=metric, aggfunc="mean"
    ).sort_index()
    return wide
