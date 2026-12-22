from __future__ import annotations

import ast
import inspect
from dataclasses import fields, replace

import numpy as np
import pytest

from scripts.revision import hpc_compute_guard
from scripts.revision import stage2_pems_l1_frozen_retained_input_20261008 as api


def case():
    nodes = np.arange(1000, 1935, dtype=np.int64)
    ranking = np.arange(934, -1, -1, dtype=np.int64)
    impute = np.full(935, np.log1p(5.0), dtype=np.float64)
    center = np.full(935, 2.0, dtype=np.float64)
    scale = np.full(935, 2.0, dtype=np.float64)
    impute[933] = np.log1p(3.0)
    center[933], scale[933] = 1.5, 0.5
    frozen = api.FrozenPreprocessing(nodes, ranking, impute, center, scale)
    inputs = api.RetainedFlowInput(
        2, np.array([934, 933], dtype=np.int64),
        np.array([[0.0, np.nan], [9.0, 3.0]], dtype=np.float64),
        np.array([[True, False], [True, True]], dtype=np.bool_),
    )
    return frozen, inputs


@pytest.fixture
def numerical_context(monkeypatch):
    monkeypatch.setattr(api, "assert_compute_context", lambda: "node004")
    monkeypatch.setattr(api, "_load_numpy", lambda: np)


def test_fixed_original_formula_nonzero_center_scale_and_negative_z(numerical_context):
    frozen, inputs = case()
    output = api.transform_retained_flow(frozen, inputs)
    expected = (np.array([[0.0, np.log1p(3.0)], [np.log1p(9.0), np.log1p(3.0)]])
                - frozen.train_center_log1p[inputs.selected_node_indices]) / frozen.train_scale_log1p[inputs.selected_node_indices]
    assert np.array_equal(output.selected_model_input_z, expected)
    assert output.selected_model_input_z[0, 0] == -1.0
    assert np.array_equal(output.selected_observation_mask, inputs.selected_observation_mask)
    assert not output.selected_observation_mask[0, 1]
    assert output.k == 2


def test_readonly_contiguous_outputs_do_not_mutate_inputs(numerical_context):
    frozen, inputs = case()
    before = [getattr(frozen, field.name).copy() for field in fields(frozen)]
    raw_before, mask_before, prefix_before = inputs.selected_flow.copy(), inputs.selected_observation_mask.copy(), inputs.selected_node_indices.copy()
    output = api.transform_retained_flow(frozen, inputs)
    for values in (output.selected_node_indices, output.selected_model_input_z, output.selected_observation_mask):
        assert values.flags.c_contiguous and not values.flags.writeable
    assert not np.shares_memory(output.selected_node_indices, inputs.selected_node_indices)
    assert not np.shares_memory(output.selected_observation_mask, inputs.selected_observation_mask)
    for field, previous in zip(fields(frozen), before):
        assert np.array_equal(getattr(frozen, field.name), previous)
    assert np.array_equal(inputs.selected_flow, raw_before, equal_nan=True)
    assert np.array_equal(inputs.selected_observation_mask, mask_before)
    assert np.array_equal(inputs.selected_node_indices, prefix_before)


def test_guard_denial_precedes_import_and_any_array_touch(monkeypatch):
    monkeypatch.setattr(api, "assert_compute_context", lambda: (_ for _ in ()).throw(RuntimeError("outside Slurm")))
    monkeypatch.setattr(api, "_load_numpy", lambda: pytest.fail("numerical import before guard"))
    with pytest.raises(RuntimeError, match="outside Slurm"):
        api.transform_retained_flow(object(), object())


@pytest.mark.parametrize("node", ["node001", "node007"])
def test_identical_api_on_approved_cpu_and_gpu(monkeypatch, node):
    monkeypatch.setattr(hpc_compute_guard, "assert_slurm_compute_context", lambda: node)
    monkeypatch.setattr(api.socket, "gethostname", lambda: f"{node}.cluster")
    output = api.transform_retained_flow(*case())
    assert output.selected_model_input_z.shape == (2, 2)


