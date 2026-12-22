"""Synthetic contracts for the new RMSE/paired-degradation family only."""
import unittest

import numpy as np

from scripts.revision import stage2_epa_service_bounds_20261213_r1 as w
from tests.test_stage2_epa_joint792_inference_20261205_r1 import fixture


def synthetic_panel():
    columns, arrays = w.daily.assemble(*fixture())
    sse = arrays["model_sse"]
    for c in columns:
        alias = c["same_count_condition_alias_of"]
        if alias is not None:
            sse[:, c["coordinate"]] = sse[:, alias]
    return columns, sse


class ServiceBoundContracts(unittest.TestCase):
    def test_only_same_three_accepted_daily_roles(self):
        binding = dict(schema=w.READER + "_inputs", inputs={
            role: dict(source_directory=path, task_id=w.TASKS[role], acceptance_record="logs/synthetic.json")
            for role, path in w.definition()["inputs"].items()})
        self.assertEqual(w.accepted_binding(binding), binding["inputs"])
        binding["inputs"]["l2_fault"]["task_id"] = "t44731"  # gain intervals, not daily statistics
        with self.assertRaisesRegex(ValueError, "service inputs"):
            w.accepted_binding(binding)

    def test_pooled_rmse_denominators_and_signed_pairs(self):
        # Two arms with distinct counts; each fault day has its paired normal day.
        weights = np.array([[1., 1.], [2., 0.], [0., 2.]])
        sse = np.array([[1, 4, 16, 4], [27, 12, 0, 0]])
        counts = np.array([[1, 1, 4, 4], [3, 3, 0, 0]])
        got = w.service_endpoints(weights, sse, counts, [1, 3], [0, 2])
        np.testing.assert_allclose(got[0], [np.sqrt(7), 2, 2, 1, 2-np.sqrt(7), -1])
        np.testing.assert_allclose(got[1], [1, 2, 2, 1, 1, -1])
        self.assertTrue(np.isnan(got[2, [2, 3, 5]]).all())

    def test_one_joint_upper_direction_rank_and_undefined(self):
        point = np.array([3., 1., 0.1, 4.])
        draws = np.tile(point, (9999, 1))
        draws[:500, 0] = 1.
        draws[500:1000, 1] = -4.
        draws[0, 3] = np.nan
        critical, rows = w.upper_family(point, draws, 9500)
        self.assertAlmostEqual(critical, 2 / np.std(draws[:, 0], ddof=1))
        self.assertAlmostEqual(rows[0]["simultaneous_upper"], 5)
        self.assertAlmostEqual(rows[1]["simultaneous_upper"], 6)
        self.assertIsNone(rows[2]["simultaneous_upper"])  # constant even if reduction rounds
        self.assertIsNone(rows[3]["simultaneous_upper"])

    def test_endpoint_identity_alias_and_mismatch(self):
        columns, sse = synthetic_panel()
        endpoints, faults, normals = w.endpoint_layout(columns, sse)
        self.assertEqual((len(endpoints), len(faults), len(normals)), (1496, 704, 704))
        self.assertEqual(sum(e["service_alias_of"] is not None for e in endpoints), 128)
        for row, f, n in zip(endpoints[792:], faults, normals):
            self.assertEqual(row["coordinate"], f)
            self.assertEqual(row["normal_coordinate"], n)
            self.assertEqual(columns[n]["family"], "normal")
            for key in ("case", "method", "original_budget", "view"):
                self.assertEqual(columns[n][key], columns[f][key])
            if row["service_alias_of"] is not None:
                self.assertGreaterEqual(row["service_alias_of"], 792)
        alias = next(r for r in columns if r["same_count_condition_alias_of"] is not None)
        sse[0, alias["coordinate"]] += 1.
        with self.assertRaisesRegex(ValueError, "aliases"):
            w.endpoint_layout(columns, sse)

    def test_suffix_includes_worse_later_sentinel_and_missing_limit(self):
        columns, sse = synthetic_panel()
        rows, _, _ = w.endpoint_layout(columns, sse)
        for r in rows:
            r.update(point=-1 if r["endpoint"] == w.ENDPOINTS[1] else 2, simultaneous_upper=3)
        tail = next(r for r in rows if r["case"] == w.daily.CASES[0] and r["original_budget"] == 8
                    and r["method"] == "sample_lmmse" and r["view"] == "fixed_sentinel"
                    and r["endpoint"] == "rmse" and r["family"] == "leverage")
        tail.update(point=7, simultaneous_upper=9)
        curves = w.frontier(rows, w.daily.BUDGETS, w.daily.METHODS)
        self.assertEqual(len(curves), 44)
        self.assertEqual([c["rmse_suffix_upper"] for c in curves[:4]], [9, 9, 9, 3])
        self.assertEqual(curves[2]["rmse_limiting_coordinate"], tail["service_coordinate"])
        self.assertEqual(curves[0]["rmse_point"], 2)
        self.assertEqual(curves[0]["degradation_point"], -1)
        self.assertEqual(curves[0]["normal_suffix_upper"], 3)
        tail["simultaneous_upper"] = None
        curves = w.frontier(rows, w.daily.BUDGETS, w.daily.METHODS)
        self.assertEqual([c["rmse_suffix_upper"] for c in curves[:4]], [None, None, None, 3])


if __name__ == "__main__":
    unittest.main()
