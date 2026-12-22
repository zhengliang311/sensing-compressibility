"""Pure, validation-visible contract for the formal Stage 2 sample-LMMSE baseline.

The module has no file-writing, network, process-launch, or scientific-job entry
point.  Its callable numerical core fits one deterministic shrinkage-covariance
linear predictor from already frozen training inputs and predicts every physical
node from the actually available retained sensors at each validation observation.

Full validation targets are deliberately absent from the API.  A caller must
slice the validation model input and real-observation mask to each frozen
Stage-1-guided prefix before constructing a work order.  Retained-sensor truth
substitution and metric evaluation belong to the downstream service/bundle
layer, not to this decoder.

Every executable entry point additionally requires immutable input-binding
receipt bytes, an independently frozen expected receipt identity, and a verifier
callable already loaded from an independently pinned implementation.  This
in-memory module defines and enforces that fail-closed ABI; stable file reads and
source-hash loading remain the responsibility of a later execution driver.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Literal

import numpy as np

CONTRACT = "stage2_train_only_sample_lmmse_validation_v1"
WORK_ORDER_SCHEMA = "stage2_train_only_sample_lmmse_work_order_v1"
RESULT_SCHEMA = "stage2_train_only_sample_lmmse_result_v1"
VISIBLE_IDENTITY_SCHEMA = "stage2_train_only_sample_lmmse_visible_identities_v1"
INPUT_BINDING_RECEIPT_SCHEMA = "stage2_sample_lmmse_input_binding_receipt_v1"
INPUT_BINDING_RECEIPT_DOMAIN = "stage2_sample_lmmse_input_binding_receipt_identity_v1"
INPUT_BINDING_VERIFIER_ABI = "stage2_sample_lmmse_input_binding_verifier_abi_v1"
INPUT_BINDING_VERIFIER_RECEIPT_SCHEMA = "stage2_sample_lmmse_input_binding_verifier_receipt_v1"
BUDGET_SLICE_RECEIPT_SCHEMA = "stage2_sample_lmmse_budget_slice_receipt_v1"
BUDGET_SLICE_RECEIPT_DOMAIN = "stage2_sample_lmmse_budget_slice_receipt_identity_v1"

DECODER_ID = "train_only_sample_lmmse"
DECODER_STOCHASTICITY = "deterministic_single_run"
MODEL_RUN_COORDINATES = (0,)
STAGE1_ROLE = "placement_and_budget_only"
PREDICTION_SEMANTICS = "decoder_prediction_before_observed_retained_truth_substitution"
PARTITION_SCOPE = "training_and_validation_visible_only"
SHRINKAGE_POLICY = "analytic_ledoit_wolf_spherical_tau_normalized_v1"
PRECISION = "float64"

DEFAULT_Q_GRID = (0.02, 0.05, 0.10, 0.15, 0.20, 0.30, 0.50, 0.70)
DEFAULT_K_RATIO_GRID = (0.50, 0.75, 1.00, 1.25, 1.50, 2.00, 3.00, 4.00)
BUDGET_ROUNDING_POLICY = "round_half_up_floor_x_plus_0.5"

COVARIANCE_RCOND_LOWER_BOUND_MIN = 1.0e-10
SOLVE_BACKWARD_ERROR_MAX = 1.0e-10
SOLVE_CONSERVATIVE_FORWARD_ERROR_BOUND_MAX = 1.0e-4
STAGE1_BASIS_ORTHOGONALITY_MAX = 1.0e-10
STAGE1_PREFIX_RCOND_MIN = 1.0e-12
MAX_ESTIMATED_PEAK_BYTES = 8 * 1024**3
MAX_UNIQUE_AVAILABILITY_PATTERNS_PER_BUDGET = 4096
MAX_UNIQUE_AVAILABILITY_PATTERNS_TOTAL = 65536

InputBindingVerifier = Callable[
    [Mapping[str, Any], str, str],
    Mapping[str, Any],
]

_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}\Z")
_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")
_FORBIDDEN_WORK_ORDER_TOKENS = frozenset(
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


class ContractError(ValueError):
    """The proposed sample-LMMSE work order violates the formal contract."""


class NumericalGateError(RuntimeError):
    """The deterministic estimator cannot pass a frozen numerical safety gate."""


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


def assert_validation_visible_work_order_payload(value: object, *, path: str = "$") -> None:
    """Recursively reject protected partitions and any validation-target carrier."""

    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ContractError(f"non-string work-order key at {path}")
            forbidden = _tokens(key).intersection(_FORBIDDEN_WORK_ORDER_TOKENS)
            if forbidden:
                raise ContractError(
                    f"forbidden work-order field at {path}.{key}: {sorted(forbidden)}"
                )
            assert_validation_visible_work_order_payload(item, path=f"{path}.{key}")
        return
    if type(value) is list:
        for index, item in enumerate(value):
            assert_validation_visible_work_order_payload(item, path=f"{path}[{index}]")
        return
    if type(value) is str:
        forbidden = _tokens(value).intersection(_FORBIDDEN_WORK_ORDER_TOKENS)
        if forbidden:
            raise ContractError(f"forbidden work-order value at {path}: {sorted(forbidden)}")


def _require_sha256(value: object, *, label: str) -> str:
    if type(value) is not str or _SHA256_PATTERN.fullmatch(value) is None:
        raise ContractError(f"{label} must be a lower-case SHA-256 digest")
    return value


def _require_label(value: object, *, label: str) -> str:
    if type(value) is not str or not value.strip():
        raise ContractError(f"{label} must be a non-empty plain string")
    return value.strip()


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


def _array_record(values: np.ndarray, *, domain: str) -> dict[str, Any]:
    return {
        "sha256": array_sha256(values, domain=domain),
        "dtype": values.dtype.str,
        "shape": [int(item) for item in values.shape],
        "byte_count": int(values.nbytes),
    }


def _validate_exact_array_metadata(
    values: object,
    *,
    label: str,
    dtype: np.dtype[Any],
    ndim: Literal[1, 2],
    dtype_error: str,
) -> np.ndarray:
    """Validate raw ndarray metadata without allocating or snapshotting content."""

    if type(values) is not np.ndarray or values.dtype != dtype:
        raise ContractError(f"{label} {dtype_error}")
    if values.ndim != ndim or min(values.shape) <= 0:
        raise ContractError(f"{label} must be a non-empty {ndim}-D array")
    expected_nbytes = math.prod(int(item) for item in values.shape) * dtype.itemsize
    if values.nbytes != expected_nbytes:
        raise ContractError(f"{label} has inconsistent ndarray byte metadata")
    return values


def _readonly_float_array(
    values: object,
    *,
    label: str,
    ndim: Literal[1, 2],
) -> np.ndarray:
    raw = _validate_exact_array_metadata(
        values,
        label=label,
        dtype=np.dtype(np.float64),
        ndim=ndim,
        dtype_error="must use exact float64 precision",
    )
    result = np.array(raw, dtype=np.float64, order="C", copy=True)
    if not np.all(np.isfinite(result)):
        raise ContractError(f"{label} must contain only finite values")
    result.setflags(write=False)
    return result


def _readonly_bool_matrix(values: object, *, label: str) -> np.ndarray:
    raw = _validate_exact_array_metadata(
        values,
        label=label,
        dtype=np.dtype(np.bool_),
        ndim=2,
        dtype_error="must be a plain boolean numpy array",
    )
    result = np.array(raw, dtype=np.bool_, order="C", copy=True)
    result.setflags(write=False)
    return result


def _readonly_int_axis(
    values: object,
    *,
    label: str,
    require_unique: bool,
    require_strictly_increasing: bool,
) -> np.ndarray:
    raw = _validate_exact_array_metadata(
        values,
        label=label,
        dtype=np.dtype(np.int64),
        ndim=1,
        dtype_error="must be a plain exact-int64 numpy array",
    )
    result = np.array(raw, dtype="<i8", order="C", copy=True)
    if require_unique and len(np.unique(result)) != len(result):
        raise ContractError(f"{label} must contain unique coordinates")
    if require_strictly_increasing and any(
        int(left) >= int(right) for left, right in zip(result[:-1], result[1:], strict=True)
    ):
        raise ContractError(f"{label} must be strictly increasing")
    result.setflags(write=False)
    return result


def _readonly_ranking(values: object) -> np.ndarray:
    raw = _validate_exact_array_metadata(
        values,
        label="complete ranking",
        dtype=np.dtype(np.int64),
        ndim=1,
        dtype_error="must be a plain exact-int64 numpy array",
    )
    if len(raw) < 2:
        raise ContractError("complete ranking must contain at least two physical nodes")
    ranking = np.array(raw, dtype="<i8", order="C", copy=True)
    if not np.array_equal(np.sort(ranking), np.arange(len(ranking), dtype=np.int64)):
        raise ContractError("complete ranking must be one permutation of every physical node")
    ranking.setflags(write=False)
    return ranking


@dataclass(frozen=True, slots=True)
class ValidationBudgetInput:
    """Validation-visible inputs already sliced to one frozen ranking prefix."""

    k: int
    selected_model_input_z: np.ndarray
    selected_observation_mask: np.ndarray

    def __post_init__(self) -> None:
        if type(self.k) is not int or self.k <= 0:
            raise ContractError("budget k must be a positive plain integer")
        selected = _validate_exact_array_metadata(
            self.selected_model_input_z,
            label="selected validation model input",
            ndim=2,
            dtype=np.dtype(np.float64),
            dtype_error="must use exact float64 precision",
        )
        mask = _validate_exact_array_metadata(
            self.selected_observation_mask,
            label="selected validation real-observation mask",
            ndim=2,
            dtype=np.dtype(np.bool_),
            dtype_error="must be a plain boolean numpy array",
        )
        if selected.shape != mask.shape or selected.shape[1] != self.k:
            raise ContractError(
                "selected validation arrays must have exact shape [T_validation, k]"
            )


@dataclass(frozen=True, slots=True)
class _NormalizedInputs:
    identities: dict[str, Any]
    K_op: int
    deployable_capacity: int
    inverse_transform: Literal["identity", "expm1"]
    node_ids: np.ndarray
    training_time_axis: np.ndarray
    validation_time_axis: np.ndarray
    stage1_basis: np.ndarray
    complete_ranking: np.ndarray
    training_model_input_z: np.ndarray
    training_observation_mask: np.ndarray
    training_impute_transformed: np.ndarray
    training_center_transformed: np.ndarray
    training_scale_transformed: np.ndarray
    budgets: tuple[ValidationBudgetInput, ...]
    resource_preflight: dict[str, Any]


@dataclass(frozen=True, slots=True)
class FormalWorkOrder:
    """Immutable in-memory work order; construct only through ``build_work_order``."""

    identity_payload_bytes: bytes
    K_op: int
    deployable_capacity: int
    inverse_transform: Literal["identity", "expm1"]
    node_ids: np.ndarray
    training_time_axis: np.ndarray
    validation_time_axis: np.ndarray
    stage1_basis: np.ndarray
    complete_ranking: np.ndarray
    training_model_input_z: np.ndarray
    training_observation_mask: np.ndarray
    training_impute_transformed: np.ndarray
    training_center_transformed: np.ndarray
    training_scale_transformed: np.ndarray
    budgets: tuple[ValidationBudgetInput, ...]
    input_binding_receipt_bytes: bytes
    input_binding_verification_evidence_bytes: bytes
    expected_input_binding_receipt_identity_sha256: str
    expected_input_binding_verifier_identity_sha256: str
    resource_preflight_bytes: bytes
    manifest_bytes: bytes

    def __post_init__(self) -> None:
        byte_records = (
            self.identity_payload_bytes,
            self.input_binding_receipt_bytes,
            self.input_binding_verification_evidence_bytes,
            self.resource_preflight_bytes,
            self.manifest_bytes,
        )
        if any(type(value) is not bytes for value in byte_records):
            raise ContractError("work-order JSON records must be immutable bytes")
        if type(self.budgets) is not tuple or not self.budgets:
            raise ContractError("work-order budgets must be a non-empty tuple")
        _require_sha256(
            self.expected_input_binding_receipt_identity_sha256,
            label="expected input-binding receipt identity",
        )
        _require_sha256(
            self.expected_input_binding_verifier_identity_sha256,
            label="expected input-binding verifier identity",
        )
        load_canonical_json_bytes(self.input_binding_receipt_bytes)
        load_canonical_json_bytes(self.input_binding_verification_evidence_bytes)
        load_canonical_json_bytes(self.resource_preflight_bytes)

    @property
    def manifest(self) -> dict[str, Any]:
        return load_canonical_json_bytes(self.manifest_bytes)

    @property
    def work_order_identity_sha256(self) -> str:
        return self.manifest["work_order_identity_sha256"]

    @property
    def input_binding_receipt(self) -> dict[str, Any]:
        return load_canonical_json_bytes(self.input_binding_receipt_bytes)

    @property
    def input_binding_verification_evidence(self) -> dict[str, Any]:
        return load_canonical_json_bytes(self.input_binding_verification_evidence_bytes)

    @property
    def resource_preflight(self) -> dict[str, Any]:
        return load_canonical_json_bytes(self.resource_preflight_bytes)


@dataclass(frozen=True, slots=True)
class ShrinkageCovarianceFit:
    mean_z: np.ndarray
    covariance: np.ndarray
    shrinkage_alpha: float
    spherical_variance: float
    dimensionless_delta: float
    dimensionless_beta: float
    covariance_rcond_lower_bound: float

    def __post_init__(self) -> None:
        mean = np.array(self.mean_z, dtype=np.float64, order="C", copy=True)
        covariance = np.array(self.covariance, dtype=np.float64, order="C", copy=True)
        mean.setflags(write=False)
        covariance.setflags(write=False)
        object.__setattr__(self, "mean_z", mean)
        object.__setattr__(self, "covariance", covariance)


@dataclass(frozen=True, slots=True)
class BudgetPrediction:
    k: int
    prediction_original: np.ndarray
    diagnostics_bytes: bytes

    def __post_init__(self) -> None:
        if type(self.k) is not int or self.k <= 0:
            raise ContractError("prediction budget k must be a positive plain integer")
        if type(self.prediction_original) is not np.ndarray:
            raise ContractError("original-unit prediction must be a plain numpy array")
        prediction = np.array(self.prediction_original, dtype=np.float64, order="C", copy=True)
        if prediction.ndim != 2 or min(prediction.shape) <= 0:
            raise ContractError("original-unit prediction must be a non-empty 2-D array")
        if not np.all(np.isfinite(prediction)):
            raise ContractError("original-unit prediction must contain only finite values")
        load_canonical_json_bytes(self.diagnostics_bytes)
        prediction.setflags(write=False)
        object.__setattr__(self, "prediction_original", prediction)

    @property
    def diagnostics(self) -> dict[str, Any]:
        return load_canonical_json_bytes(self.diagnostics_bytes)


@dataclass(frozen=True, slots=True)
class FormalValidationResult:
    predictions: tuple[BudgetPrediction, ...]
    manifest_bytes: bytes

    def __post_init__(self) -> None:
        if type(self.predictions) is not tuple or not self.predictions:
            raise ContractError("formal result predictions must be a non-empty tuple")
        if any(type(item) is not BudgetPrediction for item in self.predictions):
            raise ContractError("formal result contains an invalid budget prediction")
        load_canonical_json_bytes(self.manifest_bytes)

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
) -> tuple[tuple[dict[str, Any], ...], tuple[dict[str, Any], ...]]:
    """Independently construct the frozen union of q and n_s/K_op grids."""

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

    for q in DEFAULT_Q_GRID:
        add_request(family="retention_fraction_q", value=q, scale=n_nodes)
    for ratio in DEFAULT_K_RATIO_GRID:
        add_request(family="sensor_count_over_K_op", value=ratio, scale=K_op)

    points = tuple(
        {
            "k": k,
            "realized_q": float(k / n_nodes),
            "realized_n_s_over_K_op": float(k / K_op),
            "prefix_sha256": index_sha256(ranking[:k], domain="ordered_ranking_prefix_v2"),
            "sources": sources_by_k[k],
        }
        for k in sorted(sources_by_k)
    )
    if not points:
        raise ContractError("formal dual grid has no realizable budget")
    return points, tuple(requests)


def _validated_identity_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    if type(payload) is not dict:
        raise ContractError("visible identity payload must be a plain dictionary")
    _require_plain_json_tree(payload)
    assert_validation_visible_work_order_payload(payload)
    if set(payload) != _VISIBLE_IDENTITY_FIELDS:
        raise ContractError("visible identity payload differs from the frozen schema")
    if payload["schema"] != VISIBLE_IDENTITY_SCHEMA:
        raise ContractError("visible identity schema differs from the frozen contract")
    result = dict(payload)
    result["scale_id"] = _require_label(result["scale_id"], label="scale id")
    for key in sorted(_VISIBLE_IDENTITY_FIELDS - {"schema", "scale_id"}):
        result[key] = _require_sha256(result[key], label=key)
    return result


def _validate_stage1_binding(basis: np.ndarray, ranking: np.ndarray, K_op: int) -> None:
    if basis.shape != (len(ranking), K_op):
        raise ContractError("Stage 1 basis must have exact shape [N, K_op]")
    gram_error = float(np.linalg.norm(basis.T @ basis - np.eye(K_op), ord=2))
    if not math.isfinite(gram_error) or gram_error > STAGE1_BASIS_ORTHOGONALITY_MAX:
        raise ContractError("Stage 1 basis fails the frozen orthogonality gate")
    singular_values = np.linalg.svd(basis[ranking[:K_op]], compute_uv=False)
    prefix_rcond = float(singular_values[-1] / singular_values[0])
    if not math.isfinite(prefix_rcond) or prefix_rcond < STAGE1_PREFIX_RCOND_MIN:
        raise ContractError("first K_op ranking rows do not identify the Stage 1 basis")


def _availability_pattern_count(mask: np.ndarray, *, limit: int) -> int:
    """Count mask patterns without allowing the preflight set to grow unbounded."""

    patterns: set[bytes] = set()
    for row in mask:
        patterns.add(np.packbits(row, bitorder="little").tobytes())
        if len(patterns) > limit:
            raise ContractError("a budget exceeds the fixed availability-pattern preflight limit")
    return len(patterns)


def _expected_formal_budget_k(
    *,
    n_nodes: int,
    K_op: int,
    deployable_capacity: int,
) -> tuple[int, ...]:
    realized: set[int] = set()
    for value, scale in (
        *((value, n_nodes) for value in DEFAULT_Q_GRID),
        *((value, K_op) for value in DEFAULT_K_RATIO_GRID),
    ):
        rounded = _round_half_up(Fraction(str(value)) * scale)
        if 1 <= rounded <= deployable_capacity and rounded != n_nodes:
            realized.add(rounded)
    return tuple(sorted(realized))


def _zero_copy_resource_preflight(
    *,
    K_op: int,
    deployable_capacity: int,
    node_ids: object,
    training_time_axis: object,
    validation_time_axis: object,
    stage1_basis: object,
    complete_ranking: object,
    training_model_input_z: object,
    training_observation_mask: object,
    training_impute_transformed: object,
    training_center_transformed: object,
    training_scale_transformed: object,
    budgets: object,
) -> tuple[tuple[ValidationBudgetInput, ...], dict[str, Any]]:
    """Reject unsafe shapes and patterns before any content snapshot is allocated."""

    if type(MAX_ESTIMATED_PEAK_BYTES) is not int or MAX_ESTIMATED_PEAK_BYTES <= 0:
        raise ContractError("fixed dense-memory preflight limit must be a positive integer")
    if (
        type(MAX_UNIQUE_AVAILABILITY_PATTERNS_PER_BUDGET) is not int
        or MAX_UNIQUE_AVAILABILITY_PATTERNS_PER_BUDGET <= 0
        or type(MAX_UNIQUE_AVAILABILITY_PATTERNS_TOTAL) is not int
        or MAX_UNIQUE_AVAILABILITY_PATTERNS_TOTAL <= 0
    ):
        raise ContractError("fixed availability-pattern limits must be positive integers")

    ranking = _validate_exact_array_metadata(
        complete_ranking,
        label="complete ranking",
        dtype=np.dtype(np.int64),
        ndim=1,
        dtype_error="must be a plain exact-int64 numpy array",
    )
    if len(ranking) < 2:
        raise ContractError("complete ranking must contain at least two physical nodes")
    n_nodes = len(ranking)
    if type(K_op) is not int or not 1 <= K_op <= n_nodes:
        raise ContractError("K_op must be a positive plain integer no larger than N")
    if type(deployable_capacity) is not int or not K_op <= deployable_capacity <= n_nodes:
        raise ContractError("deployable capacity must lie between K_op and N")

    nodes = _validate_exact_array_metadata(
        node_ids,
        label="physical-node identifier axis",
        dtype=np.dtype(np.int64),
        ndim=1,
        dtype_error="must be a plain exact-int64 numpy array",
    )
    train_time = _validate_exact_array_metadata(
        training_time_axis,
        label="training time axis",
        dtype=np.dtype(np.int64),
        ndim=1,
        dtype_error="must be a plain exact-int64 numpy array",
    )
    validation_time = _validate_exact_array_metadata(
        validation_time_axis,
        label="validation time axis",
        dtype=np.dtype(np.int64),
        ndim=1,
        dtype_error="must be a plain exact-int64 numpy array",
    )
    basis = _validate_exact_array_metadata(
        stage1_basis,
        label="Stage 1 basis",
        dtype=np.dtype(np.float64),
        ndim=2,
        dtype_error="must use exact float64 precision",
    )
    train = _validate_exact_array_metadata(
        training_model_input_z,
        label="training model input z",
        dtype=np.dtype(np.float64),
        ndim=2,
        dtype_error="must use exact float64 precision",
    )
    train_mask = _validate_exact_array_metadata(
        training_observation_mask,
        label="training real-observation mask",
        dtype=np.dtype(np.bool_),
        ndim=2,
        dtype_error="must be a plain boolean numpy array",
    )
    impute = _validate_exact_array_metadata(
        training_impute_transformed,
        label="training transformed imputation",
        dtype=np.dtype(np.float64),
        ndim=1,
        dtype_error="must use exact float64 precision",
    )
    center = _validate_exact_array_metadata(
        training_center_transformed,
        label="training transformed center",
        dtype=np.dtype(np.float64),
        ndim=1,
        dtype_error="must use exact float64 precision",
    )
    scale = _validate_exact_array_metadata(
        training_scale_transformed,
        label="training transformed scale",
        dtype=np.dtype(np.float64),
        ndim=1,
        dtype_error="must use exact float64 precision",
    )
    validation_rows = len(validation_time)
    if (
        len(nodes) != n_nodes
        or basis.shape != (n_nodes, K_op)
        or train.shape[0] < 2
        or train.shape[1] != n_nodes
        or train_mask.shape != train.shape
        or len(train_time) != train.shape[0]
        or impute.shape != (n_nodes,)
        or center.shape != (n_nodes,)
        or scale.shape != (n_nodes,)
    ):
        raise ContractError("raw work-order arrays have inconsistent frozen dimensions")

    if type(budgets) is not tuple or not budgets:
        raise ContractError("budget inputs must be a non-empty immutable tuple")
    budget_tuple = budgets
    if any(type(item) is not ValidationBudgetInput for item in budget_tuple):
        raise ContractError("every budget input must use ValidationBudgetInput")
    expected_k = _expected_formal_budget_k(
        n_nodes=n_nodes,
        K_op=K_op,
        deployable_capacity=deployable_capacity,
    )
    if tuple(item.k for item in budget_tuple) != expected_k:
        raise ContractError("budget inputs must cover the complete formal dual grid in order")
    for budget in budget_tuple:
        selected = _validate_exact_array_metadata(
            budget.selected_model_input_z,
            label="selected validation model input",
            dtype=np.dtype(np.float64),
            ndim=2,
            dtype_error="must use exact float64 precision",
        )
        selected_mask = _validate_exact_array_metadata(
            budget.selected_observation_mask,
            label="selected validation real-observation mask",
            dtype=np.dtype(np.bool_),
            ndim=2,
            dtype_error="must be a plain boolean numpy array",
        )
        if selected.shape != (validation_rows, budget.k) or selected_mask.shape != selected.shape:
            raise ContractError(
                "selected validation arrays must have exact shape [T_validation, k]"
            )

    stored_input_bytes = sum(
        array.nbytes
        for array in (
            nodes,
            train_time,
            validation_time,
            basis,
            ranking,
            train,
            train_mask,
            impute,
            center,
            scale,
        )
    ) + sum(
        budget.selected_model_input_z.nbytes + budget.selected_observation_mask.nbytes
        for budget in budget_tuple
    )
    result_prediction_bytes = len(budget_tuple) * validation_rows * n_nodes * 8
    # This deliberately overestimates the worker-owned high-water mark.  Three
    # input residencies cover the caller-visible arrays, the immutable work
    # order, and the temporary rebuilt work order used by verification.  The
    # fit and prediction envelopes include temporaries created by NumPy solves,
    # result snapshots, and bounded Python availability-pattern bookkeeping.
    conservative_input_residency_bytes = 3 * stored_input_bytes
    covariance_fit_workspace_bytes = 3 * training_model_input_z.nbytes + 8 * n_nodes * n_nodes * 8
    maximum_budget_workspace_bytes = max(
        (
            4 * validation_rows * n_nodes * 8
            + 6 * budget.k * n_nodes * 8
            + 4 * budget.k * budget.k * 8
            + 2 * validation_rows * budget.k * 8
            + 8 * validation_rows * ((budget.k + 7) // 8)
            + validation_rows * (8 * np.dtype(np.int64).itemsize + 4 * np.dtype(np.bool_).itemsize)
            + min(validation_rows, MAX_UNIQUE_AVAILABILITY_PATTERNS_PER_BUDGET)
            * (4 * ((budget.k + 7) // 8) + 4 * np.dtype(np.int64).itemsize)
        )
        for budget in budget_tuple
    )
    estimated_peak_bytes = (
        conservative_input_residency_bytes
        + 2 * result_prediction_bytes
        + max(covariance_fit_workspace_bytes, maximum_budget_workspace_bytes)
    )
    if estimated_peak_bytes > MAX_ESTIMATED_PEAK_BYTES:
        raise ContractError("the fixed dense-memory preflight limit would be exceeded")

    pattern_counts: list[int] = []
    pattern_total = 0
    for budget in budget_tuple:
        count = _availability_pattern_count(
            budget.selected_observation_mask,
            limit=MAX_UNIQUE_AVAILABILITY_PATTERNS_PER_BUDGET,
        )
        pattern_counts.append(count)
        pattern_total += count
        if pattern_total > MAX_UNIQUE_AVAILABILITY_PATTERNS_TOTAL:
            raise ContractError("the work order exceeds the fixed total availability-pattern limit")

    return budget_tuple, {
        "schema": "stage2_sample_lmmse_resource_preflight_v2",
        "preflight_order": "before_any_content_snapshot",
        "estimated_peak_bytes_including_result_reverification": int(estimated_peak_bytes),
        "fixed_peak_byte_limit": MAX_ESTIMATED_PEAK_BYTES,
        "maximum_unique_availability_patterns_per_budget": (
            MAX_UNIQUE_AVAILABILITY_PATTERNS_PER_BUDGET
        ),
        "maximum_unique_availability_patterns_total": MAX_UNIQUE_AVAILABILITY_PATTERNS_TOTAL,
        "observed_unique_availability_patterns_by_budget": [
            {"k": budget.k, "count": count}
            for budget, count in zip(budget_tuple, pattern_counts, strict=True)
        ],
        "observed_unique_availability_patterns_total": pattern_total,
        "stored_input_bytes": int(stored_input_bytes),
        "conservative_input_residency_multiplier": 3,
        "conservative_input_residency_bytes": int(conservative_input_residency_bytes),
        "result_prediction_bytes_per_result": int(result_prediction_bytes),
        "covariance_fit_workspace_bytes": int(covariance_fit_workspace_bytes),
        "maximum_budget_workspace_bytes": int(maximum_budget_workspace_bytes),
        "availability_grouping": "packed_boolean_numpy_unique_with_dense_int64_row_ids",
        "python_row_index_lists": False,
        "preflight_passed": True,
    }


def _normalize_work_order_inputs(
    *,
    identity_payload: Mapping[str, Any],
    K_op: int,
    deployable_capacity: int,
    inverse_transform: Literal["identity", "expm1"],
    node_ids: np.ndarray,
    training_time_axis: np.ndarray,
    validation_time_axis: np.ndarray,
    stage1_basis: np.ndarray,
    complete_ranking: np.ndarray,
    training_model_input_z: np.ndarray,
    training_observation_mask: np.ndarray,
    training_impute_transformed: np.ndarray,
    training_center_transformed: np.ndarray,
    training_scale_transformed: np.ndarray,
    budgets: Sequence[ValidationBudgetInput],
) -> _NormalizedInputs:
    identities = _validated_identity_payload(identity_payload)
    if type(K_op) is not int or K_op <= 0:
        raise ContractError("K_op must be a positive plain integer")
    if type(deployable_capacity) is not int or deployable_capacity <= 0:
        raise ContractError("deployable capacity must be a positive plain integer")
    if inverse_transform not in {"identity", "expm1"}:
        raise ContractError("inverse transform must be exactly identity or expm1")

    raw_budget_tuple, preflight = _zero_copy_resource_preflight(
        K_op=K_op,
        deployable_capacity=deployable_capacity,
        node_ids=node_ids,
        training_time_axis=training_time_axis,
        validation_time_axis=validation_time_axis,
        stage1_basis=stage1_basis,
        complete_ranking=complete_ranking,
        training_model_input_z=training_model_input_z,
        training_observation_mask=training_observation_mask,
        training_impute_transformed=training_impute_transformed,
        training_center_transformed=training_center_transformed,
        training_scale_transformed=training_scale_transformed,
        budgets=budgets,
    )

    nodes = _readonly_int_axis(
        node_ids,
        label="physical-node identifier axis",
        require_unique=True,
        require_strictly_increasing=False,
    )
    train_time = _readonly_int_axis(
        training_time_axis,
        label="training time axis",
        require_unique=True,
        require_strictly_increasing=True,
    )
    validation_time = _readonly_int_axis(
        validation_time_axis,
        label="validation time axis",
        require_unique=True,
        require_strictly_increasing=True,
    )
    if int(train_time[-1]) >= int(validation_time[0]):
        raise ContractError("training and validation time axes are not strictly chronological")

    ranking = _readonly_ranking(complete_ranking)
    if len(nodes) != len(ranking):
        raise ContractError("physical-node and complete-ranking axes differ")
    basis = _readonly_float_array(stage1_basis, label="Stage 1 basis", ndim=2)
    _validate_stage1_binding(basis, ranking, K_op)
    points, _ = formal_budget_design(
        ranking,
        K_op=K_op,
        deployable_capacity=deployable_capacity,
    )

    train = _readonly_float_array(
        training_model_input_z,
        label="training model input z",
        ndim=2,
    )
    train_mask = _readonly_bool_matrix(
        training_observation_mask,
        label="training real-observation mask",
    )
    impute = _readonly_float_array(
        training_impute_transformed,
        label="training transformed imputation",
        ndim=1,
    )
    center = _readonly_float_array(
        training_center_transformed,
        label="training transformed center",
        ndim=1,
    )
    scale = _readonly_float_array(
        training_scale_transformed,
        label="training transformed scale",
        ndim=1,
    )
    n_nodes = len(ranking)
    if (
        train.shape[0] < 2
        or train.shape[1] != n_nodes
        or train_mask.shape != train.shape
        or len(train_time) != train.shape[0]
    ):
        raise ContractError(
            "training arrays and time axis must have consistent shape [T_train>=2, N]"
        )
    if impute.shape != (n_nodes,) or center.shape != (n_nodes,) or scale.shape != (n_nodes,):
        raise ContractError("training preprocessing vectors must have exact shape [N]")
    if np.any(scale <= 0.0):
        raise ContractError("training transformed scale must be strictly positive")
    if not np.all(np.any(train_mask, axis=0)):
        raise ContractError("every physical node must have a real training observation")
    impute_z = (impute - center) / scale
    expected_missing = np.broadcast_to(impute_z, train.shape)
    if not np.array_equal(train[~train_mask], expected_missing[~train_mask]):
        raise ContractError("missing training inputs differ from frozen training-only imputation")

    budget_tuple = tuple(
        ValidationBudgetInput(
            k=item.k,
            selected_model_input_z=_readonly_float_array(
                item.selected_model_input_z,
                label="selected validation model input",
                ndim=2,
            ),
            selected_observation_mask=_readonly_bool_matrix(
                item.selected_observation_mask,
                label="selected validation real-observation mask",
            ),
        )
        for item in raw_budget_tuple
    )
    expected_k = tuple(int(point["k"]) for point in points)
    if tuple(item.k for item in budget_tuple) != expected_k:
        raise ContractError("budget inputs must cover the complete formal dual grid in order")
    validation_rows = len(validation_time)
    for budget in budget_tuple:
        if budget.selected_model_input_z.shape[0] != validation_rows:
            raise ContractError("all budgets must share the exact validation time axis")
        prefix = ranking[: budget.k]
        missing_expected = np.broadcast_to(impute_z[prefix], budget.selected_model_input_z.shape)
        missing_mask = ~budget.selected_observation_mask
        if not np.array_equal(
            budget.selected_model_input_z[missing_mask], missing_expected[missing_mask]
        ):
            raise ContractError(
                "missing selected validation inputs differ from frozen training-only imputation"
            )
    largest = budget_tuple[-1]
    for budget in budget_tuple[:-1]:
        if not np.array_equal(
            budget.selected_model_input_z,
            largest.selected_model_input_z[:, : budget.k],
        ) or not np.array_equal(
            budget.selected_observation_mask,
            largest.selected_observation_mask[:, : budget.k],
        ):
            raise ContractError(
                "budget slices are not strict nested prefixes on one validation observation axis"
            )

    snapshot_pattern_counts = tuple(
        _availability_pattern_count(
            budget.selected_observation_mask,
            limit=MAX_UNIQUE_AVAILABILITY_PATTERNS_PER_BUDGET,
        )
        for budget in budget_tuple
    )
    preflight_pattern_counts = tuple(
        int(record["count"])
        for record in preflight["observed_unique_availability_patterns_by_budget"]
    )
    if snapshot_pattern_counts != preflight_pattern_counts:
        raise ContractError("availability masks changed during the immutable content snapshot")
    return _NormalizedInputs(
        identities=identities,
        K_op=K_op,
        deployable_capacity=deployable_capacity,
        inverse_transform=inverse_transform,
        node_ids=nodes,
        training_time_axis=train_time,
        validation_time_axis=validation_time,
        stage1_basis=basis,
        complete_ranking=ranking,
        training_model_input_z=train,
        training_observation_mask=train_mask,
        training_impute_transformed=impute,
        training_center_transformed=center,
        training_scale_transformed=scale,
        budgets=budget_tuple,
        resource_preflight=preflight,
    )


def _budget_slice_receipt(
    inputs: _NormalizedInputs,
    budget: ValidationBudgetInput,
) -> dict[str, Any]:
    prefix = inputs.complete_ranking[: budget.k]
    basis = {
        "schema": BUDGET_SLICE_RECEIPT_SCHEMA,
        "k": budget.k,
        "selected_node_indices": prefix.tolist(),
        "selected_physical_node_ids": inputs.node_ids[prefix].tolist(),
        "prefix_sha256": index_sha256(prefix, domain="ordered_ranking_prefix_v2"),
        "complete_ranking_sha256": array_sha256(
            inputs.complete_ranking,
            domain="stage2_primary_complete_ranking_v1",
        ),
        "node_order_identity_sha256": inputs.identities["node_order_identity_sha256"],
        "validation_visible_source_identity_sha256": inputs.identities[
            "validation_visible_source_identity_sha256"
        ],
        "validation_time_axis_identity_sha256": inputs.identities[
            "validation_time_axis_identity_sha256"
        ],
        "validation_time_axis": _array_record(
            inputs.validation_time_axis,
            domain="stage2_sample_lmmse_validation_time_axis_v1",
        ),
        "selected_model_input_z": _array_record(
            budget.selected_model_input_z,
            domain="stage2_sample_lmmse_validation_selected_input_z_v1",
        ),
        "selected_real_observation_mask": _array_record(
            budget.selected_observation_mask,
            domain="stage2_sample_lmmse_validation_selected_mask_v1",
        ),
    }
    return {
        **basis,
        "slice_receipt_identity_sha256": canonical_sha256(
            {"domain": BUDGET_SLICE_RECEIPT_DOMAIN, "slice_receipt": basis}
        ),
    }


def _input_binding_receipt_payload(
    inputs: _NormalizedInputs,
    *,
    verifier_identity_sha256: str,
) -> dict[str, Any]:
    verifier_sha = _require_sha256(
        verifier_identity_sha256,
        label="input-binding verifier implementation identity",
    )
    basis = {
        "schema": INPUT_BINDING_RECEIPT_SCHEMA,
        "contract": CONTRACT,
        "partition_scope": PARTITION_SCOPE,
        "verifier_abi": INPUT_BINDING_VERIFIER_ABI,
        "verifier_identity_sha256": verifier_sha,
        "inverse_transform": inputs.inverse_transform,
        "identities": inputs.identities,
        "dimensions": {
            "n_nodes": len(inputs.node_ids),
            "training_observation_count": len(inputs.training_time_axis),
            "validation_observation_count": len(inputs.validation_time_axis),
            "K_op": inputs.K_op,
            "deployable_capacity": inputs.deployable_capacity,
        },
        "axes": {
            "physical_node_ids": _array_record(
                inputs.node_ids,
                domain="stage2_sample_lmmse_physical_node_ids_v1",
            ),
            "training_time_axis": _array_record(
                inputs.training_time_axis,
                domain="stage2_sample_lmmse_training_time_axis_v1",
            ),
            "validation_time_axis": _array_record(
                inputs.validation_time_axis,
                domain="stage2_sample_lmmse_validation_time_axis_v1",
            ),
        },
        "stage1": {
            "basis": _array_record(
                inputs.stage1_basis,
                domain="training_low_frequency_basis_v1",
            ),
            "complete_ranking": _array_record(
                inputs.complete_ranking,
                domain="stage2_primary_complete_ranking_v1",
            ),
        },
        "training_arrays": {
            "model_input_z": _array_record(
                inputs.training_model_input_z,
                domain="stage2_sample_lmmse_training_model_input_z_v1",
            ),
            "real_observation_mask": _array_record(
                inputs.training_observation_mask,
                domain="stage2_sample_lmmse_training_observation_mask_v1",
            ),
            "impute_transformed": _array_record(
                inputs.training_impute_transformed,
                domain="stage2_sample_lmmse_training_impute_transformed_v1",
            ),
            "center_transformed": _array_record(
                inputs.training_center_transformed,
                domain="stage2_sample_lmmse_training_center_transformed_v1",
            ),
            "scale_transformed": _array_record(
                inputs.training_scale_transformed,
                domain="stage2_sample_lmmse_training_scale_transformed_v1",
            ),
        },
        "budget_slice_receipts": [
            _budget_slice_receipt(inputs, budget) for budget in inputs.budgets
        ],
    }
    return {
        **basis,
        "receipt_identity_sha256": canonical_sha256(
            {"domain": INPUT_BINDING_RECEIPT_DOMAIN, "input_binding_receipt": basis}
        ),
    }


def construct_untrusted_input_binding_receipt(
    *,
    verifier_identity_sha256: str,
    identity_payload: Mapping[str, Any],
    K_op: int,
    deployable_capacity: int,
    inverse_transform: Literal["identity", "expm1"],
    node_ids: np.ndarray,
    training_time_axis: np.ndarray,
    validation_time_axis: np.ndarray,
    stage1_basis: np.ndarray,
    complete_ranking: np.ndarray,
    training_model_input_z: np.ndarray,
    training_observation_mask: np.ndarray,
    training_impute_transformed: np.ndarray,
    training_center_transformed: np.ndarray,
    training_scale_transformed: np.ndarray,
    budgets: Sequence[ValidationBudgetInput],
) -> bytes:
    """Serialize a candidate receipt; this helper confers no trust or signature.

    Formal use requires the returned semantic identity to be frozen outside this
    work order and verified by a separately source-pinned implementation.
    """

    inputs = _normalize_work_order_inputs(
        identity_payload=identity_payload,
        K_op=K_op,
        deployable_capacity=deployable_capacity,
        inverse_transform=inverse_transform,
        node_ids=node_ids,
        training_time_axis=training_time_axis,
        validation_time_axis=validation_time_axis,
        stage1_basis=stage1_basis,
        complete_ranking=complete_ranking,
        training_model_input_z=training_model_input_z,
        training_observation_mask=training_observation_mask,
        training_impute_transformed=training_impute_transformed,
        training_center_transformed=training_center_transformed,
        training_scale_transformed=training_scale_transformed,
        budgets=budgets,
    )
    return canonical_json_bytes(
        _input_binding_receipt_payload(
            inputs,
            verifier_identity_sha256=verifier_identity_sha256,
        )
    )


def _verify_external_input_binding(
    inputs: _NormalizedInputs,
    *,
    input_binding_receipt_bytes: bytes,
    expected_receipt_identity_sha256: str,
    expected_verifier_identity_sha256: str,
    input_binding_verifier: InputBindingVerifier,
) -> tuple[bytes, bytes]:
    if not callable(input_binding_verifier):
        raise ContractError("a separately pinned input-binding verifier is required")
    expected_receipt_sha = _require_sha256(
        expected_receipt_identity_sha256,
        label="external expected input-binding receipt identity",
    )
    expected_verifier_sha = _require_sha256(
        expected_verifier_identity_sha256,
        label="external expected input-binding verifier identity",
    )
    receipt = load_canonical_json_bytes(input_binding_receipt_bytes)
    expected_receipt = _input_binding_receipt_payload(
        inputs,
        verifier_identity_sha256=expected_verifier_sha,
    )
    if receipt != expected_receipt:
        raise ContractError("external input-binding receipt differs from work-order content")
    if receipt["receipt_identity_sha256"] != expected_receipt_sha:
        raise ContractError("input-binding receipt differs from its external expected identity")
    try:
        raw_evidence = input_binding_verifier(
            json.loads(canonical_json_bytes(receipt).decode("utf-8")),
            expected_receipt_sha,
            expected_verifier_sha,
        )
    except Exception as exc:
        raise ContractError(
            "the separately pinned input-binding verifier rejected the receipt"
        ) from exc
    if type(raw_evidence) is not dict:
        raise ContractError("input-binding verifier evidence must be a plain dictionary")
    _require_plain_json_tree(raw_evidence)
    required = {
        "schema",
        "verifier_abi",
        "verification_status",
        "input_binding_receipt_identity_sha256",
        "verifier_identity_sha256",
    }
    if set(raw_evidence) != required:
        raise ContractError("input-binding verifier evidence differs from the frozen ABI")
    if (
        raw_evidence["schema"] != INPUT_BINDING_VERIFIER_RECEIPT_SCHEMA
        or raw_evidence["verifier_abi"] != INPUT_BINDING_VERIFIER_ABI
        or raw_evidence["verification_status"] != "verified"
        or raw_evidence["input_binding_receipt_identity_sha256"] != expected_receipt_sha
        or raw_evidence["verifier_identity_sha256"] != expected_verifier_sha
    ):
        raise ContractError("input-binding verifier evidence differs from immutable expectations")
    return canonical_json_bytes(receipt), canonical_json_bytes(raw_evidence)


def _work_order_manifest_basis(work_order: FormalWorkOrder) -> dict[str, Any]:
    identity_payload = load_canonical_json_bytes(work_order.identity_payload_bytes)
    input_binding_receipt = work_order.input_binding_receipt
    points, requests = formal_budget_design(
        work_order.complete_ranking,
        K_op=work_order.K_op,
        deployable_capacity=work_order.deployable_capacity,
    )
    budget_records: list[dict[str, Any]] = []
    for point, budget, slice_receipt in zip(
        points,
        work_order.budgets,
        input_binding_receipt["budget_slice_receipts"],
        strict=True,
    ):
        budget_records.append(
            {
                **point,
                "selected_node_indices": work_order.complete_ranking[: budget.k].tolist(),
                "selected_model_input_z": _array_record(
                    budget.selected_model_input_z,
                    domain="stage2_sample_lmmse_validation_selected_input_z_v1",
                ),
                "selected_real_observation_mask": _array_record(
                    budget.selected_observation_mask,
                    domain="stage2_sample_lmmse_validation_selected_mask_v1",
                ),
                "trusted_slice_receipt_identity_sha256": slice_receipt[
                    "slice_receipt_identity_sha256"
                ],
            }
        )
    return {
        "schema": WORK_ORDER_SCHEMA,
        "contract": CONTRACT,
        "phase": "validated_nonexecuting_work_order",
        "scientific_launch": False,
        "partition_scope": PARTITION_SCOPE,
        "decoder_id": DECODER_ID,
        "decoder_stochasticity": DECODER_STOCHASTICITY,
        "model_run_coordinates": list(MODEL_RUN_COORDINATES),
        "stage1_role": STAGE1_ROLE,
        "prediction_semantics": PREDICTION_SEMANTICS,
        "precision": PRECISION,
        "shrinkage_policy": SHRINKAGE_POLICY,
        "inverse_transform": work_order.inverse_transform,
        "identities": identity_payload,
        "input_binding": {
            "receipt_identity_sha256": (work_order.expected_input_binding_receipt_identity_sha256),
            "verifier_abi": INPUT_BINDING_VERIFIER_ABI,
            "verifier_identity_sha256": (
                work_order.expected_input_binding_verifier_identity_sha256
            ),
            "verification_evidence": work_order.input_binding_verification_evidence,
            "external_expected_identities_required_on_every_entrypoint": True,
            "stable_receipt_and_verifier_source_loading_delegated_to_pinned_driver": True,
        },
        "n_nodes": int(len(work_order.complete_ranking)),
        "training_observation_count": int(work_order.training_model_input_z.shape[0]),
        "validation_observation_count": int(work_order.budgets[0].selected_model_input_z.shape[0]),
        "K_op": work_order.K_op,
        "deployable_capacity": work_order.deployable_capacity,
        "axes": {
            "physical_node_ids": _array_record(
                work_order.node_ids,
                domain="stage2_sample_lmmse_physical_node_ids_v1",
            ),
            "training_time_axis": _array_record(
                work_order.training_time_axis,
                domain="stage2_sample_lmmse_training_time_axis_v1",
            ),
            "validation_time_axis": _array_record(
                work_order.validation_time_axis,
                domain="stage2_sample_lmmse_validation_time_axis_v1",
            ),
        },
        "stage1_basis": _array_record(
            work_order.stage1_basis, domain="training_low_frequency_basis_v1"
        ),
        "complete_ranking": _array_record(
            work_order.complete_ranking, domain="stage2_primary_complete_ranking_v1"
        ),
        "training_arrays": {
            "model_input_z": _array_record(
                work_order.training_model_input_z,
                domain="stage2_sample_lmmse_training_model_input_z_v1",
            ),
            "real_observation_mask": _array_record(
                work_order.training_observation_mask,
                domain="stage2_sample_lmmse_training_observation_mask_v1",
            ),
            "impute_transformed": _array_record(
                work_order.training_impute_transformed,
                domain="stage2_sample_lmmse_training_impute_transformed_v1",
            ),
            "center_transformed": _array_record(
                work_order.training_center_transformed,
                domain="stage2_sample_lmmse_training_center_transformed_v1",
            ),
            "scale_transformed": _array_record(
                work_order.training_scale_transformed,
                domain="stage2_sample_lmmse_training_scale_transformed_v1",
            ),
        },
        "formal_budget_design": {
            "q_grid": list(DEFAULT_Q_GRID),
            "n_s_over_K_op_grid": list(DEFAULT_K_RATIO_GRID),
            "rounding_policy": BUDGET_ROUNDING_POLICY,
            "requests": list(requests),
        },
        "budgets": budget_records,
        "numerical_policy": {
            "covariance_rcond_lower_bound_min": COVARIANCE_RCOND_LOWER_BOUND_MIN,
            "solve_backward_error_max": SOLVE_BACKWARD_ERROR_MAX,
            "solve_conservative_forward_error_bound_max": (
                SOLVE_CONSERVATIVE_FORWARD_ERROR_BOUND_MAX
            ),
            "linear_solver": "cholesky_no_pseudoinverse_no_adaptive_ridge",
            "failure_scope": "entire_budget_no_partial_prediction_publication",
        },
        "resource_preflight": work_order.resource_preflight,
        "execution_contract": {
            "network_access": False,
            "file_writes": False,
            "process_launch": False,
            "retained_truth_substitution": False,
            "metric_evaluation": False,
        },
    }


def build_work_order(
    *,
    input_binding_receipt_bytes: bytes,
    expected_input_binding_receipt_identity_sha256: str,
    expected_input_binding_verifier_identity_sha256: str,
    input_binding_verifier: InputBindingVerifier,
    identity_payload: Mapping[str, Any],
    K_op: int,
    deployable_capacity: int,
    inverse_transform: Literal["identity", "expm1"],
    node_ids: np.ndarray,
    training_time_axis: np.ndarray,
    validation_time_axis: np.ndarray,
    stage1_basis: np.ndarray,
    complete_ranking: np.ndarray,
    training_model_input_z: np.ndarray,
    training_observation_mask: np.ndarray,
    training_impute_transformed: np.ndarray,
    training_center_transformed: np.ndarray,
    training_scale_transformed: np.ndarray,
    budgets: Sequence[ValidationBudgetInput],
) -> FormalWorkOrder:
    """Validate receipt-bound, training/validation-visible inputs in memory.

    The verifier callable must already have been loaded from a separately pinned
    implementation by the future file driver.  This numerical core deliberately
    neither reads that source nor treats a caller-provided identity as proof.
    """

    inputs = _normalize_work_order_inputs(
        identity_payload=identity_payload,
        K_op=K_op,
        deployable_capacity=deployable_capacity,
        inverse_transform=inverse_transform,
        node_ids=node_ids,
        training_time_axis=training_time_axis,
        validation_time_axis=validation_time_axis,
        stage1_basis=stage1_basis,
        complete_ranking=complete_ranking,
        training_model_input_z=training_model_input_z,
        training_observation_mask=training_observation_mask,
        training_impute_transformed=training_impute_transformed,
        training_center_transformed=training_center_transformed,
        training_scale_transformed=training_scale_transformed,
        budgets=budgets,
    )
    receipt_bytes, verification_evidence_bytes = _verify_external_input_binding(
        inputs,
        input_binding_receipt_bytes=input_binding_receipt_bytes,
        expected_receipt_identity_sha256=(expected_input_binding_receipt_identity_sha256),
        expected_verifier_identity_sha256=(expected_input_binding_verifier_identity_sha256),
        input_binding_verifier=input_binding_verifier,
    )

    provisional = FormalWorkOrder(
        identity_payload_bytes=canonical_json_bytes(inputs.identities),
        K_op=inputs.K_op,
        deployable_capacity=inputs.deployable_capacity,
        inverse_transform=inputs.inverse_transform,
        node_ids=inputs.node_ids,
        training_time_axis=inputs.training_time_axis,
        validation_time_axis=inputs.validation_time_axis,
        stage1_basis=inputs.stage1_basis,
        complete_ranking=inputs.complete_ranking,
        training_model_input_z=inputs.training_model_input_z,
        training_observation_mask=inputs.training_observation_mask,
        training_impute_transformed=inputs.training_impute_transformed,
        training_center_transformed=inputs.training_center_transformed,
        training_scale_transformed=inputs.training_scale_transformed,
        budgets=inputs.budgets,
        input_binding_receipt_bytes=receipt_bytes,
        input_binding_verification_evidence_bytes=verification_evidence_bytes,
        expected_input_binding_receipt_identity_sha256=(
            expected_input_binding_receipt_identity_sha256
        ),
        expected_input_binding_verifier_identity_sha256=(
            expected_input_binding_verifier_identity_sha256
        ),
        resource_preflight_bytes=canonical_json_bytes(inputs.resource_preflight),
        manifest_bytes=b"{}\n",
    )
    manifest_basis = _work_order_manifest_basis(provisional)
    manifest = {
        **manifest_basis,
        "work_order_identity_sha256": canonical_sha256(manifest_basis),
    }
    return FormalWorkOrder(
        identity_payload_bytes=provisional.identity_payload_bytes,
        K_op=inputs.K_op,
        deployable_capacity=inputs.deployable_capacity,
        inverse_transform=inputs.inverse_transform,
        node_ids=inputs.node_ids,
        training_time_axis=inputs.training_time_axis,
        validation_time_axis=inputs.validation_time_axis,
        stage1_basis=inputs.stage1_basis,
        complete_ranking=inputs.complete_ranking,
        training_model_input_z=inputs.training_model_input_z,
        training_observation_mask=inputs.training_observation_mask,
        training_impute_transformed=inputs.training_impute_transformed,
        training_center_transformed=inputs.training_center_transformed,
        training_scale_transformed=inputs.training_scale_transformed,
        budgets=inputs.budgets,
        input_binding_receipt_bytes=receipt_bytes,
        input_binding_verification_evidence_bytes=verification_evidence_bytes,
        expected_input_binding_receipt_identity_sha256=(
            expected_input_binding_receipt_identity_sha256
        ),
        expected_input_binding_verifier_identity_sha256=(
            expected_input_binding_verifier_identity_sha256
        ),
        resource_preflight_bytes=provisional.resource_preflight_bytes,
        manifest_bytes=canonical_json_bytes(manifest),
    )


def verify_work_order(
    work_order: FormalWorkOrder,
    *,
    expected_input_binding_receipt_identity_sha256: str,
    expected_input_binding_verifier_identity_sha256: str,
    input_binding_verifier: InputBindingVerifier,
) -> None:
    if type(work_order) is not FormalWorkOrder:
        raise ContractError("work order must be an exact FormalWorkOrder")
    observed = work_order.manifest
    rebuilt = build_work_order(
        input_binding_receipt_bytes=work_order.input_binding_receipt_bytes,
        expected_input_binding_receipt_identity_sha256=(
            expected_input_binding_receipt_identity_sha256
        ),
        expected_input_binding_verifier_identity_sha256=(
            expected_input_binding_verifier_identity_sha256
        ),
        input_binding_verifier=input_binding_verifier,
        identity_payload=load_canonical_json_bytes(work_order.identity_payload_bytes),
        K_op=work_order.K_op,
        deployable_capacity=work_order.deployable_capacity,
        inverse_transform=work_order.inverse_transform,
        node_ids=work_order.node_ids,
        training_time_axis=work_order.training_time_axis,
        validation_time_axis=work_order.validation_time_axis,
        stage1_basis=work_order.stage1_basis,
        complete_ranking=work_order.complete_ranking,
        training_model_input_z=work_order.training_model_input_z,
        training_observation_mask=work_order.training_observation_mask,
        training_impute_transformed=work_order.training_impute_transformed,
        training_center_transformed=work_order.training_center_transformed,
        training_scale_transformed=work_order.training_scale_transformed,
        budgets=work_order.budgets,
    )
    if observed != rebuilt.manifest:
        raise ContractError("work order content or identity differs from recomputation")


def fit_train_only_shrinkage_covariance(
    work_order: FormalWorkOrder,
    *,
    expected_input_binding_receipt_identity_sha256: str,
    expected_input_binding_verifier_identity_sha256: str,
    input_binding_verifier: InputBindingVerifier,
) -> ShrinkageCovarianceFit:
    """Fit scale-equivariant analytic spherical Ledoit--Wolf from training only."""

    verify_work_order(
        work_order,
        expected_input_binding_receipt_identity_sha256=(
            expected_input_binding_receipt_identity_sha256
        ),
        expected_input_binding_verifier_identity_sha256=(
            expected_input_binding_verifier_identity_sha256
        ),
        input_binding_verifier=input_binding_verifier,
    )
    train = work_order.training_model_input_z
    observation_count, n_nodes = train.shape
    mean = np.mean(train, axis=0, dtype=np.float64)
    centered = train - mean
    sample = (centered.T @ centered) / float(observation_count)
    sample = (sample + sample.T) * 0.5
    if not np.all(np.isfinite(sample)):
        raise NumericalGateError("training sample covariance is non-finite")
    trace_sample = float(np.trace(sample))
    tau = trace_sample / n_nodes
    if not math.isfinite(tau) or tau <= 0.0:
        raise NumericalGateError("training covariance has no positive spherical variance")

    # Ledoit--Wolf's beta/delta ratio is invariant to a global rescaling of X.
    # Compute both quantities after normalizing by tau so numerical tolerances
    # cannot introduce an absolute raw-scale branch.
    identity = np.eye(n_nodes, dtype=np.float64)
    normalized_centered = centered / math.sqrt(tau)
    if not np.all(np.isfinite(normalized_centered)):
        raise NumericalGateError("tau-normalized training deviations are non-finite")
    normalized_sample = (normalized_centered.T @ normalized_centered) / float(observation_count)
    normalized_sample = (normalized_sample + normalized_sample.T) * 0.5
    if not np.all(np.isfinite(normalized_sample)):
        raise NumericalGateError("tau-normalized training covariance is non-finite")
    delta = float(np.sum((normalized_sample - identity) ** 2, dtype=np.float64))
    frobenius_squared = float(np.sum(normalized_sample * normalized_sample, dtype=np.float64))
    row_squared_norm = np.einsum(
        "ij,ij->i",
        normalized_centered,
        normalized_centered,
        dtype=np.float64,
    )
    fourth_norm_sum = math.fsum(float(value * value) for value in row_squared_norm)
    correction = float(observation_count) * frobenius_squared
    beta_numerator = fourth_norm_sum - correction
    roundoff_allowance = (
        256.0
        * np.finfo(np.float64).eps
        * max(
            abs(fourth_norm_sum),
            abs(correction),
            np.finfo(np.float64).tiny,
        )
    )
    if beta_numerator < -roundoff_allowance:
        raise NumericalGateError("analytic shrinkage variance estimate is materially negative")
    beta = max(0.0, beta_numerator) / float(observation_count * observation_count)
    delta_tolerance = (
        256.0
        * np.finfo(np.float64).eps
        * max(
            frobenius_squared,
            float(n_nodes),
            np.finfo(np.float64).tiny,
        )
    )
    alpha = 1.0 if delta <= delta_tolerance else min(1.0, max(0.0, beta / delta))
    covariance = (1.0 - alpha) * sample + alpha * tau * identity
    covariance = (covariance + covariance.T) * 0.5
    if not np.all(np.isfinite(covariance)):
        raise NumericalGateError("shrinkage covariance is non-finite")

    lower_eigenvalue_bound = alpha * tau
    upper_eigenvalue_bound = (1.0 - alpha) * trace_sample + alpha * tau
    rcond_lower_bound = (
        lower_eigenvalue_bound / upper_eigenvalue_bound if upper_eigenvalue_bound > 0.0 else 0.0
    )
    if not math.isfinite(rcond_lower_bound) or rcond_lower_bound < COVARIANCE_RCOND_LOWER_BOUND_MIN:
        raise NumericalGateError(
            "training-only covariance cannot certify the frozen reciprocal-condition bound"
        )
    return ShrinkageCovarianceFit(
        mean_z=mean,
        covariance=covariance,
        shrinkage_alpha=float(alpha),
        spherical_variance=float(tau),
        dimensionless_delta=float(delta),
        dimensionless_beta=float(beta),
        covariance_rcond_lower_bound=float(rcond_lower_bound),
    )


def _normalized_backward_error(
    coefficient: np.ndarray,
    solution: np.ndarray,
    right_hand_side: np.ndarray,
    *,
    residual: np.ndarray | None = None,
) -> float:
    solve_residual = coefficient @ solution - right_hand_side if residual is None else residual
    numerator = float(np.linalg.norm(solve_residual, ord="fro"))
    denominator = float(
        np.linalg.norm(coefficient, ord="fro") * np.linalg.norm(solution, ord="fro")
        + np.linalg.norm(right_hand_side, ord="fro")
    )
    return numerator / denominator if denominator > 0.0 else numerator


def _conservative_forward_error_bound(
    *,
    coefficient: np.ndarray,
    solution: np.ndarray,
    right_hand_side: np.ndarray,
    covariance_rcond_lower_bound: float,
    residual: np.ndarray | None = None,
) -> float:
    # For AX=B and residual R=A*X_hat-B,
    # ||X_hat-X||_F / ||X||_F <= kappa_2(A) ||R||_F / ||B||_F.
    # The full shrinkage-covariance bound also applies to every principal
    # availability submatrix, so 1/rcond_lower bounds kappa_2(A).
    solve_residual = coefficient @ solution - right_hand_side if residual is None else residual
    residual_norm = float(np.linalg.norm(solve_residual, ord="fro"))
    right_hand_side_norm = float(np.linalg.norm(right_hand_side, ord="fro"))
    if right_hand_side_norm == 0.0:
        return 0.0 if residual_norm == 0.0 else math.inf
    bound = residual_norm / right_hand_side_norm / covariance_rcond_lower_bound
    if not math.isfinite(bound):
        return math.inf
    return bound


def _inverse_to_original(
    prediction_z: np.ndarray,
    *,
    center: np.ndarray,
    scale: np.ndarray,
    transform: Literal["identity", "expm1"],
) -> np.ndarray:
    transformed = prediction_z * scale[None, :] + center[None, :]
    if transform == "identity":
        result = transformed
    else:
        with np.errstate(over="ignore", invalid="ignore"):
            result = np.expm1(transformed)
    if not np.all(np.isfinite(result)):
        raise NumericalGateError("original-unit prediction is non-finite or overflowed")
    return np.ascontiguousarray(result, dtype=np.float64)


def _packed_availability_groups(mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Map packed masks to dense NumPy row ids without Python row-index lists."""

    packed = np.packbits(mask, axis=1, bitorder="little")
    _, representative_rows, pattern_ids = np.unique(
        packed,
        axis=0,
        return_index=True,
        return_inverse=True,
    )
    if len(representative_rows) > MAX_UNIQUE_AVAILABILITY_PATTERNS_PER_BUDGET:
        raise ContractError("availability patterns exceed the preflight-certified fixed limit")
    return (
        np.ascontiguousarray(pattern_ids, dtype=np.int64),
        np.ascontiguousarray(representative_rows, dtype=np.int64),
    )


