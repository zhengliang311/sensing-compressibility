"""Synthetic fold geometry checks. No observations, scores or model files are opened."""
from copy import deepcopy
import json
import unittest

import numpy as np

from scripts.revision import sensing_v3_fold_predict_20261213_r1 as w


def fixture(family="WebTRIS", panel="operational", view="all_network"):
    train, target = w.split_cases(family, panel)
    features, training_rmse, target_budgets = {}, {}, {}
    for i, (k, g) in enumerate(w.GRID.items()):
        if k not in train + target:
            continue
        features[k] = dict(case_id=k, holdout_family=g.family, network_type=g.network, domain=g.domain,
                           sentinel_policy="training_tail" if g.family == "EPA" else "fixed_random",
                           N=g.n, K=g.n // 2, s_tr=2. + i, unit="synthetic_unit",
                           raw_missing_fraction=0., covariance_effective_rank_ratio=.125 * (i + 1))
        if k in train:
            y = (1 + i) * np.arange(1., 9.)
            training_rmse[k] = dict(view=view, budgets=list(g.common), rmse=(features[k]["s_tr"] * y).tolist())
        else:
            extras = [b for b in range(1, g.capacity + 1) if b not in g.common]
            target_budgets[k] = sorted(list(g.common) + extras[:g.full_grid_n - 8])
    return dict(holdout_family=family, panel=panel, view=view, features=features,
                training_rmse=training_rmse, target_budgets=target_budgets)


