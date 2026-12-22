from __future__ import annotations

import hashlib
import weakref
from dataclasses import replace

import numpy as np
import pytest

from scripts.revision import stage2_validation_curve_resample_bundle as core
from scripts.revision import stage2_validation_curve_resample_shards as sharding


def synthetic_context(stochasticity: str):
    def identity(label):
        return hashlib.sha256(label.encode("ascii")).hexdigest()

    ranking = [0, 1, 2, 3]
    seeds = [0] if stochasticity == core.DETERMINISTIC_DECODER else [3, 7]
    points = core.formal_budget_grid(ranking, K_op=2, deployable_capacity=3)
    true = np.asarray([
        [1, 2, 4, 8], [2, 3, 5, 9], [3, 5, 7, 10],
        [4, 7, 9, 12], [6, 8, 12, 14], [7, 10, 13, 16],
    ], dtype="<f8")
    mask = np.ones_like(true, dtype=bool)
    mask[1, 3] = False
    reference = np.asarray([2.5, 4.0, 6.0, 9.0], dtype="<f8")
    axis = core.make_validation_time_axis_structure(list(range(6)), nominal_step=1)
    block = {
        "definition_source_partition": "training",
        "n_nodes": 4,
        "resampling_unit": "spatiotemporal_blocks",
        "schema": core.BLOCK_DEFINITION_SCHEMA,
        "scheme": "paired_spatiotemporal_block_bootstrap",
        "spatial_base_draw_count": 2,
        "spatial_cluster_expansion_order": core.SPATIAL_EXPANSION_ORDER,
        "spatial_cluster_labels": [0, 0, 1, 1],
        "spatial_repeated_node_weighting": core.SPATIAL_REPEATED_NODE_WEIGHTING,
        "time_block_construction": core.TIME_BLOCK_CONSTRUCTION,
        "time_block_length": 2,
        "training_partition_identity_sha256": identity("synthetic_training"),
        "validation_time_axis_sha256": axis["identity_sha256"],
        "validation_time_axis_structure": axis,
        "validation_observation_count": 6,
        "valid_time_block_starts": list(range(5)),
        "valid_time_block_starts_sha256": core.index_sha256(
            list(range(5)), domain="stage2_validation_valid_time_block_starts_v1"
        ),
        "valid_time_block_starts_source": core.VALID_TIME_STARTS_SOURCE,
    }
    plan = core.seal_resample_plan({
        "block_definition": block,
        "block_definition_sha256": core.canonical_sha256(block),
        "generator": core.GENERATOR,
        "paired_across_all_budgets": True,
        "paired_across_bundles": True,
        "partition": "validation",
        "replicate_count": 639,
        "root_seed": 20260912,
        "schema": core.RESAMPLE_PLAN_SCHEMA,
    })
    shared = {
        name: identity("synthetic_" + name)
        for name in (
            "service_manifest_identity_sha256", "service_plan_identity_sha256",
            "stage1_guidance_identity_sha256", "split_identity_sha256",
            "source_identity_sha256", "sealed_holdout_index_sha256",
        )
    }
    shared["ranking_sha256"] = core.index_sha256(ranking, domain=core.COMPLETE_RANKING_DOMAIN)
    shared["validation_time_axis_sha256"] = axis["identity_sha256"]
    artifacts = []
    for point in points:
        for seed in seeds:
            error = 0.16 * (4 - point["k"]) + 0.03 * (seed == 7)
            artifacts.append(core.make_validation_prediction_artifact(
                true_original=true,
                prediction_original=true + error * np.asarray([1.0, -1.0, 1.5, -0.5]),
                observation_mask=mask,
                training_reference_mean_original=reference,
                scale_id="synthetic_scale",
                placement_id="stage1_guided_primary",
                decoder_id="synthetic_decoder",
                model_seed=seed,
                k=point["k"],
                prefix_sha256=point["prefix_sha256"],
                **shared,
            ))
    expected = {
        (item["metadata"]["k"], item["metadata"]["model_seed"]):
        item["metadata"]["artifact_identity_sha256"] for item in artifacts
    }
    verifier_identity = identity("synthetic_verifier")
    receipts = core.seal_artifact_receipt_manifest([
        {
            "artifact_identity_sha256": digest,
            "external_receipt_sha256": identity("synthetic_receipt_" + digest),
            "k": k,
            "model_seed": seed,
        }
        for (k, seed), digest in expected.items()
    ], verifier_identity_sha256=verifier_identity)

    def verifier(metadata, payloads, receipt):
        return {
            "schema": core.ARTIFACT_VERIFIER_RECEIPT_SCHEMA,
            "artifact_identity_sha256": metadata["artifact_identity_sha256"],
            "external_receipt_sha256": receipt["external_receipt_sha256"],
            "verifier_identity_sha256": verifier_identity,
        }

    contract = {
        "ranking": ranking, "K_op": 2, "deployable_capacity": 3,
        "requirements": [
            {"direction": "at_least", "metric": "r2_pooled", "threshold": 0.99},
            {"direction": "at_most", "metric": "negative_r2_fraction", "threshold": 0.10},
        ],
        "model_seeds": seeds, "decoder_stochasticity": stochasticity,
        "resample_plan": plan, "artifact_verifier": verifier,
        "artifact_receipt_manifest": receipts, "expected_artifact_identities": expected,
        "expected_artifact_receipt_manifest_sha256": receipts["manifest_identity_sha256"],
        "expected_artifact_verifier_identity_sha256": verifier_identity,
        "expected_evaluation_identity_collection_sha256": core.evaluation_identity_collection_sha256([
            {
                "k": point["k"],
                "ordered_evaluation_identity_sha256s": [expected[(point["k"], seed)] for seed in seeds],
            }
            for point in points
        ]),
        **{"expected_" + name: value for name, value in shared.items()},
        **{"expected_" + name: plan[name] for name in (
            "block_definition_sha256", "resample_plan_sha256", "cross_bundle_scope_sha256"
        )},
    }
    return true, mask, reference, artifacts, contract


