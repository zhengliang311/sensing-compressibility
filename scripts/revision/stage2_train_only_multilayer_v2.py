"""Build deterministic Stage-2 training-only multilayer graph artifacts.

The only admissible input is one ``training_graph_input`` directory produced
by the PeMS raw-boundary materializer.  The loader verifies the manifest and
its exact 21-file closure and never follows the raw-source paths recorded in
that manifest.  It cannot consume validation, sealed-future, audit, or root
raw-data objects.

Two content-addressed artifacts are defined:

``deployment_all_train``
    Refit graph layers on both training weeks for later sensor placement.

``mechanism_w1_to_w2``
    Fit graph layers on week 1 and expose only week 2 as the spectral-analysis
    signal.  This is the roll-forward artifact used to test whether learned
    graph structure predicts later low-frequency energy.  With only two weeks,
    its one week-1 L5 slice is diagnostic and is not a non-degenerate temporal-
    persistence estimate.

The default CLI is a read-only verified plan.  ``--write`` is the sole switch
that computes and publishes artifacts, and it requires the caller-reviewed
SHA-256 of this file and the verified input manifest.  Publication is
exclusive and non-overwriting.  Once publication intent is entered, every
failure is reported as unknown/partial and preserves existing objects for
reconciliation rather than authorizing a retry.
No scientific process is launched by this module.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import pickle
import stat
import sys
from collections.abc import Mapping, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from importlib.metadata import version as distribution_version
from pathlib import Path, PurePosixPath
from typing import Any

import numpy as np
import scipy.sparse as sp
from scipy.stats import f as f_distribution

GRAPH_CONTRACT = "stage2_train_only_multilayer_v2"
RAW_CONTRACT = "stage2_pems_l1_raw_boundary_materialization_v1"
RAW_MANIFEST_SCHEMA = f"{RAW_CONTRACT}_training_graph_input"
TRAINING_GRAPH_INPUT_MANIFEST_CONTRACT = "stage2_training_graph_input_manifest_v1"
TRAIN_SIGNAL_PREPROCESSING_CONTRACT = "stage2_train_only_centering_v1"
TRAIN_OBSERVATION_PREPROCESSING_CONTRACT = "stage2_train_only_observation_preprocessing_v1"
SCALE_ID = "pems_d4_all_mainline_L1"
TRAINING_ROWS = 4_032
WEEK_ROWS = 2_016
SAMPLING_SECONDS = 300
MINIMUM_TRAINING_COMPLETENESS = 0.70
MODES = ("deployment_all_train", "mechanism_w1_to_w2")

SPLIT_POLICY = {
    "schema": "fixed_chronological_2_1_1_weeks_v1",
    "scale_id": SCALE_ID,
    "sampling_seconds": SAMPLING_SECONDS,
    "train_dates_inclusive": ["2026-04-13", "2026-04-26"],
    "validation_dates_inclusive": ["2026-04-27", "2026-05-03"],
    "future_dates_inclusive": ["2026-05-04", "2026-05-10"],
    "train_rows": TRAINING_ROWS,
    "validation_rows": WEEK_ROWS,
    "future_rows": WEEK_ROWS,
}

TRAINING_ARRAY_NAMES = (
    "candidate_detector_ids.npy",
    "candidate_eligible_mask.npy",
    "candidate_training_observed_counts.npy",
    "detector_absolute_postmile.npy",
    "detector_direction.npy",
    "detector_district.npy",
    "detector_freeway.npy",
    "detector_ids.npy",
    "detector_lanes.npy",
    "detector_latitude.npy",
    "detector_longitude.npy",
    "eligibility_observed_counts.npy",
    "eligibility_rank_detector_ids.npy",
    "train_center_log1p.npy",
    "train_impute_log1p.npy",
    "train_model_input_z.npy",
    "train_observation_mask.npy",
    "train_percent_observed.npy",
    "train_scale_log1p.npy",
    "train_target_flow.npy",
    "train_timestamps_us.npy",
)

MANIFEST_KEYS = frozenset(
    {
        "schema",
        "scale_id",
        "full_materializer_identity_included",
        "source_files",
        "source_observation_identity_counts",
        "validation_observation_identity_included",
        "future_observation_identity_included",
        "detector_contract",
        "preprocessing_contract",
        "split_commitment",
        "artifacts",
        "permitted_use",
        "scientific_jobs_started",
        "manifest_payload_sha256",
    }
)


class ContractError(RuntimeError):
    """An input or deterministic graph contract is violated."""


class PartialArtifactError(ContractError):
    """A staging or final output may exist and must not be retried blindly."""


@dataclass(slots=True)
class _DirectoryAnchor:
    """One held directory identity used for every child operation."""

    path: Path
    identity: tuple[int, int]
    fd: int | None = None
    windows_handle: int | None = None

    def _child_path(self, name: str) -> Path:
        if not name or name in {".", ".."} or "/" in name or "\\" in name or "\x00" in name:
            raise ContractError("directory-anchor child name is unsafe")
        return self.path / name

    def stat_child(self, name: str) -> os.stat_result | None:
        self._child_path(name)
        try:
            if self.fd is not None:
                return os.stat(name, dir_fd=self.fd, follow_symlinks=False)
            return os.lstat(self.path / name)
        except FileNotFoundError:
            return None

    def list_regular_names(self) -> set[str]:
        if self.fd is not None:
            # A fresh open-file description avoids carrying a directory-stream
            # offset from the first closure enumeration into the final one.
            # It is opened as "." relative to, and identity-checked against,
            # the one held anchor rather than resolving the pathname again.
            flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
            flags |= getattr(os, "O_NOFOLLOW", 0)
            scan_fd = os.open(".", flags, dir_fd=self.fd)
            try:
                scanned = os.fstat(scan_fd)
                if (
                    not stat.S_ISDIR(scanned.st_mode)
                    or (scanned.st_dev, scanned.st_ino) != self.identity
                ):
                    raise ContractError("directory enumeration anchor identity differs")
                names = os.listdir(scan_fd)
            finally:
                os.close(scan_fd)
        else:
            names = os.listdir(self.path)
        observed: set[str] = set()
        for name in names:
            if name in observed:
                raise ContractError("anchored directory contains a duplicate entry")
            info = self.stat_child(name)
            if info is None or stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                raise ContractError("anchored directory contains a non-regular entry")
            observed.add(name)
        return observed

    def read_regular(self, name: str) -> bytes:
        child = self._child_path(name)
        if self.fd is not None:
            return _stable_file_bytes_at(self.fd, name)
        return _stable_file_bytes_windows(child)

    def mkdir_child(self, name: str, *, mode: int) -> None:
        self._child_path(name)
        if self.fd is not None:
            os.mkdir(name, mode=mode, dir_fd=self.fd)
        else:
            os.mkdir(self.path / name, mode=mode)

    def open_exclusive(self, name: str, *, mode: int) -> int:
        child = self._child_path(name)
        flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        flags |= getattr(os, "O_NOFOLLOW", 0)
        if self.fd is not None:
            return os.open(name, flags, mode, dir_fd=self.fd)
        return _windows_open_exclusive_fd(child)

    def link_exclusive(self, source: str, target: str) -> None:
        source_path = self._child_path(source)
        target_path = self._child_path(target)
        if self.fd is not None:
            os.link(
                source,
                target,
                src_dir_fd=self.fd,
                dst_dir_fd=self.fd,
                follow_symlinks=False,
            )
        else:
            os.link(source_path, target_path, follow_symlinks=False)

    def unlink(self, name: str) -> None:
        child = self._child_path(name)
        if self.fd is not None:
            os.unlink(name, dir_fd=self.fd)
        else:
            os.unlink(child)

    def fsync(self) -> None:
        if self.fd is not None:
            os.fsync(self.fd)
            return
        _flush_windows_directory_handle(self.windows_handle)

    def assert_path_identity(self) -> None:
        if self.windows_handle is not None and _windows_handle_identity(
            self.windows_handle
        ) != self.identity:
            raise ContractError("anchored Windows directory handle identity changed")
        observed = os.lstat(self.path)
        if (
            stat.S_ISLNK(observed.st_mode)
            or not stat.S_ISDIR(observed.st_mode)
            or (observed.st_dev, observed.st_ino) != self.identity
            or self.path.resolve(strict=True) != self.path
        ):
            raise ContractError("anchored directory path identity changed")


@dataclass(frozen=True, slots=True)
class GraphPolicy:
    layer_k: int = 8
    pearson_screen_k: int = 100
    mi_neighbors: int = 5
    granger_lag: int = 2
    granger_alpha: float = 0.05
    layer5_period: str = "week"
    layer5_min_samples: int = 96

    def validate(self) -> None:
        for name in (
            "layer_k",
            "pearson_screen_k",
            "mi_neighbors",
            "granger_lag",
            "layer5_min_samples",
        ):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ContractError(f"graph policy {name} must be a positive integer")
        if (
            type(self.granger_alpha) not in {int, float}
            or not math.isfinite(float(self.granger_alpha))
            or not 0.0 < float(self.granger_alpha) <= 1.0
        ):
            raise ContractError("graph policy granger_alpha must lie in (0, 1]")
        if self.layer5_period != "week":
            raise ContractError("PeMS v2 requires weekly L5 slices")


@dataclass(frozen=True, slots=True)
class PhysicalPolicy:
    road_half_window: int = 8
    road_sigma_pm: float = 1.0
    spatial_k: int = 8
    spatial_sigma_km: float = 2.0

    def validate(self) -> None:
        if type(self.road_half_window) is not int or self.road_half_window < 1:
            raise ContractError("road_half_window must be positive")
        if type(self.spatial_k) is not int or self.spatial_k < 1:
            raise ContractError("spatial_k must be positive")
        for name in ("road_sigma_pm", "spatial_sigma_km"):
            value = float(getattr(self, name))
            if not math.isfinite(value) or value <= 0.0:
                raise ContractError(f"{name} must be finite and positive")


@dataclass(frozen=True, slots=True)
class TrainingBoundary:
    directory: Path
    manifest: Mapping[str, Any]
    manifest_file_sha256: str
    manifest_payload_sha256: str
    arrays: Mapping[str, np.ndarray]


@dataclass(frozen=True, slots=True)
class TargetShard:
    layer: str
    shard_index: int
    shard_count: int
    target_indices: tuple[int, ...]
    target_detector_ids: tuple[int, ...]
    identity_sha256: str


@dataclass(frozen=True, slots=True)
class DependenceRowShard:
    """Identity-closed target rows emitted by one MI or Granger worker."""

    layer: str
    shard_index: int
    shard_count: int
    target_shard_identity_sha256: str
    upstream_identity_sha256: str
    target_detector_ids: tuple[int, ...]
    # Each target row is an ordered tuple of (candidate detector ID, metric).
    # The metric is MI for ``mutual_information`` and an unadjusted p-value
    # for ``granger``; global BH is intentionally deferred until merge.
    rows: tuple[tuple[tuple[int, float], ...], ...]
    identity_sha256: str


def canonical_json_bytes(value: object) -> bytes:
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


def canonical_sha256(value: object) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def actionable_array_sha256(values: np.ndarray | Sequence[Any]) -> str:
    """Match ``stage2_actionable_node_bandwidth.array_sha256`` exactly."""

    array = np.ascontiguousarray(values)
    if array.dtype.hasobject:
        raise ContractError("object arrays do not have a portable identity")
    digest = hashlib.sha256()
    digest.update(str(array.dtype).encode("ascii"))
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.tobytes(order="C"))
    return digest.hexdigest()


def raw_semantic_array_sha256(values: np.ndarray, *, name: str) -> str:
    """Match the raw-boundary materializer's domain-separated array hash."""

    array = np.ascontiguousarray(values)
    if array.dtype.hasobject:
        raise ContractError("object arrays do not have a raw semantic identity")
    return _domain_array_sha256(values, domain=f"{RAW_CONTRACT}:{name}")


def _domain_array_sha256(values: np.ndarray, *, domain: str) -> str:
    """Match the materializer's domain-separated semantic array identity."""

    array = np.ascontiguousarray(values)
    if array.dtype.hasobject:
        raise ContractError("object arrays do not have a raw semantic identity")
    digest = hashlib.sha256()
    digest.update(domain.encode("utf-8") + b"\0")
    digest.update(array.dtype.str.encode("ascii") + b"\0")
    digest.update(np.asarray(array.shape, dtype="<i8").tobytes())
    digest.update(memoryview(array).cast("B"))
    return digest.hexdigest()


