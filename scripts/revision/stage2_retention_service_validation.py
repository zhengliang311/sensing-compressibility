"""Validation-only control core for Stage 2 V2 retention--service curves.

This module deliberately stops before decoder training.  It provides the
leakage boundary, nested placement rankings, service-metric contract, and an
immutable manifest for a coarse retention sweep.  The validation boundary has
no argument or field through which held-out future observations can enter.

The executable entry point only writes a manifest.  It never launches a model,
opens a network connection, or reads an observation cache.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal

import numpy as np

from scripts.revision import stage2_stage1_guided_complete_ranking as guided_ranking

CONTRACT = "stage2_retention_service_validation_only_v2"
DEFAULT_Q_GRID = (0.02, 0.05, 0.10, 0.15, 0.20, 0.30, 0.50, 0.70)
DEFAULT_K_RATIO_GRID = (0.50, 0.75, 1.00, 1.25, 1.50, 2.00, 3.00, 4.00)
FORMAL_BUDGET_DESIGN = "formal_dual_grid"
LEGACY_BUDGET_DESIGN = "diagnostic_legacy_q_grid"
BUDGET_ROUNDING_POLICY = "round_half_up_floor_x_plus_0.5"
DEFAULT_MODEL_SEEDS = (0, 1, 2, 3, 4)
R2_EPSILON = 1e-12
SERVICE_METRIC_NAMES = (
    "r2_mean",
    "r2_median",
    "r2_pooled",
    "negative_r2_fraction",
    "rmse_original",
    "mae_original",
    "worst_decile_rmse_original",
    "worst_decile_mae_original",
)
SERVICE_METRIC_RECORD_NAMES = (
    *SERVICE_METRIC_NAMES,
    "r2_node_count",
    "node_count",
    "observation_count",
    "target_observation_count",
    "target_observation_fraction",
    "minimum_target_observations_per_node",
    "maximum_target_observations_per_node",
)
EVALUATION_SCHEMA = "validation_service_evaluation_v2"
EVENT_METRIC_NAMES = (
    "pr_auc",
    "sensitivity",
    "false_alarm_rate",
    "detection_rate_at_prespecified_false_alarm_rate",
)


class ContractError(ValueError):
    """A proposed validation plan violates the frozen interface."""


@dataclass(frozen=True, slots=True)
class DecoderContract:
    """One decoder arm in the placement-by-decoder factorial design."""

    decoder_id: str
    scientific_label: str
    node_feature_source: str
    graph_support_source: str
    graph_messages: bool
    fit_scope: str = "training_partition_only"
    placement_prefix: str = "shared_fixed_complete_ranking"
    selection_scope: str = "validation_only"


DECODER_CONTRACTS: dict[str, DecoderContract] = {
    "true_none": DecoderContract(
        decoder_id="true_none",
        scientific_label="true-none",
        node_feature_source="none",
        graph_support_source="none",
        graph_messages=False,
        fit_scope="training_observations_only",
    ),
    "spectral_only": DecoderContract(
        decoder_id="spectral_only",
        scientific_label="spectral-only",
        node_feature_source="train_only_spectral_node_features",
        graph_support_source="none",
        graph_messages=False,
    ),
    "train_only_graph_support": DecoderContract(
        decoder_id="train_only_graph_support",
        scientific_label="train-only graph-support",
        node_feature_source="train_only_spectral_node_features",
        graph_support_source="train_only_multilayer_graph",
        graph_messages=True,
    ),
}


@dataclass(frozen=True, slots=True)
class RetentionPoint:
    """One prefix of a complete, retention-independent ranking."""

    q: float
    k: int
    prefix_sha256: str


@dataclass(frozen=True, slots=True)
class FormalRetentionPoint:
    """One available integer budget from the formal two-grid union."""

    k: int
    realized_q: float
    realized_n_s_over_k_op: float
    prefix_sha256: str
    sources: tuple[dict[str, Any], ...]

    @property
    def q(self) -> float:
        """Compatibility accessor for run records and validation evaluation."""

        return self.realized_q

    def manifest_record(self) -> dict[str, Any]:
        return {
            "k": self.k,
            "realized_q": self.realized_q,
            "realized_n_s_over_K_op": self.realized_n_s_over_k_op,
            "prefix_sha256": self.prefix_sha256,
            "sources": [dict(source) for source in self.sources],
        }


@dataclass(frozen=True, slots=True)
class MetricRequirement:
    """A directional service requirement selected on validation metrics."""

    metric: str
    direction: Literal["at_least", "at_most"]
    threshold: float

    def __post_init__(self) -> None:
        if self.metric not in SERVICE_METRIC_NAMES:
            raise ContractError(f"unsupported service metric: {self.metric!r}")
        if self.direction not in {"at_least", "at_most"}:
            raise ContractError(f"unsupported threshold direction: {self.direction!r}")
        if not math.isfinite(float(self.threshold)):
            raise ContractError("service threshold must be finite")
        object.__setattr__(self, "threshold", float(self.threshold))


@dataclass(frozen=True, slots=True)
class SentinelInterface:
    """Optional fixed nodes that remain unobserved throughout the coarse grid."""

    node_indices: tuple[int, ...] | None = None

    def manifest_record(self, n_nodes: int) -> dict[str, Any]:
        if self.node_indices is None:
            return {
                "status": "unconfigured",
                "node_count": 0,
                "node_indices_sha256": None,
            }
        nodes = np.sort(_validated_indices(self.node_indices, label="sentinel node indices"))
        if np.any(nodes >= n_nodes):
            raise ContractError("sentinel node index is outside the network")
        return {
            "status": "configured",
            "node_count": int(len(nodes)),
            "node_indices": nodes.tolist(),
            "node_indices_sha256": index_sha256(nodes, domain="sentinel_nodes_v1"),
        }


@dataclass(frozen=True, slots=True)
class EventInterface:
    """Optional event definition; absence is explicit rather than silently omitted."""

    definition_id: str | None = None
    definition_sha256: str | None = None
    metric_names: tuple[str, ...] = EVENT_METRIC_NAMES

    def manifest_record(self) -> dict[str, Any]:
        if self.definition_id is None and self.definition_sha256 is None:
            return {
                "status": "unconfigured",
                "definition_id": None,
                "definition_sha256": None,
                "metric_names": [],
            }
        if not self.definition_id or not self.definition_sha256:
            raise ContractError(
                "a configured event interface requires both definition_id and definition_sha256"
            )
        _require_sha256(self.definition_sha256, label="event definition identity")
        if not self.metric_names:
            raise ContractError("a configured event interface requires metrics")
        if len(set(self.metric_names)) != len(self.metric_names):
            raise ContractError("configured event metrics must be unique")
        unknown = sorted(set(self.metric_names).difference(EVENT_METRIC_NAMES))
        if unknown:
            raise ContractError(f"unsupported event metrics: {unknown}")
        return {
            "status": "configured",
            "definition_id": self.definition_id,
            "definition_sha256": self.definition_sha256,
            "metric_names": list(self.metric_names),
        }


@dataclass(frozen=True, slots=True)
class ValidationSplitContract:
    """Frozen three-way index contract; only two partitions may be materialized here."""

    source_row_count: int
    policy_id: str
    policy_sha256: str
    train_indices: np.ndarray
    validation_indices: np.ndarray
    future_holdout_indices: np.ndarray

    def __post_init__(self) -> None:
        if self.source_row_count <= 0:
            raise ContractError("source_row_count must be positive")
        if not self.policy_id or not self.policy_id.strip():
            raise ContractError("split policy_id cannot be empty")
        _require_sha256(self.policy_sha256, label="split policy identity")
        train = _validated_indices(self.train_indices, label="training indices")
        validation = _validated_indices(self.validation_indices, label="validation indices")
        future = _validated_indices(
            self.future_holdout_indices,
            label="future holdout indices",
        )
        pairs = ((train, validation), (train, future), (validation, future))
        if any(np.intersect1d(left, right).size for left, right in pairs):
            raise ContractError("frozen split partitions overlap")
        combined = np.concatenate((train, validation, future))
        if not np.array_equal(np.sort(combined), np.arange(self.source_row_count)):
            raise ContractError("frozen split must assign every source row exactly once")
        object.__setattr__(self, "policy_id", self.policy_id.strip())
        object.__setattr__(self, "train_indices", _readonly_vector(train))
        object.__setattr__(self, "validation_indices", _readonly_vector(validation))
        object.__setattr__(self, "future_holdout_indices", _readonly_vector(future))

    @property
    def identity_sha256(self) -> str:
        payload = {
            "schema": "validation_split_contract_v1",
            "source_row_count": int(self.source_row_count),
            "policy_id": self.policy_id,
            "policy_sha256": self.policy_sha256,
            "train_index_sha256": index_sha256(
                self.train_indices,
                domain="training_indices_v2",
            ),
            "validation_index_sha256": index_sha256(
                self.validation_indices,
                domain="validation_indices_v2",
            ),
            "future_holdout_index_sha256": index_sha256(
                self.future_holdout_indices,
                domain="future_holdout_indices_v2",
            ),
        }
        return canonical_sha256(payload)


@dataclass(frozen=True, slots=True)
class ValidationOnlyData:
    """Materialized train/validation observations with no future-data member."""

    train_observations: np.ndarray
    validation_observations: np.ndarray
    train_indices: np.ndarray
    validation_indices: np.ndarray
    split_identity_sha256: str
    source_identity_sha256: str
    train_observation_mask: np.ndarray | None = None
    validation_observation_mask: np.ndarray | None = None

    def __post_init__(self) -> None:
        train_idx, validation_idx = validate_partition_indices(
            self.train_indices,
            self.validation_indices,
        )
        train = _readonly_matrix(self.train_observations, label="training observations")
        validation = _readonly_matrix(
            self.validation_observations,
            label="validation observations",
        )
        if train.shape[0] != len(train_idx):
            raise ContractError("training observation count differs from its index count")
        if validation.shape[0] != len(validation_idx):
            raise ContractError("validation observation count differs from its index count")
        if train.shape[1] != validation.shape[1]:
            raise ContractError("training and validation node counts differ")
        train_mask = _readonly_observation_mask(
            self.train_observation_mask,
            shape=train.shape,
            label="training observation mask",
        )
        validation_mask = _readonly_observation_mask(
            self.validation_observation_mask,
            shape=validation.shape,
            label="validation observation mask",
        )
        _validate_masked_observations(train, train_mask, label="training observations")
        _validate_masked_observations(
            validation,
            validation_mask,
            label="validation observations",
        )
        _require_sha256(self.split_identity_sha256, label="split contract identity")
        _require_sha256(
            self.source_identity_sha256,
            label="validation-visible source identity",
        )
        object.__setattr__(self, "train_observations", train)
        object.__setattr__(self, "validation_observations", validation)
        object.__setattr__(self, "train_indices", _readonly_vector(train_idx))
        object.__setattr__(self, "validation_indices", _readonly_vector(validation_idx))
        object.__setattr__(self, "train_observation_mask", train_mask)
        object.__setattr__(self, "validation_observation_mask", validation_mask)

    @property
    def n_nodes(self) -> int:
        return int(self.train_observations.shape[1])

    def identity_record(self) -> dict[str, Any]:
        return {
            "train_observation_sha256": array_sha256(
                self.train_observations,
                domain="training_observations_v1",
            ),
            "validation_observation_sha256": array_sha256(
                self.validation_observations,
                domain="validation_observations_v1",
            ),
            "train_observation_mask_sha256": array_sha256(
                self.train_observation_mask,
                domain="training_observation_mask_v1",
            ),
            "validation_observation_mask_sha256": array_sha256(
                self.validation_observation_mask,
                domain="validation_observation_mask_v1",
            ),
        }


@dataclass(frozen=True, slots=True)
class ValidationCurvePoint:
    """Service values for one validation-only retention prefix."""

    q: float
    k: int
    prefix_sha256: str
    metrics: Mapping[str, float]
    split_identity_sha256: str
    source_identity_sha256: str
    evaluation_identity_sha256: str
    partition: Literal["validation"] = "validation"
    curve_point_identity_sha256: str = field(init=False)

    def __post_init__(self) -> None:
        _validate_q(self.q)
        if self.partition != "validation":
            raise ContractError("curve points must come from the validation partition")
        if self.k <= 0:
            raise ContractError("retention point k must be positive")
        _require_sha256(self.prefix_sha256, label="prefix identity")
        _require_sha256(self.split_identity_sha256, label="split identity")
        _require_sha256(self.source_identity_sha256, label="source identity")
        _require_sha256(self.evaluation_identity_sha256, label="evaluation identity")
        missing = sorted(set(SERVICE_METRIC_NAMES).difference(self.metrics))
        if missing:
            raise ContractError(f"validation curve point missing metrics: {missing}")
        for name in SERVICE_METRIC_NAMES:
            value = self.metrics[name]
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float, np.integer, np.floating))
                or not math.isfinite(float(value))
            ):
                raise ContractError(f"validation metric {name!r} must be finite")
        frozen_metrics = MappingProxyType(
            {name: float(self.metrics[name]) for name in SERVICE_METRIC_NAMES}
        )
        object.__setattr__(self, "metrics", frozen_metrics)
        point_identity = canonical_sha256(
            {
                "schema": "validation_curve_point_v1",
                "partition": "validation",
                "q": float(self.q),
                "k": int(self.k),
                "prefix_sha256": self.prefix_sha256,
                "split_identity_sha256": self.split_identity_sha256,
                "source_identity_sha256": self.source_identity_sha256,
                "evaluation_identity_sha256": self.evaluation_identity_sha256,
                "metrics": dict(frozen_metrics),
            }
        )
        object.__setattr__(self, "curve_point_identity_sha256", point_identity)


def _readonly_vector(values: np.ndarray) -> np.ndarray:
    out = np.array(values, dtype=np.int64, copy=True).reshape(-1)
    out.setflags(write=False)
    return out


def _readonly_matrix(values: object, *, label: str) -> np.ndarray:
    out = np.array(values, copy=True)
    if out.ndim != 2 or min(out.shape) <= 0:
        raise ContractError(f"{label} must be a non-empty two-dimensional array")
    if out.dtype.kind not in "iufb":
        raise ContractError(f"{label} must be numeric")
    out.setflags(write=False)
    return out


def _readonly_observation_mask(
    values: object | None,
    *,
    shape: tuple[int, int],
    label: str,
) -> np.ndarray:
    if values is None:
        out = np.ones(shape, dtype=np.bool_)
    else:
        out = np.array(values, copy=True)
        if out.dtype != np.bool_ or out.shape != shape:
            raise ContractError(f"{label} must be boolean and match its observation array")
    out.setflags(write=False)
    return out


def _validate_masked_observations(
    observations: np.ndarray,
    observation_mask: np.ndarray,
    *,
    label: str,
) -> None:
    if np.any(observation_mask & ~np.isfinite(observations)):
        raise ContractError(f"{label} contain a non-finite observed target")


def _validated_indices(values: Sequence[int] | np.ndarray, *, label: str) -> np.ndarray:
    raw = np.asarray(values)
    if raw.ndim != 1 or len(raw) == 0:
        raise ContractError(f"{label} must be a non-empty one-dimensional sequence")
    if raw.dtype.kind not in "iu":
        integer_valued = raw.dtype.kind == "f" and np.all(np.isfinite(raw))
        integer_valued = integer_valued and np.all(raw == np.floor(raw))
        if not integer_valued:
            raise ContractError(f"{label} must contain integers")
    out = raw.astype(np.int64, copy=False)
    if np.any(out < 0):
        raise ContractError(f"{label} must be non-negative")
    if len(np.unique(out)) != len(out):
        raise ContractError(f"{label} contains duplicate indices")
    return out


def validate_partition_indices(
    train_indices: Sequence[int] | np.ndarray,
    validation_indices: Sequence[int] | np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Validate the only two partitions visible to this module."""

    train = _validated_indices(train_indices, label="training indices")
    validation = _validated_indices(validation_indices, label="validation indices")
    if np.intersect1d(train, validation).size:
        raise ContractError("training and validation indices overlap")
    return train, validation


