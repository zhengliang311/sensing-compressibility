from __future__ import annotations

import copy
import inspect
import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import scipy.sparse as sp

from scripts.revision import stage2_train_only_graph_signal_validation as graph


def digest(label: str) -> str:
    import hashlib

    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def identities() -> dict[str, str]:
    return {
        "schema": "stage2_graph_signal_visible_identities_v1",
        "scale_id": "synthetic_graph_system",
        "training_source_identity_sha256": digest("training-source"),
        "validation_visible_source_identity_sha256": digest("validation-visible-source"),
        "split_identity_sha256": digest("split"),
        "validation_time_axis_identity_sha256": digest("validation-time-axis"),
        "node_order_identity_sha256": digest("node-order"),
        "training_graph_identity_sha256": digest("training-graph"),
        "actionable_bandwidth_identity_sha256": digest("bandwidth"),
        "preprocessing_identity_sha256": digest("preprocessing"),
    }


def path_laplacian(n_nodes: int) -> sp.csr_matrix:
    adjacency = np.zeros((n_nodes, n_nodes), dtype=np.float64)
    for index in range(n_nodes - 1):
        adjacency[index, index + 1] = 1.0
        adjacency[index + 1, index] = 1.0
    return sp.csr_matrix(np.diag(adjacency.sum(axis=1)) - adjacency)


def synthetic_case(*, inverse_transform: str = "identity") -> dict[str, object]:
    n_nodes = 6
    operator = path_laplacian(n_nodes)
    _, full_basis = np.linalg.eigh(operator.toarray())
    basis = np.asarray(full_basis[:, :2], dtype=np.float64, order="C")
    ranking = np.asarray([0, 5, 2, 3, 1, 4], dtype=np.int64)
    training_coefficients = np.asarray(
        [
            [1.0, -0.5],
            [0.8, -0.2],
            [0.4, 0.1],
            [0.1, 0.4],
            [-0.2, 0.8],
            [-0.5, 1.0],
            [-0.8, 0.6],
            [-1.0, 0.2],
            [-0.7, -0.2],
            [-0.3, -0.6],
            [0.2, -0.9],
            [0.7, -0.7],
        ],
        dtype=np.float64,
    )
    training = np.asarray(training_coefficients @ basis.T, dtype=np.float64, order="C")
    training += np.asarray(
        [
            [0.00, 0.01, -0.01, 0.00, 0.01, -0.01],
            [0.01, 0.00, 0.01, -0.01, 0.00, -0.01],
            [-0.01, 0.01, 0.00, 0.01, -0.01, 0.00],
            [0.00, -0.01, 0.01, 0.00, -0.01, 0.01],
            [0.01, 0.00, -0.01, 0.01, 0.00, -0.01],
            [-0.01, 0.01, 0.00, -0.01, 0.01, 0.00],
            [0.00, 0.01, -0.01, 0.00, 0.01, -0.01],
            [0.01, -0.01, 0.00, 0.01, -0.01, 0.00],
            [-0.01, 0.00, 0.01, -0.01, 0.00, 0.01],
            [0.00, -0.01, 0.01, 0.00, 0.01, -0.01],
            [0.01, 0.00, -0.01, 0.01, -0.01, 0.00],
            [-0.01, 0.01, 0.00, -0.01, 0.00, 0.01],
        ],
        dtype=np.float64,
    )
    validation_coefficients = np.asarray(
        [[0.2, -0.3], [0.6, 0.1], [-0.4, 0.7], [-0.8, -0.2]], dtype=np.float64
    )
    validation = np.asarray(validation_coefficients @ basis.T, dtype=np.float64, order="C")
    center = np.asarray([1.0, 1.5, 2.0, 2.5, 3.0, 3.5], dtype=np.float64)
    scale = np.asarray([0.5, 0.75, 1.0, 1.25, 1.5, 1.75], dtype=np.float64)
    training_z = np.asarray(training / scale[None, :], dtype=np.float64, order="C")
    validation_z = np.asarray(validation / scale[None, :], dtype=np.float64, order="C")
    training_mask = np.ones(training.shape, dtype=np.bool_)
    folds = (
        graph.TrainingTuningFold("inner_early", np.arange(0, 5, dtype=np.int64)),
        graph.TrainingTuningFold("inner_late", np.arange(5, 10, dtype=np.int64)),
    )
    return {
        "identity_payload": identities(),
        "K_op": 2,
        "deployable_capacity": 5,
        "inverse_transform": inverse_transform,
        "node_ids": np.asarray([10, 11, 12, 13, 14, 15], dtype=np.int64),
        "training_time_axis": np.arange(100, 112, dtype=np.int64),
        "validation_time_axis": np.arange(200, 204, dtype=np.int64),
        "stage1_low_frequency_basis": basis,
        "laplacian": operator,
        "laplacian_type": "combinatorial",
        "complete_ranking": ranking,
        "training_model_input_z": training_z,
        "training_observation_mask": training_mask,
        "training_center_transformed": center,
        "training_scale_transformed": scale,
        "training_tuning_folds": folds,
        "lambda_grid": (1.0e-3, 1.0e-2, 1.0e-1, 1.0),
        "validation_z": validation_z,
    }


