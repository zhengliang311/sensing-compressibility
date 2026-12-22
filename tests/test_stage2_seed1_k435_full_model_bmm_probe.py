"""CPU checks for the diagnostic-only full-model sparse-bmm candidate."""

from __future__ import annotations

import io
from dataclasses import asdict
from types import SimpleNamespace

import numpy as np
import pytest
import scipy.sparse as sp
import torch

from scripts.revision import stage2_seed1_k435_full_model_bmm_probe as probe
from scripts.revision import stage2_train_only_transformer_file_worker as worker
from sensingcompress.nn import causal_graph_temporal_transformer as graph_module


def _cli_args() -> list[str]:
    return [
        "--source-root", ".", "--training-graph-input", "training",
        "--validation-visible", "validation", "--guidance-npz", "guidance.npz",
        "--guidance-manifest", "guidance.json", "--normalized-laplacian", "laplacian.npz",
        "--checkpoint", probe.CHECKPOINT_NAME,
    ]


@pytest.mark.parametrize(
    ("host", "job", "visible", "count", "expected"),
    [
        ("login", "123", "0", 1, "requires node007"),
        ("node007", "", "0", 1, "requires one Slurm-visible GPU"),
        ("node007", "123", "0,1", 2, "requires one Slurm-visible GPU"),
    ],
)
def test_cli_requires_node007_one_slurm_gpu(monkeypatch, capsys, host, job, visible, count, expected) -> None:
    monkeypatch.setattr(probe.socket, "gethostname", lambda: host)
    monkeypatch.setenv("SLURM_JOB_ID", job)
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", visible)
    monkeypatch.setattr(probe.torch.cuda, "is_available", lambda: True)
    monkeypatch.setattr(probe.torch.cuda, "device_count", lambda: count)

    with pytest.raises(SystemExit) as exc:
        probe.main(_cli_args())

    assert exc.value.code == 2
    assert expected in capsys.readouterr().err


def test_candidate_operator_restores_original_even_on_error() -> None:
    original = graph_module.sparse_graph_mm
    with pytest.raises(RuntimeError, match="stop"):
        with probe._candidate_graph_operator(graph_module):  # noqa: SLF001
            assert graph_module.sparse_graph_mm is probe._sparse_bmm_graph_mm  # noqa: SLF001
            raise RuntimeError("stop")
    assert graph_module.sparse_graph_mm is original


def test_full_model_uses_frozen_batch_and_repeats_input_and_parameter_gradients(monkeypatch) -> None:
    n_nodes = probe.K + 1
    n_validation = probe.TARGET_ROW + 1
    settings = worker.TrainingSettings(
        history_steps=2, d_model=8, n_heads=2, n_layers=1,
        dim_feedforward=16, dropout=0.1, batch_size=1,
        max_epochs=2, early_stopping_patience=1, spectral_dim=1,
    )
    windows = np.full((n_validation, 2), -1, dtype=np.int64)
    windows[probe.TARGET_ROW] = [probe.TARGET_ROW - 1, probe.TARGET_ROW]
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
        node_ids=np.arange(n_nodes, dtype=np.int64),
    )
    model = worker._new_model(probe.DECODER_ID, settings, structure)  # noqa: SLF001
    spectral, graph = worker._checkpoint_structure(structure)  # noqa: SLF001
    checkpoint = {
        "schema": worker.TRAINING_RECORD_SCHEMA,
        "architecture_id": worker.ARCHITECTURE_ID,
        "decoder_id": probe.DECODER_ID,
        "model_seed": probe.MODEL_SEED,
        "k": probe.K,
        "settings": asdict(settings),
        "model_state_dict": model.state_dict(),
        "spectral_node_features": spectral,
        "graph_support_csr": graph,
        "graph_operator_sha256": structure.graph_operator_sha256,
    }
    stream = io.BytesIO()
    torch.save(checkpoint, stream)

    restores: list[int] = []
    rows_seen: list[np.ndarray] = []
    forwards: list[tuple[bool, bool]] = []
    original_restore = worker._restore_checkpoint_model  # noqa: SLF001
    original_batch = worker._window_batch  # noqa: SLF001
    original_forward = worker.CausalGraphTemporalTransformer.forward
    original_graph_mm = graph_module.sparse_graph_mm

    def record_restore(*args, **kwargs):
        restores.append(1)
        return original_restore(*args, **kwargs)

    def record_batch(*args, **kwargs):
        rows_seen.append(args[4].copy())
        return original_batch(*args, **kwargs)

    def record_forward(self, *args):
        forwards.append((self.training, torch.is_grad_enabled()))
        return original_forward(self, *args)

    def reject_sparse_mm(*_args, **_kwargs):
        pytest.fail("formal 2-D sparse.mm ran inside candidate model")

    monkeypatch.setattr(worker, "_restore_checkpoint_model", record_restore)
    monkeypatch.setattr(worker, "_window_batch", record_batch)
    monkeypatch.setattr(worker.CausalGraphTemporalTransformer, "forward", record_forward)
    monkeypatch.setattr(torch.sparse, "mm", reject_sparse_mm)

    report = probe.execute_probe(
        inputs=inputs, structure=structure, checkpoint_bytes=stream.getvalue(),
        settings=settings, worker=worker, graph_module=graph_module,
        device=torch.device("cpu"),
    )

    assert graph_module.sparse_graph_mm is original_graph_mm
    assert len(restores) == len(rows_seen) == 1
    np.testing.assert_array_equal(rows_seen[0], [probe.TARGET_ROW])
    assert forwards == [(False, False), (False, False), (True, True), (True, True)]
    assert report["eval_forward_repeat"] == {
        "feasible": True, "finite": True, "bitwise_equal": True, "max_scaled_difference": 0.0,
    }
    assert report["train_forward_repeat"]["finite"] is True
    assert report["train_forward_repeat"]["bitwise_equal"] is True
    assert report["input_gradient_repeat"] == {
        "feasible": True, "finite": True, "bitwise_equal": True, "max_scaled_difference": 0.0,
    }
    assert report["parameter_gradient_repeat"] == {
        "feasible": True, "finite": True, "bitwise_equal": True, "max_scaled_difference": 0.0,
    }
    assert "worst_shape" not in report
