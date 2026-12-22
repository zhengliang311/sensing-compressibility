"""First synthetic cases for the new paired-controls core only."""
import unittest

import numpy as np

import stage1b_fixed_basis_paired_controls_20261018 as controls


class PairedControlsCases(unittest.TestCase):
    def test_saved_zero_values_not_a_new_near_zero_cutoff(self):
        basis = np.eye(3, dtype=np.float64)
        values = np.array([0.0, 1.0e-12, 1.0], dtype=np.float64)
        zeros = controls.original_zero_block(values, basis, 2, [1, 2, 3])
        np.testing.assert_array_equal(zeros, basis[:, :1])

    def test_physical_rank_inside_degenerate_block_is_bounded(self):
        signal = np.eye(3, dtype=np.float64)
        weights = np.ones((3, 3), dtype=np.float64) - np.eye(3)
        report = controls.physical_control(signal, weights, 2, 3.0, .4)
        self.assertEqual(report["exact_rank_K_status"], "not_identified")
        self.assertEqual((report["lower_complete_block_rank"], report["upper_complete_block_rank"]), (1, 3))
        self.assertIsNone(report["captured_fraction_at_fixed_K"])
        np.testing.assert_allclose(report["delta_physical_bounds"], [-.6, .4 - 1.0 / 3.0], atol=1.0e-12)

    def test_random_q_zero_does_not_force_the_constant_direction(self):
        basis = controls.matched_random_basis(np.empty((5, 0)), 2, 0, 0, 0)
        constant = np.ones(5) / np.sqrt(5.0)
        self.assertLess(float(np.linalg.norm(basis.T @ constant)), .999999)
        np.testing.assert_allclose(basis.T @ basis, np.eye(2), atol=1.0e-12)

    def test_random_keeps_actual_nonconstant_zero_block_and_exact_99_indices(self):
        zero = np.eye(5, dtype=np.float64)[:, :1]
        first = controls.matched_random_basis(zero, 2, 1, 2, 0)
        repeat = controls.matched_random_basis(zero, 2, 1, 2, 0)
        np.testing.assert_array_equal(first[:, :1], zero)
        np.testing.assert_array_equal(first, repeat)
        signal = np.arange(15, dtype=np.float64).reshape(3, 5)
        report = controls.random_controls(signal, zero, 2, float(np.square(signal).sum()), .5, 1, 2)
        self.assertEqual(report["replicate_indices"], list(range(99)))
        self.assertEqual([record["replicate"] for record in report["replicates"]], list(range(99)))
        self.assertEqual(report["descriptive_rank"]["comparison_items"], 100)
        self.assertFalse(report["descriptive_rank"]["formal_p_value"])

    def test_q_equals_K_has_no_fabricated_replicates(self):
        zero = np.eye(3, dtype=np.float64)[:, :1]
        report = controls.random_controls(np.eye(3), zero, 1, 3.0, .5, 0, 0)
        self.assertTrue(report["degenerate_fixed_subspace"])
        self.assertEqual(report["replicate_count"], 0)
        self.assertEqual(report["replicate_indices"], [])
        self.assertAlmostEqual(report["fixed_subspace_fraction"], 1.0 / 3.0)

    def test_main_fraction_is_referenced_and_denominator_must_match(self):
        held, center = np.eye(3, dtype=np.float64), np.zeros(3)
        weights = np.ones((3, 3), dtype=np.float64) - np.eye(3)
        arguments = (held, center, weights, np.array([.1, .2, .3]), np.eye(3), [1, 2, 3])
        report = controls.paired_controls(*arguments, rank=1, accepted_main_fraction=.123,
            accepted_denominator=3.0, family=0, fold=0)
        self.assertEqual(report["accepted_main_fraction"], .123)
        self.assertFalse(report["main_method_rescored"])
        with self.assertRaisesRegex(ValueError, "denominator"):
            controls.paired_controls(*arguments, rank=1, accepted_main_fraction=.123,
                accepted_denominator=2.0, family=0, fold=0)

    def test_controls_use_the_exact_retained_denominator(self):
        denominator = 3.0 + 1.0e-9
        report = controls.paired_controls(np.eye(3), np.zeros(3), np.ones((3, 3)) - np.eye(3),
            np.array([.1, .2, .3]), np.eye(3), [1, 2, 3], rank=1,
            accepted_main_fraction=.123, accepted_denominator=denominator, family=0, fold=0)
        self.assertEqual(report["control_full_held_denominator"], denominator)
        self.assertEqual(report["control_computed_full_held_energy"], 3.0)
        self.assertAlmostEqual(report["physical"]["captured_fraction_at_fixed_K"], 1.0 / denominator)


