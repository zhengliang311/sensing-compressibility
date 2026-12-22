"""Train one causal Stage 2 Transformer decoder/seed shard over the formal grid.

One invocation owns exactly one decoder arm and one seed.  By default it trains
a separate model for every Stage 1 ranking prefix in the formal dual retention
grid; an explicit coarse phase runs only the eight prespecified q-grid prefixes.
It reads only the materialized training and validation-visible partitions.  The
published predictions are raw decoder estimates in original units, before the
service evaluator substitutes observed retained measurements.

Running without ``--run`` is a zero-I/O plan.  Scientific execution is limited
to CUDA on ``node007`` and begins with a worst-shape forward/backward probe.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import random
import re
import socket
import sys
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from dataclasses import field as dataclass_field
from pathlib import Path
from typing import Any

import numpy as np
import scipy.sparse as sp
import torch

# Direct-file execution starts with ``scripts/revision`` on ``sys.path`` rather
# than the repository root.  Add the fixed source-tree root before importing
# project packages; module execution is unchanged.
REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts.revision import stage2_actionable_node_bandwidth as actionable  # noqa: E402, I001
from scripts.revision import stage2_retention_service_validation as service_core  # noqa: E402
from scripts.revision import (  # noqa: E402
    stage2_train_only_sample_lmmse_file_worker as input_core,
)
from scripts.revision import stage2_transformer_validation_contract as transformer_contract  # noqa: E402
from scripts.revision import stage2_validation_curve_resample_bundle as bundle_core  # noqa: E402
from sensingcompress.nn.causal_graph_temporal_transformer import (  # noqa: E402
    DECODER_IDS,
    CausalGraphTemporalTransformer,
)

SCHEMA = "stage2_train_only_transformer_file_worker_v1"
INVENTORY_SCHEMA = "stage2_validation_prediction_artifact_inventory_v1"
TRAINING_RECORD_SCHEMA = "stage2_transformer_budget_training_record_v2"
ARCHITECTURE_ID = "causal_same_tick_graph_temporal_transformer_v1"
RESTORE_FLOAT32_ROUNDOFF_MULTIPLIER = 64.0
RESTORE_SCALED_TOLERANCE = RESTORE_FLOAT32_ROUNDOFF_MULTIPLIER * float(np.finfo(np.float32).eps)
MODEL_SEEDS = tuple(service_core.DEFAULT_MODEL_SEEDS)
NODE007 = re.compile(r"node007\Z")
NORMALIZED_LAPLACIAN_FILENAME = "normalized_laplacian.npz"
DEFAULT_HISTORY_STEPS = 12
DEFAULT_TRAIN_STRIDE = 1
DEFAULT_D_MODEL = 64
DEFAULT_N_HEADS = 4
DEFAULT_N_LAYERS = 3
DEFAULT_DIM_FEEDFORWARD = 128
DEFAULT_DROPOUT = 0.1
DEFAULT_BATCH_SIZE = 16
DEFAULT_MAX_EPOCHS = 100
DEFAULT_PATIENCE = 12
DEFAULT_LEARNING_RATE = 1e-3
DEFAULT_WEIGHT_DECAY = 1e-4
DEFAULT_GRADIENT_CLIP_NORM = 1.0
DEFAULT_ARTIFICIAL_MASK_FRACTION = 0.2
DEFAULT_SPECTRAL_DIM = 16
BUDGET_MODE_ALL = "all"
BUDGET_MODE_COARSE_Q = "coarse_q"
BUDGET_MODES = (BUDGET_MODE_ALL, BUDGET_MODE_COARSE_Q)
PEMS_L1_SCALE_ID = "pems_d4_all_mainline_L1"
PEMS_L1_NODE_COUNT = 935
PEMS_L1_COARSE_Q_BUDGETS = (19, 47, 94, 140, 187, 281, 468, 655)


class TransformerWorkerError(RuntimeError):
    """The requested shard cannot satisfy the Stage 2 scientific contract."""


class RestorationValidationError(TransformerWorkerError):
    """A serialized checkpoint restored exactly but its prediction exceeded tolerance."""

    def __init__(self, diagnostics: Mapping[str, Any]) -> None:
        self.diagnostics = dict(diagnostics)
        super().__init__(
            "restored checkpoint exceeds the prespecified float32 roundoff tolerance: "
            f"prediction_scaled={self.diagnostics['prediction_max_scaled_difference']:.17g}, "
            f"rmse_scaled={self.diagnostics['rmse_scaled_difference']:.17g}, "
            f"tolerance={self.diagnostics['scaled_tolerance']:.17g}"
        )


@dataclass(frozen=True, slots=True)
class TrainingSettings:
    history_steps: int = DEFAULT_HISTORY_STEPS
    train_stride: int = DEFAULT_TRAIN_STRIDE
    d_model: int = DEFAULT_D_MODEL
    n_heads: int = DEFAULT_N_HEADS
    n_layers: int = DEFAULT_N_LAYERS
    dim_feedforward: int = DEFAULT_DIM_FEEDFORWARD
    dropout: float = DEFAULT_DROPOUT
    batch_size: int = DEFAULT_BATCH_SIZE
    max_epochs: int = DEFAULT_MAX_EPOCHS
    early_stopping_patience: int = DEFAULT_PATIENCE
    learning_rate: float = DEFAULT_LEARNING_RATE
    weight_decay: float = DEFAULT_WEIGHT_DECAY
    gradient_clip_norm: float = DEFAULT_GRADIENT_CLIP_NORM
    artificial_mask_fraction: float = DEFAULT_ARTIFICIAL_MASK_FRACTION
    spectral_dim: int = DEFAULT_SPECTRAL_DIM

    def __post_init__(self) -> None:
        # Reuse the already reviewed hyperparameter contract.  Concurrent
        # reconstruction emits one target tick per causal input window.
        transformer_contract.TransformerHyperparameters(
            history_steps=self.history_steps,
            prediction_horizon=1,
            train_stride=self.train_stride,
            validation_stride=1,
            validation_every_epochs=1,
            d_model=self.d_model,
            n_heads=self.n_heads,
            n_layers=self.n_layers,
            dim_feedforward=self.dim_feedforward,
            dropout=self.dropout,
            batch_size=self.batch_size,
            max_epochs=self.max_epochs,
            early_stopping_patience=self.early_stopping_patience,
            learning_rate=self.learning_rate,
            weight_decay=self.weight_decay,
            gradient_clip_norm=self.gradient_clip_norm,
            artificial_mask_fraction=self.artificial_mask_fraction,
        )
        if type(self.spectral_dim) is not int or self.spectral_dim <= 0:
            raise TransformerWorkerError("spectral_dim must be a positive integer")


@dataclass(frozen=True, slots=True)
class PreparedStructure:
    time_features_train: np.ndarray
    time_features_validation: np.ndarray
    train_windows: np.ndarray
    validation_windows: np.ndarray
    spectral_node_features: np.ndarray
    graph_support: sp.csr_matrix | None
    graph_operator_sha256: str | None


@dataclass(frozen=True, slots=True)
class TrainedBudget:
    prediction_original: np.ndarray
    checkpoint_bytes: bytes
    best_epoch: int
    best_validation_rmse_original: float
    completed_epochs: int
    training_history: list[dict[str, float | int]]
    parameter_count: int
    restoration_validation: dict[str, Any] = dataclass_field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ReusableBudgetArtifacts:
    record: dict[str, Any]
    checkpoint_path: Path
    metadata_path: Path
    payload_path: Path


ARTIFACT_RECORD_KEYS = {
    "artifact_identity_sha256",
    "best_epoch",
    "best_validation_rmse_original",
    "checkpoint_file_sha256",
    "checkpoint_path",
    "completed_epochs",
    "k",
    "metadata_file_sha256",
    "metadata_path",
    "model_seed",
    "parameter_count",
    "payload_file_sha256",
    "payload_path",
    "prefix_sha256",
    "realized_n_s_over_K_op",
    "realized_q",
    "training_history",
}
ARTIFACT_RECORD_KEYS_WITH_RESTORATION = ARTIFACT_RECORD_KEYS | {"restoration_validation"}


def _canonical_bytes(value: Mapping[str, Any]) -> bytes:
    return bundle_core.canonical_json_bytes(dict(value))


def _write_exclusive(path: Path, payload: bytes) -> str:
    try:
        with path.open("xb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError as exc:
        raise TransformerWorkerError(f"output already exists: {path}") from exc
    return hashlib.sha256(payload).hexdigest()


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
    except OSError as exc:
        raise TransformerWorkerError(f"cannot read reuse source file: {path}") from exc
    return digest.hexdigest()


def _hardlink_exclusive(source: Path, destination: Path) -> None:
    try:
        os.link(source, destination)
    except FileExistsError as exc:
        raise TransformerWorkerError(f"output already exists: {destination}") from exc
    except OSError as exc:
        raise TransformerWorkerError(
            f"cannot hardlink validated coarse artifact: {source}"
        ) from exc


def _npz_bytes(artifact: Mapping[str, Any]) -> bytes:
    stream = io.BytesIO()
    np.savez_compressed(
        stream,
        observation_mask=artifact["observation_mask"],
        prediction_original=artifact["prediction_original"],
        training_reference_mean_original=artifact["training_reference_mean_original"],
        true_original=artifact["true_original"],
    )
    return stream.getvalue()


def _seed64(*parts: object) -> int:
    body = "\0".join(str(part) for part in parts).encode("utf-8")
    return int.from_bytes(hashlib.sha256(body).digest()[:8], "little", signed=False)


def configure_determinism(seed: int) -> None:
    """Configure the deterministic float32 execution required by the worker."""

    if seed not in MODEL_SEEDS:
        raise TransformerWorkerError(f"model seed must be one of {MODEL_SEEDS}")
    os.environ["CUBLAS_WORKSPACE_CONFIG"] = ":4096:8"
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    torch.use_deterministic_algorithms(True)
    torch.set_deterministic_debug_mode("error")
    if hasattr(torch.backends, "cudnn"):
        torch.backends.cudnn.benchmark = False
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.allow_tf32 = False
    if hasattr(torch.backends, "cuda") and hasattr(torch.backends.cuda, "matmul"):
        torch.backends.cuda.matmul.allow_tf32 = False


def frozen_time_features(timestamps_us: np.ndarray) -> np.ndarray:
    """Return deterministic time-of-day and day-of-week cyclic coordinates."""

    ticks = np.asarray(timestamps_us)
    if ticks.dtype != np.dtype(np.int64) or ticks.ndim != 1 or len(ticks) == 0:
        raise TransformerWorkerError("timestamps must be a non-empty int64 vector")
    seconds = np.floor_divide(ticks, 1_000_000)
    day = np.floor_divide(seconds, 86_400)
    second_of_day = np.mod(seconds, 86_400).astype(np.float64)
    # 1970-01-01 was Thursday; Monday is zero.
    day_of_week = np.mod(day + 3, 7).astype(np.float64)
    result = np.column_stack(
        (
            np.sin(2.0 * np.pi * second_of_day / 86_400.0),
            np.cos(2.0 * np.pi * second_of_day / 86_400.0),
            np.sin(2.0 * np.pi * day_of_week / 7.0),
            np.cos(2.0 * np.pi * day_of_week / 7.0),
        )
    ).astype(np.float32)
    return np.ascontiguousarray(result)


def causal_window_indices(
    timestamps_us: np.ndarray,
    *,
    history_steps: int,
    nominal_step_us: int,
) -> np.ndarray:
    """Index left-padded causal windows without crossing a temporal gap."""

    ticks = np.asarray(timestamps_us)
    if (
        ticks.dtype != np.dtype(np.int64)
        or ticks.ndim != 1
        or len(ticks) == 0
        or type(history_steps) is not int
        or history_steps <= 0
        or type(nominal_step_us) is not int
        or nominal_step_us <= 0
    ):
        raise TransformerWorkerError("causal-window arguments are invalid")
    if np.any(ticks[1:] <= ticks[:-1]):
        raise TransformerWorkerError("timestamps must be strictly increasing")
    result = np.full((len(ticks), history_steps), -1, dtype=np.int64)
    segment_start = 0
    for target in range(len(ticks)):
        if target and int(ticks[target] - ticks[target - 1]) != nominal_step_us:
            segment_start = target
        source_start = max(segment_start, target - history_steps + 1)
        source = np.arange(source_start, target + 1, dtype=np.int64)
        result[target, history_steps - len(source) :] = source
    return result


def deployment_mask_from_prefix(
    complete_ranking: np.ndarray,
    *,
    k: int,
) -> np.ndarray:
    ranking = np.asarray(complete_ranking)
    if (
        ranking.dtype != np.dtype(np.int64)
        or ranking.ndim != 1
        or not 0 < k < len(ranking)
        or not np.array_equal(np.sort(ranking), np.arange(len(ranking)))
    ):
        raise TransformerWorkerError("Stage 1 ranking prefix is invalid")
    result = np.zeros(len(ranking), dtype=np.bool_)
    result[ranking[:k]] = True
    return result


def _window_batch(
    values_z: np.ndarray,
    real_mask: np.ndarray,
    time_features: np.ndarray,
    windows: np.ndarray,
    target_rows: np.ndarray,
    deployment_mask: np.ndarray,
    *,
    artificially_hidden_target: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    selected_windows = windows[target_rows]
    valid = selected_windows >= 0
    safe = np.maximum(selected_windows, 0)
    values = np.asarray(values_z[safe], dtype=np.float32)
    observed = np.asarray(real_mask[safe], dtype=np.bool_)
    times = np.asarray(time_features[safe], dtype=np.float32)
    observed &= valid[:, :, None]
    times *= valid[:, :, None]
    available = observed & deployment_mask[None, None, :]
    if artificially_hidden_target is not None:
        if artificially_hidden_target.shape != (len(target_rows), values_z.shape[1]):
            raise TransformerWorkerError("artificial target-mask shape differs")
        available[:, -1, :] &= ~artificially_hidden_target
    values = np.where(available, values, 0.0).astype(np.float32, copy=False)
    return (
        np.ascontiguousarray(values),
        np.ascontiguousarray(available),
        np.ascontiguousarray(times),
    )


def artificial_target_mask(
    real_target_mask: np.ndarray,
    deployment_mask: np.ndarray,
    *,
    fraction: float,
    seed: int,
    k: int,
    epoch: int,
    batch_index: int,
) -> np.ndarray:
    """Hide a reproducible subset of retained, truly observed training targets."""

    candidates = np.asarray(real_target_mask, dtype=np.bool_) & deployment_mask[None, :]
    flat = np.flatnonzero(candidates.reshape(-1, order="C"))
    count = int(math.floor(float(fraction) * len(flat)))
    result = np.zeros(candidates.shape, dtype=np.bool_)
    if count:
        rng = np.random.default_rng(
            _seed64("stage2-transformer-artificial-mask-v1", seed, k, epoch, batch_index)
        )
        chosen = np.sort(rng.choice(flat, size=count, replace=False))
        result.reshape(-1, order="C")[chosen] = True
    return result


def _load_graph_support(
    guidance_manifest_path: Path,
    normalized_laplacian_path: Path,
    *,
    n_nodes: int,
) -> tuple[sp.csr_matrix, str]:
    try:
        manifest = json.loads(guidance_manifest_path.read_text(encoding="utf-8"))
        laplacian = sp.load_npz(normalized_laplacian_path)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise TransformerWorkerError("cannot load the training-only graph operator") from exc
    actionable_record = manifest.get("actionable_bandwidth")
    if not isinstance(actionable_record, Mapping):
        raise TransformerWorkerError("guidance manifest lacks actionable bandwidth")
    expected = actionable_record.get("operator_sha256")
    if type(expected) is not str:
        raise TransformerWorkerError("guidance manifest lacks graph-operator identity")
    if (
        type(laplacian) is not sp.csr_matrix
        or laplacian.dtype != np.dtype(np.float64)
        or laplacian.shape != (n_nodes, n_nodes)
        or actionable.sparse_matrix_sha256(laplacian) != expected
    ):
        raise TransformerWorkerError("normalized Laplacian differs from Stage 1 guidance")
    support = (sp.eye(n_nodes, format="csr", dtype=np.float64) - laplacian).tocsr()
    support.eliminate_zeros()
    if not np.all(np.isfinite(support.data)):
        raise TransformerWorkerError("graph support contains a non-finite value")
    return support.astype(np.float32), expected


def prepare_structure(
    inputs: input_core.LoadedInputs,
    *,
    decoder_id: str,
    settings: TrainingSettings,
    guidance_manifest_path: Path,
    normalized_laplacian_path: Path,
) -> PreparedStructure:
    if decoder_id not in DECODER_IDS:
        raise TransformerWorkerError(f"unsupported decoder: {decoder_id}")
    train_ticks = inputs.training_time_axis
    validation_ticks = inputs.validation_time_axis
    nominal_step_us = int(train_ticks[1] - train_ticks[0])
    if nominal_step_us <= 0 or np.any(np.diff(train_ticks) != nominal_step_us):
        raise TransformerWorkerError("training time grid must be regular")
    if len(validation_ticks) > 1 and np.any(np.diff(validation_ticks) != nominal_step_us):
        raise TransformerWorkerError("validation time grid differs from training")
    train_features = frozen_time_features(train_ticks)
    validation_features = frozen_time_features(validation_ticks)
    train_windows = causal_window_indices(
        train_ticks,
        history_steps=settings.history_steps,
        nominal_step_us=nominal_step_us,
    )
    validation_windows = causal_window_indices(
        validation_ticks,
        history_steps=settings.history_steps,
        nominal_step_us=nominal_step_us,
    )
    if decoder_id == "true_none":
        spectral = np.empty((len(inputs.node_ids), 0), dtype=np.float32)
    else:
        width = min(settings.spectral_dim, inputs.low_frequency_basis.shape[1])
        if width <= 0:
            raise TransformerWorkerError("Stage 1-guided decoder lacks a spectral basis")
        spectral = np.ascontiguousarray(
            inputs.low_frequency_basis[:, :width] * math.sqrt(len(inputs.node_ids)),
            dtype=np.float32,
        )
    support: sp.csr_matrix | None = None
    operator_sha: str | None = None
    if decoder_id == "train_only_graph_support":
        support, operator_sha = _load_graph_support(
            guidance_manifest_path,
            normalized_laplacian_path,
            n_nodes=len(inputs.node_ids),
        )
    return PreparedStructure(
        time_features_train=train_features,
        time_features_validation=validation_features,
        train_windows=train_windows,
        validation_windows=validation_windows,
        spectral_node_features=spectral,
        graph_support=support,
        graph_operator_sha256=operator_sha,
    )


def _torch_graph_support(
    support: sp.csr_matrix | None,
    *,
    device: torch.device,
) -> torch.Tensor | None:
    if support is None:
        return None
    coo = support.tocoo()
    indices = torch.as_tensor(np.vstack((coo.row, coo.col)), dtype=torch.long, device=device)
    values = torch.as_tensor(coo.data, dtype=torch.float32, device=device)
    return torch.sparse_coo_tensor(indices, values, coo.shape, device=device).coalesce()


def _checkpoint_graph_support(
    support: sp.csr_matrix | None,
) -> dict[str, Any] | None:
    if support is None:
        return None
    canonical = support.tocsr(copy=True)
    canonical.sort_indices()
    return {
        "format": "csr",
        "shape": [int(canonical.shape[0]), int(canonical.shape[1])],
        "indptr": torch.from_numpy(np.array(canonical.indptr, copy=True)),
        "indices": torch.from_numpy(np.array(canonical.indices, copy=True)),
        "data": torch.from_numpy(np.array(canonical.data, copy=True)),
    }


def _checkpoint_structure(
    structure: PreparedStructure,
) -> tuple[torch.Tensor, dict[str, Any] | None]:
    spectral = torch.from_numpy(np.ascontiguousarray(structure.spectral_node_features).copy())
    return spectral, _checkpoint_graph_support(structure.graph_support)


def _restore_checkpoint_structure(
    checkpoint: Mapping[str, Any],
    *,
    expected: PreparedStructure,
) -> tuple[np.ndarray, sp.csr_matrix | None]:
    spectral_tensor = checkpoint.get("spectral_node_features")
    if not isinstance(spectral_tensor, torch.Tensor):
        raise TransformerWorkerError("checkpoint lacks spectral_node_features")
    spectral = np.ascontiguousarray(spectral_tensor.detach().cpu().numpy())
    if (
        spectral.dtype != expected.spectral_node_features.dtype
        or spectral.shape != expected.spectral_node_features.shape
        or not np.array_equal(spectral, expected.spectral_node_features)
    ):
        raise TransformerWorkerError("checkpoint spectral_node_features differ")

    stored_graph = checkpoint.get("graph_support_csr")
    if expected.graph_support is None:
        if stored_graph is not None:
            raise TransformerWorkerError("graph-free checkpoint contains graph_support_csr")
        return spectral, None
    if not isinstance(stored_graph, Mapping) or set(stored_graph) != {
        "format",
        "shape",
        "indptr",
        "indices",
        "data",
    }:
        raise TransformerWorkerError("checkpoint graph_support_csr is malformed")
    if stored_graph.get("format") != "csr":
        raise TransformerWorkerError("checkpoint graph support is not CSR")
    shape = stored_graph.get("shape")
    if shape != [int(expected.graph_support.shape[0]), int(expected.graph_support.shape[1])]:
        raise TransformerWorkerError("checkpoint graph support shape differs")
    arrays: dict[str, np.ndarray] = {}
    for name in ("indptr", "indices", "data"):
        value = stored_graph.get(name)
        if not isinstance(value, torch.Tensor):
            raise TransformerWorkerError(f"checkpoint graph support {name} is not a tensor")
        arrays[name] = np.ascontiguousarray(value.detach().cpu().numpy())
    expected_graph = expected.graph_support.tocsr(copy=True)
    expected_graph.sort_indices()
    if (
        arrays["indptr"].dtype != expected_graph.indptr.dtype
        or arrays["indices"].dtype != expected_graph.indices.dtype
        or arrays["data"].dtype != expected_graph.data.dtype
        or not np.array_equal(arrays["indptr"], expected_graph.indptr)
        or not np.array_equal(arrays["indices"], expected_graph.indices)
        or not np.array_equal(arrays["data"], expected_graph.data)
    ):
        raise TransformerWorkerError("checkpoint graph_support_csr differs")
    restored = sp.csr_matrix(
        (arrays["data"], arrays["indices"], arrays["indptr"]),
        shape=tuple(shape),
        copy=True,
    )
    return spectral, restored


def _load_checkpoint_bytes(checkpoint_bytes: bytes) -> dict[str, Any]:
    try:
        value = torch.load(
            io.BytesIO(checkpoint_bytes),
            map_location="cpu",
            weights_only=True,
        )
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        raise TransformerWorkerError("serialized checkpoint cannot be loaded") from exc
    if not isinstance(value, dict):
        raise TransformerWorkerError("serialized checkpoint is not a mapping")
    return value


def _assert_state_dict_exact(
    model: CausalGraphTemporalTransformer,
    expected_state: Mapping[str, Any],
) -> None:
    actual_state = model.state_dict()
    if tuple(actual_state) != tuple(expected_state):
        raise TransformerWorkerError("restored checkpoint state keys differ")
    for name, actual in actual_state.items():
        expected = expected_state[name]
        if not isinstance(expected, torch.Tensor):
            raise TransformerWorkerError(f"checkpoint state tensor is malformed: {name}")
        expected_cpu = expected.detach().cpu()
        actual_cpu = actual.detach().cpu()
        if (
            actual_cpu.dtype != expected_cpu.dtype
            or actual_cpu.shape != expected_cpu.shape
            or not torch.equal(actual_cpu, expected_cpu)
        ):
            raise TransformerWorkerError(f"restored checkpoint state differs: {name}")


def _restore_checkpoint_model(
    checkpoint_bytes: bytes,
    *,
    decoder_id: str,
    model_seed: int,
    k: int,
    settings: TrainingSettings,
    structure: PreparedStructure,
    device: torch.device,
) -> tuple[CausalGraphTemporalTransformer, torch.Tensor, torch.Tensor | None]:
    checkpoint = _load_checkpoint_bytes(checkpoint_bytes)
    expected_identity = {
        "schema": TRAINING_RECORD_SCHEMA,
        "architecture_id": ARCHITECTURE_ID,
        "decoder_id": decoder_id,
        "model_seed": model_seed,
        "k": k,
        "settings": asdict(settings),
        "graph_operator_sha256": structure.graph_operator_sha256,
    }
    for name, expected in expected_identity.items():
        if checkpoint.get(name) != expected:
            raise TransformerWorkerError(f"serialized checkpoint identity differs: {name}")
    state = checkpoint.get("model_state_dict")
    if not isinstance(state, Mapping):
        raise TransformerWorkerError("serialized checkpoint lacks model_state_dict")
    spectral_np, graph_csr = _restore_checkpoint_structure(
        checkpoint,
        expected=structure,
    )
    restored_model = _new_model(decoder_id, settings, structure).to(device)
    try:
        restored_model.load_state_dict(state, strict=True)
    except RuntimeError as exc:
        raise TransformerWorkerError("strict checkpoint state load failed") from exc
    _assert_state_dict_exact(restored_model, state)
    spectral = torch.as_tensor(spectral_np, dtype=torch.float32, device=device)
    graph = _torch_graph_support(graph_csr, device=device)
    return restored_model, spectral, graph


def _restoration_diagnostics(
    reference_prediction: np.ndarray,
    restored_prediction: np.ndarray,
    *,
    reference_rmse: float,
    restored_rmse: float,
) -> dict[str, Any]:
    reference = np.ascontiguousarray(reference_prediction, dtype=np.float64)
    restored = np.ascontiguousarray(restored_prediction, dtype=np.float64)
    if reference.shape != restored.shape or not np.all(np.isfinite(restored)):
        raise TransformerWorkerError("restored checkpoint prediction is malformed")
    absolute = np.abs(restored - reference)
    relative_scale = np.maximum(
        np.maximum(np.abs(reference), np.abs(restored)),
        np.finfo(np.float32).tiny,
    )
    scaled = absolute / np.maximum(relative_scale, 1.0)
    metric_absolute = abs(restored_rmse - reference_rmse)
    metric_relative_scale = max(
        abs(reference_rmse),
        abs(restored_rmse),
        float(np.finfo(np.float32).tiny),
    )
    metric_scaled = metric_absolute / max(metric_relative_scale, 1.0)
    diagnostics = {
        "comparison_basis": ("64_times_float32_machine_epsilon_with_one_original_unit_scale_floor"),
        "float32_machine_epsilon": float(np.finfo(np.float32).eps),
        "roundoff_multiplier": RESTORE_FLOAT32_ROUNDOFF_MULTIPLIER,
        "scaled_tolerance": RESTORE_SCALED_TOLERANCE,
        "prediction_bitwise_equal": (
            reference.dtype == restored.dtype
            and reference.shape == restored.shape
            and reference.tobytes(order="C") == restored.tobytes(order="C")
        ),
        "prediction_max_abs_difference": float(np.max(absolute, initial=0.0)),
        "prediction_max_relative_difference": float(np.max(absolute / relative_scale, initial=0.0)),
        "prediction_max_scaled_difference": float(np.max(scaled, initial=0.0)),
        "selection_validation_rmse_original": float(reference_rmse),
        "restored_validation_rmse_original": float(restored_rmse),
        "rmse_bitwise_equal": (
            np.asarray(reference_rmse, dtype=np.float64).tobytes()
            == np.asarray(restored_rmse, dtype=np.float64).tobytes()
        ),
        "rmse_abs_difference": float(metric_absolute),
        "rmse_relative_difference": float(metric_absolute / metric_relative_scale),
        "rmse_scaled_difference": float(metric_scaled),
    }
    if (
        diagnostics["prediction_max_scaled_difference"] > RESTORE_SCALED_TOLERANCE
        or diagnostics["rmse_scaled_difference"] > RESTORE_SCALED_TOLERANCE
    ):
        diagnostics["validation_passed"] = False
        raise RestorationValidationError(diagnostics)
    diagnostics["validation_passed"] = True
    return diagnostics


def _new_model(
    decoder_id: str,
    settings: TrainingSettings,
    structure: PreparedStructure,
) -> CausalGraphTemporalTransformer:
    return CausalGraphTemporalTransformer(
        decoder_id=decoder_id,
        time_feature_dim=structure.time_features_train.shape[1],
        spectral_feature_dim=structure.spectral_node_features.shape[1],
        d_model=settings.d_model,
        n_heads=settings.n_heads,
        n_layers=settings.n_layers,
        dim_feedforward=settings.dim_feedforward,
        dropout=settings.dropout,
    )


def cuda_feasibility_probe(
    *,
    decoder_id: str,
    settings: TrainingSettings,
    structure: PreparedStructure,
    n_nodes: int,
    device: torch.device,
) -> dict[str, int | str]:
    """Run the exact worst training shape through CUDA forward and backward."""

    if device.type != "cuda" or not torch.cuda.is_available():
        raise TransformerWorkerError("Transformer execution requires available CUDA")
    try:
        torch.cuda.set_device(device)
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats(device)
        model = _new_model(decoder_id, settings, structure).to(device)
        graph = _torch_graph_support(structure.graph_support, device=device)
        spectral = torch.as_tensor(
            structure.spectral_node_features, dtype=torch.float32, device=device
        )
        values = torch.zeros(
            (settings.batch_size, settings.history_steps, n_nodes),
            dtype=torch.float32,
            device=device,
        )
        available = torch.zeros_like(values, dtype=torch.bool)
        deployment = torch.ones((n_nodes,), dtype=torch.bool, device=device)
        time_features = torch.zeros(
            (settings.batch_size, settings.history_steps, 4),
            dtype=torch.float32,
            device=device,
        )
        prediction = model(values, available, deployment, time_features, spectral, graph)
        loss = prediction[:, -1, :].square().mean()
        loss.backward()
        torch.cuda.synchronize(device)
        peak = int(torch.cuda.max_memory_allocated(device))
        parameters = int(sum(parameter.numel() for parameter in model.parameters()))
    except (RuntimeError, ValueError) as exc:
        torch.cuda.empty_cache()
        raise TransformerWorkerError("worst-shape CUDA forward/backward probe failed") from exc
    finally:
        torch.cuda.empty_cache()
    return {
        "device": str(device),
        "batch_size": settings.batch_size,
        "history_steps": settings.history_steps,
        "node_count": n_nodes,
        "parameter_count": parameters,
        "peak_allocated_bytes": peak,
    }


def _inverse_original(
    prediction_z: np.ndarray,
    *,
    center: np.ndarray,
    scale: np.ndarray,
) -> np.ndarray:
    with np.errstate(over="ignore", invalid="ignore"):
        prediction = np.expm1(prediction_z.astype(np.float64) * scale[None, :] + center[None, :])
    # Total flow is non-negative; this is a physical output projection, not
    # retained-measurement substitution.
    prediction = np.maximum(prediction, 0.0)
    if not np.all(np.isfinite(prediction)):
        raise TransformerWorkerError("decoder prediction is non-finite in original units")
    return np.ascontiguousarray(prediction, dtype=np.float64)


def _predict_validation(
    model: CausalGraphTemporalTransformer,
    inputs: input_core.LoadedInputs,
    structure: PreparedStructure,
    deployment: np.ndarray,
    *,
    settings: TrainingSettings,
    device: torch.device,
    graph: torch.Tensor | None,
    spectral: torch.Tensor,
) -> np.ndarray:
    model.eval()
    rows = np.arange(len(inputs.validation_time_axis), dtype=np.int64)
    batches: list[np.ndarray] = []
    with torch.no_grad():
        for start in range(0, len(rows), settings.batch_size):
            batch_rows = rows[start : start + settings.batch_size]
            values, available, times = _window_batch(
                inputs.validation_model_input_z,
                inputs.validation_observation_mask,
                structure.time_features_validation,
                structure.validation_windows,
                batch_rows,
                deployment,
            )
            prediction = model(
                torch.as_tensor(values, dtype=torch.float32, device=device),
                torch.as_tensor(available, dtype=torch.bool, device=device),
                torch.as_tensor(deployment, dtype=torch.bool, device=device),
                torch.as_tensor(times, dtype=torch.float32, device=device),
                spectral,
                graph,
            )[:, -1, :]
            batches.append(prediction.detach().cpu().numpy())
    normalized = np.ascontiguousarray(np.concatenate(batches, axis=0), dtype=np.float32)
    return _inverse_original(
        normalized,
        center=inputs.training_center_transformed,
        scale=inputs.training_scale_transformed,
    )


def _validation_rmse(
    prediction: np.ndarray,
    inputs: input_core.LoadedInputs,
    deployment: np.ndarray,
) -> float:
    target_mask = inputs.validation_observation_mask & ~deployment[None, :]
    if not np.any(target_mask):
        raise TransformerWorkerError("validation has no observed unretained target")
    residual = prediction[target_mask] - inputs.validation_target_original[target_mask]
    value = float(np.sqrt(np.mean(np.square(residual, dtype=np.float64), dtype=np.float64)))
    if not math.isfinite(value):
        raise TransformerWorkerError("validation RMSE is non-finite")
    return value


def train_budget(
    inputs: input_core.LoadedInputs,
    structure: PreparedStructure,
    *,
    decoder_id: str,
    model_seed: int,
    k: int,
    settings: TrainingSettings,
    device: torch.device,
) -> TrainedBudget:
    """Train and select one deployment-specific model using validation only."""

    configure_determinism(model_seed)
    deployment = deployment_mask_from_prefix(inputs.complete_ranking, k=k)
    model = _new_model(decoder_id, settings, structure).to(device)
    graph = _torch_graph_support(structure.graph_support, device=device)
    spectral = torch.as_tensor(structure.spectral_node_features, dtype=torch.float32, device=device)
    deployment_tensor = torch.as_tensor(deployment, dtype=torch.bool, device=device)
    optimizer = torch.optim.AdamW(
        model.parameters(),
        lr=settings.learning_rate,
        betas=(0.9, 0.999),
        eps=1e-8,
        weight_decay=settings.weight_decay,
        amsgrad=False,
        foreach=False,
        capturable=False,
        fused=False,
    )
    target_rows = np.arange(
        0, len(inputs.training_time_axis), settings.train_stride, dtype=np.int64
    )
    best_metric = math.inf
    best_epoch = 0
    best_state: dict[str, torch.Tensor] | None = None
    best_prediction: np.ndarray | None = None
    patience_count = 0
    history: list[dict[str, float | int]] = []
    completed_epochs = 0
    for epoch in range(1, settings.max_epochs + 1):
        model.train()
        order_rng = np.random.default_rng(
            _seed64("stage2-transformer-batch-order-v1", model_seed, k, epoch)
        )
        order = order_rng.permutation(target_rows)
        squared_error = 0.0
        target_count = 0
        for batch_index, start in enumerate(range(0, len(order), settings.batch_size)):
            rows = np.sort(order[start : start + settings.batch_size])
            real_target_mask = inputs.training_observation_mask[rows]
            hidden = artificial_target_mask(
                real_target_mask,
                deployment,
                fraction=settings.artificial_mask_fraction,
                seed=model_seed,
                k=k,
                epoch=epoch,
                batch_index=batch_index,
            )
            values, available, times = _window_batch(
                inputs.training_model_input_z,
                inputs.training_observation_mask,
                structure.time_features_train,
                structure.train_windows,
                rows,
                deployment,
                artificially_hidden_target=hidden,
            )
            loss_mask = real_target_mask & (~deployment[None, :] | hidden)
            if not np.any(loss_mask):
                raise TransformerWorkerError("training batch has no observed reconstruction target")
            targets = np.ascontiguousarray(inputs.training_model_input_z[rows], dtype=np.float32)
            optimizer.zero_grad(set_to_none=True)
            prediction = model(
                torch.as_tensor(values, dtype=torch.float32, device=device),
                torch.as_tensor(available, dtype=torch.bool, device=device),
                deployment_tensor,
                torch.as_tensor(times, dtype=torch.float32, device=device),
                spectral,
                graph,
            )[:, -1, :]
            targets_tensor = torch.as_tensor(targets, dtype=torch.float32, device=device)
            loss_mask_tensor = torch.as_tensor(loss_mask, dtype=torch.bool, device=device)
            residual = prediction[loss_mask_tensor] - targets_tensor[loss_mask_tensor]
            loss = residual.square().mean()
            if not bool(torch.isfinite(loss)):
                raise TransformerWorkerError("training loss is non-finite")
            loss.backward()
            gradient_norm = torch.nn.utils.clip_grad_norm_(
                model.parameters(), settings.gradient_clip_norm, error_if_nonfinite=True
            )
            if not bool(torch.isfinite(gradient_norm)):
                raise TransformerWorkerError("training gradient is non-finite")
            optimizer.step()
            squared_error += float(residual.detach().square().sum().cpu())
            target_count += int(residual.numel())
        if any(not bool(torch.isfinite(parameter).all()) for parameter in model.parameters()):
            raise TransformerWorkerError("model parameter became non-finite")
        training_rmse_z = math.sqrt(squared_error / target_count)
        validation_prediction = _predict_validation(
            model,
            inputs,
            structure,
            deployment,
            settings=settings,
            device=device,
            graph=graph,
            spectral=spectral,
        )
        validation_rmse = _validation_rmse(validation_prediction, inputs, deployment)
        history.append(
            {
                "epoch": epoch,
                "training_rmse_z": float(training_rmse_z),
                "validation_rmse_original": validation_rmse,
            }
        )
        completed_epochs = epoch
        if validation_rmse < best_metric:
            best_metric = validation_rmse
            best_epoch = epoch
            best_prediction = np.ascontiguousarray(validation_prediction.copy())
            best_state = {
                name: value.detach().cpu().clone() for name, value in model.state_dict().items()
            }
            patience_count = 0
        else:
            patience_count += 1
            if patience_count >= settings.early_stopping_patience:
                break
    if best_state is None or best_prediction is None or best_epoch <= 0:
        raise TransformerWorkerError("training did not produce a finite validation checkpoint")
    checkpoint_spectral, checkpoint_graph = _checkpoint_structure(structure)
    checkpoint = {
        "schema": TRAINING_RECORD_SCHEMA,
        "architecture_id": ARCHITECTURE_ID,
        "decoder_id": decoder_id,
        "model_seed": model_seed,
        "k": k,
        "best_epoch": best_epoch,
        "best_validation_rmse_original": best_metric,
        "settings": asdict(settings),
        "model_state_dict": best_state,
        "spectral_node_features": checkpoint_spectral,
        "graph_support_csr": checkpoint_graph,
        "graph_operator_sha256": structure.graph_operator_sha256,
    }
    probe_stream = io.BytesIO()
    torch.save(checkpoint, probe_stream)
    probe_model, probe_spectral, probe_graph = _restore_checkpoint_model(
        probe_stream.getvalue(),
        decoder_id=decoder_id,
        model_seed=model_seed,
        k=k,
        settings=settings,
        structure=structure,
        device=device,
    )
    probe_prediction = _predict_validation(
        probe_model,
        inputs,
        structure,
        deployment,
        settings=settings,
        device=device,
        graph=probe_graph,
        spectral=probe_spectral,
    )
    probe_metric = _validation_rmse(probe_prediction, inputs, deployment)
    try:
        restoration_validation = _restoration_diagnostics(
            best_prediction,
            probe_prediction,
            reference_rmse=best_metric,
            restored_rmse=probe_metric,
        )
    except RestorationValidationError as exc:
        diagnostics = dict(exc.diagnostics)
        diagnostics.update(
            {
                "failure_stage": "probe_serialized_checkpoint_restore",
                "model_state_dict_exact_after_strict_load": True,
                "spectral_node_features_exact_after_serialization": True,
                "graph_support_csr_exact_after_serialization": True,
                "fresh_model_restore": True,
                "probe_serialized_checkpoint_reloaded": True,
                "published_prediction_from_final_serialized_checkpoint": False,
            }
        )
        raise RestorationValidationError(diagnostics) from exc
    restoration_validation.update(
        {
            "model_state_dict_exact_after_strict_load": True,
            "spectral_node_features_exact_after_serialization": True,
            "graph_support_csr_exact_after_serialization": True,
            "fresh_model_restore": True,
            "probe_serialized_checkpoint_reloaded": True,
        }
    )
    checkpoint["restoration_validation"] = restoration_validation
    checkpoint_stream = io.BytesIO()
    torch.save(checkpoint, checkpoint_stream)
    checkpoint_bytes = checkpoint_stream.getvalue()

    final_model, final_spectral, final_graph = _restore_checkpoint_model(
        checkpoint_bytes,
        decoder_id=decoder_id,
        model_seed=model_seed,
        k=k,
        settings=settings,
        structure=structure,
        device=device,
    )
    prediction = _predict_validation(
        final_model,
        inputs,
        structure,
        deployment,
        settings=settings,
        device=device,
        graph=final_graph,
        spectral=final_spectral,
    )
    final_metric = _validation_rmse(prediction, inputs, deployment)
    try:
        final_restoration_validation = _restoration_diagnostics(
            best_prediction,
            prediction,
            reference_rmse=best_metric,
            restored_rmse=final_metric,
        )
    except RestorationValidationError as exc:
        diagnostics = dict(exc.diagnostics)
        diagnostics.update(
            {
                "failure_stage": "final_serialized_checkpoint_restore",
                "model_state_dict_exact_after_strict_load": True,
                "spectral_node_features_exact_after_serialization": True,
                "graph_support_csr_exact_after_serialization": True,
                "fresh_model_restore": True,
                "final_serialized_checkpoint_reloaded_before_publication": True,
                "published_prediction_from_final_serialized_checkpoint": False,
            }
        )
        raise RestorationValidationError(diagnostics) from exc
    final_restoration_validation.update(
        {
            "model_state_dict_exact_after_strict_load": True,
            "spectral_node_features_exact_after_serialization": True,
            "graph_support_csr_exact_after_serialization": True,
            "fresh_model_restore": True,
            "final_serialized_checkpoint_reloaded_before_publication": True,
            "published_prediction_from_final_serialized_checkpoint": True,
        }
    )
    return TrainedBudget(
        prediction_original=prediction,
        checkpoint_bytes=checkpoint_bytes,
        best_epoch=best_epoch,
        best_validation_rmse_original=best_metric,
        completed_epochs=completed_epochs,
        training_history=history,
        parameter_count=int(sum(parameter.numel() for parameter in model.parameters())),
        restoration_validation=final_restoration_validation,
    )


def formal_shard_plan(
    inputs: input_core.LoadedInputs,
    *,
    decoder_id: str,
    model_seed: int,
    budget_mode: str = BUDGET_MODE_ALL,
) -> list[dict[str, Any]]:
    """Return the fixed Stage 1-prefix budget subset owned by one arm/seed shard.

    ``all`` preserves the complete formal dual grid.  ``coarse_q`` is the
    prespecified retention-fraction component of that same grid; it is not an
    arbitrary budget-list interface.
    """

    if decoder_id not in DECODER_IDS:
        raise TransformerWorkerError(f"unsupported decoder: {decoder_id}")
    if model_seed not in MODEL_SEEDS:
        raise TransformerWorkerError(f"model seed must be one of {MODEL_SEEDS}")
    if budget_mode not in BUDGET_MODES:
        raise TransformerWorkerError(f"budget_mode must be one of {BUDGET_MODES}")
    bundle_points = bundle_core.formal_budget_grid(
        inputs.complete_ranking,
        K_op=inputs.K_op,
        deployable_capacity=inputs.deployable_capacity,
    )
    try:
        service_points, _requests = service_core.formal_dual_retention_grid(
            inputs.complete_ranking,
            K_op=inputs.K_op,
            deployable_capacity=inputs.deployable_capacity,
        )
    except service_core.ContractError as exc:
        raise TransformerWorkerError("formal Stage 2 budget design is invalid") from exc
    if [point.k for point in service_points] != [point["k"] for point in bundle_points]:
        raise TransformerWorkerError("formal budget implementations disagree")
    points = list(service_points)
    if budget_mode == BUDGET_MODE_COARSE_Q:
        points = [
            point
            for point in points
            if any(source["source_grid"] == "retention_fraction_q" for source in point.sources)
        ]
        if not points:
            raise TransformerWorkerError("coarse q grid has no deployable budget")
        if inputs.scale_id == PEMS_L1_SCALE_ID:
            observed = tuple(point.k for point in points)
            if len(inputs.complete_ranking) != PEMS_L1_NODE_COUNT or observed != (
                PEMS_L1_COARSE_Q_BUDGETS
            ):
                raise TransformerWorkerError(
                    "PeMS L1 coarse q budgets differ from the prespecified eight prefixes"
                )
    return [
        {
            "decoder_id": decoder_id,
            "model_seed": model_seed,
            "k": point.k,
            "realized_q": point.realized_q,
            "realized_n_s_over_K_op": point.realized_n_s_over_k_op,
            "prefix_sha256": point.prefix_sha256,
        }
        for point in points
    ]


def _execution_semantics() -> dict[str, Any]:
    return {
        "causal_attention": True,
        "concurrent_target_tick_retained_measurements": True,
        "deployment_mask_separate_from_input_availability": True,
        "future_partition_access": False,
        "prediction_before_retained_truth_substitution": True,
        "training_artificial_mask_scope": "retained_real_observed_target_entries",
        "validation_artificial_masking": False,
    }


def _reuse_source_child(directory: Path, value: object, *, expected_name: str) -> Path:
    if type(value) is not str or value != expected_name or Path(value).name != value:
        raise TransformerWorkerError("reuse source artifact path differs from its budget")
    path = directory / value
    if not path.is_file():
        raise TransformerWorkerError(f"reuse source artifact is missing: {path}")
    return path


def _validated_reusable_coarse_artifacts(
    directory: Path,
    *,
    inputs: input_core.LoadedInputs,
    service_binding: Mapping[str, str],
    structure: PreparedStructure,
    settings: TrainingSettings,
    decoder_id: str,
    model_seed: int,
    full_plan: Sequence[Mapping[str, Any]],
    coarse_plan: Sequence[Mapping[str, Any]],
    output_directory: Path,
) -> dict[int, ReusableBudgetArtifacts]:
    if not directory.is_dir():
        raise TransformerWorkerError(f"reuse source directory does not exist: {directory}")
    if not output_directory.parent.is_dir():
        raise TransformerWorkerError("reuse target parent directory does not exist")
    if directory.stat().st_dev != output_directory.parent.stat().st_dev:
        raise TransformerWorkerError("coarse reuse requires source and target on one filesystem")
    inventory_path = directory / "inventory.json"
    try:
        inventory_raw = inventory_path.read_bytes()
        inventory = json.loads(inventory_raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise TransformerWorkerError("reuse source inventory cannot be read") from exc
    if type(inventory) is not dict or _canonical_bytes(inventory) != inventory_raw:
        raise TransformerWorkerError("reuse source inventory is not canonical JSON")

    ranking_sha = bundle_core.index_sha256(
        inputs.complete_ranking, domain=bundle_core.COMPLETE_RANKING_DOMAIN
    )
    expected_inventory = {
        "schema": INVENTORY_SCHEMA,
        "scientific_operation": "causal_stage1_guided_transformer_validation_prediction",
        "architecture_id": ARCHITECTURE_ID,
        "scale_id": inputs.scale_id,
        "placement_id": service_binding["placement_id"],
        "decoder_id": decoder_id,
        "model_seeds": [model_seed],
        "K_op": inputs.K_op,
        "deployable_capacity": inputs.deployable_capacity,
        "ranking": inputs.complete_ranking.tolist(),
        "ranking_sha256": ranking_sha,
        "stage1_guidance_identity_sha256": inputs.stage1_guidance_identity_sha256,
        "graph_operator_sha256": structure.graph_operator_sha256,
        "service_manifest_identity_sha256": service_binding["service_manifest_identity_sha256"],
        "service_plan_identity_sha256": service_binding["service_plan_identity_sha256"],
        "split_identity_sha256": inputs.identity_payload["split_identity_sha256"],
        "source_identity_sha256": inputs.identity_payload[
            "validation_visible_source_identity_sha256"
        ],
        "sealed_holdout_index_sha256": service_binding["sealed_holdout_index_sha256"],
        "validation_time_axis_sha256": inputs.validation_time_axis_sha256,
        "settings": asdict(settings),
        "execution_semantics": _execution_semantics(),
    }
    for field, expected in expected_inventory.items():
        if inventory.get(field) != expected:
            raise TransformerWorkerError(f"reuse source identity differs for {field}")

    full_ks = [int(point["k"]) for point in full_plan]
    coarse_ks = [int(point["k"]) for point in coarse_plan]
    budget_execution = inventory.get("budget_execution")
    if type(budget_execution) is not dict or budget_execution.get("mode") != BUDGET_MODE_COARSE_Q:
        raise TransformerWorkerError("reuse source must be a coarse_q inventory")
    expected_budget_execution = {
        "executed_budget_ks": coarse_ks,
        "executed_budget_count": len(coarse_ks),
        "full_formal_budget_ks": full_ks,
        "full_formal_budget_count": len(full_ks),
        "omitted_formal_budget_ks": sorted(set(full_ks) - set(coarse_ks)),
        "full_formal_grid_complete": False,
        "relation_to_full_formal_grid": "prespecified_retention_fraction_q_subset",
        "eligible_for_full_retention_service_resample": False,
    }
    if any(
        budget_execution.get(field) != expected
        for field, expected in expected_budget_execution.items()
    ):
        raise TransformerWorkerError("reuse source coarse budget coverage differs")

    records = inventory.get("artifacts")
    if (
        type(records) is not list
        or [record.get("k") for record in records if type(record) is dict] != coarse_ks
    ):
        raise TransformerWorkerError("reuse source artifact budgets differ from coarse_q")
    reusable: dict[int, ReusableBudgetArtifacts] = {}
    for point, record in zip(coarse_plan, records, strict=True):
        if type(record) is not dict or frozenset(record) not in {
            frozenset(ARTIFACT_RECORD_KEYS),
            frozenset(ARTIFACT_RECORD_KEYS_WITH_RESTORATION),
        }:
            raise TransformerWorkerError("reuse source artifact record schema differs")
        k = int(point["k"])
        stem = f"{decoder_id}_k{k:05d}_seed{model_seed}"
        checkpoint_path = _reuse_source_child(
            directory,
            record.get("checkpoint_path"),
            expected_name=f"{stem}.checkpoint.pt",
        )
        metadata_path = _reuse_source_child(
            directory,
            record.get("metadata_path"),
            expected_name=f"{stem}.metadata.json",
        )
        payload_path = _reuse_source_child(
            directory,
            record.get("payload_path"),
            expected_name=f"{stem}.payload.npz",
        )
        if (
            record.get("model_seed") != model_seed
            or record.get("prefix_sha256") != point["prefix_sha256"]
            or record.get("realized_q") != point["realized_q"]
            or record.get("realized_n_s_over_K_op") != point["realized_n_s_over_K_op"]
        ):
            raise TransformerWorkerError("reuse source artifact coordinate differs")
        try:
            metadata_raw = metadata_path.read_bytes()
            metadata = json.loads(metadata_raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise TransformerWorkerError("reuse source metadata cannot be read") from exc
        if type(metadata) is not dict or _canonical_bytes(metadata) != metadata_raw:
            raise TransformerWorkerError("reuse source metadata is not canonical JSON")
        metadata_sha = hashlib.sha256(metadata_raw).hexdigest()
        if metadata_sha != record.get("metadata_file_sha256"):
            raise TransformerWorkerError("reuse source metadata differs from its inventory")
        artifact_identity = metadata.get("artifact_identity_sha256")
        metadata_body = dict(metadata)
        metadata_body.pop("artifact_identity_sha256", None)
        if (
            artifact_identity != record.get("artifact_identity_sha256")
            or bundle_core.canonical_sha256(metadata_body) != artifact_identity
        ):
            raise TransformerWorkerError("reuse source artifact identity differs")
        expected_metadata = {
            "schema": bundle_core.PREDICTION_ARTIFACT_SCHEMA,
            "partition": "validation",
            "scientific_result": True,
            "prediction_semantics": bundle_core.PREDICTION_SEMANTICS,
            "scale_id": inputs.scale_id,
            "placement_id": service_binding["placement_id"],
            "decoder_id": decoder_id,
            "model_seed": model_seed,
            "k": k,
            "prefix_sha256": point["prefix_sha256"],
            "ranking_sha256": ranking_sha,
            "service_manifest_identity_sha256": service_binding["service_manifest_identity_sha256"],
            "service_plan_identity_sha256": service_binding["service_plan_identity_sha256"],
            "stage1_guidance_identity_sha256": inputs.stage1_guidance_identity_sha256,
            "split_identity_sha256": inputs.identity_payload["split_identity_sha256"],
            "source_identity_sha256": inputs.identity_payload[
                "validation_visible_source_identity_sha256"
            ],
            "sealed_holdout_index_sha256": service_binding["sealed_holdout_index_sha256"],
            "validation_time_axis_sha256": inputs.validation_time_axis_sha256,
        }
        if any(metadata.get(field) != expected for field, expected in expected_metadata.items()):
            raise TransformerWorkerError("reuse source metadata lineage differs")
        if _file_sha256(checkpoint_path) != record.get("checkpoint_file_sha256"):
            raise TransformerWorkerError("reuse source checkpoint differs from its inventory")
        if _file_sha256(payload_path) != record.get("payload_file_sha256"):
            raise TransformerWorkerError("reuse source payload differs from its inventory")
        reusable[k] = ReusableBudgetArtifacts(
            record=dict(record),
            checkpoint_path=checkpoint_path,
            metadata_path=metadata_path,
            payload_path=payload_path,
        )
    return reusable


def execute_shard(
    *,
    inputs: input_core.LoadedInputs,
    service_binding: Mapping[str, str],
    guidance_manifest_path: Path,
    normalized_laplacian_path: Path,
    output_directory: Path,
    decoder_id: str,
    model_seed: int,
    budget_mode: str = BUDGET_MODE_ALL,
    settings: TrainingSettings,
    device: torch.device,
    run_cuda_probe: bool,
    reuse_from_coarse_directory: Path | None = None,
) -> dict[str, Any]:
    """Execute and exclusively publish one decoder-arm/seed validation shard."""

    if output_directory.exists():
        raise TransformerWorkerError(f"output directory already exists: {output_directory}")
    if reuse_from_coarse_directory is not None and budget_mode != BUDGET_MODE_ALL:
        raise TransformerWorkerError("coarse reuse is available only with budget_mode=all")
    structure = prepare_structure(
        inputs,
        decoder_id=decoder_id,
        settings=settings,
        guidance_manifest_path=guidance_manifest_path,
        normalized_laplacian_path=normalized_laplacian_path,
    )
    full_plan = formal_shard_plan(
        inputs,
        decoder_id=decoder_id,
        model_seed=model_seed,
        budget_mode=BUDGET_MODE_ALL,
    )
    plan = formal_shard_plan(
        inputs,
        decoder_id=decoder_id,
        model_seed=model_seed,
        budget_mode=budget_mode,
    )
    reusable: dict[int, ReusableBudgetArtifacts] = {}
    if reuse_from_coarse_directory is not None:
        coarse_plan = formal_shard_plan(
            inputs,
            decoder_id=decoder_id,
            model_seed=model_seed,
            budget_mode=BUDGET_MODE_COARSE_Q,
        )
        reusable = _validated_reusable_coarse_artifacts(
            reuse_from_coarse_directory,
            inputs=inputs,
            service_binding=service_binding,
            structure=structure,
            settings=settings,
            decoder_id=decoder_id,
            model_seed=model_seed,
            full_plan=full_plan,
            coarse_plan=coarse_plan,
            output_directory=output_directory,
        )
    probe: dict[str, int | str] | None = None
    if run_cuda_probe:
        configure_determinism(model_seed)
        probe = cuda_feasibility_probe(
            decoder_id=decoder_id,
            settings=settings,
            structure=structure,
            n_nodes=len(inputs.node_ids),
            device=device,
        )
    ranking_sha = bundle_core.index_sha256(
        inputs.complete_ranking, domain=bundle_core.COMPLETE_RANKING_DOMAIN
    )
    training_reference = input_core._training_reference_mean(  # noqa: SLF001
        inputs.training_target_original, inputs.training_observation_mask
    )
    try:
        output_directory.mkdir(parents=True, exist_ok=False)
    except FileExistsError as exc:
        raise TransformerWorkerError(
            f"output directory already exists: {output_directory}"
        ) from exc
    records: list[dict[str, Any]] = []
    reused_budget_ks: list[int] = []
    trained_budget_ks: list[int] = []
    try:
        for point in plan:
            k = int(point["k"])
            stem = f"{decoder_id}_k{k:05d}_seed{model_seed}"
            checkpoint_path = output_directory / f"{stem}.checkpoint.pt"
            metadata_path = output_directory / f"{stem}.metadata.json"
            payload_path = output_directory / f"{stem}.payload.npz"
            reusable_budget = reusable.get(k)
            if reusable_budget is not None:
                _hardlink_exclusive(reusable_budget.checkpoint_path, checkpoint_path)
                _hardlink_exclusive(reusable_budget.metadata_path, metadata_path)
                _hardlink_exclusive(reusable_budget.payload_path, payload_path)
                records.append(dict(reusable_budget.record))
                reused_budget_ks.append(k)
                continue
            trained = train_budget(
                inputs,
                structure,
                decoder_id=decoder_id,
                model_seed=model_seed,
                k=k,
                settings=settings,
                device=device,
            )
            artifact = bundle_core.make_validation_prediction_artifact(
                true_original=inputs.validation_target_original,
                prediction_original=trained.prediction_original,
                observation_mask=inputs.validation_observation_mask,
                training_reference_mean_original=training_reference,
                scale_id=inputs.scale_id,
                placement_id=service_binding["placement_id"],
                decoder_id=decoder_id,
                model_seed=model_seed,
                k=k,
                prefix_sha256=str(point["prefix_sha256"]),
                service_manifest_identity_sha256=service_binding[
                    "service_manifest_identity_sha256"
                ],
                service_plan_identity_sha256=service_binding["service_plan_identity_sha256"],
                stage1_guidance_identity_sha256=inputs.stage1_guidance_identity_sha256,
                ranking_sha256=ranking_sha,
                split_identity_sha256=inputs.identity_payload["split_identity_sha256"],
                source_identity_sha256=inputs.identity_payload[
                    "validation_visible_source_identity_sha256"
                ],
                sealed_holdout_index_sha256=service_binding["sealed_holdout_index_sha256"],
                validation_time_axis_sha256=inputs.validation_time_axis_sha256,
            )
            metadata_bytes = _canonical_bytes(artifact["metadata"])
            payload_bytes = _npz_bytes(artifact)
            checkpoint_sha = _write_exclusive(checkpoint_path, trained.checkpoint_bytes)
            metadata_sha = _write_exclusive(metadata_path, metadata_bytes)
            payload_sha = _write_exclusive(payload_path, payload_bytes)
            records.append(
                {
                    "artifact_identity_sha256": artifact["metadata"]["artifact_identity_sha256"],
                    "best_epoch": trained.best_epoch,
                    "best_validation_rmse_original": trained.best_validation_rmse_original,
                    "checkpoint_file_sha256": checkpoint_sha,
                    "checkpoint_path": checkpoint_path.name,
                    "completed_epochs": trained.completed_epochs,
                    "k": k,
                    "metadata_file_sha256": metadata_sha,
                    "metadata_path": metadata_path.name,
                    "model_seed": model_seed,
                    "parameter_count": trained.parameter_count,
                    "payload_file_sha256": payload_sha,
                    "payload_path": payload_path.name,
                    "prefix_sha256": point["prefix_sha256"],
                    "realized_n_s_over_K_op": point["realized_n_s_over_K_op"],
                    "realized_q": point["realized_q"],
                    "restoration_validation": trained.restoration_validation,
                    "training_history": trained.training_history,
                }
            )
            trained_budget_ks.append(k)
        inventory = {
            "schema": INVENTORY_SCHEMA,
            "scientific_operation": "causal_stage1_guided_transformer_validation_prediction",
            "architecture_id": ARCHITECTURE_ID,
            "scale_id": inputs.scale_id,
            "placement_id": service_binding["placement_id"],
            "decoder_id": decoder_id,
            "model_seeds": [model_seed],
            "K_op": inputs.K_op,
            "deployable_capacity": inputs.deployable_capacity,
            "ranking": inputs.complete_ranking.tolist(),
            "ranking_sha256": ranking_sha,
            "stage1_guidance_identity_sha256": inputs.stage1_guidance_identity_sha256,
            "graph_operator_sha256": structure.graph_operator_sha256,
            "service_manifest_identity_sha256": service_binding["service_manifest_identity_sha256"],
            "service_plan_identity_sha256": service_binding["service_plan_identity_sha256"],
            "split_identity_sha256": inputs.identity_payload["split_identity_sha256"],
            "source_identity_sha256": inputs.identity_payload[
                "validation_visible_source_identity_sha256"
            ],
            "sealed_holdout_index_sha256": service_binding["sealed_holdout_index_sha256"],
            "validation_time_axis_sha256": inputs.validation_time_axis_sha256,
            "settings": asdict(settings),
            "budget_execution": {
                "mode": budget_mode,
                "executed_budget_ks": [int(point["k"]) for point in plan],
                "executed_budget_count": len(plan),
                "full_formal_budget_ks": [int(point["k"]) for point in full_plan],
                "full_formal_budget_count": len(full_plan),
                "omitted_formal_budget_ks": sorted(
                    {int(point["k"]) for point in full_plan} - {int(point["k"]) for point in plan}
                ),
                "full_formal_grid_complete": budget_mode == BUDGET_MODE_ALL,
                "relation_to_full_formal_grid": (
                    "complete"
                    if budget_mode == BUDGET_MODE_ALL
                    else "prespecified_retention_fraction_q_subset"
                ),
                "eligible_for_full_retention_service_resample": (budget_mode == BUDGET_MODE_ALL),
                "reused_budget_ks": reused_budget_ks,
                "reused_budget_count": len(reused_budget_ks),
                "trained_budget_ks": trained_budget_ks,
                "trained_budget_count": len(trained_budget_ks),
            },
            "execution_semantics": _execution_semantics(),
            "cuda_feasibility_probe": probe,
            "artifacts": records,
        }
        _write_exclusive(output_directory / "inventory.json", _canonical_bytes(inventory))
    except BaseException as exc:
        if isinstance(exc, TransformerWorkerError):
            raise
        raise TransformerWorkerError(
            f"Transformer shard publication is incomplete; preserve {output_directory}"
        ) from exc
    return inventory


def run_file_worker(
    *,
    training_graph_input: Path,
    validation_visible: Path,
    guidance_npz: Path,
    guidance_manifest: Path,
    service_binding: Path,
    output_directory: Path,
    normalized_laplacian: Path,
    decoder_id: str,
    model_seed: int,
    budget_mode: str = BUDGET_MODE_ALL,
    settings: TrainingSettings,
    device_index: int,
    reuse_from_coarse_directory: Path | None = None,
) -> dict[str, Any]:
    """Load file assets and execute a CUDA Transformer shard on node007."""

    if NODE007.fullmatch(socket.gethostname().split(".", 1)[0]) is None:
        raise TransformerWorkerError("Transformer scientific execution requires node007")
    if type(device_index) is not int or not 0 <= device_index < 4:
        raise TransformerWorkerError("device_index must be one of 0,1,2,3")
    if output_directory.exists():
        raise TransformerWorkerError(f"output directory already exists: {output_directory}")
    inputs = input_core.load_inputs(
        training_graph_input,
        validation_visible,
        guidance_npz,
        guidance_manifest,
    )
    binding = input_core._load_service_binding(service_binding)  # noqa: SLF001
    return execute_shard(
        inputs=inputs,
        service_binding=binding,
        guidance_manifest_path=guidance_manifest,
        normalized_laplacian_path=normalized_laplacian,
        output_directory=output_directory,
        decoder_id=decoder_id,
        model_seed=model_seed,
        budget_mode=budget_mode,
        settings=settings,
        device=torch.device(f"cuda:{device_index}"),
        run_cuda_probe=True,
        reuse_from_coarse_directory=reuse_from_coarse_directory,
    )


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training-graph-input", type=Path)
    parser.add_argument("--validation-visible", type=Path)
    parser.add_argument("--guidance-npz", type=Path)
    parser.add_argument("--guidance-manifest", type=Path)
    parser.add_argument("--normalized-laplacian", type=Path)
    parser.add_argument("--service-binding", type=Path)
    parser.add_argument("--output-directory", type=Path)
    parser.add_argument("--decoder-id", choices=DECODER_IDS)
    parser.add_argument("--model-seed", type=int, choices=MODEL_SEEDS)
    parser.add_argument(
        "--budget-mode",
        choices=BUDGET_MODES,
        default=BUDGET_MODE_ALL,
        help=(
            "all runs the complete formal dual grid; coarse_q runs only the "
            "prespecified eight retention-fraction prefixes"
        ),
    )
    parser.add_argument(
        "--reuse-from-coarse-directory",
        type=Path,
        help=(
            "with --budget-mode all, hardlink the validated prespecified coarse_q "
            "artifacts and train only the omitted formal budgets"
        ),
    )
    parser.add_argument("--device-index", type=int, choices=range(4), default=0)
    parser.add_argument("--history-steps", type=int, default=DEFAULT_HISTORY_STEPS)
    parser.add_argument("--train-stride", type=int, default=DEFAULT_TRAIN_STRIDE)
    parser.add_argument("--d-model", type=int, default=DEFAULT_D_MODEL)
    parser.add_argument("--n-heads", type=int, default=DEFAULT_N_HEADS)
    parser.add_argument("--n-layers", type=int, default=DEFAULT_N_LAYERS)
    parser.add_argument("--dim-feedforward", type=int, default=DEFAULT_DIM_FEEDFORWARD)
    parser.add_argument("--dropout", type=float, default=DEFAULT_DROPOUT)
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--max-epochs", type=int, default=DEFAULT_MAX_EPOCHS)
    parser.add_argument("--early-stopping-patience", type=int, default=DEFAULT_PATIENCE)
    parser.add_argument("--learning-rate", type=float, default=DEFAULT_LEARNING_RATE)
    parser.add_argument("--weight-decay", type=float, default=DEFAULT_WEIGHT_DECAY)
    parser.add_argument("--gradient-clip-norm", type=float, default=DEFAULT_GRADIENT_CLIP_NORM)
    parser.add_argument(
        "--artificial-mask-fraction", type=float, default=DEFAULT_ARTIFICIAL_MASK_FRACTION
    )
    parser.add_argument("--spectral-dim", type=int, default=DEFAULT_SPECTRAL_DIM)
    parser.add_argument(
        "--run",
        action="store_true",
        help="train and publish one arm/seed shard on node007 CUDA",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = make_parser()
    args = parser.parse_args(argv)
    settings = TrainingSettings(
        history_steps=args.history_steps,
        train_stride=args.train_stride,
        d_model=args.d_model,
        n_heads=args.n_heads,
        n_layers=args.n_layers,
        dim_feedforward=args.dim_feedforward,
        dropout=args.dropout,
        batch_size=args.batch_size,
        max_epochs=args.max_epochs,
        early_stopping_patience=args.early_stopping_patience,
        learning_rate=args.learning_rate,
        weight_decay=args.weight_decay,
        gradient_clip_norm=args.gradient_clip_norm,
        artificial_mask_fraction=args.artificial_mask_fraction,
        spectral_dim=args.spectral_dim,
    )
    if args.reuse_from_coarse_directory is not None and args.budget_mode != BUDGET_MODE_ALL:
        parser.error("--reuse-from-coarse-directory requires --budget-mode all")
    plan = {
        "schema": SCHEMA,
        "mode": "run" if args.run else "plan",
        "scientific_execution": bool(args.run),
        "execution_node": "node007",
        "device_index": args.device_index,
        "decoder_id": args.decoder_id,
        "model_seed": args.model_seed,
        "model_seed_domain": list(MODEL_SEEDS),
        "budget_mode": args.budget_mode,
        "reuse_from_coarse_directory": (
            str(args.reuse_from_coarse_directory)
            if args.reuse_from_coarse_directory is not None
            else None
        ),
        "shard_scope": (
            "one_decoder_arm_one_seed_all_formal_dual_grid_budgets"
            if args.budget_mode == BUDGET_MODE_ALL
            else "one_decoder_arm_one_seed_prespecified_coarse_q_budgets"
        ),
        "cuda_forward_backward_probe_before_output": True,
        "prediction_semantics": bundle_core.PREDICTION_SEMANTICS,
        "settings": asdict(settings),
        "inputs": {
            "training_graph_input": str(args.training_graph_input)
            if args.training_graph_input is not None
            else None,
            "validation_visible": str(args.validation_visible)
            if args.validation_visible is not None
            else None,
            "guidance_npz": str(args.guidance_npz) if args.guidance_npz is not None else None,
            "guidance_manifest": str(args.guidance_manifest)
            if args.guidance_manifest is not None
            else None,
            "normalized_laplacian": str(args.normalized_laplacian)
            if args.normalized_laplacian is not None
            else None,
            "service_binding": str(args.service_binding)
            if args.service_binding is not None
            else None,
        },
        "output_directory": str(args.output_directory)
        if args.output_directory is not None
        else None,
    }
    if not args.run:
        print(_canonical_bytes(plan).decode("utf-8"), end="")
        return 0
    required = {
        "training_graph_input": args.training_graph_input,
        "validation_visible": args.validation_visible,
        "guidance_npz": args.guidance_npz,
        "guidance_manifest": args.guidance_manifest,
        "normalized_laplacian": args.normalized_laplacian,
        "service_binding": args.service_binding,
        "output_directory": args.output_directory,
        "decoder_id": args.decoder_id,
        "model_seed": args.model_seed,
    }
    missing = [name for name, value in required.items() if value is None]
    if missing:
        parser.error(
            "--run requires " + ", ".join(f"--{name.replace('_', '-')}" for name in missing)
        )
    inventory = run_file_worker(
        training_graph_input=args.training_graph_input,
        validation_visible=args.validation_visible,
        guidance_npz=args.guidance_npz,
        guidance_manifest=args.guidance_manifest,
        normalized_laplacian=args.normalized_laplacian,
        service_binding=args.service_binding,
        output_directory=args.output_directory,
        decoder_id=args.decoder_id,
        model_seed=args.model_seed,
        budget_mode=args.budget_mode,
        settings=settings,
        device_index=args.device_index,
        reuse_from_coarse_directory=args.reuse_from_coarse_directory,
    )
    summary = {
        "schema": SCHEMA,
        "mode": "completed",
        "decoder_id": inventory["decoder_id"],
        "model_seed": inventory["model_seeds"][0],
        "budget_mode": inventory["budget_execution"]["mode"],
        "artifact_count": len(inventory["artifacts"]),
        "reused_budget_ks": inventory["budget_execution"]["reused_budget_ks"],
        "trained_budget_ks": inventory["budget_execution"]["trained_budget_ks"],
        "output_directory": str(args.output_directory),
    }
    print(_canonical_bytes(summary).decode("utf-8"), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "ARCHITECTURE_ID",
    "BUDGET_MODE_ALL",
    "BUDGET_MODE_COARSE_Q",
    "BUDGET_MODES",
    "DECODER_IDS",
    "MODEL_SEEDS",
    "PEMS_L1_COARSE_Q_BUDGETS",
    "PreparedStructure",
    "SCHEMA",
    "TrainingSettings",
    "RestorationValidationError",
    "TransformerWorkerError",
    "artificial_target_mask",
    "causal_window_indices",
    "cuda_feasibility_probe",
    "deployment_mask_from_prefix",
    "execute_shard",
    "formal_shard_plan",
    "frozen_time_features",
    "main",
    "make_parser",
    "prepare_structure",
    "run_file_worker",
    "train_budget",
]
