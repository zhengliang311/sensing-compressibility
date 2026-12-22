"""Training-only Stage 1-guided complete ranking for Stage 2 deployment.

The primary rule consumes only an authenticated node-by-mode low-frequency
basis.  It creates one complete ordering before any retention budget is
considered:

1. The first ``K_op`` rows are selected by deterministic rank-revealing
   (greedy D-optimal/QR) residual maximisation.  Consequently every prefix of
   length at least ``K_op`` identifies the supplied low-frequency subspace.
2. Remaining deployable rows are ordered by their frozen D-optimal marginal
   gain relative to that full-rank seed design,

       log(1 + u_i^T (U_S^T U_S)^{-1} u_i).

   This one-factorisation extension is reproducible and costs
   ``O(N K_op^2)`` rather than running a quadratic-in-N adaptive sweep.
3. Reserved/sentinel nodes are ordered by the same score but placed after all
   deployable nodes.

Mandatory nodes are canonicalised in ascending node order and occupy the
start of the ranking.  They must be mutually independent and no more numerous
than ``K_op`` so that policy constraints cannot silently invalidate the
``K_op``-sample recovery statement.

Geographic coverage, distributional fairness, and failure-risk preferences
require explicit policy choices or weights.  They are intentionally excluded
from this primary rule and belong in separately identified factorial ranking
variants.

This module is a pure local control core: it has no file, network, cache,
observation, decoder, or model-training interface.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

SCHEMA = "stage2_stage1_guided_complete_ranking_v1"
RANKING_DOMAIN = "stage2_primary_complete_ranking_v1"
SERVICE_PREFIX_DOMAIN = "ordered_ranking_prefix_v2"
ORTHOGONALITY_ATOL = 1.0e-10
ORTHOGONALITY_RTOL = 1.0e-10
INDEPENDENCE_TOL = 1.0e-12
TIE_ATOL = 256.0 * np.finfo(np.float64).eps
TIE_RTOL = 256.0 * np.finfo(np.float64).eps
FORBIDDEN_INPUT_KEY_TOKENS = ("future", "holdout", "test", "validation")
SEPARATE_FACTORIAL_VARIANTS = (
    "geographic_coverage",
    "distributional_fairness",
    "failure_risk",
)


class RankingContractError(ValueError):
    """The proposed Stage 1-guided ranking violates its frozen contract."""


@dataclass(frozen=True, slots=True)
class TrainingBasisIdentities:
    """Scientific identities required before a training-only basis is used."""

    scale_id: str
    basis_content_sha256: str
    training_partition_sha256: str
    node_order_sha256: str
    graph_sha256: str
    actionable_bandwidth_sha256: str

    def __post_init__(self) -> None:
        if not isinstance(self.scale_id, str) or not self.scale_id.strip():
            raise RankingContractError("scale_id must be a non-empty string")
        if self.scale_id != self.scale_id.strip():
            raise RankingContractError("scale_id must not contain surrounding whitespace")
        for field_name, value in asdict(self).items():
            if field_name == "scale_id":
                continue
            _require_sha256(value, label=field_name)
        assert_no_protected_partition_fields(asdict(self))

    def manifest_record(self) -> dict[str, str]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class CompleteRankingResult:
    """A read-only complete ranking and its JSON-compatible manifest."""

    ranking: np.ndarray
    manifest: dict[str, Any]

    def __post_init__(self) -> None:
        ranking = np.array(self.ranking, dtype=np.int64, copy=True).reshape(-1)
        ranking.setflags(write=False)
        object.__setattr__(self, "ranking", ranking)


def canonical_json_bytes(payload: Mapping[str, Any]) -> bytes:
    """Return deterministic JSON bytes; non-finite numbers are rejected."""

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


def array_sha256(values: np.ndarray, *, domain: str) -> str:
    """Hash an array together with its domain, dtype, and shape."""

    array = np.ascontiguousarray(values)
    if array.dtype.hasobject:
        raise RankingContractError("object arrays cannot be identity-hashed")
    digest = hashlib.sha256()
    digest.update(domain.encode("utf-8") + b"\0")
    digest.update(array.dtype.str.encode("ascii") + b"\0")
    digest.update(np.asarray(array.shape, dtype="<i8").tobytes())
    digest.update(memoryview(array).cast("B"))
    return digest.hexdigest()


def basis_content_sha256(low_frequency_basis: object) -> str:
    """Identity of the canonical float64 content consumed by this module."""

    basis = _canonical_basis(low_frequency_basis)
    return array_sha256(basis, domain="training_low_frequency_basis_v1")


def ranking_sha256(ranking: Sequence[int] | np.ndarray) -> str:
    complete = validate_complete_ranking(ranking)
    return array_sha256(complete.astype("<i8", copy=False), domain=RANKING_DOMAIN)


def ordered_prefix_sha256(
    ranking: Sequence[int] | np.ndarray,
    k: int,
) -> str:
    """Return the prefix identity used by the retention-service contract."""

    complete = validate_complete_ranking(ranking)
    if isinstance(k, bool) or not isinstance(k, (int, np.integer)):
        raise RankingContractError("prefix length must be an integer")
    k = int(k)
    if not 1 <= k <= len(complete):
        raise RankingContractError("prefix length is outside the complete ranking")
    prefix = complete[:k].astype("<i8", copy=False)
    return array_sha256(prefix, domain=SERVICE_PREFIX_DOMAIN)


def assert_no_protected_partition_fields(payload: object) -> None:
    """Reject any key capable of smuggling non-training partition content."""

    if isinstance(payload, Mapping):
        for raw_key, value in payload.items():
            key = str(raw_key).casefold()
            if any(token in key for token in FORBIDDEN_INPUT_KEY_TOKENS):
                raise RankingContractError(
                    f"protected partition field is forbidden in ranking inputs: {raw_key!r}"
                )
            assert_no_protected_partition_fields(value)
    elif isinstance(payload, (list, tuple)):
        for value in payload:
            assert_no_protected_partition_fields(value)


def validate_complete_ranking(
    ranking: Sequence[int] | np.ndarray,
    *,
    n_nodes: int | None = None,
) -> np.ndarray:
    """Validate that ``ranking`` is exactly one permutation of all nodes."""

    raw = np.asarray(ranking)
    if raw.ndim != 1 or len(raw) == 0:
        raise RankingContractError("complete ranking must be a non-empty vector")
    if raw.dtype.kind not in "iu" or raw.dtype.kind == "b":
        raise RankingContractError("complete ranking must contain integers")
    complete = raw.astype(np.int64, copy=False)
    expected_n = len(complete) if n_nodes is None else n_nodes
    if isinstance(expected_n, bool) or not isinstance(expected_n, (int, np.integer)):
        raise RankingContractError("n_nodes must be an integer")
    expected_n = int(expected_n)
    if expected_n <= 0 or len(complete) != expected_n:
        raise RankingContractError("complete ranking length differs from n_nodes")
    if not np.array_equal(np.sort(complete), np.arange(expected_n, dtype=np.int64)):
        raise RankingContractError("complete ranking must be a permutation of every node")
    return np.array(complete, dtype=np.int64, copy=True)


def build_stage1_guided_complete_ranking(
    low_frequency_basis: object,
    *,
    identities: TrainingBasisIdentities,
    mandatory_nodes: Sequence[int] | np.ndarray = (),
    reserved_nodes: Sequence[int] | np.ndarray = (),
) -> CompleteRankingResult:
    """Build the primary complete Stage 1-guided Stage 2 node ordering.

    The function reads only its explicit basis, identity, and node-policy
    arguments.  In particular, there is no observation-partition argument.
    """

    if not isinstance(identities, TrainingBasisIdentities):
        raise RankingContractError("identities must be TrainingBasisIdentities")
    basis = _canonical_basis(low_frequency_basis)
    n_nodes, k_op = basis.shape
    actual_basis_sha256 = basis_content_sha256(basis)
    if actual_basis_sha256 != identities.basis_content_sha256:
        raise RankingContractError("training low-frequency basis identity mismatch")
    orthogonality_error = _validate_orthonormal_columns(basis)

    mandatory = _canonical_node_subset(mandatory_nodes, n_nodes=n_nodes, label="mandatory")
    reserved = _canonical_node_subset(reserved_nodes, n_nodes=n_nodes, label="reserved")
    if np.intersect1d(mandatory, reserved).size:
        raise RankingContractError("mandatory and reserved nodes must be disjoint")
    if len(mandatory) > k_op:
        raise RankingContractError("mandatory node count cannot exceed K_op")

    reserved_mask = np.zeros(n_nodes, dtype=np.bool_)
    reserved_mask[reserved] = True
    deployable = np.flatnonzero(~reserved_mask)
    if len(deployable) < k_op:
        raise RankingContractError("deployable nodes cannot span a K_op-dimensional basis")

    seed = _rank_revealing_seed(
        basis,
        k_op=k_op,
        deployable=deployable,
        mandatory=mandatory,
    )
    seed_matrix = basis[seed, :]
    singular_values = np.linalg.svd(seed_matrix, compute_uv=False)
    if len(singular_values) != k_op or singular_values[-1] <= INDEPENDENCE_TOL:
        raise RankingContractError("K_op coverage prefix is not numerically full rank")

    information = seed_matrix.T @ seed_matrix
    try:
        cholesky = np.linalg.cholesky(information)
    except np.linalg.LinAlgError as exc:  # pragma: no cover - guarded by SVD above
        raise RankingContractError(
            "K_op coverage information matrix is not positive definite"
        ) from exc
    whitened = np.linalg.solve(cholesky, basis.T)
    leverage = np.einsum("kn,kn->n", whitened, whitened)
    if not np.all(np.isfinite(leverage)) or np.any(leverage < -TIE_ATOL):
        raise RankingContractError("D-optimal marginal gains are not finite and non-negative")
    marginal_gain = np.log1p(np.maximum(leverage, 0.0))

    seed_mask = np.zeros(n_nodes, dtype=np.bool_)
    seed_mask[seed] = True
    remaining_deployable = np.flatnonzero(~reserved_mask & ~seed_mask)
    deployable_tail = _stable_descending_nodes(remaining_deployable, marginal_gain)
    reserved_tail = _stable_descending_nodes(reserved, marginal_gain)
    ranking = np.concatenate((seed, deployable_tail, reserved_tail)).astype(
        np.int64,
        copy=False,
    )
    ranking = validate_complete_ranking(ranking, n_nodes=n_nodes)

    deployable_count = int(len(deployable))
    ranking_identity = ranking_sha256(ranking)
    manifest: dict[str, Any] = {
        "schema": SCHEMA,
        "scientific_scope": "training_low_frequency_subspace_only",
        "identities": identities.manifest_record(),
        "basis": {
            "node_count": n_nodes,
            "K_op": k_op,
            "orthonormal_columns": True,
            "orthogonality_max_abs_error": orthogonality_error,
        },
        "placement_rule": {
            "primary_rule": "rank_revealing_seed_then_frozen_d_optimal_marginal_gain",
            "coverage_prefix_length": k_op,
            "coverage_objective": "maximise_successive_squared_row_residual",
            "oversampling_score": "log(1 + u_i^T (U_S^T U_S)^-1 u_i)",
            "oversampling_reference": "fixed_full_rank_K_op_seed",
            "tie_break": "ascending_node_index_within_machine_precision_tolerance",
            "mandatory_policy": "ascending_node_index_at_ranking_start",
            "reserved_policy": "after_all_deployable_nodes",
            "factorial_variants_not_in_primary_rule": list(SEPARATE_FACTORIAL_VARIANTS),
        },
        "node_policy": {
            "mandatory_nodes": mandatory.tolist(),
            "reserved_nodes": reserved.tolist(),
            "deployable_count": deployable_count,
        },
        "coverage": {
            "minimum_singular_value_at_K_op": float(singular_values[-1]),
            "maximum_singular_value_at_K_op": float(singular_values[0]),
            "condition_number_at_K_op": float(singular_values[0] / singular_values[-1]),
            "full_column_rank_at_K_op": True,
        },
        "ranking": {
            "length": n_nodes,
            "complete_permutation": True,
            "ranking_sha256": ranking_identity,
            "prefix_identity_domain": SERVICE_PREFIX_DOMAIN,
            "K_op_prefix_sha256": ordered_prefix_sha256(ranking, k_op),
            "deployable_prefix_sha256": ordered_prefix_sha256(ranking, deployable_count),
        },
        "computation": {
            "asymptotic_cost": "O(N*K_op^2)",
            "adaptive_quadratic_node_sweep": False,
            "observation_arrays_accessed": False,
            "decoder_training_started": False,
        },
    }
    assert_no_protected_partition_fields(manifest)
    manifest["manifest_identity_sha256"] = canonical_sha256(manifest)
    return CompleteRankingResult(ranking=ranking, manifest=manifest)


def verify_complete_ranking_result(
    result: CompleteRankingResult,
    *,
    low_frequency_basis: object | None = None,
) -> None:
    """Recompute the complete declared rule from its authenticated training basis."""

    if low_frequency_basis is None:
        raise RankingContractError(
            "Stage 1-guided ranking verification requires the training low-frequency basis"
        )

    if not isinstance(result, CompleteRankingResult):
        raise RankingContractError("result must be CompleteRankingResult")
    manifest = result.manifest
    assert_no_protected_partition_fields(manifest)
    if manifest.get("schema") != SCHEMA:
        raise RankingContractError("ranking manifest schema mismatch")
    supplied_identity = manifest.get("manifest_identity_sha256")
    _require_sha256(supplied_identity, label="manifest_identity_sha256")
    identity_basis = dict(manifest)
    identity_basis.pop("manifest_identity_sha256", None)
    if canonical_sha256(identity_basis) != supplied_identity:
        raise RankingContractError("ranking manifest identity mismatch")

    basis_record = manifest.get("basis")
    ranking_record = manifest.get("ranking")
    node_policy = manifest.get("node_policy")
    if not all(isinstance(value, Mapping) for value in (basis_record, ranking_record, node_policy)):
        raise RankingContractError("ranking manifest is missing structural records")
    n_nodes = _strict_manifest_int(basis_record.get("node_count"), label="node_count")
    k_op = _strict_manifest_int(basis_record.get("K_op"), label="K_op")
    deployable_count = _strict_manifest_int(
        node_policy.get("deployable_count"),
        label="deployable_count",
    )
    ranking = validate_complete_ranking(result.ranking, n_nodes=n_nodes)
    if ranking_record.get("length") != n_nodes:
        raise RankingContractError("ranking length record mismatch")
    if ranking_sha256(ranking) != ranking_record.get("ranking_sha256"):
        raise RankingContractError("complete ranking identity mismatch")
    if ordered_prefix_sha256(ranking, k_op) != ranking_record.get("K_op_prefix_sha256"):
        raise RankingContractError("K_op prefix identity mismatch")
    if ordered_prefix_sha256(ranking, deployable_count) != ranking_record.get(
        "deployable_prefix_sha256"
    ):
        raise RankingContractError("deployable prefix identity mismatch")

    mandatory = _canonical_node_subset(
        node_policy.get("mandatory_nodes", ()),
        n_nodes=n_nodes,
        label="mandatory",
    )
    reserved = _canonical_node_subset(
        node_policy.get("reserved_nodes", ()),
        n_nodes=n_nodes,
        label="reserved",
    )
    if not np.array_equal(ranking[: len(mandatory)], mandatory):
        raise RankingContractError("mandatory prefix differs from its declared policy")
    if len(reserved) and not np.array_equal(np.sort(ranking[-len(reserved) :]), reserved):
        raise RankingContractError("reserved nodes are not confined to the ranking suffix")
    if deployable_count != n_nodes - len(reserved):
        raise RankingContractError("deployable node count mismatch")

    identity_record = manifest.get("identities")
    if not isinstance(identity_record, Mapping):
        raise RankingContractError("ranking manifest is missing scientific identities")
    try:
        identities = TrainingBasisIdentities(**dict(identity_record))
    except TypeError as exc:
        raise RankingContractError("ranking scientific-identity record is invalid") from exc
    basis = _canonical_basis(low_frequency_basis)
    if basis.shape != (n_nodes, k_op):
        raise RankingContractError("verification basis shape differs from the manifest")
    if basis_content_sha256(basis) != identities.basis_content_sha256:
        raise RankingContractError("verification basis identity mismatch")
    _validate_orthonormal_columns(basis)
    expected = build_stage1_guided_complete_ranking(
        basis,
        identities=identities,
        mandatory_nodes=mandatory,
        reserved_nodes=reserved,
    )
    if not np.array_equal(expected.ranking, ranking):
        raise RankingContractError("ranking differs from the declared primary rule")
    if canonical_json_bytes(expected.manifest) != canonical_json_bytes(manifest):
        raise RankingContractError("manifest differs from the declared primary rule")


def _canonical_basis(values: object) -> np.ndarray:
    raw = np.asarray(values)
    if raw.ndim != 2 or min(raw.shape, default=0) <= 0:
        raise RankingContractError("low-frequency basis must be a non-empty matrix")
    if raw.dtype.kind != "f":
        raise RankingContractError("low-frequency basis must be real floating-point data")
    basis = np.array(raw, dtype=np.float64, order="C", copy=True)
    if not np.all(np.isfinite(basis)):
        raise RankingContractError("low-frequency basis must contain only finite values")
    n_nodes, k_op = basis.shape
    if k_op > n_nodes:
        raise RankingContractError("K_op cannot exceed the number of nodes")
    basis.setflags(write=False)
    return basis


def _validate_orthonormal_columns(basis: np.ndarray) -> float:
    k_op = basis.shape[1]
    gram = basis.T @ basis
    error = float(np.max(np.abs(gram - np.eye(k_op))))
    if not np.allclose(
        gram,
        np.eye(k_op),
        atol=ORTHOGONALITY_ATOL,
        rtol=ORTHOGONALITY_RTOL,
    ):
        raise RankingContractError(
            "low-frequency basis columns are not orthonormal within the frozen tolerance"
        )
    return error


def _canonical_node_subset(
    values: Sequence[int] | np.ndarray,
    *,
    n_nodes: int,
    label: str,
) -> np.ndarray:
    raw = np.asarray(values)
    if raw.ndim != 1:
        raise RankingContractError(f"{label} nodes must be a one-dimensional sequence")
    if len(raw) == 0:
        return np.empty(0, dtype=np.int64)
    if raw.dtype.kind not in "iu" or raw.dtype.kind == "b":
        raise RankingContractError(f"{label} nodes must contain integers")
    nodes = raw.astype(np.int64, copy=False)
    if np.any(nodes < 0) or np.any(nodes >= n_nodes):
        raise RankingContractError(f"{label} node index is outside the network")
    nodes = np.sort(nodes)
    if len(np.unique(nodes)) != len(nodes):
        raise RankingContractError(f"{label} nodes contain duplicates")
    return nodes


def _rank_revealing_seed(
    basis: np.ndarray,
    *,
    k_op: int,
    deployable: np.ndarray,
    mandatory: np.ndarray,
) -> np.ndarray:
    n_nodes = basis.shape[0]
    available = np.zeros(n_nodes, dtype=np.bool_)
    available[deployable] = True
    selected: list[int] = []
    orthogonal_directions: list[np.ndarray] = []
    residual_score = np.einsum("nk,nk->n", basis, basis)

    def add_node(node: int, *, mandatory_step: bool) -> None:
        row_residual = np.array(basis[node], dtype=np.float64, copy=True)
        for direction in orthogonal_directions:
            row_residual -= float(row_residual @ direction) * direction
        # A second pass stabilises modified Gram--Schmidt without changing the
        # rotation-invariant mathematical objective.
        for direction in orthogonal_directions:
            row_residual -= float(row_residual @ direction) * direction
        squared_norm = float(row_residual @ row_residual)
        if squared_norm <= INDEPENDENCE_TOL:
            kind = "mandatory node set" if mandatory_step else "deployable basis rows"
            raise RankingContractError(f"{kind} cannot form an independent K_op prefix")
        direction = row_residual / math.sqrt(squared_norm)
        orthogonal_directions.append(direction)
        selected.append(node)
        available[node] = False
        projection = basis @ direction
        residual_score[:] = np.maximum(residual_score - projection * projection, 0.0)

    for raw_node in mandatory:
        add_node(int(raw_node), mandatory_step=True)
    while len(selected) < k_op:
        candidates = np.flatnonzero(available)
        if len(candidates) == 0:
            raise RankingContractError("deployable nodes cannot complete the K_op prefix")
        node = _stable_argmax_node(candidates, residual_score)
        add_node(node, mandatory_step=False)
    return np.asarray(selected, dtype=np.int64)


def _stable_argmax_node(candidates: np.ndarray, scores: np.ndarray) -> int:
    candidate_scores = scores[candidates]
    if not np.all(np.isfinite(candidate_scores)):
        raise RankingContractError("selection scores must be finite")
    maximum = float(np.max(candidate_scores))
    tolerance = TIE_ATOL + TIE_RTOL * abs(maximum)
    tied = candidates[candidate_scores >= maximum - tolerance]
    return int(np.min(tied))


def _stable_descending_nodes(nodes: np.ndarray, scores: np.ndarray) -> np.ndarray:
    if len(nodes) == 0:
        return np.empty(0, dtype=np.int64)
    if not np.all(np.isfinite(scores[nodes])):
        raise RankingContractError("oversampling scores must be finite")
    raw_order = nodes[np.lexsort((nodes, -scores[nodes]))]
    ordered: list[int] = []
    position = 0
    while position < len(raw_order):
        leader_score = float(scores[raw_order[position]])
        tolerance = TIE_ATOL + TIE_RTOL * abs(leader_score)
        end = position + 1
        while end < len(raw_order) and leader_score - float(scores[raw_order[end]]) <= tolerance:
            end += 1
        ordered.extend(sorted(int(node) for node in raw_order[position:end]))
        position = end
    return np.asarray(ordered, dtype=np.int64)


def _require_sha256(value: object, *, label: str) -> None:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(character not in "0123456789abcdef" for character in value)
    ):
        raise RankingContractError(f"{label} must be a lower-case SHA-256 hex digest")


def _strict_manifest_int(value: object, *, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise RankingContractError(f"manifest {label} must be an integer")
    if value <= 0:
        raise RankingContractError(f"manifest {label} must be positive")
    return value
