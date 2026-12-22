"""FIRST4 new continuation paths; every Session/CLI/copy effect is mocked."""
import base64
from contextlib import ExitStack
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, mock_open, patch

from scripts.revision import prepare_submit_stage2_tamu_retained_service_continuation_once_20261112_r1 as control


class TamuContinuation(unittest.TestCase):
    def fixture(self):
        item = control.original.descriptor(control.CASE, 'node001')
        _, inventory = control.original.members()
        rows = {
            control.AUTHORITY: dict(state='HUMAN_AUTHORIZED_NEW_SINGLE_TAMU_CONTINUATION', case=control.CASE,
                previous_intent=control.PREVIOUS_INTENT, previous_disposition=control.PREVIOUS_DISPOSITION,
                reuse_installed_sources=True, no_scientific_or_resource_change=True),
            control.REVIEW: dict(independent='PASS', reviewed_controller=control.CONTROLLER),
            control.PREVIOUS_INTENT: dict(item, state='CONSUMED_BEFORE_ONE_ACTUAL_NODE_ADMISSION'),
            control.PREVIOUS_DISPOSITION: dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type='TimeoutError', error=''),
            Path(str(control.original.BASE) + '.prepared.json').relative_to(control.LOCAL).as_posix(): control.original.prepared_record(inventory),
        }
        inputs = control.original.inputs_for(control.CASE)
        facts = dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node='node001', case=control.CASE,
            uid=1004, gid=1008, resource_ready=True, arrays_read=False, scientific_execution=False,
            capacity_reserved=False, captured_epoch=1,
            runtime=dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1'),
            source_bindings={key: (control.worker.NUMERICAL_SNAPSHOT / 'scripts/revision' / (name + '.py')).as_posix()
                             for key, name in control.worker.MODULE_NAMES.items()},
            inputs=[dict(role=key, path=value['path'], ready=True) for key, value in inputs.items()])
        return item, rows, facts

    def patched(self, stack, rows, remote_reply, tasks=None):
        saved = []
        session = MagicMock()
        session.selected_gateway = 'GPU2'
        session.node.return_value = remote_reply
        factory = MagicMock()
        factory.return_value.__enter__.return_value = session
        stack.enter_context(patch.object(control.original, 'require_reviews'))
        stack.enter_context(patch.object(control.original, 'read', side_effect=lambda path: rows[Path(path).as_posix()]))
        stack.enter_context(patch.object(control, 'save', side_effect=lambda label, value: saved.append((label, value))))
        stack.enter_context(patch.object(control.records, 'queue_tasks', return_value=tasks or []))
        exists = stack.enter_context(patch.object(Path, 'exists', return_value=False))
        stack.enter_context(patch.object(control.original.protocol, 'keys', return_value={'mock': 'no-key-read'}))
        stack.enter_context(patch.object(control.access, 'KeyObservationSession', factory))
        cli = stack.enter_context(patch.object(control.subprocess, 'run'))
        return saved, session, factory, cli, exists

    def test_new_authority_to_original_admission_and_sole_cli_receipt(self):
        item, rows, facts = self.fixture()
        reply = SimpleNamespace(returncode=0, stdout=json.dumps(facts), stderr='')
        with ExitStack() as stack:
            saved, session, factory, cli, _ = self.patched(stack, rows, reply)
            cli.return_value = SimpleNamespace(returncode=0, stdout='submitted t900101\n', stderr='')
            queue = stack.enter_context(patch.object(control.records, 'exact_queue_records', return_value={
                't900101': dict(control.original.queue_binding(item), id='t900101')}))
            result = control.submit('node001')
            self.assertEqual(result, dict(item, state='TAMU_CONTINUATION_SUBMITTED_NOT_ACCEPTED',
                                         task_id='t900101', scientific_acceptance=False))
            self.assertEqual([r[0] for r in saved], ['submission_intent', 'visibility', 'fresh_workorder',
                                                   'submission_result', 'submission_receipt'])
            self.assertEqual(saved[0][1]['previous_intent'], control.PREVIOUS_INTENT)
            self.assertEqual(saved[0][1]['command'], rows[control.PREVIOUS_INTENT]['command'])
            factory.assert_called_once()
            session.node.assert_called_once()
            cli.assert_called_once()
            argv = cli.call_args.args[0]
            self.assertEqual(argv[argv.index('--cmd') + 1], item['command'])
            self.assertEqual(argv[argv.index('--signature') + 1], item['signature'])
            self.assertEqual(argv[argv.index('--cpu') + 1], '1')
            self.assertEqual(argv[argv.index('--ram-mb') + 1], '4096')
            self.assertEqual(argv[argv.index('--allowed-node') + 1], 'node001')
            self.assertEqual(cli.call_args.kwargs['env']['SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS'], '0')
            self.assertFalse(set(control.access.PASSWORD_ENVIRONMENTS) & set(cli.call_args.kwargs['env']))
            queue.assert_called_once_with(['t900101'])
            self.assertNotEqual(control.BASE, control.original.BASE)
            self.assertEqual(Path(control.__file__).relative_to(control.LOCAL).as_posix(), control.CONTROLLER)

    def test_later_old_evidence_consumed_new_attempt_or_existing_task_stops_before_session(self):
        for scenario in ('old_later', 'new_consumed', 'task_exists', 'missing_authority'):
            with self.subTest(scenario=scenario), ExitStack() as stack:
                item, rows, facts = self.fixture()
                tasks = [dict(signature=item['signature'])] if scenario == 'task_exists' else []
                saved, session, factory, cli, exists = self.patched(stack, rows, None, tasks)
                if scenario == 'old_later':
                    exists.side_effect = lambda: True
                elif scenario == 'new_consumed':
                    exists.side_effect = [False, False, False, False, True]
                elif scenario == 'missing_authority':
                    rows[control.AUTHORITY]['reuse_installed_sources'] = False
                with self.assertRaises(RuntimeError):
                    control.submit('node001')
                self.assertEqual(saved, [])
                factory.assert_not_called()
                session.node.assert_not_called()
                cli.assert_not_called()

    def test_new_request_retained_before_failure_no_later_cli(self):
        for incomplete in (False, True):
            with self.subTest(incomplete=incomplete), ExitStack() as stack:
                _, rows, facts = self.fixture()
                if incomplete:
                    facts['inputs'] = []
                reply = SimpleNamespace(returncode=0 if incomplete else 1,
                    stdout=json.dumps(facts) if incomplete else 'retained partial',
                    stderr='' if incomplete else 'request failed')
                saved, session, factory, cli, _ = self.patched(stack, rows, reply)
                with self.assertRaises(RuntimeError):
                    control.submit('node001')
                self.assertEqual([r[0] for r in saved], ['submission_intent', 'visibility'])
                self.assertEqual(saved[-1][1], dict(selected_gateway='GPU2', returncode=reply.returncode,
                                                   stdout=reply.stdout, stderr=reply.stderr))
                factory.assert_called_once()
                session.node.assert_called_once()
                cli.assert_not_called()

    def test_collect_binds_new_tamu_receipt_then_exclusive_small_original(self):
        item, rows, _ = self.fixture()
        task_id = 't900101'
        receipt = dict(item, state='TAMU_CONTINUATION_SUBMITTED_NOT_ACCEPTED', task_id=task_id, scientific_acceptance=False)
        receipt_path = Path(str(control.BASE) + '.submission_receipt.json').relative_to(control.LOCAL).as_posix()
        rows[receipt_path] = receipt
        task = dict(control.original.queue_binding(item), id=task_id, status='done', node=item['node'],
            exit_code=0, exit_status_token='synthetic-token', exit_status_path='/tmp/scheduleurm_exit_' + task_id + '_test',
            log_path='/tmp/sched_' + task_id + '.log')
        wanted = dict(schema=control.original.NAME, state=control.original.STATE, case=control.CASE,
                      scheduler_task_id=task_id, node=item['node'], uid=1004, gid=1008)
        body = json.dumps(wanted).encode('utf-8')
        value = dict(task_id=task_id, node=item['node'], original_exit_code=0, original_exit_token_matches=True,
                     bytes=len(body), data_base64=base64.b64encode(body).decode('ascii'))
        with ExitStack() as stack:
            saved, session, factory, cli, _ = self.patched(stack, rows, SimpleNamespace(
                returncode=0, stdout=json.dumps(value), stderr=''))
            queue = stack.enter_context(patch.object(control.records, 'exact_queue_records', return_value={task_id: task}))
            mkdir = stack.enter_context(patch.object(Path, 'mkdir'))
            writer = stack.enter_context(patch.object(Path, 'open', mock_open()))
            stack.enter_context(patch.object(Path, 'read_bytes', return_value=body))
            rows[receipt_path] = dict(receipt, case='eea_l0')
            with self.assertRaisesRegex(RuntimeError, 'receipt differs'):
                control.collect()
            factory.assert_not_called()
            queue.assert_not_called()
            rows[receipt_path] = receipt
            result = control.collect()
            self.assertEqual(result['case'], control.CASE)
            self.assertEqual(result['task_id'], task_id)
            self.assertFalse(result['scientific_acceptance'])
            self.assertTrue(result['first_copy_bytes_compared'])
            self.assertEqual([r[0] for r in saved], ['readback_intent', 'readback_result', 'first_copy'])
            factory.assert_called_once()
            session.node.assert_called_once()
            mkdir.assert_called_once_with(parents=True)
            writer.assert_called_once_with('xb')
            writer().write.assert_called_once_with(body)
            cli.assert_not_called()


if __name__ == '__main__':
    unittest.main()
