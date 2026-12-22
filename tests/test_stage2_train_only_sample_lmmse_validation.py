from __future__ import annotations

import hashlib
import inspect
import json
from pathlib import Path

import numpy as np
import pytest
from sklearn.covariance import LedoitWolf

from scripts.revision import stage2_retention_service_validation as service
from scripts.revision import stage2_train_only_sample_lmmse_validation as worker


def digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


PINNED_INPUT_BINDING_VERIFIER_IDENTITY = digest(
    "independently-pinned-input-binding-verifier-source-v1"
)


def pinned_input_binding_verifier(
    receipt: dict[str, object],
    expected_receipt_identity_sha256: str,
    expected_verifier_identity_sha256: str,
) -> dict[str, object]:
    if receipt["receipt_identity_sha256"] != expected_receipt_identity_sha256:
        raise ValueError("receipt identity differs")
    if receipt["verifier_identity_sha256"] != expected_verifier_identity_sha256:
        raise ValueError("verifier identity differs")
    return {
        "schema": worker.INPUT_BINDING_VERIFIER_RECEIPT_SCHEMA,
        "verifier_abi": worker.INPUT_BINDING_VERIFIER_ABI,
        "verification_status": "verified",
        "input_binding_receipt_identity_sha256": expected_receipt_identity_sha256,
        "verifier_identity_sha256": expected_verifier_identity_sha256,
    }


def visible_identities() -> dict[str, object]:
    return {
        "schema": worker.VISIBLE_IDENTITY_SCHEMA,
        "scale_id": "synthetic_scale",
        "training_source_identity_sha256": digest("training-source"),
        "validation_visible_source_identity_sha256": digest("validation-source"),
        "split_identity_sha256": digest("split"),
        "validation_time_axis_identity_sha256": digest("validation-time-axis"),
        "node_order_identity_sha256": digest("node-order"),
        "training_graph_identity_sha256": digest("training-graph"),
        "actionable_bandwidth_identity_sha256": digest("actionable-bandwidth"),
        "preprocessing_identity_sha256": digest("preprocessing"),
    }


def formal_case(*, inverse_transform: str = "identity") -> dict[str, object]:
    generator = np.random.default_rng(7103)
    n_nodes = 6
    K_op = 2
    basis = np.zeros((n_nodes, K_op), dtype=np.float64)
    basis[[0, 2], 0] = 1.0 / np.sqrt(2.0)
    basis[[1, 3], 1] = 1.0 / np.sqrt(2.0)
    ranking = np.arange(n_nodes, dtype=np.int64)

    transformed = generator.normal(loc=1.2, scale=0.35, size=(12, n_nodes)).astype(np.float64)
    train_mask = np.ones(transformed.shape, dtype=np.bool_)
    train_mask[0, 0] = False
    train_mask[2, 3] = False
    train_mask[4, 5] = False
    impute = np.asarray(
        [np.median(transformed[train_mask[:, node], node]) for node in range(n_nodes)],
        dtype=np.float64,
    )
    center = np.asarray(
        [np.mean(transformed[train_mask[:, node], node]) for node in range(n_nodes)],
        dtype=np.float64,
    )
    scale = np.asarray(
        [np.std(transformed[train_mask[:, node], node]) for node in range(n_nodes)],
        dtype=np.float64,
    )
    train_z = np.where(
        train_mask,
        (transformed - center[None, :]) / scale[None, :],
        (impute - center)[None, :] / scale[None, :],
    ).astype(np.float64)

    validation_transformed = generator.normal(loc=1.1, scale=0.3, size=(4, n_nodes)).astype(
        np.float64
    )
    validation_mask = np.ones(validation_transformed.shape, dtype=np.bool_)
    validation_mask[1, 0] = False
    validation_mask[1, 2] = False
    validation_mask[2, :] = False
    validation_mask[3, 1] = False
    validation_z = np.where(
        validation_mask,
        (validation_transformed - center[None, :]) / scale[None, :],
        (impute - center)[None, :] / scale[None, :],
    ).astype(np.float64)

    points, _ = worker.formal_budget_design(
        ranking,
        K_op=K_op,
        deployable_capacity=5,
    )
    budgets = tuple(
        worker.ValidationBudgetInput(
            k=point["k"],
            selected_model_input_z=validation_z[:, ranking[: point["k"]]],
            selected_observation_mask=validation_mask[:, ranking[: point["k"]]],
        )
        for point in points
    )
    case: dict[str, object] = {
        "identity_payload": visible_identities(),
        "K_op": K_op,
        "deployable_capacity": 5,
        "inverse_transform": inverse_transform,
        "node_ids": np.arange(1001, 1001 + n_nodes, dtype=np.int64),
        "training_time_axis": np.arange(12, dtype=np.int64) * 300,
        "validation_time_axis": np.arange(12, 16, dtype=np.int64) * 300,
        "stage1_basis": basis,
        "complete_ranking": ranking,
        "training_model_input_z": train_z,
        "training_observation_mask": train_mask,
        "training_impute_transformed": impute,
        "training_center_transformed": center,
        "training_scale_transformed": scale,
        "budgets": budgets,
        "validation_z": validation_z,
        "validation_mask": validation_mask,
    }
    refresh_input_binding(case)
    return case