def build_context(case: dict[str, object] | None = None) -> graph.GraphSignalContext:
    values = synthetic_case() if case is None else case
    return graph.build_context(
        identity_payload=values["identity_payload"],
        K_op=values["K_op"],
        deployable_capacity=values["deployable_capacity"],
        inverse_transform=values["inverse_transform"],
        node_ids=values["node_ids"],
        training_time_axis=values["training_time_axis"],
        validation_time_axis=values["validation_time_axis"],
        stage1_low_frequency_basis=values["stage1_low_frequency_basis"],
        stage1_spectral_boundary_evidence=values.get("stage1_spectral_boundary_evidence"),
        laplacian=values["laplacian"],
        laplacian_type=values["laplacian_type"],
        complete_ranking=values["complete_ranking"],
        training_model_input_z=values["training_model_input_z"],
        training_observation_mask=values["training_observation_mask"],
        training_center_transformed=values["training_center_transformed"],
        training_scale_transformed=values["training_scale_transformed"],
        training_tuning_folds=values["training_tuning_folds"],
        lambda_grid=values["lambda_grid"],
    )


def make_budget(
    case: dict[str, object], *, k: int, mask: np.ndarray | None = None
) -> graph.ValidationBudgetInput:
    ranking = case["complete_ranking"]
    selected = np.asarray(case["validation_z"][:, ranking[:k]], dtype=np.float64, order="C")
    if mask is None:
        mask = np.ones(selected.shape, dtype=np.bool_)
    return graph.ValidationBudgetInput(k, ranking[:k].copy(), selected, mask)


def spectral_boundary_evidence(case: dict[str, object]) -> graph.Stage1SpectralBoundaryEvidence:
    operator = case["laplacian"]
    basis = case["stage1_low_frequency_basis"]
    eigenvalues = np.linalg.eigvalsh(operator.toarray())
    mode_count = int(case["K_op"])
    return graph.Stage1SpectralBoundaryEvidence(
        low_frequency_mode_count=mode_count,
        cutoff_eigenvalue=float(eigenvalues[mode_count - 1]),
        next_eigenvalue=float(eigenvalues[mode_count]),
        count_method="complete_symmetric_eigensolve",
        laplacian_sha256=graph.sparse_csr_sha256(
            operator,
            domain="stage2_graph_signal_laplacian_csr_v1",
        ),
        basis_sha256=graph.array_sha256(
            basis,
            domain="stage2_graph_signal_low_frequency_basis_v1",
        ),
    )


def test_default_status_is_explicitly_nonexecuting_and_not_submission_eligible() -> None:
    status = graph.default_local_status()
    assert status["authenticated"] is False
    assert status["submission_eligible"] is False
    assert status["scientific_result_created"] is False
    assert status["file_read"] is False
    assert status["file_write"] is False
    assert status["network_access"] is False
    assert status["process_launch"] is False


def test_common_budget_design_records_available_and_unavailable_requests() -> None:
    case = synthetic_case()
    design = graph.formal_budget_design(case["complete_ranking"], K_op=2, deployable_capacity=5)
    assert [point["k"] for point in design["available_union_points"]] == [1, 2, 3, 4]
    assert any(item["status"] == "unavailable" for item in design["requests"])
    basis = dict(design)
    claimed = basis.pop("budget_design_identity_sha256")
    assert claimed == graph.canonical_sha256(basis)


