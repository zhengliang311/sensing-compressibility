"""Pure in-memory graph-signal decoders for formal Stage 2 validation.

This module implements two scientifically distinct deterministic baselines.

``strict_graph_bandlimited_least_squares`` reconstructs a signal in the frozen
Stage-1 low-frequency subspace.  It emits a prediction only when every realised
availability pattern is identifiable, the sampled basis has full column rank,
and a fixed reciprocal-condition gate is met.  It never fills an unavailable
case with a pseudoinverse estimate.

``train_only_laplacian_tikhonov`` is a separate biased regularised baseline.
Its regularisation strength is selected independently for each sensor budget by
pooled error on predeclared temporal blocks belonging to the training partition.
It then predicts the validation-visible input without reading validation targets.

The callable API receives only training arrays and validation inputs already
sliced to a frozen Stage-1-guided sensor prefix.  It does not substitute retained
truth, evaluate service metrics, read or write files, use a network, or launch a
process.  A later stable-file execution driver must authenticate inputs and
publish observation-indexed artifacts before any result is submission eligible.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Literal

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla
from scipy.sparse.csgraph import connected_components

CONTRACT = "stage2_train_only_graph_signal_validation_core_v1"
CONTEXT_SCHEMA = "stage2_train_only_graph_signal_context_v1"
RESULT_SCHEMA = "stage2_train_only_graph_signal_budget_result_v1"

STRICT_DECODER_ID = "strict_graph_bandlimited_least_squares"
TIKHONOV_DECODER_ID = "train_only_laplacian_tikhonov"
COLLAPSED_NORMALIZED_LAPLACIAN_TYPE = "collapsed_normalized"
STRICT_DECODER_ROLE = "identifiable_domain_mechanism_baseline"
TIKHONOV_DECODER_ROLE = "biased_regularized_full_grid_baseline"
STAGE1_ROLE = "placement_budget_low_frequency_basis_and_laplacian"
DECODER_STOCHASTICITY = "deterministic_single_run"
MODEL_RUN_COORDINATES = (0,)
PREDICTION_SEMANTICS = "decoder_prediction_before_observed_retained_truth_substitution"
PARTITION_SCOPE = "training_and_validation_visible_input_only"
PRECISION = "float64"

DEFAULT_Q_GRID = (0.02, 0.05, 0.10, 0.15, 0.20, 0.30, 0.50, 0.70)
DEFAULT_K_RATIO_GRID = (0.50, 0.75, 1.00, 1.25, 1.50, 2.00, 3.00, 4.00)
DEFAULT_LAMBDA_GRID = (1.0e-4, 1.0e-3, 1.0e-2, 1.0e-1, 1.0, 10.0, 100.0)
BUDGET_ROUNDING_POLICY = "round_half_up_floor_x_plus_0.5"
TIKHONOV_SELECTION_OBJECTIVE = (
    "pooled_unretained_real_observation_mse_in_centered_transformed_space_"
    "across_training_time_blocks"
)

STAGE1_BASIS_ORTHOGONALITY_MAX = 1.0e-10
STAGE1_EIGENPAIR_RELATIVE_RESIDUAL_MAX = 1.0e-8
STAGE1_EIGENVALUE_ORDER_RELATIVE_TOLERANCE = 1.0e-10
STAGE1_CUTOFF_EIGENSPACE_RELATIVE_TOLERANCE = 1.0e-8
STRICT_PREFIX_RCOND_MIN = 1.0e-10
STRICT_NORMAL_EQUATION_RELATIVE_RESIDUAL_MAX = 1.0e-10
TIKHONOV_RIDGE = 1.0e-10
TIKHONOV_SOLVE_BACKWARD_ERROR_MAX = 1.0e-9
LAPLACIAN_SYMMETRY_RELATIVE_MAX = 1.0e-11
LAPLACIAN_ROW_SUM_RELATIVE_MAX = 1.0e-10
LAPLACIAN_SIGN_TOLERANCE_RELATIVE = 1.0e-12
LAPLACIAN_PSD_RELATIVE_TOLERANCE = 1.0e-9
LAPLACIAN_NULL_RELATIVE_TOLERANCE = 1.0e-8
LAPLACIAN_DENSE_AUDIT_LIMIT = 512
MAX_UNIQUE_AVAILABILITY_PATTERNS = 4096
MAX_CONTEXT_BYTES = 16 * 1024**3
MAX_BUDGET_INPUT_BYTES = 4 * 1024**3
MAX_KNOWN_DENSE_WORKING_SET_BYTES = 8 * 1024**3
SOLVE_CHUNK_SIZE = 256

STAGE1_BOUNDARY_COUNT_METHODS = frozenset(
    {"complete_symmetric_eigensolve", "symmetric_inertia_count"}
)

_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}\Z")
_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")
_FORBIDDEN_VISIBLE_TOKENS = frozenset(
    {"future", "holdout", "test", "target", "targets", "truth", "label", "labels"}
)
_VISIBLE_IDENTITY_FIELDS = {
    "schema",
    "scale_id",
    "training_source_identity_sha256",
    "validation_visible_source_identity_sha256",
    "split_identity_sha256",
    "validation_time_axis_identity_sha256",
    "node_order_identity_sha256",
    "training_graph_identity_sha256",
    "actionable_bandwidth_identity_sha256",
    "preprocessing_identity_sha256",
}
_CONTEXT_TOKEN = object()

LaplacianType = Literal["normalized", "collapsed_normalized", "combinatorial"]


class ContractError(ValueError):
    """An input violates the graph-signal validation contract."""


class NumericalGateError(RuntimeError):
    """A numerical solve failed a frozen safety gate."""


def _require_plain_json_tree(value: object, *, path: str = "$") -> None:
    if value is None or type(value) in {str, bool, int}:
        return
    if type(value) is float:
        if not math.isfinite(value):
            raise ContractError(f"non-finite JSON number at {path}")
        return
    if type(value) is list:
        for index, item in enumerate(value):
            _require_plain_json_tree(item, path=f"{path}[{index}]")
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ContractError(f"non-string JSON key at {path}")
            _require_plain_json_tree(item, path=f"{path}.{key}")
        return
    raise ContractError(f"non-canonical JSON type at {path}: {type(value).__name__}")


def canonical_json_bytes(payload: Mapping[str, Any]) -> bytes:
    candidate = dict(payload)
    _require_plain_json_tree(candidate)
    return (
        json.dumps(
            candidate,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def canonical_sha256(payload: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical_json_bytes(payload)).hexdigest()


def load_canonical_json_bytes(raw: bytes) -> dict[str, Any]:
    if type(raw) is not bytes:
        raise ContractError("canonical JSON must be immutable bytes")

    def reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ContractError(f"duplicate JSON key: {key}")
            result[key] = value
        return result

    try:
        payload = json.loads(
            raw,
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=lambda token: (_ for _ in ()).throw(
                ContractError(f"non-finite JSON token: {token}")
            ),
        )
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ContractError("invalid canonical JSON") from exc
    if type(payload) is not dict:
        raise ContractError("canonical JSON must contain a plain object")
    _require_plain_json_tree(payload)
    if raw != canonical_json_bytes(payload):
        raise ContractError("JSON bytes are not in canonical encoding")
    return payload


def _tokens(value: str) -> set[str]:
    return set(_TOKEN_PATTERN.findall(value.casefold()))


def assert_training_validation_visible_payload(value: object, *, path: str = "$") -> None:
    """Reject protected-partition or target carriers from identity metadata."""

    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ContractError(f"non-string metadata key at {path}")
            forbidden = _tokens(key).intersection(_FORBIDDEN_VISIBLE_TOKENS)
            if forbidden:
                raise ContractError(
                    f"forbidden visible metadata field at {path}.{key}: {sorted(forbidden)}"
                )
            assert_training_validation_visible_payload(item, path=f"{path}.{key}")
        return
    if type(value) is list:
        for index, item in enumerate(value):
            assert_training_validation_visible_payload(item, path=f"{path}[{index}]")
        return
    if type(value) is str:
        forbidden = _tokens(value).intersection(_FORBIDDEN_VISIBLE_TOKENS)
        if forbidden:
            raise ContractError(f"forbidden visible metadata value at {path}: {sorted(forbidden)}")


def _require_sha256(value: object, *, label: str) -> str:
    if type(value) is not str or _SHA256_PATTERN.fullmatch(value) is None:
        raise ContractError(f"{label} must be a lower-case SHA-256 digest")
    return value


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


def sparse_csr_sha256(values: sp.csr_matrix, *, domain: str) -> str:
    digest = hashlib.sha256()
    digest.update(domain.encode("utf-8") + b"\0")
    digest.update(np.asarray(values.shape, dtype="<i8").tobytes())
    digest.update(np.asarray(values.indptr, dtype="<i8").tobytes())
    digest.update(np.asarray(values.indices, dtype="<i8").tobytes())
    digest.update(np.asarray(values.data, dtype="<f8").tobytes())
    return digest.hexdigest()


def _deterministic_arpack_start(size: int) -> np.ndarray:
    generator = np.random.Generator(np.random.PCG64(0x5EED5EED))
    vector = generator.standard_normal(size, dtype=np.float64)
    vector /= np.linalg.norm(vector)
    return vector


def _validate_exact_array_metadata(
    values: object,
    *,
    label: str,
    dtype: np.dtype[Any],
    ndim: Literal[1, 2],
) -> np.ndarray:
    if type(values) is not np.ndarray or values.dtype != dtype:
        raise ContractError(f"{label} must be an exact {dtype.name} numpy array")
    if values.ndim != ndim or any(int(size) <= 0 for size in values.shape):
        raise ContractError(f"{label} must be a non-empty {ndim}-D array")
    expected = math.prod(int(size) for size in values.shape) * dtype.itemsize
    if values.nbytes != expected:
        raise ContractError(f"{label} has inconsistent ndarray byte metadata")
    return values


def _readonly_float_array(values: object, *, label: str, ndim: Literal[1, 2]) -> np.ndarray:
    raw = _validate_exact_array_metadata(
        values,
        label=label,
        dtype=np.dtype(np.float64),
        ndim=ndim,
    )
    result = np.array(raw, dtype=np.float64, order="C", copy=True)
    if not np.all(np.isfinite(result)):
        raise ContractError(f"{label} must contain only finite values")
    result.setflags(write=False)
    return result


def _readonly_bool_array(values: object, *, label: str) -> np.ndarray:
    raw = _validate_exact_array_metadata(
        values,
        label=label,
        dtype=np.dtype(np.bool_),
        ndim=2,
    )
    result = np.array(raw, dtype=np.bool_, order="C", copy=True)
    result.setflags(write=False)
    return result


def _readonly_int_axis(
    values: object,
    *,
    label: str,
    require_unique: bool,
    require_increasing: bool,
) -> np.ndarray:
    raw = _validate_exact_array_metadata(
        values,
        label=label,
        dtype=np.dtype(np.int64),
        ndim=1,
    )
    result = np.array(raw, dtype="<i8", order="C", copy=True)
    if require_unique and len(np.unique(result)) != len(result):
        raise ContractError(f"{label} must contain unique coordinates")
    if require_increasing and np.any(result[1:] <= result[:-1]):
        raise ContractError(f"{label} must be strictly increasing")
    result.setflags(write=False)
    return result


def _readonly_ranking(values: object) -> np.ndarray:
    ranking = _readonly_int_axis(
        values,
        label="complete Stage-1-guided ranking",
        require_unique=True,
        require_increasing=False,
    )
    if len(ranking) < 2 or not np.array_equal(
        np.sort(ranking), np.arange(len(ranking), dtype=np.int64)
    ):
        raise ContractError("complete ranking must be one permutation of all physical nodes")
    return ranking


@dataclass(frozen=True, slots=True)
class TrainingTuningFold:
    """One predeclared temporal block wholly inside the training partition."""

    fold_id: str
    row_indices: np.ndarray

    def __post_init__(self) -> None:
        if type(self.fold_id) is not str or not self.fold_id.strip():
            raise ContractError("training tuning fold id must be a non-empty string")
        rows = _readonly_int_axis(
            self.row_indices,
            label=f"training tuning fold {self.fold_id!r} rows",
            require_unique=True,
            require_increasing=True,
        )
        if len(rows) < 2:
            raise ContractError("each training tuning fold must contain at least two rows")
        object.__setattr__(self, "fold_id", self.fold_id.strip())
        object.__setattr__(self, "row_indices", rows)


@dataclass(frozen=True, slots=True)
class Stage1SpectralBoundaryEvidence:
    """Stage-1 evidence that the supplied basis ends at a complete spectral boundary.

    For graphs above the direct dense-audit limit, the in-memory Stage 2 core
    requires the Stage 1 result to provide an eigenvalue count and the first
    eigenvalue outside the retained subspace.  Array identities bind that
    evidence to the exact Laplacian and basis while avoiding another full
    eigensolve.  Authentication of the Stage 1 artifact belongs to the later
    stable-file driver; this core only checks numerical and array consistency.
    """

    low_frequency_mode_count: int
    cutoff_eigenvalue: float
    next_eigenvalue: float
    count_method: Literal["complete_symmetric_eigensolve", "symmetric_inertia_count"]
    laplacian_sha256: str
    basis_sha256: str

    def __post_init__(self) -> None:
        if type(self.low_frequency_mode_count) is not int or self.low_frequency_mode_count <= 0:
            raise ContractError("Stage-1 spectral mode count must be a positive plain integer")
        if type(self.cutoff_eigenvalue) not in {int, float} or type(self.next_eigenvalue) not in {
            int,
            float,
        }:
            raise ContractError("Stage-1 spectral boundary eigenvalues must be plain numbers")
        cutoff = float(self.cutoff_eigenvalue)
        following = float(self.next_eigenvalue)
        if not math.isfinite(cutoff) or not math.isfinite(following):
            raise ContractError("Stage-1 spectral boundary eigenvalues must be finite")
        if following <= cutoff:
            raise ContractError("Stage-1 next eigenvalue must be strictly above the cutoff")
        if self.count_method not in STAGE1_BOUNDARY_COUNT_METHODS:
            raise ContractError("unsupported Stage-1 spectral eigenvalue-count method")
        _require_sha256(self.laplacian_sha256, label="Stage-1 evidence Laplacian identity")
        _require_sha256(self.basis_sha256, label="Stage-1 evidence basis identity")
        object.__setattr__(self, "cutoff_eigenvalue", cutoff)
        object.__setattr__(self, "next_eigenvalue", following)


@dataclass(frozen=True, slots=True)
class ValidationBudgetInput:
    """Validation-visible model input sliced to one frozen ranking prefix."""

    k: int
    selected_node_indices: np.ndarray
    selected_model_input_z: np.ndarray
    selected_observation_mask: np.ndarray

    def __post_init__(self) -> None:
        if type(self.k) is not int or self.k <= 0:
            raise ContractError("sensor budget k must be a positive plain integer")
        raw_indices = _validate_exact_array_metadata(
            self.selected_node_indices,
            label="selected node indices",
            dtype=np.dtype(np.int64),
            ndim=1,
        )
        raw_selected = _validate_exact_array_metadata(
            self.selected_model_input_z,
            label="selected validation model input",
            dtype=np.dtype(np.float64),
            ndim=2,
        )
        raw_mask = _validate_exact_array_metadata(
            self.selected_observation_mask,
            label="selected validation real-observation mask",
            dtype=np.dtype(np.bool_),
            ndim=2,
        )
        if (
            raw_indices.shape != (self.k,)
            or raw_selected.shape != raw_mask.shape
            or raw_selected.shape[1] != self.k
        ):
            raise ContractError(
                "selected validation arrays and node indices must encode exact [T, k] input"
            )
        input_bytes = raw_indices.nbytes + raw_selected.nbytes + raw_mask.nbytes
        if input_bytes > MAX_BUDGET_INPUT_BYTES:
            raise ContractError("validation budget input exceeds the fixed pre-copy memory limit")
        indices = _readonly_int_axis(
            raw_indices,
            label="selected node indices",
            require_unique=True,
            require_increasing=False,
        )
        selected = _readonly_float_array(
            raw_selected,
            label="selected validation model input",
            ndim=2,
        )
        mask = _readonly_bool_array(
            raw_mask,
            label="selected validation real-observation mask",
        )
        object.__setattr__(self, "selected_node_indices", indices)
        object.__setattr__(self, "selected_model_input_z", selected)
        object.__setattr__(self, "selected_observation_mask", mask)


@dataclass(frozen=True, slots=True)
class GraphSignalContext:
    """Immutable training-visible context created only by ``build_context``."""

    identity_payload_bytes: bytes
    K_op: int
    deployable_capacity: int
    inverse_transform: Literal["identity", "expm1"]
    node_ids: np.ndarray
    training_time_axis: np.ndarray
    validation_time_axis: np.ndarray
    stage1_low_frequency_basis: np.ndarray
    laplacian: sp.csr_matrix
    laplacian_type: LaplacianType
    complete_ranking: np.ndarray
    training_model_input_z: np.ndarray
    training_observation_mask: np.ndarray
    training_center_transformed: np.ndarray
    training_scale_transformed: np.ndarray
    training_tuning_folds: tuple[TrainingTuningFold, ...]
    lambda_grid: tuple[float, ...]
    allowed_budget_ks: tuple[int, ...]
    budget_design_bytes: bytes
    manifest_bytes: bytes
    _construction_token: object

    def __post_init__(self) -> None:
        if self._construction_token is not _CONTEXT_TOKEN:
            raise ContractError("graph-signal context must be created by build_context")
        for raw in (self.identity_payload_bytes, self.budget_design_bytes, self.manifest_bytes):
            load_canonical_json_bytes(raw)

    @property
    def manifest(self) -> dict[str, Any]:
        return load_canonical_json_bytes(self.manifest_bytes)

    @property
    def context_identity_sha256(self) -> str:
        return self.manifest["context_identity_sha256"]

    @property
    def budget_design(self) -> dict[str, Any]:
        return load_canonical_json_bytes(self.budget_design_bytes)


@dataclass(frozen=True, slots=True)
class GraphSignalBudgetResult:
    """One budget's target-free predictions and numerical diagnostics."""

    k: int
    tikhonov_prediction_original: np.ndarray
    strict_prediction_original: np.ndarray | None
    diagnostics_bytes: bytes
    manifest_bytes: bytes

    def __post_init__(self) -> None:
        if type(self.k) is not int or self.k <= 0:
            raise ContractError("result budget k must be a positive plain integer")
        tikhonov = _readonly_float_array(
            self.tikhonov_prediction_original,
            label="Tikhonov original-unit prediction",
            ndim=2,
        )
        strict = self.strict_prediction_original
        if strict is not None:
            strict = _readonly_float_array(
                strict,
                label="strict graph-bandlimited original-unit prediction",
                ndim=2,
            )
            if strict.shape != tikhonov.shape:
                raise ContractError("strict and Tikhonov predictions must share one shape")
        load_canonical_json_bytes(self.diagnostics_bytes)
        load_canonical_json_bytes(self.manifest_bytes)
        object.__setattr__(self, "tikhonov_prediction_original", tikhonov)
        object.__setattr__(self, "strict_prediction_original", strict)

    @property
    def diagnostics(self) -> dict[str, Any]:
        return load_canonical_json_bytes(self.diagnostics_bytes)

    @property
    def manifest(self) -> dict[str, Any]:
        return load_canonical_json_bytes(self.manifest_bytes)


