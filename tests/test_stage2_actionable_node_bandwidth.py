from __future__ import annotations

import copy
import hashlib
import json
import os
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import numpy as np
import pytest
import scipy.sparse as sp

from scripts.revision import stage2_actionable_node_bandwidth as actionable


def path_adjacency(n: int) -> sp.csr_matrix:
    rows = np.arange(n - 1)
    return sp.csr_matrix(
        (np.ones(2 * (n - 1)), (np.r_[rows, rows + 1], np.r_[rows + 1, rows])),
        shape=(n, n),
    )


def star_adjacency(n: int) -> sp.csr_matrix:
    leaves = np.arange(1, n)
    return sp.csr_matrix(
        (
            np.ones(2 * (n - 1)),
            (np.r_[np.zeros(n - 1, dtype=int), leaves], np.r_[leaves, np.zeros(n - 1)]),
        ),
        shape=(n, n),
    )


def toy_artifact(
    signal: np.ndarray,
    train_idx: np.ndarray,
    *,
    road: sp.csr_matrix | None = None,
    corr: sp.csr_matrix | None = None,
) -> dict:
    indices = np.asarray(train_idx, dtype=np.int64)
    X_train_raw = np.asarray(signal[indices], dtype=np.float64)
    location = X_train_raw.mean(axis=0, keepdims=True)
    scale = np.ones((1, X_train_raw.shape[1]), dtype=np.float64)
    X_train = X_train_raw - location
    n = X_train_raw.shape[1]
    road_graph = path_adjacency(n) if road is None else road
    corr_graph = road_graph.copy() if corr is None else corr
    fingerprint = hashlib.sha256(b"toy-training-graph").hexdigest()
    return {
        "X_raw": X_train_raw,
        "X": X_train,
        "dates": np.datetime64("2024-01-01T00")
        + np.arange(X_train.shape[0]).astype("timedelta64[h]"),
        "W_road": road_graph,
        "W_corr": corr_graph,
        "meta": {
            "graph_contract": actionable.TRAIN_GRAPH_CONTRACT,
            "graph_fingerprint": fingerprint,
            "graph_fit_scope": "training_partition_only",
            "train_index_sha256": actionable.array_sha256(indices),
            "train_signal_sha256": actionable.array_sha256(X_train),
            "training_graph_input_manifest_contract": (
                actionable.TRAINING_GRAPH_INPUT_MANIFEST_CONTRACT
            ),
            "training_graph_input_manifest_sha256": hashlib.sha256(
                b"toy-training-only-graph-input-manifest"
            ).hexdigest(),
            "graph_policy": {
                "layer_k": 2,
                "pearson_screen_k": 4,
                "mi_neighbors": 2,
                "granger_lag": 1,
                "granger_alpha": 0.05,
                "layer5_period": "week",
                "layer5_min_samples": 2,
            },
            "observation_preprocessing": {
                "contract": actionable.TRAIN_OBSERVATION_PREPROCESSING_CONTRACT,
                "training_observations_future_independent": True,
                "detector_universe_fit_scope": "training_partition_only",
                "imputation_fit_scope": "training_partition_only",
                "imputation_method": "training_partition_bounded_linear",
                "detector_eligibility_policy": {"minimum_training_completeness": 0.7},
                "output_train_model_signal_sha256": actionable.array_sha256(X_train_raw),
            },
            "signal_preprocessing": {
                "contract": actionable.TRAIN_SIGNAL_PREPROCESSING_CONTRACT,
                "fit_scope": "training_partition_only",
                "source_signal_key": "X_raw",
                "centering": "subtract_per_node_training_mean",
                "normalization": "none",
                "input_train_signal_sha256": actionable.array_sha256(X_train_raw),
                "location_sha256": actionable.array_sha256(location),
                "scale_sha256": actionable.array_sha256(scale),
                "output_train_signal_sha256": actionable.array_sha256(X_train),
            },
        },
    }


def analyze_toy(*, n: int = 5, seed: int = 4) -> actionable.ActionableBandwidthResult:
    signal = np.random.default_rng(seed).normal(size=(9, n))
    train_idx = np.arange(6, dtype=np.int64)
    artifact = toy_artifact(signal, train_idx)
    return actionable.analyze_actionable_node_bandwidth(
        artifact,
        artifact["X_raw"],
        train_idx,
        epsilon=0.25,
        layer_keys=("W_road", "W_corr"),
        center=True,
        solver="dense",
    )


def unique_basis_path() -> Path:
    return Path(__file__).parent / f".node_basis_{uuid4().hex}.npz"


def test_collapsed_operator_is_physical_node_sized_and_permutation_invariant() -> None:
    L_path = actionable.normalized_laplacian(path_adjacency(5))
    L_star = actionable.normalized_laplacian(star_adjacency(5))
    first = actionable.collapse_node_laplacians([L_path, L_star])
    second = actionable.collapse_node_laplacians([L_star, L_path])

    assert first.operator.shape == (5, 5)
    assert first.operator_sha256 == second.operator_sha256
    np.testing.assert_array_equal(first.operator.toarray(), second.operator.toarray())
    assert first.audit.symmetric
    assert first.audit.positive_semidefinite


def test_replication_inside_heterogeneous_set_does_not_change_default_operator() -> None:
    L_path = actionable.normalized_laplacian(path_adjacency(6))
    L_star = actionable.normalized_laplacian(star_adjacency(6))
    baseline = actionable.collapse_node_laplacians([L_path, L_star])
    replicated = actionable.collapse_node_laplacians([L_path, L_star, L_path])

    np.testing.assert_array_equal(baseline.operator.toarray(), replicated.operator.toarray())
    assert baseline.operator_sha256 == replicated.operator_sha256
    assert np.isclose(sum(replicated.weights), 1.0)
    assert replicated.weights == pytest.approx((0.25, 0.5, 0.25))

    basis_a = actionable.compute_low_frequency_basis(baseline.operator, solver="dense")
    basis_b = actionable.compute_low_frequency_basis(replicated.operator, solver="dense")
    signal = np.random.default_rng(8).normal(size=(7, 6))
    curve_a = actionable.spectral_energy_curve(
        signal, basis_a, epsilon=0.2, operator=baseline.operator
    )
    curve_b = actionable.spectral_energy_curve(
        signal, basis_b, epsilon=0.2, operator=replicated.operator
    )
    assert curve_a.K_op == curve_b.K_op
    assert curve_a.projector_identity_sha256 == curve_b.projector_identity_sha256


