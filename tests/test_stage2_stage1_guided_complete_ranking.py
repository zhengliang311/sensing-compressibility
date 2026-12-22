from __future__ import annotations

import hashlib
import inspect
import json
import sys
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

from scripts.revision import stage2_retention_service_validation as service_contract
from scripts.revision import stage2_stage1_guided_complete_ranking as ranking_core


def digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


def orthonormal_basis(n_nodes: int = 20, k_op: int = 5, *, seed: int = 17) -> np.ndarray:
    generator = np.random.default_rng(seed)
    basis, _ = np.linalg.qr(generator.normal(size=(n_nodes, k_op)), mode="reduced")
    return basis


def identities(
    basis: np.ndarray,
    *,
    label: str = "base",
) -> ranking_core.TrainingBasisIdentities:
    return ranking_core.TrainingBasisIdentities(
        scale_id="synthetic_scale",
        basis_content_sha256=ranking_core.basis_content_sha256(basis),
        training_partition_sha256=digest(f"{label}-training-partition"),
        node_order_sha256=digest(f"{label}-node-order"),
        graph_sha256=digest(f"{label}-graph"),
        actionable_bandwidth_sha256=digest(f"{label}-bandwidth"),
    )


def collect_keys(value: object) -> list[str]:
    if isinstance(value, dict):
        keys: list[str] = []
        for key, nested in value.items():
            keys.append(str(key))
            keys.extend(collect_keys(nested))
        return keys
    if isinstance(value, list):
        keys = []
        for nested in value:
            keys.extend(collect_keys(nested))
        return keys
    return []


def test_primary_rule_returns_one_complete_nested_ranking() -> None:
    basis = orthonormal_basis()
    result = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=identities(basis),
    )

    assert np.array_equal(np.sort(result.ranking), np.arange(len(basis)))
    assert result.ranking.flags.writeable is False
    assert result.manifest["schema"] == ranking_core.SCHEMA
    assert result.manifest["basis"]["K_op"] == basis.shape[1]
    assert result.manifest["ranking"]["complete_permutation"] is True
    assert result.manifest["computation"]["observation_arrays_accessed"] is False
    assert result.manifest["computation"]["decoder_training_started"] is False
    assert result.manifest["placement_rule"]["factorial_variants_not_in_primary_rule"] == [
        "geographic_coverage",
        "distributional_fairness",
        "failure_risk",
    ]
    ranking_core.verify_complete_ranking_result(result, low_frequency_basis=basis)


def test_basis_rotation_and_sign_changes_leave_ranking_unchanged() -> None:
    basis = orthonormal_basis(n_nodes=31, k_op=6, seed=91)
    generator = np.random.default_rng(1234)
    rotation, _ = np.linalg.qr(generator.normal(size=(6, 6)))
    rotated = basis @ rotation
    signed = basis * np.array([-1.0, 1.0, -1.0, 1.0, -1.0, 1.0])

    base_result = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=identities(basis, label="shared"),
        mandatory_nodes=(5, 2),
        reserved_nodes=(30, 29),
    )
    rotated_result = ranking_core.build_stage1_guided_complete_ranking(
        rotated,
        identities=identities(rotated, label="shared"),
        mandatory_nodes=(5, 2),
        reserved_nodes=(30, 29),
    )
    signed_result = ranking_core.build_stage1_guided_complete_ranking(
        signed,
        identities=identities(signed, label="shared"),
        mandatory_nodes=(5, 2),
        reserved_nodes=(30, 29),
    )

    assert np.array_equal(base_result.ranking, rotated_result.ranking)
    assert np.array_equal(base_result.ranking, signed_result.ranking)
    assert (
        base_result.manifest["identities"]["basis_content_sha256"]
        != rotated_result.manifest["identities"]["basis_content_sha256"]
    )


def test_every_prefix_at_or_above_k_op_is_identifiable() -> None:
    basis = orthonormal_basis(n_nodes=28, k_op=7, seed=4)
    result = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=identities(basis),
    )

    for k in range(1, len(basis) + 1):
        rank = np.linalg.matrix_rank(basis[result.ranking[:k], :], tol=1.0e-11)
        assert rank == min(k, basis.shape[1])
    assert result.manifest["coverage"]["full_column_rank_at_K_op"] is True
    assert result.manifest["coverage"]["minimum_singular_value_at_K_op"] > 0.0


def test_mandatory_prefix_and_reserved_suffix_are_canonical() -> None:
    basis = orthonormal_basis(n_nodes=24, k_op=5, seed=44)
    result = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=identities(basis),
        mandatory_nodes=(8, 2),
        reserved_nodes=(19, 7, 23),
    )

    assert result.ranking[:2].tolist() == [2, 8]
    assert set(result.ranking[-3:].tolist()) == {7, 19, 23}
    assert not set(result.ranking[:-3].tolist()).intersection({7, 19, 23})
    assert result.manifest["node_policy"] == {
        "mandatory_nodes": [2, 8],
        "reserved_nodes": [7, 19, 23],
        "deployable_count": 21,
    }
    ranking_core.verify_complete_ranking_result(result, low_frequency_basis=basis)