def index_validation_only(
    observation_source: Any,
    *,
    split: ValidationSplitContract,
    source_identity_sha256: str,
) -> ValidationOnlyData:
    """Index exactly the training and validation rows from an array-like source."""

    _require_sha256(
        source_identity_sha256,
        label="validation-visible source identity",
    )
    train = observation_source[split.train_indices]
    validation = observation_source[split.validation_indices]
    return ValidationOnlyData(
        train,
        validation,
        split.train_indices,
        split.validation_indices,
        split.identity_sha256,
        source_identity_sha256,
    )


def load_validation_only(
    partition_loader: Callable[[Literal["train", "validation"]], object],
    *,
    split: ValidationSplitContract,
    source_identity_sha256: str,
) -> ValidationOnlyData:
    """Load exactly two named partitions; no future-partition name is requested."""

    _require_sha256(
        source_identity_sha256,
        label="validation-visible source identity",
    )
    train = partition_loader("train")
    validation = partition_loader("validation")
    return ValidationOnlyData(
        train,
        validation,
        split.train_indices,
        split.validation_indices,
        split.identity_sha256,
        source_identity_sha256,
    )


def canonical_json_bytes(payload: Mapping[str, Any]) -> bytes:
    """Serialize a JSON object deterministically and reject NaN/Infinity."""

    return (
        json.dumps(
            payload,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def canonical_sha256(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical_json_bytes(payload)).hexdigest()


def _require_exact_json_value(observed: object, expected: object, *, label: str) -> None:
    """Compare JSON values without Python's bool/int or int/float aliases."""

    try:
        observed_bytes = canonical_json_bytes({"value": observed})
        expected_bytes = canonical_json_bytes({"value": expected})
    except (TypeError, ValueError):
        raise ContractError(f"{label} is not canonical JSON") from None
    if observed_bytes != expected_bytes:
        raise ContractError(f"{label} differs from the frozen contract")


def array_sha256(values: np.ndarray, *, domain: str) -> str:
    array = np.ascontiguousarray(values)
    if array.dtype.hasobject:
        raise ContractError("object arrays cannot be identity-hashed")
    digest = hashlib.sha256()
    digest.update(domain.encode("utf-8") + b"\0")
    digest.update(array.dtype.str.encode("ascii") + b"\0")
    digest.update(np.asarray(array.shape, dtype="<i8").tobytes())
    digest.update(memoryview(array).cast("B"))
    return digest.hexdigest()


def index_sha256(values: Sequence[int] | np.ndarray, *, domain: str) -> str:
    indices = np.asarray(values, dtype="<i8").reshape(-1)
    return array_sha256(indices, domain=domain)


def _require_sha256(value: object, *, label: str) -> None:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(ch not in "0123456789abcdef" for ch in value)
    ):
        raise ContractError(f"{label} must be a lower-case SHA-256 hex digest")


def validate_complete_ranking(
    ranking: Sequence[int] | np.ndarray,
    *,
    n_nodes: int | None = None,
) -> np.ndarray:
    """Return a checked physical-node permutation."""

    values = _validated_indices(ranking, label="complete ranking")
    expected_n = len(values) if n_nodes is None else int(n_nodes)
    if expected_n <= 0:
        raise ContractError("n_nodes must be positive")
    if len(values) != expected_n or not np.array_equal(np.sort(values), np.arange(expected_n)):
        raise ContractError("complete ranking must be a permutation of every physical node")
    return values


def _physical_topology_arrays(
    physical_graph: object,
) -> tuple[tuple[int, int], np.ndarray, np.ndarray]:
    shape = getattr(physical_graph, "shape", None)
    if shape is None or len(shape) != 2 or shape[0] != shape[1] or shape[0] <= 0:
        raise ContractError("physical graph must be a non-empty square matrix")
    if hasattr(physical_graph, "tocsr"):
        try:
            graph = physical_graph.tocsr(copy=True)
        except (TypeError, ValueError) as error:
            raise ContractError("physical graph must be numeric") from error
        if graph.data.dtype.kind not in "iufb":
            raise ContractError("physical graph must be numeric")
        if not np.all(np.isfinite(graph.data)):
            raise ContractError("physical graph must contain only finite values")
        graph.setdiag(0)
        graph.sum_duplicates()
        if not np.all(np.isfinite(graph.data)):
            raise ContractError("physical graph must contain only finite values")
        graph.eliminate_zeros()
        graph.data = np.ones(graph.nnz, dtype=np.uint8)
        graph.sort_indices()
        if (graph != graph.transpose()).nnz:
            raise ContractError("physical graph topology must be symmetric")
        indptr = np.asarray(graph.indptr, dtype="<i8")
        indices = np.asarray(graph.indices, dtype="<i8")
    else:
        graph = np.asarray(physical_graph)
        if graph.dtype.kind not in "iufb":
            raise ContractError("physical graph must be numeric")
        if not np.all(np.isfinite(graph)):
            raise ContractError("physical graph must contain only finite values")
        graph = graph.copy()
        np.fill_diagonal(graph, 0)
        mask = graph != 0
        if not np.array_equal(mask, mask.T):
            raise ContractError("physical graph topology must be symmetric")
        _, columns = np.nonzero(mask)
        counts = np.count_nonzero(mask, axis=1)
        indptr = np.concatenate(([0], np.cumsum(counts))).astype("<i8", copy=False)
        indices = columns.astype("<i8", copy=False)
    return (int(shape[0]), int(shape[1])), indptr, indices


def physical_graph_sha256(physical_graph: object) -> str:
    """Hash the unweighted, loop-free physical topology in canonical CSR form."""

    shape, indptr, indices = _physical_topology_arrays(physical_graph)
    digest = hashlib.sha256()
    digest.update(b"unweighted_physical_topology_csr_v1\0")
    digest.update(np.asarray(shape, dtype="<i8").tobytes())
    digest.update(indptr.tobytes())
    digest.update(indices.tobytes())
    return digest.hexdigest()


def physical_degree_scores(physical_graph: object) -> np.ndarray:
    """Return unweighted physical degrees for a dense or SciPy-like sparse graph."""

    _, indptr, _ = _physical_topology_arrays(physical_graph)
    return np.diff(indptr).astype(np.int64, copy=False)


def _validated_seed(value: int, *, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise ContractError(f"{label} must be an integer")
    seed = int(value)
    if seed < 0:
        raise ContractError(f"{label} must be non-negative")
    return seed


def _ranking_from_physical_degrees(
    physical_degrees: Sequence[int] | np.ndarray,
    *,
    n_nodes: int,
    reserved_mask: np.ndarray,
) -> np.ndarray:
    raw = np.asarray(physical_degrees)
    if raw.ndim != 1 or len(raw) != n_nodes or raw.dtype.kind not in "iu":
        raise ContractError("physical degrees must be an integer vector of length n_nodes")
    degree = raw.astype(np.int64, copy=False)
    if np.any(degree < 0) or np.any(degree >= n_nodes):
        raise ContractError("physical degrees are outside the valid simple-topology range")
    ordered = np.lexsort((np.arange(n_nodes, dtype=np.int64), -degree))
    front = ordered[~reserved_mask[ordered]]
    tail = ordered[reserved_mask[ordered]]
    return np.concatenate((front, tail)).astype(np.int64, copy=False)


def build_complete_ranking(
    n_nodes: int,
    *,
    method: Literal["random", "physical_degree"],
    ranking_seed: int | None = None,
    physical_graph: object | None = None,
    reserved_nodes: Sequence[int] | np.ndarray = (),
) -> np.ndarray:
    """Build one complete ranking before any retention budget is considered.

    Reserved nodes are placed after deployable nodes, allowing a configured
    fixed-sentinel set to remain outside every preregistered coarse prefix.
    """

    if n_nodes <= 0:
        raise ContractError("n_nodes must be positive")
    if len(reserved_nodes):
        reserved = _validated_indices(reserved_nodes, label="reserved nodes")
        if np.any(reserved >= n_nodes):
            raise ContractError("reserved node index is outside the network")
    else:
        reserved = np.empty(0, dtype=np.int64)
    reserved_mask = np.zeros(n_nodes, dtype=bool)
    reserved_mask[reserved] = True
    deployable = np.flatnonzero(~reserved_mask)

    if method == "random":
        if ranking_seed is None:
            raise ContractError("random ranking requires an integer ranking_seed")
        generator = np.random.Generator(
            np.random.PCG64(_validated_seed(ranking_seed, label="ranking_seed"))
        )
        front = generator.permutation(deployable)
        tail = np.sort(reserved)
    elif method == "physical_degree":
        if ranking_seed is not None:
            raise ContractError("physical-degree ranking is deterministic and takes no seed")
        if physical_graph is None:
            raise ContractError("physical-degree ranking requires the physical graph")
        degree = physical_degree_scores(physical_graph)
        if len(degree) != n_nodes:
            raise ContractError("physical graph size differs from n_nodes")
        # Primary key: descending unweighted degree.  Tie-break: ascending node index.
        ranking = _ranking_from_physical_degrees(
            degree,
            n_nodes=n_nodes,
            reserved_mask=reserved_mask,
        )
        return validate_complete_ranking(ranking, n_nodes=n_nodes)
    else:
        raise ContractError(f"unsupported placement method: {method!r}")

    ranking = np.concatenate((front, tail)).astype(np.int64, copy=False)
    return validate_complete_ranking(ranking, n_nodes=n_nodes)


def _validate_q(q: float) -> None:
    if not math.isfinite(float(q)) or not 0.0 < float(q) < 1.0:
        raise ContractError(f"retention fraction must be in (0, 1), got {q!r}")


def retention_grid(
    ranking: Sequence[int] | np.ndarray,
    q_values: Sequence[float] = DEFAULT_Q_GRID,
) -> tuple[RetentionPoint, ...]:
    """Derive all nested budgets from prefixes of the same complete ranking."""

    complete = validate_complete_ranking(ranking)
    if len(complete) < 2:
        raise ContractError("retention service requires at least two physical nodes")
    q_grid = tuple(float(q) for q in q_values)
    if not q_grid:
        raise ContractError("retention grid cannot be empty")
    for q in q_grid:
        _validate_q(q)
    if any(right <= left for left, right in zip(q_grid, q_grid[1:], strict=False)):
        raise ContractError("retention fractions must be unique and strictly increasing")

    points: list[RetentionPoint] = []
    for q in q_grid:
        # Match the established Stage 2 retention-count convention so a frozen
        # historical budget is comparable when every other identity also agrees.
        k = max(1, min(len(complete) - 1, int(round(q * len(complete)))))
        prefix = complete[:k]
        points.append(
            RetentionPoint(
                q=q,
                k=k,
                prefix_sha256=index_sha256(prefix, domain="ordered_ranking_prefix_v2"),
            )
        )
    return tuple(points)


def _round_half_up(value: float | Fraction) -> int:
    if isinstance(value, Fraction):
        exact = value
    else:
        if not math.isfinite(value):
            raise ContractError("budget before rounding must be finite and non-negative")
        exact = Fraction(str(value))
    if exact < 0:
        raise ContractError("budget before rounding must be finite and non-negative")
    return (2 * exact.numerator + exact.denominator) // (2 * exact.denominator)


def formal_dual_retention_grid(
    ranking: Sequence[int] | np.ndarray,
    *,
    K_op: int,
    deployable_capacity: int,
    q_values: Sequence[float] = DEFAULT_Q_GRID,
    k_ratio_values: Sequence[float] = DEFAULT_K_RATIO_GRID,
) -> tuple[tuple[FormalRetentionPoint, ...], tuple[dict[str, Any], ...]]:
    """Create the integer union of the formal q and n_s/K_op budget grids.

    Each request is rounded by ``floor(x + 0.5)``.  Requests below one sensor
    or beyond the deployable (non-sentinel) prefix are retained as explicit
    unavailable records rather than clamped to a different scientific budget.
    """

    complete = validate_complete_ranking(ranking)
    n_nodes = len(complete)
    if isinstance(K_op, bool) or not isinstance(K_op, (int, np.integer)) or K_op <= 0:
        raise ContractError("formal budget reference K_op must be a positive integer")
    K_op = int(K_op)
    if K_op > n_nodes:
        raise ContractError("formal budget reference K_op exceeds the node count")
    if (
        isinstance(deployable_capacity, bool)
        or not isinstance(deployable_capacity, (int, np.integer))
        or not K_op <= deployable_capacity <= n_nodes
    ):
        raise ContractError("deployable capacity must lie between K_op and the node count")
    deployable_capacity = int(deployable_capacity)

    q_grid = tuple(float(value) for value in q_values)
    ratio_grid = tuple(float(value) for value in k_ratio_values)
    if q_grid != DEFAULT_Q_GRID or ratio_grid != DEFAULT_K_RATIO_GRID:
        raise ContractError("formal budget design requires the fixed unified two-grid values")
    for q in q_grid:
        _validate_q(q)
    if any(right <= left for left, right in zip(q_grid, q_grid[1:], strict=False)):
        raise ContractError("formal retention fractions must be strictly increasing")
    if any(not math.isfinite(value) or value <= 0.0 for value in ratio_grid):
        raise ContractError("formal n_s/K_op ratios must be finite and positive")
    if any(right <= left for left, right in zip(ratio_grid, ratio_grid[1:], strict=False)):
        raise ContractError("formal n_s/K_op ratios must be strictly increasing")

    requests: list[dict[str, Any]] = []
    sources_by_k: dict[int, list[dict[str, Any]]] = {}

    def add_request(*, family: str, value: float, scale: int) -> None:
        unrounded_exact = Fraction(str(value)) * scale
        unrounded = float(unrounded_exact)
        rounded = _round_half_up(unrounded_exact)
        request_id = f"{family}:{format(value, '.17g')}"
        if rounded < 1:
            status = "unavailable"
            reason = "rounded_budget_below_one_sensor"
            union_k: int | None = None
        elif rounded > deployable_capacity:
            status = "unavailable"
            reason = "rounded_budget_exceeds_deployable_capacity"
            union_k = None
        elif rounded == n_nodes:
            status = "unavailable"
            reason = "rounded_budget_leaves_no_reconstruction_targets"
            union_k = None
        else:
            status = "available"
            reason = None
            union_k = rounded
            sources_by_k.setdefault(rounded, []).append(
                {
                    "request_id": request_id,
                    "source_grid": family,
                    "requested_value": value,
                }
            )
        requests.append(
            {
                "request_id": request_id,
                "source_grid": family,
                "requested_value": value,
                "unrounded_budget": unrounded,
                "rounded_budget": rounded,
                "rounding_policy": BUDGET_ROUNDING_POLICY,
                "status": status,
                "unavailable_reason": reason,
                "union_k": union_k,
            }
        )

    for q in q_grid:
        add_request(family="retention_fraction_q", value=q, scale=n_nodes)
    for ratio in ratio_grid:
        add_request(
            family="sensor_count_over_K_op",
            value=ratio,
            scale=K_op,
        )

    points = tuple(
        FormalRetentionPoint(
            k=k,
            realized_q=float(k / n_nodes),
            realized_n_s_over_k_op=float(k / K_op),
            prefix_sha256=index_sha256(
                complete[:k],
                domain="ordered_ranking_prefix_v2",
            ),
            sources=tuple(sources_by_k[k]),
        )
        for k in sorted(sources_by_k)
    )
    if not points:
        raise ContractError("formal two-grid design has no realizable sensor budget")
    return points, tuple(requests)


def service_metrics(
    true_original: np.ndarray,
    predicted_original: np.ndarray,
    reference_mean_original: Sequence[float] | np.ndarray,
    *,
    node_indices: Sequence[int] | np.ndarray | None = None,
    observation_mask: np.ndarray | None = None,
) -> dict[str, float | int]:
    """Compute service metrics only where an original-unit target was observed."""

    true = np.asarray(true_original, dtype=np.float64)
    predicted = np.asarray(predicted_original, dtype=np.float64)
    if true.ndim != 2 or true.shape != predicted.shape or min(true.shape) <= 0:
        raise ContractError("true and predicted arrays must have the same non-empty 2-D shape")
    if not np.all(np.isfinite(predicted)):
        raise ContractError("service predictions must be finite")
    mask = (
        np.ones(true.shape, dtype=np.bool_)
        if observation_mask is None
        else np.asarray(observation_mask)
    )
    if mask.dtype != np.bool_ or mask.shape != true.shape:
        raise ContractError("service observation mask must be boolean and match the arrays")
    if np.any(mask & ~np.isfinite(true)):
        raise ContractError("service targets must be finite wherever they are observed")
    reference = np.asarray(reference_mean_original, dtype=np.float64)
    if reference.ndim == 2 and reference.shape[0] == 1:
        reference = reference[0]
    if reference.shape != (true.shape[1],) or not np.all(np.isfinite(reference)):
        raise ContractError("reference mean must be finite and contain one value per node")
    if node_indices is None:
        nodes = np.arange(true.shape[1], dtype=np.int64)
    else:
        nodes = _validated_indices(node_indices, label="metric node indices")
        if np.any(nodes >= true.shape[1]):
            raise ContractError("metric node index is outside the network")

    target = true[:, nodes]
    estimate = predicted[:, nodes]
    target_mask = mask[:, nodes]
    observed_per_node = np.sum(target_mask, axis=0, dtype=np.int64)
    evaluable = observed_per_node > 0
    if not np.any(evaluable):
        raise ContractError("service metric subset has no observed targets")
    safe_target = np.where(target_mask, target, 0.0)
    centered = np.where(target_mask, target - reference[nodes][None, :], 0.0)
    residual = np.where(target_mask, estimate - safe_target, 0.0)
    ss_res_all = np.sum(residual**2, axis=0)
    ss_tot_all = np.sum(centered**2, axis=0)
    ss_res = ss_res_all[evaluable]
    ss_tot = ss_tot_all[evaluable]
    per_node_r2 = 1.0 - ss_res / (ss_tot + R2_EPSILON)
    pooled_r2 = 1.0 - float(np.sum(ss_res)) / (float(np.sum(ss_tot)) + R2_EPSILON)
    node_rmse = np.sqrt(ss_res / observed_per_node[evaluable])
    node_mae = np.sum(np.abs(residual), axis=0)[evaluable] / observed_per_node[evaluable]
    tail_count = max(1, int(math.ceil(0.10 * int(np.sum(evaluable)))))
    worst_rmse = np.sort(node_rmse)[-tail_count:]
    worst_mae = np.sort(node_mae)[-tail_count:]
    target_observation_count = int(np.sum(observed_per_node))
    requested_target_count = int(target_mask.size)
    return {
        "r2_mean": float(np.mean(per_node_r2)),
        "r2_median": float(np.median(per_node_r2)),
        "r2_pooled": float(pooled_r2),
        "negative_r2_fraction": float(np.mean(per_node_r2 < 0.0)),
        "rmse_original": float(np.sqrt(np.sum(ss_res) / target_observation_count)),
        "mae_original": float(np.sum(np.abs(residual)) / target_observation_count),
        "worst_decile_rmse_original": float(np.mean(worst_rmse)),
        "worst_decile_mae_original": float(np.mean(worst_mae)),
        "r2_node_count": int(np.sum(evaluable)),
        "node_count": int(len(nodes)),
        "observation_count": int(target.shape[0]),
        "target_observation_count": target_observation_count,
        "target_observation_fraction": float(target_observation_count / requested_target_count),
        "minimum_target_observations_per_node": int(np.min(observed_per_node)),
        "maximum_target_observations_per_node": int(np.max(observed_per_node)),
    }


def _training_reference_mean(data: ValidationOnlyData) -> np.ndarray:
    train = np.asarray(data.train_observations, dtype=np.float64)
    mask = np.asarray(data.train_observation_mask, dtype=np.bool_)
    observed = np.sum(mask, axis=0, dtype=np.int64)
    if np.any(observed <= 0):
        raise ContractError("every service node requires an observed training reference")
    total = np.sum(np.where(mask, train, 0.0), axis=0)
    reference = total / observed
    if not np.all(np.isfinite(reference)):
        raise ContractError("training reference mean is non-finite")
    return reference


def _validate_retention_point(
    ranking: Sequence[int] | np.ndarray,
    point: RetentionPoint,
) -> tuple[np.ndarray, RetentionPoint]:
    complete = validate_complete_ranking(ranking)
    expected = retention_grid(complete, (point.q,))[0]
    if point != expected:
        raise ContractError("retention point does not match the frozen ranking prefix")
    return complete, expected


def evaluate_validation_service(
    data: ValidationOnlyData,
    validation_prediction_original: np.ndarray,
    *,
    ranking: Sequence[int] | np.ndarray,
    retention_point: RetentionPoint,
    sentinel: SentinelInterface | None = None,
) -> dict[str, Any]:
    """Evaluate all-network, dynamic-unretained, and optional sentinel service.

    Retained nodes use their observed values in the all-network vector.  The
    returned record contains scalars and identities only, never observations.
    """

    sentinel = SentinelInterface() if sentinel is None else sentinel
    predicted = np.asarray(validation_prediction_original, dtype=np.float64)
    truth = np.asarray(data.validation_observations, dtype=np.float64)
    if predicted.shape != truth.shape:
        raise ContractError("validation prediction shape differs from validation observations")
    complete, point = _validate_retention_point(ranking, retention_point)
    if len(complete) != data.n_nodes:
        raise ContractError("complete ranking node count differs from validation data")
    selected = complete[: point.k]
    unretained = np.setdiff1d(np.arange(data.n_nodes), selected)
    reference = _training_reference_mean(data)
    validation_mask = np.asarray(data.validation_observation_mask, dtype=np.bool_)
    all_node_prediction = predicted.copy()
    selected_mask = validation_mask[:, selected]
    all_node_prediction[:, selected] = np.where(
        selected_mask,
        truth[:, selected],
        all_node_prediction[:, selected],
    )
    result: dict[str, Any] = {
        "schema": EVALUATION_SCHEMA,
        "partition": "validation",
        "split_identity_sha256": data.split_identity_sha256,
        "source_identity_sha256": data.source_identity_sha256,
        "q": float(point.q),
        "k": int(point.k),
        "prefix_sha256": point.prefix_sha256,
        "ranking_sha256": index_sha256(complete, domain="complete_ranking_v2"),
        "selected_node_count": int(len(selected)),
        "selected_nodes_sha256": index_sha256(
            np.sort(selected),
            domain="selected_sensor_set_v2",
        ),
        "all_nodes": service_metrics(
            truth,
            all_node_prediction,
            reference,
            observation_mask=validation_mask,
        ),
        "dynamic_unretained_nodes": service_metrics(
            truth,
            predicted,
            reference,
            node_indices=unretained,
            observation_mask=validation_mask,
        ),
    }
    sentinel_record = sentinel.manifest_record(data.n_nodes)
    if sentinel_record["status"] == "configured":
        sentinel_nodes = np.asarray(sentinel_record["node_indices"], dtype=np.int64)
        if np.intersect1d(selected, sentinel_nodes).size:
            raise ContractError("fixed sentinel nodes cannot be retained sensors")
        result["sentinel_nodes"] = {
            **sentinel_record,
            "metrics": service_metrics(
                truth,
                predicted,
                reference,
                node_indices=sentinel_nodes,
                observation_mask=validation_mask,
            ),
        }
    else:
        result["sentinel_nodes"] = sentinel_record
    assert_validation_only_schema(result)
    result["evaluation_identity_sha256"] = canonical_sha256(result)
    return result


def _verify_service_metric_record(record: object, *, label: str) -> Mapping[str, Any]:
    if not isinstance(record, Mapping) or set(record) != set(SERVICE_METRIC_RECORD_NAMES):
        raise ContractError(f"{label} differs from the frozen service metric schema")
    for name in SERVICE_METRIC_NAMES:
        value = record[name]
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float, np.integer, np.floating))
            or not math.isfinite(float(value))
        ):
            raise ContractError(f"{label} metric {name!r} must be finite")
    for name in (
        "r2_node_count",
        "node_count",
        "observation_count",
        "target_observation_count",
        "maximum_target_observations_per_node",
    ):
        value = record[name]
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value <= 0:
            raise ContractError(f"{label} field {name!r} must be a positive integer")
    minimum_count = record["minimum_target_observations_per_node"]
    if (
        isinstance(minimum_count, bool)
        or not isinstance(minimum_count, (int, np.integer))
        or minimum_count < 0
    ):
        raise ContractError(
            f"{label} field 'minimum_target_observations_per_node' must be a non-negative integer"
        )
    if not 0 < record["r2_node_count"] <= record["node_count"]:
        raise ContractError(f"{label} R2 node count exceeds its requested node count")
    if (
        not minimum_count
        <= record["maximum_target_observations_per_node"]
        <= record["observation_count"]
    ):
        raise ContractError(f"{label} per-node observation counts are invalid")
    maximum_targets = record["node_count"] * record["observation_count"]
    if not 0 < record["target_observation_count"] <= maximum_targets:
        raise ContractError(f"{label} target observation count is invalid")
    r2_node_count = int(record["r2_node_count"])
    node_count = int(record["node_count"])
    target_count = int(record["target_observation_count"])
    maximum_count = int(record["maximum_target_observations_per_node"])
    if r2_node_count == node_count:
        if minimum_count <= 0:
            raise ContractError(f"{label} evaluable-node and minimum-count fields disagree")
    elif minimum_count != 0:
        raise ContractError(f"{label} evaluable-node and minimum-count fields disagree")

    # The aggregate must be realizable by exactly r2_node_count non-empty
    # per-node target sets with the claimed extrema.  These constraints catch
    # records whose outer digest was recomputed after internally inconsistent
    # count fields were edited.
    if r2_node_count == 1:
        counts_are_realizable = target_count == maximum_count
        if r2_node_count == node_count:
            counts_are_realizable = counts_are_realizable and minimum_count == maximum_count
    else:
        positive_minimum = minimum_count if r2_node_count == node_count else 1
        minimum_total = maximum_count + (r2_node_count - 1) * positive_minimum
        maximum_total = (
            minimum_count + (r2_node_count - 1) * maximum_count
            if r2_node_count == node_count
            else r2_node_count * maximum_count
        )
        counts_are_realizable = minimum_total <= target_count <= maximum_total
    if not counts_are_realizable:
        raise ContractError(f"{label} aggregate and per-node target counts are inconsistent")

    negative_fraction = float(record["negative_r2_fraction"])
    negative_count = negative_fraction * r2_node_count
    if not 0.0 <= negative_fraction <= 1.0 or not math.isclose(
        negative_count,
        round(negative_count),
        rel_tol=0.0,
        abs_tol=1e-12,
    ):
        raise ContractError(f"{label} negative-R2 fraction is inconsistent with its node count")
    if any(float(record[name]) < 0.0 for name in SERVICE_METRIC_NAMES[4:]):
        raise ContractError(f"{label} original-unit error metrics must be non-negative")
    if any(float(record[name]) > 1.0 + 1e-12 for name in SERVICE_METRIC_NAMES[:3]):
        raise ContractError(f"{label} R2 metrics cannot exceed one")
    expected_fraction = record["target_observation_count"] / maximum_targets
    fraction = record["target_observation_fraction"]
    if (
        isinstance(fraction, bool)
        or not isinstance(fraction, (int, float, np.integer, np.floating))
        or not math.isfinite(float(fraction))
        or not math.isclose(float(fraction), expected_fraction, rel_tol=0.0, abs_tol=1e-15)
    ):
        raise ContractError(f"{label} target observation fraction is invalid")
    return record