def test_context_binds_training_basis_operator_ranking_and_common_grid() -> None:
    context = build_context()
    graph.verify_context(context)
    assert context.allowed_budget_ks == (1, 2, 3, 4)
    assert context.manifest["authenticated"] is False
    assert context.manifest["submission_eligible"] is False
    assert context.manifest["stage1_role"] == graph.STAGE1_ROLE
    assert context.manifest["stage1_basis_maximum_eigenpair_relative_residual"] < 1.0e-12
    assert context.manifest["lambda_selection_objective"] == graph.TIKHONOV_SELECTION_OBJECTIVE


def test_context_snapshots_mutable_inputs_and_exposes_read_only_arrays() -> None:
    case = synthetic_case()
    original = np.array(case["training_model_input_z"], copy=True)
    context = build_context(case)
    case["training_model_input_z"][0, 0] += 100.0
    assert np.array_equal(context.training_model_input_z, original)
    with pytest.raises(ValueError):
        context.training_model_input_z[0, 0] = 0.0
    with pytest.raises(ValueError):
        context.laplacian.data[0] = 0.0


def test_context_verifier_rejects_replaced_sparse_storage() -> None:
    context = build_context()
    context.laplacian.data = np.zeros_like(context.laplacian.data)
    with pytest.raises(graph.ContractError, match="laplacian_sha256"):
        graph.verify_context(context)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("training_model_input_z", lambda value: value.astype(np.float32), "float64"),
        ("training_observation_mask", lambda value: value.astype(np.int8), "bool"),
        ("node_ids", lambda value: value.astype(np.int32), "int64"),
    ],
)
def test_context_rejects_noncanonical_array_dtypes(field, value, message: str) -> None:
    case = synthetic_case()
    case[field] = value(case[field])
    with pytest.raises(graph.ContractError, match=message):
        build_context(case)


def test_context_rejects_protected_partition_or_target_metadata() -> None:
    case = synthetic_case()
    payload = dict(case["identity_payload"])
    payload["validation_target_sha256"] = digest("forbidden")
    case["identity_payload"] = payload
    with pytest.raises(graph.ContractError, match="unexpected field set"):
        build_context(case)


def test_context_rejects_overlapping_or_reverse_partition_time_axes() -> None:
    case = synthetic_case()
    case["validation_time_axis"] = np.arange(100, 104, dtype=np.int64)
    with pytest.raises(graph.ContractError, match="strictly after"):
        build_context(case)


def test_context_rejects_nonorthogonal_basis() -> None:
    case = synthetic_case()
    basis = np.array(case["stage1_low_frequency_basis"], copy=True)
    basis[:, 1] = basis[:, 0]
    case["stage1_low_frequency_basis"] = basis
    with pytest.raises(graph.ContractError, match="orthogonality"):
        build_context(case)


def test_context_rejects_basis_not_belonging_to_the_laplacian() -> None:
    case = synthetic_case()
    basis = np.array(case["stage1_low_frequency_basis"], copy=True)
    basis[:, 1] = np.roll(basis[:, 1], 1)
    q_factor, _ = np.linalg.qr(basis)
    case["stage1_low_frequency_basis"] = np.asarray(q_factor, dtype=np.float64, order="C")
    with pytest.raises(graph.ContractError, match="eigenpair"):
        build_context(case)


def test_context_rejects_invariant_but_non_low_frequency_eigenvectors() -> None:
    case = synthetic_case()
    _, basis = np.linalg.eigh(case["laplacian"].toarray())
    case["stage1_low_frequency_basis"] = np.asarray(basis[:, 2:4], dtype=np.float64, order="C")
    with pytest.raises(graph.ContractError, match="lowest-frequency"):
        build_context(case)


def test_large_graph_path_requires_stage1_spectral_boundary_evidence(monkeypatch) -> None:
    case = synthetic_case()
    monkeypatch.setattr(graph, "LAPLACIAN_DENSE_AUDIT_LIMIT", 5)
    with pytest.raises(graph.ContractError, match="external Stage-1 spectral boundary evidence"):
        build_context(case)


def test_large_graph_path_uses_bound_stage1_spectral_boundary_evidence(monkeypatch) -> None:
    case = synthetic_case()
    case["stage1_spectral_boundary_evidence"] = spectral_boundary_evidence(case)
    monkeypatch.setattr(graph, "LAPLACIAN_DENSE_AUDIT_LIMIT", 5)
    context = build_context(case)
    assert context.manifest["stage1_low_frequency_prefix_audit_method"] == (
        "external_stage1_complete_symmetric_eigensolve"
    )