def test_named_explicit_weights_are_bound_even_for_duplicate_laplacians() -> None:
    repeated = actionable.normalized_laplacian(path_adjacency(6))
    distinct = actionable.normalized_laplacian(star_adjacency(6))
    first = actionable.collapse_node_laplacians(
        [repeated, repeated, distinct],
        names=("road", "corr", "dynamic"),
        weights=(0.4, 0.1, 0.5),
    )
    second = actionable.collapse_node_laplacians(
        [repeated, repeated, distinct],
        names=("road", "corr", "dynamic"),
        weights=(0.1, 0.4, 0.5),
    )

    assert first.operator_sha256 == second.operator_sha256
    assert first.graph_sha256 != second.graph_sha256


@pytest.mark.parametrize(
    "missing",
    [
        "graph_contract",
        "graph_fingerprint",
        "graph_fit_scope",
        "train_index_sha256",
        "train_signal_sha256",
        "training_graph_input_manifest_contract",
        "training_graph_input_manifest_sha256",
        "observation_preprocessing",
        "signal_preprocessing",
    ],
)
def test_training_graph_identity_fields_are_mandatory(missing: str) -> None:
    signal = np.random.default_rng(13).normal(size=(12, 5))
    train_idx = np.arange(8, dtype=np.int64)
    artifact = toy_artifact(signal, train_idx)
    del artifact["meta"][missing]

    with pytest.raises(ValueError):
        actionable.analyze_actionable_node_bandwidth(
            artifact,
            artifact["X_raw"],
            train_idx,
            epsilon=0.2,
            layer_keys=("W_road", "W_corr"),
            center=True,
            solver="dense",
        )


def test_training_signal_and_direct_builder_identity_fail_closed() -> None:
    signal = np.random.default_rng(14).normal(size=(12, 5))
    train_idx = np.arange(8, dtype=np.int64)
    artifact = toy_artifact(signal, train_idx)

    without_x = copy.deepcopy(artifact)
    del without_x["X"]
    with pytest.raises(ValueError, match="training signal X"):
        actionable.build_collapsed_node_laplacian(without_x)

    wrong_x = copy.deepcopy(artifact)
    wrong_x["X"] = wrong_x["X"].copy()
    wrong_x["X"][0, 0] += 1.0
    with pytest.raises(ValueError, match="X hash"):
        actionable.build_collapsed_node_laplacian(wrong_x)

    bad_contract = copy.deepcopy(artifact)
    bad_contract["meta"]["graph_contract"] = "full_window_graph"
    with pytest.raises(ValueError, match="contract"):
        actionable.build_collapsed_node_laplacian(bad_contract)

    without_dates = copy.deepcopy(artifact)
    del without_dates["dates"]
    with pytest.raises(ValueError, match="coordinates"):
        actionable.build_collapsed_node_laplacian(without_dates)

    without_policy = copy.deepcopy(artifact)
    del without_policy["meta"]["graph_policy"]
    with pytest.raises(ValueError, match="graph_policy"):
        actionable.build_collapsed_node_laplacian(without_policy)

    empty_policy = copy.deepcopy(artifact)
    empty_policy["meta"]["graph_policy"] = {}
    with pytest.raises(ValueError, match="graph_policy.*schema mismatch"):
        actionable.build_collapsed_node_laplacian(empty_policy)

    legacy = copy.deepcopy(artifact)
    del legacy["meta"]["signal_preprocessing"]
    with pytest.raises(ValueError, match="signal_preprocessing"):
        actionable.build_collapsed_node_laplacian(legacy)


@pytest.mark.parametrize(
    "missing",
    [
        "contract",
        "fit_scope",
        "source_signal_key",
        "centering",
        "normalization",
        "input_train_signal_sha256",
        "location_sha256",
        "scale_sha256",
        "output_train_signal_sha256",
    ],
)
def test_training_signal_preprocessing_identity_is_mandatory(missing: str) -> None:
    signal = np.random.default_rng(140).normal(size=(12, 5))
    train_idx = np.arange(8, dtype=np.int64)
    artifact = toy_artifact(signal, train_idx)
    del artifact["meta"]["signal_preprocessing"][missing]

    with pytest.raises(ValueError):
        actionable.build_collapsed_node_laplacian(artifact)


@pytest.mark.parametrize(
    "missing",
    [
        "contract",
        "training_observations_future_independent",
        "detector_universe_fit_scope",
        "imputation_fit_scope",
        "imputation_method",
        "detector_eligibility_policy",
        "output_train_model_signal_sha256",
    ],
)
def test_observation_preprocessing_identity_is_mandatory(missing: str) -> None:
    signal = np.random.default_rng(143).normal(size=(12, 5))
    train_idx = np.arange(8, dtype=np.int64)
    artifact = toy_artifact(signal, train_idx)
    del artifact["meta"]["observation_preprocessing"][missing]

    with pytest.raises(ValueError):
        actionable.build_collapsed_node_laplacian(artifact)


def test_future_dependent_observation_preprocessing_is_rejected() -> None:
    signal = np.random.default_rng(144).normal(size=(12, 5))
    train_idx = np.arange(8, dtype=np.int64)
    artifact = toy_artifact(signal, train_idx)
    artifact["meta"]["observation_preprocessing"]["training_observations_future_independent"] = (
        False
    )

    with pytest.raises(ValueError, match="future independence"):
        actionable.build_collapsed_node_laplacian(artifact)


@pytest.mark.parametrize(
    ("metadata_key", "extra_key"),
    [
        ("graph_policy", "unbound_graph_parameter"),
        ("signal_preprocessing", "unbound_centering_parameter"),
        ("observation_preprocessing", "unbound_imputation_parameter"),
    ],
)
def test_formal_metadata_schemas_reject_unbound_outer_fields(
    metadata_key: str,
    extra_key: str,
) -> None:
    signal = np.random.default_rng(145).normal(size=(12, 5))
    train_idx = np.arange(8, dtype=np.int64)
    artifact = toy_artifact(signal, train_idx)
    artifact["meta"][metadata_key][extra_key] = "not-bound-by-the-contract"

    with pytest.raises(ValueError, match="schema mismatch"):
        actionable.build_collapsed_node_laplacian(artifact)


@pytest.mark.parametrize("bad_value", [True, -0.1, 1.1, float("nan")])
def test_detector_training_completeness_is_strictly_validated(bad_value: object) -> None:
    signal = np.random.default_rng(146).normal(size=(12, 5))
    train_idx = np.arange(8, dtype=np.int64)
    artifact = toy_artifact(signal, train_idx)
    artifact["meta"]["observation_preprocessing"]["detector_eligibility_policy"][
        "minimum_training_completeness"
    ] = bad_value

    with pytest.raises(ValueError, match="minimum_training_completeness"):
        actionable.build_collapsed_node_laplacian(artifact)


