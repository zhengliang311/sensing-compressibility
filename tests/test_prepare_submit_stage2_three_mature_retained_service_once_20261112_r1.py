"""FIRST3 new controller interfaces; all Session/CLI/copy effects are mocked."""
import base64
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, mock_open, patch

from scripts.revision import prepare_submit_stage2_three_mature_retained_service_once_20261112_r1 as control


class ThreeMatureServiceController(unittest.TestCase):
    def test_source_pair_fixed_cases_and_missing_review_stops_before_session(self):
        wire, inventory = control.members()
        rows = json.loads(wire)
        self.assertEqual([r['name'] for r in rows], [control.NAME + '.py', control.NAME + '.json'])
        self.assertEqual(inventory, [dict(name=r['name'], bytes=len(base64.b64decode(r['body_b64']))) for r in rows])
        self.assertEqual(json.loads(base64.b64decode(rows[1]['body_b64'])), control.worker.binding_definition())
        self.assertIn('source_bindings=worker.load_math()', control.NODE)
        self.assertIn('source_bindings=source_bindings', control.NODE)
        items = [control.descriptor(case, 'node002') for case in control.worker.CASES]
        self.assertEqual(len(items), 3)
        self.assertEqual(len({r['signature'] for r in items}), 3)
        self.assertEqual(len({r['output'] for r in items}), 3)
        for item in items:
            self.assertEqual((item['max_auto_retry'], item['result_sync']), (0, False))
            self.assertEqual(control.queue_binding(item)['allowed_nodes'], ['node002'])
            self.assertNotIn('\\', item['command'])
            self.assertIn('--case ' + item['case'] + ' --write', item['command'])
            self.assertIn('PYTHONNOUSERSITE=1', item['command'])
            self.assertEqual(control.inputs_for(item['case'])['runtime'],
                             dict(path=control.worker.PYTHON.as_posix(), kind='runtime'))
        with self.assertRaises(ValueError):
            control.descriptor(next(iter(control.worker.CASES)), 'cpu1')
        with patch.object(control, 'read', return_value={}), patch.object(control, 'save') as save, \
                patch.object(control.access, 'KeyObservationSession') as session, \
                patch.object(control.subprocess, 'run') as cli:
            with self.assertRaisesRegex(RuntimeError, 'independent reviews'):
                control.prepare()
            save.assert_not_called()
            session.assert_not_called()
            cli.assert_not_called()

    def test_failed_or_incomplete_admission_retained_no_later_cli(self):
        case, node = next(iter(control.worker.CASES)), 'node002'
        inputs = control.inputs_for(case)
        wire, inventory = control.members()
        incomplete = dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node=node, case=case,
            uid=1004, gid=1008, resource_ready=True, arrays_read=False, scientific_execution=False,
            capacity_reserved=False, captured_epoch=1,
            source_bindings={key: (control.worker.NUMERICAL_SNAPSHOT / 'scripts/revision' / (name + '.py')).as_posix()
                             for key, name in control.worker.MODULE_NAMES.items()},
            runtime=dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1'), inputs=[])
        replies = [
            SimpleNamespace(returncode=1, stdout='retained partial output', stderr='node request failed'),
            SimpleNamespace(returncode=0, stdout=json.dumps(incomplete), stderr='')]
        for reply in replies:
            with self.subTest(returncode=reply.returncode):
                session = MagicMock()
                session.selected_gateway = 'GPU1'
                session.node.return_value = reply
                factory = MagicMock()
                factory.return_value.__enter__.return_value = session
                saved = []
                with patch.object(control, 'require_reviews'), \
                        patch.object(control, 'members', return_value=(wire, inventory)), \
                        patch.object(control, 'read', return_value=control.prepared_record(inventory)), \
                        patch.object(control, 'inputs_for', return_value=inputs), \
                        patch.object(control, 'save', side_effect=lambda label, value: saved.append((label, value))), \
                        patch.object(control.records, 'queue_tasks', return_value=[]), \
                        patch.object(Path, 'exists', return_value=False), \
                        patch.object(control.access, 'KeyObservationSession', factory), \
                        patch.object(control.subprocess, 'run') as cli:
                    with self.assertRaises(RuntimeError):
                        control.submit(case, node)
                    self.assertEqual([label for label, _ in saved],
                                     [case + '.submission_intent', case + '.visibility'])
                    self.assertEqual(saved[-1][1], dict(selected_gateway='GPU1', returncode=reply.returncode,
                                                        stdout=reply.stdout, stderr=reply.stderr))
                    factory.assert_called_once()
                    session.node.assert_called_once()
                    cli.assert_not_called()

    def test_deferred_terminal_requires_real_exit_then_only_small_exclusive_copy(self):
        case, node, task_id = next(iter(control.worker.CASES)), 'node002', 't900001'
        item = control.descriptor(case, node)
        receipt = dict(item, state='FIXED_GUIDANCE_SERVICE_SUBMITTED_NOT_ACCEPTED', task_id=task_id,
                       scientific_acceptance=False)
        task = dict(control.queue_binding(item), id=task_id, status='running', node=node,
            terminal_transition_deferred=True, backend_finished_at=1.0, exit_code=0,
            exit_status_token='synthetic-token', exit_status_path='/tmp/scheduleurm_exit_' + task_id + '_test',
            log_path='/tmp/sched_' + task_id + '.log')
        wanted = dict(schema=control.NAME, state=control.STATE, case=case, scheduler_task_id=task_id,
                      node=node, uid=1004, gid=1008)
        body = json.dumps(wanted).encode('utf-8')
        result = dict(task_id=task_id, node=node, original_exit_code=0, original_exit_token_matches=True,
                      bytes=len(body), data_base64=base64.b64encode(body).decode('ascii'))
        session = MagicMock()
        session.selected_gateway = 'GPU1'
        session.node.return_value = SimpleNamespace(returncode=0, stdout=json.dumps(result), stderr='')
        factory = MagicMock()
        factory.return_value.__enter__.return_value = session
        writer = mock_open()
        saved = []
        with patch.object(control, 'require_reviews'), patch.object(control, 'read', return_value=receipt), \
                patch.object(control.records, 'exact_queue_records') as queue, \
                patch.object(control, 'save', side_effect=lambda label, value: saved.append((label, value))), \
                patch.object(control.access, 'KeyObservationSession', factory), \
                patch.object(control.subprocess, 'run') as cli, \
                patch.object(Path, 'mkdir') as mkdir, patch.object(Path, 'open', writer), \
                patch.object(Path, 'read_bytes', return_value=body):
            queue.return_value = {task_id: dict(task, backend_finished_at=None)}
            self.assertEqual(control.collect(case)['state'], 'SERVICE_NOT_TERMINAL_NO_SESSION')
            factory.assert_not_called()
            self.assertEqual(saved, [])
            queue.return_value = {task_id: dict(task, exit_status_token='')}
            with self.assertRaisesRegex(RuntimeError, 'terminal exit/token'):
                control.collect(case)
            factory.assert_not_called()
            queue.return_value = {task_id: task}
            report = control.collect(case)
            self.assertEqual(report['state'], 'SERVICE_ORIGINAL_FIRST_COPIED_PENDING_ACCEPTANCE')
            self.assertFalse(report['scientific_acceptance'])
            self.assertTrue(report['first_copy_bytes_compared'])
            self.assertEqual(report['original_bytes'], len(body))
            self.assertEqual([label for label, _ in saved],
                             [case + '.readback_intent', case + '.readback_result', case + '.first_copy'])
            session.node.assert_called_once()
            mkdir.assert_called_once_with(parents=True)
            writer.assert_called_once_with('xb')
            writer().write.assert_called_once_with(body)
            cli.assert_not_called()


if __name__ == '__main__':
    unittest.main()
