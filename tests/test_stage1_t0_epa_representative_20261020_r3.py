"""FIRST small contracts for the new T0 representative, not EPA science."""
import importlib.util
from pathlib import Path
import types
import unittest

import numpy as np

SOURCE = Path(__file__).resolve().parents[1] / "scripts/revision/stage1_t0_epa_representative_20261020_r3.py"
SPEC = importlib.util.spec_from_file_location("t0_epa_first_contracts", SOURCE)
worker = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(worker)
RULES = types.SimpleNamespace(PSD_TOLERANCE=1e-9, ORTHOGONALITY_TOLERANCE=1e-8,
    RESIDUAL_LIMIT=1e-7, EIGENSPACE_TOLERANCE=1e-8, ENERGY_TOLERANCE=1e-8)


class T0FirstContracts(unittest.TestCase):
    def test_normalized_J_compression_and_path_reflection_orbits(self):
        components = [np.diag([index / 10, 1 + index / 10]) for index in range(5)]
        representatives = worker.path_representatives(5)
        self.assertEqual(len(representatives), 60)
        covered = {p for order in representatives for p in (order, order[::-1])}
        self.assertEqual(len(covered), 120)
        order = representatives[11]
        operator = worker.supra(components, order, 1, np)
        J = worker.lift(5, 2, np)
        np.testing.assert_allclose(J.T @ J, np.eye(2), atol=1e-15)
        np.testing.assert_allclose(J.T @ operator @ J, sum(components) / 5, atol=1e-15)
        index = np.arange(10).reshape(5, 2)[::-1].ravel()
        np.testing.assert_allclose(worker.supra(components, order[::-1], 1, np), operator[np.ix_(index, index)])

    def test_rank_cut_returns_energy_interval_not_selected_basis(self):
        operator = np.diag([0., 0., 1., 2.])
        J = worker.lift(2, 2, np)
        result = worker.score(operator, J=J, node_basis=np.eye(2)[:, :1], covariance=np.diag([3., 1.]),
            node_fraction=.75, controls=RULES, np=np)
        primary = result["primary"]
        self.assertEqual(primary["status"], "not_identified")
        self.assertEqual((primary["lower_complete_block_rank"], primary["upper_complete_block_rank"]), (0, 2))
        self.assertIsNone(primary["at_fixed_rank"])
        self.assertFalse(primary["angle_endpoints_are_bounds"])
        self.assertEqual(primary["lower_endpoint"]["unmatched_rank"], 1)
        self.assertEqual(primary["lower_endpoint"]["supra_projector_operator_norm"], 1)
        self.assertEqual(primary["upper_endpoint"]["supra_projector_operator_norm"], 1)
        self.assertLessEqual(*primary["captured_training_energy_fraction_bounds"])

    def test_kernel_energy_and_equal_rank_projector_metrics(self):
        J = worker.lift(2, 2, np)
        first = J[:, :1]
        # Complete this orthonormal selected vector with arbitrary unused columns;
        # rank_metrics consumes only the first requested column.
        vectors = np.column_stack([first, J[:, 1:2]])
        result = worker.rank_metrics(vectors, 1, J, np.eye(2)[:, :1], np.diag([3., 1.]), 4., .75, np)
        self.assertAlmostEqual(result["captured_training_energy_fraction"], .75)
        self.assertAlmostEqual(result["supra_minus_node_energy_fraction"], 0.)
        self.assertLess(result["node_kernel_operator_difference"], 1e-14)
        self.assertLess(result["nonsynchronous_subspace_fraction"], 1e-14)
        self.assertEqual(result["unmatched_rank"], 0)

    def test_replication_topology_and_one_time_algebraic_scopes(self):
        components = [np.diag([index / 10, 1 + index / 10]) for index in range(5)]
        repeated = worker.supra(components, tuple(range(5)) * 2, 100., np)
        J = worker.lift(10, 2, np)
        np.testing.assert_allclose(J.T @ repeated @ J, sum(components) / 5, atol=1e-13)
        low = worker.algebraic_checks(components, 0, np)
        high = worker.algebraic_checks(components, 3, np)
        self.assertEqual(len(low["individual_logical_weight_split_node_operator_errors"]), 5)
        self.assertNotIn("individual_logical_weight_split_node_operator_errors", high)
        self.assertLess(high["simultaneous_cyclic_relabel_conjugacy_maximum_error"], 1e-13)
        self.assertEqual((low["additional_eigensolves"], high["additional_eigensolves"]), (0, 0))

    def test_frozen_config_and_dependency_list_are_actual_full_training(self):
        import json
        config = json.loads((SOURCE.parents[2] / "configs/stage1_t0_epa_representative_frozen_20261020_r3.json").read_text(encoding="utf-8"))
        worker.validate(config)
        paths = worker.input_paths(config)
        self.assertEqual(len([value for value in paths if "W_layer5__" in value]), 48)
        self.assertTrue(any(value.endswith("train_timestamps_us.npy") for value in paths))
        self.assertTrue(any(value.endswith("/stage1b_epa_california_calendar_boundary_20261017_r1/complete.json") for value in paths))
        self.assertFalse(any("held_training" in value or "future" in value for value in paths))


if __name__ == "__main__":
    unittest.main()
