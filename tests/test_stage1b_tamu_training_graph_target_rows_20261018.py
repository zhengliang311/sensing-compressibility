"""New exact TAMU row math and complete-merge equivalence on synthetic data."""
from dataclasses import replace
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import stage1b_tamu_load_training_graph_20261018 as rows
from sensingcompress.graphs.multilayer import granger_causality, mutual_information


class NewTAMUTargetRows(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(20261018)
        self.X = rng.normal(size=(88, 6))
        for t in range(3, len(self.X)):
            self.X[t, 1] += 0.9 * self.X[t - 1, 0]
            self.X[t, 2] += 0.7 * self.X[t - 2, 1]
        self.ids = np.array([1010, 1001, 1030, 1020, 1099, 1005], dtype=np.int64)
        self.view = "synthetic_fit"

    def blocks(self, layer):
        return [rows.compute_target_rows(self.X, target, layer=layer, view=self.view, node_ids=self.ids)
                for target in ([5, 1], [3], [4, 0, 2])]

    def merge(self, blocks, layer):
        return rows.merge_and_finalize(blocks, layer=layer, view=self.view,
                                       node_ids=self.ids, fitting_rows=len(self.X))

    def test_MI_keeps_full_feature_order_and_matches_original(self):
        original = mutual_information(self.X, k_neighbors=5, k=4, threshold=None, random_state=0, n_jobs=1)
        actual = self.merge(self.blocks("mi"), "mi")
        np.testing.assert_array_equal(actual.toarray(), original.toarray())

    def test_Granger_directed_coordinates_and_final_graph_match_original(self):
        original = granger_causality(self.X, max_lag=3, alpha=0.05, standardize=True)
        blocks = self.blocks("granger")
        directed = rows.merge_directed_rows(blocks, layer="granger", view=self.view,
                                            node_ids=self.ids, fitting_rows=len(self.X))
        np.testing.assert_array_equal(directed, original.toarray())
        np.testing.assert_array_equal(self.merge(blocks, "granger").toarray(), original.maximum(original.T).toarray())
        self.assertGreater(directed[0, 1], directed[1, 0])

    def test_MI_averages_full_directed_rows_before_top4(self):
        matrix = np.zeros((6, 6), dtype=np.float64)
        matrix[0] = [0, 1, 2, 3, 4, 5]
        matrix[1, 0] = 10
        block = rows.TargetRowBlock("mi", self.view, self.ids, len(self.X), np.arange(6), matrix)
        graph = self.merge([block], "mi")
        self.assertEqual(graph[0, 1], 5.5)  # Premature row top4 would silently reduce this to5.

    def test_merge_rejects_missing_duplicate_and_mixed_coordinates(self):
        matrix = np.zeros((6, 6), dtype=np.float64)
        block = rows.TargetRowBlock("mi", self.view, self.ids, len(self.X), np.arange(6), matrix)
        with self.assertRaisesRegex(ValueError, "missing"):
            self.merge([replace(block, targets=np.arange(5), target_major_weights=matrix[:5])], "mi")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            self.merge([block, block], "mi")
        with self.assertRaisesRegex(ValueError, "physical axis"):
            self.merge([replace(block, node_ids=self.ids[::-1])], "mi")
        with self.assertRaisesRegex(ValueError, "view"):
            self.merge([replace(block, view="different_fit")], "mi")


if __name__ == "__main__":
    unittest.main()
