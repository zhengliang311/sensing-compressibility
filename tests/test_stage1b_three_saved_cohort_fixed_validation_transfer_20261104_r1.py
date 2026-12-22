"""FIRST3 only for new fixed validation bindings, >K availability and calendars."""
import base64
import importlib.util
import json
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import stage1b_three_saved_cohort_fixed_validation_transfer_20261104_r1 as worker
import stage1b_epa_fixed_basis_held_operational_20261017 as scoring
import stage1b_four_saved_sampling_stability_20261103_r1 as grid


class FirstValidationTransferContracts(unittest.TestCase):
    def test_first_three_actual_input_bindings_POSIX_and_no_new_guidance_science(self):
        self.assertEqual([(item['N'], item['K'], item['input_task']) for item in worker.CASES.values()],
            [(146, 103, 't28704'), (743, 123, 't28705'), (1125, 951, 't28706')])
        self.assertEqual(worker.CASES['tamu_load_l0']['guidance_case'], 'tamu_load')
        config = ROOT / 'configs' / (worker.NAME + '.json')
        self.assertEqual(json.loads(config.read_text()), worker.binding_definition())
        for case, item in worker.CASES.items():
            record = dict(schema=item['input_name'], scheduler_task_id=item['input_task'], case=case, state=item['input_state'],
                future_numeric_values_read=False, scientific_acceptance=False,
                artifacts={item['model']: dict(shape=[item['rows'], item['N']], dtype='float64'),
                    'validation_observed.npy': dict(shape=[item['rows'], item['N']], dtype='bool'),
                    'validation_timestamps_us.npy': dict(shape=[item['rows']], dtype='int64'),
                    'node_ids.npy': dict(shape=[item['N']], dtype=item['axis_dtype'])})
            if case == 'eea_l0':
                record.update(physical_stations=item['N'], validation_rows=item['rows'], observed_count=item['observed_count'],
                    station_or_stream_membership_reselected=False, fitted_center_scale_or_carry_refitted=False,
                    raw_mask_is_scoring_truth=True, filled_values_are_truth=False)
            else:
                record.update(target=worker.specification(case), raw_observed_count=item['observed_count'],
                    cohort_eligibility_center_graph_basis_ranking_refitted=False, observation_mask_is_raw_truth=True,
                    filled_values_are_observed_truth=False)
            worker.validate_input_record(case, record)
            with self.assertRaises(RuntimeError): worker.validate_input_record(case, {**record, 'scheduler_task_id': 't1'})
            inputs = worker.source_inputs(case)
            self.assertEqual(len(inputs), 21 if case == 'eea_l0' else 20)
            self.assertTrue(all(row['path'].startswith('/home/') and '\\' not in row['path'] for row in inputs.values()))
            self.assertNotIn('training_model', inputs)
        members = [(ROOT / 'scripts/revision' / (worker.NAME + '.py')), config]
        wire = json.dumps([dict(name=p.name, bytes=p.stat().st_size, body_b64=base64.b64encode(p.read_bytes()).decode()) for p in members])
        self.assertLessEqual(len(wire.encode('ascii')), 65536)

    def test_first_raw_prefix_counts_above_K_do_not_become_rank_or_noise_gain(self):
        mask = np.array([[1, 1, 0, 0, 0], [1, 0, 1, 0, 1], [0, 0, 1, 1, 0], [0, 0, 0, 0, 0]], dtype=bool)
        budgets, ranking = [1, 2, 3, 4], np.arange(5, dtype=np.int64)
        result = worker.availability_summary(mask, ranking, 2, budgets, np=np)
        points = {row['sensor_budget']: row for row in result['by_prefix']}
        self.assertEqual(points[1]['count_below_K_necessary_condition_failed_intervals'], 4)
        self.assertEqual(points[2]['accepted_exact_K_prefix_fully_available_witness_intervals'], 1)
        self.assertEqual(points[3]['count_pass_but_pattern_rank_unmeasured_intervals'], 2)
        self.assertEqual(points[4]['count_pass_but_pattern_rank_unmeasured_intervals'], 3)
        self.assertEqual(points[3]['accepted_exact_K_prefix_fully_available_witness_intervals'], 0)
        self.assertFalse(result['static_SVD_or_time_pattern_rank_noise_gain_evaluated'])
        compact = worker.availability_summary(np.ones_like(mask), ranking, 2, budgets, np=np)
        self.assertEqual(compact['mode'], 'all_raw_nodes_observed_compact')
        self.assertEqual(compact['other_count_pass_pattern_rank_unmeasured_budgets'], [3, 4])
        self.assertEqual(compact['original_K_prefix_witness_intervals'], 4)
        for n, k in ((146, 103), (743, 123), (1125, 951)):
            selected, requests = worker.original_requests(grid, n, k)
            original_selected, original = grid.original_grid(n, k, n)
            self.assertEqual(selected, original_selected); self.assertEqual(len(requests), 16)
            self.assertEqual([row['rounded_budget'] for row in requests], [row['rounded_budget'] for row in original])
            self.assertEqual(sum(row['unavailable_reason'] == 'above_physical_ranking_capacity' for row in requests),
                sum(row['unavailable_reason'] == 'above_deployable_capacity' for row in original))
            self.assertTrue(all(row['rounded_budget'] <= n for row in requests if row['status'] == 'physically_representable_prefix'))

    def test_first_distinct_real_validation_calendars_and_full_signal_projection_denominator(self):
        for case, item in worker.CASES.items():
            ticks = np.arange(np.datetime64(item['start'], 'us'), np.datetime64(item['stop'], 'us'),
                np.timedelta64(item['step_minutes'], 'm')).astype(np.int64)
            worker.validate_time_axis(case, ticks, np=np)
            with self.assertRaises(RuntimeError): worker.validate_time_axis(case, ticks + 1, np=np)
        value = np.array([[11., 0., 5.], [9., 0., 0.]])
        energy = scoring.score_fixed_subspace(value, np.eye(3)[:, :2], np.array([10., 0., 0.]), np.ones((2, 3), dtype=bool), rank=2)
        self.assertEqual(energy['held_operational_input_energy'], 27.)
        self.assertEqual(energy['captured_operational_input_energy'], 2.)
        self.assertEqual(energy['captured_fraction_at_fixed_K'], 2 / 27)
        self.assertFalse(energy['held_mean_reestimated'])


if __name__ == '__main__': unittest.main()