def test_nested_identity_mapping_rejects_non_string_keys() -> None:
    signal = np.random.default_rng(147).normal(size=(12, 5))
    train_idx = np.arange(8, dtype=np.int64)
    artifact = toy_artifact(signal, train_idx)
    artifact["meta"]["observation_preprocessing"]["detector_eligibility_policy"][1] = (
        "ambiguous-key"
    )

    with pytest.raises(ValueError, match="keys must be strings"):
        actionable.build_collapsed_node_laplacian(artifact)


def test_full_window_centered_training_signal_is_rejected() -> None:
    signal = np.random.default_rng(141).normal(size=(12, 5))
    train_idx = np.arange(8, dtype=np.int64)
    artifact = toy_artifact(signal, train_idx)
    leaked_location = signal.mean(axis=0, keepdims=True)
    leaked_signal = artifact["X_raw"] - leaked_location
    preprocessing = artifact["meta"]["signal_preprocessing"]
    artifact["X"] = leaked_signal
    artifact["meta"]["train_signal_sha256"] = actionable.array_sha256(leaked_signal)
    preprocessing["location_sha256"] = actionable.array_sha256(leaked_location)
    preprocessing["output_train_signal_sha256"] = actionable.array_sha256(leaked_signal)

    with pytest.raises(ValueError, match="per-node training mean"):
        actionable.build_collapsed_node_laplacian(artifact)


def test_formal_analysis_cannot_disable_training_only_centering() -> None:
    signal = np.random.default_rng(142).normal(size=(12, 5))
    train_idx = np.arange(8, dtype=np.int64)
    artifact = toy_artifact(signal, train_idx)

    with pytest.raises(ValueError, match="training-only centering contract"):
        actionable.analyze_actionable_node_bandwidth(
            artifact,
            artifact["X_raw"],
            train_idx,
            epsilon=0.2,
            layer_keys=("W_road", "W_corr"),
            center=False,
            solver="dense",
        )


def test_held_out_values_do_not_enter_identity_or_bandwidth() -> None:
    rng = np.random.default_rng(13)
    signal = rng.normal(size=(12, 5))
    train_idx = np.arange(8, dtype=np.int64)
    artifact = toy_artifact(signal, train_idx)
    baseline = actionable.analyze_actionable_node_bandwidth(
        artifact,
        artifact["X_raw"],
        train_idx,
        epsilon=0.2,
        layer_keys=("W_road", "W_corr"),
        center=True,
        solver="dense",
    )

    changed_artifact = copy.deepcopy(artifact)
    changed_artifact["held_out_values"] = signal[8:] + 1.0e9
    changed = actionable.analyze_actionable_node_bandwidth(
        changed_artifact,
        changed_artifact["X_raw"],
        train_idx,
        epsilon=0.2,
        layer_keys=("W_road", "W_corr"),
        center=True,
        solver="dense",
    )

    assert baseline.train_signal_sha256 == changed.train_signal_sha256
    assert baseline.graph_sha256 == changed.graph_sha256
    assert baseline.operator_sha256 == changed.operator_sha256
    assert baseline.projector_identity_sha256 == changed.projector_identity_sha256
    assert baseline.K_op == changed.K_op
    np.testing.assert_array_equal(baseline.block_cumulative_energy, changed.block_cumulative_energy)

    with pytest.raises(ValueError, match="only the validation-visible training model rows"):
        actionable.analyze_actionable_node_bandwidth(
            artifact,
            signal,
            train_idx,
            epsilon=0.2,
            layer_keys=("W_road", "W_corr"),
            center=True,
            solver="dense",
        )


def test_layer_order_is_invariant_but_logical_name_binding_is_preserved() -> None:
    signal = np.random.default_rng(15).normal(size=(10, 6))
    train_idx = np.arange(7, dtype=np.int64)
    path = path_adjacency(6)
    star = star_adjacency(6)
    artifact = toy_artifact(signal, train_idx, road=path, corr=star)
    first = actionable.build_collapsed_node_laplacian(artifact, layer_keys=("W_road", "W_corr"))
    reordered = actionable.build_collapsed_node_laplacian(artifact, layer_keys=("W_corr", "W_road"))
    assert first.operator_sha256 == reordered.operator_sha256
    assert first.graph_sha256 == reordered.graph_sha256

    relabeled = toy_artifact(signal, train_idx, road=star, corr=path)
    swapped = actionable.build_collapsed_node_laplacian(relabeled, layer_keys=("W_road", "W_corr"))
    assert first.operator_sha256 == swapped.operator_sha256
    assert first.graph_sha256 != swapped.graph_sha256


