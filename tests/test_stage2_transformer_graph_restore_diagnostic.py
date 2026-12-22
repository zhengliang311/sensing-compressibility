from __future__ import annotations

import hashlib
import io
import json
import shutil
import uuid
from pathlib import Path

import numpy as np
import pytest
import scipy.sparse as sp
import torch

from scripts.revision import stage2_train_only_sample_lmmse_file_worker as input_core
from scripts.revision import stage2_train_only_transformer_file_worker as worker
from scripts.revision import stage2_transformer_graph_restore_diagnostic as diagnostic

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def workspace_tmp() -> Path:
    directory = ROOT / "output" / f"pytest_graph_restore_diagnostic_{uuid.uuid4().hex}"
    directory.mkdir(parents=True)
    try:
        yield directory
    finally:
        shutil.rmtree(directory)


def _digest(label: str) -> str:
    return hashlib.sha256(label.encode()).hexdigest()


def _inputs() -> input_core.LoadedInputs:
    generator = np.random.default_rng(17)
    n_nodes = 6
    train_z = generator.normal(size=(10, n_nodes)).astype(np.float64) * 0.1
    validation_z = generator.normal(size=(4, n_nodes)).astype(np.float64) * 0.1
    center = np.full(n_nodes, 2.0, dtype=np.float64)
    scale = np.full(n_nodes, 0.25, dtype=np.float64)
    basis, _ = np.linalg.qr(generator.normal(size=(n_nodes, 2)))
    step = 300_000_000
    return input_core.LoadedInputs(
        scale_id="toy_graph_restore_diagnostic",
        node_ids=np.arange(n_nodes, dtype=np.int64),
        training_time_axis=np.arange(10, dtype=np.int64) * step,
        validation_time_axis=np.arange(10, 14, dtype=np.int64) * step,
        training_target_original=np.expm1(train_z * scale + center),
        validation_target_original=np.expm1(validation_z * scale + center),
        training_observation_mask=np.ones(train_z.shape, dtype=np.bool_),
        validation_observation_mask=np.ones(validation_z.shape, dtype=np.bool_),
        training_model_input_z=train_z,
        validation_model_input_z=validation_z,
        training_impute_transformed=np.zeros(n_nodes, dtype=np.float64),
        training_center_transformed=center,
        training_scale_transformed=scale,
        low_frequency_basis=np.ascontiguousarray(basis, dtype=np.float64),
        complete_ranking=np.asarray([2, 0, 4, 1, 3, 5], dtype=np.int64),
        K_op=2,
        deployable_capacity=5,
        identity_payload={
            "split_identity_sha256": _digest("split"),
            "validation_visible_source_identity_sha256": _digest("validation"),
        },
        stage1_guidance_identity_sha256=_digest("guidance"),
        validation_time_axis_sha256=_digest("time"),
    )


def _settings() -> worker.TrainingSettings:
    return worker.TrainingSettings(
        history_steps=3,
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
        spectral_dim=2,
    )


def _structure(
    inputs: input_core.LoadedInputs,
    settings: worker.TrainingSettings,
) -> worker.PreparedStructure:
    step = int(inputs.training_time_axis[1] - inputs.training_time_axis[0])
    support = sp.eye(len(inputs.node_ids), format="csr", dtype=np.float32)
    support += sp.diags(
        [np.full(len(inputs.node_ids) - 1, 0.25, dtype=np.float32)],
        offsets=[1],
        format="csr",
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
        graph_operator_sha256=_digest("operator"),
    )