def _round_half_up(value: Fraction) -> int:
    if value < 0:
        raise ContractError("budget before rounding must be non-negative")
    return (2 * value.numerator + value.denominator) // (2 * value.denominator)


def formal_budget_design(
    complete_ranking: Sequence[int] | np.ndarray,
    *,
    K_op: int,
    deployable_capacity: int,
) -> dict[str, Any]:
    """Construct the common q and n_s/K_op union without reading observations."""

    ranking = _readonly_ranking(np.asarray(complete_ranking))
    n_nodes = len(ranking)
    if type(K_op) is not int or not 1 <= K_op <= n_nodes:
        raise ContractError("K_op must be a positive plain integer no larger than N")
    if type(deployable_capacity) is not int or not K_op <= deployable_capacity <= n_nodes:
        raise ContractError("deployable capacity must lie between K_op and N")

    requests: list[dict[str, Any]] = []
    sources_by_k: dict[int, list[dict[str, Any]]] = {}

    def add_request(*, family: str, value: float, scale: int) -> None:
        exact = Fraction(str(value)) * scale
        rounded = _round_half_up(exact)
        request_id = f"{family}:{format(value, '.17g')}"
        if rounded < 1:
            status, reason, union_k = "unavailable", "rounded_budget_below_one_sensor", None
        elif rounded > deployable_capacity:
            status, reason, union_k = (
                "unavailable",
                "rounded_budget_exceeds_deployable_capacity",
                None,
            )
        elif rounded == n_nodes:
            status, reason, union_k = (
                "unavailable",
                "rounded_budget_leaves_no_reconstruction_nodes",
                None,
            )
        else:
            status, reason, union_k = "available", None, rounded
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
                "unrounded_budget": float(exact),
                "rounded_budget": rounded,
                "rounding_policy": BUDGET_ROUNDING_POLICY,
                "status": status,
                "unavailable_reason": reason,
                "union_k": union_k,
            }
        )

    for value in DEFAULT_Q_GRID:
        add_request(family="retention_fraction_q", value=value, scale=n_nodes)
    for value in DEFAULT_K_RATIO_GRID:
        add_request(family="sensor_count_over_K_op", value=value, scale=K_op)

    points = [
        {
            "k": k,
            "realized_q": float(k / n_nodes),
            "realized_n_s_over_K_op": float(k / K_op),
            "ordered_prefix_sha256": array_sha256(
                np.asarray(ranking[:k], dtype="<i8"),
                domain="ordered_ranking_prefix_v2",
            ),
            "sources": sources_by_k[k],
        }
        for k in sorted(sources_by_k)
    ]
    basis = {
        "schema": "stage2_common_retention_budget_design_v2",
        "K_op": K_op,
        "N": n_nodes,
        "deployable_capacity": deployable_capacity,
        "rounding_policy": BUDGET_ROUNDING_POLICY,
        "requests": requests,
        "available_union_points": points,
    }
    return {**basis, "budget_design_identity_sha256": canonical_sha256(basis)}


