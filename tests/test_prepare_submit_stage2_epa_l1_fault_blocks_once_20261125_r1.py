"""New L1 owner-block controller contracts; small synthetic protocol fixtures."""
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
import prepare_submit_stage2_epa_l1_fault_blocks_once_20261125_r1 as c


@contextmanager
def fixture():
    path = ROOT / 'logs' / ('epa_l1_block_controller_contract_' + uuid.uuid4().hex)
    path.mkdir()
    yield path


class L1FaultBlockContracts(unittest.TestCase):
    def plan(self):
        blocks = {}
        for block in c.worker.BLOCKS:
            expected = c.worker.specification(block)['expected_complete']
            blocks[block] = dict(nominal_coordinates=expected['nominal_fault_coordinates'],
                new_owner_coordinates=expected['computed_owner_coordinates'])
        return dict(schema='stage2_epa_persistent_fault_panel_20261125_r2', scheduler_task_id='t38233',
            action='l1_plan', case='L1__full_training', state='L1_TRAINING_ID_FAULT_OWNERSHIP_PLAN_PUBLISHED_NOT_SCORED',
            nominal_fault_coordinates=8800, random_replicates=99, future_read=False, validation_payload_read=False,
            blocks=blocks)

    def reviews(self):
        return {
            c.WORKER_REVIEW: dict(independent='PASS', reviewed_worker=c.WORKER, reviewed_config=c.CONFIG),
            c.REVIEW: dict(independent='PASS', reviewed_controller=c.CONTROLLER),
            c.AUTHORITY: dict(state='HUMAN_AUTHORIZED_EPA_L1_OWNER_PLAN_BATCHES_AND_L2_OWN_PILOT',
                retired_pilot_task_id='t38209', future_read=False),
            c.CONFIG: c.worker.definition(), c.PLAN_ORIGINAL: self.plan(),
            c.PLAN_ACCEPTED: dict(state='MAIN_AND_INDEPENDENT_ACCEPTED_L1_GLOBAL_FAULT_OWNERSHIP_PLAN',
                main_review='PASS_L1_GLOBAL_FAULT_OWNERSHIP_PLAN', independent='PASS_L1_GLOBAL_FAULT_OWNERSHIP_PLAN',
                task_id='t38233', original_exit_code=0, original=c.PLAN_ORIGINAL),
        }

    def session(self, reply):
        value = Mock(selected_gateway='GPU2')
        value.__enter__ = Mock(return_value=value)
        value.__exit__ = Mock(return_value=False)
        value.node.return_value = reply
        return Mock(return_value=value), value

    def test_actual_plan_gate_counts_and_unique_block_paths_do_not_replay_prior_tasks(self):
        evidence = self.reviews()
        plan = c.require_reviews(evidence.__getitem__)
        signatures, outputs = set(), set()
        for block in c.worker.BLOCKS:
            item = c.descriptor(block, 'node002', plan)
            spec = c.bound_spec(block, plan)
            self.assertIn('--block ' + block + ' --write', item['cmd'])
            self.assertIn('stage2_epa_l1_fault_blocks_20261125_r1', item['signature'])
            self.assertEqual(spec['expected_complete']['daily_columns'], 2*plan['blocks'][block]['new_owner_coordinates'])
            self.assertTrue(item['output'].endswith('/L1__full_training/blocks/' + block))
            self.assertNotIn('/pilot_k0272', item['output'])
            signatures.add(item['signature'])
            outputs.add(item['output'])
        self.assertEqual((len(signatures), len(outputs)), (10, 10))
        bad = copy.deepcopy(plan)
        bad['blocks']['base']['new_owner_coordinates'] += 1
        with self.assertRaisesRegex(RuntimeError, 'counts differ'):
            c.descriptor('base', 'node002', bad)
        evidence[c.PLAN_ACCEPTED]['main_review'] = 'PENDING_ROOT'
        with self.assertRaisesRegex(RuntimeError, 'main and independent acceptance'):
            c.require_reviews(evidence.__getitem__)
        wire, inventory = c.members()
        self.assertLessEqual(len(wire), 65536)
        self.assertEqual([r['name'] for r in inventory], [Path(c.WORKER).name, Path(c.CONFIG).name])
        self.assertEqual(c.NODE, c.retained.NODE)
        self.assertIs(c.queue_audit, c.retained.queue_audit)
        self.assertIs(c.terminal_row, c.retained.terminal_row)

    def test_new_block_single_submit_and_failed_request_retention(self):
        plan = self.plan()
        block, task = 'base', 't999201'
        with fixture() as tmp:
            item = c.descriptor(block, 'node002', plan)
            inputs = dict(c.worker.source_inputs(block), runtime=dict(path=c.worker.PYTHON.as_posix(), kind='runtime'))
            facts = dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node='node002', case='L1__full_training',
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
                receipt = c.submit(block, 'node002')
                self.assertEqual(receipt, dict(item, state=c.SUBMITTED, task_id=task, result_sync=False, scientific_acceptance=False))
                argv = cli.call_args.args[0]
                self.assertEqual(argv[1], 'submit')
                for key, value in (('--cpu','1'), ('--ram-mb','4096'), ('--max-auto-retry','0'), ('--allowed-node','node002')):
                    self.assertEqual(argv[argv.index(key)+1], value)
                with self.assertRaisesRegex(RuntimeError, 'consumed'):
                    c.submit(block, 'node002')
                self.assertEqual((session.node.call_count, cli.call_count), (1, 1))
            factory, session = self.session(c.access.transport.Result('retained partial block fact', 'failure', 2))
            cli.reset_mock()
            with patch.object(c, 'BASE', tmp/'failed'), patch.object(c, 'records', records), \
                    patch.object(c, 'require_reviews', return_value=plan), patch.object(c.access, 'KeyObservationSession', factory), \
                    patch.object(c.subprocess, 'run', cli), redirect_stdout(io.StringIO()):
                c.save('source.prepared', c.prepared(inventory))
                self.assertEqual(c.main(['submit', '--block', block, '--node', 'node002']), 2)
                cli.assert_not_called()
                self.assertEqual(session.node.call_count, 1)
                self.assertEqual(json.loads((tmp/'failed.base.visibility.json').read_text())['stdout'], 'retained partial block fact')

    def test_original_block_complete_retains_plan_counts_and_cannot_be_collected_twice(self):
        plan, block, task = self.plan(), 'base', 't999202'
        with fixture() as tmp:
            item = c.descriptor(block, 'node002', plan)
            wanted = c.expected_complete(block, task, 'node002', plan)
            body = json.dumps(wanted).encode()
            output = tmp/'output'
            output.mkdir()
            (output/'complete.json').write_bytes(body)
            exit_path = tmp/'original.exit'
            exit_path.write_bytes(b'0\t1795575909\tsynthetic-block-token\n')
            argv = ['read', 'node002', task, str(exit_path), 'synthetic-block-token', str(tmp/'unused.log'), str(output), '0', json.dumps(wanted)]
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
                backend_finished_at=1795575909., exit_status_token='synthetic-block-token',
                exit_status_path='/tmp/scheduleurm_exit_'+task+'_token', log_path='/tmp/sched_'+task+'.log')
            records = SimpleNamespace(exact_queue_records=Mock(return_value={task:row}))
            with patch.object(c, 'BASE', tmp/'collect'), patch.object(c, 'DESTINATIONS', tmp/'originals'), \
                    patch.object(c, 'require_reviews', return_value=plan), patch.object(c, 'records', records), \
                    patch.object(c.access, 'KeyObservationSession', factory):
                c.save(block+'.receipt', dict(item, state=c.SUBMITTED, task_id=task, result_sync=False, scientific_acceptance=False))
                report = c.collect(block)
                self.assertFalse(report['scientific_acceptance'])
                self.assertEqual((c.DESTINATIONS/block/'complete.json').read_bytes(), body)
                with self.assertRaisesRegex(RuntimeError, 'consumed'):
                    c.collect(block)
                self.assertEqual(session.node.call_count, 1)


if __name__ == '__main__':
    unittest.main()
