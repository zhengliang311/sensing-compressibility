"""Focused no-training checks for the seed-1 k=435 checkpoint replay."""

from __future__ import annotations

import io
from dataclasses import asdict
from types import SimpleNamespace

import numpy as np
import scipy.sparse as sp
import torch

from scripts.revision import stage2_seed1_k435_checkpoint_replay_diagnostic as diagnostic
from scripts.revision import stage2_train_only_transformer_file_worker as worker


def _synthetic_checkpoint() -> tuple[bytes, worker.PreparedStructure, worker.TrainingSettings]:
    n_nodes = diagnostic.K + 1
    settings = worker.TrainingSettings(
        history_steps=2,
        d_model=8,
        n_heads=2,
        n_layers=1,
        dim_feedforward=16,
        dropout=0.0,
        batch_size=2,
        max_epochs=2,
        early_stopping_patience=1,
        spectral_dim=1,
    )
    structure = worker.PreparedStructure(
        time_features_train=np.zeros((2, 4), dtype=np.float32),
        time_features_validation=np.zeros((2, 4), dtype=np.float32),
        train_windows=np.zeros((2, 2), dtype=np.int64),
        validation_windows=np.zeros((2, 2), dtype=np.int64),
        spectral_node_features=np.zeros((n_nodes, 1), dtype=np.float32),
        graph_support=sp.eye(n_nodes, format="csr", dtype=np.float32),
        graph_operator_sha256="synthetic_training_graph",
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
    return stream.getvalue(), structure, settings


def test_replay_uses_same_model_twice_then_fresh_restore(monkeypatch) -> None:
    checkpoint_bytes, structure, settings = _synthetic_checkpoint()
    n_nodes = diagnostic.K + 1
    inputs = SimpleNamespace(
        complete_ranking=np.arange(n_nodes, dtype=np.int64),
        validation_time_axis=np.asarray([100, 200], dtype=np.int64),
        node_ids=np.arange(1000, 1000 + n_nodes, dtype=np.int64),
    )
    reference = np.zeros((2, n_nodes), dtype=np.float64)
    same_model = reference.copy()
    same_model[0, 1] = 1.0
    fresh_model = reference.copy()
    fresh_model[1, 3] = 2.0
    predictions = iter((reference, same_model, fresh_model))
    models: list[object] = []
    compared: list[tuple[np.ndarray, np.ndarray]] = []

    def fake_predict(model: object, *_args: object, **_kwargs: object) -> np.ndarray:
        models.append(model)
        return next(predictions)

    def injected_reporter(left: np.ndarray, right: np.ndarray, _inputs: object) -> dict[str, float]:
        compared.append((left, right))
        return {"max_scaled_difference": float(np.max(np.abs(left - right)))}

    monkeypatch.setattr(worker, "_predict_validation", fake_predict)
    monkeypatch.setattr(diagnostic, "_difference_summary", injected_reporter)
    report = diagnostic.execute_replay(
        inputs=inputs,
        structure=structure,
        checkpoint_bytes=checkpoint_bytes,
        settings=settings,
        worker=worker,
        device=torch.device("cpu"),
    )

    assert models[0] is models[1]
    assert models[2] is not models[0]
    assert len(compared) == 2
    assert compared[0][0] is reference and compared[0][1] is same_model
    assert compared[1][0] is reference and compared[1][1] is fresh_model
    assert report["same_model"]["max_scaled_difference"] == 1.0
    assert report["fresh_model"]["max_scaled_difference"] == 2.0
    assert report["diagnostic_only"] is True
    assert report["scientific_result"] is False
    assert report["limitation"] == "failed_k468_checkpoint_was_not_published"


def test_difference_summary_identifies_original_unit_scaled_maximum() -> None:
    inputs = SimpleNamespace(
        validation_time_axis=np.asarray([100, 200], dtype=np.int64),
        node_ids=np.asarray([11, 12], dtype=np.int64),
    )
    reference = np.asarray([[100.0, 2.0], [3.0, 4.0]], dtype=np.float64)
    comparison = np.asarray([[101.0, 2.1], [3.0, 4.0]], dtype=np.float64)
    report = diagnostic._difference_summary(reference, comparison, inputs)  # noqa: SLF001

    assert report["max_scaled_difference"] == np.abs(2.1 - 2.0) / 2.1
    assert report["absolute_difference_at_max_scaled"] == np.abs(2.1 - 2.0)
    assert report["validation_row"] == 0
    assert report["node_index"] == 1
    assert report["timestamp_us"] == 100
    assert report["detector_id"] == 12