class DispatchScopeCases(unittest.TestCase):
    def test_eight_fixed_commands_use_posix_paths_and_original_resources(self):
        import prepare_submit_stage1b_fixed_basis_paired_controls_once_20261018 as dispatch
        self.assertEqual(len(dispatch.FOLDS), 8)
        self.assertEqual(len(set(dispatch.FOLDS)), 8)
        for family, view in dispatch.FOLDS:
            task = dispatch.prepare_task(family, view, ["node001", "node006"])
            self.assertNotIn("\\", task["command"])
            self.assertNotIn("\\", task["output"])
            self.assertTrue(task["output"].startswith("/home/"))
            self.assertEqual(task["cpu_cores"], 1)
            self.assertEqual(task["ram_mib"], 4096)
            self.assertEqual(task["max_auto_retry"], 0)
            self.assertFalse(task["result_sync"])
            self.assertEqual(task["allowed_nodes"], ["node001", "node006"])
        for paths in dispatch.input_paths().values():
            self.assertEqual(len(paths), 10)
            self.assertTrue(all(path.startswith("/home/") and "\\" not in path for path in paths))

    def test_two_new_sources_fit_the_fixed_install_request(self):
        import json
        import prepare_submit_stage1b_fixed_basis_paired_controls_once_20261018 as dispatch
        wire, inventory = dispatch.source_batch()
        self.assertLessEqual(len(wire), 65536)
        self.assertEqual(tuple(member["path"] for member in inventory), dispatch.MEMBERS)
        self.assertEqual([member["bytes"] for member in json.loads(wire)],
                         [member["bytes"] for member in inventory])


class MergeCases(unittest.TestCase):
    @staticmethod
    def fixture():
        expected, records = {}, []
        for index in range(8):
            family, view = "synthetic", "fold" + str(index)
            key = family + "/" + view
            target = dict(task_id="t" + str(9000 + index), nodes=3, rank=1, rows=3,
                          graph_task="graph" + str(index), primary_task="primary" + str(index))
            expected[key] = target
            records.append(dict(family=family, view=view, scheduler_task_id=target["task_id"],
                physical_nodes=3, fixed_K=1, held_rows=3, original_graph_task=target["graph_task"],
                original_primary_task=target["primary_task"], state="PAIRED_TRAINING_INTERNAL_CONTROLS_PUBLISHED_ONLY",
                accepted_main_fraction=.6,
                physical=dict(exact_rank_K_status="identified", lower_complete_block_rank=1,
                    upper_complete_block_rank=1, captured_fraction_lower=.3, captured_fraction_upper=.3,
                    captured_fraction_at_fixed_K=.3, delta_physical_at_fixed_K=.3, delta_physical_bounds=[.3, .3]),
                random=dict(degenerate_fixed_subspace=False, zero_block_dimension=0, replicate_count=99,
                    replicate_indices=list(range(99)), replicates=[dict(replicate=r, fraction=.2) for r in range(99)],
                    delta_random=.4)))
        return expected, records

    def test_eight_scalar_folds_merge_without_cross_fold_pooling(self):
        expected, records = self.fixture()
        result = controls.merge_eight_folds(records, expected)
        self.assertEqual(result["fold_count"], 8)
        self.assertFalse(result["folds_pooled_as_independent_networks"])
        self.assertEqual([row["key"] for row in result["folds"]], list(expected))

    def test_partial_random_and_duplicate_fold_are_not_merged(self):
        expected, records = self.fixture()
        records[0]["random"]["replicates"].pop()
        with self.assertRaisesRegex(ValueError, "0..98"):
            controls.merge_eight_folds(records, expected)
        expected, records = self.fixture()
        records[-1] = records[0]
        with self.assertRaisesRegex(ValueError, "coverage"):
            controls.merge_eight_folds(records, expected)


if __name__ == "__main__":
    unittest.main()