def verify_validation_evaluation(evaluation: Mapping[str, Any]) -> None:
    """Verify one scalar-only validation evaluation and its provenance identity."""

    assert_validation_only_schema(evaluation)
    expected_keys = {
        "schema",
        "partition",
        "split_identity_sha256",
        "source_identity_sha256",
        "q",
        "k",
        "prefix_sha256",
        "ranking_sha256",
        "selected_node_count",
        "selected_nodes_sha256",
        "all_nodes",
        "dynamic_unretained_nodes",
        "sentinel_nodes",
        "evaluation_identity_sha256",
    }
    if set(evaluation) != expected_keys:
        raise ContractError("validation evaluation differs from the frozen scalar schema")
    if evaluation.get("schema") != EVALUATION_SCHEMA:
        raise ContractError("validation evaluation schema mismatch")
    if evaluation.get("partition") != "validation":
        raise ContractError("service evaluation must come from the validation partition")
    for field_name, label in (
        ("split_identity_sha256", "split identity"),
        ("source_identity_sha256", "source identity"),
        ("prefix_sha256", "prefix identity"),
        ("ranking_sha256", "ranking identity"),
        ("selected_nodes_sha256", "selected-node identity"),
        ("evaluation_identity_sha256", "evaluation identity"),
    ):
        _require_sha256(evaluation.get(field_name), label=label)
    _validate_q(float(evaluation["q"]))
    k = evaluation["k"]
    selected_count = evaluation["selected_node_count"]
    if isinstance(k, bool) or not isinstance(k, (int, np.integer)) or k <= 0 or selected_count != k:
        raise ContractError("validation evaluation has an invalid retention count")
    all_nodes = _verify_service_metric_record(
        evaluation["all_nodes"],
        label="all-node service",
    )
    dynamic = _verify_service_metric_record(
        evaluation["dynamic_unretained_nodes"],
        label="dynamic-unretained service",
    )
    if all_nodes["observation_count"] != dynamic["observation_count"]:
        raise ContractError("validation service observation counts differ")
    if all_nodes["node_count"] != selected_count + dynamic["node_count"]:
        raise ContractError("validation service node counts do not match retention")
    if dynamic["target_observation_count"] > all_nodes["target_observation_count"]:
        raise ContractError("dynamic-unretained targets exceed all-node targets")
    retained_target_count = (
        all_nodes["target_observation_count"] - dynamic["target_observation_count"]
    )
    if retained_target_count > selected_count * all_nodes["observation_count"]:
        raise ContractError("retained target count exceeds the selected-node capacity")
    retained_r2_node_count = all_nodes["r2_node_count"] - dynamic["r2_node_count"]
    if not 0 <= retained_r2_node_count <= selected_count:
        raise ContractError("retained evaluable-node count differs from the selected-node count")
    sentinel = evaluation["sentinel_nodes"]
    if not isinstance(sentinel, Mapping):
        raise ContractError("validation sentinel result is invalid")
    if sentinel.get("status") == "unconfigured":
        expected_sentinel = SentinelInterface().manifest_record(int(all_nodes["node_count"]))
        if dict(sentinel) != expected_sentinel:
            raise ContractError("unconfigured validation sentinel result is invalid")
    elif sentinel.get("status") == "configured":
        sentinel_metrics = _verify_service_metric_record(
            sentinel.get("metrics"),
            label="sentinel service",
        )
        sentinel_basis = dict(sentinel)
        sentinel_basis.pop("metrics")
        expected_sentinel = SentinelInterface(
            tuple(sentinel_basis.get("node_indices", ()))
        ).manifest_record(int(all_nodes["node_count"]))
        if sentinel_basis != expected_sentinel:
            raise ContractError("configured validation sentinel result is invalid")
        if sentinel_metrics["node_count"] != expected_sentinel["node_count"]:
            raise ContractError("sentinel metric node count differs from its interface")
        if sentinel_metrics["observation_count"] != all_nodes["observation_count"]:
            raise ContractError("sentinel observation count differs from all-node service")
        if sentinel_metrics["target_observation_count"] > all_nodes["target_observation_count"]:
            raise ContractError("sentinel targets exceed all-node targets")
    else:
        raise ContractError("validation sentinel result has an unknown status")
    basis = dict(evaluation)
    claimed = basis.pop("evaluation_identity_sha256")
    if canonical_sha256(basis) != claimed:
        raise ContractError("validation evaluation identity mismatch")