def test_large_graph_path_rejects_spectral_evidence_for_another_operator(monkeypatch) -> None:
    case = synthetic_case()
    evidence = spectral_boundary_evidence(case)
    case["stage1_spectral_boundary_evidence"] = replace(
        evidence,
        laplacian_sha256=digest("another-laplacian"),
    )
    monkeypatch.setattr(graph, "LAPLACIAN_DENSE_AUDIT_LIMIT", 5)
    with pytest.raises(graph.ContractError, match="another Laplacian"):
        build_context(case)


def test_context_rejects_non_laplacian_operator() -> None:
    case = synthetic_case()
    operator = case["laplacian"].tolil(copy=True)
    operator[0, 1] = 0.5
    case["laplacian"] = operator.tocsr()
    with pytest.raises(graph.ContractError, match="symmetry|row-sum|off-diagonal"):
        build_context(case)


def test_context_accepts_the_normalized_laplacian_used_by_stage1() -> None:
    case = synthetic_case()
    combinatorial = case["laplacian"].toarray()
    adjacency = np.diag(np.diag(combinatorial)) - combinatorial
    degree = adjacency.sum(axis=1)
    inverse_sqrt = 1.0 / np.sqrt(degree)
    normalized = np.eye(6) - inverse_sqrt[:, None] * adjacency * inverse_sqrt[None, :]
    operator = sp.csr_matrix(normalized)
    _, basis = np.linalg.eigh(normalized)
    case["laplacian"] = operator
    case["laplacian_type"] = "normalized"
    case["stage1_low_frequency_basis"] = np.asarray(basis[:, :2], dtype=np.float64, order="C")
    context = build_context(case)
    assert context.laplacian_type == "normalized"
    assert context.manifest["laplacian_type"] == "normalized"
    assert context.manifest["laplacian_smallest_audited_eigenvalue"] > -1.0e-12


def test_context_accepts_positive_definite_collapsed_normalized_laplacian() -> None:
    case = synthetic_case()
    first_adjacency = np.zeros((6, 6), dtype=np.float64)
    second_adjacency = np.zeros((6, 6), dtype=np.float64)
    for index in range(4):
        first_adjacency[index, index + 1] = 1.0
        first_adjacency[index + 1, index] = 1.0
    for index in range(1, 5):
        second_adjacency[index, index + 1] = 1.0
        second_adjacency[index + 1, index] = 1.0

    def normalized(adjacency: np.ndarray) -> np.ndarray:
        degree = adjacency.sum(axis=1)
        inverse_sqrt = np.zeros_like(degree)
        inverse_sqrt[degree > 0.0] = 1.0 / np.sqrt(degree[degree > 0.0])
        return np.diag(degree > 0.0) - (inverse_sqrt[:, None] * adjacency * inverse_sqrt[None, :])

    collapsed = 0.5 * (normalized(first_adjacency) + normalized(second_adjacency))
    eigenvalues, basis = np.linalg.eigh(collapsed)
    assert np.array_equal(np.diag(collapsed), np.asarray([0.5, 1.0, 1.0, 1.0, 1.0, 0.5]))
    assert eigenvalues[0] > 0.0
    case["laplacian"] = sp.csr_matrix(collapsed)
    case["laplacian_type"] = graph.COLLAPSED_NORMALIZED_LAPLACIAN_TYPE
    case["stage1_low_frequency_basis"] = np.asarray(basis[:, :2], dtype=np.float64, order="C")
    context = build_context(case)
    assert context.laplacian_type == graph.COLLAPSED_NORMALIZED_LAPLACIAN_TYPE
    assert context.manifest["laplacian_type"] == graph.COLLAPSED_NORMALIZED_LAPLACIAN_TYPE
    assert context.manifest["laplacian_smallest_audited_eigenvalue"] > 0.0


def test_context_rejects_collapsed_normalized_diagonal_above_one() -> None:
    case = synthetic_case()
    case["laplacian"] = sp.eye(6, format="csr", dtype=np.float64) * 1.01
    case["laplacian_type"] = graph.COLLAPSED_NORMALIZED_LAPLACIAN_TYPE
    with pytest.raises(graph.ContractError, match="between zero and one"):
        build_context(case)


