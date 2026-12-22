"""Build formal training-only multilayer graphs for SimBench power L0.

The worker consumes only the ``training_graph_input`` view published by
``stage2_simbench_power_l0_boundary_adapter``.  It combines the frozen static
electrical topology with training-fitted Pearson, screened mutual-information,
screened Granger and calendar-month temporal layers.  Voltage magnitudes are
standardized in per-unit space; no traffic transform or log transform is used.

Two artifacts are produced by ``--run``: ``deployment_all_train`` fits and
analyses the complete training partition, while ``mechanism_roll_forward`` fits
the graph on the earlier complete-week block and reserves the later training
block for mechanism analysis.  Publication is non-overwriting and
``inventory.json`` is written last.  The default command only validates the
training input and prints the proposed work.  Execution is restricted to the
CPU hosts node001--node006.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing
import os
import pickle
import socket
import sys
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

# One native numerical thread per process; target-row parallelism is explicit.
for _variable in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_variable] = "1"

if __package__ in {None, ""}:
    _repo_root = Path(__file__).resolve().parents[2]
    if str(_repo_root) not in sys.path:
        sys.path.insert(0, str(_repo_root))

import numpy as np  # noqa: E402
import scipy.sparse as sp  # noqa: E402

from scripts.revision import (  # noqa: E402
    stage2_simbench_power_l0_boundary_adapter as boundary_adapter,
)
from scripts.revision import stage2_train_only_multilayer_v2 as numerical  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
SCALE_ID = "simbench_power_L0"
BOUNDARY_SCHEMA = f"{boundary_adapter.CONTRACT}_training_graph_input"
GRAPH_CONTRACT = "stage2_simbench_power_l0_training_multilayer_graph_v1"
INVENTORY_SCHEMA = "stage2_simbench_power_l0_training_multilayer_inventory_v1"
MODES = ("deployment_all_train", "mechanism_roll_forward")
CPU_NODES = frozenset(f"node{index:03d}" for index in range(1, 7))
TRAINING_FILES = frozenset(
    {
        "bus_ids.npy",
        "train_center_voltage_pu.npy",
        "train_model_input_z.npy",
        "train_scale_voltage_pu.npy",
        "train_timestamps_us.npy",
        "train_voltage_pu.npy",
        "physical_topology.npz",
        "manifest.json",
    }
)


class GraphError(RuntimeError):
    """The training boundary, graph computation or publication is invalid."""


class PartialPublicationError(GraphError):
    """A new output directory exists but its inventory was not completed."""


@dataclass(frozen=True, slots=True)
class GraphPolicy:
    layer_k: int = 8
    pearson_screen_k: int = 100
    mi_neighbors: int = 5
    granger_lag: int = 2
    granger_alpha: float = 0.05
    temporal_min_samples: int = 96
    roll_forward_block_steps: int = 672
    shard_count: int = 6

    def validate(self, *, node_count: int, observation_count: int) -> None:
        for name in (
            "layer_k",
            "pearson_screen_k",
            "mi_neighbors",
            "granger_lag",
            "temporal_min_samples",
            "roll_forward_block_steps",
            "shard_count",
        ):
            if type(getattr(self, name)) is not int or getattr(self, name) < 1:
                raise GraphError(f"{name} must be a positive integer")
        if not 0.0 < float(self.granger_alpha) <= 1.0:
            raise GraphError("granger_alpha must lie in (0,1]")
        if self.shard_count > node_count:
            raise GraphError("shard_count cannot exceed the bus count")
        if self.mi_neighbors >= observation_count:
            raise GraphError("mi_neighbors must be smaller than the graph-fit row count")


@dataclass(frozen=True, slots=True)
class TrainingInput:
    directory: Path
    manifest: Mapping[str, Any]
    bus_ids: np.ndarray
    center_voltage_pu: np.ndarray
    scale_voltage_pu: np.ndarray
    voltage_pu: np.ndarray
    model_input_z: np.ndarray
    timestamps_us: np.ndarray
    electrical_topology: sp.csr_matrix


@dataclass(frozen=True, slots=True)
class DependenceContext:
    signal: np.ndarray
    bus_ids: np.ndarray
    candidates: tuple[np.ndarray, ...]
    policy: GraphPolicy
    upstream: Mapping[str, str]
    plans: Mapping[str, tuple[numerical.TargetShard, ...]]


_WORKER_CONTEXT: DependenceContext | None = None


def _manifest_identity(value: Mapping[str, Any]) -> str:
    body = dict(value)
    claimed = body.pop("manifest_sha256", None)
    if not isinstance(claimed, str) or len(claimed) != 64:
        raise GraphError("training manifest identity is missing")
    observed = hashlib.sha256(boundary_adapter.canonical_json_bytes(body)).hexdigest()
    if observed != claimed:
        raise GraphError("training manifest identity differs from its payload")
    return claimed


def _load_array(directory: Path, manifest: Mapping[str, Any], name: str) -> np.ndarray:
    records = manifest.get("artifacts")
    if not isinstance(records, Mapping) or name not in records:
        raise GraphError(f"training manifest does not register {name}")
    record = records[name]
    if not isinstance(record, Mapping) or record.get("path") != f"training_graph_input/{name}":
        raise GraphError(f"training manifest path differs for {name}")
    try:
        value = np.load(directory / name, mmap_mode="r", allow_pickle=False)
    except (OSError, ValueError) as exc:
        raise GraphError(f"training array cannot be loaded: {name}") from exc
    if list(value.shape) != record.get("shape") or value.dtype.str != record.get("dtype"):
        raise GraphError(f"training array axes differ for {name}")
    if boundary_adapter._array_sha256(value) != record.get("semantic_sha256"):
        raise GraphError(f"training array identity differs for {name}")
    return value


def _validate_voltage_transform(training: TrainingInput) -> None:
    n_rows, n_bus = training.voltage_pu.shape
    if (
        training.voltage_pu.dtype != np.float64
        or training.model_input_z.dtype != np.float64
        or training.model_input_z.shape != (n_rows, n_bus)
        or training.center_voltage_pu.dtype != np.float64
        or training.center_voltage_pu.shape != (n_bus,)
        or training.scale_voltage_pu.dtype != np.float64
        or training.scale_voltage_pu.shape != (n_bus,)
    ):
        raise GraphError("training voltage arrays do not share the required float64 axes")
    if np.any(training.scale_voltage_pu <= 0.0):
        raise GraphError("training voltage scale is not positive")
    for start in range(0, n_rows, 256):
        stop = min(start + 256, n_rows)
        voltage = np.asarray(training.voltage_pu[start:stop])
        model_input = np.asarray(training.model_input_z[start:stop])
        if not np.isfinite(voltage).all() or not np.isfinite(model_input).all():
            raise GraphError("training voltage contains a non-finite value")
        if np.any(voltage <= 0.0):
            raise GraphError("training voltage contains a non-positive per-unit value")
        expected = (voltage - training.center_voltage_pu[None, :]) / training.scale_voltage_pu[
            None, :
        ]
        if not np.array_equal(model_input, expected):
            raise GraphError("training model input is not the frozen voltage standardization")


def load_training_input(
    directory: Path | str,
    *,
    expected_bus_count: int = boundary_adapter.SIMBENCH_L0.bus_count,
    expected_train_rows: int = boundary_adapter.SIMBENCH_L0.train_rows,
) -> TrainingInput:
    """Load and verify the adapter's training-only SimBench view."""

    path = Path(directory).resolve(strict=True)
    if path.name != "training_graph_input" or not path.is_dir():
        raise GraphError("input must be the published training_graph_input directory")
    observed_files = frozenset(child.name for child in path.iterdir() if child.is_file())
    if observed_files != TRAINING_FILES:
        raise GraphError("training_graph_input file inventory is incomplete or contains extras")
    try:
        manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GraphError("training manifest cannot be loaded") from exc
    if not isinstance(manifest, dict):
        raise GraphError("training manifest must contain a JSON object")
    _manifest_identity(manifest)
    if (
        manifest.get("schema") != BOUNDARY_SCHEMA
        or manifest.get("scale_id") != SCALE_ID
        or manifest.get("retained_bus_count") != expected_bus_count
        or manifest.get("full_window_centered_X_used") is not False
        or manifest.get("full_window_data_driven_graph_layers_used") != []
        or manifest.get("validation_observation_identity_included") is not False
        or manifest.get("future_observation_identity_included") is not False
    ):
        raise GraphError("training manifest differs from the SimBench training-only contract")

    arrays = {
        name: _load_array(path, manifest, name)
        for name in sorted(TRAINING_FILES)
        if name.endswith(".npy")
    }
    try:
        topology = sp.load_npz(path / "physical_topology.npz").tocsr().astype(np.float64)
    except (OSError, ValueError) as exc:
        raise GraphError("training electrical topology cannot be loaded") from exc
    topology = numerical.canonical_undirected_adjacency(topology, node_count=expected_bus_count)
    topology_record = manifest.get("physical_topology")
    if (
        not isinstance(topology_record, Mapping)
        or topology_record.get("path") != "training_graph_input/physical_topology.npz"
        or list(topology.shape) != topology_record.get("shape")
        or topology.nnz != topology_record.get("nnz")
        or boundary_adapter._sparse_sha256(topology) != topology_record.get("semantic_sha256")
    ):
        raise GraphError("training electrical topology identity differs")

    result = TrainingInput(
        directory=path,
        manifest=manifest,
        bus_ids=arrays["bus_ids.npy"],
        center_voltage_pu=arrays["train_center_voltage_pu.npy"],
        scale_voltage_pu=arrays["train_scale_voltage_pu.npy"],
        voltage_pu=arrays["train_voltage_pu.npy"],
        model_input_z=arrays["train_model_input_z.npy"],
        timestamps_us=arrays["train_timestamps_us.npy"],
        electrical_topology=topology,
    )
    if (
        result.bus_ids.dtype != np.int64
        or result.bus_ids.shape != (expected_bus_count,)
        or not np.all(np.diff(result.bus_ids) > 0)
        or result.voltage_pu.shape != (expected_train_rows, expected_bus_count)
        or result.timestamps_us.dtype != np.int64
        or result.timestamps_us.shape != (expected_train_rows,)
        or np.any(np.diff(result.timestamps_us) != 900_000_000)
    ):
        raise GraphError("training bus or chronological axes differ")
    split = manifest.get("split")
    if (
        not isinstance(split, Mapping)
        or not isinstance(split.get("training"), Mapping)
        or split["training"].get("count") != expected_train_rows
    ):
        raise GraphError("training split count differs")
    _validate_voltage_transform(result)
    return result