def validation_curve_point_from_evaluation(
    evaluation: Mapping[str, Any],
) -> ValidationCurvePoint:
    """Create an immutable threshold input from a verified evaluator record."""

    verify_validation_evaluation(evaluation)
    return ValidationCurvePoint(
        q=float(evaluation["q"]),
        k=int(evaluation["k"]),
        prefix_sha256=str(evaluation["prefix_sha256"]),
        metrics=evaluation["all_nodes"],
        split_identity_sha256=str(evaluation["split_identity_sha256"]),
        source_identity_sha256=str(evaluation["source_identity_sha256"]),
        evaluation_identity_sha256=str(evaluation["evaluation_identity_sha256"]),
    )


def validation_threshold_crossing(
    points: Sequence[ValidationCurvePoint],
    requirements: Sequence[MetricRequirement],
    *,
    ranking: Sequence[int] | np.ndarray,
    split_identity_sha256: str,
    source_identity_sha256: str,
    q_values: Sequence[float] = DEFAULT_Q_GRID,
) -> dict[str, Any]:
    """Choose the smallest observed validation prefix satisfying every requirement."""

    complete = validate_complete_ranking(ranking)
    _require_sha256(split_identity_sha256, label="expected split identity")
    _require_sha256(source_identity_sha256, label="expected source identity")
    expected_grid = retention_grid(complete, q_values)
    ranking_identity = index_sha256(complete, domain="complete_ranking_v2")
    if not requirements:
        return {
            "status": "unconfigured",
            "selection_partition": "validation",
            "ranking_sha256": ranking_identity,
            "split_identity_sha256": split_identity_sha256,
            "source_identity_sha256": source_identity_sha256,
            "q": None,
            "k": None,
            "prefix_sha256": None,
            "evaluation_identity_sha256": None,
            "curve_point_identity_sha256": None,
        }
    if len(points) != len(expected_grid):
        raise ContractError("threshold crossing requires the complete frozen validation grid")
    observed: dict[tuple[float, int], ValidationCurvePoint] = {}
    for point in points:
        key = (float(point.q), int(point.k))
        if key in observed:
            raise ContractError(f"duplicate validation curve point for q={point.q}, k={point.k}")
        observed[key] = point
    expected_keys = {(point.q, point.k) for point in expected_grid}
    if set(observed) != expected_keys:
        raise ContractError("validation curve q/k values differ from the frozen grid")
    ordered: list[ValidationCurvePoint] = []
    for expected in expected_grid:
        point = observed[(expected.q, expected.k)]
        if point.prefix_sha256 != expected.prefix_sha256:
            raise ContractError("validation curve prefix identity differs from the frozen ranking")
        if point.split_identity_sha256 != split_identity_sha256:
            raise ContractError("validation curve split identity differs from the expected split")
        if point.source_identity_sha256 != source_identity_sha256:
            raise ContractError("validation curve source identity differs from the expected source")
        point_basis = {
            "schema": "validation_curve_point_v1",
            "partition": "validation",
            "q": float(point.q),
            "k": int(point.k),
            "prefix_sha256": point.prefix_sha256,
            "split_identity_sha256": point.split_identity_sha256,
            "source_identity_sha256": point.source_identity_sha256,
            "evaluation_identity_sha256": point.evaluation_identity_sha256,
            "metrics": dict(point.metrics),
        }
        if canonical_sha256(point_basis) != point.curve_point_identity_sha256:
            raise ContractError("validation curve point identity mismatch")
        ordered.append(point)
    for point in ordered:
        passed = all(
            float(point.metrics[requirement.metric]) >= requirement.threshold
            if requirement.direction == "at_least"
            else float(point.metrics[requirement.metric]) <= requirement.threshold
            for requirement in requirements
        )
        if passed:
            return {
                "status": "crossed",
                "selection_partition": "validation",
                "ranking_sha256": ranking_identity,
                "split_identity_sha256": split_identity_sha256,
                "source_identity_sha256": source_identity_sha256,
                "q": float(point.q),
                "k": int(point.k),
                "prefix_sha256": point.prefix_sha256,
                "evaluation_identity_sha256": point.evaluation_identity_sha256,
                "curve_point_identity_sha256": point.curve_point_identity_sha256,
            }
    return {
        "status": "not_crossed",
        "selection_partition": "validation",
        "ranking_sha256": ranking_identity,
        "split_identity_sha256": split_identity_sha256,
        "source_identity_sha256": source_identity_sha256,
        "q": None,
        "k": None,
        "prefix_sha256": None,
        "evaluation_identity_sha256": None,
        "curve_point_identity_sha256": None,
    }