def test_oversampling_tail_matches_frozen_d_optimal_marginal_gain() -> None:
    basis = orthonormal_basis(n_nodes=19, k_op=4, seed=65)
    reserved = np.array([16, 18])
    result = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=identities(basis),
        reserved_nodes=reserved,
    )
    seed = result.ranking[: basis.shape[1]]
    information = basis[seed].T @ basis[seed]
    scores = np.log1p(np.einsum("ni,ij,nj->n", basis, np.linalg.inv(information), basis))

    available = np.setdiff1d(np.arange(len(basis)), np.concatenate((seed, reserved)))
    expected_deployable = available[np.lexsort((available, -scores[available]))]
    expected_reserved = reserved[np.lexsort((reserved, -scores[reserved]))]
    assert np.array_equal(
        result.ranking[basis.shape[1] : -len(reserved)],
        expected_deployable,
    )
    assert np.array_equal(result.ranking[-len(reserved) :], expected_reserved)


def test_machine_ties_use_ascending_node_index() -> None:
    basis = np.full((4, 1), 0.5, dtype=np.float64)
    result = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=identities(basis),
        reserved_nodes=(2,),
    )
    assert result.ranking.tolist() == [0, 1, 3, 2]


def test_prefix_identities_are_order_sensitive_and_service_compatible() -> None:
    basis = orthonormal_basis(n_nodes=12, k_op=3, seed=8)
    result = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=identities(basis),
    )
    prefix_identities = [
        ranking_core.ordered_prefix_sha256(result.ranking, k)
        for k in range(1, len(result.ranking) + 1)
    ]
    assert len(set(prefix_identities)) == len(prefix_identities)
    assert result.manifest["ranking"]["K_op_prefix_sha256"] == prefix_identities[basis.shape[1] - 1]
    for k in (1, basis.shape[1], len(result.ranking)):
        assert ranking_core.ordered_prefix_sha256(
            result.ranking, k
        ) == service_contract.index_sha256(
            result.ranking[:k],
            domain="ordered_ranking_prefix_v2",
        )

    swapped = result.ranking.copy()
    swapped[0], swapped[1] = swapped[1], swapped[0]
    assert ranking_core.ordered_prefix_sha256(swapped, 2) != prefix_identities[1]


def test_basis_and_manifest_tampering_are_rejected() -> None:
    basis = orthonormal_basis(n_nodes=17, k_op=4, seed=12)
    with pytest.raises(ranking_core.RankingContractError, match="basis identity mismatch"):
        ranking_core.build_stage1_guided_complete_ranking(
            basis,
            identities=ranking_core.TrainingBasisIdentities(
                scale_id="synthetic_scale",
                basis_content_sha256="0" * 64,
                training_partition_sha256=digest("train"),
                node_order_sha256=digest("nodes"),
                graph_sha256=digest("graph"),
                actionable_bandwidth_sha256=digest("bandwidth"),
            ),
        )

    result = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=identities(basis),
    )
    changed_manifest = deepcopy(result.manifest)
    changed_manifest["basis"]["K_op"] = 3
    with pytest.raises(ranking_core.RankingContractError, match="manifest identity mismatch"):
        ranking_core.verify_complete_ranking_result(
            ranking_core.CompleteRankingResult(result.ranking, changed_manifest),
            low_frequency_basis=basis,
        )

    forged_ranking = result.ranking.copy()
    forged_ranking[-1], forged_ranking[-2] = forged_ranking[-2], forged_ranking[-1]
    forged_manifest = deepcopy(result.manifest)
    forged_manifest["ranking"]["ranking_sha256"] = ranking_core.ranking_sha256(forged_ranking)
    forged_manifest["ranking"]["deployable_prefix_sha256"] = ranking_core.ordered_prefix_sha256(
        forged_ranking, len(forged_ranking)
    )
    identity_basis = dict(forged_manifest)
    identity_basis.pop("manifest_identity_sha256")
    forged_manifest["manifest_identity_sha256"] = ranking_core.canonical_sha256(identity_basis)
    with pytest.raises(ranking_core.RankingContractError, match="declared primary rule"):
        ranking_core.verify_complete_ranking_result(
            ranking_core.CompleteRankingResult(forged_ranking, forged_manifest),
            low_frequency_basis=basis,
        )

    forged_description = deepcopy(result.manifest)
    forged_description["placement_rule"]["oversampling_reference"] = "changed"
    identity_basis = dict(forged_description)
    identity_basis.pop("manifest_identity_sha256")
    forged_description["manifest_identity_sha256"] = ranking_core.canonical_sha256(identity_basis)
    with pytest.raises(ranking_core.RankingContractError, match="manifest differs"):
        ranking_core.verify_complete_ranking_result(
            ranking_core.CompleteRankingResult(result.ranking, forged_description),
            low_frequency_basis=basis,
        )

    missing_identity = deepcopy(result.manifest)
    missing_identity["identities"].pop("node_order_sha256")
    identity_basis = dict(missing_identity)
    identity_basis.pop("manifest_identity_sha256")
    missing_identity["manifest_identity_sha256"] = ranking_core.canonical_sha256(identity_basis)
    with pytest.raises(ranking_core.RankingContractError, match="identity record is invalid"):
        ranking_core.verify_complete_ranking_result(
            ranking_core.CompleteRankingResult(result.ranking, missing_identity),
            low_frequency_basis=basis,
        )
    with pytest.raises(ranking_core.RankingContractError, match="requires the training"):
        ranking_core.verify_complete_ranking_result(result)


def test_protected_partition_fields_have_no_input_path() -> None:
    basis = orthonormal_basis()
    result = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=identities(basis),
    )
    forbidden = ranking_core.FORBIDDEN_INPUT_KEY_TOKENS
    assert all(
        not any(token in key.casefold() for token in forbidden)
        for key in collect_keys(result.manifest)
    )
    assert all(
        not any(token in name.casefold() for token in forbidden)
        for name in inspect.signature(ranking_core.build_stage1_guided_complete_ranking).parameters
    )
    for field in (
        "future_observations",
        "validation_signal",
        "test_targets",
        "holdout_features",
    ):
        with pytest.raises(ranking_core.RankingContractError, match="protected partition"):
            ranking_core.assert_no_protected_partition_fields({field: [1.0]})


