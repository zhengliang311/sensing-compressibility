
"""Build EPA AQS hourly PM2.5 caches for the United States air branch.

The script downloads EPA AirData pre-generated hourly PM2.5 files, merges
multiple AQS data streams at the same physical site, filters stations by
availability, and writes cache files compatible with the Stage 1 and Stage 2
analysis scripts.
"""

from __future__ import annotations

import argparse
import csv
import json
import pickle
import re
import ssl
import sys
import time
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from sensingcompress.graphs import correlation_pearson, physical_distance_knn
from scripts.revision.webtris_12week_cache import (
    checkpointed_screened_granger,
    checkpointed_screened_mutual_information,
    load_checkpoint,
    save_checkpoint,
)

AIRDATA_BASE = "https://aqs.epa.gov/aqsweb/airdata"
PARAMETERS = ("88101", "88502")
DATA_DIR = REPO_ROOT / "data" / "epa" / "hourly_pm25_2018_2024"
RAW_DIR = DATA_DIR / "raw"
SERIES_DIR = DATA_DIR / "series"
META_DIR = DATA_DIR / "metadata"
CHECKPOINT_DIR = DATA_DIR / "checkpoints"
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache_external"
REGISTRY = REPO_ROOT / "configs" / "fullscale_systems_registry.csv"

STATE_CODES = {
    "AL": "01", "AK": "02", "AZ": "04", "AR": "05", "CA": "06", "CO": "08",
    "CT": "09", "DE": "10", "DC": "11", "FL": "12", "GA": "13", "HI": "15",
    "ID": "16", "IL": "17", "IN": "18", "IA": "19", "KS": "20", "KY": "21",
    "LA": "22", "ME": "23", "MD": "24", "MA": "25", "MI": "26", "MN": "27",
    "MS": "28", "MO": "29", "MT": "30", "NE": "31", "NV": "32", "NH": "33",
    "NJ": "34", "NM": "35", "NY": "36", "NC": "37", "ND": "38", "OH": "39",
    "OK": "40", "OR": "41", "PA": "42", "RI": "44", "SC": "45", "SD": "46",
    "TN": "47", "TX": "48", "UT": "49", "VT": "50", "VA": "51", "WA": "53",
    "WV": "54", "WI": "55", "WY": "56", "PR": "72",
}

WESTERN_STATE_CODES = tuple(STATE_CODES[x] for x in ("CA", "OR", "WA", "NV", "AZ"))


@dataclass(frozen=True)
class ScaleSpec:
    scale_id: str
    scope_label: str
    state_codes: tuple[str, ...] | None
    spatial_scope: str


SCALES = {
    "L0": ScaleSpec(
        "epa_hourly_pm25_california_L0",
        "california_L0",
        (STATE_CODES["CA"],),
        "EPA AQS California high-completeness hourly PM2.5 sites",
    ),
    "L1": ScaleSpec(
        "epa_hourly_pm25_west_us_L1",
        "west_us_L1",
        WESTERN_STATE_CODES,
        "EPA AQS western United States high-completeness hourly PM2.5 sites",
    ),
    "L2": ScaleSpec(
        "epa_hourly_pm25_us_L2",
        "us_L2",
        None,
        "EPA AQS United States high-completeness hourly PM2.5 sites",
    ),
}


def coerce_metadata_numeric(meta_df: pd.DataFrame) -> pd.DataFrame:
    meta_df = meta_df.copy()
    for col in ["latitude", "longitude", "completeness", "max_gap_hours", "n_streams_merged"]:
        if col in meta_df.columns:
            meta_df[col] = pd.to_numeric(meta_df[col], errors="coerce")
    for col in ["state_code", "county_code", "site_num", "node_id"]:
        if col in meta_df.columns:
            meta_df[col] = meta_df[col].astype(str)
    if "state_code" in meta_df.columns:
        meta_df["state_code"] = meta_df["state_code"].str.zfill(2)
    if "county_code" in meta_df.columns:
        meta_df["county_code"] = meta_df["county_code"].str.zfill(3)
    if "site_num" in meta_df.columns:
        meta_df["site_num"] = meta_df["site_num"].str.zfill(4)
    return meta_df


