"""FIRST new EPA production-binding contracts; synthetic data only, not yet run."""
from dataclasses import replace
import unittest
from unittest.mock import patch

import numpy as np
import scipy.sparse as sp

from scripts.revision import stage2_epa_88101_retained_prediction_service_20261108_r1 as target


def synthetic_assets(case="L1__full_training"):
    item = target.identity.CASES[case]
    n, k = item["N"], item["K"]
    ids = np.array(["01-001-%04d" % i for i in range(n)], dtype="U11")
    rows = np.arange(n, dtype=np.int64)
    rank = rows[::-1].copy()
    record = dict(schema=target.identity.ID_NAME,
        state="ADOPTED_BASELINE_AND_FIXED_SENTINEL_TRAINING_IDS_BOUND_ONLY",
        scheduler_task_id="t30664", case="two_cases", results=[dict(case=case,
            original_training_N=n, original_K=k, guidance_task=item["guidance_task"],
            fit_task=item["fit_task"], baseline_candidate_capacity=k, fixed_sentinel_count=n-k,
            ranking_row_positions=rank.tolist(), ranked_physical_ids=ids[rank].tolist(),
            candidate_row_positions=rank[:k].tolist(), candidate_physical_ids=ids[rank[:k]].tolist(),
            fixed_sentinel_row_positions=rank[k:].tolist(), fixed_sentinel_physical_ids=ids[rank[k:]].tolist(),
            baseline_extra_mandatory_physical_ids=[], original_ranking_rebuilt_or_changed=False,
            actual_IDs_bound=True)])
    fit_complete = dict(schema=target.saved.FIT_NAME, scheduler_task_id=item["fit_task"], case=case,
        state="TRAIN_ONLY_SHRINKAGE_COVARIANCE_PUBLISHED_NOT_SERVICE_ACCEPTANCE", source_task="t24652",
        training_rows=35064, target=dict(N=n, boundary_task=item["boundary_task"]),
        shrinkage_policy=target.lmmse.SHRINKAGE_POLICY, validation_or_future_read=False,
        budget_or_ranking_or_basis_inputs_used=False, graph_basis_K_ranking_or_preprocessing_refit=False,
        fit_scalars=dict(shrinkage_alpha=.1, spherical_variance=1., dimensionless_delta=10.,
            dimensionless_beta=1., covariance_rcond_lower_bound=1.))
    basis = np.zeros((n, k), dtype=np.float64)
    basis[rank[:k], np.arange(k)] = 1.
    return dict(id_record=record, fit_complete=fit_complete,
        mean_z=np.linspace(-.4, .4, n), covariance=np.eye(n), physical_ids=ids,
        row_indices=rows, graph_physical_ids=ids.copy(), center_pm25=np.linspace(2., 4., n),
        scale_pm25=np.linspace(1., 3., n), laplacian=sp.eye(n, format="csr"), low_frequency_basis=basis)


def retained(binding, k, z, mask):
    ticks = target.START_US + np.arange(len(z), dtype=np.int64) * target.HOUR_US
    return target.retain_inputs(binding, sensor_budget=k, model_input_z=z, raw_mask=mask,
        physical_ids=binding.physical_ids, timestamps_us=ticks)