def test_invalid_basis_and_node_policies_fail_closed() -> None:
    basis = orthonormal_basis(n_nodes=8, k_op=3, seed=10)
    bad_basis = basis.copy()
    bad_basis[:, 0] *= 2.0
    with pytest.raises(ranking_core.RankingContractError, match="not orthonormal"):
        ranking_core.build_stage1_guided_complete_ranking(
            bad_basis,
            identities=identities(bad_basis),
        )

    nonfinite = basis.copy()
    nonfinite[0, 0] = np.nan
    with pytest.raises(ranking_core.RankingContractError, match="finite"):
        ranking_core.basis_content_sha256(nonfinite)

    with pytest.raises(ranking_core.RankingContractError, match="duplicates"):
        ranking_core.build_stage1_guided_complete_ranking(
            basis,
            identities=identities(basis),
            mandatory_nodes=(1, 1),
        )
    with pytest.raises(ranking_core.RankingContractError, match="disjoint"):
        ranking_core.build_stage1_guided_complete_ranking(
            basis,
            identities=identities(basis),
            mandatory_nodes=(1,),
            reserved_nodes=(1,),
        )
    with pytest.raises(ranking_core.RankingContractError, match="cannot exceed K_op"):
        ranking_core.build_stage1_guided_complete_ranking(
            basis,
            identities=identities(basis),
            mandatory_nodes=(0, 1, 2, 3),
        )
    with pytest.raises(ranking_core.RankingContractError, match="cannot span"):
        ranking_core.build_stage1_guided_complete_ranking(
            basis,
            identities=identities(basis),
            reserved_nodes=(0, 1, 2, 3, 4, 5),
        )

    zero_row_basis = np.vstack((np.zeros((1, 3)), np.eye(3)))
    with pytest.raises(ranking_core.RankingContractError, match="mandatory node set"):
        ranking_core.build_stage1_guided_complete_ranking(
            zero_row_basis,
            identities=identities(zero_row_basis),
            mandatory_nodes=(0,),
        )


def service_split() -> service_contract.ValidationSplitContract:
    return service_contract.ValidationSplitContract(
        source_row_count=12,
        policy_id="synthetic_three_way",
        policy_sha256=digest("split-policy"),
        train_indices=np.arange(6),
        validation_indices=np.arange(6, 9),
        future_holdout_indices=np.arange(9, 12),
    )


def guided_identities_for_service(
    basis: np.ndarray,
    split: service_contract.ValidationSplitContract,
    *,
    graph_identity: str,
) -> ranking_core.TrainingBasisIdentities:
    return ranking_core.TrainingBasisIdentities(
        scale_id="synthetic_scale",
        basis_content_sha256=ranking_core.basis_content_sha256(basis),
        training_partition_sha256=service_contract.index_sha256(
            split.train_indices,
            domain="training_indices_v2",
        ),
        node_order_sha256=digest("service-node-order"),
        graph_sha256=graph_identity,
        actionable_bandwidth_sha256=digest("service-bandwidth"),
    )


def validation_data(
    values: np.ndarray,
    split: service_contract.ValidationSplitContract,
    *,
    source_identity: str,
) -> service_contract.ValidationOnlyData:
    return service_contract.ValidationOnlyData(
        train_observations=values[split.train_indices],
        validation_observations=values[split.validation_indices],
        train_indices=split.train_indices,
        validation_indices=split.validation_indices,
        split_identity_sha256=split.identity_sha256,
        source_identity_sha256=source_identity,
    )


def test_formal_dual_grid_records_union_sources_and_unavailable_requests() -> None:
    ranking = np.arange(20, dtype=np.int64)
    points, requests = service_contract.formal_dual_retention_grid(
        ranking,
        K_op=4,
        deployable_capacity=18,
    )

    assert [point.k for point in points] == [1, 2, 3, 4, 5, 6, 8, 10, 12, 14, 16]
    assert len(requests) == 16
    assert requests[0] == {
        "request_id": "retention_fraction_q:0.02",
        "source_grid": "retention_fraction_q",
        "requested_value": 0.02,
        "unrounded_budget": 0.4,
        "rounded_budget": 0,
        "rounding_policy": service_contract.BUDGET_ROUNDING_POLICY,
        "status": "unavailable",
        "unavailable_reason": "rounded_budget_below_one_sensor",
        "union_k": None,
    }
    point_two = next(point for point in points if point.k == 2)
    assert [source["source_grid"] for source in point_two.sources] == [
        "retention_fraction_q",
        "sensor_count_over_K_op",
    ]
    assert point_two.realized_q == pytest.approx(0.10)
    assert point_two.realized_n_s_over_k_op == pytest.approx(0.50)
    assert max(point.k for point in points) <= 18


def test_formal_dual_grid_small_network_deduplicates_without_clamping() -> None:
    points, requests = service_contract.formal_dual_retention_grid(
        np.arange(4, dtype=np.int64),
        K_op=1,
        deployable_capacity=3,
    )
    assert [point.k for point in points] == [1, 2, 3]
    assert sum(request["status"] == "unavailable" for request in requests) == 4
    assert any(
        request["rounded_budget"] == 4
        and request["unavailable_reason"] == "rounded_budget_exceeds_deployable_capacity"
        for request in requests
    )
    assert len(next(point for point in points if point.k == 1).sources) > 1


