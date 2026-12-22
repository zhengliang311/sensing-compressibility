from __future__ import annotations

import copy
import hashlib
import json
import math
from collections.abc import Mapping

import numpy as np
import pytest

from scripts.revision import stage2_retention_service_validation as service
from scripts.revision import stage2_service_constrained_minimum_deployment as minimum
from scripts.revision import stage2_validation_curve_resample_bundle as producer


def digest(label: str) -> str:
    return hashlib.sha256(label.encode("utf-8")).hexdigest()


class RecordingVerifier:
    def __init__(self, *, returned_identity: str | None = None, reject: bool = False) -> None:
        self.calls: list[str] = []
        self.returned_identity = returned_identity
        self.reject = reject
        self.verifier_identity_sha256 = digest("artifact-verifier-implementation")

    def __call__(
        self,
        metadata: Mapping[str, object],
        payloads: Mapping[str, np.ndarray],
        expected_receipt: Mapping[str, object],
    ) -> Mapping[str, object]:
        if self.reject:
            raise ValueError("independent verifier rejection")
        identity = metadata["artifact_identity_sha256"]
        assert isinstance(identity, str)
        self.calls.append(identity)
        assert set(payloads) == {
            "observation_mask",
            "prediction_original",
            "training_reference_mean_original",
            "true_original",
        }
        assert all(not value.flags.writeable for value in payloads.values())
        return {
            "artifact_identity_sha256": (
                identity if self.returned_identity is None else self.returned_identity
            ),
            "external_receipt_sha256": expected_receipt["external_receipt_sha256"],
            "schema": producer.ARTIFACT_VERIFIER_RECEIPT_SCHEMA,
            "verifier_identity_sha256": self.verifier_identity_sha256,
        }


def time_axis(
    *,
    observation_count: int = 6,
    ordered_time_ticks: list[int] | None = None,
) -> dict[str, object]:
    ticks = list(range(observation_count)) if ordered_time_ticks is None else ordered_time_ticks
    return producer.make_validation_time_axis_structure(ticks, nominal_step=1)


def time_block(
    *,
    observation_count: int = 6,
    valid_starts: list[int] | None = None,
    ordered_time_ticks: list[int] | None = None,
) -> dict[str, object]:
    axis = time_axis(
        observation_count=observation_count,
        ordered_time_ticks=ordered_time_ticks,
    )
    if valid_starts is None:
        ticks = axis["ordered_time_ticks"]
        assert isinstance(ticks, list)
        valid_starts = [
            start
            for start in range(observation_count - 2 + 1)
            if ticks[start + 1] - ticks[start] == 1
        ]
    return {
        "definition_source_partition": "training",
        "n_nodes": 4,
        "resampling_unit": "continuous_time_blocks",
        "schema": producer.BLOCK_DEFINITION_SCHEMA,
        "scheme": "paired_moving_time_block_bootstrap",
        "spatial_base_draw_count": None,
        "spatial_cluster_expansion_order": None,
        "spatial_cluster_labels": None,
        "spatial_repeated_node_weighting": None,
        "time_block_construction": producer.TIME_BLOCK_CONSTRUCTION,
        "time_block_length": 2,
        "training_partition_identity_sha256": digest("training-partition"),
        "validation_time_axis_sha256": axis["identity_sha256"],
        "validation_time_axis_structure": axis,
        "validation_observation_count": observation_count,
        "valid_time_block_starts": valid_starts,
        "valid_time_block_starts_sha256": producer.index_sha256(
            valid_starts,
            domain="stage2_validation_valid_time_block_starts_v1",
        ),
        "valid_time_block_starts_source": producer.VALID_TIME_STARTS_SOURCE,
    }


def spatial_block(*, spatiotemporal: bool = False) -> dict[str, object]:
    scheme = (
        "paired_spatiotemporal_block_bootstrap"
        if spatiotemporal
        else "paired_spatial_block_bootstrap"
    )
    unit = "spatiotemporal_blocks" if spatiotemporal else "spatial_node_clusters"
    axis = time_axis()
    return {
        "definition_source_partition": "training",
        "n_nodes": 4,
        "resampling_unit": unit,
        "schema": producer.BLOCK_DEFINITION_SCHEMA,
        "scheme": scheme,
        "spatial_base_draw_count": 2,
        "spatial_cluster_expansion_order": producer.SPATIAL_EXPANSION_ORDER,
        "spatial_cluster_labels": [0, 0, 1, 1],
        "spatial_repeated_node_weighting": producer.SPATIAL_REPEATED_NODE_WEIGHTING,
        "time_block_construction": (producer.TIME_BLOCK_CONSTRUCTION if spatiotemporal else None),
        "time_block_length": 2 if spatiotemporal else None,
        "training_partition_identity_sha256": digest("training-partition"),
        "validation_time_axis_sha256": axis["identity_sha256"],
        "validation_time_axis_structure": axis,
        "validation_observation_count": 6,
        "valid_time_block_starts": list(range(5)) if spatiotemporal else None,
        "valid_time_block_starts_sha256": (
            producer.index_sha256(
                list(range(5)),
                domain="stage2_validation_valid_time_block_starts_v1",
            )
            if spatiotemporal
            else None
        ),
        "valid_time_block_starts_source": (
            producer.VALID_TIME_STARTS_SOURCE if spatiotemporal else None
        ),
    }


def make_plan(
    block: dict[str, object],
    *,
    replicate_count: int = 59,
    root_seed: int = 20260911,
) -> dict[str, object]:
    body: dict[str, object] = {
        "block_definition": block,
        "block_definition_sha256": producer.canonical_sha256(block),
        "generator": producer.GENERATOR,
        "paired_across_all_budgets": True,
        "paired_across_bundles": True,
        "partition": "validation",
        "replicate_count": replicate_count,
        "root_seed": root_seed,
        "schema": producer.RESAMPLE_PLAN_SCHEMA,
    }
    return producer.seal_resample_plan(body)


def reseal_plan(plan: dict[str, object]) -> dict[str, object]:
    block = plan["block_definition"]
    assert isinstance(block, dict)
    plan["block_definition_sha256"] = producer.canonical_sha256(block)
    for field in (
        "base_draw_schedule_sha256",
        "cross_bundle_scope_sha256",
        "resample_plan_sha256",
    ):
        plan.pop(field, None)
    return producer.seal_resample_plan(plan)


def reseal_artifact(artifact: dict[str, object]) -> None:
    metadata = artifact["metadata"]
    assert isinstance(metadata, dict)
    payloads = producer._snapshot_payloads(  # type: ignore[attr-defined]
        artifact["true_original"],
        artifact["prediction_original"],
        artifact["observation_mask"],
        artifact["training_reference_mean_original"],
    )
    metadata["payloads"] = producer.prediction_payload_records(payloads)
    metadata.pop("artifact_identity_sha256", None)
    metadata["artifact_identity_sha256"] = producer.canonical_sha256(metadata)