class FirstEPAProductionBinding(unittest.TestCase):
    def test_first_fixed_cases_candidates_sentinels_grid_and_lambda_are_joined(self):
        for case in target.SELECTED_LAMBDAS:
            args = synthetic_assets(case)
            binding = target.bind_training_assets(case, **args)
            budgets, requests = target.budget_design(case)
            self.assertEqual(budgets, sorted(target.SELECTED_LAMBDAS[case]))
            self.assertEqual(len(budgets), 11)
            self.assertEqual(len(requests), 16)
            self.assertEqual(sum(r["status"] == "unavailable" for r in requests), 5)
            self.assertEqual(len(binding.sentinel_rows), len(binding.node_ids) - binding.K_op)
            self.assertEqual(set(binding.complete_ranking[:binding.K_op]) & set(binding.sentinel_rows), set())
            self.assertEqual(target.SELECTED_LAMBDAS[case][budgets[-1]], .0001)
            self.assertFalse(binding.training_center_transformed.flags.writeable)
            bad = synthetic_assets(case)
            bad["id_record"]["results"][0]["fixed_sentinel_physical_ids"][0] = "99-999-9999"
            with self.assertRaises(ValueError): target.bind_training_assets(case, **bad)
            full = np.zeros((1, len(binding.node_ids)))
            with self.assertRaises(ValueError): retained(binding, binding.K_op + 1, full, np.ones_like(full, dtype=bool))

    def test_first_target_free_predictions_missingness_and_distinct_inverse_coordinates(self):
        binding = target.bind_training_assets("L1__full_training", **synthetic_assets())
        n, k = len(binding.node_ids), 2
        prefix = binding.complete_ranking[:k]
        full = np.full((3, n), np.nan)
        full[:, prefix] = [[0., -2.], [999., 1.5], [999., -999.]]
        mask = np.zeros((3, n), dtype=bool)
        mask[:, prefix] = [[True, True], [False, True], [False, False]]
        selected = retained(binding, k, full, mask)
        changed = full.copy()
        changed[:, binding.complete_ranking[k:]] = 1e99
        changed[1, prefix[0]] = -1e66  # False-mask retained values also cannot influence a solve.
        changed[2, prefix] = 1e55
        other = retained(binding, k, changed, mask)
        for method in ("sample_lmmse", "tikhonov"):
            result = target.predict_retained(binding, selected, method=method)
            second = target.predict_retained(binding, other, method=method)
            np.testing.assert_allclose(result.prediction_original, second.prediction_original, rtol=0, atol=0)
            if method == "sample_lmmse":
                expected = np.broadcast_to(binding.fit.mean_z, (3, n)).copy()
                for row in range(3):
                    local = np.flatnonzero(mask[row, prefix])
                    expected[row, prefix[local]] = full[row, prefix[local]]
                expected = expected * binding.training_scale_transformed + binding.training_center_transformed
            else:
                expected = np.broadcast_to(binding.training_center_transformed, (3, n)).copy()
                for row in range(3):
                    local = np.flatnonzero(mask[row, prefix])
                    nodes = prefix[local]
                    expected[row, nodes] += full[row, nodes] * binding.training_scale_transformed[nodes] / (
                        1. + target.SELECTED_LAMBDAS[binding.case][k] + target.graph.TIKHONOV_RIDGE)
                self.assertEqual(result.diagnostics["lambda"], 10.)
            np.testing.assert_allclose(result.prediction_original, expected, rtol=2e-15, atol=2e-15)
            self.assertFalse(result.prediction_original.flags.writeable)

    def test_first_sample_blocks_keep_same_fit_axis_and_match_original_whole_math(self):
        binding = target.bind_training_assets("L1__full_training", **synthetic_assets())
        n, rows, k = len(binding.node_ids), 513, 4
        cross = np.linspace(-1., 1., n)
        # Nonzero cross-station gains exercise unretained prediction stitching.
        # Eigenvalues are1 and1.25, so0.5 is a conservative reciprocal-condition bound.
        covariance = np.eye(n) + .25 * np.outer(cross, cross) / np.dot(cross, cross)
        binding = replace(binding, fit=replace(binding.fit, covariance=covariance,
            covariance_rcond_lower_bound=.5))
        full = np.arange(rows*n, dtype=np.float64).reshape(rows, n) / 10000
        mask = np.ones_like(full, dtype=bool)
        prefix = binding.complete_ranking[:k]
        mask[::3, prefix[1]] = False
        mask[::11, prefix] = False
        selected = retained(binding, k, full, mask)
        original = target.lmmse._predict_budget(binding, binding.fit, selected.budget)
        result = target.predict_retained(binding, selected, method="sample_lmmse")
        np.testing.assert_allclose(result.prediction_original, original.prediction_original, rtol=2e-15, atol=2e-15)
        self.assertEqual([b["row_slice"] for b in result.diagnostics["blocks"]], [[0,256],[256,512],[512,513]])
        # More than4096 distinct patterns are reachable over8760 hours. Only the
        # block orchestration is mocked here; the real numerical equivalence is above.
        rows, k = 4097, 15
        full = np.zeros((rows, n))
        mask = np.zeros_like(full, dtype=bool)
        mask[:, binding.complete_ranking[:k]] = ((np.arange(rows)[:,None] >> np.arange(k)) & 1).astype(bool)
        selected = retained(binding, k, full, mask)
        calls = []
        def original_kernel(context, fit, block):
            self.assertIs(context, binding); self.assertIs(fit, binding.fit)
            self.assertEqual(block.k, k)
            self.assertLessEqual(len(block.selected_model_input_z), 256)
            calls.append(block.selected_observation_mask.copy())
            return target.lmmse.BudgetPrediction(k, np.zeros((len(block.selected_model_input_z), n)),
                target.lmmse.canonical_json_bytes(dict(maximum_normalized_backward_error=0.,
                    maximum_conservative_forward_error_bound=0.)))
        with patch.object(target.lmmse, "_predict_budget", side_effect=original_kernel):
            result = target.predict_retained(binding, selected, method="sample_lmmse")
        np.testing.assert_array_equal(np.concatenate(calls), selected.budget.selected_observation_mask)
        self.assertEqual(len(result.prediction_original), rows)
        self.assertEqual(len(calls), 17)

    def test_first_strict_one_missing_hour_keeps_whole_window_unavailable(self):
        binding = target.bind_training_assets("L1__full_training", **synthetic_assets())
        full = np.zeros((3, len(binding.node_ids)))
        mask = np.ones_like(full, dtype=bool)
        mask[-1, binding.complete_ranking[0]] = False
        for k in (2, binding.K_op):
            with patch.object(target.graph, "_strict_graph_bandlimited_z") as strict:
                result = target.predict_retained(binding, retained(binding, k, full, mask), method="strict_bandlimited")
            strict.assert_not_called()
            self.assertIsNone(result.prediction_original)
            self.assertEqual(result.diagnostics["status"], "unavailable")
            self.assertEqual(result.diagnostics["hours_below_K_op"], 3 if k == 2 else 1)
            self.assertFalse(result.diagnostics["local_identifiable_hours_promoted_to_complete_service"])

    def test_first_full_calendar_raw_truth_three_views_exact_pooled_counts_and_no_threshold(self):
        binding = target.bind_training_assets("L1__full_training", **synthetic_assets())
        n, k = len(binding.node_ids), 2
        ticks = target.START_US + np.arange(8760, dtype=np.int64) * target.HOUR_US
        truth = np.full((8760, n), np.nan)
        mask = np.zeros((8760, n), dtype=bool)
        selected_node = binding.complete_ranking[0]
        sentinel_node = binding.sentinel_rows[0]
        other_node = binding.complete_ranking[10]
        truth[0, [selected_node, sentinel_node, other_node]] = [0., -1., 3.]
        mask[0, [selected_node, sentinel_node, other_node]] = True
        result = target.EPAPrediction(binding.case, "tikhonov", k, binding.physical_ids,
            binding.physical_ids[binding.complete_ranking[:k]], mask[:, binding.complete_ranking[:k]].copy(),
            ticks, np.ones((8760,n)), dict(status="available"))
        score = target.score_complete_validation(binding, result, raw_truth_pm25=truth,
            raw_mask=mask, physical_ids=binding.physical_ids, timestamps_us=ticks)
        views = score["scores"]
        self.assertEqual(views["all_network"]["sum_squared_error"], 8.)
        self.assertEqual(views["all_network"]["sum_absolute_error"], 4.)
        self.assertEqual(views["all_network"]["target_observation_count"], 3)
        self.assertEqual(views["all_network"]["requested_target_count"], 8760*n)
        self.assertEqual(views["all_network"]["zero_observation_node_count"], n-3)
        self.assertEqual(views["fixed_sentinel"]["sum_squared_error"], 4.)
        self.assertEqual(views["fixed_sentinel"]["target_observation_count"], 1)
        self.assertEqual(views["dynamic_unretained"]["sum_squared_error"], 8.)
        self.assertEqual(views["dynamic_unretained"]["target_observation_count"], 2)
        self.assertAlmostEqual(views["all_network"]["metrics"]["rmse_original"], np.sqrt(8/3))
        self.assertIsNone(score["primary_service_requirement"])
        self.assertFalse(score["deployment_count_selected"])
        filled_truth = np.where(mask, truth, 99999.)
        again = target.score_complete_validation(binding, result, raw_truth_pm25=filled_truth,
            raw_mask=mask, physical_ids=binding.physical_ids, timestamps_us=ticks)
        self.assertEqual(again["scores"], views)
        self.assertTrue(np.all(result.prediction_original == 1.))  # substitution is scorer-only.
        with self.assertRaises(ValueError):
            target.score_complete_validation(binding, result, raw_truth_pm25=truth[:-1],
                raw_mask=mask[:-1], physical_ids=binding.physical_ids, timestamps_us=ticks[:-1])
        bad_mask = mask.copy(); bad_mask[1, selected_node] = True
        with self.assertRaises(ValueError):
            target.score_complete_validation(binding, result, raw_truth_pm25=filled_truth,
                raw_mask=bad_mask, physical_ids=binding.physical_ids, timestamps_us=ticks)


if __name__ == "__main__":
    unittest.main(verbosity=2)