def test_context_rejects_isolated_collapsed_normalized_positive_diagonal() -> None:
    case = synthetic_case()
    case["laplacian"] = sp.diags(
        np.asarray([0.5, 0.0, 0.0, 0.0, 0.0, 0.0]),
        format="csr",
    )
    case["laplacian_type"] = graph.COLLAPSED_NORMALIZED_LAPLACIAN_TYPE
    with pytest.raises(graph.ContractError, match="isolated.*zero diagonal"):
        build_context(case)


def test_context_rejects_non_psd_collapsed_normalized_operator() -> None:
    case = synthetic_case()
    operator = np.eye(6, dtype=np.float64)
    operator[0, 0] = 0.5
    operator[0, 1] = -1.5
    operator[1, 0] = -1.5
    case["laplacian"] = sp.csr_matrix(operator)
    case["laplacian_type"] = graph.COLLAPSED_NORMALIZED_LAPLACIAN_TYPE
    with pytest.raises(graph.ContractError, match="positive-semidefinite"):
        build_context(case)


def test_context_rejects_spd_matrix_mislabeled_as_normalized_laplacian() -> None:
    case = synthetic_case()
    operator = sp.diags(
        [
            -0.1 * np.ones(5, dtype=np.float64),
            np.ones(6, dtype=np.float64),
            -0.1 * np.ones(5, dtype=np.float64),
        ],
        offsets=[-1, 0, 1],
        format="csr",
    )
    _, basis = np.linalg.eigh(operator.toarray())
    case["laplacian"] = operator
    case["laplacian_type"] = "normalized"
    case["stage1_low_frequency_basis"] = np.asarray(basis[:, :2], dtype=np.float64, order="C")
    with pytest.raises(graph.ContractError, match="needs a zero mode"):
        build_context(case)


def test_context_rejects_overlapping_or_out_of_order_training_folds() -> None:
    case = synthetic_case()
    case["training_tuning_folds"] = (
        graph.TrainingTuningFold("first", np.arange(2, 6, dtype=np.int64)),
        graph.TrainingTuningFold("second", np.arange(5, 9, dtype=np.int64)),
    )
    with pytest.raises(graph.ContractError, match="disjoint and chronologically ordered"):
        build_context(case)


def test_context_rejects_invalid_lambda_grid() -> None:
    case = synthetic_case()
    case["lambda_grid"] = (0.1, 0.01, 1.0)
    with pytest.raises(graph.ContractError, match="strictly increasing"):
        build_context(case)


def test_run_budget_produces_both_distinct_graph_signal_baselines() -> None:
    case = synthetic_case()
    context = build_context(case)
    result = graph.run_budget(context, make_budget(case, k=2))
    graph.verify_budget_result(result)
    assert result.tikhonov_prediction_original.shape == (4, 6)
    assert result.strict_prediction_original is not None
    assert result.strict_prediction_original.shape == (4, 6)
    assert result.diagnostics["strict_graph_bandlimited"]["status"] == "available"
    assert result.diagnostics["tikhonov_selection_partition"] == "training_only"
    assert result.diagnostics["retained_truth_substitution_performed"] is False
    assert result.diagnostics["service_metric_evaluation_performed"] is False
    assert result.diagnostics["selected_node_order"] == "exact_frozen_ranking_prefix"
    admission = result.diagnostics["resource_admission"]
    assert admission["peak_memory_bound"] is False
    assert admission["formal_driver_process_memory_limit_required"] is True
    assert result.manifest["authenticated"] is False
    assert result.manifest["submission_eligible"] is False


def test_strict_qr_exactly_recovers_a_bandlimited_validation_signal() -> None:
    case = synthetic_case()
    context = build_context(case)
    result = graph.run_budget(context, make_budget(case, k=2))
    expected_z = case["validation_z"]
    expected_original = (
        expected_z * case["training_scale_transformed"][None, :]
        + case["training_center_transformed"][None, :]
    )
    assert result.strict_prediction_original is not None
    assert np.allclose(result.strict_prediction_original, expected_original, atol=1.0e-12)
    strict = result.diagnostics["strict_graph_bandlimited"]
    assert strict["linear_solver"] == "reduced_qr_then_triangular_solve"
    assert strict["pseudoinverse_used"] is False


