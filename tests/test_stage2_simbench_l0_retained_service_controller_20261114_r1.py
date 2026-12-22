"""FIRST6 new SimBench service controller contracts; remote, CLI and writes mocked."""
import base64
from contextlib import ExitStack
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, mock_open, patch

from scripts.revision import prepare_submit_stage2_simbench_l0_retained_service_once_20261114_r1 as control


class SimBenchFirstServiceController(unittest.TestCase):
    def fixture(self):
        item = control.descriptor('node003')
        _, inventory = control.members()
        real_read = control.read
        overrides = {
            control.REVIEW: dict(independent='PASS', reviewed_worker=control.WORKER,
                reviewed_config=control.CONFIG, reviewed_controller=control.CONTROLLER),
            Path(str(control.BASE) + '.prepared.json').relative_to(control.LOCAL).as_posix(): control.prepared_record(inventory),
        }
        for path in (control.AUTHORITY, control.WORKORDER, control.CONFIG, control.FIT_ACCEPTANCE,
                     control.FIT_INDEPENDENT, control.PARTITION_ACCEPTANCE, control.PARTITION_INDEPENDENT):
            overrides[path] = real_read(path)
        def reader(path):
            key = Path(path).as_posix()
            return overrides[key]
        inputs = control.inputs_for()
        facts = dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node='node003', case='simbench_l0',
            uid=1004, gid=1008, resource_ready=True, arrays_read=False, scientific_execution=False,
            capacity_reserved=False, captured_epoch=1,
            runtime=dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1'),
            source_bindings=control.expected_source_bindings(),
            inputs=[dict(role=role, path=row['path'], ready=True) for role,row in inputs.items()])
        return item, overrides, reader, facts

    def patched(self, stack, reader, reply):
        saved = []
        session = MagicMock()
        session.selected_gateway = 'GPU2'
        session.node.return_value = reply
        factory = MagicMock()
        factory.return_value.__enter__.return_value = session
        stack.enter_context(patch.object(control, 'read', side_effect=reader))
        stack.enter_context(patch.object(control, 'save', side_effect=lambda label,value: saved.append((label,value))))
        stack.enter_context(patch.object(control.records, 'queue_tasks', return_value=[]))
        stack.enter_context(patch.object(Path, 'exists', return_value=False))
        stack.enter_context(patch.object(control.protocol, 'keys', return_value={'mock':'no-key-read'}))
        stack.enter_context(patch.object(control.access, 'KeyObservationSession', factory))
        cli = stack.enter_context(patch.object(control.subprocess, 'run'))
        return saved, session, factory, cli

    def test_actual_controller_workorder_and_source_bundle_join_before_session(self):
        _, overrides, reader, _ = self.fixture()
        expected = 'scripts/revision/prepare_submit_stage2_simbench_l0_retained_service_once_20261114_r1.py'
        self.assertEqual(Path(control.__file__).relative_to(control.LOCAL).as_posix(), expected)
        self.assertEqual(control.CONTROLLER, expected)
        self.assertEqual(control.read(control.WORKORDER)['controller'], expected)
        self.assertEqual(control.read(control.AUTHORITY)['state'],
                         'HUMAN_DIRECTED_PARALLEL_POSITION_AND_SIMBENCH_FIRST_CURVE')
        wire, inventory = control.members()
        self.assertLessEqual(len(wire), 65536)
        members = json.loads(wire)
        self.assertEqual([r['name'] for r in members], [control.NAME + '.py', control.NAME + '.json'])
        self.assertEqual(inventory, [dict(name=r['name'], bytes=len(base64.b64decode(r['body_b64']))) for r in members])
        self.assertEqual(json.loads(base64.b64decode(members[1]['body_b64'])), control.worker.binding_definition())
        self.assertIn('source_bindings=worker.load_math()', control.NODE)
        self.assertIn('source_bindings=source_bindings', control.NODE)
        with patch.object(control, 'read', side_effect=reader), patch.object(control, 'save') as save, \
                patch.object(control.access, 'KeyObservationSession') as session:
            control.require_reviews()
            overrides[control.REVIEW]['reviewed_controller'] = 'old_controller.py'
            with self.assertRaisesRegex(RuntimeError, 'independent review'):
                control.prepare()
            save.assert_not_called()
            session.assert_not_called()

    def test_real_binding_to_fresh_inputs_and_only_cli_new_receipt(self):
        item, _, reader, facts = self.fixture()
        with ExitStack() as stack:
            saved, session, factory, cli = self.patched(stack, reader, SimpleNamespace(returncode=0, stdout=json.dumps(facts), stderr=''))
            cli.return_value = SimpleNamespace(returncode=0, stdout='submitted t900201\n', stderr='')
            queue = stack.enter_context(patch.object(control.records, 'exact_queue_records', return_value={
                't900201': dict(control.queue_binding(item), id='t900201')}))
            result = control.submit('node003')
            self.assertEqual(result, dict(item, state='SIMBENCH_SERVICE_SUBMITTED_NOT_ACCEPTED',
                                         task_id='t900201', scientific_acceptance=False))
            self.assertEqual([r[0] for r in saved], ['submission_intent','visibility','fresh_workorder','submission_result','submission_receipt'])
            factory.assert_called_once()
            session.node.assert_called_once()
            cli.assert_called_once()
            argv = cli.call_args.args[0]
            self.assertEqual(argv[argv.index('--cmd')+1], item['command'])
            self.assertEqual(argv[argv.index('--signature')+1], 'sensing-compressibility/stage2_simbench_l0_retained_service_20261114_r1/simbench_l0')
            self.assertEqual(argv[argv.index('--cpu')+1], '1')
            self.assertEqual(argv[argv.index('--ram-mb')+1], '4096')
            self.assertEqual(argv[argv.index('--allowed-node')+1], 'node003')
            self.assertEqual(argv[argv.index('--max-auto-retry')+1], '0')
            self.assertEqual(cli.call_args.kwargs['env']['SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS'], '0')
            self.assertFalse(set(control.access.PASSWORD_ENVIRONMENTS) & set(cli.call_args.kwargs['env']))
            self.assertIn('--write', item['command'])
            self.assertNotIn('stage2_three_mature_retained_service_20261112_r1.py', item['command'])
            queue.assert_called_once_with(['t900201'])

    def test_failed_request_or_wrong_loaded_worker_retained_no_cli(self):
        for scenario in ('failed_request','wrong_loaded_worker','missing_input','resource_hold'):
            with self.subTest(scenario=scenario), ExitStack() as stack:
                _, _, reader, facts = self.fixture()
                if scenario == 'wrong_loaded_worker':
                    facts['source_bindings']['service_worker'] = '/wrong/service.py'
                if scenario == 'missing_input':
                    facts['inputs'] = facts['inputs'][:-1]
                if scenario == 'resource_hold':
                    facts['resource_ready'] = False
                reply = SimpleNamespace(returncode=1 if scenario == 'failed_request' else 0,
                    stdout='partial retained' if scenario == 'failed_request' else json.dumps(facts),
                    stderr='request failed' if scenario == 'failed_request' else '')
                saved, session, factory, cli = self.patched(stack, reader, reply)
                with self.assertRaises(RuntimeError):
                    control.submit('node003')
                self.assertEqual([r[0] for r in saved], ['submission_intent','visibility'])
                self.assertEqual(saved[-1][1], dict(selected_gateway='GPU2',returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
                factory.assert_called_once()
                session.node.assert_called_once()
                cli.assert_not_called()

    def test_exact_new_receipt_terminal_exit_then_only_small_original_copy(self):
        item, overrides, reader, _ = self.fixture()
        task_id = 't900201'
        receipt = dict(item,state='SIMBENCH_SERVICE_SUBMITTED_NOT_ACCEPTED',task_id=task_id,scientific_acceptance=False)
        key = Path(str(control.BASE)+'.submission_receipt.json').relative_to(control.LOCAL).as_posix()
        overrides[key] = receipt
        task = dict(control.queue_binding(item),id=task_id,status='done',node='node003',exit_code=0,
            exit_status_token='mock-token',exit_status_path='/tmp/scheduleurm_exit_'+task_id+'_test',log_path='/tmp/sched_'+task_id+'.log')
        wanted = dict(schema=control.NAME,state=control.worker.STATE,case='simbench_l0',scheduler_task_id=task_id,node='node003',uid=1004,gid=1008)
        body = json.dumps(wanted).encode('utf-8')
        value = dict(task_id=task_id,node='node003',original_exit_code=0,original_exit_token_matches=True,
                     bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
        with ExitStack() as stack:
            saved, session, factory, cli = self.patched(stack, reader,SimpleNamespace(returncode=0,stdout=json.dumps(value),stderr=''))
            queue = stack.enter_context(patch.object(control.records,'exact_queue_records',return_value={task_id:task}))
            mkdir = stack.enter_context(patch.object(Path,'mkdir'))
            writer = stack.enter_context(patch.object(Path,'open',mock_open()))
            stack.enter_context(patch.object(Path,'read_bytes',return_value=body))
            overrides[key] = dict(receipt,case='tamu_load_l0')
            with self.assertRaisesRegex(RuntimeError,'receipt differs'):
                control.collect()
            factory.assert_not_called()
            queue.assert_not_called()
            overrides[key] = receipt
            result = control.collect()
            self.assertEqual(result['state'],'SIMBENCH_SERVICE_FIRST_COPIED_PENDING_ACCEPTANCE')
            self.assertFalse(result['scientific_acceptance'])
            self.assertTrue(result['first_copy_bytes_compared'])
            self.assertEqual([r[0] for r in saved],['readback_intent','readback_result','first_copy'])
            factory.assert_called_once()
            session.node.assert_called_once()
            mkdir.assert_called_once_with()
            writer.assert_called_once_with('xb')
            writer().write.assert_called_once_with(body)
            cli.assert_not_called()


    def test_new_installation_wire_is_exclusive_and_matches_prepared_record(self):
        _, _, reader, _ = self.fixture()
        wire, inventory = control.members()
        installed = dict(state='NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY', members=inventory, first_copy_bytes_compared=True)
        with ExitStack() as stack:
            saved, session, factory, cli = self.patched(stack, reader, None)
            stdin, stdout, stderr = MagicMock(), MagicMock(), MagicMock()
            stdout.read.return_value = json.dumps(installed).encode('utf-8')
            stderr.read.return_value = b''
            stdout.channel.recv_exit_status.return_value = 0
            session.hpc.exec_command.return_value = stdin, stdout, stderr
            result = control.prepare()
            self.assertEqual(result, control.prepared_record(inventory))
            self.assertEqual([x[0] for x in saved], ['installation_intent','installation_result','prepared'])
            stdin.write.assert_called_once_with(wire)
            stdin.channel.shutdown_write.assert_called_once()
            session.hpc.exec_command.assert_called_once()
            session.node.assert_not_called()
            cli.assert_not_called()
            self.assertIn(control.worker.SNAPSHOT.as_posix(), session.hpc.exec_command.call_args.args[0])

    def test_consumed_intent_or_queued_or_archived_signature_never_opens_session(self):
        for occupied in ('intent','queue','archive'):
            with self.subTest(occupied=occupied), ExitStack() as stack:
                item, _, reader, facts = self.fixture()
                _, session, factory, cli = self.patched(stack, reader, None)
                if occupied == 'intent':
                    stack.enter_context(patch.object(Path,'exists',side_effect=lambda path=None: True))
                elif occupied == 'queue':
                    stack.enter_context(patch.object(control.records,'queue_tasks',return_value=[dict(signature=item['signature'])]))
                else:
                    stack.enter_context(patch.object(Path,'exists',side_effect=[False,True]))
                    stack.enter_context(patch.object(Path,'open',mock_open(read_data=json.dumps(dict(signature=item['signature']))+'\n')))
                with self.assertRaisesRegex(RuntimeError, 'consumed|archived'):
                    control.submit('node003')
                factory.assert_not_called()
                session.node.assert_not_called()
                cli.assert_not_called()


if __name__ == '__main__':
    unittest.main()
