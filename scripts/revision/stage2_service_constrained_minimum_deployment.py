"""Validation-only conservative minimum-deployment selection.

This module consumes an already frozen Stage 2 formal dual-grid service curve
and paired block-bootstrap metric replicates.  It does not create resamples,
train a decoder, read held-out observations, access a network, or write files.

The selector builds Bonferroni simultaneous one-sided percentile bounds over
every tested budget and every declared service requirement.  Raw, potentially
non-monotone curve points are preserved.  The selected budget is the smallest
tested prefix for which the current and every larger tested prefix satisfy all
simultaneous bounds.  The result freezes one future-confirmation commitment;
it is not itself a future-error guarantee.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import math
import os
import stat
import struct
import sys
import types
from collections.abc import Mapping, Sequence
from fractions import Fraction
from pathlib import Path
from typing import Any, NoReturn

INPUT_SCHEMA = "stage2_validation_curve_resample_bundle_v1"
OUTPUT_SCHEMA = "stage2_service_constrained_minimum_deployment_v1"
BAND_METHOD = "bonferroni_paired_block_bootstrap_percentile_order_statistic_v1"
SELECTION_RULE = "smallest_tested_budget_with_persistent_joint_simultaneous_pass"
SEED_ESTIMAND = "fixed_seed_ensemble_mean"
TENSOR_AXIS_ORDER = ("replicate", "budget", "requirement")
FAMILYWISE_ALPHA = 0.05
REVIEWED_SERVICE_SOURCE_SHA256 = "6941c6dfd0a3a200fe63d8c3736c9cae942394c10faf2b37be32b71325954c68"
REPOSITORY_ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
REVIEWED_SERVICE_SOURCE = (
    REPOSITORY_ROOT / "scripts/revision/stage2_retention_service_validation.py"
)
REVIEWED_GUIDED_SOURCE_SHA256 = "3227c0732aa94139c8f9913142e813381929f9ac9bad028819eb1ed568178b1d"
REVIEWED_GUIDED_SOURCE = (
    REPOSITORY_ROOT / "scripts/revision/stage2_stage1_guided_complete_ranking.py"
)
GUIDED_MODULE_NAME = "scripts.revision.stage2_stage1_guided_complete_ranking"
SERVICE_MODULE_NAME = "_reviewed_stage2_retention_service_validation_6941c6df"
EXPECTED_NUMPY_VERSION = "2.4.4"
FORMAL_Q_GRID = (0.02, 0.05, 0.10, 0.15, 0.20, 0.30, 0.50, 0.70)
FORMAL_K_RATIO_GRID = (0.50, 0.75, 1.00, 1.25, 1.50, 2.00, 3.00, 4.00)
FORMAL_BUDGET_DESIGN = "formal_dual_grid"
BUDGET_ROUNDING_POLICY = "round_half_up_floor_x_plus_0.5"
COMPLETE_RANKING_DOMAIN = "complete_ranking_v2"
PREFIX_DOMAIN = "ordered_ranking_prefix_v2"
EXPECTED_SERVICE_METRIC_NAMES = (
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
AT_MOST_METRICS = frozenset(
    {
        "negative_r2_fraction",
        "rmse_original",
        "mae_original",
        "worst_decile_rmse_original",
        "worst_decile_mae_original",
    }
)
ALLOWED_RESAMPLING: dict[str, str] = {
    "paired_moving_time_block_bootstrap": "continuous_time_blocks",
    "paired_spatial_block_bootstrap": "spatial_node_clusters",
    "paired_spatiotemporal_block_bootstrap": "spatiotemporal_blocks",
}


class MinimumDeploymentError(ValueError):
    """The proposed validation selection record violates the frozen contract."""


def _stable_approved_source_bytes(
    path: Path,
    *,
    approved_path: Path,
    expected_sha256: str,
    label: str,
) -> bytes:
    """Read one approved source, rejecting path, file, or content drift."""

    try:
        expected_path = approved_path.resolve(strict=True)
        candidate = path.resolve(strict=True)
        before = path.lstat()
    except OSError as exc:
        raise MinimumDeploymentError(f"reviewed {label} source is unavailable") from exc
    if candidate != expected_path or path.is_symlink() or not stat.S_ISREG(before.st_mode):
        raise MinimumDeploymentError(
            f"reviewed {label} source path is not the approved regular file"
        )
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags)
    try:
        opened_before = os.fstat(descriptor)
        if not stat.S_ISREG(opened_before.st_mode) or (
            before.st_dev,
            before.st_ino,
            before.st_size,
        ) != (opened_before.st_dev, opened_before.st_ino, opened_before.st_size):
            raise MinimumDeploymentError(f"reviewed {label} source changed before reading")
        if opened_before.st_size <= 0 or opened_before.st_size > 1_000_000:
            raise MinimumDeploymentError(
                f"reviewed {label} source size is outside its safety bound"
            )
        chunks: list[bytes] = []
        remaining = opened_before.st_size
        while remaining:
            chunk = os.read(descriptor, min(remaining, 131_072))
            if not chunk:
                raise MinimumDeploymentError(f"reviewed {label} source was truncated while reading")
            chunks.append(chunk)
            remaining -= len(chunk)
        if os.read(descriptor, 1):
            raise MinimumDeploymentError(f"reviewed {label} source grew while reading")
        opened_after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    try:
        after = path.lstat()
    except OSError as exc:
        raise MinimumDeploymentError(f"reviewed {label} source changed after reading") from exc
    identity_before = (
        opened_before.st_dev,
        opened_before.st_ino,
        opened_before.st_size,
        opened_before.st_mtime_ns,
    )
    identity_after = (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
    identity_open_after = (
        opened_after.st_dev,
        opened_after.st_ino,
        opened_after.st_size,
        opened_after.st_mtime_ns,
    )
    if identity_before != identity_after or identity_before != identity_open_after:
        raise MinimumDeploymentError(f"reviewed {label} source changed during stable read")
    payload = b"".join(chunks)
    if hashlib.sha256(payload).hexdigest() != expected_sha256:
        raise MinimumDeploymentError(f"reviewed {label} source SHA-256 is not approved")
    return payload


def _stable_reviewed_source_bytes(path: Path = REVIEWED_SERVICE_SOURCE) -> bytes:
    return _stable_approved_source_bytes(
        path,
        approved_path=REVIEWED_SERVICE_SOURCE,
        expected_sha256=REVIEWED_SERVICE_SOURCE_SHA256,
        label="service",
    )


def _stable_reviewed_guided_source_bytes(path: Path = REVIEWED_GUIDED_SOURCE) -> bytes:
    return _stable_approved_source_bytes(
        path,
        approved_path=REVIEWED_GUIDED_SOURCE,
        expected_sha256=REVIEWED_GUIDED_SOURCE_SHA256,
        label="Stage 1-guided ranking",
    )


def _load_reviewed_service() -> types.ModuleType:
    """Load the approved service with its approved guided dependency injected."""

    guided_payload = _stable_reviewed_guided_source_bytes()
    service_payload = _stable_reviewed_source_bytes()
    package = importlib.import_module("scripts.revision")
    guided_attribute = "stage2_stage1_guided_complete_ranking"
    had_guided_module = GUIDED_MODULE_NAME in sys.modules
    previous_guided_module = sys.modules.get(GUIDED_MODULE_NAME)
    had_guided_attribute = guided_attribute in vars(package)
    previous_guided_attribute = vars(package).get(guided_attribute)
    had_service_module = SERVICE_MODULE_NAME in sys.modules
    previous_service_module = sys.modules.get(SERVICE_MODULE_NAME)
    try:
        guided = types.ModuleType(GUIDED_MODULE_NAME)
        guided.__file__ = str(REVIEWED_GUIDED_SOURCE)
        guided.__package__ = "scripts.revision"
        guided.__approved_source_sha256__ = REVIEWED_GUIDED_SOURCE_SHA256
        sys.modules[GUIDED_MODULE_NAME] = guided
        exec(
            compile(guided_payload, str(REVIEWED_GUIDED_SOURCE), "exec"),
            guided.__dict__,
        )
        setattr(package, guided_attribute, guided)

        module = types.ModuleType(SERVICE_MODULE_NAME)
        module.__file__ = str(REVIEWED_SERVICE_SOURCE)
        module.__package__ = "scripts.revision"
        module.__approved_source_sha256__ = REVIEWED_SERVICE_SOURCE_SHA256
        sys.modules[SERVICE_MODULE_NAME] = module
        exec(
            compile(service_payload, str(REVIEWED_SERVICE_SOURCE), "exec"),
            module.__dict__,
        )
        if module.guided_ranking is not guided:
            raise MinimumDeploymentError("reviewed service did not bind the approved guided module")
        if (
            Path(guided.__file__).resolve(strict=True)
            != REVIEWED_GUIDED_SOURCE.resolve(strict=True)
            or guided.__approved_source_sha256__ != REVIEWED_GUIDED_SOURCE_SHA256
        ):
            raise MinimumDeploymentError("reviewed guided module identity differs")
        if (
            Path(module.__file__).resolve(strict=True)
            != REVIEWED_SERVICE_SOURCE.resolve(strict=True)
            or module.__approved_source_sha256__ != REVIEWED_SERVICE_SOURCE_SHA256
        ):
            raise MinimumDeploymentError("reviewed service module identity differs")
        if (
            getattr(guided.np, "__version__", None) != EXPECTED_NUMPY_VERSION
            or getattr(module.np, "__version__", None) != EXPECTED_NUMPY_VERSION
            or guided.np is not module.np
        ):
            raise MinimumDeploymentError("reviewed numerical dependency version differs")
    finally:
        if had_service_module:
            sys.modules[SERVICE_MODULE_NAME] = previous_service_module
        else:
            sys.modules.pop(SERVICE_MODULE_NAME, None)
        if had_guided_module:
            sys.modules[GUIDED_MODULE_NAME] = previous_guided_module
        else:
            sys.modules.pop(GUIDED_MODULE_NAME, None)
        if had_guided_attribute:
            setattr(package, guided_attribute, previous_guided_attribute)
        else:
            try:
                delattr(package, guided_attribute)
            except AttributeError:
                pass
    if tuple(getattr(module, "SERVICE_METRIC_NAMES", ())) != EXPECTED_SERVICE_METRIC_NAMES:
        raise MinimumDeploymentError("reviewed service metric API differs from the selector")
    for name in (
        "MetricRequirement",
        "formal_dual_retention_grid",
        "index_sha256",
        "validate_complete_ranking",
    ):
        if not callable(getattr(module, name, None)):
            raise MinimumDeploymentError("reviewed service callable API is incomplete")
    return module


service = _load_reviewed_service()


def _reject_constant(_value: str) -> NoReturn:
    raise MinimumDeploymentError("JSON contains a non-finite numeric constant")


def _reject_duplicate_key(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise MinimumDeploymentError("JSON contains a duplicate object key")
        result[key] = value
    return result


def _plain_json(value: object, *, path: str = "$") -> None:
    if value is None or type(value) in {str, bool, int}:
        return
    if type(value) is float:
        if not math.isfinite(value):
            raise MinimumDeploymentError(f"non-finite number at {path}")
        return
    if type(value) is list:
        for index, item in enumerate(value):
            _plain_json(item, path=f"{path}[{index}]")
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise MinimumDeploymentError(f"non-string object key at {path}")
            _plain_json(item, path=f"{path}.{key}")
        return
    raise MinimumDeploymentError(f"non-JSON value at {path}")


def _frozen_json_copy(value: object, *, path: str = "$") -> object:
    """Take one plain-JSON snapshot before any semantic validation."""

    if value is None or type(value) in {str, bool, int}:
        return value
    if type(value) is float:
        if not math.isfinite(value):
            raise MinimumDeploymentError(f"non-finite number at {path}")
        return value
    if type(value) is list:
        items = tuple(value)
        if len(items) != len(value):
            raise MinimumDeploymentError(f"JSON list changed while freezing at {path}")
        return [
            _frozen_json_copy(item, path=f"{path}[{index}]") for index, item in enumerate(items)
        ]
    if type(value) is dict:
        items = tuple(value.items())
        if len(items) != len(value) or tuple(value) != tuple(key for key, _ in items):
            raise MinimumDeploymentError(f"JSON object changed while freezing at {path}")
        frozen: dict[str, object] = {}
        for key, item in items:
            if type(key) is not str:
                raise MinimumDeploymentError(f"non-string object key at {path}")
            frozen[key] = _frozen_json_copy(item, path=f"{path}.{key}")
        return frozen
    raise MinimumDeploymentError(f"non-JSON value at {path}")


def _freeze_canonical_object(value: Mapping[str, Any]) -> dict[str, Any]:
    snapshot = _frozen_json_copy(value)
    if type(snapshot) is not dict:
        raise MinimumDeploymentError("input bundle must be a plain JSON object")
    return load_canonical_json_bytes(canonical_json_bytes(snapshot))


def canonical_json_bytes(value: Mapping[str, Any]) -> bytes:
    """Return strict canonical JSON bytes for a plain mapping."""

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


def load_canonical_json_bytes(raw: bytes) -> dict[str, Any]:
    """Load exactly one canonical JSON object with duplicate-key rejection."""

    if type(raw) is not bytes or not raw:
        raise MinimumDeploymentError("JSON input must be non-empty bytes")
    try:
        value = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_reject_duplicate_key,
            parse_constant=_reject_constant,
        )
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise MinimumDeploymentError("JSON input is not strict UTF-8 JSON") from None
    if type(value) is not dict:
        raise MinimumDeploymentError("JSON input must be an object")
    _plain_json(value)
    if canonical_json_bytes(value) != raw:
        raise MinimumDeploymentError("JSON input is not canonical")
    return value


def _exact_dict(value: object, keys: set[str], *, label: str) -> dict[str, Any]:
    if type(value) is not dict or set(value) != keys:
        raise MinimumDeploymentError(f"{label} differs from the frozen schema")
    return value


def _sha256(value: object, *, label: str) -> str:
    if (
        type(value) is not str
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise MinimumDeploymentError(f"{label} must be a lowercase SHA-256")
    return value


def _positive_int(value: object, *, label: str) -> int:
    if type(value) is not int or value <= 0:
        raise MinimumDeploymentError(f"{label} must be a positive integer")
    return value


def _canonical_int64_vector_sha256(values: Sequence[int], *, domain: str) -> str:
    """Hash one 1-D vector using the reviewed ``<i8`` array identity format."""

    if type(domain) is not str or not domain or "\x00" in domain:
        raise MinimumDeploymentError("integer-vector identity domain is invalid")
    normalized: list[int] = []
    for index, value in enumerate(values):
        if type(value) is not int or not -(2**63) <= value < 2**63:
            raise MinimumDeploymentError(f"integer-vector item {index} is not signed int64")
        normalized.append(value)
    digest = hashlib.sha256()
    digest.update(domain.encode("utf-8") + b"\0")
    digest.update(b"<i8\0")
    digest.update(struct.pack("<q", len(normalized)))
    for value in normalized:
        digest.update(struct.pack("<q", value))
    return digest.hexdigest()


def _validated_complete_ranking_pure(value: object, *, n_nodes: int) -> tuple[int, ...]:
    if type(value) is not list or len(value) != n_nodes:
        raise MinimumDeploymentError("ranking length differs from node count")
    if any(type(item) is not int for item in value):
        raise MinimumDeploymentError("ranking entries must be exact integers")
    ranking = tuple(value)
    if sorted(ranking) != list(range(n_nodes)):
        raise MinimumDeploymentError("ranking is not a complete permutation")
    return ranking


def _round_half_up_scaled(value: float, scale: int) -> int:
    exact = Fraction(str(value)) * scale
    return (2 * exact.numerator + exact.denominator) // (2 * exact.denominator)


def _independent_formal_grid(
    ranking: Sequence[int],
    *,
    K_op: int,
    deployable_capacity: int,
) -> tuple[dict[str, Any], ...]:
    """Recompute every formal budget and prefix without NumPy or reviewed service calls."""

    n_nodes = len(ranking)
    if not 0 < K_op <= deployable_capacity <= n_nodes:
        raise MinimumDeploymentError("formal grid dimensions are invalid")
    budgets: set[int] = set()
    for value, scale in (
        *((value, n_nodes) for value in FORMAL_Q_GRID),
        *((value, K_op) for value in FORMAL_K_RATIO_GRID),
    ):
        k = _round_half_up_scaled(value, scale)
        if 1 <= k <= deployable_capacity and k != n_nodes:
            budgets.add(k)
    if not budgets:
        raise MinimumDeploymentError("formal two-grid design has no realizable sensor budget")
    return tuple(
        {
            "k": k,
            "prefix_sha256": _canonical_int64_vector_sha256(
                ranking[:k],
                domain=PREFIX_DOMAIN,
            ),
            "realized_n_s_over_K_op": float(k / K_op),
            "realized_q": float(k / n_nodes),
        }
        for k in sorted(budgets)
    )


def _crosscheck_reviewed_grid(
    ranking: Sequence[int],
    *,
    K_op: int,
    deployable_capacity: int,
    independent_grid: Sequence[Mapping[str, Any]],
) -> None:
    """Fail closed if the loaded reviewed service disagrees with the pure contract."""

    try:
        reviewed_ranking = service.validate_complete_ranking(ranking)
        reviewed_ranking_sha = service.index_sha256(
            reviewed_ranking,
            domain=COMPLETE_RANKING_DOMAIN,
        )
        reviewed_grid, _ = service.formal_dual_retention_grid(
            ranking,
            K_op=K_op,
            deployable_capacity=deployable_capacity,
        )
    except Exception:
        raise MinimumDeploymentError(
            "reviewed numerical path differs from pure recomputation"
        ) from None
    pure_ranking_sha = _canonical_int64_vector_sha256(
        ranking,
        domain=COMPLETE_RANKING_DOMAIN,
    )
    if reviewed_ranking_sha != pure_ranking_sha or len(reviewed_grid) != len(independent_grid):
        raise MinimumDeploymentError("reviewed numerical path differs from pure recomputation")
    for reviewed, independent in zip(reviewed_grid, independent_grid, strict=True):
        if (
            type(reviewed.k) is not int
            or reviewed.k != independent["k"]
            or type(reviewed.realized_q) is not float
            or reviewed.realized_q != independent["realized_q"]
            or type(reviewed.realized_n_s_over_k_op) is not float
            or reviewed.realized_n_s_over_k_op != independent["realized_n_s_over_K_op"]
            or type(reviewed.prefix_sha256) is not str
            or reviewed.prefix_sha256 != independent["prefix_sha256"]
        ):
            raise MinimumDeploymentError("reviewed numerical path differs from pure recomputation")


def _real(value: object, *, label: str) -> float:
    if type(value) not in {int, float} or not math.isfinite(float(value)):
        raise MinimumDeploymentError(f"{label} must be a finite real number")
    return float(value)


def _label(value: object, *, label: str) -> str:
    if type(value) is not str or not value or value != value.strip():
        raise MinimumDeploymentError(f"{label} must be a non-empty trimmed string")
    return value


def _require_expected(observed: object, expected: str, *, label: str) -> str:
    expected = _sha256(expected, label=f"expected {label}")
    observed = _sha256(observed, label=label)
    if observed != expected:
        raise MinimumDeploymentError(f"{label} differs from its independent expectation")
    return observed


def _validated_requirements(value: object) -> tuple[service.MetricRequirement, ...]:
    if type(value) is not list or not value:
        raise MinimumDeploymentError("service requirements must be a non-empty list")
    requirements: list[service.MetricRequirement] = []
    observed_metrics: set[str] = set()
    for index, raw in enumerate(value):
        record = _exact_dict(
            raw,
            {"metric", "direction", "threshold"},
            label=f"service requirement {index}",
        )
        try:
            requirement = service.MetricRequirement(
                metric=record["metric"],
                direction=record["direction"],
                threshold=_real(record["threshold"], label=f"requirement {index} threshold"),
            )
        except (service.ContractError, TypeError):
            raise MinimumDeploymentError(f"service requirement {index} is invalid") from None
        if requirement.metric in AT_LEAST_METRICS:
            required_direction = "at_least"
        elif requirement.metric in AT_MOST_METRICS:
            required_direction = "at_most"
        else:
            raise MinimumDeploymentError(
                f"service requirement {index} metric has no approved scientific direction"
            )
        if requirement.direction != required_direction:
            raise MinimumDeploymentError(
                f"service requirement {index} direction contradicts metric semantics"
            )
        if requirement.metric in observed_metrics:
            raise MinimumDeploymentError("service requirements contain a duplicate metric")
        observed_metrics.add(requirement.metric)
        requirements.append(requirement)
    return tuple(requirements)


def _validated_budget_design(value: object) -> None:
    record = _exact_dict(
        value,
        {"mode", "n_s_over_K_op_grid", "q_grid", "rounding_policy"},
        label="budget design",
    )
    ratio_grid = record["n_s_over_K_op_grid"]
    q_grid = record["q_grid"]
    if (
        type(record["mode"]) is not str
        or record["mode"] != FORMAL_BUDGET_DESIGN
        or type(record["rounding_policy"]) is not str
        or record["rounding_policy"] != BUDGET_ROUNDING_POLICY
        or type(ratio_grid) is not list
        or len(ratio_grid) != len(FORMAL_K_RATIO_GRID)
        or any(type(item) is not float for item in ratio_grid)
        or tuple(ratio_grid) != FORMAL_K_RATIO_GRID
        or type(q_grid) is not list
        or len(q_grid) != len(FORMAL_Q_GRID)
        or any(type(item) is not float for item in q_grid)
        or tuple(q_grid) != FORMAL_Q_GRID
    ):
        raise MinimumDeploymentError("budget design is not the frozen formal dual grid")


def _validated_resampling(
    value: object,
    *,
    expected_resample_plan_sha256: str,
) -> tuple[dict[str, Any], tuple[str, ...]]:
    record = _exact_dict(
        value,
        {
            "block_definition_sha256",
            "paired_across_all_budgets",
            "replicate_count",
            "replicate_ids",
            "replicate_ids_sha256",
            "resample_plan_sha256",
            "resampling_unit",
            "scheme",
            "seed_estimand",
        },
        label="resampling record",
    )
    scheme = record["scheme"]
    if type(scheme) is not str or scheme not in ALLOWED_RESAMPLING:
        raise MinimumDeploymentError("resampling scheme is not supported")
    if record["resampling_unit"] != ALLOWED_RESAMPLING[scheme]:
        raise MinimumDeploymentError("resampling unit differs from its scheme")
    if record["paired_across_all_budgets"] is not True:
        raise MinimumDeploymentError("bootstrap replicates must be paired across all budgets")
    if record["seed_estimand"] != SEED_ESTIMAND:
        raise MinimumDeploymentError("model seeds cannot be used as bootstrap replicates")
    replicate_count = _positive_int(record["replicate_count"], label="replicate count")
    ids = record["replicate_ids"]
    if type(ids) is not list or len(ids) != replicate_count:
        raise MinimumDeploymentError("replicate identities do not match replicate count")
    validated_ids = tuple(
        _sha256(item, label=f"replicate identity {index}") for index, item in enumerate(ids)
    )
    if len(set(validated_ids)) != replicate_count:
        raise MinimumDeploymentError("replicate identities contain duplicates")
    expected_ids_sha = canonical_sha256(
        {"domain": "paired_validation_bootstrap_replicate_ids_v1", "ids": list(validated_ids)}
    )
    if record["replicate_ids_sha256"] != expected_ids_sha:
        raise MinimumDeploymentError("replicate identity collection SHA-256 differs")
    _sha256(record["block_definition_sha256"], label="block definition identity")
    _require_expected(
        record["resample_plan_sha256"],
        expected_resample_plan_sha256,
        label="resample plan identity",
    )
    return record, validated_ids


def evaluation_identity_collection_sha256(points: Sequence[Mapping[str, Any]]) -> str:
    """Bind the full ordered evaluation-reference collection; not the payloads."""

    records: list[dict[str, Any]] = []
    for index, point in enumerate(points):
        if type(point) is not dict:
            raise MinimumDeploymentError(f"evaluation identity point {index} is not an object")
        k = point.get("k")
        if type(k) is not int or k <= 0:
            raise MinimumDeploymentError(f"evaluation identity point {index} has invalid k")
        identities = point.get("ordered_evaluation_identity_sha256s")
        if type(identities) is not list or not identities:
            raise MinimumDeploymentError(
                f"evaluation identity point {index} must have a non-empty ordered collection"
            )
        validated = [
            _sha256(item, label=f"evaluation identity point {index} item {item_index}")
            for item_index, item in enumerate(identities)
        ]
        if len(set(validated)) != len(validated):
            raise MinimumDeploymentError(
                f"evaluation identity point {index} contains duplicate references"
            )
        records.append({"k": k, "ordered_evaluation_identity_sha256s": validated})
    return canonical_sha256(
        {
            "budget_evaluation_references": records,
            "domain": "ordered_validation_evaluation_identity_collection_v1",
        }
    )


def _validated_curve(
    bundle: dict[str, Any],
    requirements: Sequence[service.MetricRequirement],
) -> tuple[list[dict[str, Any]], list[list[list[float]]]]:
    ranking_raw = bundle["ranking"]
    n_nodes = _positive_int(bundle["n_nodes"], label="node count")
    K_op = _positive_int(bundle["K_op"], label="K_op")
    capacity = _positive_int(bundle["deployable_capacity"], label="deployable capacity")
    ranking = _validated_complete_ranking_pure(ranking_raw, n_nodes=n_nodes)
    expected_grid = _independent_formal_grid(
        ranking,
        K_op=K_op,
        deployable_capacity=capacity,
    )
    _crosscheck_reviewed_grid(
        ranking,
        K_op=K_op,
        deployable_capacity=capacity,
        independent_grid=expected_grid,
    )

    raw_points = bundle["budget_points"]
    if type(raw_points) is not list or len(raw_points) != len(expected_grid):
        raise MinimumDeploymentError("budget points do not cover the complete formal dual grid")
    points: list[dict[str, Any]] = []
    metric_keys = set(EXPECTED_SERVICE_METRIC_NAMES)
    evaluation_identity_count: int | None = None
    for index, (raw, expected) in enumerate(zip(raw_points, expected_grid, strict=True)):
        point = _exact_dict(
            raw,
            {
                "k",
                "ordered_evaluation_identity_sha256s",
                "point_metrics",
                "prefix_sha256",
                "realized_n_s_over_K_op",
                "realized_q",
            },
            label=f"budget point {index}",
        )
        if type(point["k"]) is not int or point["k"] != expected["k"]:
            raise MinimumDeploymentError("budget point k differs from the formal dual grid")
        if (
            type(point["realized_q"]) is not float
            or point["realized_q"] != expected["realized_q"]
            or type(point["realized_n_s_over_K_op"]) is not float
            or point["realized_n_s_over_K_op"] != expected["realized_n_s_over_K_op"]
        ):
            raise MinimumDeploymentError("realized budget coordinate differs from the formal grid")
        if point["prefix_sha256"] != expected["prefix_sha256"]:
            raise MinimumDeploymentError("budget prefix identity differs from the frozen ranking")
        identities = point["ordered_evaluation_identity_sha256s"]
        if type(identities) is not list or not identities:
            raise MinimumDeploymentError("ordered evaluation identities must be non-empty")
        validated_identities = [
            _sha256(item, label=f"budget point {index} evaluation identity {item_index}")
            for item_index, item in enumerate(identities)
        ]
        if len(set(validated_identities)) != len(validated_identities):
            raise MinimumDeploymentError("ordered evaluation identities contain duplicates")
        if evaluation_identity_count is None:
            evaluation_identity_count = len(validated_identities)
        elif len(validated_identities) != evaluation_identity_count:
            raise MinimumDeploymentError(
                "ordered evaluation identity counts differ across formal budgets"
            )
        metrics = _exact_dict(point["point_metrics"], metric_keys, label="point metrics")
        normalized_metrics = {
            name: _real(metrics[name], label=f"budget {expected['k']} metric {name}")
            for name in EXPECTED_SERVICE_METRIC_NAMES
        }
        points.append(
            {
                "k": expected["k"],
                "ordered_evaluation_identity_sha256s": validated_identities,
                "point_metrics": normalized_metrics,
                "prefix_sha256": expected["prefix_sha256"],
                "realized_n_s_over_K_op": expected["realized_n_s_over_K_op"],
                "realized_q": expected["realized_q"],
            }
        )

    observed_evaluation_collection = evaluation_identity_collection_sha256(points)
    if bundle["ordered_evaluation_identity_collection_sha256"] != observed_evaluation_collection:
        raise MinimumDeploymentError("ordered evaluation identity collection SHA-256 differs")

    tensor_record = _exact_dict(
        bundle["bootstrap_metric_tensor"],
        {"axis_order", "metric_names", "shape", "values"},
        label="bootstrap metric tensor",
    )
    metric_names = [requirement.metric for requirement in requirements]
    if tensor_record["axis_order"] != list(TENSOR_AXIS_ORDER):
        raise MinimumDeploymentError("bootstrap tensor axis order differs")
    if tensor_record["metric_names"] != metric_names:
        raise MinimumDeploymentError("bootstrap tensor metric order differs from requirements")
    replicate_count = bundle["resampling"]["replicate_count"]
    expected_shape = [replicate_count, len(points), len(requirements)]
    declared_shape = tensor_record["shape"]
    if (
        type(declared_shape) is not list
        or len(declared_shape) != len(expected_shape)
        or any(type(item) is not int for item in declared_shape)
        or declared_shape != expected_shape
    ):
        raise MinimumDeploymentError("bootstrap tensor declared shape differs")
    values = tensor_record["values"]
    if type(values) is not list or len(values) != replicate_count:
        raise MinimumDeploymentError("bootstrap tensor replicate axis differs")
    tensor: list[list[list[float]]] = []
    for replicate_index, replicate in enumerate(values):
        if type(replicate) is not list or len(replicate) != len(points):
            raise MinimumDeploymentError("bootstrap tensor budget axis differs")
        parsed_budgets: list[list[float]] = []
        for budget_index, budget_values in enumerate(replicate):
            if type(budget_values) is not list or len(budget_values) != len(requirements):
                raise MinimumDeploymentError("bootstrap tensor requirement axis differs")
            parsed_budgets.append(
                [
                    _real(
                        metric_value,
                        label=(
                            f"bootstrap metric [{replicate_index},{budget_index},{metric_index}]"
                        ),
                    )
                    for metric_index, metric_value in enumerate(budget_values)
                ]
            )
        tensor.append(parsed_budgets)
    return points, tensor


def _order_ranks(
    *,
    replicate_count: int,
    family_size: int,
) -> tuple[Fraction, int, int]:
    alpha = Fraction(1, 20)
    cell_alpha = alpha / family_size
    # The exact expression is ceil(family_size / alpha) - 1.
    numerator = family_size * alpha.denominator
    minimum_replicates = (numerator + alpha.numerator - 1) // alpha.numerator - 1
    if replicate_count < minimum_replicates:
        raise MinimumDeploymentError(
            "bootstrap replicate count is insufficient for a non-interpolated Bonferroni tail"
        )
    lower_fraction = (replicate_count + 1) * cell_alpha
    lower_rank = lower_fraction.numerator // lower_fraction.denominator
    upper_fraction = (replicate_count + 1) * (1 - cell_alpha)
    upper_rank = (upper_fraction.numerator + upper_fraction.denominator - 1) // (
        upper_fraction.denominator
    )
    if not 1 <= lower_rank <= upper_rank <= replicate_count:
        raise MinimumDeploymentError("bootstrap order-statistic ranks are not realizable")
    return cell_alpha, lower_rank, upper_rank


def _binding_arguments(
    bundle: dict[str, Any],
    *,
    expected_bundle_identity_sha256: str,
    expected_service_manifest_identity_sha256: str,
    expected_service_plan_identity_sha256: str,
    expected_stage1_guidance_identity_sha256: str,
    expected_ranking_sha256: str,
    expected_split_identity_sha256: str,
    expected_source_identity_sha256: str,
    expected_sealed_holdout_index_sha256: str,
    expected_evaluation_identity_collection_sha256: str,
) -> None:
    for field, expected, label in (
        (
            "service_manifest_identity_sha256",
            expected_service_manifest_identity_sha256,
            "service manifest identity",
        ),
        (
            "service_plan_identity_sha256",
            expected_service_plan_identity_sha256,
            "service plan identity",
        ),
        (
            "stage1_guidance_identity_sha256",
            expected_stage1_guidance_identity_sha256,
            "Stage 1 guidance identity",
        ),
        ("ranking_sha256", expected_ranking_sha256, "ranking identity"),
        ("split_identity_sha256", expected_split_identity_sha256, "split identity"),
        ("source_identity_sha256", expected_source_identity_sha256, "source identity"),
        (
            "sealed_holdout_index_sha256",
            expected_sealed_holdout_index_sha256,
            "sealed holdout identity",
        ),
        (
            "ordered_evaluation_identity_collection_sha256",
            expected_evaluation_identity_collection_sha256,
            "ordered evaluation identity collection",
        ),
    ):
        _require_expected(bundle[field], expected, label=label)
    claimed = _require_expected(
        bundle["bundle_identity_sha256"],
        expected_bundle_identity_sha256,
        label="input bundle identity",
    )
    body = dict(bundle)
    del body["bundle_identity_sha256"]
    if canonical_sha256(body) != claimed:
        raise MinimumDeploymentError("input bundle payload identity differs")


def select_minimum_sufficient_deployment(
    bundle: Mapping[str, Any],
    *,
    expected_bundle_identity_sha256: str,
    expected_service_manifest_identity_sha256: str,
    expected_service_plan_identity_sha256: str,
    expected_stage1_guidance_identity_sha256: str,
    expected_ranking_sha256: str,
    expected_split_identity_sha256: str,
    expected_source_identity_sha256: str,
    expected_sealed_holdout_index_sha256: str,
    expected_resample_plan_sha256: str,
    expected_evaluation_identity_collection_sha256: str,
) -> dict[str, Any]:
    """Select a conservative minimum tested deployment from validation only."""

    record = _freeze_canonical_object(bundle)
    record = _exact_dict(
        record,
        {
            "K_op",
            "bootstrap_metric_tensor",
            "budget_design",
            "budget_points",
            "bundle_identity_sha256",
            "decoder_id",
            "deployable_capacity",
            "n_nodes",
            "ordered_evaluation_identity_collection_sha256",
            "partition",
            "placement_id",
            "ranking",
            "ranking_sha256",
            "requirements",
            "resampling",
            "scale_id",
            "schema",
            "sealed_holdout_index_sha256",
            "service_manifest_identity_sha256",
            "service_plan_identity_sha256",
            "source_identity_sha256",
            "split_identity_sha256",
            "stage1_guidance_identity_sha256",
        },
        label="input bundle",
    )
    if record["schema"] != INPUT_SCHEMA or record["partition"] != "validation":
        raise MinimumDeploymentError("input must be a validation-only resample bundle")
    scale_id = _label(record["scale_id"], label="scale id")
    placement_id = _label(record["placement_id"], label="placement id")
    decoder_id = _label(record["decoder_id"], label="decoder id")
    _binding_arguments(
        record,
        expected_bundle_identity_sha256=expected_bundle_identity_sha256,
        expected_service_manifest_identity_sha256=expected_service_manifest_identity_sha256,
        expected_service_plan_identity_sha256=expected_service_plan_identity_sha256,
        expected_stage1_guidance_identity_sha256=expected_stage1_guidance_identity_sha256,
        expected_ranking_sha256=expected_ranking_sha256,
        expected_split_identity_sha256=expected_split_identity_sha256,
        expected_source_identity_sha256=expected_source_identity_sha256,
        expected_sealed_holdout_index_sha256=expected_sealed_holdout_index_sha256,
        expected_evaluation_identity_collection_sha256=(
            expected_evaluation_identity_collection_sha256
        ),
    )
    n_nodes = _positive_int(record["n_nodes"], label="node count")
    ranking = _validated_complete_ranking_pure(record["ranking"], n_nodes=n_nodes)
    if (
        _canonical_int64_vector_sha256(ranking, domain=COMPLETE_RANKING_DOMAIN)
        != record["ranking_sha256"]
    ):
        raise MinimumDeploymentError("ranking content differs from its identity")
    _validated_budget_design(record["budget_design"])
    requirements = _validated_requirements(record["requirements"])
    resampling, replicate_ids = _validated_resampling(
        record["resampling"],
        expected_resample_plan_sha256=expected_resample_plan_sha256,
    )
    points, bootstrap = _validated_curve(record, requirements)

    family_size = len(points) * len(requirements)
    cell_alpha, lower_rank, upper_rank = _order_ranks(
        replicate_count=len(replicate_ids),
        family_size=family_size,
    )

    curve: list[dict[str, Any]] = []
    for budget_index, point in enumerate(points):
        bounds: list[dict[str, Any]] = []
        for requirement_index, requirement in enumerate(requirements):
            samples = sorted(
                bootstrap[replicate_index][budget_index][requirement_index]
                for replicate_index in range(len(bootstrap))
            )
            if requirement.direction == "at_least":
                bound = samples[lower_rank - 1]
                tail = "lower"
                rank = lower_rank
                passed = bound >= requirement.threshold
            else:
                bound = samples[upper_rank - 1]
                tail = "upper"
                rank = upper_rank
                passed = bound <= requirement.threshold
            bounds.append(
                {
                    "bound": bound,
                    "direction": requirement.direction,
                    "metric": requirement.metric,
                    "order_rank_1based": rank,
                    "passed": passed,
                    "tail": tail,
                    "threshold": requirement.threshold,
                }
            )
        curve.append(
            {
                **point,
                "joint_pass": all(item["passed"] for item in bounds),
                "persistent_pass": False,
                "simultaneous_one_sided_bounds": bounds,
            }
        )

    suffix_pass = True
    for point in reversed(curve):
        suffix_pass = bool(point["joint_pass"] and suffix_pass)
        point["persistent_pass"] = suffix_pass
    selected_index = next(
        (index for index, point in enumerate(curve) if point["persistent_pass"]),
        None,
    )
    if selected_index is None:
        selection: dict[str, Any] = {
            "continuous_minimum_claimed": False,
            "grid_bracket": None,
            "k": None,
            "prefix_sha256": None,
            "previous_tested_k": None,
            "realized_n_s_over_K_op": None,
            "realized_q": None,
            "status": "not_identified",
        }
    else:
        selected = curve[selected_index]
        previous_k = curve[selected_index - 1]["k"] if selected_index else None
        selection = {
            "continuous_minimum_claimed": False,
            "grid_bracket": {
                "lower_tested_k": previous_k,
                "selected_tested_k": selected["k"],
            },
            "k": selected["k"],
            "prefix_sha256": selected["prefix_sha256"],
            "previous_tested_k": previous_k,
            "realized_n_s_over_K_op": selected["realized_n_s_over_K_op"],
            "realized_q": selected["realized_q"],
            "status": "selected",
        }

    commitment = {
        "decision_rule": "single_locked_evaluation_no_reselection",
        "future_budget_reselection_allowed": False,
        "future_error_guarantee": False,
        "k": selection["k"],
        "prefix_sha256": selection["prefix_sha256"],
        "requirements": [
            {
                "direction": item.direction,
                "metric": item.metric,
                "threshold": item.threshold,
            }
            for item in requirements
        ],
        "sealed_holdout_index_sha256": record["sealed_holdout_index_sha256"],
        "status": "frozen" if selection["status"] == "selected" else "not_available",
    }
    output: dict[str, Any] = {
        "curve": curve,
        "curve_axis": {
            "K_op": record["K_op"],
            "budget_count": len(curve),
            "deployable_capacity": record["deployable_capacity"],
            "n_nodes": record["n_nodes"],
        },
        "decoder_id": decoder_id,
        "future_confirmation_commitment": commitment,
        "identities": {
            "input_bundle_sha256": record["bundle_identity_sha256"],
            "ordered_evaluation_identity_collection_sha256": record[
                "ordered_evaluation_identity_collection_sha256"
            ],
            "ranking_sha256": record["ranking_sha256"],
            "reviewed_guided_source_sha256": REVIEWED_GUIDED_SOURCE_SHA256,
            "reviewed_service_source_sha256": REVIEWED_SERVICE_SOURCE_SHA256,
            "resample_plan_sha256": resampling["resample_plan_sha256"],
            "service_manifest_identity_sha256": record["service_manifest_identity_sha256"],
            "service_plan_identity_sha256": record["service_plan_identity_sha256"],
            "source_identity_sha256": record["source_identity_sha256"],
            "split_identity_sha256": record["split_identity_sha256"],
            "stage1_guidance_identity_sha256": record["stage1_guidance_identity_sha256"],
        },
        "partition": "validation",
        "placement_id": placement_id,
        "raw_nonmonotone_curve_preserved": True,
        "scale_id": scale_id,
        "schema": OUTPUT_SCHEMA,
        "scientific_claim_limits": {
            "continuous_exact_minimum_established": False,
            "evaluation_identity_binding_scope": "ordered_references_only",
            "evaluation_payloads_verified_by_this_selector": False,
            "future_error_guarantee": False,
            "future_observations_accessed": False,
            "interpretation": "validation_selected_minimum_sufficient_tested_deployment",
        },
        "selection": selection,
        "selection_rule": SELECTION_RULE,
        "uncertainty": {
            "family_size": family_size,
            "familywise_alpha": FAMILYWISE_ALPHA,
            "lower_order_rank_1based": lower_rank,
            "method": BAND_METHOD,
            "no_quantile_interpolation": True,
            "per_cell_alpha": float(cell_alpha),
            "replicate_count": len(replicate_ids),
            "simultaneous_scope": "all_formal_budgets_x_all_service_requirements",
            "upper_order_rank_1based": upper_rank,
        },
    }
    output["record_identity_sha256"] = canonical_sha256(output)
    return output


def verify_minimum_deployment_record(
    record: Mapping[str, Any],
    bundle: Mapping[str, Any],
    **selection_arguments: Any,
) -> None:
    """Recompute the complete record and reject any semantic or byte-level drift."""

    _plain_json(record)
    expected = select_minimum_sufficient_deployment(bundle, **selection_arguments)
    if type(record) is not dict or record != expected:
        raise MinimumDeploymentError("minimum-deployment record differs from recomputation")
    body = dict(record)
    claimed = _sha256(body.pop("record_identity_sha256"), label="record identity")
    if canonical_sha256(body) != claimed:
        raise MinimumDeploymentError("minimum-deployment record identity differs")


def default_local_plan() -> dict[str, Any]:
    """Return a zero-action description for the no-argument entry point."""

    return {
        "input_schema": INPUT_SCHEMA,
        "network_access": False,
        "output_schema": OUTPUT_SCHEMA,
        "scientific_computation_started": False,
        "selection_performed": False,
        "writes_performed": False,
    }


def main() -> None:
    print(canonical_json_bytes(default_local_plan()).decode("utf-8"))


if __name__ == "__main__":
    main()