def refresh_independent_artifact_expectations(
    context: dict[str, object],
    *,
    refresh_receipt_manifest: bool = True,
) -> None:
    artifacts = context["artifacts"]
    contract = context["contract"]
    assert isinstance(artifacts, list) and isinstance(contract, dict)
    expected: dict[tuple[int, int], str] = {}
    by_budget: dict[int, list[str]] = {}
    for artifact in artifacts:
        metadata = artifact["metadata"]
        assert isinstance(metadata, dict)
        coordinate = (metadata["k"], metadata["model_seed"])
        assert isinstance(coordinate[0], int) and isinstance(coordinate[1], int)
        identity = metadata["artifact_identity_sha256"]
        assert isinstance(identity, str)
        expected[coordinate] = identity
        by_budget.setdefault(coordinate[0], []).append(identity)
    contract["expected_artifact_identities"] = expected
    contract["expected_evaluation_identity_collection_sha256"] = (
        producer.evaluation_identity_collection_sha256(
            [
                {
                    "k": k,
                    "ordered_evaluation_identity_sha256s": identities,
                }
                for k, identities in sorted(by_budget.items())
            ]
        )
    )
    if refresh_receipt_manifest:
        verifier_sha = contract["expected_artifact_verifier_identity_sha256"]
        assert isinstance(verifier_sha, str)
        receipt_manifest = producer.seal_artifact_receipt_manifest(
            [
                {
                    "artifact_identity_sha256": identity,
                    "external_receipt_sha256": producer.canonical_sha256(
                        {
                            "artifact_identity_sha256": identity,
                            "domain": "test_external_immutable_artifact_receipt_v1",
                        }
                    ),
                    "k": coordinate[0],
                    "model_seed": coordinate[1],
                }
                for coordinate, identity in sorted(expected.items())
            ],
            verifier_identity_sha256=verifier_sha,
        )
        contract["artifact_receipt_manifest"] = receipt_manifest
        contract["expected_artifact_receipt_manifest_sha256"] = receipt_manifest[
            "manifest_identity_sha256"
        ]


def make_context(
    *,
    block: dict[str, object] | None = None,
    verifier: RecordingVerifier | None = None,
    decoder_stochasticity: str = producer.STOCHASTIC_DECODER,
) -> dict[str, object]:
    ranking = [0, 1, 2, 3]
    K_op = 2
    capacity = 3
    seeds = [0] if decoder_stochasticity == producer.DETERMINISTIC_DECODER else [3, 7]
    points = producer.formal_budget_grid(ranking, K_op=K_op, deployable_capacity=capacity)
    assert [point["k"] for point in points] == [1, 2, 3]
    true = np.asarray(
        [
            [1.0, 2.0, 4.0, 8.0],
            [2.0, 3.0, 5.0, 9.0],
            [3.0, 5.0, 7.0, 10.0],
            [4.0, 7.0, 9.0, 12.0],
            [6.0, 8.0, 12.0, 14.0],
            [7.0, 10.0, 13.0, 16.0],
        ],
        dtype=np.float64,
    )
    mask = np.ones_like(true, dtype=np.bool_)
    mask[1, 3] = False
    reference = np.asarray([2.5, 4.0, 6.0, 9.0], dtype=np.float64)
    ranking_sha = producer.index_sha256(ranking, domain=producer.COMPLETE_RANKING_DOMAIN)
    selected_block = time_block() if block is None else block
    validation_time_axis_sha = selected_block["validation_time_axis_sha256"]
    assert isinstance(validation_time_axis_sha, str)
    identities = {
        "service_manifest_identity_sha256": digest("service-manifest"),
        "service_plan_identity_sha256": digest("service-plan"),
        "stage1_guidance_identity_sha256": digest("stage1-guidance"),
        "ranking_sha256": ranking_sha,
        "split_identity_sha256": digest("split"),
        "source_identity_sha256": digest("source"),
        "sealed_holdout_index_sha256": digest("sealed-holdout"),
        "validation_time_axis_sha256": validation_time_axis_sha,
    }
    artifacts: list[dict[str, object]] = []
    for point in points:
        for seed in seeds:
            error = 0.16 * (4 - point["k"]) + 0.03 * (seed == 7)
            prediction = true + error * np.asarray([1.0, -1.0, 1.5, -0.5])[None, :]
            artifact = producer.make_validation_prediction_artifact(
                true_original=true,
                prediction_original=prediction,
                observation_mask=mask,
                training_reference_mean_original=reference,
                scale_id="synthetic_scale",
                placement_id="stage1_guided_primary",
                decoder_id="graph_transformer",
                model_seed=seed,
                k=point["k"],
                prefix_sha256=point["prefix_sha256"],
                **identities,
            )
            artifacts.append(artifact)
    plan = make_plan(selected_block)
    verifier = RecordingVerifier() if verifier is None else verifier
    contract: dict[str, object] = {
        "ranking": ranking,
        "K_op": K_op,
        "deployable_capacity": capacity,
        "requirements": [{"direction": "at_least", "metric": "r2_pooled", "threshold": 0.0}],
        "model_seeds": seeds,
        "decoder_stochasticity": decoder_stochasticity,
        "resample_plan": plan,
        "artifact_verifier": verifier,
        "expected_artifact_verifier_identity_sha256": verifier.verifier_identity_sha256,
        "expected_service_manifest_identity_sha256": identities["service_manifest_identity_sha256"],
        "expected_service_plan_identity_sha256": identities["service_plan_identity_sha256"],
        "expected_stage1_guidance_identity_sha256": identities["stage1_guidance_identity_sha256"],
        "expected_ranking_sha256": ranking_sha,
        "expected_split_identity_sha256": identities["split_identity_sha256"],
        "expected_source_identity_sha256": identities["source_identity_sha256"],
        "expected_sealed_holdout_index_sha256": identities["sealed_holdout_index_sha256"],
        "expected_block_definition_sha256": plan["block_definition_sha256"],
        "expected_resample_plan_sha256": plan["resample_plan_sha256"],
        "expected_cross_bundle_scope_sha256": plan["cross_bundle_scope_sha256"],
        "expected_validation_time_axis_sha256": identities["validation_time_axis_sha256"],
    }
    context: dict[str, object] = {
        "artifacts": artifacts,
        "contract": contract,
        "true": true,
        "mask": mask,
        "reference": reference,
        "verifier": verifier,
    }
    refresh_independent_artifact_expectations(context)
    return context


def build(context: dict[str, object]) -> dict[str, object]:
    artifacts = context["artifacts"]
    contract = context["contract"]
    assert isinstance(artifacts, list) and isinstance(contract, dict)
    return producer.build_validation_curve_resample_package(artifacts, **contract)


