"""CPU contract tests for the fixed-hidden sparse-bmm GPU probe."""

from __future__ import annotations

import io
from dataclasses import asdict
from types import SimpleNamespace

import numpy as np
import pytest
import scipy.sparse as sp
import torch

from scripts.revision import stage2_seed1_k435_sparse_bmm_probe as probe
from scripts.revision import stage2_train_only_transformer_file_worker as worker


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
def test_cli_rejects_non_slurm_or_non_single_gpu(monkeypatch, capsys, host, job, visible, count, expected) -> None:
    monkeypatch.setattr(probe.socket, "gethostname", lambda: host)
    monkeypatch.setenv("SLURM_JOB_ID", job)
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", visible)
    monkeypatch.setattr(probe.torch.cuda, "is_available", lambda: True)
    monkeypatch.setattr(probe.torch.cuda, "device_count", lambda: count)

    with pytest.raises(SystemExit) as exc:
        probe.main(_cli_args())

    assert exc.value.code == 2
    assert expected in capsys.readouterr().err


def test_scaled_comparison_is_bitwise_and_finite() -> None:
    first = torch.tensor([100.0, 0.0], dtype=torch.float32)
    second = torch.tensor([101.0, -0.0], dtype=torch.float32)

    result = probe._comparison(first, second)  # noqa: SLF001

    assert result == {
        "finite": True,
        "bitwise_equal": False,
        "max_scaled_difference": pytest.approx(1.0 / 101.0),
    }


def test_sparse_bmm_operator_and_fixed_hidden_gradient_on_cpu() -> None:
    graph = torch.tensor([[0.5, 0.5], [1.0, 0.0]], dtype=torch.float32).to_sparse()
    hidden = torch.tensor([[[[1.0, 2.0], [3.0, 4.0]]]], dtype=torch.float32)
    flat = probe._flatten_hidden(hidden)  # noqa: SLF001

    assert torch.equal(probe._bmm(graph, flat), torch.sparse.mm(graph, flat))  # noqa: SLF001
    first = probe._input_gradient(graph, hidden)  # noqa: SLF001
    second = probe._input_gradient(graph, hidden)  # noqa: SLF001
    assert torch.isfinite(first).all()
    assert probe._comparison(first, second)["bitwise_equal"] is True  # noqa: SLF001


def test_probe_uses_one_restored_projection_and_does_not_gate_on_cross_operator_difference(monkeypatch) -> None:
    n_nodes = probe.K + 1
    n_validation = probe.TARGET_ROW + 1
    settings = worker.TrainingSettings(
        history_steps=2, d_model=8, n_heads=2, n_layers=1,
        dim_feedforward=16, dropout=0.0, batch_size=1,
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
    batch_rows: list[np.ndarray] = []
    projections: list[int] = []
    bmm_calls: list[int] = []
    restore = worker._restore_checkpoint_model  # noqa: SLF001
    window_batch = worker._window_batch  # noqa: SLF001
    bmm = probe._bmm  # noqa: SLF001

    def record_restore(*args, **kwargs):
        restores.append(1)
        restored = restore(*args, **kwargs)
        restored[0].input_projection.register_forward_hook(
            lambda *_args: projections.append(1)
        )
        return restored

    def record_batch(*args, **kwargs):
        batch_rows.append(args[4].copy())
        return window_batch(*args, **kwargs)

    def shifted_bmm(graph, flat):
        bmm_calls.append(1)
        return bmm(graph, flat) + 1.0

    monkeypatch.setattr(worker, "_restore_checkpoint_model", record_restore)
    monkeypatch.setattr(worker, "_window_batch", record_batch)
    monkeypatch.setattr(probe, "_bmm", shifted_bmm)
    monkeypatch.setattr(worker.CausalGraphTemporalTransformer, "forward", lambda *_args: pytest.fail("full model forward ran"))

    report = probe.execute_probe(
        inputs=inputs, structure=structure, checkpoint_bytes=stream.getvalue(),
        settings=settings, worker=worker, device=torch.device("cpu"),
    )

    assert len(restores) == len(batch_rows) == len(projections) == 1
    np.testing.assert_array_equal(batch_rows[0], [probe.TARGET_ROW])
    assert len(bmm_calls) == 4
    assert report["sparse_mm_repeat"]["bitwise_equal"] is True
    assert report["sparse_bmm"]["repeat"]["bitwise_equal"] is True
    assert report["cross_operator"]["max_scaled_difference"] > 0.0
    assert report["cross_operator"]["role"] == "numerical_equivalence_context_only"
    assert report["bmm_input_gradient"]["feasible"] is True
    assert report["bmm_input_gradient"]["repeat"]["finite"] is True
    assert report["bmm_input_gradient"]["repeat"]["bitwise_equal"] is True
