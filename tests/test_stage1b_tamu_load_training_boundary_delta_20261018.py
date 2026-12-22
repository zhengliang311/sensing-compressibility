"""Only new TAMU contribution validity, causal fill and fit-local eligibility."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import stage1b_tamu_load_training_boundary_adapter_20261018 as adapter


def view(values, buses, *, train_stop, held_stop, name):
    bus_values, bus_mask, contribution_mask, nodes = adapter.aggregate_complete_contributions(values, buses)
    dates = np.datetime64("2016-01-01T00") + np.arange(len(values)) * np.timedelta64(1, "h")
    return adapter.prepare_view(bus_values, bus_mask, contribution_mask, nodes, np.asarray(buses),
        np.ones(len(buses), dtype=np.int64), dates, train_stop=train_stop, held_stop=held_stop, name=name)


class NewTAMUBoundary(unittest.TestCase):
    def test_missing_contribution_is_not_zero_or_partial_sum(self):
        values = np.array([[1.0, 2.0, 0.0], [np.nan, 2.0, 4.0], [0.0, 0.0, np.inf]])
        total, mask, contributions, nodes = adapter.aggregate_complete_contributions(values, [1001, 1001, 1002])
        np.testing.assert_equal(nodes, [1001, 1002])
        np.testing.assert_equal(total, [[3.0, 0.0], [np.nan, 4.0], [0.0, np.nan]])
        np.testing.assert_equal(mask, [[True, True], [False, True], [True, False]])
        self.assertFalse(contributions[1, 0])
        self.assertTrue(contributions[2, 0])
        self.assertTrue(contributions[2, 1])

    def test_held_fill_starts_from_training_and_never_uses_later_values(self):
        values = np.array([[np.nan, 10.0], [2.0, 12.0], [4.0, 14.0], [6.0, 16.0],
                           [np.nan, np.nan], [20.0, 30.0], [np.nan, 40.0]])
        result = view(values, [1, 2], train_stop=4, held_stop=7, name="synthetic_fold")
        np.testing.assert_equal(result.arrays["train_center_mw.npy"], [4.0, 13.0])
        np.testing.assert_equal(result.arrays["train_model_input_centered_mw.npy"][0], [0.0, -3.0])
        np.testing.assert_equal(result.arrays["held_training_model_input_centered_mw.npy"],
                                [[2.0, 3.0], [16.0, 17.0], [16.0, 27.0]])
        np.testing.assert_equal(result.arrays["held_training_observed.npy"][0], [False, False])
        self.assertFalse(result.summary["standard_deviation_scaling"])
        self.assertFalse(result.summary["log1p_applied"])

    def test_each_fit_reselects_activity_without_borrowing_later_rows(self):
        values = np.array([[0.0, 1.0, 3.0], [0.0, 1.0, 3.0], [2.0, 1.0, 3.0], [2.0, 1.0, 3.0],
                           [9.0, 1.0, 3.0], [9.0, 1.0, 3.0], [9.0, 1.0, 3.0], [9.0, 1.0, 3.0]])
        early = view(values, [1, 2, 3], train_stop=4, held_stop=8, name="synthetic_early")
        full = view(values, [1, 2, 3], train_stop=8, held_stop=None, name="synthetic_full")
        np.testing.assert_equal(early.arrays["node_ids.npy"], [2, 3])
        np.testing.assert_equal(full.arrays["node_ids.npy"], [1, 2, 3])
        np.testing.assert_equal(early.arrays["candidate_complete_observation_fraction.npy"], [1.0, 1.0, 1.0])
        self.assertEqual(early.arrays["candidate_activity_fraction.npy"][0], 0.5)
        self.assertEqual(full.arrays["candidate_activity_fraction.npy"][0], 0.75)


if __name__ == "__main__":
    unittest.main()