class FoldPredictTest(unittest.TestCase):
    def test_fold_completeness_and_no_target_labels(self):
        inputs = fixture("EPA", view="fixed_sentinel")
        report = w.predict_fold(**inputs)
        self.assertEqual(set(report["cases"]), {"epa_88101_L1", "epa_88101_L2"})
        self.assertEqual(report["training_case_weights"], {"eea_germany_L0": .5, "webtris_m25_L0": .5})
        self.assertEqual(report["view"], "fixed_sentinel")
        for case in report["cases"].values():
            self.assertFalse(case["domain_fallback"])
            self.assertEqual(set(case["common"]["predictions"]), set(w.COMMON_MODELS))
            self.assertEqual(set(case["full"]["predictions"]), set(w.FULL_MODELS))
            self.assertEqual(case["common"]["predictions"]["domain_median"]["y"], (3 * np.arange(1, 9)).tolist())
        json.dumps(report, allow_nan=False)
        for error in ("target_label", "feature_label", "wrong_view", "extra_training_point", "invalid_scale", "one_EPA"):
            bad = deepcopy(inputs)
            row = bad["training_rmse"]["eea_germany_L0"]
            if error == "target_label":
                bad["training_rmse"]["epa_88101_L2"] = row
            elif error == "feature_label":
                bad["features"]["epa_88101_L1"]["rmse"] = [1] * 8
            elif error == "wrong_view":
                row["view"] = "all_network"
            elif error == "extra_training_point":
                row["budgets"].append(103)
                row["rmse"].append(10.)
            elif error == "invalid_scale":
                bad["features"]["epa_88101_L1"]["s_tr"] = None
            else:
                del bad["target_budgets"]["epa_88101_L2"]
            with self.subTest(error=error), self.assertRaises(ValueError):
                w.predict_fold(**bad)

    def test_family_mean_before_median_and_domain_fallback(self):
        report = w.predict_fold(**fixture())
        self.assertEqual(report["training_case_weights"], {"epa_88101_L1": .25, "epa_88101_L2": .25, "eea_germany_L0": .5})
        case = report["cases"]["webtris_m25_L0"]
        self.assertTrue(case["domain_fallback"])
        predicted = case["common"]["predictions"]
        self.assertEqual(predicted["domain_median"], predicted["global_median"])
        np.testing.assert_allclose(predicted["global_median"]["y"], 2.25 * np.arange(1., 9.))
        fit = report["fits"]["S"]
        for constant in ("domain:air", "missing", "K_ratio"):
            self.assertFalse(fit["active"][fit["terms"].index(constant)])
        self.assertNotIn("domain:traffic", fit["terms"])

    def test_weighted_standardization_and_unit_penalty_against_augmented_lstsq(self):
        inputs = fixture()
        report = w.predict_fold(**inputs)
        fit = report["fits"]["size"]
        log_q, log_n, response = [], [], []
        for i, (k, weight) in enumerate(report["training_case_weights"].items()):
            g = w.GRID[k]
            log_q.extend(np.log(np.asarray(g.common) / g.n))
            log_n.extend([np.log(g.n)] * 8)
            response.extend(np.log1p((i + 1) * np.arange(1., 9.)))
        X = np.column_stack((log_q, np.square(log_q), log_n))
        weights = np.repeat([.25, .25, .5], 8) / 8
        center = np.average(X, axis=0, weights=weights)
        scale = np.sqrt(np.average((X - center)**2, axis=0, weights=weights))
        np.testing.assert_allclose(fit["means"], center)
        np.testing.assert_allclose(fit["scales"], scale)
        design = np.column_stack((np.ones(24), (X - center) / scale))
        mat = np.vstack((np.sqrt(weights[:, None]) * design, np.eye(4)[1:]))
        rhs = np.r_[np.sqrt(weights) * response, np.zeros(3)]
        np.testing.assert_allclose(fit["coefficients"], np.linalg.lstsq(mat, rhs, rcond=None)[0], atol=1e-13)

    def test_full_grid_is_only_queried_and_shape_is_prediction_only(self):
        inputs = fixture()
        before = deepcopy(inputs)
        case = "webtris_m25_L0"
        a = w.predict_fold(**inputs)
        self.assertEqual(inputs, before)
        g = w.GRID[case]
        inputs["target_budgets"][case] = sorted(list(g.common) + list(range(530, 538)))
        b = w.predict_fold(**inputs)
        self.assertEqual(a["fits"], b["fits"])
        self.assertEqual(a["cases"][case]["common"], b["cases"][case]["common"])
        grids = a["cases"][case]
        self.assertIn(True, grids["full"]["below_K"])
        self.assertIn(False, grids["full"]["below_K"])
        for grid in (grids["common"], grids["full"]):
            for model, raw in grid["predictions"].items():
                shape = grid["nonincreasing"][model]
                np.testing.assert_allclose(shape["y"], w.nonincreasing(raw["y"]))
                np.testing.assert_allclose(raw["rmse"], np.asarray(raw["y"]) * grids["s_tr"])
                self.assertTrue(np.all(np.diff(shape["y"]) <= 0))
        np.testing.assert_allclose(w.nonincreasing([3., 1., 4., 1.]), [3., 2.5, 2.5, 1.])
        self.assertGreater(grids["common"]["predictions"]["global_median"]["y"][-1],
                           grids["common"]["predictions"]["global_median"]["y"][0])

    def test_synthetic_separate_and_target_bandwidth_not_in_B(self):
        with self.assertRaises(ValueError):
            w.split_cases("TAMU", "operational")
        inputs = fixture("TAMU", "with_synthetic")
        a = w.predict_fold(**inputs)
        self.assertEqual(a["training_case_weights"]["epa_88101_L1"], 1 / 8)
        self.assertEqual(a["training_case_weights"]["simbench_power_L0"], 1 / 4)
        key = "tamu_load_N1125"
        inputs["features"][key]["K"] = 10
        b = w.predict_fold(**inputs)
        for grid in ("common", "full"):
            original = a["cases"][key][grid]["predictions"]
            changed = b["cases"][key][grid]["predictions"]
            for model in ("size", "B"):
                self.assertEqual(original[model], changed[model])
            self.assertNotEqual(original["S"], changed["S"])


if __name__ == "__main__":
    unittest.main()