def _receipt_constructor_kwargs(case: dict[str, object]) -> dict[str, object]:
    names = set(inspect.signature(worker.construct_untrusted_input_binding_receipt).parameters)
    return {
        name: (
            PINNED_INPUT_BINDING_VERIFIER_IDENTITY
            if name == "verifier_identity_sha256"
            else case[name]
        )
        for name in names
    }


def refresh_input_binding(case: dict[str, object]) -> None:
    receipt_bytes = worker.construct_untrusted_input_binding_receipt(
        **_receipt_constructor_kwargs(case)
    )
    receipt = worker.load_canonical_json_bytes(receipt_bytes)
    case["input_binding_receipt_bytes"] = receipt_bytes
    case["expected_input_binding_receipt_identity_sha256"] = receipt["receipt_identity_sha256"]
    case["expected_input_binding_verifier_identity_sha256"] = PINNED_INPUT_BINDING_VERIFIER_IDENTITY
    case["input_binding_verifier"] = pinned_input_binding_verifier


def build(case: dict[str, object] | None = None) -> worker.FormalWorkOrder:
    inputs = formal_case() if case is None else case
    return worker.build_work_order(
        **{
            key: value
            for key, value in inputs.items()
            if key not in {"validation_z", "validation_mask"}
        }
    )


def trust_kwargs(work_order: worker.FormalWorkOrder) -> dict[str, object]:
    return {
        "expected_input_binding_receipt_identity_sha256": (
            work_order.expected_input_binding_receipt_identity_sha256
        ),
        "expected_input_binding_verifier_identity_sha256": (PINNED_INPUT_BINDING_VERIFIER_IDENTITY),
        "input_binding_verifier": pinned_input_binding_verifier,
    }


def replace_budget_inputs(
    case: dict[str, object],
    validation_z: np.ndarray,
    validation_mask: np.ndarray,
    *,
    refresh_binding: bool = False,
) -> None:
    ranking = case["complete_ranking"]
    case["budgets"] = tuple(
        worker.ValidationBudgetInput(
            k=budget.k,
            selected_model_input_z=validation_z[:, ranking[: budget.k]],
            selected_observation_mask=validation_mask[:, ranking[: budget.k]],
        )
        for budget in case["budgets"]
    )
    case["validation_z"] = validation_z
    case["validation_mask"] = validation_mask
    if refresh_binding:
        refresh_input_binding(case)


def test_builds_content_bound_deterministic_visible_only_work_order() -> None:
    work_order = build()
    manifest = work_order.manifest

    assert manifest["scientific_launch"] is False
    assert manifest["partition_scope"] == worker.PARTITION_SCOPE
    assert manifest["decoder_id"] == "train_only_sample_lmmse"
    assert manifest["decoder_stochasticity"] == "deterministic_single_run"
    assert manifest["model_run_coordinates"] == [0]
    assert manifest["stage1_role"] == "placement_and_budget_only"
    assert manifest["prediction_semantics"] == worker.PREDICTION_SEMANTICS
    assert manifest["execution_contract"]["retained_truth_substitution"] is False
    worker.verify_work_order(work_order, **trust_kwargs(work_order))


def test_formal_budget_grid_matches_frozen_service_grid() -> None:
    case = formal_case()
    ranking = case["complete_ranking"]
    observed, requests = worker.formal_budget_design(
        ranking,
        K_op=case["K_op"],
        deployable_capacity=case["deployable_capacity"],
    )
    expected, expected_requests = service.formal_dual_retention_grid(
        ranking,
        K_op=case["K_op"],
        deployable_capacity=case["deployable_capacity"],
    )

    assert [point["k"] for point in observed] == [point.k for point in expected]
    assert [point["prefix_sha256"] for point in observed] == [
        point.prefix_sha256 for point in expected
    ]
    assert len(requests) == len(expected_requests) == 16
    assert worker.BUDGET_ROUNDING_POLICY == service.BUDGET_ROUNDING_POLICY
    assert all(
        observed_request["rounding_policy"] == expected_request["rounding_policy"]
        for observed_request, expected_request in zip(requests, expected_requests, strict=True)
    )