def selector_arguments(bundle: Mapping[str, object]) -> dict[str, str]:
    resampling = bundle["resampling"]
    assert isinstance(resampling, dict)
    return {
        "expected_bundle_identity_sha256": bundle["bundle_identity_sha256"],
        "expected_service_manifest_identity_sha256": bundle["service_manifest_identity_sha256"],
        "expected_service_plan_identity_sha256": bundle["service_plan_identity_sha256"],
        "expected_stage1_guidance_identity_sha256": bundle["stage1_guidance_identity_sha256"],
        "expected_ranking_sha256": bundle["ranking_sha256"],
        "expected_split_identity_sha256": bundle["split_identity_sha256"],
        "expected_source_identity_sha256": bundle["source_identity_sha256"],
        "expected_sealed_holdout_index_sha256": bundle["sealed_holdout_index_sha256"],
        "expected_resample_plan_sha256": resampling["resample_plan_sha256"],
        "expected_evaluation_identity_collection_sha256": bundle[
            "ordered_evaluation_identity_collection_sha256"
        ],
    }  # type: ignore[return-value]


def test_happy_path_is_exact_selector_input_and_fully_recomputable() -> None:
    context = make_context()
    package = build(context)
    bundle = package["bundle"]
    evidence = package["construction_evidence"]
    assert isinstance(bundle, dict) and isinstance(evidence, dict)
    assert bundle["schema"] == minimum.INPUT_SCHEMA
    assert package["schema"] == producer.PACKAGE_SCHEMA
    assert [point["k"] for point in bundle["budget_points"]] == [1, 2, 3]
    assert set(bundle["budget_points"][0]["point_metrics"]) == set(producer.SERVICE_METRIC_NAMES)
    assert bundle["bootstrap_metric_tensor"]["shape"] == [59, 3, 1]
    assert evidence["bootstrap_all_service_metric_tensor"]["shape"] == [59, 3, 8]
    assert evidence["bootstrap_seed_metric_population_sd_tensor"]["shape"] == [59, 3, 8]
    assert evidence["primary_service_domain"] == producer.PRIMARY_SERVICE_DOMAIN
    assert (
        evidence["base_draw_schedule_sha256"]
        == context["contract"]["resample_plan"]["base_draw_schedule_sha256"]
    )
    assert (
        evidence["artifact_receipt_manifest_sha256"]
        == context["contract"]["expected_artifact_receipt_manifest_sha256"]
    )
    assert (
        evidence["artifact_verifier_identity_sha256"]
        == context["contract"]["expected_artifact_verifier_identity_sha256"]
    )
    assert evidence["metric_computation"] == {
        "coordinate_count": 6,
        "full_matrix_draw_materialization_count": 0,
        "legacy_service_metrics_main_loop_call_count": 0,
        "per_coordinate_bootstrap_sufficient_statistic_shape": [59, 4],
        "scheme": "time_multiplicity_per_node_sufficient_statistics_v1",
        "time_multiplicity_shape": [59, 6],
    }
    substitution_counts = [
        item["effective_observed_retained_substitution_count"]
        for item in evidence["resample_projection_records"][0]["ordered_budget_projections"]
    ]
    assert substitution_counts == sorted(substitution_counts)
    assert len(context["verifier"].calls) == 6  # type: ignore[union-attr]

    selection = minimum.select_minimum_sufficient_deployment(
        bundle,
        **selector_arguments(bundle),
    )
    minimum.verify_minimum_deployment_record(
        selection,
        bundle,
        **selector_arguments(bundle),
    )
    artifacts = context["artifacts"]
    contract = context["contract"]
    assert isinstance(artifacts, list) and isinstance(contract, dict)
    producer.verify_validation_curve_resample_package(
        package,
        artifacts,
        expected_bundle_identity_sha256=bundle["bundle_identity_sha256"],
        expected_construction_evidence_identity_sha256=evidence["evidence_identity_sha256"],
        **contract,
    )
    assert json.loads(producer.canonical_json_bytes(bundle)) == bundle


def test_point_metric_matches_existing_all_nodes_retained_truth_convention() -> None:
    context = make_context()
    package = build(context)
    bundle = package["bundle"]
    assert isinstance(bundle, dict)
    artifacts = context["artifacts"]
    true = context["true"]
    mask = context["mask"]
    reference = context["reference"]
    assert isinstance(artifacts, list)
    assert isinstance(true, np.ndarray) and isinstance(mask, np.ndarray)
    assert isinstance(reference, np.ndarray)
    seed_metrics: list[dict[str, float | int]] = []
    for artifact in artifacts[:2]:
        prediction = np.array(artifact["prediction_original"], copy=True)
        prediction[:, [0]] = np.where(mask[:, [0]], true[:, [0]], prediction[:, [0]])
        seed_metrics.append(
            service.service_metrics(true, prediction, reference, observation_mask=mask)
        )
    observed = bundle["budget_points"][0]["point_metrics"]
    for name in producer.SERVICE_METRIC_NAMES:
        expected = sum(float(item[name]) for item in seed_metrics) / len(seed_metrics)
        assert observed[name] == pytest.approx(expected, rel=0.0, abs=1e-14)


def test_seed_estimand_is_mean_of_nonlinear_metrics_not_mean_prediction() -> None:
    context = make_context()
    artifacts = context["artifacts"]
    assert isinstance(artifacts, list)
    true = context["true"]
    assert isinstance(true, np.ndarray)
    artifacts[0]["prediction_original"] = true + 3.0
    artifacts[1]["prediction_original"] = true - 1.0
    reseal_artifact(artifacts[0])
    reseal_artifact(artifacts[1])
    refresh_independent_artifact_expectations(context)
    bundle = build(context)["bundle"]
    assert isinstance(bundle, dict)
    metric_mean = bundle["budget_points"][0]["point_metrics"]["rmse_original"]

    mask = context["mask"]
    reference = context["reference"]
    assert isinstance(mask, np.ndarray) and isinstance(reference, np.ndarray)
    mean_prediction = true + 1.0
    mean_prediction[:, [0]] = np.where(mask[:, [0]], true[:, [0]], mean_prediction[:, [0]])
    metric_of_mean_prediction = service.service_metrics(
        true,
        mean_prediction,
        reference,
        observation_mask=mask,
    )["rmse_original"]
    assert metric_mean != pytest.approx(metric_of_mean_prediction)


@pytest.mark.parametrize("mutation", ["missing", "duplicate", "reordered"])
def test_complete_canonical_budget_seed_matrix_is_mandatory(mutation: str) -> None:
    context = make_context()
    artifacts = context["artifacts"]
    assert isinstance(artifacts, list)
    if mutation == "missing":
        artifacts.pop()
    elif mutation == "duplicate":
        artifacts[-1] = copy.deepcopy(artifacts[0])
    else:
        artifacts[0], artifacts[1] = artifacts[1], artifacts[0]
    with pytest.raises(producer.ResampleBundleError):
        build(context)


