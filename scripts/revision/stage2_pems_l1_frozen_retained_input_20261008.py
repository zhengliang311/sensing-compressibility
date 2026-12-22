"""Preparation-only retained-flow transformation using frozen training statistics.

Only retained raw measurements enter this elementwise interface. Missing values
use the existing training impute_log1p, while their observation mask stays false.
No median, center or scale is fitted here, and no temporal context is created.
Actual input/source/runtime binding and final selection remain caller obligations;
this module provides no file access, model, launcher or execution authority.
"""

from __future__ import annotations

import re
import socket
from dataclasses import dataclass
from typing import Any

NODE_COUNT = 935


class FrozenRetainedInputError(ValueError):
    """The retained measurements or fixed preprocessing coordinates differ."""


@dataclass(frozen=True, slots=True)
class FrozenPreprocessing:
    node_ids: object
    complete_ranking: object
    train_impute_log1p: object
    train_center_log1p: object
    train_scale_log1p: object


@dataclass(frozen=True, slots=True)
class RetainedFlowInput:
    k: int
    selected_node_indices: object
    selected_flow: object
    selected_observation_mask: object


@dataclass(frozen=True, slots=True)
class RetainedModelInput:
    k: int
    selected_node_indices: object
    selected_model_input_z: object
    selected_observation_mask: object


def assert_compute_context() -> str:
    from scripts.revision.hpc_compute_guard import assert_slurm_compute_context

    node = assert_slurm_compute_context()
    if re.fullmatch(r"node00[1-7]", node) is None or socket.gethostname().split(".", 1)[0] != node:
        raise FrozenRetainedInputError("retained transformation requires matching Slurm node001-node007")
    return node


def _load_numpy() -> Any:
    import numpy as np

    return np


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise FrozenRetainedInputError(message)


def _array(np: Any, value: object, dtype: object, ndim: int, label: str) -> Any:
    _require(type(value) is np.ndarray and value.dtype == np.dtype(dtype), f"{label} dtype differs")
    _require(value.ndim == ndim, f"{label} dimension differs")
    return value


def transform_retained_flow(
    preprocessing: FrozenPreprocessing,
    inputs: RetainedFlowInput,
) -> RetainedModelInput:
    """Return immutable contiguous prefix, standardized inputs and real mask."""

    assert_compute_context()
    np = _load_numpy()
    _require(type(preprocessing) is FrozenPreprocessing and type(inputs) is RetainedFlowInput, "input record types differ")
    nodes = _array(np, preprocessing.node_ids, np.int64, 1, "node ids")
    ranking = _array(np, preprocessing.complete_ranking, np.int64, 1, "complete ranking")
    _require(nodes.shape == ranking.shape == (NODE_COUNT,), "PeMS L1 node axis differs")
    _require(len(np.unique(nodes)) == NODE_COUNT, "node ids must be unique")
    _require(np.array_equal(np.sort(ranking), np.arange(NODE_COUNT, dtype=np.int64)), "ranking must remain a complete permutation")
    statistics = []
    for label in ("train_impute_log1p", "train_center_log1p", "train_scale_log1p"):
        values = _array(np, getattr(preprocessing, label), np.float64, 1, label)
        _require(values.shape == nodes.shape and bool(np.all(np.isfinite(values))), f"{label} frozen node values differ")
        statistics.append(values)
    impute, center, scale = statistics
    _require(bool(np.all(scale > 0.0)), "training scale must remain positive")
    _require(type(inputs.k) is int and 0 < inputs.k < NODE_COUNT, "selected k differs")
    prefix = _array(np, inputs.selected_node_indices, np.int64, 1, "selected node indices")
    raw = _array(np, inputs.selected_flow, np.float64, 2, "retained raw flow")
    mask = _array(np, inputs.selected_observation_mask, np.bool_, 2, "retained observation mask")
    _require(prefix.shape == (inputs.k,) and np.array_equal(prefix, ranking[: inputs.k]), "retained nodes differ from the frozen prefix")
    _require(raw.shape == mask.shape and raw.shape[0] > 0 and raw.shape[1] == inputs.k, "retained measurements must share nonempty [T,k] axes")
    _require(not np.any(mask & (~np.isfinite(raw) | (raw < 0.0))) and not np.any(~mask & ~np.isnan(raw)), "present flow must be finite/nonnegative and absent flow must be NaN")

    transformed = np.empty_like(raw)
    transformed[mask] = np.log1p(raw[mask])
    transformed[~mask] = np.broadcast_to(impute[prefix], raw.shape)[~mask]
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        z = np.ascontiguousarray((transformed - center[prefix][None, :]) / scale[prefix][None, :])
    _require(bool(np.all(np.isfinite(z))), "frozen preprocessing produced non-finite model input")
    output_prefix = np.array(prefix, dtype=np.int64, order="C", copy=True)
    output_mask = np.array(mask, dtype=np.bool_, order="C", copy=True)
    for values in (output_prefix, z, output_mask):
        values.setflags(write=False)
    return RetainedModelInput(inputs.k, output_prefix, z, output_mask)


__all__ = ["FrozenPreprocessing", "RetainedFlowInput", "RetainedModelInput", "FrozenRetainedInputError", "transform_retained_flow"]