def _validate_identities(payload: Mapping[str, Any]) -> dict[str, Any]:
    if type(payload) is not dict or set(payload) != _VISIBLE_IDENTITY_FIELDS:
        raise ContractError("visible identity payload has an unexpected field set")
    _require_plain_json_tree(payload)
    assert_training_validation_visible_payload(payload)
    result = json.loads(canonical_json_bytes(payload).decode("utf-8"))
    if result["schema"] != "stage2_graph_signal_visible_identities_v1":
        raise ContractError("visible identity schema is invalid")
    if type(result["scale_id"]) is not str or not result["scale_id"].strip():
        raise ContractError("scale_id must be a non-empty string")
    for key, value in result.items():
        if key.endswith("_sha256"):
            _require_sha256(value, label=key)
    return result


def _validate_sparse_laplacian(
    values: object,
    *,
    n_nodes: int,
    laplacian_type: LaplacianType,
) -> tuple[sp.csr_matrix, float, int | None]:
    if type(values) is not sp.csr_matrix or values.dtype != np.dtype(np.float64):
        raise ContractError("Laplacian must be an exact float64 scipy CSR matrix")
    if values.shape != (n_nodes, n_nodes):
        raise ContractError("Laplacian shape must be [N, N]")
    if not values.has_canonical_format or not values.has_sorted_indices:
        raise ContractError("Laplacian CSR representation must be canonical and sorted")
    estimated = values.data.nbytes + values.indices.nbytes + values.indptr.nbytes
    if estimated > MAX_CONTEXT_BYTES:
        raise ContractError("Laplacian exceeds the fixed in-memory context limit")
    result = values.copy()
    if not np.all(np.isfinite(result.data)):
        raise ContractError("Laplacian must contain only finite values")
    scale = max(1.0, float(np.max(np.abs(result.data), initial=0.0)))
    delta = result - result.T
    symmetry = float(np.max(np.abs(delta.data), initial=0.0)) / scale
    if symmetry > LAPLACIAN_SYMMETRY_RELATIVE_MAX:
        raise ContractError("Laplacian fails the frozen symmetry gate")
    diagonal = result.diagonal()
    if float(np.min(diagonal)) < -LAPLACIAN_SIGN_TOLERANCE_RELATIVE * scale:
        raise ContractError("Laplacian has a materially negative diagonal")
    coo = result.tocoo(copy=False)
    off_diagonal = coo.data[coo.row != coo.col]
    if (
        off_diagonal.size
        and float(np.max(off_diagonal)) > LAPLACIAN_SIGN_TOLERANCE_RELATIVE * scale
    ):
        raise ContractError("Laplacian has a materially positive off-diagonal entry")
    normalized_component_count: int | None = None
    if laplacian_type == "combinatorial":
        row_sums = np.asarray(result.sum(axis=1), dtype=np.float64).reshape(-1)
        if float(np.max(np.abs(row_sums))) / scale > LAPLACIAN_ROW_SUM_RELATIVE_MAX:
            raise ContractError("combinatorial Laplacian fails the frozen zero-row-sum gate")
    elif laplacian_type == "normalized":
        distance_to_binary = np.minimum(np.abs(diagonal), np.abs(diagonal - 1.0))
        if float(np.max(distance_to_binary)) > LAPLACIAN_ROW_SUM_RELATIVE_MAX:
            raise ContractError("normalized Laplacian diagonal must contain only zero or one")
    elif laplacian_type == COLLAPSED_NORMALIZED_LAPLACIAN_TYPE:
        if float(np.max(diagonal)) > 1.0 + LAPLACIAN_ROW_SUM_RELATIVE_MAX * scale:
            raise ContractError(
                "collapsed normalized Laplacian diagonal must lie between zero and one"
            )
    else:  # pragma: no cover - protected by the public builder
        raise ContractError("unsupported Laplacian type")
    try:
        if n_nodes <= LAPLACIAN_DENSE_AUDIT_LIMIT:
            smallest_eigenvalue = float(np.linalg.eigvalsh(result.toarray())[0])
        else:
            smallest_eigenvalue = float(
                spla.eigsh(
                    result,
                    k=1,
                    which="SA",
                    return_eigenvectors=False,
                    tol=1.0e-10,
                    maxiter=max(1000, 20 * n_nodes),
                    v0=_deterministic_arpack_start(n_nodes),
                )[0]
            )
    except (spla.ArpackError, spla.ArpackNoConvergence) as exc:
        raise ContractError("Laplacian PSD audit did not converge") from exc
    if smallest_eigenvalue < -LAPLACIAN_PSD_RELATIVE_TOLERANCE * scale:
        raise ContractError("Laplacian fails the frozen positive-semidefinite gate")
    if laplacian_type in {"normalized", COLLAPSED_NORMALIZED_LAPLACIAN_TYPE}:
        adjacency_pattern = result.copy()
        adjacency_pattern.setdiag(0.0)
        adjacency_pattern.eliminate_zeros()
        adjacency_pattern.data = np.ones_like(adjacency_pattern.data)
        normalized_component_count, component_labels = connected_components(
            adjacency_pattern,
            directed=False,
            return_labels=True,
        )
        for component_id in range(normalized_component_count):
            component = np.flatnonzero(component_labels == component_id)
            if len(component) == 1:
                if abs(float(diagonal[int(component[0])])) > (
                    LAPLACIAN_NULL_RELATIVE_TOLERANCE * scale
                ):
                    raise ContractError(
                        "isolated normalized-Laplacian node must have zero diagonal"
                    )
                continue
            if laplacian_type == COLLAPSED_NORMALIZED_LAPLACIAN_TYPE:
                continue
            component_diagonal = diagonal[component]
            if np.max(np.abs(component_diagonal - 1.0)) > (LAPLACIAN_ROW_SUM_RELATIVE_MAX * scale):
                raise ContractError(
                    "non-isolated normalized-Laplacian component must have unit diagonal"
                )
            block = result[component, :][:, component].tocsr()
            try:
                if len(component) <= LAPLACIAN_DENSE_AUDIT_LIMIT:
                    eigenvalues, eigenvectors = np.linalg.eigh(block.toarray())
                    component_minimum = float(eigenvalues[0])
                    null_vector = eigenvectors[:, 0]
                else:
                    eigenvalues, eigenvectors = spla.eigsh(
                        block,
                        k=1,
                        which="SA",
                        return_eigenvectors=True,
                        tol=1.0e-10,
                        maxiter=max(1000, 20 * len(component)),
                        v0=_deterministic_arpack_start(len(component)),
                    )
                    component_minimum = float(eigenvalues[0])
                    null_vector = eigenvectors[:, 0]
            except (spla.ArpackError, spla.ArpackNoConvergence) as exc:
                raise ContractError(
                    "normalized-Laplacian component null-mode audit did not converge"
                ) from exc
            if abs(component_minimum) > LAPLACIAN_NULL_RELATIVE_TOLERANCE * scale:
                raise ContractError(
                    "every non-isolated normalized-Laplacian component needs a zero mode"
                )
            if float(np.sum(null_vector)) < 0.0:
                null_vector = -null_vector
            sign_tolerance = LAPLACIAN_NULL_RELATIVE_TOLERANCE * float(np.max(np.abs(null_vector)))
            if float(np.min(null_vector)) < -sign_tolerance:
                raise ContractError("normalized-Laplacian component lacks a nonnegative null mode")
            residual = block @ null_vector
            residual_scale = scale * float(np.linalg.norm(null_vector))
            if float(np.linalg.norm(residual)) > (
                LAPLACIAN_NULL_RELATIVE_TOLERANCE * residual_scale
            ):
                raise ContractError("normalized-Laplacian null-mode residual is too large")
    result.data.setflags(write=False)
    result.indices.setflags(write=False)
    result.indptr.setflags(write=False)
    return result, smallest_eigenvalue, normalized_component_count


