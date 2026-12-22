"""Explicit SimBench p.u. file inputs for the existing deterministic cores.

No scheduler, installation, prediction publication or minimum-service selection
is added here. The caller supplies the actually observed validation/guidance
manifests; an unknown or different publication is not inferred. Loading and all
core calls belong inside a Scheduleurm compute-node worker, not a gateway.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Mapping

import numpy as np
import scipy.sparse as sp

from scripts.revision import stage2_retention_service_validation as service
from scripts.revision import stage2_simbench_power_l0_boundary_adapter as boundary
from scripts.revision import stage2_simbench_power_l0_guidance_file_worker as guidance
from scripts.revision import stage2_simbench_power_l0_multilayer_graph as graph
from scripts.revision import stage2_stage1_guided_complete_ranking as ranking_core
from scripts.revision import stage2_train_only_graph_signal_validation as graph_core
from scripts.revision import stage2_train_only_sample_lmmse_validation as lmmse


class InputError(ValueError):
    """A SimBench publication cannot be joined to its recorded input contract."""


@dataclass(frozen=True)
class SimBenchInputs:
    bus_ids: np.ndarray
    training_time: np.ndarray
    validation_time: np.ndarray
    training_voltage_pu: np.ndarray
    validation_voltage_pu: np.ndarray
    training_z: np.ndarray
    validation_z: np.ndarray
    center_pu: np.ndarray
    scale_pu: np.ndarray
    basis: np.ndarray
    ranking: np.ndarray
    K_op: int
    capacity: int
    laplacian: sp.csr_matrix
    eigenvalues: np.ndarray
    identities: dict[str, Any]


def _json(path: Path) -> dict[str, Any]:
    if path.stat().st_size > 65536:
        raise InputError(f"small manifest exceeds 64KiB: {path}")
    value = json.loads(path.read_bytes())
    if type(value) is not dict:
        raise InputError(f"manifest is not an object: {path}")
    return value


def _array(directory: Path, manifest: Mapping[str, Any], name: str) -> np.ndarray:
    record = manifest["artifacts"][name]
    if record["path"] != f"{directory.name}/{name}":
        raise InputError(f"manifest array path differs: {name}")
    values = np.asarray(np.load(directory / name, mmap_mode="r", allow_pickle=False))
    if list(values.shape) != record["shape"] or values.dtype.str != record["dtype"]:
        raise InputError(f"manifest array axes differ: {name}")
    # Reuse the existing publication identity, not a new checksum convention.
    if boundary._array_sha256(values) != record["semantic_sha256"]:
        raise InputError(f"manifest array content differs: {name}")
    return values


def _voltage_transform(voltage, z, center, scale, *, label):
    if voltage.dtype != np.float64 or z.dtype != np.float64 or voltage.shape != z.shape:
        raise InputError(f"{label} voltage/z arrays differ")
    for start in range(0, len(voltage), 256):
        original = voltage[start:start + 256]
        transformed = z[start:start + 256]
        if not np.isfinite(original).all() or np.any(original <= 0.0):
            raise InputError(f"{label} violates the accepted finite positive L0 source")
        if not np.array_equal(transformed, (original - center[None, :]) / scale[None, :]):
            raise InputError(f"{label} is not the frozen p.u. identity standardization")


def load_inputs(
    training_directory: Path,
    validation_directory: Path,
    guidance_directory: Path,
    *,
    expected_training_manifest_sha256: str,
    expected_validation_manifest: Mapping[str, Any],
    expected_guidance_manifest: Mapping[str, Any],
) -> SimBenchInputs:
    """Join only the published L0 train/validation views and deployment guidance.

    Expected small manifests come from the new retained metadata observation.
    No future path, source cache, full-window graph or newly fitted graph enters.
    """
    training_directory = Path(training_directory)
    validation_directory = Path(validation_directory)
    guidance_directory = Path(guidance_directory)
    if training_directory.name != "training_graph_input" or validation_directory.name != "validation_visible":
        raise InputError("only the two named visible partition directories are accepted")
    train = _json(training_directory / "manifest.json")
    valid = _json(validation_directory / "manifest.json")
    guide = _json(guidance_directory / "manifest.json")
    if valid != expected_validation_manifest or guide != expected_guidance_manifest:
        raise InputError("visible/guidance manifest differs from the actual recorded publication")
    if graph._manifest_identity(train) != expected_training_manifest_sha256:
        raise InputError("training manifest differs from the accepted publication")
    graph._manifest_identity(valid)
    spec = boundary.SIMBENCH_L0
    if (
        train["schema"] != f"{boundary.CONTRACT}_training_graph_input"
        or valid["schema"] != f"{boundary.CONTRACT}_validation_visible"
        or guide["schema"] != guidance.SCHEMA
        or any(item["scale_id"] != spec.scale_id for item in (train, valid, guide))
        or valid["training_graph_input_manifest_sha256"] != expected_training_manifest_sha256
        or guide["graph_artifact"]["training_graph_input_manifest_sha256"] != expected_training_manifest_sha256
        or guide["graph_artifact"]["mode"] != "deployment_all_train"
        or train["full_window_centered_X_used"] is not False
        or train["full_window_data_driven_graph_layers_used"] != []
        or valid["future_observation_identity_included"] is not False
        or valid["future_evaluation_permitted"] is not False
        or valid["validation_selection_permitted"] is not True
        or train["split"] != valid["split"]
        or train["preprocessing"] != valid["preprocessing"]
    ):
        raise InputError("SimBench source, partition or deployment guidance contract differs")
    preprocessing = train["preprocessing"]
    if (
        preprocessing["source_signal"] != "bus_voltage_magnitude_pu"
        or preprocessing["fit_partition"] != "training_only"
        or preprocessing["missing_value_imputation"] != "none_all_source_values_finite"
        or preprocessing["transform"] != "(voltage_pu-location)/scale"
    ):
        raise InputError("SimBench preprocessing is not the accepted identity-transform contract")

    bus_ids = _array(training_directory, train, "bus_ids.npy")
    training_time = _array(training_directory, train, "train_timestamps_us.npy")
    validation_time = _array(validation_directory, valid, "validation_timestamps_us.npy")
    center = _array(training_directory, train, "train_center_voltage_pu.npy")
    scale = _array(training_directory, train, "train_scale_voltage_pu.npy")
    train_voltage = _array(training_directory, train, "train_voltage_pu.npy")
    validation_voltage = _array(validation_directory, valid, "validation_voltage_pu.npy")
    train_z = _array(training_directory, train, "train_model_input_z.npy")
    validation_z = _array(validation_directory, valid, "validation_model_input_z.npy")
    n = spec.bus_count
    if (
        bus_ids.dtype != np.int64 or bus_ids.shape != (n,)
        or np.any(np.diff(bus_ids) <= 0)
        or center.dtype != np.float64 or center.shape != (n,)
        or scale.dtype != np.float64 or scale.shape != (n,)
        or not np.isfinite(center).all() or not np.isfinite(scale).all() or np.any(scale <= 0)
        or train_voltage.shape != (spec.train_rows, n)
        or validation_voltage.shape != (spec.validation_rows, n)
        or training_time.dtype != np.int64 or training_time.shape != (spec.train_rows,)
        or validation_time.dtype != np.int64 or validation_time.shape != (spec.validation_rows,)
        or np.any(np.diff(training_time) != spec.sampling_seconds * 1000000)
        or np.any(np.diff(validation_time) != spec.sampling_seconds * 1000000)
        or int(validation_time[0]) - int(training_time[-1]) != spec.sampling_seconds * 1000000
    ):
        raise InputError("SimBench physical bus/time/voltage axes differ")
    _voltage_transform(train_voltage, train_z, center, scale, label="training")
    _voltage_transform(validation_voltage, validation_z, center, scale, label="validation")

    with np.load(guidance_directory / guidance.GUIDANCE_FILENAME, allow_pickle=False) as payload:
        guide_ids = payload["bus_ids"]
        basis = payload["low_frequency_basis"]
        ranking = payload["complete_ranking"]
        ranked_ids = payload["ranked_bus_ids"]
        eigenvalues = payload["eigenvalues"]
        k_op = int(payload["K_op"].item())
        capacity = int(payload["deployable_capacity"].item())
    spectral = guide["spectral_analysis"]
    if (
        not np.array_equal(bus_ids, guide_ids)
        or basis.dtype != np.float64 or basis.shape != (n, k_op)
        or ranking.dtype != np.int64 or not np.array_equal(np.sort(ranking), np.arange(n))
        or not np.array_equal(ranked_ids, bus_ids[ranking])
        or eigenvalues.dtype != np.float64 or eigenvalues.shape != (n,)
        or not 1 <= k_op < n or not k_op <= capacity <= n
        or spectral["K_op"] != k_op or spectral["complete_spectrum"] is not True
        or spectral["eigensolver"] != "dense-eigh" or spectral["resolved"] is not True
        or k_op not in spectral["certified_eigenspace_block_ends"]
        or guide["detector_placement"]["deployable_capacity"] != capacity
    ):
        raise InputError("SimBench deployment guidance physical axes or complete spectrum differ")
    laplacian = sp.load_npz(guidance_directory / guidance.NORMALIZED_LAPLACIAN_FILENAME).tocsr()
    if laplacian.dtype != np.float64 or laplacian.shape != (n, n):
        raise InputError("SimBench normalized node Laplacian axes differ")
    accepted_ranking = guide["detector_placement"]["ranking_manifest"]
    if (
        accepted_ranking["basis"]["node_count"] != n
        or accepted_ranking["basis"]["K_op"] != k_op
        or accepted_ranking["node_policy"]["deployable_count"] != capacity
        or accepted_ranking["ranking"]["length"] != n
        or ranking_core.ranking_sha256(ranking) != accepted_ranking["ranking"]["ranking_sha256"]
        or ranking_core.basis_content_sha256(basis) != accepted_ranking["identities"]["basis_content_sha256"]
    ):
        raise InputError("loaded ranking/basis differs from the accepted publication")
    if guidance.actionable.sparse_matrix_sha256(laplacian) != spectral["operator_sha256"]:
        raise InputError("SimBench normalized Laplacian differs from the published operator")
    identities = {
        "scale_id": spec.scale_id,
        "training_source_identity_sha256": expected_training_manifest_sha256,
        "validation_visible_source_identity_sha256": valid["manifest_sha256"],
        "split_identity_sha256": service.canonical_sha256(valid["split"]),
        "validation_time_axis_identity_sha256": valid["artifacts"]["validation_timestamps_us.npy"]["semantic_sha256"],
        "node_order_identity_sha256": train["artifacts"]["bus_ids.npy"]["semantic_sha256"],
        "training_graph_identity_sha256": guide["graph_artifact"]["graph_identity_sha256"],
        "actionable_bandwidth_identity_sha256": spectral["identity_sha256"],
        "preprocessing_identity_sha256": service.canonical_sha256(preprocessing),
    }
    return SimBenchInputs(bus_ids, training_time, validation_time, train_voltage,
        validation_voltage, train_z, validation_z, center, scale, basis, ranking,
        k_op, capacity, laplacian, eigenvalues, identities)


def lmmse_arguments(inputs: SimBenchInputs) -> dict[str, Any]:
    """Bind the original all-budget LMMSE core without fitting or self-approval."""
    points, _ = lmmse.formal_budget_design(inputs.ranking, K_op=inputs.K_op,
        deployable_capacity=inputs.capacity)
    budgets = tuple(lmmse.ValidationBudgetInput(
        k=point["k"],
        selected_model_input_z=np.ascontiguousarray(inputs.validation_z[:, inputs.ranking[:point["k"]]]),
        selected_observation_mask=np.ones((len(inputs.validation_time), point["k"]), dtype=np.bool_),
    ) for point in points)
    return {
        "identity_payload": {"schema": lmmse.VISIBLE_IDENTITY_SCHEMA, **inputs.identities},
        "K_op": inputs.K_op, "deployable_capacity": inputs.capacity,
        "inverse_transform": "identity", "node_ids": inputs.bus_ids,
        "training_time_axis": inputs.training_time, "validation_time_axis": inputs.validation_time,
        "stage1_basis": inputs.basis, "complete_ranking": inputs.ranking,
        "training_model_input_z": inputs.training_z,
        "training_observation_mask": np.ones(inputs.training_z.shape, dtype=np.bool_),
        "training_impute_transformed": inputs.center_pu,
        "training_center_transformed": inputs.center_pu,
        "training_scale_transformed": inputs.scale_pu, "budgets": budgets,
    }


def graph_arguments(inputs: SimBenchInputs) -> dict[str, Any]:
    """Bind the original graph core; retain its independent numerical conditions."""
    midpoint = len(inputs.training_time) // 2
    evidence = graph_core.Stage1SpectralBoundaryEvidence(
        low_frequency_mode_count=inputs.K_op,
        cutoff_eigenvalue=float(inputs.eigenvalues[inputs.K_op - 1]),
        next_eigenvalue=float(inputs.eigenvalues[inputs.K_op]),
        count_method="complete_symmetric_eigensolve",
        laplacian_sha256=graph_core.sparse_csr_sha256(inputs.laplacian,
            domain="stage2_graph_signal_laplacian_csr_v1"),
        basis_sha256=graph_core.array_sha256(inputs.basis,
            domain="stage2_graph_signal_low_frequency_basis_v1"),
    )
    return {
        "identity_payload": {"schema": "stage2_graph_signal_visible_identities_v1", **inputs.identities},
        "K_op": inputs.K_op, "deployable_capacity": inputs.capacity,
        "inverse_transform": "identity", "node_ids": inputs.bus_ids,
        "training_time_axis": inputs.training_time, "validation_time_axis": inputs.validation_time,
        "stage1_low_frequency_basis": inputs.basis, "stage1_spectral_boundary_evidence": evidence,
        "laplacian": inputs.laplacian, "laplacian_type": graph_core.COLLAPSED_NORMALIZED_LAPLACIAN_TYPE,
        "complete_ranking": inputs.ranking, "training_model_input_z": inputs.training_z,
        "training_observation_mask": np.ones(inputs.training_z.shape, dtype=np.bool_),
        "training_center_transformed": inputs.center_pu,
        "training_scale_transformed": inputs.scale_pu,
        "training_tuning_folds": (
            graph_core.TrainingTuningFold("training_early", np.arange(midpoint, dtype=np.int64)),
            graph_core.TrainingTuningFold("training_late", np.arange(midpoint, len(inputs.training_time), dtype=np.int64)),
        ),
    }


def graph_budget(inputs: SimBenchInputs, k: int) -> graph_core.ValidationBudgetInput:
    indices = inputs.ranking[:k]
    return graph_core.ValidationBudgetInput(k=k, selected_node_indices=indices,
        selected_model_input_z=np.ascontiguousarray(inputs.validation_z[:, indices]),
        selected_observation_mask=np.ones((len(inputs.validation_time), k), dtype=np.bool_))
