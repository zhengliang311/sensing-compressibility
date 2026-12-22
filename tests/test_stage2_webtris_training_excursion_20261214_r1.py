"""Synthetic forward folds only."""
import unittest

import numpy as np

from scripts.revision import stage2_webtris_training_excursion_20261214_r1 as ex


class TrainingExcursion(unittest.TestCase):
    def test_observed_support_strict_and_retained_excluded(self):
        train = np.array([[0., np.nan, 7.], [np.nan, 3., 1.]])
        upper = ex.fit_log_upper(train, np.isfinite(train))
        np.testing.assert_array_equal(upper, np.log1p([0., 3., 7.]))
        z = np.stack((upper, np.nextafter(upper, np.inf)))
        flags = ex.flag_excursions(z, upper, [1])
        np.testing.assert_array_equal(flags["flagged"], [[False]*3, [True, False, True]])
        for bad in (np.array([[np.nan]]), np.array([[-1.]])):
            with self.assertRaises(ValueError):
                ex.fit_log_upper(bad, np.isfinite(bad))
        with self.assertRaises(ValueError):
            ex.fit_log_upper(train, np.ones_like(train, dtype=bool))

    def test_same_valid_denominator_unseen_alerts_and_missed_error(self):
        prediction = np.zeros((2*ex.WEEK, 3))
        prediction[:2] = [[100., 5., 7.], [100., 3., -.5]]
        prediction[ex.WEEK, 1] = 4.
        flags = ex.flag_excursions(np.log1p(prediction), np.log1p([1., 3., 0.]), [0])
        truth = np.full_like(prediction, np.nan)
        truth[:2] = [[0., 1., np.nan], [0., 0., 0.]]
        truth[ex.WEEK, 1] = 3.
        a, b = ex.score_weeks(flags, prediction, truth, np.isfinite(truth))
        self.assertEqual((a["unretained_count"], a["flagged_count"]), (1344, 2))
        self.assertEqual((a["valid_count"], a["flagged_valid"], a["unflagged_valid"]), (3, 1, 2))
        self.assertEqual((a["sse"], a["flagged_sse"], a["unflagged_sse"]), (25.25, 16., 9.25))
        self.assertEqual((a["p"], a["q"], a["max_unflagged_abs_error"]), (1/3, 16/25.25, 3.))
        self.assertEqual((b["week"], b["p"], b["q"], b["max_unflagged_abs_error"]), (2, 1., 1., None))

    def test_no_truth_distinct_from_zero_sse(self):
        prediction = np.zeros((2*ex.WEEK, 2))
        flags = ex.flag_excursions(prediction, np.zeros(2), [0])
        truth = prediction.copy()
        truth[:ex.WEEK, 1] = np.nan
        a, b = ex.score_weeks(flags, prediction, truth, np.isfinite(truth))
        self.assertEqual((a["valid_count"], a["p"], a["q"], a["max_unflagged_abs_error"]),
                         (0, None, None, None))
        self.assertEqual((b["valid_count"], b["p"], b["q"], b["max_unflagged_abs_error"]),
                         (672, 0., None, 0.))

    def test_nonfinite_prediction_rejected_even_without_truth(self):
        prediction = np.zeros((ex.WEEK, 2))
        flags = ex.flag_excursions(prediction, np.zeros(2), [0])
        truth = np.full_like(prediction, np.nan)
        prediction[-1, 1] = np.inf
        with self.assertRaises(ValueError):
            ex.flag_excursions(prediction, np.zeros(2), [0])
        with self.assertRaises(ValueError):
            ex.score_weeks(flags, prediction, truth, np.isfinite(truth))
