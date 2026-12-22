"""Build a leakage-safe PeMS D04 L1 Stage 2 boundary from fixed raw files.

The fixed observation window is 2026-04-13 through 2026-05-10 at five-minute
resolution.  Weeks 1--2 determine detector eligibility, every preprocessing
statistic, and the graph-fitting signal.  Week 3 is validation and week 4 is a
future holdout.  Validation or future observations never alter the detector
universe, training values, training preprocessing, or the training-graph
manifest.

The default invocation only verifies the exact source inventory.  ``--write``
is restricted to the project HPC account on node001--node007 and requires the
caller's reviewed SHA-256 of this script.  Writes are exclusive, inode-checked,
and never resumed, replaced, forced, or cleaned up after ambiguity.  The
future package is preparatory: directory separation is explicitly *not* an OS
isolation claim, and no model evaluation is performed here.
"""

from __future__ import annotations

import argparse
import getpass
import gzip
import hashlib
import io
import json
import math
import os
import socket
import stat
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
SOURCE_DIR = REPO_ROOT / "data/pems"
DEFAULT_OUTPUT = REPO_ROOT / "data/stage2_pems_l1_raw_boundary_v1"
CONTRACT = "stage2_pems_l1_raw_boundary_materialization_v1"
SCALE_ID = "pems_d4_all_mainline_L1"
START_DATE = "2026-04-13"
TRAIN_END_DATE = "2026-04-26"
VALIDATION_START_DATE = "2026-04-27"
VALIDATION_END_DATE = "2026-05-03"
FUTURE_START_DATE = "2026-05-04"
END_DATE = "2026-05-10"
ROWS_PER_DAY = 288
TRAIN_DAYS = 14
VALIDATION_DAYS = 7
FUTURE_DAYS = 7
SAMPLING_SECONDS = 300
TRAIN_ROWS = TRAIN_DAYS * ROWS_PER_DAY
VALIDATION_ROWS = VALIDATION_DAYS * ROWS_PER_DAY
FUTURE_ROWS = FUTURE_DAYS * ROWS_PER_DAY
ELIGIBILITY_MIN_FULLY_OBSERVED_FRACTION = 0.70
FULLY_OBSERVED_PERCENT = 100.0
MIN_SCALE = 1e-12
SPLIT_POLICY = {
    "schema": "fixed_chronological_2_1_1_weeks_v1",
    "scale_id": SCALE_ID,
    "sampling_seconds": SAMPLING_SECONDS,
    "train_dates_inclusive": [START_DATE, TRAIN_END_DATE],
    "validation_dates_inclusive": [VALIDATION_START_DATE, VALIDATION_END_DATE],
    "future_dates_inclusive": [FUTURE_START_DATE, END_DATE],
    "train_rows": TRAIN_ROWS,
    "validation_rows": VALIDATION_ROWS,
    "future_rows": FUTURE_ROWS,
}


class ContractError(RuntimeError):
    """A source, execution context, or output violates the fixed contract."""


class PartialArtifactError(ContractError):
    """One output file exists but its final identity is uncertain."""

    def __init__(self, path: Path, cause: BaseException) -> None:
        super().__init__(
            f"artifact is UNKNOWN_OR_PARTIAL at {path}: "
            f"{type(cause).__name__}: {cause}; preserve it and do not retry"
        )
        self.path = path


class PartialMaterializationError(ContractError):
    """The output root exists and must be preserved for reconciliation."""

    def __init__(self, root: Path, cause: BaseException) -> None:
        super().__init__(
            f"materialization is UNKNOWN_OR_PARTIAL at {root}: "
            f"{type(cause).__name__}: {cause}; preserve the entire root and do not retry"
        )
        self.root = root


@dataclass(frozen=True, slots=True)
class SourceSpec:
    relative_path: str
    byte_count: int
    sha256: str
    role: str
    date: str | None = None

    def __post_init__(self) -> None:
        if not self.relative_path or Path(self.relative_path).is_absolute():
            raise ContractError("source path must be non-empty and repository-relative")
        if self.byte_count <= 0:
            raise ContractError("source byte count must be positive")
        require_sha256(self.sha256, "source SHA-256")
        if self.role not in {"metadata", "training", "validation", "future"}:
            raise ContractError(f"unsupported source role: {self.role}")
        if self.role == "metadata" and self.date is not None:
            raise ContractError("metadata source must not have an observation date")
        if self.role != "metadata" and self.date is None:
            raise ContractError("daily source requires an observation date")


@dataclass(frozen=True, slots=True)
class DetectorMetadata:
    detector_ids: np.ndarray
    latitude: np.ndarray
    longitude: np.ndarray
    freeway: np.ndarray
    direction: np.ndarray
    absolute_postmile: np.ndarray
    district: np.ndarray
    lanes: np.ndarray


@dataclass(frozen=True, slots=True)
class RawBlock:
    detector_ids: np.ndarray
    timestamps_us: np.ndarray
    target_flow: np.ndarray
    observation_mask: np.ndarray
    percent_observed: np.ndarray


@dataclass(frozen=True, slots=True)
class PreparedBoundary:
    detector_metadata: DetectorMetadata
    eligibility_fraction: float
    eligibility_min_count: int
    candidate_detector_ids: np.ndarray
    candidate_training_observed_counts: np.ndarray
    candidate_eligible_mask: np.ndarray
    eligibility_observed_counts: np.ndarray
    eligibility_rank_detector_ids: np.ndarray
    train_timestamps_us: np.ndarray
    validation_timestamps_us: np.ndarray
    future_timestamps_us: np.ndarray
    train_target_flow: np.ndarray
    validation_target_flow: np.ndarray
    future_target_flow: np.ndarray
    train_observation_mask: np.ndarray
    validation_observation_mask: np.ndarray
    future_observation_mask: np.ndarray
    train_percent_observed: np.ndarray
    validation_percent_observed: np.ndarray
    future_percent_observed: np.ndarray
    train_model_input_z: np.ndarray
    validation_model_input_z: np.ndarray
    future_model_input_z: np.ndarray
    train_impute_log1p: np.ndarray
    train_center_log1p: np.ndarray
    train_scale_log1p: np.ndarray