@pytest.mark.parametrize("node,host", [("node008", "node008"), ("node004", "login"), ("node001,node007", "node001")])
def test_wrong_node_or_host_holds_before_import(monkeypatch, node, host):
    monkeypatch.setattr(hpc_compute_guard, "assert_slurm_compute_context", lambda: node)
    monkeypatch.setattr(api.socket, "gethostname", lambda: host)
    monkeypatch.setattr(api, "_load_numpy", lambda: pytest.fail("forbidden node imported NumPy"))
    with pytest.raises(api.FrozenRetainedInputError, match="matching Slurm"):
        api.transform_retained_flow(object(), object())


@pytest.mark.parametrize("mutation", ["present_nan", "present_negative", "absent_finite", "flow_dtype", "mask_dtype", "shape", "prefix_order", "prefix_dtype"])
def test_retained_observation_and_coordinate_mismatches_hold(numerical_context, mutation):
    frozen, inputs = case()
    if mutation == "present_nan": inputs.selected_flow[0, 0] = np.nan
    elif mutation == "present_negative": inputs.selected_flow[0, 0] = -1.0
    elif mutation == "absent_finite": inputs.selected_flow[0, 1] = 0.0
    elif mutation == "flow_dtype": inputs = replace(inputs, selected_flow=inputs.selected_flow.astype(np.float32))
    elif mutation == "mask_dtype": inputs = replace(inputs, selected_observation_mask=inputs.selected_observation_mask.astype(np.int64))
    elif mutation == "shape": inputs = replace(inputs, selected_flow=inputs.selected_flow[:1])
    elif mutation == "prefix_order": inputs = replace(inputs, selected_node_indices=inputs.selected_node_indices[::-1].copy())
    else: inputs = replace(inputs, selected_node_indices=inputs.selected_node_indices.astype(np.int32))
    with pytest.raises(api.FrozenRetainedInputError):
        api.transform_retained_flow(frozen, inputs)


@pytest.mark.parametrize("mutation", ["impute_nan", "center_inf", "scale_zero", "stats_dtype", "stats_shape", "node_duplicate", "ranking_duplicate"])
def test_frozen_statistics_and_node_axis_mismatches_hold(numerical_context, mutation):
    frozen, inputs = case()
    if mutation == "impute_nan": frozen.train_impute_log1p[1] = np.nan
    elif mutation == "center_inf": frozen.train_center_log1p[1] = np.inf
    elif mutation == "scale_zero": frozen.train_scale_log1p[1] = 0.0
    elif mutation == "stats_dtype": frozen = replace(frozen, train_impute_log1p=frozen.train_impute_log1p.astype(np.float32))
    elif mutation == "stats_shape": frozen = replace(frozen, train_scale_log1p=frozen.train_scale_log1p[:934])
    elif mutation == "node_duplicate": frozen.node_ids[1] = frozen.node_ids[0]
    else: frozen.complete_ranking[1] = frozen.complete_ranking[0]
    with pytest.raises(api.FrozenRetainedInputError):
        api.transform_retained_flow(frozen, inputs)


def test_no_targets_timestamps_fit_or_numerical_import_at_module_level():
    assert {field.name for field in fields(api.RetainedFlowInput)} == {
        "k", "selected_node_indices", "selected_flow", "selected_observation_mask"
    }
    tree = ast.parse(inspect.getsource(api))
    imports = [ast.unparse(node) for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
    assert not any(token in text for text in imports for token in ("numpy", "pandas", "materializer", "torch"))
    sentinel = object()
    inputs = api.RetainedFlowInput(2, sentinel, sentinel, sentinel)
    assert inputs.selected_flow is sentinel
    assert set(inspect.signature(api.transform_retained_flow).parameters) == {"preprocessing", "inputs"}