def test_artifact_dense_audit_limit_reaches_each_component_laplacian(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    signal = np.random.default_rng(151).normal(size=(10, 7))
    train_idx = np.arange(7, dtype=np.int64)
    artifact = toy_artifact(signal, train_idx, corr=star_adjacency(7))
    original = actionable.audit_node_laplacian
    observed_limits: list[int] = []

    def capture(operator: object, **kwargs: object) -> actionable.OperatorAudit:
        observed_limits.append(int(kwargs["dense_limit"]))
        return original(operator, **kwargs)

    monkeypatch.setattr(actionable, "audit_node_laplacian", capture)
    actionable.analyze_actionable_node_bandwidth(
        artifact,
        artifact["X_raw"],
        train_idx,
        epsilon=0.25,
        layer_keys=("W_road", "W_corr"),
        solver="dense",
        dense_limit=7,
    )
    assert observed_limits
    assert set(observed_limits) == {7}


def test_layer5_is_stably_collapsed_before_one_logical_layer_weight() -> None:
    signal = np.random.default_rng(16).normal(size=(10, 5))
    train_idx = np.arange(7, dtype=np.int64)
    artifact = toy_artifact(signal, train_idx, corr=star_adjacency(5))
    slice_a = path_adjacency(5)
    slice_b = star_adjacency(5)
    artifact["W_layer5"] = [slice_a, slice_b]

    collapsed = actionable.build_collapsed_node_laplacian(
        artifact,
        layer_keys=("W_road", "W_corr", "W_layer5"),
        layer5_collapse="stable",
    )
    mean = (slice_a + slice_b) * 0.5
    presence_a = slice_a.copy()
    presence_a.data = np.ones_like(presence_a.data)
    presence_b = slice_b.copy()
    presence_b.data = np.ones_like(presence_b.data)
    persistence = (presence_a + presence_b) * 0.5
    stable = mean.multiply(persistence).tocsr()
    expected = actionable.collapse_node_laplacians(
        [
            actionable.normalized_laplacian(artifact["W_road"]),
            actionable.normalized_laplacian(artifact["W_corr"]),
            actionable.normalized_laplacian(stable),
        ]
    )

    assert collapsed.component_names == ("W_road", "W_corr", "W_layer5")
    assert collapsed.weights == pytest.approx((1 / 3, 1 / 3, 1 / 3))
    np.testing.assert_allclose(collapsed.operator.toarray(), expected.operator.toarray())
    l5_record = next(
        layer
        for layer in collapsed.construction_record["layers"]
        if layer["logical_layer"] == "W_layer5"
    )
    assert l5_record["reducer"] == "layer5_stable"
    assert l5_record["slice_count"] == 2
    assert len(l5_record["ordered_slices"]) == 2
    assert l5_record["isolated_node_count"] == 0
    assert collapsed.construction_record["normalized_laplacian_isolated_node_diagonal"] == 0.0


def test_projector_identity_is_operator_and_certified_rank_not_floating_basis() -> None:
    operator = actionable.normalized_laplacian(path_adjacency(8))
    operator_sha = actionable.sparse_matrix_sha256(operator)
    U = np.linalg.qr(np.random.default_rng(2).normal(size=(8, 3)))[0]
    Q = np.linalg.qr(np.random.default_rng(3).normal(size=(3, 3)))[0]

    assert actionable.array_sha256(U) != actionable.array_sha256(U @ Q)
    assert actionable.spectral_projector_identity_sha256(
        operator_sha, 3
    ) == actionable.spectral_projector_identity_sha256(operator_sha, 3)
    assert actionable.spectral_projector_identity_sha256(
        operator_sha, 2
    ) != actionable.spectral_projector_identity_sha256(operator_sha, 3)
    for invalid_rank in (True, 1.5, np.int64(1)):
        with pytest.raises(ValueError, match="rank must be an integer"):
            actionable.spectral_projector_identity_sha256(operator_sha, invalid_rank)


def test_degenerate_block_energy_and_projector_identity_are_rotation_invariant() -> None:
    operator = sp.csr_matrix((6, 6), dtype=np.float64)
    basis = actionable.compute_low_frequency_basis(operator, solver="dense")
    Q = np.linalg.qr(np.random.default_rng(20).normal(size=(6, 6)))[0]
    rotated_vectors = np.ascontiguousarray(basis.eigenvectors @ Q)
    rotated_gram = rotated_vectors.T @ rotated_vectors
    rotated = replace(
        basis,
        eigenvectors=rotated_vectors,
        eigenvectors_sha256=actionable.array_sha256(rotated_vectors),
        orthogonality_error=float(
            np.linalg.norm(rotated_gram - np.eye(rotated_vectors.shape[1]), ord=2)
        ),
    )
    signal = np.random.default_rng(21).normal(size=(9, 6))
    first = actionable.spectral_energy_curve(signal, basis, epsilon=0.1, operator=operator)
    second = actionable.spectral_energy_curve(signal, rotated, epsilon=0.1, operator=operator)

    assert first.certified_block_ends == second.certified_block_ends == (6,)
    np.testing.assert_allclose(first.block_energy, second.block_energy, rtol=1e-12, atol=1e-12)
    assert first.K_op == second.K_op == 6
    assert first.projector_identity_sha256 == second.projector_identity_sha256


def test_residual_uncertainty_prevents_false_degenerate_boundary() -> None:
    operator = sp.diags([0.0, 1.0, 1.0 + 2.0e-8], format="csr")
    basis = actionable.compute_low_frequency_basis(operator, solver="dense")
    cosine = np.sqrt(0.5)
    uncertain_vectors = np.asarray([[1.0, 0.0, 0.0], [0.0, cosine, -cosine], [0.0, cosine, cosine]])
    uncertain_values = np.asarray([0.0, 1.0 + 1.0e-8, 1.0 + 1.0e-8])
    residual_matrix = operator @ uncertain_vectors - uncertain_vectors * uncertain_values[None, :]
    uncertain_residuals = np.linalg.norm(residual_matrix, axis=0) / np.maximum(
        1.0, np.abs(uncertain_values)
    )
    gram = uncertain_vectors.T @ uncertain_vectors
    uncertain = replace(
        basis,
        eigenvalues=uncertain_values,
        eigenvectors=uncertain_vectors,
        eigenvalues_sha256=actionable.array_sha256(uncertain_values),
        eigenvectors_sha256=actionable.array_sha256(uncertain_vectors),
        relative_residuals=uncertain_residuals,
        maximum_residual=float(uncertain_residuals.max()),
        backward_error_bound=float(np.linalg.norm(residual_matrix)),
        orthogonality_error=float(np.linalg.norm(gram - np.eye(3), ord=2)),
    )
    signal = np.asarray([[0.0, 1.0, 0.0]])
    curve = actionable.spectral_energy_curve(
        signal,
        uncertain,
        epsilon=0.01,
        operator=operator,
        eigenspace_tolerance=1.0e-8,
    )

    assert 2 not in curve.certified_block_ends
    assert curve.K_op == 3


def test_result_declares_rotation_invariant_certified_block_definition() -> None:
    result = analyze_toy(seed=149)

    assert result.identity()["K_op_definition"] == actionable.K_OP_DEFINITION
    assert result.to_record()["K_op_definition"] == actionable.K_OP_DEFINITION


def test_global_backward_error_prevents_false_frequency_ordering() -> None:
    operator = sp.diags([0.0, 0.0, 5.0e-8], format="csr")
    eigenvalues = np.asarray([0.0, 5.0e-8, 5.0e-8])
    eigenvectors = np.asarray([[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, 1.0, 0.0]])
    residual_matrix = operator @ eigenvectors - eigenvectors * eigenvalues[None, :]
    residuals = np.linalg.norm(residual_matrix, axis=0)
    basis = actionable.NodeBasis(
        eigenvalues=eigenvalues,
        eigenvectors=eigenvectors,
        spectrum_complete=True,
        solver="dense-eigh",
        operator_sha256=actionable.sparse_matrix_sha256(operator),
        eigenvalues_sha256=actionable.array_sha256(eigenvalues),
        eigenvectors_sha256=actionable.array_sha256(eigenvectors),
        relative_residuals=residuals,
        maximum_residual=float(residuals.max()),
        backward_error_bound=float(np.linalg.norm(residual_matrix)),
        orthogonality_error=0.0,
        low_frequency_prefix_certified=True,
    )

    curve = actionable.spectral_energy_curve(
        np.asarray([[1.0, 0.0, 0.0]]), basis, epsilon=0.01, operator=operator
    )

    assert 1 not in curve.certified_block_ends
    assert curve.K_op == 3


def test_projector_energy_lower_bound_prevents_false_k() -> None:
    eigenvalues = np.asarray([0.0, 1.0e-5])
    theta = 0.01
    eigenvectors = np.asarray([[np.cos(theta), -np.sin(theta)], [np.sin(theta), np.cos(theta)]])
    operator = sp.diags(eigenvalues, format="csr")
    residual_matrix = operator @ eigenvectors - eigenvectors * eigenvalues[None, :]
    residuals = np.linalg.norm(residual_matrix, axis=0)
    gram = eigenvectors.T @ eigenvectors
    basis = actionable.NodeBasis(
        eigenvalues=eigenvalues,
        eigenvectors=eigenvectors,
        spectrum_complete=True,
        solver="dense-eigh",
        operator_sha256=actionable.sparse_matrix_sha256(operator),
        eigenvalues_sha256=actionable.array_sha256(eigenvalues),
        eigenvectors_sha256=actionable.array_sha256(eigenvectors),
        relative_residuals=residuals,
        maximum_residual=float(residuals.max()),
        backward_error_bound=float(np.linalg.norm(residual_matrix)),
        orthogonality_error=float(np.linalg.norm(gram - np.eye(2), ord=2)),
        low_frequency_prefix_certified=True,
    )
    signal = np.asarray([[np.sqrt(0.949), np.sqrt(0.051)]])

    curve = actionable.spectral_energy_curve(signal, basis, epsilon=0.05, operator=operator)

    assert curve.cumulative_energy[0] > 0.95
    assert curve.block_captured_energy_lower_bounds[0] < 0.95
    assert curve.K_op != 1
    assert not curve.resolved


def test_self_reported_basis_cannot_certify_without_exact_operator() -> None:
    operator = sp.diags([0.0, 2.0e-8], format="csr")
    theta = 2.5e-5
    eigenvectors = np.asarray([[np.cos(theta), -np.sin(theta)], [np.sin(theta), np.cos(theta)]])
    eigenvalues = np.asarray([0.0, 2.0e-8])
    zeros = np.zeros(2, dtype=np.float64)
    basis = actionable.NodeBasis(
        eigenvalues=eigenvalues,
        eigenvectors=eigenvectors,
        spectrum_complete=True,
        solver="dense-eigh",
        operator_sha256=actionable.sparse_matrix_sha256(operator),
        eigenvalues_sha256=actionable.array_sha256(eigenvalues),
        eigenvectors_sha256=actionable.array_sha256(eigenvectors),
        relative_residuals=zeros,
        maximum_residual=0.0,
        backward_error_bound=0.0,
        orthogonality_error=float(np.linalg.norm(eigenvectors.T @ eigenvectors - np.eye(2), ord=2)),
        low_frequency_prefix_certified=True,
    )
    signal = np.asarray([[np.sqrt(0.94999), np.sqrt(0.05001)]])

    diagnostic = actionable.spectral_energy_curve(signal, basis, epsilon=0.05)
    verified = actionable.spectral_energy_curve(
        signal,
        basis,
        epsilon=0.05,
        operator=operator,
    )

    assert diagnostic.certified_block_ends == ()
    assert diagnostic.K_op is None
    assert not diagnostic.resolved
    assert verified.block_captured_energy_lower_bounds[0] < 0.95
    assert verified.K_op is None
    assert not verified.resolved


def test_operator_verification_rejects_grossly_forged_residuals() -> None:
    operator = sp.diags([0.0, 1.0], format="csr")
    eigenvalues = np.asarray([0.0, 1.0])
    eigenvectors = np.asarray([[np.sqrt(0.5), -np.sqrt(0.5)], [np.sqrt(0.5), np.sqrt(0.5)]])
    zeros = np.zeros(2, dtype=np.float64)
    basis = actionable.NodeBasis(
        eigenvalues=eigenvalues,
        eigenvectors=eigenvectors,
        spectrum_complete=True,
        solver="dense-eigh",
        operator_sha256=actionable.sparse_matrix_sha256(operator),
        eigenvalues_sha256=actionable.array_sha256(eigenvalues),
        eigenvectors_sha256=actionable.array_sha256(eigenvectors),
        relative_residuals=zeros,
        maximum_residual=0.0,
        backward_error_bound=0.0,
        orthogonality_error=float(np.linalg.norm(eigenvectors.T @ eigenvectors - np.eye(2), ord=2)),
        low_frequency_prefix_certified=True,
    )

    with pytest.raises(ValueError, match="operator-verified node-basis residual"):
        actionable.spectral_energy_curve(
            np.asarray([[1.0, 0.0]]),
            basis,
            epsilon=0.05,
            operator=operator,
        )


@pytest.mark.parametrize(
    ("operator", "eigenvalues", "message"),
    [
        (sp.diags([-1.0, 1.0], format="csr"), np.asarray([-1.0, 1.0]), "semidefinite"),
        (
            sp.csr_matrix(np.asarray([[0.0, 1.0], [0.0, 0.0]])),
            np.zeros(2, dtype=np.float64),
            "symmetric",
        ),
    ],
)
def test_curve_operator_certificate_requires_a_valid_node_laplacian(
    operator: sp.csr_matrix,
    eigenvalues: np.ndarray,
    message: str,
) -> None:
    eigenvectors = np.eye(2, dtype=np.float64)
    residuals = np.zeros(2, dtype=np.float64)
    basis = actionable.NodeBasis(
        eigenvalues=eigenvalues,
        eigenvectors=eigenvectors,
        spectrum_complete=True,
        solver="dense-eigh",
        operator_sha256=actionable.sparse_matrix_sha256(operator),
        eigenvalues_sha256=actionable.array_sha256(eigenvalues),
        eigenvectors_sha256=actionable.array_sha256(eigenvectors),
        relative_residuals=residuals,
        maximum_residual=0.0,
        backward_error_bound=0.0,
        orthogonality_error=0.0,
        low_frequency_prefix_certified=True,
    )

    with pytest.raises(ValueError, match=message):
        actionable.spectral_energy_curve(
            np.asarray([[1.0, 0.0]]),
            basis,
            epsilon=0.05,
            operator=operator,
        )


def test_full_rank_projector_uses_exact_identity_energy_and_coherence() -> None:
    operator = sp.csr_matrix((3, 3), dtype=np.float64)
    scale = 1.0 + 2.0e-9
    eigenvectors = np.eye(3, dtype=np.float64) * scale
    eigenvalues = np.zeros(3, dtype=np.float64)
    residuals = np.zeros(3, dtype=np.float64)
    basis = actionable.NodeBasis(
        eigenvalues=eigenvalues,
        eigenvectors=eigenvectors,
        spectrum_complete=True,
        solver="dense-eigh",
        operator_sha256=actionable.sparse_matrix_sha256(operator),
        eigenvalues_sha256=actionable.array_sha256(eigenvalues),
        eigenvectors_sha256=actionable.array_sha256(eigenvectors),
        relative_residuals=residuals,
        maximum_residual=0.0,
        backward_error_bound=0.0,
        orthogonality_error=float(np.linalg.norm(eigenvectors.T @ eigenvectors - np.eye(3), ord=2)),
        low_frequency_prefix_certified=True,
    )
    signal = np.asarray([[1.0, 2.0, 3.0]])

    curve = actionable.spectral_energy_curve(
        signal,
        basis,
        epsilon=0.0,
        operator=operator,
    )

    assert curve.K_op == 3
    assert curve.block_cumulative_energy[-1] == curve.energy_total
    assert curve.block_tail_energy[-1] == 0.0
    assert curve.coherence == 1.0
    assert curve.coherence_error_bound == 0.0


def test_sparse_truncation_requires_a_computed_successor_boundary() -> None:
    operator = actionable.normalized_laplacian(path_adjacency(12))
    basis = actionable.compute_low_frequency_basis(operator, solver="sparse", mode_count=2)
    needs_both = np.vstack([basis.eigenvectors[:, 0], basis.eigenvectors[:, 1]])
    curve = actionable.spectral_energy_curve(needs_both, basis, epsilon=1.0e-12, operator=operator)

    assert not basis.spectrum_complete
    assert not basis.low_frequency_prefix_certified
    assert not curve.resolved
    assert curve.certified_block_ends == ()
    assert curve.K_op is None
    assert curve.projector_identity_sha256 is None


def test_dense_truncation_without_count_certificate_remains_unresolved() -> None:
    operator = sp.diags([0.0, 0.0, 2.0], format="csr")
    basis = actionable.compute_low_frequency_basis(
        operator,
        solver="dense",
        mode_count=2,
    )
    curve = actionable.spectral_energy_curve(
        np.asarray([[1.0, 0.0, 0.0]]),
        basis,
        epsilon=0.01,
        operator=operator,
    )

    assert not basis.spectrum_complete
    assert not basis.low_frequency_prefix_certified
    assert curve.certified_block_ends == ()
    assert not curve.resolved


def test_sparse_eigenpairs_cannot_self_certify_a_low_frequency_prefix() -> None:
    operator = sp.diags([0.0, 0.0, 2.0], format="csr")
    eigenvalues = np.asarray([0.0, 2.0])
    eigenvectors = np.asarray([[1.0, 0.0], [0.0, 0.0], [0.0, 1.0]])
    residuals = np.zeros(2, dtype=np.float64)
    basis = actionable.NodeBasis(
        eigenvalues=eigenvalues,
        eigenvectors=eigenvectors,
        spectrum_complete=False,
        solver="sparse-eigsh-smallest-algebraic",
        operator_sha256=actionable.sparse_matrix_sha256(operator),
        eigenvalues_sha256=actionable.array_sha256(eigenvalues),
        eigenvectors_sha256=actionable.array_sha256(eigenvectors),
        relative_residuals=residuals,
        maximum_residual=0.0,
        backward_error_bound=0.0,
        orthogonality_error=0.0,
        low_frequency_prefix_certified=False,
    )

    curve = actionable.spectral_energy_curve(
        np.asarray([[1.0, 0.0, 0.0]]), basis, epsilon=0.01, operator=operator
    )

    assert curve.certified_block_ends == ()
    assert not curve.resolved
    assert curve.K_op is None
    assert curve.projector_identity_sha256 is None


def test_parseval_energy_and_k_are_in_node_units() -> None:
    operator = actionable.collapse_node_laplacians(
        [actionable.normalized_laplacian(path_adjacency(7))]
    )
    basis = actionable.compute_low_frequency_basis(operator.operator, solver="dense")
    signal = np.vstack([3.0 * basis.eigenvectors[:, 0], 4.0 * basis.eigenvectors[:, 1]])
    curve = actionable.spectral_energy_curve(
        signal, basis, epsilon=1.0e-12, operator=operator.operator
    )

    assert curve.resolved
    assert curve.K_op == 2
    assert curve.K_op <= operator.node_count
    assert np.isclose(curve.energy_total, 25.0)
    assert np.isclose(curve.cumulative_energy[-1], curve.energy_total)
    assert np.isclose(curve.tail_energy[-1], 0.0)
    assert np.isclose(curve.modal_energy.sum(), curve.energy_total)
    assert curve.coherence is not None and np.isfinite(curve.coherence)
    assert curve.boundary_certified


def test_energy_tolerance_cannot_certify_an_under_threshold_cutoff() -> None:
    operator = sp.diags([0.0, 1.0], format="csr")
    basis = actionable.compute_low_frequency_basis(operator, solver="dense")
    curve = actionable.spectral_energy_curve(
        np.asarray([[0.0, 1.0]]),
        basis,
        epsilon=1.0 - 5.0e-9,
        operator=operator,
        parseval_tolerance=1.0e-8,
    )

    assert curve.cumulative_energy[0] == 0.0
    assert curve.K_op == 2
    assert curve.boundary_certified


@pytest.mark.parametrize(
    "bad_operator",
    [
        np.array([[0.0, np.nan], [np.nan, 0.0]]),
        np.array([[1.0, 1.0], [0.0, 1.0]]),
        np.array([[1.0, 2.0], [2.0, 1.0]]),
    ],
)
def test_operator_audit_fails_closed(bad_operator: np.ndarray) -> None:
    with pytest.raises(ValueError):
        actionable.audit_node_laplacian(bad_operator)


def test_invalid_graph_weights_and_zero_signal_fail_closed() -> None:
    W = path_adjacency(4)
    asymmetric = W.tolil()
    asymmetric[0, 1] = 2.0
    with pytest.raises(ValueError, match="symmetric"):
        actionable.normalized_laplacian(asymmetric.tocsr())
    with pytest.raises(ValueError, match="sum to one"):
        actionable.collapse_node_laplacians(
            [actionable.normalized_laplacian(W)] * 2,
            weights=[1.0, 1.0],
        )
    basis = actionable.compute_low_frequency_basis(
        actionable.normalized_laplacian(W), solver="dense"
    )
    with pytest.raises(ValueError, match="zero"):
        actionable.spectral_energy_curve(np.zeros((3, 4)), basis, epsilon=0.1)


def test_node_basis_audit_rejects_nonorthogonal_vectors() -> None:
    operator = actionable.normalized_laplacian(path_adjacency(5))
    basis = actionable.compute_low_frequency_basis(operator, solver="dense")
    bad_vectors = np.asarray(basis.eigenvectors).copy()
    bad_vectors[:, 1] = bad_vectors[:, 0]
    bad = replace(
        basis,
        eigenvectors=bad_vectors,
        eigenvectors_sha256=actionable.array_sha256(bad_vectors),
    )
    with pytest.raises(ValueError, match="orthonormal"):
        actionable.spectral_energy_curve(np.ones((2, 5)), bad, epsilon=0.1)


def test_node_basis_audit_rejects_non_float64_and_non_boolean_schema() -> None:
    operator = actionable.normalized_laplacian(path_adjacency(5))
    basis = actionable.compute_low_frequency_basis(operator, solver="dense")
    float32_values = np.asarray(basis.eigenvalues, dtype=np.float32)
    wrong_dtype = replace(
        basis,
        eigenvalues=float32_values,
        eigenvalues_sha256=actionable.array_sha256(float32_values),
    )
    wrong_flag = replace(basis, spectrum_complete=1)

    with pytest.raises(ValueError, match="float64"):
        actionable.spectral_energy_curve(np.ones((2, 5)), wrong_dtype, epsilon=0.1)
    with pytest.raises(ValueError, match="must be boolean"):
        actionable.spectral_energy_curve(np.ones((2, 5)), wrong_flag, epsilon=0.1)


def test_sparse_incremental_interface_never_claims_a_complete_spectrum() -> None:
    L = actionable.normalized_laplacian(path_adjacency(12))
    solver = actionable.SparseIncrementalNodeBasis(L, initial_modes=2, step_modes=2)
    first = solver.extend()
    second = solver.extend()

    assert first.mode_count == 2
    assert second.mode_count == 4
    assert not first.spectrum_complete
    assert not second.spectrum_complete
    assert np.all(np.diff(second.eigenvalues) >= -1.0e-12)
    assert first.relative_residuals.shape == (2,)
    assert second.relative_residuals.shape == (4,)


def test_exclusive_basis_save_writes_full_identity_and_never_overwrites() -> None:
    result = analyze_toy()
    path = unique_basis_path()
    try:
        actionable.save_node_basis_exclusive(path, result.basis, identity=result.identity())
        original = path.read_bytes()

        with pytest.raises(FileExistsError):
            actionable.save_node_basis_exclusive(path, result.basis, identity=result.identity())
        assert path.read_bytes() == original

        with np.load(path, allow_pickle=False) as saved:
            metadata = json.loads(str(saved["metadata_json"].item()))
            assert metadata["contract"] == actionable.CONTRACT
            assert metadata["train_index_sha256"] == result.train_index_sha256
            assert metadata["train_model_signal_sha256"] == result.train_model_signal_sha256
            assert metadata["train_signal_sha256"] == result.train_signal_sha256
            assert (
                metadata["signal_preprocessing_contract"]
                == actionable.TRAIN_SIGNAL_PREPROCESSING_CONTRACT
            )
            assert metadata["signal_preprocessing_sha256"] == result.signal_preprocessing_sha256
            assert (
                metadata["observation_preprocessing_contract"]
                == actionable.TRAIN_OBSERVATION_PREPROCESSING_CONTRACT
            )
            assert (
                metadata["observation_preprocessing_sha256"]
                == result.observation_preprocessing_sha256
            )
            assert metadata["graph_sha256"] == result.graph_sha256
            assert metadata["operator_sha256"] == result.operator_sha256
            assert metadata["basis_eigenvectors_sha256"] == result.basis.eigenvectors_sha256
            assert metadata["K_op"] == result.K_op
            assert metadata["node_count"] == 5
            assert metadata["mode_count"] == 5
        loaded, loaded_metadata = actionable.load_node_basis(
            path, expected_identity=result.identity()
        )
        np.testing.assert_array_equal(loaded.eigenvalues, result.basis.eigenvalues)
        np.testing.assert_array_equal(loaded.eigenvectors, result.basis.eigenvectors)
        np.testing.assert_array_equal(loaded.relative_residuals, result.basis.relative_residuals)
        assert loaded_metadata["identity_sha256"] == metadata["identity_sha256"]

        wrong = dict(result.identity())
        wrong["graph_sha256"] = "0" * 64
        with pytest.raises(ValueError, match="identity mismatch"):
            actionable.load_node_basis(path, expected_identity=wrong)
    finally:
        path.unlink(missing_ok=True)


def test_incomplete_identity_is_rejected_before_file_creation() -> None:
    result = analyze_toy(seed=5)
    identity = result.identity()
    del identity["basis_relative_residuals_sha256"]
    path = unique_basis_path()
    try:
        with pytest.raises(ValueError, match="incomplete"):
            actionable.save_node_basis_exclusive(path, result.basis, identity=identity)
        assert not path.exists()
    finally:
        path.unlink(missing_ok=True)


def test_identity_with_unrecognized_field_is_rejected_before_file_creation() -> None:
    result = analyze_toy(seed=51)
    identity = result.identity()
    identity["unbound_identity_field"] = "not-authorized"
    path = unique_basis_path()
    try:
        with pytest.raises(ValueError, match="unsupported fields"):
            actionable.save_node_basis_exclusive(path, result.basis, identity=identity)
        assert not path.exists()
    finally:
        path.unlink(missing_ok=True)


def test_identity_cannot_claim_a_cutoff_inside_a_degenerate_block() -> None:
    result = analyze_toy(n=4, seed=55)
    basis = result.basis
    degenerate_values = np.zeros_like(basis.eigenvalues)
    degenerate_residuals = np.zeros_like(basis.relative_residuals)
    degenerate = replace(
        basis,
        eigenvalues=degenerate_values,
        eigenvalues_sha256=actionable.array_sha256(degenerate_values),
        relative_residuals=degenerate_residuals,
        maximum_residual=0.0,
        backward_error_bound=0.0,
    )
    identity = result.identity()
    identity["basis_eigenvalues_sha256"] = degenerate.eigenvalues_sha256
    identity["basis_relative_residuals_sha256"] = actionable.array_sha256(
        degenerate.relative_residuals
    )
    identity["basis_backward_error_bound"] = 0.0
    identity["K_op"] = 1
    identity["resolved"] = True
    identity["cutoff_projector_identity_sha256"] = actionable.spectral_projector_identity_sha256(
        degenerate.operator_sha256, 1
    )
    path = unique_basis_path()
    try:
        with pytest.raises(ValueError, match="certified eigenspace boundary"):
            actionable.save_node_basis_exclusive(path, degenerate, identity=identity)
        assert not path.exists()
    finally:
        path.unlink(missing_ok=True)


def test_failed_exclusive_write_preserves_partial_and_never_unlinks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = analyze_toy(seed=6)
    path = unique_basis_path()

    def fail_save(*args: object, **kwargs: object) -> None:
        raise OSError("injected write failure")

    monkeypatch.setattr(actionable.np, "savez_compressed", fail_save)
    try:
        with pytest.raises(actionable.IncompleteExclusiveWriteError, match="preserved"):
            actionable.save_node_basis_exclusive(path, result.basis, identity=result.identity())
        assert path.exists()
    finally:
        path.unlink(missing_ok=True)


def test_path_identity_change_fails_closed_without_deleting_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = analyze_toy(seed=7)
    path = unique_basis_path()
    real_lstat = os.lstat

    def changed_identity(target: os.PathLike[str] | str) -> SimpleNamespace:
        observed = real_lstat(target)
        return SimpleNamespace(
            st_mode=observed.st_mode,
            st_ino=observed.st_ino + 1,
            st_dev=observed.st_dev,
        )

    monkeypatch.setattr(actionable.os, "lstat", changed_identity)
    try:
        with pytest.raises(actionable.IncompleteExclusiveWriteError, match="identity changed"):
            actionable.save_node_basis_exclusive(path, result.basis, identity=result.identity())
        assert path.exists()
    finally:
        path.unlink(missing_ok=True)


def test_late_path_identity_change_fails_closed_after_readback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = analyze_toy(seed=71)
    path = unique_basis_path()
    real_lstat = os.lstat
    call_count = 0

    def late_changed_identity(target: os.PathLike[str] | str) -> os.stat_result | SimpleNamespace:
        nonlocal call_count
        observed = real_lstat(target)
        call_count += 1
        if call_count < 2:
            return observed
        return SimpleNamespace(
            st_mode=observed.st_mode,
            st_ino=observed.st_ino + 1,
            st_dev=observed.st_dev,
        )

    monkeypatch.setattr(actionable.os, "lstat", late_changed_identity)
    try:
        with pytest.raises(
            actionable.IncompleteExclusiveWriteError,
            match="final path identity changed",
        ):
            actionable.save_node_basis_exclusive(path, result.basis, identity=result.identity())
        assert path.exists()
    finally:
        path.unlink(missing_ok=True)


@pytest.mark.parametrize("field", ["spectrum_complete", "low_frequency_prefix_certified"])
def test_loaded_boolean_schema_is_type_sensitive(field: str) -> None:
    result = analyze_toy(seed=72)
    original_path = unique_basis_path()
    altered_path = unique_basis_path()
    try:
        actionable.save_node_basis_exclusive(
            original_path, result.basis, identity=result.identity()
        )
        with np.load(original_path, allow_pickle=False) as saved:
            arrays = {
                key: np.array(saved[key], copy=True)
                for key in ("eigenvalues", "eigenvectors", "relative_residuals")
            }
            metadata = json.loads(str(saved["metadata_json"].item()))
        metadata[field] = 1
        metadata.pop("identity_sha256")
        payload = json.dumps(
            metadata,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        metadata["identity_sha256"] = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        np.savez_compressed(
            altered_path,
            **arrays,
            metadata_json=np.asarray(
                json.dumps(
                    metadata,
                    sort_keys=True,
                    separators=(",", ":"),
                    allow_nan=False,
                )
            ),
        )

        with pytest.raises(ValueError, match=f"{field} must be boolean"):
            actionable.load_node_basis(
                altered_path,
                expected_identity=result.identity(),
            )
    finally:
        original_path.unlink(missing_ok=True)
        altered_path.unlink(missing_ok=True)


def test_loaded_array_dtype_is_verified_before_conversion() -> None:
    result = analyze_toy(seed=73)
    original_path = unique_basis_path()
    altered_path = unique_basis_path()
    try:
        actionable.save_node_basis_exclusive(
            original_path, result.basis, identity=result.identity()
        )
        with np.load(original_path, allow_pickle=False) as saved:
            eigenvalues = np.asarray(saved["eigenvalues"], dtype=np.float32)
            eigenvectors = np.array(saved["eigenvectors"], copy=True)
            residuals = np.array(saved["relative_residuals"], copy=True)
            metadata_json = np.array(saved["metadata_json"], copy=True)
        np.savez_compressed(
            altered_path,
            eigenvalues=eigenvalues,
            eigenvectors=eigenvectors,
            relative_residuals=residuals,
            metadata_json=metadata_json,
        )

        with pytest.raises(ValueError, match="eigenvalues must be stored as float64"):
            actionable.load_node_basis(
                altered_path,
                expected_identity=result.identity(),
            )
    finally:
        original_path.unlink(missing_ok=True)
        altered_path.unlink(missing_ok=True)


def test_loaded_metadata_rejects_unrecognized_fields() -> None:
    result = analyze_toy(seed=74)
    original_path = unique_basis_path()
    altered_path = unique_basis_path()
    try:
        actionable.save_node_basis_exclusive(
            original_path, result.basis, identity=result.identity()
        )
        with np.load(original_path, allow_pickle=False) as saved:
            arrays = {
                key: np.array(saved[key], copy=True)
                for key in ("eigenvalues", "eigenvectors", "relative_residuals")
            }
            metadata = json.loads(str(saved["metadata_json"].item()))
        metadata["unrecognized_metadata"] = "not-authorized"
        metadata.pop("identity_sha256")
        payload = json.dumps(
            metadata,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        metadata["identity_sha256"] = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        np.savez_compressed(
            altered_path,
            **arrays,
            metadata_json=np.asarray(
                json.dumps(
                    metadata,
                    sort_keys=True,
                    separators=(",", ":"),
                    allow_nan=False,
                )
            ),
        )

        with pytest.raises(ValueError, match="metadata schema mismatch"):
            actionable.load_node_basis(
                altered_path,
                expected_identity=result.identity(),
            )
    finally:
        original_path.unlink(missing_ok=True)
        altered_path.unlink(missing_ok=True)


def test_record_contains_auditable_energy_and_spectral_fields() -> None:
    record = analyze_toy(n=4, seed=3).to_record()

    for key in (
        "K_op_definition",
        "train_model_signal_sha256",
        "train_signal_sha256",
        "signal_preprocessing_contract",
        "signal_preprocessing_sha256",
        "observation_preprocessing_contract",
        "observation_preprocessing_sha256",
        "training_graph_input_manifest_contract",
        "training_graph_input_manifest_sha256",
        "graph_sha256",
        "operator_sha256",
        "cutoff_projector_identity_sha256",
        "basis_eigenvectors_sha256",
        "epsilon",
        "energy_total",
        "certified_block_ends",
        "block_energy",
        "block_cumulative_energy",
        "block_projector_error_bounds",
        "block_captured_energy_lower_bounds",
        "block_captured_energy_upper_bounds",
        "eigengap",
        "boundary_residual_bound",
        "projector_error_bound",
        "coherence",
        "coherence_error_bound",
        "basis_backward_error_bound",
        "basis_orthogonality_error",
        "K_op",
        "graph_construction",
    ):
        assert key in record
    assert "best_k_star" not in record
    assert "r_super" not in record
    assert "layer_count" not in record
