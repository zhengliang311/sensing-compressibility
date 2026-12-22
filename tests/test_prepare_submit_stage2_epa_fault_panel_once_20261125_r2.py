"""New EPA panel transport contracts; synthetic fixtures only, no server access."""
from contextlib import contextmanager, redirect_stdout
import base64
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import prepare_submit_stage2_epa_fault_panel_once_20261125_r2 as c


@contextmanager
def fixture():
    path = ROOT / 'logs' / ('epa_panel_controller_contract_' + uuid.uuid4().hex)
    path.mkdir()
    yield path  # Small synthetic artifacts are retained, not real receipts.


class EPANewPanelContracts(unittest.TestCase):
    def reviews(self):
        return {
            c.WORKER_REVIEW: dict(independent='PASS', reviewed_worker=c.WORKER, reviewed_config=c.CONFIG),
            c.REVIEW: dict(independent='PASS', reviewed_controller=c.CONTROLLER),
            c.AUTHORITY: json.loads((ROOT / c.AUTHORITY).read_text(encoding='utf-8')),
            c.ACCEPTED_PILOT: dict(state='MAIN_AND_INDEPENDENT_ACCEPTED_FIXED_PLACEMENT_FAULT_PILOT_ONLY',
                task_id='t38209', case='L1__full_training', original_budget=63,
                main='PASS_ORIGINAL_FIXED_PLACEMENT_FAULT_PILOT_ONLY',
                independent='PASS_ORIGINAL_FIXED_PLACEMENT_FAULT_PILOT_ONLY', original_exit_code=0),
            c.CONFIG: c.worker.definition(),
        }

    def session(self, reply):
        session = Mock(selected_gateway='GPU2')
        session.__enter__ = Mock(return_value=session)
        session.__exit__ = Mock(return_value=False)
        session.node.return_value = reply
        return Mock(return_value=session), session

    def test_new_actions_keep_old_pilot_retired_and_install_pair_with_original_protocol(self):
        c.require_reviews(self.reviews().__getitem__)
        pilot = c.descriptor('l2_pilot', 'node006')
        plan = c.descriptor('l1_plan', 'node002')
        self.assertEqual((pilot['case'], plan['case']), ('L2__full_training', 'L1__full_training'))
        self.assertIn('--action l2_pilot --write', pilot['cmd'])
        self.assertIn('--action l1_plan --write', plan['cmd'])
        self.assertIn('timeout 14400s', pilot['cmd'])
        self.assertNotEqual(pilot['signature'], plan['signature'])
        for held in ('l1_pilot', 'l1_block', 'l2_block'):
            with self.assertRaises(ValueError):
                c.descriptor(held, 'node006')
        self.assertIn('binding!=worker.definition()', c.NODE)
        self.assertIn('loaded=worker.modules(production=True)', c.NODE)
        self.assertIn('source_bindings!=worker.source_bindings_expected()', c.NODE)
        compile(c.NODE, 'new-epa-node-protocol', 'exec')
        wire, inventory = c.members()
        self.assertEqual([r['name'] for r in inventory], [Path(c.WORKER).name, Path(c.CONFIG).name])
        self.assertLessEqual(len(wire), 65536)
        with fixture() as tmp:
            snapshot, output = tmp / 'snapshot', tmp / 'output'
            argv = ['install', str(snapshot), json.dumps([r['name'] for r in inventory]), str(output)]
            stream = io.StringIO()
            with patch.object(sys, 'argv', argv), patch.object(sys, 'stdin', SimpleNamespace(buffer=io.BytesIO(wire))), \
                    patch.object(socket, 'gethostname', return_value='zndx'), \
                    patch.object(os, 'getuid', return_value=1004, create=True), \
                    patch.object(os, 'getgid', return_value=1008, create=True), redirect_stdout(stream):
                exec(c.protocol.INSTALL, {})
            self.assertEqual(json.loads(stream.getvalue()), c.prepared(inventory))
            for original in (c.WORKER, c.CONFIG):
                self.assertEqual((snapshot / Path(original).name).read_bytes(), (ROOT / original).read_bytes())
            self.assertFalse(output.exists())

    def test_new_task_sole_submit_resource_audit_and_failed_request_stop_before_cli(self):
        review = c.require_reviews
        for action in c.ACTIONS:
            with self.subTest(action=action), fixture() as tmp:
                task = 't999101'
                item = c.descriptor(action, 'node006')
                inputs = c.required_inputs(action)
                peers = [dict(id='t900101', status='queued', node=None, allowed_nodes=['node005', 'node006'],
                    cpu_cores=192, ram_mb=180000), dict(id='t900102', status='running', node='node006',
                    cpu_cores=16, ram_mb=16384)]
                audit = c.queue_audit(item, peers)
                self.assertEqual(audit['target_node_bound_task_ids'], ['t900102'])
                self.assertEqual(audit['unassigned_eligible_task_ids'], ['t900101'])
                self.assertFalse(audit['capacity_reserved'])
                self.assertNotIn('pending_reserved_ram_mib', audit)
                facts = dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node='node006', case=item['case'],
                    uid=1004, gid=1008, runtime=dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1'),
                    source_bindings=c.worker.source_bindings_expected(),
                    inputs=[dict(role=k, path=v['path'], ready=True) for k, v in inputs.items()],
                    resource_ready=True, arrays_read=False, scientific_execution=False, capacity_reserved=False,
                    captured_epoch=1., mem_available_kib=8*1024**2, affinity_cpu_count=48, load1m=1.)
                records = SimpleNamespace(STATE=tmp, CLI='mock-scheduleurm.cmd', queue_tasks=Mock(return_value=peers),
                    exact_queue_records=Mock(return_value={task: dict(item, id=task)}))
                factory, session = self.session(c.access.transport.Result(json.dumps(facts), '', 0))
                cli = Mock(return_value=subprocess.CompletedProcess([], 0, 'submitted ' + task + '\n', ''))
                _, inventory = c.members()
                with patch.object(c, 'BASE', tmp / 'good'), patch.object(c, 'records', records), \
                        patch.object(c, 'require_reviews', lambda: review(self.reviews().__getitem__)), \
                        patch.object(c.access, 'KeyObservationSession', factory), patch.object(c.subprocess, 'run', cli):
                    c.save('source.prepared', c.prepared(inventory))
                    receipt = c.submit(action, 'node006')
                    self.assertEqual(receipt, dict(item, state=c.SUBMITTED, task_id=task, result_sync=False, scientific_acceptance=False))
                    argv = cli.call_args.args[0]
                    for key, value in (('--cpu', '1'), ('--ram-mb', '4096'), ('--max-auto-retry', '0'), ('--allowed-node', 'node006')):
                        self.assertEqual(argv[argv.index(key)+1], value)
                    self.assertEqual(cli.call_args.kwargs['env']['SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS'], '0')
                    with self.assertRaisesRegex(RuntimeError, 'consumed'):
                        c.submit(action, 'node006')
                    self.assertEqual(session.node.call_count, 1)
                    self.assertEqual(cli.call_count, 1)
                factory, session = self.session(c.access.transport.Result('partial retained', 'request failed', 2))
                cli.reset_mock()
                with patch.object(c, 'BASE', tmp / 'failed'), patch.object(c, 'records', records), \
                        patch.object(c, 'require_reviews', lambda: review(self.reviews().__getitem__)), \
                        patch.object(c.access, 'KeyObservationSession', factory), patch.object(c.subprocess, 'run', cli), \
                        patch.dict(os.environ, {key:'synthetic-only' for key in c.access.PASSWORD_ENVIRONMENTS}), redirect_stdout(io.StringIO()):
                    c.save('source.prepared', c.prepared(inventory))
                    self.assertEqual(c.main(['submit', '--action', action, '--node', 'node006']), 2)
                    cli.assert_not_called()
                    self.assertEqual(session.node.call_count, 1)
                    self.assertFalse(any(key in os.environ for key in c.access.PASSWORD_ENVIRONMENTS))
                    self.assertEqual(json.loads((tmp / ('failed.' + action + '.visibility.json')).read_text())['stdout'], 'partial retained')

    def test_original_small_reader_real_deferred_terminal_and_first_copy_are_not_acceptance(self):
        review = c.require_reviews
        for action in c.ACTIONS:
            with self.subTest(action=action), fixture() as tmp:
                task = 't999102'
                item = c.descriptor(action, 'node006')
                wanted = c.expected_complete(action, task, 'node006')
                body = json.dumps(wanted).encode()
                self.assertLessEqual(len(body), 32768)
                output = tmp / 'worker_output'
                output.mkdir()
                (output / 'complete.json').write_bytes(body)
                original_exit = tmp / 'original.exit'
                original_exit.write_bytes(b'0\t1795575909\tsynthetic-token\n')
                argv = ['read', 'node006', task, str(original_exit), 'synthetic-token', str(tmp / 'unused.log'),
                        str(output), '0', json.dumps(wanted)]
                stream = io.StringIO()
                with patch.object(sys, 'argv', argv), patch.object(socket, 'gethostname', return_value='node006'), \
                        patch.object(os, 'getuid', return_value=1004, create=True), \
                        patch.object(os, 'getgid', return_value=1008, create=True), redirect_stdout(stream):
                    exec(c.protocol.SMALL_SOURCE, {})
                result = json.loads(stream.getvalue())
                self.assertTrue(result['original_exit_token_matches'])
                self.assertEqual(base64.b64decode(result['data_base64']), body)
                result['remote_path'] = item['output'] + '/complete.json'
                factory, session = self.session(c.access.transport.Result(json.dumps(result), '', 0))
                row = dict(item, id=task, status='running', exit_code=0, terminal_transition_deferred=False,
                    backend_finished_at=1795575909., exit_status_token='synthetic-token',
                    exit_status_path='/tmp/scheduleurm_exit_' + task + '_token', log_path='/tmp/sched_' + task + '.log')
                records = SimpleNamespace(exact_queue_records=Mock(return_value={task: row}))
                with patch.object(c, 'BASE', tmp / 'collect'), patch.object(c, 'DESTINATIONS', tmp / 'originals'), \
                        patch.object(c, 'records', records), patch.object(c.access, 'KeyObservationSession', factory), \
                        patch.object(c, 'require_reviews', lambda: review(self.reviews().__getitem__)):
                    c.save(action + '.receipt', dict(item, state=c.SUBMITTED, task_id=task, result_sync=False, scientific_acceptance=False))
                    self.assertEqual(c.collect(action)['state'], c.NOT_TERMINAL)
                    factory.assert_not_called()
                    row['terminal_transition_deferred'] = True
                    copied = c.collect(action)
                    self.assertFalse(copied['scientific_acceptance'])
                    self.assertTrue(copied['first_copy_bytes_compared'])
                    self.assertEqual((c.DESTINATIONS / action / 'complete.json').read_bytes(), body)
                    self.assertEqual(session.node.call_count, 1)
                    with self.assertRaisesRegex(RuntimeError, 'consumed'):
                        c.collect(action)
                    self.assertEqual(session.node.call_count, 1)


if __name__ == '__main__':
    unittest.main()
