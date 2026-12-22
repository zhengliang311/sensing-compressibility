"""New fixed continuation contracts; all files, Sessions and CLI calls are mocked."""
import copy
from contextlib import ExitStack, redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/revision'))
import continue_stage2_epa_l2_k0218_p016_once_20261205_r1 as m


class MemoryFixture:
    def __enter__(self):
        self.stack = ExitStack()
        enter = self.stack.enter_context
        self.local, self.base = Path('/project'), Path('/project/logs/new')
        self.old = Path('/project/logs/original.' + m.BATCH)
        for owner, name, value in ((m, 'LOCAL', self.local), (m, 'BASE', self.base),
                (m, 'PREVIOUS_BASE', self.old), (m.original, 'BASE', Path('/project/logs/original')),
                (m.records, 'STATE', Path('/state')), (m.records, 'CLI', 'original-scheduler'),
                (m.worker, 'PYTHON', Path('/runtime/python')), (m.worker, 'SNAPSHOT', Path('/snapshot'))):
            enter(patch.object(owner, name, value))
        self.item = dict(batch=m.BATCH, node=m.NODE, case='L2__full_training', cmd='original fixed worker',
            cwd='/remote/project', output='/remote/original-output', signature='original/' + m.BATCH,
            cpu_cores=1, ram_mb=4096, allowed_nodes=[m.NODE], max_auto_retry=0)
        self.plan = dict(batch_rows=[[m.BATCH, 218, 32]])
        self.docs = {
            m.AUTHORITY: dict(state='HUMAN_AUTHORIZED_SINGLE_K0218_P016_AFTER_ORIGINAL_STATE_ACCESS',
                batch=m.BATCH, node=m.NODE, prior_consumed_identity_remains_consumed=True,
                original_state_access_required=True, future_read=False),
            m.REVIEW: dict(independent='PASS', reviewed_controller=m.CONTROLLER),
            m.FAILURE: dict(state='FINAL80_FIRST_ITEM_LOCAL_STATE_PERMISSION_FAILURE_BEFORE_TASK_CREATION',
                main='PASS_FAILURE_STAGE_AND_STOP_BOUNDARY_QUALIFICATION', first_item=dict(batch=m.BATCH,
                    node=m.NODE, budget=218, owners=32, original_cli_invoked=True, cli_exit=1,
                    receipt_created=False, task_created_by_this_attempt=False)),
            m.FAILURE_REVIEW: dict(independent='PASS', batch=m.BATCH, node=m.NODE,
                local_submission_failure=dict(original_cli_exit=1, original_cli_stdout_empty=True,
                    own_task_creation_reached=False, own_queue_append_or_save_reached=False, receipt_present=False)),
            m.STATE_ACCESS: dict(state='ORIGINAL_SCHEDULEURM_STATE_ACCESS_CONFIRMED',
                state_directory=str(m.records.STATE), existing_lock_open_readwrite=True,
                acl_or_config_changed=False, granted_for_new_single_continuation=True),
            'logs/original.source.prepared.json': {'installed': 'unchanged'},
        }
        self.files, self.events = {}, []
        old_records = dict(submission_intent=dict(self.item, state='CONSUMED_BEFORE_SOLE_L2_OWNER_BLOCK_NODE_ADMISSION'),
            submission_result=dict(returncode=1, stdout='', stderr='state_lock path.touch() PermissionError state/.lock'),
            visibility={'retained': True}, fresh_admission={'historical_only': True})
        old_records['submit.disposition'] = dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',
            error_type='RuntimeError', error='sole L2 owner batch submission unconfirmed; no replay')
        for label, value in old_records.items():
            path = Path(str(self.old) + '.' + label + '.json')
            self.files[str(path)] = value
            self.docs[path.relative_to(self.local).as_posix()] = value
        self.old_snapshot = copy.deepcopy(self.files)
        self.read = lambda path: copy.deepcopy(self.docs[Path(path).as_posix()])
        real_requirements, real_access = m.requirements, m.require_state_access
        self.requirements = lambda: real_requirements(self.read)
        enter(patch.object(m, 'requirements', side_effect=self.requirements))
        self.access = enter(patch.object(m, 'require_state_access', side_effect=lambda: real_access(self.read)))
        enter(patch.object(m.original, 'read', side_effect=self.read))
        enter(patch.object(m.original, 'require_reviews', return_value=self.plan))
        enter(patch.object(m.original, 'descriptor', return_value=self.item))
        enter(patch.object(Path, 'cwd', return_value=self.local))
        enter(patch.object(Path, 'exists', autospec=True, side_effect=lambda path: str(path) in self.files))
        fixture = self
        class Publication(io.StringIO):
            def __exit__(stream, *args):
                fixture.files[str(m.previous_path('receipt'))] = json.loads(stream.getvalue())
                stream.close()
        def opening(path, mode='r', **kwargs):
            assert path == m.previous_path('receipt') and mode == 'x'
            if str(path) in self.files:
                raise FileExistsError(str(path))
            return Publication()
        enter(patch.object(Path, 'open', autospec=True, side_effect=opening))
        def save(label, value):
            path = str(self.base) + '.' + label + '.json'
            if path in self.files:
                raise FileExistsError(path)
            self.events.append(label)
            self.files[path] = copy.deepcopy(value)
        enter(patch.object(m, 'save', side_effect=save))
        enter(patch.object(m.original, 'queue_audit', return_value={'capacity_reserved': False}))
        enter(patch.object(m.records, 'queue_tasks', return_value=[]))
        enter(patch.object(m.original, 'members', return_value=(b'not-installed', [{'name': 'existing', 'bytes': 7}])))
        enter(patch.object(m.original, 'prepared', return_value={'installed': 'unchanged'}))
        enter(patch.object(m.worker, 'source_inputs', return_value={'input': {'path': '/fixed/input'}}))
        enter(patch.object(m.worker, 'source_bindings_expected', return_value={'existing': '/fixed/source'}))
        enter(patch.object(m.original.protocol, 'keys', return_value='mock-keys'))
        enter(patch.object(m.access.transport, 'python_command', return_value='fixed unchanged admission'))
        self.facts = dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node=m.NODE, case=self.item['case'],
            uid=1004, gid=1008, runtime=dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1'),
            source_bindings={'existing': '/fixed/source'}, resource_ready=True, arrays_read=False,
            scientific_execution=False, capacity_reserved=False,
            inputs=[dict(role='input', path='/fixed/input', ready=True), dict(role='runtime', path='/runtime/python', ready=True)],
            captured_epoch=1, mem_available_kib=123456789, affinity_cpu_count=192, load1m=1.0)
        self.session = SimpleNamespace(selected_gateway='GPU2')
        self.node = enter(patch.object(self.session, 'node', create=True,
            side_effect=lambda *a, **kw: SimpleNamespace(returncode=0, stdout=json.dumps(self.facts), stderr='')))
        self.session_factory = enter(patch.object(m.access, 'KeyObservationSession'))
        self.session_factory.return_value.__enter__.return_value = self.session
        self.cli = enter(patch.object(m.subprocess, 'run', return_value=SimpleNamespace(returncode=0, stdout='submitted t55555\n', stderr='')))
        enter(patch.object(m.records, 'exact_queue_records', return_value={'t55555': {'id': 't55555'}}))
        self.row_check = enter(patch.object(m.original, 'check_row'))
        enter(patch.dict(os.environ, {name: 'mock-only' for name in m.access.PASSWORD_ENVIRONMENTS}))
        self.output = enter(redirect_stdout(io.StringIO()))
        return self

    def __exit__(self, *args):
        return self.stack.__exit__(*args)

    def assert_old_preserved(self, test):
        for key, value in self.old_snapshot.items():
            test.assertEqual(self.files[key], value)


