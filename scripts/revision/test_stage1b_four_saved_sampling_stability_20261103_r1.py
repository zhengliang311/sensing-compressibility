"""FIRST original-grid/new-sampling contracts only; synthetic arrays, no real data."""
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest import mock

import numpy as np
import stage1b_four_saved_sampling_stability_20261103_r1 as worker


class FirstSavedPrefixSampling(unittest.TestCase):
    def test_first_four_fixed_original_grids_and_source_roles(self):
        config = json.loads((Path(__file__).resolve().parents[2] / "configs" / (worker.NAME + ".json")).read_text(encoding="utf-8"))
        self.assertEqual(config, worker.binding_definition())
        self.assertEqual(sum(len(item["candidates"]) for item in worker.CASES.values()), 33)
        for case, item in worker.CASES.items():
            budgets, requests = worker.original_grid(item["N"], item["K"], item["N"])
            self.assertEqual([m for m in budgets if m > item["K"]], item["candidates"])
            self.assertEqual(len(requests), 16)
            self.assertIn(item["K"], budgets)
            inputs = worker.source_inputs(case)
            self.assertTrue(all(set(row) == {"path", "max_bytes"} and row["path"].startswith("/home/") and "\\" not in row["path"] for row in inputs.values()))
            self.assertFalse(any(token in row["path"] for row in inputs.values() for token in ("observed.npy", "train_model_input", "held_training", "validation_visible", "future")))
        self.assertEqual(worker.original_grid(1942, 81, 1942)[0], [39, 41, 61, 81, 97, 101, 122, 162, 194, 243, 291, 324, 388, 583, 971, 1359])
        budgets, requests = worker.original_grid(146, 103, 146)
        self.assertNotIn(146, budgets)
        self.assertTrue(any(row["rounded_budget"] == 155 and row["unavailable_reason"] == "above_deployable_capacity" for row in requests))

    def test_first_below_K_is_zero_column_rank_without_rectangular_SVD(self):
        api = SimpleNamespace(linalg=SimpleNamespace(svd=mock.Mock(side_effect=AssertionError("no belowK SVD"))))
        report = worker.new_prefix_point(np.eye(3, 2), np.arange(3), 1, np=api)
        self.assertEqual(report["sigma_min_column_rank"], 0.0)
        self.assertEqual(report["strict_status"], "unidentifiable_below_K")
        self.assertTrue(report["unbounded_noise_amplification"])
        self.assertIsNone(report["condition_number"])
        self.assertIsNone(report["noise_amplification_bound_model_coordinate"])
        api.linalg.svd.assert_not_called()

    def test_first_model_coordinate_sigma_and_noise_bound_not_rcond_reciprocal(self):
        basis = np.array([[.5, 0], [0, 1], [np.sqrt(.75), 0]], dtype=np.float64)
        report = worker.new_prefix_point(basis, np.arange(3), 2, np=np)
        self.assertEqual(report["sigma_min_column_rank"], .5)
        self.assertEqual(report["condition_number"], 2.)
        self.assertEqual(report["noise_amplification_bound_model_coordinate"], 2.)
        self.assertEqual(report["spectral_tail_bound_multiplier"], 3.)
        self.assertTrue(report["strict_numerical_gate_passed"])
        scaled = worker.point_from_singular_values(4, 2, .25, .5, "synthetic")
        self.assertEqual(scaled["condition_number"], 2.)
        self.assertEqual(scaled["noise_amplification_bound_model_coordinate"], 4.)
        self.assertFalse(worker.point_from_singular_values(4, 2, 1e-13, .5, "synthetic")["strict_numerical_gate_passed"])

    def test_first_profile_reuses_K_and_only_SVDs_new_prefixes(self):
        for case, item in worker.CASES.items():
            seed = dict(minimum_singular_value_at_K_op=item["minimum_seed_singular_value"], maximum_singular_value_at_K_op=.9,
                condition_number_at_K_op=item["seed_condition_number"], full_column_rank_at_K_op=True)
            worker.validate_seed(case, seed)
            class Basis:
                shape = (item["N"], item["K"])
                def __getitem__(self, index):
                    return (len(index[0]), self.shape[1])
            svd = mock.Mock(return_value=[.9, .4])
            api = SimpleNamespace(linalg=SimpleNamespace(svd=svd))
            report = worker.profile(case, Basis(), np.arange(item["N"]), seed, np=api)
            self.assertEqual(svd.call_count, len(item["candidates"]))
            self.assertEqual([call.args[0][0] for call in svd.call_args_list], item["candidates"])
            saved = next(row for row in report["sampling_points"] if row["sensor_count"] == item["K"])
            self.assertEqual(saved["sigma_min_column_rank"], seed["minimum_singular_value_at_K_op"])
            self.assertEqual(saved["condition_number"], seed["condition_number_at_K_op"])
            self.assertEqual(saved["source"], "original_accepted_K_prefix_scalar_reused_no_SVD")
            self.assertEqual(report["below_K_numeric_SVD_count"], 0)
        seed["minimum_singular_value_at_K_op"] = .123
        with self.assertRaisesRegex(RuntimeError, "K-prefix"):
            worker.validate_seed(case, seed)


if __name__ == "__main__":
    unittest.main()