def assert_validation_only_schema(payload: object, *, path: str = "$") -> None:
    """Reject future-partition fields anywhere in a persisted validation record."""

    if isinstance(payload, Mapping):
        for key, value in payload.items():
            key_text = str(key).casefold().replace("-", "_").replace(" ", "_")
            test_partition = (
                key_text == "test"
                or key_text.startswith("test_")
                or key_text.endswith("_test")
                or "_test_" in key_text
            )
            future_partition = "future" in key_text
            holdout_payload = ("holdout" in key_text or "held_out" in key_text) and any(
                marker in key_text
                for marker in (
                    "array",
                    "data",
                    "flow",
                    "mask",
                    "observation",
                    "signal",
                    "target",
                    "value",
                )
            )
            if test_partition or future_partition or holdout_payload:
                raise ContractError(f"forbidden future-partition field at {path}.{key}")
            assert_validation_only_schema(value, path=f"{path}.{key}")
    elif isinstance(payload, (list, tuple)):
        for index, value in enumerate(payload):
            assert_validation_only_schema(value, path=f"{path}[{index}]")


def _validated_seed_sequence(values: Sequence[int], *, label: str) -> tuple[int, ...]:
    if not values:
        raise ContractError(f"{label} cannot be empty")
    seeds = tuple(_validated_seed(value, label=label) for value in values)
    if len(set(seeds)) != len(seeds):
        raise ContractError(f"{label} contains duplicates")
    return seeds


def _build_run_records(
    *,
    plan_identity_sha256: str,
    scale_id: str,
    decoder_ids: Sequence[str],
    model_seeds: Sequence[int],
    grid: Sequence[RetentionPoint | FormalRetentionPoint],
) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    for decoder_id in decoder_ids:
        for model_seed in model_seeds:
            for point in grid:
                run_basis = {
                    "schema": CONTRACT,
                    "plan_identity_sha256": plan_identity_sha256,
                    "scale_id": scale_id,
                    "decoder_id": decoder_id,
                    "model_seed": int(model_seed),
                    "q": float(point.q),
                    "k": int(point.k),
                    "prefix_sha256": point.prefix_sha256,
                }
                runs.append(
                    {
                        **run_basis,
                        "checkpoint_identity_sha256": canonical_sha256(
                            {"artifact_kind": "checkpoint", **run_basis}
                        ),
                        "output_identity_sha256": canonical_sha256(
                            {"artifact_kind": "validation_metrics", **run_basis}
                        ),
                    }
                )
    return runs


def _validated_formal_guidance_record(
    *,
    result: guided_ranking.CompleteRankingResult | None,
    low_frequency_basis: object | None,
    scale_id: str,
    training_indices: np.ndarray,
    reserved_nodes: np.ndarray,
    train_graph_identity_sha256: str | None,
    expected_node_order_sha256: str | None,
    expected_actionable_bandwidth_sha256: str | None,
) -> dict[str, Any]:
    if result is None or low_frequency_basis is None:
        raise ContractError(
            "formal two-grid design requires Stage 1 guidance and its training basis"
        )
    if expected_node_order_sha256 is None or expected_actionable_bandwidth_sha256 is None:
        raise ContractError(
            "formal Stage 1 guidance requires external node-order and actionable-bandwidth "
            "identities"
        )
    _require_sha256(expected_node_order_sha256, label="expected upstream node-order identity")
    _require_sha256(
        expected_actionable_bandwidth_sha256,
        label="expected upstream actionable-bandwidth identity",
    )
    try:
        guided_ranking.verify_complete_ranking_result(
            result,
            low_frequency_basis=low_frequency_basis,
        )
    except guided_ranking.RankingContractError as exc:
        raise ContractError(f"invalid Stage 1-guided primary evidence: {exc}") from exc
    guided_manifest = result.manifest
    guided_identities = guided_manifest["identities"]
    if guided_identities["scale_id"] != scale_id.strip():
        raise ContractError("Stage 1-guided scale identity differs from the service plan")
    training_index_identity = index_sha256(training_indices, domain="training_indices_v2")
    if guided_identities["training_partition_sha256"] != training_index_identity:
        raise ContractError(
            "Stage 1-guided training-partition identity differs from the service split"
        )
    if train_graph_identity_sha256 is None:
        raise ContractError("formal Stage 1 guidance requires a training graph identity")
    _require_sha256(train_graph_identity_sha256, label="training graph identity")
    if guided_identities["graph_sha256"] != train_graph_identity_sha256:
        raise ContractError(
            "Stage 1-guided graph identity differs from the service-plan training graph"
        )
    if guided_identities["node_order_sha256"] != expected_node_order_sha256:
        raise ContractError("Stage 1-guided node-order identity differs from formal upstream")
    if guided_identities["actionable_bandwidth_sha256"] != expected_actionable_bandwidth_sha256:
        raise ContractError(
            "Stage 1-guided actionable-bandwidth identity differs from formal upstream"
        )
    guided_reserved = np.asarray(
        guided_manifest["node_policy"]["reserved_nodes"],
        dtype=np.int64,
    )
    if not np.array_equal(guided_reserved, reserved_nodes):
        raise ContractError("Stage 1-guided reserved nodes differ from the sentinel interface")
    return {
        "contract": guided_ranking.SCHEMA,
        "ranking_manifest_identity_sha256": guided_manifest["manifest_identity_sha256"],
        "expected_upstream_identities": {
            "node_order_sha256": expected_node_order_sha256,
            "actionable_bandwidth_sha256": expected_actionable_bandwidth_sha256,
        },
        "reference_ranking": result.ranking.tolist(),
        "ranking_manifest": json.loads(guided_ranking.canonical_json_bytes(guided_manifest)),
    }


def _verified_persisted_guidance_record(
    record: object,
    *,
    low_frequency_basis: object | None,
    expected_node_order_sha256: str | None,
    expected_actionable_bandwidth_sha256: str | None,
    reserved_nodes: np.ndarray,
) -> tuple[Mapping[str, Any], int, np.ndarray]:
    if low_frequency_basis is None:
        raise ContractError(
            "formal Stage 1-guided manifest verification requires the training basis"
        )
    if expected_node_order_sha256 is None or expected_actionable_bandwidth_sha256 is None:
        raise ContractError(
            "formal Stage 1-guided manifest verification requires external upstream identities"
        )
    _require_sha256(expected_node_order_sha256, label="expected upstream node-order identity")
    _require_sha256(
        expected_actionable_bandwidth_sha256,
        label="expected upstream actionable-bandwidth identity",
    )
    if not isinstance(record, Mapping) or set(record) != {
        "contract",
        "ranking_manifest_identity_sha256",
        "expected_upstream_identities",
        "reference_ranking",
        "ranking_manifest",
    }:
        raise ContractError("formal Stage 1 guidance record is invalid")
    if record.get("contract") != guided_ranking.SCHEMA:
        raise ContractError("formal Stage 1 guidance contract is invalid")
    external_record = {
        "node_order_sha256": expected_node_order_sha256,
        "actionable_bandwidth_sha256": expected_actionable_bandwidth_sha256,
    }
    if record.get("expected_upstream_identities") != external_record:
        raise ContractError("persisted formal upstream identities differ from supplied identities")
    nested_manifest = record.get("ranking_manifest")
    if not isinstance(nested_manifest, Mapping):
        raise ContractError("formal Stage 1-guided ranking manifest is invalid")
    if record.get("ranking_manifest_identity_sha256") != nested_manifest.get(
        "manifest_identity_sha256"
    ):
        raise ContractError("formal Stage 1-guided ranking-manifest identity mismatch")
    reference_ranking = validate_complete_ranking(record.get("reference_ranking", ()))
    try:
        guided_ranking.verify_complete_ranking_result(
            guided_ranking.CompleteRankingResult(reference_ranking, dict(nested_manifest)),
            low_frequency_basis=low_frequency_basis,
        )
    except guided_ranking.RankingContractError as exc:
        raise ContractError(f"invalid formal Stage 1-guided ranking evidence: {exc}") from exc
    identities = nested_manifest.get("identities")
    basis_record = nested_manifest.get("basis")
    node_policy = nested_manifest.get("node_policy")
    if not all(isinstance(value, Mapping) for value in (identities, basis_record, node_policy)):
        raise ContractError("formal Stage 1-guided manifest records are incomplete")
    if identities.get("node_order_sha256") != expected_node_order_sha256:
        raise ContractError("Stage 1-guided node-order identity differs from formal upstream")
    if identities.get("actionable_bandwidth_sha256") != expected_actionable_bandwidth_sha256:
        raise ContractError(
            "Stage 1-guided actionable-bandwidth identity differs from formal upstream"
        )
    guided_reserved = np.asarray(node_policy.get("reserved_nodes", ()), dtype=np.int64)
    if not np.array_equal(guided_reserved, reserved_nodes):
        raise ContractError("Stage 1-guided reserved nodes differ from the sentinel interface")
    K_op = basis_record.get("K_op")
    if isinstance(K_op, bool) or not isinstance(K_op, int) or K_op <= 0:
        raise ContractError("formal Stage 1-guided K_op is invalid")
    return identities, K_op, reference_ranking