def test_scalar_summary_cannot_replace_observation_indexed_payload() -> None:
    context = make_context()
    artifacts = context["artifacts"]
    assert isinstance(artifacts, list)
    artifacts[0]["prediction_original"] = 0.95
    with pytest.raises(producer.ResampleBundleError, match="ndarray, not a summary"):
        build(context)


@pytest.mark.parametrize("reject,wrong", [(True, False), (False, True)])
def test_every_artifact_requires_successful_independent_verifier(
    reject: bool,
    wrong: bool,
) -> None:
    verifier = RecordingVerifier(
        reject=reject,
        returned_identity=digest("wrong-artifact") if wrong else None,
    )
    context = make_context(verifier=verifier)
    with pytest.raises(producer.ResampleBundleError, match="verifier"):
        build(context)


def test_content_mutation_and_outer_rehash_cannot_bypass_independent_identity() -> None:
    context = make_context()
    artifacts = context["artifacts"]
    assert isinstance(artifacts, list)
    prediction = artifacts[0]["prediction_original"]
    assert isinstance(prediction, np.ndarray)
    prediction[0, 0] += 1.0
    reseal_artifact(artifacts[0])
    with pytest.raises(producer.ResampleBundleError, match="independent expectation"):
        build(context)


def test_refreshed_metadata_expectation_and_echo_verifier_cannot_replace_external_receipt() -> None:
    context = make_context()
    artifacts = context["artifacts"]
    verifier = context["verifier"]
    assert isinstance(artifacts, list) and isinstance(verifier, RecordingVerifier)
    prediction = artifacts[0]["prediction_original"]
    assert isinstance(prediction, np.ndarray)
    prediction[0, 0] += 2.0
    reseal_artifact(artifacts[0])
    # Simulate the exact attack: derive new "expected" identities from altered
    # metadata and use an echo verifier, while the independently pinned receipt
    # manifest remains frozen.
    refresh_independent_artifact_expectations(context, refresh_receipt_manifest=False)
    with pytest.raises(producer.ResampleBundleError, match="receipt coordinate or identity"):
        build(context)
    assert verifier.calls == []


def test_verifier_implementation_identity_is_independently_bound() -> None:
    context = make_context()
    verifier = context["verifier"]
    assert isinstance(verifier, RecordingVerifier)
    verifier.verifier_identity_sha256 = digest("unreviewed-verifier")
    with pytest.raises(producer.ResampleBundleError, match="verifier receipt"):
        build(context)


@pytest.mark.parametrize(
    ("field", "value"),
    [("k", True), ("model_seed", 3.0), ("external_receipt_sha256", 1.0)],
)
def test_external_receipt_manifest_rejects_bool_int_float_aliases(
    field: str,
    value: object,
) -> None:
    context = make_context()
    contract = context["contract"]
    assert isinstance(contract, dict)
    manifest = copy.deepcopy(contract["artifact_receipt_manifest"])
    manifest["ordered_receipts"][0][field] = value
    body = dict(manifest)
    body.pop("manifest_identity_sha256")
    manifest["manifest_identity_sha256"] = producer.canonical_sha256(
        {"domain": producer.ARTIFACT_RECEIPT_MANIFEST_DOMAIN, "manifest": body}
    )
    contract["artifact_receipt_manifest"] = manifest
    contract["expected_artifact_receipt_manifest_sha256"] = manifest["manifest_identity_sha256"]
    with pytest.raises(producer.ResampleBundleError):
        build(context)


def test_external_receipt_identity_cannot_be_reused_across_artifacts() -> None:
    context = make_context()
    contract = context["contract"]
    assert isinstance(contract, dict)
    manifest = copy.deepcopy(contract["artifact_receipt_manifest"])
    receipts = manifest["ordered_receipts"]
    receipts[1]["external_receipt_sha256"] = receipts[0]["external_receipt_sha256"]
    body = dict(manifest)
    body.pop("manifest_identity_sha256")
    manifest["manifest_identity_sha256"] = producer.canonical_sha256(
        {"domain": producer.ARTIFACT_RECEIPT_MANIFEST_DOMAIN, "manifest": body}
    )
    contract["artifact_receipt_manifest"] = manifest
    contract["expected_artifact_receipt_manifest_sha256"] = manifest["manifest_identity_sha256"]
    with pytest.raises(producer.ResampleBundleError, match="receipt identities must be unique"):
        build(context)


def test_mixed_decoder_bundle_is_rejected_even_when_resealed() -> None:
    context = make_context()
    artifacts = context["artifacts"]
    assert isinstance(artifacts, list)
    metadata = artifacts[-1]["metadata"]
    assert isinstance(metadata, dict)
    metadata["decoder_id"] = "different_decoder"
    reseal_artifact(artifacts[-1])
    refresh_independent_artifact_expectations(context)
    with pytest.raises(producer.ResampleBundleError, match="mix scale, placement, or decoder"):
        build(context)


@pytest.mark.parametrize("protected", ["future/payload", "nested-test-payload", "raw_holdout"])
def test_recursive_protected_partition_tokens_are_rejected_even_if_resealed(
    protected: str,
) -> None:
    context = make_context()
    artifacts = context["artifacts"]
    assert isinstance(artifacts, list)
    for artifact in artifacts:
        metadata = artifact["metadata"]
        assert isinstance(metadata, dict)
        metadata["decoder_id"] = protected
        reseal_artifact(artifact)
    refresh_independent_artifact_expectations(context)
    with pytest.raises(producer.ResampleBundleError, match="protected partition token"):
        build(context)


def test_only_sealed_holdout_hash_is_allowed_and_independently_bound() -> None:
    context = make_context()
    package = build(context)
    assert package["bundle"]["sealed_holdout_index_sha256"] == digest("sealed-holdout")
    contract = context["contract"]
    assert isinstance(contract, dict)
    contract["expected_sealed_holdout_index_sha256"] = digest("other-sealed-holdout")
    with pytest.raises(producer.ResampleBundleError):
        build(context)


def test_plan_rehash_cannot_bypass_independent_plan_or_block_expectation() -> None:
    context = make_context()
    contract = context["contract"]
    assert isinstance(contract, dict)
    plan = copy.deepcopy(contract["resample_plan"])
    assert isinstance(plan, dict)
    block = plan["block_definition"]
    assert isinstance(block, dict)
    block["time_block_length"] = 3
    block["valid_time_block_starts"] = list(range(4))
    block["valid_time_block_starts_sha256"] = producer.index_sha256(
        list(range(4)),
        domain="stage2_validation_valid_time_block_starts_v1",
    )
    contract["resample_plan"] = reseal_plan(plan)
    with pytest.raises(producer.ResampleBundleError, match="independent expectation"):
        build(context)