def _validate_lambda_grid(values: Sequence[float]) -> tuple[float, ...]:
    if type(values) not in {tuple, list} or len(values) < 3:
        raise ContractError("lambda grid must be a plain list or tuple with at least three values")
    grid: list[float] = []
    for value in values:
        if type(value) not in {int, float}:
            raise ContractError("lambda grid values must be plain numbers")
        numeric = float(value)
        if not math.isfinite(numeric) or numeric <= 0:
            raise ContractError("lambda grid values must be finite and strictly positive")
        grid.append(numeric)
    if any(right <= left for left, right in zip(grid[:-1], grid[1:], strict=True)):
        raise ContractError("lambda grid must be strictly increasing with no duplicates")
    return tuple(grid)


def _audit_low_frequency_prefix(
    operator: sp.csr_matrix,
    basis: np.ndarray,
    basis_eigenvalues: np.ndarray,
    *,
    operator_norm: float,
    spectral_boundary_evidence: Stage1SpectralBoundaryEvidence | None,
    laplacian_sha256: str,
    basis_sha256: str,
) -> tuple[float, float, float, str]:
    """Validate the complete lowest-frequency prefix by a direct or Stage-1 audit."""

    n_nodes, mode_count = basis.shape
    scale = max(1.0, operator_norm)
    cutoff = float(basis_eigenvalues[-1])
    tolerance = STAGE1_CUTOFF_EIGENSPACE_RELATIVE_TOLERANCE * scale
    if n_nodes <= LAPLACIAN_DENSE_AUDIT_LIMIT:
        spectrum = np.linalg.eigvalsh(operator.toarray())
        expected = spectrum[:mode_count]
        mismatch = float(np.max(np.abs(expected - basis_eigenvalues)))
        complement_minimum = float(spectrum[mode_count])
        audit_method = "direct_complete_symmetric_eigensolve"
        if spectral_boundary_evidence is not None:
            evidence = spectral_boundary_evidence
            if type(evidence) is not Stage1SpectralBoundaryEvidence:
                raise ContractError(
                    "Stage-1 spectral boundary evidence must use its exact record type"
                )
            if evidence.low_frequency_mode_count != mode_count:
                raise ContractError("Stage-1 spectral evidence mode count differs from K_op")
            if evidence.laplacian_sha256 != laplacian_sha256:
                raise ContractError("Stage-1 spectral evidence refers to another Laplacian")
            if evidence.basis_sha256 != basis_sha256:
                raise ContractError("Stage-1 spectral evidence refers to another basis")
            evidence_mismatch = max(
                abs(evidence.cutoff_eigenvalue - cutoff),
                abs(evidence.next_eigenvalue - complement_minimum),
            )
            if evidence_mismatch > tolerance:
                raise ContractError("Stage-1 spectral evidence disagrees with the direct spectrum")
    else:
        evidence = spectral_boundary_evidence
        if evidence is None:
            raise ContractError(
                "large-graph context requires external Stage-1 spectral boundary evidence"
            )
        if type(evidence) is not Stage1SpectralBoundaryEvidence:
            raise ContractError("Stage-1 spectral boundary evidence must use its exact record type")
        if evidence.low_frequency_mode_count != mode_count:
            raise ContractError("Stage-1 spectral evidence mode count differs from K_op")
        if evidence.laplacian_sha256 != laplacian_sha256:
            raise ContractError("Stage-1 spectral evidence refers to another Laplacian")
        if evidence.basis_sha256 != basis_sha256:
            raise ContractError("Stage-1 spectral evidence refers to another basis")
        mismatch = abs(evidence.cutoff_eigenvalue - cutoff)
        complement_minimum = evidence.next_eigenvalue
        audit_method = f"external_stage1_{evidence.count_method}"
    if mismatch > tolerance:
        raise ContractError("Stage-1 basis is not the lowest-frequency Laplacian prefix")
    gap = complement_minimum - cutoff
    if gap <= tolerance:
        raise ContractError("Stage-1 cutoff is not a certified complete eigenspace boundary")
    return complement_minimum, gap, mismatch, audit_method


def _validate_folds(
    folds: Sequence[TrainingTuningFold], *, training_rows: int
) -> tuple[TrainingTuningFold, ...]:
    if type(folds) not in {tuple, list} or len(folds) < 2:
        raise ContractError("at least two predeclared training temporal blocks are required")
    normalized: list[TrainingTuningFold] = []
    ids: set[str] = set()
    previous_end = -1
    for item in folds:
        if type(item) is not TrainingTuningFold:
            raise ContractError("training tuning folds must use TrainingTuningFold records")
        fold = TrainingTuningFold(item.fold_id, item.row_indices)
        if fold.fold_id in ids:
            raise ContractError("training tuning fold ids must be unique")
        if int(fold.row_indices[-1]) >= training_rows:
            raise ContractError("training tuning fold row lies outside the training partition")
        if int(fold.row_indices[0]) <= previous_end:
            raise ContractError(
                "training tuning folds must be disjoint and chronologically ordered"
            )
        previous_end = int(fold.row_indices[-1])
        ids.add(fold.fold_id)
        normalized.append(fold)
    return tuple(normalized)