def test_prediction_uses_dynamic_available_set_and_empty_set_mean() -> None:
    case = formal_case()
    work_order = build(case)
    fit = worker.fit_train_only_shrinkage_covariance(work_order, **trust_kwargs(work_order))
    result = worker.run_formal_validation(work_order, **trust_kwargs(work_order))
    prediction = next(item for item in result.predictions if item.k == 2)
    selected = next(item for item in work_order.budgets if item.k == 2)
    prefix = work_order.complete_ranking[:2]

    available = prefix[selected.selected_observation_mask[1]]
    covariance_aa = fit.covariance[np.ix_(available, available)]
    gain = np.linalg.solve(covariance_aa, fit.covariance[available, :])
    expected_z = (
        fit.mean_z
        + (
            selected.selected_model_input_z[1, selected.selected_observation_mask[1]]
            - fit.mean_z[available]
        )
        @ gain
    )
    expected_original = (
        expected_z * work_order.training_scale_transformed + work_order.training_center_transformed
    )
    empty_original = (
        fit.mean_z * work_order.training_scale_transformed + work_order.training_center_transformed
    )

    np.testing.assert_allclose(prediction.prediction_original[1], expected_original)
    np.testing.assert_allclose(prediction.prediction_original[2], empty_original)
    assert prediction.diagnostics["empty_availability_observation_count"] == 1
    assert prediction.diagnostics["missing_selected_inputs_are_excluded"] is True
    assert prediction.diagnostics["maximum_conservative_forward_error_bound"] <= (
        worker.SOLVE_CONSERVATIVE_FORWARD_ERROR_BOUND_MAX
    )


def test_outputs_complete_original_unit_arrays_without_truth_substitution() -> None:
    work_order = build(formal_case(inverse_transform="expm1"))
    result = worker.run_formal_validation(work_order, **trust_kwargs(work_order))

    assert [item.k for item in result.predictions] == [item.k for item in work_order.budgets]
    assert all(
        item.prediction_original.shape == (work_order.budgets[0].selected_model_input_z.shape[0], 6)
        for item in result.predictions
    )
    assert all(
        item.diagnostics["retained_truth_substitution_performed"] is False
        for item in result.predictions
    )
    assert result.manifest["bundle_handoff"] == {
        "prediction_shape": "complete_observation_by_physical_node",
        "retained_truth_substitution_owner": "service_or_bundle_layer",
        "worker_performed_retained_truth_substitution": False,
    }
    worker.verify_formal_result(result, work_order, **trust_kwargs(work_order))


def test_work_order_api_has_no_full_validation_target_argument() -> None:
    names = set(inspect.signature(worker.build_work_order).parameters)
    protected = {"target", "truth", "future", "test"}
    forbidden = {name for name in names if protected & set(name.split("_"))}

    assert not forbidden
    assert "validation_observations" not in names
    assert "validation_model_input_z" not in names
    assert "budgets" in names


@pytest.mark.parametrize(
    "payload",
    (
        {"nested": {"future_values": [1]}},
        {"nested": [{"test_path": "visible.npy"}]},
        {"validation_targets": [1.0]},
        {"safe": "cache/holdout/values.npy"},
        {"safe": "validation truth"},
    ),
)
def test_recursive_work_order_guard_rejects_protected_content(payload: object) -> None:
    with pytest.raises(worker.ContractError, match="forbidden work-order"):
        worker.assert_validation_visible_work_order_payload(payload)


def test_missing_training_input_must_equal_frozen_imputation() -> None:
    case = formal_case()
    train = np.array(case["training_model_input_z"], copy=True)
    train[0, 0] += 0.25
    case["training_model_input_z"] = train

    with pytest.raises(worker.ContractError, match="missing training inputs"):
        build(case)


def test_missing_selected_validation_input_must_equal_frozen_imputation() -> None:
    case = formal_case()
    validation_z = np.array(case["validation_z"], copy=True)
    validation_z[1, 0] += 0.25
    replace_budget_inputs(case, validation_z, case["validation_mask"])

    with pytest.raises(worker.ContractError, match="missing selected validation inputs"):
        build(case)


