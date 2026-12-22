"""Synthetic fixed-sentinel prefixes; no service or training files."""
import unittest
from unittest import mock

import numpy as np
import stage1b_deployed_sampling_20261214_r1 as deployed
import stage1b_four_saved_sampling_stability_20261103_r1 as sampling


class DeployedSampling(unittest.TestCase):
    def setUp(self):
        self.basis = np.tile(np.eye(2), (3, 1)) / np.sqrt(3.)
        self.original = np.array([1, 0, 5, 2, 3, 4], dtype=np.int64)
        self.ranking = np.array([1, 0, 2, 3, 4, 5], dtype=np.int64)
        self.sentinels = np.array([5], dtype=np.int64)
        self.mask = np.array([[1, 1, 1, 0, 0, 0], [1, 1, 1, 0, 0, 1],
                              [0, 1, 1, 0, 0, 0], [1, 0, 1, 0, 0, 1],
                              [1, 0, 1, 0, 0, 0], [0, 0, 0, 0, 0, 1]], dtype=bool)
        self.rows = []
        for b in (1, 2, 3, 4):
            views = dict(all_network=self.ranking, dynamic_unretained=self.ranking[b:],
                         fixed_sentinel=self.sentinels)
            self.rows.append(dict(budget=b, views={
                key: dict(target_observation_count=int(self.mask[:, cols].sum()))
                for key, cols in views.items()}))
        self.points = {b: sampling.new_prefix_point(self.basis, self.original, b, np=np)
                       for b in (2, 3, 4)}
        self.patterns = [
            dict(physical_row_positions=[1, 2], exact_metrics=sampling.new_prefix_point(
                self.basis, np.array([1, 2]), 2, np=np)),
            dict(physical_row_positions=[0, 1, 2], bound=dict(original_numerical_gate_proved=True))]

    def profile(self):
        return deployed.profile(self.basis, self.original, self.ranking, self.sentinels,
                                self.mask, self.rows, self.points, self.patterns, sampling, np=np)

    def test_only_exact_row_sets_reused_and_new_sets_decomposed_once(self):
        with mock.patch.object(np.linalg, "svd", wraps=np.linalg.svd) as svd:
            summaries, details = self.profile()
        self.assertEqual(svd.call_count, 2)
        self.assertEqual(len(details), 4)
        self.assertEqual({tuple(d["physical_row_positions"]): d["origin"] for d in details},
                         {(0, 1): "static", (1, 2): "pattern", (0, 1, 2): "new", (0, 2): "new"})
        self.assertTrue(all(d["exact_metrics"]["sensor_count"] ==
                            len(d["physical_row_positions"]) for d in details))
        repeated = next(d for d in details if d["physical_row_positions"] == [0, 2])
        self.assertEqual(repeated["times_by_budget"], {"3": [3, 4], "4": [3, 4]})
        self.assertEqual([s["min_sigma_among_count_sufficient"] for s in summaries][2:], [0., 0.])
        self.assertIsNone(summaries[0]["min_sigma_among_count_sufficient"])
        fields = ("budget", "below_K", "passed", "numerical_hold", "reused", "new")
        self.assertEqual([tuple(s[f] for f in fields) for s in summaries],
                         [(1, 6, 0, 0, 0, 0), (2, 4, 2, 0, 2, 0),
                          (3, 1, 3, 2, 1, 4), (4, 1, 3, 2, 1, 4)])

    def test_rejects_changed_candidate_order_even_when_counts_match(self):
        self.ranking[[3, 4]] = self.ranking[[4, 3]]
        with self.assertRaises(ValueError):
            self.profile()

    def test_rejects_each_inconsistent_service_view(self):
        for name, view in self.rows[1]["views"].items():
            with self.subTest(view=name):
                view["target_observation_count"] += 1
                with self.assertRaises(ValueError):
                    self.profile()
                view["target_observation_count"] -= 1