def build_context(
    *,
    identity_payload: Mapping[str, Any],
    K_op: int,
    deployable_capacity: int,
    inverse_transform: Literal["identity", "expm1"],
    node_ids: np.ndarray,
    training_time_axis: np.ndarray,
    validation_time_axis: np.ndarray,
    stage1_low_frequency_basis: np.ndarray,
    stage1_spectral_boundary_evidence: Stage1SpectralBoundaryEvidence | None = None,
    laplacian: sp.csr_matrix,
    laplacian_type: LaplacianType,
    complete_ranking: np.ndarray,
    training_model_input_z: np.ndarray,
    training_observation_mask: np.ndarray,
    training_center_transformed: np.ndarray,
    training_scale_transformed: np.ndarray,
    training_tuning_folds: Sequence[TrainingTuningFold],
    lambda_grid: Sequence[float] = DEFAULT_LAMBDA_GRID,
) -> GraphSignalContext:
    """Validate and snapshot one target-free graph-signal execution context."""

    raw_node_ids = _validate_exact_array_metadata(
        node_ids,
        label="node ids",
        dtype=np.dtype(np.int64),
        ndim=1,
    )
    raw_training_axis = _validate_exact_array_metadata(
        training_time_axis,
        label="training time axis",
        dtype=np.dtype(np.int64),
        ndim=1,
    )
    raw_validation_axis = _validate_exact_array_metadata(
        validation_time_axis,
        label="validation time axis",
        dtype=np.dtype(np.int64),
        ndim=1,
    )
    raw_basis = _validate_exact_array_metadata(
        stage1_low_frequency_basis,
        label="Stage-1 low-frequency basis",
        dtype=np.dtype(np.float64),
        ndim=2,
    )
    raw_ranking = _validate_exact_array_metadata(
        complete_ranking,
        label="complete Stage-1-guided ranking",
        dtype=np.dtype(np.int64),
        ndim=1,
    )
    raw_training = _validate_exact_array_metadata(
        training_model_input_z,
        label="training model input",
        dtype=np.dtype(np.float64),
        ndim=2,
    )
    raw_mask = _validate_exact_array_metadata(
        training_observation_mask,
        label="training real-observation mask",
        dtype=np.dtype(np.bool_),
        ndim=2,
    )
    raw_center = _validate_exact_array_metadata(
        training_center_transformed,
        label="training transformed center",
        dtype=np.dtype(np.float64),
        ndim=1,
    )
    raw_scale = _validate_exact_array_metadata(
        training_scale_transformed,
        label="training transformed scale",
        dtype=np.dtype(np.float64),
        ndim=1,
    )
    if type(laplacian) is not sp.csr_matrix or laplacian.dtype != np.dtype(np.float64):
        raise ContractError("Laplacian must be an exact float64 scipy CSR matrix")
    n_nodes = int(raw_node_ids.shape[0])
    if type(K_op) is not int or not 1 <= K_op < n_nodes:
        raise ContractError("K_op must be a positive plain integer smaller than N")
    if type(deployable_capacity) is not int or not K_op <= deployable_capacity <= n_nodes:
        raise ContractError("deployable capacity must lie between K_op and N")
    if inverse_transform not in {"identity", "expm1"}:
        raise ContractError("inverse transform must be exactly identity or expm1")
    if laplacian_type not in {
        "normalized",
        COLLAPSED_NORMALIZED_LAPLACIAN_TYPE,
        "combinatorial",
    }:
        raise ContractError(
            "Laplacian type must be exactly normalized, collapsed_normalized, or combinatorial"
        )
    expected_shapes = {
        "basis": (n_nodes, K_op),
        "ranking": (n_nodes,),
        "training": (len(raw_training_axis), n_nodes),
        "mask": (len(raw_training_axis), n_nodes),
        "center": (n_nodes,),
        "scale": (n_nodes,),
    }
    actual_shapes = {
        "basis": raw_basis.shape,
        "ranking": raw_ranking.shape,
        "training": raw_training.shape,
        "mask": raw_mask.shape,
        "center": raw_center.shape,
        "scale": raw_scale.shape,
    }
    if actual_shapes != expected_shapes:
        raise ContractError("graph-signal context arrays have inconsistent shapes")
    context_bytes = sum(
        value.nbytes
        for value in (
            raw_node_ids,
            raw_training_axis,
            raw_validation_axis,
            raw_basis,
            raw_ranking,
            raw_training,
            raw_mask,
            raw_center,
            raw_scale,
        )
    )
    context_bytes += laplacian.data.nbytes + laplacian.indices.nbytes + laplacian.indptr.nbytes
    if context_bytes > MAX_CONTEXT_BYTES:
        raise ContractError("graph-signal context exceeds the fixed memory limit")

    identities = _validate_identities(identity_payload)
    node_axis = _readonly_int_axis(
        raw_node_ids,
        label="node ids",
        require_unique=True,
        require_increasing=False,
    )
    train_axis = _readonly_int_axis(
        raw_training_axis,
        label="training time axis",
        require_unique=True,
        require_increasing=True,
    )
    validation_axis = _readonly_int_axis(
        raw_validation_axis,
        label="validation time axis",
        require_unique=True,
        require_increasing=True,
    )
    if int(train_axis[-1]) >= int(validation_axis[0]):
        raise ContractError("validation time axis must begin strictly after the training time axis")
    validation_gap = int(validation_axis[0]) - int(train_axis[-1])
    basis = _readonly_float_array(raw_basis, label="Stage-1 low-frequency basis", ndim=2)
    basis_identity_sha256 = array_sha256(basis, domain="stage2_graph_signal_low_frequency_basis_v1")
    gram_error = float(np.linalg.norm(basis.T @ basis - np.eye(K_op), ord=np.inf))
    if gram_error > STAGE1_BASIS_ORTHOGONALITY_MAX:
        raise ContractError("Stage-1 low-frequency basis fails the frozen orthogonality gate")
    operator, smallest_operator_eigenvalue, normalized_component_count = _validate_sparse_laplacian(
        laplacian,
        n_nodes=n_nodes,
        laplacian_type=laplacian_type,
    )
    laplacian_identity_sha256 = sparse_csr_sha256(
        operator, domain="stage2_graph_signal_laplacian_csr_v1"
    )
    operator_norm = float(np.max(np.asarray(abs(operator).sum(axis=1)).reshape(-1)))
    operated_basis = operator @ basis
    basis_eigenvalues = np.sum(basis * operated_basis, axis=0)
    eigen_residuals = operated_basis - basis * basis_eigenvalues[None, :]
    eigen_residual_norms = np.linalg.norm(eigen_residuals, axis=0)
    eigen_denominators = operator_norm + np.abs(basis_eigenvalues)
    eigen_relative_residuals = eigen_residual_norms / np.maximum(
        eigen_denominators,
        np.finfo(np.float64).tiny,
    )
    maximum_eigen_residual = float(np.max(eigen_relative_residuals))
    if maximum_eigen_residual > STAGE1_EIGENPAIR_RELATIVE_RESIDUAL_MAX:
        raise ContractError("Stage-1 basis does not satisfy the frozen Laplacian eigenpair gate")
    eigenvalue_scale = max(1.0, operator_norm)
    if np.any(
        basis_eigenvalues[1:]
        < basis_eigenvalues[:-1] - STAGE1_EIGENVALUE_ORDER_RELATIVE_TOLERANCE * eigenvalue_scale
    ):
        raise ContractError("Stage-1 low-frequency basis is not ordered by eigenvalue")
    if float(np.min(basis_eigenvalues)) < -LAPLACIAN_SIGN_TOLERANCE_RELATIVE * eigenvalue_scale:
        raise ContractError("Stage-1 low-frequency basis contains a negative eigenvalue")
    (
        complement_minimum,
        cutoff_gap,
        low_frequency_mismatch,
        low_frequency_audit_method,
    ) = _audit_low_frequency_prefix(
        operator,
        basis,
        basis_eigenvalues,
        operator_norm=operator_norm,
        spectral_boundary_evidence=stage1_spectral_boundary_evidence,
        laplacian_sha256=laplacian_identity_sha256,
        basis_sha256=basis_identity_sha256,
    )
    ranking = _readonly_ranking(raw_ranking)
    training = _readonly_float_array(raw_training, label="training model input", ndim=2)
    mask = _readonly_bool_array(raw_mask, label="training real-observation mask")
    center = _readonly_float_array(raw_center, label="training transformed center", ndim=1)
    scale = _readonly_float_array(raw_scale, label="training transformed scale", ndim=1)
    if np.any(scale <= 0):
        raise ContractError("training transformed scales must be strictly positive")
    folds = _validate_folds(training_tuning_folds, training_rows=len(train_axis))
    grid = _validate_lambda_grid(lambda_grid)
    budget_design = formal_budget_design(
        ranking,
        K_op=K_op,
        deployable_capacity=deployable_capacity,
    )
    allowed = tuple(int(item["k"]) for item in budget_design["available_union_points"])
    if not allowed:
        raise ContractError("common retention design contains no available sensor budget")
    fold_records = [
        {
            "fold_id": fold.fold_id,
            "row_count": len(fold.row_indices),
            "row_indices_sha256": array_sha256(
                fold.row_indices,
                domain="stage2_graph_signal_training_tuning_fold_rows_v1",
            ),
        }
        for fold in folds
    ]
    manifest_basis = {
        "schema": CONTEXT_SCHEMA,
        "contract": CONTRACT,
        "authenticated": False,
        "submission_eligible": False,
        "partition_scope": PARTITION_SCOPE,
        "precision": PRECISION,
        "stage1_role": STAGE1_ROLE,
        "prediction_semantics": PREDICTION_SEMANTICS,
        "K_op": K_op,
        "N": n_nodes,
        "deployable_capacity": deployable_capacity,
        "inverse_transform": inverse_transform,
        "identity_payload_sha256": canonical_sha256(identities),
        "node_ids_sha256": array_sha256(node_axis, domain="stage2_graph_signal_node_ids_v1"),
        "training_time_axis_sha256": array_sha256(
            train_axis, domain="stage2_graph_signal_training_time_axis_v1"
        ),
        "validation_time_axis_sha256": array_sha256(
            validation_axis, domain="stage2_graph_signal_validation_time_axis_v1"
        ),
        "training_to_validation_time_gap": validation_gap,
        "stage1_low_frequency_basis_sha256": basis_identity_sha256,
        "stage1_basis_orthogonality_error": gram_error,
        "stage1_basis_eigenvalues": [float(value) for value in basis_eigenvalues],
        "stage1_basis_maximum_eigenpair_relative_residual": maximum_eigen_residual,
        "stage1_cutoff_complement_minimum_eigenvalue": complement_minimum,
        "stage1_cutoff_eigenspace_gap": cutoff_gap,
        "stage1_low_frequency_audit_mismatch": low_frequency_mismatch,
        "stage1_low_frequency_prefix_audit_method": low_frequency_audit_method,
        "laplacian_sha256": laplacian_identity_sha256,
        "laplacian_type": laplacian_type,
        "laplacian_smallest_audited_eigenvalue": smallest_operator_eigenvalue,
        "normalized_laplacian_component_count": normalized_component_count,
        "complete_ranking_sha256": array_sha256(
            ranking, domain="stage2_graph_signal_complete_ranking_v1"
        ),
        "training_model_input_sha256": array_sha256(
            training, domain="stage2_graph_signal_training_model_input_v1"
        ),
        "training_observation_mask_sha256": array_sha256(
            mask, domain="stage2_graph_signal_training_observation_mask_v1"
        ),
        "training_center_sha256": array_sha256(
            center, domain="stage2_graph_signal_training_center_v1"
        ),
        "training_scale_sha256": array_sha256(
            scale, domain="stage2_graph_signal_training_scale_v1"
        ),
        "training_tuning_folds": fold_records,
        "lambda_grid": list(grid),
        "lambda_selection_objective": TIKHONOV_SELECTION_OBJECTIVE,
        "budget_design_identity_sha256": budget_design["budget_design_identity_sha256"],
        "strict_prefix_rcond_min": STRICT_PREFIX_RCOND_MIN,
        "tikhonov_ridge": TIKHONOV_RIDGE,
        "estimated_context_bytes": context_bytes,
    }
    manifest = {
        **manifest_basis,
        "context_identity_sha256": canonical_sha256(manifest_basis),
    }
    return GraphSignalContext(
        identity_payload_bytes=canonical_json_bytes(identities),
        K_op=K_op,
        deployable_capacity=deployable_capacity,
        inverse_transform=inverse_transform,
        node_ids=node_axis,
        training_time_axis=train_axis,
        validation_time_axis=validation_axis,
        stage1_low_frequency_basis=basis,
        laplacian=operator,
        laplacian_type=laplacian_type,
        complete_ranking=ranking,
        training_model_input_z=training,
        training_observation_mask=mask,
        training_center_transformed=center,
        training_scale_transformed=scale,
        training_tuning_folds=folds,
        lambda_grid=grid,
        allowed_budget_ks=allowed,
        budget_design_bytes=canonical_json_bytes(budget_design),
        manifest_bytes=canonical_json_bytes(manifest),
        _construction_token=_CONTEXT_TOKEN,
    )


