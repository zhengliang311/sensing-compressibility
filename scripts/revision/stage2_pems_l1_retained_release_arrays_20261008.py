"""Preparation-only extraction of physically retained PeMS L1 observations.

An upstream release process may hold the full future partition; the decoder
input closure receives only columns in the frozen prefix. This interface reads
array metadata and retained values, not unselected observations. It performs no
file access, preprocessing fit, model inference or metrics. Actual selection
and accepted-model bindings remain external; full-node file loading, exclusive
NPY publication and same-namespace release isolation are not implemented here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from scripts.revision import stage2_pems_l1_frozen_retained_input_20261008 as retained


class RetainedReleaseError(ValueError):
    """The partition axes or retained observations differ from frozen inputs."""


@dataclass(frozen=True, slots=True)
class FrozenReleaseCoordinates:
    node_ids: object
    complete_ranking: object
    k: int
    selected_node_indices: object
    expected_timestamps_us: object


@dataclass(frozen=True, slots=True)
class FullFuturePartition:
    node_ids: object
    timestamps_us: object
    target_flow: object
    observation_mask: object


@dataclass(frozen=True, slots=True)
class RetainedReleaseArrays:
    k: int
    selected_node_indices: object
    timestamps_us: object
    selected_flow: object
    selected_observation_mask: object


def _load_numpy() -> Any:
    import numpy as np

    return np


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise RetainedReleaseError(message)


def _array(np: Any, value: object, dtype: object, ndim: int, label: str) -> Any:
    _require(type(value) is np.ndarray and value.dtype == np.dtype(dtype), f"{label} dtype differs")
    _require(value.ndim == ndim, f"{label} dimension differs")
    return value


def extract_retained_arrays(
    coordinates: FrozenReleaseCoordinates,
    partition: FullFuturePartition,
) -> RetainedReleaseArrays:
    """Copy only fixed retained columns, preserving real missingness and axes."""

    retained.assert_compute_context()
    np = _load_numpy()
    _require(type(coordinates) is FrozenReleaseCoordinates and type(partition) is FullFuturePartition, "input record types differ")
    nodes = _array(np, coordinates.node_ids, np.int64, 1, "frozen node ids")
    ranking = _array(np, coordinates.complete_ranking, np.int64, 1, "frozen complete ranking")
    source_nodes = _array(np, partition.node_ids, np.int64, 1, "partition node ids")
    _require(nodes.shape == ranking.shape == source_nodes.shape == (retained.NODE_COUNT,), "PeMS L1 node axis differs")
    _require(len(np.unique(nodes)) == retained.NODE_COUNT and np.array_equal(source_nodes, nodes), "partition node ordering differs from the frozen unique axis")
    _require(np.array_equal(np.sort(ranking), np.arange(retained.NODE_COUNT, dtype=np.int64)), "frozen ranking must be a complete permutation")
    _require(type(coordinates.k) is int and 0 < coordinates.k < retained.NODE_COUNT, "selected k differs")
    prefix = _array(np, coordinates.selected_node_indices, np.int64, 1, "selected node indices")
    _require(prefix.shape == (coordinates.k,) and np.array_equal(prefix, ranking[: coordinates.k]), "selected nodes differ from the frozen prefix")
    expected = _array(np, coordinates.expected_timestamps_us, np.int64, 1, "sealed expected timestamps")
    ticks = _array(np, partition.timestamps_us, np.int64, 1, "partition timestamps")
    _require(len(expected) > 0 and bool(np.all(expected[1:] > expected[:-1])) and np.array_equal(ticks, expected), "partition time axis differs from the sealed expected axis")
    raw = _array(np, partition.target_flow, np.float64, 2, "full partition flow")
    mask = _array(np, partition.observation_mask, np.bool_, 2, "full partition observation mask")
    _require(raw.shape == mask.shape == (len(expected), retained.NODE_COUNT), "full partition [T,935] axes differ")

    selected_raw = np.array(raw[:, prefix], dtype=np.float64, order="C", copy=True)
    selected_mask = np.array(mask[:, prefix], dtype=np.bool_, order="C", copy=True)
    _require(not np.any(selected_mask & (~np.isfinite(selected_raw) | (selected_raw < 0.0))) and not np.any(~selected_mask & ~np.isnan(selected_raw)), "present retained flow must be finite/nonnegative and absent retained flow must be NaN")
    selected_prefix = np.array(prefix, dtype=np.int64, order="C", copy=True)
    selected_ticks = np.array(ticks, dtype=np.int64, order="C", copy=True)
    for values in (selected_prefix, selected_ticks, selected_raw, selected_mask):
        values.setflags(write=False)
    return RetainedReleaseArrays(coordinates.k, selected_prefix, selected_ticks, selected_raw, selected_mask)


__all__ = ["FrozenReleaseCoordinates", "FullFuturePartition", "RetainedReleaseArrays", "RetainedReleaseError", "extract_retained_arrays"]
