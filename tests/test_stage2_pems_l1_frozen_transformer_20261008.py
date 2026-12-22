from __future__ import annotations

import ast
import inspect
from contextlib import nullcontext
from dataclasses import fields, make_dataclass, replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import scipy.sparse as sp

from scripts.revision import hpc_compute_guard
from scripts.revision import stage2_pems_l1_frozen_transformer_20261008 as api

SETTING_NAMES = (
    "history_steps", "train_stride", "d_model", "n_heads", "n_layers", "dim_feedforward",
    "dropout", "batch_size", "max_epochs", "early_stopping_patience", "learning_rate",
    "weight_decay", "gradient_clip_norm", "artificial_mask_fraction", "spectral_dim",
)
SETTINGS = dict(zip(SETTING_NAMES, (3, 1, 8, 2, 1, 16, 0.1, 2, 10, 2, 0.001, 0.0001, 1.0, 0.2, 2)))


class Tensor:
    def __init__(self, value):
        self.value = value

    def __getitem__(self, index):
        return Tensor(self.value[index])

    def detach(self):
        return self

    def cpu(self):
        return self

    def numpy(self):
        return self.value


def case(decoder="train_only_graph_support"):
    assets = api.FrozenTransformerAssets(
        np.array([101, 103, 107], dtype=np.int64), np.array([2, 0, 1], dtype=np.int64),
        np.array([0.1, 0.2, 0.3], dtype=np.float64), np.array([1.0, 2.0, 3.0], dtype=np.float64),
        np.empty((3, 0), dtype=np.float32) if decoder == "true_none" else np.ones((3, 2), dtype=np.float32),
        sp.csr_matrix(np.eye(3, dtype=np.float32)) if decoder == "train_only_graph_support" else None,
        "a" * 64 if decoder == "train_only_graph_support" else None, 10, dict(SETTINGS), decoder,
    )
    inputs = api.FrozenTransformerInput(
        2, np.array([2, 0], dtype=np.int64),
        np.array([[1.0, 9.0], [2.0, 3.0], [4.0, 8.0]], dtype=np.float64),
        np.array([[True, False], [True, True], [False, True]], dtype=np.bool_),
        np.array([100, 110, 140], dtype=np.int64),
    )
    return assets, inputs, {seed: f"seed{seed}".encode() for seed in range(5)}


@pytest.fixture
def mocked_runtime(monkeypatch):
    calls = []
    worker = SimpleNamespace(
        PEMS_L1_NODE_COUNT=3, DECODER_IDS=("true_none", "spectral_only", "train_only_graph_support"),
        TrainingSettings=make_dataclass("Settings", [(name, object) for name in SETTING_NAMES]),
        PreparedStructure=make_dataclass("Structure", [(name, object) for name in (
            "time_features_train", "time_features_validation", "train_windows", "validation_windows",
            "spectral_node_features", "graph_support", "graph_operator_sha256")]),
    )
    # Only unchanged pure input helpers are evaluated on tiny synthetic arrays.
    source = Path(__file__).resolve().parents[1] / "scripts/revision/stage2_train_only_transformer_file_worker.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    names = {"frozen_time_features", "causal_window_indices", "deployment_mask_from_prefix", "_window_batch"}
    helper_tree = ast.Module(body=[node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names], type_ignores=[])
    namespace = {"np": np, "TransformerWorkerError": api.FrozenTransformerError}
    exec(compile(helper_tree, str(source), "exec"), namespace)
    for name in names:
        setattr(worker, name, namespace[name])

    class Model:
        def __init__(self, seed):
            self.seed = seed

        def eval(self):
            calls.append(("eval", self.seed))

        def __call__(self, values, mask, deployment, times, spectral, graph):
            calls.append(("batch", self.seed, values.value.copy(), mask.value.copy(), deployment.value.copy(), times.value.copy()))
            assert spectral == "restored_spectral" and graph == "restored_graph"
            return Tensor(np.full(values.value.shape, (self.seed + 1) / 10.0, dtype=np.float32))

    def restore(body, **kwargs):
        calls.append(("restore", body, kwargs))
        return Model(kwargs["model_seed"]), "restored_spectral", "restored_graph"

    def inverse(normalized, *, center, scale):
        calls.append(("inverse", normalized.copy(), center, scale))
        return np.maximum(np.expm1(normalized.astype(np.float64) * scale + center), 0.0)

    def forbidden(*args, **kwargs):
        pytest.fail("training/probe/validation audit/loader is forbidden")

    worker.configure_determinism = lambda seed: calls.append(("determinism", seed))
    worker._restore_checkpoint_model = restore
    worker._inverse_original = inverse
    for name in ("train_budget", "cuda_feasibility_probe", "_predict_validation", "_restoration_diagnostics", "prepare_structure"):
        setattr(worker, name, forbidden)
    torch = SimpleNamespace(
        cuda=SimpleNamespace(is_available=lambda: True, device_count=lambda: 1),
        device=lambda name: name, no_grad=nullcontext, float32="float32", bool="bool",
        as_tensor=lambda value, **kwargs: Tensor(np.asarray(value)),
    )
    monkeypatch.setattr(api, "assert_gpu_compute_context", lambda: "node007")
    monkeypatch.setattr(api, "_numerical_modules", lambda: (np, sp, torch, worker))
    return torch, worker, calls