def test_strict_decoder_reports_unavailable_instead_of_pseudoinverse_fill() -> None:
    case = synthetic_case()
    context = build_context(case)
    mask = np.ones((4, 2), dtype=np.bool_)
    mask[1, 1] = False
    result = graph.run_budget(context, make_budget(case, k=2, mask=mask))
    assert result.strict_prediction_original is None
    strict = result.diagnostics["strict_graph_bandlimited"]
    assert strict["status"] == "unavailable"
    assert "available_sensor_count_below_K_op" in strict["unavailable_reasons"]
    assert strict["pseudoinverse_used"] is False
    assert np.all(np.isfinite(result.tikhonov_prediction_original))
    graph.verify_budget_result(result)


def test_budget_below_kop_is_explicitly_outside_strict_identifiable_domain() -> None:
    case = synthetic_case()
    context = build_context(case)
    result = graph.run_budget(context, make_budget(case, k=1))
    assert result.strict_prediction_original is None
    assert result.diagnostics["strict_graph_bandlimited"]["status"] == "unavailable"
    assert result.tikhonov_prediction_original.shape == (4, 6)


def test_rank_deficient_sampled_basis_is_reported_unavailable() -> None:
    case = synthetic_case()
    adjacency = np.zeros((6, 6), dtype=np.float64)
    for left, right in ((0, 1), (1, 2), (3, 4), (4, 5)):
        adjacency[left, right] = adjacency[right, left] = 1.0
    operator = sp.csr_matrix(np.diag(adjacency.sum(axis=1)) - adjacency)
    basis = np.zeros((6, 2), dtype=np.float64)
    basis[:3, 0] = 1.0 / np.sqrt(3.0)
    basis[3:, 1] = 1.0 / np.sqrt(3.0)
    case["laplacian"] = operator
    case["stage1_low_frequency_basis"] = basis
    case["complete_ranking"] = np.asarray([0, 1, 3, 4, 2, 5], dtype=np.int64)
    context = build_context(case)
    result = graph.run_budget(context, make_budget(case, k=2))
    assert result.strict_prediction_original is None
    reasons = result.diagnostics["strict_graph_bandlimited"]["unavailable_reasons"]
    assert reasons == ["sampled_basis_fails_full_rank_condition_gate"]


def test_tikhonov_prediction_matches_the_frozen_dense_linear_system() -> None:
    case = synthetic_case()
    context = build_context(case)
    result = graph.run_budget(context, make_budget(case, k=2))
    lam = result.diagnostics["chosen_tikhonov_lambda"]
    prefix = context.complete_ranking[:2]
    diagonal = np.full(6, graph.TIKHONOV_RIDGE, dtype=np.float64)
    diagonal[prefix] += 1.0
    operator = lam * context.laplacian.toarray() + np.diag(diagonal)
    selected = make_budget(case, k=2).selected_model_input_z
    rhs = np.zeros((6, 4), dtype=np.float64)
    rhs[prefix, :] = selected.T * context.training_scale_transformed[prefix, None]
    expected_centered = np.linalg.solve(operator, rhs).T
    expected_original = expected_centered + context.training_center_transformed[None, :]
    assert np.allclose(result.tikhonov_prediction_original, expected_original, atol=1.0e-10)


def test_lambda_selection_is_independent_of_validation_values() -> None:
    case = synthetic_case()
    context = build_context(case)
    first = graph.run_budget(context, make_budget(case, k=2))
    changed = copy.deepcopy(case)
    changed["validation_z"] = np.asarray(case["validation_z"] * 100.0 + 7.0, dtype=np.float64)
    second = graph.run_budget(context, make_budget(changed, k=2))
    assert (
        first.diagnostics["chosen_tikhonov_lambda"] == second.diagnostics["chosen_tikhonov_lambda"]
    )
    assert (
        first.diagnostics["tikhonov_selection_curve"]
        == second.diagnostics["tikhonov_selection_curve"]
    )


def test_empty_validation_availability_uses_training_center_for_tikhonov() -> None:
    case = synthetic_case()
    context = build_context(case)
    mask = np.zeros((4, 2), dtype=np.bool_)
    result = graph.run_budget(context, make_budget(case, k=2, mask=mask))
    expected = np.broadcast_to(context.training_center_transformed, (4, 6))
    assert np.allclose(result.tikhonov_prediction_original, expected)
    assert result.strict_prediction_original is None
    assert result.diagnostics["tikhonov"]["empty_availability_observation_count"] == 4


