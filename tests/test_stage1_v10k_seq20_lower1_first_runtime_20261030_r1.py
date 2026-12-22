"""FIRST new t23150 binding and no-request/failed-Result memory cases only."""
import ast
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

REVISION = Path(__file__).resolve().parents[1] / 'scripts/revision'
sys.path.insert(0, str(REVISION))
import observe_stage1_v10k_seq20_lower1_first_runtime_once_20261030_r1 as observation


def fixture():
    c = observation.dispatch.context(observation.ITEM['key'])
    receipt = observation.dispatch.load(c, 'receipt')
    task = dict(id='t23150', signature=c['signature'], cmd=receipt['command'], cwd=observation.dispatch.ROOT,
        cpu_cores=12, ram_mb=65536, allowed_nodes=['node002'], max_auto_retry=0, status='running', node='node002',
        exit_status_path='/tmp/new-test.status', exit_status_token='new-test-token', log_path='/tmp/new-test.log')
    return c, receipt, task


class NewSeq20InitialContracts(unittest.TestCase):
    def test_new_fixed_receipt_manifest_metadata_without_remote_or_worker_byte_audit(self):
        c, receipt, task = fixture()
        self.assertEqual(observation.candidate(receipt, task), 'STARTED_CANDIDATE')
        value = observation.expected_metadata(observation.dispatch.load(c, 'manifest'))
        self.assertEqual(value['scheduler_task_id'], 't23150')
        self.assertEqual(value['node'], 'node002')
        self.assertEqual(value['sequence'], 20)
        self.assertEqual(value['interval'], [1.00625, 1.009375])
        self.assertEqual(value['preceding_comparison_task'], 't19724')
        self.assertEqual(value['bisection']['split'], 1.009375)
        self.assertEqual(value['failed_parent']['task_id'], 't22203')
        self.assertEqual(observation.REMOTE_MANIFEST_BYTES, 5462)
        self.assertIs(observation.SOURCE, observation.pure.SOURCE)
        wrong = dict(task, node='node003')
        with self.assertRaises(RuntimeError):
            observation.candidate(receipt, wrong)
        ast.parse(Path(observation.__file__).read_bytes(), feature_version=(3, 10))

    def test_queued_is_unconsumed_and_failed_first_result_is_retained_before_parse(self):
        _c, _receipt, task = fixture()
        with patch.object(observation.dispatch.records, 'exact_queue_records', return_value={'t23150': dict(task, status='queued', node=None)}), \
                patch.object(observation.dispatch.access, 'KeyObservationSession') as session, patch.object(observation, 'save') as save:
            value = observation.observe()
            self.assertEqual(value['state'], 'T23150_NOT_STARTED_NO_SESSION')
            session.assert_not_called(); save.assert_not_called()
        reply = SimpleNamespace(returncode=2, stdout='incomplete new t23150 Result', stderr='')
        with patch.object(observation.dispatch.records, 'exact_queue_records', return_value={'t23150': task}), \
                patch.object(observation.dispatch.access, 'KeyObservationSession') as session, patch.object(observation, 'save') as save, \
                patch.object(observation.json, 'loads', wraps=json.loads) as loads:
            selected = session.return_value.__enter__.return_value
            selected.selected_gateway = 'GPU2'; selected.node.return_value = reply
            with self.assertRaisesRegex(RuntimeError, 'no later request/reconnect/replay'):
                observation.observe()
            selected.node.assert_called_once()
            self.assertEqual(save.call_args_list[-1].args[0], 'result')
            self.assertEqual(save.call_args_list[-1].args[1]['stdout'], reply.stdout)
            self.assertFalse(any(call.args and call.args[0] == reply.stdout for call in loads.call_args_list))


if __name__ == '__main__':
    unittest.main()