def require_sha256(value: object, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ContractError(f"{label} must be a lower-case SHA-256 digest")
    return value


def canonical_json_bytes(value: Mapping[str, Any]) -> bytes:
    try:
        text = json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
    except (TypeError, ValueError) as exc:
        raise ContractError("value is not canonical-JSON serializable") from exc
    return (text + "\n").encode("utf-8")


def canonical_sha256(value: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def array_sha256(value: np.ndarray, *, domain: str) -> str:
    array = np.ascontiguousarray(value)
    if array.dtype.hasobject:
        raise ContractError("object arrays cannot be identity-hashed")
    digest = hashlib.sha256()
    digest.update(domain.encode("utf-8") + b"\0")
    digest.update(array.dtype.str.encode("ascii") + b"\0")
    digest.update(np.asarray(array.shape, dtype="<i8").tobytes())
    digest.update(memoryview(array).cast("B"))
    return digest.hexdigest()


SPLIT_POLICY_SHA256 = canonical_sha256(SPLIT_POLICY)


_SOURCE_IDENTITIES = {
    "d04_text_meta_2026_04_08.txt": (
        477075,
        "e120c2a205a82c3b1b425ed0378c7bb06dfac86671e38c2ca551a66cfeb77ee8",
    ),
    "d04_text_station_5min_2026_04_13.txt.gz": (
        29313773,
        "a9efde3a6ed30d36ce6dc0ca4927733ae0e618fa668cd0eaeaf00d3d137f006d",
    ),
    "d04_text_station_5min_2026_04_14.txt.gz": (
        29433176,
        "7db25e878075f4c5955dc51c1875c71355b5fa35da2de2fc2a83e4c193293ace",
    ),
    "d04_text_station_5min_2026_04_15.txt.gz": (
        29447057,
        "d784889d2cdfd38f392c40b02a0063890b7d45b6f530a35360626d7330e82280",
    ),
    "d04_text_station_5min_2026_04_16.txt.gz": (
        29550282,
        "55c55e8556726e6554b7fb79a5bb3445a59e39a5a6624c63162fc95fc3981309",
    ),
    "d04_text_station_5min_2026_04_17.txt.gz": (
        29466321,
        "0951a30f57d075856afbead4f29cedf330e5c0bde28b8e0fbfef6e2d0fa49832",
    ),
    "d04_text_station_5min_2026_04_18.txt.gz": (
        28876945,
        "ba0d0a59881ff18648b565167b68c1e412b91ca9cf5c84e4d57e2e662aa3a157",
    ),
    "d04_text_station_5min_2026_04_19.txt.gz": (
        28512298,
        "7cecc79ab5f223c898b6375b2acd8dc5080e001414c0465856797153c14b1cb0",
    ),
    "d04_text_station_5min_2026_04_20.txt.gz": (
        29251394,
        "165a86b54cb5b201a519fc0d8193f74d0c3e4c6f6401036fa4a5ed7b7e4ad0d7",
    ),
    "d04_text_station_5min_2026_04_21.txt.gz": (
        22226545,
        "f1b75d38c94c47a4fe82e013b041248ab022b5d6ed4a988a9c72d6d156059c29",
    ),
    "d04_text_station_5min_2026_04_22.txt.gz": (
        20174651,
        "e19dbb17999231e8d626ea3dbbbe92ef844dea2f2733347d4c37cb9f641df760",
    ),
    "d04_text_station_5min_2026_04_23.txt.gz": (
        20140907,
        "3b627c34f8a0f0db46742fe0b8f809194ae2259d8289104fe656fa48cd8b9e75",
    ),
    "d04_text_station_5min_2026_04_24.txt.gz": (
        22630500,
        "0af7c039be40028badca5cf009d124e98a518dde242ce6e2005a6623616f25f1",
    ),
    "d04_text_station_5min_2026_04_25.txt.gz": (
        28949810,
        "90f6d89106633643c1c10a5c06e3f330bdf361096ef99d514ccd214dbc62a494",
    ),
    "d04_text_station_5min_2026_04_26.txt.gz": (
        28525616,
        "5315cdb51e251859e2a1a2cfc9c3562dedbb00778bf07ca5a37a0742f56dc975",
    ),
    "d04_text_station_5min_2026_04_27.txt.gz": (
        29275806,
        "d717055450f6a19b8882f77e37850abfd1f26bd66603121117eb3c3f79e0237a",
    ),
    "d04_text_station_5min_2026_04_28.txt.gz": (
        29515116,
        "494be897b4d003580983b81d9ec22f1d5e572008a50bfa69166308327d178485",
    ),
    "d04_text_station_5min_2026_04_29.txt.gz": (
        29256029,
        "7dd45f71abc35729f00a7470eb64a30ed17233680aa9792ae648e10344858bfc",
    ),
    "d04_text_station_5min_2026_04_30.txt.gz": (
        29620412,
        "62e56d56547f41544825f2b31f935c755d75d3725eb1c4fde403207e08855459",
    ),
    "d04_text_station_5min_2026_05_01.txt.gz": (
        29564326,
        "160db03a13d78bd39f2855f3d86c4ea2795441e35583028755374073cff520bc",
    ),
    "d04_text_station_5min_2026_05_02.txt.gz": (
        28908942,
        "f5aa7d2e6919bcc8d939e4602206eae6ca914ce30ca6f8309fff71b080cfe425",
    ),
    "d04_text_station_5min_2026_05_03.txt.gz": (
        28559701,
        "00b9d403d566c946f5d977e7fe1fb4b0ac438a9bbc1ac727aa6fca5a45be5904",
    ),
    "d04_text_station_5min_2026_05_04.txt.gz": (
        29202366,
        "d964ab9beb02a1bcf8268d3d8a6f8171998c75be25e58b3620fa04f485705cc0",
    ),
    "d04_text_station_5min_2026_05_05.txt.gz": (
        29287055,
        "bfc82adaa0197118a2eb5c7fe115f4f92231b996b04786bab32ec34aa45c50c1",
    ),
    "d04_text_station_5min_2026_05_06.txt.gz": (
        29495851,
        "fd5e22f41fb3e447a077859c4f80abc12fd484380c7a01c6a275d70c483d5b4c",
    ),
    "d04_text_station_5min_2026_05_07.txt.gz": (
        29589549,
        "aa12db12aae11eeff335b937a34bac575bbf031053810a9cf36c115e40ee4eeb",
    ),
    "d04_text_station_5min_2026_05_08.txt.gz": (
        29652199,
        "e1367c2b356bcec0437a8996a09685f4a9fecfae85d8f3c93e1af141ebb04af6",
    ),
    "d04_text_station_5min_2026_05_09.txt.gz": (
        29057307,
        "42e3ad223a5335a8401a4f0ebd048800ad48f06b3ae66cd074e8d5a7c61672f9",
    ),
    "d04_text_station_5min_2026_05_10.txt.gz": (
        28558466,
        "1f4057d683089b14da361b37b82d29c00df9fa6c3de93d72cee810fd8184cb1e",
    ),
}


def _daily_role(day: pd.Timestamp) -> str:
    if day <= pd.Timestamp(TRAIN_END_DATE):
        return "training"
    if day <= pd.Timestamp(VALIDATION_END_DATE):
        return "validation"
    return "future"


def _build_fixed_source_specs() -> tuple[SourceSpec, ...]:
    metadata_name = "d04_text_meta_2026_04_08.txt"
    metadata_bytes, metadata_sha256 = _SOURCE_IDENTITIES[metadata_name]
    specs = [
        SourceSpec(
            relative_path=f"data/pems/{metadata_name}",
            byte_count=metadata_bytes,
            sha256=metadata_sha256,
            role="metadata",
        )
    ]
    for day in pd.date_range(START_DATE, END_DATE, freq="1D"):
        name = f"d04_text_station_5min_{day:%Y_%m_%d}.txt.gz"
        byte_count, sha256 = _SOURCE_IDENTITIES[name]
        specs.append(
            SourceSpec(
                relative_path=f"data/pems/{name}",
                byte_count=byte_count,
                sha256=sha256,
                role=_daily_role(day),
                date=f"{day:%Y-%m-%d}",
            )
        )
    return tuple(specs)


FIXED_SOURCE_SPECS = _build_fixed_source_specs()


def _source_path(base: Path, spec: SourceSpec) -> Path:
    root = base.resolve(strict=True)
    path = (root / spec.relative_path).absolute()
    parent = path.parent.resolve(strict=True)
    try:
        parent.relative_to(root)
    except ValueError as exc:
        raise ContractError(f"source escapes its trusted root: {spec.relative_path}") from exc
    if path.parent.absolute() != parent:
        raise ContractError(f"source parent traverses a symlink: {spec.relative_path}")
    return path


def read_source_bytes_exact(spec: SourceSpec, *, base: Path = REPO_ROOT) -> bytes:
    """Return verified bytes from one stable, non-symlink regular-file inode."""

    path = _source_path(base, spec)
    try:
        initial = os.lstat(path)
    except FileNotFoundError as exc:
        raise ContractError(f"fixed source is absent: {spec.relative_path}") from exc
    if path.is_symlink() or not stat.S_ISREG(initial.st_mode):
        raise ContractError(f"fixed source is not a non-symlink regular file: {spec.relative_path}")
    if initial.st_size != spec.byte_count:
        raise ContractError(
            f"source byte-count drift for {spec.relative_path}: "
            f"expected {spec.byte_count}, observed {initial.st_size}"
        )
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ContractError(f"cannot open fixed source safely: {spec.relative_path}") from exc
    try:
        opened = os.fstat(descriptor)
        if not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino, opened.st_size) != (
            initial.st_dev,
            initial.st_ino,
            initial.st_size,
        ):
            raise ContractError(f"source changed before read: {spec.relative_path}")
        chunks: list[bytes] = []
        digest = hashlib.sha256()
        total = 0
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
            digest.update(chunk)
            total += len(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    final = os.lstat(path)
    identity = (opened.st_dev, opened.st_ino, opened.st_size)
    if (
        (after.st_dev, after.st_ino, after.st_size) != identity
        or (final.st_dev, final.st_ino, final.st_size) != identity
        or path.is_symlink()
        or total != spec.byte_count
    ):
        raise ContractError(f"source changed during read: {spec.relative_path}")
    observed_sha256 = digest.hexdigest()
    if observed_sha256 != spec.sha256:
        raise ContractError(
            f"source SHA-256 drift for {spec.relative_path}: "
            f"expected {spec.sha256}, observed {observed_sha256}"
        )
    return b"".join(chunks)


def source_record(spec: SourceSpec) -> dict[str, Any]:
    return {
        "path": spec.relative_path,
        "bytes": spec.byte_count,
        "sha256": spec.sha256,
        "role": spec.role,
        "date": spec.date,
    }


def inventory_sources(
    specs: Sequence[SourceSpec] = FIXED_SOURCE_SPECS,
    *,
    base: Path = REPO_ROOT,
) -> list[dict[str, Any]]:
    if not specs:
        raise ContractError("source inventory cannot be empty")
    records: list[dict[str, Any]] = []
    observed_paths: set[str] = set()
    for spec in specs:
        if spec.relative_path in observed_paths:
            raise ContractError(f"duplicate source path: {spec.relative_path}")
        observed_paths.add(spec.relative_path)
        read_source_bytes_exact(spec, base=base)
        records.append(source_record(spec))
    return records


def source_inventory_sha256(records: Sequence[Mapping[str, Any]]) -> str:
    return canonical_sha256(
        {
            "schema": "stage2_fixed_source_inventory_v1",
            "files": [dict(record) for record in records],
        }
    )


def _as_finite_numeric(series: pd.Series, label: str) -> np.ndarray:
    numeric = pd.to_numeric(series, errors="coerce").to_numpy(dtype=np.float64)
    if not np.all(np.isfinite(numeric)):
        raise ContractError(f"metadata {label} contains a non-finite value")
    return numeric


def parse_detector_metadata(payload: bytes) -> DetectorMetadata:
    try:
        frame = pd.read_csv(io.BytesIO(payload), sep="\t", dtype="string")
    except BaseException as exc:
        raise ContractError("fixed D04 metadata cannot be parsed") from exc
    required = {
        "ID",
        "Fwy",
        "Dir",
        "District",
        "Abs_PM",
        "Latitude",
        "Longitude",
        "Type",
        "Lanes",
    }
    if not required.issubset(frame.columns):
        raise ContractError("fixed D04 metadata lacks required columns")
    frame = frame.loc[frame["Type"] == "ML", sorted(required)].copy()
    if frame.empty:
        raise ContractError("fixed D04 metadata has no mainline detectors")
    ids_numeric = pd.to_numeric(frame["ID"], errors="coerce").to_numpy(dtype=np.float64)
    if not np.all(np.isfinite(ids_numeric)) or np.any(ids_numeric != np.floor(ids_numeric)):
        raise ContractError("mainline detector IDs must be finite integers")
    detector_ids = ids_numeric.astype(np.int64)
    if len(np.unique(detector_ids)) != len(detector_ids):
        raise ContractError("mainline detector IDs must be unique")
    frame = frame.assign(_detector_id=detector_ids).sort_values("_detector_id", kind="mergesort")
    detector_ids = frame["_detector_id"].to_numpy(dtype=np.int64)
    direction = frame["Dir"].fillna("").astype(str).str.strip().to_numpy(dtype="U8")
    if np.any(direction == ""):
        raise ContractError("mainline detector direction cannot be empty")
    freeway = _as_finite_numeric(frame["Fwy"], "freeway")
    district = _as_finite_numeric(frame["District"], "district")
    lanes = _as_finite_numeric(frame["Lanes"], "lanes")
    if (
        np.any(freeway != np.floor(freeway))
        or np.any(freeway <= 0)
        or np.any(district != np.floor(district))
        or np.any(lanes != np.floor(lanes))
        or np.any(lanes <= 0)
    ):
        raise ContractError("freeway/district/lanes metadata violate integer-positive semantics")
    if np.any(district != 4):
        raise ContractError("fixed metadata includes a mainline detector outside District 4")
    return DetectorMetadata(
        detector_ids=np.ascontiguousarray(detector_ids),
        latitude=np.ascontiguousarray(_as_finite_numeric(frame["Latitude"], "latitude")),
        longitude=np.ascontiguousarray(_as_finite_numeric(frame["Longitude"], "longitude")),
        freeway=np.ascontiguousarray(freeway.astype(np.int64)),
        direction=np.ascontiguousarray(direction),
        absolute_postmile=np.ascontiguousarray(
            _as_finite_numeric(frame["Abs_PM"], "absolute postmile")
        ),
        district=np.ascontiguousarray(district.astype(np.int64)),
        lanes=np.ascontiguousarray(lanes),
    )


def _expected_day_timestamps_us(day: str) -> np.ndarray:
    timestamps = pd.date_range(day, periods=ROWS_PER_DAY, freq=f"{SAMPLING_SECONDS}s")
    return np.ascontiguousarray(timestamps.to_numpy(dtype="datetime64[us]").astype(np.int64))


def parse_daily_raw(
    payload: bytes,
    *,
    day: str,
    detector_ids: np.ndarray,
) -> RawBlock:
    """Parse one exact gzip source and expose only fully observed flow targets."""

    ids = np.ascontiguousarray(np.asarray(detector_ids, dtype=np.int64))
    if ids.ndim != 1 or len(ids) == 0 or len(np.unique(ids)) != len(ids):
        raise ContractError("daily parser requires unique detector IDs")
    if not np.array_equal(ids, np.sort(ids, kind="stable")):
        raise ContractError("daily parser requires ascending detector IDs")
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(payload), mode="rb") as stream:
            frame = pd.read_csv(
                stream,
                header=None,
                usecols=[0, 1, 5, 7, 8, 9],
                low_memory=False,
            )
    except BaseException as exc:
        raise ContractError(f"daily source cannot be parsed for {day}") from exc
    frame.columns = [
        "timestamp",
        "station",
        "lane_type",
        "samples",
        "percent_observed",
        "total_flow",
    ]
    station_numeric = pd.to_numeric(frame["station"], errors="coerce")
    relevant = frame.loc[station_numeric.isin(ids)].copy()
    relevant["station"] = station_numeric.loc[relevant.index].astype(np.int64)
    if len(relevant) == 0:
        raise ContractError(f"daily source contains no contracted detectors for {day}")
    if np.any(relevant["lane_type"].astype(str).to_numpy() != "ML"):
        raise ContractError(f"contracted detector has a non-mainline daily row for {day}")
    timestamps = pd.to_datetime(
        relevant["timestamp"],
        format="%m/%d/%Y %H:%M:%S",
        errors="coerce",
    )
    if timestamps.isna().any():
        raise ContractError(f"daily source has an invalid contracted timestamp for {day}")
    expected_us = _expected_day_timestamps_us(day)
    expected_index = pd.Index(expected_us)
    observed_us = timestamps.to_numpy(dtype="datetime64[us]").astype(np.int64)
    row_position = expected_index.get_indexer(observed_us)
    column_position = pd.Index(ids).get_indexer(relevant["station"].to_numpy(dtype=np.int64))
    if np.any(row_position < 0) or np.any(column_position < 0):
        raise ContractError(f"daily source has an off-grid contracted row for {day}")
    flat_position = row_position.astype(np.int64) * len(ids) + column_position.astype(np.int64)
    if len(np.unique(flat_position)) != len(flat_position):
        raise ContractError(f"daily source has duplicate detector/timestamp rows for {day}")

    samples = pd.to_numeric(relevant["samples"], errors="coerce").to_numpy(dtype=np.float64)
    percent = pd.to_numeric(relevant["percent_observed"], errors="coerce").to_numpy(
        dtype=np.float64
    )
    flow = pd.to_numeric(relevant["total_flow"], errors="coerce").to_numpy(dtype=np.float64)
    finite_percent = np.isfinite(percent)
    if np.any(finite_percent & ((percent < 0) | (percent > 100))):
        raise ContractError(f"daily percent-observed lies outside [0,100] for {day}")
    if np.any(np.isfinite(samples) & (samples < 0)):
        raise ContractError(f"daily sample count is negative for {day}")
    if np.any(np.isfinite(flow) & (flow < 0)):
        raise ContractError(f"daily total flow is negative for {day}")

    target = np.full((ROWS_PER_DAY, len(ids)), np.nan, dtype=np.float64)
    observation_mask = np.zeros((ROWS_PER_DAY, len(ids)), dtype=np.bool_)
    # Keep the source precision here.  In particular, a value just below 100
    # must not round to 100 in the published quality array while remaining
    # false in the authoritative observation mask.
    percent_matrix = np.full((ROWS_PER_DAY, len(ids)), np.nan, dtype=np.float64)
    fully_observed = (
        np.isfinite(flow)
        & np.isfinite(samples)
        & (samples > 0)
        & finite_percent
        & (percent == FULLY_OBSERVED_PERCENT)
    )
    percent_matrix[row_position, column_position] = percent
    target[row_position[fully_observed], column_position[fully_observed]] = flow[fully_observed]
    observation_mask[row_position[fully_observed], column_position[fully_observed]] = True
    return RawBlock(ids, expected_us, target, observation_mask, percent_matrix)


def _validate_raw_block(block: RawBlock, label: str) -> None:
    ids = np.asarray(block.detector_ids)
    target = np.asarray(block.target_flow)
    mask = np.asarray(block.observation_mask)
    percent = np.asarray(block.percent_observed)
    timestamps = np.asarray(block.timestamps_us)
    if ids.ndim != 1 or timestamps.ndim != 1:
        raise ContractError(f"{label} detector/timestamp axes must be one-dimensional")
    shape = (len(timestamps), len(ids))
    if target.shape != shape or mask.shape != shape or percent.shape != shape:
        raise ContractError(f"{label} matrices do not share their declared axes")
    if mask.dtype != np.bool_:
        raise ContractError(f"{label} observation mask must be boolean")
    if np.any(mask & (~np.isfinite(target) | (target < 0))):
        raise ContractError(f"{label} observed target is non-finite or negative")
    if np.any(~mask & ~np.isnan(target)):
        raise ContractError(f"{label} unobserved targets must be NaN")
    finite_percent = np.isfinite(percent)
    if np.any(finite_percent & ((percent < 0) | (percent > 100))):
        raise ContractError(f"{label} percent observed lies outside [0,100]")
    if np.any(mask & (percent != FULLY_OBSERVED_PERCENT)):
        raise ContractError(f"{label} mask includes a target that is not fully observed")
    if len(np.unique(ids)) != len(ids):
        raise ContractError(f"{label} detector IDs must be unique")
    if len(timestamps) > 1 and not np.all(np.diff(timestamps) == SAMPLING_SECONDS * 1_000_000):
        raise ContractError(f"{label} timestamps are not a continuous five-minute grid")


def concatenate_daily_blocks(blocks: Sequence[RawBlock], label: str) -> RawBlock:
    if not blocks:
        raise ContractError(f"{label} requires at least one daily block")
    for block in blocks:
        _validate_raw_block(block, label)
    ids = np.asarray(blocks[0].detector_ids)
    if any(not np.array_equal(block.detector_ids, ids) for block in blocks[1:]):
        raise ContractError(f"{label} daily detector axes differ")
    combined = RawBlock(
        detector_ids=np.ascontiguousarray(ids),
        timestamps_us=np.ascontiguousarray(
            np.concatenate([block.timestamps_us for block in blocks])
        ),
        target_flow=np.ascontiguousarray(np.concatenate([block.target_flow for block in blocks])),
        observation_mask=np.ascontiguousarray(
            np.concatenate([block.observation_mask for block in blocks])
        ),
        percent_observed=np.ascontiguousarray(
            np.concatenate([block.percent_observed for block in blocks])
        ),
    )
    _validate_raw_block(combined, label)
    return combined


def rank_training_candidates(detector_ids: np.ndarray, counts: np.ndarray) -> np.ndarray:
    ids = np.asarray(detector_ids, dtype=np.int64)
    observed_counts = np.asarray(counts, dtype=np.int64)
    if ids.ndim != 1 or observed_counts.shape != ids.shape:
        raise ContractError("eligibility ranking axes differ")
    order = np.lexsort((ids, -observed_counts))
    return np.ascontiguousarray(ids[order])


def _subset_metadata(metadata: DetectorMetadata, indices: np.ndarray) -> DetectorMetadata:
    return DetectorMetadata(
        **{
            field: np.ascontiguousarray(getattr(metadata, field)[indices])
            for field in DetectorMetadata.__dataclass_fields__
        }
    )


def _masked_log1p(target: np.ndarray, mask: np.ndarray) -> np.ndarray:
    result = np.full(target.shape, np.nan, dtype=np.float64)
    result[mask] = np.log1p(target[mask])
    return result


def _transform_block(
    target: np.ndarray,
    mask: np.ndarray,
    impute: np.ndarray,
    center: np.ndarray,
    scale: np.ndarray,
) -> np.ndarray:
    model = _masked_log1p(target, mask)
    filled = np.where(mask, model, impute[None, :])
    transformed = (filled - center[None, :]) / scale[None, :]
    if not np.all(np.isfinite(transformed)):
        raise ContractError("frozen preprocessing produced a non-finite model input")
    return np.ascontiguousarray(transformed)


def prepare_boundary(
    metadata: DetectorMetadata,
    train: RawBlock,
    validation: RawBlock,
    future: RawBlock,
    *,
    eligibility_fraction: float = ELIGIBILITY_MIN_FULLY_OBSERVED_FRACTION,
) -> PreparedBoundary:
    """Freeze detector selection and preprocessing from the training block only."""

    for block, label in ((train, "training"), (validation, "validation"), (future, "future")):
        _validate_raw_block(block, label)
        if not np.array_equal(block.detector_ids, metadata.detector_ids):
            raise ContractError(f"{label} detector axis differs from fixed metadata")
    if not 0 < eligibility_fraction <= 1:
        raise ContractError("eligibility fraction must be in (0,1]")
    counts = np.asarray(train.observation_mask.sum(axis=0), dtype=np.int64)
    minimum = int(math.ceil(eligibility_fraction * len(train.timestamps_us)))
    selected = np.flatnonzero(counts >= minimum)
    if len(selected) == 0:
        raise ContractError("training-only eligibility removed every detector")
    selected_ids = metadata.detector_ids[selected]
    id_order = np.argsort(selected_ids, kind="stable")
    selected = selected[id_order]
    selected_ids = selected_ids[id_order]
    ranking = rank_training_candidates(metadata.detector_ids, counts)
    candidate_order = np.argsort(metadata.detector_ids, kind="stable")

    train_target = np.ascontiguousarray(train.target_flow[:, selected])
    validation_target = np.ascontiguousarray(validation.target_flow[:, selected])
    future_target = np.ascontiguousarray(future.target_flow[:, selected])
    train_mask = np.ascontiguousarray(train.observation_mask[:, selected])
    validation_mask = np.ascontiguousarray(validation.observation_mask[:, selected])
    future_mask = np.ascontiguousarray(future.observation_mask[:, selected])
    train_log = _masked_log1p(train_target, train_mask)
    with np.errstate(invalid="ignore"):
        impute = np.nanmedian(train_log, axis=0)
        center = np.nanmean(train_log, axis=0)
        standard_deviation = np.nanstd(train_log, axis=0, ddof=0)
    if not np.all(np.isfinite(impute)) or not np.all(np.isfinite(center)):
        raise ContractError("eligible detector lacks finite training-only preprocessing statistics")
    scale = np.where(standard_deviation > MIN_SCALE, standard_deviation, 1.0)
    if not np.all(np.isfinite(scale)) or np.any(scale <= 0):
        raise ContractError("training-only scale is invalid")
    train_input = _transform_block(train_target, train_mask, impute, center, scale)
    validation_input = _transform_block(validation_target, validation_mask, impute, center, scale)
    future_input = _transform_block(future_target, future_mask, impute, center, scale)

    return PreparedBoundary(
        detector_metadata=_subset_metadata(metadata, selected),
        eligibility_fraction=float(eligibility_fraction),
        eligibility_min_count=minimum,
        candidate_detector_ids=np.ascontiguousarray(metadata.detector_ids[candidate_order]),
        candidate_training_observed_counts=np.ascontiguousarray(counts[candidate_order]),
        candidate_eligible_mask=np.ascontiguousarray(counts[candidate_order] >= minimum),
        eligibility_observed_counts=np.ascontiguousarray(counts[selected]),
        eligibility_rank_detector_ids=ranking,
        train_timestamps_us=np.ascontiguousarray(train.timestamps_us),
        validation_timestamps_us=np.ascontiguousarray(validation.timestamps_us),
        future_timestamps_us=np.ascontiguousarray(future.timestamps_us),
        train_target_flow=train_target,
        validation_target_flow=validation_target,
        future_target_flow=future_target,
        train_observation_mask=train_mask,
        validation_observation_mask=validation_mask,
        future_observation_mask=future_mask,
        train_percent_observed=np.ascontiguousarray(train.percent_observed[:, selected]),
        validation_percent_observed=np.ascontiguousarray(validation.percent_observed[:, selected]),
        future_percent_observed=np.ascontiguousarray(future.percent_observed[:, selected]),
        train_model_input_z=train_input,
        validation_model_input_z=validation_input,
        future_model_input_z=future_input,
        train_impute_log1p=np.ascontiguousarray(impute),
        train_center_log1p=np.ascontiguousarray(center),
        train_scale_log1p=np.ascontiguousarray(scale),
    )


def _specs_for_role(role: str) -> tuple[SourceSpec, ...]:
    return tuple(spec for spec in FIXED_SOURCE_SPECS if spec.role == role)


def load_fixed_boundary() -> tuple[PreparedBoundary, list[dict[str, Any]]]:
    """Verify and parse the fixed sources without writing any artifact."""

    inventory = inventory_sources()
    metadata_spec = _specs_for_role("metadata")
    if len(metadata_spec) != 1:
        raise ContractError("fixed inventory must contain exactly one metadata file")
    metadata = parse_detector_metadata(read_source_bytes_exact(metadata_spec[0]))

    blocks: dict[str, RawBlock] = {}
    expected_days = {"training": TRAIN_DAYS, "validation": VALIDATION_DAYS, "future": FUTURE_DAYS}
    for role in ("training", "validation", "future"):
        daily_specs = _specs_for_role(role)
        if len(daily_specs) != expected_days[role]:
            raise ContractError(f"fixed {role} inventory has the wrong day count")
        daily_blocks = [
            parse_daily_raw(
                read_source_bytes_exact(spec),
                day=str(spec.date),
                detector_ids=metadata.detector_ids,
            )
            for spec in daily_specs
        ]
        blocks[role] = concatenate_daily_blocks(daily_blocks, role)
    if len(blocks["training"].timestamps_us) != TRAIN_ROWS:
        raise ContractError("fixed training row count differs")
    if len(blocks["validation"].timestamps_us) != VALIDATION_ROWS:
        raise ContractError("fixed validation row count differs")
    if len(blocks["future"].timestamps_us) != FUTURE_ROWS:
        raise ContractError("fixed future row count differs")
    prepared = prepare_boundary(
        metadata,
        blocks["training"],
        blocks["validation"],
        blocks["future"],
    )
    return prepared, inventory


def _array_equal(left: np.ndarray, right: np.ndarray) -> bool:
    if left.dtype.kind in "fc" or right.dtype.kind in "fc":
        return bool(np.array_equal(left, right, equal_nan=True))
    return bool(np.array_equal(left, right))


def _npy_payload(value: np.ndarray) -> bytes:
    array = np.ascontiguousarray(value)
    if array.dtype.hasobject:
        raise ContractError("object arrays are forbidden")
    stream = io.BytesIO()
    np.save(stream, array, allow_pickle=False)
    payload = stream.getvalue()
    observed = np.load(io.BytesIO(payload), allow_pickle=False)
    if not _array_equal(observed, array):
        raise ContractError("npy serialization changed array semantics")
    return payload


def _safe_output_parent(output: Path, *, allowed_root: Path) -> tuple[Path, Path]:
    allowed = allowed_root.resolve(strict=True)
    root = output.absolute()
    parent = root.parent.resolve(strict=True)
    try:
        parent.relative_to(allowed)
    except ValueError as exc:
        raise ContractError("output parent must be inside the allowed repository root") from exc
    if root.parent.absolute() != parent:
        raise ContractError("output parent traverses a symlink")
    if root.exists() or root.is_symlink():
        raise ContractError(f"output root already exists: {root}")
    return root, parent


def _mkdir_exclusive(path: Path) -> None:
    if path.exists() or path.is_symlink():
        raise ContractError(f"output already exists: {path}")
    try:
        os.mkdir(path, mode=0o750)
    except FileExistsError as exc:
        raise ContractError(f"output already exists: {path}") from exc
    except OSError as exc:
        raise ContractError(f"output directory cannot be created: {path}") from exc
    try:
        info = os.lstat(path)
    except BaseException as exc:
        raise PartialArtifactError(path, exc) from exc
    if path.is_symlink() or not stat.S_ISDIR(info.st_mode):
        raise PartialArtifactError(path, OSError("created output is not a directory"))


def _open_exclusive(path: Path) -> tuple[int, os.stat_result]:
    if path.exists() or path.is_symlink():
        raise ContractError(f"output already exists: {path}")
    flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags, 0o440)
    except FileExistsError as exc:
        raise ContractError(f"output already exists: {path}") from exc
    except OSError as exc:
        raise ContractError(f"output cannot be created: {path}") from exc
    try:
        created = os.fstat(descriptor)
    except BaseException as exc:
        try:
            os.close(descriptor)
        except OSError:
            pass
        raise PartialArtifactError(path, exc) from exc
    if not stat.S_ISREG(created.st_mode):
        try:
            os.close(descriptor)
        except OSError:
            pass
        raise PartialArtifactError(path, OSError("created output is not a regular file"))
    return descriptor, created


