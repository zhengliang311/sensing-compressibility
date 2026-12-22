"""FIRST new-candidate contracts; synthetic inputs only, no production driver."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from functools import lru_cache
import importlib.util
import json
from pathlib import Path
import unittest

import numpy as np

from scripts.revision import stage2_pems_l1_minimum_deployment_file_worker_20261001 as worker
from scripts.revision import stage2_validation_curve_resample_bundle as core
from scripts.revision import stage2_validation_curve_resample_shards as sharding
from scripts.revision.stage2_pems_l1_one_error_workspace_candidate_20261104_r1 import (
    one_coordinate_sufficient_statistics,
)


_fixture_spec = importlib.util.spec_from_file_location(
    "_existing_synthetic_fixture_only", Path(__file__).with_name("run_stage2_shard_selector_synthetic_20261015.py")
)
_fixture = importlib.util.module_from_spec(_fixture_spec)
_fixture_spec.loader.exec_module(_fixture)

CASES = (
    ("true_none", core.STOCHASTIC_DECODER, 0.90),
    ("spectral_only", core.STOCHASTIC_DECODER, 1.00),
    ("train_only_graph_support", core.STOCHASTIC_DECODER, 0.90),
    ("train_only_sample_lmmse", core.DETERMINISTIC_DECODER, 0.90),
    ("train_only_laplacian_tikhonov", core.DETERMINISTIC_DECODER, 1.00),
)


def context(decoder, stochasticity, threshold, factor):
    true, mask, reference, source, contract = _fixture.synthetic_case(core, np, threshold)
    seeds = [0] if stochasticity == core.DETERMINISTIC_DECODER else [3, 7]
    artifacts = []
    identity_fields = (
        "scale_id", "placement_id", "prefix_sha256", "service_manifest_identity_sha256",
        "service_plan_identity_sha256", "stage1_guidance_identity_sha256", "ranking_sha256",
        "split_identity_sha256", "source_identity_sha256", "sealed_holdout_index_sha256",
        "validation_time_axis_sha256",
    )
    for old in source:
        metadata = old["metadata"]
        if stochasticity == core.DETERMINISTIC_DECODER and metadata["model_seed"] != 3:
            continue
        artifacts.append(core.make_validation_prediction_artifact(
            true_original=true, observation_mask=mask,
            training_reference_mean_original=reference,
            prediction_original=true + (old["prediction_original"] - true) * factor,
            decoder_id=decoder, model_seed=seeds[0] if len(seeds) == 1 else metadata["model_seed"],
            k=metadata["k"], **{name: metadata[name] for name in identity_fields},
        ))
    expected = {(a["metadata"]["k"], a["metadata"]["model_seed"]):
                a["metadata"]["artifact_identity_sha256"] for a in artifacts}
    # Reuse the original synthetic receipt/identity contract, not new auditing.
    old_receipts = contract["artifact_receipt_manifest"]
    verifier_identity = contract["expected_artifact_verifier_identity_sha256"]
    receipt = core.seal_artifact_receipt_manifest([
        dict(artifact_identity_sha256=digest,
             external_receipt_sha256=old_receipts["ordered_receipts"][index]["external_receipt_sha256"],
             k=k, model_seed=seed) for index, ((k, seed), digest) in enumerate(expected.items())
    ], verifier_identity_sha256=verifier_identity)
    contract.update(model_seeds=seeds, decoder_stochasticity=stochasticity,
                    expected_artifact_identities=expected, artifact_receipt_manifest=receipt,
                    expected_artifact_receipt_manifest_sha256=receipt["manifest_identity_sha256"],
                    expected_evaluation_identity_collection_sha256=core.evaluation_identity_collection_sha256([
                        dict(k=k, ordered_evaluation_identity_sha256s=[expected[(k, seed)] for seed in seeds])
                        for k in sorted({key[0] for key in expected})
                    ]))
    return true, mask, reference, artifacts, contract


def candidate_shard(original, true, mask, reference, artifacts, contract):
    """Test-only assembly: reuse original draws/projections, replace error math."""
    points = core.formal_budget_grid(contract["ranking"], K_op=2, deployable_capacity=3)
    plan, block = contract["resample_plan"], contract["resample_plan"]["block_definition"]
    counts = np.empty((639, true.shape[0]), dtype="<i8")
    observed = np.empty((639, true.shape[1]), dtype="<i8")
    projected = []
    for index in range(639):
        base, times, space = core._base_draw(plan, block, replicate_index=index)
        times = np.arange(len(true), dtype="<i8") if times is None else times
        counts[index] = np.bincount(times, minlength=len(true)).astype("<i8", copy=False)
        observed[index] = counts[index] @ mask.astype("<i8")
        time_id = core.index_sha256(times, domain="stage2_validation_projected_time_draw_v1")
        node_rows, records = [], []
        for point in points:
            nodes, record = core._project_draw(
                ranking=tuple(contract["ranking"]), point=point, block=block,
                base_draw_sha256=base["base_draw_sha256"], projected_time_sha256=time_id,
                spatial_draws=space, observed_per_node=observed[index])
            node_rows.append(nodes); records.append(record)
        assert base == original.projection_records[index]["base_draw"]
        assert records == original.projection_records[index]["ordered_budget_projections"]
        projected.append(node_rows)
    mask_int = mask.astype("<i8")
    centered = np.where(mask, (true - reference[None, :]) ** 2, 0.0)
    full_observed, full_total = mask_int.sum(axis=0), centered.sum(axis=0)
    draw_total = counts @ centered
    point_metrics = np.empty_like(original.point_seed_metrics)
    bootstrap = np.empty_like(original.bootstrap_seed_metrics)
    workspace = np.empty(true.shape, dtype="<f8", order="C")
    seeds = contract["model_seeds"]
    for offset, artifact in enumerate(artifacts):
        budget_index, seed_index = divmod(offset, len(seeds))
        sufficient = one_coordinate_sufficient_statistics(
            workspace, truth=true, prediction=artifact["prediction_original"], observation_mask=mask,
            retained_nodes=np.asarray(contract["ranking"][:points[budget_index]["k"]], dtype="<i8"),
            time_multiplicities=counts)
        metrics = core._metrics_from_sufficient_statistics(
            full_observed, full_total, sufficient["full_squared"], sufficient["full_absolute"],
            node_indices=np.arange(true.shape[1], dtype="<i8"))
        point_metrics[budget_index, seed_index] = [metrics[name] for name in core.SERVICE_METRIC_NAMES]
        for index in range(639):
            metrics = core._metrics_from_sufficient_statistics(
                observed[index], draw_total[index], sufficient["draw_squared"][index],
                sufficient["draw_absolute"][index], node_indices=projected[index][budget_index])
            bootstrap[index, budget_index, seed_index] = [metrics[name] for name in core.SERVICE_METRIC_NAMES]
    return replace(original, point_seed_metrics=point_metrics, bootstrap_seed_metrics=bootstrap)


def assembled_package(template, merged):
    package = deepcopy(template)
    bundle, evidence = package["bundle"], package["construction_evidence"]
    bundle["bootstrap_metric_tensor"] = merged["bootstrap_metric_tensor"]
    bundle["resampling"]["replicate_ids"] = merged["replicate_ids"]
    for point, metrics in zip(bundle["budget_points"], merged["point_metrics"], strict=True):
        point["point_metrics"] = metrics
    del bundle["bundle_identity_sha256"]
    bundle["bundle_identity_sha256"] = core.canonical_sha256(bundle)
    for name in ("bootstrap_all_service_metric_tensor", "bootstrap_seed_metric_population_sd_tensor",
                 "point_seed_metric_population_sd", "resample_projection_records"):
        evidence[name] = merged[name]
    evidence["bundle_identity_sha256"] = bundle["bundle_identity_sha256"]
    del evidence["evidence_identity_sha256"]
    evidence["evidence_identity_sha256"] = core.canonical_sha256(evidence)
    return package


@lru_cache(maxsize=1)
def five_bundle_results():
    results = []
    for index, (decoder, stochasticity, threshold) in enumerate(CASES):
        true, mask, reference, artifacts, contract = context(decoder, stochasticity, threshold, 1 + index * 0.05)
        original = sharding.compute_replicate_shard(
            true_original=true, observation_mask=mask, training_reference_mean_original=reference,
            predictions=((a["metadata"]["k"], a["metadata"]["model_seed"], a["prediction_original"])
                         for a in artifacts),
            **{name: contract[name] for name in (
                "ranking", "K_op", "deployable_capacity", "requirements", "model_seeds",
                "decoder_stochasticity", "resample_plan")},
            input_scope_identity=contract["expected_evaluation_identity_collection_sha256"], start=0, stop=639)
        candidate = candidate_shard(original, true, mask, reference, artifacts, contract)
        expected, actual = sharding.merge_replicate_shards([original]), sharding.merge_replicate_shards([candidate])
        template = core.build_validation_curve_resample_package(artifacts, **contract)
        results.append((decoder, contract, original, candidate, expected, actual,
                        assembled_package(template, expected), assembled_package(template, actual)))
    return results


class FirstOneWorkspaceCandidate(unittest.TestCase):
    def test_1_first_coordinate_mask_retained_exact_float64_and_owned_nonalias(self):
        true = np.asarray([[1., np.nan, -0., 4.], [2., 5., 3., 0.], [4., 8., 6., 1.]], dtype="<f8")
        prediction = np.asarray([[2., np.nan, -2., 7.], [0., 3., 4., -0.], [5., 7., 1., 2.]], dtype="<f8")
        mask = np.isfinite(true); retained = np.asarray([1, 3], dtype="<i8")
        draws = np.asarray([[1, 1, 1], [2, 0, 1], [0, 3, 0]], dtype="<i8")
        true_before, pred_before = true.copy(), prediction.copy()
        workspace = np.empty_like(true)
        residual = np.where(mask, prediction - true, 0.); residual[:, retained] = 0.
        squared, absolute = residual**2, np.abs(residual)
        expected = dict(full_squared=squared.sum(axis=0), full_absolute=absolute.sum(axis=0),
                        draw_squared=draws @ squared, draw_absolute=draws @ absolute)
        actual = one_coordinate_sufficient_statistics(
            workspace, truth=true, prediction=prediction, observation_mask=mask,
            retained_nodes=retained, time_multiplicities=draws)
        for name in expected: np.testing.assert_array_equal(expected[name], actual[name])
        np.testing.assert_array_equal(workspace, squared)
        np.testing.assert_array_equal(true, true_before); np.testing.assert_array_equal(prediction, pred_before)
        for wrong in (true, prediction, workspace.view(), workspace.astype("<f4")):
            with self.assertRaises(ValueError):
                one_coordinate_sufficient_statistics(wrong, truth=true, prediction=prediction,
                    observation_mask=mask, retained_nodes=retained, time_multiplicities=draws)

    def test_2_first_five_bundles_all_639_draws_seed_statistics_and_complete_packages(self):
        results = five_bundle_results()
        self.assertEqual({row[0] for row in results}, worker.REQUIRED_DECODERS)
        for decoder, contract, original, candidate, expected, actual, expected_package, actual_package in results:
            np.testing.assert_array_equal(original.point_seed_metrics, candidate.point_seed_metrics)
            np.testing.assert_array_equal(original.bootstrap_seed_metrics, candidate.bootstrap_seed_metrics)
            self.assertEqual(expected, actual, decoder)
            self.assertEqual(expected_package, actual_package, decoder)
            self.assertEqual(len(actual["replicate_ids"]), 639)
            self.assertEqual(actual["bootstrap_all_service_metric_tensor"]["shape"], [639, 3, 8])
            self.assertEqual(actual_package["bundle"]["decoder_id"], decoder)
        print(json.dumps(dict(state="PASS_NEW_PURE_FIVE_BUNDLE_STATISTICS_ONLY", bundles=5,
                             stochastic_bundles=3, deterministic_bundles=2, global_replicates=639,
                             exact_statistical_and_package_equality=True, actual_predictions_read=False)))

    @unittest.skipUnless(np.__version__ == "2.4.4",
                         "Original selector requires NumPy2.4.4; do not bypass its runtime binding")
    def test_3_first_complete_selector_curves_selection_and_nstar_correct_runtime_only(self):
        from scripts.revision import stage2_service_constrained_minimum_deployment as selector
        statuses = set()
        for decoder, contract, _, _, _, _, expected_package, actual_package in five_bundle_results():
            arguments = {name: contract[name] for name in worker.INDEPENDENT_ARGUMENTS}
            outputs = [selector.select_minimum_sufficient_deployment(
                package["bundle"], expected_bundle_identity_sha256=package["bundle"]["bundle_identity_sha256"],
                **arguments) for package in (expected_package, actual_package)]
            for name in ("curve", "selection", "future_confirmation_commitment"):
                self.assertEqual(outputs[0][name], outputs[1][name], (decoder, name))
            statuses.add(outputs[1]["selection"]["status"])
        self.assertEqual(statuses, {"selected", "not_identified"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
