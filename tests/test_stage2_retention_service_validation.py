from __future__ import annotations

import hashlib
import json
import os
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest
import scipy.sparse as sp

from scripts.revision import stage2_retention_service_validation as service


def identity(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def split_contract(
    *,
    train: np.ndarray | None = None,
    validation: np.ndarray | None = None,
    future: np.ndarray | None = None,
) -> service.ValidationSplitContract:
    train = np.arange(40) if train is None else train
    validation = np.arange(40, 60) if validation is None else validation
    future = np.arange(60, 80) if future is None else future
    return service.ValidationSplitContract(
        source_row_count=len(train) + len(validation) + len(future),
        policy_id="frozen_three_way_v1",
        policy_sha256=identity("split-policy"),
        train_indices=train,
        validation_indices=validation,
        future_holdout_indices=future,
    )


def physical_graph_five_nodes() -> np.ndarray:
    graph = np.zeros((5, 5), dtype=float)
    for left, right in ((0, 1), (0, 2), (1, 2), (1, 3), (2, 4)):
        graph[left, right] = graph[right, left] = 1.0
    return graph


class ObservationIndexSpy:
    """Array proxy that fails if a protected row is ever requested."""

    def __init__(self, values: np.ndarray, protected_rows: np.ndarray) -> None:
        self.values = values
        self.protected_rows = set(int(value) for value in protected_rows)
        self.requests: list[np.ndarray] = []

    def __getitem__(self, key: object) -> np.ndarray:
        requested = np.asarray(key, dtype=np.int64).reshape(-1)
        self.requests.append(requested.copy())
        if self.protected_rows.intersection(int(value) for value in requested):
            raise AssertionError("held-out future observation was indexed")
        return self.values[key]


class PartitionLoadSpy:
    """Named-partition loader whose held-out future array is a tripwire."""

    def __init__(self, train: np.ndarray, validation: np.ndarray) -> None:
        self.train = train
        self.validation = validation
        self.requests: list[str] = []

    def __call__(self, partition: str) -> np.ndarray:
        self.requests.append(partition)
        if partition == "test":
            raise AssertionError("held-out future observation was loaded")
        return {"train": self.train, "validation": self.validation}[partition]


def metric_vector(**overrides: float) -> dict[str, float]:
    values = {
        "r2_mean": 0.80,
        "r2_median": 0.82,
        "r2_pooled": 0.85,
        "negative_r2_fraction": 0.01,
        "rmse_original": 2.0,
        "mae_original": 1.0,
        "worst_decile_rmse_original": 4.0,
        "worst_decile_mae_original": 3.0,
    }
    values.update(overrides)
    return values


def curve_point(
    point: service.RetentionPoint,
    metrics: dict[str, float] | None = None,
    *,
    split_identity: str | None = None,
    source_identity: str | None = None,
    evaluation_label: str | None = None,
) -> service.ValidationCurvePoint:
    return service.ValidationCurvePoint(
        q=point.q,
        k=point.k,
        prefix_sha256=point.prefix_sha256,
        metrics=metric_vector() if metrics is None else metrics,
        split_identity_sha256=split_identity or split_contract().identity_sha256,
        source_identity_sha256=source_identity or identity("curve-source"),
        evaluation_identity_sha256=identity(evaluation_label or f"evaluation-{point.q}-{point.k}"),
    )


def simple_manifest(
    *,
    ranking: np.ndarray | None = None,
    model_seeds: tuple[int, ...] = (11, 19),
    source_identity: str | None = None,
    graph_identity: str | None = None,
    spectral_identity: str | None = None,
) -> dict:
    if ranking is None:
        ranking = service.build_complete_ranking(100, method="random", ranking_seed=73)
    return service.build_validation_manifest(
        scale_id="pems_d4_all_mainline_L1",
        ranking=ranking,
        placement_method="random",
        ranking_seed=73,
        split=split_contract(),
        source_identity_sha256=source_identity or identity("validation-visible-source"),
        model_seeds=model_seeds,
        train_graph_identity_sha256=graph_identity or identity("train-graph"),
        train_spectral_feature_identity_sha256=(
            spectral_identity or identity("train-spectral-features")
        ),
    )


def collect_keys(value: object) -> set[str]:
    keys: set[str] = set()
    if isinstance(value, dict):
        for key, nested in value.items():
            keys.add(str(key))
            keys.update(collect_keys(nested))
    elif isinstance(value, list):
        for nested in value:
            keys.update(collect_keys(nested))
    return keys


def rehash_manifest_after_test_mutation(manifest: dict) -> None:
    """Rebuild all public identities so semantic verification sees the mutation."""

    plan = dict(manifest)
    plan.pop("manifest_identity_sha256", None)
    plan.pop("plan_identity_sha256", None)
    plan.pop("runs", None)
    plan_identity = service.canonical_sha256(plan)
    manifest["plan_identity_sha256"] = plan_identity
    manifest["runs"] = service._build_run_records(
        plan_identity_sha256=plan_identity,
        scale_id=manifest["scale_id"],
        decoder_ids=tuple(record["decoder_id"] for record in manifest["decoder_contracts"]),
        model_seeds=tuple(manifest["model_seeds"]),
        grid=tuple(service.RetentionPoint(**record) for record in manifest["retention_grid"]),
    )
    basis = dict(manifest)
    basis.pop("manifest_identity_sha256", None)
    manifest["manifest_identity_sha256"] = service.canonical_sha256(basis)


def test_default_coarse_grid_and_decoder_contracts_are_frozen() -> None:
    assert service.DEFAULT_Q_GRID == (0.02, 0.05, 0.10, 0.15, 0.20, 0.30, 0.50, 0.70)
    assert tuple(service.DECODER_CONTRACTS) == (
        "true_none",
        "spectral_only",
        "train_only_graph_support",
    )

    true_none = service.DECODER_CONTRACTS["true_none"]
    spectral = service.DECODER_CONTRACTS["spectral_only"]
    supported = service.DECODER_CONTRACTS["train_only_graph_support"]
    assert true_none.node_feature_source == "none"
    assert true_none.scientific_label == "true-none"
    assert true_none.graph_support_source == "none"
    assert true_none.graph_messages is False
    assert spectral.node_feature_source.startswith("train_only_")
    assert spectral.scientific_label == "spectral-only"
    assert spectral.graph_support_source == "none"
    assert spectral.graph_messages is False
    assert supported.graph_support_source == "train_only_multilayer_graph"
    assert supported.scientific_label == "train-only graph-support"
    assert supported.graph_messages is True
    assert all(
        item.placement_prefix == "shared_fixed_complete_ranking"
        for item in (
            true_none,
            spectral,
            supported,
        )
    )


def test_random_ranking_is_complete_seeded_and_model_seed_independent() -> None:
    first = service.build_complete_ranking(100, method="random", ranking_seed=73)
    repeated = service.build_complete_ranking(100, method="random", ranking_seed=73)
    different = service.build_complete_ranking(100, method="random", ranking_seed=74)
    assert np.array_equal(np.sort(first), np.arange(100))
    assert np.array_equal(first, repeated)
    assert not np.array_equal(first, different)

    one_model_set = simple_manifest(ranking=first, model_seeds=(11, 19))
    another_model_set = simple_manifest(ranking=first, model_seeds=(2, 3, 5))
    assert (
        one_model_set["placement"]["ranking_sha256"]
        == another_model_set["placement"]["ranking_sha256"]
    )
    assert one_model_set["retention_grid"] == another_model_set["retention_grid"]
    assert one_model_set["model_seeds"] != another_model_set["model_seeds"]


def test_manifest_replays_random_seed_and_rejects_a_forged_ranking() -> None:
    ranking = service.build_complete_ranking(100, method="random", ranking_seed=73)
    forged = ranking.copy()
    forged[:2] = forged[1::-1]
    with pytest.raises(service.ContractError, match="declared placement rule"):
        simple_manifest(ranking=forged)


def test_physical_degree_ranking_uses_node_index_as_deterministic_tie_break() -> None:
    graph = physical_graph_five_nodes()
    ranking = service.build_complete_ranking(
        5,
        method="physical_degree",
        physical_graph=graph,
    )
    assert service.physical_degree_scores(graph).tolist() == [2, 3, 3, 1, 1]
    assert ranking.tolist() == [1, 2, 0, 3, 4]

    with_reserved = service.build_complete_ranking(
        5,
        method="physical_degree",
        physical_graph=graph,
        reserved_nodes=(2,),
    )
    assert with_reserved.tolist() == [1, 0, 3, 4, 2]
    with pytest.raises(service.ContractError, match="takes no seed"):
        service.build_complete_ranking(
            5,
            method="physical_degree",
            ranking_seed=1,
            physical_graph=graph,
        )


def test_physical_degree_scores_are_unweighted() -> None:
    graph = np.array(
        [
            [99.0, 8.0, 0.0, 1.0],
            [8.0, 99.0, 2.0, 0.0],
            [0.0, 2.0, 99.0, 0.0],
            [1.0, 0.0, 0.0, 99.0],
        ]
    )
    assert service.physical_degree_scores(graph).tolist() == [2.0, 2.0, 1.0, 1.0]

    reweighted = graph.copy()
    reweighted[reweighted != 0] *= 1000.0
    assert service.physical_graph_sha256(graph) == service.physical_graph_sha256(reweighted)
    assert service.physical_degree_scores(reweighted).tolist() == [2, 2, 1, 1]
    sparse = sp.csr_matrix(reweighted)
    assert service.physical_graph_sha256(graph) == service.physical_graph_sha256(sparse)
    assert service.physical_degree_scores(sparse).tolist() == [2, 2, 1, 1]


@pytest.mark.parametrize(
    ("graph", "message"),
    [
        (np.array([[0.0, 1.0], [0.0, 0.0]]), "symmetric"),
        (np.array([[0.0, np.nan], [np.nan, 0.0]]), "finite"),
        (np.array([["0", "1"], ["1", "0"]]), "numeric"),
        (sp.csr_matrix(np.array([[0.0, np.inf], [np.inf, 0.0]])), "finite"),
        (sp.csr_matrix(np.array([[0.0, 1.0], [0.0, 0.0]])), "symmetric"),
    ],
)
def test_physical_degree_rejects_invalid_topologies(graph: object, message: str) -> None:
    with pytest.raises(service.ContractError, match=message):
        service.physical_degree_scores(graph)


def test_every_retention_budget_is_a_prefix_of_one_complete_ranking() -> None:
    ranking = service.build_complete_ranking(100, method="random", ranking_seed=9)
    points = service.retention_grid(ranking)
    assert [point.k for point in points] == [2, 5, 10, 15, 20, 30, 50, 70]
    for point in points:
        expected = service.index_sha256(
            ranking[: point.k],
            domain="ordered_ranking_prefix_v2",
        )
        assert point.prefix_sha256 == expected

    changed_tail = ranking.copy()
    changed_tail[70:] = changed_tail[70:][::-1]
    changed_points = service.retention_grid(changed_tail)
    assert points == changed_points


def test_small_network_k_uses_nearest_count_and_keeps_declared_q_points() -> None:
    ranking = np.arange(7)
    points = service.retention_grid(ranking, (0.02, 0.05, 0.20, 0.70))
    assert [(point.q, point.k) for point in points] == [
        (0.02, 1),
        (0.05, 1),
        (0.20, 1),
        (0.70, 5),
    ]
    assert points[0].prefix_sha256 == points[1].prefix_sha256 == points[2].prefix_sha256
    with pytest.raises(service.ContractError, match=r"must be in \(0, 1\)"):
        service.retention_grid(ranking, (1.0,))


def test_pems_l1_budget_counts_match_the_established_stage2_convention() -> None:
    ranking = np.arange(2291)
    points = service.retention_grid(ranking)
    assert [point.k for point in points] == [46, 115, 229, 344, 458, 687, 1146, 1604]


def test_indexing_boundary_never_touches_held_out_future_rows() -> None:
    values = np.arange(30 * 4, dtype=float).reshape(30, 4)
    train_indices = np.arange(0, 12)
    validation_indices = np.arange(12, 20)
    protected_indices = np.arange(20, 30)
    spy = ObservationIndexSpy(values, protected_indices)
    split = split_contract(
        train=train_indices,
        validation=validation_indices,
        future=protected_indices,
    )

    data = service.index_validation_only(
        spy,
        split=split,
        source_identity_sha256=identity("indexed-source"),
    )

    assert len(spy.requests) == 2
    assert np.array_equal(spy.requests[0], train_indices)
    assert np.array_equal(spy.requests[1], validation_indices)
    assert data.train_observations.shape == (12, 4)
    assert data.validation_observations.shape == (8, 4)
    assert not hasattr(data, "test_observations")
    assert not hasattr(data, "test_indices")

    rejected_spy = ObservationIndexSpy(values, protected_indices)
    with pytest.raises(service.ContractError, match="source identity"):
        service.index_validation_only(
            rejected_spy,
            split=split,
            source_identity_sha256="not-a-sha",
        )
    assert rejected_spy.requests == []


def test_partition_loader_never_requests_held_out_future_array() -> None:
    loader = PartitionLoadSpy(
        np.ones((4, 3)),
        np.full((2, 3), 2.0),
    )
    data = service.load_validation_only(
        loader,
        split=split_contract(
            train=np.arange(4),
            validation=np.arange(4, 6),
            future=np.arange(6, 8),
        ),
        source_identity_sha256=identity("loaded-source"),
    )
    assert loader.requests == ["train", "validation"]
    assert data.n_nodes == 3


def test_validation_only_data_are_defensive_read_only_copies() -> None:
    train = np.arange(12, dtype=float).reshape(4, 3)
    validation = np.arange(6, dtype=float).reshape(2, 3)
    split = split_contract(
        train=np.arange(4),
        validation=np.arange(4, 6),
        future=np.arange(6, 8),
    )
    data = service.ValidationOnlyData(
        train,
        validation,
        split.train_indices,
        split.validation_indices,
        split.identity_sha256,
        identity("defensive-copy-source"),
    )
    train[0, 0] = -999.0
    validation[0, 0] = -999.0
    assert data.train_observations[0, 0] == 0.0
    assert data.validation_observations[0, 0] == 0.0
    with pytest.raises(ValueError):
        data.validation_observations[0, 0] = 5.0


def test_service_metrics_include_r2_tail_and_original_unit_errors() -> None:
    base = np.arange(1.0, 5.0)[:, None]
    node_scale = np.arange(1.0, 11.0)[None, :]
    truth = base * node_scale
    node_error = np.arange(0.1, 1.1, 0.1)[None, :]
    predicted = truth + node_error
    metrics = service.service_metrics(truth, predicted, np.zeros(10))

    ss_res = np.sum((predicted - truth) ** 2, axis=0)
    ss_tot = np.sum(truth**2, axis=0)
    per_node = 1.0 - ss_res / ss_tot
    assert metrics["r2_mean"] == pytest.approx(np.mean(per_node))
    assert metrics["r2_median"] == pytest.approx(np.median(per_node))
    assert metrics["r2_pooled"] == pytest.approx(1.0 - ss_res.sum() / ss_tot.sum())
    assert metrics["negative_r2_fraction"] == pytest.approx(np.mean(per_node < 0.0))
    assert metrics["rmse_original"] == pytest.approx(np.sqrt(np.mean(node_error**2)))
    assert metrics["mae_original"] == pytest.approx(np.mean(np.abs(node_error)))
    assert metrics["worst_decile_rmse_original"] == pytest.approx(1.0)
    assert metrics["worst_decile_mae_original"] == pytest.approx(1.0)


def test_negative_r2_fraction_counts_zero_variance_nodes() -> None:
    truth = np.array([[0.0, 1.0], [0.0, 2.0], [0.0, 3.0]])
    predicted = truth.copy()
    predicted[:, 0] = 1.0
    metrics = service.service_metrics(truth, predicted, np.zeros(2))
    assert metrics["r2_node_count"] == 2
    assert metrics["negative_r2_fraction"] == pytest.approx(0.5)


def test_service_metrics_use_only_observed_original_unit_targets() -> None:
    truth = np.array(
        [
            [1.0, 10.0, np.nan],
            [2.0, np.nan, np.nan],
            [3.0, 30.0, 7.0],
        ]
    )
    predicted = np.array(
        [
            [2.0, 12.0, 1000.0],
            [4.0, -500.0, 1000.0],
            [6.0, 34.0, 8.0],
        ]
    )
    mask = np.isfinite(truth)
    metrics = service.service_metrics(
        truth,
        predicted,
        np.array([0.0, 0.0, 0.0]),
        observation_mask=mask,
    )

    assert metrics["observation_count"] == 3
    assert metrics["target_observation_count"] == 6
    assert metrics["target_observation_fraction"] == pytest.approx(2.0 / 3.0)
    assert metrics["minimum_target_observations_per_node"] == 1
    assert metrics["maximum_target_observations_per_node"] == 3
    assert metrics["r2_node_count"] == 3
    assert metrics["rmse_original"] == pytest.approx(np.sqrt(35.0 / 6.0))
    assert metrics["mae_original"] == pytest.approx(13.0 / 6.0)


def test_validation_service_honours_training_and_validation_masks() -> None:
    train = np.array([[1.0, 10.0, np.nan], [3.0, np.nan, 30.0]])
    train_mask = np.isfinite(train)
    validation = np.array([[5.0, np.nan, 50.0], [np.nan, 20.0, 60.0]])
    validation_mask = np.isfinite(validation)
    split = split_contract(
        train=np.arange(2),
        validation=np.arange(2, 4),
        future=np.arange(4, 6),
    )
    data = service.ValidationOnlyData(
        train,
        validation,
        split.train_indices,
        split.validation_indices,
        split.identity_sha256,
        identity("masked-service-source"),
        train_mask,
        validation_mask,
    )
    prediction = np.array([[6.0, 99.0, 52.0], [99.0, 22.0, 63.0]])
    ranking = np.arange(3)
    point = service.retention_grid(ranking, (1.0 / 3.0,))[0]
    result = service.evaluate_validation_service(
        data,
        prediction,
        ranking=ranking,
        retention_point=point,
    )

    assert result["schema"] == "validation_service_evaluation_v2"
    assert result["all_nodes"]["target_observation_count"] == 4
    assert result["dynamic_unretained_nodes"]["target_observation_count"] == 3
    assert result["all_nodes"]["mae_original"] == pytest.approx(7.0 / 4.0)
    # Node-specific reference means are [2, 10, 30], using only observed
    # training targets; the unobserved NaNs must not enter the R2 denominator.
    assert result["all_nodes"]["r2_pooled"] == pytest.approx(1.0 - 17.0 / 1409.0)
    service.verify_validation_evaluation(result)


def test_evaluation_verifier_rejects_rehashed_impossible_target_counts() -> None:
    split = split_contract(
        train=np.arange(2),
        validation=np.arange(2, 4),
        future=np.arange(4, 6),
    )
    data = service.ValidationOnlyData(
        np.ones((2, 3)),
        np.ones((2, 3)),
        split.train_indices,
        split.validation_indices,
        split.identity_sha256,
        identity("count-integrity-source"),
    )
    ranking = np.arange(3)
    point = service.retention_grid(ranking, (1.0 / 3.0,))[0]
    evaluation = service.evaluate_validation_service(
        data,
        np.ones((2, 3)),
        ranking=ranking,
        retention_point=point,
    )

    # Three all-network nodes cannot each have a minimum of two targets while
    # the aggregate claims only three.  Rehashing the envelope must not turn
    # that semantically impossible record into valid evidence.
    all_nodes = evaluation["all_nodes"]
    all_nodes["target_observation_count"] = 3
    all_nodes["target_observation_fraction"] = 0.5
    all_nodes["minimum_target_observations_per_node"] = 2
    all_nodes["maximum_target_observations_per_node"] = 2
    dynamic = evaluation["dynamic_unretained_nodes"]
    dynamic["target_observation_count"] = 2
    dynamic["target_observation_fraction"] = 0.5
    dynamic["minimum_target_observations_per_node"] = 1
    dynamic["maximum_target_observations_per_node"] = 1
    basis = dict(evaluation)
    basis.pop("evaluation_identity_sha256")
    evaluation["evaluation_identity_sha256"] = service.canonical_sha256(basis)
    with pytest.raises(service.ContractError, match="counts are inconsistent"):
        service.verify_validation_evaluation(evaluation)


def test_observed_targets_and_predictions_must_be_finite() -> None:
    with pytest.raises(service.ContractError, match="non-finite observed target"):
        service.ValidationOnlyData(
            np.array([[np.nan, 1.0]]),
            np.array([[2.0, 3.0]]),
            np.array([0]),
            np.array([1]),
            identity("split"),
            identity("source"),
            np.ones((1, 2), dtype=bool),
            np.ones((1, 2), dtype=bool),
        )
    with pytest.raises(service.ContractError, match="predictions must be finite"):
        service.service_metrics(
            np.array([[1.0]]),
            np.array([[np.nan]]),
            np.array([0.0]),
        )


def test_validation_service_uses_truth_for_retained_nodes_and_returns_no_arrays() -> None:
    train = np.array(
        [
            [0.0, 0.0, 0.0, 0.0, 0.0],
            [1.0, 1.0, 1.0, 1.0, 1.0],
        ]
    )
    validation = np.array(
        [
            [2.0, 3.0, 4.0, 5.0, 6.0],
            [3.0, 4.0, 5.0, 6.0, 7.0],
        ]
    )
    split = split_contract(
        train=np.arange(2),
        validation=np.arange(2, 4),
        future=np.arange(4, 6),
    )
    data = service.ValidationOnlyData(
        train,
        validation,
        split.train_indices,
        split.validation_indices,
        split.identity_sha256,
        identity("service-source"),
    )
    prediction = validation + 1.0
    ranking = np.arange(5)
    point = service.retention_grid(ranking, (0.4,))[0]
    result = service.evaluate_validation_service(
        data,
        prediction,
        ranking=ranking,
        retention_point=point,
        sentinel=service.SentinelInterface((4,)),
    )

    expected_all = prediction.copy()
    expected_all[:, :2] = validation[:, :2]
    expected_metrics = service.service_metrics(validation, expected_all, train.mean(axis=0))
    assert result["partition"] == "validation"
    assert result["split_identity_sha256"] == split.identity_sha256
    assert result["source_identity_sha256"] == identity("service-source")
    assert result["all_nodes"] == expected_metrics
    assert result["sentinel_nodes"]["status"] == "configured"
    assert result["sentinel_nodes"]["node_count"] == 1
    assert not any(isinstance(value, np.ndarray) for value in result.values())
    assert all(not key.casefold().startswith("test_") for key in collect_keys(result))
    service.verify_validation_evaluation(result)
    frozen_point = service.validation_curve_point_from_evaluation(result)
    original_r2 = frozen_point.metrics["r2_pooled"]
    result["all_nodes"]["r2_pooled"] = -1_000.0
    assert frozen_point.metrics["r2_pooled"] == original_r2
    with pytest.raises(TypeError):
        frozen_point.metrics["r2_pooled"] = -1_000.0  # type: ignore[index]
    with pytest.raises(service.ContractError, match="identity mismatch"):
        service.verify_validation_evaluation(result)

    forged_point = service.RetentionPoint(point.q, point.k, "0" * 64)
    with pytest.raises(service.ContractError, match="frozen ranking prefix"):
        service.evaluate_validation_service(
            data,
            prediction,
            ranking=ranking,
            retention_point=forged_point,
        )


def test_threshold_crossing_uses_raw_validation_points_and_all_requirements() -> None:
    ranking = np.arange(10)
    grid = service.retention_grid(ranking, (0.2, 0.5, 0.7))
    points = [
        curve_point(
            grid[0],
            metric_vector(r2_pooled=0.89, rmse_original=1.5),
        ),
        curve_point(
            grid[1],
            metric_vector(r2_pooled=0.91, rmse_original=1.9),
        ),
        curve_point(
            grid[2],
            metric_vector(r2_pooled=0.95, rmse_original=2.1),
        ),
    ]
    mutable_metrics = metric_vector(r2_pooled=0.33)
    immutable_point = curve_point(grid[0], mutable_metrics, evaluation_label="immutable")
    mutable_metrics["r2_pooled"] = -999.0
    assert immutable_point.metrics["r2_pooled"] == pytest.approx(0.33)
    with pytest.raises(TypeError):
        immutable_point.metrics["r2_pooled"] = -999.0  # type: ignore[index]
    requirements = (
        service.MetricRequirement("r2_pooled", "at_least", 0.90),
        service.MetricRequirement("rmse_original", "at_most", 2.0),
    )
    crossing = service.validation_threshold_crossing(
        points[::-1],
        requirements,
        ranking=ranking,
        split_identity_sha256=split_contract().identity_sha256,
        source_identity_sha256=identity("curve-source"),
        q_values=(0.2, 0.5, 0.7),
    )
    assert crossing == {
        "status": "crossed",
        "selection_partition": "validation",
        "ranking_sha256": service.index_sha256(ranking, domain="complete_ranking_v2"),
        "split_identity_sha256": split_contract().identity_sha256,
        "source_identity_sha256": identity("curve-source"),
        "q": 0.5,
        "k": 5,
        "prefix_sha256": grid[1].prefix_sha256,
        "evaluation_identity_sha256": points[1].evaluation_identity_sha256,
        "curve_point_identity_sha256": points[1].curve_point_identity_sha256,
    }
    assert (
        service.validation_threshold_crossing(
            points,
            (),
            ranking=ranking,
            split_identity_sha256=split_contract().identity_sha256,
            source_identity_sha256=identity("curve-source"),
            q_values=(0.2, 0.5, 0.7),
        )["status"]
        == "unconfigured"
    )

    mixed_prefix = list(points)
    mixed_prefix[1] = curve_point(
        service.RetentionPoint(grid[1].q, grid[1].k, "0" * 64),
    )
    with pytest.raises(service.ContractError, match="prefix identity"):
        service.validation_threshold_crossing(
            mixed_prefix,
            requirements,
            ranking=ranking,
            split_identity_sha256=split_contract().identity_sha256,
            source_identity_sha256=identity("curve-source"),
            q_values=(0.2, 0.5, 0.7),
        )
    with pytest.raises(service.ContractError, match="complete frozen validation grid"):
        service.validation_threshold_crossing(
            points[:-1],
            requirements,
            ranking=ranking,
            split_identity_sha256=split_contract().identity_sha256,
            source_identity_sha256=identity("curve-source"),
            q_values=(0.2, 0.5, 0.7),
        )
    with pytest.raises(service.ContractError, match="duplicate validation curve point"):
        service.validation_threshold_crossing(
            [points[0], points[0], points[2]],
            requirements,
            ranking=ranking,
            split_identity_sha256=split_contract().identity_sha256,
            source_identity_sha256=identity("curve-source"),
            q_values=(0.2, 0.5, 0.7),
        )

    wrong_split = list(points)
    wrong_split[1] = curve_point(
        grid[1],
        metric_vector(r2_pooled=0.91, rmse_original=1.9),
        split_identity=identity("different-split"),
    )
    with pytest.raises(service.ContractError, match="split identity"):
        service.validation_threshold_crossing(
            wrong_split,
            requirements,
            ranking=ranking,
            split_identity_sha256=split_contract().identity_sha256,
            source_identity_sha256=identity("curve-source"),
            q_values=(0.2, 0.5, 0.7),
        )


def test_manifest_lists_nested_grid_decoders_and_distinct_artifact_identities() -> None:
    manifest = simple_manifest()
    assert manifest["schema"] == service.CONTRACT
    assert manifest["phase"] == "validation_only"
    assert manifest["placement"]["ranking_length"] == 100
    assert manifest["placement"]["all_budgets_use_ranking_prefix"] is True
    assert [point["q"] for point in manifest["retention_grid"]] == list(service.DEFAULT_Q_GRID)
    assert {item["decoder_id"] for item in manifest["decoder_contracts"]} == set(
        service.DECODER_CONTRACTS
    )
    assert manifest["service_interfaces"]["sentinel_nodes"]["status"] == "unconfigured"
    assert manifest["service_interfaces"]["event_detection"]["status"] == "unconfigured"
    assert manifest["threshold_selection"]["selection_partition"] == "validation"
    assert manifest["execution_scope"]["decoder_training_started"] is False
    assert len(manifest["runs"]) == 3 * 2 * len(service.DEFAULT_Q_GRID)
    assert len({run["checkpoint_identity_sha256"] for run in manifest["runs"]}) == len(
        manifest["runs"]
    )
    assert len({run["output_identity_sha256"] for run in manifest["runs"]}) == len(manifest["runs"])

    prefixes_by_budget: dict[tuple[float, int], set[str]] = {}
    for run in manifest["runs"]:
        prefixes_by_budget.setdefault((run["q"], run["k"]), set()).add(run["prefix_sha256"])
    assert all(len(values) == 1 for values in prefixes_by_budget.values())
    service.verify_manifest_identity(manifest)


def test_safe_pems_l1_two_placement_manifests_have_exactly_48_runs() -> None:
    n_nodes = 2291
    nodes = np.arange(n_nodes, dtype=np.int64)
    neighbors = (nodes + 1) % n_nodes
    physical_graph = sp.csr_matrix(
        (
            np.ones(2 * n_nodes, dtype=np.uint8),
            (
                np.concatenate((nodes, neighbors)),
                np.concatenate((neighbors, nodes)),
            ),
        ),
        shape=(n_nodes, n_nodes),
    )
    common = {
        "scale_id": "pems_d4_all_mainline_L1",
        "split": split_contract(),
        "source_identity_sha256": identity("pems-L1-validation-visible-source"),
        "model_seeds": (0,),
        "train_graph_identity_sha256": identity("pems-L1-train-graph"),
        "train_spectral_feature_identity_sha256": identity("pems-L1-spectral-features"),
    }
    random_ranking = service.build_complete_ranking(
        n_nodes,
        method="random",
        ranking_seed=73,
    )
    random_manifest = service.build_validation_manifest(
        **common,
        ranking=random_ranking,
        placement_method="random",
        ranking_seed=73,
    )
    physical_ranking = service.build_complete_ranking(
        n_nodes,
        method="physical_degree",
        physical_graph=physical_graph,
    )
    physical_manifest = service.build_validation_manifest(
        **common,
        ranking=physical_ranking,
        placement_method="physical_degree",
        ranking_seed=None,
        physical_graph=physical_graph,
    )

    manifests = (random_manifest, physical_manifest)
    assert [len(manifest["runs"]) for manifest in manifests] == [24, 24]
    assert sum(len(manifest["runs"]) for manifest in manifests) == 48
    assert all(manifest["model_seeds"] == [0] for manifest in manifests)
    assert all(
        [point["k"] for point in manifest["retention_grid"]]
        == [46, 115, 229, 344, 458, 687, 1146, 1604]
        for manifest in manifests
    )
    for manifest in manifests:
        service.verify_manifest_identity(manifest)


def test_required_asset_identities_prevent_cross_revision_run_collisions() -> None:
    first = simple_manifest()
    changed_source = simple_manifest(source_identity=identity("changed-source"))
    changed_graph = simple_manifest(graph_identity=identity("changed-graph"))
    changed_spectral = simple_manifest(spectral_identity=identity("changed-spectral"))
    first_ids = [run["checkpoint_identity_sha256"] for run in first["runs"]]
    assert first_ids != [run["checkpoint_identity_sha256"] for run in changed_source["runs"]]
    assert first_ids != [run["checkpoint_identity_sha256"] for run in changed_graph["runs"]]
    assert first_ids != [run["checkpoint_identity_sha256"] for run in changed_spectral["runs"]]

    ranking = service.build_complete_ranking(10, method="random", ranking_seed=3)
    common = {
        "scale_id": "pilot",
        "ranking": ranking,
        "placement_method": "random",
        "ranking_seed": 3,
        "split": split_contract(),
        "model_seeds": (0,),
    }
    with pytest.raises(service.ContractError, match="source identity"):
        service.build_validation_manifest(
            **common,
            source_identity_sha256=None,  # type: ignore[arg-type]
            train_graph_identity_sha256=identity("graph"),
            train_spectral_feature_identity_sha256=identity("spectral"),
        )
    with pytest.raises(service.ContractError, match="training graph identity"):
        service.build_validation_manifest(
            **common,
            source_identity_sha256=identity("source"),
            train_spectral_feature_identity_sha256=identity("spectral"),
        )
    with pytest.raises(service.ContractError, match="spectral-feature identity"):
        service.build_validation_manifest(
            **common,
            source_identity_sha256=identity("source"),
            train_graph_identity_sha256=identity("graph"),
        )


def test_manifest_schema_contains_no_future_partition_fields_at_any_depth() -> None:
    manifest = simple_manifest()
    keys = collect_keys(manifest)
    assert all(key.casefold() != "test" for key in keys)
    assert all(not key.casefold().startswith("test_") for key in keys)
    service.assert_validation_only_schema(manifest)
    for forbidden_key in (
        "test_observations",
        "future_target_flow",
        "held_out_future_observation_mask",
        "holdout_signal_values",
    ):
        with pytest.raises(service.ContractError, match="forbidden future-partition field"):
            service.assert_validation_only_schema({"nested": {forbidden_key: [1.0]}})
    service.assert_validation_only_schema(
        {"split": {"sealed_holdout_index_sha256": identity("sealed-index")}}
    )


def test_manifest_can_bind_materialized_validation_data_without_future_access() -> None:
    values = np.arange(80 * 6, dtype=float).reshape(80, 6)
    train_indices = np.arange(40)
    validation_indices = np.arange(40, 60)
    future_indices = np.arange(60, 80)
    split = split_contract(
        train=train_indices,
        validation=validation_indices,
        future=future_indices,
    )
    spy = ObservationIndexSpy(values, future_indices)
    data = service.index_validation_only(
        spy,
        split=split,
        source_identity_sha256=identity("source"),
    )
    ranking = service.build_complete_ranking(6, method="random", ranking_seed=4)
    manifest = service.build_validation_manifest(
        scale_id="pilot",
        ranking=ranking,
        placement_method="random",
        ranking_seed=4,
        split=split,
        source_identity_sha256=identity("source"),
        model_seeds=(0,),
        validation_data=data,
        train_graph_identity_sha256=identity("graph"),
        train_spectral_feature_identity_sha256=identity("spectral"),
    )
    assert spy.requests[0].tolist() == train_indices.tolist()
    assert spy.requests[1].tolist() == validation_indices.tolist()
    assert len(spy.requests) == 2
    assert "train_observation_sha256" in manifest["split"]
    assert "validation_observation_sha256" in manifest["split"]

    bad_identity = deepcopy(manifest)
    bad_identity["split"]["train_observation_sha256"] = "not-a-digest"
    rehash_manifest_after_test_mutation(bad_identity)
    with pytest.raises(service.ContractError, match="materialized validation data identity"):
        service.verify_manifest_identity(bad_identity)

    impossible_counts = deepcopy(manifest)
    impossible_counts["split"]["train_count"] = split.source_row_count
    rehash_manifest_after_test_mutation(impossible_counts)
    with pytest.raises(service.ContractError, match="partition counts"):
        service.verify_manifest_identity(impossible_counts)


def test_configured_sentinels_must_stay_outside_every_coarse_prefix() -> None:
    graph = np.zeros((100, 100), dtype=float)
    for node in range(100):
        neighbor = (node + 1) % 100
        graph[node, neighbor] = graph[neighbor, node] = 1.0
    ranking = service.build_complete_ranking(
        100,
        method="physical_degree",
        physical_graph=graph,
        reserved_nodes=(4, 7),
    )
    manifest = service.build_validation_manifest(
        scale_id="pilot",
        ranking=ranking,
        placement_method="physical_degree",
        ranking_seed=None,
        split=split_contract(),
        source_identity_sha256=identity("source"),
        physical_graph=graph,
        model_seeds=(0,),
        sentinel=service.SentinelInterface((4, 7)),
        train_graph_identity_sha256=identity("graph"),
        train_spectral_feature_identity_sha256=identity("spectral"),
    )
    assert manifest["service_interfaces"]["sentinel_nodes"]["status"] == "configured"
    assert manifest["service_interfaces"]["sentinel_nodes"]["node_indices"] == [4, 7]
    assert manifest["placement"]["physical_degrees"] == [2] * 100
    service.verify_manifest_identity(manifest)

    unsafe_ranking = np.arange(100)
    with pytest.raises(service.ContractError, match="declared placement rule"):
        service.build_validation_manifest(
            scale_id="pilot",
            ranking=unsafe_ranking,
            placement_method="physical_degree",
            ranking_seed=None,
            split=split_contract(),
            source_identity_sha256=identity("source"),
            physical_graph=graph,
            model_seeds=(0,),
            sentinel=service.SentinelInterface((4, 7)),
            train_graph_identity_sha256=identity("graph"),
            train_spectral_feature_identity_sha256=identity("spectral"),
        )


def test_o_excl_writer_never_overwrites_an_existing_manifest() -> None:
    manifest = simple_manifest()
    path = Path(__file__).parent / f".retention_manifest_probe_{os.getpid()}.json"
    try:
        returned_sha = service.write_validation_manifest(path, manifest)
        original = path.read_bytes()
        assert returned_sha == hashlib.sha256(original).hexdigest()
        assert (
            json.loads(original)["manifest_identity_sha256"] == manifest["manifest_identity_sha256"]
        )

        with pytest.raises(FileExistsError):
            service.write_validation_manifest(path, manifest)
        assert path.read_bytes() == original
    finally:
        path.unlink(missing_ok=True)


def test_o_excl_byte_writer_checks_content_identity_before_creation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delattr(hashlib, "file_digest", raising=False)
    path = Path(__file__).parent / f".retention_bytes_probe_{os.getpid()}.bin"
    try:
        with pytest.raises(service.ContractError, match="differs from its expected identity"):
            service.write_o_excl_bytes(path, b"checkpoint", expected_sha256="0" * 64)
        assert not path.exists()
        expected = hashlib.sha256(b"checkpoint").hexdigest()
        assert (
            service.write_o_excl_bytes(
                path,
                b"checkpoint",
                expected_sha256=expected,
            )
            == expected
        )
        with pytest.raises(FileExistsError):
            service.write_o_excl_bytes(path, b"replacement")
        assert path.read_bytes() == b"checkpoint"
    finally:
        path.unlink(missing_ok=True)


def test_manifest_identity_detects_mutation() -> None:
    manifest = simple_manifest()
    manifest["runs"][0]["model_seed"] = 999
    with pytest.raises(service.ContractError, match="identity mismatch"):
        service.verify_manifest_identity(manifest)

    # Rehashing only the outer envelope must not hide an invalid run identity.
    basis = dict(manifest)
    basis.pop("manifest_identity_sha256")
    manifest["manifest_identity_sha256"] = service.canonical_sha256(basis)
    with pytest.raises(service.ContractError, match="run identities"):
        service.verify_manifest_identity(manifest)


@pytest.mark.parametrize(
    ("train_indices", "validation_indices", "message"),
    [
        (np.array([0, 1, 1]), np.array([2, 3]), "duplicate"),
        (np.array([0, 1]), np.array([1, 2]), "overlap"),
        (np.array([-1, 0]), np.array([1, 2]), "non-negative"),
    ],
)
def test_partition_contract_rejects_invalid_indices(
    train_indices: np.ndarray,
    validation_indices: np.ndarray,
    message: str,
) -> None:
    with pytest.raises(service.ContractError, match=message):
        service.validate_partition_indices(train_indices, validation_indices)


def test_frozen_split_rejects_overlap_or_unassigned_source_rows() -> None:
    with pytest.raises(service.ContractError, match="partitions overlap"):
        service.ValidationSplitContract(
            source_row_count=6,
            policy_id="policy",
            policy_sha256=identity("policy"),
            train_indices=np.array([0, 1]),
            validation_indices=np.array([2, 3]),
            future_holdout_indices=np.array([3, 4, 5]),
        )
    with pytest.raises(service.ContractError, match="assign every source row"):
        service.ValidationSplitContract(
            source_row_count=7,
            policy_id="policy",
            policy_sha256=identity("policy"),
            train_indices=np.array([0, 1]),
            validation_indices=np.array([2, 3]),
            future_holdout_indices=np.array([4, 5]),
        )