class ContinuationContracts(unittest.TestCase):
    def test_default_prepare_does_not_access_session_cli_or_write(self):
        with MemoryFixture() as f:
            self.assertEqual(m.main([]), 0)
            self.assertEqual(json.loads(f.output.getvalue())['remote_requests'], 0)
            f.access.assert_not_called(); f.session_factory.assert_not_called(); f.cli.assert_not_called()
            self.assertEqual(f.events, [])
            self.assertTrue(all(name not in os.environ for name in m.access.PASSWORD_ENVIRONMENTS))

    def test_new_authority_failure_identity_and_absent_original_receipt_required(self):
        mutations = [lambda f: f.docs[m.AUTHORITY].update(original_state_access_required=False),
            lambda f: f.docs[m.REVIEW].update(reviewed_controller='retired/other.py'),
            lambda f: f.docs[m.FAILURE]['first_item'].update(task_created_by_this_attempt=True),
            lambda f: f.docs[m.FAILURE_REVIEW]['local_submission_failure'].update(own_queue_append_or_save_reached=True),
            lambda f: f.docs[m.previous_path('submission_result').relative_to(m.LOCAL).as_posix()].update(returncode=0),
            lambda f: f.files.update({str(m.previous_path('receipt')): {'appeared': True}})]
        for mutate in mutations:
            with self.subTest(mutation=mutate), MemoryFixture() as f:
                mutate(f)
                with self.assertRaises(RuntimeError): f.requirements()
                f.session_factory.assert_not_called(); f.cli.assert_not_called()
                self.assertEqual(f.events, [])

    def test_actual_requires_recorded_original_state_access_before_intent(self):
        with MemoryFixture() as f:
            f.docs[m.STATE_ACCESS]['existing_lock_open_readwrite'] = False
            self.assertEqual(m.main(['--submit']), 2)
            self.assertEqual(f.events, ['submit.disposition'])
            f.session_factory.assert_not_called(); f.cli.assert_not_called()
            self.assertTrue(all(name not in os.environ for name in m.access.PASSWORD_ENVIRONMENTS))
            f.assert_old_preserved(self)

    def test_one_success_preserves_old_records_and_publishes_original_receipt_once(self):
        with MemoryFixture() as f:
            self.assertEqual(m.main(['--submit']), 0)
            self.assertEqual(f.events, ['submission_intent', 'visibility', 'fresh_admission', 'submission_result',
                                        'receipt', 'collection_binding', 'submit.disposition'])
            f.node.assert_called_once_with(m.NODE, 'fixed unchanged admission', timeout=45)
            self.assertEqual(f.cli.call_count, 1)
            argv, kwargs = f.cli.call_args.args[0], f.cli.call_args.kwargs
            for option, value in (('--allowed-node', m.NODE), ('--cpu', '1'), ('--ram-mb', '4096'), ('--max-auto-retry', '0')):
                self.assertEqual(argv[argv.index(option) + 1], value)
            self.assertEqual(kwargs['env']['SCHEDULEURM_STATE_DIR'], str(m.records.STATE))
            self.assertTrue(all(name not in kwargs['env'] and name not in os.environ for name in m.access.PASSWORD_ENVIRONMENTS))
            receipt = f.files[str(m.previous_path('receipt'))]
            self.assertEqual(receipt, dict(f.item, state=m.original.SUBMITTED, task_id='t55555', result_sync=False, scientific_acceptance=False))
            before = copy.deepcopy(f.files)
            self.assertEqual(m.main(['--submit']), 2)
            self.assertEqual(f.files, before); self.assertEqual(f.cli.call_count, 1)
            f.assert_old_preserved(self)

    def test_failed_admission_or_cli_is_retained_and_never_publishes_receipt(self):
        for cause in ('request', 'runtime', 'permission', 'timeout'):
            with self.subTest(cause=cause), MemoryFixture() as f:
                if cause == 'request': f.node.side_effect = lambda *a, **kw: SimpleNamespace(returncode=1, stdout='bounded', stderr='failed')
                if cause == 'runtime': f.facts['runtime']['numpy'] = 'wrong'
                if cause == 'permission': f.cli.return_value = SimpleNamespace(returncode=1, stdout='', stderr='PermissionError state/.lock')
                if cause == 'timeout': f.cli.side_effect = m.subprocess.TimeoutExpired('original-scheduler', 60)
                self.assertEqual(m.main(['--submit']), 2)
                self.assertNotIn(str(m.previous_path('receipt')), f.files)
                self.assertNotIn('receipt', f.events)
                self.assertEqual(f.node.call_count, 1)
                self.assertEqual(f.cli.call_count, 0 if cause in ('request', 'runtime') else 1)
                self.assertIn('visibility', f.events)
                if cause in ('permission', 'timeout'): self.assertIn('submission_result', f.events)
                self.assertTrue(all(name not in os.environ for name in m.access.PASSWORD_ENVIRONMENTS))
                f.assert_old_preserved(self)


if __name__ == '__main__':
    unittest.main()