@pytest.mark.parametrize("stochasticity", [core.STOCHASTIC_DECODER, core.DETERMINISTIC_DECODER])
def test_639_global_replicates_merge_to_monolithic_core_and_selector_inputs(stochasticity: str) -> None:
    true, mask, reference, artifacts, contract = synthetic_context(stochasticity)
    original = core.build_validation_curve_resample_package(artifacts, **contract)
    bundle = original["bundle"]
    evidence = original["construction_evidence"]
    seen: list[tuple[int, int]] = []

    def predictions():
        for artifact in artifacts:
            metadata = artifact["metadata"]
            coordinate = metadata["k"], metadata["model_seed"]
            seen.append(coordinate)
            prediction = np.array(artifact["prediction_original"], copy=True)
            released = weakref.ref(prediction)
            yield coordinate[0], coordinate[1], prediction
            del prediction
            assert released() is None

    kwargs = {
        "true_original": true,
        "observation_mask": mask,
        "training_reference_mean_original": reference,
        "ranking": contract["ranking"],
        "K_op": contract["K_op"],
        "deployable_capacity": contract["deployable_capacity"],
        "requirements": contract["requirements"],
        "model_seeds": contract["model_seeds"],
        "decoder_stochasticity": stochasticity,
        "resample_plan": contract["resample_plan"],
        "input_scope_identity": contract["expected_evaluation_identity_collection_sha256"],
    }
    boundaries = [0, 1, 113, 318, 638, 639]
    shards = [
        sharding.compute_replicate_shard(
            predictions=predictions(), start=start, stop=stop, **kwargs
        )
        for start, stop in zip(boundaries[:-1], boundaries[1:], strict=True)
    ]
    assert len(seen) == len(artifacts) * len(shards)
    merged = sharding.merge_replicate_shards(list(reversed(shards)))
    assert merged["replicate_ids"] == bundle["resampling"]["replicate_ids"]
    assert merged["resample_projection_records"] == evidence["resample_projection_records"]
    assert merged["point_metrics"] == [point["point_metrics"] for point in bundle["budget_points"]]
    assert merged["point_seed_metric_population_sd"] == evidence["point_seed_metric_population_sd"]
    exact = True
    maximum_difference = 0.0
    for name, expected in (
        ("bootstrap_metric_tensor", bundle["bootstrap_metric_tensor"]),
        ("bootstrap_all_service_metric_tensor", evidence["bootstrap_all_service_metric_tensor"]),
        ("bootstrap_seed_metric_population_sd_tensor", evidence["bootstrap_seed_metric_population_sd_tensor"]),
    ):
        actual = merged[name]
        for field in ("axis_order", "metric_names", "shape"):
            assert actual[field] == expected[field]
        left, right = np.asarray(actual["values"]), np.asarray(expected["values"])
        exact = exact and np.array_equal(left, right)
        maximum_difference = max(maximum_difference, float(np.max(np.abs(left - right))))
        np.testing.assert_allclose(left, right, rtol=1e-12, atol=1e-12)
    print(f"{stochasticity}: exact_metric_tensors={exact}, max_abs_difference={maximum_difference}")

    # Missing, duplicated, or mixed-input shards can occur in actual dispatch.
    for incomplete in (shards[:-1], [*shards, shards[-1]]):
        with pytest.raises(sharding.ResampleShardError, match="overlap|missing"):
            sharding.merge_replicate_shards(incomplete)
    with pytest.raises(sharding.ResampleShardError, match="different inputs"):
        sharding.merge_replicate_shards([
            replace(shards[0], input_scope_identity="another_existing_collection"), *shards[1:]
        ])
