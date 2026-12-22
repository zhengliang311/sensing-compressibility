"""Standalone software-only shard/approved-selector integration test.

No scientific input or installation is used. The existing reviewed constructor
creates a private temporary source bundle, retained for diagnosis. Run with the
accepted Python 3.13.15 / NumPy 2.4.4 interpreter; no pytest package is needed.
"""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import sys
import tempfile


def synthetic_case(core, np, threshold):
    """Four nodes, six validation times and two synthetic model seeds only."""
    identity = lambda label: hashlib.sha256(label.encode("ascii")).hexdigest()
    ranking, seeds = [0, 1, 2, 3], [3, 7]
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
        "definition_source_partition": "training", "n_nodes": 4,
        "resampling_unit": "spatiotemporal_blocks", "schema": core.BLOCK_DEFINITION_SCHEMA,
        "scheme": "paired_spatiotemporal_block_bootstrap", "spatial_base_draw_count": 2,
        "spatial_cluster_expansion_order": core.SPATIAL_EXPANSION_ORDER,
        "spatial_cluster_labels": [0, 0, 1, 1],
        "spatial_repeated_node_weighting": core.SPATIAL_REPEATED_NODE_WEIGHTING,
        "time_block_construction": core.TIME_BLOCK_CONSTRUCTION, "time_block_length": 2,
        "training_partition_identity_sha256": identity("synthetic_training"),
        "validation_time_axis_sha256": axis["identity_sha256"],
        "validation_time_axis_structure": axis, "validation_observation_count": 6,
        "valid_time_block_starts": list(range(5)),
        "valid_time_block_starts_sha256": core.index_sha256(
            list(range(5)), domain="stage2_validation_valid_time_block_starts_v1"
        ),
        "valid_time_block_starts_source": core.VALID_TIME_STARTS_SOURCE,
    }
    plan = core.seal_resample_plan({
        "block_definition": block, "block_definition_sha256": core.canonical_sha256(block),
        "generator": core.GENERATOR, "paired_across_all_budgets": True,
        "paired_across_bundles": True, "partition": "validation", "replicate_count": 639,
        "root_seed": 20260912, "schema": core.RESAMPLE_PLAN_SCHEMA,
    })
    shared = {name: identity("synthetic_" + name) for name in (
        "service_manifest_identity_sha256", "service_plan_identity_sha256",
        "stage1_guidance_identity_sha256", "split_identity_sha256",
        "source_identity_sha256", "sealed_holdout_index_sha256",
    )}
    shared["ranking_sha256"] = core.index_sha256(ranking, domain=core.COMPLETE_RANKING_DOMAIN)
    shared["validation_time_axis_sha256"] = axis["identity_sha256"]
    artifacts = []
    for point in points:
        for seed in seeds:
            error = 0.16 * (4 - point["k"]) + 0.03 * (seed == 7)
            artifacts.append(core.make_validation_prediction_artifact(
                true_original=true,
                prediction_original=true + error * np.asarray([1.0, -1.0, 1.5, -0.5]),
                observation_mask=mask, training_reference_mean_original=reference,
                scale_id="synthetic_scale", placement_id="stage1_guided_primary",
                decoder_id="synthetic_decoder", model_seed=seed, k=point["k"],
                prefix_sha256=point["prefix_sha256"], **shared,
            ))
    expected = {(a["metadata"]["k"], a["metadata"]["model_seed"]):
                a["metadata"]["artifact_identity_sha256"] for a in artifacts}
    verifier_identity = identity("synthetic_verifier")
    receipts = core.seal_artifact_receipt_manifest([
        {"artifact_identity_sha256": digest,
         "external_receipt_sha256": identity("synthetic_receipt_" + digest),
         "k": k, "model_seed": seed} for (k, seed), digest in expected.items()
    ], verifier_identity_sha256=verifier_identity)

    def synthetic_verifier(metadata, payloads, receipt):
        return {"schema": core.ARTIFACT_VERIFIER_RECEIPT_SCHEMA,
                "artifact_identity_sha256": metadata["artifact_identity_sha256"],
                "external_receipt_sha256": receipt["external_receipt_sha256"],
                "verifier_identity_sha256": verifier_identity}

    contract = {
        "ranking": ranking, "K_op": 2, "deployable_capacity": 3,
        "requirements": [
            {"direction": "at_least", "metric": "r2_pooled", "threshold": threshold},
            {"direction": "at_most", "metric": "negative_r2_fraction", "threshold": 0.10},
        ],
        "model_seeds": seeds, "decoder_stochasticity": core.STOCHASTIC_DECODER,
        "resample_plan": plan, "artifact_verifier": synthetic_verifier,
        "artifact_receipt_manifest": receipts, "expected_artifact_identities": expected,
        "expected_artifact_receipt_manifest_sha256": receipts["manifest_identity_sha256"],
        "expected_artifact_verifier_identity_sha256": verifier_identity,
        "expected_evaluation_identity_collection_sha256": core.evaluation_identity_collection_sha256([
            {"k": p["k"], "ordered_evaluation_identity_sha256s":
             [expected[(p["k"], seed)] for seed in seeds]} for p in points
        ]),
        **{"expected_" + name: value for name, value in shared.items()},
        **{"expected_" + name: plan[name] for name in (
            "block_definition_sha256", "resample_plan_sha256", "cross_bundle_scope_sha256"
        )},
    }
    return true, mask, reference, artifacts, contract