def test_diagnostic_executes_one_budget_without_prediction_artifact(
    workspace_tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inputs = _inputs()
    settings = _settings()
    structure = _structure(inputs, settings)
    monkeypatch.setattr(worker, "prepare_structure", lambda *_args, **_kwargs: structure)
    output = workspace_tmp / "diagnostic"
    report = diagnostic.execute_diagnostic(
        inputs=inputs,
        service_binding={"placement_id": "stage1_guided_primary"},
        guidance_manifest_path=workspace_tmp / "unused.json",
        normalized_laplacian_path=workspace_tmp / "unused.npz",
        output_directory=output,
        settings=settings,
        device=torch.device("cpu"),
        run_cuda_probe=False,
    )
    assert report["status"] == "RESTORE_DIAGNOSTIC_PASSED"
    assert report["scientific_result"] is False
    assert report["prediction_payload_published"] is False
    assert report["restoration_validation"]["validation_passed"] is True
    assert sorted(path.name for path in output.iterdir()) == sorted(
        [diagnostic.CHECKPOINT_FILENAME, diagnostic.REPORT_FILENAME]
    )
    saved = json.loads((output / diagnostic.REPORT_FILENAME).read_bytes())
    assert saved == report
    checkpoint = torch.load(
        io.BytesIO((output / diagnostic.CHECKPOINT_FILENAME).read_bytes()),
        map_location="cpu",
        weights_only=True,
    )
    assert checkpoint["spectral_node_features"].shape == (6, 2)
    assert checkpoint["graph_support_csr"]["format"] == "csr"


def test_restore_tolerance_failure_persists_non_scientific_report_then_raises(
    workspace_tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inputs = _inputs()
    settings = _settings()
    structure = _structure(inputs, settings)
    monkeypatch.setattr(worker, "prepare_structure", lambda *_args, **_kwargs: structure)
    diagnostics = {
        "comparison_basis": "64_times_float32_machine_epsilon_with_one_original_unit_scale_floor",
        "float32_machine_epsilon": float(np.finfo(np.float32).eps),
        "roundoff_multiplier": 64.0,
        "scaled_tolerance": worker.RESTORE_SCALED_TOLERANCE,
        "prediction_bitwise_equal": False,
        "prediction_max_abs_difference": 2.0e-4,
        "prediction_max_relative_difference": 1.0e-5,
        "prediction_max_scaled_difference": 1.0e-5,
        "selection_validation_rmse_original": 12.0,
        "restored_validation_rmse_original": 12.0002,
        "rmse_bitwise_equal": False,
        "rmse_abs_difference": 2.0e-4,
        "rmse_relative_difference": 1.6666388893518442e-5,
        "rmse_scaled_difference": 1.6666388893518442e-5,
        "validation_passed": False,
        "failure_stage": "final_serialized_checkpoint_restore",
        "model_state_dict_exact_after_strict_load": True,
        "spectral_node_features_exact_after_serialization": True,
        "graph_support_csr_exact_after_serialization": True,
        "fresh_model_restore": True,
        "final_serialized_checkpoint_reloaded_before_publication": True,
        "published_prediction_from_final_serialized_checkpoint": False,
    }

    def fail_restore(*_args: object, **_kwargs: object) -> worker.TrainedBudget:
        raise worker.RestorationValidationError(diagnostics)

    monkeypatch.setattr(worker, "train_budget", fail_restore)
    output = workspace_tmp / "failed_diagnostic"
    with pytest.raises(worker.RestorationValidationError):
        diagnostic.execute_diagnostic(
            inputs=inputs,
            service_binding={"placement_id": "stage1_guided_primary"},
            guidance_manifest_path=workspace_tmp / "unused.json",
            normalized_laplacian_path=workspace_tmp / "unused.npz",
            output_directory=output,
            settings=settings,
            device=torch.device("cpu"),
            run_cuda_probe=False,
        )
    assert [path.name for path in output.iterdir()] == [diagnostic.REPORT_FILENAME]
    report = json.loads((output / diagnostic.REPORT_FILENAME).read_bytes())
    assert report["status"] == "RESTORE_DIAGNOSTIC_FAILED"
    assert report["diagnostic_only"] is True
    assert report["scientific_result"] is False
    assert report["eligible_for_scientific_evidence"] is False
    assert report["prediction_payload_published"] is False
    assert report["checkpoint_emitted"] is False
    assert report["restoration_validation"] == diagnostics
    assert report["files"] == {"report": diagnostic.REPORT_FILENAME}


def test_default_cli_is_zero_io_non_scientific_plan(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert diagnostic.main([]) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["mode"] == "plan"
    assert plan["diagnostic_computation"] is False
    assert plan["scientific_result"] is False
    assert plan["model_seed"] == 0
    assert plan["budget_selection"] == "first_formal_dual_grid_budget"


def test_file_diagnostic_rejects_non_node007_before_input_reads(
    workspace_tmp: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(diagnostic.socket, "gethostname", lambda: "node003")
    with pytest.raises(worker.TransformerWorkerError, match="requires node007"):
        diagnostic.run_file_diagnostic(
            training_graph_input=workspace_tmp / "missing",
            validation_visible=workspace_tmp / "missing",
            guidance_npz=workspace_tmp / "missing",
            guidance_manifest=workspace_tmp / "missing",
            normalized_laplacian=workspace_tmp / "missing",
            service_binding=workspace_tmp / "missing",
            output_directory=workspace_tmp / "output",
            device_index=0,
        )
