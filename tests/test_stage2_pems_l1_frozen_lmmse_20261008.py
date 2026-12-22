"""New frozen-LMMSE mapping tests; numerical producer/fit are not executed."""

from dataclasses import dataclass, replace
from types import SimpleNamespace

import numpy as np
import pytest

from scripts.revision import hpc_compute_guard
from scripts.revision import stage2_sample_lmmse_fitted_state_20261008 as state
from scripts.revision import stage2_pems_l1_frozen_lmmse_20261008 as frozen


@dataclass(frozen=True)
class Fit:
    mean_z: object
    covariance: object
    shrinkage_alpha: float = 0.5
    spherical_variance: float = 1.0
    dimensionless_delta: float = 0.1
    dimensionless_beta: float = 0.05
    covariance_rcond_lower_bound: float = 0.25


@dataclass(frozen=True)
class Budget:
    k: int
    selected_model_input_z: object
    selected_observation_mask: object


def case():
    context = frozen.FrozenLmmseContext(
        np.array([10, 20, 30], dtype=np.int64), np.array([2, 0, 1], dtype=np.int64),
        np.array([1.0, 2.0, 3.0], dtype=np.float64), np.array([0.5, 1.0, 2.0], dtype=np.float64), "expm1",
    )
    mean, covariance = np.array([0.1, 0.2, 0.3], dtype=np.float64), np.eye(3, dtype=np.float64)
    mean.setflags(write=False)
    covariance.setflags(write=False)
    fit = Fit(mean, covariance)
    inputs = frozen.retained.RetainedModelInput(2, np.array([2, 0], dtype=np.int64),
        np.array([[-1.0, 0.2], [0.3, 0.4]], dtype=np.float64), np.array([[True, False], [False, True]], dtype=np.bool_))
    return context, fit, inputs


@pytest.fixture
def mapping(monkeypatch):
    events, calls, validation_calls = [], [], []
    prediction = np.array([[7.0, -0.5, 9.0], [2.0, 3.0, 4.0]], dtype=np.float64)
    prediction.setflags(write=False)
    diagnostics = {"retained_truth_substitution_performed": False, "maximum_normalized_backward_error": 0.0}

    def predict(context, fit, budget):
        calls.append((context, fit, budget))
        return SimpleNamespace(prediction_original=prediction, diagnostics=diagnostics)

    core = SimpleNamespace(ShrinkageCovarianceFit=Fit, ValidationBudgetInput=Budget, _predict_budget=predict,
                           COVARIANCE_RCOND_LOWER_BOUND_MIN=1.0e-10)
    original_arrays, original_scalars = state._validate_arrays, state._validate_scalars

    def arrays(mean, covariance, np_module):
        validation_calls.append(("arrays", mean, covariance))
        return original_arrays(mean, covariance, np_module)

    def scalars(values, core_module):
        validation_calls.append(("scalars", values))
        original_scalars(values, core_module)

    validator = SimpleNamespace(_validate_arrays=arrays, _validate_scalars=scalars, SCALAR_FIELDS=state.SCALAR_FIELDS)
    monkeypatch.setattr(frozen, "assert_cpu_compute_context", lambda: events.append("guard") or "node004")
    monkeypatch.setattr(frozen, "_numerical_modules", lambda: events.append("modules") or (np, core, validator))
    return SimpleNamespace(events=events, calls=calls, validation_calls=validation_calls, core=core,
                           output=prediction, diagnostics=diagnostics)


def test_exact_single_core_mapping_same_fit_and_original_prediction(mapping):
    context, fit, inputs = case()
    output, diagnostics = frozen.predict_frozen_lmmse(context, fit, inputs)
    assert mapping.events == ["guard", "modules"] and len(mapping.calls) == 1
    fixed, existing_fit, budget = mapping.calls[0]
    assert existing_fit is fit and type(budget) is Budget
    assert output is mapping.output and diagnostics is mapping.diagnostics
    assert output.shape == (2, 3) and output[0, 1] < 0.0
    assert diagnostics["retained_truth_substitution_performed"] is False
    np.testing.assert_array_equal(fixed.complete_ranking, context.complete_ranking)
    np.testing.assert_array_equal(fixed.training_center_transformed, context.training_center_transformed)
    np.testing.assert_array_equal(fixed.training_scale_transformed, context.training_scale_transformed)
    assert fixed.inverse_transform == "expm1" and budget.k == inputs.k
    np.testing.assert_array_equal(budget.selected_model_input_z, inputs.selected_model_input_z)
    np.testing.assert_array_equal(budget.selected_observation_mask, inputs.selected_observation_mask)
    assert mapping.validation_calls[0][1] is fit.mean_z and mapping.validation_calls[0][2] is fit.covariance
    assert mapping.validation_calls[1][1] == {name: getattr(fit, name) for name in state.SCALAR_FIELDS}


