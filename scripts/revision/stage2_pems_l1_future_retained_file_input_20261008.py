"""Preparation-only loader for a physically retained PeMS L1 file closure.

Three explicit NPY files must already contain [T,k] flow/mask and [T] timestamps.
All headers precede payload loading; the sealed expected time axis is checked
before measurements are loaded. Full-node observations are never sliced here.
The retained-file release producer is not implemented. Real preprocessing,
source/partition/selection/file bindings and same-namespace isolation remain
requirements of a later independently reviewed execution bundle. This module
supplies no CLI, launcher, publication or scientific execution authority.
"""

from __future__ import annotations

import io
import math
import struct
from contextlib import ExitStack
from dataclasses import dataclass
from typing import Any

from scripts.revision import stage2_pems_l1_frozen_retained_input_20261008 as retained

MAX_HEADER_BYTES = 65536


class FutureRetainedFileError(ValueError):
    """The explicit retained-file closure differs from its expected axes."""


@dataclass(frozen=True, slots=True)
class FutureRetainedFiles:
    k: int
    selected_node_indices: object
    expected_timestamps_us: object
    flow_path: object
    mask_path: object
    timestamps_path: object


def _runtime() -> tuple[Any, Any]:
    import numpy as np
    from pathlib import Path

    return np, Path


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise FutureRetainedFileError(message)


def _read_exact(stream: Any, length: int, label: str) -> bytes:
    body = stream.read(length)
    _require(len(body) == length, f"{label} is incomplete")
    return body


def _check_header(np: Any, stream: Any, shape: tuple[int, ...], dtype: str, label: str) -> None:
    stream.seek(0, 2)
    file_bytes = stream.tell()
    stream.seek(0)
    prefix = _read_exact(stream, 8, f"{label} magic/version")
    _require(prefix[:6] == b"\x93NUMPY", f"{label} NPY magic differs")
    version = (prefix[6], prefix[7])
    _require(version in {(1, 0), (2, 0)}, f"{label} NPY version differs")
    width, encoding = (2, "<H") if version == (1, 0) else (4, "<L")
    length_raw = _read_exact(stream, width, f"{label} header length")
    length = int(struct.unpack(encoding, length_raw)[0])
    _require(0 < length <= MAX_HEADER_BYTES, f"{label} header exceeds the existing 64KiB limit")
    header = _read_exact(stream, length, f"{label} header")
    checked = io.BytesIO(prefix + length_raw + header)
    try:
        np.lib.format.read_magic(checked)
        reader = np.lib.format.read_array_header_1_0 if version == (1, 0) else np.lib.format.read_array_header_2_0
        observed_shape, fortran, observed_dtype = reader(checked, max_header_size=MAX_HEADER_BYTES)
    except (EOFError, ValueError) as exc:
        raise FutureRetainedFileError(f"{label} NPY header is invalid") from exc
    _require(fortran is False and observed_shape == shape and np.dtype(observed_dtype) == np.dtype(dtype), f"{label} canonical dtype/order/axes differ")
    _require(checked.tell() + math.prod(shape) * np.dtype(dtype).itemsize == file_bytes, f"{label} file length differs from its NPY header")


def load_future_retained_input(
    preprocessing: retained.FrozenPreprocessing,
    files: FutureRetainedFiles,
) -> tuple[retained.RetainedModelInput, Any]:
    """Load the explicit retained closure, returning transformed input and time axis."""

    retained.assert_compute_context()
    np, Path = _runtime()
    _require(type(preprocessing) is retained.FrozenPreprocessing and type(files) is FutureRetainedFiles, "file input record types differ")
    _require(type(files.k) is int and 0 < files.k < retained.NODE_COUNT, "selected k differs")
    prefix, ranking, expected = files.selected_node_indices, preprocessing.complete_ranking, files.expected_timestamps_us
    _require(type(prefix) is np.ndarray and prefix.dtype == np.dtype(np.int64) and prefix.shape == (files.k,), "selected prefix dtype/axis differs")
    _require(type(ranking) is np.ndarray and ranking.dtype == np.dtype(np.int64) and ranking.shape == (retained.NODE_COUNT,) and np.array_equal(prefix, ranking[: files.k]), "selected prefix differs from the frozen ranking")
    _require(type(expected) is np.ndarray and expected.dtype == np.dtype(np.int64) and expected.ndim == 1 and len(expected) > 0 and bool(np.all(expected[1:] > expected[:-1])), "sealed expected time axis differs")
    shape = (len(expected), files.k)
    with ExitStack() as stack:
        flow = stack.enter_context(Path(files.flow_path).open("rb"))
        mask = stack.enter_context(Path(files.mask_path).open("rb"))
        ticks = stack.enter_context(Path(files.timestamps_path).open("rb"))
        _check_header(np, flow, shape, "<f8", "retained flow")
        _check_header(np, mask, shape, "|b1", "retained mask")
        _check_header(np, ticks, (len(expected),), "<i8", "retained timestamps")
        ticks.seek(0)
        timestamps = np.load(ticks, allow_pickle=False, max_header_size=MAX_HEADER_BYTES)
        _require(np.array_equal(timestamps, expected), "retained timestamps differ from the sealed expected axis")
        flow.seek(0)
        raw = np.load(flow, allow_pickle=False, max_header_size=MAX_HEADER_BYTES)
        mask.seek(0)
        observed = np.load(mask, allow_pickle=False, max_header_size=MAX_HEADER_BYTES)
    transformed = retained.transform_retained_flow(
        preprocessing, retained.RetainedFlowInput(files.k, prefix, raw, observed),
    )
    timestamps = np.ascontiguousarray(timestamps)
    timestamps.setflags(write=False)
    return transformed, timestamps


__all__ = ["FutureRetainedFiles", "FutureRetainedFileError", "load_future_retained_input"]