def test_expm1_inverse_transform_is_applied_after_both_decoders() -> None:
    case = synthetic_case(inverse_transform="expm1")
    context = build_context(case)
    result = graph.run_budget(context, make_budget(case, k=2))
    expected_transformed = (
        case["validation_z"] * case["training_scale_transformed"][None, :]
        + case["training_center_transformed"][None, :]
    )
    assert result.strict_prediction_original is not None
    assert np.allclose(result.strict_prediction_original, np.expm1(expected_transformed))


def test_repeated_runs_are_deterministic_at_array_and_manifest_level() -> None:
    case = synthetic_case()
    context = build_context(case)
    budget = make_budget(case, k=3)
    first = graph.run_budget(context, budget)
    second = graph.run_budget(context, budget)
    assert np.array_equal(first.tikhonov_prediction_original, second.tikhonov_prediction_original)
    assert np.array_equal(first.strict_prediction_original, second.strict_prediction_original)
    assert first.diagnostics_bytes == second.diagnostics_bytes
    assert first.manifest_bytes == second.manifest_bytes


def test_run_budget_rejects_non_grid_budget_and_wrong_validation_length() -> None:
    case = synthetic_case()
    context = build_context(case)
    with pytest.raises(graph.ContractError, match="not an available point"):
        graph.run_budget(context, make_budget(case, k=5))
    bad = graph.ValidationBudgetInput(
        2,
        np.asarray([0, 5], dtype=np.int64),
        np.asarray(make_budget(case, k=2).selected_model_input_z[:3], dtype=np.float64),
        np.ones((3, 2), dtype=np.bool_),
    )
    with pytest.raises(graph.ContractError, match="row count differs"):
        graph.run_budget(context, bad)


def test_run_budget_rejects_selected_node_order_different_from_frozen_prefix() -> None:
    case = synthetic_case()
    context = build_context(case)
    valid = make_budget(case, k=2)
    reversed_nodes = valid.selected_node_indices[::-1].copy()
    reversed_values = valid.selected_model_input_z[:, ::-1].copy()
    reversed_mask = valid.selected_observation_mask[:, ::-1].copy()
    budget = graph.ValidationBudgetInput(2, reversed_nodes, reversed_values, reversed_mask)
    with pytest.raises(graph.ContractError, match="frozen ranking prefix"):
        graph.run_budget(context, budget)


def test_run_budget_applies_known_dense_buffer_admission_estimate(monkeypatch) -> None:
    case = synthetic_case()
    context = build_context(case)
    budget = make_budget(case, k=2)
    monkeypatch.setattr(graph, "MAX_KNOWN_DENSE_WORKING_SET_BYTES", 1)
    with pytest.raises(graph.ContractError, match="admission estimate"):
        graph.run_budget(context, budget)


def test_result_verifier_rejects_tampered_manifest() -> None:
    case = synthetic_case()
    result = graph.run_budget(build_context(case), make_budget(case, k=2))
    manifest = result.manifest
    manifest["submission_eligible"] = True
    forged = replace(result, manifest_bytes=graph.canonical_json_bytes(manifest))
    with pytest.raises(graph.ContractError, match="cannot authenticate or release"):
        graph.verify_budget_result(forged)


def test_public_api_has_no_validation_target_or_service_metric_parameter() -> None:
    signatures = " ".join(
        str(inspect.signature(function)) for function in (graph.build_context, graph.run_budget)
    ).casefold()
    assert "target" not in signatures
    assert "truth" not in signatures
    assert "metric" not in signatures


def test_default_module_entry_reports_zero_action() -> None:
    root = Path(__file__).resolve().parents[1]
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(root)
    completed = subprocess.run(
        [sys.executable, "-B", "-m", "scripts.revision.stage2_train_only_graph_signal_validation"],
        cwd=root,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(completed.stdout)
    assert payload["phase"] == "pure_in_memory_nonexecuting_core"
    assert payload["scientific_result_created"] is False
    assert payload["file_read"] is False
    assert payload["file_write"] is False
    assert payload["network_access"] is False
    assert payload["process_launch"] is False