def test_two_decoder_bundles_share_plan_and_exact_replicate_ids() -> None:
    first = make_context()
    first_package = build(first)
    second = make_context()
    artifacts = second["artifacts"]
    assert isinstance(artifacts, list)
    for artifact in artifacts:
        metadata = artifact["metadata"]
        assert isinstance(metadata, dict)
        metadata["decoder_id"] = "second_graph_transformer"
        reseal_artifact(artifact)
    refresh_independent_artifact_expectations(second)
    second_package = build(second)
    first_ids = first_package["bundle"]["resampling"]["replicate_ids"]
    second_ids = second_package["bundle"]["resampling"]["replicate_ids"]
    assert first_ids == second_ids
    first_records = first_package["construction_evidence"]["resample_projection_records"]
    second_records = second_package["construction_evidence"]["resample_projection_records"]
    assert first_records == second_records


def test_changed_draw_seed_cannot_reuse_a_claimed_cross_bundle_scope() -> None:
    context = make_context()
    contract = context["contract"]
    assert isinstance(contract, dict)
    original = contract["resample_plan"]
    assert isinstance(original, dict)
    attacked = copy.deepcopy(original)
    attacked["root_seed"] += 1
    attacked.pop("resample_plan_sha256")
    # Preserve the old schedule/scope claims and rehash the outer plan, exactly
    # modelling two different draw schedules presented as one paired scope.
    attacked["resample_plan_sha256"] = producer.canonical_sha256(attacked)
    contract["resample_plan"] = attacked
    contract["expected_resample_plan_sha256"] = attacked["resample_plan_sha256"]
    with pytest.raises(producer.ResampleBundleError, match="base-draw schedule"):
        build(context)


def test_legitimate_new_draw_schedule_requires_a_new_independent_pairing_scope() -> None:
    context = make_context()
    contract = context["contract"]
    assert isinstance(contract, dict)
    changed = copy.deepcopy(contract["resample_plan"])
    assert isinstance(changed, dict)
    changed["root_seed"] += 1
    changed = reseal_plan(changed)
    contract["resample_plan"] = changed
    contract["expected_resample_plan_sha256"] = changed["resample_plan_sha256"]
    # The independent common-scope expectation is deliberately left unchanged.
    with pytest.raises(producer.ResampleBundleError, match="cross-bundle resample scope"):
        build(context)


@pytest.mark.parametrize("block", [spatial_block(), spatial_block(spatiotemporal=True)])
def test_spatial_draw_is_identical_across_budgets_and_multiplicity_is_explicit(
    block: dict[str, object],
) -> None:
    context = make_context(block=copy.deepcopy(block))
    package = build(context)
    evidence = package["construction_evidence"]
    assert evidence["spatial_repeated_node_weighting"] == (producer.SPATIAL_REPEATED_NODE_WEIGHTING)
    first_replicate = evidence["resample_projection_records"][0]
    projections = first_replicate["ordered_budget_projections"]
    assert len({item["projected_time_draw_sha256"] for item in projections}) == 1
    assert len({item["projected_target_node_draw_sha256"] for item in projections}) == 1
    assert all(item["effective_target_node_draw_count"] == 4 for item in projections)


def test_spatial_duplicate_weighting_matches_explicit_column_materialization() -> None:
    context = make_context(block=spatial_block())
    package = build(context)
    evidence = package["construction_evidence"]
    base_draw = evidence["resample_projection_records"][0]["base_draw"]
    clusters = base_draw["spatial_cluster_draws"]
    labels = [0, 0, 1, 1]
    node_draw = np.asarray(
        [node for cluster in clusters for node, label in enumerate(labels) if label == cluster],
        dtype=np.int64,
    )
    true = context["true"]
    mask = context["mask"]
    reference = context["reference"]
    artifacts = context["artifacts"]
    assert isinstance(true, np.ndarray) and isinstance(mask, np.ndarray)
    assert isinstance(reference, np.ndarray) and isinstance(artifacts, list)
    per_seed: list[float] = []
    for artifact in artifacts[:2]:
        prediction = np.array(artifact["prediction_original"], copy=True)
        prediction[:, [0]] = np.where(mask[:, [0]], true[:, [0]], prediction[:, [0]])
        materialized = service.service_metrics(
            true[:, node_draw],
            prediction[:, node_draw],
            reference[node_draw],
            observation_mask=mask[:, node_draw],
        )
        per_seed.append(float(materialized["r2_pooled"]))
    expected = sum(per_seed) / len(per_seed)
    observed = package["bundle"]["bootstrap_metric_tensor"]["values"][0][0][0]
    assert observed == pytest.approx(expected, rel=0.0, abs=1e-14)