def test_import_and_record_construction_are_numerical_free():
    tree = ast.parse(inspect.getsource(api))
    imports = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
    assert all(not any(name in ast.unparse(node) for name in ("numpy", "scipy", "torch", "transformer_file_worker")) for node in imports)
    sentinel = object()
    inputs = api.FrozenTransformerInput(2, sentinel, sentinel, sentinel, sentinel)
    assert inputs.selected_model_input_z is sentinel


def test_guard_failure_precedes_numerics_and_array_access(monkeypatch):
    monkeypatch.setattr(api, "assert_gpu_compute_context", lambda: (_ for _ in ()).throw(RuntimeError("outside Slurm")))
    monkeypatch.setattr(api, "_numerical_modules", lambda: pytest.fail("import before guard"))
    with pytest.raises(RuntimeError, match="outside Slurm"):
        api.predict_frozen_transformer(object(), object(), object())


@pytest.mark.parametrize("node,host", [("node004", "node004"), ("node007", "login"), ("node006,node007", "node007")])
def test_only_matching_gpu_node_before_import(monkeypatch, node, host):
    monkeypatch.setattr(hpc_compute_guard, "assert_slurm_compute_context", lambda: node)
    monkeypatch.setattr(api.socket, "gethostname", lambda: host)
    monkeypatch.setattr(api, "_numerical_modules", lambda: pytest.fail("forbidden node imported numerics"))
    with pytest.raises(api.FrozenTransformerError, match="matching Slurm node007"):
        api.predict_frozen_transformer(object(), object(), object())


@pytest.mark.parametrize("count,available", [(0, False), (2, True)])
def test_exactly_one_visible_device_without_restore(mocked_runtime, count, available):
    torch, _, calls = mocked_runtime
    torch.cuda.is_available = lambda: available
    torch.cuda.device_count = lambda: count
    with pytest.raises(api.FrozenTransformerError, match="exactly one"):
        api.predict_frozen_transformer(*case())
    assert calls == []


@pytest.mark.parametrize("decoder", ["true_none", "spectral_only", "train_only_graph_support"])
def test_restore_five_exact_seeds_arm_settings_and_inverse_mapping(mocked_runtime, decoder):
    _, _, calls = mocked_runtime
    assets, inputs, checkpoints = case(decoder)
    output = api.predict_frozen_transformer(assets, inputs, checkpoints)
    assert list(output) == list(range(5))
    assert [call[1] for call in calls if call[0] == "determinism"] == list(range(5))
    restores = [call for call in calls if call[0] == "restore"]
    assert len(restores) == 5
    for seed, (_, body, arguments) in enumerate(restores):
        assert body == checkpoints[seed] and arguments["model_seed"] == seed
        assert arguments["decoder_id"] == decoder and arguments["k"] == inputs.k
        assert arguments["device"] == "cuda:0"
        assert {field.name: getattr(arguments["settings"], field.name) for field in fields(arguments["settings"])} == SETTINGS
        structure = arguments["structure"]
        assert structure.time_features_train.shape == (0, 4)
        assert structure.train_windows.shape == (0, SETTINGS["history_steps"])
        assert structure.spectral_node_features is assets.spectral_node_features
        assert structure.graph_support is assets.graph_support
        assert structure.graph_operator_sha256 == assets.graph_operator_sha256
        assert np.array_equal(structure.validation_windows, [[-1, -1, 0], [-1, 0, 1], [-1, -1, 2]])
        expected_z = np.full((3, 3), (seed + 1) / 10.0, dtype=np.float32)
        assert np.array_equal(output[seed], np.maximum(np.expm1(expected_z.astype(np.float64) * assets.training_scale_transformed + assets.training_center_transformed), 0.0))
    assert not np.array_equal(output[0], output[4])