def test_formal_dual_grid_never_enters_reserved_suffix() -> None:
    points, requests = service_contract.formal_dual_retention_grid(
        np.arange(20, dtype=np.int64),
        K_op=5,
        deployable_capacity=17,
    )
    assert max(point.k for point in points) == 15
    ratio_four = next(
        request for request in requests if request["request_id"] == "sensor_count_over_K_op:4"
    )
    assert ratio_four["rounded_budget"] == 20
    assert ratio_four["status"] == "unavailable"
    assert ratio_four["union_k"] is None


def test_formal_dual_grid_randomized_integer_union_matches_exact_half_up() -> None:
    generator = np.random.default_rng(20260911)
    for _case in range(300):
        n_nodes = int(generator.integers(2, 101))
        K_op = int(generator.integers(1, n_nodes + 1))
        deployable_capacity = int(generator.integers(K_op, n_nodes + 1))
        ranking = generator.permutation(n_nodes)
        points, requests = service_contract.formal_dual_retention_grid(
            ranking,
            K_op=K_op,
            deployable_capacity=deployable_capacity,
        )

        exact_requests = [
            ("retention_fraction_q", value, Fraction(str(value)) * n_nodes)
            for value in service_contract.DEFAULT_Q_GRID
        ] + [
            ("sensor_count_over_K_op", value, Fraction(str(value)) * K_op)
            for value in service_contract.DEFAULT_K_RATIO_GRID
        ]
        available: dict[int, list[str]] = {}
        for record, (family, value, unrounded) in zip(
            requests,
            exact_requests,
            strict=True,
        ):
            rounded = (2 * unrounded.numerator + unrounded.denominator) // (
                2 * unrounded.denominator
            )
            if rounded < 1:
                status, reason = "unavailable", "rounded_budget_below_one_sensor"
            elif rounded > deployable_capacity:
                status, reason = "unavailable", "rounded_budget_exceeds_deployable_capacity"
            elif rounded == n_nodes:
                status, reason = "unavailable", "rounded_budget_leaves_no_reconstruction_targets"
            else:
                status, reason = "available", None
                available.setdefault(rounded, []).append(record["request_id"])
            assert record["source_grid"] == family
            assert record["requested_value"] == value
            assert record["rounded_budget"] == rounded
            assert record["status"] == status
            assert record["unavailable_reason"] == reason
            assert record["union_k"] == (rounded if status == "available" else None)

        assert [point.k for point in points] == sorted(available)
        for point in points:
            assert point.k <= deployable_capacity
            assert point.k < n_nodes
            assert point.realized_q == point.k / n_nodes
            assert point.realized_n_s_over_k_op == point.k / K_op
            assert [source["request_id"] for source in point.sources] == available[point.k]
            assert point.prefix_sha256 == service_contract.index_sha256(
                ranking[: point.k],
                domain="ordered_ranking_prefix_v2",
            )


def formal_guidance_kwargs(
    basis: np.ndarray,
    split: service_contract.ValidationSplitContract,
    guided: ranking_core.CompleteRankingResult,
    graph_identity: str,
) -> dict[str, object]:
    return {
        "stage1_guided_result": guided,
        "stage1_guided_basis": basis,
        "expected_node_order_sha256": digest("service-node-order"),
        "expected_actionable_bandwidth_sha256": digest("service-bandwidth"),
        "budget_design": service_contract.FORMAL_BUDGET_DESIGN,
        "split": split,
        "train_graph_identity_sha256": graph_identity,
    }


def rehash_formal_service_manifest(manifest: dict[str, object]) -> None:
    plan = dict(manifest)
    plan.pop("manifest_identity_sha256", None)
    plan.pop("plan_identity_sha256", None)
    plan.pop("runs", None)
    plan_identity = service_contract.canonical_sha256(plan)
    manifest["plan_identity_sha256"] = plan_identity
    grid = tuple(
        service_contract.FormalRetentionPoint(
            k=record["k"],
            realized_q=record["realized_q"],
            realized_n_s_over_k_op=record["realized_n_s_over_K_op"],
            prefix_sha256=record["prefix_sha256"],
            sources=tuple(record["sources"]),
        )
        for record in manifest["retention_grid"]
    )
    manifest["runs"] = service_contract._build_run_records(
        plan_identity_sha256=plan_identity,
        scale_id=manifest["scale_id"],
        decoder_ids=tuple(record["decoder_id"] for record in manifest["decoder_contracts"]),
        model_seeds=tuple(manifest["model_seeds"]),
        grid=grid,
    )
    outer = dict(manifest)
    outer.pop("manifest_identity_sha256", None)
    manifest["manifest_identity_sha256"] = service_contract.canonical_sha256(outer)