def compare_complete_value(left, right, differences):
    """Compare every field, allowing only 1e-12 numerical round-off."""
    if isinstance(left, float) and isinstance(right, float):
        differences.append(abs(left - right))
        assert math.isclose(left, right, rel_tol=1e-12, abs_tol=1e-12), (left, right)
    elif isinstance(left, dict) and isinstance(right, dict):
        assert left.keys() == right.keys()
        for key in left:
            compare_complete_value(left[key], right[key], differences)
    elif isinstance(left, list) and isinstance(right, list):
        assert len(left) == len(right)
        for a, b in zip(left, right, strict=True):
            compare_complete_value(a, b, differences)
    else:
        assert type(left) is type(right) and left == right, (left, right)


def run_case(core, sharding, selector, worker, np, threshold, expected_status):
    true, mask, reference, artifacts, contract = synthetic_case(core, np, threshold)
    original = core.build_validation_curve_resample_package(artifacts, **contract)["bundle"]
    kwargs = {
        "true_original": true, "observation_mask": mask,
        "training_reference_mean_original": reference,
        **{name: contract[name] for name in (
            "ranking", "K_op", "deployable_capacity", "requirements", "model_seeds",
            "decoder_stochasticity", "resample_plan"
        )},
        "input_scope_identity": contract["expected_evaluation_identity_collection_sha256"],
    }
    boundaries = [0, 1, 113, 318, 638, 639]
    shards = [sharding.compute_replicate_shard(
        predictions=((a["metadata"]["k"], a["metadata"]["model_seed"],
                      np.array(a["prediction_original"], copy=True)) for a in artifacts),
        start=start, stop=stop, **kwargs,
    ) for start, stop in zip(boundaries[:-1], boundaries[1:], strict=True)]
    merged = sharding.merge_replicate_shards(list(reversed(shards)))
    assembled = deepcopy(original)
    assembled["bootstrap_metric_tensor"] = merged["bootstrap_metric_tensor"]
    assembled["resampling"]["replicate_ids"] = merged["replicate_ids"]
    for point, metrics in zip(assembled["budget_points"], merged["point_metrics"], strict=True):
        point["point_metrics"] = metrics
    del assembled["bundle_identity_sha256"]
    assembled["bundle_identity_sha256"] = core.canonical_sha256(assembled)
    arguments = {name: contract[name] for name in worker.INDEPENDENT_ARGUMENTS}
    expected = selector.select_minimum_sufficient_deployment(
        original, expected_bundle_identity_sha256=original["bundle_identity_sha256"], **arguments
    )
    actual = selector.select_minimum_sufficient_deployment(
        assembled, expected_bundle_identity_sha256=assembled["bundle_identity_sha256"], **arguments
    )
    assert expected["selection"]["status"] == expected_status
    assert actual["selection"]["status"] == expected_status
    differences = []
    for field in ("curve", "selection", "future_confirmation_commitment"):
        compare_complete_value(expected[field], actual[field], differences)
    return {"expected_status": expected_status, "selected_k": actual["selection"]["k"],
            "curve_point_count": len(actual["curve"]), "full_curve_compared": True,
            "exact_curve_equality_observed": expected["curve"] == actual["curve"],
            "maximum_absolute_numeric_difference": max(differences, default=0.0),
            "global_replicate_count": 639, "shard_boundaries": boundaries,
            "reverse_merge_order": True}


def main():
    import numpy as np

    runtime = {"python": ".".join(map(str, sys.version_info[:3])), "numpy": np.__version__}
    if sys.version_info[:3] != (3, 13, 15) or np.__version__ != "2.4.4":
        print(json.dumps({"state": "HELD_RUNTIME_MISMATCH", "runtime": runtime,
                          "scientific_input_read": False, "computation_test_executed": False}))
        return 2
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from scripts.revision import prepare_stage2_pems_l1_minimum_deployment_snapshot_20261001 as preparation
    from scripts.revision import stage2_pems_l1_minimum_deployment_file_worker_20261001 as worker
    from scripts.revision import stage2_validation_curve_resample_bundle as core
    from scripts.revision import stage2_validation_curve_resample_shards as sharding

    scratch = None
    try:
        bundle = preparation.build_source_bundle(root)
        scratch = Path(tempfile.mkdtemp(prefix="scomp-shard-selector-synthetic-20261015-"))
        for relative, payload in bundle.items():
            target = scratch / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as handle:
                handle.write(payload)
        selector = worker.load_approved_selector(scratch)
        cases = [run_case(core, sharding, selector, worker, np, 0.90, "selected"),
                 run_case(core, sharding, selector, worker, np, 1.00, "not_identified")]
        print(json.dumps({"state": "PASS_SYNTHETIC_SHARD_SELECTOR_INTEGRATION_ONLY",
                          "runtime": runtime, "cases": cases, "retained_test_snapshot": str(scratch),
                          "source_constructor": preparation.__name__,
                          "approved_selector_loader": worker.__name__ + ".load_approved_selector",
                          "frozen_sources_or_pins_changed": False, "scientific_input_read": False,
                          "scientific_acceptance": False}, sort_keys=True))
        return 0
    except Exception as exc:
        print(json.dumps({"state": "FAIL_SYNTHETIC_SHARD_SELECTOR_INTEGRATION",
                          "runtime": runtime, "error_type": type(exc).__name__, "error": str(exc),
                          "retained_test_snapshot": None if scratch is None else str(scratch),
                          "scientific_input_read": False, "scientific_acceptance": False}, sort_keys=True))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