def safe_token(value: object) -> str:
    text = str(value)
    text = re.sub(r"[^0-9A-Za-z_.-]+", "_", text)
    return text.strip("._") or "missing"


def relative(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT)).replace("\\", "/")
    except ValueError:
        return str(path)


def parse_years(text: str) -> tuple[int, ...]:
    text = text.strip()
    if "-" in text:
        lo, hi = text.split("-", 1)
        return tuple(range(int(lo), int(hi) + 1))
    return tuple(int(x) for x in text.split(",") if x.strip())


def hourly_index(years: tuple[int, ...]) -> pd.DatetimeIndex:
    start = pd.Timestamp(f"{min(years)}-01-01 00:00:00")
    stop = pd.Timestamp(f"{max(years) + 1}-01-01 00:00:00")
    return pd.date_range(start=start, end=stop - pd.Timedelta(hours=1), freq="h")


def preprocessing_tag(args: argparse.Namespace) -> str:
    completeness = int(round(float(args.min_completeness) * 100))
    gap = "unlimited" if not args.max_gap_hours or args.max_gap_hours <= 0 else f"gap{int(args.max_gap_hours)}"
    return safe_token(f"site_mean_c{completeness:03d}_{gap}_{args.time_basis}")


def aqs_zip_path(param: str, year: int) -> Path:
    return RAW_DIR / f"hourly_{param}_{year}.zip"


def download_url(param: str, year: int) -> str:
    return f"{AIRDATA_BASE}/hourly_{param}_{year}.zip"