def test_full_validation_matrix_cannot_enter_a_smaller_budget() -> None:
    case = formal_case()
    with pytest.raises(worker.ContractError, match=r"\[T_validation, k\]"):
        worker.ValidationBudgetInput(
            k=2,
            selected_model_input_z=case["validation_z"],
            selected_observation_mask=case["validation_mask"],
        )


def test_budget_inputs_must_cover_exact_formal_grid_in_order() -> None:
    case = formal_case()
    case["budgets"] = case["budgets"][:-1]
    with pytest.raises(worker.ContractError, match="complete formal dual grid"):
        build(case)


def test_all_numeric_inputs_and_masks_use_exact_contract_dtypes() -> None:
    case = formal_case()
    case["training_model_input_z"] = case["training_model_input_z"].astype(np.float32)
    with pytest.raises(worker.ContractError, match="exact float64"):
        build(case)

    case = formal_case()
    case["training_observation_mask"] = case["training_observation_mask"].astype(np.uint8)
    with pytest.raises(worker.ContractError, match="plain boolean"):
        build(case)


def test_int64_axis_ordering_cannot_wrap_at_signed_boundaries() -> None:
    minimum = np.iinfo(np.int64).min
    maximum = np.iinfo(np.int64).max

    with pytest.raises(worker.ContractError, match="strictly increasing"):
        worker._readonly_int_axis(
            np.asarray([maximum, minimum], dtype=np.int64),
            label="boundary axis",
            require_unique=True,
            require_strictly_increasing=True,
        )

    accepted = worker._readonly_int_axis(
        np.asarray([minimum, maximum], dtype=np.int64),
        label="boundary axis",
        require_unique=True,
        require_strictly_increasing=True,
    )
    np.testing.assert_array_equal(accepted, [minimum, maximum])


def test_stage1_basis_and_first_kop_prefix_are_reverified() -> None:
    case = formal_case()
    basis = np.array(case["stage1_basis"], copy=True)
    basis[:, 0] *= 2.0
    case["stage1_basis"] = basis
    with pytest.raises(worker.ContractError, match="orthogonality"):
        build(case)

    case = formal_case()
    case["complete_ranking"] = np.asarray([0, 2, 1, 3, 4, 5], dtype=np.int64)
    with pytest.raises(worker.ContractError, match="do not identify"):
        build(case)


def test_every_array_is_content_bound_and_copied_read_only() -> None:
    first_case = formal_case()
    second_case = formal_case()
    changed = np.array(second_case["training_model_input_z"], copy=True)
    changed[1, 0] += 0.125
    second_case["training_model_input_z"] = changed
    refresh_input_binding(second_case)
    first = build(first_case)
    second = build(second_case)

    assert first.work_order_identity_sha256 != second.work_order_identity_sha256
    assert first.training_model_input_z.flags.writeable is False
    assert all(not budget.selected_model_input_z.flags.writeable for budget in first.budgets)
    original = first_case["training_model_input_z"]
    original[1, 0] += 99.0
    assert first.training_model_input_z[1, 0] != original[1, 0]


def test_tampered_work_order_array_is_rejected_before_fit() -> None:
    work_order = build()
    work_order.training_model_input_z.setflags(write=True)
    work_order.training_model_input_z[1, 0] += 1.0
    with pytest.raises(worker.ContractError, match="input-binding receipt differs"):
        worker.run_formal_validation(work_order, **trust_kwargs(work_order))


def test_rank_deficient_unshrunk_training_covariance_fails_closed() -> None:
    case = formal_case()
    vector = np.asarray([1.0, 0.5, -0.5, 2.0, 1.5, -1.0], dtype=np.float64)
    case["training_model_input_z"] = np.vstack((vector, -vector))
    case["training_observation_mask"] = np.ones((2, 6), dtype=np.bool_)
    case["training_time_axis"] = np.asarray([0, 300], dtype=np.int64)
    refresh_input_binding(case)
    work_order = build(case)

    with pytest.raises(worker.NumericalGateError, match="reciprocal-condition"):
        worker.fit_train_only_shrinkage_covariance(work_order, **trust_kwargs(work_order))


def test_solve_backward_error_gate_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    work_order = build()
    monkeypatch.setattr(
        worker,
        "_normalized_backward_error",
        lambda *args, **kwargs: 1.0,
    )
    with pytest.raises(worker.NumericalGateError, match="backward-error"):
        worker.run_formal_validation(work_order, **trust_kwargs(work_order))