def test_causal_partition_padding_gaps_and_retained_missing_masks(mocked_runtime):
    _, _, calls = mocked_runtime
    api.predict_frozen_transformer(*case())
    first = next(call for call in calls if call[0] == "batch")
    _, _, values, mask, deployment, times = first
    assert np.array_equal(deployment, [True, False, True])
    assert not mask[:, :, 1].any() and not values[:, :, 1].any()
    assert not mask[0, :2].any() and not values[0, :2].any() and not times[0, :2].any()
    assert values[0, -1, 0] == 0 and not mask[0, -1, 0]
    assert values[0, -1, 2] == 1 and mask[0, -1, 2]
    last = [call for call in calls if call[0] == "batch"][1]
    assert not last[2][0, :2].any() and not last[3][0, :2].any()
    assert not last[3][0, -1, 2] and last[2][0, -1, 2] == 0


@pytest.mark.parametrize("field,value", [
    ("node_ids", np.array([101, 101, 107], dtype=np.int64)),
    ("complete_ranking", np.array([2, 2, 1], dtype=np.int64)),
    ("training_center_transformed", np.array([0.1, 0.2], dtype=np.float64)),
    ("training_scale_transformed", np.array([1.0, 0.0, 3.0], dtype=np.float64)),
    ("training_scale_transformed", np.array([1.0, np.nan, 3.0], dtype=np.float64)),
    ("spectral_node_features", np.ones((3, 2), dtype=np.float64)),
    ("graph_support", sp.csr_matrix(np.eye(3, dtype=np.float64))),
    ("graph_operator_sha256", None),
    ("nominal_step_us", 0),
])
def test_malformed_frozen_assets_hold(mocked_runtime, field, value):
    _, _, calls = mocked_runtime
    assets, inputs, checkpoints = case()
    with pytest.raises(api.FrozenTransformerError):
        api.predict_frozen_transformer(replace(assets, **{field: value}), inputs, checkpoints)
    assert calls == []


@pytest.mark.parametrize("field,value", [
    ("k", True),
    ("selected_node_indices", np.array([0, 2], dtype=np.int64)),
    ("selected_model_input_z", np.ones((3, 2), dtype=np.float32)),
    ("selected_model_input_z", np.full((3, 2), np.nan, dtype=np.float64)),
    ("selected_observation_mask", np.ones((3, 2), dtype=np.int64)),
    ("selected_observation_mask", np.ones((2, 2), dtype=np.bool_)),
    ("timestamps_us", np.array([100, 100, 140], dtype=np.int64)),
])
def test_malformed_retained_partition_holds(mocked_runtime, field, value):
    _, _, calls = mocked_runtime
    assets, inputs, checkpoints = case()
    with pytest.raises(api.FrozenTransformerError):
        api.predict_frozen_transformer(assets, replace(inputs, **{field: value}), checkpoints)
    assert calls == []


@pytest.mark.parametrize("mutation", ["settings_missing", "settings_extra", "seed_missing", "seed_extra", "empty_checkpoint", "bool_seed"])
def test_complete_settings_and_checkpoint_seed_set_hold(mocked_runtime, mutation):
    _, _, calls = mocked_runtime
    assets, inputs, checkpoints = case()
    if mutation == "settings_missing":
        assets.settings.pop("batch_size")
    elif mutation == "settings_extra":
        assets.settings["validation_target"] = 0
    elif mutation == "seed_missing":
        checkpoints.pop(4)
    elif mutation == "seed_extra":
        checkpoints[5] = b"extra"
    elif mutation == "empty_checkpoint":
        checkpoints[3] = b""
    else:
        checkpoints[False] = checkpoints.pop(0)
    with pytest.raises(api.FrozenTransformerError):
        api.predict_frozen_transformer(assets, inputs, checkpoints)
    assert calls == []


def test_original_restore_failure_propagates_without_retry_or_partial_return(mocked_runtime):
    _, worker, calls = mocked_runtime
    attempts = []

    def fail(body, **kwargs):
        attempts.append(kwargs["model_seed"])
        raise RuntimeError("strict checkpoint mismatch")

    worker._restore_checkpoint_model = fail
    with pytest.raises(RuntimeError, match="strict checkpoint mismatch"):
        api.predict_frozen_transformer(*case())
    assert attempts == [0] and calls == [("determinism", 0)]


def test_no_target_metrics_or_selection_interface():
    assert {field.name for field in fields(api.FrozenTransformerInput)} == {
        "k", "selected_node_indices", "selected_model_input_z", "selected_observation_mask", "timestamps_us"
    }
    assert set(inspect.signature(api.predict_frozen_transformer).parameters) == {"assets", "inputs", "checkpoints"}