def download_file(url: str, path: Path, *, refresh: bool, timeout: int, retries: int, sleep: float, insecure_ssl: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size > 0 and not refresh:
        return
    context = ssl._create_unverified_context() if insecure_ssl else None
    tmp = path.with_suffix(path.suffix + ".tmp")
    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "sensing-compressibility/1.0"})
            with urllib.request.urlopen(req, timeout=timeout, context=context) as resp, tmp.open("wb") as f:
                while True:
                    chunk = resp.read(1024 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
            tmp.replace(path)
            print(f"  downloaded {relative(path)} {path.stat().st_size/1e6:.1f} MB", flush=True)
            return
        except Exception as exc:
            last_exc = exc
            if tmp.exists():
                tmp.unlink(missing_ok=True)
            if attempt < retries:
                time.sleep(sleep * attempt)
    raise RuntimeError(f"failed to download {url}") from last_exc


def ensure_downloads(args: argparse.Namespace, years: tuple[int, ...]) -> list[Path]:
    paths: list[Path] = []
    for year in years:
        for param in PARAMETERS:
            path = aqs_zip_path(param, year)
            if not args.no_download:
                download_file(
                    download_url(param, year), path,
                    refresh=args.refresh_downloads,
                    timeout=args.timeout,
                    retries=args.retries,
                    sleep=args.retry_sleep,
                    insecure_ssl=args.insecure_ssl,
                )
            if not path.exists():
                raise FileNotFoundError(path)
            paths.append(path)
    return paths


def norm_name(name: str) -> str:
    return re.sub(r"[^0-9a-zA-Z]+", "_", name.strip().lower()).strip("_")


def first_col(columns: list[str], *names: str) -> str:
    for name in names:
        if name in columns:
            return name
    raise KeyError(f"none of columns found: {names}; available={columns}")


def station_key(state: pd.Series, county: pd.Series, site: pd.Series) -> pd.Series:
    return (
        state.astype(str).str.zfill(2) + "-" +
        county.astype(str).str.zfill(3) + "-" +
        site.astype(str).str.zfill(4)
    )


def max_nan_run(mask_valid: np.ndarray) -> int:
    if mask_valid.size == 0:
        return 0
    missing = ~mask_valid.astype(bool)
    best = cur = 0
    for val in missing:
        if val:
            cur += 1
            best = max(best, cur)
        else:
            cur = 0
    return int(best)


def load_or_build_hourly_arrays(
    paths: list[Path],
    args: argparse.Namespace,
    spec: ScaleSpec,
    years: tuple[int, ...],
) -> tuple[pd.DatetimeIndex, dict[str, np.ndarray], pd.DataFrame, Path]:
    SERIES_DIR.mkdir(parents=True, exist_ok=True)
    tag = safe_token(f"{spec.scope_label}_{min(years)}_{max(years)}_{args.time_basis}")
    arrays_path = SERIES_DIR / f"{tag}_site_hourly_arrays.pkl"
    meta_path = SERIES_DIR / f"{tag}_site_metadata.csv"
    if arrays_path.exists() and meta_path.exists() and not args.refresh_series:
        with arrays_path.open("rb") as f:
            payload = pickle.load(f)
        return payload["dates"], payload["arrays"], coerce_metadata_numeric(pd.read_csv(meta_path, dtype=str)), arrays_path

    dates = hourly_index(years)
    date_to_pos = {ts: i for i, ts in enumerate(dates)}
    sums: dict[str, np.ndarray] = {}
    counts: dict[str, np.ndarray] = {}
    meta: dict[str, dict[str, object]] = {}
    state_filter = set(spec.state_codes) if spec.state_codes is not None else None
    required_any = 0

    for zip_path in paths:
        print(f"=== reading {relative(zip_path)} ===", flush=True)
        try:
            zf = zipfile.ZipFile(zip_path)
            csv_name = next((n for n in zf.namelist() if n.lower().endswith(".csv")), None)
            if csv_name is None:
                raise RuntimeError(f"no CSV in {zip_path}")
        except Exception as exc:
            raise RuntimeError(f"cannot inspect {zip_path}") from exc
        with zipfile.ZipFile(zip_path) as zf:
            with zf.open(csv_name) as fh:
                reader = pd.read_csv(fh, chunksize=args.chunksize, low_memory=False)
                for chunk_idx, chunk in enumerate(reader, 1):
                    chunk = chunk.rename(columns={c: norm_name(c) for c in chunk.columns})
                    cols = list(chunk.columns)
                    state_col = first_col(cols, "state_code")
                    county_col = first_col(cols, "county_code")
                    site_col = first_col(cols, "site_num")
                    value_col = first_col(cols, "sample_measurement")
                    lat_col = first_col(cols, "latitude")
                    lon_col = first_col(cols, "longitude")
                    param_col = first_col(cols, "parameter_code")
                    poc_col = first_col(cols, "poc") if "poc" in cols else None
                    if args.time_basis == "gmt" and "date_gmt" in cols and "time_gmt" in cols:
                        date_col, time_col = "date_gmt", "time_gmt"
                    else:
                        date_col = first_col(cols, "date_local")
                        time_col = first_col(cols, "time_local")
                    chunk[state_col] = chunk[state_col].astype(str).str.zfill(2)
                    if state_filter is not None:
                        chunk = chunk[chunk[state_col].isin(state_filter)]
                    if chunk.empty:
                        continue
                    val = pd.to_numeric(chunk[value_col], errors="coerce")
                    chunk = chunk[val.notna()].copy()
                    chunk["value"] = val[val.notna()].astype(float)
                    if chunk.empty:
                        continue
                    dt = pd.to_datetime(chunk[date_col].astype(str) + " " + chunk[time_col].astype(str), errors="coerce")
                    keep_dt = dt.notna() & (dt >= dates[0]) & (dt <= dates[-1])
                    chunk = chunk[keep_dt].copy()
                    dt = dt[keep_dt]
                    if chunk.empty:
                        continue
                    chunk["timestamp"] = dt.values
                    chunk["node_id"] = station_key(chunk[state_col], chunk[county_col], chunk[site_col])
                    grouped = chunk.groupby(["node_id", "timestamp"], sort=False)["value"].mean().reset_index()
                    grouped["pos"] = grouped["timestamp"].map(date_to_pos)
                    grouped = grouped[grouped["pos"].notna()]
                    if grouped.empty:
                        continue
                    grouped["pos"] = grouped["pos"].astype(np.int64)
                    for node_id, sub in grouped.groupby("node_id", sort=False):
                        node = str(node_id)
                        if node not in sums:
                            sums[node] = np.zeros(len(dates), dtype=np.float64)
                            counts[node] = np.zeros(len(dates), dtype=np.uint16)
                        pos = sub["pos"].to_numpy(dtype=np.int64)
                        vals = sub["value"].to_numpy(dtype=np.float64)
                        np.add.at(sums[node], pos, vals)
                        np.add.at(counts[node], pos, 1)
                    meta_cols = [
                        state_col, county_col, site_col, lat_col, lon_col, param_col,
                        "state", "county", "local_site_name", "units_of_measure", "method_name",
                    ]
                    present = [c for c in meta_cols if c in chunk.columns]
                    for node_id, row in chunk.drop_duplicates("node_id").set_index("node_id")[present].iterrows():
                        node = str(node_id)
                        entry = meta.setdefault(node, {})
                        for c, v in row.items():
                            if c not in entry or pd.isna(entry[c]) or str(entry[c]) == "":
                                entry[c] = v
                        streams = entry.setdefault("streams", set())
                        if isinstance(streams, set):
                            poc = row.get(poc_col, "") if poc_col else ""
                            streams.add(f"{row.get(param_col, '')}:{poc}")
                    required_any += len(chunk)
                    if chunk_idx % args.progress_chunks == 0:
                        print(f"  chunks={chunk_idx} stations={len(sums)} rows_seen={required_any}", flush=True)

    arrays: dict[str, np.ndarray] = {}
    rows = []
    for node, s in sums.items():
        c = counts[node]
        arr = np.full(len(dates), np.nan, dtype=np.float32)
        valid = c > 0
        arr[valid] = (s[valid] / c[valid]).astype(np.float32)
        arrays[node] = arr
        entry = meta.get(node, {})
        streams = entry.get("streams", set())
        rows.append({
            "node_id": node,
            "state_code": str(entry.get("state_code", node.split("-")[0])).zfill(2),
            "county_code": str(entry.get("county_code", node.split("-")[1])).zfill(3),
            "site_num": str(entry.get("site_num", node.split("-")[2])).zfill(4),
            "state": entry.get("state", ""),
            "county": entry.get("county", ""),
            "local_site_name": entry.get("local_site_name", ""),
            "latitude": entry.get("latitude", np.nan),
            "longitude": entry.get("longitude", np.nan),
            "unit": entry.get("units_of_measure", "ug/m3"),
            "n_streams_merged": len(streams) if isinstance(streams, set) else 1,
            "streams": ";".join(sorted(streams)) if isinstance(streams, set) else "",
            "completeness": float(np.mean(valid)),
            "max_gap_hours": max_nan_run(valid),
        })
    meta_df = pd.DataFrame(rows)
    for c in ["latitude", "longitude", "completeness", "max_gap_hours", "n_streams_merged"]:
        meta_df[c] = pd.to_numeric(meta_df[c], errors="coerce")
    meta_df = coerce_metadata_numeric(meta_df.sort_values(["state_code", "county_code", "site_num"]).reset_index(drop=True))
    meta_df.to_csv(meta_path, index=False)
    with arrays_path.open("wb") as f:
        pickle.dump({"dates": dates, "arrays": arrays}, f, protocol=pickle.HIGHEST_PROTOCOL)
    print(f"  built station arrays: {len(arrays)} stations -> {relative(arrays_path)}", flush=True)
    return dates, arrays, meta_df, arrays_path


def write_sensitivity(meta_df: pd.DataFrame, args: argparse.Namespace, spec: ScaleSpec, years: tuple[int, ...]) -> Path:
    thresholds = [float(x) for x in str(args.sensitivity_thresholds).split(",") if x.strip()]
    rows = []
    for th in thresholds:
        for gap in sorted({int(args.max_gap_hours), 0}):
            sub = meta_df[pd.to_numeric(meta_df["completeness"], errors="coerce") >= th].copy()
            if gap > 0:
                sub = sub[pd.to_numeric(sub["max_gap_hours"], errors="coerce") <= gap]
            rows.append({
                "scale_id": spec.scale_id,
                "years": f"{min(years)}-{max(years)}",
                "min_completeness": th,
                "max_gap_hours": gap if gap > 0 else "unlimited",
                "N": int(len(sub)),
                "candidate_physical_sites": int(len(meta_df)),
                "mean_completeness": float(sub["completeness"].mean()) if len(sub) else np.nan,
                "median_completeness": float(sub["completeness"].median()) if len(sub) else np.nan,
                "median_max_gap_hours": float(sub["max_gap_hours"].median()) if len(sub) else np.nan,
                "p95_max_gap_hours": float(sub["max_gap_hours"].quantile(0.95)) if len(sub) else np.nan,
            })
    out = pd.DataFrame(rows)
    path = META_DIR / f"{spec.scope_label}_{min(years)}_{max(years)}_filter_sensitivity.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(path, index=False)
    print(out.to_string(index=False), flush=True)
    return path


def build_signal_matrix(
    dates: pd.DatetimeIndex,
    arrays: dict[str, np.ndarray],
    meta_df: pd.DataFrame,
    args: argparse.Namespace,
    spec: ScaleSpec,
    years: tuple[int, ...],
) -> tuple[np.ndarray, pd.DataFrame, pd.Series, pd.DataFrame, Path]:
    sensitivity_csv = write_sensitivity(meta_df, args, spec, years)
    selected = meta_df[
        (pd.to_numeric(meta_df["completeness"], errors="coerce") >= args.min_completeness) &
        (pd.to_numeric(meta_df["max_gap_hours"], errors="coerce") <= args.max_gap_hours)
    ].copy()
    if args.max_sites is not None:
        selected = selected.sort_values("completeness", ascending=False).head(args.max_sites).copy()
    if selected.empty:
        raise RuntimeError(f"no EPA hourly sites pass min_completeness={args.min_completeness:g} and max_gap_hours={args.max_gap_hours}")
    frame = pd.DataFrame({row.node_id: arrays[str(row.node_id)] for row in selected.itertuples()}, index=dates)
    completeness = frame.notna().mean(axis=0)
    limit = int(args.max_gap_hours) if args.max_gap_hours and args.max_gap_hours > 0 else None
    frame = frame.interpolate(axis=0, limit=limit, limit_direction="both")
    keep = frame.columns[frame.notna().all(axis=0)]
    frame = frame[keep]
    selected = selected.set_index("node_id").loc[keep].reset_index()
    if "node_id" not in selected.columns and "index" in selected.columns:
        selected = selected.rename(columns={"index": "node_id"})
    coords = pd.DataFrame({
        "node_id": selected["node_id"].astype(str),
        "state_code": selected["state_code"].astype(str).str.zfill(2),
        "county_code": selected["county_code"].astype(str).str.zfill(3),
        "site_num": selected["site_num"].astype(str).str.zfill(4),
        "state": selected.get("state", pd.Series([""] * len(selected))).astype(str),
        "county": selected.get("county", pd.Series([""] * len(selected))).astype(str),
        "local_site_name": selected.get("local_site_name", pd.Series([""] * len(selected))).astype(str),
        "latitude": pd.to_numeric(selected["latitude"], errors="coerce"),
        "longitude": pd.to_numeric(selected["longitude"], errors="coerce"),
        "unit": selected.get("unit", pd.Series(["ug/m3"] * len(selected))).astype(str),
        "completeness": completeness.loc[keep].to_numpy(dtype=float),
        "max_gap_hours": pd.to_numeric(selected["max_gap_hours"], errors="coerce").to_numpy(dtype=int),
        "n_streams_merged": pd.to_numeric(selected["n_streams_merged"], errors="coerce").fillna(1).to_numpy(dtype=int),
    }).set_index("node_id")
    return frame.to_numpy(dtype=np.float32), coords, completeness.loc[keep], selected, sensitivity_csv


def sampled_for_dependency(X: np.ndarray, max_rows: int) -> np.ndarray:
    if max_rows <= 0 or X.shape[0] <= max_rows:
        return X
    idx = np.linspace(0, X.shape[0] - 1, int(max_rows), dtype=np.int64)
    return X[idx]


def month_layer5(X: np.ndarray, dates: pd.DatetimeIndex, *, k: int, min_hours: int) -> list:
    out = []
    month = pd.Series(np.arange(len(dates)), index=dates).groupby(dates.to_period("M"))
    for _, idx in month:
        idx_arr = np.asarray(idx, dtype=int)
        if len(idx_arr) >= min_hours:
            out.append(correlation_pearson(X[idx_arr], k=k))
    return out


def update_registry(args: argparse.Namespace, spec: ScaleSpec, cache_path: Path, N: int, T: int, years: tuple[int, ...]) -> None:
    if not args.update_registry:
        return
    with REGISTRY.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = [dict(r) for r in reader]
    required = ["system", "scale_id", "role", "cache_status", "cache_path", "T", "N", "sampling", "spatial_scope", "temporal_scope", "notes"]
    for name in required:
        if name not in fieldnames:
            fieldnames.append(name)
    row = {
        "system": "air",
        "scale_id": spec.scale_id,
        "role": "main_or_ed",
        "cache_status": "local",
        "cache_path": relative(cache_path),
        "T": str(T),
        "N": str(N),
        "sampling": "hourly",
        "spatial_scope": spec.spatial_scope,
        "temporal_scope": f"{min(years)}-01-01..{max(years)}-12-31",
        "notes": (
            "US EPA AQS AirData hourly PM2.5; "
            f"parameters={','.join(PARAMETERS)}; station_aggregation=site_mean; "
            f"time_basis={args.time_basis}; min_completeness={args.min_completeness:g}; "
            f"max_gap_hours={args.max_gap_hours}; preprocessing_tag={preprocessing_tag(args)}"
        ),
    }
    found = False
    for i, existing in enumerate(rows):
        if existing.get("scale_id") == spec.scale_id:
            rows[i].update(row)
            found = True
            break
    if not found:
        rows.append(row)
    tmp = REGISTRY.with_suffix(".csv.tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(REGISTRY)
    print(f"  registry updated: {relative(REGISTRY)} scale_id={spec.scale_id}", flush=True)


def build_cache(args: argparse.Namespace) -> Path:
    spec = SCALES[args.scale]
    years = parse_years(args.years)
    prep_tag = preprocessing_tag(args)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    ckpt_dir = CHECKPOINT_DIR / spec.scope_label / f"{min(years)}_{max(years)}" / prep_tag
    paths = ensure_downloads(args, years)
    if args.download_only:
        return RAW_DIR
    dates, arrays, meta_df, arrays_path = load_or_build_hourly_arrays(paths, args, spec, years)
    if args.profile_only:
        sensitivity_csv = write_sensitivity(meta_df, args, spec, years)
        selected = meta_df[
            (pd.to_numeric(meta_df["completeness"], errors="coerce") >= args.min_completeness) &
            (pd.to_numeric(meta_df["max_gap_hours"], errors="coerce") <= args.max_gap_hours)
        ]
        print(f"profile-only done: selected N={len(selected)}, T={len(dates)}, sensitivity={relative(sensitivity_csv)}", flush=True)
        return sensitivity_csv

    X_raw, coords, completeness, selected, sensitivity_csv = build_signal_matrix(dates, arrays, meta_df, args, spec, years)
    X = X_raw.astype(np.float64) - X_raw.mean(axis=0, keepdims=True)
    T, N = X.shape
    print(f"=== EPA hourly PM2.5 cache {spec.scale_id} ===", flush=True)
    print(f"  X_raw physical signal: T={T}, N={N}, completeness mean={completeness.mean():.3f}", flush=True)

    ckpt = load_checkpoint(ckpt_dir / "layer1_distance.pkl")
    if ckpt is None:
        W_dist = physical_distance_knn(
            coords["latitude"].to_numpy(dtype=np.float64),
            coords["longitude"].to_numpy(dtype=np.float64),
            k=args.k,
            sigma_km=args.sigma_km,
        )
        save_checkpoint(ckpt_dir / "layer1_distance.pkl", W_dist=W_dist)
    else:
        W_dist = ckpt["W_dist"]

    ckpt = load_checkpoint(ckpt_dir / "layer2_pearson.pkl")
    if ckpt is None:
        W_corr = correlation_pearson(X, k=args.k)
        save_checkpoint(ckpt_dir / "layer2_pearson.pkl", W_corr=W_corr)
    else:
        W_corr = ckpt["W_corr"]

    X_dep = sampled_for_dependency(X, args.dependence_max_rows)
    if X_dep.shape[0] != X.shape[0]:
        print(f"  dependency graph sample: {X_dep.shape[0]}/{X.shape[0]} hourly rows", flush=True)

    ckpt = load_checkpoint(ckpt_dir / "layer3_mi.pkl")
    if ckpt is None:
        W_mi = checkpointed_screened_mutual_information(
            X_dep,
            ckpt_dir=ckpt_dir,
            physical_graphs=[W_dist],
            pearson_screen_k=args.mi_screen_k,
            k_neighbors=args.mi_neighbors,
            k=args.k,
            n_jobs=args.n_jobs,
            batch_size=args.mi_batch_size,
        )
        save_checkpoint(ckpt_dir / "layer3_mi.pkl", W_mi=W_mi)
    else:
        W_mi = ckpt["W_mi"]

    ckpt = load_checkpoint(ckpt_dir / "layer4_granger.pkl")
    if ckpt is None:
        W_gran = checkpointed_screened_granger(
            X_dep,
            ckpt_dir=ckpt_dir,
            physical_graphs=[W_dist],
            pearson_screen_k=args.granger_screen_k,
            max_lag=args.granger_max_lag,
            alpha=args.granger_alpha,
            n_jobs=args.n_jobs,
            batch_size=args.granger_batch_size,
        )
        save_checkpoint(ckpt_dir / "layer4_granger.pkl", W_gran=W_gran)
    else:
        W_gran = ckpt["W_gran"]

    ckpt = load_checkpoint(ckpt_dir / "layer5_temporal.pkl")
    if ckpt is None:
        W_layer5 = month_layer5(X, dates, k=args.k, min_hours=args.layer5_min_hours)
        save_checkpoint(ckpt_dir / "layer5_temporal.pkl", W_layer5=W_layer5)
    else:
        W_layer5 = ckpt["W_layer5"]

    out = CACHE_DIR / f"{spec.scale_id}_{prep_tag}_{dates[0].strftime('%Y%m%d')}_{dates[-1].strftime('%Y%m%d')}.pkl"
    cache = {
        "X": X,
        "X_raw": X_raw.astype(np.float32),
        "coords": coords,
        "dates": dates,
        "W_road": None,
        "W_dist": W_dist,
        "W_corr": W_corr,
        "W_mi": W_mi,
        "W_gran": W_gran,
        "W_layer5": W_layer5,
        "meta": {
            "system": "epa",
            "scale_id": spec.scale_id,
            "scope": spec.scope_label,
            "source": "EPA AQS AirData pre-generated hourly PM2.5 files",
            "airdata_base": AIRDATA_BASE,
            "parameters": list(PARAMETERS),
            "pollutant": "PM2.5",
            "sampling": "hourly",
            "time_basis": args.time_basis,
            "temporal_scope": f"{dates[0]}..{dates[-1]}",
            "state_codes": list(spec.state_codes) if spec.state_codes is not None else "all",
            "signal": "pm25_concentration",
            "metric": "pm25_ug_m3",
            "log1p": False,
            "unit": "ug/m3",
            "mi_mode": "geography_screened",
            "granger_mode": "geography_screened",
            "mi_candidates": "distance_1hop_2hop_union_pearson_topK",
            "granger_candidates": "distance_1hop_2hop_union_pearson_topK",
            "dependence_rows_used": int(X_dep.shape[0]),
            "preprocessing_tag": prep_tag,
            "checkpoint_dir": relative(ckpt_dir),
            "raw_zip_files": [relative(p) for p in paths],
            "series_arrays": relative(arrays_path),
            "station_filter_sensitivity": relative(sensitivity_csv),
            "candidate_physical_sites": int(len(meta_df)),
            "selected_physical_sites": int(len(selected)),
            "N": int(N),
            "T": int(T),
            "min_completeness": float(args.min_completeness),
            "max_gap_hours": int(args.max_gap_hours),
            "station_aggregation": "site_mean",
            "interpolation": f"post-filter linear interpolation with max_gap_hours={args.max_gap_hours}",
        },
    }
    tmp = out.with_suffix(".pkl.tmp")
    with tmp.open("wb") as f:
        pickle.dump(cache, f, protocol=pickle.HIGHEST_PROTOCOL)
    tmp.replace(out)
    meta_json = out.with_suffix(".meta.json")
    meta_payload = dict(cache["meta"])
    meta_payload.update({"cache_path": relative(out), "N": int(N), "T": int(T)})
    meta_json.write_text(json.dumps(meta_payload, indent=2), encoding="utf-8")
    print(f"  cache written: {relative(out)}", flush=True)
    update_registry(args, spec, out, N=N, T=T, years=years)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale", choices=sorted(SCALES), required=True)
    parser.add_argument("--years", default="2018-2024")
    parser.add_argument("--time-basis", choices=["gmt", "local"], default="gmt")
    parser.add_argument("--min-completeness", type=float, default=0.50)
    parser.add_argument("--max-gap-hours", type=int, default=720)
    parser.add_argument("--sensitivity-thresholds", default="0.70,0.50,0.20")
    parser.add_argument("--max-sites", type=int, default=None)
    parser.add_argument("--no-download", action="store_true")
    parser.add_argument("--refresh-downloads", action="store_true")
    parser.add_argument("--refresh-series", action="store_true")
    parser.add_argument("--download-only", action="store_true")
    parser.add_argument("--profile-only", action="store_true")
    parser.add_argument("--update-registry", action="store_true")
    parser.add_argument("--chunksize", type=int, default=500_000)
    parser.add_argument("--progress-chunks", type=int, default=10)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--retries", type=int, default=4)
    parser.add_argument("--retry-sleep", type=float, default=3.0)
    parser.add_argument("--insecure-ssl", action="store_true")
    parser.add_argument("--k", type=int, default=8)
    parser.add_argument("--sigma-km", type=float, default=300.0)
    parser.add_argument("--n-jobs", type=int, default=-1)
    parser.add_argument("--dependence-max-rows", type=int, default=20000)
    parser.add_argument("--mi-screen-k", type=int, default=48)
    parser.add_argument("--mi-neighbors", type=int, default=5)
    parser.add_argument("--mi-batch-size", type=int, default=32)
    parser.add_argument("--granger-screen-k", type=int, default=32)
    parser.add_argument("--granger-max-lag", type=int, default=3)
    parser.add_argument("--granger-alpha", type=float, default=0.05)
    parser.add_argument("--granger-batch-size", type=int, default=16)
    parser.add_argument("--layer5-min-hours", type=int, default=24 * 14)
    args = parser.parse_args()
    build_cache(args)


if __name__ == "__main__":
    main()