def verify_context(context: GraphSignalContext) -> None:
    """Recheck a context's snapshots and identities before a numerical run."""

    if type(context) is not GraphSignalContext or context._construction_token is not _CONTEXT_TOKEN:
        raise ContractError("context must be created by build_context")
    manifest = context.manifest
    if manifest.get("schema") != CONTEXT_SCHEMA or manifest.get("contract") != CONTRACT:
        raise ContractError("graph-signal context schema or contract is invalid")
    if (
        manifest.get("authenticated") is not False
        or manifest.get("submission_eligible") is not False
    ):
        raise ContractError("the in-memory core cannot authenticate or release a context")
    checks = {
        "identity_payload_sha256": canonical_sha256(
            load_canonical_json_bytes(context.identity_payload_bytes)
        ),
        "node_ids_sha256": array_sha256(context.node_ids, domain="stage2_graph_signal_node_ids_v1"),
        "training_time_axis_sha256": array_sha256(
            context.training_time_axis,
            domain="stage2_graph_signal_training_time_axis_v1",
        ),
        "validation_time_axis_sha256": array_sha256(
            context.validation_time_axis,
            domain="stage2_graph_signal_validation_time_axis_v1",
        ),
        "stage1_low_frequency_basis_sha256": array_sha256(
            context.stage1_low_frequency_basis,
            domain="stage2_graph_signal_low_frequency_basis_v1",
        ),
        "laplacian_sha256": sparse_csr_sha256(
            context.laplacian,
            domain="stage2_graph_signal_laplacian_csr_v1",
        ),
        "complete_ranking_sha256": array_sha256(
            context.complete_ranking,
            domain="stage2_graph_signal_complete_ranking_v1",
        ),
        "training_model_input_sha256": array_sha256(
            context.training_model_input_z,
            domain="stage2_graph_signal_training_model_input_v1",
        ),
        "training_observation_mask_sha256": array_sha256(
            context.training_observation_mask,
            domain="stage2_graph_signal_training_observation_mask_v1",
        ),
        "training_center_sha256": array_sha256(
            context.training_center_transformed,
            domain="stage2_graph_signal_training_center_v1",
        ),
        "training_scale_sha256": array_sha256(
            context.training_scale_transformed,
            domain="stage2_graph_signal_training_scale_v1",
        ),
    }
    for field, observed in checks.items():
        if manifest.get(field) != observed:
            raise ContractError(f"graph-signal context identity differs for {field}")
    expected_folds = [
        {
            "fold_id": fold.fold_id,
            "row_count": len(fold.row_indices),
            "row_indices_sha256": array_sha256(
                fold.row_indices,
                domain="stage2_graph_signal_training_tuning_fold_rows_v1",
            ),
        }
        for fold in context.training_tuning_folds
    ]
    if manifest.get("training_tuning_folds") != expected_folds:
        raise ContractError("graph-signal training tuning fold identity differs")
    budget_design = context.budget_design
    if manifest.get("budget_design_identity_sha256") != budget_design.get(
        "budget_design_identity_sha256"
    ):
        raise ContractError("graph-signal budget design identity differs")
    context_basis = dict(manifest)
    claimed = context_basis.pop("context_identity_sha256", None)
    if claimed != canonical_sha256(context_basis):
        raise ContractError("graph-signal context identity differs")


def _availability_groups(mask: np.ndarray) -> tuple[tuple[np.ndarray, np.ndarray], ...]:
    packed = np.packbits(mask, axis=1, bitorder="little")
    _, first, inverse = np.unique(packed, axis=0, return_index=True, return_inverse=True)
    if len(first) > MAX_UNIQUE_AVAILABILITY_PATTERNS:
        raise ContractError("availability-pattern count exceeds the fixed in-memory limit")
    return tuple(
        (
            np.flatnonzero(inverse == pattern_index),
            np.flatnonzero(mask[int(representative)]),
        )
        for pattern_index, representative in enumerate(first)
    )


def _inverse_to_original(
    context: GraphSignalContext, prediction_centered_transformed: np.ndarray
) -> np.ndarray:
    transformed = prediction_centered_transformed + context.training_center_transformed[None, :]
    if context.inverse_transform == "identity":
        result = transformed
    else:
        with np.errstate(over="raise", invalid="raise"):
            try:
                result = np.expm1(transformed)
            except FloatingPointError as exc:
                raise NumericalGateError("expm1 inverse transform overflowed") from exc
    result = np.asarray(result, dtype=np.float64, order="C")
    if not np.all(np.isfinite(result)):
        raise NumericalGateError("original-unit prediction contains a non-finite value")
    return result


