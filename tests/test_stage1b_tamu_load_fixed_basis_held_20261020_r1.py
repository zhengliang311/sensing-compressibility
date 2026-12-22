"""First synthetic contracts for the new TAMU MW thin scoring adapter only."""
import ast
import copy
import sys
from pathlib import Path
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/revision'))
import stage1b_tamu_load_fixed_basis_held_20261020_r1 as worker
import stage1b_epa_fixed_basis_held_operational_20261017 as scoring


class NewTamuHeldAdapter(unittest.TestCase):
    def test_boundary_center_is_not_subtracted_twice_or_held_reestimated(self):
        raw = np.array([[12., 7., 8.], [16., 9., 13.]], dtype=np.float64)
        boundary_center = np.array([10., 5., 4.], dtype=np.float64)
        analysis_center = np.array([1., -1., 2.], dtype=np.float64)
        held = raw - boundary_center
        basis = np.eye(3, dtype=np.float64)
        result = worker.score_inputs(held, basis, analysis_center, np.ones(held.shape, dtype=bool), scoring, rank=1)
        expected_signal = raw - boundary_center - analysis_center
        expected_denominator = float(np.square(expected_signal).sum())
        expected_fraction = float(np.square(expected_signal[:, :1]).sum() / expected_denominator)
        self.assertEqual(result['held_operational_input_energy'], expected_denominator)
        self.assertEqual(result['captured_fraction_at_fixed_K'], expected_fraction)
        wrongly_recentered = expected_signal - expected_signal.mean(axis=0)
        self.assertNotEqual(expected_denominator, float(np.square(wrongly_recentered).sum()))
        self.assertFalse(result['boundary_training_center_subtracted_again'])
        self.assertFalse(result['held_mean_reestimated'])

    def test_new_output_labels_are_MW_full_denominator_and_coverage_only(self):
        held = np.array([[2., 3., 4.], [5., 6., 7.]], dtype=np.float64)
        mask = np.array([[True, False, True], [False, True, True]])
        result = worker.score_inputs(held, np.eye(3), np.zeros(3), mask, scoring, rank=2)
        self.assertEqual(result['schema'], worker.SCHEMA)
        self.assertEqual(result['source_unit'], 'MW')
        self.assertEqual(result['model_input_unit'], 'MW')
        self.assertIn('center_mw', result['centering'])
        self.assertEqual(result['held_operational_input_energy'], float(np.square(held).sum()))
        self.assertEqual(result['observed_coverage']['count'], 4)
        self.assertFalse(result['basis_refit'])
        self.assertFalse(result['K_reselected'])
        self.assertFalse(result['complete_stage1b_mechanism'])
        self.assertFalse(result['detector_quantity_or_service_performance'])

    def test_only_the_real_two_view_publications_bind_and_remote_paths_are_posix(self):
        for view, fold in worker.FOLDS.items():
            source, graph_path, output = worker.paths_for(view)
            boundary = dict(schema='stage1b_tamu_load_calendar_boundary_20261018_r1',
                scale_id='tamu_load_N1125', source_unit='MW', validation_or_future_numeric_cells_parsed=False,
                summary=dict(name=view, source_unit='MW', model_signal=worker.MODEL_SIGNAL,
                    train_rows=fold['fitting_rows'], retained_buses=1125, held_rows=1464,
                    held_role='training_internal_roll_forward_only', standard_deviation_scaling=False,
                    log1p_applied=False,
                    held_fill='last_filled_training_MW_then_current_or_earlier_held_complete_observations_only'))
            graph = dict(schema='stage1b_tamu_load_training_graph_20261018_r1',
                state='TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY', view=view,
                scheduler_task_id=fold['graph_task'], scale_id='tamu_load_N1125', source_unit='MW',
                source_view=str(source), source_model=str(source / 'train_model_input_centered_mw.npy'),
                held_block_read=False, validation_or_future_read=False,
                summary=dict(physical_node_count=1125, fitting_rows=fold['fitting_rows'], K_op=fold['rank'],
                    complete_spectrum=True, resolved=True, certified_eigenspace_block_ends=[fold['rank'], 1125]))
            self.assertEqual(worker.validate_publications(view, boundary, graph), (source, graph_path))
            self.assertTrue(str(output).startswith('/home/'))
            self.assertNotIn('\\', str(output))
            wrong = copy.deepcopy(graph)
            wrong['summary']['K_op'] += 1
            with self.assertRaises(RuntimeError):
                worker.validate_publications(view, boundary, wrong)
            wrong = copy.deepcopy(graph)
            wrong['scheduler_task_id'] = 't10578'
            with self.assertRaises(RuntimeError):
                worker.validate_publications(view, boundary, wrong)
        with self.assertRaises(ValueError):
            worker.paths_for('full_training')
        ast.parse(Path(worker.__file__).read_text(), feature_version=(3, 10))


if __name__ == '__main__':
    unittest.main()
