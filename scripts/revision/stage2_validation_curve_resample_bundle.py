"""Build a validation-only paired-resample bundle for the Stage 2 selector.

This module is deliberately a pure, in-memory contract.  It accepts complete
observation-indexed validation prediction artifacts for one placement/decoder
pair, verifies their content identities through both an internal recomputation
and a caller-supplied verifier, recomputes every service metric, and emits the
exact ``stage2_validation_curve_resample_bundle_v1`` schema consumed by
``stage2_service_constrained_minimum_deployment``.

The module never reads or writes a file, opens a network connection, trains a
model, or accesses future observations.  Stable file reads, TOCTOU protection,
and exclusive no-overwrite publication belong to the later HPC driver.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import struct
from collections.abc import Callable, Mapping, Sequence
from fractions import Fraction
from typing import Any

import numpy as np

BUNDLE_SCHEMA = "stage2_validation_curve_resample_bundle_v1"
PREDICTION_ARTIFACT_SCHEMA = "stage2_validation_prediction_artifact_v1"
RESAMPLE_PLAN_SCHEMA = "stage2_validation_resample_plan_v1"
BLOCK_DEFINITION_SCHEMA = "stage2_validation_block_definition_v1"
PACKAGE_SCHEMA = "stage2_validation_curve_resample_package_v1"
CONSTRUCTION_EVIDENCE_SCHEMA = "stage2_validation_curve_resample_construction_evidence_v1"
ARTIFACT_RECEIPT_MANIFEST_SCHEMA = "stage2_validation_artifact_receipt_manifest_v1"
ARTIFACT_VERIFIER_RECEIPT_SCHEMA = "stage2_validation_artifact_verifier_receipt_v1"
ARTIFACT_RECEIPT_MANIFEST_DOMAIN = "stage2_validation_artifact_receipt_manifest_v1"
TIME_AXIS_STRUCTURE_SCHEMA = "stage2_validation_time_axis_structure_v1"
TIME_AXIS_STRUCTURE_DOMAIN = "stage2_validation_time_axis_structure_v1"

SEED_ESTIMAND = "fixed_seed_ensemble_mean"
SEED_DISPERSION_ESTIMAND = "population_standard_deviation_across_fixed_model_seeds"
STOCHASTIC_DECODER = "stochastic_fixed_seed_ensemble"
DETERMINISTIC_DECODER = "deterministic_single_run"
DETERMINISTIC_DISPERSION = "not_applicable_deterministic_single_run"
TENSOR_AXIS_ORDER = ("replicate", "budget", "requirement")
ALL_METRIC_TENSOR_AXIS_ORDER = ("replicate", "budget", "metric")
GENERATOR = "sha256_counter_rejection_v1"
BASE_DRAW_SCHEDULE_DOMAIN = "stage2_validation_common_base_draw_schedule_v1"
CROSS_BUNDLE_SCOPE_DOMAIN = "stage2_validation_cross_bundle_draw_scope_v1"
FAMILYWISE_ALPHA = Fraction(1, 20)
R2_EPSILON = 1e-12

FORMAL_Q_GRID = (0.02, 0.05, 0.10, 0.15, 0.20, 0.30, 0.50, 0.70)
FORMAL_K_RATIO_GRID = (0.50, 0.75, 1.00, 1.25, 1.50, 2.00, 3.00, 4.00)
FORMAL_BUDGET_DESIGN = "formal_dual_grid"
BUDGET_ROUNDING_POLICY = "round_half_up_floor_x_plus_0.5"
COMPLETE_RANKING_DOMAIN = "complete_ranking_v2"
PREFIX_DOMAIN = "ordered_ranking_prefix_v2"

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
AT_LEAST_METRICS = frozenset({"r2_mean", "r2_median", "r2_pooled"})
AT_MOST_METRICS = frozenset(set(SERVICE_METRIC_NAMES) - AT_LEAST_METRICS)
ALLOWED_RESAMPLING: dict[str, str] = {
    "paired_moving_time_block_bootstrap": "continuous_time_blocks",
    "paired_spatial_block_bootstrap": "spatial_node_clusters",
    "paired_spatiotemporal_block_bootstrap": "spatiotemporal_blocks",
}

TIME_BLOCK_CONSTRUCTION = "moving_contiguous_valid_starts_no_wrap"
VALID_TIME_STARTS_SOURCE = "sealed_validation_time_axis_metadata_only"
SPATIAL_EXPANSION_ORDER = "ascending_physical_node_with_cluster_multiplicity"
SPATIAL_REPEATED_NODE_WEIGHTING = (
    "each_repeated_cluster_occurrence_repeats_every_node_in_that_cluster;"
    "service_node_statistics_and_observation_counts_are_multiplicity_weighted"
)
PRIMARY_SERVICE_DOMAIN = "all_nodes_observed_retained_truth_substitution"
PREDICTION_SEMANTICS = "decoder_prediction_before_observed_retained_truth_substitution"

_PROTECTED_TOKENS = frozenset({"future", "test", "holdout"})
_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")
_SHA256_CHARS = frozenset("0123456789abcdef")


class ResampleBundleError(ValueError):
    """The proposed validation resample bundle violates the frozen contract."""


ArtifactVerifier = Callable[
    [Mapping[str, Any], Mapping[str, np.ndarray], Mapping[str, Any]],
    Mapping[str, Any],
]


def _plain_json(value: object, *, path: str = "$") -> None:
    """Reject aliases and non-JSON values before canonical serialization."""

    if value is None or type(value) in {bool, int, str}:
        return
    if type(value) is float:
        if not math.isfinite(value):
            raise ResampleBundleError(f"non-finite JSON number at {path}")
        return
    if type(value) is list:
        for index, item in enumerate(value):
            _plain_json(item, path=f"{path}[{index}]")
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ResampleBundleError(f"non-string JSON key at {path}")
            _plain_json(item, path=f"{path}.{key}")
        return
    raise ResampleBundleError(f"non-JSON value at {path}")


def canonical_json_bytes(value: Mapping[str, Any]) -> bytes:
    """Return strict, compact, sorted-key UTF-8 JSON bytes."""

    if type(value) is not dict:
        raise ResampleBundleError("canonical JSON root must be a plain object")
    _plain_json(value)
    return json.dumps(
        value,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def canonical_sha256(value: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def _freeze_json_mapping(value: Mapping[str, Any], *, label: str) -> dict[str, Any]:
    """Take one canonical value snapshot without retaining mutable aliases."""

    if type(value) is not dict:
        raise ResampleBundleError(f"{label} must be a plain object")
    raw = canonical_json_bytes(value)
    frozen = json.loads(raw.decode("utf-8"))
    if type(frozen) is not dict:
        raise ResampleBundleError(f"{label} must be a plain object")
    return frozen


def _exact_dict(value: object, keys: set[str], *, label: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != keys:
        raise ResampleBundleError(f"{label} differs from the frozen schema")
    return value


def _sha256(value: object, *, label: str) -> str:
    if (
        type(value) is not str
        or len(value) != 64
        or any(character not in _SHA256_CHARS for character in value)
    ):
        raise ResampleBundleError(f"{label} must be a lowercase SHA-256")
    return value


def _require_expected(observed: object, expected: object, *, label: str) -> str:
    observed_sha = _sha256(observed, label=label)
    expected_sha = _sha256(expected, label=f"expected {label}")
    if observed_sha != expected_sha:
        raise ResampleBundleError(f"{label} differs from its independent expectation")
    return observed_sha


def _positive_int(value: object, *, label: str) -> int:
    if type(value) is not int or value <= 0:
        raise ResampleBundleError(f"{label} must be a positive exact integer")
    return value


def _nonnegative_int(value: object, *, label: str) -> int:
    if type(value) is not int or value < 0:
        raise ResampleBundleError(f"{label} must be a non-negative exact integer")
    return value


def _label(value: object, *, label: str) -> str:
    if type(value) is not str or not value or value != value.strip():
        raise ResampleBundleError(f"{label} must be a non-empty trimmed string")
    return value


def _exact_json_equal(left: object, right: object, *, label: str) -> None:
    try:
        left_raw = canonical_json_bytes({"value": left})
        right_raw = canonical_json_bytes({"value": right})
    except ResampleBundleError:
        raise ResampleBundleError(f"{label} is not canonical JSON") from None
    if left_raw != right_raw:
        raise ResampleBundleError(f"{label} differs from recomputation")


def _reject_protected_payload(value: object, *, path: str = "$") -> None:
    """Reject future/test payloads and all unsealed holdout references recursively."""

    if type(value) is str:
        tokens = set(_TOKEN_PATTERN.findall(value.lower()))
        forbidden = tokens & _PROTECTED_TOKENS
        if forbidden:
            names = ", ".join(sorted(forbidden))
            raise ResampleBundleError(f"protected partition token(s) {names} at {path}")
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ResampleBundleError(f"non-string mapping key at {path}")
            if key == "sealed_holdout_index_sha256":
                _sha256(item, label="sealed holdout index identity")
                continue
            key_tokens = set(_TOKEN_PATTERN.findall(key.lower()))
            forbidden = key_tokens & _PROTECTED_TOKENS
            if forbidden:
                names = ", ".join(sorted(forbidden))
                raise ResampleBundleError(f"protected partition token(s) {names} at {path}.{key}")
            _reject_protected_payload(item, path=f"{path}.{key}")
        return
    if type(value) in {list, tuple}:
        for index, item in enumerate(value):
            _reject_protected_payload(item, path=f"{path}[{index}]")


def array_sha256(values: np.ndarray, *, domain: str) -> str:
    """Hash a normalized ndarray with explicit domain, dtype, shape, and bytes."""

    if type(domain) is not str or not domain or "\x00" in domain:
        raise ResampleBundleError("array identity domain is invalid")
    array = np.ascontiguousarray(values)
    if array.dtype.hasobject:
        raise ResampleBundleError("object arrays cannot be identity-hashed")
    digest = hashlib.sha256()
    digest.update(domain.encode("utf-8") + b"\0")
    digest.update(array.dtype.str.encode("ascii") + b"\0")
    digest.update(np.asarray(array.shape, dtype="<i8").tobytes())
    digest.update(memoryview(array).cast("B"))
    return digest.hexdigest()


def index_sha256(values: Sequence[int] | np.ndarray, *, domain: str) -> str:
    normalized = np.asarray(values, dtype="<i8").reshape(-1)
    return array_sha256(normalized, domain=domain)


_TIME_AXIS_STRUCTURE_KEYS = {
    "contiguous_segment_ids",
    "identity_sha256",
    "nominal_step",
    "ordered_time_ticks",
    "schema",
}


def _time_axis_body_and_segments(
    ordered_time_ticks: object,
    nominal_step: object,
    *,
    expected_count: int | None = None,
) -> tuple[dict[str, Any], list[int]]:
    if (
        type(ordered_time_ticks) is not list
        or not ordered_time_ticks
        or any(type(item) is not int or not -(2**63) <= item < 2**63 for item in ordered_time_ticks)
    ):
        raise ResampleBundleError("validation time ticks must be exact signed-int64 values")
    if expected_count is not None and len(ordered_time_ticks) != expected_count:
        raise ResampleBundleError("validation time-axis length differs from observations")
    step = _positive_int(nominal_step, label="validation nominal time step")
    segments = [0]
    segment = 0
    for left, right in zip(ordered_time_ticks, ordered_time_ticks[1:], strict=False):
        difference = right - left
        if difference <= 0:
            raise ResampleBundleError("validation time ticks must be strictly increasing")
        if difference != step:
            segment += 1
        segments.append(segment)
    body = {
        "contiguous_segment_ids": segments,
        "nominal_step": step,
        "ordered_time_ticks": list(ordered_time_ticks),
        "schema": TIME_AXIS_STRUCTURE_SCHEMA,
    }
    return body, segments


def make_validation_time_axis_structure(
    ordered_time_ticks: Sequence[int], *, nominal_step: int
) -> dict[str, Any]:
    """Seal the complete validation timeline and its inferred contiguous segments."""

    if type(ordered_time_ticks) not in {list, tuple}:
        raise ResampleBundleError("validation time ticks must be an ordered collection")
    body, _ = _time_axis_body_and_segments(list(ordered_time_ticks), nominal_step)
    record = dict(body)
    record["identity_sha256"] = canonical_sha256(
        {"domain": TIME_AXIS_STRUCTURE_DOMAIN, "time_axis": body}
    )
    return record


def _validated_time_axis_structure(
    value: object,
    *,
    observation_count: int,
    expected_identity_sha256: str,
) -> dict[str, Any]:
    record = _exact_dict(
        _freeze_json_mapping(value, label="validation time-axis structure"),
        _TIME_AXIS_STRUCTURE_KEYS,
        label="validation time-axis structure",
    )
    body, inferred_segments = _time_axis_body_and_segments(
        record["ordered_time_ticks"],
        record["nominal_step"],
        expected_count=observation_count,
    )
    if record["schema"] != TIME_AXIS_STRUCTURE_SCHEMA:
        raise ResampleBundleError("validation time-axis schema differs")
    if record["contiguous_segment_ids"] != inferred_segments:
        raise ResampleBundleError("validation contiguous segments differ from the timeline")
    observed_identity = canonical_sha256({"domain": TIME_AXIS_STRUCTURE_DOMAIN, "time_axis": body})
    _require_expected(
        record["identity_sha256"],
        expected_identity_sha256,
        label="validation time-axis structure identity",
    )
    if record["identity_sha256"] != observed_identity:
        raise ResampleBundleError("validation time-axis identity differs from its content")
    return record


def _normalized_ranking(value: Sequence[int] | np.ndarray) -> tuple[int, ...]:
    if type(value) is np.ndarray:
        if value.ndim != 1 or value.dtype.kind not in "iu" or value.dtype.kind == "b":
            raise ResampleBundleError("ranking must be a one-dimensional exact-integer vector")
        raw = value.tolist()
    elif type(value) in {list, tuple}:
        raw = list(value)
    else:
        raise ResampleBundleError("ranking must be a one-dimensional exact-integer vector")
    if not raw or any(type(item) is not int for item in raw):
        raise ResampleBundleError("ranking entries must be exact integers")
    if sorted(raw) != list(range(len(raw))):
        raise ResampleBundleError("ranking must be a complete physical-node permutation")
    return tuple(raw)


def _round_half_up_scaled(value: float, scale: int) -> int:
    exact = Fraction(str(value)) * scale
    return (2 * exact.numerator + exact.denominator) // (2 * exact.denominator)


def formal_budget_grid(
    ranking: Sequence[int] | np.ndarray,
    *,
    K_op: int,
    deployable_capacity: int,
) -> tuple[dict[str, Any], ...]:
    """Purely reconstruct the selector's frozen dual-grid budget union."""

    complete = _normalized_ranking(ranking)
    K_op = _positive_int(K_op, label="K_op")
    deployable_capacity = _positive_int(
        deployable_capacity,
        label="deployable capacity",
    )
    if not K_op <= deployable_capacity <= len(complete):
        raise ResampleBundleError("K_op/capacity dimensions are inconsistent")
    budgets: set[int] = set()
    for value, scale in (
        *((item, len(complete)) for item in FORMAL_Q_GRID),
        *((item, K_op) for item in FORMAL_K_RATIO_GRID),
    ):
        k = _round_half_up_scaled(value, scale)
        if 1 <= k <= deployable_capacity and k != len(complete):
            budgets.add(k)
    if not budgets:
        raise ResampleBundleError("formal dual grid has no realizable budget")
    return tuple(
        {
            "k": k,
            "prefix_sha256": index_sha256(complete[:k], domain=PREFIX_DOMAIN),
            "realized_n_s_over_K_op": float(k / K_op),
            "realized_q": float(k / len(complete)),
        }
        for k in sorted(budgets)
    )