def test_context_and_retained_copies_are_immutable_without_input_mutation(mapping):
    context, fit, inputs = case()
    original_selected = inputs.selected_model_input_z.copy()
    frozen.predict_frozen_lmmse(context, fit, inputs)
    fixed, _, budget = mapping.calls[0]
    pairs = [(fixed.node_ids, context.node_ids), (fixed.complete_ranking, context.complete_ranking),
             (fixed.training_center_transformed, context.training_center_transformed),
             (fixed.training_scale_transformed, context.training_scale_transformed),
             (budget.selected_model_input_z, inputs.selected_model_input_z),
             (budget.selected_observation_mask, inputs.selected_observation_mask)]
    for copied, original in pairs:
        assert copied.flags.c_contiguous and not copied.flags.writeable
        assert not np.shares_memory(copied, original)
    np.testing.assert_array_equal(inputs.selected_model_input_z, original_selected)
    assert not fit.mean_z.flags.writeable and not fit.covariance.flags.writeable


def test_guard_denial_precedes_modules_and_any_array_access(monkeypatch):
    def denied():
        raise RuntimeError("not CPU allocation")

    monkeypatch.setattr(frozen, "assert_cpu_compute_context", denied)
    monkeypatch.setattr(frozen, "_numerical_modules", lambda: pytest.fail("numerics loaded before guard"))
    with pytest.raises(RuntimeError, match="CPU allocation"):
        frozen.predict_frozen_lmmse(object(), object(), object())


@pytest.mark.parametrize("fault", ["correct", "gpu", "hostname"])
def test_matching_cpu_node_restriction(monkeypatch, fault):
    monkeypatch.setattr(hpc_compute_guard, "assert_slurm_compute_context", lambda: "node007" if fault == "gpu" else "node004")
    monkeypatch.setattr(frozen.socket, "gethostname", lambda: "node005" if fault == "hostname" else "node004.cluster")
    if fault == "correct":
        assert frozen.assert_cpu_compute_context() == "node004"
    else:
        with pytest.raises(frozen.FrozenLmmseError):
            frozen.assert_cpu_compute_context()


@pytest.mark.parametrize("fault", ["missing_fit", "fit_axis", "fit_scalar", "inverse", "duplicate_nodes", "ranking", "zero_scale", "center_nonfinite", "prefix", "k_bool", "selected_dtype", "selected_nonfinite", "mask_dtype", "mask_shape", "empty_time"])
def test_malformed_fixed_inputs_hold_before_core_prediction(mapping, fault):
    context, fit, inputs = case()
    if fault == "missing_fit":
        fit = None
    elif fault == "fit_axis":
        fit = Fit(np.zeros(2, dtype=np.float64), np.eye(2, dtype=np.float64))
    elif fault == "fit_scalar":
        fit = replace(fit, covariance_rcond_lower_bound=0.0)
    elif fault == "inverse":
        context = replace(context, inverse_transform="identity")
    elif fault == "duplicate_nodes":
        context = replace(context, node_ids=np.array([10, 10, 30], dtype=np.int64))
    elif fault == "ranking":
        context = replace(context, complete_ranking=np.array([2, 0, 0], dtype=np.int64))
    elif fault == "zero_scale":
        context = replace(context, training_scale_transformed=np.array([1.0, 0.0, 2.0]))
    elif fault == "center_nonfinite":
        context = replace(context, training_center_transformed=np.array([1.0, np.nan, 3.0]))
    elif fault == "prefix":
        inputs = replace(inputs, selected_node_indices=np.array([0, 2], dtype=np.int64))
    elif fault == "k_bool":
        inputs = replace(inputs, k=True)
    elif fault == "selected_dtype":
        inputs = replace(inputs, selected_model_input_z=inputs.selected_model_input_z.astype(np.float32))
    elif fault == "selected_nonfinite":
        inputs = replace(inputs, selected_model_input_z=np.array([[np.inf, 0.2], [0.3, 0.4]]))
    elif fault == "mask_dtype":
        inputs = replace(inputs, selected_observation_mask=inputs.selected_observation_mask.astype(np.int64))
    elif fault == "mask_shape":
        inputs = replace(inputs, selected_observation_mask=np.ones((1, 2), dtype=np.bool_))
    else:
        inputs = replace(inputs, selected_model_input_z=np.empty((0, 2)), selected_observation_mask=np.empty((0, 2), dtype=np.bool_))
    with pytest.raises((frozen.FrozenLmmseError, state.FittedStateError)):
        frozen.predict_frozen_lmmse(context, fit, inputs)
    assert not mapping.calls


def test_original_numerical_gate_failure_propagates_once(mapping):
    context, fit, inputs = case()
    calls = []

    def failed(*args):
        calls.append(args)
        raise RuntimeError("unchanged Cholesky/error gate")

    mapping.core._predict_budget = failed
    with pytest.raises(RuntimeError, match="unchanged Cholesky/error gate"):
        frozen.predict_frozen_lmmse(context, fit, inputs)
    assert len(calls) == 1 and calls[0][1] is fit


def test_records_have_no_training_target_or_work_order_constructor():
    value = object()
    context = frozen.FrozenLmmseContext(value, value, value, value, "expm1")
    assert context.node_ids is value and context.training_center_transformed is value
    assert set(context.__dataclass_fields__) == {"node_ids", "complete_ranking", "training_center_transformed", "training_scale_transformed", "inverse_transform"}
