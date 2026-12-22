"""Preparation-only PeMS L1 prediction using an existing sample-LMMSE fit.

Only frozen node/ranking/preprocessing metadata and retained model inputs enter
this interface. The original availability grouping, Cholesky solves, numerical
gates, inverse transformation and diagnostics remain in the existing core.
No fitted state is created, repaired, exported or refitted. The actual accepted
fit remains a separate missing asset until independently bound. Final source,
runtime/model/selection bindings and a retained-only decoder namespace remain
required; the actual launcher must apply the original resource preflight and
process memory protection. This function does not certify an allocation or
provide file access, work-order construction, metrics or execution authority.
"""

from __future__ import annotations

import re
import socket
from dataclasses import dataclass
from typing import Any

from scripts.revision import stage2_pems_l1_frozen_retained_input_20261008 as retained


class FrozenLmmseError(ValueError):
    """The fixed prediction inputs differ from their supported contract."""


@dataclass(frozen=True, slots=True)
class FrozenLmmseContext:
    node_ids: object
    complete_ranking: object
    training_center_transformed: object
    training_scale_transformed: object
    inverse_transform: str


def assert_cpu_compute_context() -> str:
    from scripts.revision.hpc_compute_guard import assert_slurm_compute_context

    node = assert_slurm_compute_context()
    if re.fullmatch(r"node00[1-6]", node) is None or socket.gethostname().split(".", 1)[0] != node:
        raise FrozenLmmseError("sample-LMMSE execution requires matching CPU node001-node006")
    return node


def _numerical_modules() -> tuple[Any, Any, Any]:
    import numpy as np
    from scripts.revision import stage2_train_only_sample_lmmse_validation as core
    from scripts.revision import stage2_sample_lmmse_fitted_state_20261008 as state

    return np, core, state


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise FrozenLmmseError(message)


def _array(np: Any, value: object, dtype: object, ndim: int, label: str) -> Any:
    _require(type(value) is np.ndarray and value.dtype == np.dtype(dtype), f"{label} dtype differs")
    _require(value.ndim == ndim and all(length > 0 for length in value.shape), f"{label} axes differ")
    if value.dtype == np.dtype(np.float64):
        _require(bool(np.all(np.isfinite(value))), f"{label} contains non-finite values")
    return value


def _readonly(np: Any, values: Any) -> Any:
    result = np.array(values, order="C", copy=True)
    result.setflags(write=False)
    return result


def predict_frozen_lmmse(
    context: FrozenLmmseContext,
    fit: Any,
    inputs: retained.RetainedModelInput,
) -> tuple[Any, dict[str, Any]]:
    """Return all-node original-unit prediction and unchanged core diagnostics."""

    assert_cpu_compute_context()
    np, core, state = _numerical_modules()
    _require(type(context) is FrozenLmmseContext and type(inputs) is retained.RetainedModelInput,
             "frozen context/retained input types differ")
    _require(type(fit) is core.ShrinkageCovarianceFit, "an existing immutable sample-LMMSE fit is required")
    _require(context.inverse_transform == "expm1", "PeMS L1 inverse transform must remain expm1")
    nodes = _array(np, context.node_ids, np.int64, 1, "node ids")
    ranking = _array(np, context.complete_ranking, np.int64, 1, "complete ranking")
    center = _array(np, context.training_center_transformed, np.float64, 1, "training center")
    scale = _array(np, context.training_scale_transformed, np.float64, 1, "training scale")
    count = len(nodes)
    _require(count >= 2 and len(np.unique(nodes)) == count, "node axis must be unique")
    _require(ranking.shape == center.shape == scale.shape == nodes.shape, "context node axes differ")
    _require(np.array_equal(np.sort(ranking), np.arange(count, dtype=np.int64)), "ranking must be a complete permutation")
    _require(bool(np.all(scale > 0.0)), "frozen training scale must remain positive")
    fit_count = state._validate_arrays(fit.mean_z, fit.covariance, np)
    state._validate_scalars({name: getattr(fit, name) for name in state.SCALAR_FIELDS}, core)
    _require(fit_count == count, "fit and frozen node axes differ")
    _require(type(inputs.k) is int and 0 < inputs.k <= count, "selected budget k differs")
    prefix = _array(np, inputs.selected_node_indices, np.int64, 1, "selected node indices")
    selected = _array(np, inputs.selected_model_input_z, np.float64, 2, "selected model input")
    mask = _array(np, inputs.selected_observation_mask, np.bool_, 2, "selected observation mask")
    _require(prefix.shape == (inputs.k,) and np.array_equal(prefix, ranking[: inputs.k]), "selected nodes differ from the frozen prefix")
    _require(selected.shape == mask.shape and selected.shape[1] == inputs.k, "retained input must have exact shared [T,k] axes")
    fixed = FrozenLmmseContext(_readonly(np, nodes), _readonly(np, ranking), _readonly(np, center),
                               _readonly(np, scale), context.inverse_transform)
    budget = core.ValidationBudgetInput(inputs.k, _readonly(np, selected), _readonly(np, mask))
    # The supplied fit is already immutable under its existing class contract.
    prediction = core._predict_budget(fixed, fit, budget)
    return prediction.prediction_original, prediction.diagnostics


__all__ = ["FrozenLmmseContext", "FrozenLmmseError", "predict_frozen_lmmse"]
