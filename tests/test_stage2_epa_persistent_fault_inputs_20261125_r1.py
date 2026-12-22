"""First small synthetic contracts for EPA persistent outage preparation."""
import unittest

import numpy as np

from scripts.revision import stage2_epa_persistent_fault_inputs_20261125_r1 as faults
from scripts.revision import stage2_epa_guideline_scoring_20261109_r1 as scores


class PersistentFaultInputs(unittest.TestCase):
    def test_exact_counts_and_aliases_do_not_hide_small_budget_severity(self):
        self.assertEqual([faults.failed_count(2, p) for p in (0,5,10,20,30)], [0,1,1,1,1])
        self.assertEqual([faults.failed_count(63, p) for p in (0,5,10,20,30)], [0,4,7,13,19])
        result = faults.persistent_fault_design([2,0], [1,2,0], 5)
        self.assertEqual(result["realized_fraction"], 0.5)
        self.assertEqual(result["original_budget"], 2)
        np.testing.assert_array_equal(result["failed_rows"], [2])

    def test_rates_share_priority_and_zero_reuses_normal(self):
        selected = np.arange(20)
        priority = np.arange(24)[::-1]
        lower = faults.persistent_fault_design(selected, priority, 10)
        upper = faults.persistent_fault_design(selected, priority, 20)
        np.testing.assert_array_equal(lower["failed_rows"], upper["failed_rows"][:2])
        zero = faults.persistent_fault_design(selected, priority, 0)
        self.assertTrue(zero["normal_result_reuse"])
        np.testing.assert_array_equal(zero["surviving_retained_rows"], selected)
        with self.assertRaises(ValueError):
            faults.persistent_fault_design([0,1], [0,2], 10)

    def test_failed_inputs_do_not_delete_truth_or_resurrect_natural_missingness(self):
        truth_mask = np.array([[True, True, False], [False, True, True]])
        original = truth_mask.copy()
        available = faults.persistent_input_availability(truth_mask, [1])
        np.testing.assert_array_equal(truth_mask, original)
        np.testing.assert_array_equal(available, [[True,False,False], [False,False,True]])
        self.assertEqual(int(truth_mask.sum()), 4)
        self.assertEqual(int(available.sum()), 2)

    def test_existing_scorer_counts_failed_sites_and_only_substitutes_survivors(self):
        truth = np.array([[10.,20.,30.], [11.,21.,31.]])
        truth_mask = np.ones(truth.shape, dtype=bool)
        prediction = np.zeros_like(truth)
        center = np.array([5.,6.,7.])
        design = faults.persistent_fault_design([0,1], [1,0,2], 30)
        model, reference = scores.matched_information_arrays(
            truth, prediction, truth_mask, center, design["surviving_retained_rows"])
        np.testing.assert_array_equal(model[:,0], truth[:,0])
        np.testing.assert_array_equal(model[:,1], [0.,0.])
        np.testing.assert_array_equal(reference[:,1], [6.,6.])
        total = scores.hourly_matched_score(truth, model, reference, truth_mask, np.arange(3))
        self.assertEqual(total["target_observation_count"], 6)
        self.assertEqual(total["sum_squared_error"], 20**2 + 21**2 + 30**2 + 31**2)
        sentinel = scores.hourly_matched_score(truth, model, reference, truth_mask, np.array([2]))
        self.assertEqual(sentinel["target_observation_count"], 2)

    def test_normal_reuse_matches_existing_score_and_missing_predictions_are_not_dropped(self):
        truth = np.array([[2.,3.,4.]])
        truth_mask = np.ones(truth.shape, dtype=bool)
        prediction = np.zeros_like(truth)
        center = np.array([1.,1.,1.])
        zero = faults.persistent_fault_design([0,1], [1,0,2], 0)
        direct = scores.matched_information_arrays(truth, prediction, truth_mask, center, np.array([0,1]))
        reused = scores.matched_information_arrays(
            truth, prediction, truth_mask, center, zero["surviving_retained_rows"])
        for expected, actual in zip(direct, reused):
            np.testing.assert_array_equal(expected, actual)
        prediction[0,1] = np.nan
        with self.assertRaises(ValueError):
            scores.matched_information_arrays(truth, prediction, truth_mask, center, np.array([0]))


if __name__ == "__main__":
    unittest.main()
