"""Preparation-only frozen PeMS L1 neural restore/inference interface.

Each seed's raw original-unit predictions are returned separately. Service
metrics must later be computed per seed before their prescribed aggregation.
The caller supplies existing accepted settings/structure/checkpoint bytes and
retained contemporaneous measurements only. No fitting, tuning or target input
is provided. Actual source/runtime/input binding, final deployment selection,
same-namespace integration and allocation-local root authority remain missing.
This module has no file loader, launcher, publication or execution authority.
"""

from __future__ import annotations

import re
import socket
from collections.abc import Mapping
from dataclasses import dataclass, fields
from typing import Any


class FrozenTransformerError(ValueError):
    """Fixed reconstruction inputs or execution context differ."""


@dataclass(frozen=True, slots=True)
class FrozenTransformerAssets:
    """Existing frozen node/preprocessing and arm-specific inference assets."""

    node_ids: object
    complete_ranking: object
    training_center_transformed: object
    training_scale_transformed: object
    spectral_node_features: object
    graph_support: object
    graph_operator_sha256: str | None
    nominal_step_us: int
    settings: Mapping[str, object]
    decoder_id: str


@dataclass(frozen=True, slots=True)
class FrozenTransformerInput:
    """One selected prefix; no unretained measurement or target field."""

    k: int
    selected_node_indices: object
    selected_model_input_z: object
    selected_observation_mask: object
    timestamps_us: object


def assert_gpu_compute_context() -> str:
    from scripts.revision.hpc_compute_guard import assert_slurm_compute_context

    node = assert_slurm_compute_context()
    if node != "node007" or socket.gethostname().split(".", 1)[0] != node:
        raise FrozenTransformerError("neural inference requires matching Slurm node007")
    return node


def _numerical_modules() -> tuple[Any, Any, Any, Any]:
    import numpy as np
    import scipy.sparse as sp
    import torch
    from scripts.revision import stage2_train_only_transformer_file_worker as worker

    return np, sp, torch, worker


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise FrozenTransformerError(message)


def _array(np: Any, value: object, dtype: object, ndim: int, label: str) -> Any:
    _require(type(value) is np.ndarray and value.dtype == np.dtype(dtype), f"{label} dtype differs")
    _require(value.ndim == ndim, f"{label} dimension differs")
    if value.dtype.kind == "f":
        _require(bool(np.all(np.isfinite(value))), f"{label} contains non-finite values")
    return value