def _predict_budget(
    work_order: FormalWorkOrder,
    fit: ShrinkageCovarianceFit,
    budget: ValidationBudgetInput,
) -> BudgetPrediction:
    prefix = work_order.complete_ranking[: budget.k]
    selected = budget.selected_model_input_z
    mask = budget.selected_observation_mask
    row_count = selected.shape[0]
    prediction_z = np.broadcast_to(fit.mean_z, (row_count, len(fit.mean_z))).copy()

    pattern_ids, representative_rows = _packed_availability_groups(mask)

    maximum_backward_error = 0.0
    maximum_conservative_forward_error_bound = 0.0
    nonempty_pattern_count = 0
    for pattern_id, representative_row in enumerate(representative_rows):
        local_available = np.flatnonzero(mask[int(representative_row)])
        if len(local_available) == 0:
            continue
        nonempty_pattern_count += 1
        available = prefix[local_available]
        covariance_aa = fit.covariance[np.ix_(available, available)]
        covariance_a_all = fit.covariance[np.ix_(available, np.arange(len(fit.mean_z)))]
        try:
            cholesky = np.linalg.cholesky(covariance_aa)
            intermediate = np.linalg.solve(cholesky, covariance_a_all)
            gain = np.linalg.solve(cholesky.T, intermediate)
        except np.linalg.LinAlgError as exc:
            raise NumericalGateError(
                f"budget k={budget.k} has a non-positive-definite availability pattern"
            ) from exc
        solve_residual = covariance_aa @ gain - covariance_a_all
        backward_error = _normalized_backward_error(
            covariance_aa,
            gain,
            covariance_a_all,
            residual=solve_residual,
        )
        if not math.isfinite(backward_error) or backward_error > SOLVE_BACKWARD_ERROR_MAX:
            raise NumericalGateError(
                f"budget k={budget.k} fails the frozen linear-solve backward-error gate"
            )
        forward_error_bound = _conservative_forward_error_bound(
            coefficient=covariance_aa,
            solution=gain,
            right_hand_side=covariance_a_all,
            covariance_rcond_lower_bound=fit.covariance_rcond_lower_bound,
            residual=solve_residual,
        )
        if (
            not math.isfinite(forward_error_bound)
            or forward_error_bound > SOLVE_CONSERVATIVE_FORWARD_ERROR_BOUND_MAX
        ):
            raise NumericalGateError(
                f"budget k={budget.k} fails the conservative forward-error gate"
            )
        maximum_backward_error = max(maximum_backward_error, backward_error)
        maximum_conservative_forward_error_bound = max(
            maximum_conservative_forward_error_bound,
            forward_error_bound,
        )
        rows = np.flatnonzero(pattern_ids == pattern_id)
        observed_delta = selected[np.ix_(rows, local_available)] - fit.mean_z[available]
        prediction_z[rows] = fit.mean_z + observed_delta @ gain

    if not np.all(np.isfinite(prediction_z)):
        raise NumericalGateError(
            f"budget k={budget.k} produced a non-finite model-space prediction"
        )
    prediction_original = _inverse_to_original(
        prediction_z,
        center=work_order.training_center_transformed,
        scale=work_order.training_scale_transformed,
        transform=work_order.inverse_transform,
    )
    available_counts = np.sum(mask, axis=1, dtype=np.int64)
    diagnostics = {
        "k": budget.k,
        "validation_observation_count": row_count,
        "unique_availability_pattern_count": len(representative_rows),
        "nonempty_availability_pattern_count": nonempty_pattern_count,
        "empty_availability_observation_count": int(np.sum(available_counts == 0)),
        "minimum_available_sensor_count": int(np.min(available_counts)),
        "maximum_available_sensor_count": int(np.max(available_counts)),
        "maximum_normalized_backward_error": float(maximum_backward_error),
        "maximum_conservative_forward_error_bound": float(maximum_conservative_forward_error_bound),
        "covariance_rcond_lower_bound": fit.covariance_rcond_lower_bound,
        "missing_selected_inputs_are_excluded": True,
        "empty_set_prediction": "training_mean",
        "retained_truth_substitution_performed": False,
        "negative_original_prediction_count": int(np.sum(prediction_original < 0.0)),
    }
    return BudgetPrediction(
        k=budget.k,
        prediction_original=prediction_original,
        diagnostics_bytes=canonical_json_bytes(diagnostics),
    )