def _payload_record(array: np.ndarray, *, domain: str) -> dict[str, Any]:
    return {
        "dtype": array.dtype.str,
        "identity_domain": domain,
        "shape": [int(item) for item in array.shape],
        "sha256": array_sha256(array, domain=domain),
    }


def _snapshot_payloads(
    true_original: object,
    prediction_original: object,
    observation_mask: object,
    training_reference_mean_original: object,
) -> dict[str, np.ndarray]:
    """Snapshot the four observation-indexed payloads exactly once in memory."""

    for name, value in (
        ("true_original", true_original),
        ("prediction_original", prediction_original),
        ("observation_mask", observation_mask),
        ("training_reference_mean_original", training_reference_mean_original),
    ):
        if type(value) is not np.ndarray:
            raise ResampleBundleError(f"{name} must be a base NumPy ndarray, not a summary")
    true_input = true_original
    prediction_input = prediction_original
    mask_input = observation_mask
    reference_input = training_reference_mean_original
    assert isinstance(true_input, np.ndarray)
    assert isinstance(prediction_input, np.ndarray)
    assert isinstance(mask_input, np.ndarray)
    assert isinstance(reference_input, np.ndarray)
    if true_input.dtype.kind not in "iuf" or prediction_input.dtype.kind not in "iuf":
        raise ResampleBundleError("truth and prediction payloads must be real numeric arrays")
    if reference_input.dtype.kind not in "iuf":
        raise ResampleBundleError("training reference payload must be a real numeric array")
    if mask_input.dtype != np.dtype(np.bool_):
        raise ResampleBundleError("observation mask payload must have exact boolean dtype")

    true = np.array(true_input, dtype="<f8", copy=True, order="C", subok=False)
    prediction = np.array(
        prediction_input,
        dtype="<f8",
        copy=True,
        order="C",
        subok=False,
    )
    mask = np.array(mask_input, dtype=np.bool_, copy=True, order="C", subok=False)
    reference = np.array(
        reference_input,
        dtype="<f8",
        copy=True,
        order="C",
        subok=False,
    )
    if true.ndim != 2 or min(true.shape, default=0) <= 0 or prediction.shape != true.shape:
        raise ResampleBundleError("truth and prediction must share a non-empty [time,node] shape")
    if mask.shape != true.shape:
        raise ResampleBundleError("observation mask must match [time,node] payloads")
    if reference.shape != (true.shape[1],):
        raise ResampleBundleError("training reference must contain one value per node")
    if np.any(mask & ~np.isfinite(true)):
        raise ResampleBundleError("observed validation truth contains a non-finite value")
    if not np.all(np.isfinite(prediction)):
        raise ResampleBundleError("validation prediction contains a non-finite value")
    if not np.all(np.isfinite(reference)):
        raise ResampleBundleError("training reference contains a non-finite value")

    # Values outside the observation mask are scientifically absent.  Replacing
    # them with +0.0 makes the content identity independent of NaN payload bits.
    true = np.ascontiguousarray(np.where(mask, true, 0.0), dtype="<f8")
    payloads = {
        "observation_mask": mask,
        "prediction_original": prediction,
        "training_reference_mean_original": reference,
        "true_original": true,
    }
    for array in payloads.values():
        array.setflags(write=False)
    return payloads


def prediction_payload_records(payloads: Mapping[str, np.ndarray]) -> dict[str, Any]:
    """Return content records for the exact observation-indexed payload schema."""

    if type(payloads) is not dict or set(payloads) != {
        "observation_mask",
        "prediction_original",
        "training_reference_mean_original",
        "true_original",
    }:
        raise ResampleBundleError("prediction payload collection differs from the frozen schema")
    domains = {
        "observation_mask": "stage2_validation_observation_mask_v1",
        "prediction_original": "stage2_validation_prediction_original_v1",
        "training_reference_mean_original": "stage2_training_reference_mean_original_v1",
        "true_original": "stage2_validation_observed_truth_original_v1",
    }
    return {name: _payload_record(payloads[name], domain=domains[name]) for name in sorted(domains)}


def make_validation_prediction_artifact(
    *,
    true_original: np.ndarray,
    prediction_original: np.ndarray,
    observation_mask: np.ndarray,
    training_reference_mean_original: np.ndarray,
    scale_id: str,
    placement_id: str,
    decoder_id: str,
    model_seed: int,
    k: int,
    prefix_sha256: str,
    service_manifest_identity_sha256: str,
    service_plan_identity_sha256: str,
    stage1_guidance_identity_sha256: str,
    ranking_sha256: str,
    split_identity_sha256: str,
    source_identity_sha256: str,
    sealed_holdout_index_sha256: str,
    validation_time_axis_sha256: str,
) -> dict[str, Any]:
    """Create one self-identifying in-memory prediction artifact.

    This convenience constructor is not an independent provenance verifier.
    Formal bundle construction still requires an external expected identity and
    a caller-supplied verifier for every artifact.
    """

    payloads = _snapshot_payloads(
        true_original,
        prediction_original,
        observation_mask,
        training_reference_mean_original,
    )
    metadata: dict[str, Any] = {
        "decoder_id": _label(decoder_id, label="decoder id"),
        "k": _positive_int(k, label="budget k"),
        "model_seed": _nonnegative_int(model_seed, label="model seed"),
        "partition": "validation",
        "payloads": prediction_payload_records(payloads),
        "placement_id": _label(placement_id, label="placement id"),
        "prediction_semantics": PREDICTION_SEMANTICS,
        "prefix_sha256": _sha256(prefix_sha256, label="prefix identity"),
        "ranking_sha256": _sha256(ranking_sha256, label="ranking identity"),
        "scale_id": _label(scale_id, label="scale id"),
        "schema": PREDICTION_ARTIFACT_SCHEMA,
        "scientific_result": True,
        "sealed_holdout_index_sha256": _sha256(
            sealed_holdout_index_sha256,
            label="sealed holdout index identity",
        ),
        "service_manifest_identity_sha256": _sha256(
            service_manifest_identity_sha256,
            label="service manifest identity",
        ),
        "service_plan_identity_sha256": _sha256(
            service_plan_identity_sha256,
            label="service plan identity",
        ),
        "source_identity_sha256": _sha256(source_identity_sha256, label="source identity"),
        "split_identity_sha256": _sha256(split_identity_sha256, label="split identity"),
        "stage1_guidance_identity_sha256": _sha256(
            stage1_guidance_identity_sha256,
            label="Stage 1 guidance identity",
        ),
        "validation_time_axis_sha256": _sha256(
            validation_time_axis_sha256,
            label="validation time-axis identity",
        ),
    }
    _reject_protected_payload(metadata)
    metadata["artifact_identity_sha256"] = canonical_sha256(metadata)
    return {
        "metadata": metadata,
        **{name: np.array(value, copy=True, order="C") for name, value in payloads.items()},
    }