def predict_frozen_transformer(
    assets: FrozenTransformerAssets,
    inputs: FrozenTransformerInput,
    checkpoints: Mapping[int, bytes],
) -> dict[int, Any]:
    """Restore five seeds on CUDA:0 and return separate raw [T,N] predictions.

    Only this partition supplies the causal windows. Original helper fields
    named 'validation' carry those inference windows, not validation targets.
    Empty training arrays provide the fixed four-column model dimension only.
    The future allocation must separately enforce the approved memory limit.
    """

    assert_gpu_compute_context()
    np, sp, torch, worker = _numerical_modules()
    _require(torch.cuda.is_available() and torch.cuda.device_count() == 1, "exactly one visible CUDA device is required")
    _require(type(assets) is FrozenTransformerAssets and type(inputs) is FrozenTransformerInput, "record types differ")
    _require(assets.decoder_id in worker.DECODER_IDS, "decoder arm differs")
    _require(isinstance(assets.settings, Mapping), "complete original settings mapping is required")
    _require(set(assets.settings) == {field.name for field in fields(worker.TrainingSettings)}, "settings fields differ from the complete original settings")
    settings = worker.TrainingSettings(**dict(assets.settings))
    _require(isinstance(checkpoints, Mapping) and set(checkpoints) == set(range(5)), "checkpoint seeds must be exactly 0..4")
    _require(all(type(seed) is int and type(body) is bytes and body for seed, body in checkpoints.items()), "checkpoint seed/byte records differ")

    nodes = _array(np, assets.node_ids, np.int64, 1, "node ids")
    ranking = _array(np, assets.complete_ranking, np.int64, 1, "ranking")
    center = _array(np, assets.training_center_transformed, np.float64, 1, "training center")
    scale = _array(np, assets.training_scale_transformed, np.float64, 1, "training scale")
    n_nodes = len(nodes)
    _require(n_nodes == worker.PEMS_L1_NODE_COUNT and len(np.unique(nodes)) == n_nodes, "PeMS L1 node axis differs")
    _require(ranking.shape == center.shape == scale.shape == nodes.shape, "frozen node axes differ")
    _require(np.array_equal(np.sort(ranking), np.arange(n_nodes, dtype=np.int64)), "ranking is not a complete permutation")
    _require(bool(np.all(scale > 0.0)), "training scale must remain positive")
    _require(type(inputs.k) is int and 0 < inputs.k < n_nodes, "selected k differs")
    prefix = _array(np, inputs.selected_node_indices, np.int64, 1, "selected indices")
    selected = _array(np, inputs.selected_model_input_z, np.float64, 2, "selected input")
    mask = _array(np, inputs.selected_observation_mask, np.bool_, 2, "selected mask")
    ticks = _array(np, inputs.timestamps_us, np.int64, 1, "partition timestamps")
    _require(prefix.shape == (inputs.k,) and np.array_equal(prefix, ranking[: inputs.k]), "selected indices differ from the frozen prefix")
    _require(len(ticks) > 0 and selected.shape == mask.shape == (len(ticks), inputs.k), "selected input must share [T,k] axes")
    _require(type(assets.nominal_step_us) is int and assets.nominal_step_us > 0, "frozen time step differs")
    spectral = _array(np, assets.spectral_node_features, np.float32, 2, "spectral features")
    _require(spectral.shape[0] == n_nodes, "spectral node axis differs")
    if assets.decoder_id == "true_none":
        _require(spectral.shape[1] == 0, "true_none must retain zero spectral columns")
    else:
        _require(0 < spectral.shape[1] <= settings.spectral_dim, "frozen spectral width differs")
    graph = assets.graph_support
    if assets.decoder_id == "train_only_graph_support":
        _require(type(graph) is sp.csr_matrix and graph.dtype == np.dtype(np.float32), "graph support must remain float32 CSR")
        _require(graph.shape == (n_nodes, n_nodes) and bool(np.all(np.isfinite(graph.data))), "graph support axes or values differ")
        _require(type(assets.graph_operator_sha256) is str and re.fullmatch(r"[0-9a-f]{64}", assets.graph_operator_sha256) is not None, "existing graph operator identity is required")
    else:
        _require(graph is None and assets.graph_operator_sha256 is None, "graph-free arm must remain graph-free")

    times = worker.frozen_time_features(ticks)
    windows = worker.causal_window_indices(ticks, history_steps=settings.history_steps, nominal_step_us=assets.nominal_step_us)
    deployment = worker.deployment_mask_from_prefix(ranking, k=inputs.k)
    values = np.zeros((len(ticks), n_nodes), dtype=np.float64)
    available = np.zeros_like(values, dtype=np.bool_)
    values[:, prefix] = np.where(mask, selected, 0.0)
    available[:, prefix] = mask
    structure = worker.PreparedStructure(
        time_features_train=np.empty((0, 4), dtype=np.float32),
        time_features_validation=times,
        train_windows=np.empty((0, settings.history_steps), dtype=np.int64),
        validation_windows=windows,
        spectral_node_features=spectral,
        graph_support=graph,
        graph_operator_sha256=assets.graph_operator_sha256,
    )
    device = torch.device("cuda:0")
    rows = np.arange(len(ticks), dtype=np.int64)
    predictions: dict[int, Any] = {}
    for seed in range(5):
        worker.configure_determinism(seed)
        model, restored_spectral, restored_graph = worker._restore_checkpoint_model(
            checkpoints[seed], decoder_id=assets.decoder_id, model_seed=seed,
            k=inputs.k, settings=settings, structure=structure, device=device,
        )
        model.eval()
        batches = []
        with torch.no_grad():
            for start in range(0, len(rows), settings.batch_size):
                values_batch, mask_batch, time_batch = worker._window_batch(
                    values, available, times, windows,
                    rows[start : start + settings.batch_size], deployment,
                )
                normalized = model(
                    torch.as_tensor(values_batch, dtype=torch.float32, device=device),
                    torch.as_tensor(mask_batch, dtype=torch.bool, device=device),
                    torch.as_tensor(deployment, dtype=torch.bool, device=device),
                    torch.as_tensor(time_batch, dtype=torch.float32, device=device),
                    restored_spectral, restored_graph,
                )[:, -1, :]
                batches.append(normalized.detach().cpu().numpy())
        normalized = np.ascontiguousarray(np.concatenate(batches, axis=0), dtype=np.float32)
        predictions[seed] = worker._inverse_original(normalized, center=center, scale=scale)
        del model, restored_spectral, restored_graph
    return predictions


__all__ = ["FrozenTransformerAssets", "FrozenTransformerInput", "FrozenTransformerError", "predict_frozen_transformer"]
