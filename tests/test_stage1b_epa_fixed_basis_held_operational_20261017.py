"""Three new pure endpoint cases; no files, real data or old science tests."""
import unittest
import numpy as np
from scripts.revision import stage1b_epa_fixed_basis_held_operational_20261017 as scoring


class FixedOperationalEndpointTests(unittest.TestCase):
    def test_known_orthogonal_prefix_ratio(self):
        held = np.asarray([[1., 2., 2.], [0., 1., 0.]])
        report = scoring.score_fixed_subspace(held, np.eye(3), np.zeros(3),
                                              np.asarray([[True, True, False], [True, False, True]]), rank=2)
        self.assertAlmostEqual(report["captured_fraction_at_fixed_K"], 0.6)
        self.assertEqual(report["observed_coverage"]["count"], 4)
        self.assertFalse(report["basis_refit"])
        self.assertFalse(report["K_reselected"])

    def test_fitted_center_endpoint_differs_from_held_self_centering(self):
        held = np.asarray([[10., -1.], [10., 1.]])
        mask = np.ones(held.shape, dtype=np.bool_)
        report = scoring.score_fixed_subspace(held, np.eye(2), np.zeros(2), mask, rank=1)
        self.assertAlmostEqual(report["captured_fraction_at_fixed_K"], 200. / 202.)
        self_centered = scoring.score_fixed_subspace(held, np.eye(2), held.mean(axis=0), mask, rank=1)
        self.assertEqual(self_centered["captured_fraction_at_fixed_K"], 0.)
        self.assertFalse(report["held_mean_reestimated"])

    def test_partial_basis_does_not_renormalize_captured_energy_to_one(self):
        held = np.asarray([[1., 1.], [-1., -1.]])
        report = scoring.score_fixed_subspace(held, np.asarray([[1.], [0.]]), np.zeros(2),
                                              np.ones(held.shape, dtype=np.bool_), rank=1)
        self.assertEqual(report["captured_fraction_at_fixed_K"], 0.5)
        self.assertEqual(report["held_operational_input_energy"], 4.)
        self.assertEqual(report["captured_operational_input_energy"], 2.)


if __name__ == "__main__":
    unittest.main()