def test_formal_placement_controls_share_reference_k_op_and_integer_budgets() -> None:
    basis = orthonormal_basis(n_nodes=20, k_op=5, seed=300)
    split = service_split()
    graph_identity = digest("service-graph")
    guided = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=guided_identities_for_service(
            basis,
            split,
            graph_identity=graph_identity,
        ),
        reserved_nodes=(18, 19),
    )
    random_ranking = service_contract.build_complete_ranking(
        20,
        method="random",
        ranking_seed=17,
        reserved_nodes=(18, 19),
    )
    graph = np.zeros((20, 20), dtype=np.float64)
    for node in range(20):
        graph[node, (node + 1) % 20] = 1.0
        graph[(node + 1) % 20, node] = 1.0
    physical_ranking = service_contract.build_complete_ranking(
        20,
        method="physical_degree",
        physical_graph=graph,
        reserved_nodes=(18, 19),
    )
    common = {
        "scale_id": "synthetic_scale",
        "source_identity_sha256": digest("visible-source"),
        "model_seeds": (0,),
        "decoder_ids": ("true_none",),
        "sentinel": service_contract.SentinelInterface((18, 19)),
        **formal_guidance_kwargs(basis, split, guided, graph_identity),
    }
    manifests = (
        service_contract.build_validation_manifest(
            **common,
            ranking=guided.ranking,
            placement_method="stage1_guided_primary",
            ranking_seed=None,
        ),
        service_contract.build_validation_manifest(
            **common,
            ranking=random_ranking,
            placement_method="random",
            ranking_seed=17,
        ),
        service_contract.build_validation_manifest(
            **common,
            ranking=physical_ranking,
            placement_method="physical_degree",
            ranking_seed=None,
            physical_graph=graph,
        ),
    )
    budget_shapes = [
        [
            (
                point["k"],
                point["realized_q"],
                point["realized_n_s_over_K_op"],
                point["sources"],
            )
            for point in manifest["retention_grid"]
        ]
        for manifest in manifests
    ]
    assert budget_shapes[0] == budget_shapes[1] == budget_shapes[2]
    assert {manifest["budget_design"]["reference_K_op"] for manifest in manifests} == {5}
    assert all(
        max(point["k"] for point in manifest["retention_grid"]) <= 18 for manifest in manifests
    )
    assert [manifest["placement"]["method"] for manifest in manifests] == [
        "stage1_guided_primary",
        "random",
        "physical_degree",
    ]
    for manifest in manifests:
        service_contract.verify_manifest_identity(
            manifest,
            stage1_guided_basis=basis,
            expected_node_order_sha256=digest("service-node-order"),
            expected_actionable_bandwidth_sha256=digest("service-bandwidth"),
        )


def test_formal_upstream_expectations_are_external_and_mandatory() -> None:
    basis = orthonormal_basis(n_nodes=20, k_op=4, seed=305)
    split = service_split()
    graph_identity = digest("service-graph")
    guided = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=guided_identities_for_service(
            basis,
            split,
            graph_identity=graph_identity,
        ),
    )
    common = {
        "scale_id": "synthetic_scale",
        "ranking": guided.ranking,
        "placement_method": "stage1_guided_primary",
        "ranking_seed": None,
        "source_identity_sha256": digest("visible-source"),
        "model_seeds": (0,),
        "decoder_ids": ("true_none",),
        **formal_guidance_kwargs(basis, split, guided, graph_identity),
    }
    missing = dict(common)
    missing.pop("expected_node_order_sha256")
    with pytest.raises(service_contract.ContractError, match="external node-order"):
        service_contract.build_validation_manifest(**missing)
    with pytest.raises(service_contract.ContractError, match="node-order identity differs"):
        service_contract.build_validation_manifest(
            **{**common, "expected_node_order_sha256": digest("wrong-node-order")}
        )
    with pytest.raises(service_contract.ContractError, match="actionable-bandwidth identity"):
        service_contract.build_validation_manifest(
            **{
                **common,
                "expected_actionable_bandwidth_sha256": digest("wrong-bandwidth"),
            }
        )


def test_formal_write_and_reload_require_basis_and_external_upstream_identities(
    tmp_path: Path,
) -> None:
    basis = orthonormal_basis(n_nodes=20, k_op=4, seed=306)
    split = service_split()
    graph_identity = digest("service-graph")
    guided = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=guided_identities_for_service(
            basis,
            split,
            graph_identity=graph_identity,
        ),
    )
    manifest = service_contract.build_validation_manifest(
        scale_id="synthetic_scale",
        ranking=guided.ranking,
        placement_method="stage1_guided_primary",
        ranking_seed=None,
        source_identity_sha256=digest("visible-source"),
        model_seeds=(0,),
        decoder_ids=("true_none",),
        **formal_guidance_kwargs(basis, split, guided, graph_identity),
    )
    path = tmp_path / "formal_manifest.json"
    with pytest.raises(service_contract.ContractError, match="requires the training basis"):
        service_contract.write_validation_manifest(path, manifest)
    assert not path.exists()
    with pytest.raises(service_contract.ContractError, match="requires the training basis"):
        service_contract.write_o_excl_json(path, manifest)
    assert not path.exists()
    with pytest.raises(service_contract.ContractError, match="external upstream identities"):
        service_contract.write_validation_manifest(
            path,
            manifest,
            stage1_guided_basis=basis,
        )
    assert not path.exists()
    service_contract.write_validation_manifest(
        path,
        manifest,
        stage1_guided_basis=basis,
        expected_node_order_sha256=digest("service-node-order"),
        expected_actionable_bandwidth_sha256=digest("service-bandwidth"),
    )
    with pytest.raises(service_contract.ContractError, match="requires the training basis"):
        service_contract.load_validation_manifest(path)
    with pytest.raises(service_contract.ContractError, match="differ from supplied"):
        service_contract.load_validation_manifest(
            path,
            stage1_guided_basis=basis,
            expected_node_order_sha256=digest("wrong-node-order"),
            expected_actionable_bandwidth_sha256=digest("service-bandwidth"),
        )
    reloaded = service_contract.load_validation_manifest(
        path,
        stage1_guided_basis=basis,
        expected_node_order_sha256=digest("service-node-order"),
        expected_actionable_bandwidth_sha256=digest("service-bandwidth"),
    )
    assert reloaded == manifest