def _write_and_readback(path: Path, payload: bytes) -> bytes:
    descriptor, created = _open_exclusive(path)
    failure: BaseException | None = None
    observed = b""
    try:
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written <= 0:
                raise OSError("zero-length output write")
            offset += written
        os.fsync(descriptor)
        after_write = os.fstat(descriptor)
        if (
            after_write.st_dev,
            after_write.st_ino,
            after_write.st_size,
        ) != (created.st_dev, created.st_ino, len(payload)):
            raise OSError("output inode or size changed after write")
        path_info = os.lstat(path)
        if (
            path.is_symlink()
            or not stat.S_ISREG(path_info.st_mode)
            or (path_info.st_dev, path_info.st_ino, path_info.st_size)
            != (created.st_dev, created.st_ino, len(payload))
        ):
            raise OSError("output path identity changed before read-back")
        os.lseek(descriptor, 0, os.SEEK_SET)
        chunks: list[bytes] = []
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        observed = b"".join(chunks)
        after_read = os.fstat(descriptor)
        final = os.lstat(path)
        if (
            (after_read.st_dev, after_read.st_ino, after_read.st_size)
            != (created.st_dev, created.st_ino, len(payload))
            or (final.st_dev, final.st_ino, final.st_size)
            != (created.st_dev, created.st_ino, len(payload))
            or path.is_symlink()
        ):
            raise OSError("output inode changed during read-back")
        if observed != payload:
            raise OSError("output byte read-back differs")
    except BaseException as exc:
        failure = exc
    try:
        os.close(descriptor)
    except BaseException as exc:
        if failure is None:
            failure = exc
    if failure is None:
        try:
            closed_path = os.lstat(path)
            if (
                path.is_symlink()
                or not stat.S_ISREG(closed_path.st_mode)
                or (closed_path.st_dev, closed_path.st_ino, closed_path.st_size)
                != (created.st_dev, created.st_ino, len(payload))
            ):
                raise OSError("output path identity changed during close")
        except BaseException as exc:
            failure = exc
    if failure is not None:
        raise PartialArtifactError(path, failure) from failure
    return observed


