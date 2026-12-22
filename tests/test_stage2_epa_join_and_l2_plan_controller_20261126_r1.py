"""New two-action wiring only; no real session, scheduler or scientific data."""
import base64
import importlib
import json
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
import unittest
from unittest.mock import patch

c = importlib.import_module('scripts.revision.prepare_submit_stage2_epa_join_and_l2_plan_once_20261126_r1')


def worker(name='fixture'):
    root = PurePosixPath('/original/project')
    return SimpleNamespace(NAME=name, ROOT=root, SNAPSHOT=root/'code_snapshots'/name,
        OUTPUT=root/'data'/name, PYTHON=PurePosixPath('/original/env/python'), NODES=('node002',),
        specification=lambda: dict(case='fixed_case', output=str(root/'data'/name),
            resources=dict(cpu_cores=1, ram_mib=4096, timeout_seconds=900),
            expected_complete=dict(schema=name, state='fixed_result', future_read=False)))


class NewControllerContracts(unittest.TestCase):
    def test_two_fixed_descriptors_retain_resource_and_worker_scope(self):
        for action, name in c.WORKERS.items():
            with self.subTest(action=action), patch.object(c, 'worker_for', return_value=worker(name)):
                d = c.descriptor(action, 'node002')
                self.assertEqual((d['cpu_cores'], d['ram_mb'], d['max_auto_retry'], d['allowed_nodes']),
                    (1, 4096, 0, ['node002']))
                self.assertIn(name+'.py --write', d['cmd'])
                self.assertIn('timeout 900s', d['cmd'])
                self.assertEqual(d['signature'], 'sensing-compressibility/'+name)
                with self.assertRaises(ValueError): c.descriptor(action, 'node007')

    def test_install_member_order_support_and_original_wire_bound(self):
        def body(path):
            return b'{}' if path.suffix == '.json' else b'def fixture():\n    return None\n'
        for action, size in (('l1_join', 3), ('l2_plan', 2)):
            name = c.WORKERS[action]
            with self.subTest(action=action), patch.object(c, 'worker_for', return_value=worker(name)), \
                    patch.object(Path, 'read_bytes', body):
                wire, inventory = c.members(action)
                members = json.loads(wire)
                self.assertEqual(len(members), size)
                self.assertEqual([r['name'] for r in members[:2]], [name+'.py', name+'.json'])
                if size == 3: self.assertEqual(members[2]['name'], name+'_stored.py')
                self.assertEqual(inventory, [dict(name=r['name'], bytes=len(base64.b64decode(r['body_b64']))) for r in members])
                self.assertLessEqual(len(wire), 65536)

    def test_new_collect_retains_original_failure_and_does_not_publish(self):
        w = worker(c.WORKERS['l2_plan'])
        with patch.object(c, 'worker_for', return_value=w): item = c.descriptor('l2_plan', 'node002')
        task = 't900001'
        receipt = dict(item, state=c.SUBMITTED, task_id=task, result_sync=False, scientific_acceptance=False)
        row = dict(item, id=task, status='failed', exit_code=1, exit_status_token='fixed-original-token',
            exit_status_path='/tmp/scheduleurm_exit_'+task+'_fixed', log_path='/tmp/sched_'+task+'.log')
        response = dict(task_id=task, node='node002', original_exit_code=1, original_exit_token_matches=True)
        events = []
        session = SimpleNamespace(selected_gateway='GPU2', node=lambda *a, **k: SimpleNamespace(
            returncode=0, stdout=json.dumps(response), stderr=''))
        class Context:
            def __enter__(self): return session
            def __exit__(self, *args): return False
        with patch.object(c, 'require_reviews', return_value=w), patch.object(c, 'worker_for', return_value=w), \
                patch.object(c, 'read', return_value=receipt), patch.object(c, 'save', side_effect=lambda a,l,v:events.append((l,v))), \
                patch.object(c.records, 'exact_queue_records', return_value={task:row}), \
                patch.object(c.access, 'KeyObservationSession', return_value=Context()), \
                patch.object(c.access.transport, 'python_command', return_value='fixed-readback-only'):
            with self.assertRaisesRegex(RuntimeError, 'original compute failure retained'):
                c.collect('l2_plan')
        self.assertEqual([label for label, _ in events], ['readback_intent', 'readback_result'])
        self.assertEqual(json.loads(events[1][1]['stdout']), response)


if __name__ == '__main__': unittest.main()
