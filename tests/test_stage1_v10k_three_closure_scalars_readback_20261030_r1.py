"""FIRST two new RAM-only binding/failure contracts; no remote or filesystem writes."""
import base64
import copy
import importlib.util
import json
import os
from pathlib import Path
import unittest
from unittest import mock

SOURCE = Path(__file__).resolve().parents[1] / 'scripts/revision/readback_stage1_v10k_three_closure_scalars_once_20261030_r1.py'
SPEC = importlib.util.spec_from_file_location('new_three_scalar_collector', SOURCE)
q = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(q)


def fixture():
    config = dict(cases=copy.deepcopy(q.control.worker.CASES), helpers={}, files={case:{} for case, _task in q.TASKS})
    nodes = list(q.control.NODES); items = [q.control.task(case, nodes) for case, _task in q.TASKS]
    prepared = dict(state='THREE_NEW_SCALAR_FOLLOWUPS_PREPARED_NOT_SUBMITTED', tasks=items, source_binding=config)
    receipts = [dict(item, state='NEW_SCALAR_FOLLOWUP_SUBMITTED_NOT_ACCEPTED', task_id=task, scientific_acceptance=False)
        for item, (_case, task) in zip(items, q.TASKS)]
    rows = {task:dict(id=task, signature=item['signature'], cmd=item['command'], cwd=q.control.ROOT, cpu_cores=1,
        ram_mb=1024, allowed_nodes=nodes, max_auto_retry=0, status='done', exit_code=0, node='node003',
        exit_status_path='/fixed/exit', exit_status_token='fixed-token', log_path='/fixed/log')
        for item, (_case, task) in zip(items, q.TASKS)}
    return config, prepared, receipts, rows


class NewThreeScalarReadbackContracts(unittest.TestCase):
    def test_fixed_binding_and_nonterminal_never_opens_session_or_consumes(self):
        config, prepared, receipts, rows = fixture()
        self.assertEqual(len(q.bind_tasks(prepared, receipts, rows, config)), 3)
        bad = copy.deepcopy(receipts); bad[0]['task_id'] = 't99999'
        with self.assertRaises(RuntimeError): q.bind_tasks(prepared, bad, rows, config)
        rows['t23152'].update(status='running', exit_code=None)
        self.assertIsNone(q.bind_tasks(prepared, receipts, rows, config))
        with mock.patch.object(q, 'execute', return_value=dict(state=q.WAIT, remote_requests=0)), \
                mock.patch.object(q, 'save') as save, mock.patch('builtins.print'):
            self.assertEqual(q.main(['--execute']), 0); save.assert_not_called()

    def test_false_comparison_is_retained_without_acceptance_and_failure_cleans_environment(self):
        config, prepared, _receipts, rows = fixture(); row = rows['t23151']; item = prepared['tasks'][0]
        wanted = q.expected_complete(config, 'seq14_midpoint', row)
        value = dict(wanted, comparison_passed=False, comparison=dict(comparison_passed=False))
        body = json.dumps(value).encode()
        observed = dict(state='CLOSURE_SCALAR_SMALL_COMPLETE_CAPTURED_ONLY', task_id=row['id'], node=row['node'], uid=1004,
            gid=1008, original_exit='0\t1\tfixed-token\n', original_exit_code=0, original_exit_token_matches=True,
            array_bodies_read=False, remote_path=item['output']+'/complete.json', bytes=len(body), data_base64=base64.b64encode(body).decode())
        copied, result = q.decode_complete(observed, row, item, wanted)
        self.assertEqual(copied, body); self.assertFalse(result['comparison_passed']); self.assertFalse(result['scientific_acceptance'])
        with self.assertRaises(RuntimeError): q.decode_complete(dict(observed, original_exit='0\t1\twrong\n'), row, item, wanted)
        with mock.patch.dict(os.environ, {name:'synthetic' for name in q.control.access.PASSWORD_ENVIRONMENTS}), \
                mock.patch.object(q, 'execute', side_effect=RuntimeError('selected request failed')), \
                mock.patch.object(q, 'save'), mock.patch('builtins.print'):
            self.assertEqual(q.main(['--execute']), 2)
            self.assertTrue(all(name not in os.environ for name in q.control.access.PASSWORD_ENVIRONMENTS))


if __name__ == '__main__':
    unittest.main()
