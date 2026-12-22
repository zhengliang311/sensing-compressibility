"""Only the newly confirmed reference's local non-consuming queue gate."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import observe_stage1_t7280_reference_initial_once_20261017 as observer


class NewReferenceInitialGate(unittest.TestCase):
    def test_new_two_node_receipt_queue_gate_without_session_or_consumption(self):
        receipt = json.loads(observer.RECEIPT_PATH.read_text())
        task = dict(id='t7280', signature=observer.SIGNATURE, status='queued', node=None)
        queue = dict(tasks=[task])
        with patch.object(observer, 'RECEIPT_PATH', SimpleNamespace(read_text=lambda: json.dumps(receipt))), \
             patch.object(observer, 'QUEUE_PATH', SimpleNamespace(read_text=lambda: json.dumps(queue))), \
             patch.object(observer, 'save') as save, \
             patch.object(observer.connection, 'KeyObservationSession') as session:
            result, code = observer.run_once()
        self.assertEqual(code, 0)
        self.assertEqual(result['state'], 'LOCAL_REFERENCE_NOT_RUNNING_NO_SESSION_OR_CONSUMPTION')
        save.assert_not_called()
        session.assert_not_called()
        task.update(status='running', node='node003')
        self.assertEqual(observer.running_task(queue, receipt)[0]['node'], 'node003')
        task['node'] = 'node006'
        with self.assertRaisesRegex(RuntimeError, 'prepared pool'):
            observer.running_task(queue, receipt)
        compile(observer.REMOTE_SOURCE, 'NEW_T7280_REFERENCE_INITIAL_REMOTE_SOURCE', 'exec')


if __name__ == '__main__':
    unittest.main()
