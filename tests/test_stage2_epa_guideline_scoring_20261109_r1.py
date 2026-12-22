"""New EPA matched-information/daily-reference cases; synthetic values only."""
from dataclasses import replace
from types import SimpleNamespace
import json
import unittest

import numpy as np

from scripts.revision import stage2_epa_guideline_scoring_20261109_r1 as score
from scripts.revision import stage2_epa_88101_retained_prediction_service_20261108_r1 as thin


def daily_values(values):
    """Expand supplied day/site constants to a complete synthetic GMT day grid."""
    return np.repeat(np.asarray(values, dtype=np.float64), 24, axis=0)


def daily_result(truth, prediction, mask=None, reference=None, views=None):
    if mask is None:
        mask = np.ones_like(truth, dtype=bool)
    if reference is None:
        reference = np.zeros_like(truth)
    if views is None:
        views = {"all_network": np.arange(truth.shape[1])}
    return score.daily_reference_score(truth, prediction, reference, mask,
        np.array([f"synthetic-{i}" for i in range(truth.shape[1])]), views)


class FirstEPAGuidelineScoring(unittest.TestCase):
    def test_matched_arrays_hourly_sse_and_undefined_zero_reference_without_mutation(self):
        truth = np.array([[10., 20., 4.], [np.nan, 21., 5.]])
        prediction = np.array([[100., 200., 3.], [9., 200., 3.]])
        mask = np.array([[True, True, True], [False, True, True]])
        mean = np.array([1., 2., 3.])
        before_truth, before_prediction = truth.copy(), prediction.copy()
        model, reference = score.matched_information_arrays(truth, prediction,
            mask, mean, np.array([0, 1]))
        np.testing.assert_array_equal(model, [[10., 20., 3.], [9., 21., 3.]])
        np.testing.assert_array_equal(reference, [[10., 20., 3.], [1., 21., 3.]])
        np.testing.assert_array_equal(truth, before_truth)
        np.testing.assert_array_equal(prediction, before_prediction)
        np.testing.assert_array_equal(mean, [1., 2., 3.])

        truth = np.tile([10., 20., 4., 5.], (3, 1))
        prediction = np.tile([100., 200., 3., 3.], (3, 1))
        mask = np.ones_like(truth, dtype=bool)
        model, reference = score.matched_information_arrays(truth, prediction,
            mask, np.zeros(4), np.array([0, 1]))
        result = score.hourly_matched_score(truth, model, reference, mask, np.arange(4))
        self.assertEqual(result["sum_squared_error"], 15.)
        self.assertEqual(result["matched_reference_sum_squared_error"], 123.)
        self.assertAlmostEqual(result["skill"], 36. / 41.)
        dynamic = score.hourly_matched_score(truth, model, reference, mask, np.array([2, 3]))
        self.assertEqual(dynamic["skill"], result["skill"])
        retained = score.hourly_matched_score(truth, model, reference, mask, np.array([0, 1]))
        self.assertIsNone(retained["skill"])
        self.assertEqual(retained["skill_undefined_reason"], "zero_matched_reference_SSE")
        absent = score.hourly_matched_score(truth, model, reference,
            np.zeros_like(mask), np.arange(4))
        self.assertIsNone(absent["skill"])
        self.assertIsNone(absent["prediction_coverage_given_observed_truth"])
        self.assertEqual(absent["skill_undefined_reason"], "no_observed_truth")

    def test_eighteen_hour_gate_same_hour_pairing_and_eligibility_ignore_prediction(self):
        truth = np.full((72, 2), np.nan)
        prediction = np.full((72, 2), -10000.)
        mask = np.zeros_like(truth, dtype=bool)
        truth[:18, 0] = np.arange(18)
        truth[24:41, 0] = 10.
        truth[48:, 0] = 10.
        mask[:18, 0] = mask[24:41, 0] = mask[48:, 0] = True
        prediction[mask] = truth[mask] + 2.
        prediction[24:41, 0] = 1000.  # Seventeen-hour day is ineligible, not a low-error selection.
        result = daily_result(truth, prediction, mask)
        site, absent = result["per_site"]
        self.assertEqual(site["valid_hour_count"], 59)
        self.assertEqual(site["eligible_hour_count"], 42)
        self.assertEqual(site["eligible_day_count"], 2)
        self.assertEqual(site["metrics"]["rmse_original"], 2.)
        self.assertEqual(site["daily_truth_mean_original"], 9.25)
        self.assertAlmostEqual(site["metrics"]["nrmse_percent"], 200. / 9.25)
        self.assertEqual(absent["eligible_day_count"], 0)
        self.assertIsNone(absent["metrics"]["rmse_original"])
        changed = daily_result(truth, prediction + 100., mask)
        self.assertEqual([s["eligible_day_count"] for s in changed["per_site"]], [2, 0])
        self.assertFalse(result["deployment_count_selected"])
        self.assertFalse(result["formal_inference_performed"])

    def test_daily_concentrations_not_hourly_rmse_and_days_are_equally_weighted(self):
        truth = daily_values([[1.], [3.]])
        prediction = truth.copy()
        mask = np.ones_like(truth, dtype=bool)
        mask[18:24] = False
        prediction[:9] += 2.
        prediction[9:18] -= 2.  # Hourly RMSE=2, but first daily mean error is exactly zero.
        prediction[24:] += 2.
        site = daily_result(truth, prediction, mask)["per_site"][0]
        self.assertEqual(site["eligible_day_count"], 2)
        self.assertEqual(site["daily_truth_mean_original"], 2.)
        self.assertAlmostEqual(site["metrics"]["rmse_original"], np.sqrt(2.))
        self.assertAlmostEqual(site["metrics"]["nrmse_percent"], 50. * np.sqrt(2.))

    def test_regression_is_per_site_truth_to_prediction_and_not_pooled_r_squared(self):
        truth = daily_values([[1., 100., 1000.], [2., 101., 1001.], [3., 102., 1002.]])
        prediction = truth.copy()
        prediction[:, 0] = 2. * truth[:, 0] + 3.
        prediction[:, 1] = 101.
        prediction[:, 2] = 1001.
        result = daily_result(truth, prediction)
        first, second, third = result["per_site"]
        self.assertEqual(first["metrics"]["regression_slope"], 2.)
        self.assertEqual(first["metrics"]["regression_intercept_original"], 3.)
        self.assertEqual(first["metrics"]["regression_R2"], 1.)
        self.assertAlmostEqual(first["metrics"]["rmse_original"], np.sqrt(77. / 3.))
        self.assertEqual(first["reference_comparisons"]["regression_slope"], score.NOT_MET)
        for record, expected_intercept in ((second, 101.), (third, 1001.)):
            self.assertEqual(record["metrics"]["regression_slope"], 0.)
            self.assertEqual(record["metrics"]["regression_intercept_original"], expected_intercept)
            self.assertIsNone(record["metrics"]["regression_R2"])
            self.assertEqual(record["undefined_reasons"]["regression_R2"], "constant_daily_prediction")
        self.assertNotIn("regression_R2", result["views"]["all_network"]["pooled_site_day"])

    def test_error_or_relation_and_nonpositive_mean_are_explicit_not_clipped(self):
        truth = daily_values([[100., 1., 1., 0., -2.]])
        prediction = truth + np.array([8., 7., 8., 8., 0.])
        records = daily_result(truth, prediction)["per_site"]
        self.assertEqual([r["reference_comparisons"]["rmse_or_nrmse"] for r in records],
            [score.MET, score.MET, score.NOT_MET, score.UNKNOWN, score.MET])
        self.assertEqual(records[0]["reference_comparisons"]["rmse_original"], score.NOT_MET)
        self.assertEqual(records[0]["metrics"]["nrmse_percent"], 8.)
        self.assertEqual(records[1]["metrics"]["nrmse_percent"], 700.)
        for record in records[3:]:
            self.assertIsNone(record["metrics"]["nrmse_percent"])
            self.assertEqual(record["undefined_reasons"]["nrmse_percent"], "nonpositive_daily_truth_mean")
        self.assertEqual(records[4]["daily_truth_mean_original"], -2.)
        self.assertEqual(records[4]["metrics"]["rmse_original"], 0.)
        constant = daily_result(daily_values([[1.], [1.]]), daily_values([[2.], [3.]]))["per_site"][0]
        for key in ("regression_slope", "regression_intercept_original", "regression_R2"):
            self.assertIsNone(constant["metrics"][key])
            self.assertEqual(constant["undefined_reasons"][key], "constant_daily_truth")

    def test_view_summaries_pool_sse_count_and_keep_unassessable_sites(self):
        truth = np.full((48, 3), 10.)
        prediction = truth + np.array([1., 3., 100.])
        mask = np.ones_like(truth, dtype=bool)
        mask[24:, 0] = False
        mask[:, 2] = False
        result = daily_result(truth, prediction, mask,
            views={"all_network": np.arange(3), "fixed_sentinel": np.array([1, 2])})
        view = result["views"]["all_network"]
        self.assertEqual(view["eligible_site_day_count"], 3)
        self.assertEqual(view["pooled_site_day"]["sum_squared_error"], 19.)
        self.assertAlmostEqual(view["pooled_site_day"]["rmse_original"], np.sqrt(19. / 3.))
        self.assertEqual(view["zero_observation_site_count"], 1)
        comparison = view["reference_counts"]["rmse_or_nrmse"]
        self.assertEqual(comparison["total_site_denominator"], 3)
        self.assertEqual(comparison["assessable_site_denominator"], 2)
        self.assertEqual(comparison["unassessable_count"], 1)
        self.assertEqual(result["views"]["fixed_sentinel"]["site_count"], 2)

    def test_missing_prediction_cannot_be_dropped_even_on_ineligible_day(self):
        truth = np.ones((24, 1))
        prediction = np.ones_like(truth)
        prediction[0, 0] = np.nan
        mask = np.zeros_like(truth, dtype=bool)
        mask[:17] = True
        with self.assertRaisesRegex(ValueError, "coverage is incomplete"):
            daily_result(truth, prediction, mask)
        with self.assertRaisesRegex(ValueError, "coverage is incomplete"):
            score.hourly_matched_score(truth, prediction, np.zeros_like(truth), mask, np.array([0]))
        with self.assertRaisesRegex(ValueError, "coverage is incomplete"):
            score.matched_information_arrays(truth, prediction, mask, np.zeros(1), np.array([0]))

    def test_thin_scorer_integration_preserves_legacy_and_adds_matched_daily_views(self):
        ids = np.array(["synthetic-A", "synthetic-B", "synthetic-C", "synthetic-D"])
        binding = SimpleNamespace(case="L1__full_training", node_ids=np.arange(4),
            complete_ranking=np.arange(4), sentinel_rows=np.array([3]), physical_ids=ids,
            training_center_transformed=np.zeros(4))
        truth = np.tile([10., 20., 4., 5.], (8760, 1))
        values = np.tile([100., 200., 3., 3.], (8760, 1))
        mask = np.ones_like(truth, dtype=bool)
        ticks = thin.START_US + np.arange(8760, dtype=np.int64) * thin.HOUR_US
        prediction = thin.EPAPrediction(binding.case, "tikhonov", 2, ids, ids[:2],
            mask[:, :2], ticks, values, {"status": "available"})
        result = thin.score_complete_validation(binding, prediction, raw_truth_pm25=truth,
            raw_mask=mask, physical_ids=ids, timestamps_us=ticks)
        all_network = result["scores"]["all_network"]
        matched = all_network["matched_information"]
        self.assertEqual(all_network["training_reference_sum_squared_error"], 8760. * 541.)
        self.assertEqual(matched["matched_reference_sum_squared_error"], 8760. * 41.)
        self.assertAlmostEqual(matched["skill"], 36. / 41.)
        self.assertIn("r2_pooled", all_network["metrics"])
        self.assertGreater(all_network["metrics"]["r2_pooled"], matched["skill"])
        self.assertEqual(result["scores"]["dynamic_unretained"]["matched_information"]["skill"], matched["skill"])
        self.assertAlmostEqual(result["scores"]["fixed_sentinel"]["matched_information"]["skill"], .84)
        daily = result["daily_epa_reference"]
        self.assertEqual(daily["calendar_day_count"], 365)
        self.assertEqual(daily["per_site"][0]["metrics"]["rmse_original"], 0.)
        self.assertEqual(daily["per_site"][3]["metrics"]["rmse_original"], 2.)
        self.assertEqual(daily["views"]["fixed_sentinel"]["site_count"], 1)
        self.assertFalse(result["deployment_count_selected"])
        encoded = json.dumps(result, allow_nan=False)
        self.assertEqual(json.loads(encoded)["daily_epa_reference"]["per_site"], daily["per_site"])
        np.testing.assert_array_equal(values[0], [100., 200., 3., 3.])
        unavailable = replace(prediction, method="strict_bandlimited", prediction_original=None,
            diagnostics={"status": "unavailable"})
        no_score = thin.score_complete_validation(binding, unavailable, raw_truth_pm25=truth,
            raw_mask=mask, physical_ids=ids, timestamps_us=ticks)
        self.assertIsNone(no_score["scores"])
        self.assertIsNone(no_score["daily_epa_reference"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