def _result_manifest_basis(
    work_order: FormalWorkOrder,
    fit: ShrinkageCovarianceFit,
    predictions: Sequence[BudgetPrediction],
) -> dict[str, Any]:
    return {
        "schema": RESULT_SCHEMA,
        "contract": CONTRACT,
        "partition": "validation",
        "scientific_result_published": False,
        "work_order_identity_sha256": work_order.work_order_identity_sha256,
        "decoder_id": DECODER_ID,
        "decoder_stochasticity": DECODER_STOCHASTICITY,
        "model_run_coordinates": list(MODEL_RUN_COORDINATES),
        "stage1_role": STAGE1_ROLE,
        "prediction_semantics": PREDICTION_SEMANTICS,
        "input_binding_receipt_identity_sha256": (
            work_order.expected_input_binding_receipt_identity_sha256
        ),
        "input_binding_verifier_identity_sha256": (
            work_order.expected_input_binding_verifier_identity_sha256
        ),
        "fit": {
            "shrinkage_policy": SHRINKAGE_POLICY,
            "shrinkage_alpha": fit.shrinkage_alpha,
            "spherical_variance": fit.spherical_variance,
            "dimensionless_delta": fit.dimensionless_delta,
            "dimensionless_beta": fit.dimensionless_beta,
            "covariance_rcond_lower_bound": fit.covariance_rcond_lower_bound,
            "mean_z": _array_record(fit.mean_z, domain="stage2_sample_lmmse_training_mean_z_v1"),
            "covariance": _array_record(
                fit.covariance, domain="stage2_sample_lmmse_training_shrinkage_covariance_v1"
            ),
        },
        "budget_predictions": [
            {
                "k": prediction.k,
                "prediction_original": _array_record(
                    prediction.prediction_original,
                    domain="stage2_validation_prediction_original_v1",
                ),
                "diagnostics": prediction.diagnostics,
            }
            for prediction in predictions
        ],
        "bundle_handoff": {
            "prediction_shape": "complete_observation_by_physical_node",
            "retained_truth_substitution_owner": "service_or_bundle_layer",
            "worker_performed_retained_truth_substitution": False,
        },
    }


