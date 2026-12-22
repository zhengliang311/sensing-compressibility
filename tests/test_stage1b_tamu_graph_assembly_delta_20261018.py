"""First tests of new TAMU full-topology/monthly/node assembly only."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import stage1b_tamu_load_training_graph_20261018 as core


class NewTAMUAssemblyDelta(unittest.TestCase):
    def test_physical_graph_keeps_non_load_intermediate_and_parallel_impedance(self):
        # Bus2 is not a load endpoint. Parallel1--2 gives0.1;2--3 adds0.2.
        graph = core.electrical_distance_knn(np.array([1, 3]), np.array([1, 2, 3, 4]),
            [(1, 2, .2), (1, 2, .2), (2, 3, .2), (3, 4, 0)])
        self.assertAlmostEqual(graph[0, 1], np.exp(-.3 ** 2 / (2 * .5 ** 2)), places=15)
        self.assertEqual(graph.nnz, 2)

    def test_real_calendar_and_training_center_are_preserved_in_node_structure(self):
        rng = np.random.default_rng(41)
        signal = rng.standard_normal((1440, 6)) + np.arange(6)[None, :]
        ticks = np.datetime64("2016-01-01T00", "us").astype(np.int64) + np.arange(1440) * 3600000000
        labels, slices = core.fitting_calendar(signal, ticks, np.arange(6), month_count=2)
        self.assertEqual(labels, ["2016-01", "2016-02"])
        self.assertEqual([item.stop - item.start for item in slices], [744, 696])
        graph = core.original_graphs.correlation_pearson(signal, k=4, keep_negative=False)
        layers = {name: graph for name in ("W_dist", "W_corr", "W_mi", "W_gran")}
        layers["W_layer5"] = [graph, graph]
        operator, arrays, summary = core.construct_node_structure(layers, signal)
        np.testing.assert_array_equal(arrays["analysis_center_mw.npy"], signal.mean(axis=0))
        self.assertTrue(summary["complete_spectrum"])
        self.assertEqual(arrays["node_basis.npy"].shape, (6, 6))
        # Replicated logical graphs retain one mathematical component, not extra weight.
        self.assertEqual(len(summary["operator_construction"]["components"]), 1)
        self.assertLess(summary["maximum_eigenpair_residual"], 1e-7)
        with self.assertRaisesRegex(ValueError, "continuous hourly"):
            core.fitting_calendar(signal, ticks + 3600000000, np.arange(6), month_count=2)


if __name__ == "__main__":
    unittest.main()
