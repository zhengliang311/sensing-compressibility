"""Preparation-only privileged release phase for retained PeMS L1 files.

Only four explicit original partition files are loaded, with all NPY headers
checked before any payload and detector/time axes checked before observations.
The unchanged publisher extracts and writes retained columns, not full-node
decoder inputs. This root-required release phase cannot run inside an existing
UID1004-dropped paired or selection child. Later decoder execution requires a
distinct retained-only namespace, closing all full-node FDs and arrays before
irreversible UID1004/capability removal; that integration is not implemented.
Production selection/model/file/runtime binding, release-only isolation and
administrator-confirmed allocation-local authority remain missing. There is
no binding loader, CLI, launcher, scheduler or grant of execution authority.
"""

from __future__ import annotations

from contextlib import ExitStack
from dataclasses import dataclass
from typing import Any

from scripts.revision import stage2_pems_l1_future_retained_file_input_20261008 as npy_input
from scripts.revision import stage2_pems_l1_retained_release_arrays_20261008 as release
from scripts.revision import stage2_pems_l1_retained_release_file_publisher_20261008 as publisher


class RetainedReleaseFileError(ValueError):
    """The original partition metadata differs from the frozen release axes."""


@dataclass(frozen=True, slots=True)
class FuturePartitionFiles:
    detector_ids_path: object
    timestamps_path: object
    flow_path: object
    mask_path: object


def _assert_release_context() -> str:
    from scripts.revision import stage2_pems_l1_selection_isolated_exec_20261001 as namespace_tools

    return namespace_tools.assert_root_cpu_context()


def _runtime() -> tuple[Any, Any]:
    import numpy as np
    from pathlib import Path

    return np, Path


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RetainedReleaseFileError(message)


def _array(np: Any, value: object, dtype: object, ndim: int, label: str) -> Any:
    _require(type(value) is np.ndarray and value.dtype == np.dtype(dtype), f"{label} dtype differs")
    _require(value.ndim == ndim, f"{label} dimension differs")
    return value


def publish_retained_partition_files(
    coordinates: release.FrozenReleaseCoordinates,
    files: FuturePartitionFiles,
    output_directory: object,
) -> dict[str, Any]:
    """Read the exact original closure and hand it to the publisher once."""

    _assert_release_context()
    np, Path = _runtime()
    _require(type(coordinates) is release.FrozenReleaseCoordinates and type(files) is FuturePartitionFiles, "release input record types differ")
    nodes = _array(np, coordinates.node_ids, np.int64, 1, "frozen detector ids")
    ranking = _array(np, coordinates.complete_ranking, np.int64, 1, "frozen complete ranking")
    _require(nodes.shape == ranking.shape == (release.retained.NODE_COUNT,) and len(np.unique(nodes)) == release.retained.NODE_COUNT, "frozen detector axis must contain 935 unique ids")
    _require(np.array_equal(np.sort(ranking), np.arange(release.retained.NODE_COUNT, dtype=np.int64)), "frozen ranking must be a complete permutation")
    _require(type(coordinates.k) is int and 0 < coordinates.k < release.retained.NODE_COUNT, "selected k differs")
    prefix = _array(np, coordinates.selected_node_indices, np.int64, 1, "frozen selected prefix")
    _require(prefix.shape == (coordinates.k,) and np.array_equal(prefix, ranking[: coordinates.k]), "selected nodes differ from the frozen prefix")
    expected = _array(np, coordinates.expected_timestamps_us, np.int64, 1, "sealed expected timestamps")
    _require(len(expected) > 0 and bool(np.all(expected[1:] > expected[:-1])), "sealed expected time axis differs")
    shape = (len(expected), release.retained.NODE_COUNT)
    with ExitStack() as stack:
        detectors = stack.enter_context(Path(files.detector_ids_path).open("rb"))
        ticks = stack.enter_context(Path(files.timestamps_path).open("rb"))
        flow = stack.enter_context(Path(files.flow_path).open("rb"))
        mask = stack.enter_context(Path(files.mask_path).open("rb"))
        for stream, axis, dtype, label in (
            (detectors, (release.retained.NODE_COUNT,), "<i8", "detector ids"),
            (ticks, (len(expected),), "<i8", "future timestamps"),
            (flow, shape, "<f8", "future target flow"),
            (mask, shape, "|b1", "future observation mask"),
        ):
            npy_input._check_header(np, stream, axis, dtype, label)
        detectors.seek(0)
        detector_ids = np.load(detectors, allow_pickle=False, max_header_size=npy_input.MAX_HEADER_BYTES)
        ticks.seek(0)
        timestamps = np.load(ticks, allow_pickle=False, max_header_size=npy_input.MAX_HEADER_BYTES)
        _require(np.array_equal(detector_ids, nodes) and np.array_equal(timestamps, expected), "original detector/time axes differ from the frozen release")
        flow.seek(0)
        raw = np.load(flow, allow_pickle=False, max_header_size=npy_input.MAX_HEADER_BYTES)
        mask.seek(0)
        observed = np.load(mask, allow_pickle=False, max_header_size=npy_input.MAX_HEADER_BYTES)
    partition = release.FullFuturePartition(detector_ids, timestamps, raw, observed)
    return publisher.publish_retained_files(coordinates, partition, output_directory)


__all__ = ["FuturePartitionFiles", "RetainedReleaseFileError", "publish_retained_partition_files"]