def _strict_graph_bandlimited_z(
    context: GraphSignalContext,
    selected_z: np.ndarray,
    selected_mask: np.ndarray,
) -> tuple[np.ndarray | None, dict[str, Any]]:
    prefix = context.complete_ranking[: selected_z.shape[1]]
    basis = context.stage1_low_frequency_basis
    groups = _availability_groups(selected_mask)
    pattern_records: list[dict[str, Any]] = []
    prepared: list[tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, float]] = []
    reasons: set[str] = set()
    minimum_rcond = math.inf
    for rows, local_available in groups:
        available = prefix[local_available]
        if len(available) < context.K_op:
            reasons.add("available_sensor_count_below_K_op")
            pattern_records.append(
                {
                    "observation_count": len(rows),
                    "available_sensor_count": len(available),
                    "status": "unavailable",
                    "reason": "available_sensor_count_below_K_op",
                    "sampled_basis_rcond": None,
                }
            )
            continue
        sampled = basis[available, :]
        singular_values = np.linalg.svd(sampled, compute_uv=False)
        rcond = float(singular_values[-1] / singular_values[0])
        minimum_rcond = min(minimum_rcond, rcond)
        if not math.isfinite(rcond) or rcond < STRICT_PREFIX_RCOND_MIN:
            reasons.add("sampled_basis_fails_full_rank_condition_gate")
            pattern_records.append(
                {
                    "observation_count": len(rows),
                    "available_sensor_count": len(available),
                    "status": "unavailable",
                    "reason": "sampled_basis_fails_full_rank_condition_gate",
                    "sampled_basis_rcond": rcond,
                }
            )
            continue
        q_factor, r_factor = np.linalg.qr(sampled, mode="reduced")
        prepared.append((rows, local_available, q_factor, r_factor, rcond))
        pattern_records.append(
            {
                "observation_count": len(rows),
                "available_sensor_count": len(available),
                "status": "available",
                "reason": None,
                "sampled_basis_rcond": rcond,
            }
        )
    if reasons:
        diagnostics = {
            "decoder_id": STRICT_DECODER_ID,
            "decoder_role": STRICT_DECODER_ROLE,
            "status": "unavailable",
            "unavailable_reasons": sorted(reasons),
            "availability_pattern_count": len(groups),
            "minimum_sampled_basis_rcond": None if math.isinf(minimum_rcond) else minimum_rcond,
            "patterns": pattern_records,
            "pseudoinverse_used": False,
        }
        return None, diagnostics

    prediction = np.empty((selected_z.shape[0], len(context.node_ids)), dtype=np.float64)
    maximum_error = 0.0
    for rows, local_available, q_factor, r_factor, _ in prepared:
        available = prefix[local_available]
        sampled = basis[available, :]
        observed = selected_z[np.ix_(rows, local_available)].T
        observed *= context.training_scale_transformed[available, None]
        coefficients = np.linalg.solve(r_factor, q_factor.T @ observed)
        fitted = sampled @ coefficients
        gradient = sampled.T @ (fitted - observed)
        sampled_norm = float(np.linalg.norm(sampled, ord=2))
        coefficient_norm = np.max(np.abs(coefficients), axis=0)
        observed_norm = np.max(np.abs(observed), axis=0)
        denominator = sampled_norm * sampled_norm * coefficient_norm + sampled_norm * observed_norm
        numerator = np.max(np.abs(gradient), axis=0)
        relative = numerator / np.maximum(denominator, np.finfo(np.float64).tiny)
        maximum_error = max(maximum_error, float(np.max(relative, initial=0.0)))
        prediction[rows, :] = (basis @ coefficients).T
    if maximum_error > STRICT_NORMAL_EQUATION_RELATIVE_RESIDUAL_MAX:
        raise NumericalGateError("strict graph-bandlimited QR solve fails its residual gate")
    diagnostics = {
        "decoder_id": STRICT_DECODER_ID,
        "decoder_role": STRICT_DECODER_ROLE,
        "status": "available",
        "unavailable_reasons": [],
        "availability_pattern_count": len(groups),
        "minimum_sampled_basis_rcond": minimum_rcond,
        "maximum_normal_equation_relative_residual": maximum_error,
        "patterns": pattern_records,
        "linear_solver": "reduced_qr_then_triangular_solve",
        "pseudoinverse_used": False,
    }
    return prediction, diagnostics


def _tikhonov_availability_groups(
    mask: np.ndarray,
) -> Iterator[tuple[np.ndarray, np.ndarray]]:
    """Yield the original sorted patterns without retaining all group indices.

    The EPA L2 training input actually exceeds 4096 unique patterns. Pattern
    identity, representative choice and row order remain the original NumPy
    ordering. Only the Tikhonov path uses this linear-size grouping index;
    one pattern's available positions and one LU factor are live at a time.
    """
    packed = np.packbits(mask, axis=1, bitorder="little")
    unique, first, inverse = np.unique(
        packed, axis=0, return_index=True, return_inverse=True
    )
    del unique, packed
    order = np.argsort(inverse, kind="stable")
    offsets = np.empty(len(first) + 1, dtype=np.intp)
    offsets[0] = 0
    np.cumsum(np.bincount(inverse, minlength=len(first)), out=offsets[1:])
    del inverse
    for pattern_index, representative in enumerate(first):
        yield (
            order[offsets[pattern_index] : offsets[pattern_index + 1]],
            np.flatnonzero(mask[int(representative)]),
        )


def _tikhonov_z(
    context: GraphSignalContext,
    selected_z: np.ndarray,
    selected_mask: np.ndarray,
    *,
    lam: float,
) -> tuple[np.ndarray, dict[str, Any]]:
    n_rows, k = selected_z.shape
    n_nodes = len(context.node_ids)
    prefix = context.complete_ranking[:k]
    prediction = np.zeros((n_rows, n_nodes), dtype=np.float64)
    maximum_error = 0.0
    empty_count = 0
    pattern_count = 0
    for rows, local_available in _tikhonov_availability_groups(selected_mask):
        pattern_count += 1
        if len(local_available) == 0:
            empty_count += len(rows)
            continue
        available = prefix[local_available]
        diagonal = np.full(n_nodes, TIKHONOV_RIDGE, dtype=np.float64)
        diagonal[available] += 1.0
        operator = (lam * context.laplacian).tocsc() + sp.diags(diagonal, format="csc")
        try:
            factor = spla.splu(operator, permc_spec="COLAMD", diag_pivot_thresh=1.0)
        except RuntimeError as exc:
            raise NumericalGateError("Tikhonov factorization failed") from exc
        operator_norm = float(np.max(np.asarray(abs(operator).sum(axis=1)).reshape(-1)))
        for start in range(0, len(rows), SOLVE_CHUNK_SIZE):
            chunk_rows = rows[start : start + SOLVE_CHUNK_SIZE]
            rhs = np.zeros((n_nodes, len(chunk_rows)), dtype=np.float64)
            observed = selected_z[np.ix_(chunk_rows, local_available)].T
            rhs[available, :] = observed * context.training_scale_transformed[available, None]
            solution = factor.solve(rhs)
            residual = operator @ solution - rhs
            numerator = np.max(np.abs(residual), axis=0)
            solution_norm = np.max(np.abs(solution), axis=0)
            rhs_norm = np.max(np.abs(rhs), axis=0)
            denominator = operator_norm * solution_norm + rhs_norm
            relative = numerator / np.maximum(denominator, np.finfo(np.float64).tiny)
            maximum_error = max(maximum_error, float(np.max(relative, initial=0.0)))
            prediction[chunk_rows, :] = solution.T
    if maximum_error > TIKHONOV_SOLVE_BACKWARD_ERROR_MAX:
        raise NumericalGateError("Tikhonov solve fails its backward-error gate")
    diagnostics = {
        "decoder_id": TIKHONOV_DECODER_ID,
        "decoder_role": TIKHONOV_DECODER_ROLE,
        "lambda": lam,
        "ridge": TIKHONOV_RIDGE,
        "availability_pattern_count": pattern_count,
        "empty_availability_observation_count": empty_count,
        "maximum_solve_backward_error": maximum_error,
        "linear_solver": "sparse_lu_colamd_no_pseudoinverse",
        "pseudoinverse_used": False,
    }
    return prediction, diagnostics


def _select_tikhonov_lambda(
    context: GraphSignalContext, *, k: int
) -> tuple[float, list[dict[str, Any]]]:
    prefix = context.complete_ranking[:k]
    unretained = np.ones(len(context.node_ids), dtype=np.bool_)
    unretained[prefix] = False
    curve: list[dict[str, Any]] = []
    for lam in context.lambda_grid:
        total_squared_error = 0.0
        total_count = 0
        fold_records: list[dict[str, Any]] = []
        for fold in context.training_tuning_folds:
            rows = fold.row_indices
            selected = context.training_model_input_z[np.ix_(rows, prefix)]
            selected_mask = context.training_observation_mask[np.ix_(rows, prefix)]
            prediction, solve_diagnostics = _tikhonov_z(
                context,
                selected,
                selected_mask,
                lam=lam,
            )
            score_mask = context.training_observation_mask[rows, :] & unretained[None, :]
            count = int(np.sum(score_mask, dtype=np.int64))
            if count == 0:
                raise ContractError(
                    f"training tuning fold {fold.fold_id!r} has no real unretained target"
                )
            training_centered = (
                context.training_model_input_z[rows, :]
                * context.training_scale_transformed[None, :]
            )
            residual = prediction[score_mask] - training_centered[score_mask]
            squared_error = float(np.dot(residual, residual))
            total_squared_error += squared_error
            total_count += count
            fold_records.append(
                {
                    "fold_id": fold.fold_id,
                    "scored_observation_count": count,
                    "sum_squared_error_centered_transformed": squared_error,
                    "mean_squared_error_centered_transformed": squared_error / count,
                    "maximum_solve_backward_error": solve_diagnostics[
                        "maximum_solve_backward_error"
                    ],
                }
            )
        pooled_mse = total_squared_error / total_count
        curve.append(
            {
                "lambda": lam,
                "pooled_scored_observation_count": total_count,
                "pooled_sum_squared_error_centered_transformed": total_squared_error,
                "pooled_mean_squared_error_centered_transformed": pooled_mse,
                "folds": fold_records,
            }
        )
    chosen = min(
        curve,
        key=lambda row: (
            row["pooled_mean_squared_error_centered_transformed"],
            row["lambda"],
        ),
    )
    return float(chosen["lambda"]), curve


