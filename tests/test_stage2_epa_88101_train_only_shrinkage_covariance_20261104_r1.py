"""FIRST3 new EPA fit/physical-axis/publisher contracts on synthetic memory only."""
import ast
import base64
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import stage2_epa_88101_train_only_shrinkage_covariance_20261104_r1 as worker


def axis_fixture(case):
    target = worker.specification(case); n = target['N']
    ids = np.asarray(['%02d-001-0001' % i for i in range(n)], dtype='U11')
    columns = np.arange(100, 100 + n, dtype=np.int64)
    ticks = np.arange(np.datetime64('2018-01-01T00', 'us').astype(np.int64),
        np.datetime64('2022-01-01T00', 'us').astype(np.int64), 3600000000, dtype=np.int64)
    selected = [dict(site=str(site), source_column=int(column),
        stream_key=[*str(site).split('-'), '88101', '1', 'Micrograms/cubic meter (LC)']) for site, column in zip(ids, columns)]
    selection = dict(scale=target['scale'], view='full_training', fitting_rows=35064, held_stop_rows=None, selection=dict(selected=selected))
    return selection, ids, columns, ticks, np.zeros(n), np.ones(n)


class FirstEPAShrinkageFit(unittest.TestCase):
    def test_first_original_legal_workorder_and_new_direct_training_math_are_exact(self):
        # Reuse the original legal fixture builders, not any old test or real file input.
        from tests import test_stage2_train_only_sample_lmmse_validation as original_fixture
        from scripts.revision import stage2_train_only_sample_lmmse_validation as original
        order = original_fixture.build()
        accepted_math = original.fit_train_only_shrinkage_covariance(order, **original_fixture.trust_kwargs(order))
        new = worker.fit_training_covariance(order.training_model_input_z, np=np)
        for key in ('mean_z', 'covariance'):
            np.testing.assert_array_equal(new[key], getattr(accepted_math, key))
            self.assertFalse(new[key].flags.writeable)
        for key in worker.SCALARS: self.assertEqual(new[key], getattr(accepted_math, key))
        self.assertEqual(worker.POLICY, original.SHRINKAGE_POLICY)
        self.assertEqual(worker.RCOND_MIN, original.COVARIANCE_RCOND_LOWER_BOUND_MIN)
        with self.assertRaisesRegex(RuntimeError, 'spherical variance'):
            worker.fit_training_covariance(np.ones((4, 3), dtype=np.float64), np=np)

    def test_first_U11_physical_ID_and_int64_source_position_are_bound_without_conversion(self):
        case = 'L1__full_training'; fixture = axis_fixture(case)
        worker.validate_axes(case, *fixture, np=np)
        selection, ids, columns, ticks, center, scale = fixture
        for altered in ((selection, columns, columns, ticks, center, scale),
                        (selection, ids[::-1], columns, ticks, center, scale),
                        (selection, ids, np.arange(len(ids), dtype=np.int64), ticks, center, scale)):
            with self.assertRaises(RuntimeError): worker.validate_axes(case, *altered, np=np)
        altered = copy.deepcopy(selection); altered['selection']['selected'][0]['stream_key'][3] = '88502'
        with self.assertRaisesRegex(RuntimeError, 'primary stream'):
            worker.validate_axes(case, altered, ids, columns, ticks, center, scale, np=np)
        self.assertEqual(str(ids.dtype), '<U11'); self.assertNotEqual(ids.tolist(), columns.tolist())
        inputs = worker.source_inputs(case)
        self.assertNotIn('ranking', inputs); self.assertNotIn('validation_z', inputs); self.assertNotIn('graph_basis', inputs)

    def test_first_small_source_pair_and_exclusive_server_only_fit_publication(self):
        binding = worker.binding_definition()
        config = json.loads((ROOT / 'configs' / (worker.NAME + '.json')).read_text())
        self.assertEqual(config, binding)
        source = (ROOT / 'scripts/revision' / (worker.NAME + '.py')).read_bytes()
        body = json.dumps(config).encode()
        wire = json.dumps([dict(name=name, bytes=len(value), body_b64=base64.b64encode(value).decode())
            for name, value in ((worker.NAME + '.py', source), (worker.NAME + '.json', body))]).encode('ascii')
        self.assertLessEqual(len(wire), 65536); ast.parse(source, feature_version=(3, 10))
        for case in worker.CASES:
            inputs = worker.source_inputs(case); self.assertEqual(len(inputs), 9)
            self.assertTrue(all(row['path'].startswith('/home/') and '\x5c' not in row['path'] and row['max_bytes'] > 0 for row in inputs.values()))
        case = 'L1__full_training'; n = worker.CASES[case]['N']; ids = axis_fixture(case)[1]
        fit = dict(mean_z=np.zeros(n), covariance=np.eye(n), shrinkage_alpha=1., spherical_variance=1.,
            dimensionless_delta=0., dimensionless_beta=1., covariance_rcond_lower_bound=1.)
        with patch.object(worker, 'read_inputs', return_value=(None, ids, dict(train_rows=35064))), \
                patch.object(worker, 'fit_training_covariance', return_value=fit), patch.object(worker.Path, 'mkdir'), \
                patch.object(worker.Path, 'open') as opened, patch.object(np, 'save') as saved, patch.object(worker, 'write_json') as completed:
            report = worker.publish(case, np=np, task='t90020', node='node003', resources={})
            self.assertEqual(opened.call_count, 4); self.assertTrue(all(call.args == ('xb',) for call in opened.call_args_list))
            self.assertEqual(saved.call_count, 4); completed.assert_called_once()
            np.testing.assert_array_equal(saved.call_args_list[2].args[1], ids)
            np.testing.assert_array_equal(saved.call_args_list[3].args[1], np.arange(n, dtype=np.int64))
            self.assertEqual(report['scheduler_task_id'], 't90020'); self.assertEqual(report['case'], case)
            self.assertFalse(report['legacy_PeMS_fitted_state_claimed']); self.assertFalse(report['scientific_acceptance'])
            self.assertFalse(report['validation_or_future_read']); self.assertFalse(report['prediction_service_or_deployment_selection'])
            self.assertLessEqual(len(json.dumps(report).encode()), 32768)


if __name__ == '__main__': unittest.main()