def test_fully_rehashed_forged_guided_ranking_is_rejected_by_basis_recomputation() -> None:
    basis = orthonormal_basis(n_nodes=20, k_op=4, seed=307)
    split = service_split()
    graph_identity = digest("service-graph")
    guided = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=guided_identities_for_service(
            basis,
            split,
            graph_identity=graph_identity,
        ),
    )
    manifest = service_contract.build_validation_manifest(
        scale_id="synthetic_scale",
        ranking=guided.ranking,
        placement_method="stage1_guided_primary",
        ranking_seed=None,
        source_identity_sha256=digest("visible-source"),
        model_seeds=(0,),
        decoder_ids=("true_none",),
        **formal_guidance_kwargs(basis, split, guided, graph_identity),
    )
    forged = deepcopy(manifest)
    forged_ranking = np.asarray(forged["placement"]["ranking"], dtype=np.int64)
    forged_ranking[-1], forged_ranking[-2] = forged_ranking[-2], forged_ranking[-1]
    formal_reference = forged["budget_design"]["reference_guidance"]
    nested = formal_reference["ranking_manifest"]
    nested["ranking"]["ranking_sha256"] = ranking_core.ranking_sha256(forged_ranking)
    nested["ranking"]["deployable_prefix_sha256"] = ranking_core.ordered_prefix_sha256(
        forged_ranking,
        len(forged_ranking),
    )
    nested_basis = dict(nested)
    nested_basis.pop("manifest_identity_sha256")
    nested["manifest_identity_sha256"] = ranking_core.canonical_sha256(nested_basis)
    formal_reference["ranking_manifest_identity_sha256"] = nested["manifest_identity_sha256"]
    formal_reference["reference_ranking"] = forged_ranking.tolist()
    forged["placement"]["stage1_guided_primary"] = deepcopy(formal_reference)
    forged["placement"]["ranking"] = forged_ranking.tolist()
    forged["placement"]["ranking_sha256"] = service_contract.index_sha256(
        forged_ranking,
        domain="complete_ranking_v2",
    )
    for point in forged["retention_grid"]:
        point["prefix_sha256"] = service_contract.index_sha256(
            forged_ranking[: point["k"]],
            domain="ordered_ranking_prefix_v2",
        )
    rehash_formal_service_manifest(forged)

    with pytest.raises(service_contract.ContractError, match="requires the training basis"):
        service_contract.verify_manifest_identity(forged)
    with pytest.raises(service_contract.ContractError, match="declared primary rule"):
        service_contract.verify_manifest_identity(
            forged,
            stage1_guided_basis=basis,
            expected_node_order_sha256=digest("service-node-order"),
            expected_actionable_bandwidth_sha256=digest("service-bandwidth"),
        )


@pytest.mark.parametrize(
    ("mutation", "message"),
    (
        ("top_level_claim", "top-level schema"),
        ("placement_claim", "placement record differs"),
        ("service_interface_claim", "service interfaces"),
        ("noncanonical_float_ranking", "canonical integer list"),
        ("noncanonical_float_budget", "retention prefixes"),
        ("noncanonical_bool_request", "formal budget design"),
        ("noncanonical_execution_flag", "execution scope"),
    ),
)
def test_fully_rehashed_schema_or_integer_representation_forgery_is_rejected(
    mutation: str,
    message: str,
) -> None:
    basis = orthonormal_basis(n_nodes=20, k_op=4, seed=1307)
    split = service_split()
    graph_identity = digest("service-graph")
    guided = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=guided_identities_for_service(
            basis,
            split,
            graph_identity=graph_identity,
        ),
    )
    manifest = service_contract.build_validation_manifest(
        scale_id="synthetic_scale",
        ranking=guided.ranking,
        placement_method="stage1_guided_primary",
        ranking_seed=None,
        source_identity_sha256=digest("visible-source"),
        model_seeds=(0,),
        decoder_ids=("true_none",),
        **formal_guidance_kwargs(basis, split, guided, graph_identity),
    )
    forged = deepcopy(manifest)
    if mutation == "top_level_claim":
        forged["submission_authorized"] = True
    elif mutation == "placement_claim":
        forged["placement"]["claimed_guided_override"] = True
    elif mutation == "service_interface_claim":
        forged["service_interfaces"]["claimed_complete"] = True
    elif mutation == "noncanonical_float_ranking":
        forged["placement"]["ranking"] = [float(node) for node in forged["placement"]["ranking"]]
    elif mutation == "noncanonical_float_budget":
        forged["retention_grid"][0]["k"] = float(forged["retention_grid"][0]["k"])
    elif mutation == "noncanonical_bool_request":
        request = next(
            record
            for record in forged["budget_design"]["requests"]
            if record["rounded_budget"] == 1
        )
        request["rounded_budget"] = True
    elif mutation == "noncanonical_execution_flag":
        forged["execution_scope"]["decoder_training_started"] = 0
    else:  # pragma: no cover - parametrization invariant
        raise AssertionError(mutation)
    rehash_formal_service_manifest(forged)

    with pytest.raises(service_contract.ContractError, match=message):
        service_contract.verify_manifest_identity(
            forged,
            stage1_guided_basis=basis,
            expected_node_order_sha256=digest("service-node-order"),
            expected_actionable_bandwidth_sha256=digest("service-bandwidth"),
        )