def build_validation_manifest(
    *,
    scale_id: str,
    ranking: Sequence[int] | np.ndarray,
    placement_method: Literal["random", "physical_degree", "stage1_guided_primary"],
    ranking_seed: int | None,
    split: ValidationSplitContract,
    source_identity_sha256: str,
    physical_graph: object | None = None,
    stage1_guided_result: guided_ranking.CompleteRankingResult | None = None,
    stage1_guided_basis: object | None = None,
    expected_node_order_sha256: str | None = None,
    expected_actionable_bandwidth_sha256: str | None = None,
    budget_design: Literal["formal_dual_grid", "diagnostic_legacy_q_grid"] = LEGACY_BUDGET_DESIGN,
    model_seeds: Sequence[int] = DEFAULT_MODEL_SEEDS,
    q_values: Sequence[float] = DEFAULT_Q_GRID,
    k_ratio_values: Sequence[float] = DEFAULT_K_RATIO_GRID,
    decoder_ids: Sequence[str] = tuple(DECODER_CONTRACTS),
    sentinel: SentinelInterface | None = None,
    event: EventInterface | None = None,
    requirements: Sequence[MetricRequirement] = (),
    train_graph_identity_sha256: str | None = None,
    train_spectral_feature_identity_sha256: str | None = None,
    validation_data: ValidationOnlyData | None = None,
) -> dict[str, Any]:
    """Create a deterministic, execution-independent service-curve manifest.

    Formal calls must pass ``expected_node_order_sha256`` and
    ``expected_actionable_bandwidth_sha256`` from independently frozen upstream
    artifacts.  Copying those values back out of the proposed ranking manifest
    would defeat the cross-identity check and is not the contract of this API.
    """

    if not scale_id or not scale_id.strip():
        raise ContractError("scale_id cannot be empty")
    sentinel = SentinelInterface() if sentinel is None else sentinel
    event = EventInterface() if event is None else event
    complete = validate_complete_ranking(ranking)
    n_nodes = len(complete)
    train_idx = split.train_indices
    validation_idx = split.validation_indices
    seeds = _validated_seed_sequence(model_seeds, label="model seeds")
    sentinel_record = sentinel.manifest_record(n_nodes)
    reserved_nodes = (
        np.asarray(sentinel_record["node_indices"], dtype=np.int64)
        if sentinel_record["status"] == "configured"
        else np.empty(0, dtype=np.int64)
    )
    physical_degrees: np.ndarray | None = None
    physical_identity: str | None = None
    stage1_guided_record: dict[str, Any] | None = None
    formal_guidance_record: dict[str, Any] | None = None
    if budget_design not in {FORMAL_BUDGET_DESIGN, LEGACY_BUDGET_DESIGN}:
        raise ContractError(f"unsupported budget design: {budget_design!r}")
    if budget_design == FORMAL_BUDGET_DESIGN:
        formal_guidance_record = _validated_formal_guidance_record(
            result=stage1_guided_result,
            low_frequency_basis=stage1_guided_basis,
            scale_id=scale_id,
            training_indices=train_idx,
            reserved_nodes=reserved_nodes,
            train_graph_identity_sha256=train_graph_identity_sha256,
            expected_node_order_sha256=expected_node_order_sha256,
            expected_actionable_bandwidth_sha256=expected_actionable_bandwidth_sha256,
        )
        if stage1_guided_result is None or len(stage1_guided_result.ranking) != n_nodes:
            raise ContractError("formal Stage 1 guidance node count differs from the service plan")
    elif any(
        value is not None
        for value in (
            stage1_guided_result,
            stage1_guided_basis,
            expected_node_order_sha256,
            expected_actionable_bandwidth_sha256,
        )
    ):
        raise ContractError(
            "diagnostic legacy budget design must not receive formal Stage 1 guidance"
        )
    if placement_method == "random":
        if ranking_seed is None:
            raise ContractError("random manifest requires an integer ranking_seed")
        ranking_seed = _validated_seed(ranking_seed, label="ranking_seed")
        if physical_graph is not None:
            raise ContractError("random placement must not receive a physical graph")
        expected_ranking = build_complete_ranking(
            n_nodes,
            method="random",
            ranking_seed=ranking_seed,
            reserved_nodes=reserved_nodes,
        )
    elif placement_method == "physical_degree":
        if ranking_seed is not None:
            raise ContractError("physical-degree manifest takes no ranking seed")
        if physical_graph is None:
            raise ContractError("physical-degree manifest requires the physical graph")
        physical_degrees = physical_degree_scores(physical_graph)
        physical_identity = physical_graph_sha256(physical_graph)
        expected_ranking = build_complete_ranking(
            n_nodes,
            method="physical_degree",
            physical_graph=physical_graph,
            reserved_nodes=reserved_nodes,
        )
    elif placement_method == "stage1_guided_primary":
        if budget_design != FORMAL_BUDGET_DESIGN:
            raise ContractError(
                "Stage 1-guided primary placement requires the formal two-grid budget design"
            )
        if ranking_seed is not None:
            raise ContractError("Stage 1-guided primary placement takes no ranking seed")
        if physical_graph is not None:
            raise ContractError(
                "Stage 1-guided primary placement consumes a graph identity, not a graph object"
            )
        if stage1_guided_result is None or formal_guidance_record is None:
            raise ContractError("Stage 1-guided primary evidence is unavailable")
        expected_ranking = validate_complete_ranking(
            stage1_guided_result.ranking,
            n_nodes=n_nodes,
        )
        stage1_guided_record = formal_guidance_record
    else:
        raise ContractError(f"unsupported placement method: {placement_method!r}")
    if not np.array_equal(complete, expected_ranking):
        raise ContractError("complete ranking differs from its declared placement rule")
    unknown_decoders = sorted(set(decoder_ids).difference(DECODER_CONTRACTS))
    if unknown_decoders:
        raise ContractError(f"unknown decoder contracts: {unknown_decoders}")
    if not decoder_ids or len(set(decoder_ids)) != len(decoder_ids):
        raise ContractError("decoder_ids must be non-empty and unique")
    _require_sha256(source_identity_sha256, label="validation-visible source identity")
    needs_graph = "train_only_graph_support" in decoder_ids
    needs_spectral = bool({"spectral_only", "train_only_graph_support"}.intersection(decoder_ids))
    if needs_graph and train_graph_identity_sha256 is None:
        raise ContractError("graph-support decoder requires a training graph identity")
    if needs_spectral and train_spectral_feature_identity_sha256 is None:
        raise ContractError("spectral decoder requires a training spectral-feature identity")
    if train_graph_identity_sha256 is not None:
        _require_sha256(train_graph_identity_sha256, label="training graph identity")
    if train_spectral_feature_identity_sha256 is not None:
        _require_sha256(
            train_spectral_feature_identity_sha256,
            label="training spectral-feature identity",
        )
    if validation_data is not None:
        if validation_data.n_nodes != n_nodes:
            raise ContractError("validation data node count differs from the complete ranking")
        if not np.array_equal(validation_data.train_indices, train_idx):
            raise ContractError("validation data training indices differ from the manifest")
        if not np.array_equal(validation_data.validation_indices, validation_idx):
            raise ContractError("validation data validation indices differ from the manifest")
        if validation_data.split_identity_sha256 != split.identity_sha256:
            raise ContractError("validation data split identity differs from the manifest")
        if validation_data.source_identity_sha256 != source_identity_sha256:
            raise ContractError("validation data source identity differs from the manifest")

    if budget_design == FORMAL_BUDGET_DESIGN:
        if formal_guidance_record is None:  # pragma: no cover - guarded above
            raise ContractError("formal budget guidance is unavailable")
        K_op = int(formal_guidance_record["ranking_manifest"]["basis"]["K_op"])
        deployable_capacity = n_nodes - len(reserved_nodes)
        formal_grid, budget_requests = formal_dual_retention_grid(
            complete,
            K_op=K_op,
            deployable_capacity=deployable_capacity,
            q_values=q_values,
            k_ratio_values=k_ratio_values,
        )
        grid: tuple[RetentionPoint | FormalRetentionPoint, ...] = formal_grid
        grid_records = [point.manifest_record() for point in formal_grid]
        budget_design_record: dict[str, Any] = {
            "mode": FORMAL_BUDGET_DESIGN,
            "submission_eligible": True,
            "q_grid": list(DEFAULT_Q_GRID),
            "n_s_over_K_op_grid": list(DEFAULT_K_RATIO_GRID),
            "rounding_policy": BUDGET_ROUNDING_POLICY,
            "reference_K_op": K_op,
            "deployable_capacity": deployable_capacity,
            "requests": [dict(request) for request in budget_requests],
            "deduplication_map": [
                {
                    "k": point.k,
                    "request_ids": [source["request_id"] for source in point.sources],
                }
                for point in formal_grid
            ],
            "reference_guidance": formal_guidance_record,
        }
    else:
        legacy_grid = retention_grid(complete, q_values)
        grid = legacy_grid
        grid_records = [asdict(point) for point in legacy_grid]
        budget_design_record = {
            "mode": LEGACY_BUDGET_DESIGN,
            "submission_eligible": False,
            "scope": "diagnostic_compatibility_only",
            "q_grid": [float(value) for value in q_values],
            "reference_K_op": None,
        }
    if sentinel_record["status"] == "configured":
        if np.intersect1d(complete[: max(point.k for point in grid)], reserved_nodes).size:
            raise ContractError("configured sentinel nodes occur inside a coarse-grid prefix")

    split_record: dict[str, Any] = {
        "train_count": int(len(train_idx)),
        "train_index_sha256": index_sha256(train_idx, domain="training_indices_v2"),
        "validation_count": int(len(validation_idx)),
        "validation_index_sha256": index_sha256(
            validation_idx,
            domain="validation_indices_v2",
        ),
        "split_policy_id": split.policy_id,
        "split_policy_sha256": split.policy_sha256,
        "split_identity_sha256": split.identity_sha256,
        "sealed_holdout_index_sha256": index_sha256(
            split.future_holdout_indices,
            domain="future_holdout_indices_v2",
        ),
        "source_row_count": int(split.source_row_count),
    }
    if validation_data is not None:
        split_record.update(validation_data.identity_record())

    plan: dict[str, Any] = {
        "schema": CONTRACT,
        "phase": "validation_only",
        "scale_id": scale_id.strip(),
        "n_nodes": n_nodes,
        "source_identity_sha256": source_identity_sha256,
        "source_identity_scope": "training_and_validation_visible_data",
        "split": split_record,
        "budget_design": budget_design_record,
        "placement": {
            "method": placement_method,
            "ranking_seed": ranking_seed,
            "random_generator": "PCG64" if placement_method == "random" else None,
            "physical_graph_sha256": physical_identity,
            "physical_degree_sha256": (
                array_sha256(physical_degrees.astype("<i8"), domain="physical_degrees_v1")
                if physical_degrees is not None
                else None
            ),
            "physical_degrees": (
                physical_degrees.astype(np.int64).tolist() if physical_degrees is not None else None
            ),
            **(
                {"stage1_guided_primary": stage1_guided_record}
                if stage1_guided_record is not None
                else {}
            ),
            "model_seed_independent": True,
            "ranking_length": n_nodes,
            "ranking": complete.tolist(),
            "ranking_sha256": index_sha256(complete, domain="complete_ranking_v2"),
            "all_budgets_use_ranking_prefix": True,
        },
        "retention_grid": grid_records,
        "model_seeds": list(seeds),
        "decoder_contracts": [asdict(DECODER_CONTRACTS[item]) for item in decoder_ids],
        "train_graph_identity_sha256": train_graph_identity_sha256,
        "train_spectral_feature_identity_sha256": train_spectral_feature_identity_sha256,
        "service_metric_names": list(SERVICE_METRIC_NAMES),
        "service_interfaces": {
            "sentinel_nodes": sentinel_record,
            "event_detection": event.manifest_record(),
        },
        "service_requirements": [asdict(requirement) for requirement in requirements],
        "threshold_selection": {
            "selection_partition": "validation",
            "status": "pending_validation_metrics" if requirements else "unconfigured",
            "raw_nonmonotone_curve_preserved": True,
        },
        "execution_scope": {
            "manifest_only": True,
            "decoder_training_started": False,
            "network_access": False,
        },
        "artifact_write_contract": {
            "identity_algorithm": "sha256",
            "creation_mode": "O_CREAT|O_EXCL",
            "overwrite_allowed": False,
        },
    }
    plan_identity = canonical_sha256(plan)
    runs = _build_run_records(
        plan_identity_sha256=plan_identity,
        scale_id=scale_id.strip(),
        decoder_ids=decoder_ids,
        model_seeds=seeds,
        grid=grid,
    )
    manifest = {
        **plan,
        "plan_identity_sha256": plan_identity,
        "runs": runs,
    }
    manifest["manifest_identity_sha256"] = canonical_sha256(manifest)
    assert_validation_only_schema(manifest)
    return manifest