def _roll_forward_cutoff(observation_count: int, block_steps: int) -> int:
    half = observation_count // 2
    cutoff = ((half + block_steps // 2) // block_steps) * block_steps
    if cutoff < block_steps or observation_count - cutoff < block_steps:
        raise GraphError("training horizon is too short for two roll-forward blocks")
    return cutoff


def _policy_record(policy: GraphPolicy) -> dict[str, Any]:
    record = asdict(policy)
    record["granger_alpha"] = float(policy.granger_alpha)
    record["temporal_slices"] = "calendar_months_within_graph_fit_rows"
    record["signal"] = "standardized_bus_voltage_magnitude_pu"
    return record


def _algorithm_policy(layer: str, policy: GraphPolicy) -> dict[str, Any]:
    if layer == "mutual_information":
        return {
            "estimator": "sklearn_mutual_info_regression_ksg_average_both_directions",
            "neighbors": policy.mi_neighbors,
            "random_state": 0,
        }
    return {
        "test": "pairwise_linear_f_test_with_intercept",
        "lag": policy.granger_lag,
        "multiple_testing": "global_bh_deferred_to_exact_shard_merge",
    }


def _dependence_context(
    signal: np.ndarray,
    bus_ids: np.ndarray,
    topology: sp.csr_matrix,
    policy: GraphPolicy,
) -> tuple[DependenceContext, str]:
    candidates, candidate_identity = numerical.candidate_sets(
        signal,
        bus_ids,
        (topology,),
        pearson_screen_k=policy.pearson_screen_k,
    )
    frozen_candidates = tuple(np.ascontiguousarray(row, dtype=np.int64) for row in candidates)
    upstream: dict[str, str] = {}
    plans: dict[str, tuple[numerical.TargetShard, ...]] = {}
    for layer in ("mutual_information", "granger"):
        upstream[layer] = numerical.dependence_upstream_identity(
            signal,
            bus_ids,
            frozen_candidates,
            layer=layer,
            algorithm_policy=_algorithm_policy(layer, policy),
        )
        plans[layer] = numerical.make_target_shards(
            bus_ids,
            layer=layer,
            shard_count=policy.shard_count,
            upstream_identity_sha256=upstream[layer],
        )
    return (
        DependenceContext(signal, bus_ids, frozen_candidates, policy, upstream, plans),
        candidate_identity,
    )


def _initialize_worker(context: DependenceContext) -> None:
    global _WORKER_CONTEXT
    _WORKER_CONTEXT = context


def _compute_shard(layer: str, index: int) -> numerical.DependenceRowShard:
    context = _WORKER_CONTEXT
    if context is None:
        raise RuntimeError("dependence worker context is not initialized")
    plan = context.plans[layer][index]
    if layer == "mutual_information":
        return numerical.compute_mutual_information_row_shard(
            context.signal,
            context.bus_ids,
            context.candidates,
            plan,
            neighbors=context.policy.mi_neighbors,
            random_state=0,
        )
    return numerical.compute_granger_row_shard(
        context.signal,
        context.bus_ids,
        context.candidates,
        plan,
        lag=context.policy.granger_lag,
    )


def _process_context() -> multiprocessing.context.BaseContext:
    return multiprocessing.get_context("fork" if sys.platform.startswith("linux") else "spawn")


def _compute_dependence(
    context: DependenceContext, *, workers: int
) -> tuple[sp.csr_matrix, sp.csr_matrix, Mapping[str, Any]]:
    jobs = [
        (layer, index)
        for layer in ("mutual_information", "granger")
        for index in range(context.policy.shard_count)
    ]
    completed: dict[tuple[str, int], numerical.DependenceRowShard] = {}
    if workers == 1:
        _initialize_worker(context)
        for job in jobs:
            completed[job] = _compute_shard(*job)
    else:
        with ProcessPoolExecutor(
            max_workers=min(workers, len(jobs)),
            mp_context=_process_context(),
            initializer=_initialize_worker,
            initargs=(context,),
        ) as executor:
            futures = {executor.submit(_compute_shard, *job): job for job in jobs}
            for future in as_completed(futures):
                completed[futures[future]] = future.result()

    mi_shards = tuple(
        completed[("mutual_information", index)] for index in range(context.policy.shard_count)
    )
    granger_shards = tuple(
        completed[("granger", index)] for index in range(context.policy.shard_count)
    )
    mi, _mi_audit = numerical.merge_dependence_row_shards(
        context.bus_ids,
        context.candidates,
        mi_shards,
        layer="mutual_information",
        upstream_identity_sha256=context.upstream["mutual_information"],
        k=context.policy.layer_k,
    )
    granger, granger_audit = numerical.merge_dependence_row_shards(
        context.bus_ids,
        context.candidates,
        granger_shards,
        layer="granger",
        upstream_identity_sha256=context.upstream["granger"],
        k=context.policy.layer_k,
        granger_alpha=context.policy.granger_alpha,
    )
    return mi, granger, granger_audit


def _monthly_layers(
    signal: np.ndarray,
    timestamps_us: np.ndarray,
    bus_ids: np.ndarray,
    policy: GraphPolicy,
) -> tuple[list[sp.csr_matrix], list[dict[str, Any]]]:
    months = timestamps_us.astype("datetime64[us]").astype("datetime64[M]")
    layers: list[sp.csr_matrix] = []
    records: list[dict[str, Any]] = []
    for month in np.unique(months):
        rows = np.flatnonzero(months == month)
        if rows.size < policy.temporal_min_samples:
            raise GraphError(f"calendar-month slice {month} is too short")
        layer, _audit = numerical.topk_adjacency_by_detector_id(
            numerical.pearson_scores(signal[rows]),
            bus_ids,
            k=policy.layer_k,
        )
        layers.append(layer)
        records.append(
            {
                "calendar_month": str(month),
                "observation_count": int(rows.size),
                "first_timestamp_us": int(timestamps_us[rows[0]]),
                "last_timestamp_us": int(timestamps_us[rows[-1]]),
                "adjacency_sha256": numerical.sparse_matrix_sha256(layer),
            }
        )
    return layers, records


def _strict_adjacency(value: Any, *, node_count: int, label: str) -> sp.csr_matrix:
    if not sp.issparse(value):
        raise GraphError(f"{label} is not sparse")
    matrix = value.tocsr()
    matrix.sum_duplicates()
    matrix.sort_indices()
    matrix.eliminate_zeros()
    if (
        matrix.dtype != np.float64
        or matrix.shape != (node_count, node_count)
        or not np.isfinite(matrix.data).all()
        or np.any(matrix.data <= 0.0)
        or np.any(matrix.diagonal() != 0.0)
        or (matrix != matrix.T).nnz
    ):
        raise GraphError(f"{label} is not a finite symmetric weighted adjacency")
    return matrix


def _identity_payload(artifact: Mapping[str, Any]) -> dict[str, Any]:
    meta = artifact["meta"]
    return {
        "contract": GRAPH_CONTRACT,
        "scale_id": SCALE_ID,
        "mode": meta["artifact_mode"],
        "training_graph_input_manifest_sha256": meta["training_graph_input_manifest_sha256"],
        "bus_ids_sha256": numerical.actionable_array_sha256(artifact["bus_ids"]),
        "graph_fit_indices_sha256": numerical.actionable_array_sha256(
            artifact["graph_fit_indices"]
        ),
        "analysis_indices_sha256": numerical.actionable_array_sha256(artifact["analysis_indices"]),
        "dates_sha256": numerical.actionable_array_sha256(artifact["dates"]),
        "graph_fit_center_sha256": numerical.actionable_array_sha256(
            artifact["graph_fit_center_voltage_pu"]
        ),
        "graph_fit_scale_sha256": numerical.actionable_array_sha256(
            artifact["graph_fit_scale_voltage_pu"]
        ),
        "analysis_raw_sha256": numerical.actionable_array_sha256(artifact["X_raw"]),
        "analysis_centered_sha256": numerical.actionable_array_sha256(artifact["X"]),
        "graph_fit_signal_sha256": meta["graph_fit_signal_sha256"],
        "graph_policy": meta["graph_policy"],
        "signal_preprocessing": meta["signal_preprocessing"],
        "roll_forward": meta["roll_forward"],
        "candidate_sets_sha256": meta["candidate_sets_sha256"],
        "dependence_execution": meta["dependence_execution"],
        "temporal_slices": meta["temporal_slices"],
        "layer_sha256": meta["layer_sha256"],
    }


def validate_graph_artifact(artifact: Mapping[str, Any]) -> None:
    required = {
        "bus_ids",
        "X_raw",
        "X",
        "dates",
        "graph_fit_indices",
        "analysis_indices",
        "graph_fit_center_voltage_pu",
        "graph_fit_scale_voltage_pu",
        "W_electrical",
        "W_corr",
        "W_mi",
        "W_gran",
        "W_layer5",
        "meta",
    }
    if set(artifact) != required or not isinstance(artifact.get("meta"), Mapping):
        raise GraphError("SimBench graph artifact fields differ")
    meta = artifact["meta"]
    if meta.get("graph_contract") != GRAPH_CONTRACT or meta.get("scale_id") != SCALE_ID:
        raise GraphError("SimBench graph metadata contract differs")
    mode = meta.get("artifact_mode")
    if mode not in MODES:
        raise GraphError("SimBench graph artifact mode differs")
    ids = np.asarray(artifact["bus_ids"])
    raw = np.asarray(artifact["X_raw"])
    centered = np.asarray(artifact["X"])
    dates = np.asarray(artifact["dates"])
    fit_indices = np.asarray(artifact["graph_fit_indices"])
    analysis_indices = np.asarray(artifact["analysis_indices"])
    n = ids.size
    if (
        ids.dtype != np.int64
        or ids.ndim != 1
        or not np.all(np.diff(ids) > 0)
        or raw.dtype != np.float64
        or raw.ndim != 2
        or raw.shape[1] != n
        or centered.dtype != np.float64
        or centered.shape != raw.shape
        or not np.isfinite(raw).all()
        or not np.array_equal(centered, raw - raw.mean(axis=0, keepdims=True))
        or dates.dtype != np.dtype("datetime64[us]")
        or dates.shape != (raw.shape[0],)
        or fit_indices.dtype != np.int64
        or fit_indices.ndim != 1
        or fit_indices.size == 0
        or not np.array_equal(np.diff(fit_indices), np.ones(fit_indices.size - 1))
        or analysis_indices.dtype != np.int64
        or analysis_indices.shape != (raw.shape[0],)
        or analysis_indices.size == 0
        or not np.array_equal(np.diff(analysis_indices), np.ones(analysis_indices.size - 1))
        or np.any(np.diff(dates.astype(np.int64)) != 900_000_000)
    ):
        raise GraphError("SimBench graph signal or axes differ")
    center = np.asarray(artifact["graph_fit_center_voltage_pu"])
    scale = np.asarray(artifact["graph_fit_scale_voltage_pu"])
    if (
        center.dtype != np.float64
        or center.shape != (n,)
        or not np.isfinite(center).all()
        or scale.dtype != np.float64
        or scale.shape != (n,)
        or not np.isfinite(scale).all()
        or np.any(scale <= 0.0)
    ):
        raise GraphError("SimBench graph-fit voltage standardization differs")
    roll_forward = meta.get("roll_forward")
    expected_fit_rows = [int(fit_indices[0]), int(fit_indices[-1]) + 1]
    expected_analysis_rows = [
        int(analysis_indices[0]),
        int(analysis_indices[-1]) + 1,
    ]
    if (
        not isinstance(roll_forward, Mapping)
        or roll_forward.get("graph_fit_half_open_rows") != expected_fit_rows
        or roll_forward.get("analysis_half_open_rows") != expected_analysis_rows
        or meta.get("node_count") != n
        or meta.get("graph_fit_observation_count") != fit_indices.size
        or meta.get("analysis_observation_count") != analysis_indices.size
    ):
        raise GraphError("SimBench graph roll-forward axes differ")
    if mode == "deployment_all_train":
        if (
            not np.array_equal(fit_indices, analysis_indices)
            or int(fit_indices[0]) != 0
            or roll_forward.get("analysis_values_enter_graph_fit") is not True
        ):
            raise GraphError("deployment graph does not use the complete training partition")
    elif (
        int(fit_indices[0]) != 0
        or int(fit_indices[-1]) + 1 != int(analysis_indices[0])
        or roll_forward.get("analysis_values_enter_graph_fit") is not False
    ):
        raise GraphError("mechanism graph does not preserve its roll-forward boundary")
    layer_names = ("W_electrical", "W_corr", "W_mi", "W_gran")
    observed_layers = {
        name: numerical.sparse_matrix_sha256(
            _strict_adjacency(artifact[name], node_count=n, label=name)
        )
        for name in layer_names
    }
    temporal = artifact["W_layer5"]
    if not isinstance(temporal, list) or not temporal:
        raise GraphError("SimBench temporal graph layer is empty")
    observed_layers["W_layer5"] = [
        numerical.sparse_matrix_sha256(
            _strict_adjacency(value, node_count=n, label=f"W_layer5[{index}]")
        )
        for index, value in enumerate(temporal)
    ]
    if observed_layers != meta.get("layer_sha256"):
        raise GraphError("SimBench graph layer identities differ")
    temporal_records = meta.get("temporal_slices")
    if (
        not isinstance(temporal_records, list)
        or len(temporal_records) != len(temporal)
        or [record.get("adjacency_sha256") for record in temporal_records]
        != observed_layers["W_layer5"]
    ):
        raise GraphError("SimBench temporal slice records differ")
    identity = meta.get("graph_identity_sha256")
    if not isinstance(identity, str) or identity != numerical.canonical_sha256(
        _identity_payload(artifact)
    ):
        raise GraphError("SimBench graph artifact identity differs")
    preprocessing_text = json.dumps(meta.get("signal_preprocessing"), sort_keys=True)
    if "log1p" in preprocessing_text or "traffic" in preprocessing_text:
        raise GraphError("SimBench voltage artifact contains a traffic preprocessing field")


def build_graph_artifact(
    training: TrainingInput,
    *,
    mode: str,
    policy: GraphPolicy | None = None,
    workers: int = 1,
) -> dict[str, Any]:
    """Compute one voltage-specific graph artifact from training observations only."""

    if mode not in MODES:
        raise GraphError(f"unsupported graph mode: {mode}")
    if type(workers) is not int or workers < 1:
        raise GraphError("workers must be a positive integer")
    policy = GraphPolicy() if policy is None else policy
    row_count, node_count = training.voltage_pu.shape
    if mode == "deployment_all_train":
        fit_stop = row_count
        analysis_start = 0
        center = np.asarray(training.center_voltage_pu)
        scale = np.asarray(training.scale_voltage_pu)
        fit_signal = np.ascontiguousarray(training.model_input_z)
    else:
        fit_stop = _roll_forward_cutoff(row_count, policy.roll_forward_block_steps)
        analysis_start = fit_stop
        fit_voltage = np.asarray(training.voltage_pu[:fit_stop])
        center = np.ascontiguousarray(fit_voltage.mean(axis=0, dtype=np.float64))
        scale = np.ascontiguousarray(np.maximum(fit_voltage.std(axis=0, ddof=0), 1e-6))
        fit_signal = np.ascontiguousarray((fit_voltage - center[None, :]) / scale[None, :])
    policy.validate(node_count=node_count, observation_count=fit_stop)
    analysis_voltage = np.asarray(training.voltage_pu[analysis_start:])
    analysis_raw = np.ascontiguousarray(
        (analysis_voltage - center[None, :]) / scale[None, :], dtype=np.float64
    )
    analysis_signal = np.ascontiguousarray(analysis_raw - analysis_raw.mean(axis=0, keepdims=True))
    fit_indices = np.arange(fit_stop, dtype=np.int64)
    analysis_indices = np.arange(analysis_start, row_count, dtype=np.int64)
    fit_timestamps = np.asarray(training.timestamps_us[:fit_stop])
    analysis_dates = np.ascontiguousarray(
        np.asarray(training.timestamps_us[analysis_start:]).astype("datetime64[us]")
    )

    topology = numerical.canonical_undirected_adjacency(
        training.electrical_topology, node_count=node_count
    )
    corr, _corr_audit = numerical.topk_adjacency_by_detector_id(
        numerical.pearson_scores(fit_signal), training.bus_ids, k=policy.layer_k
    )
    context, candidate_identity = _dependence_context(
        fit_signal, training.bus_ids, topology, policy
    )
    mi, granger, granger_audit = _compute_dependence(context, workers=workers)
    temporal, temporal_records = _monthly_layers(
        fit_signal, fit_timestamps, training.bus_ids, policy
    )
    layer_hashes = {
        "W_electrical": numerical.sparse_matrix_sha256(topology),
        "W_corr": numerical.sparse_matrix_sha256(corr),
        "W_mi": numerical.sparse_matrix_sha256(mi),
        "W_gran": numerical.sparse_matrix_sha256(granger),
        "W_layer5": [numerical.sparse_matrix_sha256(value) for value in temporal],
    }
    preprocessing = {
        "source_signal": "bus_voltage_magnitude_pu",
        "graph_fit_scope": (
            "all_training_observations"
            if mode == "deployment_all_train"
            else "earlier_complete_week_training_block"
        ),
        "location": "per_bus_graph_fit_mean_voltage_pu",
        "scale": "max(per_bus_graph_fit_population_std_voltage_pu,1e-6)",
        "graph_fit_transform": "(voltage_pu-location)/scale",
        "spectral_analysis_centering": "subtract_per_bus_analysis_mean_after_standardization",
        "missing_value_imputation": "none_all_training_values_finite",
    }
    roll_forward = {
        "graph_fit_half_open_rows": [0, fit_stop],
        "analysis_half_open_rows": [analysis_start, row_count],
        "analysis_values_enter_graph_fit": mode == "deployment_all_train",
        "bus_universe": "fixed_from_training_boundary_before_graph_fit",
        "block_steps": policy.roll_forward_block_steps,
    }
    dependence = {
        "candidate_sets_sha256": candidate_identity,
        "candidate_screen": "static_electrical_one_two_hop_union_training_pearson",
        "mutual_information_upstream_sha256": context.upstream["mutual_information"],
        "granger_upstream_sha256": context.upstream["granger"],
        "target_shard_count": policy.shard_count,
        "granger_multiple_testing": "global_benjamini_hochberg_after_exact_shard_merge",
        "granger_audit": dict(granger_audit),
    }
    meta: dict[str, Any] = {
        "graph_contract": GRAPH_CONTRACT,
        "scale_id": SCALE_ID,
        "artifact_mode": mode,
        "training_graph_input_manifest_sha256": training.manifest["manifest_sha256"],
        "node_count": node_count,
        "graph_fit_observation_count": fit_stop,
        "analysis_observation_count": int(analysis_indices.size),
        "graph_fit_signal_sha256": numerical.actionable_array_sha256(fit_signal),
        "graph_policy": _policy_record(policy),
        "signal_preprocessing": preprocessing,
        "roll_forward": roll_forward,
        "candidate_sets_sha256": candidate_identity,
        "dependence_execution": dependence,
        "temporal_slices": temporal_records,
        "layer_sha256": layer_hashes,
    }
    artifact: dict[str, Any] = {
        "bus_ids": np.ascontiguousarray(training.bus_ids, dtype=np.int64),
        "X_raw": analysis_raw,
        "X": analysis_signal,
        "dates": analysis_dates,
        "graph_fit_indices": fit_indices,
        "analysis_indices": analysis_indices,
        "graph_fit_center_voltage_pu": np.ascontiguousarray(center, dtype=np.float64),
        "graph_fit_scale_voltage_pu": np.ascontiguousarray(scale, dtype=np.float64),
        "W_electrical": topology,
        "W_corr": corr,
        "W_mi": mi,
        "W_gran": granger,
        "W_layer5": temporal,
        "meta": meta,
    }
    meta["graph_identity_sha256"] = numerical.canonical_sha256(_identity_payload(artifact))
    validate_graph_artifact(artifact)
    return artifact


def _artifact_filename(artifact: Mapping[str, Any]) -> str:
    validate_graph_artifact(artifact)
    meta = artifact["meta"]
    return f"{SCALE_ID}__{meta['artifact_mode']}__{meta['graph_identity_sha256'][:16]}.pkl"


def publish_graph_bundle(
    output_directory: Path | str, artifacts: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """Publish the two graph artifacts and write their inventory last."""

    by_mode = {artifact["meta"]["artifact_mode"]: artifact for artifact in artifacts}
    if set(by_mode) != set(MODES) or len(artifacts) != len(MODES):
        raise GraphError("publication requires exactly one artifact for each formal mode")
    serialized: dict[str, tuple[str, bytes]] = {}
    for mode in MODES:
        artifact = by_mode[mode]
        validate_graph_artifact(artifact)
        serialized[mode] = (
            _artifact_filename(artifact),
            pickle.dumps(dict(artifact), protocol=pickle.HIGHEST_PROTOCOL),
        )
    output = Path(output_directory).absolute()
    if output.exists():
        raise GraphError(f"output already exists: {output}")
    if not output.parent.is_dir():
        raise GraphError("output parent must already exist")
    try:
        output.mkdir()
        records: list[dict[str, Any]] = []
        for mode in MODES:
            name, payload = serialized[mode]
            with (output / name).open("xb") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            records.append(
                {
                    "mode": mode,
                    "path": name,
                    "graph_identity_sha256": by_mode[mode]["meta"]["graph_identity_sha256"],
                }
            )
        inventory = {
            "schema": INVENTORY_SCHEMA,
            "scale_id": SCALE_ID,
            "expected_artifact_count": len(MODES),
            "completed_artifact_count": len(records),
            "failed_modes": [],
            "missing_modes": [],
            "artifacts": records,
            "complete": True,
            "inventory_published_last": True,
        }
        with (output / "inventory.json").open("xb") as handle:
            handle.write(boundary_adapter.canonical_json_bytes(inventory))
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException as exc:
        if output.exists():
            raise PartialPublicationError(
                f"partial graph publication preserved for inspection: {output}"
            ) from exc
        raise
    return inventory


def _verify_cwd() -> None:
    if Path.cwd().resolve() != REPO_ROOT.resolve():
        raise GraphError("cwd must be the repository root containing this worker")


def _verify_cpu_node() -> None:
    host = socket.gethostname().split(".", 1)[0].lower()
    if host not in CPU_NODES:
        raise GraphError("graph execution is restricted to node001--node006")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--training-graph-input", type=Path, required=True)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output-directory", type=Path)
    parser.add_argument("--workers", type=int, default=12)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    try:
        args = parse_args(argv)
        _verify_cwd()
        if args.run and args.output_directory is None:
            raise GraphError("--run requires --output-directory")
        if not args.run and args.output_directory is not None:
            raise GraphError("--output-directory is only valid with --run")
        if args.workers < 1:
            raise GraphError("--workers must be positive")
        training = load_training_input(args.training_graph_input)
        if not args.run:
            result = {
                "event": "stage2_simbench_power_l0_graph_verified_plan",
                "read_only": True,
                "scientific_computation_performed": False,
                "training_graph_input_manifest_sha256": training.manifest["manifest_sha256"],
                "artifact_modes": list(MODES),
                "write_performed": False,
            }
        else:
            _verify_cpu_node()
            policy = GraphPolicy()
            artifacts = [
                build_graph_artifact(training, mode=mode, policy=policy, workers=args.workers)
                for mode in MODES
            ]
            inventory = publish_graph_bundle(args.output_directory, artifacts)
            result = {
                "event": "stage2_simbench_power_l0_graph_bundle_published",
                "output_directory": str(args.output_directory.absolute()),
                "completed_artifact_count": inventory["completed_artifact_count"],
                "inventory": "inventory.json",
                "write_performed": True,
            }
        print(json.dumps(result, sort_keys=True), flush=True)
        return 0
    except PartialPublicationError as exc:
        print(
            json.dumps(
                {
                    "event": "stage2_simbench_power_l0_graph_partial",
                    "error": f"{type(exc).__name__}: {exc}",
                    "write_performed": "UNKNOWN_OR_PARTIAL",
                },
                sort_keys=True,
            ),
            file=sys.stderr,
            flush=True,
        )
        return 3
    except Exception as exc:
        print(
            json.dumps(
                {
                    "event": "stage2_simbench_power_l0_graph_blocked",
                    "error": f"{type(exc).__name__}: {exc}",
                    "write_performed": False,
                },
                sort_keys=True,
            ),
            file=sys.stderr,
            flush=True,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