_ARTIFACT_KEYS = {
    "metadata",
    "observation_mask",
    "prediction_original",
    "training_reference_mean_original",
    "true_original",
}
_ARTIFACT_METADATA_KEYS = {
    "artifact_identity_sha256",
    "decoder_id",
    "k",
    "model_seed",
    "partition",
    "payloads",
    "placement_id",
    "prediction_semantics",
    "prefix_sha256",
    "ranking_sha256",
    "scale_id",
    "schema",
    "scientific_result",
    "sealed_holdout_index_sha256",
    "service_manifest_identity_sha256",
    "service_plan_identity_sha256",
    "source_identity_sha256",
    "split_identity_sha256",
    "stage1_guidance_identity_sha256",
    "validation_time_axis_sha256",
}

_ARTIFACT_RECEIPT_KEYS = {
    "artifact_identity_sha256",
    "external_receipt_sha256",
    "k",
    "model_seed",
}
_ARTIFACT_RECEIPT_MANIFEST_KEYS = {
    "manifest_identity_sha256",
    "ordered_receipts",
    "partition",
    "schema",
    "verifier_identity_sha256",
}


def seal_artifact_receipt_manifest(
    ordered_receipts: Sequence[Mapping[str, Any]],
    *,
    verifier_identity_sha256: str,
) -> dict[str, Any]:
    """Seal externally produced receipt references for the canonical artifact matrix.

    This pure helper identifies the manifest bytes; it does not make them immutable.
    A production HPC driver must independently pin and stably read both the receipt
    manifest and the verifier implementation before invoking this producer.
    """

    if type(ordered_receipts) not in {list, tuple} or not ordered_receipts:
        raise ResampleBundleError("artifact receipt manifest must be a non-empty collection")
    verifier_sha = _sha256(verifier_identity_sha256, label="artifact verifier identity")
    normalized: list[dict[str, Any]] = []
    previous: tuple[int, int] | None = None
    seen_external_receipts: set[str] = set()
    for index, value in enumerate(ordered_receipts):
        record = _exact_dict(
            _freeze_json_mapping(value, label=f"artifact receipt {index}"),
            _ARTIFACT_RECEIPT_KEYS,
            label=f"artifact receipt {index}",
        )
        coordinate = (
            _positive_int(record["k"], label="receipt budget k"),
            _nonnegative_int(record["model_seed"], label="receipt model seed"),
        )
        if previous is not None and coordinate <= previous:
            raise ResampleBundleError("artifact receipts must be unique canonical coordinates")
        previous = coordinate
        artifact_sha = _sha256(
            record["artifact_identity_sha256"], label="receipt artifact identity"
        )
        external_sha = _sha256(record["external_receipt_sha256"], label="external receipt identity")
        if external_sha in seen_external_receipts:
            raise ResampleBundleError("external artifact receipt identities must be unique")
        seen_external_receipts.add(external_sha)
        normalized.append(
            {
                "artifact_identity_sha256": artifact_sha,
                "external_receipt_sha256": external_sha,
                "k": coordinate[0],
                "model_seed": coordinate[1],
            }
        )
    body: dict[str, Any] = {
        "ordered_receipts": normalized,
        "partition": "validation",
        "schema": ARTIFACT_RECEIPT_MANIFEST_SCHEMA,
        "verifier_identity_sha256": verifier_sha,
    }
    body["manifest_identity_sha256"] = canonical_sha256(
        {"domain": ARTIFACT_RECEIPT_MANIFEST_DOMAIN, "manifest": body}
    )
    return body


def _validated_artifact_receipt_manifest(
    value: Mapping[str, Any],
    *,
    ordered_coordinates: Sequence[tuple[int, int]],
    expected_artifact_identities: Mapping[tuple[int, int], str],
    expected_manifest_identity_sha256: str,
    expected_verifier_identity_sha256: str,
) -> tuple[dict[tuple[int, int], dict[str, Any]], str, str]:
    manifest = _exact_dict(
        _freeze_json_mapping(value, label="artifact receipt manifest"),
        _ARTIFACT_RECEIPT_MANIFEST_KEYS,
        label="artifact receipt manifest",
    )
    if (
        manifest["schema"] != ARTIFACT_RECEIPT_MANIFEST_SCHEMA
        or manifest["partition"] != "validation"
    ):
        raise ResampleBundleError("artifact receipt manifest scope differs")
    verifier_sha = _require_expected(
        manifest["verifier_identity_sha256"],
        expected_verifier_identity_sha256,
        label="artifact verifier implementation identity",
    )
    receipts = manifest["ordered_receipts"]
    if type(receipts) is not list or len(receipts) != len(ordered_coordinates):
        raise ResampleBundleError("artifact receipt manifest coverage differs")
    normalized: dict[tuple[int, int], dict[str, Any]] = {}
    seen_external_receipts: set[str] = set()
    for index, (raw, coordinate) in enumerate(zip(receipts, ordered_coordinates, strict=True)):
        record = _exact_dict(raw, _ARTIFACT_RECEIPT_KEYS, label=f"artifact receipt {index}")
        if (
            type(record["k"]) is not int
            or type(record["model_seed"]) is not int
            or (record["k"], record["model_seed"]) != coordinate
            or record["artifact_identity_sha256"] != expected_artifact_identities[coordinate]
        ):
            raise ResampleBundleError("artifact receipt coordinate or identity differs")
        _sha256(record["artifact_identity_sha256"], label="receipt artifact identity")
        external_sha = _sha256(record["external_receipt_sha256"], label="external receipt identity")
        if external_sha in seen_external_receipts:
            raise ResampleBundleError("external artifact receipt identities must be unique")
        seen_external_receipts.add(external_sha)
        normalized[coordinate] = dict(record)
    claimed_manifest_sha = _require_expected(
        manifest["manifest_identity_sha256"],
        expected_manifest_identity_sha256,
        label="artifact receipt manifest identity",
    )
    body = dict(manifest)
    del body["manifest_identity_sha256"]
    observed_manifest_sha = canonical_sha256(
        {"domain": ARTIFACT_RECEIPT_MANIFEST_DOMAIN, "manifest": body}
    )
    if observed_manifest_sha != claimed_manifest_sha:
        raise ResampleBundleError("artifact receipt manifest identity differs from content")
    return normalized, claimed_manifest_sha, verifier_sha


def _snapshot_and_verify_artifact(
    artifact: Mapping[str, Any],
    *,
    artifact_verifier: ArtifactVerifier,
    expected_artifact_identity_sha256: str,
    expected_external_receipt: Mapping[str, Any],
    expected_verifier_identity_sha256: str,
) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    if type(artifact) is not dict or set(artifact) != _ARTIFACT_KEYS:
        raise ResampleBundleError("prediction artifact differs from the frozen array schema")
    _reject_protected_payload(artifact)
    raw_metadata = artifact["metadata"]
    if type(raw_metadata) is not dict:
        raise ResampleBundleError("prediction artifact metadata must be a plain object")
    metadata = _freeze_json_mapping(raw_metadata, label="prediction artifact metadata")
    metadata = _exact_dict(metadata, _ARTIFACT_METADATA_KEYS, label="prediction metadata")
    if (
        metadata["schema"] != PREDICTION_ARTIFACT_SCHEMA
        or metadata["partition"] != "validation"
        or metadata["scientific_result"] is not True
        or metadata["prediction_semantics"] != PREDICTION_SEMANTICS
    ):
        raise ResampleBundleError("prediction artifact must be a scientific validation result")
    _label(metadata["scale_id"], label="scale id")
    _label(metadata["placement_id"], label="placement id")
    _label(metadata["decoder_id"], label="decoder id")
    _positive_int(metadata["k"], label="budget k")
    _nonnegative_int(metadata["model_seed"], label="model seed")
    for field, label in (
        ("prefix_sha256", "prefix identity"),
        ("ranking_sha256", "ranking identity"),
        ("sealed_holdout_index_sha256", "sealed holdout index identity"),
        ("service_manifest_identity_sha256", "service manifest identity"),
        ("service_plan_identity_sha256", "service plan identity"),
        ("source_identity_sha256", "source identity"),
        ("split_identity_sha256", "split identity"),
        ("stage1_guidance_identity_sha256", "Stage 1 guidance identity"),
        ("validation_time_axis_sha256", "validation time-axis identity"),
    ):
        _sha256(metadata[field], label=label)
    claimed = _require_expected(
        metadata["artifact_identity_sha256"],
        expected_artifact_identity_sha256,
        label="prediction artifact identity",
    )
    receipt = _exact_dict(
        _freeze_json_mapping(expected_external_receipt, label="expected external receipt"),
        _ARTIFACT_RECEIPT_KEYS,
        label="expected external receipt",
    )
    if (
        type(receipt["k"]) is not int
        or type(receipt["model_seed"]) is not int
        or receipt["k"] != metadata["k"]
        or receipt["model_seed"] != metadata["model_seed"]
        or receipt["artifact_identity_sha256"] != claimed
    ):
        raise ResampleBundleError("external receipt coordinate or artifact identity differs")
    _sha256(receipt["artifact_identity_sha256"], label="receipt artifact identity")
    _sha256(receipt["external_receipt_sha256"], label="external receipt identity")

    payloads = _snapshot_payloads(
        artifact["true_original"],
        artifact["prediction_original"],
        artifact["observation_mask"],
        artifact["training_reference_mean_original"],
    )
    expected_records = prediction_payload_records(payloads)
    _exact_json_equal(metadata["payloads"], expected_records, label="payload content records")
    body = dict(metadata)
    del body["artifact_identity_sha256"]
    if canonical_sha256(body) != claimed:
        raise ResampleBundleError("prediction artifact metadata/content identity differs")

    verifier_metadata = json.loads(canonical_json_bytes(metadata).decode("utf-8"))
    verifier_payloads: dict[str, np.ndarray] = {}
    for name, value in payloads.items():
        copied = np.array(value, copy=True, order="C")
        copied.setflags(write=False)
        verifier_payloads[name] = copied
    try:
        verifier_receipt = artifact_verifier(
            verifier_metadata,
            verifier_payloads,
            json.loads(canonical_json_bytes(receipt).decode("utf-8")),
        )
    except Exception as exc:
        raise ResampleBundleError("caller-supplied artifact verifier rejected an artifact") from exc
    result = _exact_dict(
        _freeze_json_mapping(verifier_receipt, label="artifact verifier receipt"),
        {
            "artifact_identity_sha256",
            "external_receipt_sha256",
            "schema",
            "verifier_identity_sha256",
        },
        label="artifact verifier receipt",
    )
    if (
        result["schema"] != ARTIFACT_VERIFIER_RECEIPT_SCHEMA
        or result["artifact_identity_sha256"] != claimed
        or result["artifact_identity_sha256"] != receipt["artifact_identity_sha256"]
        or result["external_receipt_sha256"] != receipt["external_receipt_sha256"]
        or result["verifier_identity_sha256"] != expected_verifier_identity_sha256
    ):
        raise ResampleBundleError("artifact verifier receipt differs from immutable expectations")
    for field in (
        "artifact_identity_sha256",
        "external_receipt_sha256",
        "verifier_identity_sha256",
    ):
        _sha256(result[field], label=f"artifact verifier receipt {field}")
    return metadata, payloads