def verify_manifest_identity(
    manifest: Mapping[str, Any],
    *,
    stage1_guided_basis: object | None = None,
    expected_node_order_sha256: str | None = None,
    expected_actionable_bandwidth_sha256: str | None = None,
) -> None:
    """Recompute the plan, prefixes, and formal Stage 1-guided ranking.

    A formal manifest is unverifiable without its training basis and the two
    independently supplied upstream expected identities.
    """

    assert_validation_only_schema(manifest)
    plan_fields = {
        "schema",
        "phase",
        "scale_id",
        "n_nodes",
        "source_identity_sha256",
        "source_identity_scope",
        "split",
        "budget_design",
        "placement",
        "retention_grid",
        "model_seeds",
        "decoder_contracts",
        "train_graph_identity_sha256",
        "train_spectral_feature_identity_sha256",
        "service_metric_names",
        "service_interfaces",
        "service_requirements",
        "threshold_selection",
        "execution_scope",
        "artifact_write_contract",
    }
    if set(manifest) != plan_fields | {
        "plan_identity_sha256",
        "runs",
        "manifest_identity_sha256",
    }:
        raise ContractError("manifest differs from the frozen top-level schema")
    claimed = manifest.get("manifest_identity_sha256")
    if not isinstance(claimed, str):
        raise ContractError("manifest has no identity")
    _require_sha256(claimed, label="manifest identity")
    basis = dict(manifest)
    del basis["manifest_identity_sha256"]
    if canonical_sha256(basis) != claimed:
        raise ContractError("manifest identity mismatch")

    if manifest.get("schema") != CONTRACT or manifest.get("phase") != "validation_only":
        raise ContractError("manifest schema or phase differs from the frozen contract")
    scale_id = manifest.get("scale_id")
    if not isinstance(scale_id, str) or not scale_id.strip() or scale_id != scale_id.strip():
        raise ContractError("manifest scale_id is invalid")
    n_nodes = manifest.get("n_nodes")
    if isinstance(n_nodes, bool) or not isinstance(n_nodes, int) or n_nodes <= 0:
        raise ContractError("manifest n_nodes must be a positive integer")
    plan_identity = manifest.get("plan_identity_sha256")
    if not isinstance(plan_identity, str):
        raise ContractError("manifest has no plan identity")
    _require_sha256(plan_identity, label="plan identity")
    plan = dict(manifest)
    plan.pop("manifest_identity_sha256")
    plan.pop("plan_identity_sha256")
    runs = plan.pop("runs", None)
    if canonical_sha256(plan) != plan_identity:
        raise ContractError("plan identity mismatch")

    placement = plan.get("placement")
    if not isinstance(placement, Mapping):
        raise ContractError("manifest placement record is invalid")
    placement_fields = {
        "method",
        "ranking_seed",
        "random_generator",
        "physical_graph_sha256",
        "physical_degree_sha256",
        "physical_degrees",
        "model_seed_independent",
        "ranking_length",
        "ranking",
        "ranking_sha256",
        "all_budgets_use_ranking_prefix",
    }
    if placement.get("method") == "stage1_guided_primary":
        placement_fields.add("stage1_guided_primary")
    if set(placement) != placement_fields:
        raise ContractError("manifest placement record differs from the frozen schema")
    raw_ranking = placement.get("ranking")
    if not isinstance(raw_ranking, list) or any(type(node) is not int for node in raw_ranking):
        raise ContractError("manifest ranking is not a canonical integer list")
    ranking = validate_complete_ranking(raw_ranking, n_nodes=n_nodes)
    if raw_ranking != ranking.tolist():  # pragma: no cover - guarded by validation above
        raise ContractError("manifest ranking is not a canonical integer list")
    ranking_identity = index_sha256(ranking, domain="complete_ranking_v2")
    if placement.get("ranking_sha256") != ranking_identity:
        raise ContractError("complete ranking identity mismatch")
    if placement.get("ranking_length") != len(ranking):
        raise ContractError("complete ranking length mismatch")
    if placement.get("all_budgets_use_ranking_prefix") is not True:
        raise ContractError("manifest does not require shared ranking prefixes")
    if placement.get("model_seed_independent") is not True:
        raise ContractError("manifest does not separate ranking and model seeds")

    interfaces = plan.get("service_interfaces")
    if not isinstance(interfaces, Mapping) or set(interfaces) != {
        "sentinel_nodes",
        "event_detection",
    }:
        raise ContractError("manifest service interfaces are invalid")
    sentinel_record = interfaces.get("sentinel_nodes")
    if not isinstance(sentinel_record, Mapping):
        raise ContractError("manifest sentinel interface is invalid")
    sentinel_status = sentinel_record.get("status")
    if sentinel_status == "unconfigured":
        _require_exact_json_value(
            dict(sentinel_record),
            SentinelInterface().manifest_record(len(ranking)),
            label="unconfigured sentinel interface",
        )
        reserved = np.empty(0, dtype=np.int64)
    elif sentinel_status == "configured":
        sentinel_nodes = tuple(sentinel_record.get("node_indices", ()))
        expected_sentinel = SentinelInterface(sentinel_nodes).manifest_record(len(ranking))
        _require_exact_json_value(
            dict(sentinel_record),
            expected_sentinel,
            label="configured sentinel interface",
        )
        reserved = np.asarray(expected_sentinel["node_indices"], dtype=np.int64)
    else:
        raise ContractError("unknown sentinel interface status")
    event_record = interfaces.get("event_detection")
    if not isinstance(event_record, Mapping):
        raise ContractError("manifest event interface is invalid")
    if event_record.get("status") == "unconfigured":
        expected_event = EventInterface().manifest_record()
    elif event_record.get("status") == "configured":
        expected_event = EventInterface(
            definition_id=event_record.get("definition_id"),
            definition_sha256=event_record.get("definition_sha256"),
            metric_names=tuple(event_record.get("metric_names", ())),
        ).manifest_record()
    else:
        raise ContractError("unknown event interface status")
    _require_exact_json_value(
        dict(event_record),
        expected_event,
        label="event interface",
    )

    budget_record = plan.get("budget_design")
    if not isinstance(budget_record, Mapping):
        raise ContractError("manifest budget design is invalid")
    budget_mode = budget_record.get("mode")
    formal_guided_identities: Mapping[str, Any] | None = None
    formal_K_op: int | None = None
    formal_guidance_record: Mapping[str, Any] | None = None
    if budget_mode == FORMAL_BUDGET_DESIGN:
        formal_guidance_record = budget_record.get("reference_guidance")
        formal_guided_identities, formal_K_op, reference_ranking = (
            _verified_persisted_guidance_record(
                formal_guidance_record,
                low_frequency_basis=stage1_guided_basis,
                expected_node_order_sha256=expected_node_order_sha256,
                expected_actionable_bandwidth_sha256=expected_actionable_bandwidth_sha256,
                reserved_nodes=reserved,
            )
        )
        if len(reference_ranking) != len(ranking):
            raise ContractError("formal Stage 1 guidance node count differs from the service plan")
    elif budget_mode == LEGACY_BUDGET_DESIGN:
        if any(
            value is not None
            for value in (
                stage1_guided_basis,
                expected_node_order_sha256,
                expected_actionable_bandwidth_sha256,
            )
        ):
            raise ContractError(
                "diagnostic legacy manifest must not receive formal Stage 1 guidance"
            )
    else:
        raise ContractError(f"unsupported budget design in manifest: {budget_mode!r}")

    method = placement.get("method")
    if method == "random":
        if "stage1_guided_primary" in placement:
            raise ContractError("random placement contains Stage 1-guided evidence")
        seed = placement.get("ranking_seed")
        if placement.get("random_generator") != "PCG64":
            raise ContractError("random ranking generator differs from PCG64")
        expected_ranking = build_complete_ranking(
            len(ranking),
            method="random",
            ranking_seed=seed,
            reserved_nodes=reserved,
        )
        if any(
            placement.get(field) is not None
            for field in (
                "physical_graph_sha256",
                "physical_degree_sha256",
                "physical_degrees",
            )
        ):
            raise ContractError("random placement contains physical-degree evidence")
    elif method == "physical_degree":
        if "stage1_guided_primary" in placement:
            raise ContractError("physical-degree placement contains Stage 1-guided evidence")
        has_random_evidence = (
            placement.get("ranking_seed") is not None
            or placement.get("random_generator") is not None
        )
        if has_random_evidence:
            raise ContractError("physical-degree placement contains a random seed")
        graph_identity = placement.get("physical_graph_sha256")
        if not isinstance(graph_identity, str):
            raise ContractError("physical-degree placement lacks a graph identity")
        _require_sha256(graph_identity, label="physical graph identity")
        degree = np.asarray(placement.get("physical_degrees"))
        degree_identity = array_sha256(
            degree.astype("<i8"),
            domain="physical_degrees_v1",
        )
        if placement.get("physical_degree_sha256") != degree_identity:
            raise ContractError("physical-degree evidence identity mismatch")
        reserved_mask = np.zeros(len(ranking), dtype=bool)
        reserved_mask[reserved] = True
        expected_ranking = _ranking_from_physical_degrees(
            degree,
            n_nodes=len(ranking),
            reserved_mask=reserved_mask,
        )
    elif method == "stage1_guided_primary":
        if budget_mode != FORMAL_BUDGET_DESIGN or formal_guidance_record is None:
            raise ContractError(
                "Stage 1-guided primary placement lacks a formal two-grid reference"
            )
        unrelated_evidence = (
            placement.get("ranking_seed") is not None
            or placement.get("random_generator") is not None
            or placement.get("physical_graph_sha256") is not None
            or placement.get("physical_degree_sha256") is not None
            or placement.get("physical_degrees") is not None
        )
        if unrelated_evidence:
            raise ContractError(
                "Stage 1-guided placement contains random or physical-degree evidence"
            )
        guided_record = placement.get("stage1_guided_primary")
        if not isinstance(guided_record, Mapping):
            raise ContractError("Stage 1-guided placement evidence is invalid")
        if dict(guided_record) != dict(formal_guidance_record):
            raise ContractError(
                "Stage 1-guided placement evidence differs from its formal budget reference"
            )
        if not np.array_equal(
            ranking,
            np.asarray(guided_record.get("reference_ranking"), dtype=np.int64),
        ):
            raise ContractError("Stage 1-guided placement ranking differs from its reference")
        expected_ranking = ranking
    else:
        raise ContractError(f"unsupported placement method in manifest: {method!r}")
    if not np.array_equal(ranking, expected_ranking):
        raise ContractError("manifest ranking differs from its placement evidence")

    grid_records = plan.get("retention_grid")
    if not isinstance(grid_records, list) or not grid_records:
        raise ContractError("manifest retention grid is invalid")
    if budget_mode == FORMAL_BUDGET_DESIGN:
        if formal_K_op is None or set(budget_record) != {
            "mode",
            "submission_eligible",
            "q_grid",
            "n_s_over_K_op_grid",
            "rounding_policy",
            "reference_K_op",
            "deployable_capacity",
            "requests",
            "deduplication_map",
            "reference_guidance",
        }:
            raise ContractError("formal budget-design record differs from its schema")
        deployable_capacity = len(ranking) - len(reserved)
        if budget_record.get("submission_eligible") is not True:
            raise ContractError("formal dual-grid design is not marked submission eligible")
        if budget_record.get("q_grid") != list(DEFAULT_Q_GRID):
            raise ContractError("formal retention-fraction grid differs from the unified design")
        if budget_record.get("n_s_over_K_op_grid") != list(DEFAULT_K_RATIO_GRID):
            raise ContractError("formal spectral-ratio grid differs from the unified design")
        if budget_record.get("rounding_policy") != BUDGET_ROUNDING_POLICY:
            raise ContractError("formal budget rounding policy differs from the unified design")
        if budget_record.get("reference_K_op") != formal_K_op:
            raise ContractError("formal budget reference K_op mismatch")
        if budget_record.get("deployable_capacity") != deployable_capacity:
            raise ContractError("formal deployable capacity mismatch")
        formal_grid, expected_requests = formal_dual_retention_grid(
            ranking,
            K_op=formal_K_op,
            deployable_capacity=deployable_capacity,
        )
        expected_grid: tuple[RetentionPoint | FormalRetentionPoint, ...] = formal_grid
        expected_grid_records = [point.manifest_record() for point in formal_grid]
        expected_deduplication = [
            {
                "k": point.k,
                "request_ids": [source["request_id"] for source in point.sources],
            }
            for point in formal_grid
        ]
        expected_budget_record = {
            "mode": FORMAL_BUDGET_DESIGN,
            "submission_eligible": True,
            "q_grid": list(DEFAULT_Q_GRID),
            "n_s_over_K_op_grid": list(DEFAULT_K_RATIO_GRID),
            "rounding_policy": BUDGET_ROUNDING_POLICY,
            "reference_K_op": formal_K_op,
            "deployable_capacity": deployable_capacity,
            "requests": [dict(request) for request in expected_requests],
            "deduplication_map": expected_deduplication,
            "reference_guidance": formal_guidance_record,
        }
        _require_exact_json_value(
            dict(budget_record),
            expected_budget_record,
            label="formal budget design",
        )
    else:
        if set(budget_record) != {
            "mode",
            "submission_eligible",
            "scope",
            "q_grid",
            "reference_K_op",
        }:
            raise ContractError("diagnostic legacy budget record differs from its schema")
        q_values = tuple(float(record["q"]) for record in grid_records)
        legacy_grid = retention_grid(ranking, q_values)
        expected_grid = legacy_grid
        expected_grid_records = [asdict(point) for point in legacy_grid]
        expected_legacy_budget_record = {
            "mode": LEGACY_BUDGET_DESIGN,
            "submission_eligible": False,
            "scope": "diagnostic_compatibility_only",
            "q_grid": list(q_values),
            "reference_K_op": None,
        }
        _require_exact_json_value(
            dict(budget_record),
            expected_legacy_budget_record,
            label="diagnostic legacy budget record",
        )
    _require_exact_json_value(
        grid_records,
        expected_grid_records,
        label="manifest retention prefixes",
    )
    if (
        len(reserved)
        and np.intersect1d(
            ranking[: max(point.k for point in expected_grid)],
            reserved,
        ).size
    ):
        raise ContractError("sentinel nodes occur inside a retention prefix")

    decoder_records = plan.get("decoder_contracts")
    if not isinstance(decoder_records, list) or not decoder_records:
        raise ContractError("manifest decoder contracts are invalid")
    decoder_ids = tuple(str(record.get("decoder_id")) for record in decoder_records)
    if len(set(decoder_ids)) != len(decoder_ids) or any(
        decoder_id not in DECODER_CONTRACTS for decoder_id in decoder_ids
    ):
        raise ContractError("manifest decoder identifiers are invalid")
    _require_exact_json_value(
        decoder_records,
        [asdict(DECODER_CONTRACTS[item]) for item in decoder_ids],
        label="manifest decoder records",
    )

    source_identity = plan.get("source_identity_sha256")
    if not isinstance(source_identity, str):
        raise ContractError("manifest lacks a validation-visible source identity")
    _require_sha256(source_identity, label="validation-visible source identity")
    if plan.get("source_identity_scope") != "training_and_validation_visible_data":
        raise ContractError("source identity scope differs from the validation-only contract")
    graph_identity = plan.get("train_graph_identity_sha256")
    spectral_identity = plan.get("train_spectral_feature_identity_sha256")
    if "train_only_graph_support" in decoder_ids and not isinstance(graph_identity, str):
        raise ContractError("graph-support decoder lacks a training graph identity")
    if {"spectral_only", "train_only_graph_support"}.intersection(decoder_ids) and not isinstance(
        spectral_identity, str
    ):
        raise ContractError("spectral decoder lacks a training feature identity")
    if isinstance(graph_identity, str):
        _require_sha256(graph_identity, label="training graph identity")
    if isinstance(spectral_identity, str):
        _require_sha256(spectral_identity, label="training spectral-feature identity")

    split_record = plan.get("split")
    if not isinstance(split_record, Mapping):
        raise ContractError("manifest split record is invalid")
    split_base_fields = {
        "train_count",
        "train_index_sha256",
        "validation_count",
        "validation_index_sha256",
        "split_policy_id",
        "split_policy_sha256",
        "split_identity_sha256",
        "sealed_holdout_index_sha256",
        "source_row_count",
    }
    materialized_identity_fields = {
        "train_observation_sha256",
        "validation_observation_sha256",
        "train_observation_mask_sha256",
        "validation_observation_mask_sha256",
    }
    split_fields = set(split_record)
    if split_fields not in (
        split_base_fields,
        split_base_fields | materialized_identity_fields,
    ):
        raise ContractError("manifest split record differs from the frozen schema")
    count_values: dict[str, int] = {}
    for field_name in ("train_count", "validation_count", "source_row_count"):
        value = split_record.get(field_name)
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value <= 0:
            raise ContractError(f"manifest split field {field_name!r} must be a positive integer")
        count_values[field_name] = int(value)
    if (
        count_values["train_count"] + count_values["validation_count"]
        >= count_values["source_row_count"]
    ):
        raise ContractError("manifest split partition counts leave no sealed future holdout")
    policy_id = split_record.get("split_policy_id")
    if not isinstance(policy_id, str) or not policy_id.strip() or policy_id != policy_id.strip():
        raise ContractError("manifest split policy identifier is invalid")
    for field_name in materialized_identity_fields.intersection(split_fields):
        _require_sha256(
            split_record.get(field_name),
            label=f"materialized validation data identity {field_name}",
        )
    split_identity = split_record.get("split_identity_sha256")
    split_payload = {
        "schema": "validation_split_contract_v1",
        "source_row_count": split_record.get("source_row_count"),
        "policy_id": split_record.get("split_policy_id"),
        "policy_sha256": split_record.get("split_policy_sha256"),
        "train_index_sha256": split_record.get("train_index_sha256"),
        "validation_index_sha256": split_record.get("validation_index_sha256"),
        "future_holdout_index_sha256": split_record.get("sealed_holdout_index_sha256"),
    }
    if split_identity != canonical_sha256(split_payload):
        raise ContractError("split contract identity mismatch")
    for label, value in split_payload.items():
        if label.endswith("sha256"):
            if not isinstance(value, str):
                raise ContractError(f"split record lacks {label}")
            _require_sha256(value, label=label)

    if formal_guided_identities is not None:
        if formal_guided_identities.get("scale_id") != plan.get("scale_id"):
            raise ContractError("Stage 1-guided scale identity differs from the service plan")
        if formal_guided_identities.get("training_partition_sha256") != split_record.get(
            "train_index_sha256"
        ):
            raise ContractError(
                "Stage 1-guided training-partition identity differs from the service split"
            )
        if formal_guided_identities.get("graph_sha256") != graph_identity:
            raise ContractError(
                "Stage 1-guided graph identity differs from the service-plan training graph"
            )

    model_seeds = _validated_seed_sequence(plan.get("model_seeds", ()), label="model seeds")
    requirement_records = plan.get("service_requirements")
    if not isinstance(requirement_records, list):
        raise ContractError("manifest service requirements are invalid")
    requirements = tuple(
        MetricRequirement(
            metric=record["metric"],
            direction=record["direction"],
            threshold=float(record["threshold"]),
        )
        for record in requirement_records
    )
    _require_exact_json_value(
        requirement_records,
        [asdict(requirement) for requirement in requirements],
        label="manifest service requirements",
    )
    expected_threshold_record = {
        "selection_partition": "validation",
        "status": "pending_validation_metrics" if requirements else "unconfigured",
        "raw_nonmonotone_curve_preserved": True,
    }
    _require_exact_json_value(
        plan.get("threshold_selection"),
        expected_threshold_record,
        label="threshold selection",
    )
    expected_runs = _build_run_records(
        plan_identity_sha256=plan_identity,
        scale_id=str(plan.get("scale_id", "")),
        decoder_ids=decoder_ids,
        model_seeds=model_seeds,
        grid=expected_grid,
    )
    _require_exact_json_value(
        runs,
        expected_runs,
        label="checkpoint/output run identities",
    )
    if plan.get("service_metric_names") != list(SERVICE_METRIC_NAMES):
        raise ContractError("manifest service metric schema differs from the frozen contract")
    _require_exact_json_value(
        plan.get("execution_scope"),
        {
            "manifest_only": True,
            "decoder_training_started": False,
            "network_access": False,
        },
        label="manifest execution scope",
    )
    _require_exact_json_value(
        plan.get("artifact_write_contract"),
        {
            "identity_algorithm": "sha256",
            "creation_mode": "O_CREAT|O_EXCL",
            "overwrite_allowed": False,
        },
        label="manifest artifact-write contract",
    )


