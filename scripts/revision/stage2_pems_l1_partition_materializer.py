"""Materialize the fixed PeMS D4 L1 train/validation/future boundary.

This is the only Stage 2 pilot executable permitted to deserialize the full
four-week PeMS cache.  Its split is not configurable: weeks 1--2 are training,
week 3 is validation, and week 4 is the future holdout.  It publishes logically
separate preparatory numeric assets with non-overwriting, read-back-verified
writes.  The validation manifest commits to the future indices but intentionally
contains no future observation identity.  Directory separation alone is not an
OS security boundary; a later launcher must expose only ``validation_visible``
to training and selection processes and must negatively test every sealed path.
Moreover, the legacy cache itself used full-window detector eligibility and
bidirectional imputation.  Outputs from this compatibility utility are therefore
retrospective fixed-panel diagnostics only, never prospective Stage 2 evidence.

The default command is read-only.  ``--write`` is accepted only on an HPC
compute node and has no force, resume, overwrite, model-training, or test-
evaluation path.
"""

from __future__ import annotations

import argparse
import getpass
import hashlib
import io
import json
import os
import pickle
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
import scipy.sparse as sp

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACT = "stage2_pems_l1_partition_materialization_v1"
SCALE_ID = "pems_d4_all_mainline_L1"
SOURCE_CACHE = (
    REPO_ROOT / "data/path_b_cache_fullscale/pems_d4_all_mainline_L1_20260413_20260510_N2291.pkl"
)
SOURCE_CACHE_SHA256 = "ebf524c2ab442bfe42dc6849c3856f217174c0c4c1724184ca9812c01736afe5"
SOURCE_CACHE_BYTES = 361_404_408
DEFAULT_OUTPUT = REPO_ROOT / "data/stage2_pems_l1_partitioned_v1"
SPLIT_POLICY_ID = "pems_d4_l1_chronological_weeks_2_1_1_v1"
SPLIT_POLICY_PAYLOAD = {
    "schema": "stage2_chronological_split_policy_v1",
    "scale_id": SCALE_ID,
    "source_rows": 8064,
    "sampling_seconds": 300,
    "train_half_open": [0, 4032],
    "validation_half_open": [4032, 6048],
    "future_holdout_half_open": [6048, 8064],
}
SPLIT_POLICY_SHA256 = hashlib.sha256(
    json.dumps(
        SPLIT_POLICY_PAYLOAD,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
).hexdigest()


class ContractError(RuntimeError):
    """A source, execution context, or output violates the fixed contract."""


class PartialArtifactError(ContractError):
    """A target was created but its final byte identity is uncertain."""

    def __init__(self, path: Path, cause: BaseException) -> None:
        super().__init__(
            f"artifact write is UNKNOWN_OR_PARTIAL at {path}: "
            f"{type(cause).__name__}: {cause}; preserve it and do not retry"
        )
        self.path = path


def _require_sha256(value: object, label: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise ContractError(f"{label} must be a lower-case SHA-256 digest")
    return value


@dataclass(frozen=True, slots=True)
class PartitionSpec:
    scale_id: str
    n_nodes: int
    n_rows: int
    train_stop: int
    validation_stop: int
    start: np.datetime64
    end: np.datetime64
    interval_seconds: int
    split_policy_id: str
    split_policy_sha256: str

    def __post_init__(self) -> None:
        if not self.scale_id or self.n_nodes <= 0 or self.n_rows <= 0:
            raise ContractError("partition dimensions and scale identity must be positive")
        if not 0 < self.train_stop < self.validation_stop < self.n_rows:
            raise ContractError("partition boundaries must define three non-empty blocks")
        if self.interval_seconds <= 0:
            raise ContractError("sampling interval must be positive")
        _require_sha256(self.split_policy_sha256, "split policy identity")

    @property
    def train_indices(self) -> np.ndarray:
        return np.arange(0, self.train_stop, dtype=np.int64)

    @property
    def validation_indices(self) -> np.ndarray:
        return np.arange(self.train_stop, self.validation_stop, dtype=np.int64)

    @property
    def future_indices(self) -> np.ndarray:
        return np.arange(self.validation_stop, self.n_rows, dtype=np.int64)


PEMS_L1_SPEC = PartitionSpec(
    scale_id=SCALE_ID,
    n_nodes=2291,
    n_rows=8064,
    train_stop=4032,
    validation_stop=6048,
    start=np.datetime64("2026-04-13T00:00:00", "us"),
    end=np.datetime64("2026-05-10T23:55:00", "us"),
    interval_seconds=300,
    split_policy_id=SPLIT_POLICY_ID,
    split_policy_sha256=SPLIT_POLICY_SHA256,
)


@dataclass(frozen=True, slots=True)
class PreparedPartitions:
    train_model: np.ndarray
    validation_model: np.ndarray
    future_model: np.ndarray
    train_original: np.ndarray
    validation_original: np.ndarray
    future_original: np.ndarray
    train_dates_us: np.ndarray
    validation_dates_us: np.ndarray
    future_dates_us: np.ndarray
    detector_ids: np.ndarray
    train_model_mean: np.ndarray
    train_model_scale: np.ndarray
    train_original_reference_mean: np.ndarray
    graph_fit_signal: np.ndarray
    physical_indptr: np.ndarray
    physical_indices: np.ndarray
    physical_shape: np.ndarray


def canonical_json_bytes(value: Mapping[str, Any]) -> bytes:
    try:
        return (
            json.dumps(
                value,
                allow_nan=False,
                ensure_ascii=False,
                separators=(",", ":"),
                sort_keys=True,
            )
            + "\n"
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ContractError("manifest is not canonical-JSON serializable") from exc


def canonical_sha256(value: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def anchored_file_sha256(path: Path) -> str:
    """Hash one regular-file inode and reject path replacement during the read."""

    initial = os.lstat(path)
    if not stat.S_ISREG(initial.st_mode) or path.is_symlink():
        raise ContractError(f"identity source must be a non-symlink regular file: {path}")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(path, flags)
    try:
        opened = os.fstat(descriptor)
        if not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino, opened.st_size) != (
            initial.st_dev,
            initial.st_ino,
            initial.st_size,
        ):
            raise ContractError(f"identity source changed before read: {path}")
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
    final = os.lstat(path)
    if (
        (after.st_dev, after.st_ino, after.st_size)
        != (opened.st_dev, opened.st_ino, opened.st_size)
        or (final.st_dev, final.st_ino, final.st_size)
        != (opened.st_dev, opened.st_ino, opened.st_size)
        or total != opened.st_size
    ):
        raise ContractError(f"identity source changed during read: {path}")
    return digest.hexdigest()


def array_sha256(values: np.ndarray, *, domain: str) -> str:
    array = np.ascontiguousarray(values)
    if array.dtype.hasobject:
        raise ContractError("object arrays cannot be identity-hashed")
    digest = hashlib.sha256()
    digest.update(domain.encode("utf-8") + b"\0")
    digest.update(array.dtype.str.encode("ascii") + b"\0")
    digest.update(np.asarray(array.shape, dtype="<i8").tobytes())
    digest.update(memoryview(array).cast("B"))
    return digest.hexdigest()


def index_sha256(values: np.ndarray, *, domain: str) -> str:
    return array_sha256(np.asarray(values, dtype="<i8"), domain=domain)


def _enable_pandas_pickle_compat() -> None:
    """Read pandas-3 string-index pickles on the older bundled runtime."""

    try:
        from pandas.core.arrays.string_ import StringArray, StringDtype
    except ImportError:
        return
    original_init = StringDtype.__init__
    if not getattr(original_init, "_scomp_pickle_compat", False):

        def compat_init(self, storage=None, na_value=None):  # noqa: ANN001
            try:
                if na_value is None:
                    original_init(self, storage=storage)
                else:
                    original_init(self, storage=storage, na_value=na_value)
            except (TypeError, ValueError):
                original_init(self, storage=storage)

        compat_init._scomp_pickle_compat = True  # type: ignore[attr-defined]
        StringDtype.__init__ = compat_init

    original_array_init = StringArray.__init__
    original_setstate = getattr(StringArray, "__setstate__", None)
    if getattr(original_setstate, "_scomp_pickle_compat", False):
        return

    def compat_setstate(self, state):  # noqa: ANN001
        if isinstance(state, tuple) and len(state) >= 2:
            original_array_init(self, state[1], copy=False)
            if len(state) >= 3 and isinstance(state[2], dict):
                self.__dict__.update(state[2])
            return
        if isinstance(state, dict):
            self.__dict__.update(state)
            return
        if original_setstate is not None:
            return original_setstate(self, state)
        raise NotImplementedError(state)

    compat_setstate._scomp_pickle_compat = True  # type: ignore[attr-defined]
    StringArray.__setstate__ = compat_setstate


def load_fixed_source(
    path: Path,
    *,
    expected_bytes: int = SOURCE_CACHE_BYTES,
    expected_sha256: str = SOURCE_CACHE_SHA256,
) -> Mapping[str, Any]:
    """Deserialize only bytes read from the exact hash-verified file inode."""

    _require_sha256(expected_sha256, "expected source identity")
    initial = os.lstat(path)
    if not stat.S_ISREG(initial.st_mode) or path.is_symlink():
        raise ContractError("source cache must be a non-symlink regular file")
    if initial.st_size != expected_bytes:
        raise ContractError(f"source cache size differs: {initial.st_size} != {expected_bytes}")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(path, flags)
    try:
        opened = os.fstat(descriptor)
        if (
            not stat.S_ISREG(opened.st_mode)
            or (opened.st_dev, opened.st_ino) != (initial.st_dev, initial.st_ino)
            or opened.st_size != expected_bytes
        ):
            raise ContractError("source cache identity changed before trusted read")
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
    if (opened.st_dev, opened.st_ino, opened.st_size) != (
        after.st_dev,
        after.st_ino,
        after.st_size,
    ) or (final.st_dev, final.st_ino, final.st_size) != (
        opened.st_dev,
        opened.st_ino,
        opened.st_size,
    ):
        raise ContractError("source cache changed during trusted read")
    if total != expected_bytes:
        raise ContractError(f"source cache bytes read differ: {total} != {expected_bytes}")
    observed_sha256 = digest.hexdigest()
    if observed_sha256 != expected_sha256:
        raise ContractError(f"source cache SHA-256 differs: {observed_sha256}")
    trusted_bytes = b"".join(chunks)
    _enable_pandas_pickle_compat()
    payload = pickle.loads(trusted_bytes)  # noqa: S301 -- exact trusted hash is required
    if not isinstance(payload, Mapping):
        raise ContractError("source cache root must be a mapping")
    return payload


def _numeric_matrix(value: object, shape: tuple[int, int], label: str) -> np.ndarray:
    array = np.asarray(value)
    if array.shape != shape or array.dtype.kind not in "iuf":
        raise ContractError(f"{label} must have numeric shape {shape}")
    array = np.asarray(array, dtype=np.float64)
    if not np.all(np.isfinite(array)):
        raise ContractError(f"{label} contains non-finite values")
    return np.ascontiguousarray(array)


def _physical_topology(value: object, n_nodes: int) -> tuple[np.ndarray, ...]:
    try:
        graph = sp.csr_matrix(value, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise ContractError("W_road must be a numeric sparse-compatible matrix") from exc
    if graph.shape != (n_nodes, n_nodes) or not np.all(np.isfinite(graph.data)):
        raise ContractError("W_road shape or finite-value contract differs")
    graph.setdiag(0)
    graph.sum_duplicates()
    graph.eliminate_zeros()
    if np.any(graph.data < 0):
        raise ContractError("W_road contains negative edge weights")
    graph.data = np.ones(graph.nnz, dtype=np.uint8)
    graph.sort_indices()
    if (graph != graph.transpose()).nnz:
        raise ContractError("W_road physical topology must be symmetric")
    return (
        np.asarray(graph.indptr, dtype="<i8"),
        np.asarray(graph.indices, dtype="<i8"),
        np.asarray(graph.shape, dtype="<i8"),
    )


def _detector_ids(cache: Mapping[str, Any], n_nodes: int) -> np.ndarray:
    coords = cache.get("coords")
    if not isinstance(coords, pd.DataFrame) or len(coords) != n_nodes:
        raise ContractError("coords must be a DataFrame with one row per detector")
    raw = np.asarray(coords.index)
    if raw.ndim != 1 or raw.dtype.kind not in "iu":
        raise ContractError("detector identifiers must be integer-valued")
    values = np.asarray(raw, dtype="<i8")
    if len(np.unique(values)) != n_nodes:
        raise ContractError("detector identifiers are not unique")
    return np.ascontiguousarray(values)


def _dates_us(cache: Mapping[str, Any], spec: PartitionSpec) -> np.ndarray:
    raw = np.asarray(cache.get("dates"))
    if raw.shape != (spec.n_rows,) or raw.dtype.kind != "M":
        raise ContractError("dates must contain one datetime for every observation")
    dates = raw.astype("datetime64[us]")
    step = np.timedelta64(spec.interval_seconds, "s")
    expected = spec.start + np.arange(spec.n_rows, dtype=np.int64) * step
    if not np.array_equal(dates, expected) or dates[-1] != spec.end:
        raise ContractError("source dates are not the fixed continuous 5-minute interval")
    return np.ascontiguousarray(dates.astype("<i8"))


def prepare_partitions(
    cache: Mapping[str, Any],
    spec: PartitionSpec = PEMS_L1_SPEC,
) -> PreparedPartitions:
    """Validate the full source and derive the three immutable partitions."""

    meta = cache.get("meta")
    if not isinstance(meta, Mapping):
        raise ContractError("source metadata are absent")
    expected_meta = {
        "system": "pems",
        "scope": "d4_all_mainline_L1",
        "metric": "total_flow",
        "sampling": "5min",
        "log1p": True,
        "N": spec.n_nodes,
        "T": spec.n_rows,
    }
    for key, expected in expected_meta.items():
        if meta.get(key) != expected:
            raise ContractError(f"source metadata differ for {key!r}")

    shape = (spec.n_rows, spec.n_nodes)
    centered = _numeric_matrix(cache.get("X"), shape, "X")
    model = _numeric_matrix(cache.get("X_raw"), shape, "X_raw")
    if np.any(model < 0):
        raise ContractError("log1p modeling signal contains negative values")
    expected_centered = model - model.mean(axis=0, keepdims=True)
    if not np.array_equal(centered, expected_centered):
        raise ContractError("X is not the declared full-window-centered X_raw signal")

    dates_us = _dates_us(cache, spec)
    detector_ids = _detector_ids(cache, spec.n_nodes)
    indptr, indices, physical_shape = _physical_topology(cache.get("W_road"), spec.n_nodes)

    train = np.ascontiguousarray(model[spec.train_indices])
    validation = np.ascontiguousarray(model[spec.validation_indices])
    future = np.ascontiguousarray(model[spec.future_indices])
    train_original = np.ascontiguousarray(np.expm1(train))
    validation_original = np.ascontiguousarray(np.expm1(validation))
    future_original = np.ascontiguousarray(np.expm1(future))
    for label, value in (
        ("training original signal", train_original),
        ("validation original signal", validation_original),
        ("future original signal", future_original),
    ):
        if not np.all(np.isfinite(value)) or np.any(value < 0):
            raise ContractError(f"{label} violates expm1/finite/nonnegative semantics")

    mean = np.ascontiguousarray(train.mean(axis=0))
    standard_deviation = np.ascontiguousarray(train.std(axis=0, ddof=0))
    scale = np.where(standard_deviation > 1e-12, standard_deviation, 1.0)
    scale = np.ascontiguousarray(scale)
    graph_fit = np.ascontiguousarray(train - mean[None, :])
    reference = np.ascontiguousarray(train_original.mean(axis=0))

    return PreparedPartitions(
        train,
        validation,
        future,
        train_original,
        validation_original,
        future_original,
        dates_us[spec.train_indices],
        dates_us[spec.validation_indices],
        dates_us[spec.future_indices],
        detector_ids,
        mean,
        scale,
        reference,
        graph_fit,
        indptr,
        indices,
        physical_shape,
    )


def _open_exclusive(path: Path) -> tuple[int, os.stat_result]:
    if path.exists() or path.is_symlink():
        raise ContractError(f"output already exists: {path}")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(path, flags, 0o440)
    except FileExistsError as exc:
        raise ContractError(f"output already exists: {path}") from exc
    except OSError as exc:
        raise ContractError(f"output cannot be created: {path}") from exc
    created = os.fstat(descriptor)
    if not stat.S_ISREG(created.st_mode):
        os.close(descriptor)
        raise PartialArtifactError(path, OSError("created output is not regular"))
    return descriptor, created


def _readback_bytes(path: Path, created: os.stat_result) -> bytes:
    info = os.lstat(path)
    if (
        not stat.S_ISREG(info.st_mode)
        or path.is_symlink()
        or (info.st_dev, info.st_ino) != (created.st_dev, created.st_ino)
    ):
        raise OSError("output inode or regular-file identity changed")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(path, flags)
    try:
        opened = os.fstat(descriptor)
        if (opened.st_dev, opened.st_ino) != (created.st_dev, created.st_ino):
            raise OSError("output inode changed during read-back")
        chunks: list[bytes] = []
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        after = os.fstat(descriptor)
        if (after.st_dev, after.st_ino, after.st_size) != (
            opened.st_dev,
            opened.st_ino,
            opened.st_size,
        ):
            raise OSError("output inode changed during read-back")
        payload = b"".join(chunks)
    finally:
        os.close(descriptor)
    final = os.lstat(path)
    if (
        not stat.S_ISREG(final.st_mode)
        or path.is_symlink()
        or (final.st_dev, final.st_ino) != (created.st_dev, created.st_ino)
    ):
        raise OSError("output path identity changed after read-back")
    return payload


def _artifact_record(
    path: Path,
    *,
    root: Path,
    semantic_sha256: str,
    payload: bytes,
) -> dict[str, Any]:
    _require_sha256(semantic_sha256, "semantic array identity")
    return {
        "path": path.relative_to(root).as_posix(),
        "bytes": len(payload),
        "file_sha256": hashlib.sha256(payload).hexdigest(),
        "semantic_sha256": semantic_sha256,
    }


def write_npy_exclusive(path: Path, value: np.ndarray, *, root: Path) -> dict[str, Any]:
    array = np.ascontiguousarray(value)
    semantic = array_sha256(array, domain=f"{CONTRACT}:{path.name}")
    descriptor, created = _open_exclusive(path)
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as handle:
            np.save(handle, array, allow_pickle=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.close(descriptor)
        payload = _readback_bytes(path, created)
        observed = np.load(io.BytesIO(payload), allow_pickle=False)
        if not np.array_equal(observed, array, equal_nan=False):
            raise OSError("npy semantic read-back differs")
    except BaseException as exc:
        try:
            os.close(descriptor)
        except OSError:
            pass
        raise PartialArtifactError(path, exc) from exc
    return _artifact_record(
        path,
        root=root,
        semantic_sha256=semantic,
        payload=payload,
    )


def write_npz_exclusive(
    path: Path,
    arrays: Mapping[str, np.ndarray],
    *,
    root: Path,
) -> dict[str, Any]:
    ordered = {key: np.ascontiguousarray(arrays[key]) for key in sorted(arrays)}
    semantic = canonical_sha256(
        {
            "schema": "numeric_npz_semantic_v1",
            "arrays": {
                key: array_sha256(value, domain=f"{CONTRACT}:{path.name}:{key}")
                for key, value in ordered.items()
            },
        }
    )
    descriptor, created = _open_exclusive(path)
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as handle:
            np.savez(handle, **ordered)
            handle.flush()
            os.fsync(handle.fileno())
        os.close(descriptor)
        payload = _readback_bytes(path, created)
        with np.load(io.BytesIO(payload), allow_pickle=False) as observed:
            if set(observed.files) != set(ordered) or any(
                not np.array_equal(observed[key], ordered[key], equal_nan=False) for key in ordered
            ):
                raise OSError("npz semantic read-back differs")
    except BaseException as exc:
        try:
            os.close(descriptor)
        except OSError:
            pass
        raise PartialArtifactError(path, exc) from exc
    return _artifact_record(
        path,
        root=root,
        semantic_sha256=semantic,
        payload=payload,
    )


def write_json_exclusive(
    path: Path,
    value: Mapping[str, Any],
    *,
    root: Path,
) -> dict[str, Any]:
    payload = canonical_json_bytes(value)
    semantic = hashlib.sha256(payload).hexdigest()
    descriptor, created = _open_exclusive(path)
    try:
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written <= 0:
                raise OSError("zero-length JSON write")
            offset += written
        os.fsync(descriptor)
        os.close(descriptor)
        observed = _readback_bytes(path, created)
        if observed != payload:
            raise OSError("JSON byte read-back differs")
        decoded = json.loads(observed)
        if canonical_json_bytes(decoded) != payload:
            raise OSError("JSON semantic read-back differs")
    except BaseException as exc:
        try:
            os.close(descriptor)
        except OSError:
            pass
        raise PartialArtifactError(path, exc) from exc
    return _artifact_record(
        path,
        root=root,
        semantic_sha256=semantic,
        payload=observed,
    )


def _partition_record(spec: PartitionSpec) -> dict[str, Any]:
    return {
        "policy_id": spec.split_policy_id,
        "policy_sha256": spec.split_policy_sha256,
        "train": {
            "count": len(spec.train_indices),
            "index_sha256": index_sha256(spec.train_indices, domain="training_indices_v2"),
        },
        "validation": {
            "count": len(spec.validation_indices),
            "index_sha256": index_sha256(spec.validation_indices, domain="validation_indices_v2"),
        },
        "future_holdout_commitment": {
            "count": len(spec.future_indices),
            "index_sha256": index_sha256(spec.future_indices, domain="future_holdout_indices_v2"),
        },
    }


def materialize(
    prepared: PreparedPartitions,
    *,
    output: Path,
    source_sha256: str,
    source_bytes: int,
    expected_script_sha256: str,
    spec: PartitionSpec = PEMS_L1_SPEC,
    script_path: Path | None = None,
    allowed_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    """Publish numeric leaves, partition manifests, then one final manifest."""

    _require_sha256(source_sha256, "source cache identity")
    _require_sha256(expected_script_sha256, "reviewed materializer identity")
    if source_bytes <= 0:
        raise ContractError("source cache byte count must be positive")
    root = output.absolute()
    parent = root.parent.resolve(strict=True)
    try:
        parent.relative_to(allowed_root.resolve(strict=True))
    except ValueError as exc:
        raise ContractError("output parent must be inside the canonical repository") from exc
    if root.parent.absolute() != parent:
        raise ContractError("output parent traverses a symlink")
    if root.exists() or root.is_symlink():
        raise ContractError(f"output root already exists: {root}")
    script = (script_path or Path(__file__)).resolve(strict=True)
    script_sha256 = anchored_file_sha256(script)
    if script_sha256 != expected_script_sha256:
        raise ContractError(
            f"materializer identity differs from the reviewed pre-write identity: {script_sha256}"
        )
    root.mkdir(mode=0o750)
    validation_dir = root / "validation_visible"
    future_dir = root / "sealed_future"
    audit_dir = root / "audit"
    for directory in (validation_dir, future_dir, audit_dir):
        directory.mkdir(mode=0o750)

    validation_arrays = {
        "train_model.npy": prepared.train_model,
        "validation_model.npy": prepared.validation_model,
        "train_original.npy": prepared.train_original,
        "validation_original.npy": prepared.validation_original,
        "train_dates_us.npy": prepared.train_dates_us,
        "validation_dates_us.npy": prepared.validation_dates_us,
        "detector_ids.npy": prepared.detector_ids,
        "train_model_mean.npy": prepared.train_model_mean,
        "train_model_scale.npy": prepared.train_model_scale,
        "train_original_reference_mean.npy": prepared.train_original_reference_mean,
    }
    validation_files = {
        name: write_npy_exclusive(validation_dir / name, value, root=root)
        for name, value in validation_arrays.items()
    }
    validation_files["physical_topology.npz"] = write_npz_exclusive(
        validation_dir / "physical_topology.npz",
        {
            "indptr": prepared.physical_indptr,
            "indices": prepared.physical_indices,
            "shape": prepared.physical_shape,
        },
        root=root,
    )

    future_arrays = {
        "future_model.npy": prepared.future_model,
        "future_original.npy": prepared.future_original,
        "future_dates_us.npy": prepared.future_dates_us,
        "detector_ids.npy": prepared.detector_ids,
    }
    future_files = {
        name: write_npy_exclusive(future_dir / name, value, root=root)
        for name, value in future_arrays.items()
    }

    common = {
        "schema": CONTRACT,
        "scale_id": spec.scale_id,
        "detector_count": spec.n_nodes,
        "sampling_interval_seconds": spec.interval_seconds,
        "modeling_signal": "log1p(total_flow)",
        "original_signal": "total_flow",
        "inverse_transform": "expm1",
        "partition": _partition_record(spec),
        "materializer_sha256": script_sha256,
    }
    validation_manifest = {
        **common,
        "visibility": "training_and_validation_only",
        "future_observation_identity_included": False,
        "files": validation_files,
        "graph_fit_signal_sha256": array_sha256(
            prepared.graph_fit_signal,
            domain="stage2_train_only_centered_graph_fit_signal_v2",
        ),
        "signal_centering_scope": "training_partition_only",
        "legacy_graph_signal_authorized_for_node_bandwidth": False,
        "os_level_future_isolation_established": False,
        "formal_validation_requires_validation_visible_only_mount": True,
        "source_observation_preprocessing_future_independent": False,
        "formal_prospective_evidence_authorized": False,
        "permitted_scientific_use": "retrospective_fixed_panel_diagnostic_only",
    }
    validation_manifest["manifest_payload_sha256"] = canonical_sha256(validation_manifest)
    validation_manifest_record = write_json_exclusive(
        validation_dir / "manifest.json", validation_manifest, root=root
    )

    future_manifest = {
        **common,
        "source_cache_sha256": source_sha256,
        "source_cache_bytes": source_bytes,
        "visibility": "sealed_future_holdout_only",
        "future_observation_identity_included": True,
        "source_observation_preprocessing_future_independent": False,
        "formal_prospective_evidence_authorized": False,
        "files": future_files,
    }
    future_manifest["manifest_payload_sha256"] = canonical_sha256(future_manifest)
    future_manifest_record = write_json_exclusive(
        future_dir / "manifest.json", future_manifest, root=root
    )

    audit_manifest = {
        **common,
        "source_cache_sha256": source_sha256,
        "source_cache_bytes": source_bytes,
        "validation_manifest": validation_manifest_record,
        "sealed_future_manifest": future_manifest_record,
        "full_window_centering_detected_in_legacy_X": True,
        "legacy_X_authorized_for_actionable_bandwidth": False,
        "scientific_jobs_launched": False,
        "os_level_future_isolation_established": False,
        "source_observation_preprocessing_future_independent": False,
        "formal_prospective_evidence_authorized": False,
    }
    audit_manifest["manifest_payload_sha256"] = canonical_sha256(audit_manifest)
    audit_record = write_json_exclusive(
        audit_dir / "materialization_audit.json", audit_manifest, root=root
    )

    complete = {
        "schema": f"{CONTRACT}_complete",
        "scale_id": spec.scale_id,
        "validation_manifest": validation_manifest_record,
        "sealed_future_manifest": future_manifest_record,
        "audit_manifest": audit_record,
        "publication_order": "numeric_leaves_then_partition_manifests_then_complete",
        "overwrite_performed": False,
        "formal_prospective_evidence_authorized": False,
    }
    complete["manifest_payload_sha256"] = canonical_sha256(complete)
    complete_record = write_json_exclusive(root / "complete.json", complete, root=root)
    return {
        "event": "stage2_pems_l1_partitions_materialized",
        "output": str(root),
        "complete": complete_record,
        "write_performed": True,
        "model_training_started": False,
        "future_evaluation_started": False,
        "formal_prospective_evidence_authorized": False,
    }


def verify_canonical_repo() -> None:
    root = REPO_ROOT.resolve(strict=True)
    if Path.cwd().resolve(strict=True) != root:
        raise ContractError("cwd must be the canonical repository")
    completed = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if completed.returncode or Path(completed.stdout.strip()).resolve(strict=True) != root:
        raise ContractError("git root must be the canonical repository")


def verify_compute_context() -> None:
    hostname = socket.gethostname().split(".", 1)[0]
    if hostname not in {f"node{number:03d}" for number in range(1, 8)}:
        raise ContractError("materialization writes require node001--node007")
    if getpass.getuser() != "zhengliang01":
        raise ContractError("materialization writes require the project HPC account")


def read_only_summary(
    prepared: PreparedPartitions,
    *,
    source_path: Path,
    spec: PartitionSpec,
) -> dict[str, Any]:
    return {
        "event": "stage2_pems_l1_partition_preflight",
        "read_only": True,
        "write_performed": False,
        "source_cache": str(source_path),
        "source_cache_sha256": SOURCE_CACHE_SHA256,
        "scale_id": spec.scale_id,
        "shape": [spec.n_rows, spec.n_nodes],
        "train_rows": len(prepared.train_model),
        "validation_rows": len(prepared.validation_model),
        "future_holdout_rows": len(prepared.future_model),
        "signal_centering_scope_for_new_graph": "training_partition_only",
        "legacy_X_authorized_for_actionable_bandwidth": False,
        "source_observation_preprocessing_future_independent": False,
        "formal_prospective_evidence_authorized": False,
        "permitted_scientific_use": "retrospective_fixed_panel_diagnostic_only",
        "model_training_started": False,
        "future_evaluation_started": False,
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--expected-script-sha256")
    return parser.parse_args(argv)


def _emit_json(value: Mapping[str, Any], stream: Any) -> None:
    stream.write(canonical_json_bytes(value).decode("utf-8"))
    stream.flush()


def _emit_failure_with_fallback(value: Mapping[str, Any]) -> None:
    try:
        _emit_json(value, sys.stdout)
    except BaseException:
        try:
            _emit_json(value, sys.stderr)
        except BaseException:
            pass


def main(argv: Sequence[str] | None = None) -> int:
    write_requested = False
    output_path: Path | None = None
    output_preexisting: bool | None = None
    try:
        args = parse_args(argv)
        verify_canonical_repo()
        write_requested = bool(args.write)
        if args.write:
            verify_compute_context()
            if args.expected_script_sha256 is None:
                raise ContractError("--write requires --expected-script-sha256")
            _require_sha256(args.expected_script_sha256, "reviewed materializer identity")
            output_path = args.output.absolute()
            output_preexisting = output_path.exists() or output_path.is_symlink()
        source = load_fixed_source(SOURCE_CACHE)
        prepared = prepare_partitions(source)
        if not args.write:
            _emit_json(
                read_only_summary(
                    prepared,
                    source_path=SOURCE_CACHE,
                    spec=PEMS_L1_SPEC,
                ),
                sys.stdout,
            )
            return 0
        result = materialize(
            prepared,
            output=args.output,
            source_sha256=SOURCE_CACHE_SHA256,
            source_bytes=SOURCE_CACHE_BYTES,
            expected_script_sha256=args.expected_script_sha256,
        )
        try:
            _emit_json(result, sys.stdout)
        except BaseException as exc:
            try:
                _emit_json(
                    {
                        "event": "stage2_pems_l1_partition_materialization_reporting_failed",
                        "error": f"{type(exc).__name__}: {exc}",
                        "output": str(output_path),
                        "write_performed": True,
                        "automatic_retry_forbidden": True,
                        "model_training_started": False,
                        "future_evaluation_started": False,
                    },
                    sys.stderr,
                )
            except BaseException:
                pass
            return 4
        return 0
    except PartialArtifactError as exc:
        _emit_failure_with_fallback(
            {
                "event": "stage2_pems_l1_partition_materialization_partial",
                "error": str(exc),
                "output": str(exc.path),
                "write_performed": "UNKNOWN_OR_PARTIAL",
                "automatic_retry_forbidden": True,
                "model_training_started": False,
                "future_evaluation_started": False,
            }
        )
        return 3
    except BaseException as exc:
        output_appeared = bool(
            write_requested
            and output_path is not None
            and output_preexisting is False
            and (output_path.exists() or output_path.is_symlink())
        )
        if not output_appeared and isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
        write_status: bool | str = "UNKNOWN_OR_PARTIAL" if output_appeared else False
        _emit_failure_with_fallback(
            {
                "event": (
                    "stage2_pems_l1_partition_materialization_partial"
                    if output_appeared
                    else "stage2_pems_l1_partition_materialization_blocked"
                ),
                "error": f"{type(exc).__name__}: {exc}",
                "output": str(output_path) if output_path is not None else None,
                "write_performed": write_status,
                "automatic_retry_forbidden": output_appeared,
                "model_training_started": False,
                "future_evaluation_started": False,
            }
        )
        return 3 if output_appeared else 2


if __name__ == "__main__":
    raise SystemExit(main())