def verify_validation_prediction_artifact(
    artifact: Mapping[str, Any],
    *,
    expected_artifact_identity_sha256: str,
    expected_external_receipt: Mapping[str, Any],
    expected_verifier_identity_sha256: str,
    artifact_verifier: ArtifactVerifier,
) -> str:
    """Verify one full prediction artifact and return its bound content identity.

    The callback receives canonical metadata, read-only copies of all four
    observation-indexed payloads, and one already manifest-validated external
    receipt.  It must return the exact four-field verifier receipt binding the
    artifact, external receipt, and independently expected verifier identity;
    a bare identity or boolean is never accepted.
    """

    if not callable(artifact_verifier):
        raise ResampleBundleError("an artifact verifier callback is required")
    metadata, _ = _snapshot_and_verify_artifact(
        artifact,
        artifact_verifier=artifact_verifier,
        expected_artifact_identity_sha256=expected_artifact_identity_sha256,
        expected_external_receipt=expected_external_receipt,
        expected_verifier_identity_sha256=expected_verifier_identity_sha256,
    )
    return metadata["artifact_identity_sha256"]


def _validated_model_seeds(
    value: Sequence[int],
    *,
    decoder_stochasticity: str,
) -> tuple[int, ...]:
    if decoder_stochasticity not in {STOCHASTIC_DECODER, DETERMINISTIC_DECODER}:
        raise ResampleBundleError("decoder stochasticity must use an explicit supported contract")
    if type(value) not in {list, tuple} or not value:
        raise ResampleBundleError("model-run coordinates must be a non-empty ordered collection")
    if any(type(item) is not int or item < 0 for item in value):
        raise ResampleBundleError("model seeds must be non-negative exact integers")
    seeds = tuple(value)
    if tuple(sorted(set(seeds))) != seeds:
        raise ResampleBundleError("model seeds must be unique and strictly increasing")
    if decoder_stochasticity == STOCHASTIC_DECODER and len(seeds) < 2:
        raise ResampleBundleError("stochastic decoder ensemble must contain at least two seeds")
    if decoder_stochasticity == DETERMINISTIC_DECODER and seeds != (0,):
        raise ResampleBundleError(
            "deterministic decoder requires exactly one canonical run coordinate model_seed=0"
        )
    return seeds


