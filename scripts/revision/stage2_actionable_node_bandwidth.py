"""Training-only node-domain spectral bandwidth for Stage 2 sensor selection.

The operator in this module is a weighted mean of physical-node graph
Laplacians and therefore has shape ``N x N``.  Its rotation-invariant effective
bandwidth ``K_op(epsilon)`` is the smallest residual-aware certified
low-frequency eigenspace-block endpoint meeting the energy target, counted in
physical nodes.  It is not a claim about a smaller mode boundary hidden inside
an unresolved near-degenerate block.  Truncated prefixes are reported as
unresolved until an independently verifiable eigenvalue-count certificate is
implemented; residuals alone cannot prove no lower mode was omitted.

The sparse interface is a correctness-oriented incremental core.  It does not
claim to provide a production full-spectrum solution for very large graphs.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import stat
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

CONTRACT = "stage2_actionable_node_bandwidth_v1"
TRAIN_GRAPH_CONTRACT = "stage2_train_only_multilayer_v2"
TRAINING_GRAPH_INPUT_MANIFEST_CONTRACT = "stage2_training_graph_input_manifest_v1"
TRAIN_SIGNAL_PREPROCESSING_CONTRACT = "stage2_train_only_centering_v1"
TRAIN_OBSERVATION_PREPROCESSING_CONTRACT = "stage2_train_only_observation_preprocessing_v1"
PROJECTOR_IDENTITY_CONTRACT = "stage2_low_frequency_projector_identity_v1"
K_OP_DEFINITION = "minimum_certified_low_frequency_eigenspace_block_endpoint"
MAX_BASIS_RELATIVE_RESIDUAL = 1.0e-7
_DEFAULT_ADJACENCY_KEYS = ("W_corr", "W_mi", "W_gran", "W_layer5")
_TRAIN_ONLY_SCOPE = "training_partition_only"
_TRAIN_SIGNAL_CENTERING = "subtract_per_node_training_mean"
_TRAIN_SIGNAL_NORMALIZATION = "none"
_SHA256_HEX_LENGTH = 64
_BASIS_IDENTITY_FIELDS = frozenset(
    {
        "contract",
        "train_index_sha256",
        "train_model_signal_sha256",
        "train_signal_sha256",
        "analysis_signal_sha256",
        "signal_preprocessing_contract",
        "signal_preprocessing_sha256",
        "observation_preprocessing_contract",
        "observation_preprocessing_sha256",
        "training_graph_input_manifest_contract",
        "training_graph_input_manifest_sha256",
        "graph_sha256",
        "operator_sha256",
        "basis_eigenvalues_sha256",
        "basis_eigenvectors_sha256",
        "basis_relative_residuals_sha256",
        "basis_mode_count",
        "spectrum_complete",
        "low_frequency_prefix_certified",
        "basis_backward_error_bound",
        "basis_orthogonality_error",
        "cutoff_projector_identity_sha256",
        "epsilon",
        "K_op",
        "K_op_definition",
        "resolved",
        "centered",
        "training_observation_count",
        "eigensolver_tolerance",
        "eigenspace_tolerance",
    }
)
_BASIS_STORAGE_ONLY_FIELDS = frozenset(
    {
        "node_count",
        "mode_count",
        "solver",
        "maximum_eigenpair_residual",
        "eigenvalues_sha256",
        "eigenvectors_sha256",
        "relative_residuals_sha256",
        "eigenvalues_dtype",
        "eigenvalues_shape",
        "eigenvectors_dtype",
        "eigenvectors_shape",
        "relative_residuals_dtype",
        "relative_residuals_shape",
        "identity_sha256",
    }
)


class IncompleteExclusiveWriteError(RuntimeError):
    """An exclusive output may exist but did not complete verified publication."""


@dataclass(frozen=True)
class OperatorAudit:
    """Numerical certificate for a symmetric positive-semidefinite operator."""

    node_count: int
    symmetry_error: float
    minimum_eigenvalue: float
    symmetry_tolerance: float
    psd_tolerance: float
    audit_solver: str
    symmetric: bool = True
    positive_semidefinite: bool = True


@dataclass(frozen=True)
class CollapsedNodeOperator:
    """A physical-node Laplacian and its construction identity."""

    operator: sp.csr_matrix
    weights: tuple[float, ...]
    component_names: tuple[str, ...]
    graph_sha256: str
    operator_sha256: str
    audit: OperatorAudit
    construction_json: str

    @property
    def node_count(self) -> int:
        return int(self.operator.shape[0])

    @property
    def construction_record(self) -> dict[str, Any]:
        """Return the immutable JSON construction preimage."""
        value = json.loads(self.construction_json)
        if not isinstance(value, dict):
            raise ValueError("collapsed-operator construction record must be an object")
        return value


@dataclass(frozen=True)
class NodeBasis:
    """Lowest-frequency eigenpairs of a physical-node operator."""

    eigenvalues: np.ndarray
    eigenvectors: np.ndarray
    spectrum_complete: bool
    solver: str
    operator_sha256: str
    eigenvalues_sha256: str
    eigenvectors_sha256: str
    relative_residuals: np.ndarray
    maximum_residual: float
    backward_error_bound: float
    orthogonality_error: float
    low_frequency_prefix_certified: bool

    @property
    def node_count(self) -> int:
        return int(self.eigenvectors.shape[0])

    @property
    def mode_count(self) -> int:
        return int(self.eigenvectors.shape[1])


@dataclass(frozen=True)
class SpectralEnergyCurve:
    """Training-signal energy accumulated over node-frequency projectors."""

    epsilon: float
    energy_total: float
    modal_energy: np.ndarray
    cumulative_energy: np.ndarray
    tail_energy: np.ndarray
    certified_block_ends: tuple[int, ...]
    block_energy: np.ndarray
    block_cumulative_energy: np.ndarray
    block_tail_energy: np.ndarray
    block_projector_error_bounds: np.ndarray
    block_captured_energy_lower_bounds: np.ndarray
    block_captured_energy_upper_bounds: np.ndarray
    K_op: int | None  # noqa: N815 - mathematical notation
    resolved: bool
    boundary_certified: bool
    eigengap: float | None
    boundary_residual_bound: float | None
    projector_error_bound: float | None
    coherence: float | None
    coherence_error_bound: float | None
    projector_identity_sha256: str | None
    projector_mode_count: int | None


@dataclass(frozen=True)
class ActionableBandwidthResult:
    """Auditable training-only node-bandwidth result."""

    epsilon: float
    K_op: int | None  # noqa: N815 - mathematical notation
    resolved: bool
    energy_total: float
    modal_energy: np.ndarray
    cumulative_energy: np.ndarray
    tail_energy: np.ndarray
    certified_block_ends: tuple[int, ...]
    block_energy: np.ndarray
    block_cumulative_energy: np.ndarray
    block_tail_energy: np.ndarray
    block_projector_error_bounds: np.ndarray
    block_captured_energy_lower_bounds: np.ndarray
    block_captured_energy_upper_bounds: np.ndarray
    eigengap: float | None
    boundary_residual_bound: float | None
    projector_error_bound: float | None
    coherence: float | None
    coherence_error_bound: float | None
    train_index_sha256: str
    train_model_signal_sha256: str
    train_signal_sha256: str
    analysis_signal_sha256: str
    signal_preprocessing_contract: str
    signal_preprocessing_sha256: str
    observation_preprocessing_contract: str
    observation_preprocessing_sha256: str
    training_graph_input_manifest_contract: str
    training_graph_input_manifest_sha256: str
    graph_sha256: str
    operator_sha256: str
    projector_identity_sha256: str | None
    projector_mode_count: int | None
    centered: bool
    training_observation_count: int
    eigensolver_tolerance: float
    eigenspace_tolerance: float
    basis: NodeBasis
    operator_audit: OperatorAudit
    component_names: tuple[str, ...]
    component_weights: tuple[float, ...]
    graph_construction_json: str

    @property
    def node_count(self) -> int:
        return self.basis.node_count

    def identity(self) -> dict[str, Any]:
        """Return the complete identity required for exclusive basis storage."""
        return {
            "contract": CONTRACT,
            "train_index_sha256": self.train_index_sha256,
            "train_model_signal_sha256": self.train_model_signal_sha256,
            "train_signal_sha256": self.train_signal_sha256,
            "analysis_signal_sha256": self.analysis_signal_sha256,
            "signal_preprocessing_contract": self.signal_preprocessing_contract,
            "signal_preprocessing_sha256": self.signal_preprocessing_sha256,
            "observation_preprocessing_contract": self.observation_preprocessing_contract,
            "observation_preprocessing_sha256": self.observation_preprocessing_sha256,
            "training_graph_input_manifest_contract": (self.training_graph_input_manifest_contract),
            "training_graph_input_manifest_sha256": (self.training_graph_input_manifest_sha256),
            "graph_sha256": self.graph_sha256,
            "operator_sha256": self.operator_sha256,
            "basis_eigenvalues_sha256": self.basis.eigenvalues_sha256,
            "basis_eigenvectors_sha256": self.basis.eigenvectors_sha256,
            "basis_relative_residuals_sha256": array_sha256(self.basis.relative_residuals),
            "basis_mode_count": self.basis.mode_count,
            "spectrum_complete": self.basis.spectrum_complete,
            "low_frequency_prefix_certified": self.basis.low_frequency_prefix_certified,
            "basis_backward_error_bound": self.basis.backward_error_bound,
            "basis_orthogonality_error": self.basis.orthogonality_error,
            "cutoff_projector_identity_sha256": self.projector_identity_sha256,
            "epsilon": self.epsilon,
            "K_op": self.K_op,
            "K_op_definition": K_OP_DEFINITION,
            "resolved": self.resolved,
            "centered": self.centered,
            "training_observation_count": self.training_observation_count,
            "eigensolver_tolerance": self.eigensolver_tolerance,
            "eigenspace_tolerance": self.eigenspace_tolerance,
        }

    def to_record(self) -> dict[str, Any]:
        """Return a JSON-compatible scientific result record."""
        cumulative_fraction = self.cumulative_energy / self.energy_total
        tail_fraction = self.tail_energy / self.energy_total
        return {
            "contract": CONTRACT,
            "node_count": self.node_count,
            "training_observation_count": self.training_observation_count,
            "centered": self.centered,
            "eigensolver_tolerance": self.eigensolver_tolerance,
            "eigenspace_tolerance": self.eigenspace_tolerance,
            "epsilon": self.epsilon,
            "K_op": self.K_op,
            "K_op_definition": K_OP_DEFINITION,
            "resolved": self.resolved,
            "spectrum_complete": self.basis.spectrum_complete,
            "low_frequency_prefix_certified": self.basis.low_frequency_prefix_certified,
            "mode_count": self.basis.mode_count,
            "solver": self.basis.solver,
            "eigenvalues": self.basis.eigenvalues.tolist(),
            "energy_total": self.energy_total,
            "modal_energy_basis_dependent_diagnostic": self.modal_energy.tolist(),
            "cumulative_energy_basis_dependent_diagnostic": self.cumulative_energy.tolist(),
            "tail_energy_basis_dependent_diagnostic": self.tail_energy.tolist(),
            "certified_block_ends": list(self.certified_block_ends),
            "block_energy": self.block_energy.tolist(),
            "block_cumulative_energy": self.block_cumulative_energy.tolist(),
            "block_tail_energy": self.block_tail_energy.tolist(),
            "block_projector_error_bounds": self.block_projector_error_bounds.tolist(),
            "block_captured_energy_lower_bounds": (
                self.block_captured_energy_lower_bounds.tolist()
            ),
            "block_captured_energy_upper_bounds": (
                self.block_captured_energy_upper_bounds.tolist()
            ),
            "cumulative_energy_fraction_basis_dependent_diagnostic": (cumulative_fraction.tolist()),
            "tail_energy_fraction_basis_dependent_diagnostic": tail_fraction.tolist(),
            "eigengap": self.eigengap,
            "boundary_residual_bound": self.boundary_residual_bound,
            "projector_error_bound": self.projector_error_bound,
            "coherence": self.coherence,
            "coherence_error_bound": self.coherence_error_bound,
            "train_index_sha256": self.train_index_sha256,
            "train_model_signal_sha256": self.train_model_signal_sha256,
            "train_signal_sha256": self.train_signal_sha256,
            "analysis_signal_sha256": self.analysis_signal_sha256,
            "signal_preprocessing_contract": self.signal_preprocessing_contract,
            "signal_preprocessing_sha256": self.signal_preprocessing_sha256,
            "observation_preprocessing_contract": self.observation_preprocessing_contract,
            "observation_preprocessing_sha256": self.observation_preprocessing_sha256,
            "training_graph_input_manifest_contract": (self.training_graph_input_manifest_contract),
            "training_graph_input_manifest_sha256": (self.training_graph_input_manifest_sha256),
            "graph_sha256": self.graph_sha256,
            "operator_sha256": self.operator_sha256,
            "cutoff_projector_identity_sha256": self.projector_identity_sha256,
            "basis_eigenvalues_sha256": self.basis.eigenvalues_sha256,
            "basis_eigenvectors_sha256": self.basis.eigenvectors_sha256,
            "projector_mode_count": self.projector_mode_count,
            "maximum_eigenpair_residual": self.basis.maximum_residual,
            "basis_backward_error_bound": self.basis.backward_error_bound,
            "basis_orthogonality_error": self.basis.orthogonality_error,
            "relative_eigenpair_residuals": self.basis.relative_residuals.tolist(),
            "component_names": list(self.component_names),
            "component_weights": list(self.component_weights),
            "graph_construction": json.loads(self.graph_construction_json),
            "operator_audit": asdict(self.operator_audit),
        }


def array_sha256(values: np.ndarray | Sequence[Any]) -> str:
    """Hash an array together with its dtype and shape."""
    array = np.ascontiguousarray(values)
    if array.dtype.hasobject:
        raise ValueError("object arrays do not have a portable byte identity")
    digest = hashlib.sha256()
    digest.update(str(array.dtype).encode("ascii"))
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.tobytes(order="C"))
    return digest.hexdigest()


def _as_real_csr(matrix: Any, *, label: str) -> sp.csr_matrix:
    if sp.issparse(matrix):
        value = matrix.tocsr(copy=True)
    else:
        dense = np.asarray(matrix)
        if dense.ndim != 2:
            raise ValueError(f"{label} must be a two-dimensional matrix")
        value = sp.csr_matrix(dense)
    if value.ndim != 2 or value.shape[0] != value.shape[1]:
        raise ValueError(f"{label} must be square")
    if value.shape[0] == 0:
        raise ValueError(f"{label} must not be empty")
    if np.iscomplexobj(value.data):
        if np.any(np.abs(np.imag(value.data)) > 0.0):
            raise ValueError(f"{label} must be real")
        value.data = np.real(value.data)
    value = value.astype(np.float64)
    value.sum_duplicates()
    value.sort_indices()
    value.eliminate_zeros()
    if not np.isfinite(value.data).all():
        raise ValueError(f"{label} contains a non-finite value")
    return value


def sparse_matrix_sha256(matrix: Any) -> str:
    """Hash a canonical CSR representation."""
    value = _as_real_csr(matrix, label="matrix")
    digest = hashlib.sha256()
    digest.update(np.asarray(value.shape, dtype=np.int64).tobytes())
    for array in (
        value.indptr.astype(np.int64, copy=False),
        value.indices.astype(np.int64, copy=False),
        value.data.astype(np.float64, copy=False),
    ):
        contiguous = np.ascontiguousarray(array)
        digest.update(str(contiguous.dtype).encode("ascii"))
        digest.update(np.asarray(contiguous.shape, dtype=np.int64).tobytes())
        digest.update(contiguous.tobytes())
    return digest.hexdigest()


def _maximum_absolute_entry(matrix: sp.csr_matrix) -> float:
    return float(np.max(np.abs(matrix.data))) if matrix.nnz else 0.0


def _symmetry_error(matrix: sp.csr_matrix) -> float:
    difference = (matrix - matrix.T).tocsr()
    difference.eliminate_zeros()
    return _maximum_absolute_entry(difference)


def _require_symmetric(
    matrix: sp.csr_matrix,
    *,
    label: str,
    tolerance: float,
) -> float:
    if not math.isfinite(tolerance) or tolerance < 0.0:
        raise ValueError("symmetry tolerance must be finite and non-negative")
    error = _symmetry_error(matrix)
    scale = max(1.0, _maximum_absolute_entry(matrix))
    if error > tolerance * scale:
        raise ValueError(
            f"{label} must be symmetric: maximum error {error:.3e} exceeds {tolerance * scale:.3e}"
        )
    return error


def audit_node_laplacian(
    operator: Any,
    *,
    symmetry_tolerance: float = 1.0e-11,
    psd_tolerance: float = 1.0e-9,
    dense_limit: int = 512,
) -> OperatorAudit:
    """Validate finiteness, symmetry and positive semidefiniteness.

    Large sparse operators use a smallest-algebraic eigenvalue calculation.
    Failure of that calculation is treated as a failed audit.
    """
    value = _as_real_csr(operator, label="node Laplacian")
    symmetry_error = _require_symmetric(value, label="node Laplacian", tolerance=symmetry_tolerance)
    if not math.isfinite(psd_tolerance) or psd_tolerance < 0.0:
        raise ValueError("PSD tolerance must be finite and non-negative")
    if dense_limit < 1:
        raise ValueError("dense_limit must be positive")

    scale = max(1.0, _maximum_absolute_entry(value))
    if value.nnz == 0:
        minimum = 0.0
        audit_solver = "zero-operator"
    elif value.shape[0] <= dense_limit:
        minimum = float(np.linalg.eigvalsh(value.toarray())[0])
        audit_solver = "dense-eigvalsh"
    else:
        try:
            minimum = float(
                spla.eigsh(
                    value,
                    k=1,
                    which="SA",
                    return_eigenvectors=False,
                    tol=min(1.0e-8, max(psd_tolerance * 0.1, 1.0e-12)),
                )[0]
            )
        except (spla.ArpackError, ValueError) as exc:
            raise ValueError(f"PSD audit did not converge: {exc}") from exc
        audit_solver = "sparse-smallest-algebraic"
    if not math.isfinite(minimum):
        raise ValueError("PSD audit returned a non-finite eigenvalue")
    if minimum < -psd_tolerance * scale:
        raise ValueError(
            f"node Laplacian is not positive semidefinite: minimum eigenvalue {minimum:.6e}"
        )
    return OperatorAudit(
        node_count=int(value.shape[0]),
        symmetry_error=symmetry_error,
        minimum_eigenvalue=minimum,
        symmetry_tolerance=float(symmetry_tolerance),
        psd_tolerance=float(psd_tolerance),
        audit_solver=audit_solver,
    )


def normalized_laplacian(
    adjacency: Any,
    *,
    symmetry_tolerance: float = 1.0e-11,
    psd_tolerance: float = 1.0e-9,
    audit_dense_limit: int = 512,
) -> sp.csr_matrix:
    """Construct ``D^-1/2 (D-A) D^-1/2`` from a valid adjacency."""
    value = _as_real_csr(adjacency, label="adjacency")
    _require_symmetric(value, label="adjacency", tolerance=symmetry_tolerance)
    scale = max(1.0, _maximum_absolute_entry(value))
    if value.nnz and float(value.data.min()) < -symmetry_tolerance * scale:
        raise ValueError("adjacency weights must be non-negative")
    if value.nnz:
        value.data[value.data < 0.0] = 0.0
    value.setdiag(0.0)
    value.eliminate_zeros()
    value = ((value + value.T) * 0.5).tocsr()
    value.sum_duplicates()
    value.sort_indices()
    degree = np.asarray(value.sum(axis=1), dtype=np.float64).ravel()
    if not np.isfinite(degree).all() or np.any(degree < 0.0):
        raise ValueError("adjacency has an invalid degree sequence")
    inverse_sqrt = np.zeros_like(degree)
    positive = degree > 0.0
    inverse_sqrt[positive] = 1.0 / np.sqrt(degree[positive])
    normalized_adjacency = sp.diags(inverse_sqrt) @ value @ sp.diags(inverse_sqrt)
    diagonal = positive.astype(np.float64)
    laplacian = (sp.diags(diagonal) - normalized_adjacency).tocsr()
    laplacian.eliminate_zeros()
    audit_node_laplacian(
        laplacian,
        symmetry_tolerance=symmetry_tolerance,
        psd_tolerance=psd_tolerance,
        dense_limit=audit_dense_limit,
    )
    return laplacian


def combinatorial_laplacian(
    adjacency: Any,
    *,
    symmetry_tolerance: float = 1.0e-11,
    psd_tolerance: float = 1.0e-9,
    audit_dense_limit: int = 512,
) -> sp.csr_matrix:
    """Construct ``D-A`` from a valid non-negative symmetric adjacency."""
    value = _as_real_csr(adjacency, label="adjacency")
    _require_symmetric(value, label="adjacency", tolerance=symmetry_tolerance)
    scale = max(1.0, _maximum_absolute_entry(value))
    if value.nnz and float(value.data.min()) < -symmetry_tolerance * scale:
        raise ValueError("adjacency weights must be non-negative")
    if value.nnz:
        value.data[value.data < 0.0] = 0.0
    value.setdiag(0.0)
    value.eliminate_zeros()
    value = ((value + value.T) * 0.5).tocsr()
    value.sum_duplicates()
    value.sort_indices()
    degree = np.asarray(value.sum(axis=1), dtype=np.float64).ravel()
    laplacian = (sp.diags(degree) - value).tocsr()
    laplacian.eliminate_zeros()
    audit_node_laplacian(
        laplacian,
        symmetry_tolerance=symmetry_tolerance,
        psd_tolerance=psd_tolerance,
        dense_limit=audit_dense_limit,
    )
    return laplacian


def _validated_weights(
    count: int,
    weights: Sequence[float] | Mapping[str, float] | None,
    names: tuple[str, ...],
) -> tuple[float, ...]:
    if weights is None:
        return tuple([1.0 / count] * count)
    if isinstance(weights, Mapping):
        if len(set(names)) != len(names):
            raise ValueError("mapping weights require unique component names")
        missing = set(names).difference(weights)
        extra = set(weights).difference(names)
        if missing or extra:
            raise ValueError(
                f"weight keys do not match components; missing={sorted(missing)}, "
                f"extra={sorted(extra)}"
            )
        raw = tuple(float(weights[name]) for name in names)
    else:
        raw = tuple(float(weight) for weight in weights)
        if len(raw) != count:
            raise ValueError(f"expected {count} component weights, received {len(raw)}")
    if not all(math.isfinite(weight) and weight >= 0.0 for weight in raw):
        raise ValueError("component weights must be finite and non-negative")
    total = math.fsum(raw)
    if not math.isclose(total, 1.0, rel_tol=0.0, abs_tol=1.0e-12):
        raise ValueError(f"explicit component weights must sum to one, received {total:.17g}")
    if not any(weight > 0.0 for weight in raw):
        raise ValueError("at least one component weight must be positive")
    return raw


def collapse_node_laplacians(
    laplacians: Sequence[Any],
    *,
    weights: Sequence[float] | Mapping[str, float] | None = None,
    names: Sequence[str] | None = None,
    symmetry_tolerance: float = 1.0e-11,
    psd_tolerance: float = 1.0e-9,
    audit_dense_limit: int = 512,
) -> CollapsedNodeOperator:
    """Form a physical-node operator with replication-safe default weights.

    With no explicit weights, exact duplicate Laplacians are one mathematical
    component: every unique Laplacian receives equal total weight.  The weight
    of a duplicate group is divided among its provenance entries, so adding a
    byte-identical copy cannot alter the operator or its node bandwidth.
    """
    matrices = tuple(laplacians)
    if not matrices:
        raise ValueError("at least one node Laplacian is required")
    names_were_provided = names is not None
    if names is None:
        component_names = tuple(f"component_{index:06d}" for index in range(len(matrices)))
    else:
        component_names = tuple(str(name) for name in names)
        if len(component_names) != len(matrices):
            raise ValueError("component name count does not match the Laplacian count")
    if any(not name for name in component_names):
        raise ValueError("component names must not be empty")
    if len(set(component_names)) != len(component_names):
        raise ValueError("component names must be unique")
    requested_weights = _validated_weights(len(matrices), weights, component_names)

    validated: list[sp.csr_matrix] = []
    digests: list[str] = []
    shape: tuple[int, int] | None = None
    for index, matrix in enumerate(matrices):
        value = _as_real_csr(matrix, label=f"node Laplacian {component_names[index]}")
        if shape is None:
            shape = value.shape
        elif value.shape != shape:
            raise ValueError("all node Laplacians must share one physical-node shape")
        audit_node_laplacian(
            value,
            symmetry_tolerance=symmetry_tolerance,
            psd_tolerance=psd_tolerance,
            dense_limit=audit_dense_limit,
        )
        validated.append(value)
        digests.append(sparse_matrix_sha256(value))
    assert shape is not None

    grouped: dict[str, tuple[sp.csr_matrix, list[int]]] = {}
    for index, digest in enumerate(digests):
        if digest not in grouped:
            grouped[digest] = (validated[index], [])
        grouped[digest][1].append(index)

    operator = sp.csr_matrix(shape, dtype=np.float64)
    effective_weights = [0.0] * len(validated)
    default_group_weight = 1.0 / len(grouped)
    group_records: list[dict[str, Any]] = []
    for digest in sorted(grouped):
        matrix, indices = grouped[digest]
        if weights is None:
            group_weight = default_group_weight
            per_entry_weight = group_weight / len(indices)
            for index in indices:
                effective_weights[index] = per_entry_weight
        else:
            group_weight = math.fsum(requested_weights[index] for index in indices)
            for index in indices:
                effective_weights[index] = requested_weights[index]
        if group_weight > 0.0:
            operator = operator + matrix * group_weight
        group_record: dict[str, Any] = {
            "laplacian_sha256": digest,
            "effective_weight_hex": float(group_weight).hex(),
            "replica_count": len(indices),
        }
        if names_were_provided:
            group_record["logical_component_names"] = sorted(
                component_names[index] for index in indices
            )
            group_record["logical_component_weights"] = sorted(
                (
                    {
                        "logical_component_name": component_names[index],
                        "effective_weight_hex": float(effective_weights[index]).hex(),
                    }
                    for index in indices
                ),
                key=lambda entry: entry["logical_component_name"],
            )
        group_records.append(group_record)
    operator = operator.tocsr()
    operator.sum_duplicates()
    operator.sort_indices()
    operator.eliminate_zeros()
    operator = ((operator + operator.T) * 0.5).tocsr()
    operator.sum_duplicates()
    operator.sort_indices()
    operator.eliminate_zeros()
    audit = audit_node_laplacian(
        operator,
        symmetry_tolerance=symmetry_tolerance,
        psd_tolerance=psd_tolerance,
        dense_limit=audit_dense_limit,
    )
    operator_digest = sparse_matrix_sha256(operator)
    graph_payload = {
        "contract": CONTRACT,
        "representation": "weighted_physical_node_laplacians",
        "node_count": shape[0],
        "default_weight_policy": (
            "equal_unique_laplacian" if weights is None else "explicit_component_weights"
        ),
        "components": group_records,
        "operator_sha256": operator_digest,
    }
    construction_json = json.dumps(
        graph_payload, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    graph_digest = hashlib.sha256(construction_json.encode("utf-8")).hexdigest()
    return CollapsedNodeOperator(
        operator=operator,
        weights=tuple(effective_weights),
        component_names=component_names,
        graph_sha256=graph_digest,
        operator_sha256=operator_digest,
        audit=audit,
        construction_json=construction_json,
    )


def _default_layer_keys(artifact: Mapping[str, Any]) -> tuple[str, ...]:
    selected: list[str] = []
    if artifact.get("W_road") is not None:
        selected.append("W_road")
    elif artifact.get("W_dist") is not None:
        selected.append("W_dist")
    selected.extend(key for key in _DEFAULT_ADJACENCY_KEYS if artifact.get(key) is not None)
    if not selected:
        raise ValueError("training graph artifact contains no recognized graph layer")
    return tuple(selected)


def _canonical_undirected_adjacency(
    adjacency: Any, *, label: str, symmetry_tolerance: float
) -> sp.csr_matrix:
    value = _as_real_csr(adjacency, label=label)
    _require_symmetric(value, label=label, tolerance=symmetry_tolerance)
    scale = max(1.0, _maximum_absolute_entry(value))
    if value.nnz and float(value.data.min()) < -symmetry_tolerance * scale:
        raise ValueError(f"{label} weights must be non-negative")
    if value.nnz:
        value.data[value.data < 0.0] = 0.0
    value.setdiag(0.0)
    value.eliminate_zeros()
    value = ((value + value.T) * 0.5).tocsr()
    value.sum_duplicates()
    value.sort_indices()
    value.eliminate_zeros()
    return value


def _collapse_layer5_adjacencies(
    raw_slices: Sequence[Any],
    *,
    mode: str,
    symmetry_tolerance: float,
) -> tuple[sp.csr_matrix, dict[str, Any]]:
    if mode not in {"stable", "mean", "persistence"}:
        raise ValueError("layer5_collapse must be 'stable', 'mean', or 'persistence'")
    if not raw_slices:
        raise ValueError("training graph artifact layer 'W_layer5' is empty")
    slices = tuple(
        _canonical_undirected_adjacency(
            value,
            label=f"W_layer5[{index}]",
            symmetry_tolerance=symmetry_tolerance,
        )
        for index, value in enumerate(raw_slices)
    )
    shape = slices[0].shape
    if any(value.shape != shape for value in slices[1:]):
        raise ValueError("all W_layer5 slices must share one physical-node shape")

    summed = sp.csr_matrix(shape, dtype=np.float64)
    presence_sum = sp.csr_matrix(shape, dtype=np.float64)
    slice_records: list[dict[str, Any]] = []
    for index, value in enumerate(slices):
        summed = summed + value
        presence = value.copy()
        if presence.nnz:
            presence.data = np.ones(presence.nnz, dtype=np.float64)
        presence_sum = presence_sum + presence
        slice_records.append(
            {
                "slice_index": index,
                "adjacency_sha256": sparse_matrix_sha256(value),
            }
        )
    mean = (summed * (1.0 / len(slices))).tocsr()
    persistence = (presence_sum * (1.0 / len(slices))).tocsr()
    if mode == "mean":
        collapsed = mean
    elif mode == "persistence":
        collapsed = persistence
    else:
        collapsed = mean.multiply(persistence).tocsr()
    collapsed = ((collapsed + collapsed.T) * 0.5).tocsr()
    collapsed.sum_duplicates()
    collapsed.sort_indices()
    collapsed.eliminate_zeros()
    record = {
        "reducer": f"layer5_{mode}",
        "slice_count": len(slices),
        "ordered_slices": slice_records,
        "collapsed_adjacency_sha256": sparse_matrix_sha256(collapsed),
    }
    return collapsed, record


def _expand_artifact_layers(
    artifact: Mapping[str, Any],
    layer_keys: Sequence[str] | None,
    *,
    layer5_collapse: str,
    symmetry_tolerance: float,
) -> tuple[tuple[str, ...], tuple[Any, ...], tuple[dict[str, Any], ...]]:
    keys = (
        _default_layer_keys(artifact)
        if layer_keys is None
        else tuple(str(key) for key in layer_keys)
    )
    if not keys:
        raise ValueError("layer_keys must not be empty")
    if len(set(keys)) != len(keys):
        raise ValueError("layer_keys must identify unique logical layers")
    names: list[str] = []
    matrices: list[Any] = []
    records: list[dict[str, Any]] = []
    for key in keys:
        if key not in artifact or artifact[key] is None:
            raise ValueError(f"training graph artifact is missing layer {key!r}")
        value = artifact[key]
        if key == "W_layer5":
            if not isinstance(value, (list, tuple)):
                raise ValueError("formal W_layer5 must be a non-empty temporal-slice list")
            matrix, reducer_record = _collapse_layer5_adjacencies(
                value,
                mode=layer5_collapse,
                symmetry_tolerance=symmetry_tolerance,
            )
            names.append(key)
            matrices.append(matrix)
            records.append({"logical_layer": key, **reducer_record})
        elif isinstance(value, (list, tuple)):
            raise ValueError(f"logical layer {key!r} must contain exactly one adjacency")
        else:
            names.append(key)
            matrices.append(value)
            records.append({"logical_layer": key, "reducer": "identity"})
    return tuple(names), tuple(matrices), tuple(records)


def _coordinate_sha256(values: Any) -> str:
    coordinates = np.asarray(values)
    if coordinates.ndim != 1 or coordinates.size == 0:
        raise ValueError("training graph coordinates must be a non-empty vector")
    if coordinates.dtype.hasobject:
        normalized = [
            item.isoformat() if hasattr(item, "isoformat") else str(item)
            for item in coordinates.tolist()
        ]
        payload = json.dumps(normalized, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return array_sha256(coordinates)


def _require_exact_string_keys(
    value: Any,
    required: set[str],
    *,
    label: str,
) -> Mapping[str, Any]:
    """Require one closed, unambiguous metadata object schema."""
    if not isinstance(value, Mapping):
        raise ValueError(f"{label} must be a mapping")
    keys = tuple(value.keys())
    if any(not isinstance(key, str) for key in keys):
        raise ValueError(f"{label} keys must be strings")
    actual = set(keys)
    missing = sorted(required.difference(actual))
    extra = sorted(actual.difference(required))
    if missing or extra:
        raise ValueError(f"{label} schema mismatch; missing={missing}, extra={extra}")
    return value


def _validated_graph_policy(value: Any) -> dict[str, Any]:
    integer_fields = (
        "layer_k",
        "pearson_screen_k",
        "mi_neighbors",
        "granger_lag",
        "layer5_min_samples",
    )
    required = set(integer_fields) | {"granger_alpha", "layer5_period"}
    value = _require_exact_string_keys(
        value,
        required,
        label="training graph_policy",
    )
    for key in integer_fields:
        if type(value[key]) is not int or value[key] < 1:
            raise ValueError(f"training graph_policy {key} must be a positive integer")
    alpha = value["granger_alpha"]
    if type(alpha) not in {int, float} or not math.isfinite(float(alpha)):
        raise ValueError("training graph_policy granger_alpha must be finite")
    if not 0.0 < float(alpha) <= 1.0:
        raise ValueError("training graph_policy granger_alpha must lie in (0, 1]")
    if value["layer5_period"] not in {"week", "month"}:
        raise ValueError("training graph_policy layer5_period must be 'week' or 'month'")
    normalized = _json_compatible(dict(value))
    normalized["granger_alpha"] = float(alpha)
    return normalized


def _validated_observation_preprocessing(
    value: Any,
    *,
    train_model_signal_sha256: str,
) -> tuple[dict[str, Any], str]:
    required = {
        "contract",
        "training_observations_future_independent",
        "detector_universe_fit_scope",
        "imputation_fit_scope",
        "imputation_method",
        "detector_eligibility_policy",
        "output_train_model_signal_sha256",
    }
    value = _require_exact_string_keys(
        value,
        required,
        label="training observation preprocessing",
    )
    exact = {
        "contract": TRAIN_OBSERVATION_PREPROCESSING_CONTRACT,
        "detector_universe_fit_scope": _TRAIN_ONLY_SCOPE,
        "imputation_fit_scope": _TRAIN_ONLY_SCOPE,
    }
    for key, expected in exact.items():
        if value.get(key) != expected:
            raise ValueError(f"training observation preprocessing requires {key}={expected!r}")
    if (
        type(value.get("training_observations_future_independent")) is not bool
        or not value["training_observations_future_independent"]
    ):
        raise ValueError("training observation preprocessing must certify future independence")
    method = value.get("imputation_method")
    if not isinstance(method, str) or not method or method != method.strip():
        raise ValueError("training observation preprocessing requires imputation_method")
    detector_policy = value.get("detector_eligibility_policy")
    if not isinstance(detector_policy, Mapping) or not detector_policy:
        raise ValueError("training observation preprocessing requires detector_eligibility_policy")
    if any(not isinstance(key, str) for key in detector_policy):
        raise ValueError("detector eligibility policy keys must be strings")
    completeness = detector_policy.get("minimum_training_completeness")
    if type(completeness) not in {int, float} or not math.isfinite(float(completeness)):
        raise ValueError(
            "detector eligibility policy requires finite minimum_training_completeness"
        )
    if not 0.0 <= float(completeness) <= 1.0:
        raise ValueError("minimum_training_completeness must lie in [0, 1]")
    normalized_detector_policy = _json_compatible(dict(detector_policy))
    normalized_detector_policy["minimum_training_completeness"] = float(completeness)
    output_digest = _require_sha256(
        value,
        "output_train_model_signal_sha256",
        label="training observation preprocessing",
    )
    if output_digest != train_model_signal_sha256:
        raise ValueError("observation preprocessing output does not match training model signal")
    normalized = {
        **exact,
        "training_observations_future_independent": True,
        "imputation_method": method,
        "detector_eligibility_policy": normalized_detector_policy,
        "output_train_model_signal_sha256": output_digest,
    }
    payload = json.dumps(
        normalized,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return normalized, hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _training_graph_metadata(artifact: Mapping[str, Any]) -> dict[str, Any]:
    metadata = artifact.get("meta")
    if not isinstance(metadata, Mapping):
        raise ValueError("training graph artifact metadata must be a mapping")
    if metadata.get("graph_contract") != TRAIN_GRAPH_CONTRACT:
        raise ValueError("training graph artifact contract mismatch")
    if metadata.get("graph_fit_scope") != _TRAIN_ONLY_SCOPE:
        raise ValueError("graph artifact is not training-only")
    selected: dict[str, Any] = {
        "graph_contract": TRAIN_GRAPH_CONTRACT,
        "graph_fit_scope": _TRAIN_ONLY_SCOPE,
    }
    if (
        metadata.get("training_graph_input_manifest_contract")
        != TRAINING_GRAPH_INPUT_MANIFEST_CONTRACT
    ):
        raise ValueError("training graph input manifest contract mismatch")
    selected["training_graph_input_manifest_contract"] = TRAINING_GRAPH_INPUT_MANIFEST_CONTRACT
    for key in (
        "graph_fingerprint",
        "train_index_sha256",
        "train_signal_sha256",
        "training_graph_input_manifest_sha256",
    ):
        selected[key] = _require_sha256(metadata, key, label="training graph metadata")
    preprocessing = metadata.get("signal_preprocessing")
    preprocessing_required = {
        "contract",
        "fit_scope",
        "source_signal_key",
        "centering",
        "normalization",
        "input_train_signal_sha256",
        "location_sha256",
        "scale_sha256",
        "output_train_signal_sha256",
    }
    preprocessing = _require_exact_string_keys(
        preprocessing,
        preprocessing_required,
        label="training signal_preprocessing",
    )
    expected_preprocessing_values = {
        "contract": TRAIN_SIGNAL_PREPROCESSING_CONTRACT,
        "fit_scope": _TRAIN_ONLY_SCOPE,
        "source_signal_key": "X_raw",
        "centering": _TRAIN_SIGNAL_CENTERING,
        "normalization": _TRAIN_SIGNAL_NORMALIZATION,
    }
    for key, expected in expected_preprocessing_values.items():
        if preprocessing.get(key) != expected:
            raise ValueError(f"training signal preprocessing requires {key}={expected!r}")
    preprocessing_identity = dict(expected_preprocessing_values)
    for key in (
        "input_train_signal_sha256",
        "location_sha256",
        "scale_sha256",
        "output_train_signal_sha256",
    ):
        preprocessing_identity[key] = _require_sha256(
            preprocessing,
            key,
            label="training signal preprocessing",
        )
    if "X_raw" not in artifact:
        raise ValueError(
            "training graph artifact must contain X_raw for preprocessing verification"
        )
    artifact_model_signal = np.asarray(artifact["X_raw"])
    if artifact_model_signal.ndim != 2 or artifact_model_signal.shape[0] == 0:
        raise ValueError("training graph artifact X_raw must have shape (observations, nodes)")
    if artifact_model_signal.dtype != np.dtype(np.float64):
        raise ValueError("training graph artifact X_raw must be stored as float64")
    if not np.isfinite(artifact_model_signal).all():
        raise ValueError("training graph artifact X_raw contains a non-finite value")
    model_signal_digest = array_sha256(artifact_model_signal)
    if model_signal_digest != preprocessing_identity["input_train_signal_sha256"]:
        raise ValueError("training graph artifact X_raw hash does not match preprocessing metadata")
    observation_preprocessing, observation_preprocessing_digest = (
        _validated_observation_preprocessing(
            metadata.get("observation_preprocessing"),
            train_model_signal_sha256=model_signal_digest,
        )
    )
    selected["observation_preprocessing"] = observation_preprocessing
    selected["observation_preprocessing_sha256"] = observation_preprocessing_digest
    if "X" not in artifact:
        raise ValueError("training graph artifact must contain its training signal X")
    artifact_signal = np.asarray(artifact["X"])
    if artifact_signal.ndim != 2 or artifact_signal.shape[0] == 0:
        raise ValueError("training graph artifact X must have shape (observations, nodes)")
    if artifact_signal.dtype != np.dtype(np.float64):
        raise ValueError("training graph artifact X must be stored as float64")
    if not np.isfinite(artifact_signal).all():
        raise ValueError("training graph artifact X contains a non-finite value")
    if artifact_signal.shape != artifact_model_signal.shape:
        raise ValueError("training graph artifact X and X_raw shapes do not match")
    if array_sha256(artifact_signal) != selected["train_signal_sha256"]:
        raise ValueError("training graph artifact X hash does not match its metadata")
    location = artifact_model_signal.mean(axis=0, keepdims=True)
    scale = np.ones((1, artifact_model_signal.shape[1]), dtype=np.float64)
    if array_sha256(location) != preprocessing_identity["location_sha256"]:
        raise ValueError("training signal location is not the per-node training mean")
    if array_sha256(scale) != preprocessing_identity["scale_sha256"]:
        raise ValueError("training signal scale is not the declared identity normalization")
    expected_signal = artifact_model_signal - location
    if not np.array_equal(artifact_signal, expected_signal):
        raise ValueError("training graph artifact X is not centered using its training rows only")
    if array_sha256(artifact_signal) != preprocessing_identity["output_train_signal_sha256"]:
        raise ValueError("training graph artifact X hash does not match preprocessing output")
    if preprocessing_identity["output_train_signal_sha256"] != selected["train_signal_sha256"]:
        raise ValueError("training graph and preprocessing output signal identities disagree")
    preprocessing_json = json.dumps(
        preprocessing_identity,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    selected["signal_preprocessing"] = preprocessing_identity
    selected["signal_preprocessing_sha256"] = hashlib.sha256(
        preprocessing_json.encode("utf-8")
    ).hexdigest()
    if "dates" not in artifact:
        raise ValueError("training graph artifact must contain its training coordinates")
    coordinates = np.asarray(artifact["dates"])
    if coordinates.ndim != 1 or coordinates.size != artifact_signal.shape[0]:
        raise ValueError("training graph coordinates do not align with X")
    selected["train_coordinates_sha256"] = _coordinate_sha256(coordinates)
    selected["graph_policy"] = _validated_graph_policy(metadata.get("graph_policy"))
    return selected


def collapsed_node_laplacian_from_artifact(
    artifact: Mapping[str, Any],
    *,
    layer_keys: Sequence[str] | None = None,
    layer_weights: Sequence[float] | Mapping[str, float] | None = None,
    laplacian_type: str = "normalized",
    layer5_collapse: str = "stable",
    symmetry_tolerance: float = 1.0e-11,
    psd_tolerance: float = 1.0e-9,
    audit_dense_limit: int = 512,
) -> CollapsedNodeOperator:
    """Build a physical-node operator from graph layers in a training artifact."""
    training_identity = _training_graph_metadata(artifact)
    names, adjacency_layers, layer_records = _expand_artifact_layers(
        artifact,
        layer_keys,
        layer5_collapse=layer5_collapse,
        symmetry_tolerance=symmetry_tolerance,
    )
    if laplacian_type == "normalized":
        constructor = normalized_laplacian
    elif laplacian_type == "combinatorial":
        constructor = combinatorial_laplacian
    else:
        raise ValueError("laplacian_type must be 'normalized' or 'combinatorial'")
    laplacians = tuple(
        constructor(
            adjacency,
            symmetry_tolerance=symmetry_tolerance,
            psd_tolerance=psd_tolerance,
            audit_dense_limit=audit_dense_limit,
        )
        for adjacency in adjacency_layers
    )
    collapsed = collapse_node_laplacians(
        laplacians,
        weights=layer_weights,
        names=names,
        symmetry_tolerance=symmetry_tolerance,
        psd_tolerance=psd_tolerance,
        audit_dense_limit=audit_dense_limit,
    )
    layer_entries = []
    for record, adjacency, laplacian, weight in zip(
        layer_records, adjacency_layers, laplacians, collapsed.weights, strict=True
    ):
        adjacency_csr = _as_real_csr(
            adjacency,
            label=f"adjacency {record['logical_layer']}",
        )
        isolated_node_count = int(
            np.count_nonzero(np.asarray(adjacency_csr.sum(axis=1)).ravel() == 0.0)
        )
        layer_entries.append(
            {
                **record,
                "adjacency_sha256": sparse_matrix_sha256(adjacency_csr),
                "laplacian_sha256": sparse_matrix_sha256(laplacian),
                "effective_weight_hex": float(weight).hex(),
                "isolated_node_count": isolated_node_count,
            }
        )
    layer_entries.sort(key=lambda entry: str(entry["logical_layer"]))
    payload = {
        "contract": CONTRACT,
        "representation": "training_only_logical_layer_collapsed_node_operator",
        "laplacian_type": laplacian_type,
        "normalized_laplacian_isolated_node_diagonal": (
            0.0 if laplacian_type == "normalized" else None
        ),
        "layer5_collapse": layer5_collapse if "W_layer5" in names else None,
        "weight_policy": collapsed.construction_record["default_weight_policy"],
        "node_count": collapsed.node_count,
        "layers": layer_entries,
        "training_graph_identity": training_identity,
        "operator_sha256": collapsed.operator_sha256,
    }
    construction_json = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    graph_digest = hashlib.sha256(construction_json.encode("utf-8")).hexdigest()
    return replace(
        collapsed,
        graph_sha256=graph_digest,
        construction_json=construction_json,
    )


# A concise alias for callers that construct the operator directly from an artifact.
build_collapsed_node_laplacian = collapsed_node_laplacian_from_artifact


def spectral_projector_identity_sha256(operator_sha256: str, rank: int) -> str:
    """Identify a certified low-frequency projector without hashing floating U.

    For one exact symmetric operator, a rank ending at a certified spectral
    boundary uniquely identifies the sum of its lowest spectral projectors.
    Numerical eigenvector bytes are tracked separately and are never treated as
    a rotation-invariant mathematical identity.
    """
    operator_digest = _require_sha256(
        {"operator_sha256": operator_sha256},
        "operator_sha256",
        label="projector identity",
    )
    if type(rank) is not int:
        raise ValueError("projector rank must be an integer")
    projector_rank = rank
    if projector_rank < 1:
        raise ValueError("projector rank must be positive")
    payload = {
        "contract": PROJECTOR_IDENTITY_CONTRACT,
        "operator_sha256": operator_digest,
        "rank": projector_rank,
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _audit_node_basis(
    basis: NodeBasis,
    *,
    operator: Any | None = None,
    orthogonality_tolerance: float = 1.0e-8,
) -> NodeBasis:
    eigenvalues = np.asarray(basis.eigenvalues)
    eigenvectors = np.asarray(basis.eigenvectors)
    residuals = np.asarray(basis.relative_residuals)
    if eigenvalues.ndim != 1 or eigenvalues.size == 0:
        raise ValueError("node-basis eigenvalues must be a non-empty vector")
    if eigenvectors.ndim != 2 or eigenvectors.shape[0] == 0:
        raise ValueError("node-basis eigenvectors must have shape (N, K)")
    if eigenvectors.shape[1] != eigenvalues.size:
        raise ValueError("node-basis eigenvalue and eigenvector counts differ")
    if eigenvectors.shape[1] > eigenvectors.shape[0]:
        raise ValueError("node-basis rank cannot exceed its node count")
    if any(array.dtype != np.dtype(np.float64) for array in (eigenvalues, eigenvectors, residuals)):
        raise ValueError("node-basis arrays must be stored as float64")
    if type(basis.spectrum_complete) is not bool:
        raise ValueError("node-basis spectrum_complete flag must be boolean")
    if basis.spectrum_complete != (eigenvectors.shape[1] == eigenvectors.shape[0]):
        raise ValueError("node-basis spectrum_complete flag is inconsistent")
    if type(basis.low_frequency_prefix_certified) is not bool:
        raise ValueError("node-basis low-frequency prefix certificate must be boolean")
    if basis.solver not in {"dense-eigh", "sparse-eigsh-smallest-algebraic"}:
        raise ValueError("node-basis solver identity is unsupported")
    expected_prefix_certificate = basis.solver == "dense-eigh" and basis.spectrum_complete
    if basis.low_frequency_prefix_certified != expected_prefix_certificate:
        raise ValueError("node-basis low-frequency prefix certificate is inconsistent")
    if basis.spectrum_complete and not basis.low_frequency_prefix_certified:
        raise ValueError("a complete node basis must have a certified frequency ordering")
    if not np.isfinite(eigenvalues).all() or not np.isfinite(eigenvectors).all():
        raise ValueError("node basis contains a non-finite value")
    order_scale = np.maximum(1.0, np.maximum(np.abs(eigenvalues[:-1]), np.abs(eigenvalues[1:])))
    if eigenvalues.size > 1 and np.any(np.diff(eigenvalues) < -1.0e-12 * order_scale):
        raise ValueError("node-basis eigenvalues are not sorted")
    gram = eigenvectors.T @ eigenvectors
    orthogonality_error = float(np.linalg.norm(gram - np.eye(eigenvectors.shape[1]), ord=2))
    if not np.allclose(
        gram,
        np.eye(eigenvectors.shape[1]),
        rtol=orthogonality_tolerance,
        atol=orthogonality_tolerance,
    ):
        raise ValueError("node-basis eigenvectors are not orthonormal")
    if type(basis.orthogonality_error) not in {int, float}:
        raise ValueError("node-basis orthogonality error must be a real scalar")
    if not math.isfinite(float(basis.orthogonality_error)) or not math.isclose(
        orthogonality_error,
        float(basis.orthogonality_error),
        rel_tol=1.0e-6,
        abs_tol=1.0e-15,
    ):
        raise ValueError("node-basis orthogonality error is inconsistent")
    if residuals.ndim != 1 or residuals.shape != eigenvalues.shape:
        raise ValueError("node-basis residual vector has the wrong shape")
    if not np.isfinite(residuals).all() or np.any(residuals < 0.0):
        raise ValueError("node-basis residuals must be finite and non-negative")
    if type(basis.maximum_residual) not in {int, float}:
        raise ValueError("node-basis maximum residual must be a real scalar")
    maximum = float(np.max(residuals))
    if not math.isclose(maximum, float(basis.maximum_residual), rel_tol=1.0e-12, abs_tol=1.0e-15):
        raise ValueError("node-basis maximum residual is inconsistent")
    if maximum > MAX_BASIS_RELATIVE_RESIDUAL:
        raise ValueError(
            f"node-basis residual {maximum:.3e} exceeds {MAX_BASIS_RELATIVE_RESIDUAL:.3e}"
        )
    absolute_residual_bounds = residuals * np.maximum(1.0, np.abs(eigenvalues))
    if type(basis.backward_error_bound) not in {int, float}:
        raise ValueError("node-basis backward error bound must be a real scalar")
    stored_backward_error = float(basis.backward_error_bound)
    retained_residual_bound = float(np.linalg.norm(absolute_residual_bounds))
    if not math.isfinite(stored_backward_error) or stored_backward_error < 0.0:
        raise ValueError("node-basis backward error bound is invalid")
    if stored_backward_error + 1.0e-15 < retained_residual_bound:
        raise ValueError("node-basis backward error does not bound retained residuals")
    if basis.spectrum_complete and not math.isclose(
        stored_backward_error,
        retained_residual_bound,
        rel_tol=1.0e-6,
        abs_tol=1.0e-15,
    ):
        raise ValueError("complete node-basis backward error bound is inconsistent")
    _require_sha256(basis.__dict__, "operator_sha256", label="node basis")
    if basis.eigenvalues_sha256 != array_sha256(eigenvalues):
        raise ValueError("node-basis eigenvalue hash mismatch")
    if basis.eigenvectors_sha256 != array_sha256(eigenvectors):
        raise ValueError("node-basis eigenvector hash mismatch")

    verified_basis = basis
    if operator is not None:
        value = _as_real_csr(operator, label="node Laplacian")
        if value.shape[0] != eigenvectors.shape[0]:
            raise ValueError("node basis and operator node counts differ")
        if sparse_matrix_sha256(value) != basis.operator_sha256:
            raise ValueError("node basis does not belong to the supplied operator")
        recomputed = value @ eigenvectors - eigenvectors * eigenvalues[None, :]
        recomputed_norms = np.linalg.norm(recomputed, axis=0) / np.maximum(1.0, np.abs(eigenvalues))
        if not np.isfinite(recomputed_norms).all():
            raise ValueError("operator-verified node-basis residual is non-finite")
        verified_residuals = np.ascontiguousarray(np.maximum(residuals, recomputed_norms))
        verified_maximum = float(np.max(verified_residuals))
        if verified_maximum > MAX_BASIS_RELATIVE_RESIDUAL:
            raise ValueError(
                "operator-verified node-basis residual "
                f"{verified_maximum:.3e} exceeds {MAX_BASIS_RELATIVE_RESIDUAL:.3e}"
            )
        verified_basis = replace(
            basis,
            relative_residuals=verified_residuals,
            maximum_residual=verified_maximum,
            backward_error_bound=max(
                stored_backward_error,
                float(np.linalg.norm(recomputed)),
                float(np.linalg.norm(verified_residuals * np.maximum(1.0, np.abs(eigenvalues)))),
            ),
            orthogonality_error=max(
                float(basis.orthogonality_error),
                orthogonality_error,
            ),
        )
    return verified_basis


def compute_low_frequency_basis(
    operator: Any,
    *,
    mode_count: int | None = None,
    solver: str = "auto",
    dense_limit: int = 512,
    tolerance: float = 1.0e-10,
    maximum_iterations: int | None = None,
    symmetry_tolerance: float = 1.0e-11,
    psd_tolerance: float = 1.0e-9,
) -> NodeBasis:
    """Compute a complete dense or explicitly truncated sparse node basis."""
    value = _as_real_csr(operator, label="node Laplacian")
    audit_node_laplacian(
        value,
        symmetry_tolerance=symmetry_tolerance,
        psd_tolerance=psd_tolerance,
        dense_limit=dense_limit,
    )
    node_count = int(value.shape[0])
    if solver not in {"auto", "dense", "sparse"}:
        raise ValueError("solver must be 'auto', 'dense', or 'sparse'")
    if not math.isfinite(tolerance) or tolerance <= 0.0:
        raise ValueError("eigensolver tolerance must be finite and positive")
    chosen_solver = "dense" if solver == "auto" and node_count <= dense_limit else solver
    if chosen_solver == "auto":
        chosen_solver = "sparse"

    if chosen_solver == "dense":
        certificate_eigenvalues, certificate_eigenvectors = np.linalg.eigh(value.toarray())
        if mode_count is not None:
            if mode_count < 1 or mode_count > node_count:
                raise ValueError("dense mode_count must lie in [1, N]")
        retained_modes = node_count if mode_count is None else int(mode_count)
        spectrum_complete = retained_modes == node_count
        solver_label = "dense-eigh"
    else:
        if node_count < 2:
            raise ValueError("sparse eigensolver requires at least two nodes")
        if mode_count is None:
            raise ValueError("large or sparse analysis requires an explicit truncated mode_count")
        if mode_count < 1 or mode_count >= node_count:
            raise ValueError("sparse mode_count must lie in [1, N-1]")
        try:
            operator_seed = int(sparse_matrix_sha256(value)[:16], 16)
            initial_vector = np.random.default_rng(operator_seed).standard_normal(node_count)
            initial_vector /= np.linalg.norm(initial_vector)
            certificate_eigenvalues, certificate_eigenvectors = spla.eigsh(
                value,
                k=int(mode_count),
                which="SA",
                tol=tolerance,
                maxiter=maximum_iterations,
                v0=initial_vector,
            )
        except spla.ArpackError as exc:
            raise ValueError(f"sparse eigensolver did not converge: {exc}") from exc
        order = np.argsort(certificate_eigenvalues, kind="stable")
        certificate_eigenvalues = certificate_eigenvalues[order]
        certificate_eigenvectors = certificate_eigenvectors[:, order]
        retained_modes = int(mode_count)
        spectrum_complete = False
        solver_label = "sparse-eigsh-smallest-algebraic"

    certificate_eigenvalues = np.asarray(certificate_eigenvalues, dtype=np.float64)
    certificate_eigenvectors = np.asarray(certificate_eigenvectors, dtype=np.float64)
    if (
        not np.isfinite(certificate_eigenvalues).all()
        or not np.isfinite(certificate_eigenvectors).all()
    ):
        raise ValueError("eigendecomposition contains a non-finite value")
    scale = max(1.0, _maximum_absolute_entry(value))
    if float(certificate_eigenvalues.min()) < -psd_tolerance * scale:
        raise ValueError("eigendecomposition found a negative operator eigenvalue")
    certificate_eigenvalues[np.abs(certificate_eigenvalues) <= psd_tolerance * scale] = 0.0
    certificate_gram = certificate_eigenvectors.T @ certificate_eigenvectors
    if not np.allclose(
        certificate_gram,
        np.eye(certificate_eigenvectors.shape[1]),
        rtol=1.0e-7,
        atol=1.0e-9,
    ):
        raise ValueError("eigensolver returned a non-orthonormal node basis")
    certificate_residual = (
        value @ certificate_eigenvectors
        - certificate_eigenvectors * certificate_eigenvalues[None, :]
    )
    backward_error_bound = float(np.linalg.norm(certificate_residual))
    eigenvalues = certificate_eigenvalues[:retained_modes]
    eigenvectors = certificate_eigenvectors[:, :retained_modes]
    gram = eigenvectors.T @ eigenvectors
    orthogonality_error = float(np.linalg.norm(gram - np.eye(eigenvectors.shape[1]), ord=2))
    residual = value @ eigenvectors - eigenvectors * eigenvalues[None, :]
    residual_norms = np.linalg.norm(residual, axis=0) / np.maximum(1.0, np.abs(eigenvalues))
    maximum_residual = float(np.max(residual_norms))
    residual_limit = MAX_BASIS_RELATIVE_RESIDUAL
    if not math.isfinite(maximum_residual) or maximum_residual > residual_limit:
        raise ValueError(f"eigenpair residual {maximum_residual:.3e} exceeds {residual_limit:.3e}")
    eigenvalues = np.ascontiguousarray(eigenvalues)
    eigenvectors = np.ascontiguousarray(eigenvectors)
    residual_norms = np.ascontiguousarray(residual_norms)
    basis = NodeBasis(
        eigenvalues=eigenvalues,
        eigenvectors=eigenvectors,
        spectrum_complete=spectrum_complete,
        solver=solver_label,
        operator_sha256=sparse_matrix_sha256(value),
        eigenvalues_sha256=array_sha256(eigenvalues),
        eigenvectors_sha256=array_sha256(eigenvectors),
        relative_residuals=residual_norms,
        maximum_residual=maximum_residual,
        backward_error_bound=backward_error_bound,
        orthogonality_error=orthogonality_error,
        low_frequency_prefix_certified=(chosen_solver == "dense" and spectrum_complete),
    )
    basis = _audit_node_basis(basis, operator=value)
    basis.eigenvalues.setflags(write=False)
    basis.eigenvectors.setflags(write=False)
    basis.relative_residuals.setflags(write=False)
    return basis


def _certified_eigenspace_block_ends(
    basis: NodeBasis, *, relative_tolerance: float
) -> tuple[int, ...]:
    """Return block ends separated beyond a global backward-error bound."""
    if not basis.low_frequency_prefix_certified:
        return ()
    eigenvalues = basis.eigenvalues
    perturbation = _basis_perturbation_bound(basis)
    ends: list[int] = []
    for index in range(1, eigenvalues.size):
        scale = max(1.0, abs(float(eigenvalues[index - 1])), abs(float(eigenvalues[index])))
        gap = float(eigenvalues[index] - eigenvalues[index - 1])
        if gap > relative_tolerance * scale + 2.0 * perturbation:
            ends.append(index)
    if basis.spectrum_complete:
        ends.append(int(eigenvalues.size))
    return tuple(ends)


def _basis_perturbation_bound(basis: NodeBasis) -> float:
    """Bound spectral perturbation from residual and orthogonality defects."""
    spectral_scale = max(1.0, float(np.max(np.abs(basis.eigenvalues))))
    return float(basis.backward_error_bound + spectral_scale * basis.orthogonality_error)


def _projector_error_bound(basis: NodeBasis, block_end: int) -> float:
    """Conservative Davis--Kahan bound for one certified low-frequency block."""
    if block_end == basis.node_count and basis.spectrum_complete:
        return 0.0
    if not 1 <= block_end < basis.mode_count:
        raise ValueError("projector error requires a computed successor eigenvalue")
    gap = float(basis.eigenvalues[block_end] - basis.eigenvalues[block_end - 1])
    perturbation = _basis_perturbation_bound(basis)
    separation = gap - 2.0 * perturbation
    if separation <= 0.0:
        raise ValueError("projector boundary lacks positive residual-aware separation")
    return float(
        min(
            1.0,
            2.0 * perturbation / separation + 2.0 * basis.orthogonality_error,
        )
    )


def spectral_energy_curve(
    training_signal: np.ndarray,
    basis: NodeBasis,
    *,
    epsilon: float,
    operator: Any | None = None,
    audit_dense_limit: int = 512,
    eigenspace_tolerance: float = 1.0e-8,
    parseval_tolerance: float = 1.0e-8,
) -> SpectralEnergyCurve:
    """Compute energy diagnostics and an operator-verified ``K_op`` when possible.

    ``operator=None`` is retained for diagnostic compatibility but can never
    produce a certified eigenspace boundary or ``K_op``.  Formal certification
    requires re-evaluating every stored eigenpair against the exact operator.
    """
    if operator is None:
        basis = _audit_node_basis(basis)
        operator_verified = False
    else:
        verified_operator = _as_real_csr(operator, label="node Laplacian")
        audit_node_laplacian(verified_operator, dense_limit=audit_dense_limit)
        basis = _audit_node_basis(basis, operator=verified_operator)
        operator_verified = True
    signal = np.asarray(training_signal, dtype=np.float64)
    if signal.ndim != 2 or signal.shape[1] != basis.node_count:
        raise ValueError("training signal must have shape (observations, physical nodes)")
    if signal.shape[0] == 0:
        raise ValueError("training signal must contain at least one observation")
    if not np.isfinite(signal).all():
        raise ValueError("training signal contains a non-finite value")
    if not math.isfinite(epsilon) or not 0.0 <= epsilon < 1.0:
        raise ValueError("epsilon must be finite and lie in [0, 1)")
    if not math.isfinite(eigenspace_tolerance) or eigenspace_tolerance < 0.0:
        raise ValueError("eigenspace tolerance must be finite and non-negative")
    if not math.isfinite(parseval_tolerance) or parseval_tolerance <= 0.0:
        raise ValueError("Parseval tolerance must be finite and positive")

    energy_total = float(np.einsum("ij,ij->", signal, signal))
    if not math.isfinite(energy_total) or energy_total <= 0.0:
        raise ValueError("zero or invalid training-signal energy")
    coefficients = signal @ basis.eigenvectors
    modal_energy = np.einsum("ij,ij->j", coefficients, coefficients)
    if not np.isfinite(modal_energy).all() or np.any(modal_energy < 0.0):
        raise ValueError("invalid modal energy")
    cumulative = np.cumsum(modal_energy, dtype=np.float64)
    overshoot = float(cumulative[-1] - energy_total)
    if overshoot > parseval_tolerance * max(1.0, energy_total):
        raise ValueError("modal energy exceeds total signal energy")
    if basis.spectrum_complete and not math.isclose(
        float(cumulative[-1]),
        energy_total,
        rel_tol=parseval_tolerance,
        abs_tol=parseval_tolerance,
    ):
        raise ValueError("complete node basis violates Parseval's identity")
    tail = energy_total - cumulative
    tiny_negative = (tail < 0.0) & (np.abs(tail) <= parseval_tolerance * max(1.0, energy_total))
    tail[tiny_negative] = 0.0

    threshold = (1.0 - epsilon) * energy_total
    block_ends = (
        _certified_eigenspace_block_ends(basis, relative_tolerance=eigenspace_tolerance)
        if operator_verified
        else ()
    )
    block_cumulative = np.asarray(
        [
            energy_total
            if end == basis.node_count and basis.spectrum_complete
            else cumulative[end - 1]
            for end in block_ends
        ],
        dtype=np.float64,
    )
    block_energy = np.diff(np.r_[0.0, block_cumulative])
    block_tail = energy_total - block_cumulative
    tiny_block_tail = (block_tail < 0.0) & (
        np.abs(block_tail) <= parseval_tolerance * max(1.0, energy_total)
    )
    block_tail[tiny_block_tail] = 0.0
    block_projector_errors = np.asarray(
        [_projector_error_bound(basis, end) for end in block_ends],
        dtype=np.float64,
    )
    block_lower = np.maximum(
        0.0,
        block_cumulative - energy_total * block_projector_errors,
    )
    block_upper = np.minimum(
        energy_total,
        block_cumulative + energy_total * block_projector_errors,
    )
    K_op: int | None = None
    selected_block_index: int | None = None
    previous_upper = 0.0
    for block_index, end in enumerate(block_ends):
        if block_lower[block_index] >= threshold:
            if previous_upper < threshold:
                selected_block_index = block_index
                K_op = int(end)
            break
        if block_upper[block_index] >= threshold:
            # The true projector may or may not cross here, so no later block
            # can be certified as the *minimum* bandwidth.
            break
        previous_upper = float(block_upper[block_index])
    resolved = K_op is not None
    if resolved:
        assert K_op is not None
        assert selected_block_index is not None
        projector_error = float(block_projector_errors[selected_block_index])
        projector_digest = spectral_projector_identity_sha256(basis.operator_sha256, K_op)
        if K_op == basis.node_count and basis.spectrum_complete:
            coherence = 1.0
            coherence_error = 0.0
        else:
            vectors = basis.eigenvectors[:, :K_op]
            leverage = np.einsum("ij,ij->i", vectors, vectors)
            coherence = float((basis.node_count / K_op) * np.max(leverage))
            coherence_error = float((basis.node_count / K_op) * projector_error)
        coherence_tolerance = max(
            1.0e-10,
            (basis.node_count / K_op) * basis.orthogonality_error,
        )
        if (
            not math.isfinite(coherence)
            or coherence < 1.0 - coherence_tolerance
            or coherence > basis.node_count / K_op + coherence_tolerance
        ):
            raise ValueError("node-subspace coherence is outside its mathematical range")
        if K_op < basis.mode_count:
            eigengap = float(basis.eigenvalues[K_op] - basis.eigenvalues[K_op - 1])
            boundary_residual_bound = float(2.0 * _basis_perturbation_bound(basis))
        else:
            eigengap = None
            boundary_residual_bound = None
        projector_mode_count = K_op
    else:
        projector_digest = None
        projector_mode_count = None
        projector_error = None
        coherence = None
        coherence_error = None
        eigengap = None
        boundary_residual_bound = None
    return SpectralEnergyCurve(
        epsilon=float(epsilon),
        energy_total=energy_total,
        modal_energy=modal_energy,
        cumulative_energy=cumulative,
        tail_energy=tail,
        certified_block_ends=block_ends,
        block_energy=block_energy,
        block_cumulative_energy=block_cumulative,
        block_tail_energy=block_tail,
        block_projector_error_bounds=block_projector_errors,
        block_captured_energy_lower_bounds=block_lower,
        block_captured_energy_upper_bounds=block_upper,
        K_op=K_op,
        resolved=resolved,
        boundary_certified=resolved,
        eigengap=eigengap,
        boundary_residual_bound=boundary_residual_bound,
        projector_error_bound=projector_error,
        coherence=coherence,
        coherence_error_bound=coherence_error,
        projector_identity_sha256=projector_digest,
        projector_mode_count=projector_mode_count,
    )


def _validated_training_signal(
    training_model_signal: np.ndarray, train_indices: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    model_signal = np.asarray(training_model_signal)
    if model_signal.ndim != 2:
        raise ValueError("training model signal must have shape (training rows, physical nodes)")
    if model_signal.dtype != np.dtype(np.float64):
        raise ValueError("training model signal must be stored as float64")
    raw_indices = np.asarray(train_indices)
    if raw_indices.ndim != 1 or not np.issubdtype(raw_indices.dtype, np.integer):
        raise ValueError("training indices must be a one-dimensional integer array")
    indices = np.asarray(raw_indices, dtype=np.int64)
    if indices.size == 0:
        raise ValueError("training indices must not be empty")
    if int(indices.min()) < 0 or (indices.size > 1 and np.any(np.diff(indices) <= 0)):
        raise ValueError("training indices must be unique, non-negative, and increasing")
    if model_signal.shape[0] != indices.size:
        raise ValueError("formal analysis accepts only the validation-visible training model rows")
    selected = np.ascontiguousarray(model_signal)
    if not np.isfinite(selected).all():
        raise ValueError("training model signal contains a non-finite value")
    return selected, indices


def _validate_artifact_training_identity(
    artifact: Mapping[str, Any], training_model_signal: np.ndarray, train_indices: np.ndarray
) -> dict[str, Any]:
    metadata = _training_graph_metadata(artifact)
    if metadata["train_index_sha256"] != array_sha256(train_indices):
        raise ValueError("training index hash does not match graph artifact")
    preprocessing = metadata["signal_preprocessing"]
    if preprocessing["input_train_signal_sha256"] != array_sha256(training_model_signal):
        raise ValueError("training model signal hash does not match graph artifact")
    artifact_model_signal = np.asarray(artifact["X_raw"])
    if artifact_model_signal.shape != training_model_signal.shape or not np.array_equal(
        artifact_model_signal, training_model_signal
    ):
        raise ValueError("training model signal does not match graph artifact X_raw")
    return metadata


def analyze_actionable_node_bandwidth(
    graph_artifact: Mapping[str, Any],
    training_model_signal: np.ndarray,
    train_indices: np.ndarray,
    *,
    epsilon: float,
    layer_keys: Sequence[str] | None = None,
    layer_weights: Sequence[float] | Mapping[str, float] | None = None,
    laplacian_type: str = "normalized",
    layer5_collapse: str = "stable",
    center: bool = True,
    solver: str = "auto",
    sparse_mode_count: int | None = None,
    dense_limit: int = 512,
    eigensolver_tolerance: float = 1.0e-10,
    eigenspace_tolerance: float = 1.0e-8,
    symmetry_tolerance: float = 1.0e-11,
    psd_tolerance: float = 1.0e-9,
) -> ActionableBandwidthResult:
    """Derive bandwidth from an isolated validation-visible training asset."""
    if type(center) is not bool or not center:
        raise ValueError(
            "formal node bandwidth requires the declared training-only centering contract"
        )
    verified_training_model, indices = _validated_training_signal(
        training_model_signal, train_indices
    )
    training_metadata = _validate_artifact_training_identity(
        graph_artifact, verified_training_model, indices
    )
    collapsed = collapsed_node_laplacian_from_artifact(
        graph_artifact,
        layer_keys=layer_keys,
        layer_weights=layer_weights,
        laplacian_type=laplacian_type,
        layer5_collapse=layer5_collapse,
        symmetry_tolerance=symmetry_tolerance,
        psd_tolerance=psd_tolerance,
        audit_dense_limit=dense_limit,
    )
    if verified_training_model.shape[1] != collapsed.node_count:
        raise ValueError("training signal node count does not match the collapsed graph operator")
    analysis_signal = np.asarray(graph_artifact["X"], dtype=np.float64).copy()
    if not np.isfinite(analysis_signal).all():
        raise ValueError("analysis signal contains a non-finite value")
    basis = compute_low_frequency_basis(
        collapsed.operator,
        mode_count=sparse_mode_count,
        solver=solver,
        dense_limit=dense_limit,
        tolerance=eigensolver_tolerance,
        symmetry_tolerance=symmetry_tolerance,
        psd_tolerance=psd_tolerance,
    )
    curve = spectral_energy_curve(
        analysis_signal,
        basis,
        epsilon=epsilon,
        operator=collapsed.operator,
        audit_dense_limit=dense_limit,
        eigenspace_tolerance=eigenspace_tolerance,
    )
    return ActionableBandwidthResult(
        epsilon=curve.epsilon,
        K_op=curve.K_op,
        resolved=curve.resolved,
        energy_total=curve.energy_total,
        modal_energy=curve.modal_energy,
        cumulative_energy=curve.cumulative_energy,
        tail_energy=curve.tail_energy,
        certified_block_ends=curve.certified_block_ends,
        block_energy=curve.block_energy,
        block_cumulative_energy=curve.block_cumulative_energy,
        block_tail_energy=curve.block_tail_energy,
        block_projector_error_bounds=curve.block_projector_error_bounds,
        block_captured_energy_lower_bounds=curve.block_captured_energy_lower_bounds,
        block_captured_energy_upper_bounds=curve.block_captured_energy_upper_bounds,
        eigengap=curve.eigengap,
        boundary_residual_bound=curve.boundary_residual_bound,
        projector_error_bound=curve.projector_error_bound,
        coherence=curve.coherence,
        coherence_error_bound=curve.coherence_error_bound,
        train_index_sha256=array_sha256(indices),
        train_model_signal_sha256=array_sha256(verified_training_model),
        train_signal_sha256=array_sha256(analysis_signal),
        analysis_signal_sha256=array_sha256(analysis_signal),
        signal_preprocessing_contract=TRAIN_SIGNAL_PREPROCESSING_CONTRACT,
        signal_preprocessing_sha256=training_metadata["signal_preprocessing_sha256"],
        observation_preprocessing_contract=TRAIN_OBSERVATION_PREPROCESSING_CONTRACT,
        observation_preprocessing_sha256=training_metadata["observation_preprocessing_sha256"],
        training_graph_input_manifest_contract=TRAINING_GRAPH_INPUT_MANIFEST_CONTRACT,
        training_graph_input_manifest_sha256=training_metadata[
            "training_graph_input_manifest_sha256"
        ],
        graph_sha256=collapsed.graph_sha256,
        operator_sha256=collapsed.operator_sha256,
        projector_identity_sha256=curve.projector_identity_sha256,
        projector_mode_count=curve.projector_mode_count,
        centered=True,
        training_observation_count=int(verified_training_model.shape[0]),
        eigensolver_tolerance=float(eigensolver_tolerance),
        eigenspace_tolerance=float(eigenspace_tolerance),
        basis=basis,
        operator_audit=collapsed.audit,
        component_names=collapsed.component_names,
        component_weights=collapsed.weights,
        graph_construction_json=collapsed.construction_json,
    )


class SparseIncrementalNodeBasis:
    """Monotone sparse-prefix interface with explicit incomplete-spectrum status.

    Each extension recomputes the requested prefix with ``eigsh``; the class is
    an auditable interface core, not a claim of scalable full-spectrum reuse.
    """

    def __init__(
        self,
        operator: Any,
        *,
        initial_modes: int = 16,
        step_modes: int = 16,
        maximum_modes: int | None = None,
        tolerance: float = 1.0e-10,
        maximum_iterations: int | None = None,
        symmetry_tolerance: float = 1.0e-11,
        psd_tolerance: float = 1.0e-9,
    ) -> None:
        self._operator = _as_real_csr(operator, label="node Laplacian")
        self._node_count = int(self._operator.shape[0])
        if self._node_count < 2:
            raise ValueError("incremental sparse basis requires at least two nodes")
        if initial_modes < 1 or step_modes < 1:
            raise ValueError("initial_modes and step_modes must be positive")
        upper = self._node_count - 1 if maximum_modes is None else int(maximum_modes)
        if upper < 1 or upper >= self._node_count:
            raise ValueError("maximum_modes must lie in [1, N-1]")
        if initial_modes > upper:
            raise ValueError("initial_modes exceeds maximum_modes")
        audit_node_laplacian(
            self._operator,
            symmetry_tolerance=symmetry_tolerance,
            psd_tolerance=psd_tolerance,
        )
        self._initial_modes = int(initial_modes)
        self._step_modes = int(step_modes)
        self._maximum_modes = upper
        self._tolerance = float(tolerance)
        self._maximum_iterations = maximum_iterations
        self._symmetry_tolerance = float(symmetry_tolerance)
        self._psd_tolerance = float(psd_tolerance)
        self._current: NodeBasis | None = None

    @property
    def current(self) -> NodeBasis | None:
        return self._current

    def extend(self, mode_count: int | None = None) -> NodeBasis:
        """Return a strictly larger low-frequency prefix."""
        if mode_count is None:
            requested = (
                self._initial_modes
                if self._current is None
                else self._current.mode_count + self._step_modes
            )
        else:
            requested = int(mode_count)
        if self._current is not None and requested <= self._current.mode_count:
            raise ValueError("an extension must increase the mode count")
        if requested > self._maximum_modes:
            raise StopIteration("maximum sparse mode count reached")
        self._current = compute_low_frequency_basis(
            self._operator,
            mode_count=requested,
            solver="sparse",
            tolerance=self._tolerance,
            maximum_iterations=self._maximum_iterations,
            symmetry_tolerance=self._symmetry_tolerance,
            psd_tolerance=self._psd_tolerance,
        )
        return self._current


def _json_compatible(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) for key in value):
            raise ValueError("identity mapping keys must be strings")
        return {key: _json_compatible(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_compatible(item) for item in value]
    return value


def _require_sha256(identity: Mapping[str, Any], key: str, *, label: str = "basis identity") -> str:
    value = identity.get(key)
    if not isinstance(value, str) or len(value) != _SHA256_HEX_LENGTH:
        raise ValueError(f"{label} requires a SHA-256 value for {key}")
    try:
        int(value, 16)
    except ValueError as exc:
        raise ValueError(f"{label} contains an invalid SHA-256 value for {key}") from exc
    return value.lower()


def _validated_basis_identity(identity: Mapping[str, Any], basis: NodeBasis) -> dict[str, Any]:
    _audit_node_basis(basis)
    if not isinstance(identity, Mapping):
        raise ValueError("basis identity must be a mapping")
    if any(not isinstance(key, str) for key in identity):
        raise ValueError("basis identity keys must be strings")
    actual_fields = set(identity)
    missing = sorted(_BASIS_IDENTITY_FIELDS.difference(actual_fields))
    if missing:
        raise ValueError(f"basis identity is incomplete; missing {missing}")
    extra = sorted(actual_fields.difference(_BASIS_IDENTITY_FIELDS))
    if extra:
        raise ValueError(f"basis identity contains unsupported fields {extra}")
    if identity["contract"] != CONTRACT:
        raise ValueError("basis identity has an incompatible contract")
    if identity["K_op_definition"] != K_OP_DEFINITION:
        raise ValueError("basis identity has an incompatible K_op definition")
    if identity["signal_preprocessing_contract"] != TRAIN_SIGNAL_PREPROCESSING_CONTRACT:
        raise ValueError("basis identity has an incompatible signal preprocessing contract")
    if identity["observation_preprocessing_contract"] != TRAIN_OBSERVATION_PREPROCESSING_CONTRACT:
        raise ValueError("basis identity has an incompatible observation preprocessing contract")
    if identity["training_graph_input_manifest_contract"] != TRAINING_GRAPH_INPUT_MANIFEST_CONTRACT:
        raise ValueError("basis identity has an incompatible graph-input manifest contract")
    normalized = _json_compatible(dict(identity))
    for key in (
        "train_index_sha256",
        "train_model_signal_sha256",
        "train_signal_sha256",
        "analysis_signal_sha256",
        "signal_preprocessing_sha256",
        "observation_preprocessing_sha256",
        "training_graph_input_manifest_sha256",
        "graph_sha256",
        "operator_sha256",
        "basis_eigenvalues_sha256",
        "basis_eigenvectors_sha256",
        "basis_relative_residuals_sha256",
    ):
        normalized[key] = _require_sha256(identity, key)
    if normalized["operator_sha256"] != basis.operator_sha256:
        raise ValueError("basis identity operator hash does not match the node basis")
    if normalized["basis_eigenvalues_sha256"] != basis.eigenvalues_sha256:
        raise ValueError("basis identity eigenvalue hash does not match the node basis")
    if normalized["basis_eigenvectors_sha256"] != basis.eigenvectors_sha256:
        raise ValueError("basis identity eigenvector hash does not match the node basis")
    if normalized["basis_relative_residuals_sha256"] != array_sha256(basis.relative_residuals):
        raise ValueError("basis identity residual hash does not match the node basis")
    if normalized["train_signal_sha256"] != normalized["analysis_signal_sha256"]:
        raise ValueError("formal basis identity must bind the verified training analysis signal")
    if (
        type(normalized["basis_mode_count"]) is not int
        or normalized["basis_mode_count"] != basis.mode_count
    ):
        raise ValueError("basis identity mode count does not match the node basis")
    if (
        type(normalized["spectrum_complete"]) is not bool
        or normalized["spectrum_complete"] != basis.spectrum_complete
    ):
        raise ValueError("basis identity spectrum flag does not match the node basis")
    if (
        type(normalized["low_frequency_prefix_certified"]) is not bool
        or normalized["low_frequency_prefix_certified"] != basis.low_frequency_prefix_certified
    ):
        raise ValueError("basis identity prefix certificate does not match the node basis")
    for key, expected in (
        ("basis_backward_error_bound", basis.backward_error_bound),
        ("basis_orthogonality_error", basis.orthogonality_error),
    ):
        value = normalized[key]
        if type(value) not in {int, float}:
            raise ValueError(f"basis identity {key} must be a real scalar")
        value = float(value)
        if not math.isfinite(value) or value < 0.0 or value != float(expected):
            raise ValueError(f"basis identity {key} does not match the node basis")
        normalized[key] = value

    if type(normalized["epsilon"]) not in {int, float}:
        raise ValueError("basis identity epsilon must be a real scalar")
    epsilon = float(normalized["epsilon"])
    if not math.isfinite(epsilon) or not 0.0 <= epsilon < 1.0:
        raise ValueError("basis identity epsilon is invalid")
    normalized["epsilon"] = epsilon
    if type(normalized["resolved"]) is not bool:
        raise ValueError("basis identity resolved must be boolean")
    if type(normalized["centered"]) is not bool:
        raise ValueError("basis identity centered must be boolean")
    if not normalized["centered"]:
        raise ValueError("formal basis identity must use training-only centering")
    if (
        type(normalized["training_observation_count"]) is not int
        or normalized["training_observation_count"] < 1
    ):
        raise ValueError("basis identity training observation count is invalid")
    if type(normalized["eigensolver_tolerance"]) not in {int, float}:
        raise ValueError("basis identity eigensolver_tolerance must be a real scalar")
    eigensolver_tolerance = float(normalized["eigensolver_tolerance"])
    if not math.isfinite(eigensolver_tolerance) or eigensolver_tolerance <= 0.0:
        raise ValueError("basis identity eigensolver_tolerance is invalid")
    normalized["eigensolver_tolerance"] = eigensolver_tolerance
    if type(normalized["eigenspace_tolerance"]) not in {int, float}:
        raise ValueError("basis identity eigenspace_tolerance must be a real scalar")
    eigenspace_tolerance = float(normalized["eigenspace_tolerance"])
    if not math.isfinite(eigenspace_tolerance) or eigenspace_tolerance < 0.0:
        raise ValueError("basis identity eigenspace_tolerance is invalid")
    normalized["eigenspace_tolerance"] = eigenspace_tolerance

    if normalized["resolved"]:
        if type(normalized["K_op"]) is not int or not 1 <= normalized["K_op"] <= basis.mode_count:
            raise ValueError("resolved basis identity requires a valid K_op")
        certified_ends = _certified_eigenspace_block_ends(
            basis,
            relative_tolerance=eigenspace_tolerance,
        )
        if normalized["K_op"] not in certified_ends:
            raise ValueError("resolved K_op is not a certified eigenspace boundary")
        cutoff_digest = _require_sha256(
            identity,
            "cutoff_projector_identity_sha256",
        )
        expected_cutoff = spectral_projector_identity_sha256(
            basis.operator_sha256, normalized["K_op"]
        )
        if cutoff_digest != expected_cutoff:
            raise ValueError("cutoff projector identity does not match operator and K_op")
        normalized["cutoff_projector_identity_sha256"] = cutoff_digest
    elif (
        normalized["K_op"] is not None or normalized["cutoff_projector_identity_sha256"] is not None
    ):
        raise ValueError("unresolved basis identity must not claim K_op or a projector")
    return normalized


def _same_regular_file(first: os.stat_result, second: os.stat_result) -> bool:
    return (
        stat.S_ISREG(first.st_mode)
        and stat.S_ISREG(second.st_mode)
        and first.st_ino != 0
        and second.st_ino != 0
        and first.st_ino == second.st_ino
        and first.st_dev == second.st_dev
    )


def _load_node_basis_stream(
    stream: Any,
    *,
    expected_identity: Mapping[str, Any],
) -> tuple[NodeBasis, dict[str, Any]]:
    with np.load(stream, allow_pickle=False) as saved:
        required = {"eigenvalues", "eigenvectors", "relative_residuals", "metadata_json"}
        if not required.issubset(saved.files):
            raise ValueError("node-basis file is incomplete")
        raw_arrays = {
            key: np.array(saved[key], copy=True)
            for key in ("eigenvalues", "eigenvectors", "relative_residuals")
        }
        try:
            metadata = json.loads(str(saved["metadata_json"].item()))
        except (json.JSONDecodeError, ValueError) as exc:
            raise ValueError("node-basis metadata is invalid") from exc
    if not isinstance(metadata, dict):
        raise ValueError("node-basis metadata must be an object")
    if any(not isinstance(key, str) for key in metadata):
        raise ValueError("node-basis metadata keys must be strings")
    expected_metadata_fields = _BASIS_IDENTITY_FIELDS | _BASIS_STORAGE_ONLY_FIELDS
    actual_metadata_fields = set(metadata)
    missing_metadata = sorted(expected_metadata_fields.difference(actual_metadata_fields))
    extra_metadata = sorted(actual_metadata_fields.difference(expected_metadata_fields))
    if missing_metadata or extra_metadata:
        raise ValueError(
            "node-basis metadata schema mismatch; "
            f"missing={missing_metadata}, extra={extra_metadata}"
        )
    if metadata.get("contract") != CONTRACT:
        raise ValueError("node-basis contract mismatch")
    for key in ("spectrum_complete", "low_frequency_prefix_certified"):
        if type(metadata.get(key)) is not bool:
            raise ValueError(f"node-basis {key} must be boolean")
    for key in ("node_count", "mode_count"):
        if type(metadata.get(key)) is not int or int(metadata[key]) < 1:
            raise ValueError(f"node-basis {key} must be a positive integer")
    if not isinstance(metadata.get("solver"), str):
        raise ValueError("node-basis solver must be a string")
    for key in (
        "maximum_eigenpair_residual",
        "basis_backward_error_bound",
        "basis_orthogonality_error",
    ):
        value = metadata.get(key)
        if type(value) not in {int, float} or not math.isfinite(float(value)):
            raise ValueError(f"node-basis {key} must be a finite real scalar")
    stored_identity_sha = metadata.get("identity_sha256")
    unsigned_metadata = dict(metadata)
    unsigned_metadata.pop("identity_sha256", None)
    identity_payload = json.dumps(
        unsigned_metadata, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    actual_identity_sha = hashlib.sha256(identity_payload.encode("utf-8")).hexdigest()
    if stored_identity_sha != actual_identity_sha:
        raise ValueError("node-basis identity hash mismatch")
    for key, array in raw_arrays.items():
        if array.dtype != np.dtype(np.float64):
            raise ValueError(f"node-basis {key} must be stored as float64")
        if metadata.get(f"{key}_dtype") != str(array.dtype):
            raise ValueError(f"node-basis {key} dtype mismatch")
        stored_shape = metadata.get(f"{key}_shape")
        expected_shape = list(array.shape)
        if (
            not isinstance(stored_shape, list)
            or len(stored_shape) != len(expected_shape)
            or any(type(value) is not int for value in stored_shape)
            or stored_shape != expected_shape
        ):
            raise ValueError(f"node-basis {key} shape mismatch")
    eigenvalues = np.ascontiguousarray(raw_arrays["eigenvalues"])
    eigenvectors = np.ascontiguousarray(raw_arrays["eigenvectors"])
    relative_residuals = np.ascontiguousarray(raw_arrays["relative_residuals"])
    if metadata.get("eigenvalues_sha256") != array_sha256(eigenvalues):
        raise ValueError("node-basis eigenvalue hash mismatch")
    if metadata.get("eigenvectors_sha256") != array_sha256(eigenvectors):
        raise ValueError("node-basis eigenvector hash mismatch")
    if metadata.get("relative_residuals_sha256") != array_sha256(relative_residuals):
        raise ValueError("node-basis residual hash mismatch")
    basis = NodeBasis(
        eigenvalues=eigenvalues,
        eigenvectors=eigenvectors,
        spectrum_complete=metadata["spectrum_complete"],
        solver=metadata["solver"],
        operator_sha256=metadata["operator_sha256"],
        eigenvalues_sha256=metadata["eigenvalues_sha256"],
        eigenvectors_sha256=metadata["eigenvectors_sha256"],
        relative_residuals=relative_residuals,
        maximum_residual=float(metadata["maximum_eigenpair_residual"]),
        backward_error_bound=float(metadata["basis_backward_error_bound"]),
        orthogonality_error=float(metadata["basis_orthogonality_error"]),
        low_frequency_prefix_certified=metadata["low_frequency_prefix_certified"],
    )
    _audit_node_basis(basis)
    if basis.node_count != int(metadata["node_count"]):
        raise ValueError("node-basis node count mismatch")
    if basis.mode_count != int(metadata["mode_count"]):
        raise ValueError("node-basis mode count mismatch")
    normalized_expected = _validated_basis_identity(expected_identity, basis)
    for key, expected in normalized_expected.items():
        stored = metadata.get(key)
        if type(stored) is not type(expected) or stored != expected:
            raise ValueError(f"node-basis identity mismatch for {key}")
    eigenvalues.setflags(write=False)
    eigenvectors.setflags(write=False)
    relative_residuals.setflags(write=False)
    return basis, metadata


def save_node_basis_exclusive(
    path: Path | str,
    basis: NodeBasis,
    *,
    identity: Mapping[str, Any],
) -> Path:
    """Save a reusable node basis using an ``O_EXCL`` non-overwrite contract."""
    output = Path(path)
    normalized_identity = _validated_basis_identity(identity, basis)

    metadata = {
        **normalized_identity,
        "contract": CONTRACT,
        "node_count": basis.node_count,
        "mode_count": basis.mode_count,
        "spectrum_complete": basis.spectrum_complete,
        "low_frequency_prefix_certified": basis.low_frequency_prefix_certified,
        "solver": basis.solver,
        "maximum_eigenpair_residual": basis.maximum_residual,
        "eigenvalues_sha256": basis.eigenvalues_sha256,
        "eigenvectors_sha256": basis.eigenvectors_sha256,
        "relative_residuals_sha256": array_sha256(basis.relative_residuals),
    }
    for key, array in (
        ("eigenvalues", basis.eigenvalues),
        ("eigenvectors", basis.eigenvectors),
        ("relative_residuals", basis.relative_residuals),
    ):
        metadata[f"{key}_dtype"] = str(array.dtype)
        metadata[f"{key}_shape"] = list(array.shape)
    identity_payload = json.dumps(metadata, sort_keys=True, separators=(",", ":"), allow_nan=False)
    metadata["identity_sha256"] = hashlib.sha256(identity_payload.encode("utf-8")).hexdigest()
    metadata_json = json.dumps(metadata, sort_keys=True, separators=(",", ":"), allow_nan=False)

    output.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    flags |= getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(output, flags, 0o600)
    verify_descriptor = -1
    try:
        created_stat = os.fstat(descriptor)
        if not stat.S_ISREG(created_stat.st_mode):
            raise IncompleteExclusiveWriteError(
                f"exclusive basis output is not a regular file; preserved {output}"
            )
        stream = os.fdopen(descriptor, "wb")
        descriptor = -1
        with stream:
            np.savez_compressed(
                stream,
                eigenvalues=np.asarray(basis.eigenvalues, dtype=np.float64),
                eigenvectors=np.asarray(basis.eigenvectors, dtype=np.float64),
                relative_residuals=np.asarray(basis.relative_residuals, dtype=np.float64),
                metadata_json=np.asarray(metadata_json),
            )
            stream.flush()
            os.fsync(stream.fileno())
        published_stat = os.lstat(output)
        if not _same_regular_file(created_stat, published_stat):
            raise IncompleteExclusiveWriteError(
                f"exclusive basis path identity changed; preserved {output}"
            )
        read_flags = os.O_RDONLY
        read_flags |= getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        verify_descriptor = os.open(output, read_flags)
        verify_stat = os.fstat(verify_descriptor)
        if not _same_regular_file(created_stat, verify_stat):
            raise IncompleteExclusiveWriteError(
                f"exclusive basis reopen identity changed; preserved {output}"
            )
        verify_stream = os.fdopen(verify_descriptor, "rb")
        verify_descriptor = -1
        with verify_stream:
            _load_node_basis_stream(
                verify_stream,
                expected_identity=normalized_identity,
            )
        final_path_stat = os.lstat(output)
        if not _same_regular_file(created_stat, final_path_stat):
            raise IncompleteExclusiveWriteError(
                f"exclusive basis final path identity changed; preserved {output}"
            )
    except BaseException as exc:
        if descriptor >= 0:
            os.close(descriptor)
        if verify_descriptor >= 0:
            os.close(verify_descriptor)
        if isinstance(exc, IncompleteExclusiveWriteError):
            raise
        raise IncompleteExclusiveWriteError(
            f"exclusive basis write is incomplete; preserved {output}"
        ) from exc
    return output


def load_node_basis(
    path: Path | str, *, expected_identity: Mapping[str, Any]
) -> tuple[NodeBasis, dict[str, Any]]:
    """Load and verify a node basis written by :func:`save_node_basis_exclusive`."""
    input_path = Path(path)
    flags = os.O_RDONLY
    flags |= getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(input_path, flags)
    try:
        opened_stat = os.fstat(descriptor)
        path_stat = os.lstat(input_path)
        if not _same_regular_file(opened_stat, path_stat):
            raise ValueError("node-basis path is not one stable regular file")
        stream = os.fdopen(descriptor, "rb")
        descriptor = -1
        with stream:
            loaded = _load_node_basis_stream(stream, expected_identity=expected_identity)
        final_path_stat = os.lstat(input_path)
        if not _same_regular_file(opened_stat, final_path_stat):
            raise ValueError("node-basis path identity changed during verified load")
        return loaded
    finally:
        if descriptor >= 0:
            os.close(descriptor)


__all__ = [
    "CONTRACT",
    "K_OP_DEFINITION",
    "MAX_BASIS_RELATIVE_RESIDUAL",
    "PROJECTOR_IDENTITY_CONTRACT",
    "TRAIN_GRAPH_CONTRACT",
    "TRAINING_GRAPH_INPUT_MANIFEST_CONTRACT",
    "TRAIN_OBSERVATION_PREPROCESSING_CONTRACT",
    "TRAIN_SIGNAL_PREPROCESSING_CONTRACT",
    "ActionableBandwidthResult",
    "CollapsedNodeOperator",
    "IncompleteExclusiveWriteError",
    "NodeBasis",
    "OperatorAudit",
    "SparseIncrementalNodeBasis",
    "SpectralEnergyCurve",
    "analyze_actionable_node_bandwidth",
    "array_sha256",
    "audit_node_laplacian",
    "build_collapsed_node_laplacian",
    "collapse_node_laplacians",
    "collapsed_node_laplacian_from_artifact",
    "combinatorial_laplacian",
    "compute_low_frequency_basis",
    "load_node_basis",
    "normalized_laplacian",
    "save_node_basis_exclusive",
    "sparse_matrix_sha256",
    "spectral_energy_curve",
    "spectral_projector_identity_sha256",
]