def _artifact_record(
    path: Path,
    *,
    root: Path,
    payload: bytes,
    semantic_sha256: str,
) -> dict[str, Any]:
    require_sha256(semantic_sha256, "artifact semantic SHA-256")
    return {
        "path": path.relative_to(root).as_posix(),
        "bytes": len(payload),
        "file_sha256": hashlib.sha256(payload).hexdigest(),
        "semantic_sha256": semantic_sha256,
    }


def _validated_artifact_target(path: Path, *, root: Path) -> tuple[Path, Path]:
    """Resolve a file target without permitting root escape or symlink parents."""

    root_absolute = root.absolute()
    trusted_root = root.resolve(strict=True)
    root_info = os.lstat(root_absolute)
    if (
        root_absolute != trusted_root
        or root_absolute.is_symlink()
        or not stat.S_ISDIR(root_info.st_mode)
    ):
        raise ContractError("artifact root must be a non-symlink directory")
    target = path.absolute()
    parent = target.parent.resolve(strict=True)
    if target.parent.absolute() != parent:
        raise ContractError("artifact parent traverses a symlink or non-canonical component")
    try:
        parent.relative_to(trusted_root)
    except ValueError as exc:
        raise ContractError("artifact target escapes its declared root") from exc
    if target == trusted_root:
        raise ContractError("artifact target must be below its declared root")
    return target, trusted_root