def test_original_unit_overflow_fails_closed() -> None:
    case = formal_case(inverse_transform="expm1")
    validation_z = np.array(case["validation_z"], copy=True)
    validation_z[0, 0] = 1.0e6
    replace_budget_inputs(
        case,
        validation_z,
        case["validation_mask"],
        refresh_binding=True,
    )
    work_order = build(case)

    with pytest.raises(worker.NumericalGateError, match="overflowed"):
        worker.run_formal_validation(work_order, **trust_kwargs(work_order))


def test_result_identity_detects_prediction_mutation() -> None:
    work_order = build()
    result = worker.run_formal_validation(work_order, **trust_kwargs(work_order))
    result.predictions[0].prediction_original.setflags(write=True)
    result.predictions[0].prediction_original[0, 0] += 1.0

    with pytest.raises(worker.ContractError, match="result content"):
        worker.verify_formal_result(result, work_order, **trust_kwargs(work_order))


def test_receipt_binds_all_axes_training_preprocessing_and_budget_slices() -> None:
    work_order = build()
    receipt = work_order.input_binding_receipt

    assert receipt["receipt_identity_sha256"] == (
        work_order.expected_input_binding_receipt_identity_sha256
    )
    assert receipt["verifier_identity_sha256"] == (PINNED_INPUT_BINDING_VERIFIER_IDENTITY)
    assert set(receipt["axes"]) == {
        "physical_node_ids",
        "training_time_axis",
        "validation_time_axis",
    }
    assert set(receipt["training_arrays"]) == {
        "model_input_z",
        "real_observation_mask",
        "impute_transformed",
        "center_transformed",
        "scale_transformed",
    }
    assert [record["selected_node_indices"] for record in receipt["budget_slice_receipts"]] == [
        work_order.complete_ranking[: budget.k].tolist() for budget in work_order.budgets
    ]
    assert all(
        record["validation_time_axis"] == receipt["axes"]["validation_time_axis"]
        for record in receipt["budget_slice_receipts"]
    )
    assert work_order.resource_preflight["preflight_passed"] is True


def test_wrong_validation_columns_and_self_rehashed_receipt_cannot_bypass_external_pin() -> None:
    case = formal_case()
    old_expected = case["expected_input_binding_receipt_identity_sha256"]
    wrong_order = np.asarray([4, 5, 0, 1, 2, 3], dtype=np.int64)
    wrong_validation = np.ascontiguousarray(case["validation_z"][:, wrong_order])
    wrong_mask = np.ones(wrong_validation.shape, dtype=np.bool_)
    points, _ = worker.formal_budget_design(
        case["complete_ranking"],
        K_op=case["K_op"],
        deployable_capacity=case["deployable_capacity"],
    )
    case["budgets"] = tuple(
        worker.ValidationBudgetInput(
            k=point["k"],
            selected_model_input_z=wrong_validation[:, : point["k"]],
            selected_observation_mask=wrong_mask[:, : point["k"]],
        )
        for point in points
    )

    with pytest.raises(worker.ContractError, match="receipt differs from work-order content"):
        build(case)

    attacker_receipt = worker.construct_untrusted_input_binding_receipt(
        **_receipt_constructor_kwargs(case)
    )
    case["input_binding_receipt_bytes"] = attacker_receipt
    assert case["expected_input_binding_receipt_identity_sha256"] == old_expected
    with pytest.raises(worker.ContractError, match="external expected identity"):
        build(case)


def test_training_and_preprocessing_self_rehash_cannot_bypass_external_pin() -> None:
    case = formal_case()
    old_expected = case["expected_input_binding_receipt_identity_sha256"]
    generator = np.random.default_rng(88031)
    n_nodes = len(case["complete_ranking"])
    case["training_model_input_z"] = generator.normal(size=(12, n_nodes)).astype(np.float64)
    case["training_observation_mask"] = np.ones((12, n_nodes), dtype=np.bool_)
    case["training_center_transformed"] = np.linspace(9.0, 14.0, n_nodes)
    case["training_scale_transformed"] = np.linspace(2.0, 3.0, n_nodes)
    case["training_impute_transformed"] = np.linspace(9.0, 14.0, n_nodes)
    replacement_validation = generator.normal(size=(4, n_nodes)).astype(np.float64)
    points, _ = worker.formal_budget_design(
        case["complete_ranking"],
        K_op=case["K_op"],
        deployable_capacity=case["deployable_capacity"],
    )
    case["budgets"] = tuple(
        worker.ValidationBudgetInput(
            k=point["k"],
            selected_model_input_z=replacement_validation[:, : point["k"]],
            selected_observation_mask=np.ones((4, point["k"]), dtype=np.bool_),
        )
        for point in points
    )
    case["input_binding_receipt_bytes"] = worker.construct_untrusted_input_binding_receipt(
        **_receipt_constructor_kwargs(case)
    )

    assert case["expected_input_binding_receipt_identity_sha256"] == old_expected
    with pytest.raises(worker.ContractError, match="external expected identity"):
        build(case)


