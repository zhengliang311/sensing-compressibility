"""Preparation-only fixed-parameter PeMS L1 Tikhonov reconstruction interface.

The caller supplies the existing graph, ranking and training preprocessing,
plus the selected budget's already published chosen_tikhonov_lambda. No model
is fitted or retuned here. Inputs contain retained measurements, not targets.
Real source/runtime/input binding, final validation selection and same-namespace
integration with allocation-local root authority are still required. This module
does not load files, publish results, allocate resources or authorize execution.
"""

from __future__ import annotations

import math
import re
import socket
from dataclasses import dataclass
from typing import Any


class FrozenTikhonovError(ValueError):
    """The supplied fixed reconstruction inputs differ from their contract."""


@dataclass(frozen=True, slots=True)
class FrozenTikhonovContext:
    """Only the existing numerical helpers' graph/preprocessing fields.

    Construction stores references without inspecting arrays or importing a
    numerical runtime; guarded prediction validates and makes immutable copies.
    """

    node_ids: object
    complete_ranking: object
    laplacian: object
    training_center_transformed: object
    training_scale_transformed: object
    inverse_transform: str


@dataclass(frozen=True, slots=True)
class FrozenTikhonovInput:
    """One selected prefix and its contemporaneous real-observation inputs.

    The future work-order binding must supply the selected k and the exact
    published lambda for that k; this record cannot establish their provenance.
    """

    k: int
    selected_node_indices: object
    selected_model_input_z: object
    selected_observation_mask: object
    chosen_tikhonov_lambda: float


def assert_cpu_compute_context() -> str:
    from scripts.revision.hpc_compute_guard import assert_slurm_compute_context

    node = assert_slurm_compute_context()
    host = socket.gethostname().split(".", 1)[0]
    if re.fullmatch(r"node00[1-6]", node) is None or host != node:
        raise FrozenTikhonovError("Tikhonov execution requires matching CPU node001-node006")
    return node


def _numerical_modules() -> tuple[Any, Any, Any]:
    import numpy as np
    import scipy.sparse as sp
    from scripts.revision import stage2_train_only_graph_signal_validation as core

    return np, sp, core


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise FrozenTikhonovError(message)


def _array(np: Any, value: object, dtype: object, ndim: int, label: str) -> Any:
    _require(type(value) is np.ndarray, f"{label} must be an exact numpy array")
    _require(value.dtype == np.dtype(dtype), f"{label} dtype differs")
    _require(value.ndim == ndim and all(size > 0 for size in value.shape), f"{label} shape differs")
    _require(value.nbytes == math.prod(value.shape) * value.dtype.itemsize, f"{label} bytes differ")
    if value.dtype == np.dtype(np.float64):
        _require(bool(np.all(np.isfinite(value))), f"{label} contains non-finite values")
    return value


def _readonly(np: Any, value: Any) -> Any:
    copied = np.array(value, order="C", copy=True)
    copied.setflags(write=False)
    return copied


def predict_frozen_tikhonov(
    context: FrozenTikhonovContext,
    inputs: FrozenTikhonovInput,
) -> tuple[Any, dict[str, Any]]:
    """Return original-unit prediction before truth substitution and core diagnostics.

    The unchanged sparse solve and inverse transform are used directly, without
    building a validation context, reading training observations or selecting lambda.
    The allocation must separately enforce the approved process memory limit.
    """

    assert_cpu_compute_context()
    np, sp, core = _numerical_modules()
    _require(type(context) is FrozenTikhonovContext, "context type differs")
    _require(type(inputs) is FrozenTikhonovInput, "input type differs")
    _require(context.inverse_transform == "expm1", "PeMS L1 inverse transform must remain expm1")

    nodes = _array(np, context.node_ids, np.int64, 1, "node ids")
    ranking = _array(np, context.complete_ranking, np.int64, 1, "complete ranking")
    center = _array(np, context.training_center_transformed, np.float64, 1, "training center")
    scale = _array(np, context.training_scale_transformed, np.float64, 1, "training scale")
    n_nodes = len(nodes)
    _require(n_nodes >= 2 and len(np.unique(nodes)) == n_nodes, "node axis must be unique")
    _require(ranking.shape == center.shape == scale.shape == nodes.shape, "context node axes differ")
    _require(np.array_equal(np.sort(ranking), np.arange(n_nodes, dtype=np.int64)), "ranking is not a permutation")
    _require(bool(np.all(scale > 0.0)), "training scale must remain positive")
    laplacian = context.laplacian
    _require(type(laplacian) is sp.csr_matrix and laplacian.dtype == np.dtype(np.float64), "Laplacian must remain float64 CSR")
    _require(laplacian.shape == (n_nodes, n_nodes), "Laplacian node axes differ")
    _require(bool(np.all(np.isfinite(laplacian.data))), "Laplacian contains non-finite values")
    # Graph construction/spectral validation belongs to the existing accepted assets.
    context_bytes = sum(value.nbytes for value in (nodes, ranking, center, scale))
    context_bytes += laplacian.data.nbytes + laplacian.indices.nbytes + laplacian.indptr.nbytes
    _require(context_bytes <= core.MAX_CONTEXT_BYTES, "fixed context exceeds the existing memory limit")

    _require(type(inputs.k) is int and 0 < inputs.k <= n_nodes, "selected budget k differs")
    lam = inputs.chosen_tikhonov_lambda
    _require(type(lam) in {int, float} and math.isfinite(lam) and lam > 0.0, "published lambda must be finite and positive")
    prefix = _array(np, inputs.selected_node_indices, np.int64, 1, "selected node indices")
    selected = _array(np, inputs.selected_model_input_z, np.float64, 2, "selected model input")
    mask = _array(np, inputs.selected_observation_mask, np.bool_, 2, "selected observation mask")
    _require(prefix.shape == (inputs.k,) and np.array_equal(prefix, ranking[: inputs.k]), "selected nodes differ from the frozen prefix")
    _require(selected.shape == mask.shape and selected.shape[1] == inputs.k, "selected arrays must share exact [T,k] shape")
    input_bytes = prefix.nbytes + selected.nbytes + mask.nbytes
    _require(input_bytes <= core.MAX_BUDGET_INPUT_BYTES, "selected input exceeds the existing memory limit")

    operator = laplacian.copy()
    for value in (operator.data, operator.indices, operator.indptr):
        value.setflags(write=False)
    fixed = FrozenTikhonovContext(
        node_ids=_readonly(np, nodes),
        complete_ranking=_readonly(np, ranking),
        laplacian=operator,
        training_center_transformed=_readonly(np, center),
        training_scale_transformed=_readonly(np, scale),
        inverse_transform=context.inverse_transform,
    )
    centered, diagnostics = core._tikhonov_z(
        fixed,
        _readonly(np, selected),
        _readonly(np, mask),
        lam=float(lam),
    )
    return core._inverse_to_original(fixed, centered), diagnostics


__all__ = [
    "FrozenTikhonovContext",
    "FrozenTikhonovInput",
    "FrozenTikhonovError",
    "predict_frozen_tikhonov",
]