def write_npy_exclusive(path: Path, value: np.ndarray, *, root: Path) -> dict[str, Any]:
    path, root = _validated_artifact_target(path, root=root)
    array = np.ascontiguousarray(value)
    payload = _npy_payload(array)
    observed_payload = _write_and_readback(path, payload)
    try:
        observed = np.load(io.BytesIO(observed_payload), allow_pickle=False)
        if not _array_equal(observed, array):
            raise OSError("npy semantic read-back differs")
    except BaseException as exc:
        raise PartialArtifactError(path, exc) from exc
    return _artifact_record(
        path,
        root=root,
        payload=observed_payload,
        semantic_sha256=array_sha256(array, domain=f"{CONTRACT}:{path.name}"),
    )


def write_json_exclusive(
    path: Path,
    value: Mapping[str, Any],
    *,
    root: Path,
) -> dict[str, Any]:
    path, root = _validated_artifact_target(path, root=root)
    payload = canonical_json_bytes(value)
    observed = _write_and_readback(path, payload)
    try:
        decoded = json.loads(observed)
        if canonical_json_bytes(decoded) != payload:
            raise OSError("JSON canonical read-back differs")
    except BaseException as exc:
        raise PartialArtifactError(path, exc) from exc
    semantic_sha256 = hashlib.sha256(payload).hexdigest()
    return _artifact_record(
        path,
        root=root,
        payload=observed,
        semantic_sha256=semantic_sha256,
    )


def _source_records_for_roles(
    records: Sequence[Mapping[str, Any]], roles: set[str]
) -> list[dict[str, Any]]:
    selected = [dict(record) for record in records if record.get("role") in roles]
    return sorted(selected, key=lambda record: str(record["path"]))


def _detector_contract(prepared: PreparedBoundary) -> dict[str, Any]:
    ids = prepared.detector_metadata.detector_ids
    return {
        "count": int(len(ids)),
        "candidate_count": int(len(prepared.candidate_detector_ids)),
        "ordering": "ascending_numeric_detector_id",
        "detector_ids_semantic_sha256": array_sha256(
            ids, domain="stage2_pems_l1_training_selected_detector_ids_v1"
        ),
        "eligibility_source_partition": "training_weeks_1_2_only",
        "eligibility_min_fully_observed_fraction": prepared.eligibility_fraction,
        "eligibility_min_fully_observed_count": prepared.eligibility_min_count,
        "fully_observed_definition": (
            "finite_nonnegative_total_flow AND samples>0 AND percent_observed==100"
        ),
        "fully_observed_policy_scope": (
            "conservative_target_validity_rule; partial-coverage rows retain quality metadata "
            "but are not ground-truth targets"
        ),
        "availability_selection_bias_must_be_reported": True,
        "eligibility_tie_break": "descending_training_observed_count_then_detector_id",
        "validation_or_future_eligibility_input": False,
        "candidate_detector_ids_semantic_sha256": array_sha256(
            prepared.candidate_detector_ids,
            domain="stage2_pems_l1_training_candidate_detector_ids_v1",
        ),
        "candidate_training_observed_counts_semantic_sha256": array_sha256(
            prepared.candidate_training_observed_counts,
            domain="stage2_pems_l1_candidate_training_observed_counts_v1",
        ),
        "candidate_eligible_mask_semantic_sha256": array_sha256(
            prepared.candidate_eligible_mask,
            domain="stage2_pems_l1_candidate_eligible_mask_v1",
        ),
    }


def _preprocessing_contract(prepared: PreparedBoundary) -> dict[str, Any]:
    return {
        "modeling_transform": "log1p(total_flow)",
        "missing_input_method": "per_detector_training_only_observed_median_log1p",
        "normalization_center": "per_detector_training_only_observed_mean_log1p",
        "normalization_scale": (
            "per_detector_training_only_observed_population_std_or_one_if_le_1e-12"
        ),
        "validation_preprocessing_fit": False,
        "future_preprocessing_fit": False,
        "cross_boundary_backfill": False,
        "train_impute_semantic_sha256": array_sha256(
            prepared.train_impute_log1p,
            domain="stage2_pems_l1_train_impute_log1p_v1",
        ),
        "train_center_semantic_sha256": array_sha256(
            prepared.train_center_log1p,
            domain="stage2_pems_l1_train_center_log1p_v1",
        ),
        "train_scale_semantic_sha256": array_sha256(
            prepared.train_scale_log1p,
            domain="stage2_pems_l1_train_scale_log1p_v1",
        ),
    }


def _split_commitment(prepared: PreparedBoundary) -> dict[str, Any]:
    return {
        "policy": SPLIT_POLICY,
        "policy_sha256": SPLIT_POLICY_SHA256,
        "train_timestamp_semantic_sha256": array_sha256(
            prepared.train_timestamps_us, domain="stage2_pems_l1_train_timestamps_us_v1"
        ),
        "validation_index_commitment": {
            "row_count": int(len(prepared.validation_timestamps_us)),
            "start": VALIDATION_START_DATE,
            "end": VALIDATION_END_DATE,
        },
        "future_index_commitment": {
            "row_count": int(len(prepared.future_timestamps_us)),
            "start": FUTURE_START_DATE,
            "end": END_DATE,
        },
    }