def test_cross_budget_overlapping_columns_must_be_exact_nested_prefixes() -> None:
    case = formal_case()
    budgets = list(case["budgets"])
    index = next(i for i, budget in enumerate(budgets) if budget.k == 3)
    attacked = np.array(budgets[index].selected_model_input_z, copy=True)
    attacked[0, 0] += 7.0
    budgets[index] = worker.ValidationBudgetInput(
        k=3,
        selected_model_input_z=attacked,
        selected_observation_mask=budgets[index].selected_observation_mask,
    )
    case["budgets"] = tuple(budgets)

    with pytest.raises(worker.ContractError, match="strict nested prefixes"):
        build(case)


def test_time_axis_change_is_bound_by_external_receipt() -> None:
    case = formal_case()
    case["validation_time_axis"] = np.asarray([3901, 4201, 4501, 4801], dtype=np.int64)
    with pytest.raises(worker.ContractError, match="receipt differs from work-order content"):
        build(case)


def test_verifier_is_required_and_evidence_must_match_external_pin() -> None:
    case = formal_case()
    case["input_binding_verifier"] = None
    with pytest.raises(worker.ContractError, match="separately pinned"):
        build(case)

    case = formal_case()

    def lying_verifier(
        receipt: dict[str, object],
        expected_receipt_identity_sha256: str,
        expected_verifier_identity_sha256: str,
    ) -> dict[str, object]:
        evidence = pinned_input_binding_verifier(
            receipt,
            expected_receipt_identity_sha256,
            expected_verifier_identity_sha256,
        )
        evidence["verifier_identity_sha256"] = digest("different-verifier")
        return evidence

    case["input_binding_verifier"] = lying_verifier
    with pytest.raises(worker.ContractError, match="immutable expectations"):
        build(case)


