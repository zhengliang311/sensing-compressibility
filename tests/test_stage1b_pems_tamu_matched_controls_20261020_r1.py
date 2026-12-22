"""First new small cases for the separate three-fold protocol; no real assets."""
import contextlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

from scripts.revision import stage1b_fixed_basis_paired_controls_20261018 as controls
from scripts.revision import stage1b_pems_tamu_matched_controls_20261020_r1 as worker


class NewThreeFoldTests(unittest.TestCase):
    def test_implementation_matches_the_frozen_case_and_seed_mapping(self):
        path = Path(__file__).resolve().parents[1] / 'configs/stage1b_pems_tamu_matched_controls_20261020_r1.json'
        protocol = json.loads(path.read_text(encoding='utf-8'))
        self.assertIs(protocol['frozen_before_new_tamu_held_scores'], True)
        self.assertEqual(protocol['random']['root_seed'], worker.ROOT_SEED)
        self.assertEqual([(item['family_index'], item['fold_index'], item['rank']) for item in worker.CASES.values()],
            [(item['family_index'], item['fold_index'], item['fixed_K']) for item in protocol['folds']])
        self.assertEqual(worker.CASES['pems_l0']['physical'], 'W_road.npz')
        self.assertEqual([worker.CASES[name]['nodes'] - worker.CASES[name]['rank']
            for name in ('tamu_janfeb', 'tamu_janapr')], [169, 171])

    def test_haar_tail_preserves_zero_block_and_projection_identity(self):
        zeros = np.eye(12, dtype=np.float64)[:, :2]
        tail = worker.random_matrix(zeros, 8, 4, 0, 17, 'projected_gaussian_Haar_tail', np, controls)
        self.assertEqual(tail.shape, (12, 4))
        np.testing.assert_allclose(zeros.T @ tail, 0, atol=1e-12)
        retained = np.linalg.qr(tail, mode='complete')[0][:, 4:]
        signal = np.random.default_rng(7).normal(size=(19, 12))
        denominator = np.sum(signal * signal)
        complement_score = (denominator - np.sum((signal @ tail)**2)) / denominator
        direct_score = np.sum((signal @ retained)**2) / denominator
        self.assertAlmostEqual(complement_score, direct_score, places=13)

    def test_direct_draw_has_the_new_exact_seed_mapping(self):
        zeros = np.eye(9, dtype=np.float64)[:, :1]
        actual = worker.random_matrix(zeros, 3, 3, 0, 7, 'direct_projected_gaussian_thin_qr', np, controls)
        rng = np.random.default_rng(np.random.SeedSequence([20261020, 3, 0, 7]))
        gaussian = rng.standard_normal((9, 2))
        expected_q = np.linalg.qr(gaussian - zeros @ (zeros.T @ gaussian), mode='reduced')[0]
        np.testing.assert_array_equal(actual, np.column_stack((zeros, expected_q)))

    def test_complete_99_controls_keep_the_primary_scalar_without_rescoring(self):
        held = np.random.default_rng(9).normal(size=(14, 8))
        center = np.arange(8, dtype=float) / 20
        denominator = float(np.sum((held - center)**2))
        primary = dict(held_operational_input_energy=denominator, captured_fraction_at_fixed_K=.12345)
        item = dict(family='tamu_load', family_index=4, fold_index=1, rank=6,
            algorithm='projected_gaussian_Haar_tail', physical='W_dist.npz')
        adjacency = np.diag(np.ones(7), 1) + np.diag(np.ones(7), -1)
        with patch.object(controls, 'physical_control', wraps=controls.physical_control) as physical:
            result = worker.score_controls(held, center, adjacency, np.arange(8, dtype=float),
                np.eye(8), list(range(1, 9)), item=item, primary=primary, np=np, controls=controls)
        physical.assert_called_once()
        self.assertEqual(result['accepted_main_fraction'], .12345)
        self.assertFalse(result['main_method_rescored'])
        self.assertEqual(result['random']['replicate_indices'], list(range(99)))
        self.assertEqual(len(result['random']['replicates']), 99)
        self.assertEqual(result['random']['zero_block_dimension'], 1)
        self.assertEqual(result['random']['tail_dimension'], 2)

    def test_q_equals_K_is_not_fabricated_as_99_independent_draws(self):
        signal = np.ones((4, 6), dtype=np.float64)
        item = dict(family='tamu_load', family_index=4, fold_index=0,
            algorithm='projected_gaussian_Haar_tail')
        with patch.object(worker, 'random_matrix', side_effect=AssertionError('no draw in degenerate case')):
            result = worker.random_controls(signal, np.eye(6)[:, :2], rank=2,
                denominator=24., primary_fraction=.5, item=item, np=np, controls=controls)
        self.assertTrue(result['degenerate_fixed_subspace'])
        self.assertEqual(result['replicate_count'], 0)
        self.assertEqual(result['replicate_indices'], [])

    def test_wrong_denominator_stops_before_new_control_science(self):
        item = dict(rank=2)
        primary = dict(held_operational_input_energy=100., captured_fraction_at_fixed_K=.5)
        with patch.object(controls, 'physical_control', side_effect=AssertionError('must stop before physical')):
            with self.assertRaisesRegex(ValueError, 'denominator'):
                worker.score_controls(np.ones((4, 6)), np.zeros(6), np.zeros((6, 6)),
                    np.arange(6, dtype=float), np.eye(6), [1, 2, 3, 4, 5, 6],
                    item=item, primary=primary, np=np, controls=controls)

    def test_pems_uses_observed_log1p_and_frozen_median_not_boundary_z(self):
        target = np.asarray([[3., np.nan], [np.nan, 8.]], dtype=np.float64)
        mask = np.isfinite(target)
        medians = np.asarray([.7, 1.2], dtype=np.float64)
        actual = worker.pems_held_log1p(target, mask, medians, np)
        np.testing.assert_array_equal(actual, [[np.log1p(3.), 1.2], [.7, np.log1p(8.)]])

    def test_default_plan_is_posix_no_input_read_and_primary_is_not_faked(self):
        with patch.object(worker, 'read_inputs', side_effect=AssertionError('plan must not read input')):
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(worker.run(['--case', 'tamu_janfeb']), 0)
        plan = json.loads(output.getvalue())
        self.assertNotIn('\\', plan['output'])
        self.assertIsNone(plan['primary_task'])
        self.assertEqual(worker.selected_primary_task('pems_l0', 't9762'), 't9762')
        with self.assertRaisesRegex(ValueError, 't9762'):
            worker.selected_primary_task('pems_l0', 't1')

    def test_new_physical_label_records_pems_W_road_without_changing_old_core(self):
        item = dict(rank=2, physical='W_road.npz')
        old_report = dict(normalization='D^-1/2(D-W_dist)D^-1/2_isolated_diagonal_zero',
            captured_fraction_at_fixed_K=.42)
        primary = dict(held_operational_input_energy=24., captured_fraction_at_fixed_K=.5)
        with patch.object(controls, 'physical_control', return_value=old_report.copy()), \
                patch.object(worker, 'random_controls', return_value={}):
            result = worker.score_controls(np.ones((4, 6)), np.zeros(6), np.zeros((6, 6)),
                np.arange(6, dtype=float), np.eye(6), list(range(1, 7)),
                item=item, primary=primary, np=np, controls=controls)
        self.assertEqual(result['physical']['normalization'], 'D^-1/2(D-W)D^-1/2_isolated_diagonal_zero')
        self.assertEqual(result['physical']['physical_adjacency_filename'], 'W_road.npz')
        self.assertEqual(result['physical']['captured_fraction_at_fixed_K'], .42)
        self.assertIn('W_dist', old_report['normalization'])


if __name__ == '__main__':
    unittest.main()
