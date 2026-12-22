"""Synthetic M25 fold with changing and empty availability sets."""
from types import SimpleNamespace
import unittest

import numpy as np

from scripts.revision import stage2_train_only_sample_lmmse_validation as core
from scripts.revision.stage2_webtris_excursion_predict_20261214_r1 import predict


def example():
    # Non-prefix station 1 has no visible values. Missing retained inputs
    # have finite fills; the estimator must ignore them whenever masked.
    return dict(core=core, mean=np.array([.1, .2, .3]), center=np.array([2., 1., 3.]),
                covariance=np.array([[2., .5, 0.], [.5, 2., -.5], [0., -.5, 1.]]),
                model_input=np.array([[1., np.nan, .5], [100., np.nan, .8],
                                      [200., np.nan, 300.], [-1., np.nan, .5]]),
                observed=np.array([[1, 0, 1], [0, 0, 1], [0, 0, 0], [1, 0, 1]], dtype=bool),
                retained_rows=np.array([2, 0]), rcond=.1)


class ExcursionPredict(unittest.TestCase):
    def test_one_original_inverse_matches_original_core(self):
        a = example()
        log_value, volume = predict(**a)
        prefix = a["retained_rows"]
        order = SimpleNamespace(complete_ranking=np.array([2, 0, 1]), inverse_transform="expm1",
                                training_scale_transformed=np.ones(3), training_center_transformed=a["center"])
        fit = SimpleNamespace(mean_z=a["mean"], covariance=a["covariance"],
                              covariance_rcond_lower_bound=a["rcond"])
        original = core._predict_budget(order, fit, core.ValidationBudgetInput(
            2, a["model_input"][:, prefix].copy(), a["observed"][:, prefix].copy()))
        np.testing.assert_array_equal(volume, original.prediction_original)
        np.testing.assert_array_equal(log_value[2], a["center"] + a["mean"])
        np.testing.assert_allclose(log_value[:, 1], [1.325, .95, 1.2, .825], rtol=1e-14)

    def test_preinverse_survives_rounding_and_hidden_values_do_not_enter(self):
        a = example()
        a["model_input"][1, 2] = 130.
        before, after = predict(**a)
        self.assertLess(before[1, 1], -60.)
        self.assertEqual(after[1, 1], -1.)
        a["model_input"][:, 1] = 500.
        a["model_input"][~a["observed"]] = -100.
        log_value, volume = predict(**a)
        np.testing.assert_array_equal(log_value, before)
        np.testing.assert_array_equal(volume, after)

    def test_fit_gate_cholesky_and_inverse_overflow(self):
        a = example()
        with self.assertRaises(ValueError):
            predict(**dict(a, rcond=1e-11))
        with self.assertRaises(core.NumericalGateError):
            predict(**dict(a, covariance=np.ones((3, 3))))
        with self.assertRaises(core.NumericalGateError):
            predict(**dict(a, center=np.array([2., 1000., 3.])))
