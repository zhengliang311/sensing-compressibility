from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import scipy.sparse as sp
import torch

from scripts.revision import stage2_train_only_sample_lmmse_file_worker as input_core
from scripts.revision import stage2_train_only_transformer_file_worker as worker
from scripts.revision import stage2_validation_curve_resample_bundle as bundle_core
from sensingcompress.nn.causal_graph_temporal_transformer import (
    CausalGraphTemporalTransformer,
)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def workspace_tmp() -> Path:
    directory = ROOT / "output" / f"pytest_transformer_worker_{uuid.uuid4().hex}"
    directory.mkdir(parents=True)
    try:
        yield directory
    finally:
        shutil.rmtree(directory)


def _digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def _inputs() -> input_core.LoadedInputs:
    generator = np.random.default_rng(91)
    n_nodes = 6
    n_train = 12
    n_validation = 5
    center = np.linspace(2.0, 2.5, n_nodes, dtype=np.float64)
    scale = np.linspace(0.2, 0.4, n_nodes, dtype=np.float64)
    train_z = generator.normal(0.0, 0.5, size=(n_train, n_nodes)).astype(np.float64)
    validation_z = generator.normal(0.0, 0.5, size=(n_validation, n_nodes)).astype(np.float64)
    train_target = np.expm1(train_z * scale[None, :] + center[None, :])
    validation_target = np.expm1(validation_z * scale[None, :] + center[None, :])
    train_mask = np.ones_like(train_target, dtype=np.bool_)
    validation_mask = np.ones_like(validation_target, dtype=np.bool_)
    train_mask[2, 4] = False
    validation_mask[1, 3] = False
    train_target[~train_mask] = np.nan
    validation_target[~validation_mask] = np.nan
    train_z[~train_mask] = 0.0
    validation_z[~validation_mask] = 0.0
    basis, _ = np.linalg.qr(generator.normal(size=(n_nodes, 2)))
    basis = np.ascontiguousarray(basis, dtype=np.float64)
    step = 300_000_000
    return input_core.LoadedInputs(
        scale_id="toy_pems_l1",
        node_ids=np.arange(1001, 1001 + n_nodes, dtype=np.int64),
        training_time_axis=np.arange(n_train, dtype=np.int64) * step,
        validation_time_axis=np.arange(n_train, n_train + n_validation, dtype=np.int64) * step,
        training_target_original=train_target,
        validation_target_original=validation_target,
        training_observation_mask=train_mask,
        validation_observation_mask=validation_mask,
        training_model_input_z=train_z,
        validation_model_input_z=validation_z,
        training_impute_transformed=np.zeros(n_nodes, dtype=np.float64),
        training_center_transformed=center,
        training_scale_transformed=scale,
        low_frequency_basis=basis,
        complete_ranking=np.asarray([2, 0, 4, 1, 3, 5], dtype=np.int64),
        K_op=2,
        deployable_capacity=5,
        identity_payload={
            "split_identity_sha256": _digest("split"),
            "validation_visible_source_identity_sha256": _digest("validation-source"),
        },
        stage1_guidance_identity_sha256=_digest("guidance"),
        validation_time_axis_sha256=_digest("validation-time"),
    )


def _pems_l1_inputs() -> input_core.LoadedInputs:
    n_nodes = worker.PEMS_L1_NODE_COUNT
    n_train = 4
    n_validation = 3
    center = np.full(n_nodes, 2.0, dtype=np.float64)
    scale = np.full(n_nodes, 0.25, dtype=np.float64)
    train_z = np.zeros((n_train, n_nodes), dtype=np.float64)
    validation_z = np.zeros((n_validation, n_nodes), dtype=np.float64)
    train_target = np.expm1(train_z * scale[None, :] + center[None, :])
    validation_target = np.expm1(validation_z * scale[None, :] + center[None, :])
    step = 300_000_000
    return input_core.LoadedInputs(
        scale_id=worker.PEMS_L1_SCALE_ID,
        node_ids=np.arange(10_000, 10_000 + n_nodes, dtype=np.int64),
        training_time_axis=np.arange(n_train, dtype=np.int64) * step,
        validation_time_axis=np.arange(n_train, n_train + n_validation, dtype=np.int64) * step,
        training_target_original=train_target,
        validation_target_original=validation_target,
        training_observation_mask=np.ones(train_target.shape, dtype=np.bool_),
        validation_observation_mask=np.ones(validation_target.shape, dtype=np.bool_),
        training_model_input_z=train_z,
        validation_model_input_z=validation_z,
        training_impute_transformed=np.zeros(n_nodes, dtype=np.float64),
        training_center_transformed=center,
        training_scale_transformed=scale,
        low_frequency_basis=np.ascontiguousarray(np.eye(n_nodes, 100, dtype=np.float64)),
        complete_ranking=np.arange(n_nodes, dtype=np.int64),
        K_op=100,
        deployable_capacity=n_nodes - 1,
        identity_payload={
            "split_identity_sha256": _digest("pems-split"),
            "validation_visible_source_identity_sha256": _digest("pems-validation-source"),
        },
        stage1_guidance_identity_sha256=_digest("pems-guidance"),
        validation_time_axis_sha256=_digest("pems-validation-time"),
    )