def test_sklearn_ledoit_wolf_oracle_is_scale_and_inverse_unit_invariant() -> None:
    generator = np.random.default_rng(77)
    covariance = np.asarray(
        [
            [1.0, 0.9, 0.7, 0.0, 0.0, 0.0],
            [0.9, 1.0, 0.8, 0.0, 0.0, 0.0],
            [0.7, 0.8, 1.0, 0.0, 0.0, 0.0],
            [0.0, 0.0, 0.0, 0.2, 0.1, 0.0],
            [0.0, 0.0, 0.0, 0.1, 0.3, 0.05],
            [0.0, 0.0, 0.0, 0.0, 0.05, 0.4],
        ],
        dtype=np.float64,
    )
    training = generator.multivariate_normal(np.zeros(6), covariance, size=500)
    validation = generator.normal(size=(4, 6)).astype(np.float64)
    transformed_center = np.linspace(0.1, 0.6, 6, dtype=np.float64)
    transformed_scale = np.linspace(0.25, 1.0, 6, dtype=np.float64)
    fits: list[worker.ShrinkageCovarianceFit] = []
    predictions: list[tuple[np.ndarray, ...]] = []

    for multiplier in (1.0, 1.0e-4):
        case = formal_case(inverse_transform="expm1")
        case["training_model_input_z"] = np.ascontiguousarray(training * multiplier)
        case["training_observation_mask"] = np.ones((500, 6), dtype=np.bool_)
        case["training_time_axis"] = np.arange(500, dtype=np.int64) * 300
        case["validation_time_axis"] = np.arange(500, 504, dtype=np.int64) * 300
        case["training_impute_transformed"] = transformed_center.copy()
        case["training_center_transformed"] = transformed_center.copy()
        case["training_scale_transformed"] = np.ascontiguousarray(transformed_scale / multiplier)
        case["identity_payload"]["preprocessing_identity_sha256"] = digest(
            f"preprocessing-scale-{multiplier}"
        )
        validation_mask = case["validation_mask"]
        scaled_validation = np.ascontiguousarray(
            np.where(validation_mask, validation * multiplier, 0.0)
        )
        replace_budget_inputs(
            case,
            scaled_validation,
            validation_mask,
            refresh_binding=True,
        )
        work_order = build(case)
        fit = worker.fit_train_only_shrinkage_covariance(work_order, **trust_kwargs(work_order))
        result = worker.run_formal_validation(work_order, **trust_kwargs(work_order))
        fits.append(fit)
        predictions.append(tuple(item.prediction_original for item in result.predictions))

        reference = LedoitWolf(store_precision=False, assume_centered=False).fit(
            training * multiplier
        )
        np.testing.assert_allclose(fit.mean_z, reference.location_, rtol=1e-13, atol=1e-14)
        np.testing.assert_allclose(fit.shrinkage_alpha, reference.shrinkage_, rtol=1e-12)
        np.testing.assert_allclose(fit.covariance, reference.covariance_, rtol=2e-12, atol=1e-18)

        for budget, prediction in zip(work_order.budgets, result.predictions, strict=True):
            prefix = work_order.complete_ranking[: budget.k]
            reference_z = np.broadcast_to(reference.location_, (4, 6)).copy()
            for row_index, row_mask in enumerate(budget.selected_observation_mask):
                local_available = np.flatnonzero(row_mask)
                if len(local_available) == 0:
                    continue
                available = prefix[local_available]
                gain = np.linalg.solve(
                    reference.covariance_[np.ix_(available, available)],
                    reference.covariance_[np.ix_(available, np.arange(6))],
                )
                reference_z[row_index] = (
                    reference.location_
                    + (
                        budget.selected_model_input_z[row_index, local_available]
                        - reference.location_[available]
                    )
                    @ gain
                )
            reference_original = np.expm1(
                reference_z * (transformed_scale / multiplier)[None, :]
                + transformed_center[None, :]
            )
            np.testing.assert_allclose(
                prediction.prediction_original,
                reference_original,
                rtol=5e-12,
                atol=5e-13,
            )

    np.testing.assert_allclose(fits[0].shrinkage_alpha, fits[1].shrinkage_alpha, atol=1e-14)
    np.testing.assert_allclose(fits[0].dimensionless_delta, fits[1].dimensionless_delta)
    np.testing.assert_allclose(fits[0].dimensionless_beta, fits[1].dimensionless_beta)
    np.testing.assert_allclose(fits[1].covariance, fits[0].covariance * 1.0e-8)
    for base, rescaled in zip(predictions[0], predictions[1], strict=True):
        np.testing.assert_allclose(base, rescaled, rtol=5e-12, atol=5e-13)

    centered = training - np.mean(training, axis=0)
    sample = centered.T @ centered / len(training)
    tau = np.trace(sample) / sample.shape[0]
    delta = np.sum((sample - tau * np.eye(sample.shape[0])) ** 2)
    row_norm_squared = np.einsum("ij,ij->i", centered, centered)
    beta = (np.sum(row_norm_squared**2) - len(training) * np.sum(sample * sample)) / len(
        training
    ) ** 2
    expected_alpha = min(1.0, max(0.0, beta / delta))
    np.testing.assert_allclose(fits[0].shrinkage_alpha, expected_alpha, atol=1e-14)


def test_conservative_forward_error_gate_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    work_order = build()
    monkeypatch.setattr(
        worker,
        "_conservative_forward_error_bound",
        lambda **kwargs: worker.SOLVE_CONSERVATIVE_FORWARD_ERROR_BOUND_MAX * 2.0,
    )
    with pytest.raises(worker.NumericalGateError, match="forward-error"):
        worker.run_formal_validation(work_order, **trust_kwargs(work_order))


def test_fixed_resource_preflights_fail_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    case = formal_case()
    original_peak_limit = worker.MAX_ESTIMATED_PEAK_BYTES
    monkeypatch.setattr(worker, "MAX_ESTIMATED_PEAK_BYTES", 1)
    with pytest.raises(worker.ContractError, match="dense-memory preflight"):
        build(case)

    monkeypatch.setattr(worker, "MAX_ESTIMATED_PEAK_BYTES", original_peak_limit)
    case = formal_case()
    monkeypatch.setattr(worker, "MAX_UNIQUE_AVAILABILITY_PATTERNS_PER_BUDGET", 1)
    with pytest.raises(worker.ContractError, match="availability-pattern preflight"):
        build(case)