def test_stage1_guided_primary_binds_training_evidence_end_to_end() -> None:
    basis = orthonormal_basis(n_nodes=20, k_op=4, seed=301)
    split = service_split()
    graph_identity = digest("service-graph")
    guided = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=guided_identities_for_service(
            basis,
            split,
            graph_identity=graph_identity,
        ),
        mandatory_nodes=(3,),
        reserved_nodes=(18, 19),
    )
    values = np.arange(12 * 20, dtype=np.float64).reshape(12, 20)
    data = validation_data(
        values,
        split,
        source_identity=digest("service-source-a"),
    )
    manifest = service_contract.build_validation_manifest(
        scale_id="synthetic_scale",
        ranking=guided.ranking,
        placement_method="stage1_guided_primary",
        ranking_seed=None,
        split=split,
        source_identity_sha256=data.source_identity_sha256,
        stage1_guided_result=guided,
        stage1_guided_basis=basis,
        expected_node_order_sha256=digest("service-node-order"),
        expected_actionable_bandwidth_sha256=digest("service-bandwidth"),
        budget_design=service_contract.FORMAL_BUDGET_DESIGN,
        model_seeds=(0,),
        sentinel=service_contract.SentinelInterface((18, 19)),
        train_graph_identity_sha256=graph_identity,
        train_spectral_feature_identity_sha256=digest("decoder-spectral-features"),
        validation_data=data,
    )

    placement = manifest["placement"]
    evidence = placement["stage1_guided_primary"]
    assert placement["method"] == "stage1_guided_primary"
    assert placement["ranking_seed"] is None
    assert placement["random_generator"] is None
    assert placement["physical_graph_sha256"] is None
    assert evidence["contract"] == ranking_core.SCHEMA
    assert (
        evidence["ranking_manifest_identity_sha256"] == guided.manifest["manifest_identity_sha256"]
    )
    assert evidence["ranking_manifest"]["basis"]["K_op"] == 4
    assert evidence["ranking_manifest"]["identities"][
        "basis_content_sha256"
    ] == ranking_core.basis_content_sha256(basis)
    assert (
        evidence["ranking_manifest"]["identities"]["training_partition_sha256"]
        == manifest["split"]["train_index_sha256"]
    )
    assert (
        evidence["ranking_manifest"]["identities"]["graph_sha256"]
        == manifest["train_graph_identity_sha256"]
    )
    assert placement["ranking_sha256"] == service_contract.index_sha256(
        guided.ranking,
        domain="complete_ranking_v2",
    )
    service_contract.verify_manifest_identity(
        manifest,
        stage1_guided_basis=basis,
        expected_node_order_sha256=digest("service-node-order"),
        expected_actionable_bandwidth_sha256=digest("service-bandwidth"),
    )

    point_record = manifest["retention_grid"][1]
    point = service_contract.RetentionPoint(
        q=point_record["realized_q"],
        k=point_record["k"],
        prefix_sha256=point_record["prefix_sha256"],
    )
    prediction = data.validation_observations + 0.25
    evaluation = service_contract.evaluate_validation_service(
        data,
        prediction,
        ranking=guided.ranking,
        retention_point=point,
        sentinel=service_contract.SentinelInterface((18, 19)),
    )
    assert evaluation["partition"] == "validation"
    assert evaluation["prefix_sha256"] == point.prefix_sha256
    service_contract.verify_validation_evaluation(evaluation)


def test_validation_content_cannot_change_stage1_guided_placement_record() -> None:
    basis = orthonormal_basis(n_nodes=20, k_op=4, seed=302)
    split = service_split()
    graph_identity = digest("service-graph")
    guided = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=guided_identities_for_service(
            basis,
            split,
            graph_identity=graph_identity,
        ),
    )
    common = {
        "scale_id": "synthetic_scale",
        "ranking": guided.ranking,
        "placement_method": "stage1_guided_primary",
        "ranking_seed": None,
        "split": split,
        "stage1_guided_result": guided,
        "stage1_guided_basis": basis,
        "expected_node_order_sha256": digest("service-node-order"),
        "expected_actionable_bandwidth_sha256": digest("service-bandwidth"),
        "budget_design": service_contract.FORMAL_BUDGET_DESIGN,
        "model_seeds": (0,),
        "decoder_ids": ("true_none",),
        "train_graph_identity_sha256": graph_identity,
    }
    first_values = np.arange(12 * 20, dtype=np.float64).reshape(12, 20)
    second_values = first_values.copy()
    second_values[split.validation_indices] *= -7.0
    first_data = validation_data(
        first_values,
        split,
        source_identity=digest("visible-source-first"),
    )
    second_data = validation_data(
        second_values,
        split,
        source_identity=digest("visible-source-second"),
    )
    first = service_contract.build_validation_manifest(
        **common,
        source_identity_sha256=first_data.source_identity_sha256,
        validation_data=first_data,
    )
    second = service_contract.build_validation_manifest(
        **common,
        source_identity_sha256=second_data.source_identity_sha256,
        validation_data=second_data,
    )

    assert first["placement"] == second["placement"]
    assert (
        first["split"]["validation_observation_sha256"]
        != second["split"]["validation_observation_sha256"]
    )
    assert first["plan_identity_sha256"] != second["plan_identity_sha256"]


