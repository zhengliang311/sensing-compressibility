"""Build EEA hourly PM2.5 fullscale caches for the European air branch.

This script is the EEA counterpart of the WebTRIS cache builder.  It queries the
official EEA DISCODATA SQL endpoint for PM2.5 hourly RawData parquet links,
downloads the station-level time series with checkpoints, converts them into a
common 2018-2024 hourly matrix, and builds the five graph layers required by the
unified Stage 1 -> Stage 2 pipeline.

The cache contract is intentionally the same as the other fullscale branches:

    X_raw, X, dates, coords, W_dist, W_corr, W_mi, W_gran, W_layer5, meta

`X_raw` is uncentered PM2.5 concentration in the reported physical unit
(normally ug/m3).  `X` is the mean-centered signal used for spectral analysis.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import json
import pickle
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request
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

DISCODATA_SQL_ENDPOINT = "https://discodata.eea.europa.eu/sql"
POLLUTANT_CODE = "6001"  # PM2.5 in the EEA air-quality vocabulary

DATA_DIR = REPO_ROOT / "data" / "eea"
RAW_DIR = DATA_DIR / "raw" / "pm25_hourly_2018_2024"
META_DIR = DATA_DIR / "metadata"
SERIES_DIR = DATA_DIR / "series" / "pm25_hourly_2018_2024"
CHECKPOINT_DIR = DATA_DIR / "checkpoints" / "pm25_hourly_2018_2024"
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache_external"
REGISTRY = REPO_ROOT / "configs" / "fullscale_systems_registry.csv"

YEARS = tuple(range(2018, 2025))
START = pd.Timestamp("2018-01-01 00:00:00")
END_EXCLUSIVE = pd.Timestamp("2025-01-01 00:00:00")

L1_COUNTRIES = ("DE", "FR", "BE", "NL", "LU")
EUROPE_COUNTRIES = (
    "AL", "AD", "AT", "BA", "BE", "BG", "CH", "CY", "CZ", "DE", "DK",
    "EE", "ES", "FI", "FR", "GB", "GR", "HR", "HU", "IE", "IS", "IT",
    "LI", "LT", "LU", "LV", "ME", "MK", "MT", "NL", "NO", "PL", "PT",
    "RO", "RS", "SE", "SI", "SK", "TR", "XK",
)


@dataclass(frozen=True)
class ScaleSpec:
    scale_id: str
    scope_label: str
    countries: tuple[str, ...]
    spatial_scope: str


SCALES = {
    "L0": ScaleSpec(
        "eea_hourly_pm25_germany_L0",
        "germany_L0",
        ("DE",),
        "EEA Germany high-completeness hourly PM2.5 stations",
    ),
    "L1": ScaleSpec(
        "eea_hourly_pm25_west_central_europe_L1",
        "west_central_europe_L1",
        L1_COUNTRIES,
        "EEA Germany + France + Benelux high-completeness hourly PM2.5 stations",
    ),
    "L2": ScaleSpec(
        "eea_hourly_pm25_europe_L2",
        "europe_L2",
        EUROPE_COUNTRIES,
        "EEA Europe-wide high-completeness hourly PM2.5 stations",
    ),
}


def safe_token(value: object) -> str:
    text = str(value)
    text = re.sub(r"[^0-9A-Za-z_.-]+", "_", text)
    text = text.strip("._")
    return text or "missing"


def relative(path: Path) -> str:
    try:
        return str(path.relative_to(REPO_ROOT)).replace("\\", "/")
    except ValueError:
        return str(path)


def preprocessing_tag(args: argparse.Namespace) -> str:
    completeness = int(round(float(args.min_completeness) * 100))
    gap = "unlimited" if not args.max_gap_hours or int(args.max_gap_hours) <= 0 else f"gap{int(args.max_gap_hours)}"
    return safe_token(f"{args.station_aggregation}_c{completeness:03d}_{gap}")


def parse_years(text: str) -> tuple[int, ...]:
    text = text.strip()
    if "-" in text:
        lo, hi = text.split("-", 1)
        return tuple(range(int(lo), int(hi) + 1))
    return tuple(int(x) for x in text.split(",") if x.strip())


def hourly_index(start: pd.Timestamp = START, end_exclusive: pd.Timestamp = END_EXCLUSIVE) -> pd.DatetimeIndex:
    return pd.date_range(start=start, end=end_exclusive - pd.Timedelta(hours=1), freq="h")


def post_json_form(
    url: str,
    params: dict[str, object],
    *,
    timeout: int,
    retries: int,
    sleep: float,
    insecure_ssl: bool = False,
) -> dict:
    encoded = urllib.parse.urlencode({k: "" if v is None else v for k, v in params.items()}).encode("utf-8")
    last_exc: Exception | None = None
    context = ssl._create_unverified_context() if insecure_ssl else None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(
                url,
                data=encoded,
                headers={
                    "User-Agent": "sensing-compressibility/1.0",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=timeout, context=context) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            last_exc = exc
            if attempt == retries:
                break
            time.sleep(sleep * attempt)
    raise RuntimeError(f"EEA DISCODATA request failed after {retries} attempts") from last_exc


def sql_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def query_rawdata_links(
    countries: tuple[str, ...],
    years: tuple[int, ...],
    *,
    page_size: int,
    timeout: int,
    retries: int,
    sleep: float,
    insecure_ssl: bool,
) -> pd.DataFrame:
    pages: list[pd.DataFrame] = []

    def query_one(country: str) -> None:
        sql = f"""