def _settings() -> worker.TrainingSettings:
    return worker.TrainingSettings(
        history_steps=3,
        train_stride=1,
        d_model=8,
        n_heads=2,
        n_layers=1,
        dim_feedforward=16,
        dropout=0.0,
        batch_size=4,
        max_epochs=2,
        early_stopping_patience=1,
        learning_rate=0.003,
        weight_decay=0.0,
        gradient_clip_norm=1.0,
        artificial_mask_fraction=0.25,
        spectral_dim=2,
    )


def _graph_structure(
    inputs: input_core.LoadedInputs,
    settings: worker.TrainingSettings,
) -> worker.PreparedStructure:
    step = int(inputs.training_time_axis[1] - inputs.training_time_axis[0])
    support = sp.csr_matrix(
        np.asarray(
            [
                [0.5, 0.5, 0.0, 0.0, 0.0, 0.0],
                [0.25, 0.5, 0.25, 0.0, 0.0, 0.0],
                [0.0, 0.25, 0.5, 0.25, 0.0, 0.0],
                [0.0, 0.0, 0.25, 0.5, 0.25, 0.0],
                [0.0, 0.0, 0.0, 0.25, 0.5, 0.25],
                [0.0, 0.0, 0.0, 0.0, 0.5, 0.5],
            ],
            dtype=np.float32,
        )
    )
    return worker.PreparedStructure(
        time_features_train=worker.frozen_time_features(inputs.training_time_axis),
        time_features_validation=worker.frozen_time_features(inputs.validation_time_axis),
        train_windows=worker.causal_window_indices(
            inputs.training_time_axis,
            history_steps=settings.history_steps,
            nominal_step_us=step,
        ),
        validation_windows=worker.causal_window_indices(
            inputs.validation_time_axis,
            history_steps=settings.history_steps,
            nominal_step_us=step,
        ),
        spectral_node_features=np.ascontiguousarray(
            inputs.low_frequency_basis[:, : settings.spectral_dim] * np.sqrt(len(inputs.node_ids)),
            dtype=np.float32,
        ),
        graph_support=support,
        graph_operator_sha256=_digest("graph-operator"),
    )


def _binding() -> dict[str, str]:
    return {
        "placement_id": "stage1_guided_primary",
        "service_manifest_identity_sha256": _digest("service-manifest"),
        "service_plan_identity_sha256": _digest("service-plan"),
        "sealed_holdout_index_sha256": _digest("future-index"),
    }