@pytest.mark.parametrize(
    "block",
    [
        time_block(),
        spatial_block(),
        spatial_block(spatiotemporal=True),
    ],
    ids=["time", "space", "space-time"],
)
def test_sufficient_statistics_match_full_materialization_for_all_eight_metrics(
    block: dict[str, object],
) -> None:
    context = make_context(block=copy.deepcopy(block))
    package = build(context)
    bundle = package["bundle"]
    evidence = package["construction_evidence"]
    contract = context["contract"]
    artifacts = context["artifacts"]
    true = context["true"]
    mask = context["mask"]
    reference = context["reference"]
    assert isinstance(contract, dict) and isinstance(artifacts, list)
    assert isinstance(true, np.ndarray) and isinstance(mask, np.ndarray)
    assert isinstance(reference, np.ndarray)
    plan = contract["resample_plan"]
    assert isinstance(plan, dict)
    frozen_block = plan["block_definition"]
    assert isinstance(frozen_block, dict)
    ranking = contract["ranking"]
    seeds = contract["model_seeds"]
    assert isinstance(ranking, list) and isinstance(seeds, list)
    artifact_by_coordinate = {
        (artifact["metadata"]["k"], artifact["metadata"]["model_seed"]): artifact
        for artifact in artifacts
    }

    # Point estimates: all budgets, all metrics, seed-metric then ensemble mean.
    for budget_index, point in enumerate(bundle["budget_points"]):
        per_seed: list[dict[str, float | int]] = []
        for seed in seeds:
            artifact = artifact_by_coordinate[(point["k"], seed)]
            prediction = np.array(artifact["prediction_original"], copy=True)
            retained = np.asarray(ranking[: point["k"]], dtype=np.int64)
            prediction[:, retained] = np.where(
                mask[:, retained], true[:, retained], prediction[:, retained]
            )
            per_seed.append(
                service.service_metrics(true, prediction, reference, observation_mask=mask)
            )
        for metric_name in producer.SERVICE_METRIC_NAMES:
            expected = math.fsum(float(item[metric_name]) for item in per_seed) / len(seeds)
            assert point["point_metrics"][metric_name] == pytest.approx(
                expected, rel=1e-12, abs=1e-12
            ), (budget_index, metric_name)

    # Bootstrap estimates: repeated time and node indices are explicitly
    # materialized only in this oracle test, including missing observations.
    for replicate_index in (0, 1, 58):
        record = evidence["resample_projection_records"][replicate_index]
        base = record["base_draw"]
        starts = base["time_block_starts"]
        if starts is None:
            time_draw = np.arange(true.shape[0], dtype=np.int64)
        else:
            length = frozen_block["time_block_length"]
            assert isinstance(length, int)
            time_draw = np.asarray(
                [start + offset for start in starts for offset in range(length)][: true.shape[0]],
                dtype=np.int64,
            )
        clusters = base["spatial_cluster_draws"]
        if clusters is None:
            node_draw = np.arange(true.shape[1], dtype=np.int64)
        else:
            labels = frozen_block["spatial_cluster_labels"]
            assert isinstance(labels, list)
            node_draw = np.asarray(
                [
                    node
                    for cluster in clusters
                    for node, label in enumerate(labels)
                    if label == cluster
                ],
                dtype=np.int64,
            )
        for budget_index, point in enumerate(bundle["budget_points"]):
            per_seed = []
            for seed in seeds:
                artifact = artifact_by_coordinate[(point["k"], seed)]
                prediction = np.array(artifact["prediction_original"], copy=True)
                retained = np.asarray(ranking[: point["k"]], dtype=np.int64)
                prediction[:, retained] = np.where(
                    mask[:, retained], true[:, retained], prediction[:, retained]
                )
                ix = np.ix_(time_draw, node_draw)
                per_seed.append(
                    service.service_metrics(
                        true[ix],
                        prediction[ix],
                        reference[node_draw],
                        observation_mask=mask[ix],
                    )
                )
            observed_all = evidence["bootstrap_all_service_metric_tensor"]["values"][
                replicate_index
            ][budget_index]
            observed_sd = evidence["bootstrap_seed_metric_population_sd_tensor"]["values"][
                replicate_index
            ][budget_index]
            for metric_index, metric_name in enumerate(producer.SERVICE_METRIC_NAMES):
                seed_values = [float(item[metric_name]) for item in per_seed]
                expected_mean = math.fsum(seed_values) / len(seed_values)
                expected_sd = math.sqrt(
                    math.fsum((value - expected_mean) ** 2 for value in seed_values)
                    / len(seed_values)
                )
                assert observed_all[metric_index] == pytest.approx(
                    expected_mean, rel=1e-12, abs=1e-12
                )
                assert observed_sd[metric_index] == pytest.approx(expected_sd, rel=1e-12, abs=1e-12)


def test_production_path_never_uses_legacy_full_matrix_draw_indexing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context = make_context(block=spatial_block(spatiotemporal=True))

    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("legacy full-matrix draw path was called")

    monkeypatch.setattr(producer, "_service_metrics", forbidden)
    monkeypatch.setattr(producer.np, "ix_", forbidden)
    package = build(context)
    evidence = package["construction_evidence"]
    assert evidence["metric_computation"]["full_matrix_draw_materialization_count"] == 0
    assert evidence["metric_computation"]["legacy_service_metrics_main_loop_call_count"] == 0


def test_sufficient_statistic_benchmark_count_is_r_plus_point_per_coordinate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context = make_context()
    original = producer._metrics_from_sufficient_statistics
    call_shapes: list[tuple[int, ...]] = []

    def counted(*args: np.ndarray, **kwargs: np.ndarray) -> dict[str, float]:
        call_shapes.append(args[0].shape)
        return original(*args, **kwargs)

    monkeypatch.setattr(producer, "_metrics_from_sufficient_statistics", counted)
    package = build(context)
    evidence = package["construction_evidence"]
    coordinate_count = evidence["metric_computation"]["coordinate_count"]
    replicate_count = package["bundle"]["resampling"]["replicate_count"]
    assert len(call_shapes) == coordinate_count * (replicate_count + 1)
    assert set(call_shapes) == {(4,)}


def test_spatial_definition_must_be_training_frozen_and_exactly_one_draw_per_cluster() -> None:
    context = make_context(block=spatial_block())
    contract = context["contract"]
    assert isinstance(contract, dict)
    plan = copy.deepcopy(contract["resample_plan"])
    assert isinstance(plan, dict)
    block = plan["block_definition"]
    assert isinstance(block, dict)
    block["definition_source_partition"] = "validation"
    mutated = reseal_plan(plan)
    contract["resample_plan"] = mutated
    contract["expected_block_definition_sha256"] = mutated["block_definition_sha256"]
    contract["expected_resample_plan_sha256"] = mutated["resample_plan_sha256"]
    with pytest.raises(producer.ResampleBundleError, match="training only"):
        build(context)

    context = make_context(block=spatial_block())
    contract = context["contract"]
    assert isinstance(contract, dict)
    plan = copy.deepcopy(contract["resample_plan"])
    block = plan["block_definition"]
    block["spatial_base_draw_count"] = 3
    mutated = reseal_plan(plan)
    contract["resample_plan"] = mutated
    contract["expected_block_definition_sha256"] = mutated["block_definition_sha256"]
    contract["expected_resample_plan_sha256"] = mutated["resample_plan_sha256"]
    with pytest.raises(producer.ResampleBundleError, match="exactly one sample"):
        build(context)


def test_moving_time_blocks_never_wrap_endpoint_and_invalid_wrap_start_is_rejected() -> None:
    context = make_context()
    package = build(context)
    records = package["construction_evidence"]["resample_projection_records"]
    assert all(
        0 <= start <= 4 for record in records for start in record["base_draw"]["time_block_starts"]
    )

    context = make_context()
    contract = context["contract"]
    assert isinstance(contract, dict)
    plan = copy.deepcopy(contract["resample_plan"])
    assert isinstance(plan, dict)
    block = plan["block_definition"]
    assert isinstance(block, dict)
    # With T=6 and L=2, start=5 would create the forbidden endpoint wrap.
    block["valid_time_block_starts"] = [5]
    block["valid_time_block_starts_sha256"] = producer.index_sha256(
        [5],
        domain="stage2_validation_valid_time_block_starts_v1",
    )
    mutated = reseal_plan(plan)
    contract["resample_plan"] = mutated
    contract["expected_block_definition_sha256"] = mutated["block_definition_sha256"]
    contract["expected_resample_plan_sha256"] = mutated["resample_plan_sha256"]
    with pytest.raises(producer.ResampleBundleError, match="no-wrap"):
        build(context)


def test_valid_time_starts_and_time_axis_are_independently_bound() -> None:
    context = make_context()
    contract = context["contract"]
    assert isinstance(contract, dict)
    contract["expected_validation_time_axis_sha256"] = digest("different-time-axis")
    with pytest.raises(producer.ResampleBundleError, match="time.axis"):
        build(context)


