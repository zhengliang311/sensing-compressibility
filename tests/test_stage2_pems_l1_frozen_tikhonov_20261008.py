from __future__ import annotations

import ast
import inspect
from dataclasses import fields, replace
from types import SimpleNamespace

import numpy as np
import pytest
import scipy.sparse as sp

from scripts.revision import hpc_compute_guard
from scripts.revision import stage2_pems_l1_frozen_tikhonov_20261008 as api


def case():
    context = api.FrozenTikhonovContext(
        node_ids=np.array([101, 103, 107], dtype=np.int64),
        complete_ranking=np.array([2, 0, 1], dtype=np.int64),
        laplacian=sp.csr_matrix(np.eye(3, dtype=np.float64)),
        training_center_transformed=np.array([0.1, 0.2, 0.3], dtype=np.float64),
        training_scale_transformed=np.array([1.0, 2.0, 3.0], dtype=np.float64),
        inverse_transform="expm1",
    )
    inputs = api.FrozenTikhonovInput(
        k=2,
        selected_node_indices=np.array([2, 0], dtype=np.int64),
        selected_model_input_z=np.array([[0.5, 0.25], [0.75, 1.0]], dtype=np.float64),
        selected_observation_mask=np.array([[True, False], [False, False]], dtype=np.bool_),
        chosen_tikhonov_lambda=0.01,
    )
    return context, inputs


@pytest.fixture
def mocked_core(monkeypatch):
    calls = []
    diagnostics = {"lambda": 0.01, "empty_availability_observation_count": 1}

    def solve(context, selected, mask, *, lam):
        calls.append(("solve", context, selected, mask, lam))
        return np.zeros((len(selected), len(context.node_ids)), dtype=np.float64), diagnostics

    def inverse(context, centered):
        calls.append(("inverse", context, centered))
        return np.expm1(centered + context.training_center_transformed[None, :])

    def forbidden(*args, **kwargs):
        pytest.fail("tuning, context refit and validation execution are forbidden")

    core = SimpleNamespace(
        MAX_CONTEXT_BYTES=16 * 1024**3,
        MAX_BUDGET_INPUT_BYTES=4 * 1024**3,
        _tikhonov_z=solve,
        _inverse_to_original=inverse,
        _select_tikhonov_lambda=forbidden,
        build_context=forbidden,
        run_budget=forbidden,
    )
    monkeypatch.setattr(api, "assert_cpu_compute_context", lambda: "node004")
    monkeypatch.setattr(api, "_numerical_modules", lambda: (np, sp, core))
    return core, calls, diagnostics


def test_module_and_records_do_not_import_or_read_numerical_inputs():
    tree = ast.parse(inspect.getsource(api))
    top_imports = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
    assert all("numpy" not in ast.unparse(node) and "scipy" not in ast.unparse(node) for node in top_imports)
    sentinel = object()
    record = api.FrozenTikhonovContext(sentinel, sentinel, sentinel, sentinel, sentinel, "expm1")
    assert record.node_ids is sentinel
    assert "__post_init__" not in api.FrozenTikhonovContext.__dict__


def test_guard_failure_precedes_import_and_array_access(monkeypatch):
    events = []

    def guard():
        events.append("guard")
        raise RuntimeError("outside Slurm")

    def load():
        pytest.fail("numerical imports preceded the guard")

    monkeypatch.setattr(api, "assert_cpu_compute_context", guard)
    monkeypatch.setattr(api, "_numerical_modules", load)
    with pytest.raises(RuntimeError, match="outside Slurm"):
        api.predict_frozen_tikhonov(object(), object())
    assert events == ["guard"]


@pytest.mark.parametrize("node,host", [("node007", "node007"), ("node004", "login"), ("node001,node002", "node001")])
def test_cpu_restriction_precedes_numerical_import(monkeypatch, node, host):
    monkeypatch.setattr(hpc_compute_guard, "assert_slurm_compute_context", lambda: node)
    monkeypatch.setattr(api.socket, "gethostname", lambda: host)
    monkeypatch.setattr(api, "_numerical_modules", lambda: pytest.fail("forbidden node imported numerics"))
    with pytest.raises(api.FrozenTikhonovError, match="matching CPU"):
        api.predict_frozen_tikhonov(object(), object())


def test_approved_cpu_guard(monkeypatch):
    monkeypatch.setattr(hpc_compute_guard, "assert_slurm_compute_context", lambda: "node006")
    monkeypatch.setattr(api.socket, "gethostname", lambda: "node006.cluster")
    assert api.assert_cpu_compute_context() == "node006"