def _validated_requirements(value: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    if type(value) not in {list, tuple} or not value:
        raise ResampleBundleError("service requirements must be a non-empty ordered collection")
    normalized: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, raw in enumerate(value):
        if type(raw) is not dict:
            raise ResampleBundleError(f"service requirement {index} must be a plain object")
        record = _exact_dict(
            _freeze_json_mapping(raw, label=f"service requirement {index}"),
            {"direction", "metric", "threshold"},
            label=f"service requirement {index}",
        )
        metric = record["metric"]
        direction = record["direction"]
        threshold = record["threshold"]
        if type(metric) is not str or metric not in SERVICE_METRIC_NAMES or metric in seen:
            raise ResampleBundleError("service metrics must be unique approved metric names")
        required_direction = "at_least" if metric in AT_LEAST_METRICS else "at_most"
        if direction != required_direction:
            raise ResampleBundleError("service requirement direction contradicts metric semantics")
        if type(threshold) not in {int, float} or not math.isfinite(float(threshold)):
            raise ResampleBundleError("service requirement threshold must be a finite real")
        seen.add(metric)
        normalized.append({"direction": direction, "metric": metric, "threshold": float(threshold)})
    return normalized


_BLOCK_DEFINITION_KEYS = {
    "definition_source_partition",
    "n_nodes",
    "resampling_unit",
    "schema",
    "scheme",
    "spatial_base_draw_count",
    "spatial_cluster_expansion_order",
    "spatial_cluster_labels",
    "spatial_repeated_node_weighting",
    "time_block_construction",
    "time_block_length",
    "training_partition_identity_sha256",
    "validation_time_axis_sha256",
    "validation_time_axis_structure",
    "validation_observation_count",
    "valid_time_block_starts",
    "valid_time_block_starts_sha256",
    "valid_time_block_starts_source",
}
_RESAMPLE_PLAN_KEYS = {
    "base_draw_schedule_sha256",
    "block_definition",
    "block_definition_sha256",
    "cross_bundle_scope_sha256",
    "generator",
    "paired_across_all_budgets",
    "paired_across_bundles",
    "partition",
    "replicate_count",
    "resample_plan_sha256",
    "root_seed",
    "schema",
}


def _derived_schedule_identities(plan: Mapping[str, Any]) -> tuple[str, str]:
    schedule_sha = canonical_sha256(
        {
            "block_definition_sha256": plan["block_definition_sha256"],
            "domain": BASE_DRAW_SCHEDULE_DOMAIN,
            "generator": plan["generator"],
            "replicate_count": plan["replicate_count"],
            "root_seed": plan["root_seed"],
        }
    )
    scope_sha = canonical_sha256(
        {
            "base_draw_schedule_sha256": schedule_sha,
            "domain": CROSS_BUNDLE_SCOPE_DOMAIN,
        }
    )
    return schedule_sha, scope_sha


def seal_resample_plan(plan_body: Mapping[str, Any]) -> dict[str, Any]:
    """Seal a plan body after computing its nested block-definition identity."""

    plan = _freeze_json_mapping(plan_body, label="resample plan body")
    if "resample_plan_sha256" in plan:
        raise ResampleBundleError("unsealed plan body must not contain its own identity")
    block = plan.get("block_definition")
    if type(block) is not dict:
        raise ResampleBundleError("resample plan requires a block definition")
    block_sha = canonical_sha256(block)
    if plan.get("block_definition_sha256") != block_sha:
        raise ResampleBundleError("block definition identity differs from its content")
    schedule_sha, scope_sha = _derived_schedule_identities(plan)
    if plan.get("base_draw_schedule_sha256", schedule_sha) != schedule_sha:
        raise ResampleBundleError("base-draw schedule identity differs from its design")
    if plan.get("cross_bundle_scope_sha256", scope_sha) != scope_sha:
        raise ResampleBundleError("cross-bundle scope differs from its base-draw schedule")
    plan["base_draw_schedule_sha256"] = schedule_sha
    plan["cross_bundle_scope_sha256"] = scope_sha
    plan["resample_plan_sha256"] = canonical_sha256(plan)
    return plan


def _validated_resample_plan(
    value: Mapping[str, Any],
    *,
    expected_block_definition_sha256: str,
    expected_resample_plan_sha256: str,
    expected_cross_bundle_scope_sha256: str,
    expected_validation_time_axis_sha256: str,
    observation_count: int,
    n_nodes: int,
    minimum_replicate_count: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if type(value) is not dict:
        raise ResampleBundleError("resample plan must be a plain object")
    _reject_protected_payload(value)
    plan = _exact_dict(
        _freeze_json_mapping(value, label="resample plan"),
        _RESAMPLE_PLAN_KEYS,
        label="resample plan",
    )
    if (
        plan["schema"] != RESAMPLE_PLAN_SCHEMA
        or plan["partition"] != "validation"
        or plan["generator"] != GENERATOR
        or plan["paired_across_all_budgets"] is not True
        or plan["paired_across_bundles"] is not True
    ):
        raise ResampleBundleError("resample plan is not the frozen paired validation design")
    root_seed = _nonnegative_int(plan["root_seed"], label="resample root seed")
    if root_seed >= 2**63:
        raise ResampleBundleError("resample root seed exceeds signed int64 range")
    replicate_count = _positive_int(plan["replicate_count"], label="replicate count")
    if replicate_count < minimum_replicate_count:
        raise ResampleBundleError(
            "replicate count is insufficient for selector Bonferroni order statistics"
        )
    block = _exact_dict(
        plan["block_definition"],
        _BLOCK_DEFINITION_KEYS,
        label="block definition",
    )
    if block["schema"] != BLOCK_DEFINITION_SCHEMA:
        raise ResampleBundleError("block definition schema differs")
    if block["definition_source_partition"] != "training":
        raise ResampleBundleError("block definition must be frozen from training only")
    _sha256(
        block["training_partition_identity_sha256"],
        label="training partition identity",
    )
    scheme = block["scheme"]
    if type(scheme) is not str or scheme not in ALLOWED_RESAMPLING:
        raise ResampleBundleError("resampling scheme is unsupported")
    if block["resampling_unit"] != ALLOWED_RESAMPLING[scheme]:
        raise ResampleBundleError("resampling unit differs from its scheme")
    block_observation_count = _positive_int(
        block["validation_observation_count"],
        label="block-definition observation count",
    )
    block_node_count = _positive_int(
        block["n_nodes"],
        label="block-definition node count",
    )
    if block_observation_count != observation_count:
        raise ResampleBundleError("block definition observation count differs from artifacts")
    if block_node_count != n_nodes:
        raise ResampleBundleError("block definition node count differs from artifacts")
    _require_expected(
        block["validation_time_axis_sha256"],
        expected_validation_time_axis_sha256,
        label="validation time-axis identity",
    )
    time_axis = _validated_time_axis_structure(
        block["validation_time_axis_structure"],
        observation_count=observation_count,
        expected_identity_sha256=expected_validation_time_axis_sha256,
    )
    if block["validation_time_axis_sha256"] != time_axis["identity_sha256"]:
        raise ResampleBundleError("block time-axis identity differs from its sealed structure")

    uses_time = scheme in {
        "paired_moving_time_block_bootstrap",
        "paired_spatiotemporal_block_bootstrap",
    }
    uses_space = scheme in {
        "paired_spatial_block_bootstrap",
        "paired_spatiotemporal_block_bootstrap",
    }
    if uses_time:
        length = _positive_int(block["time_block_length"], label="time block length")
        if (
            length > observation_count
            or block["time_block_construction"] != TIME_BLOCK_CONSTRUCTION
        ):
            raise ResampleBundleError("continuous time-block definition is invalid")
        starts = block["valid_time_block_starts"]
        if (
            type(starts) is not list
            or not starts
            or any(type(item) is not int for item in starts)
            or starts != sorted(set(starts))
            or starts[0] < 0
            or starts[-1] + length > observation_count
        ):
            raise ResampleBundleError(
                "valid time-block starts must be unique no-wrap starts in canonical order"
            )
        observed_starts_sha = index_sha256(
            starts,
            domain="stage2_validation_valid_time_block_starts_v1",
        )
        if block["valid_time_block_starts_sha256"] != observed_starts_sha:
            raise ResampleBundleError("valid time-block start identity differs from content")
        if block["valid_time_block_starts_source"] != VALID_TIME_STARTS_SOURCE:
            raise ResampleBundleError(
                "valid time-block starts must come only from sealed time-axis metadata"
            )
        ticks = time_axis["ordered_time_ticks"]
        nominal_step = time_axis["nominal_step"]
        recomputed_starts = [
            start
            for start in range(observation_count - length + 1)
            if all(
                ticks[index + 1] - ticks[index] == nominal_step
                for index in range(start, start + length - 1)
            )
        ]
        if starts != recomputed_starts:
            raise ResampleBundleError(
                "valid time-block starts differ from all internally contiguous no-gap starts"
            )
    elif block["time_block_length"] is not None or block["time_block_construction"] is not None:
        raise ResampleBundleError("spatial-only resampling cannot declare time blocks")
    elif (
        block["valid_time_block_starts"] is not None
        or block["valid_time_block_starts_sha256"] is not None
        or block["valid_time_block_starts_source"] is not None
    ):
        raise ResampleBundleError("spatial-only resampling cannot declare time-block starts")

    if uses_space:
        labels = block["spatial_cluster_labels"]
        if (
            type(labels) is not list
            or len(labels) != n_nodes
            or any(type(item) is not int or item < 0 for item in labels)
        ):
            raise ResampleBundleError("spatial clusters must label every physical node")
        unique = sorted(set(labels))
        if unique != list(range(len(unique))) or not unique:
            raise ResampleBundleError("spatial cluster labels must be dense zero-based integers")
        base_count = _positive_int(
            block["spatial_base_draw_count"],
            label="spatial base draw count",
        )
        if base_count != len(unique):
            raise ResampleBundleError(
                "spatial block bootstrap must draw exactly one sample per frozen cluster"
            )
        if (
            block["spatial_cluster_expansion_order"] != SPATIAL_EXPANSION_ORDER
            or block["spatial_repeated_node_weighting"] != SPATIAL_REPEATED_NODE_WEIGHTING
        ):
            raise ResampleBundleError("spatial block multiplicity semantics differ")
    elif any(
        block[field] is not None
        for field in (
            "spatial_base_draw_count",
            "spatial_cluster_expansion_order",
            "spatial_cluster_labels",
            "spatial_repeated_node_weighting",
        )
    ):
        raise ResampleBundleError("time-only resampling cannot declare spatial clusters")

    block_body = dict(block)
    observed_block_sha = canonical_sha256(block_body)
    _require_expected(
        plan["block_definition_sha256"],
        expected_block_definition_sha256,
        label="block definition identity",
    )
    if plan["block_definition_sha256"] != observed_block_sha:
        raise ResampleBundleError("block definition identity differs from its content")
    schedule_sha, scope_sha = _derived_schedule_identities(plan)
    if plan["base_draw_schedule_sha256"] != schedule_sha:
        raise ResampleBundleError("base-draw schedule identity differs from the frozen design")
    if plan["cross_bundle_scope_sha256"] != scope_sha:
        raise ResampleBundleError("cross-bundle scope differs from the frozen schedule")
    _require_expected(
        scope_sha,
        expected_cross_bundle_scope_sha256,
        label="cross-bundle resample scope identity",
    )
    claimed_plan_sha = _require_expected(
        plan["resample_plan_sha256"],
        expected_resample_plan_sha256,
        label="resample plan identity",
    )
    plan_body = dict(plan)
    del plan_body["resample_plan_sha256"]
    if canonical_sha256(plan_body) != claimed_plan_sha:
        raise ResampleBundleError("resample plan identity differs from its content")
    return plan, block


def _counter_bounded(
    *,
    schedule_sha256: str,
    replicate_index: int,
    stream: str,
    counter: int,
    bound: int,
) -> int:
    """Version-stable rejection sampling from a SHA-256 counter stream."""

    if bound <= 0:
        raise ResampleBundleError("counter sampler bound must be positive")
    limit = 2**64 - (2**64 % bound)
    attempt = 0
    while True:
        digest = hashlib.sha256()
        digest.update(b"stage2_validation_resample_counter_v1\0")
        digest.update(bytes.fromhex(schedule_sha256))
        digest.update(struct.pack("<q", replicate_index))
        digest.update(stream.encode("ascii") + b"\0")
        digest.update(struct.pack("<q", counter))
        digest.update(struct.pack("<q", attempt))
        integer = int.from_bytes(digest.digest()[:8], "little", signed=False)
        if integer < limit:
            return integer % bound
        attempt += 1


def _base_draw(
    plan: Mapping[str, Any],
    block: Mapping[str, Any],
    *,
    replicate_index: int,
) -> tuple[dict[str, Any], np.ndarray | None, tuple[int, ...] | None]:
    scheme = block["scheme"]
    observation_count = block["validation_observation_count"]
    schedule_sha = plan["base_draw_schedule_sha256"]
    time_indices: np.ndarray | None = None
    time_starts: list[int] | None = None
    if scheme in {
        "paired_moving_time_block_bootstrap",
        "paired_spatiotemporal_block_bootstrap",
    }:
        block_length = block["time_block_length"]
        block_count = int(math.ceil(observation_count / block_length))
        valid_starts = block["valid_time_block_starts"]
        time_starts = [
            valid_starts[
                _counter_bounded(
                    schedule_sha256=schedule_sha,
                    replicate_index=replicate_index,
                    stream="time_block_start",
                    counter=index,
                    bound=len(valid_starts),
                )
            ]
            for index in range(block_count)
        ]
        time_indices = np.asarray(
            [start + offset for start in time_starts for offset in range(block_length)][
                :observation_count
            ],
            dtype="<i8",
        )

    spatial_draws: tuple[int, ...] | None = None
    if scheme in {
        "paired_spatial_block_bootstrap",
        "paired_spatiotemporal_block_bootstrap",
    }:
        cluster_count = len(set(block["spatial_cluster_labels"]))
        spatial_draws = tuple(
            _counter_bounded(
                schedule_sha256=schedule_sha,
                replicate_index=replicate_index,
                stream="spatial_cluster",
                counter=index,
                bound=cluster_count,
            )
            for index in range(block["spatial_base_draw_count"])
        )
    record: dict[str, Any] = {
        "replicate_index": replicate_index,
        "base_draw_schedule_sha256": schedule_sha,
        "spatial_cluster_draws": None if spatial_draws is None else list(spatial_draws),
        "time_block_starts": time_starts,
    }
    base_identity = canonical_sha256(
        {
            "base_draw": record,
            "domain": "stage2_validation_shared_base_draw_v1",
            "base_draw_schedule_sha256": schedule_sha,
        }
    )
    record["base_draw_sha256"] = base_identity
    return record, time_indices, spatial_draws


def _project_draw(
    *,
    ranking: tuple[int, ...],
    point: Mapping[str, Any],
    block: Mapping[str, Any],
    base_draw_sha256: str,
    projected_time_sha256: str,
    spatial_draws: tuple[int, ...] | None,
    observed_per_node: np.ndarray,
) -> tuple[np.ndarray, dict[str, Any]]:
    k = point["k"]
    time_identity = _sha256(projected_time_sha256, label="projected time-draw identity")

    selected_clusters: list[int] | None = None
    if spatial_draws is None:
        projected_nodes = np.arange(len(ranking), dtype="<i8")
    else:
        labels = block["spatial_cluster_labels"]
        selected_clusters = list(spatial_draws)
        expanded: list[int] = []
        for cluster in selected_clusters:
            expanded.extend(node for node, label in enumerate(labels) if label == cluster)
        projected_nodes = np.asarray(expanded, dtype="<i8")
    if projected_nodes.size == 0:
        raise ResampleBundleError("an all-node budget projection is empty")
    if (
        type(observed_per_node) is not np.ndarray
        or observed_per_node.dtype != np.dtype("<i8")
        or observed_per_node.shape != (len(ranking),)
    ):
        raise ResampleBundleError("projected observation sufficient statistic differs")
    effective_observations = int(np.sum(observed_per_node[projected_nodes], dtype=np.int64))
    if effective_observations <= 0:
        raise ResampleBundleError("an all-node budget projection has no observed validation target")
    retained = set(ranking[:k])
    retained_nodes = np.asarray(
        [node for node in projected_nodes.tolist() if node in retained],
        dtype="<i8",
    )
    retained_substitution_count = int(np.sum(observed_per_node[retained_nodes], dtype=np.int64))

    spatial_identity = canonical_sha256(
        {
            "domain": "stage2_validation_projected_spatial_cluster_draw_v1",
            "selected_clusters": selected_clusters,
        }
    )
    node_identity = index_sha256(
        projected_nodes,
        domain="stage2_validation_projected_target_node_draw_v1",
    )
    record: dict[str, Any] = {
        "base_draw_sha256": base_draw_sha256,
        "effective_observed_retained_substitution_count": retained_substitution_count,
        "effective_observed_target_count": effective_observations,
        "effective_target_node_draw_count": int(projected_nodes.size),
        "evaluation_domain": PRIMARY_SERVICE_DOMAIN,
        "k": k,
        "projected_spatial_cluster_draw_sha256": spatial_identity,
        "projected_target_node_draw_sha256": node_identity,
        "projected_time_draw_sha256": time_identity,
        "retained_prefix_sha256": point["prefix_sha256"],
        "selected_spatial_cluster_draw_count": (
            None if selected_clusters is None else len(selected_clusters)
        ),
    }
    record["projection_identity_sha256"] = canonical_sha256(
        {
            "domain": "stage2_validation_budget_projection_v1",
            "projection": record,
        }
    )
    return projected_nodes, record


def _service_metrics(
    true: np.ndarray,
    prediction: np.ndarray,
    mask: np.ndarray,
    reference: np.ndarray,
    *,
    time_indices: np.ndarray,
    node_indices: np.ndarray,
) -> dict[str, float]:
    """Recompute the approved original-unit service metrics on one exact draw."""

    target = true[np.ix_(time_indices, node_indices)]
    estimate = prediction[np.ix_(time_indices, node_indices)]
    target_mask = mask[np.ix_(time_indices, node_indices)]
    observed_per_node = np.sum(target_mask, axis=0, dtype=np.int64)
    evaluable = observed_per_node > 0
    if not np.any(evaluable):
        raise ResampleBundleError("service metric draw has no observed target")
    safe_target = np.where(target_mask, target, 0.0)
    centered = np.where(target_mask, target - reference[node_indices][None, :], 0.0)
    residual = np.where(target_mask, estimate - safe_target, 0.0)
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        ss_res_all = np.sum(residual**2, axis=0)
        ss_tot_all = np.sum(centered**2, axis=0)
        ss_res = ss_res_all[evaluable]
        ss_tot = ss_tot_all[evaluable]
        per_node_r2 = 1.0 - ss_res / (ss_tot + R2_EPSILON)
        pooled_r2 = 1.0 - float(np.sum(ss_res)) / (float(np.sum(ss_tot)) + R2_EPSILON)
        node_rmse = np.sqrt(ss_res / observed_per_node[evaluable])
        node_mae = np.sum(np.abs(residual), axis=0)[evaluable] / observed_per_node[evaluable]
        tail_count = max(1, int(math.ceil(0.10 * int(np.sum(evaluable)))))
        target_observation_count = int(np.sum(observed_per_node))
        metrics = {
            "r2_mean": float(np.mean(per_node_r2)),
            "r2_median": float(np.median(per_node_r2)),
            "r2_pooled": float(pooled_r2),
            "negative_r2_fraction": float(np.mean(per_node_r2 < 0.0)),
            "rmse_original": float(np.sqrt(np.sum(ss_res) / target_observation_count)),
            "mae_original": float(np.sum(np.abs(residual)) / target_observation_count),
            "worst_decile_rmse_original": float(np.mean(np.sort(node_rmse)[-tail_count:])),
            "worst_decile_mae_original": float(np.mean(np.sort(node_mae)[-tail_count:])),
        }
    if set(metrics) != set(SERVICE_METRIC_NAMES) or any(
        not math.isfinite(value) for value in metrics.values()
    ):
        raise ResampleBundleError("service metric recomputation produced a non-finite value")
    return metrics


def _metrics_from_sufficient_statistics(
    observed_per_node: np.ndarray,
    ss_tot_per_node: np.ndarray,
    ss_res_per_node: np.ndarray,
    abs_res_per_node: np.ndarray,
    *,
    node_indices: np.ndarray,
) -> dict[str, float]:
    """Compute service metrics from time-reduced per-node sufficient statistics.

    ``node_indices`` intentionally permits repeated physical nodes.  Selecting
    the one-dimensional sufficient statistics with those repeated indices is
    exactly the documented spatial-cluster multiplicity convention, without
    materializing a sampled ``T x N`` truth/prediction/mask matrix.
    """

    observed = observed_per_node[node_indices]
    evaluable = observed > 0
    if not np.any(evaluable):
        raise ResampleBundleError("service metric draw has no observed target")
    ss_tot = ss_tot_per_node[node_indices][evaluable]
    ss_res = ss_res_per_node[node_indices][evaluable]
    abs_res = abs_res_per_node[node_indices][evaluable]
    observed = observed[evaluable]
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        per_node_r2 = 1.0 - ss_res / (ss_tot + R2_EPSILON)
        pooled_r2 = 1.0 - float(np.sum(ss_res)) / (float(np.sum(ss_tot)) + R2_EPSILON)
        node_rmse = np.sqrt(ss_res / observed)
        node_mae = abs_res / observed
        tail_count = max(1, int(math.ceil(0.10 * int(np.sum(evaluable)))))
        target_observation_count = int(np.sum(observed, dtype=np.int64))
        metrics = {
            "r2_mean": float(np.mean(per_node_r2)),
            "r2_median": float(np.median(per_node_r2)),
            "r2_pooled": float(pooled_r2),
            "negative_r2_fraction": float(np.mean(per_node_r2 < 0.0)),
            "rmse_original": float(np.sqrt(np.sum(ss_res) / target_observation_count)),
            "mae_original": float(np.sum(abs_res) / target_observation_count),
            "worst_decile_rmse_original": float(np.mean(np.sort(node_rmse)[-tail_count:])),
            "worst_decile_mae_original": float(np.mean(np.sort(node_mae)[-tail_count:])),
        }
    if set(metrics) != set(SERVICE_METRIC_NAMES) or any(
        not math.isfinite(value) for value in metrics.values()
    ):
        raise ResampleBundleError(
            "service metric sufficient statistics produced a non-finite value"
        )
    return metrics


def _all_nodes_prediction(
    prediction: np.ndarray,
    true: np.ndarray,
    mask: np.ndarray,
    *,
    retained_nodes: Sequence[int],
) -> np.ndarray:
    """Apply the formal all-node service convention for one sensor budget."""

    adjusted = np.array(prediction, dtype="<f8", copy=True, order="C")
    selected = np.asarray(retained_nodes, dtype="<i8")
    if selected.size:
        adjusted[:, selected] = np.where(
            mask[:, selected],
            true[:, selected],
            adjusted[:, selected],
        )
    return adjusted


def _mean(values: Sequence[float]) -> float:
    result = float(math.fsum(values) / len(values))
    if not math.isfinite(result):
        raise ResampleBundleError("fixed-seed metric mean is non-finite")
    return result


def _population_sd(values: Sequence[float]) -> float:
    mean = _mean(values)
    result = float(math.sqrt(math.fsum((value - mean) ** 2 for value in values) / len(values)))
    if not math.isfinite(result):
        raise ResampleBundleError("fixed-seed metric dispersion is non-finite")
    return result


def evaluation_identity_collection_sha256(points: Sequence[Mapping[str, Any]]) -> str:
    records: list[dict[str, Any]] = []
    for point in points:
        records.append(
            {
                "k": point["k"],
                "ordered_evaluation_identity_sha256s": list(
                    point["ordered_evaluation_identity_sha256s"]
                ),
            }
        )
    return canonical_sha256(
        {
            "budget_evaluation_references": records,
            "domain": "ordered_validation_evaluation_identity_collection_v1",
        }
    )


def _expected_identity_map(
    value: Mapping[tuple[int, int], str],
    *,
    coordinates: set[tuple[int, int]],
) -> dict[tuple[int, int], str]:
    if type(value) is not dict or set(value) != coordinates:
        raise ResampleBundleError(
            "expected artifact identities must exactly cover every budget x seed coordinate"
        )
    normalized: dict[tuple[int, int], str] = {}
    for key, identity in value.items():
        if type(key) is not tuple or len(key) != 2 or any(type(item) is not int for item in key):
            raise ResampleBundleError("expected artifact identity keys must be exact (k, seed)")
        normalized[key] = _sha256(identity, label=f"expected artifact identity {key}")
    return normalized


def _build_package(
    artifacts: Sequence[Mapping[str, Any]],
    *,
    ranking: Sequence[int] | np.ndarray,
    K_op: int,
    deployable_capacity: int,
    requirements: Sequence[Mapping[str, Any]],
    model_seeds: Sequence[int],
    decoder_stochasticity: str,
    resample_plan: Mapping[str, Any],
    artifact_verifier: ArtifactVerifier,
    artifact_receipt_manifest: Mapping[str, Any],
    expected_artifact_identities: Mapping[tuple[int, int], str],
    expected_artifact_receipt_manifest_sha256: str,
    expected_artifact_verifier_identity_sha256: str,
    expected_service_manifest_identity_sha256: str,
    expected_service_plan_identity_sha256: str,
    expected_stage1_guidance_identity_sha256: str,
    expected_ranking_sha256: str,
    expected_split_identity_sha256: str,
    expected_source_identity_sha256: str,
    expected_sealed_holdout_index_sha256: str,
    expected_block_definition_sha256: str,
    expected_resample_plan_sha256: str,
    expected_cross_bundle_scope_sha256: str,
    expected_evaluation_identity_collection_sha256: str,
    expected_validation_time_axis_sha256: str,
) -> dict[str, Any]:
    if not callable(artifact_verifier):
        raise ResampleBundleError("an artifact verifier callback is required")
    complete = _normalized_ranking(ranking)
    points = formal_budget_grid(
        complete,
        K_op=K_op,
        deployable_capacity=deployable_capacity,
    )
    seeds = _validated_model_seeds(
        model_seeds,
        decoder_stochasticity=decoder_stochasticity,
    )
    normalized_requirements = _validated_requirements(requirements)
    coordinates = {(point["k"], seed) for point in points for seed in seeds}
    expected_identities = _expected_identity_map(
        expected_artifact_identities,
        coordinates=coordinates,
    )
    if type(artifacts) not in {list, tuple} or len(artifacts) != len(coordinates):
        raise ResampleBundleError("artifacts must completely cover the formal budget x seed design")
    ordered_coordinates = [(point["k"], seed) for point in points for seed in seeds]
    artifact_receipts, artifact_receipt_manifest_sha, artifact_verifier_sha = (
        _validated_artifact_receipt_manifest(
            artifact_receipt_manifest,
            ordered_coordinates=ordered_coordinates,
            expected_artifact_identities=expected_identities,
            expected_manifest_identity_sha256=expected_artifact_receipt_manifest_sha256,
            expected_verifier_identity_sha256=expected_artifact_verifier_identity_sha256,
        )
    )
    observed_coordinates: list[tuple[object, object]] = []
    for artifact in artifacts:
        if type(artifact) is not dict or type(artifact.get("metadata")) is not dict:
            raise ResampleBundleError("prediction artifact is not a plain in-memory artifact")
        observed_coordinates.append(
            (artifact["metadata"].get("k"), artifact["metadata"].get("model_seed"))
        )
    if observed_coordinates != ordered_coordinates:
        raise ResampleBundleError(
            "artifacts must use canonical budget-major, fixed-seed-minor order"
        )

    ranking_sha = index_sha256(complete, domain=COMPLETE_RANKING_DOMAIN)
    _require_expected(ranking_sha, expected_ranking_sha256, label="ranking identity")
    shared_expectations = {
        "ranking_sha256": expected_ranking_sha256,
        "sealed_holdout_index_sha256": expected_sealed_holdout_index_sha256,
        "service_manifest_identity_sha256": expected_service_manifest_identity_sha256,
        "service_plan_identity_sha256": expected_service_plan_identity_sha256,
        "source_identity_sha256": expected_source_identity_sha256,
        "split_identity_sha256": expected_split_identity_sha256,
        "stage1_guidance_identity_sha256": expected_stage1_guidance_identity_sha256,
        "validation_time_axis_sha256": expected_validation_time_axis_sha256,
    }
    for field, expected in shared_expectations.items():
        _sha256(expected, label=f"expected {field}")

    verified: dict[tuple[int, int], tuple[dict[str, Any], dict[str, np.ndarray]]] = {}
    scale_id: str | None = None
    placement_id: str | None = None
    decoder_id: str | None = None
    common_true: np.ndarray | None = None
    common_mask: np.ndarray | None = None
    common_reference: np.ndarray | None = None
    common_records: dict[str, Any] | None = None
    point_by_k = {point["k"]: point for point in points}
    for artifact in artifacts:
        raw_meta = artifact["metadata"]
        coordinate = (raw_meta.get("k"), raw_meta.get("model_seed"))
        if coordinate not in expected_identities or coordinate in verified:
            raise ResampleBundleError("artifact coordinate is duplicate or outside budget x seed")
        metadata, payloads = _snapshot_and_verify_artifact(
            artifact,
            artifact_verifier=artifact_verifier,
            expected_artifact_identity_sha256=expected_identities[coordinate],
            expected_external_receipt=artifact_receipts[coordinate],
            expected_verifier_identity_sha256=artifact_verifier_sha,
        )
        k, seed = coordinate
        if type(k) is not int or type(seed) is not int:
            raise ResampleBundleError("artifact coordinate types differ from the contract")
        if metadata["prefix_sha256"] != point_by_k[k]["prefix_sha256"]:
            raise ResampleBundleError("artifact prefix differs from the complete ranking")
        for field, expected in shared_expectations.items():
            if metadata[field] != expected:
                raise ResampleBundleError(f"artifact {field} differs from its expectation")
        if scale_id is None:
            scale_id = metadata["scale_id"]
            placement_id = metadata["placement_id"]
            decoder_id = metadata["decoder_id"]
        elif (
            metadata["scale_id"] != scale_id
            or metadata["placement_id"] != placement_id
            or metadata["decoder_id"] != decoder_id
        ):
            raise ResampleBundleError("artifacts mix scale, placement, or decoder bundles")

        invariant_records = {
            name: metadata["payloads"][name]
            for name in (
                "observation_mask",
                "training_reference_mean_original",
                "true_original",
            )
        }
        if common_records is None:
            common_records = invariant_records
            common_true = payloads["true_original"]
            common_mask = payloads["observation_mask"]
            common_reference = payloads["training_reference_mean_original"]
        else:
            _exact_json_equal(
                invariant_records,
                common_records,
                label="shared truth/mask/reference content records",
            )
            assert common_true is not None and common_mask is not None
            assert common_reference is not None
            if (
                not np.array_equal(payloads["true_original"], common_true)
                or not np.array_equal(payloads["observation_mask"], common_mask)
                or not np.array_equal(
                    payloads["training_reference_mean_original"],
                    common_reference,
                )
            ):
                raise ResampleBundleError("shared truth/mask/reference payloads differ")
        verified[coordinate] = (metadata, payloads)
    if set(verified) != coordinates:
        raise ResampleBundleError("artifact matrix is incomplete")
    assert common_true is not None and common_mask is not None and common_reference is not None
    assert scale_id is not None and placement_id is not None and decoder_id is not None

    family_size = len(points) * len(normalized_requirements)
    minimum_replicates = math.ceil(Fraction(family_size, 1) / FAMILYWISE_ALPHA) - 1
    plan, block = _validated_resample_plan(
        resample_plan,
        expected_block_definition_sha256=expected_block_definition_sha256,
        expected_resample_plan_sha256=expected_resample_plan_sha256,
        expected_cross_bundle_scope_sha256=expected_cross_bundle_scope_sha256,
        expected_validation_time_axis_sha256=expected_validation_time_axis_sha256,
        observation_count=common_true.shape[0],
        n_nodes=len(complete),
        minimum_replicate_count=minimum_replicates,
    )

    metric_index = {name: index for index, name in enumerate(SERVICE_METRIC_NAMES)}
    replicate_count = plan["replicate_count"]
    observation_count, node_count = common_true.shape
    full_nodes = np.arange(node_count, dtype="<i8")
    mask_as_int = np.asarray(common_mask, dtype="<i8")
    full_observed_per_node = np.sum(mask_as_int, axis=0, dtype=np.int64)
    centered_squared = np.where(
        common_mask,
        (common_true - common_reference[None, :]) ** 2,
        0.0,
    )
    full_ss_tot_per_node = np.sum(centered_squared, axis=0)

    # Freeze every paired base draw once.  The dense R x T multiplicity matrix is
    # independent of budgets and model seeds; it replaces the former R x B x S
    # materialization of sampled T x N truth/prediction/mask matrices.
    time_multiplicity = np.empty((replicate_count, observation_count), dtype="<i8")
    bootstrap_observed_per_node = np.empty((replicate_count, node_count), dtype="<i8")
    projected_node_draws: list[list[np.ndarray]] = []
    replicate_ids: list[str] = []
    projection_records: list[dict[str, Any]] = []
    for replicate_index in range(replicate_count):
        base_record, time_indices, spatial_draws = _base_draw(
            plan,
            block,
            replicate_index=replicate_index,
        )
        if time_indices is None:
            draw_time = np.arange(observation_count, dtype="<i8")
        else:
            draw_time = time_indices
        multiplicity = np.bincount(draw_time, minlength=observation_count).astype("<i8", copy=False)
        time_multiplicity[replicate_index, :] = multiplicity
        observed_per_node = np.asarray(multiplicity @ mask_as_int, dtype="<i8")
        bootstrap_observed_per_node[replicate_index, :] = observed_per_node
        projected_time_sha = index_sha256(
            draw_time,
            domain="stage2_validation_projected_time_draw_v1",
        )
        replicate_node_draws: list[np.ndarray] = []
        budget_projection_records: list[dict[str, Any]] = []
        for point in points:
            node_draw, projection_record = _project_draw(
                ranking=complete,
                point=point,
                block=block,
                base_draw_sha256=base_record["base_draw_sha256"],
                projected_time_sha256=projected_time_sha,
                spatial_draws=spatial_draws,
                observed_per_node=observed_per_node,
            )
            replicate_node_draws.append(node_draw)
            budget_projection_records.append(projection_record)
        replicate_id = canonical_sha256(
            {
                "base_draw_sha256": base_record["base_draw_sha256"],
                "base_draw_schedule_sha256": plan["base_draw_schedule_sha256"],
                "domain": "paired_validation_bootstrap_replicate_v1",
                "replicate_index": replicate_index,
            }
        )
        replicate_ids.append(replicate_id)
        projected_node_draws.append(replicate_node_draws)
        projection_records.append(
            {
                "base_draw": base_record,
                "base_draw_sha256": base_record["base_draw_sha256"],
                "ordered_budget_projections": budget_projection_records,
                "replicate_id": replicate_id,
            }
        )

    bootstrap_ss_tot_per_node = time_multiplicity @ centered_squared
    seed_metric_tensor = np.empty(
        (replicate_count, len(points), len(seeds), len(SERVICE_METRIC_NAMES)),
        dtype="<f8",
    )
    point_seed_metrics: list[list[dict[str, float]]] = [[] for _ in points]
    for budget_index, point in enumerate(points):
        retained_nodes = np.asarray(complete[: point["k"]], dtype="<i8")
        for seed_index, seed in enumerate(seeds):
            prediction = verified[(point["k"], seed)][1]["prediction_original"]
            residual = np.where(common_mask, prediction - common_true, 0.0)
            if retained_nodes.size:
                residual[:, retained_nodes] = 0.0
            squared_residual = residual**2
            absolute_residual = np.abs(residual)
            point_metric = _metrics_from_sufficient_statistics(
                full_observed_per_node,
                full_ss_tot_per_node,
                np.sum(squared_residual, axis=0),
                np.sum(absolute_residual, axis=0),
                node_indices=full_nodes,
            )
            point_seed_metrics[budget_index].append(point_metric)
            bootstrap_ss_res_per_node = time_multiplicity @ squared_residual
            bootstrap_abs_res_per_node = time_multiplicity @ absolute_residual
            for replicate_index in range(replicate_count):
                metric = _metrics_from_sufficient_statistics(
                    bootstrap_observed_per_node[replicate_index],
                    bootstrap_ss_tot_per_node[replicate_index],
                    bootstrap_ss_res_per_node[replicate_index],
                    bootstrap_abs_res_per_node[replicate_index],
                    node_indices=projected_node_draws[replicate_index][budget_index],
                )
                seed_metric_tensor[replicate_index, budget_index, seed_index, :] = [
                    metric[name] for name in SERVICE_METRIC_NAMES
                ]

    point_metrics_by_budget: list[dict[str, float]] = []
    point_seed_sd_by_budget: list[dict[str, Any]] = []
    for point, per_seed in zip(points, point_seed_metrics, strict=True):
        point_metrics_by_budget.append(
            {name: _mean([item[name] for item in per_seed]) for name in SERVICE_METRIC_NAMES}
        )
        point_seed_sd_by_budget.append(
            {
                "k": point["k"],
                "metrics": {
                    name: _population_sd([item[name] for item in per_seed])
                    for name in SERVICE_METRIC_NAMES
                },
            }
        )

    all_metric_tensor: list[list[list[float]]] = []
    seed_sd_tensor: list[list[list[float]]] = []
    selector_tensor: list[list[list[float]]] = []
    for replicate_index in range(replicate_count):
        replicate_all_budgets: list[list[float]] = []
        replicate_seed_sd_budgets: list[list[float]] = []
        replicate_requirement_budgets: list[list[float]] = []
        for budget_index in range(len(points)):
            all_values = [
                _mean(seed_metric_tensor[replicate_index, budget_index, :, metric].tolist())
                for metric in range(len(SERVICE_METRIC_NAMES))
            ]
            replicate_all_budgets.append(all_values)
            replicate_seed_sd_budgets.append(
                [
                    _population_sd(
                        seed_metric_tensor[replicate_index, budget_index, :, metric].tolist()
                    )
                    for metric in range(len(SERVICE_METRIC_NAMES))
                ]
            )
            replicate_requirement_budgets.append(
                [all_values[metric_index[item["metric"]]] for item in normalized_requirements]
            )
        all_metric_tensor.append(replicate_all_budgets)
        seed_sd_tensor.append(replicate_seed_sd_budgets)
        selector_tensor.append(replicate_requirement_budgets)

    if len(set(replicate_ids)) != len(replicate_ids):
        raise ResampleBundleError("paired replicate identities are not unique")
    budget_points: list[dict[str, Any]] = []
    for point, point_metrics in zip(points, point_metrics_by_budget, strict=True):
        evaluation_ids = [
            verified[(point["k"], seed)][0]["artifact_identity_sha256"] for seed in seeds
        ]
        budget_points.append(
            {
                "k": point["k"],
                "ordered_evaluation_identity_sha256s": evaluation_ids,
                "point_metrics": point_metrics,
                "prefix_sha256": point["prefix_sha256"],
                "realized_n_s_over_K_op": point["realized_n_s_over_K_op"],
                "realized_q": point["realized_q"],
            }
        )
    evaluation_collection_sha = evaluation_identity_collection_sha256(budget_points)
    _require_expected(
        evaluation_collection_sha,
        expected_evaluation_identity_collection_sha256,
        label="ordered evaluation identity collection",
    )

    bundle: dict[str, Any] = {
        "K_op": K_op,
        "bootstrap_metric_tensor": {
            "axis_order": list(TENSOR_AXIS_ORDER),
            "metric_names": [item["metric"] for item in normalized_requirements],
            "shape": [plan["replicate_count"], len(points), len(normalized_requirements)],
            "values": selector_tensor,
        },
        "budget_design": {
            "mode": FORMAL_BUDGET_DESIGN,
            "n_s_over_K_op_grid": list(FORMAL_K_RATIO_GRID),
            "q_grid": list(FORMAL_Q_GRID),
            "rounding_policy": BUDGET_ROUNDING_POLICY,
        },
        "budget_points": budget_points,
        "decoder_id": decoder_id,
        "deployable_capacity": deployable_capacity,
        "n_nodes": len(complete),
        "ordered_evaluation_identity_collection_sha256": evaluation_collection_sha,
        "partition": "validation",
        "placement_id": placement_id,
        "ranking": list(complete),
        "ranking_sha256": ranking_sha,
        "requirements": normalized_requirements,
        "resampling": {
            "block_definition_sha256": plan["block_definition_sha256"],
            "paired_across_all_budgets": True,
            "replicate_count": plan["replicate_count"],
            "replicate_ids": replicate_ids,
            "replicate_ids_sha256": canonical_sha256(
                {
                    "domain": "paired_validation_bootstrap_replicate_ids_v1",
                    "ids": replicate_ids,
                }
            ),
            "resample_plan_sha256": plan["resample_plan_sha256"],
            "resampling_unit": block["resampling_unit"],
            "scheme": block["scheme"],
            "seed_estimand": SEED_ESTIMAND,
        },
        "scale_id": scale_id,
        "schema": BUNDLE_SCHEMA,
        "sealed_holdout_index_sha256": expected_sealed_holdout_index_sha256,
        "service_manifest_identity_sha256": expected_service_manifest_identity_sha256,
        "service_plan_identity_sha256": expected_service_plan_identity_sha256,
        "source_identity_sha256": expected_source_identity_sha256,
        "split_identity_sha256": expected_split_identity_sha256,
        "stage1_guidance_identity_sha256": expected_stage1_guidance_identity_sha256,
    }
    bundle["bundle_identity_sha256"] = canonical_sha256(bundle)

    evidence: dict[str, Any] = {
        "artifact_receipt_manifest_sha256": artifact_receipt_manifest_sha,
        "artifact_verifier_identity_sha256": artifact_verifier_sha,
        "base_draw_schedule_sha256": plan["base_draw_schedule_sha256"],
        "block_definition_sha256": plan["block_definition_sha256"],
        "bootstrap_all_service_metric_tensor": {
            "axis_order": list(ALL_METRIC_TENSOR_AXIS_ORDER),
            "metric_names": list(SERVICE_METRIC_NAMES),
            "shape": [plan["replicate_count"], len(points), len(SERVICE_METRIC_NAMES)],
            "values": all_metric_tensor,
        },
        "bootstrap_seed_metric_population_sd_tensor": {
            "axis_order": list(ALL_METRIC_TENSOR_AXIS_ORDER),
            "metric_names": list(SERVICE_METRIC_NAMES),
            "shape": [plan["replicate_count"], len(points), len(SERVICE_METRIC_NAMES)],
            "values": seed_sd_tensor,
        },
        "bundle_identity_sha256": bundle["bundle_identity_sha256"],
        "cross_bundle_scope_sha256": plan["cross_bundle_scope_sha256"],
        "decoder_stochasticity": decoder_stochasticity,
        "metric_computation": {
            "coordinate_count": len(points) * len(seeds),
            "full_matrix_draw_materialization_count": 0,
            "legacy_service_metrics_main_loop_call_count": 0,
            "per_coordinate_bootstrap_sufficient_statistic_shape": [
                replicate_count,
                node_count,
            ],
            "scheme": "time_multiplicity_per_node_sufficient_statistics_v1",
            "time_multiplicity_shape": [replicate_count, observation_count],
        },
        "model_run_coordinate_semantics": (
            "model_seed_is_schema_coordinate_only_not_a_random_repeat"
            if decoder_stochasticity == DETERMINISTIC_DECODER
            else "model_seed_identifies_a_frozen_stochastic_training_run"
        ),
        "model_seed_order": list(seeds),
        "partition": "validation",
        "point_seed_metric_population_sd": point_seed_sd_by_budget,
        "primary_service_domain": PRIMARY_SERVICE_DOMAIN,
        "resample_projection_records": projection_records,
        "resample_plan_sha256": plan["resample_plan_sha256"],
        "schema": CONSTRUCTION_EVIDENCE_SCHEMA,
        "seed_dispersion_estimand": (
            SEED_DISPERSION_ESTIMAND
            if decoder_stochasticity == STOCHASTIC_DECODER
            else DETERMINISTIC_DISPERSION
        ),
        "seed_dispersion_applicability": (
            SEED_DISPERSION_ESTIMAND
            if decoder_stochasticity == STOCHASTIC_DECODER
            else DETERMINISTIC_DISPERSION
        ),
        "seed_dispersion_values_are_structural_zero": decoder_stochasticity
        == DETERMINISTIC_DECODER,
        "seed_estimand": SEED_ESTIMAND,
        "selector_seed_estimand_bridge": (
            "fixed_seed_ensemble_mean_is_the_singleton_deterministic_run;"
            "the_model_run_axis_is_not_a_bootstrap_axis"
            if decoder_stochasticity == DETERMINISTIC_DECODER
            else "fixed_seed_ensemble_mean_over_frozen_stochastic_training_runs;"
            "the_model_seed_axis_is_not_a_bootstrap_axis"
        ),
        "spatial_repeated_node_weighting": block["spatial_repeated_node_weighting"],
        "validation_time_axis_sha256": expected_validation_time_axis_sha256,
    }
    evidence["evidence_identity_sha256"] = canonical_sha256(evidence)
    package = {
        "bundle": bundle,
        "construction_evidence": evidence,
        "schema": PACKAGE_SCHEMA,
    }
    _reject_protected_payload(package)
    canonical_json_bytes(package)
    return package


def build_validation_curve_resample_package(
    artifacts: Sequence[Mapping[str, Any]],
    **contract: Any,
) -> dict[str, Any]:
    """Build the selector bundle plus non-selector construction evidence."""

    return _build_package(artifacts, **contract)


def build_validation_curve_resample_bundle(
    artifacts: Sequence[Mapping[str, Any]],
    **contract: Any,
) -> dict[str, Any]:
    """Build only the exact selector input schema."""

    package = _build_package(artifacts, **contract)
    return json.loads(canonical_json_bytes(package["bundle"]).decode("utf-8"))


def verify_validation_curve_resample_bundle(
    bundle: Mapping[str, Any],
    artifacts: Sequence[Mapping[str, Any]],
    *,
    expected_bundle_identity_sha256: str,
    **contract: Any,
) -> None:
    """Recompute the complete bundle and reject semantic or canonical drift."""

    observed = _freeze_json_mapping(bundle, label="validation curve resample bundle")
    expected = build_validation_curve_resample_bundle(artifacts, **contract)
    _require_expected(
        observed.get("bundle_identity_sha256"),
        expected_bundle_identity_sha256,
        label="bundle identity",
    )
    if observed != expected:
        raise ResampleBundleError("validation curve resample bundle differs from recomputation")


def verify_validation_curve_resample_package(
    package: Mapping[str, Any],
    artifacts: Sequence[Mapping[str, Any]],
    *,
    expected_bundle_identity_sha256: str,
    expected_construction_evidence_identity_sha256: str,
    **contract: Any,
) -> None:
    """Recompute both selector input and its construction evidence."""

    observed = _freeze_json_mapping(package, label="validation curve resample package")
    expected = build_validation_curve_resample_package(artifacts, **contract)
    bundle = observed.get("bundle")
    evidence = observed.get("construction_evidence")
    if type(bundle) is not dict or type(evidence) is not dict:
        raise ResampleBundleError("validation curve resample package differs from schema")
    _require_expected(
        bundle.get("bundle_identity_sha256"),
        expected_bundle_identity_sha256,
        label="bundle identity",
    )
    _require_expected(
        evidence.get("evidence_identity_sha256"),
        expected_construction_evidence_identity_sha256,
        label="construction evidence identity",
    )
    if observed != expected:
        raise ResampleBundleError("validation curve resample package differs from recomputation")


def default_local_plan() -> dict[str, Any]:
    """Return the zero-action no-argument behavior."""

    return {
        "artifact_receipt_manifest_stable_read_delegated_to_hpc_driver": True,
        "bundle_built": False,
        "exclusive_no_overwrite_publish_delegated_to_hpc_driver": True,
        "network_access": False,
        "production_hpc_driver_implemented": False,
        "production_use_authorized": False,
        "scientific_computation_started": False,
        "stable_file_reads_delegated_to_hpc_driver": True,
        "toctou_protection_delegated_to_hpc_driver": True,
        "verifier_implementation_stable_read_delegated_to_hpc_driver": True,
        "writes_performed": False,
    }


def main() -> None:
    print(canonical_json_bytes(default_local_plan()).decode("utf-8"))


if __name__ == "__main__":
    main()