def _require_sha256(value: object, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ContractError(f"{label} must be a lower-case SHA-256")
    return value


def _exact_keys(value: object, keys: set[str] | frozenset[str], label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or any(not isinstance(key, str) for key in value):
        raise ContractError(f"{label} must be a string-keyed mapping")
    missing = sorted(set(keys).difference(value))
    extra = sorted(set(value).difference(keys))
    if missing or extra:
        raise ContractError(f"{label} schema mismatch; missing={missing}, extra={extra}")
    return value


def _safe_relative(value: object) -> str:
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        raise ContractError("manifest contains an unsafe path")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ContractError("manifest contains an unsafe path")
    if path.as_posix() != value:
        raise ContractError("manifest path is not canonical")
    return value


def _stable_file_bytes(path: Path) -> bytes:
    try:
        before = os.lstat(path)
    except OSError as exc:
        raise ContractError("required training object is absent") from exc
    if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
        raise ContractError("required training object is not a non-symlink regular file")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise ContractError("required training object cannot be opened safely") from exc
    chunks: list[bytes] = []
    try:
        opened = os.fstat(descriptor)
        identity = (before.st_dev, before.st_ino, before.st_size)
        if (
            not stat.S_ISREG(opened.st_mode)
            or (opened.st_dev, opened.st_ino, opened.st_size) != identity
        ):
            raise ContractError("training object changed before read")
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    final = os.lstat(path)
    payload = b"".join(chunks)
    if (
        (after.st_dev, after.st_ino, after.st_size) != identity
        or (final.st_dev, final.st_ino, final.st_size) != identity
        or stat.S_ISLNK(final.st_mode)
        or len(payload) != before.st_size
    ):
        raise ContractError("training object changed during read")
    return payload


def _stable_file_bytes_at(directory_fd: int, name: str) -> bytes:
    """Read one regular child exclusively through an already-held POSIX dirfd."""

    try:
        before = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
    except OSError as exc:
        raise ContractError("required anchored training object is absent") from exc
    if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
        raise ContractError("required anchored object is not a non-symlink regular file")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(name, flags, dir_fd=directory_fd)
    except OSError as exc:
        raise ContractError("required anchored object cannot be opened safely") from exc
    chunks: list[bytes] = []
    try:
        opened = os.fstat(descriptor)
        identity = (before.st_dev, before.st_ino, before.st_size)
        if (
            not stat.S_ISREG(opened.st_mode)
            or (opened.st_dev, opened.st_ino, opened.st_size) != identity
        ):
            raise ContractError("anchored object changed before read")
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        after = os.fstat(descriptor)
        final = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
    finally:
        os.close(descriptor)
    payload = b"".join(chunks)
    if (
        (after.st_dev, after.st_ino, after.st_size) != identity
        or (final.st_dev, final.st_ino, final.st_size) != identity
        or stat.S_ISLNK(final.st_mode)
        or len(payload) != before.st_size
    ):
        raise ContractError("anchored object changed during read")
    return payload


def _windows_open_locked_handle(
    path: Path, *, directory: bool, allow_write_sharing: bool = False
) -> int:
    """Open a Windows object without delete sharing; files also deny writes."""

    if os.name != "nt":  # pragma: no cover - platform guard
        raise ContractError("Windows handle requested on a non-Windows platform")
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create_file = kernel32.CreateFileW
    create_file.argtypes = (
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    )
    create_file.restype = wintypes.HANDLE
    desired_access = 0x0001 if directory else 0x80000000
    # Input anchors and regular-file reads share neither writes nor deletion.
    # Output directory anchors must share writes for this process's child
    # creation/link/unlink calls, but still never share deletion of the held
    # directory identity itself.
    share_mode = 0x0001 | (0x0002 if directory and allow_write_sharing else 0)
    flags = 0x00200000 | (0x02000000 if directory else 0x08000000)
    raw_handle = create_file(str(path), desired_access, share_mode, None, 3, flags, None)
    handle = ctypes.cast(raw_handle, ctypes.c_void_p).value
    if handle is None or handle == ctypes.c_void_p(-1).value:
        error = ctypes.get_last_error()
        raise ContractError(f"Windows stable-handle open failed with code {error}")

    class FileAttributeTagInfo(ctypes.Structure):
        _fields_ = [("FileAttributes", wintypes.DWORD), ("ReparseTag", wintypes.DWORD)]

    get_info = kernel32.GetFileInformationByHandleEx
    get_info.argtypes = (
        wintypes.HANDLE,
        ctypes.c_int,
        wintypes.LPVOID,
        wintypes.DWORD,
    )
    get_info.restype = wintypes.BOOL
    info = FileAttributeTagInfo()
    if not get_info(raw_handle, 9, ctypes.byref(info), ctypes.sizeof(info)):
        error = ctypes.get_last_error()
        kernel32.CloseHandle(raw_handle)
        raise ContractError(f"Windows stable-handle identity failed with code {error}")
    is_directory = bool(info.FileAttributes & 0x0010)
    is_reparse = bool(info.FileAttributes & 0x0400)
    if is_reparse or is_directory != directory:
        kernel32.CloseHandle(raw_handle)
        raise ContractError("Windows stable handle resolved to a reparse point or wrong type")
    return int(handle)


def _windows_close_handle(handle: int | None) -> None:
    if handle is None:
        return
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL
    if not kernel32.CloseHandle(wintypes.HANDLE(handle)):
        raise ContractError("Windows stable directory handle could not be closed")


def _windows_handle_identity(handle: int) -> tuple[int, int]:
    """Return the same volume/file-index identity exposed by ``os.stat``."""

    if os.name != "nt":  # pragma: no cover - platform guard
        raise ContractError("Windows handle identity requested on a non-Windows platform")
    import ctypes
    from ctypes import wintypes

    class ByHandleFileInformation(ctypes.Structure):
        _fields_ = [
            ("file_attributes", wintypes.DWORD),
            ("creation_time", wintypes.FILETIME),
            ("last_access_time", wintypes.FILETIME),
            ("last_write_time", wintypes.FILETIME),
            ("volume_serial_number", wintypes.DWORD),
            ("file_size_high", wintypes.DWORD),
            ("file_size_low", wintypes.DWORD),
            ("number_of_links", wintypes.DWORD),
            ("file_index_high", wintypes.DWORD),
            ("file_index_low", wintypes.DWORD),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    get_info = kernel32.GetFileInformationByHandle
    get_info.argtypes = (wintypes.HANDLE, ctypes.POINTER(ByHandleFileInformation))
    get_info.restype = wintypes.BOOL
    info = ByHandleFileInformation()
    if not get_info(wintypes.HANDLE(handle), ctypes.byref(info)):
        error = ctypes.get_last_error()
        raise ContractError(f"Windows stable-handle identity failed with code {error}")
    file_index = (int(info.file_index_high) << 32) | int(info.file_index_low)
    return int(info.volume_serial_number), file_index


def _windows_open_exclusive_fd(path: Path) -> int:
    """CREATE_NEW file descriptor that denies concurrent writes and deletion."""

    if os.name != "nt":  # pragma: no cover - platform guard
        raise ContractError("Windows exclusive file requested on a non-Windows platform")
    import ctypes
    import msvcrt
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create_file = kernel32.CreateFileW
    create_file.argtypes = (
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    )
    create_file.restype = wintypes.HANDLE
    raw_handle = create_file(
        str(path),
        0x80000000 | 0x40000000,
        0x0001,
        None,
        1,
        0x00000080 | 0x00200000,
        None,
    )
    handle = ctypes.cast(raw_handle, ctypes.c_void_p).value
    if handle is None or handle == ctypes.c_void_p(-1).value:
        error = ctypes.get_last_error()
        raise OSError(error, "Windows exclusive CREATE_NEW failed")
    try:
        descriptor = msvcrt.open_osfhandle(
            int(handle), os.O_RDWR | getattr(os, "O_BINARY", 0)
        )
    except BaseException:
        kernel32.CloseHandle(raw_handle)
        raise
    return descriptor


def _flush_windows_directory_handle(handle: int | None) -> None:
    if os.name != "nt" or handle is None:
        raise ContractError("Windows directory durability handle is absent")
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.FlushFileBuffers.argtypes = (wintypes.HANDLE,)
    kernel32.FlushFileBuffers.restype = wintypes.BOOL
    if not kernel32.FlushFileBuffers(wintypes.HANDLE(handle)):
        # Windows does not guarantee directory FlushFileBuffers.  The held
        # non-delete-shared handle still supplies the required swap barrier;
        # Linux formal execution must and does fsync its directory fd.
        error = ctypes.get_last_error()
        if error not in {1, 5, 87}:
            raise ContractError(f"Windows directory flush failed with code {error}")


def _stable_file_bytes_windows(path: Path) -> bytes:
    if os.name != "nt":  # pragma: no cover - platform guard
        raise ContractError("Windows stable read requested on a non-Windows platform")
    import msvcrt

    before = os.lstat(path)
    handle = _windows_open_locked_handle(path, directory=False)
    descriptor = -1
    try:
        descriptor = msvcrt.open_osfhandle(handle, os.O_RDONLY | getattr(os, "O_BINARY", 0))
        handle = -1  # ownership transferred to the CRT descriptor
        opened = os.fstat(descriptor)
        identity = (before.st_dev, before.st_ino, before.st_size)
        if (
            stat.S_ISLNK(before.st_mode)
            or not stat.S_ISREG(before.st_mode)
            or not stat.S_ISREG(opened.st_mode)
            or (opened.st_dev, opened.st_ino, opened.st_size) != identity
        ):
            raise ContractError("Windows stable file identity changed before read")
        chunks: list[bytes] = []
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        after = os.fstat(descriptor)
        final = os.lstat(path)
        payload = b"".join(chunks)
        if (
            (after.st_dev, after.st_ino, after.st_size) != identity
            or (final.st_dev, final.st_ino, final.st_size) != identity
            or stat.S_ISLNK(final.st_mode)
            or len(payload) != before.st_size
        ):
            raise ContractError("Windows stable file identity changed during read")
        return payload
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        elif handle >= 0:
            _windows_close_handle(handle)


@contextmanager
def _open_directory_anchor(path: Path, *, allow_child_mutation: bool = False):
    """Hold and verify one canonical non-symlink directory until exit."""

    absolute = path.absolute()
    try:
        before = os.lstat(absolute)
        resolved = absolute.resolve(strict=True)
    except OSError as exc:
        raise ContractError("anchored directory is absent") from exc
    if resolved != absolute or stat.S_ISLNK(before.st_mode) or not stat.S_ISDIR(before.st_mode):
        raise ContractError("anchored directory is not canonical and non-symlinked")
    identity = (before.st_dev, before.st_ino)
    anchor: _DirectoryAnchor
    if os.name == "nt":
        handle = _windows_open_locked_handle(
            absolute,
            directory=True,
            allow_write_sharing=allow_child_mutation,
        )
        if _windows_handle_identity(handle) != identity:
            _windows_close_handle(handle)
            raise ContractError("anchored Windows directory changed before open")
        anchor = _DirectoryAnchor(absolute, identity, windows_handle=handle)
    else:
        flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(absolute, flags)
        opened = os.fstat(descriptor)
        if (
            not stat.S_ISDIR(opened.st_mode)
            or (opened.st_dev, opened.st_ino) != identity
        ):
            os.close(descriptor)
            raise ContractError("anchored directory changed before open")
        anchor = _DirectoryAnchor(absolute, identity, fd=descriptor)
    try:
        anchor.assert_path_identity()
        yield anchor
        anchor.assert_path_identity()
    finally:
        if anchor.fd is not None:
            os.close(anchor.fd)
        else:
            _windows_close_handle(anchor.windows_handle)


def _validate_manifest_static(manifest: Mapping[str, Any]) -> None:
    _exact_keys(manifest, MANIFEST_KEYS, "training graph input manifest")
    fixed = {
        "schema": RAW_MANIFEST_SCHEMA,
        "scale_id": SCALE_ID,
        "full_materializer_identity_included": False,
        "validation_observation_identity_included": False,
        "future_observation_identity_included": False,
        "permitted_use": "training_graph_fit_and_training_only_spectral_structure",
        "scientific_jobs_started": False,
    }
    for key, expected in fixed.items():
        if manifest.get(key) != expected:
            raise ContractError(f"training manifest requires {key}={expected!r}")
    counts = _exact_keys(
        manifest.get("source_observation_identity_counts"),
        {"training", "validation", "future"},
        "source observation counts",
    )
    if counts != {"training": 14, "validation": 0, "future": 0}:
        raise ContractError("training manifest source counts are not the fixed 14/0/0 boundary")
    source_files = manifest.get("source_files")
    if not isinstance(source_files, list) or len(source_files) != 15:
        raise ContractError("training manifest must bind one metadata and fourteen training files")
    seen_sources: set[str] = set()
    roles: list[str] = []
    for record in source_files:
        item = _exact_keys(record, {"path", "bytes", "sha256", "role", "date"}, "source file")
        relative = _safe_relative(item["path"])
        if not relative.startswith("data/pems/") or relative in seen_sources:
            raise ContractError("training source identity is duplicate or outside data/pems")
        seen_sources.add(relative)
        if type(item["bytes"]) is not int or item["bytes"] <= 0:
            raise ContractError("training source byte count is invalid")
        _require_sha256(item["sha256"], "training source identity")
        if item["role"] not in {"metadata", "training"}:
            raise ContractError("held-out source identity entered the training manifest")
        roles.append(item["role"])
    if roles.count("metadata") != 1 or roles.count("training") != 14:
        raise ContractError("training source roles are not exactly 1 metadata plus 14 training")
    if [item["path"] for item in source_files] != sorted(seen_sources):
        raise ContractError("training source identities are not canonically ordered")
    expected_source_roles = {
        "data/pems/d04_text_meta_2026_04_08.txt": ("metadata", None),
        **{
            f"data/pems/d04_text_station_5min_2026_04_{day:02d}.txt.gz": (
                "training",
                f"2026-04-{day:02d}",
            )
            for day in range(13, 27)
        },
    }
    if {
        item["path"]: (item["role"], item["date"]) for item in source_files
    } != expected_source_roles:
        raise ContractError("training source paths, roles, or dates differ from the fixed window")

    detector = _exact_keys(
        manifest.get("detector_contract"),
        {
            "count",
            "candidate_count",
            "ordering",
            "detector_ids_semantic_sha256",
            "eligibility_source_partition",
            "eligibility_min_fully_observed_fraction",
            "eligibility_min_fully_observed_count",
            "fully_observed_definition",
            "fully_observed_policy_scope",
            "availability_selection_bias_must_be_reported",
            "eligibility_tie_break",
            "validation_or_future_eligibility_input",
            "candidate_detector_ids_semantic_sha256",
            "candidate_training_observed_counts_semantic_sha256",
            "candidate_eligible_mask_semantic_sha256",
        },
        "detector contract",
    )
    minimum_count = math.ceil(MINIMUM_TRAINING_COMPLETENESS * TRAINING_ROWS)
    if (
        type(detector["count"]) is not int
        or detector["count"] < 1
        or type(detector["candidate_count"]) is not int
        or detector["candidate_count"] < detector["count"]
        or detector["ordering"] != "ascending_numeric_detector_id"
        or detector["eligibility_source_partition"] != "training_weeks_1_2_only"
        or detector["eligibility_min_fully_observed_fraction"] != MINIMUM_TRAINING_COMPLETENESS
        or detector["eligibility_min_fully_observed_count"] != minimum_count
        or detector["fully_observed_definition"]
        != "finite_nonnegative_total_flow AND samples>0 AND percent_observed==100"
        or detector["fully_observed_policy_scope"]
        != (
            "conservative_target_validity_rule; partial-coverage rows retain quality "
            "metadata but are not ground-truth targets"
        )
        or detector["availability_selection_bias_must_be_reported"] is not True
        or detector["eligibility_tie_break"]
        != "descending_training_observed_count_then_detector_id"
        or detector["validation_or_future_eligibility_input"] is not False
    ):
        raise ContractError("detector contract does not describe the fixed training-only universe")
    for key in (
        "detector_ids_semantic_sha256",
        "candidate_detector_ids_semantic_sha256",
        "candidate_training_observed_counts_semantic_sha256",
        "candidate_eligible_mask_semantic_sha256",
    ):
        _require_sha256(detector[key], f"detector contract {key}")

    preprocessing = _exact_keys(
        manifest.get("preprocessing_contract"),
        {
            "modeling_transform",
            "missing_input_method",
            "normalization_center",
            "normalization_scale",
            "validation_preprocessing_fit",
            "future_preprocessing_fit",
            "cross_boundary_backfill",
            "train_impute_semantic_sha256",
            "train_center_semantic_sha256",
            "train_scale_semantic_sha256",
        },
        "preprocessing contract",
    )
    if (
        preprocessing["modeling_transform"] != "log1p(total_flow)"
        or preprocessing["missing_input_method"]
        != "per_detector_training_only_observed_median_log1p"
        or preprocessing["normalization_center"] != "per_detector_training_only_observed_mean_log1p"
        or preprocessing["normalization_scale"]
        != "per_detector_training_only_observed_population_std_or_one_if_le_1e-12"
        or preprocessing["validation_preprocessing_fit"] is not False
        or preprocessing["future_preprocessing_fit"] is not False
        or preprocessing["cross_boundary_backfill"] is not False
    ):
        raise ContractError("preprocessing contract is not future-independent")
    for key in (
        "train_impute_semantic_sha256",
        "train_center_semantic_sha256",
        "train_scale_semantic_sha256",
    ):
        _require_sha256(preprocessing[key], f"preprocessing contract {key}")

    split = _exact_keys(
        manifest.get("split_commitment"),
        {
            "policy",
            "policy_sha256",
            "train_timestamp_semantic_sha256",
            "validation_index_commitment",
            "future_index_commitment",
        },
        "split commitment",
    )
    _require_sha256(split["policy_sha256"], "split policy identity")
    _require_sha256(split["train_timestamp_semantic_sha256"], "training timestamp identity")
    if split["policy"] != SPLIT_POLICY:
        raise ContractError("split policy differs from the fixed chronological boundary")
    if canonical_sha256(split["policy"]) != split["policy_sha256"]:
        raise ContractError("split policy hash differs")
    if split["validation_index_commitment"] != {
        "row_count": WEEK_ROWS,
        "start": "2026-04-27",
        "end": "2026-05-03",
    }:
        raise ContractError("validation index commitment differs")
    if split["future_index_commitment"] != {
        "row_count": WEEK_ROWS,
        "start": "2026-05-04",
        "end": "2026-05-10",
    }:
        raise ContractError("future index commitment differs")


def load_training_boundary(directory: Path | str) -> TrainingBoundary:
    """Load and validate the exact training-only input closure."""

    supplied = Path(directory).absolute()
    if supplied.name != "training_graph_input":
        raise ContractError("input directory must be named training_graph_input")
    with _open_directory_anchor(supplied) as anchor:
        return _load_training_boundary_anchored(supplied, anchor)


def _load_training_boundary_anchored(
    supplied: Path, anchor: _DirectoryAnchor
) -> TrainingBoundary:
    observed_entries = anchor.list_regular_names()
    expected_entries = set(TRAINING_ARRAY_NAMES) | {"manifest.json"}
    if observed_entries != expected_entries:
        raise ContractError(
            "training input closure differs; "
            f"missing={sorted(expected_entries - observed_entries)}, "
            f"extra={sorted(observed_entries - expected_entries)}"
        )

    manifest_payload = anchor.read_regular("manifest.json")
    try:
        manifest = json.loads(manifest_payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ContractError("training manifest is not valid JSON") from exc
    if canonical_json_bytes(manifest) != manifest_payload:
        raise ContractError("training manifest bytes are not canonical JSON")
    _validate_manifest_static(manifest)
    stored_payload_sha = _require_sha256(
        manifest["manifest_payload_sha256"], "training manifest payload identity"
    )
    unsigned = dict(manifest)
    del unsigned["manifest_payload_sha256"]
    if canonical_sha256(unsigned) != stored_payload_sha:
        raise ContractError("training manifest self-identity differs")

    records = manifest.get("artifacts")
    if not isinstance(records, Mapping) or set(records) != set(TRAINING_ARRAY_NAMES):
        raise ContractError("training manifest artifact inventory is not exact")
    arrays: dict[str, np.ndarray] = {}
    for name in TRAINING_ARRAY_NAMES:
        record = _exact_keys(
            records[name], {"path", "bytes", "file_sha256", "semantic_sha256"}, f"artifact {name}"
        )
        if record["path"] != f"training_graph_input/{name}":
            raise ContractError(f"training artifact path differs for {name}")
        if type(record["bytes"]) is not int or record["bytes"] <= 0:
            raise ContractError(f"training artifact byte count is invalid for {name}")
        expected_file_sha = _require_sha256(record["file_sha256"], f"artifact {name} file identity")
        expected_semantic_sha = _require_sha256(
            record["semantic_sha256"], f"artifact {name} semantic identity"
        )
        payload = anchor.read_regular(name)
        if (
            len(payload) != record["bytes"]
            or hashlib.sha256(payload).hexdigest() != expected_file_sha
        ):
            raise ContractError(f"training artifact bytes differ for {name}")
        try:
            array = np.load(io.BytesIO(payload), allow_pickle=False)
        except BaseException as exc:
            raise ContractError(f"training artifact cannot be decoded for {name}") from exc
        if not isinstance(array, np.ndarray) or array.dtype.hasobject:
            raise ContractError(f"training artifact is not a portable array for {name}")
        array = np.ascontiguousarray(array)
        if raw_semantic_array_sha256(array, name=name) != expected_semantic_sha:
            raise ContractError(f"training artifact semantic identity differs for {name}")
        arrays[name] = array

    anchor.assert_path_identity()
    final_entries = anchor.list_regular_names()
    if final_entries != expected_entries:
        raise ContractError("training input closure changed during load")

    boundary = TrainingBoundary(
        supplied,
        manifest,
        hashlib.sha256(manifest_payload).hexdigest(),
        stored_payload_sha,
        arrays,
    )
    validate_boundary_semantics(boundary)
    return boundary


def _require_dtype(array: np.ndarray, dtype: np.dtype[Any], name: str) -> None:
    if array.dtype != dtype:
        raise ContractError(f"{name} has unexpected dtype {array.dtype}")


def validate_boundary_semantics(boundary: TrainingBoundary) -> None:
    """Re-derive the detector, split, and preprocessing contracts."""

    arrays = boundary.arrays
    ids = arrays["detector_ids.npy"]
    _require_dtype(ids, np.dtype(np.int64), "detector_ids")
    if ids.ndim != 1 or ids.size == 0 or not np.all(np.diff(ids) > 0):
        raise ContractError("detector IDs must be unique and strictly increasing")
    n = ids.size
    one_dimensional = (
        "detector_latitude.npy",
        "detector_longitude.npy",
        "detector_freeway.npy",
        "detector_direction.npy",
        "detector_absolute_postmile.npy",
        "detector_district.npy",
        "detector_lanes.npy",
        "eligibility_observed_counts.npy",
        "train_impute_log1p.npy",
        "train_center_log1p.npy",
        "train_scale_log1p.npy",
    )
    if any(arrays[name].shape != (n,) for name in one_dimensional):
        raise ContractError("detector-aligned training vectors have inconsistent shapes")
    for name in (
        "detector_latitude.npy",
        "detector_longitude.npy",
        "detector_absolute_postmile.npy",
        "detector_lanes.npy",
        "train_impute_log1p.npy",
        "train_center_log1p.npy",
        "train_scale_log1p.npy",
    ):
        _require_dtype(arrays[name], np.dtype(np.float64), name)
    for name in (
        "detector_freeway.npy",
        "detector_district.npy",
        "eligibility_observed_counts.npy",
    ):
        _require_dtype(arrays[name], np.dtype(np.int64), name)
    if arrays["detector_direction.npy"].dtype.kind != "U":
        raise ContractError("detector direction must use a fixed-width Unicode dtype")
    if not all(
        np.isfinite(arrays[name]).all()
        for name in (
            "detector_latitude.npy",
            "detector_longitude.npy",
            "detector_absolute_postmile.npy",
            "detector_lanes.npy",
        )
    ):
        raise ContractError("detector metadata contains a non-finite value")
    if (
        np.any((arrays["detector_latitude.npy"] < -90.0) | (arrays["detector_latitude.npy"] > 90.0))
        or np.any(
            (arrays["detector_longitude.npy"] < -180.0) | (arrays["detector_longitude.npy"] > 180.0)
        )
        or np.any(arrays["detector_lanes.npy"] < 0.0)
        or np.any(arrays["detector_freeway.npy"] <= 0)
        or np.any(np.char.str_len(arrays["detector_direction.npy"]) == 0)
    ):
        raise ContractError("detector physical metadata lies outside its valid domain")
    if not np.all(arrays["detector_district.npy"] == 4):
        raise ContractError("detector metadata is outside District 4")

    candidate_ids = arrays["candidate_detector_ids.npy"]
    candidate_counts = arrays["candidate_training_observed_counts.npy"]
    candidate_mask = arrays["candidate_eligible_mask.npy"]
    rank_ids = arrays["eligibility_rank_detector_ids.npy"]
    for name, value in (
        ("candidate_detector_ids", candidate_ids),
        ("candidate_training_observed_counts", candidate_counts),
        ("eligibility_rank_detector_ids", rank_ids),
    ):
        _require_dtype(value, np.dtype(np.int64), name)
    _require_dtype(candidate_mask, np.dtype(np.bool_), "candidate_eligible_mask")
    m = candidate_ids.size
    if (
        candidate_ids.shape != (m,)
        or candidate_counts.shape != (m,)
        or candidate_mask.shape != (m,)
        or rank_ids.shape != (m,)
        or not np.all(np.diff(candidate_ids) > 0)
        or np.any(candidate_counts < 0)
        or np.any(candidate_counts > TRAINING_ROWS)
    ):
        raise ContractError("candidate detector axes are invalid")
    minimum = math.ceil(MINIMUM_TRAINING_COMPLETENESS * TRAINING_ROWS)
    if not np.array_equal(candidate_mask, candidate_counts >= minimum):
        raise ContractError("candidate eligibility is not training-derived")
    if not np.array_equal(ids, candidate_ids[candidate_mask]):
        raise ContractError("selected detector universe differs from candidate eligibility")
    if not np.array_equal(
        arrays["eligibility_observed_counts.npy"], candidate_counts[candidate_mask]
    ):
        raise ContractError("selected eligibility counts differ from candidate counts")
    ranking = candidate_ids[np.lexsort((candidate_ids, -candidate_counts))]
    if not np.array_equal(rank_ids, ranking):
        raise ContractError("candidate eligibility ranking is not deterministic")

    timestamps = arrays["train_timestamps_us.npy"]
    _require_dtype(timestamps, np.dtype(np.int64), "train_timestamps_us")
    if timestamps.shape != (TRAINING_ROWS,) or not np.all(
        np.diff(timestamps) == SAMPLING_SECONDS * 1_000_000
    ):
        raise ContractError("training timestamps are not the fixed regular two-week axis")
    expected_start = np.datetime64("2026-04-13T00:00:00", "us").astype(np.int64)
    if int(timestamps[0]) != int(expected_start):
        raise ContractError("training timestamps have an unexpected start")

    matrix_names = (
        "train_target_flow.npy",
        "train_observation_mask.npy",
        "train_percent_observed.npy",
        "train_model_input_z.npy",
    )
    if any(arrays[name].shape != (TRAINING_ROWS, n) for name in matrix_names):
        raise ContractError("training matrices do not align with timestamps and detectors")
    for name in ("train_target_flow.npy", "train_percent_observed.npy", "train_model_input_z.npy"):
        _require_dtype(arrays[name], np.dtype(np.float64), name)
    _require_dtype(
        arrays["train_observation_mask.npy"], np.dtype(np.bool_), "train_observation_mask"
    )
    target = arrays["train_target_flow.npy"]
    mask = arrays["train_observation_mask.npy"]
    percent = arrays["train_percent_observed.npy"]
    if np.any(mask & (~np.isfinite(target) | (target < 0.0))) or np.any(~mask & ~np.isnan(target)):
        raise ContractError("training target and observation mask disagree")
    finite_percent = np.isfinite(percent)
    if np.any(finite_percent & ((percent < 0.0) | (percent > 100.0))):
        raise ContractError("training percent-observed lies outside [0,100]")
    if np.any(mask & (percent != 100.0)):
        raise ContractError("training percent-observed conflicts with the target mask")
    if not np.isfinite(arrays["train_model_input_z.npy"]).all():
        raise ContractError("training model input contains a non-finite value")
    observed_counts = np.asarray(mask.sum(axis=0), dtype=np.int64)
    if not np.array_equal(observed_counts, arrays["eligibility_observed_counts.npy"]):
        raise ContractError("selected detector counts are not derived from the training mask")

    log_signal = np.full(target.shape, np.nan, dtype=np.float64)
    log_signal[mask] = np.log1p(target[mask])
    with np.errstate(invalid="ignore"):
        impute = np.nanmedian(log_signal, axis=0)
        center = np.nanmean(log_signal, axis=0)
        deviation = np.nanstd(log_signal, axis=0, ddof=0)
    scale = np.where(deviation > 1.0e-12, deviation, 1.0)
    for name, observed, expected in (
        ("train_impute_log1p", arrays["train_impute_log1p.npy"], impute),
        ("train_center_log1p", arrays["train_center_log1p.npy"], center),
        ("train_scale_log1p", arrays["train_scale_log1p.npy"], scale),
    ):
        if not np.array_equal(observed, expected, equal_nan=True):
            raise ContractError(f"{name} is not re-derived from training observations")
    filled = np.where(mask, log_signal, impute[None, :])
    expected_z = (filled - center[None, :]) / scale[None, :]
    if not np.array_equal(arrays["train_model_input_z.npy"], expected_z):
        raise ContractError(
            "train_model_input_z is not generated by the frozen training statistics"
        )

    detector_contract = boundary.manifest["detector_contract"]
    preprocessing_contract = boundary.manifest["preprocessing_contract"]
    if (
        detector_contract["count"] != n
        or detector_contract["candidate_count"] != m
        or detector_contract["eligibility_min_fully_observed_count"] != minimum
    ):
        raise ContractError("detector manifest dimensions differ from training arrays")
    semantic_pairs = (
        (
            "detector_ids_semantic_sha256",
            "detector_ids.npy",
            "stage2_pems_l1_training_selected_detector_ids_v1",
        ),
        (
            "candidate_detector_ids_semantic_sha256",
            "candidate_detector_ids.npy",
            "stage2_pems_l1_training_candidate_detector_ids_v1",
        ),
        (
            "candidate_training_observed_counts_semantic_sha256",
            "candidate_training_observed_counts.npy",
            "stage2_pems_l1_candidate_training_observed_counts_v1",
        ),
        (
            "candidate_eligible_mask_semantic_sha256",
            "candidate_eligible_mask.npy",
            "stage2_pems_l1_candidate_eligible_mask_v1",
        ),
    )
    for key, name, domain in semantic_pairs:
        if detector_contract[key] != _domain_array_sha256(arrays[name], domain=domain):
            raise ContractError(f"detector contract identity differs for {name}")
    for key, name, domain in (
        (
            "train_impute_semantic_sha256",
            "train_impute_log1p.npy",
            "stage2_pems_l1_train_impute_log1p_v1",
        ),
        (
            "train_center_semantic_sha256",
            "train_center_log1p.npy",
            "stage2_pems_l1_train_center_log1p_v1",
        ),
        (
            "train_scale_semantic_sha256",
            "train_scale_log1p.npy",
            "stage2_pems_l1_train_scale_log1p_v1",
        ),
    ):
        if preprocessing_contract[key] != _domain_array_sha256(arrays[name], domain=domain):
            raise ContractError(f"preprocessing contract identity differs for {name}")
    if boundary.manifest["split_commitment"][
        "train_timestamp_semantic_sha256"
    ] != _domain_array_sha256(
        timestamps,
        domain="stage2_pems_l1_train_timestamps_us_v1",
    ):
        raise ContractError("split commitment does not bind the training timestamps")


def canonical_undirected_adjacency(matrix: Any, *, node_count: int) -> sp.csr_matrix:
    value = matrix.tocsr(copy=True) if sp.issparse(matrix) else sp.csr_matrix(np.asarray(matrix))
    if value.shape != (node_count, node_count):
        raise ContractError("adjacency shape differs from detector count")
    if np.iscomplexobj(value.data) or not np.isfinite(value.data).all():
        raise ContractError("adjacency must be finite and real")
    value = value.astype(np.float64)
    value.sum_duplicates()
    value.sort_indices()
    value.setdiag(0.0)
    value.eliminate_zeros()
    if value.nnz and float(value.data.min()) < 0.0:
        raise ContractError("adjacency weights must be non-negative")
    value = value.maximum(value.T).tocsr()
    value.sum_duplicates()
    value.sort_indices()
    value.setdiag(0.0)
    value.eliminate_zeros()
    if (value != value.T).nnz:
        raise ContractError("canonical adjacency is not exactly symmetric")
    return value


def sparse_matrix_sha256(matrix: Any) -> str:
    value = matrix.tocsr(copy=True) if sp.issparse(matrix) else sp.csr_matrix(matrix)
    value = canonical_undirected_adjacency(value, node_count=value.shape[0])
    digest = hashlib.sha256()
    digest.update(np.asarray(value.shape, dtype=np.int64).tobytes())
    for array in (
        value.indptr.astype(np.int64, copy=False),
        value.indices.astype(np.int64, copy=False),
        value.data.astype(np.float64, copy=False),
    ):
        contiguous = np.ascontiguousarray(array)
        digest.update(str(contiguous.dtype).encode("ascii"))
        digest.update(np.asarray(contiguous.shape, dtype=np.int64).tobytes())
        digest.update(contiguous.tobytes())
    return digest.hexdigest()


def build_physical_layers(
    detector_ids: np.ndarray,
    freeway: np.ndarray,
    direction: np.ndarray,
    absolute_postmile: np.ndarray,
    latitude: np.ndarray,
    longitude: np.ndarray,
    *,
    policy: PhysicalPolicy | None = None,
) -> tuple[sp.csr_matrix, sp.csr_matrix]:
    """Build deterministic road and spatial physical graphs from metadata."""

    policy = PhysicalPolicy() if policy is None else policy
    policy.validate()
    ids = np.asarray(detector_ids, dtype=np.int64)
    n = ids.size
    if n == 0 or any(
        np.asarray(value).shape != (n,)
        for value in (freeway, direction, absolute_postmile, latitude, longitude)
    ):
        raise ContractError("physical metadata axes differ")
    road_rows: list[int] = []
    road_cols: list[int] = []
    road_data: list[float] = []
    fwy = np.asarray(freeway)
    direct = np.asarray(direction)
    pm = np.asarray(absolute_postmile, dtype=np.float64)
    groups = sorted({(int(f), str(d)) for f, d in zip(fwy, direct, strict=True)})
    for group in groups:
        positions = np.flatnonzero((fwy == group[0]) & (direct == group[1]))
        order = sorted(positions.tolist(), key=lambda index: (float(pm[index]), int(ids[index])))
        for location, source in enumerate(order):
            lo = max(0, location - policy.road_half_window)
            hi = min(len(order), location + policy.road_half_window + 1)
            for target in order[lo:hi]:
                if target == source:
                    continue
                distance = abs(float(pm[source]) - float(pm[target]))
                weight = math.exp(-(distance * distance) / (2.0 * policy.road_sigma_pm**2))
                if weight > 0.0:
                    road_rows.append(source)
                    road_cols.append(target)
                    road_data.append(weight)
    road = canonical_undirected_adjacency(
        sp.csr_matrix((road_data, (road_rows, road_cols)), shape=(n, n)), node_count=n
    )

    lat = np.deg2rad(np.asarray(latitude, dtype=np.float64))
    lon = np.deg2rad(np.asarray(longitude, dtype=np.float64))
    spatial_rows: list[int] = []
    spatial_cols: list[int] = []
    spatial_data: list[float] = []
    k_eff = min(policy.spatial_k, max(0, n - 1))
    for source in range(n):
        delta_lat = lat - lat[source]
        delta_lon = lon - lon[source]
        hav = (
            np.sin(delta_lat / 2.0) ** 2
            + np.cos(lat[source]) * np.cos(lat) * np.sin(delta_lon / 2.0) ** 2
        )
        distances = 2.0 * 6371.0 * np.arcsin(np.sqrt(np.clip(hav, 0.0, 1.0)))
        candidates = [index for index in range(n) if index != source]
        candidates.sort(key=lambda index: (float(distances[index]), int(ids[index])))
        for target in candidates[:k_eff]:
            distance = float(distances[target])
            weight = math.exp(-(distance * distance) / (2.0 * policy.spatial_sigma_km**2))
            if weight > 0.0:
                spatial_rows.append(source)
                spatial_cols.append(target)
                spatial_data.append(weight)
    spatial = canonical_undirected_adjacency(
        sp.csr_matrix((spatial_data, (spatial_rows, spatial_cols)), shape=(n, n)), node_count=n
    )
    return road, spatial


def pearson_scores(signal: np.ndarray) -> np.ndarray:
    values = np.asarray(signal, dtype=np.float64)
    if (
        values.ndim != 2
        or values.shape[0] < 2
        or values.shape[1] < 1
        or not np.isfinite(values).all()
    ):
        raise ContractError("Pearson input must be one finite observation-by-node matrix")
    if values.shape[1] == 1:
        return np.zeros((1, 1), dtype=np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        scores = np.abs(np.corrcoef(values.T))
    scores = np.nan_to_num(scores, nan=0.0, posinf=0.0, neginf=0.0)
    np.fill_diagonal(scores, 0.0)
    return np.ascontiguousarray(scores, dtype=np.float64)


def topk_adjacency_by_detector_id(
    scores: np.ndarray,
    detector_ids: np.ndarray,
    *,
    k: int,
    include_all_boundary_ties: bool = False,
) -> tuple[sp.csr_matrix, dict[str, Any]]:
    """Top-k with exact score then numeric detector-ID ordering."""

    values = np.asarray(scores, dtype=np.float64)
    ids = np.asarray(detector_ids, dtype=np.int64)
    n = ids.size
    if values.shape != (n, n) or not np.isfinite(values).all() or np.any(values < 0.0):
        raise ContractError("top-k scores must be a finite non-negative square matrix")
    if type(k) is not int or k < 1:
        raise ContractError("top-k must be a positive integer")
    rows: list[int] = []
    cols: list[int] = []
    data: list[float] = []
    boundary_tie_nodes = 0
    extra_tie_edges = 0
    for source in range(n):
        candidates = [
            index for index in range(n) if index != source and values[source, index] > 0.0
        ]
        candidates.sort(key=lambda index: (-float(values[source, index]), int(ids[index])))
        selected = candidates[: min(k, len(candidates))]
        if (
            len(candidates) > k
            and values[source, candidates[k - 1]] == values[source, candidates[k]]
        ):
            boundary_tie_nodes += 1
            if include_all_boundary_ties:
                threshold = values[source, candidates[k - 1]]
                selected = [index for index in candidates if values[source, index] >= threshold]
                extra_tie_edges += len(selected) - k
        rows.extend([source] * len(selected))
        cols.extend(selected)
        data.extend(float(values[source, target]) for target in selected)
    adjacency = canonical_undirected_adjacency(
        sp.csr_matrix((data, (rows, cols)), shape=(n, n)), node_count=n
    )
    audit = {
        "tie_definition": "exact_float64_equality_at_k_k_plus_1",
        "selection_order": "descending_score_then_ascending_numeric_detector_id",
        "include_all_boundary_ties": bool(include_all_boundary_ties),
        "boundary_tie_node_count": boundary_tie_nodes,
        "extra_directed_edge_count": extra_tie_edges,
        "undirected_edge_count": int(adjacency.nnz // 2),
        "adjacency_sha256": sparse_matrix_sha256(adjacency),
    }
    return adjacency, audit


def candidate_sets(
    signal: np.ndarray,
    detector_ids: np.ndarray,
    physical_layers: Sequence[sp.spmatrix],
    *,
    pearson_screen_k: int,
) -> tuple[tuple[np.ndarray, ...], str]:
    """Freeze physical one/two-hop plus deterministic Pearson candidates."""

    ids = np.asarray(detector_ids, dtype=np.int64)
    n = ids.size
    combined = sp.csr_matrix((n, n), dtype=np.float64)
    for layer in physical_layers:
        value = canonical_undirected_adjacency(layer, node_count=n)
        presence = value.copy()
        presence.data = np.ones(presence.nnz, dtype=np.float64)
        combined = combined + presence + presence @ presence
    combined.setdiag(0.0)
    combined.eliminate_zeros()
    pearson_candidates, _audit = topk_adjacency_by_detector_id(
        pearson_scores(signal), ids, k=pearson_screen_k
    )
    support = combined + pearson_candidates
    support.setdiag(0.0)
    support.eliminate_zeros()
    result: list[np.ndarray] = []
    records: list[dict[str, Any]] = []
    for source in range(n):
        indices = set(
            map(int, support.indices[support.indptr[source] : support.indptr[source + 1]])
        )
        indices.discard(source)
        ordered = sorted(indices, key=lambda index: int(ids[index]))
        array = np.asarray(ordered, dtype=np.int64)
        result.append(array)
        records.append(
            {
                "target_detector_id": int(ids[source]),
                "candidate_detector_ids": [int(ids[index]) for index in ordered],
            }
        )
    return tuple(result), canonical_sha256({"schema": "stage2_candidate_sets_v2", "rows": records})


def make_target_shards(
    detector_ids: np.ndarray,
    *,
    layer: str,
    shard_count: int,
    upstream_identity_sha256: str,
) -> tuple[TargetShard, ...]:
    """Create deterministic contiguous detector-ID shard identities."""

    if layer not in {"mutual_information", "granger"}:
        raise ContractError("unsupported shard layer")
    _require_sha256(upstream_identity_sha256, "shard upstream identity")
    ids = np.asarray(detector_ids, dtype=np.int64)
    if ids.ndim != 1 or ids.size == 0 or not np.all(np.diff(ids) > 0):
        raise ContractError("shard detector IDs must be strictly increasing")
    if type(shard_count) is not int or not 1 <= shard_count <= ids.size:
        raise ContractError("shard count is outside [1, N]")
    chunks = np.array_split(np.arange(ids.size, dtype=np.int64), shard_count)
    result: list[TargetShard] = []
    for index, chunk in enumerate(chunks):
        target_indices = tuple(map(int, chunk))
        target_ids = tuple(int(ids[position]) for position in target_indices)
        payload = {
            "contract": "stage2_dependence_target_shard_v1",
            "layer": layer,
            "shard_index": index,
            "shard_count": shard_count,
            "upstream_identity_sha256": upstream_identity_sha256,
            "target_detector_ids": list(target_ids),
        }
        result.append(
            TargetShard(
                layer,
                index,
                shard_count,
                target_indices,
                target_ids,
                canonical_sha256(payload),
            )
        )
    if sorted(target for shard in result for target in shard.target_indices) != list(
        range(ids.size)
    ):
        raise ContractError("target shards do not form an exact partition")
    return tuple(result)


def _dependence_rows_payload(
    *,
    layer: str,
    plan: TargetShard,
    upstream_identity_sha256: str,
    rows: Sequence[Sequence[tuple[int, float]]],
) -> dict[str, Any]:
    return {
        "contract": "stage2_dependence_row_shard_v1",
        "layer": layer,
        "shard_index": plan.shard_index,
        "shard_count": plan.shard_count,
        "target_shard_identity_sha256": plan.identity_sha256,
        "upstream_identity_sha256": upstream_identity_sha256,
        "target_detector_ids": list(plan.target_detector_ids),
        "rows": [
            [
                {
                    "candidate_detector_id": int(candidate_id),
                    "metric_float64_hex": float(metric).hex(),
                }
                for candidate_id, metric in row
            ]
            for row in rows
        ],
    }


def make_dependence_row_shard(
    plan: TargetShard,
    *,
    upstream_identity_sha256: str,
    rows: Sequence[Sequence[tuple[int, float]]],
) -> DependenceRowShard:
    """Close one worker result over its plan, upstream inputs, and row values."""

    upstream = _require_sha256(upstream_identity_sha256, "row-shard upstream identity")
    if len(rows) != len(plan.target_detector_ids):
        raise ContractError("dependence shard row count differs from its target plan")
    normalized: list[tuple[tuple[int, float], ...]] = []
    for target_id, row in zip(plan.target_detector_ids, rows, strict=True):
        observed: list[tuple[int, float]] = []
        seen: set[int] = set()
        for candidate_id, metric in row:
            candidate = int(candidate_id)
            value = float(metric)
            if candidate == target_id or candidate in seen or not math.isfinite(value):
                raise ContractError("dependence shard contains an invalid candidate row")
            if plan.layer == "mutual_information" and value < 0.0:
                raise ContractError("MI shard metric must be non-negative")
            if plan.layer == "granger" and not 0.0 <= value <= 1.0:
                raise ContractError("Granger shard p-value must lie in [0,1]")
            seen.add(candidate)
            observed.append((candidate, value))
        if observed != sorted(observed, key=lambda item: item[0]):
            raise ContractError("dependence shard rows must be ordered by detector ID")
        normalized.append(tuple(observed))
    frozen_rows = tuple(normalized)
    payload = _dependence_rows_payload(
        layer=plan.layer,
        plan=plan,
        upstream_identity_sha256=upstream,
        rows=frozen_rows,
    )
    return DependenceRowShard(
        plan.layer,
        plan.shard_index,
        plan.shard_count,
        plan.identity_sha256,
        upstream,
        plan.target_detector_ids,
        frozen_rows,
        canonical_sha256(payload),
    )


def _validate_dependence_row_shard(
    result: DependenceRowShard,
    *,
    expected_plan: TargetShard,
    upstream_identity_sha256: str,
) -> None:
    if (
        result.layer != expected_plan.layer
        or result.shard_index != expected_plan.shard_index
        or result.shard_count != expected_plan.shard_count
        or result.target_shard_identity_sha256 != expected_plan.identity_sha256
        or result.upstream_identity_sha256 != upstream_identity_sha256
        or result.target_detector_ids != expected_plan.target_detector_ids
    ):
        raise ContractError("dependence row shard lineage differs from its expected plan")
    rebuilt = make_dependence_row_shard(
        expected_plan,
        upstream_identity_sha256=upstream_identity_sha256,
        rows=result.rows,
    )
    if rebuilt.identity_sha256 != result.identity_sha256:
        raise ContractError("dependence row shard result identity differs")


def merge_dependence_row_shards(
    detector_ids: np.ndarray,
    candidates: Sequence[np.ndarray],
    shards: Sequence[DependenceRowShard],
    *,
    layer: str,
    upstream_identity_sha256: str,
    k: int,
    granger_alpha: float | None = None,
) -> tuple[sp.csr_matrix, dict[str, Any]]:
    """Merge an exact target partition; Granger BH is applied once globally."""

    upstream = _require_sha256(upstream_identity_sha256, "merge upstream identity")
    if type(k) is not int or k < 1:
        raise ContractError("dependence merge top-k must be a positive integer")
    ids = np.asarray(detector_ids, dtype=np.int64)
    if len(candidates) != ids.size:
        raise ContractError("dependence merge candidate axes differ")
    if not shards:
        raise ContractError("dependence merge requires a non-empty shard set")
    shard_count = len(shards)
    expected = make_target_shards(
        ids,
        layer=layer,
        shard_count=shard_count,
        upstream_identity_sha256=upstream,
    )
    by_index: dict[int, DependenceRowShard] = {}
    for result in shards:
        if result.shard_index in by_index:
            raise ContractError("dependence merge contains a duplicate shard index")
        by_index[result.shard_index] = result
    if set(by_index) != set(range(shard_count)):
        raise ContractError("dependence merge does not contain the exact shard partition")
    id_to_index = {int(detector_id): index for index, detector_id in enumerate(ids)}
    row_metrics: list[dict[int, float]] = [dict() for _ in range(ids.size)]
    hypotheses: list[tuple[int, int, float]] = []
    ordered_result_ids: list[str] = []
    for plan in expected:
        result = by_index[plan.shard_index]
        _validate_dependence_row_shard(
            result,
            expected_plan=plan,
            upstream_identity_sha256=upstream,
        )
        ordered_result_ids.append(result.identity_sha256)
        for target_id, row in zip(result.target_detector_ids, result.rows, strict=True):
            target = id_to_index[target_id]
            expected_candidate_ids = tuple(
                int(ids[index]) for index in np.asarray(candidates[target], dtype=np.int64)
            )
            if tuple(candidate_id for candidate_id, _metric in row) != expected_candidate_ids:
                raise ContractError("dependence shard candidate coverage differs")
            for candidate_id, metric in row:
                try:
                    candidate = id_to_index[candidate_id]
                except KeyError as exc:
                    raise ContractError("dependence shard names an unknown detector ID") from exc
                if layer == "mutual_information":
                    row_metrics[target][candidate] = metric
                else:
                    hypotheses.append((candidate, target, metric))
    audit: dict[str, Any] = {
        "merge_contract": "stage2_dependence_row_shard_merge_v1",
        "layer": layer,
        "upstream_identity_sha256": upstream,
        "shard_count": shard_count,
        "ordered_shard_result_sha256": ordered_result_ids,
    }
    if layer == "mutual_information":
        adjacency = _screen_rows_topk(row_metrics, ids, k=k)
        audit["multiple_testing"] = None
        audit["tested_directed_candidate_count"] = sum(map(len, row_metrics))
    else:
        if granger_alpha is None:
            raise ContractError("Granger shard merge requires its global BH alpha")
        p_values = np.asarray([item[2] for item in hypotheses], dtype=np.float64)
        rejected = benjamini_hochberg(p_values, granger_alpha)
        for (candidate, target, p_value), keep in zip(hypotheses, rejected, strict=True):
            if keep:
                row_metrics[target][candidate] = -math.log10(
                    max(p_value, np.finfo(np.float64).tiny)
                )
        adjacency = _screen_rows_topk(row_metrics, ids, k=k)
        audit.update(
            {
                "multiple_testing": (
                    "benjamini_hochberg_global_over_all_merged_directed_candidates"
                ),
                "alpha_hex": float(granger_alpha).hex(),
                "hypothesis_count": len(hypotheses),
                "rejected_directed_count": int(rejected.sum()),
                "symmetrization": "maximum_of_opposite_directions",
            }
        )
    audit["adjacency_sha256"] = sparse_matrix_sha256(adjacency)
    audit["merge_identity_sha256"] = canonical_sha256(audit)
    return adjacency, audit


def _screen_rows_topk(
    rows: Sequence[Mapping[int, float]], detector_ids: np.ndarray, *, k: int
) -> sp.csr_matrix:
    ids = np.asarray(detector_ids, dtype=np.int64)
    n = ids.size
    out_rows: list[int] = []
    out_cols: list[int] = []
    out_data: list[float] = []
    for source, mapping in enumerate(rows):
        ranked = [
            (int(target), float(weight))
            for target, weight in mapping.items()
            if target != source and math.isfinite(float(weight)) and float(weight) > 0.0
        ]
        ranked.sort(key=lambda pair: (-pair[1], int(ids[pair[0]])))
        for target, weight in ranked[:k]:
            out_rows.append(source)
            out_cols.append(target)
            out_data.append(weight)
    return canonical_undirected_adjacency(
        sp.csr_matrix((out_data, (out_rows, out_cols)), shape=(n, n)), node_count=n
    )


def dependence_upstream_identity(
    signal: np.ndarray,
    detector_ids: np.ndarray,
    candidates: Sequence[np.ndarray],
    *,
    layer: str,
    algorithm_policy: Mapping[str, Any],
) -> str:
    """Bind every scientific input shared by target-row workers."""

    if layer not in {"mutual_information", "granger"}:
        raise ContractError("unsupported dependence layer")
    values = np.asarray(signal, dtype=np.float64)
    ids = np.asarray(detector_ids, dtype=np.int64)
    if (
        values.ndim != 2
        or values.shape[1] != ids.size
        or not np.isfinite(values).all()
        or ids.ndim != 1
        or ids.size == 0
        or not np.all(np.diff(ids) > 0)
        or len(candidates) != ids.size
    ):
        raise ContractError("dependence upstream axes are invalid")
    candidate_rows: list[dict[str, Any]] = []
    for target, raw_row in enumerate(candidates):
        row = np.asarray(raw_row, dtype=np.int64)
        if row.ndim != 1 or np.any((row < 0) | (row >= ids.size)) or target in row:
            raise ContractError("dependence candidate row is invalid")
        candidate_ids = [int(ids[index]) for index in row]
        if candidate_ids != sorted(set(candidate_ids)):
            raise ContractError("dependence candidate row is not unique detector-ID order")
        candidate_rows.append(
            {
                "target_detector_id": int(ids[target]),
                "candidate_detector_ids": candidate_ids,
            }
        )
    policy = dict(algorithm_policy)
    if any(not isinstance(key, str) for key in policy):
        raise ContractError("dependence algorithm policy keys must be strings")
    return canonical_sha256(
        {
            "contract": "stage2_dependence_worker_upstream_v1",
            "layer": layer,
            "detector_ids_sha256": actionable_array_sha256(ids),
            "fit_signal_sha256": actionable_array_sha256(values),
            "candidate_sets": candidate_rows,
            "algorithm_policy": policy,
        }
    )


def compute_mutual_information_row_shard(
    signal: np.ndarray,
    detector_ids: np.ndarray,
    candidates: Sequence[np.ndarray],
    plan: TargetShard,
    *,
    neighbors: int,
    random_state: int = 0,
) -> DependenceRowShard:
    """Compute deterministic symmetric KSG metrics for one exact target shard."""

    try:
        from sklearn.feature_selection import mutual_info_regression
    except ImportError as exc:  # pragma: no cover - runtime dependency gate
        raise ContractError("scikit-learn is required for the MI layer") from exc
    values = np.asarray(signal, dtype=np.float64)
    ids = np.asarray(detector_ids, dtype=np.int64)
    if type(neighbors) is not int or not 1 <= neighbors < values.shape[0]:
        raise ContractError("MI neighbors must lie in [1, observations)")
    if type(random_state) is not int:
        raise ContractError("MI random_state must be an integer")
    policy = {
        "estimator": "sklearn_mutual_info_regression_ksg_average_both_directions",
        "neighbors": neighbors,
        "random_state": random_state,
    }
    upstream = dependence_upstream_identity(
        values,
        ids,
        candidates,
        layer="mutual_information",
        algorithm_policy=policy,
    )
    if not 0 <= plan.shard_index < plan.shard_count:
        raise ContractError("MI worker shard index is invalid")
    expected_plan = make_target_shards(
        ids,
        layer="mutual_information",
        shard_count=plan.shard_count,
        upstream_identity_sha256=upstream,
    )[plan.shard_index]
    if expected_plan != plan:
        raise ContractError("MI worker plan differs from its complete upstream identity")
    rows: list[tuple[tuple[int, float], ...]] = []
    for target in plan.target_indices:
        row: list[tuple[int, float]] = []
        for candidate in np.asarray(candidates[target], dtype=np.int64):
            first = float(
                mutual_info_regression(
                    values[:, candidate : candidate + 1],
                    values[:, target],
                    n_neighbors=neighbors,
                    random_state=random_state,
                )[0]
            )
            second = float(
                mutual_info_regression(
                    values[:, target : target + 1],
                    values[:, candidate],
                    n_neighbors=neighbors,
                    random_state=random_state,
                )[0]
            )
            row.append((int(ids[candidate]), max(0.0, 0.5 * (first + second))))
        rows.append(tuple(row))
    return make_dependence_row_shard(
        plan,
        upstream_identity_sha256=upstream,
        rows=rows,
    )


def _granger_p_value(
    lagged: np.ndarray,
    response: np.ndarray,
    *,
    cause: int,
    target: int,
    lag: int,
) -> float:
    observations = response.shape[0]
    restricted = np.column_stack((np.ones(observations, dtype=np.float64), lagged[:, :, target]))
    beta_restricted = np.linalg.lstsq(restricted, response[:, target], rcond=None)[0]
    residual_restricted = response[:, target] - restricted @ beta_restricted
    rss_restricted = float(residual_restricted @ residual_restricted)
    if rss_restricted <= 0.0:
        return 1.0
    full = np.column_stack((restricted, lagged[:, :, cause]))
    beta_full = np.linalg.lstsq(full, response[:, target], rcond=None)[0]
    residual_full = response[:, target] - full @ beta_full
    rss_full = float(residual_full @ residual_full)
    if rss_full <= 0.0:
        return 0.0
    if rss_full > rss_restricted:
        return 1.0
    df2 = observations - 2 * lag - 1
    statistic = ((rss_restricted - rss_full) / lag) / (rss_full / df2)
    p_value = float(f_distribution.sf(max(0.0, statistic), lag, df2))
    return p_value if math.isfinite(p_value) else 1.0


def compute_granger_row_shard(
    signal: np.ndarray,
    detector_ids: np.ndarray,
    candidates: Sequence[np.ndarray],
    plan: TargetShard,
    *,
    lag: int,
) -> DependenceRowShard:
    """Compute unadjusted lag-2 p-values; BH belongs exclusively to merge."""

    values = np.asarray(signal, dtype=np.float64)
    ids = np.asarray(detector_ids, dtype=np.int64)
    if type(lag) is not int or lag < 1 or values.shape[0] - lag <= 2 * lag + 1:
        raise ContractError("Granger lag or observation count is invalid")
    policy = {
        "test": "pairwise_linear_f_test_with_intercept",
        "lag": lag,
        "multiple_testing": "global_bh_deferred_to_exact_shard_merge",
    }
    upstream = dependence_upstream_identity(
        values,
        ids,
        candidates,
        layer="granger",
        algorithm_policy=policy,
    )
    if not 0 <= plan.shard_index < plan.shard_count:
        raise ContractError("Granger worker shard index is invalid")
    expected_plan = make_target_shards(
        ids,
        layer="granger",
        shard_count=plan.shard_count,
        upstream_identity_sha256=upstream,
    )[plan.shard_index]
    if expected_plan != plan:
        raise ContractError("Granger worker plan differs from its complete upstream identity")
    standardized = (values - values.mean(axis=0, keepdims=True)) / (
        values.std(axis=0, keepdims=True) + 1.0e-12
    )
    observations = values.shape[0] - lag
    lagged = np.empty((observations, lag, ids.size), dtype=np.float64)
    for offset in range(lag):
        lagged[:, offset, :] = standardized[lag - 1 - offset : values.shape[0] - 1 - offset, :]
    response = standardized[lag:, :]
    rows: list[tuple[tuple[int, float], ...]] = []
    for target in plan.target_indices:
        row = tuple(
            (
                int(ids[cause]),
                _granger_p_value(
                    lagged,
                    response,
                    cause=int(cause),
                    target=target,
                    lag=lag,
                ),
            )
            for cause in np.asarray(candidates[target], dtype=np.int64)
        )
        rows.append(row)
    return make_dependence_row_shard(
        plan,
        upstream_identity_sha256=upstream,
        rows=rows,
    )


def mutual_information_graph(
    signal: np.ndarray,
    detector_ids: np.ndarray,
    candidates: Sequence[np.ndarray],
    *,
    neighbors: int,
    k: int,
    random_state: int = 0,
    shard_count: int = 1,
) -> sp.csr_matrix:
    """Deterministic KSG MI through the same identity-closed shard merge."""

    values = np.asarray(signal, dtype=np.float64)
    ids = np.asarray(detector_ids, dtype=np.int64)
    policy = {
        "estimator": "sklearn_mutual_info_regression_ksg_average_both_directions",
        "neighbors": neighbors,
        "random_state": random_state,
    }
    upstream = dependence_upstream_identity(
        values,
        ids,
        candidates,
        layer="mutual_information",
        algorithm_policy=policy,
    )
    plans = make_target_shards(
        ids,
        layer="mutual_information",
        shard_count=shard_count,
        upstream_identity_sha256=upstream,
    )
    results = tuple(
        compute_mutual_information_row_shard(
            values,
            ids,
            candidates,
            plan,
            neighbors=neighbors,
            random_state=random_state,
        )
        for plan in plans
    )
    adjacency, _audit = merge_dependence_row_shards(
        ids,
        candidates,
        results,
        layer="mutual_information",
        upstream_identity_sha256=upstream,
        k=k,
    )
    return adjacency


def benjamini_hochberg(p_values: np.ndarray, alpha: float) -> np.ndarray:
    """Return the standard step-up BH rejection mask, including threshold ties."""

    values = np.asarray(p_values, dtype=np.float64)
    if values.ndim != 1 or not np.isfinite(values).all() or np.any((values < 0.0) | (values > 1.0)):
        raise ContractError("BH p-values must be one finite vector in [0,1]")
    if not 0.0 < float(alpha) <= 1.0:
        raise ContractError("BH alpha must lie in (0,1]")
    rejected = np.zeros(values.size, dtype=np.bool_)
    if values.size == 0:
        return rejected
    order = np.argsort(values, kind="stable")
    ranked = values[order]
    admissible = ranked <= float(alpha) * np.arange(1, values.size + 1) / values.size
    if np.any(admissible):
        threshold = ranked[int(np.flatnonzero(admissible)[-1])]
        rejected = values <= threshold
    return rejected


def granger_graph(
    signal: np.ndarray,
    detector_ids: np.ndarray,
    candidates: Sequence[np.ndarray],
    *,
    lag: int,
    alpha: float,
    k: int | None = None,
    shard_count: int = 1,
) -> tuple[sp.csr_matrix, dict[str, Any]]:
    """Candidate-screened Granger through exact shards and one global BH."""

    values = np.asarray(signal, dtype=np.float64)
    ids = np.asarray(detector_ids, dtype=np.int64)
    policy = {
        "test": "pairwise_linear_f_test_with_intercept",
        "lag": lag,
        "multiple_testing": "global_bh_deferred_to_exact_shard_merge",
    }
    upstream = dependence_upstream_identity(
        values,
        ids,
        candidates,
        layer="granger",
        algorithm_policy=policy,
    )
    plans = make_target_shards(
        ids,
        layer="granger",
        shard_count=shard_count,
        upstream_identity_sha256=upstream,
    )
    results = tuple(
        compute_granger_row_shard(values, ids, candidates, plan, lag=lag) for plan in plans
    )
    adjacency, audit = merge_dependence_row_shards(
        ids,
        candidates,
        results,
        layer="granger",
        upstream_identity_sha256=upstream,
        k=max(1, ids.size - 1) if k is None else k,
        granger_alpha=alpha,
    )
    return adjacency, audit


def _filled_log_signal(
    target: np.ndarray, mask: np.ndarray, fit_rows: np.ndarray, output_rows: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    log_signal = np.full(target.shape, np.nan, dtype=np.float64)
    log_signal[mask] = np.log1p(target[mask])
    with np.errstate(invalid="ignore"):
        impute = np.nanmedian(log_signal[fit_rows], axis=0)
    if not np.isfinite(impute).all():
        raise ContractError("a detector has no finite observation in the graph-fit window")
    output = np.where(mask[output_rows], log_signal[output_rows], impute[None, :])
    if not np.isfinite(output).all():
        raise ContractError("graph signal preprocessing produced a non-finite value")
    return np.ascontiguousarray(output), np.ascontiguousarray(impute)


def _graph_policy_record(policy: GraphPolicy) -> dict[str, Any]:
    policy.validate()
    result = asdict(policy)
    result["granger_alpha"] = float(result["granger_alpha"])
    return result


def _physical_policy_record(policy: PhysicalPolicy) -> dict[str, Any]:
    policy.validate()
    return {
        "road_grouping": "freeway_and_direction",
        "road_ordering": "absolute_postmile_then_numeric_detector_id",
        "road_half_window": policy.road_half_window,
        "road_sigma_pm_hex": float(policy.road_sigma_pm).hex(),
        "spatial_metric": "haversine_km",
        "spatial_k": policy.spatial_k,
        "spatial_sigma_km_hex": float(policy.spatial_sigma_km).hex(),
        "spatial_layer_role": "candidate_screen_only",
    }


def build_graph_artifact(
    boundary: TrainingBoundary,
    *,
    mode: str,
    graph_policy: GraphPolicy | None = None,
    physical_policy: PhysicalPolicy | None = None,
) -> dict[str, Any]:
    """Compute one complete small/in-memory v2 graph artifact."""

    if mode not in MODES:
        raise ContractError(f"unsupported artifact mode {mode!r}")
    graph_policy = GraphPolicy() if graph_policy is None else graph_policy
    physical_policy = PhysicalPolicy() if physical_policy is None else physical_policy
    graph_policy.validate()
    physical_policy.validate()
    validate_boundary_semantics(boundary)
    arrays = boundary.arrays
    ids = arrays["detector_ids.npy"]
    n = ids.size
    all_rows = np.arange(TRAINING_ROWS, dtype=np.int64)
    week1 = np.arange(WEEK_ROWS, dtype=np.int64)
    week2 = np.arange(WEEK_ROWS, TRAINING_ROWS, dtype=np.int64)
    if mode == "deployment_all_train":
        fit_rows = all_rows
        analysis_rows = all_rows
    else:
        fit_rows = week1
        analysis_rows = week2
    target = arrays["train_target_flow.npy"]
    mask = arrays["train_observation_mask.npy"]
    fit_signal, fit_impute = _filled_log_signal(target, mask, fit_rows, fit_rows)
    analysis_raw, analysis_impute = _filled_log_signal(target, mask, fit_rows, analysis_rows)
    if not np.array_equal(fit_impute, analysis_impute):  # pragma: no cover - construction invariant
        raise ContractError("fit and analysis imputation identities disagree")
    location = analysis_raw.mean(axis=0, keepdims=True)
    scale = np.ones((1, n), dtype=np.float64)
    analysis_signal = np.ascontiguousarray(analysis_raw - location)

    road, spatial = build_physical_layers(
        ids,
        arrays["detector_freeway.npy"],
        arrays["detector_direction.npy"],
        arrays["detector_absolute_postmile.npy"],
        arrays["detector_latitude.npy"],
        arrays["detector_longitude.npy"],
        policy=physical_policy,
    )
    scores = pearson_scores(fit_signal)
    corr, tie_audit = topk_adjacency_by_detector_id(scores, ids, k=graph_policy.layer_k)
    corr_all_ties, all_ties_audit = topk_adjacency_by_detector_id(
        scores, ids, k=graph_policy.layer_k, include_all_boundary_ties=True
    )
    candidates, candidates_sha = candidate_sets(
        fit_signal,
        ids,
        (road, spatial),
        pearson_screen_k=graph_policy.pearson_screen_k,
    )
    mi = mutual_information_graph(
        fit_signal,
        ids,
        candidates,
        neighbors=graph_policy.mi_neighbors,
        k=graph_policy.layer_k,
        random_state=0,
        shard_count=min(6, n),
    )
    granger, granger_audit = granger_graph(
        fit_signal,
        ids,
        candidates,
        lag=graph_policy.granger_lag,
        alpha=graph_policy.granger_alpha,
        k=graph_policy.layer_k,
        shard_count=min(6, n),
    )
    shard_count = min(6, n)
    mi_upstream = dependence_upstream_identity(
        fit_signal,
        ids,
        candidates,
        layer="mutual_information",
        algorithm_policy={
            "estimator": "sklearn_mutual_info_regression_ksg_average_both_directions",
            "neighbors": graph_policy.mi_neighbors,
            "random_state": 0,
        },
    )
    granger_upstream = dependence_upstream_identity(
        fit_signal,
        ids,
        candidates,
        layer="granger",
        algorithm_policy={
            "test": "pairwise_linear_f_test_with_intercept",
            "lag": graph_policy.granger_lag,
            "multiple_testing": "global_bh_deferred_to_exact_shard_merge",
        },
    )

    def plan_records(layer: str, upstream: str) -> list[dict[str, Any]]:
        return [
            {
                "shard_index": plan.shard_index,
                "shard_count": plan.shard_count,
                "target_detector_ids": list(plan.target_detector_ids),
                "identity_sha256": plan.identity_sha256,
            }
            for plan in make_target_shards(
                ids,
                layer=layer,
                shard_count=shard_count,
                upstream_identity_sha256=upstream,
            )
        ]

    dependence_execution = {
        "contract": "stage2_dependence_target_shard_plan_v1",
        "candidate_sets_sha256": candidates_sha,
        "reference_execution": "sequential_identity_closed_shards",
        "hpc_worker_thread_policy": "OMP_MKL_OPENBLAS_NUM_THREADS_1",
        "mutual_information": {
            "upstream_identity_sha256": mi_upstream,
            "target_shards": plan_records("mutual_information", mi_upstream),
        },
        "granger": {
            "upstream_identity_sha256": granger_upstream,
            "target_shards": plan_records("granger", granger_upstream),
            "multiple_testing": "global_bh_only_after_exact_shard_merge",
        },
    }

    weekly_slices: list[sp.csr_matrix] = []
    slice_rows = (week1, week2) if mode == "deployment_all_train" else (week1,)
    for rows in slice_rows:
        if rows.size < graph_policy.layer5_min_samples:
            raise ContractError("weekly L5 slice is shorter than layer5_min_samples")
        slice_signal, _ = _filled_log_signal(target, mask, fit_rows, rows)
        weekly, _slice_audit = topk_adjacency_by_detector_id(
            pearson_scores(slice_signal), ids, k=graph_policy.layer_k
        )
        weekly_slices.append(weekly)

    train_indices = np.ascontiguousarray(analysis_rows, dtype=np.int64)
    dates = np.ascontiguousarray(
        arrays["train_timestamps_us.npy"][analysis_rows].astype("datetime64[us]")
    )
    layer_hashes = {
        "W_road": sparse_matrix_sha256(road),
        "W_dist": sparse_matrix_sha256(spatial),
        "W_corr": sparse_matrix_sha256(corr),
        "W_corr_all_boundary_ties": sparse_matrix_sha256(corr_all_ties),
        "W_mi": sparse_matrix_sha256(mi),
        "W_gran": sparse_matrix_sha256(granger),
        "W_layer5": [sparse_matrix_sha256(value) for value in weekly_slices],
    }
    tie_sensitivity = {
        "primary": tie_audit,
        "all_boundary_ties": all_ties_audit,
        "symmetric_edge_jaccard": _edge_jaccard(corr, corr_all_ties),
        "matrix_difference_nnz": int((corr != corr_all_ties).nnz),
    }
    observation_preprocessing = {
        "contract": TRAIN_OBSERVATION_PREPROCESSING_CONTRACT,
        "training_observations_future_independent": True,
        "detector_universe_fit_scope": "training_partition_only",
        "imputation_fit_scope": "training_partition_only",
        "imputation_method": (
            "per_detector_all_training_observed_median_log1p"
            if mode == "deployment_all_train"
            else "per_detector_week1_observed_median_log1p_applied_to_week2"
        ),
        "detector_eligibility_policy": {
            "minimum_training_completeness": MINIMUM_TRAINING_COMPLETENESS
        },
        "output_train_model_signal_sha256": actionable_array_sha256(analysis_raw),
    }
    signal_preprocessing = {
        "contract": TRAIN_SIGNAL_PREPROCESSING_CONTRACT,
        "fit_scope": "training_partition_only",
        "source_signal_key": "X_raw",
        "centering": "subtract_per_node_training_mean",
        "normalization": "none",
        "input_train_signal_sha256": actionable_array_sha256(analysis_raw),
        "location_sha256": actionable_array_sha256(location),
        "scale_sha256": actionable_array_sha256(scale),
        "output_train_signal_sha256": actionable_array_sha256(analysis_signal),
    }
    roll_forward = {
        "graph_fit_rows": [int(fit_rows[0]), int(fit_rows[-1]) + 1],
        "analysis_rows": [int(analysis_rows[0]), int(analysis_rows[-1]) + 1],
        "week2_target_values_enter_graph_fit": mode != "mechanism_w1_to_w2",
        "detector_universe_eligibility_scope": "training_weeks_1_2_only",
        "week2_availability_can_change_detector_universe": True,
        "prospective_universe_freeze_required": mode == "mechanism_w1_to_w2",
        "l5_slice_count": len(weekly_slices),
        "l5_temporal_persistence_non_degenerate": len(weekly_slices) >= 2,
        "formal_mechanism_layer_keys": (
            ["W_road", "W_corr", "W_mi", "W_gran"]
            if mode == "mechanism_w1_to_w2"
            else ["W_road", "W_corr", "W_mi", "W_gran", "W_layer5"]
        ),
    }
    runtime_versions = {
        "python": ".".join(map(str, sys.version_info[:3])),
        "numpy": distribution_version("numpy"),
        "scipy": distribution_version("scipy"),
        "scikit_learn": distribution_version("scikit-learn"),
    }
    identity_payload = {
        "contract": GRAPH_CONTRACT,
        "scale_id": SCALE_ID,
        "mode": mode,
        "training_graph_input_manifest_sha256": boundary.manifest_file_sha256,
        "training_graph_input_manifest_payload_sha256": boundary.manifest_payload_sha256,
        "detector_ids_sha256": actionable_array_sha256(ids),
        "fit_indices_sha256": actionable_array_sha256(fit_rows),
        "analysis_indices_sha256": actionable_array_sha256(train_indices),
        "analysis_dates_sha256": actionable_array_sha256(dates),
        "graph_fit_signal_sha256": actionable_array_sha256(fit_signal),
        "analysis_raw_sha256": actionable_array_sha256(analysis_raw),
        "analysis_signal_sha256": actionable_array_sha256(analysis_signal),
        "graph_policy": _graph_policy_record(graph_policy),
        "physical_policy": _physical_policy_record(physical_policy),
        "candidate_sets_sha256": candidates_sha,
        "layer_sha256": layer_hashes,
        "pearson_boundary_tie_sensitivity": tie_sensitivity,
        "granger_audit": granger_audit,
        "mi_random_state": 0,
        "dependence_execution": dependence_execution,
        "observation_preprocessing": observation_preprocessing,
        "signal_preprocessing": signal_preprocessing,
        "roll_forward": roll_forward,
        "runtime_versions": runtime_versions,
    }
    fingerprint = canonical_sha256(identity_payload)
    meta = {
        "graph_contract": GRAPH_CONTRACT,
        "graph_fingerprint": fingerprint,
        "graph_fit_scope": "training_partition_only",
        "scale_id": SCALE_ID,
        "artifact_mode": mode,
        "node_count": int(n),
        "analysis_observation_count": int(analysis_rows.size),
        "graph_fit_index_sha256": actionable_array_sha256(fit_rows),
        "train_index_sha256": actionable_array_sha256(train_indices),
        "train_signal_sha256": actionable_array_sha256(analysis_signal),
        "train_coordinates_sha256": actionable_array_sha256(dates),
        "training_graph_input_manifest_contract": TRAINING_GRAPH_INPUT_MANIFEST_CONTRACT,
        "training_graph_input_manifest_sha256": boundary.manifest_file_sha256,
        "training_graph_input_manifest_payload_sha256": boundary.manifest_payload_sha256,
        "detector_ids_sha256": actionable_array_sha256(ids),
        "candidate_sets_sha256": candidates_sha,
        "graph_policy": _graph_policy_record(graph_policy),
        "physical_graph_policy": _physical_policy_record(physical_policy),
        "observation_preprocessing": observation_preprocessing,
        "signal_preprocessing": signal_preprocessing,
        "layer_sha256": layer_hashes,
        "pearson_boundary_tie_sensitivity": tie_sensitivity,
        "granger_audit": granger_audit,
        "dependence_execution": dependence_execution,
        "roll_forward": roll_forward,
        "runtime_versions": runtime_versions,
        "identity_payload": identity_payload,
        "identity_payload_sha256": fingerprint,
    }
    artifact = {
        "detector_ids": np.ascontiguousarray(ids, dtype=np.int64),
        "X_raw": np.ascontiguousarray(analysis_raw, dtype=np.float64),
        "X": np.ascontiguousarray(analysis_signal, dtype=np.float64),
        "dates": dates,
        "graph_fit_indices": np.ascontiguousarray(fit_rows, dtype=np.int64),
        "train_indices": train_indices,
        "W_road": road,
        "W_dist": spatial,
        "W_corr": corr,
        "W_corr_all_boundary_ties": corr_all_ties,
        "W_mi": mi,
        "W_gran": granger,
        "W_layer5": weekly_slices,
        "meta": meta,
    }
    validate_graph_artifact(artifact)
    return artifact


def _edge_jaccard(left: sp.spmatrix, right: sp.spmatrix) -> float:
    a = sp.triu(left, k=1).tocoo()
    b = sp.triu(right, k=1).tocoo()
    edges_a = set(zip(map(int, a.row), map(int, a.col), strict=True))
    edges_b = set(zip(map(int, b.row), map(int, b.col), strict=True))
    union = edges_a | edges_b
    return 1.0 if not union else len(edges_a & edges_b) / len(union)


def _strict_stored_adjacency(matrix: Any, *, node_count: int, label: str) -> sp.csr_matrix:
    """Reject, rather than silently repair, a stored non-canonical adjacency."""

    if not sp.isspmatrix_csr(matrix):
        raise ContractError(f"{label} is not stored as CSR")
    value = matrix
    if value.shape != (node_count, node_count) or value.dtype != np.dtype(np.float64):
        raise ContractError(f"{label} shape or dtype differs")
    if not value.has_canonical_format or not value.has_sorted_indices:
        raise ContractError(f"{label} is not canonical CSR")
    if (
        np.iscomplexobj(value.data)
        or not np.isfinite(value.data).all()
        or np.any(value.data <= 0.0)
    ):
        raise ContractError(f"{label} contains a non-positive or non-finite stored weight")
    if np.any(value.diagonal() != 0.0):
        raise ContractError(f"{label} diagonal is not zero")
    if (value != value.T).nnz:
        raise ContractError(f"{label} is not exactly symmetric")
    return value


def validate_graph_artifact(artifact: Mapping[str, Any]) -> None:
    required = {
        "detector_ids",
        "X_raw",
        "X",
        "dates",
        "graph_fit_indices",
        "train_indices",
        "W_road",
        "W_dist",
        "W_corr",
        "W_corr_all_boundary_ties",
        "W_mi",
        "W_gran",
        "W_layer5",
        "meta",
    }
    _exact_keys(artifact, required, "v2 graph artifact")
    meta = _exact_keys(
        artifact["meta"],
        {
            "graph_contract",
            "graph_fingerprint",
            "graph_fit_scope",
            "scale_id",
            "artifact_mode",
            "node_count",
            "analysis_observation_count",
            "graph_fit_index_sha256",
            "train_index_sha256",
            "train_signal_sha256",
            "train_coordinates_sha256",
            "training_graph_input_manifest_contract",
            "training_graph_input_manifest_sha256",
            "training_graph_input_manifest_payload_sha256",
            "detector_ids_sha256",
            "candidate_sets_sha256",
            "graph_policy",
            "physical_graph_policy",
            "observation_preprocessing",
            "signal_preprocessing",
            "layer_sha256",
            "pearson_boundary_tie_sensitivity",
            "granger_audit",
            "dependence_execution",
            "roll_forward",
            "runtime_versions",
            "identity_payload",
            "identity_payload_sha256",
        },
        "v2 graph metadata",
    )
    if meta.get("graph_contract") != GRAPH_CONTRACT:
        raise ContractError("v2 graph metadata contract differs")
    fingerprint = _require_sha256(meta.get("graph_fingerprint"), "v2 graph fingerprint")
    if meta.get("identity_payload_sha256") != fingerprint:
        raise ContractError("v2 graph fingerprint aliases disagree")
    identity_payload = _exact_keys(
        meta.get("identity_payload"),
        {
            "contract",
            "scale_id",
            "mode",
            "training_graph_input_manifest_sha256",
            "training_graph_input_manifest_payload_sha256",
            "detector_ids_sha256",
            "fit_indices_sha256",
            "analysis_indices_sha256",
            "analysis_dates_sha256",
            "graph_fit_signal_sha256",
            "analysis_raw_sha256",
            "analysis_signal_sha256",
            "graph_policy",
            "physical_policy",
            "candidate_sets_sha256",
            "layer_sha256",
            "pearson_boundary_tie_sensitivity",
            "granger_audit",
            "mi_random_state",
            "dependence_execution",
            "observation_preprocessing",
            "signal_preprocessing",
            "roll_forward",
            "runtime_versions",
        },
        "v2 graph identity payload",
    )
    if canonical_sha256(identity_payload) != fingerprint:
        raise ContractError("v2 graph fingerprint preimage differs")
    raw = np.asarray(artifact["X_raw"])
    centered = np.asarray(artifact["X"])
    n = raw.shape[1] if raw.ndim == 2 else -1
    detector_ids = np.asarray(artifact["detector_ids"])
    fit_indices = np.asarray(artifact["graph_fit_indices"])
    indices = np.asarray(artifact["train_indices"])
    dates = np.asarray(artifact["dates"])
    if (
        raw.dtype != np.float64
        or centered.dtype != np.float64
        or raw.ndim != 2
        or raw.shape != centered.shape
    ):
        raise ContractError("v2 graph signals must be aligned float64 matrices")
    if not np.isfinite(raw).all() or not np.isfinite(centered).all():
        raise ContractError("v2 graph signals must be finite")
    if not np.array_equal(centered, raw - raw.mean(axis=0, keepdims=True)):
        raise ContractError("v2 graph X is not centered from X_raw")
    if (
        detector_ids.dtype != np.int64
        or detector_ids.shape != (raw.shape[1],)
        or not np.all(np.diff(detector_ids) > 0)
    ):
        raise ContractError("v2 graph detector IDs are invalid")
    if (
        fit_indices.dtype != np.int64
        or fit_indices.ndim != 1
        or fit_indices.size == 0
        or np.any(np.diff(fit_indices) <= 0)
    ):
        raise ContractError("v2 graph fit indices are invalid")
    if (
        indices.dtype != np.int64
        or indices.shape != (raw.shape[0],)
        or np.any(np.diff(indices) <= 0)
    ):
        raise ContractError("v2 graph training indices are invalid")
    if dates.shape != (raw.shape[0],):
        raise ContractError("v2 graph dates do not align with X")
    if dates.dtype != np.dtype("datetime64[us]"):
        raise ContractError("v2 graph dates must use datetime64[us]")
    if meta.get("train_index_sha256") != actionable_array_sha256(indices):
        raise ContractError("v2 graph training index identity differs")
    if meta.get("train_signal_sha256") != actionable_array_sha256(centered):
        raise ContractError("v2 graph signal identity differs")
    if meta.get("detector_ids_sha256") != actionable_array_sha256(detector_ids):
        raise ContractError("v2 graph detector identity differs")
    if meta.get("graph_fit_index_sha256") != actionable_array_sha256(fit_indices):
        raise ContractError("v2 graph fit-index identity differs")
    if meta.get("train_coordinates_sha256") != actionable_array_sha256(dates):
        raise ContractError("v2 graph coordinate identity differs")
    graph_policy = _exact_keys(
        meta.get("graph_policy"),
        {
            "layer_k",
            "pearson_screen_k",
            "mi_neighbors",
            "granger_lag",
            "granger_alpha",
            "layer5_period",
            "layer5_min_samples",
        },
        "v2 graph policy",
    )
    GraphPolicy(**graph_policy).validate()
    signal_preprocessing = _exact_keys(
        meta.get("signal_preprocessing"),
        {
            "contract",
            "fit_scope",
            "source_signal_key",
            "centering",
            "normalization",
            "input_train_signal_sha256",
            "location_sha256",
            "scale_sha256",
            "output_train_signal_sha256",
        },
        "v2 signal preprocessing",
    )
    for key, expected in {
        "contract": TRAIN_SIGNAL_PREPROCESSING_CONTRACT,
        "fit_scope": "training_partition_only",
        "source_signal_key": "X_raw",
        "centering": "subtract_per_node_training_mean",
        "normalization": "none",
        "input_train_signal_sha256": actionable_array_sha256(raw),
        "location_sha256": actionable_array_sha256(raw.mean(axis=0, keepdims=True)),
        "scale_sha256": actionable_array_sha256(np.ones((1, raw.shape[1]), dtype=np.float64)),
        "output_train_signal_sha256": actionable_array_sha256(centered),
    }.items():
        if signal_preprocessing.get(key) != expected:
            raise ContractError(f"v2 signal preprocessing differs for {key}")
    observation_preprocessing = _exact_keys(
        meta.get("observation_preprocessing"),
        {
            "contract",
            "training_observations_future_independent",
            "detector_universe_fit_scope",
            "imputation_fit_scope",
            "imputation_method",
            "detector_eligibility_policy",
            "output_train_model_signal_sha256",
        },
        "v2 observation preprocessing",
    )
    if (
        observation_preprocessing.get("contract") != TRAIN_OBSERVATION_PREPROCESSING_CONTRACT
        or observation_preprocessing.get("training_observations_future_independent") is not True
        or observation_preprocessing.get("detector_universe_fit_scope") != "training_partition_only"
        or observation_preprocessing.get("imputation_fit_scope") != "training_partition_only"
        or observation_preprocessing.get("output_train_model_signal_sha256")
        != actionable_array_sha256(raw)
    ):
        raise ContractError("v2 observation preprocessing differs")
    if observation_preprocessing.get("detector_eligibility_policy") != {
        "minimum_training_completeness": MINIMUM_TRAINING_COMPLETENESS
    }:
        raise ContractError("v2 detector eligibility metadata differs")
    if meta.get("training_graph_input_manifest_contract") != TRAINING_GRAPH_INPUT_MANIFEST_CONTRACT:
        raise ContractError("v2 graph input-manifest contract differs")
    if meta.get("scale_id") != SCALE_ID or meta.get("graph_fit_scope") != "training_partition_only":
        raise ContractError("v2 graph scale or fit scope differs")
    mode = meta.get("artifact_mode")
    expected_fit = (
        np.arange(TRAINING_ROWS, dtype=np.int64)
        if mode == "deployment_all_train"
        else np.arange(WEEK_ROWS, dtype=np.int64)
    )
    expected_analysis = (
        np.arange(TRAINING_ROWS, dtype=np.int64)
        if mode == "deployment_all_train"
        else np.arange(WEEK_ROWS, TRAINING_ROWS, dtype=np.int64)
    )
    if mode not in MODES or not np.array_equal(fit_indices, expected_fit):
        raise ContractError("v2 graph mode or graph-fit rows differ")
    if not np.array_equal(indices, expected_analysis):
        raise ContractError("v2 graph analysis rows differ")
    if meta.get("node_count") != n or meta.get("analysis_observation_count") != raw.shape[0]:
        raise ContractError("v2 graph declared dimensions differ")
    manifest_file_sha = _require_sha256(
        meta.get("training_graph_input_manifest_sha256"),
        "v2 graph input manifest file identity",
    )
    manifest_payload_sha = _require_sha256(
        meta.get("training_graph_input_manifest_payload_sha256"),
        "v2 graph input manifest payload identity",
    )
    if (
        identity_payload.get("training_graph_input_manifest_sha256") != manifest_file_sha
        or identity_payload.get("training_graph_input_manifest_payload_sha256")
        != manifest_payload_sha
    ):
        raise ContractError("v2 graph input-manifest identities disagree")
    if identity_payload.get("contract") != GRAPH_CONTRACT:
        raise ContractError("v2 graph identity contract differs")
    if identity_payload.get("scale_id") != SCALE_ID:
        raise ContractError("v2 graph identity scale differs")
    if identity_payload.get("mode") != meta.get("artifact_mode"):
        raise ContractError("v2 graph identity mode differs")
    if identity_payload.get("detector_ids_sha256") != actionable_array_sha256(detector_ids):
        raise ContractError("v2 graph identity detector hash differs")
    if identity_payload.get("fit_indices_sha256") != actionable_array_sha256(fit_indices):
        raise ContractError("v2 graph identity fit-index hash differs")
    if identity_payload.get("analysis_indices_sha256") != actionable_array_sha256(indices):
        raise ContractError("v2 graph identity analysis-index hash differs")
    if identity_payload.get("analysis_dates_sha256") != actionable_array_sha256(dates):
        raise ContractError("v2 graph identity coordinate hash differs")
    if identity_payload.get("analysis_raw_sha256") != actionable_array_sha256(raw):
        raise ContractError("v2 graph identity raw-signal hash differs")
    if identity_payload.get("analysis_signal_sha256") != actionable_array_sha256(centered):
        raise ContractError("v2 graph identity signal hash differs")
    if identity_payload.get("graph_policy") != meta.get("graph_policy"):
        raise ContractError("v2 graph identity policy differs")
    if identity_payload.get("physical_policy") != meta.get("physical_graph_policy"):
        raise ContractError("v2 graph identity physical policy differs")
    if identity_payload.get("candidate_sets_sha256") != meta.get("candidate_sets_sha256"):
        raise ContractError("v2 graph identity candidate-set hash differs")
    if identity_payload.get("pearson_boundary_tie_sensitivity") != meta.get(
        "pearson_boundary_tie_sensitivity"
    ):
        raise ContractError("v2 graph identity Pearson tie audit differs")
    if identity_payload.get("granger_audit") != meta.get("granger_audit"):
        raise ContractError("v2 graph identity Granger audit differs")
    _require_sha256(identity_payload.get("graph_fit_signal_sha256"), "graph-fit signal identity")
    _require_sha256(meta.get("candidate_sets_sha256"), "candidate-set identity")
    if identity_payload.get("mi_random_state") != 0:
        raise ContractError("v2 graph MI random state differs")
    if identity_payload.get("dependence_execution") != meta.get("dependence_execution"):
        raise ContractError("v2 graph identity dependence plan differs")
    if identity_payload.get("observation_preprocessing") != observation_preprocessing:
        raise ContractError("v2 graph identity observation preprocessing differs")
    if identity_payload.get("signal_preprocessing") != signal_preprocessing:
        raise ContractError("v2 graph identity signal preprocessing differs")
    if identity_payload.get("roll_forward") != meta.get("roll_forward"):
        raise ContractError("v2 graph identity roll-forward record differs")
    roll_forward = _exact_keys(
        meta.get("roll_forward"),
        {
            "graph_fit_rows",
            "analysis_rows",
            "week2_target_values_enter_graph_fit",
            "detector_universe_eligibility_scope",
            "week2_availability_can_change_detector_universe",
            "prospective_universe_freeze_required",
            "l5_slice_count",
            "l5_temporal_persistence_non_degenerate",
            "formal_mechanism_layer_keys",
        },
        "v2 roll-forward record",
    )
    expected_roll_forward = {
        "graph_fit_rows": [int(expected_fit[0]), int(expected_fit[-1]) + 1],
        "analysis_rows": [int(expected_analysis[0]), int(expected_analysis[-1]) + 1],
        "week2_target_values_enter_graph_fit": mode != "mechanism_w1_to_w2",
        "detector_universe_eligibility_scope": "training_weeks_1_2_only",
        "week2_availability_can_change_detector_universe": True,
        "prospective_universe_freeze_required": mode == "mechanism_w1_to_w2",
        "l5_slice_count": 1 if mode == "mechanism_w1_to_w2" else 2,
        "l5_temporal_persistence_non_degenerate": mode == "deployment_all_train",
        "formal_mechanism_layer_keys": (
            ["W_road", "W_corr", "W_mi", "W_gran"]
            if mode == "mechanism_w1_to_w2"
            else ["W_road", "W_corr", "W_mi", "W_gran", "W_layer5"]
        ),
    }
    if roll_forward != expected_roll_forward:
        raise ContractError("v2 roll-forward semantics differ")
    runtime_versions = _exact_keys(
        meta.get("runtime_versions"),
        {"python", "numpy", "scipy", "scikit_learn"},
        "v2 graph runtime versions",
    )
    if any(not isinstance(value, str) or not value.strip() for value in runtime_versions.values()):
        raise ContractError("v2 graph runtime version is empty")
    if identity_payload.get("runtime_versions") != runtime_versions:
        raise ContractError("v2 graph identity runtime versions differ")
    dependence = _exact_keys(
        meta.get("dependence_execution"),
        {
            "contract",
            "candidate_sets_sha256",
            "reference_execution",
            "hpc_worker_thread_policy",
            "mutual_information",
            "granger",
        },
        "v2 dependence execution",
    )
    if (
        dependence.get("contract") != "stage2_dependence_target_shard_plan_v1"
        or dependence.get("candidate_sets_sha256") != meta.get("candidate_sets_sha256")
        or dependence.get("reference_execution") != "sequential_identity_closed_shards"
        or dependence.get("hpc_worker_thread_policy") != "OMP_MKL_OPENBLAS_NUM_THREADS_1"
    ):
        raise ContractError("v2 dependence execution policy differs")
    for layer, key in (
        ("mutual_information", "mutual_information"),
        ("granger", "granger"),
    ):
        record = dependence.get(key)
        required = {"upstream_identity_sha256", "target_shards"}
        if layer == "granger":
            required.add("multiple_testing")
        record = _exact_keys(record, required, f"v2 {layer} shard plan")
        upstream = _require_sha256(
            record.get("upstream_identity_sha256"), f"v2 {layer} upstream identity"
        )
        target_records = record.get("target_shards")
        if not isinstance(target_records, list) or not target_records:
            raise ContractError(f"v2 {layer} target shard plan is empty")
        expected_plans = make_target_shards(
            detector_ids,
            layer=layer,
            shard_count=len(target_records),
            upstream_identity_sha256=upstream,
        )
        expected_records = [
            {
                "shard_index": plan.shard_index,
                "shard_count": plan.shard_count,
                "target_detector_ids": list(plan.target_detector_ids),
                "identity_sha256": plan.identity_sha256,
            }
            for plan in expected_plans
        ]
        if target_records != expected_records:
            raise ContractError(f"v2 {layer} target shard identities differ")
        if layer == "granger" and record.get("multiple_testing") != (
            "global_bh_only_after_exact_shard_merge"
        ):
            raise ContractError("v2 Granger merge policy differs")
    if identity_payload.get("layer_sha256") != meta.get("layer_sha256"):
        raise ContractError("v2 graph identity layer inventory differs")
    layer_identities = _exact_keys(
        meta.get("layer_sha256"),
        {
            "W_road",
            "W_dist",
            "W_corr",
            "W_corr_all_boundary_ties",
            "W_mi",
            "W_gran",
            "W_layer5",
        },
        "v2 graph layer identities",
    )
    for key in (
        "W_road",
        "W_dist",
        "W_corr",
        "W_corr_all_boundary_ties",
        "W_mi",
        "W_gran",
    ):
        _require_sha256(layer_identities.get(key), f"v2 {key} identity")
    if not isinstance(layer_identities.get("W_layer5"), list) or not layer_identities["W_layer5"]:
        raise ContractError("v2 L5 identity inventory is invalid")
    for index, value in enumerate(layer_identities["W_layer5"]):
        _require_sha256(value, f"v2 L5[{index}] identity")
    for key in (
        "W_road",
        "W_dist",
        "W_corr",
        "W_corr_all_boundary_ties",
        "W_mi",
        "W_gran",
    ):
        value = _strict_stored_adjacency(artifact[key], node_count=n, label=key)
        if sparse_matrix_sha256(value) != layer_identities[key]:
            raise ContractError(f"v2 graph layer identity differs for {key}")
    layer5 = artifact["W_layer5"]
    if not isinstance(layer5, list) or not layer5:
        raise ContractError("v2 graph W_layer5 must be a non-empty ordered list")
    observed_l5 = [
        sparse_matrix_sha256(
            _strict_stored_adjacency(value, node_count=n, label=f"W_layer5[{index}]")
        )
        for index, value in enumerate(layer5)
    ]
    if observed_l5 != layer_identities["W_layer5"]:
        raise ContractError("v2 graph L5 identities differ")
    tie_sensitivity = _exact_keys(
        meta.get("pearson_boundary_tie_sensitivity"),
        {"primary", "all_boundary_ties", "symmetric_edge_jaccard", "matrix_difference_nnz"},
        "v2 Pearson tie sensitivity",
    )
    tie_audit_keys = {
        "tie_definition",
        "selection_order",
        "include_all_boundary_ties",
        "boundary_tie_node_count",
        "extra_directed_edge_count",
        "undirected_edge_count",
        "adjacency_sha256",
    }
    primary_ties = _exact_keys(
        tie_sensitivity.get("primary"), tie_audit_keys, "v2 primary Pearson tie audit"
    )
    all_ties = _exact_keys(
        tie_sensitivity.get("all_boundary_ties"),
        tie_audit_keys,
        "v2 all-boundary Pearson tie audit",
    )
    if (
        primary_ties.get("include_all_boundary_ties") is not False
        or all_ties.get("include_all_boundary_ties") is not True
        or primary_ties.get("adjacency_sha256") != layer_identities["W_corr"]
        or all_ties.get("adjacency_sha256") != layer_identities["W_corr_all_boundary_ties"]
        or tie_sensitivity.get("matrix_difference_nnz")
        != int((artifact["W_corr"] != artifact["W_corr_all_boundary_ties"]).nnz)
        or tie_sensitivity.get("symmetric_edge_jaccard")
        != _edge_jaccard(artifact["W_corr"], artifact["W_corr_all_boundary_ties"])
    ):
        raise ContractError("v2 Pearson tie sensitivity does not match stored layers")
    granger_audit = meta.get("granger_audit")
    if (
        not isinstance(granger_audit, Mapping)
        or granger_audit.get("adjacency_sha256") != layer_identities["W_gran"]
        or granger_audit.get("alpha_hex") != float(graph_policy["granger_alpha"]).hex()
        or not isinstance(granger_audit.get("hypothesis_count"), int)
        or not isinstance(granger_audit.get("rejected_directed_count"), int)
        or granger_audit.get("rejected_directed_count", -1)
        > granger_audit.get("hypothesis_count", -1)
    ):
        raise ContractError("v2 Granger audit does not match its graph layer")
    if "merge_identity_sha256" in granger_audit:
        merge_identity = _require_sha256(
            granger_audit["merge_identity_sha256"], "v2 Granger merge identity"
        )
        unsigned_audit = dict(granger_audit)
        del unsigned_audit["merge_identity_sha256"]
        if canonical_sha256(unsigned_audit) != merge_identity:
            raise ContractError("v2 Granger merge audit identity differs")


def artifact_filename(artifact: Mapping[str, Any]) -> str:
    validate_graph_artifact(artifact)
    meta = artifact["meta"]
    return f"{SCALE_ID}__{meta['artifact_mode']}__{meta['graph_fingerprint'][:16]}.pkl"


def publish_artifact_exclusive(output_directory: Path | str, artifact: Mapping[str, Any]) -> Path:
    """Atomically publish a content-addressed artifact without replacement."""

    validate_graph_artifact(artifact)
    try:
        serialized = pickle.dumps(dict(artifact), protocol=pickle.HIGHEST_PROTOCOL)
        round_trip = pickle.loads(serialized)
        validate_graph_artifact(round_trip)
    except BaseException as exc:
        raise ContractError("artifact cannot be serialized deterministically") from exc
    directory = Path(output_directory).absolute()
    parent = directory.parent
    final_name = artifact_filename(artifact)
    fingerprint = artifact["meta"]["graph_fingerprint"]
    staging_name = f".{final_name}.{fingerprint}.part"
    # From this exact point the caller has entered a publication operation.
    # Even an exception from mkdir/open before an observable file is returned
    # is conservatively UNKNOWN_OR_PARTIAL and must never be auto-retried.
    mutation_intent = True
    descriptor = -1
    try:
        with _open_directory_anchor(parent, allow_child_mutation=True) as parent_anchor:
            output_info = parent_anchor.stat_child(directory.name)
            if output_info is None:
                parent_anchor.mkdir_child(
                    directory.name,
                    mode=0o777 if os.name == "nt" else 0o700,
                )
                parent_anchor.fsync()
                output_info = parent_anchor.stat_child(directory.name)
            if (
                output_info is None
                or stat.S_ISLNK(output_info.st_mode)
                or not stat.S_ISDIR(output_info.st_mode)
            ):
                raise ContractError("artifact output is not a non-symlink directory")
            expected_output_identity = (output_info.st_dev, output_info.st_ino)
            with _open_directory_anchor(
                directory, allow_child_mutation=True
            ) as output_anchor:
                anchored_child = parent_anchor.stat_child(directory.name)
                if (
                    anchored_child is None
                    or output_anchor.identity != expected_output_identity
                    or (anchored_child.st_dev, anchored_child.st_ino)
                    != output_anchor.identity
                ):
                    raise ContractError("artifact output changed before anchored use")
                if output_anchor.stat_child(staging_name) is not None:
                    raise ContractError("artifact staging already exists; preserve it")
                final_info = output_anchor.stat_child(final_name)
                if final_info is not None:
                    if stat.S_ISLNK(final_info.st_mode) or not stat.S_ISREG(
                        final_info.st_mode
                    ):
                        raise ContractError("existing artifact is not a regular file")
                    existing_payload = output_anchor.read_regular(final_name)
                    if existing_payload != serialized:
                        raise ContractError("existing artifact bytes conflict")
                    output_anchor.assert_path_identity()
                    parent_anchor.assert_path_identity()
                    return directory / final_name

                descriptor = output_anchor.open_exclusive(staging_name, mode=0o600)
                created = os.fstat(descriptor)
                if not stat.S_ISREG(created.st_mode):
                    raise ContractError("exclusive staging handle is not a regular file")
                view = memoryview(serialized)
                written = 0
                while written < len(view):
                    count = os.write(descriptor, view[written:])
                    if count <= 0:
                        raise OSError("staging write made no progress")
                    written += count
                os.fsync(descriptor)
                os.lseek(descriptor, 0, os.SEEK_SET)
                staged_chunks: list[bytes] = []
                while True:
                    chunk = os.read(descriptor, 1024 * 1024)
                    if not chunk:
                        break
                    staged_chunks.append(chunk)
                staged_payload = b"".join(staged_chunks)
                if staged_payload != serialized:
                    raise ContractError("staged artifact bytes differ")
                staged = output_anchor.stat_child(staging_name)
                if (
                    staged is None
                    or (created.st_dev, created.st_ino)
                    != (staged.st_dev, staged.st_ino)
                    or staged.st_size != len(serialized)
                ):
                    raise ContractError("staging inode differs before publication")
                output_anchor.link_exclusive(staging_name, final_name)
                output_anchor.fsync()
                published = output_anchor.stat_child(final_name)
                staged = output_anchor.stat_child(staging_name)
                if (
                    published is None
                    or staged is None
                    or not stat.S_ISREG(published.st_mode)
                    or (published.st_dev, published.st_ino, published.st_size)
                    != (staged.st_dev, staged.st_ino, staged.st_size)
                    or (created.st_dev, created.st_ino, len(serialized))
                    != (published.st_dev, published.st_ino, published.st_size)
                ):
                    raise ContractError("published hard-link identity is uncertain")
                if os.name == "nt":
                    # Windows cannot unlink a file while our non-delete-shared
                    # descriptor is held.  Recheck immediately before closing;
                    # the directory anchor prevents its parent from swapping.
                    os.close(descriptor)
                    descriptor = -1
                    staged = output_anchor.stat_child(staging_name)
                    if staged is None or (
                        staged.st_dev,
                        staged.st_ino,
                        staged.st_size,
                    ) != (published.st_dev, published.st_ino, published.st_size):
                        raise ContractError("Windows staging identity changed before unlink")
                output_anchor.unlink(staging_name)
                output_anchor.fsync()
                final_payload = output_anchor.read_regular(final_name)
                if final_payload != serialized:
                    raise ContractError("published artifact final read-back differs")
                final_check = output_anchor.stat_child(final_name)
                if final_check is None or (
                    final_check.st_dev,
                    final_check.st_ino,
                    final_check.st_size,
                ) != (published.st_dev, published.st_ino, published.st_size):
                    raise ContractError("published artifact final inode differs")
                anchored_child = parent_anchor.stat_child(directory.name)
                if anchored_child is None or (
                    anchored_child.st_dev,
                    anchored_child.st_ino,
                ) != output_anchor.identity:
                    raise ContractError("artifact output changed after publication")
                output_anchor.assert_path_identity()
                parent_anchor.assert_path_identity()
                if descriptor >= 0:
                    os.close(descriptor)
                    descriptor = -1
                return directory / final_name
    except BaseException as exc:
        if descriptor >= 0:
            try:
                os.close(descriptor)
            except BaseException:
                pass
        if isinstance(exc, PartialArtifactError):
            raise
        if mutation_intent:
            raise PartialArtifactError(
                f"artifact publication is UNKNOWN_OR_PARTIAL; preserve {directory}"
            ) from exc
        raise


def _self_sha256() -> str:
    return hashlib.sha256(_stable_file_bytes(Path(__file__).absolute())).hexdigest()


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training-graph-input", type=Path, required=True)
    parser.add_argument("--output-directory", type=Path)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--expected-self-sha256")
    parser.add_argument("--expected-input-manifest-sha256")
    return parser


def _emit_json(payload: Mapping[str, Any]) -> None:
    """Emit one machine-readable event; callers own its failure semantics."""

    print(json.dumps(dict(payload), sort_keys=True), flush=True)


def run(argv: Sequence[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    mutation_intent = False
    try:
        boundary = load_training_boundary(args.training_graph_input)
        if not args.write:
            _emit_json(
                {
                    "event": "stage2_train_only_multilayer_v2_verified_plan",
                    "artifact_modes": list(MODES),
                    "file_count": len(TRAINING_ARRAY_NAMES) + 1,
                    "manifest_sha256": boundary.manifest_file_sha256,
                    "scientific_computation_performed": False,
                    "write_performed": False,
                }
            )
            return 0
        expected = _require_sha256(args.expected_self_sha256, "expected self identity")
        if _self_sha256() != expected:
            raise ContractError("builder differs from the caller-reviewed identity")
        expected_manifest = _require_sha256(
            args.expected_input_manifest_sha256,
            "expected training input manifest identity",
        )
        if boundary.manifest_file_sha256 != expected_manifest:
            raise ContractError("training input manifest differs from the caller-reviewed identity")
        if args.output_directory is None:
            raise ContractError("--write requires --output-directory")
        outputs: list[dict[str, str]] = []
        for mode in MODES:
            artifact = build_graph_artifact(boundary, mode=mode)
            # Irreversible run-level latch: it precedes the first call that is
            # allowed to create a directory, staging file, or final artifact.
            # It deliberately remains set across the second build, final
            # verification, and completion emission.
            mutation_intent = True
            path = publish_artifact_exclusive(args.output_directory, artifact)
            outputs.append(
                {
                    "mode": mode,
                    "graph_fingerprint": artifact["meta"]["graph_fingerprint"],
                    "path": str(path),
                }
            )
        _emit_json(
            {
                "event": "stage2_train_only_multilayer_v2_complete",
                "outputs": outputs,
                "write_performed": True,
            }
        )
        return 0
    except BaseException as exc:
        if mutation_intent and not isinstance(exc, PartialArtifactError):
            exc = PartialArtifactError(
                "dual-artifact publication is UNKNOWN_OR_PARTIAL; do not retry"
            )
        event = "stage2_train_only_multilayer_v2_blocked"
        if isinstance(exc, PartialArtifactError):
            event = "stage2_train_only_multilayer_v2_unknown_or_partial"
        try:
            _emit_json({"event": event, "error_type": type(exc).__name__})
        except BaseException:
            # A reporting-channel failure after mutation intent is itself
            # unknown/partial; returning non-zero is the only safe action.
            pass
        return 2


__all__ = [
    "GRAPH_CONTRACT",
    "MINIMUM_TRAINING_COMPLETENESS",
    "MODES",
    "RAW_CONTRACT",
    "RAW_MANIFEST_SCHEMA",
    "SAMPLING_SECONDS",
    "SCALE_ID",
    "SPLIT_POLICY",
    "TRAINING_ARRAY_NAMES",
    "TRAINING_ROWS",
    "TRAINING_GRAPH_INPUT_MANIFEST_CONTRACT",
    "WEEK_ROWS",
    "ContractError",
    "DependenceRowShard",
    "GraphPolicy",
    "PartialArtifactError",
    "PhysicalPolicy",
    "TargetShard",
    "TrainingBoundary",
    "actionable_array_sha256",
    "artifact_filename",
    "benjamini_hochberg",
    "build_graph_artifact",
    "build_physical_layers",
    "candidate_sets",
    "canonical_json_bytes",
    "canonical_sha256",
    "canonical_undirected_adjacency",
    "compute_granger_row_shard",
    "compute_mutual_information_row_shard",
    "dependence_upstream_identity",
    "granger_graph",
    "load_training_boundary",
    "make_target_shards",
    "make_dependence_row_shard",
    "make_parser",
    "merge_dependence_row_shards",
    "mutual_information_graph",
    "pearson_scores",
    "publish_artifact_exclusive",
    "raw_semantic_array_sha256",
    "run",
    "sparse_matrix_sha256",
    "topk_adjacency_by_detector_id",
    "validate_boundary_semantics",
    "validate_graph_artifact",
]


if __name__ == "__main__":
    sys.exit(run())