def run_formal_validation(
    work_order: FormalWorkOrder,
    *,
    expected_input_binding_receipt_identity_sha256: str,
    expected_input_binding_verifier_identity_sha256: str,
    input_binding_verifier: InputBindingVerifier,
) -> FormalValidationResult:
    """Run only the pure deterministic estimator; publish or evaluate nothing."""

    fit = fit_train_only_shrinkage_covariance(
        work_order,
        expected_input_binding_receipt_identity_sha256=(
            expected_input_binding_receipt_identity_sha256
        ),
        expected_input_binding_verifier_identity_sha256=(
            expected_input_binding_verifier_identity_sha256
        ),
        input_binding_verifier=input_binding_verifier,
    )
    predictions = tuple(_predict_budget(work_order, fit, budget) for budget in work_order.budgets)
    basis = _result_manifest_basis(work_order, fit, predictions)
    manifest = {**basis, "result_identity_sha256": canonical_sha256(basis)}
    return FormalValidationResult(
        predictions=predictions,
        manifest_bytes=canonical_json_bytes(manifest),
    )


def verify_formal_result(
    result: FormalValidationResult,
    work_order: FormalWorkOrder,
    *,
    expected_input_binding_receipt_identity_sha256: str,
    expected_input_binding_verifier_identity_sha256: str,
    input_binding_verifier: InputBindingVerifier,
) -> None:
    if type(result) is not FormalValidationResult:
        raise ContractError("result must be an exact FormalValidationResult")
    expected = run_formal_validation(
        work_order,
        expected_input_binding_receipt_identity_sha256=(
            expected_input_binding_receipt_identity_sha256
        ),
        expected_input_binding_verifier_identity_sha256=(
            expected_input_binding_verifier_identity_sha256
        ),
        input_binding_verifier=input_binding_verifier,
    )
    arrays_match = len(result.predictions) == len(expected.predictions) and all(
        observed.k == reference.k
        and observed.diagnostics_bytes == reference.diagnostics_bytes
        and np.array_equal(observed.prediction_original, reference.prediction_original)
        for observed, reference in zip(result.predictions, expected.predictions, strict=True)
    )
    if result.manifest != expected.manifest or not arrays_match:
        raise ContractError("result content or identity differs from recomputation")


def default_local_status() -> dict[str, Any]:
    basis = {
        "schema": "stage2_train_only_sample_lmmse_local_default_v1",
        "formal_contract_schema": CONTRACT,
        "mode": "awaiting_in_memory_validation_visible_work_order",
        "scientific_launch": False,
        "network_access": False,
        "files_read": False,
        "files_written": False,
        "estimator_fit_started": False,
        "validation_prediction_started": False,
        "external_input_binding_receipt_required": True,
        "separately_pinned_verifier_required": True,
        "verifier_source_loader_implemented_here": False,
    }
    return {**basis, "local_status_identity_sha256": canonical_sha256(basis)}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)
    print(canonical_json_bytes(default_local_status()).decode("utf-8"), end="")


if __name__ == "__main__":
    main()