select distinct
    CountryCode,
    AirPollutantCode,
    AirQualityStationEoICode,
    AirQualityStation,
    AQStationName,
    AssessmentMethodId,
    Latitude,
    Longitude,
    OperationalActivityBegin,
    OperationalActivityEnd,
    ProcessActivityBegin,
    ProcessActivityEnd
from [AirQualityDataFlows].[latest].[Measurements]
where CountryCode = {sql_quote(country)}
  and AirPollutantCode = {sql_quote(POLLUTANT_CODE)}
""".strip()
        page = 1
        while True:
            payload = post_json_form(
                DISCODATA_SQL_ENDPOINT,
                {
                    "query": sql,
                    "p": page,
                    "nrOfHits": page_size,
                    "mail": "",
                    "schema": "",
                },
                timeout=timeout,
                retries=retries,
                sleep=sleep,
                insecure_ssl=insecure_ssl,
            )
            if payload.get("errors"):
                raise RuntimeError(f"EEA DISCODATA SQL error country={country}: {payload['errors']}")
            rows = payload.get("results") or []
            if not rows:
                break
            pages.append(pd.DataFrame(rows))
            print(f"  metadata {country} page {page}: {len(rows)} rows", flush=True)
            if len(rows) < page_size:
                break
            page += 1

    for country in countries:
        query_one(country)

    if not pages:
        return pd.DataFrame()
    raw = pd.concat(pages, ignore_index=True)
    raw["CountryCode"] = raw["CountryCode"].astype(str).str.strip()
    raw["SamplingPoint"] = raw["AssessmentMethodId"].astype(str).str.strip()
    raw["Country"] = raw["CountryCode"]
    raw["ReportingYear"] = ""
    raw["UnitOfAirpollutionLevel"] = "ug/m3"
    raw["observationFrequency"] = "hour"
    raw["RawData"] = raw.apply(
        lambda r: (
            "https://eeadmz1batchservice02.blob.core.windows.net/"
            f"airquality-p-e1a/{str(r['CountryCode']).strip()}/{str(r['SamplingPoint']).strip()}.parquet"
        ),
        axis=1,
    )
    raw = raw[raw["RawData"].str.len() > 0].copy()
    raw["ReportingYear"] = pd.to_numeric(raw["ReportingYear"], errors="coerce").astype("Int64")

    grouped = []
    for url, sub in raw.groupby("RawData", sort=False):
        first = sub.iloc[0].to_dict()
        years_seen = list(years)
        first["years_seen"] = ",".join(map(str, years_seen))
        first["n_metadata_rows"] = int(len(sub))
        grouped.append(first)
    out = pd.DataFrame(grouped)
    out = out.sort_values(["CountryCode", "AirQualityStationEoICode", "SamplingPoint", "RawData"]).reset_index(drop=True)
    return out


def metadata_path(spec: ScaleSpec, years: tuple[int, ...]) -> Path:
    return META_DIR / f"{spec.scale_id}_{min(years)}_{max(years)}_rawdata_links.csv"


def download_manifest_path(spec: ScaleSpec, years: tuple[int, ...]) -> Path:
    return META_DIR / f"{spec.scale_id}_{min(years)}_{max(years)}_download_manifest.csv"


def series_manifest_path(spec: ScaleSpec, years: tuple[int, ...]) -> Path:
    return META_DIR / f"{spec.scale_id}_{min(years)}_{max(years)}_series_manifest.csv"


def query_or_load_metadata(args: argparse.Namespace, spec: ScaleSpec, years: tuple[int, ...]) -> pd.DataFrame:
    META_DIR.mkdir(parents=True, exist_ok=True)
    path = Path(args.metadata_csv) if args.metadata_csv else metadata_path(spec, years)
    if args.skip_query:
        if not path.exists():
            raise FileNotFoundError(f"metadata CSV not found: {path}")
        df = pd.read_csv(path)
        if args.max_rawdata_links is not None:
            df = df.head(int(args.max_rawdata_links)).copy()
        return df
    print(f"=== EEA DISCODATA metadata query {spec.scale_id} ===", flush=True)
    df = query_rawdata_links(
        spec.countries,
        years,
        page_size=args.page_size,
        timeout=args.timeout,
        retries=args.retries,
        sleep=args.sleep,
        insecure_ssl=args.insecure_ssl,
    )
    if df.empty:
        raise RuntimeError(f"no EEA PM2.5 hourly RawData links for countries={spec.countries}")
    if args.max_rawdata_links is not None:
        df = df.head(int(args.max_rawdata_links)).copy()
    df.to_csv(path, index=False)
    print(f"  rawdata links: {len(df)} unique parquet URLs -> {relative(path)}", flush=True)
    return df


def local_parquet_path(raw_root: Path, row: pd.Series) -> Path:
    country = safe_token(str(row.get("CountryCode", "")).strip() or "country")
    sampling = safe_token(row.get("SamplingPoint", "sampling"))
    station = safe_token(row.get("AirQualityStationEoICode", "station"))
    url_tail = safe_token(Path(urllib.parse.urlparse(str(row["RawData"])).path).name)
    if not url_tail.endswith(".parquet"):
        url_tail = f"{url_tail}.parquet"
    return raw_root / country / f"{station}__{sampling}__{url_tail}"


def download_one(
    url: str,
    out: Path,
    *,
    refresh: bool,
    timeout: int,
    retries: int,
    sleep: float,
    insecure_ssl: bool = False,
) -> tuple[str, int, str]:
    if out.exists() and out.stat().st_size > 0 and not refresh:
        return "cached", int(out.stat().st_size), ""
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    last_err = ""
    context = ssl._create_unverified_context() if insecure_ssl else None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "sensing-compressibility/1.0"})
            with urllib.request.urlopen(req, timeout=timeout, context=context) as resp, tmp.open("wb") as f:
                while True:
                    chunk = resp.read(1024 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
            tmp.replace(out)
            return "downloaded", int(out.stat().st_size), ""
        except Exception as exc:
            last_err = str(exc)
            if tmp.exists():
                tmp.unlink()
            if attempt < retries:
                time.sleep(sleep * attempt)
    return "failed", 0, last_err


def download_rawdata(metadata: pd.DataFrame, args: argparse.Namespace, spec: ScaleSpec, years: tuple[int, ...]) -> pd.DataFrame:
    raw_root = RAW_DIR / "all_scales" / f"{min(years)}_{max(years)}"
    records = [row for _, row in metadata.iterrows()]

    def one(row: pd.Series) -> dict:
        url = str(row["RawData"])
        out = local_parquet_path(raw_root, row)
        status, size, error = download_one(
            url,
            out,
            refresh=args.refresh_downloads,
            timeout=args.timeout,
            retries=args.retries,
            sleep=args.sleep,
            insecure_ssl=args.insecure_ssl,
        )
        rec = row.to_dict()
        rec.update({
            "local_path": relative(out),
            "download_status": status,
            "download_bytes": size,
            "download_error": error,
        })
        if status == "failed" and args.fail_fast:
            raise RuntimeError(f"failed downloading {url}: {error}")
        return rec

    if args.download_jobs == 1:
        rows: list[dict] = []
        iterator = records
        try:
            from tqdm.auto import tqdm

            iterator = tqdm(records, total=len(records), unit="file", desc=f"EEA download {spec.scale_id}")
        except Exception:
            pass
        for row in iterator:
            rows.append(one(row))
    else:
        rows = []
        try:
            from tqdm.auto import tqdm
        except Exception:
            tqdm = None
        with ThreadPoolExecutor(max_workers=int(args.download_jobs)) as pool:
            futures = [pool.submit(one, row) for row in records]
            iterator = as_completed(futures)
            if tqdm is not None:
                iterator = tqdm(iterator, total=len(futures), unit="file", desc=f"EEA download {spec.scale_id}")
            completed = 0
            for fut in iterator:
                rows.append(fut.result())
                completed += 1
                if tqdm is None and (completed == 1 or completed % 25 == 0 or completed == len(futures)):
                    print(f"  EEA download {spec.scale_id}: {completed}/{len(futures)} files", flush=True)
    manifest = pd.DataFrame(rows)
    path = download_manifest_path(spec, years)
    path.parent.mkdir(parents=True, exist_ok=True)
    manifest.to_csv(path, index=False)
    counts = manifest["download_status"].value_counts().to_dict()
    print(f"  download manifest: {relative(path)} statuses={counts}", flush=True)
    return manifest


def require_parquet_engine() -> None:
    try:
        import pyarrow  # noqa: F401

        return
    except Exception:
        pass
    try:
        import fastparquet  # noqa: F401

        return
    except Exception:
        pass
    raise RuntimeError(
        "Reading EEA RawData parquet files requires pyarrow or fastparquet. "
        "Install one of them in the execution environment before cache construction."
    )


def norm_name(name: object) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(name).lower())


def resolve_column(df: pd.DataFrame, aliases: tuple[str, ...], *, required: bool) -> str | None:
    by_norm = {norm_name(c): c for c in df.columns}
    for alias in aliases:
        col = by_norm.get(norm_name(alias))
        if col is not None:
            return col
    if required:
        raise KeyError(f"none of columns {aliases!r} found in parquet columns={list(df.columns)!r}")
    return None


def validity_mask(values: pd.Series | None, mode: str) -> np.ndarray:
    if values is None or mode == "none":
        return np.ones(0, dtype=bool)
    s = values.astype(str).str.strip().str.lower()
    if mode == "strict":
        return s.isin({"1", "true", "valid", "v", "y", "verified"}).to_numpy()
    bad = {"0", "false", "invalid", "i", "n", "notvalid", "nan", "none", ""}
    return (~s.isin(bad)).to_numpy()


def parquet_to_hourly_series(
    parquet_path: Path,
    row: pd.Series,
    dates: pd.DatetimeIndex,
    args: argparse.Namespace,
) -> tuple[np.ndarray, dict]:
    df = pd.read_parquet(parquet_path)
    time_col = resolve_column(df, ("Start", "DatetimeBegin", "DateTimeBegin", "datetime_begin", "time", "date"), required=True)
    value_col = resolve_column(df, ("Concentration", "AirPollutionLevel", "Value", "value"), required=True)
    sampling_col = resolve_column(df, ("SamplingPoint", "sampling_point"), required=False)
    validity_col = resolve_column(df, ("Validity", "validity"), required=False)
    verification_col = resolve_column(df, ("Verification", "verification"), required=False)

    if sampling_col is not None and str(row.get("SamplingPoint", "")):
        target = str(row.get("SamplingPoint", ""))
        sub = df[df[sampling_col].astype(str) == target].copy()
        if len(sub):
            df = sub

    ts = pd.to_datetime(df[time_col], errors="coerce", utc=True)
    ts = ts.dt.tz_convert(None).dt.floor("h")
    value = pd.to_numeric(df[value_col], errors="coerce")
    mask = ts.notna().to_numpy() & np.isfinite(value.to_numpy(dtype=np.float64, na_value=np.nan))
    if validity_col is not None:
        vmask = validity_mask(df[validity_col], args.validity_filter)
        if len(vmask) == len(mask):
            mask &= vmask
    if verification_col is not None and args.reject_unverified:
        ver = pd.to_numeric(df[verification_col], errors="coerce")
        mask &= (ver.fillna(0).to_numpy() > 0)
    mask &= value.to_numpy(dtype=np.float64, na_value=np.nan) >= args.min_value
    mask &= value.to_numpy(dtype=np.float64, na_value=np.nan) <= args.max_value

    if not np.any(mask):
        arr = np.full(len(dates), np.nan, dtype=np.float32)
    else:
        s = pd.Series(value.to_numpy(dtype=np.float64)[mask], index=ts[mask])
        s = s[(s.index >= dates[0]) & (s.index <= dates[-1])]
        s = s.groupby(level=0).mean()
        arr = s.reindex(dates).to_numpy(dtype=np.float32)

    meta = {
        "n_rows_raw": int(len(df)),
        "n_valid_rows": int(np.isfinite(arr).sum()),
        "completeness": float(np.isfinite(arr).mean()),
    }
    return arr, meta


def build_or_load_series(manifest: pd.DataFrame, args: argparse.Namespace, spec: ScaleSpec, years: tuple[int, ...]) -> pd.DataFrame:
    require_parquet_engine()
    dates = hourly_index()
    series_root = SERIES_DIR / spec.scope_label / f"{min(years)}_{max(years)}"
    manifest_rows: list[dict] = []
    usable = manifest[manifest["download_status"].isin(["cached", "downloaded"])].copy()
    iterator = usable.iterrows()
    try:
        from tqdm.auto import tqdm

        iterator = tqdm(iterator, total=len(usable), unit="station", desc=f"EEA series {spec.scale_id}")
    except Exception:
        pass
    for _, row in iterator:
        parquet_path = REPO_ROOT / str(row["local_path"])
        sampling = safe_token(row.get("SamplingPoint", parquet_path.stem))
        series_path = series_root / f"{sampling}.npz"
        if series_path.exists() and not args.refresh_series:
            try:
                z = np.load(series_path)
                completeness = float(z["completeness"])
                n_valid = int(z["n_valid"])
                rec = row.to_dict()
                rec.update({
                    "series_path": relative(series_path),
                    "series_status": "cached",
                    "series_completeness": completeness,
                    "series_valid_hours": n_valid,
                    "series_error": "",
                })
                manifest_rows.append(rec)
                continue
            except Exception:
                pass
        try:
            values, info = parquet_to_hourly_series(parquet_path, row, dates, args)
            series_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = series_path.with_suffix(".npz.tmp")
            with open(tmp, "wb") as f:
                np.savez_compressed(
                    f,
                    values=values.astype(np.float32, copy=False),
                    completeness=np.asarray(info["completeness"], dtype=np.float64),
                    n_valid=np.asarray(info["n_valid_rows"], dtype=np.int64),
                )
            tmp.replace(series_path)
            rec = row.to_dict()
            rec.update({
                "series_path": relative(series_path),
                "series_status": "built",
                "series_completeness": info["completeness"],
                "series_valid_hours": info["n_valid_rows"],
                "series_error": "",
            })
        except Exception as exc:
            rec = row.to_dict()
            rec.update({
                "series_path": "",
                "series_status": "failed",
                "series_completeness": 0.0,
                "series_valid_hours": 0,
                "series_error": str(exc),
            })
            if args.fail_fast:
                raise
        manifest_rows.append(rec)

    out = pd.DataFrame(manifest_rows)
    path = series_manifest_path(spec, years)
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(path, index=False)
    counts = out["series_status"].value_counts().to_dict() if len(out) else {}
    print(f"  series manifest: {relative(path)} statuses={counts}", flush=True)
    return out


def max_consecutive_missing(values: np.ndarray) -> int:
    missing = ~np.isfinite(values)
    if not np.any(missing):
        return 0
    padded = np.concatenate(([False], missing, [False]))
    changes = np.diff(padded.astype(np.int8, copy=False))
    starts = np.flatnonzero(changes == 1)
    ends = np.flatnonzero(changes == -1)
    if len(starts) == 0:
        return 0
    return int(np.max(ends - starts))


def station_key(row: pd.Series) -> str:
    key = str(row.get("AirQualityStationEoICode", "")).strip()
    if not key or key.lower() in {"nan", "none"}:
        key = str(row.get("AirQualityStation", "")).strip()
    if not key or key.lower() in {"nan", "none"}:
        key = str(row.get("SamplingPoint", "")).strip()
    return key


def load_station_candidates(
    series_manifest: pd.DataFrame,
    args: argparse.Namespace,
    *,
    load_arrays: bool,
) -> tuple[pd.DataFrame, dict[str, np.ndarray]]:
    usable = series_manifest[series_manifest["series_status"].isin(["cached", "built"])].copy()
    if usable.empty:
        return pd.DataFrame(), {}
    usable["Latitude"] = pd.to_numeric(usable["Latitude"], errors="coerce")
    usable["Longitude"] = pd.to_numeric(usable["Longitude"], errors="coerce")
    usable["series_completeness"] = pd.to_numeric(usable["series_completeness"], errors="coerce")
    usable["series_valid_hours"] = pd.to_numeric(usable["series_valid_hours"], errors="coerce").fillna(0).astype(int)
    usable = usable[
        np.isfinite(usable["Latitude"])
        & np.isfinite(usable["Longitude"])
        & usable["series_path"].fillna("").astype(str).ne("")
    ].copy()
    if usable.empty:
        return pd.DataFrame(), {}
    usable["_station_key"] = usable.apply(station_key, axis=1)
    usable = usable[usable["_station_key"].astype(str).str.len() > 0].copy()

    records: list[dict] = []
    arrays: dict[str, np.ndarray] = {}
    for key, group in usable.groupby("_station_key", sort=True):
        group = group.sort_values(["series_completeness", "series_valid_hours"], ascending=[False, False])
        rep = group.iloc[0]
        loaded: list[np.ndarray] = []
        used_rows: list[pd.Series] = []
        for _, row in group.iterrows():
            try:
                z = np.load(REPO_ROOT / str(row["series_path"]))
                values = z["values"].astype(np.float64, copy=False)
            except Exception:
                continue
            loaded.append(values)
            used_rows.append(row)
            if args.station_aggregation == "best_sampling":
                break
        if not loaded:
            continue

        if args.station_aggregation == "station_mean" and len(loaded) > 1:
            stack = np.vstack(loaded)
            finite = np.isfinite(stack)
            sums = np.nansum(stack, axis=0)
            counts = finite.sum(axis=0)
            values = np.full(stack.shape[1], np.nan, dtype=np.float64)
            np.divide(sums, counts, out=values, where=counts > 0)
        else:
            values = loaded[0].astype(np.float64, copy=False)

        completeness = float(np.isfinite(values).mean())
        max_gap = max_consecutive_missing(values)
        sampling_points = [str(r.get("SamplingPoint", "")) for r in used_rows]
        rec = rep.to_dict()
        rec.update({
            "node_id": str(key),
            "sampling_point": sampling_points[0] if sampling_points else str(key),
            "sampling_points": ";".join(sampling_points),
            "n_sampling_points_merged": int(len(loaded)),
            "station_aggregation": args.station_aggregation,
            "merged_completeness": completeness,
            "merged_valid_hours": int(np.isfinite(values).sum()),
            "max_gap_hours": int(max_gap),
        })
        records.append(rec)
        if load_arrays:
            arrays[str(key)] = values

    out = pd.DataFrame(records)
    if not out.empty:
        out = out.sort_values(["node_id"]).reset_index(drop=True)
    return out, arrays


def filter_station_candidates(candidates: pd.DataFrame, *, min_completeness: float, max_gap_hours: int) -> pd.DataFrame:
    if candidates.empty:
        return candidates
    keep = pd.to_numeric(candidates["merged_completeness"], errors="coerce") >= min_completeness
    if max_gap_hours and max_gap_hours > 0:
        keep &= pd.to_numeric(candidates["max_gap_hours"], errors="coerce") <= int(max_gap_hours)
    return candidates[keep].copy()


def sensitivity_path(spec: ScaleSpec, years: tuple[int, ...]) -> Path:
    return META_DIR / f"{spec.scale_id}_{min(years)}_{max(years)}_station_filter_sensitivity.csv"


def parse_float_list(text: str) -> list[float]:
    vals: list[float] = []
    for item in str(text).split(","):
        item = item.strip()
        if item:
            vals.append(float(item))
    return vals


def write_station_filter_sensitivity(
    candidates: pd.DataFrame,
    args: argparse.Namespace,
    spec: ScaleSpec,
    years: tuple[int, ...],
) -> Path:
    thresholds = parse_float_list(args.sensitivity_thresholds)
    rows: list[dict] = []
    gap_options: list[int] = []
    if args.max_gap_hours and args.max_gap_hours > 0:
        gap_options.append(int(args.max_gap_hours))
    gap_options.append(0)
    for threshold in thresholds:
        for gap in gap_options:
            sub = filter_station_candidates(candidates, min_completeness=threshold, max_gap_hours=gap)
            rows.append({
                "scale_id": spec.scale_id,
                "station_aggregation": args.station_aggregation,
                "min_completeness": threshold,
                "max_gap_hours": gap if gap > 0 else "unlimited",
                "N": int(len(sub)),
                "candidate_physical_stations": int(len(candidates)),
                "available_sampling_series": int(getattr(args, "_available_sampling_series", len(candidates))),
                "mean_completeness": float(sub["merged_completeness"].mean()) if len(sub) else np.nan,
                "median_completeness": float(sub["merged_completeness"].median()) if len(sub) else np.nan,
                "median_max_gap_hours": float(sub["max_gap_hours"].median()) if len(sub) else np.nan,
                "p95_max_gap_hours": float(sub["max_gap_hours"].quantile(0.95)) if len(sub) else np.nan,
            })
    out = pd.DataFrame(rows)
    path = sensitivity_path(spec, years)
    path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(path, index=False)
    print(f"  station-filter sensitivity: {relative(path)}", flush=True)
    print(out.to_string(index=False), flush=True)
    return path


def build_signal_matrix(
    series_manifest: pd.DataFrame,
    args: argparse.Namespace,
) -> tuple[np.ndarray, pd.DataFrame, pd.Series, pd.DatetimeIndex, pd.DataFrame, pd.DataFrame, Path]:
    candidates, arrays_by_node = load_station_candidates(series_manifest, args, load_arrays=True)
    args._available_sampling_series = int(series_manifest["series_status"].isin(["cached", "built"]).sum())
    sensitivity_csv = write_station_filter_sensitivity(candidates, args, SCALES[args.scale], parse_years(args.years))
    selected = filter_station_candidates(
        candidates,
        min_completeness=args.min_completeness,
        max_gap_hours=args.max_gap_hours,
    )
    if args.max_sites is not None:
        selected = selected.sort_values("merged_completeness", ascending=False).head(args.max_sites).copy()
    if selected.empty:
        raise RuntimeError(
            f"no EEA stations pass min_completeness={args.min_completeness:g} "
            f"and max_gap_hours={args.max_gap_hours}"
        )

    dates = hourly_index()
    cols = []
    matrix_arrays = []
    for _, row in selected.iterrows():
        node_id = str(row["node_id"])
        matrix_arrays.append(arrays_by_node[node_id].astype(np.float64, copy=False))
        cols.append(node_id)
    frame = pd.DataFrame(np.vstack(matrix_arrays).T, index=dates, columns=cols)
    completeness = frame.notna().mean(axis=0)
    limit = int(args.max_gap_hours) if args.max_gap_hours and args.max_gap_hours > 0 else None
    frame = frame.interpolate(axis=0, limit=limit, limit_direction="both")
    keep = frame.columns[frame.notna().all(axis=0)]
    keep.name = "node_id"
    frame = frame[keep]
    selected = selected.set_index("node_id").loc[keep].reset_index()
    if "node_id" not in selected.columns and "index" in selected.columns:
        selected = selected.rename(columns={"index": "node_id"})
    coords = pd.DataFrame({
        "node_id": selected["node_id"].astype(str).to_numpy(),
        "station_eoi_code": selected["AirQualityStationEoICode"].astype(str).to_numpy(),
        "sampling_point": selected["sampling_point"].astype(str).to_numpy(),
        "sampling_points": selected["sampling_points"].astype(str).to_numpy(),
        "n_sampling_points_merged": selected["n_sampling_points_merged"].to_numpy(dtype=np.int64),
        "station_name": selected.get("AQStationName", pd.Series([""] * len(selected))).astype(str).to_numpy(),
        "country_code": selected["CountryCode"].astype(str).str.strip().to_numpy(),
        "latitude": pd.to_numeric(selected["Latitude"], errors="coerce").to_numpy(dtype=np.float64),
        "longitude": pd.to_numeric(selected["Longitude"], errors="coerce").to_numpy(dtype=np.float64),
        "unit": selected.get("UnitOfAirpollutionLevel", pd.Series(["ug/m3"] * len(selected))).astype(str).to_numpy(),
        "completeness": completeness.loc[keep].to_numpy(dtype=np.float64),
        "max_gap_hours": selected["max_gap_hours"].to_numpy(dtype=np.int64),
    }).set_index("node_id")
    return frame.to_numpy(dtype=np.float64), coords, completeness.loc[keep], dates, candidates, selected, sensitivity_csv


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


def update_registry(args: argparse.Namespace, spec: ScaleSpec, cache_path: Path, N: int, T: int) -> None:
    if not args.update_registry:
        return
    rows: list[dict[str, str]]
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
        "temporal_scope": "2018-01-01..2024-12-31",
        "notes": (
            "European nine-scale air main branch; EEA DISCODATA hourly PM2.5; "
            f"station_aggregation={args.station_aggregation}; "
            f"min_completeness={args.min_completeness:g}; "
            f"max_gap_hours={args.max_gap_hours}; "
            f"preprocessing_tag={preprocessing_tag(args)}; countries={','.join(spec.countries)}"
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

    metadata = query_or_load_metadata(args, spec, years)
    if args.metadata_only:
        return metadata_path(spec, years)

    if args.no_download:
        manifest_path = download_manifest_path(spec, years)
        if not manifest_path.exists():
            raise FileNotFoundError(f"download manifest not found: {manifest_path}")
        download_manifest = pd.read_csv(manifest_path)
    else:
        download_manifest = download_rawdata(metadata, args, spec, years)
    if args.download_only:
        return download_manifest_path(spec, years)

    series_manifest = build_or_load_series(download_manifest, args, spec, years)
    if args.profile_only:
        station_candidates, _ = load_station_candidates(series_manifest, args, load_arrays=False)
        args._available_sampling_series = int(series_manifest["series_status"].isin(["cached", "built"]).sum())
        sensitivity_csv = write_station_filter_sensitivity(station_candidates, args, spec, years)
        selected = filter_station_candidates(
            station_candidates,
            min_completeness=args.min_completeness,
            max_gap_hours=args.max_gap_hours,
        )
        print(
            f"profile-only done: selected N={len(selected)}, T={len(hourly_index())}, "
            f"sensitivity={relative(sensitivity_csv)}",
            flush=True,
        )
        return sensitivity_csv
    X_raw, coords, completeness, dates, station_candidates, selected_stations, sensitivity_csv = build_signal_matrix(series_manifest, args)
    X = X_raw - X_raw.mean(axis=0, keepdims=True)
    T, N = X.shape
    print(
        f"=== EEA hourly PM2.5 cache {spec.scale_id} ===\n"
        f"  X_raw physical signal: T={T}, N={N}, completeness mean={completeness.mean():.3f}",
        flush=True,
    )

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
        print(f"  dependency graph sample: {X_dep.shape[0]}/{X.shape[0]} regular hourly rows", flush=True)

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
        "X_raw": X_raw,
        "coords": coords,
        "dates": dates,
        "W_road": None,
        "W_dist": W_dist,
        "W_corr": W_corr,
        "W_mi": W_mi,
        "W_gran": W_gran,
        "W_layer5": W_layer5,
        "meta": {
            "system": "eea",
            "scale_id": spec.scale_id,
            "scope": spec.scope_label,
            "source": "EEA DISCODATA AirQualityDataFlows.latest.AirQualityStatistics RawData parquet",
            "discodata_sql_endpoint": DISCODATA_SQL_ENDPOINT,
            "pollutant": "PM2.5",
            "pollutant_code": POLLUTANT_CODE,
            "observation_frequency": "hour",
            "sampling": "hourly",
            "temporal_scope": f"{dates[0]}..{dates[-1]}",
            "countries": list(spec.countries),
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
            "N_before_completeness": int(len(series_manifest)),
            "candidate_physical_stations": int(len(station_candidates)),
            "selected_physical_stations": int(len(selected_stations)),
            "N": int(N),
            "T": int(T),
            "min_completeness": float(args.min_completeness),
            "max_gap_hours": int(args.max_gap_hours),
            "station_aggregation": args.station_aggregation,
            "interpolation": (
                "physical-station merged signal; post-filter linear interpolation "
                f"with max_gap_hours={args.max_gap_hours}"
            ),
            "metadata_manifest": relative(metadata_path(spec, years)),
            "download_manifest": relative(download_manifest_path(spec, years)),
            "series_manifest": relative(series_manifest_path(spec, years)),
            "station_filter_sensitivity": relative(sensitivity_csv),
        },
    }
    tmp = out.with_suffix(out.suffix + ".tmp")
    with open(tmp, "wb") as f:
        pickle.dump(cache, f, protocol=pickle.HIGHEST_PROTOCOL)
    tmp.replace(out)
    print(f"  cached: {relative(out)} ({out.stat().st_size / 1024 / 1024:.1f} MB)", flush=True)
    update_registry(args, spec, out, N=N, T=T)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale", choices=sorted(SCALES), required=True)
    parser.add_argument("--years", default="2018-2024")
    parser.add_argument("--metadata-csv", default=None, help="Use or write a specific RawData-link metadata CSV.")
    parser.add_argument("--skip-query", action="store_true", help="Read existing metadata CSV instead of querying DISCODATA.")
    parser.add_argument("--metadata-only", action="store_true")
    parser.add_argument("--max-rawdata-links", type=int, default=None, help="Smoke-test cap before RawData download.")
    parser.add_argument("--no-download", action="store_true", help="Use an existing download manifest.")
    parser.add_argument("--download-only", action="store_true")
    parser.add_argument("--download-jobs", type=int, default=1)
    parser.add_argument("--refresh-downloads", action="store_true")
    parser.add_argument("--refresh-series", action="store_true")
    parser.add_argument("--page-size", type=int, default=50000)
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--retries", type=int, default=4)
    parser.add_argument("--sleep", type=float, default=1.0)
    parser.add_argument(
        "--insecure-ssl",
        action="store_true",
        help="Disable SSL certificate verification for EEA HTTPS requests. Use only on SSL-intercepted HPC networks.",
    )
    parser.add_argument("--fail-fast", action="store_true")
    parser.add_argument(
        "--station-aggregation",
        choices=["station_mean", "best_sampling"],
        default="station_mean",
        help="How to combine multiple EEA SamplingPoint/dataGroup streams at the same physical station.",
    )
    parser.add_argument("--min-completeness", type=float, default=0.50)
    parser.add_argument(
        "--max-gap-hours",
        type=int,
        default=24 * 30,
        help="Drop stations whose merged series has a longer consecutive missing gap; 0 disables this check.",
    )
    parser.add_argument(
        "--sensitivity-thresholds",
        default="0.70,0.50,0.20",
        help="Comma-separated completeness thresholds for station-count sensitivity reporting.",
    )
    parser.add_argument("--profile-only", action="store_true", help="Stop after station aggregation/filter diagnostics.")
    parser.add_argument("--max-sites", type=int, default=None, help="Smoke-test cap after completeness filtering.")
    parser.add_argument("--validity-filter", choices=["loose", "strict", "none"], default="loose")
    parser.add_argument("--reject-unverified", action="store_true")
    parser.add_argument("--min-value", type=float, default=0.0)
    parser.add_argument("--max-value", type=float, default=5000.0)
    parser.add_argument("--k", type=int, default=8)
    parser.add_argument("--sigma-km", type=float, default=50.0)
    parser.add_argument("--mi-screen-k", type=int, default=100)
    parser.add_argument("--mi-neighbors", type=int, default=5)
    parser.add_argument("--mi-batch-size", type=int, default=16)
    parser.add_argument("--granger-screen-k", type=int, default=100)
    parser.add_argument("--granger-max-lag", type=int, default=3)
    parser.add_argument("--granger-alpha", type=float, default=0.05)
    parser.add_argument("--granger-batch-size", type=int, default=8)
    parser.add_argument("--dependence-max-rows", type=int, default=0, help="0 uses all rows for MI/Granger; set e.g. 20000 for hourly stress tests.")
    parser.add_argument("--layer5-min-hours", type=int, default=24 * 7)
    parser.add_argument("--n-jobs", type=int, default=-1)
    parser.add_argument("--update-registry", action="store_true")
    args = parser.parse_args()

    out = build_cache(args)
    if out:
        print(f"done: {out}", flush=True)


if __name__ == "__main__":
    main()