def test_original_helper_mapping_no_tuning_or_refit(mocked_core):
    _, calls, diagnostics = mocked_core
    context, inputs = case()
    prediction, returned = api.predict_frozen_tikhonov(context, inputs)
    assert returned is diagnostics
    assert [call[0] for call in calls] == ["solve", "inverse"]
    _, fixed, selected, mask, lam = calls[0]
    assert lam == inputs.chosen_tikhonov_lambda
    assert fixed.inverse_transform == "expm1"
    for name in ("node_ids", "complete_ranking", "training_center_transformed", "training_scale_transformed"):
        assert np.array_equal(getattr(fixed, name), getattr(context, name))
        assert not getattr(fixed, name).flags.writeable
    assert np.array_equal(fixed.complete_ranking[: inputs.k], inputs.selected_node_indices)
    assert np.array_equal(selected, inputs.selected_model_input_z) and not selected.flags.writeable
    assert np.array_equal(mask, inputs.selected_observation_mask) and not mask.flags.writeable
    assert np.array_equal(fixed.laplacian.toarray(), context.laplacian.toarray())
    assert not fixed.laplacian.data.flags.writeable
    assert calls[1][1] is fixed
    assert np.array_equal(prediction, np.expm1(np.broadcast_to(context.training_center_transformed, (2, 3))))


@pytest.mark.parametrize("field,value", [
    ("node_ids", np.array([101, 101, 107], dtype=np.int64)),
    ("complete_ranking", np.array([2, 2, 1], dtype=np.int64)),
    ("training_center_transformed", np.array([0.1, 0.2], dtype=np.float64)),
    ("training_scale_transformed", np.array([1.0, 0.0, 3.0], dtype=np.float64)),
    ("training_scale_transformed", np.array([1.0, np.nan, 3.0], dtype=np.float64)),
    ("laplacian", sp.csr_matrix(np.eye(2, dtype=np.float64))),
    ("laplacian", sp.csr_matrix(np.eye(3, dtype=np.float32))),
    ("inverse_transform", "identity"),
])
def test_malformed_existing_assets_hold_before_solve(mocked_core, field, value):
    _, calls, _ = mocked_core
    context, inputs = case()
    with pytest.raises(api.FrozenTikhonovError):
        api.predict_frozen_tikhonov(replace(context, **{field: value}), inputs)
    assert calls == []


@pytest.mark.parametrize("field,value", [
    ("k", True),
    ("k", 4),
    ("chosen_tikhonov_lambda", 0.0),
    ("chosen_tikhonov_lambda", float("nan")),
    ("selected_node_indices", np.array([0, 2], dtype=np.int64)),
    ("selected_model_input_z", np.zeros((2, 2), dtype=np.float32)),
    ("selected_model_input_z", np.array([[np.nan, 0.0], [0.0, 0.0]], dtype=np.float64)),
    ("selected_observation_mask", np.ones((1, 2), dtype=np.bool_)),
    ("selected_observation_mask", np.ones((2, 2), dtype=np.int64)),
])
def test_malformed_retained_inputs_hold_before_solve(mocked_core, field, value):
    _, calls, _ = mocked_core
    context, inputs = case()
    with pytest.raises(api.FrozenTikhonovError):
        api.predict_frozen_tikhonov(context, replace(inputs, **{field: value}))
    assert calls == []


def test_existing_input_memory_limit_precedes_copy_and_solve(mocked_core):
    core, calls, _ = mocked_core
    context, inputs = case()
    core.MAX_BUDGET_INPUT_BYTES = 1
    with pytest.raises(api.FrozenTikhonovError, match="existing memory limit"):
        api.predict_frozen_tikhonov(context, inputs)
    assert calls == []


def test_no_target_or_training_refit_interface():
    assert {field.name for field in fields(api.FrozenTikhonovInput)} == {
        "k", "selected_node_indices", "selected_model_input_z", "selected_observation_mask", "chosen_tikhonov_lambda"
    }
    assert {field.name for field in fields(api.FrozenTikhonovContext)} == {
        "node_ids", "complete_ranking", "laplacian", "training_center_transformed", "training_scale_transformed", "inverse_transform"
    }
    context, _ = case()
    with pytest.raises(TypeError):
        api.FrozenTikhonovInput(k=2, selected_node_indices=context.complete_ranking[:2],
            selected_model_input_z=np.zeros((2, 2)), selected_observation_mask=np.ones((2, 2), dtype=np.bool_),
            chosen_tikhonov_lambda=0.01, future_truth=np.zeros((2, 3)))
