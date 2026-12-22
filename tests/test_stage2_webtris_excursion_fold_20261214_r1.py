"""Synthetic forward data only; exercise the actual ranking, covariance and decoder."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "revision"))
import stage1b_full_training_complete_ranking_20261020_r1 as ordering
import stage2_stage1_guided_complete_ranking as ranking
import stage2_epa_88101_train_only_shrinkage_covariance_20261104_r1 as shrinkage
import stage2_train_only_sample_lmmse_validation as decoder
import stage2_webtris_excursion_fold_20261214_r1 as fold


def example():
    ids = np.array(["a", "b", "c", "d"])
    raw = np.array([[1., 0., 3., 2.], [2., 1., 6., 3.], [np.nan, 5., 7., 2.],
                    [6., 0., 2., 2.], [7., 4., 5., 1.], [4., 3., 1., 2.]])
    center = np.nanmean(np.log1p(raw), axis=0)
    model = np.log1p(raw) - center
    model[2, 0] = model[1, 0]
    return dict(boundary_ids=ids, graph_ids=ids.copy(), basis=np.eye(4)[:, [1, 3, 0, 2]],
                train_us=np.arange(6), train_volume=raw, train_observed=np.isfinite(raw),
                center=center, train_model=model)


def fit(arrays):
    return fold.fit_training(arrays, 2, ordering=ordering, ranking_core=ranking, shrinkage=shrinkage)


class ForwardExcursions(unittest.TestCase):
    def test_fit_and_two_horizons_share_no_target_information(self):
        a = example()
        fitted = fit(a)
        np.testing.assert_array_equal(fitted["order"], [1, 3, 0, 2])
        np.testing.assert_array_equal(fitted["upper"], np.log1p([7., 5., 7., 3.]))
        np.testing.assert_array_equal(fitted["fit"]["mean_z"], a["train_model"].mean(axis=0))

        # The missing fitted value contributed to the causal mean, not the observed maximum.
        self.assertNotEqual(fitted["fit"]["mean_z"][0], 0.)
        plan = dict(N=4, candidate_order=fitted["order"][:3], sources={1: ["q", "K"], 2: ["q"]})
        held = np.zeros((2 * fold.WEEK, 4))
        mask = np.zeros_like(held, dtype=bool)
        held[:, [0, 2]] = np.nan  # hidden non-retained inputs
        mask[fold.WEEK:, 1] = True
        held[fold.WEEK:, 1] = 4.
        predictions = fold.predict_all(plan, fitted, held, mask, decoder=decoder)
        self.assertEqual(list(predictions), [1, 2])
        for b, (alerts, y) in predictions.items():
            self.assertEqual(alerts["unretained"].sum(), 4-b)
            self.assertFalse(alerts["flagged"][:, [1, 3][:b]].any())
            np.testing.assert_allclose(y[0], np.expm1(a["center"] + fitted["fit"]["mean_z"]))
            self.assertGreater(y[-1, 1], 5)
            truth = np.full_like(y, np.nan)
            truth[fold.WEEK:, 0] = 8.
            weeks = fold.score_weeks(alerts, y, truth, np.isfinite(truth))
            self.assertEqual([w["valid_count"] for w in weeks], [0, fold.WEEK])
            self.assertAlmostEqual(weeks[1]["sse"], fold.WEEK * (y[-1, 0] - 8.)**2)

    def test_mixed_axis_and_insufficient_training_coverage_rejected(self):
        a = example()
        a["graph_ids"] = a["graph_ids"][::-1]
        with self.assertRaises(ValueError):
            fit(a)
        a = example()
        a["train_volume"][0, 0] = np.nan
        a["train_observed"][0, 0] = False
        with self.assertRaises(ValueError):
            fit(a)

    def test_reject_leaked_truth_before_scoring(self):
        with self.assertRaisesRegex(ValueError, "without scoring targets"):
            fold.evaluate("train2w_hold2w", {"held_volume": np.zeros((1,1))}, self.fail,
                          ordering=ordering, ranking_core=ranking, shrinkage=shrinkage, decoder=decoder)