def test_time_axis_internal_gap_excludes_every_crossing_block_start() -> None:
    block = time_block(ordered_time_ticks=[0, 1, 2, 4, 5, 6])
    assert block["valid_time_block_starts"] == [0, 1, 3, 4]
    context = make_context(block=block)
    package = build(context)
    records = package["construction_evidence"]["resample_projection_records"]
    assert all(
        start in {0, 1, 3, 4}
        for record in records
        for start in record["base_draw"]["time_block_starts"]
    )

    contract = context["contract"]
    assert isinstance(contract, dict)
    attacked = copy.deepcopy(contract["resample_plan"])
    attacked_block = attacked["block_definition"]
    assert isinstance(attacked_block, dict)
    attacked_block["valid_time_block_starts"] = [0, 1, 2, 3, 4]
    attacked_block["valid_time_block_starts_sha256"] = producer.index_sha256(
        [0, 1, 2, 3, 4],
        domain="stage2_validation_valid_time_block_starts_v1",
    )
    attacked = reseal_plan(attacked)
    contract["resample_plan"] = attacked
    contract["expected_block_definition_sha256"] = attacked["block_definition_sha256"]
    contract["expected_resample_plan_sha256"] = attacked["resample_plan_sha256"]
    contract["expected_cross_bundle_scope_sha256"] = attacked["cross_bundle_scope_sha256"]
    with pytest.raises(producer.ResampleBundleError, match="internally contiguous"):
        build(context)


def test_time_axis_segment_labels_are_recomputed_not_trusted() -> None:
    context = make_context(block=time_block(ordered_time_ticks=[0, 1, 2, 4, 5, 6]))
    contract = context["contract"]
    assert isinstance(contract, dict)
    attacked = copy.deepcopy(contract["resample_plan"])
    attacked_block = attacked["block_definition"]
    assert isinstance(attacked_block, dict)
    axis = attacked_block["validation_time_axis_structure"]
    assert isinstance(axis, dict)
    axis["contiguous_segment_ids"] = [0, 0, 0, 0, 0, 0]
    attacked = reseal_plan(attacked)
    contract["resample_plan"] = attacked
    contract["expected_block_definition_sha256"] = attacked["block_definition_sha256"]
    contract["expected_resample_plan_sha256"] = attacked["resample_plan_sha256"]
    contract["expected_cross_bundle_scope_sha256"] = attacked["cross_bundle_scope_sha256"]
    with pytest.raises(producer.ResampleBundleError, match="segments differ"):
        build(context)


@pytest.mark.parametrize(
    ("field", "value"),
    [("ordered_time_ticks", [False, 1, 2, 3, 4, 5]), ("nominal_step", 1.0)],
)
def test_time_axis_rejects_bool_and_float_integer_aliases(
    field: str,
    value: object,
) -> None:
    context = make_context()
    contract = context["contract"]
    assert isinstance(contract, dict)
    attacked = copy.deepcopy(contract["resample_plan"])
    attacked_block = attacked["block_definition"]
    assert isinstance(attacked_block, dict)
    axis = attacked_block["validation_time_axis_structure"]
    assert isinstance(axis, dict)
    axis[field] = value
    attacked = reseal_plan(attacked)
    contract["resample_plan"] = attacked
    contract["expected_block_definition_sha256"] = attacked["block_definition_sha256"]
    contract["expected_resample_plan_sha256"] = attacked["resample_plan_sha256"]
    contract["expected_cross_bundle_scope_sha256"] = attacked["cross_bundle_scope_sha256"]
    with pytest.raises(producer.ResampleBundleError):
        build(context)


def test_seed_dispersion_is_reported_but_never_becomes_replicate_axis() -> None:
    context = make_context()
    package = build(context)
    bundle = package["bundle"]
    evidence = package["construction_evidence"]
    assert bundle["resampling"]["seed_estimand"] == producer.SEED_ESTIMAND
    assert bundle["resampling"]["replicate_count"] == 59
    assert evidence["decoder_stochasticity"] == producer.STOCHASTIC_DECODER
    assert evidence["model_seed_order"] == [3, 7]
    assert evidence["seed_dispersion_estimand"] == producer.SEED_DISPERSION_ESTIMAND
    assert evidence["seed_dispersion_applicability"] == producer.SEED_DISPERSION_ESTIMAND
    assert evidence["seed_dispersion_values_are_structural_zero"] is False
    assert any(
        value > 0.0
        for point in evidence["point_seed_metric_population_sd"]
        for value in point["metrics"].values()
    )


def test_deterministic_decoder_uses_one_canonical_run_without_fake_seed_replication() -> None:
    context = make_context(decoder_stochasticity=producer.DETERMINISTIC_DECODER)
    package = build(context)
    bundle = package["bundle"]
    evidence = package["construction_evidence"]
    assert evidence["decoder_stochasticity"] == producer.DETERMINISTIC_DECODER
    assert evidence["model_seed_order"] == [0]
    assert evidence["seed_dispersion_applicability"] == producer.DETERMINISTIC_DISPERSION
    assert evidence["seed_dispersion_estimand"] == producer.DETERMINISTIC_DISPERSION
    assert evidence["seed_dispersion_values_are_structural_zero"] is True
    assert evidence["model_run_coordinate_semantics"] == (
        "model_seed_is_schema_coordinate_only_not_a_random_repeat"
    )
    assert evidence["selector_seed_estimand_bridge"] == (
        "fixed_seed_ensemble_mean_is_the_singleton_deterministic_run;"
        "the_model_run_axis_is_not_a_bootstrap_axis"
    )
    assert len(context["artifacts"]) == len(bundle["budget_points"])
    assert all(
        value == 0.0
        for point in evidence["point_seed_metric_population_sd"]
        for value in point["metrics"].values()
    )
    assert all(
        value == 0.0
        for replicate in evidence["bootstrap_seed_metric_population_sd_tensor"]["values"]
        for budget in replicate
        for value in budget
    )
    # The frozen selector field means only that model runs are never bootstrap
    # replicates.  For this explicit mode its mean is the singleton run itself.
    assert bundle["resampling"]["seed_estimand"] == minimum.SEED_ESTIMAND
    selection = minimum.select_minimum_sufficient_deployment(
        bundle,
        **selector_arguments(bundle),
    )
    assert selection["schema"] == minimum.OUTPUT_SCHEMA


