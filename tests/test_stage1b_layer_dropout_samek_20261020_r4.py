"""First synthetic interfaces for fixed-weight dropout operators, not old science."""
import contextlib
import copy
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np
import scipy.sparse as sp

from scripts.revision import stage1b_fixed_basis_paired_controls_20261018 as controls
from scripts.revision import stage1b_layer_dropout_samek_20261020_r4 as worker
from scripts.revision import stage1b_all_single_layer_samek_20261020_r2 as single

LOCAL = Path(__file__).resolve().parents[1]


def group(names, weights):
    return dict(logical_component_names=names, replica_count=len(names),
        effective_weight_hex=float(sum(weights)).hex(), logical_component_weights=[
            dict(logical_component_name=name, effective_weight_hex=float(weight).hex())
            for name, weight in zip(names, weights)])


class DropoutTests(unittest.TestCase):
    def test_frozen_54_coordinates_and_inputs_exclude_main_basis(self):
        config = json.loads((LOCAL / "configs" / (worker.NAME + ".json")).read_text(encoding="utf-8"))
        base = json.loads((LOCAL / "configs" / (worker.BASE_NAME + ".json")).read_text(encoding="utf-8"))
        worker.validate(config, base)
        paths = worker.input_paths(config, base, "pems_l0", single)
        self.assertTrue(any(path.endswith("normalized_node_operator.npz") for path in paths))
        self.assertTrue(any(path.endswith("W_road.npz") for path in paths))
        self.assertFalse(any(path.endswith(("node_basis.npy", "eigenvalues.npy")) for path in paths))
        self.assertFalse(any("W_layer5__" in path for path in paths))
        wrong = copy.deepcopy(config)
        wrong["cases"]["pems_l0"]["graph_task"] = "not_the_original_graph"
        with self.assertRaisesRegex(ValueError, "original fitted graph"):
            worker.validate(wrong, base)

    def test_shared_component_removal_subtracts_only_entry_weight(self):
        metadata = dict(components=[group(["a", "b"], [.25, .25]), group(["c"], [.5])])
        weights = worker.logical_weights(metadata, ["a", "b", "c"])
        self.assertEqual(weights["a"]["remaining_component_weight"], .25)
        a = np.diag([0., 1., 1., 2.])
        c = np.diag([0., .5, 1.5, 2.])
        main = .5 * a + .5 * c
        before = main.copy()
        signal = np.arange(8, dtype=np.float64).reshape(2, 4)
        primary = dict(held_operational_input_energy=float(np.sum(signal * signal)), captured_fraction_at_fixed_K=.8)
        item = dict(rows=2, N=4, K=2, layers=["a", "b", "c"])
        with patch.object(worker, "operator_control", wraps=worker.operator_control) as scorer:
            result = worker.score_dropouts(signal, main, dict(a=a, b=a, c=c), weights,
                item=item, primary=primary, controls=controls, np=np)
        self.assertEqual(len(scorer.call_args_list), 3)
        np.testing.assert_array_equal(scorer.call_args_list[0].args[1], .25 * a + .5 * c)
        np.testing.assert_array_equal(scorer.call_args_list[1].args[1], .25 * a + .5 * c)
        np.testing.assert_array_equal(scorer.call_args_list[2].args[1], .5 * a)
        np.testing.assert_array_equal(main, before)
        self.assertEqual(result["dropouts"]["a"]["remaining_total_weight"], .75)
        self.assertFalse(result["dropouts"]["a"]["remaining_weights_renormalized"])

    def test_direct_operator_interface_matches_original_toy_normalization(self):
        adjacency = np.array([[0., 2., 0.], [2., 0., 1.], [0., 1., 0.]])
        signal = np.array([[1., 2., 3.], [3., 1., 2.]])
        denominator = float(np.sum(signal * signal))
        operator = worker.normalized_component(sp.csr_matrix(adjacency), controls=controls, np=np)
        direct = worker.operator_control(signal, operator, 1, denominator, .9, controls=controls, np=np)
        old = controls.physical_control(signal, adjacency, 1, denominator, .9)
        self.assertEqual(direct["exact_rank_K_status"], old["exact_rank_K_status"])
        self.assertAlmostEqual(direct["captured_fraction_at_fixed_K"], old["captured_fraction_at_fixed_K"])
        self.assertAlmostEqual(direct["delta_main_minus_dropout_at_fixed_K"], old["delta_physical_at_fixed_K"])

    def test_cut_degenerate_block_retains_interval_without_changing_K(self):
        adjacency = np.ones((3, 3)) - np.eye(3)
        operator = worker.normalized_component(sp.csr_matrix(adjacency), controls=controls, np=np)
        signal = np.array([[1., 2., 3.], [3., 2., 1.]])
        result = worker.operator_control(signal, operator, 2, float(np.sum(signal * signal)), .9, controls=controls, np=np)
        self.assertEqual(result["fixed_K"], 2)
        self.assertEqual(result["exact_rank_K_status"], "not_identified")
        self.assertEqual((result["lower_complete_block_rank"], result["upper_complete_block_rank"]), (1, 3))
        self.assertIsNone(result["captured_fraction_at_fixed_K"])
        self.assertIsNone(result["delta_main_minus_dropout_at_fixed_K"])
        self.assertEqual(result["delta_main_minus_dropout_bounds"],
                         [.9 - result["captured_fraction_upper"], .9 - result["captured_fraction_lower"]])

    def test_negative_contribution_is_retained(self):
        adjacency = np.array([[0., 1., 0.], [1., 0., 1.], [0., 1., 0.]])
        operator = .8 * worker.normalized_component(sp.csr_matrix(adjacency), controls=controls, np=np)
        signal = np.ones((2, 3), dtype=np.float64)
        result = worker.operator_control(signal, operator, 1, 6., .1, controls=controls, np=np)
        self.assertEqual(result["exact_rank_K_status"], "identified")
        self.assertLess(result["delta_main_minus_dropout_at_fixed_K"], 0)

    def test_default_never_opens_real_inputs(self):
        output = io.StringIO()
        with patch.object(Path, "read_text", side_effect=AssertionError("unexpected actual read")), \
                patch.object(worker, "load_inputs", side_effect=AssertionError("unexpected real input")), \
                contextlib.redirect_stdout(output):
            code = worker.run(["--case", "pems_l0"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output.getvalue())["state"], "LAYER_DROPOUT_SAME_K_NOT_EXECUTED")


if __name__ == "__main__":
    unittest.main()