def write_o_excl_bytes(
    path: Path,
    raw: bytes,
    *,
    expected_sha256: str | None = None,
) -> str:
    """Verify and exclusively create a manifest; formal evidence needs its basis."""

    """Create one identity-checked artifact without any overwrite path."""

    identity = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None:
        _require_sha256(expected_sha256, label="expected artifact identity")
        if identity != expected_sha256:
            raise ContractError("artifact content differs from its expected identity")
    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    descriptor = os.open(path, flags, 0o640)
    with os.fdopen(descriptor, "w+b") as handle:
        written = handle.write(raw)
        if written != len(raw):
            raise OSError(f"short exclusive write for {path}: {written} of {len(raw)} bytes")
        handle.flush()
        os.fsync(handle.fileno())
        handle.seek(0)
        readback = hashlib.sha256()
        while chunk := handle.read(1024 * 1024):
            readback.update(chunk)
        observed = readback.hexdigest()
        if observed != identity:
            raise OSError(f"exclusive artifact verification failed for {path}")
    return identity


def write_o_excl_json(
    path: Path,
    payload: Mapping[str, Any],
    *,
    stage1_guided_basis: object | None = None,
    expected_node_order_sha256: str | None = None,
    expected_actionable_bandwidth_sha256: str | None = None,
) -> str:
    """Create canonical JSON, reverifying any validation manifest first."""

    assert_validation_only_schema(payload)
    if payload.get("schema") == CONTRACT:
        verify_manifest_identity(
            payload,
            stage1_guided_basis=stage1_guided_basis,
            expected_node_order_sha256=expected_node_order_sha256,
            expected_actionable_bandwidth_sha256=expected_actionable_bandwidth_sha256,
        )
    return write_o_excl_bytes(path, canonical_json_bytes(payload))


def write_validation_manifest(
    path: Path,
    manifest: Mapping[str, Any],
    *,
    stage1_guided_basis: object | None = None,
    expected_node_order_sha256: str | None = None,
    expected_actionable_bandwidth_sha256: str | None = None,
) -> str:
    return write_o_excl_json(
        path,
        manifest,
        stage1_guided_basis=stage1_guided_basis,
        expected_node_order_sha256=expected_node_order_sha256,
        expected_actionable_bandwidth_sha256=expected_actionable_bandwidth_sha256,
    )


def _load_index_file(path: Path) -> np.ndarray:
    values = np.load(path, allow_pickle=False)
    return _validated_indices(values, label=f"indices from {path}")


def _load_physical_graph(path: Path) -> object:
    if path.suffix.casefold() == ".npz":
        import scipy.sparse as sp

        return sp.load_npz(path)
    return np.load(path, allow_pickle=False)


def _load_json_object(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_bytes())
    if not isinstance(payload, dict):
        raise ContractError(f"JSON artifact must contain an object: {path}")
    return payload


def load_validation_manifest(
    path: Path,
    *,
    stage1_guided_basis: object | None = None,
    expected_node_order_sha256: str | None = None,
    expected_actionable_bandwidth_sha256: str | None = None,
) -> dict[str, Any]:
    """Load and fully reverify using basis plus independently frozen expectations."""

    manifest = _load_json_object(path)
    verify_manifest_identity(
        manifest,
        stage1_guided_basis=stage1_guided_basis,
        expected_node_order_sha256=expected_node_order_sha256,
        expected_actionable_bandwidth_sha256=expected_actionable_bandwidth_sha256,
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale-id", required=True)
    parser.add_argument("--n-nodes", type=int, required=True)
    parser.add_argument(
        "--placement-method",
        choices=("random", "physical_degree", "stage1_guided_primary"),
        required=True,
    )
    parser.add_argument("--ranking-seed", type=int)
    parser.add_argument("--physical-graph", type=Path)
    parser.add_argument("--stage1-guided-basis", type=Path)
    parser.add_argument("--stage1-guided-ranking", type=Path)
    parser.add_argument("--stage1-guided-ranking-manifest", type=Path)
    parser.add_argument(
        "--budget-design",
        choices=(FORMAL_BUDGET_DESIGN, LEGACY_BUDGET_DESIGN),
        default=LEGACY_BUDGET_DESIGN,
    )
    parser.add_argument("--expected-node-order-sha256")
    parser.add_argument("--expected-actionable-bandwidth-sha256")
    parser.add_argument("--source-row-count", type=int, required=True)
    parser.add_argument("--split-policy-id", required=True)
    parser.add_argument("--split-policy-sha256", required=True)
    parser.add_argument("--train-indices", type=Path, required=True)
    parser.add_argument("--validation-indices", type=Path, required=True)
    parser.add_argument("--future-holdout-indices", type=Path, required=True)
    parser.add_argument("--model-seed", type=int, action="append")
    parser.add_argument("--q", type=float, nargs="+", default=list(DEFAULT_Q_GRID))
    parser.add_argument("--decoder", choices=tuple(DECODER_CONTRACTS), action="append")
    parser.add_argument("--sentinel-node", type=int, action="append")
    parser.add_argument("--source-identity-sha256", required=True)
    parser.add_argument("--train-graph-identity-sha256")
    parser.add_argument("--train-spectral-feature-identity-sha256")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    sentinel = SentinelInterface(
        tuple(args.sentinel_node) if args.sentinel_node is not None else None
    )
    physical_graph = None
    if args.physical_graph is not None:
        physical_graph = _load_physical_graph(args.physical_graph)
    split = ValidationSplitContract(
        source_row_count=args.source_row_count,
        policy_id=args.split_policy_id,
        policy_sha256=args.split_policy_sha256,
        train_indices=_load_index_file(args.train_indices),
        validation_indices=_load_index_file(args.validation_indices),
        future_holdout_indices=_load_index_file(args.future_holdout_indices),
    )
    stage1_guided_result = None
    stage1_guided_basis = None
    guided_paths = (
        args.stage1_guided_basis,
        args.stage1_guided_ranking,
        args.stage1_guided_ranking_manifest,
    )
    if args.budget_design == FORMAL_BUDGET_DESIGN:
        if any(path is None for path in guided_paths):
            parser.error(
                "formal_dual_grid requires --stage1-guided-basis, "
                "--stage1-guided-ranking, and --stage1-guided-ranking-manifest"
            )
        stage1_guided_basis = np.load(args.stage1_guided_basis, allow_pickle=False)
        stage1_guided_result = guided_ranking.CompleteRankingResult(
            ranking=_load_index_file(args.stage1_guided_ranking),
            manifest=_load_json_object(args.stage1_guided_ranking_manifest),
        )
        if len(stage1_guided_result.ranking) != args.n_nodes:
            parser.error("--n-nodes differs from the Stage 1-guided complete ranking")
    else:
        if any(path is not None for path in guided_paths):
            parser.error("Stage 1-guided artifacts require formal_dual_grid")
    if args.placement_method == "stage1_guided_primary":
        if stage1_guided_result is None:
            parser.error("stage1_guided_primary requires formal_dual_grid guidance")
        ranking = stage1_guided_result.ranking
    else:
        ranking = build_complete_ranking(
            args.n_nodes,
            method=args.placement_method,
            ranking_seed=args.ranking_seed,
            physical_graph=physical_graph,
            reserved_nodes=sentinel.node_indices or (),
        )
    manifest = build_validation_manifest(
        scale_id=args.scale_id,
        ranking=ranking,
        placement_method=args.placement_method,
        ranking_seed=args.ranking_seed,
        split=split,
        source_identity_sha256=args.source_identity_sha256,
        physical_graph=physical_graph,
        stage1_guided_result=stage1_guided_result,
        stage1_guided_basis=stage1_guided_basis,
        expected_node_order_sha256=args.expected_node_order_sha256,
        expected_actionable_bandwidth_sha256=args.expected_actionable_bandwidth_sha256,
        budget_design=args.budget_design,
        model_seeds=args.model_seed or DEFAULT_MODEL_SEEDS,
        q_values=args.q,
        decoder_ids=args.decoder or tuple(DECODER_CONTRACTS),
        sentinel=sentinel,
        train_graph_identity_sha256=args.train_graph_identity_sha256,
        train_spectral_feature_identity_sha256=(args.train_spectral_feature_identity_sha256),
    )
    file_sha256 = write_validation_manifest(
        args.output,
        manifest,
        stage1_guided_basis=stage1_guided_basis,
        expected_node_order_sha256=args.expected_node_order_sha256,
        expected_actionable_bandwidth_sha256=args.expected_actionable_bandwidth_sha256,
    )
    print(
        f"wrote validation-only manifest {args.output} "
        f"manifest={manifest['manifest_identity_sha256']} file={file_sha256}",
        flush=True,
    )


if __name__ == "__main__":
    main()