@pytest.mark.parametrize(
    ("mode", "seeds", "message"),
    [
        (producer.STOCHASTIC_DECODER, [0], "at least two seeds"),
        (producer.DETERMINISTIC_DECODER, [0, 1], "exactly one canonical run"),
        ("unspecified", [0, 1], "explicit supported contract"),
    ],
)
def test_decoder_stochasticity_cannot_be_silently_inferred_or_faked(
    mode: str,
    seeds: list[int],
    message: str,
) -> None:
    context = make_context()
    contract = context["contract"]
    assert isinstance(contract, dict)
    contract["decoder_stochasticity"] = mode
    contract["model_seeds"] = seeds
    with pytest.raises(producer.ResampleBundleError, match=message):
        build(context)


def test_raw_nonmonotone_service_curve_and_tensor_are_not_calibrated() -> None:
    context = make_context()
    artifacts = context["artifacts"]
    true = context["true"]
    assert isinstance(artifacts, list) and isinstance(true, np.ndarray)
    # Make the middle formal budget intentionally much worse than both neighbours.
    for artifact in artifacts[2:4]:
        artifact["prediction_original"] = true + 25.0
        reseal_artifact(artifact)
    refresh_independent_artifact_expectations(context)
    bundle = build(context)["bundle"]
    point_r2 = [point["point_metrics"]["r2_pooled"] for point in bundle["budget_points"]]
    replicate_r2 = [cell[0] for cell in bundle["bootstrap_metric_tensor"]["values"][0]]
    assert point_r2[1] < point_r2[0] and point_r2[1] < point_r2[2]
    assert replicate_r2[1] < replicate_r2[0] and replicate_r2[1] < replicate_r2[2]


def test_insufficient_replicates_bool_alias_and_nonfinite_values_fail_closed() -> None:
    context = make_context()
    contract = context["contract"]
    assert isinstance(contract, dict)
    contract["K_op"] = True
    with pytest.raises(producer.ResampleBundleError):
        build(context)

    context = make_context()
    contract = context["contract"]
    assert isinstance(contract, dict)
    plan = make_plan(time_block(), replicate_count=58)
    contract["resample_plan"] = plan
    contract["expected_block_definition_sha256"] = plan["block_definition_sha256"]
    contract["expected_resample_plan_sha256"] = plan["resample_plan_sha256"]
    with pytest.raises(producer.ResampleBundleError, match="insufficient"):
        build(context)

    context = make_context()
    artifacts = context["artifacts"]
    assert isinstance(artifacts, list)
    prediction = artifacts[0]["prediction_original"]
    assert isinstance(prediction, np.ndarray)
    prediction[0, 0] = np.inf
    with pytest.raises(producer.ResampleBundleError, match="non-finite"):
        build(context)


@pytest.mark.parametrize(
    ("field", "value"),
    [("root_seed", True), ("root_seed", 20260911.0), ("replicate_count", 59.0)],
)
def test_resample_schedule_rejects_bool_and_float_integer_aliases(
    field: str,
    value: object,
) -> None:
    context = make_context()
    contract = context["contract"]
    assert isinstance(contract, dict)
    attacked = copy.deepcopy(contract["resample_plan"])
    attacked[field] = value
    attacked.pop("resample_plan_sha256")
    attacked["resample_plan_sha256"] = producer.canonical_sha256(attacked)
    contract["resample_plan"] = attacked
    contract["expected_resample_plan_sha256"] = attacked["resample_plan_sha256"]
    with pytest.raises(producer.ResampleBundleError):
        build(context)


def test_masked_nonfinite_truth_is_canonicalized_but_observed_nonfinite_truth_fails() -> None:
    context = make_context()
    artifacts = context["artifacts"]
    assert isinstance(artifacts, list)
    # This cell is absent under the mask; its payload bits are not scientific content.
    for artifact in artifacts:
        truth = artifact["true_original"]
        assert isinstance(truth, np.ndarray)
        truth[1, 3] = np.nan
        reseal_artifact(artifact)
    refresh_independent_artifact_expectations(context)
    build(context)

    context = make_context()
    artifacts = context["artifacts"]
    assert isinstance(artifacts, list)
    truth = artifacts[0]["true_original"]
    assert isinstance(truth, np.ndarray)
    truth[0, 0] = np.nan
    with pytest.raises(producer.ResampleBundleError, match="observed validation truth"):
        build(context)


def test_verifier_cannot_mutate_snapshotted_payload_used_by_builder() -> None:
    context = make_context()
    artifacts = context["artifacts"]
    assert isinstance(artifacts, list)
    original_prediction = np.array(artifacts[0]["prediction_original"], copy=True)

    class MutatingVerifier(RecordingVerifier):
        def __call__(
            self,
            metadata: Mapping[str, object],
            payloads: Mapping[str, np.ndarray],
            expected_receipt: Mapping[str, object],
        ) -> Mapping[str, object]:
            artifacts[0]["prediction_original"][...] = 9999.0
            return super().__call__(metadata, payloads, expected_receipt)

    contract = context["contract"]
    assert isinstance(contract, dict)
    contract["artifact_verifier"] = MutatingVerifier()
    package = build(context)
    first_metric = package["bundle"]["budget_points"][0]["point_metrics"]["rmse_original"]

    clean = make_context()
    clean_artifacts = clean["artifacts"]
    assert isinstance(clean_artifacts, list)
    clean_artifacts[0]["prediction_original"] = original_prediction
    reseal_artifact(clean_artifacts[0])
    refresh_independent_artifact_expectations(clean)
    clean_metric = build(clean)["bundle"]["budget_points"][0]["point_metrics"]["rmse_original"]
    assert first_metric == clean_metric


def test_bundle_and_evidence_verifiers_reject_resealed_tampering() -> None:
    context = make_context()
    package = build(context)
    tampered = copy.deepcopy(package)
    bundle = tampered["bundle"]
    evidence = tampered["construction_evidence"]
    bundle["budget_points"][0]["point_metrics"]["r2_pooled"] -= 0.1
    bundle.pop("bundle_identity_sha256")
    bundle["bundle_identity_sha256"] = producer.canonical_sha256(bundle)
    evidence["bundle_identity_sha256"] = bundle["bundle_identity_sha256"]
    evidence.pop("evidence_identity_sha256")
    evidence["evidence_identity_sha256"] = producer.canonical_sha256(evidence)
    artifacts = context["artifacts"]
    contract = context["contract"]
    assert isinstance(artifacts, list) and isinstance(contract, dict)
    with pytest.raises(producer.ResampleBundleError):
        producer.verify_validation_curve_resample_package(
            tampered,
            artifacts,
            expected_bundle_identity_sha256=package["bundle"]["bundle_identity_sha256"],
            expected_construction_evidence_identity_sha256=package["construction_evidence"][
                "evidence_identity_sha256"
            ],
            **contract,
        )


def test_default_entry_is_canonical_zero_action(capsys: pytest.CaptureFixture[str]) -> None:
    plan = producer.default_local_plan()
    assert plan == {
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
    producer.main()
    assert capsys.readouterr().out == producer.canonical_json_bytes(plan).decode("utf-8") + "\n"