def _install_fake_training(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    calls: list[int] = []

    def fake_train_budget(
        loaded: input_core.LoadedInputs,
        _structure: worker.PreparedStructure,
        *,
        decoder_id: str,
        model_seed: int,
        k: int,
        settings: worker.TrainingSettings,
        device: torch.device,
    ) -> worker.TrainedBudget:
        del decoder_id, model_seed, settings, device
        calls.append(k)
        return worker.TrainedBudget(
            prediction_original=np.full(
                loaded.validation_target_original.shape,
                float(k),
                dtype=np.float64,
            ),
            checkpoint_bytes=f"checkpoint-{k}".encode(),
            best_epoch=1,
            best_validation_rmse_original=float(k),
            completed_epochs=1,
            training_history=[{"epoch": 1, "validation_rmse_original": float(k)}],
            parameter_count=1,
        )

    monkeypatch.setattr(worker, "train_budget", fake_train_budget)
    return calls


def _publish_coarse_source(
    root: Path,
    *,
    inputs: input_core.LoadedInputs,
    settings: worker.TrainingSettings,
) -> tuple[Path, dict[str, object]]:
    output = root / "coarse_source"
    inventory = worker.execute_shard(
        inputs=inputs,
        service_binding=_binding(),
        guidance_manifest_path=root / "unused_guidance.json",
        normalized_laplacian_path=root / "unused_laplacian.npz",
        output_directory=output,
        decoder_id="true_none",
        model_seed=0,
        budget_mode=worker.BUDGET_MODE_COARSE_Q,
        settings=settings,
        device=torch.device("cpu"),
        run_cuda_probe=False,
    )
    return output, inventory


def test_model_is_causal_and_never_hard_substitutes_observed_input() -> None:
    model = CausalGraphTemporalTransformer(
        decoder_id="true_none",
        time_feature_dim=4,
        spectral_feature_dim=0,
        d_model=8,
        n_heads=2,
        n_layers=1,
        dim_feedforward=16,
        dropout=0.0,
    ).eval()
    values = torch.randn(2, 4, 3)
    available = torch.ones_like(values, dtype=torch.bool)
    deployment = torch.ones(3, dtype=torch.bool)
    times = torch.randn(2, 4, 4)
    spectral = torch.empty(3, 0)
    first = model(values, available, deployment, times, spectral, None)
    changed = values.clone()
    changed[:, -1, :] += 1000.0
    second = model(changed, available, deployment, times, spectral, None)
    assert torch.equal(first[:, :-1, :], second[:, :-1, :])

    with torch.no_grad():
        for parameter in model.parameters():
            parameter.zero_()
        model.output_head[-1].bias.fill_(2.5)
    observed_values = torch.full((1, 2, 3), 7.0)
    prediction = model(
        observed_values,
        torch.ones_like(observed_values, dtype=torch.bool),
        deployment,
        torch.zeros(1, 2, 4),
        spectral,
        None,
    )
    assert torch.equal(prediction, torch.full_like(prediction, 2.5))


@pytest.mark.parametrize("decoder_id", worker.DECODER_IDS)
def test_all_decoder_arms_complete_forward_and_backward(decoder_id: str) -> None:
    spectral_width = 0 if decoder_id == "true_none" else 2
    model = CausalGraphTemporalTransformer(
        decoder_id=decoder_id,
        time_feature_dim=4,
        spectral_feature_dim=spectral_width,
        d_model=8,
        n_heads=2,
        n_layers=1,
        dim_feedforward=16,
        dropout=0.0,
    )
    values = torch.randn(2, 3, 4)
    available = torch.ones_like(values, dtype=torch.bool)
    deployment = torch.tensor([True, True, False, False])
    times = torch.randn(2, 3, 4)
    spectral = torch.randn(4, spectral_width)
    graph = None
    if decoder_id == "train_only_graph_support":
        indices = torch.arange(4, dtype=torch.long).repeat(2, 1)
        graph = torch.sparse_coo_tensor(indices, torch.ones(4), (4, 4)).coalesce()
    prediction = model(values, available, deployment, times, spectral, graph)
    assert prediction.shape == values.shape
    prediction.square().mean().backward()
    assert all(parameter.grad is not None for parameter in model.parameters())


def test_graph_budget_checkpoint_round_trip_contains_exact_training_structure() -> None:
    inputs = _inputs()
    settings = _settings()
    structure = _graph_structure(inputs, settings)
    trained = worker.train_budget(
        inputs,
        structure,
        decoder_id="train_only_graph_support",
        model_seed=0,
        k=2,
        settings=settings,
        device=torch.device("cpu"),
    )
    checkpoint = torch.load(
        io.BytesIO(trained.checkpoint_bytes),
        map_location="cpu",
        weights_only=True,
    )
    assert checkpoint["schema"] == worker.TRAINING_RECORD_SCHEMA
    assert torch.equal(
        checkpoint["spectral_node_features"],
        torch.from_numpy(structure.spectral_node_features),
    )
    stored_graph = checkpoint["graph_support_csr"]
    assert stored_graph["format"] == "csr"
    assert stored_graph["shape"] == [6, 6]
    assert np.array_equal(stored_graph["indptr"].numpy(), structure.graph_support.indptr)
    assert np.array_equal(stored_graph["indices"].numpy(), structure.graph_support.indices)
    assert np.array_equal(stored_graph["data"].numpy(), structure.graph_support.data)
    assert checkpoint["restoration_validation"]["validation_passed"] is True
    assert checkpoint["restoration_validation"]["fresh_model_restore"] is True
    assert checkpoint["restoration_validation"]["prediction_bitwise_equal"] is True
    assert checkpoint["restoration_validation"]["rmse_bitwise_equal"] is True
    assert trained.restoration_validation["published_prediction_from_final_serialized_checkpoint"]
    assert trained.restoration_validation["prediction_bitwise_equal"] is True
    assert trained.restoration_validation["rmse_bitwise_equal"] is True
    assert np.all(np.isfinite(trained.prediction_original))


def test_restoration_tolerance_is_prespecified_and_fail_closed() -> None:
    reference = np.asarray([[0.0, 100.0]], dtype=np.float64)
    within = reference + 0.5 * worker.RESTORE_SCALED_TOLERANCE * np.asarray(
        [[1.0, 100.0]], dtype=np.float64
    )
    diagnostics = worker._restoration_diagnostics(  # noqa: SLF001
        reference,
        within,
        reference_rmse=10.0,
        restored_rmse=10.0 + 0.5 * worker.RESTORE_SCALED_TOLERANCE * 10.0,
    )
    assert diagnostics["validation_passed"] is True
    assert diagnostics["prediction_bitwise_equal"] is False
    assert diagnostics["scaled_tolerance"] == 64.0 * float(np.finfo(np.float32).eps)

    outside = reference.copy()
    outside[0, 1] += 2.0 * worker.RESTORE_SCALED_TOLERANCE * 100.0
    with pytest.raises(worker.RestorationValidationError, match="prespecified"):
        worker._restoration_diagnostics(  # noqa: SLF001
            reference,
            outside,
            reference_rmse=10.0,
            restored_rmse=10.0,
        )


def test_restoration_tolerance_fails_closed_for_rmse_only_difference() -> None:
    prediction = np.asarray([[1.0, 2.0]], dtype=np.float64)
    restored_rmse = 10.0 + 2.0 * worker.RESTORE_SCALED_TOLERANCE * 10.0
    with pytest.raises(worker.RestorationValidationError) as captured:
        worker._restoration_diagnostics(  # noqa: SLF001
            prediction,
            prediction.copy(),
            reference_rmse=10.0,
            restored_rmse=restored_rmse,
        )
    diagnostics = captured.value.diagnostics
    assert diagnostics["validation_passed"] is False
    assert diagnostics["prediction_bitwise_equal"] is True
    assert diagnostics["prediction_max_abs_difference"] == 0.0
    assert diagnostics["prediction_max_relative_difference"] == 0.0
    assert diagnostics["prediction_max_scaled_difference"] == 0.0
    assert diagnostics["selection_validation_rmse_original"] == 10.0
    assert diagnostics["restored_validation_rmse_original"] == restored_rmse
    assert diagnostics["rmse_bitwise_equal"] is False
    assert diagnostics["rmse_abs_difference"] > 0.0
    assert diagnostics["rmse_relative_difference"] > 0.0
    assert diagnostics["rmse_scaled_difference"] > diagnostics["scaled_tolerance"]


def test_prefix_deployment_and_artificial_mask_are_separate() -> None:
    inputs = _inputs()
    deployment = worker.deployment_mask_from_prefix(inputs.complete_ranking, k=2)
    assert np.flatnonzero(deployment).tolist() == [0, 2]
    windows = worker.causal_window_indices(
        inputs.training_time_axis,
        history_steps=3,
        nominal_step_us=300_000_000,
    )
    rows = np.asarray([0, 1], dtype=np.int64)
    hidden = np.zeros((2, 6), dtype=np.bool_)
    hidden[1, 2] = True
    values, available, _ = worker._window_batch(  # noqa: SLF001
        inputs.training_model_input_z,
        inputs.training_observation_mask,
        worker.frozen_time_features(inputs.training_time_axis),
        windows,
        rows,
        deployment,
        artificially_hidden_target=hidden,
    )
    assert not np.any(available[:, :, ~deployment])
    assert np.all(values[:, :, ~deployment] == 0.0)
    assert not available[1, -1, 2]
    assert deployment[2]
    assert np.all(windows[0, :2] == -1)


def test_one_arm_seed_plan_spans_exact_formal_dual_grid() -> None:
    inputs = _inputs()
    plan = worker.formal_shard_plan(inputs, decoder_id="spectral_only", model_seed=4)
    expected = bundle_core.formal_budget_grid(
        inputs.complete_ranking,
        K_op=inputs.K_op,
        deployable_capacity=inputs.deployable_capacity,
    )
    assert [point["k"] for point in plan] == [point["k"] for point in expected]
    assert [point["prefix_sha256"] for point in plan] == [
        point["prefix_sha256"] for point in expected
    ]
    assert {(point["decoder_id"], point["model_seed"]) for point in plan} == {("spectral_only", 4)}


def test_pems_l1_coarse_q_plan_is_the_fixed_eight_prefix_subset() -> None:
    inputs = SimpleNamespace(
        scale_id=worker.PEMS_L1_SCALE_ID,
        complete_ranking=np.arange(worker.PEMS_L1_NODE_COUNT, dtype=np.int64),
        K_op=100,
        deployable_capacity=worker.PEMS_L1_NODE_COUNT - 1,
    )
    full = worker.formal_shard_plan(
        inputs,
        decoder_id="train_only_graph_support",
        model_seed=2,
        budget_mode=worker.BUDGET_MODE_ALL,
    )
    coarse = worker.formal_shard_plan(
        inputs,
        decoder_id="train_only_graph_support",
        model_seed=2,
        budget_mode=worker.BUDGET_MODE_COARSE_Q,
    )
    assert tuple(point["k"] for point in coarse) == worker.PEMS_L1_COARSE_Q_BUDGETS
    assert {point["k"] for point in coarse} < {point["k"] for point in full}
    assert all(point["decoder_id"] == "train_only_graph_support" for point in coarse)
    assert all(point["model_seed"] == 2 for point in coarse)


def test_no_arbitrary_budget_list_is_exposed() -> None:
    parser = worker.make_parser()
    option_strings = {
        option
        for action in parser._actions
        for option in action.option_strings  # noqa: SLF001
    }
    assert "--budget-mode" in option_strings
    assert "--budget-k" not in option_strings
    assert "--budget-list" not in option_strings


def test_cpu_execution_publishes_checkpoint_four_arrays_and_inventory_last(
    workspace_tmp: Path,
) -> None:
    inputs = _inputs()
    output = workspace_tmp / "transformer_shard"
    inventory = worker.execute_shard(
        inputs=inputs,
        service_binding=_binding(),
        guidance_manifest_path=workspace_tmp / "unused_guidance.json",
        normalized_laplacian_path=workspace_tmp / "unused_laplacian.npz",
        output_directory=output,
        decoder_id="true_none",
        model_seed=0,
        settings=_settings(),
        device=torch.device("cpu"),
        run_cuda_probe=False,
    )
    expected = bundle_core.formal_budget_grid(
        inputs.complete_ranking,
        K_op=inputs.K_op,
        deployable_capacity=inputs.deployable_capacity,
    )
    assert [record["k"] for record in inventory["artifacts"]] == [point["k"] for point in expected]
    assert inventory["model_seeds"] == [0]
    assert inventory["execution_semantics"]["prediction_before_retained_truth_substitution"]
    assert inventory["execution_semantics"]["future_partition_access"] is False
    assert (output / "inventory.json").is_file()
    for record in inventory["artifacts"]:
        assert (output / record["checkpoint_path"]).is_file()
        assert record["restoration_validation"]["validation_passed"] is True
        assert record["restoration_validation"][
            "published_prediction_from_final_serialized_checkpoint"
        ]
        metadata = json.loads((output / record["metadata_path"]).read_text(encoding="utf-8"))
        assert metadata["prediction_semantics"] == bundle_core.PREDICTION_SEMANTICS
        with np.load(output / record["payload_path"], allow_pickle=False) as archive:
            assert set(archive.files) == {
                "observation_mask",
                "prediction_original",
                "training_reference_mean_original",
                "true_original",
            }
            assert np.all(np.isfinite(archive["prediction_original"]))


def test_coarse_q_inventory_is_explicitly_partial_and_not_resample_complete(
    workspace_tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inputs = _pems_l1_inputs()

    def fake_train_budget(
        loaded: input_core.LoadedInputs,
        _structure: worker.PreparedStructure,
        *,
        decoder_id: str,
        model_seed: int,
        k: int,
        settings: worker.TrainingSettings,
        device: torch.device,
    ) -> worker.TrainedBudget:
        del decoder_id, model_seed, settings, device
        return worker.TrainedBudget(
            prediction_original=np.full(
                loaded.validation_target_original.shape,
                float(k),
                dtype=np.float64,
            ),
            checkpoint_bytes=f"checkpoint-{k}".encode(),
            best_epoch=1,
            best_validation_rmse_original=float(k),
            completed_epochs=1,
            training_history=[{"epoch": 1, "validation_rmse_original": float(k)}],
            parameter_count=1,
        )

    monkeypatch.setattr(worker, "train_budget", fake_train_budget)
    output = workspace_tmp / "coarse_q_shard"
    inventory = worker.execute_shard(
        inputs=inputs,
        service_binding=_binding(),
        guidance_manifest_path=workspace_tmp / "unused_guidance.json",
        normalized_laplacian_path=workspace_tmp / "unused_laplacian.npz",
        output_directory=output,
        decoder_id="true_none",
        model_seed=0,
        budget_mode=worker.BUDGET_MODE_COARSE_Q,
        settings=_settings(),
        device=torch.device("cpu"),
        run_cuda_probe=False,
    )
    coverage = inventory["budget_execution"]
    assert tuple(coverage["executed_budget_ks"]) == worker.PEMS_L1_COARSE_Q_BUDGETS
    assert coverage["executed_budget_count"] == 8
    assert coverage["full_formal_grid_complete"] is False
    assert coverage["eligible_for_full_retention_service_resample"] is False
    assert coverage["omitted_formal_budget_ks"]
    assert [record["k"] for record in inventory["artifacts"]] == list(
        worker.PEMS_L1_COARSE_Q_BUDGETS
    )


def test_all_mode_reuses_validated_coarse_artifacts_and_trains_only_missing_budgets(
    workspace_tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inputs = _pems_l1_inputs()
    settings = _settings()
    calls = _install_fake_training(monkeypatch)
    coarse_directory, coarse_inventory = _publish_coarse_source(
        workspace_tmp,
        inputs=inputs,
        settings=settings,
    )
    for record in coarse_inventory["artifacts"]:
        record.pop("restoration_validation")
    (coarse_directory / "inventory.json").write_bytes(
        worker._canonical_bytes(coarse_inventory)  # noqa: SLF001
    )
    assert calls == list(worker.PEMS_L1_COARSE_Q_BUDGETS)
    calls.clear()

    output = workspace_tmp / "complete_from_coarse"
    inventory = worker.execute_shard(
        inputs=inputs,
        service_binding=_binding(),
        guidance_manifest_path=workspace_tmp / "unused_guidance.json",
        normalized_laplacian_path=workspace_tmp / "unused_laplacian.npz",
        output_directory=output,
        decoder_id="true_none",
        model_seed=0,
        budget_mode=worker.BUDGET_MODE_ALL,
        settings=settings,
        device=torch.device("cpu"),
        run_cuda_probe=False,
        reuse_from_coarse_directory=coarse_directory,
    )
    full_ks = [
        point["k"]
        for point in worker.formal_shard_plan(
            inputs,
            decoder_id="true_none",
            model_seed=0,
            budget_mode=worker.BUDGET_MODE_ALL,
        )
    ]
    coarse_ks = list(worker.PEMS_L1_COARSE_Q_BUDGETS)
    trained_ks = [k for k in full_ks if k not in set(coarse_ks)]
    assert calls == trained_ks
    coverage = inventory["budget_execution"]
    assert coverage["full_formal_grid_complete"] is True
    assert coverage["eligible_for_full_retention_service_resample"] is True
    assert coverage["reused_budget_ks"] == coarse_ks
    assert coverage["reused_budget_count"] == 8
    assert coverage["trained_budget_ks"] == trained_ks
    assert coverage["trained_budget_count"] == 8
    assert [record["k"] for record in inventory["artifacts"]] == full_ks
    source_by_k = {record["k"]: record for record in coarse_inventory["artifacts"]}
    target_by_k = {record["k"]: record for record in inventory["artifacts"]}
    for k in coarse_ks:
        assert target_by_k[k] == source_by_k[k]
        for field in ("checkpoint_path", "metadata_path", "payload_path"):
            assert (coarse_directory / source_by_k[k][field]).samefile(
                output / target_by_k[k][field]
            )


def test_reuse_identity_drift_stops_before_output(
    workspace_tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inputs = _pems_l1_inputs()
    settings = _settings()
    calls = _install_fake_training(monkeypatch)
    coarse_directory, _inventory = _publish_coarse_source(
        workspace_tmp,
        inputs=inputs,
        settings=settings,
    )
    calls.clear()
    inventory_path = coarse_directory / "inventory.json"
    inventory = json.loads(inventory_path.read_bytes())
    inventory["source_identity_sha256"] = _digest("different-validation-source")
    inventory_path.write_bytes(worker._canonical_bytes(inventory))  # noqa: SLF001
    output = workspace_tmp / "identity_drift_target"
    with pytest.raises(worker.TransformerWorkerError, match="source_identity_sha256"):
        worker.execute_shard(
            inputs=inputs,
            service_binding=_binding(),
            guidance_manifest_path=workspace_tmp / "unused_guidance.json",
            normalized_laplacian_path=workspace_tmp / "unused_laplacian.npz",
            output_directory=output,
            decoder_id="true_none",
            model_seed=0,
            settings=settings,
            device=torch.device("cpu"),
            run_cuda_probe=False,
            reuse_from_coarse_directory=coarse_directory,
        )
    assert calls == []
    assert not output.exists()


def test_reuse_missing_source_file_stops_before_output(
    workspace_tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inputs = _pems_l1_inputs()
    settings = _settings()
    calls = _install_fake_training(monkeypatch)
    coarse_directory, inventory = _publish_coarse_source(
        workspace_tmp,
        inputs=inputs,
        settings=settings,
    )
    calls.clear()
    missing = coarse_directory / inventory["artifacts"][0]["payload_path"]
    missing.unlink()
    output = workspace_tmp / "missing_source_target"
    with pytest.raises(worker.TransformerWorkerError, match="artifact is missing"):
        worker.execute_shard(
            inputs=inputs,
            service_binding=_binding(),
            guidance_manifest_path=workspace_tmp / "unused_guidance.json",
            normalized_laplacian_path=workspace_tmp / "unused_laplacian.npz",
            output_directory=output,
            decoder_id="true_none",
            model_seed=0,
            settings=settings,
            device=torch.device("cpu"),
            run_cuda_probe=False,
            reuse_from_coarse_directory=coarse_directory,
        )
    assert calls == []
    assert not output.exists()


def test_reuse_rejects_non_coarse_source_before_output(
    workspace_tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inputs = _pems_l1_inputs()
    settings = _settings()
    calls = _install_fake_training(monkeypatch)
    coarse_directory, _inventory = _publish_coarse_source(
        workspace_tmp,
        inputs=inputs,
        settings=settings,
    )
    calls.clear()
    inventory_path = coarse_directory / "inventory.json"
    inventory = json.loads(inventory_path.read_bytes())
    inventory["budget_execution"]["mode"] = worker.BUDGET_MODE_ALL
    inventory_path.write_bytes(worker._canonical_bytes(inventory))  # noqa: SLF001
    output = workspace_tmp / "non_coarse_target"
    with pytest.raises(worker.TransformerWorkerError, match="must be a coarse_q inventory"):
        worker.execute_shard(
            inputs=inputs,
            service_binding=_binding(),
            guidance_manifest_path=workspace_tmp / "unused_guidance.json",
            normalized_laplacian_path=workspace_tmp / "unused_laplacian.npz",
            output_directory=output,
            decoder_id="true_none",
            model_seed=0,
            settings=settings,
            device=torch.device("cpu"),
            run_cuda_probe=False,
            reuse_from_coarse_directory=coarse_directory,
        )
    assert calls == []
    assert not output.exists()


def test_reuse_is_rejected_outside_all_budget_mode(
    workspace_tmp: Path,
) -> None:
    output = workspace_tmp / "invalid_mode_target"
    with pytest.raises(worker.TransformerWorkerError, match="only with budget_mode=all"):
        worker.execute_shard(
            inputs=_pems_l1_inputs(),
            service_binding=_binding(),
            guidance_manifest_path=workspace_tmp / "unused_guidance.json",
            normalized_laplacian_path=workspace_tmp / "unused_laplacian.npz",
            output_directory=output,
            decoder_id="true_none",
            model_seed=0,
            budget_mode=worker.BUDGET_MODE_COARSE_Q,
            settings=_settings(),
            device=torch.device("cpu"),
            run_cuda_probe=False,
            reuse_from_coarse_directory=workspace_tmp / "coarse_source",
        )
    assert not output.exists()


def test_default_cli_is_zero_io_plan(capsys: pytest.CaptureFixture[str]) -> None:
    assert worker.main([]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["mode"] == "plan"
    assert plan["scientific_execution"] is False
    assert plan["budget_mode"] == worker.BUDGET_MODE_ALL
    assert plan["shard_scope"] == "one_decoder_arm_one_seed_all_formal_dual_grid_budgets"
    assert "future" not in plan["inputs"]


def test_reuse_cli_plan_is_zero_io(
    workspace_tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(
        worker,
        "run_file_worker",
        lambda **_kwargs: (_ for _ in ()).throw(AssertionError("zero-I/O plan executed")),
    )
    source = workspace_tmp / "missing_coarse_source"
    output = workspace_tmp / "not_created"
    assert (
        worker.main(
            [
                "--reuse-from-coarse-directory",
                str(source),
                "--output-directory",
                str(output),
            ]
        )
        == 0
    )
    plan = json.loads(capsys.readouterr().out)
    assert plan["mode"] == "plan"
    assert plan["budget_mode"] == worker.BUDGET_MODE_ALL
    assert plan["reuse_from_coarse_directory"] == str(source)
    assert not output.exists()


def test_coarse_q_cli_plan_and_direct_file_bootstrap(
    workspace_tmp: Path,
) -> None:
    script = ROOT / "scripts/revision/stage2_train_only_transformer_file_worker.py"
    completed = subprocess.run(
        [sys.executable, str(script), "--budget-mode", worker.BUDGET_MODE_COARSE_Q],
        cwd=workspace_tmp,
        check=True,
        capture_output=True,
        text=True,
    )
    plan = json.loads(completed.stdout)
    assert plan["mode"] == "plan"
    assert plan["budget_mode"] == worker.BUDGET_MODE_COARSE_Q
    assert plan["shard_scope"] == ("one_decoder_arm_one_seed_prespecified_coarse_q_budgets")
    assert plan["scientific_execution"] is False


def test_scientific_run_requires_node007_before_reading_inputs(
    workspace_tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(worker.socket, "gethostname", lambda: "node003")
    missing = workspace_tmp / "missing"
    with pytest.raises(worker.TransformerWorkerError, match="requires node007"):
        worker.run_file_worker(
            training_graph_input=missing,
            validation_visible=missing,
            guidance_npz=missing,
            guidance_manifest=missing,
            normalized_laplacian=missing,
            service_binding=missing,
            output_directory=workspace_tmp / "output",
            decoder_id="true_none",
            model_seed=0,
            settings=_settings(),
            device_index=0,
        )


def test_cuda_probe_rejects_non_cuda_device() -> None:
    inputs = _inputs()
    structure = worker.prepare_structure(
        inputs,
        decoder_id="true_none",
        settings=_settings(),
        guidance_manifest_path=Path("unused"),
        normalized_laplacian_path=Path("unused"),
    )
    with pytest.raises(worker.TransformerWorkerError, match="requires available CUDA"):
        worker.cuda_feasibility_probe(
            decoder_id="true_none",
            settings=_settings(),
            structure=structure,
            n_nodes=len(inputs.node_ids),
            device=torch.device("cpu"),
        )