def build_training_graph_manifest(
    prepared: PreparedBoundary,
    source_records: Sequence[Mapping[str, Any]],
    *,
    script_sha256: str,
    artifacts: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build a manifest whose value depends on metadata and training only."""

    require_sha256(script_sha256, "materializer SHA-256")
    if artifacts is None:
        artifacts = {
            name: {
                "semantic_sha256": array_sha256(
                    value,
                    domain=f"{CONTRACT}:{name}",
                )
            }
            for name, value in _training_arrays(prepared).items()
        }
    expected_artifact_names = set(_training_arrays(prepared))
    if set(artifacts) != expected_artifact_names:
        raise ContractError("training manifest artifact inventory is not exact")
    for name, record in artifacts.items():
        require_sha256(record.get("semantic_sha256"), f"training artifact {name} identity")
        if "path" in record and record["path"] != f"training_graph_input/{name}":
            raise ContractError(f"training artifact path escapes its view: {name}")
    manifest: dict[str, Any] = {
        "schema": f"{CONTRACT}_training_graph_input",
        "scale_id": SCALE_ID,
        # The full script embeds the validation/future source digests.  Its
        # hash therefore belongs only in the audit view; placing it here would
        # indirectly commit this training-only manifest to held-out identities.
        "full_materializer_identity_included": False,
        "source_files": _source_records_for_roles(source_records, {"metadata", "training"}),
        "source_observation_identity_counts": {
            "training": TRAIN_DAYS,
            "validation": 0,
            "future": 0,
        },
        "validation_observation_identity_included": False,
        "future_observation_identity_included": False,
        "detector_contract": _detector_contract(prepared),
        "preprocessing_contract": _preprocessing_contract(prepared),
        "split_commitment": _split_commitment(prepared),
        "artifacts": {key: dict(value) for key, value in sorted(artifacts.items())},
        "permitted_use": "training_graph_fit_and_training_only_spectral_structure",
        "scientific_jobs_started": False,
    }
    manifest["manifest_payload_sha256"] = canonical_sha256(manifest)
    return manifest


def _write_array_group(
    directory: Path,
    arrays: Mapping[str, np.ndarray],
    *,
    root: Path,
) -> dict[str, dict[str, Any]]:
    return {
        name: write_npy_exclusive(directory / name, arrays[name], root=root)
        for name in sorted(arrays)
    }


def _metadata_arrays(metadata: DetectorMetadata) -> dict[str, np.ndarray]:
    return {
        "detector_ids.npy": metadata.detector_ids,
        "detector_latitude.npy": metadata.latitude,
        "detector_longitude.npy": metadata.longitude,
        "detector_freeway.npy": metadata.freeway,
        "detector_direction.npy": metadata.direction,
        "detector_absolute_postmile.npy": metadata.absolute_postmile,
        "detector_district.npy": metadata.district,
        "detector_lanes.npy": metadata.lanes,
    }


def _training_arrays(prepared: PreparedBoundary) -> dict[str, np.ndarray]:
    return {
        **_metadata_arrays(prepared.detector_metadata),
        "candidate_detector_ids.npy": prepared.candidate_detector_ids,
        "candidate_training_observed_counts.npy": (prepared.candidate_training_observed_counts),
        "candidate_eligible_mask.npy": prepared.candidate_eligible_mask,
        "eligibility_observed_counts.npy": prepared.eligibility_observed_counts,
        "eligibility_rank_detector_ids.npy": prepared.eligibility_rank_detector_ids,
        "train_timestamps_us.npy": prepared.train_timestamps_us,
        "train_target_flow.npy": prepared.train_target_flow,
        "train_observation_mask.npy": prepared.train_observation_mask,
        "train_percent_observed.npy": prepared.train_percent_observed,
        "train_model_input_z.npy": prepared.train_model_input_z,
        "train_impute_log1p.npy": prepared.train_impute_log1p,
        "train_center_log1p.npy": prepared.train_center_log1p,
        "train_scale_log1p.npy": prepared.train_scale_log1p,
    }


def _validation_arrays(prepared: PreparedBoundary) -> dict[str, np.ndarray]:
    return {
        "validation_timestamps_us.npy": prepared.validation_timestamps_us,
        "validation_target_flow.npy": prepared.validation_target_flow,
        "validation_observation_mask.npy": prepared.validation_observation_mask,
        "validation_percent_observed.npy": prepared.validation_percent_observed,
        "validation_model_input_z.npy": prepared.validation_model_input_z,
    }


def _future_arrays(prepared: PreparedBoundary) -> dict[str, np.ndarray]:
    return {
        "detector_ids.npy": prepared.detector_metadata.detector_ids,
        "future_timestamps_us.npy": prepared.future_timestamps_us,
        "future_target_flow.npy": prepared.future_target_flow,
        "future_observation_mask.npy": prepared.future_observation_mask,
        "future_percent_observed.npy": prepared.future_percent_observed,
        "future_model_input_z.npy": prepared.future_model_input_z,
    }


def _validate_inventory_records(records: Sequence[Mapping[str, Any]]) -> None:
    expected = [source_record(spec) for spec in FIXED_SOURCE_SPECS]
    observed = [dict(record) for record in records]
    if observed != expected:
        raise ContractError("source inventory records differ from the fixed ordered inventory")


def _validate_fixed_prepared_boundary(prepared: PreparedBoundary) -> None:
    expected_train = np.concatenate(
        [
            _expected_day_timestamps_us(f"{day:%Y-%m-%d}")
            for day in pd.date_range(START_DATE, TRAIN_END_DATE)
        ]
    )
    expected_validation = np.concatenate(
        [
            _expected_day_timestamps_us(f"{day:%Y-%m-%d}")
            for day in pd.date_range(VALIDATION_START_DATE, VALIDATION_END_DATE)
        ]
    )
    expected_future = np.concatenate(
        [
            _expected_day_timestamps_us(f"{day:%Y-%m-%d}")
            for day in pd.date_range(FUTURE_START_DATE, END_DATE)
        ]
    )
    if not np.array_equal(prepared.train_timestamps_us, expected_train):
        raise ContractError("prepared training timestamps differ from the fixed split")
    if not np.array_equal(prepared.validation_timestamps_us, expected_validation):
        raise ContractError("prepared validation timestamps differ from the fixed split")
    if not np.array_equal(prepared.future_timestamps_us, expected_future):
        raise ContractError("prepared future timestamps differ from the fixed split")
    if prepared.eligibility_fraction != ELIGIBILITY_MIN_FULLY_OBSERVED_FRACTION:
        raise ContractError("prepared eligibility fraction differs from the fixed contract")
    expected_minimum = math.ceil(ELIGIBILITY_MIN_FULLY_OBSERVED_FRACTION * TRAIN_ROWS)
    if prepared.eligibility_min_count != expected_minimum:
        raise ContractError("prepared eligibility count differs from the fixed contract")
    detector_count = len(prepared.detector_metadata.detector_ids)
    ids = prepared.detector_metadata.detector_ids
    if detector_count == 0 or len(np.unique(ids)) != detector_count:
        raise ContractError("prepared detector axis is empty or non-unique")
    if not np.array_equal(ids, np.sort(ids, kind="stable")):
        raise ContractError("prepared detector IDs are not in canonical ascending order")
    candidate_ids = np.asarray(prepared.candidate_detector_ids)
    candidate_counts = np.asarray(prepared.candidate_training_observed_counts)
    candidate_mask = np.asarray(prepared.candidate_eligible_mask)
    candidate_count = len(candidate_ids)
    if (
        np.asarray(ids).dtype.kind not in "iu"
        or candidate_ids.dtype.kind not in "iu"
        or candidate_counts.dtype.kind not in "iu"
        or candidate_ids.shape != (candidate_count,)
        or candidate_counts.shape != (candidate_count,)
        or candidate_mask.shape != (candidate_count,)
        or candidate_mask.dtype != np.bool_
        or len(np.unique(candidate_ids)) != candidate_count
        or not np.array_equal(candidate_ids, np.sort(candidate_ids, kind="stable"))
        or np.any(candidate_counts < 0)
        or np.any(candidate_counts > TRAIN_ROWS)
    ):
        raise ContractError("prepared candidate eligibility axes are invalid")
    expected_candidate_mask = candidate_counts >= expected_minimum
    if not np.array_equal(candidate_mask, expected_candidate_mask):
        raise ContractError("prepared candidate eligibility mask differs from training counts")
    if not np.array_equal(ids, candidate_ids[candidate_mask]):
        raise ContractError("prepared selected detector IDs differ from training eligibility")
    if not np.array_equal(prepared.eligibility_observed_counts, candidate_counts[candidate_mask]):
        raise ContractError("prepared selected eligibility counts differ from candidates")
    expected_ranking = rank_training_candidates(candidate_ids, candidate_counts)
    if not np.array_equal(prepared.eligibility_rank_detector_ids, expected_ranking):
        raise ContractError("prepared eligibility ranking is not deterministic")
    for field in DetectorMetadata.__dataclass_fields__:
        if np.asarray(getattr(prepared.detector_metadata, field)).shape != (detector_count,):
            raise ContractError(f"prepared detector metadata shape differs for {field}")
    for label, value in (
        ("eligibility counts", prepared.eligibility_observed_counts),
        ("training imputation", prepared.train_impute_log1p),
        ("training center", prepared.train_center_log1p),
        ("training scale", prepared.train_scale_log1p),
    ):
        if np.asarray(value).shape != (detector_count,):
            raise ContractError(f"{label} shape differs from the detector axis")
    if np.any(prepared.eligibility_observed_counts < expected_minimum):
        raise ContractError("prepared detector violates training-only eligibility")
    if not np.all(np.isfinite(prepared.train_impute_log1p)):
        raise ContractError("prepared training imputation is non-finite")
    if not np.all(np.isfinite(prepared.train_center_log1p)):
        raise ContractError("prepared training center is non-finite")
    if not np.all(np.isfinite(prepared.train_scale_log1p)) or np.any(
        prepared.train_scale_log1p <= 0
    ):
        raise ContractError("prepared training scale is invalid")
    for label, value, rows in (
        ("training target", prepared.train_target_flow, TRAIN_ROWS),
        ("training mask", prepared.train_observation_mask, TRAIN_ROWS),
        ("training percent", prepared.train_percent_observed, TRAIN_ROWS),
        ("training input", prepared.train_model_input_z, TRAIN_ROWS),
        ("validation target", prepared.validation_target_flow, VALIDATION_ROWS),
        ("validation mask", prepared.validation_observation_mask, VALIDATION_ROWS),
        ("validation percent", prepared.validation_percent_observed, VALIDATION_ROWS),
        ("validation input", prepared.validation_model_input_z, VALIDATION_ROWS),
        ("future target", prepared.future_target_flow, FUTURE_ROWS),
        ("future mask", prepared.future_observation_mask, FUTURE_ROWS),
        ("future percent", prepared.future_percent_observed, FUTURE_ROWS),
        ("future input", prepared.future_model_input_z, FUTURE_ROWS),
    ):
        if np.asarray(value).shape != (rows, detector_count):
            raise ContractError(f"{label} shape differs from the fixed split")
    for label, target, mask, percent, model_input in (
        (
            "training",
            prepared.train_target_flow,
            prepared.train_observation_mask,
            prepared.train_percent_observed,
            prepared.train_model_input_z,
        ),
        (
            "validation",
            prepared.validation_target_flow,
            prepared.validation_observation_mask,
            prepared.validation_percent_observed,
            prepared.validation_model_input_z,
        ),
        (
            "future",
            prepared.future_target_flow,
            prepared.future_observation_mask,
            prepared.future_percent_observed,
            prepared.future_model_input_z,
        ),
    ):
        if np.asarray(mask).dtype != np.bool_:
            raise ContractError(f"prepared {label} mask is not boolean")
        if np.any(mask & (~np.isfinite(target) | (target < 0))):
            raise ContractError(f"prepared {label} observed target is invalid")
        if np.any(~mask & ~np.isnan(target)):
            raise ContractError(f"prepared {label} unobserved target is not NaN")
        finite_percent = np.isfinite(percent)
        if np.any(finite_percent & ((percent < 0) | (percent > 100))):
            raise ContractError(f"prepared {label} percent observed lies outside [0,100]")
        if np.any(mask & (percent != FULLY_OBSERVED_PERCENT)):
            raise ContractError(f"prepared {label} mask conflicts with percent observed")
        if not np.all(np.isfinite(model_input)):
            raise ContractError(f"prepared {label} model input is non-finite")

    # Re-derive every selected-detector eligibility and preprocessing value
    # from the training partition.  This makes the write boundary reject a
    # finite, shape-correct PreparedBoundary whose statistics or model inputs
    # were accidentally fitted with validation/future information.
    selected_training_counts = np.asarray(
        prepared.train_observation_mask.sum(axis=0), dtype=np.int64
    )
    if not np.array_equal(prepared.eligibility_observed_counts, selected_training_counts):
        raise ContractError("prepared eligibility counts are not derived from the training mask")
    selected_positions = np.searchsorted(candidate_ids, ids)
    if np.any(selected_positions >= candidate_count) or not np.array_equal(
        candidate_ids[selected_positions], ids
    ):
        raise ContractError("prepared selected detectors are absent from candidate eligibility")
    if not np.array_equal(candidate_counts[selected_positions], selected_training_counts):
        raise ContractError("candidate eligibility counts conflict with the training mask")

    expected_train_log = _masked_log1p(
        prepared.train_target_flow, prepared.train_observation_mask
    )
    with np.errstate(invalid="ignore"):
        expected_impute = np.nanmedian(expected_train_log, axis=0)
        expected_center = np.nanmean(expected_train_log, axis=0)
        expected_standard_deviation = np.nanstd(expected_train_log, axis=0, ddof=0)
    expected_scale = np.where(
        expected_standard_deviation > MIN_SCALE,
        expected_standard_deviation,
        1.0,
    )
    for label, observed, expected in (
        ("training imputation", prepared.train_impute_log1p, expected_impute),
        ("training center", prepared.train_center_log1p, expected_center),
        ("training scale", prepared.train_scale_log1p, expected_scale),
    ):
        if not _array_equal(np.asarray(observed), np.asarray(expected)):
            raise ContractError(f"prepared {label} is not training-derived")

    for label, target, mask, observed_input in (
        (
            "training",
            prepared.train_target_flow,
            prepared.train_observation_mask,
            prepared.train_model_input_z,
        ),
        (
            "validation",
            prepared.validation_target_flow,
            prepared.validation_observation_mask,
            prepared.validation_model_input_z,
        ),
        (
            "future",
            prepared.future_target_flow,
            prepared.future_observation_mask,
            prepared.future_model_input_z,
        ),
    ):
        expected_input = _transform_block(
            target,
            mask,
            expected_impute,
            expected_center,
            expected_scale,
        )
        if not _array_equal(np.asarray(observed_input), expected_input):
            raise ContractError(
                f"prepared {label} input is not transformed with frozen training statistics"
            )


def materialize(
    prepared: PreparedBoundary,
    source_records: Sequence[Mapping[str, Any]],
    *,
    output: Path,
    expected_script_sha256: str,
) -> dict[str, Any]:
    """Publish validation-visible, future-preparatory, audit, then final manifests."""

    _validate_inventory_records(source_records)
    _validate_fixed_prepared_boundary(prepared)
    reviewed_sha256 = require_sha256(expected_script_sha256, "reviewed materializer SHA-256")
    script = Path(__file__).absolute()
    observed_script_sha256 = anchored_file_sha256(script)
    if observed_script_sha256 != reviewed_sha256:
        raise ContractError(
            "materializer differs from reviewed pre-write identity: "
            f"expected {reviewed_sha256}, observed {observed_script_sha256}"
        )
    verify_compute_context()
    live_records = inventory_sources()
    if live_records != [dict(record) for record in source_records]:
        raise ContractError("live source identities differ immediately before write")
    root, _parent = _safe_output_parent(output, allowed_root=REPO_ROOT)
    root_created = False
    try:
        try:
            _mkdir_exclusive(root)
        except PartialArtifactError as exc:
            raise PartialMaterializationError(root, exc) from exc
        root_created = True
        training_dir = root / "training_graph_input"
        validation_dir = root / "validation_visible"
        future_dir = root / "sealed_future_preparatory"
        audit_dir = root / "audit_not_for_model_process"
        for directory in (training_dir, validation_dir, future_dir, audit_dir):
            _mkdir_exclusive(directory)

        training_files = _write_array_group(training_dir, _training_arrays(prepared), root=root)
        training_manifest = build_training_graph_manifest(
            prepared,
            source_records,
            script_sha256=observed_script_sha256,
            artifacts=training_files,
        )
        training_manifest_record = write_json_exclusive(
            training_dir / "manifest.json",
            training_manifest,
            root=root,
        )

        validation_files = _write_array_group(
            validation_dir, _validation_arrays(prepared), root=root
        )
        validation_manifest: dict[str, Any] = {
            "schema": f"{CONTRACT}_validation_visible",
            "scale_id": SCALE_ID,
            "full_materializer_identity_included": False,
            "source_files": _source_records_for_roles(
                source_records, {"metadata", "training", "validation"}
            ),
            "source_observation_identity_counts": {
                "training": TRAIN_DAYS,
                "validation": VALIDATION_DAYS,
                "future": 0,
            },
            "future_observation_identity_included": False,
            "training_graph_input_manifest": training_manifest_record,
            "training_artifacts": training_files,
            "validation_artifacts": validation_files,
            "detector_contract": _detector_contract(prepared),
            "preprocessing_contract": _preprocessing_contract(prepared),
            "split_commitment": _split_commitment(prepared),
            "target_metric_policy": (
                "evaluate_original_total_flow_only_where_observation_mask_is_true"
            ),
            "validation_selection_permitted": True,
            "future_evaluation_permitted": False,
            "os_level_future_isolation_established": False,
            "formal_runner_allowed_input_directories": [
                "training_graph_input",
                "validation_visible",
            ],
            "sealed_future_directory_must_not_be_mounted": True,
            "scientific_jobs_started": False,
        }
        validation_manifest["manifest_payload_sha256"] = canonical_sha256(validation_manifest)
        validation_manifest_record = write_json_exclusive(
            validation_dir / "manifest.json", validation_manifest, root=root
        )

        future_files = _write_array_group(future_dir, _future_arrays(prepared), root=root)
        future_manifest: dict[str, Any] = {
            "schema": f"{CONTRACT}_sealed_future_preparatory",
            "scale_id": SCALE_ID,
            "materializer_sha256": observed_script_sha256,
            "source_files": _source_records_for_roles(source_records, {"future"}),
            "source_observation_identity_counts": {
                "training": 0,
                "validation": 0,
                "future": FUTURE_DAYS,
            },
            "future_observation_identity_included": True,
            "frozen_training_graph_manifest_sha256": training_manifest_record["semantic_sha256"],
            "frozen_training_preprocessing": _preprocessing_contract(prepared),
            "split_commitment": _split_commitment(prepared),
            "artifacts": future_files,
            "target_metric_policy": (
                "evaluate_original_total_flow_only_where_observation_mask_is_true"
            ),
            "preparatory_only": True,
            "future_evaluation_started": False,
            "os_level_isolation_established": False,
            "authorization_for_test_once": False,
        }
        future_manifest["manifest_payload_sha256"] = canonical_sha256(future_manifest)
        future_manifest_record = write_json_exclusive(
            future_dir / "manifest.json", future_manifest, root=root
        )

        audit_manifest: dict[str, Any] = {
            "schema": f"{CONTRACT}_source_audit",
            "scale_id": SCALE_ID,
            "materializer_sha256": observed_script_sha256,
            "runtime": {
                "python": sys.version,
                "numpy": np.__version__,
                "pandas": pd.__version__,
            },
            "full_source_inventory": [dict(record) for record in source_records],
            "full_source_inventory_sha256": source_inventory_sha256(source_records),
            "validation_visible_manifest": validation_manifest_record,
            "sealed_future_preparatory_manifest": future_manifest_record,
            "no_pickle_used": True,
            "overwrite_or_resume_performed": False,
            "os_level_isolation_established": False,
            "scientific_jobs_started": False,
        }
        audit_manifest["manifest_payload_sha256"] = canonical_sha256(audit_manifest)
        audit_manifest_record = write_json_exclusive(
            audit_dir / "source_inventory_manifest.json", audit_manifest, root=root
        )

        complete: dict[str, Any] = {
            "schema": f"{CONTRACT}_complete",
            "scale_id": SCALE_ID,
            "validation_visible_manifest": validation_manifest_record,
            "sealed_future_preparatory_manifest": future_manifest_record,
            "audit_manifest": audit_manifest_record,
            "publication_order": (
                "numeric_payloads_then_package_manifests_then_root_complete_manifest_last"
            ),
            "canonical_manifest_published_last": True,
            "overwrite_or_resume_performed": False,
            "scientific_jobs_started": False,
            "future_evaluation_started": False,
            "os_level_isolation_established": False,
        }
        complete["manifest_payload_sha256"] = canonical_sha256(complete)
        complete_record = write_json_exclusive(root / "complete.json", complete, root=root)
    except BaseException as exc:
        if root_created:
            raise PartialMaterializationError(root, exc) from exc
        raise
    return {
        "event": "stage2_pems_l1_raw_boundary_materialized",
        "output": str(root),
        "complete_manifest": complete_record,
        "write_performed": True,
        "model_training_started": False,
        "future_evaluation_started": False,
        "os_level_isolation_established": False,
    }


def anchored_file_sha256(path: Path) -> str:
    candidate = path.absolute()
    parent = candidate.parent.resolve(strict=True)
    if candidate.parent.absolute() != parent:
        raise ContractError("code identity path traverses a symlink")
    initial = os.lstat(candidate)
    if candidate.is_symlink() or not stat.S_ISREG(initial.st_mode):
        raise ContractError(f"code identity source must be a regular file: {candidate}")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(candidate, flags)
    try:
        opened = os.fstat(descriptor)
        if (opened.st_dev, opened.st_ino, opened.st_size) != (
            initial.st_dev,
            initial.st_ino,
            initial.st_size,
        ):
            raise ContractError(f"code identity changed before read: {candidate}")
        digest = hashlib.sha256()
        total = 0
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
            total += len(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    final = os.lstat(candidate)
    identity = (opened.st_dev, opened.st_ino, opened.st_size)
    if (
        (after.st_dev, after.st_ino, after.st_size) != identity
        or (final.st_dev, final.st_ino, final.st_size) != identity
        or total != opened.st_size
        or candidate.is_symlink()
    ):
        raise ContractError(f"code identity changed during read: {candidate}")
    return digest.hexdigest()


def verify_canonical_repo() -> None:
    root = REPO_ROOT.resolve(strict=True)
    if Path.cwd().resolve(strict=True) != root:
        raise ContractError("cwd must be the canonical repository")
    try:
        completed = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except FileNotFoundError:
        marker_path = root / ".sensing_compressibility_stage2_workspace.json"
        try:
            marker = json.loads(marker_path.read_bytes())
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ContractError(
                "git is unavailable and the HPC workspace marker is absent"
            ) from exc
        expected_marker = {
            "schema": "sensing_compressibility_stage2_hpc_workspace_v1",
            "purpose": "pems_l1_formal_train_validation_future_boundary",
            "source_inventory_sha256": source_inventory_sha256(
                [source_record(spec) for spec in FIXED_SOURCE_SPECS]
            ),
        }
        if marker != expected_marker:
            raise ContractError(
                "HPC workspace marker differs from the fixed PeMS boundary"
            ) from None
        return
    if completed.returncode != 0:
        raise ContractError("git rev-parse failed")
    if Path(completed.stdout.strip()).resolve(strict=True) != root:
        raise ContractError("git top-level differs from the canonical repository")


def verify_compute_context() -> None:
    hostname = socket.gethostname().split(".", 1)[0]
    allowed = {f"node{number:03d}" for number in range(1, 8)}
    if hostname not in allowed:
        raise ContractError("writes require node001--node007")
    if getpass.getuser() != "zhengliang01":
        raise ContractError("writes require the project HPC account zhengliang01")


def _emit_json(value: Mapping[str, Any], stream: Any) -> None:
    stream.write(canonical_json_bytes(value).decode("utf-8"))
    stream.flush()


def _emit_failure(value: Mapping[str, Any]) -> None:
    try:
        _emit_json(value, sys.stdout)
    except BaseException:
        try:
            _emit_json(value, sys.stderr)
        except BaseException:
            pass


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-read-only", action="store_true")
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--expected-script-sha256")
    return parser.parse_args(argv)


def _inventory_summary(records: Sequence[Mapping[str, Any]], script_sha256: str) -> dict[str, Any]:
    roles = {
        role: sum(record.get("role") == role for record in records)
        for role in ("metadata", "training", "validation", "future")
    }
    return {
        "event": "stage2_pems_l1_raw_boundary_source_preflight",
        "read_only": True,
        "write_performed": False,
        "scale_id": SCALE_ID,
        "fixed_split_policy_sha256": SPLIT_POLICY_SHA256,
        "source_file_count": len(records),
        "source_role_counts": roles,
        "source_files": [dict(record) for record in records],
        "source_inventory_sha256": source_inventory_sha256(records),
        "materializer_sha256": script_sha256,
        "training_only_detector_eligibility": True,
        "training_only_preprocessing": True,
        "scientific_jobs_started": False,
    }


def main(argv: Sequence[str] | None = None) -> int:
    write_requested = False
    output_preexisting: bool | None = None
    try:
        args = parse_args(argv)
        if args.write and args.prepare_read_only:
            raise ContractError("--write and --prepare-read-only are mutually exclusive")
        verify_canonical_repo()
        script_sha256 = anchored_file_sha256(Path(__file__))
        records = inventory_sources()
        if not args.write and not args.prepare_read_only:
            _emit_json(_inventory_summary(records, script_sha256), sys.stdout)
            return 0

        if args.write:
            write_requested = True
            output_preexisting = DEFAULT_OUTPUT.exists() or DEFAULT_OUTPUT.is_symlink()
            verify_compute_context()
            if args.expected_script_sha256 is None:
                raise ContractError("--write requires --expected-script-sha256")
            if (
                require_sha256(args.expected_script_sha256, "reviewed materializer SHA-256")
                != script_sha256
            ):
                raise ContractError("provided reviewed materializer SHA-256 differs")

        prepared, parsed_records = load_fixed_boundary()
        if parsed_records != records:
            raise ContractError("source identities changed between inventory and parsing")
        final_records = inventory_sources()
        if final_records != records:
            raise ContractError("source identities changed after parsing")
        final_script_sha256 = anchored_file_sha256(Path(__file__))
        if final_script_sha256 != script_sha256:
            raise ContractError("materializer identity changed during preparation")

        if args.prepare_read_only:
            summary = _inventory_summary(records, script_sha256)
            summary.update(
                {
                    "event": "stage2_pems_l1_raw_boundary_deep_preflight",
                    "prepared_detector_count": int(len(prepared.detector_metadata.detector_ids)),
                    "train_rows": int(len(prepared.train_timestamps_us)),
                    "validation_rows": int(len(prepared.validation_timestamps_us)),
                    "future_rows": int(len(prepared.future_timestamps_us)),
                }
            )
            _emit_json(summary, sys.stdout)
            return 0

        result = materialize(
            prepared,
            records,
            output=DEFAULT_OUTPUT,
            expected_script_sha256=script_sha256,
        )
        try:
            _emit_json(result, sys.stdout)
        except BaseException as exc:
            _emit_failure(
                {
                    "event": "stage2_pems_l1_raw_boundary_reporting_failed",
                    "error": f"{type(exc).__name__}: {exc}",
                    "output": str(DEFAULT_OUTPUT),
                    "write_performed": True,
                    "automatic_retry_forbidden": True,
                    "scientific_jobs_started": False,
                }
            )
            return 4
        return 0
    except PartialMaterializationError as exc:
        _emit_failure(
            {
                "event": "stage2_pems_l1_raw_boundary_partial",
                "error": str(exc),
                "output": str(exc.root),
                "write_performed": "UNKNOWN_OR_PARTIAL",
                "automatic_retry_forbidden": True,
                "scientific_jobs_started": False,
            }
        )
        return 3
    except BaseException as exc:
        output_appeared = bool(
            write_requested
            and output_preexisting is False
            and (DEFAULT_OUTPUT.exists() or DEFAULT_OUTPUT.is_symlink())
        )
        if not output_appeared and isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        _emit_failure(
            {
                "event": (
                    "stage2_pems_l1_raw_boundary_partial"
                    if output_appeared
                    else "stage2_pems_l1_raw_boundary_blocked"
                ),
                "error": f"{type(exc).__name__}: {exc}",
                "output": str(DEFAULT_OUTPUT) if write_requested else None,
                "write_performed": "UNKNOWN_OR_PARTIAL" if output_appeared else False,
                "automatic_retry_forbidden": output_appeared,
                "scientific_jobs_started": False,
            }
        )
        return 3 if output_appeared else 2


if __name__ == "__main__":
    raise SystemExit(main())
