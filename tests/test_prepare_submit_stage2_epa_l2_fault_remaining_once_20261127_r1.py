"""New L2 owner-batch controller contracts; small synthetic protocol fixtures."""
from contextlib import contextmanager, redirect_stdout
import base64
import copy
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
import prepare_submit_stage2_epa_l2_fault_remaining_once_20261127_r1 as c


@contextmanager
def fixture():
    path = ROOT / 'logs' / ('epa_l2_remaining_controller_contract_' + uuid.uuid4().hex)
    path.mkdir()
    yield path


class L2FaultBlockContracts(unittest.TestCase):
    def plan(self):
        return dict(schema=c.worker.PLAN_NAME, scheduler_task_id='t39085', case=c.worker.CASE,
            state='L2_TRAINING_ASSET_FAULT_OWNER_PLAN_PUBLISHED_NOT_SCORED',nominal_fault_coordinates=8800,
            random_replicates=99, future_read=False, validation_payload_read=False,batch_count=245,new_owner_coordinates=7782,
            batch_rows=c.worker.ALL_BATCH_ROWS)

    def reviews(self):
        return {
            c.WORKER_REVIEW: dict(independent='PASS',reviewed_worker=c.WORKER,reviewed_config=c.CONFIG),
            c.REVIEW: dict(independent='PASS',reviewed_controller=c.CONTROLLER),
            c.AUTHORITY: dict(state='HUMAN_AUTHORIZED_L2_REMAINING242_STAGED_CONTINUATION',future_read=False),
            c.FIRST_ACCEPTED: dict(state='ALL_THREE_ORIGINAL_L2_FIRST_BATCHES_ACCEPTED_FOR_STAGED_CONTINUATION',
                main='PASS',accepted_task_ids=['t42184','t42185','t42186'],independent='synthetic_independent.json'),
            'synthetic_independent.json': dict(independent='PASS'),
            c.CONFIG: c.worker.definition(), c.PLAN_ORIGINAL: self.plan(),
            c.PLAN_ACCEPTED: dict(state='THREE_ORIGINAL_TASKS_ACCEPTED_WITHIN_THEIR_DISTINCT_SCOPES',
                tasks={'t39085':dict(main='PASS_ORIGINAL_L2_TRAINING_ASSET_OWNER_PLAN_ONLY',original_exit_code=0,original=c.PLAN_ORIGINAL)}),
            c.PLAN_INDEPENDENT: dict(independent='PASS',task_id='t39085',original=c.PLAN_ORIGINAL),
        }

    def session(self, reply):
        value = Mock(selected_gateway='GPU2')
        value.__enter__ = Mock(return_value=value)
        value.__exit__ = Mock(return_value=False)
        value.node.return_value = reply
        return Mock(return_value=value), value

    def test_actual_plan_gate_counts_and_unique_batch_paths_do_not_replay_prior_tasks(self):
        evidence = self.reviews()
        plan = c.require_reviews(evidence.__getitem__)
        signatures, outputs = set(), set()
        for batch in c.worker.BATCHES:
            item = c.descriptor(batch, 'node002', plan)
            spec = c.bound_spec(batch, plan)
            self.assertIn('--batch ' + batch + ' --write', item['cmd'])
            self.assertIn('stage2_epa_l2_fault_remaining_20261127_r1', item['signature'])
            self.assertEqual(spec['expected_complete']['daily_columns'], 2*c.worker.COUNTS[batch])
            self.assertTrue(item['output'].endswith('/L2__full_training/batches/' + batch))
            self.assertNotIn('/pilot_k0272', item['output'])
            signatures.add(item['signature'])
            outputs.add(item['output'])
        self.assertEqual((len(signatures), len(outputs)), (242, 242))
        bad = copy.deepcopy(plan)
        bad['batch_rows'] = copy.deepcopy(bad['batch_rows'])
        bad['batch_rows'][1][2] += 1
        with self.assertRaisesRegex(RuntimeError, 'counts differ'):
            c.descriptor('k0006_p001', 'node002', bad)
        evidence[c.FIRST_ACCEPTED]['main'] = 'PENDING_ROOT'
        with self.assertRaisesRegex(RuntimeError, 'first batches'):
            c.require_reviews(evidence.__getitem__)
        evidence[c.FIRST_ACCEPTED]['main'] = 'PASS'
        evidence[c.PLAN_ACCEPTED]['tasks']['t39085']['main'] = 'PENDING_ROOT'
        with self.assertRaisesRegex(RuntimeError, 'main and independent acceptance'):
            c.require_reviews(evidence.__getitem__)
        wire, inventory = c.members()
        self.assertLessEqual(len(wire), 65536)
        self.assertEqual([r['name'] for r in inventory], [Path(c.WORKER).name, Path(c.CONFIG).name])
        self.assertEqual(c.NODE, c.retained.NODE)
        self.assertIs(c.queue_audit, c.retained.queue_audit)
        self.assertIs(c.terminal_row, c.retained.terminal_row)

    def test_new_batch_single_submit_and_failed_request_retention(self):
        plan = self.plan()
        batch, task = 'k0006_p001', 't999201'
        with fixture() as tmp:
            item = c.descriptor(batch, 'node002', plan)
            inputs = dict(c.worker.source_inputs(batch), runtime=dict(path=c.worker.PYTHON.as_posix(), kind='runtime'))
            facts = dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node='node002', case='L2__full_training',
                uid=1004, gid=1008, runtime=dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1'),
                source_bindings=c.worker.source_bindings_expected(), inputs=[dict(role=k, path=v['path'], ready=True) for k,v in inputs.items()],
                resource_ready=True, arrays_read=False, scientific_execution=False, capacity_reserved=False,
                captured_epoch=1., mem_available_kib=8*1024**2, affinity_cpu_count=8, load1m=0.)
            records = SimpleNamespace(STATE=tmp, CLI='mock-scheduleurm.cmd', queue_tasks=Mock(return_value=[]),
                exact_queue_records=Mock(return_value={task:dict(item, id=task)}))
            factory, session = self.session(c.access.transport.Result(json.dumps(facts), '', 0))
            cli = Mock(return_value=subprocess.CompletedProcess([], 0, 'submitted '+task+'\n', ''))
            _, inventory = c.members()
            with patch.object(c, 'BASE', tmp/'good'), patch.object(c, 'records', records), \
                    patch.object(c, 'require_reviews', return_value=plan), patch.object(c.access, 'KeyObservationSession', factory), \
                    patch.object(c.subprocess, 'run', cli):
                c.save('source.prepared', c.prepared(inventory))
                receipt = c.submit(batch, 'node002')
                self.assertEqual(receipt, dict(item, state=c.SUBMITTED, task_id=task, result_sync=False, scientific_acceptance=False))
                argv = cli.call_args.args[0]
                self.assertEqual(argv[1], 'submit')
                for key, value in (('--cpu','1'), ('--ram-mb','4096'), ('--max-auto-retry','0'), ('--allowed-node','node002')):
                    self.assertEqual(argv[argv.index(key)+1], value)
                with self.assertRaisesRegex(RuntimeError, 'consumed'):
                    c.submit(batch, 'node002')
                self.assertEqual((session.node.call_count, cli.call_count), (1, 1))
            factory, session = self.session(c.access.transport.Result('retained partial batch fact', 'failure', 2))
            cli.reset_mock()
            with patch.object(c, 'BASE', tmp/'failed'), patch.object(c, 'records', records), \
                    patch.object(c, 'require_reviews', return_value=plan), patch.object(c.access, 'KeyObservationSession', factory), \
                    patch.object(c.subprocess, 'run', cli), redirect_stdout(io.StringIO()):
                c.save('source.prepared', c.prepared(inventory))
                self.assertEqual(c.main(['submit', '--batch', batch, '--node', 'node002']), 2)
                cli.assert_not_called()
                self.assertEqual(session.node.call_count, 1)
                self.assertEqual(json.loads((tmp/'failed.k0006_p001.visibility.json').read_text())['stdout'], 'retained partial batch fact')

    def test_original_batch_complete_retains_plan_counts_and_cannot_be_collected_twice(self):
        plan, batch, task = self.plan(), 'k0006_p001', 't999202'
        with fixture() as tmp:
            item = c.descriptor(batch, 'node002', plan)
            wanted = c.expected_complete(batch, task, 'node002', plan)
            body = json.dumps(wanted).encode()
            output = tmp/'output'
            output.mkdir()
            (output/'complete.json').write_bytes(body)
            exit_path = tmp/'original.exit'
            exit_path.write_bytes(b'0\t1795575909\tsynthetic-batch-token\n')
            argv = ['read', 'node002', task, str(exit_path), 'synthetic-batch-token', str(tmp/'unused.log'), str(output), '0', json.dumps(wanted)]
            stream = io.StringIO()
            with patch.object(sys, 'argv', argv), patch.object(socket, 'gethostname', return_value='node002'), \
                    patch.object(os, 'getuid', return_value=1004, create=True), \
                    patch.object(os, 'getgid', return_value=1008, create=True), redirect_stdout(stream):
                exec(c.protocol.SMALL_SOURCE, {})
            capture = json.loads(stream.getvalue())
            self.assertTrue(capture['original_exit_token_matches'])
            self.assertEqual(base64.b64decode(capture['data_base64']), body)
            capture['remote_path'] = item['output'] + '/complete.json'
            factory, session = self.session(c.access.transport.Result(json.dumps(capture), '', 0))
            row = dict(item, id=task, status='running', exit_code=0, terminal_transition_deferred=True,
                backend_finished_at=1795575909., exit_status_token='synthetic-batch-token',
                exit_status_path='/tmp/scheduleurm_exit_'+task+'_token', log_path='/tmp/sched_'+task+'.log')
            records = SimpleNamespace(exact_queue_records=Mock(return_value={task:row}))
            with patch.object(c, 'BASE', tmp/'collect'), patch.object(c, 'DESTINATIONS', tmp/'originals'), \
                    patch.object(c, 'require_reviews', return_value=plan), patch.object(c, 'records', records), \
                    patch.object(c.access, 'KeyObservationSession', factory):
                c.save(batch+'.receipt', dict(item, state=c.SUBMITTED, task_id=task, result_sync=False, scientific_acceptance=False))
                report = c.collect(batch)
                self.assertFalse(report['scientific_acceptance'])
                self.assertEqual((c.DESTINATIONS/batch/'complete.json').read_bytes(), body)
                with self.assertRaisesRegex(RuntimeError, 'consumed'):
                    c.collect(batch)
                self.assertEqual(session.node.call_count, 1)


if __name__ == '__main__':
    unittest.main()