def test_stage1_guided_cross_identity_and_method_mixing_are_rejected() -> None:
    basis = orthonormal_basis(n_nodes=20, k_op=4, seed=303)
    split = service_split()
    graph_identity = digest("service-graph")
    guided = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=guided_identities_for_service(
            basis,
            split,
            graph_identity=graph_identity,
        ),
    )
    common = {
        "scale_id": "synthetic_scale",
        "ranking": guided.ranking,
        "ranking_seed": None,
        "split": split,
        "source_identity_sha256": digest("visible-source"),
        "stage1_guided_result": guided,
        "stage1_guided_basis": basis,
        "expected_node_order_sha256": digest("service-node-order"),
        "expected_actionable_bandwidth_sha256": digest("service-bandwidth"),
        "budget_design": service_contract.FORMAL_BUDGET_DESIGN,
        "model_seeds": (0,),
        "decoder_ids": ("true_none",),
    }
    with pytest.raises(service_contract.ContractError, match="graph identity differs"):
        service_contract.build_validation_manifest(
            **common,
            placement_method="stage1_guided_primary",
            train_graph_identity_sha256=digest("wrong-graph"),
        )

    changed_split = service_contract.ValidationSplitContract(
        source_row_count=12,
        policy_id="synthetic_three_way",
        policy_sha256=digest("split-policy"),
        train_indices=np.arange(1, 7),
        validation_indices=np.array([0, 7, 8]),
        future_holdout_indices=np.arange(9, 12),
    )
    with pytest.raises(service_contract.ContractError, match="training-partition identity"):
        service_contract.build_validation_manifest(
            **{**common, "split": changed_split},
            placement_method="stage1_guided_primary",
            train_graph_identity_sha256=graph_identity,
        )

    random_ranking = service_contract.build_complete_ranking(
        len(basis),
        method="random",
        ranking_seed=7,
    )
    formal_random = service_contract.build_validation_manifest(
        **{
            **common,
            "ranking": random_ranking,
            "ranking_seed": 7,
        },
        placement_method="random",
        train_graph_identity_sha256=graph_identity,
    )
    assert formal_random["placement"]["method"] == "random"
    assert "stage1_guided_primary" not in formal_random["placement"]
    assert formal_random["budget_design"]["reference_K_op"] == basis.shape[1]
    service_contract.verify_manifest_identity(
        formal_random,
        stage1_guided_basis=basis,
        expected_node_order_sha256=digest("service-node-order"),
        expected_actionable_bandwidth_sha256=digest("service-bandwidth"),
    )
    with pytest.raises(service_contract.ContractError, match="diagnostic legacy"):
        service_contract.build_validation_manifest(
            **{
                **common,
                "ranking": random_ranking,
                "ranking_seed": 7,
                "budget_design": service_contract.LEGACY_BUDGET_DESIGN,
            },
            placement_method="random",
            train_graph_identity_sha256=graph_identity,
        )


def test_stage1_guided_cli_writes_a_verifiable_manifest(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    basis = orthonormal_basis(n_nodes=20, k_op=4, seed=304)
    split = service_split()
    graph_identity = digest("service-graph")
    guided = ranking_core.build_stage1_guided_complete_ranking(
        basis,
        identities=guided_identities_for_service(
            basis,
            split,
            graph_identity=graph_identity,
        ),
        reserved_nodes=(18, 19),
    )
    basis_path = tmp_path / "basis.npy"
    ranking_path = tmp_path / "ranking.npy"
    guided_manifest_path = tmp_path / "guided_manifest.json"
    train_path = tmp_path / "train.npy"
    validation_path = tmp_path / "validation.npy"
    holdout_path = tmp_path / "holdout.npy"
    output_path = tmp_path / "service_manifest.json"
    np.save(basis_path, basis, allow_pickle=False)
    np.save(ranking_path, guided.ranking, allow_pickle=False)
    np.save(train_path, split.train_indices, allow_pickle=False)
    np.save(validation_path, split.validation_indices, allow_pickle=False)
    np.save(holdout_path, split.future_holdout_indices, allow_pickle=False)
    guided_manifest_path.write_text(
        json.dumps(guided.manifest),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "stage2_retention_service_validation.py",
            "--scale-id",
            "synthetic_scale",
            "--n-nodes",
            "20",
            "--placement-method",
            "stage1_guided_primary",
            "--budget-design",
            "formal_dual_grid",
            "--stage1-guided-basis",
            str(basis_path),
            "--stage1-guided-ranking",
            str(ranking_path),
            "--stage1-guided-ranking-manifest",
            str(guided_manifest_path),
            "--source-row-count",
            "12",
            "--split-policy-id",
            split.policy_id,
            "--split-policy-sha256",
            split.policy_sha256,
            "--train-indices",
            str(train_path),
            "--validation-indices",
            str(validation_path),
            "--future-holdout-indices",
            str(holdout_path),
            "--sentinel-node",
            "18",
            "--sentinel-node",
            "19",
            "--source-identity-sha256",
            digest("visible-source"),
            "--train-graph-identity-sha256",
            graph_identity,
            "--train-spectral-feature-identity-sha256",
            digest("decoder-spectral-features"),
            "--expected-node-order-sha256",
            digest("service-node-order"),
            "--expected-actionable-bandwidth-sha256",
            digest("service-bandwidth"),
            "--output",
            str(output_path),
        ],
    )

    service_contract.main()

    written = json.loads(output_path.read_text(encoding="utf-8"))
    assert written["placement"]["method"] == "stage1_guided_primary"
    service_contract.verify_manifest_identity(
        written,
        stage1_guided_basis=basis,
        expected_node_order_sha256=digest("service-node-order"),
        expected_actionable_bandwidth_sha256=digest("service-bandwidth"),
    )
    reloaded = service_contract.load_validation_manifest(
        output_path,
        stage1_guided_basis=basis,
        expected_node_order_sha256=digest("service-node-order"),
        expected_actionable_bandwidth_sha256=digest("service-bandwidth"),
    )
    assert reloaded == written