def _known_dense_buffer_admission_estimate_bytes(
    context: GraphSignalContext,
    budget: ValidationBudgetInput,
) -> int:
    """Estimate known incremental dense buffers; this is not a peak-memory bound."""

    validation_rows = len(context.validation_time_axis)
    node_count = len(context.node_ids)
    k = budget.k
    largest_tuning_fold = max(len(fold.row_indices) for fold in context.training_tuning_folds)
    validation_chunk = min(SOLVE_CHUNK_SIZE, validation_rows)
    tuning_chunk = min(SOLVE_CHUNK_SIZE, largest_tuning_fold)

    # During result construction, centered and original-unit predictions can
    # coexist with the immutable copies held by the returned record.
    validation_prediction_buffers = 6 * validation_rows * node_count * 8
    validation_selected_buffers = 2 * validation_rows * k * 8 + 2 * validation_rows * k
    validation_solve_buffers = 3 * node_count * validation_chunk * 8
    strict_factor_buffers = (3 * k * context.K_op + context.K_op * validation_chunk) * 8
    validation_estimate = (
        validation_prediction_buffers
        + validation_selected_buffers
        + validation_solve_buffers
        + strict_factor_buffers
    )

    tuning_prediction_buffer = largest_tuning_fold * node_count * 8
    tuning_selected_buffers = largest_tuning_fold * k * 9
    tuning_solve_buffers = 3 * node_count * tuning_chunk * 8
    tuning_estimate = tuning_prediction_buffer + tuning_selected_buffers + tuning_solve_buffers
    return int(max(validation_estimate, tuning_estimate))


def run_budget(
    context: GraphSignalContext,
    budget: ValidationBudgetInput,
) -> GraphSignalBudgetResult:
    """Run both graph-signal baselines for one common retention-grid budget."""

    verify_context(context)
    if type(budget) is not ValidationBudgetInput:
        raise ContractError("budget must be a ValidationBudgetInput record")
    if budget.k not in context.allowed_budget_ks:
        raise ContractError("budget k is not an available point in the common retention design")
    if budget.selected_model_input_z.shape[0] != len(context.validation_time_axis):
        raise ContractError("validation budget row count differs from the frozen time axis")
    expected_prefix = context.complete_ranking[: budget.k]
    if not np.array_equal(budget.selected_node_indices, expected_prefix):
        raise ContractError("selected node indices differ from the frozen ranking prefix")
    selected_z = _readonly_float_array(
        budget.selected_model_input_z,
        label="selected validation model input",
        ndim=2,
    )
    selected_mask = _readonly_bool_array(
        budget.selected_observation_mask,
        label="selected validation real-observation mask",
    )
    if selected_z.shape != selected_mask.shape or selected_z.shape[1] != budget.k:
        raise ContractError("selected validation arrays changed after budget construction")
    dense_buffer_estimate = _known_dense_buffer_admission_estimate_bytes(context, budget)
    if dense_buffer_estimate > MAX_KNOWN_DENSE_WORKING_SET_BYTES:
        raise ContractError(
            "known dense-buffer admission estimate exceeds the configured allowance"
        )

    chosen_lambda, selection_curve = _select_tikhonov_lambda(context, k=budget.k)
    tikhonov_z, tikhonov_diagnostics = _tikhonov_z(
        context,
        selected_z,
        selected_mask,
        lam=chosen_lambda,
    )
    strict_z, strict_diagnostics = _strict_graph_bandlimited_z(
        context,
        selected_z,
        selected_mask,
    )
    tikhonov_original = _inverse_to_original(context, tikhonov_z)
    strict_original = None if strict_z is None else _inverse_to_original(context, strict_z)
    diagnostics = {
        "schema": "stage2_train_only_graph_signal_budget_diagnostics_v1",
        "k": budget.k,
        "chosen_tikhonov_lambda": chosen_lambda,
        "tikhonov_selection_partition": "training_only",
        "tikhonov_selection_objective": TIKHONOV_SELECTION_OBJECTIVE,
        "tikhonov_selection_curve": selection_curve,
        "tikhonov": tikhonov_diagnostics,
        "strict_graph_bandlimited": strict_diagnostics,
        "selected_node_order": "exact_frozen_ranking_prefix",
        "resource_admission": {
            "known_dense_buffer_estimate_bytes": dense_buffer_estimate,
            "configured_estimate_allowance_bytes": MAX_KNOWN_DENSE_WORKING_SET_BYTES,
            "estimate_scope": "known_incremental_dense_buffers_only",
            "peak_memory_bound": False,
            "formal_driver_process_memory_limit_required": True,
        },
        "retained_truth_substitution_performed": False,
        "service_metric_evaluation_performed": False,
    }
    manifest_basis = {
        "schema": RESULT_SCHEMA,
        "contract": CONTRACT,
        "authenticated": False,
        "submission_eligible": False,
        "context_identity_sha256": context.context_identity_sha256,
        "k": budget.k,
        "decoder_run_coordinate": 0,
        "decoder_stochasticity": DECODER_STOCHASTICITY,
        "prediction_semantics": PREDICTION_SEMANTICS,
        "selected_node_order": "exact_frozen_ranking_prefix",
        "selected_model_input_sha256": array_sha256(
            selected_z,
            domain="stage2_graph_signal_selected_validation_model_input_v1",
        ),
        "selected_observation_mask_sha256": array_sha256(
            selected_mask,
            domain="stage2_graph_signal_selected_validation_observation_mask_v1",
        ),
        "tikhonov_prediction_original_sha256": array_sha256(
            tikhonov_original,
            domain="stage2_graph_signal_tikhonov_prediction_original_v1",
        ),
        "strict_graph_bandlimited_status": strict_diagnostics["status"],
        "strict_prediction_original_sha256": (
            None
            if strict_original is None
            else array_sha256(
                strict_original,
                domain="stage2_graph_signal_strict_prediction_original_v1",
            )
        ),
        "diagnostics_sha256": hashlib.sha256(canonical_json_bytes(diagnostics)).hexdigest(),
    }
    manifest = {
        **manifest_basis,
        "result_identity_sha256": canonical_sha256(manifest_basis),
    }
    return GraphSignalBudgetResult(
        k=budget.k,
        tikhonov_prediction_original=tikhonov_original,
        strict_prediction_original=strict_original,
        diagnostics_bytes=canonical_json_bytes(diagnostics),
        manifest_bytes=canonical_json_bytes(manifest),
    )


def verify_budget_result(result: GraphSignalBudgetResult) -> None:
    """Verify immutable result records without rerunning the numerical solver."""

    if type(result) is not GraphSignalBudgetResult:
        raise ContractError("result must be a GraphSignalBudgetResult record")
    manifest = result.manifest
    diagnostics = result.diagnostics
    if manifest.get("schema") != RESULT_SCHEMA or manifest.get("contract") != CONTRACT:
        raise ContractError("graph-signal result schema or contract is invalid")
    if (
        manifest.get("authenticated") is not False
        or manifest.get("submission_eligible") is not False
    ):
        raise ContractError("the in-memory core cannot authenticate or release a result")
    if manifest.get("k") != result.k or diagnostics.get("k") != result.k:
        raise ContractError("graph-signal result budget identity is inconsistent")
    expected_tikhonov = array_sha256(
        result.tikhonov_prediction_original,
        domain="stage2_graph_signal_tikhonov_prediction_original_v1",
    )
    if manifest.get("tikhonov_prediction_original_sha256") != expected_tikhonov:
        raise ContractError("Tikhonov prediction identity differs")
    if result.strict_prediction_original is None:
        expected_status, expected_strict = "unavailable", None
    else:
        expected_status = "available"
        expected_strict = array_sha256(
            result.strict_prediction_original,
            domain="stage2_graph_signal_strict_prediction_original_v1",
        )
    if manifest.get("strict_graph_bandlimited_status") != expected_status:
        raise ContractError("strict graph-bandlimited status differs")
    if manifest.get("strict_prediction_original_sha256") != expected_strict:
        raise ContractError("strict graph-bandlimited prediction identity differs")
    if manifest.get("diagnostics_sha256") != hashlib.sha256(result.diagnostics_bytes).hexdigest():
        raise ContractError("graph-signal diagnostics identity differs")
    basis = dict(manifest)
    claimed = basis.pop("result_identity_sha256", None)
    if claimed != canonical_sha256(basis):
        raise ContractError("graph-signal result identity differs")


def default_local_status() -> dict[str, Any]:
    basis = {
        "schema": "stage2_train_only_graph_signal_local_status_v1",
        "contract": CONTRACT,
        "phase": "pure_in_memory_nonexecuting_core",
        "authenticated": False,
        "submission_eligible": False,
        "scientific_result_created": False,
        "file_read": False,
        "file_write": False,
        "network_access": False,
        "process_launch": False,
        "strict_decoder_id": STRICT_DECODER_ID,
        "tikhonov_decoder_id": TIKHONOV_DECODER_ID,
    }
    return {**basis, "status_identity_sha256": canonical_sha256(basis)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    print(canonical_json_bytes(default_local_status()).decode("utf-8"), end="")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