def test_resource_preflights_precede_every_content_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = formal_case()
    events: list[str] = []
    original_preflight = worker._zero_copy_resource_preflight
    original_array = worker.np.array

    def recorded_preflight(**kwargs: object) -> object:
        events.append("preflight_enter")
        result = original_preflight(**kwargs)
        events.append("preflight_exit")
        return result

    def recorded_array(*args: object, **kwargs: object) -> np.ndarray:
        if kwargs.get("copy") is True:
            events.append("content_snapshot")
        return original_array(*args, **kwargs)

    monkeypatch.setattr(worker, "_zero_copy_resource_preflight", recorded_preflight)
    monkeypatch.setattr(worker.np, "array", recorded_array)
    build(case)

    assert events[0:2] == ["preflight_enter", "preflight_exit"]
    assert "content_snapshot" in events[2:]


def test_raw_budget_container_is_zero_copy_until_global_preflight() -> None:
    selected = np.ones((3, 2), dtype=np.float64)
    mask = np.ones((3, 2), dtype=np.bool_)
    budget = worker.ValidationBudgetInput(
        k=2,
        selected_model_input_z=selected,
        selected_observation_mask=mask,
    )

    assert budget.selected_model_input_z is selected
    assert budget.selected_observation_mask is mask


@pytest.mark.parametrize(
    ("limit_name", "limit_value", "error"),
    (
        ("MAX_ESTIMATED_PEAK_BYTES", 1, "dense-memory preflight"),
        ("MAX_UNIQUE_AVAILABILITY_PATTERNS_PER_BUDGET", 1, "availability-pattern"),
    ),
)
def test_failed_raw_preflight_allocates_no_content_snapshot(
    monkeypatch: pytest.MonkeyPatch,
    limit_name: str,
    limit_value: int,
    error: str,
) -> None:
    case = formal_case()
    original_array = worker.np.array
    snapshot_count = 0

    def recorded_array(*args: object, **kwargs: object) -> np.ndarray:
        nonlocal snapshot_count
        if kwargs.get("copy") is True:
            snapshot_count += 1
        return original_array(*args, **kwargs)

    monkeypatch.setattr(worker, limit_name, limit_value)
    monkeypatch.setattr(worker.np, "array", recorded_array)
    with pytest.raises(worker.ContractError, match=error):
        build(case)
    assert snapshot_count == 0


def test_availability_pattern_counter_stops_at_fixed_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    observed_rows = 0
    original_packbits = worker.np.packbits

    def counted_packbits(*args: object, **kwargs: object) -> np.ndarray:
        nonlocal observed_rows
        observed_rows += 1
        return original_packbits(*args, **kwargs)

    mask = np.eye(32, dtype=np.bool_)
    monkeypatch.setattr(worker.np, "packbits", counted_packbits)
    with pytest.raises(worker.ContractError, match="availability-pattern preflight"):
        worker._availability_pattern_count(mask, limit=3)
    assert observed_rows == 4


def test_packed_availability_grouping_uses_dense_numpy_row_ids() -> None:
    mask = np.asarray(
        [
            [True, False, True],
            [False, False, False],
            [True, False, True],
            [True, True, False],
            [False, False, False],
        ],
        dtype=np.bool_,
    )
    pattern_ids, representative_rows = worker._packed_availability_groups(mask)

    assert type(pattern_ids) is np.ndarray
    assert pattern_ids.dtype == np.int64
    assert type(representative_rows) is np.ndarray
    assert representative_rows.dtype == np.int64
    np.testing.assert_array_equal(pattern_ids, [2, 0, 2, 1, 0])
    np.testing.assert_array_equal(representative_rows, [1, 3, 0])
    work_order = build()
    assert work_order.resource_preflight["python_row_index_lists"] is False
    assert work_order.resource_preflight["preflight_order"] == "before_any_content_snapshot"


def test_no_argument_cli_is_zero_action(capsys: pytest.CaptureFixture[str]) -> None:
    worker.main([])
    payload = json.loads(capsys.readouterr().out)

    assert payload["scientific_launch"] is False
    assert payload["network_access"] is False
    assert payload["files_read"] is False
    assert payload["files_written"] is False
    assert payload["estimator_fit_started"] is False
    assert payload["validation_prediction_started"] is False
    assert payload["external_input_binding_receipt_required"] is True
    assert payload["separately_pinned_verifier_required"] is True
    assert payload["verifier_source_loader_implemented_here"] is False


def test_module_has_no_network_process_file_writer_or_pseudoinverse() -> None:
    source = Path(worker.__file__).read_text(encoding="utf-8")
    code = compile(source, worker.__file__, "exec", flags=0, dont_inherit=True)
    names = set(code.co_names)

    assert "socket" not in names
    assert "requests" not in names
    assert "subprocess" not in names
    assert "open" not in names
    assert "pinv" not in source
    assert "np.linalg.inv" not in source
