"""Focused tests for the no-training seed-1 k=435 forward ablation."""

from __future__ import annotations

import io
from dataclasses import asdict
from types import SimpleNamespace

import numpy as np
import pytest
import scipy.sparse as sp
import torch

from scripts.revision import stage2_seed1_k435_forward_ablation as diagnostic
from scripts.revision import stage2_train_only_transformer_file_worker as worker


def test_cli_requires_a_slurm_visible_gpu(monkeypatch, capsys) -> None:
    monkeypatch.setattr(diagnostic.socket, "gethostname", lambda: "node007")
    monkeypatch.setenv("SLURM_JOB_ID", "123")
    monkeypatch.delenv("CUDA_VISIBLE_DEVICES", raising=False)
    args = [
        "--source-root", ".", "--training-graph-input", "training",
        "--validation-visible", "validation", "--guidance-npz", "guidance.npz",
        "--guidance-manifest", "guidance.json", "--normalized-laplacian", "laplacian.npz",
        "--checkpoint", diagnostic.CHECKPOINT_NAME,
    ]

    with pytest.raises(SystemExit) as exc:
        diagnostic.main(args)

    assert exc.value.code == 2
    assert "requires one Slurm-visible GPU" in capsys.readouterr().err


def test_repeat_summary_uses_original_unit_scale_and_bitwise_equality() -> None:
    first = np.asarray([[100.0, 0.0]], dtype=np.float64)
    second = np.asarray([[101.0, -0.0]], dtype=np.float64)

    summary = diagnostic._repeat_summary(first, second)  # noqa: SLF001

    assert summary["max_scaled_difference"] == 1.0 / 101.0
    assert summary["bitwise_equal"] is False


def test_one_restored_model_one_frozen_batch_and_four_condition_forwards(monkeypatch) -> None:
    n_nodes = diagnostic.K + 1
    n_validation = diagnostic.TARGET_ROW + 1
    settings = worker.TrainingSettings(
        history_steps=2,
        d_model=8,
        n_heads=2,
        n_layers=1,
        dim_feedforward=16,
        dropout=0.0,
        batch_size=1,
        max_epochs=2,
        early_stopping_patience=1,
        spectral_dim=1,
    )
    windows = np.full((n_validation, 2), -1, dtype=np.int64)
    windows[diagnostic.TARGET_ROW] = [diagnostic.TARGET_ROW - 1, diagnostic.TARGET_ROW]
    structure = worker.PreparedStructure(
        time_features_train=np.zeros((2, 4), dtype=np.float32),
        time_features_validation=np.zeros((n_validation, 4), dtype=np.float32),
        train_windows=np.zeros((2, 2), dtype=np.int64),
        validation_windows=windows,
        spectral_node_features=np.zeros((n_nodes, 1), dtype=np.float32),
        graph_support=sp.eye(n_nodes, format="csr", dtype=np.float32),
        graph_operator_sha256="synthetic_training_graph",
    )
    inputs = SimpleNamespace(
        complete_ranking=np.arange(n_nodes, dtype=np.int64),
        validation_time_axis=np.arange(n_validation, dtype=np.int64),
        validation_model_input_z=np.zeros((n_validation, n_nodes), dtype=np.float32),
        validation_observation_mask=np.ones((n_validation, n_nodes), dtype=np.bool_),
        training_center_transformed=np.zeros(n_nodes, dtype=np.float64),
        training_scale_transformed=np.ones(n_nodes, dtype=np.float64),
    )
    model = worker._new_model(diagnostic.DECODER_ID, settings, structure)  # noqa: SLF001
    spectral, graph = worker._checkpoint_structure(structure)  # noqa: SLF001
    checkpoint = {
        "schema": worker.TRAINING_RECORD_SCHEMA,
        "architecture_id": worker.ARCHITECTURE_ID,
        "decoder_id": diagnostic.DECODER_ID,
        "model_seed": diagnostic.MODEL_SEED,
        "k": diagnostic.K,
        "settings": asdict(settings),
        "model_state_dict": model.state_dict(),
        "spectral_node_features": spectral,
        "graph_support_csr": graph,
        "graph_operator_sha256": structure.graph_operator_sha256,
    }
    stream = io.BytesIO()
    torch.save(checkpoint, stream)

    restores: list[int] = []
    batch_rows: list[np.ndarray] = []
    forwards: list[tuple[int, tuple[int, ...], torch.layout]] = []
    restore = worker._restore_checkpoint_model  # noqa: SLF001
    window_batch = worker._window_batch  # noqa: SLF001
    forward = worker.CausalGraphTemporalTransformer.forward

    def record_restore(*args, **kwargs):
        restores.append(1)
        return restore(*args, **kwargs)

    def record_batch(*args, **kwargs):
        batch_rows.append(args[4].copy())
        return window_batch(*args, **kwargs)

    def record_forward(self, *args):
        forwards.append((id(self), tuple(id(value) for value in args[:5]), args[5].layout))
        prediction = forward(self, *args)
        # Make the conditions unequal: only within-condition repeats may be judged.
        return prediction if args[5].is_sparse else prediction + 1.0

    monkeypatch.setattr(worker, "_restore_checkpoint_model", record_restore)
    monkeypatch.setattr(worker, "_window_batch", record_batch)
    monkeypatch.setattr(worker.CausalGraphTemporalTransformer, "forward", record_forward)

    report = diagnostic.execute_ablation(
        inputs=inputs,
        structure=structure,
        checkpoint_bytes=stream.getvalue(),
        settings=settings,
        worker=worker,
        device=torch.device("cpu"),
        isolate_graph_mm=True,
    )

    assert len(restores) == 1
    assert len(batch_rows) == 1
    np.testing.assert_array_equal(batch_rows[0], [diagnostic.TARGET_ROW])
    assert len(forwards) == 4
    assert len({item[0] for item in forwards}) == 1
    assert len({item[1] for item in forwards}) == 1
    assert [item[2] for item in forwards] == [
        torch.sparse_coo,
        torch.sparse_coo,
        torch.strided,
        torch.strided,
    ]
    assert report["sparse_coo"] == {"max_scaled_difference": 0.0, "bitwise_equal": True}
    assert report["dense_support"] == {"max_scaled_difference": 0.0, "bitwise_equal": True}
    assert report["isolated_graph_mm"]["sparse_coo"]["bitwise_equal"] is True
    assert report["isolated_graph_mm"]["dense_support"]["bitwise_equal"] is True
    assert report["target_validation_row"] == diagnostic.TARGET_ROW
    assert report["diagnostic_only"] is True
