"""EEA physical-station training prefixes; reuse the unchanged EPA boundary core."""
from __future__ import annotations

import ast
import csv
from pathlib import Path, PurePosixPath
import struct
import zipfile

import numpy as np

import stage1b_epa_calendar_boundary_core_20261017 as core


SCHEMA = "stage1b_eea_germany_calendar_boundary_20261017_r1"
SOURCE_ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris")
SERIES_RELATIVE = PurePosixPath("data/eea/series/pm25_hourly_2018_2024/germany_L0/2018_2024")
MANIFEST = SOURCE_ROOT / "data/eea/metadata/eea_hourly_pm25_germany_L0_2018_2024_series_manifest.csv"
SOURCE_ROWS = 61368
TRAINING_ROWS = 35064
EXPECTED_METADATA_ROWS = 476
EXPECTED_PHYSICAL_STATIONS = 375
UNIT = "ug/m3"
SOURCE_FILTER = {
    "source": "retained_cached_uninterpolated_sampling_point_series",
    "precise_original_validity_and_value_filter_arguments_observed": False,
    "new_validity_or_value_filter_applied": False,
    "strict_validity_filter_claimed": False,
}
CALENDAR_BINDING = {
    "producer": "eea_pm25_hourly_cache.hourly_index/parquet_to_hourly_series",
    "start": "2018-01-01T00", "end_exclusive": "2025-01-01T00",
    "frequency": "hour", "time_basis": "UTC",
    "stored_timestamp_member_present": False,
    "calendar_derived_from_original_producer_contract": True,
}


def decode_training_prefix(stream) -> np.ndarray:
    """Decode only the fixed training prefix of the observed NumPy-v1 member."""
    if stream.read(8) != b"\x93NUMPY\x01\x00":
        raise ValueError("EEA original values member has a different NumPy header version")
    size_bytes = stream.read(2)
    if len(size_bytes) != 2:
        raise ValueError("EEA original values header is incomplete")
    size = struct.unpack("<H", size_bytes)[0]
    if size > 4096:
        raise ValueError("EEA original values header exceeds the observed format bound")
    raw_header = stream.read(size)
    if len(raw_header) != size:
        raise ValueError("EEA original values header is incomplete")
    header = ast.literal_eval(raw_header.decode("latin1").strip())
    if header != {"descr": "<f4", "fortran_order": False, "shape": (SOURCE_ROWS,)}:
        raise ValueError("EEA original values must be a 61368-hour little-endian float32 vector")
    prefix = stream.read(TRAINING_ROWS * 4)
    if len(prefix) != TRAINING_ROWS * 4:
        raise ValueError("EEA training prefix is incomplete")
    # No read of the remaining values and no access to completeness/n_valid.
    values = np.frombuffer(prefix, dtype="<f4").astype(np.float64)
    if np.any(np.isinf(values)):
        raise ValueError("EEA training prefix contains infinity")
    return values


def read_training_prefix(path: Path) -> np.ndarray:
    with zipfile.ZipFile(path) as archive:
        with archive.open("values.npy") as stream:
            return decode_training_prefix(stream)


def group_sampling_rows(rows: list[dict]) -> tuple[dict, int]:
    """Bind physical identity/coordinates before reading any observation values."""
    grouped, seen = {}, {}
    duplicates = 0
    for row in rows:
        if row["series_status"] not in ("cached", "built"):
            raise ValueError("EEA fixed manifest contains a non-cached/non-built sampling row")
        station = row["AirQualityStationEoICode"].strip()
        sampling = row["SamplingPoint"].strip()
        if not station or not sampling or station.lower() in ("nan", "none"):
            raise ValueError("EEA observed EoI station or SamplingPoint identity is absent")
        coordinates = (float(row["Latitude"]), float(row["Longitude"]))
        if not np.all(np.isfinite(coordinates)):
            raise ValueError("EEA physical station coordinates are not finite")
        if row["UnitOfAirpollutionLevel"].strip() != UNIT or row["observationFrequency"].strip() != "hour":
            raise ValueError("EEA source unit or observation frequency differs from the observed mapping")
        path = PurePosixPath(row["series_path"])
        if path.parent != SERIES_RELATIVE or path.suffix != ".npz":
            raise ValueError("EEA sampling file is outside the fixed original series directory")
        identity = (station, coordinates, path.as_posix())
        if sampling in seen:
            if seen[sampling] != identity:
                raise ValueError("EEA duplicate SamplingPoint has conflicting station/file metadata")
            duplicates += 1
            continue
        seen[sampling] = identity
        group = grouped.setdefault(station, {"coordinates": coordinates, "sampling": []})
        if group["coordinates"] != coordinates:
            raise ValueError("EEA sampling streams disagree on their physical station coordinates")
        group["sampling"].append((sampling, path.as_posix()))
    for group in grouped.values():
        group["sampling"].sort()
    return grouped, duplicates


def station_training_means(grouped: dict, source_root: Path = SOURCE_ROOT):
    """Average simultaneously available SamplingPoint values at each station."""
    ids = sorted(grouped)
    columns, coordinates = [], []
    for station in ids:
        group = grouped[station]
        sums = np.zeros(TRAINING_ROWS, dtype=np.float64)
        counts = np.zeros(TRAINING_ROWS, dtype=np.int32)
        for _, relative in group["sampling"]:
            values = read_training_prefix(source_root / relative)
            present = np.isfinite(values)
            sums[present] += values[present]
            counts[present] += 1
        values = np.full(TRAINING_ROWS, np.nan, dtype=np.float64)
        np.divide(sums, counts, out=values, where=counts > 0)
        columns.append(values)
        coordinates.append(group["coordinates"])
    return (np.column_stack(columns), np.asarray(ids, dtype="U"),
            np.asarray(coordinates, dtype=np.float64))


def load_training_source():
    with MANIFEST.open("r", encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    grouped, duplicates = group_sampling_rows(rows)
    if len(rows) != EXPECTED_METADATA_ROWS or len(grouped) != EXPECTED_PHYSICAL_STATIONS:
        raise ValueError("EEA fixed observed 476-row/375-physical-station source mapping differs")
    values, ids, coordinates = station_training_means(grouped)
    # Timestamps are implied by the original producer; no timestamp array is
    # stored in its NPZ format. This constructs a calendar, not observations.
    calendar = np.arange(np.datetime64(core.START), np.datetime64(core.END), np.timedelta64(1, "h"))
    roles = core.calendar_roles(calendar)
    if len(calendar) != SOURCE_ROWS or roles["training"]["count"] != TRAINING_ROWS:
        raise ValueError("EEA original producer calendar and shared boundary contract differ")
    facts = dict(metadata_rows=len(rows), physical_stations=len(ids),
                 unique_sampling_points=sum(len(group["sampling"]) for group in grouped.values()),
                 duplicate_sampling_rows_not_reweighted=duplicates,
                 station_aggregation="simultaneously_available_sampling_point_mean",
                 physical_identity="AirQualityStationEoICode", source_unit=UNIT,
                 source_filter=SOURCE_FILTER, calendar_binding=CALENDAR_BINDING)
    return values, calendar[:TRAINING_ROWS], ids, coordinates, roles, facts
