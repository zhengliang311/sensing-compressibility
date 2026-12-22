"""Synthetic control-task tests; no sockets, keys, Slurm or scientific arrays."""

import ast
import contextlib
import inspect
import io
import json
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

from scripts.revision import observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 as observer


ROOT = Path(__file__).resolve().parents[1]


def result(job='19391', node='node004', sequence=15, *, complete=True, rc=0, stdout=None):
    payload = dict(job_id=job, node=node, sequence=sequence, phase='normal', capture_complete=complete)
    return observer.transport.Result(json.dumps(payload) if stdout is None else stdout, 'retained stderr', rc)


class FakeSession:
    selected_gateway = 'GPU2'

    def __init__(self, replies):
        self.replies = list(replies)
        self.commands = []
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.closed = True

    def login(self, command):
        self.commands.append(command)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class NormalScopeTests(unittest.TestCase):
    def test_consumer_body_has_only_session_constructor_delta(self):
        accepted = json.loads((ROOT / 'logs/stage1_v10k_confirmed_19391_19395_normal_scope_accepted_20261011_0235_r1.json').read_text(encoding='utf-8'))
        original = ast.parse(accepted['consumer']).body
        start = next(i for i, node in enumerate(original) if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and node.targets[0].id == 'report')
        expected = original[start:-2]
        candidate = ast.parse(inspect.getsource(observer.observe_normal)).body[0].body[:-1]
        expected_try = next(node for node in expected if isinstance(node, ast.Try))
        expected_try.body[0].items[0].context_expr.func = ast.Name(id='session_factory', ctx=ast.Load())
        self.assertEqual(ast.dump(ast.Module(body=expected, type_ignores=[])), ast.dump(ast.Module(body=candidate, type_ignores=[])))
        original_targets = next(node.value for node in original if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and node.targets[0].id == 'targets')
        self.assertEqual(ast.literal_eval(original_targets), observer.targets)

    def test_two_original_normal_requests_in_order(self):
        session = FakeSession([result(), result('19395', 'node005', 17)])
        report, code = observer.observe_normal(lambda: session)
        self.assertEqual(code, 0)
        self.assertEqual([item['job_id'] for item in report['jobs']], ['19391', '19395'])
        expected = [observer.transport.python_command(json.loads((ROOT / target[0]).read_text(encoding='utf-8'))['remote_source'], 'normal', environment={'PYTHONDONTWRITEBYTECODE':'1'}) for target in observer.targets]
        self.assertEqual(session.commands, expected)
        self.assertTrue(session.closed)
        self.assertFalse(report['scientific_acceptance'])

    def test_nonzero_result_is_retained_before_second_request_stops(self):
        session = FakeSession([result(rc=1, stdout='exact failed output')])
        report, code = observer.observe_normal(lambda: session)
        self.assertEqual(code, 2)
        self.assertEqual(len(session.commands), 1)
        self.assertEqual(report['jobs'][0]['remote_stdout'], 'exact failed output')
        self.assertEqual(report['jobs'][0]['remote_stderr'], 'retained stderr')
        self.assertEqual(report['jobs'][0]['remote_returncode'], 1)

    def test_invalid_json_is_retained_and_stops(self):
        session = FakeSession([result(stdout='invalid retained JSON')])
        report, code = observer.observe_normal(lambda: session)
        self.assertEqual((code, len(session.commands)), (2, 1))
        self.assertEqual(report['jobs'][0]['remote_stdout'], 'invalid retained JSON')

    def test_terminal_incomplete_capture_keeps_strict_stop(self):
        session = FakeSession([result(complete=False)])
        report, code = observer.observe_normal(lambda: session)
        self.assertEqual((code, len(session.commands)), (2, 1))
        self.assertFalse(report['jobs'][0]['observation']['capture_complete'])

    def test_second_uncertain_request_retains_first_without_reconnect(self):
        session = FakeSession([result(), TimeoutError('synthetic selected-session uncertainty')])
        factory = MagicMock(return_value=session)
        report, code = observer.observe_normal(factory)
        self.assertEqual((code, len(session.commands), len(report['jobs'])), (2, 2, 1))
        factory.assert_called_once_with()
        self.assertEqual(report['jobs'][0]['remote_returncode'], 0)


class OnceIntentTests(unittest.TestCase):
    @contextlib.contextmanager
    def memory_files(self, initial=None):
        root = ROOT / 'logs'
        paths = {root / name for name in ('synthetic-once.intent.json', 'synthetic-output.json', 'synthetic-different-output.json')}
        files = dict(initial or {})
        original_open = Path.open

        class Capture(io.StringIO):
            def __init__(self, path):
                super().__init__()
                self.path = path

            def close(self):
                if not self.closed:
                    files[self.path] = self.getvalue()
                super().close()

        def open_file(path, mode='r', *args, **kwargs):
            if path not in paths:
                return original_open(path, mode, *args, **kwargs)
            self.assertEqual(mode, 'x')
            if path in files:
                raise FileExistsError(str(path))
            files[path] = ''
            return Capture(path)

        with patch.object(Path, 'open', open_file):
            yield root / 'synthetic-once.intent.json', root / 'synthetic-output.json', root / 'synthetic-different-output.json', files

    def test_relaunch_never_constructs_session_and_preserves_output(self):
        with self.memory_files() as (intent, output, _other, files):
            session = FakeSession([result(), result('19395', 'node005', 17)])
            first, code = observer.run_once(intent, output, {}, session_factory=lambda: session)
            self.assertEqual(code, 0)
            saved = files[output]
            factory = MagicMock(side_effect=AssertionError('consumed identity must not connect'))
            replay, code = observer.run_once(intent, output, {}, session_factory=factory)
            self.assertEqual(code, 2)
            self.assertEqual(replay['state'], 'HOLD_ALREADY_CONSUMED_NO_SESSION')
            factory.assert_not_called()
            self.assertEqual(files[output], saved)
            self.assertEqual(json.loads(saved), first)

    def test_connection_failure_consumes_intent_and_retains_report(self):
        with self.memory_files() as (intent, output, other, files):
            factory = MagicMock(side_effect=observer.transport.paramiko.AuthenticationException('synthetic rejection'))
            report, code = observer.run_once(intent, output, {}, session_factory=factory)
            self.assertEqual(code, 2)
            self.assertEqual(report['error_type'], 'AuthenticationException')
            self.assertEqual(json.loads(files[output]), report)
            retry_factory = MagicMock()
            observer.run_once(intent, other, {}, session_factory=retry_factory)
            retry_factory.assert_not_called()

    def test_existing_output_holds_after_consumption_without_session(self):
        with self.memory_files() as (intent, output, _other, files):
            files[output] = 'preserved existing evidence'
            factory = MagicMock()
            with self.assertRaises(FileExistsError):
                observer.run_once(intent, output, {}, session_factory=factory)
            factory.assert_not_called()
            self.assertIn(intent, files)
            self.assertEqual(files[output], 'preserved existing evidence')

    def test_main_cleans_all_password_environments_and_propagates_observer_exit(self):
        with patch.dict(observer.os.environ, {name: 'synthetic-not-a-secret' for name in observer.PASSWORD_ENVIRONMENTS}):
            with patch.object(observer, 'run_once', return_value=({'state':'synthetic hold'}, 2)):
                with contextlib.redirect_stdout(io.StringIO()):
                    code = observer.main(['--intent-path','a','--output-path','b','--gpu2-identity-file','c','--gpu1-identity-file','d','--linux311-identity-file','e','--hpc-identity-file','f'])
            self.assertEqual(code, 2)
            self.assertTrue(all(name not in observer.os.environ for name in observer.PASSWORD_ENVIRONMENTS))


class KeySessionTests(unittest.TestCase):
    def keys(self):
        return {name: Path(__file__).resolve() for name in observer.KEY_LABELS}

    def test_explicit_key_auth_retains_original_pin_and_timeouts(self):
        client = MagicMock()
        key = MagicMock()
        with patch.object(observer.transport.paramiko.PKey, 'from_path', return_value=key) as load:
            with patch.object(observer.transport.paramiko, 'SSHClient', return_value=client):
                observer.connect_key_client('synthetic-host', 23035, 'synthetic-user', Path(__file__).resolve(), label='gateway')
        load.assert_called_once_with(Path(__file__).resolve())
        policy = client.set_missing_host_key_policy.call_args.args[0]
        self.assertIsInstance(policy, observer.transport.PinnedHostKeyPolicy)
        self.assertEqual(policy.label, 'gateway')
        options = client.connect.call_args.kwargs
        self.assertEqual([options[name] for name in ('timeout','banner_timeout','auth_timeout')], [45,45,45])
        self.assertIs(options['pkey'], key)
        self.assertFalse(options['look_for_keys'])
        self.assertFalse(options['allow_agent'])
        self.assertIsNone(options['password'])

    def test_key_load_failure_is_terminal_before_socket(self):
        with patch.object(observer.transport.paramiko.PKey, 'from_path', side_effect=PermissionError('synthetic inaccessible key')):
            with patch.object(observer.transport.paramiko, 'SSHClient') as client:
                with self.assertRaises(observer.transport.paramiko.AuthenticationException):
                    observer.connect_key_client('synthetic-host', 23035, 'synthetic-user', Path(__file__).resolve(), label='gateway')
        client.assert_not_called()

    def test_transport_failure_allows_only_precommand_ordered_fallback(self):
        gateway, hpc = MagicMock(), MagicMock()
        gateway.get_transport.return_value.is_active.return_value = True
        hpc.get_transport.return_value.is_active.return_value = True
        with patch.object(observer, 'connect_key_client', side_effect=[OSError('synthetic GPU2 unavailable'), gateway, hpc]) as connect:
            session = observer.KeyObservationSession(self.keys())
        self.assertEqual(session.selected_gateway, 'GPU1')
        self.assertEqual([call.kwargs['label'] for call in connect.call_args_list], ['gateway', 'gpu1', 'hpc'])
        self.assertEqual(gateway.get_transport.return_value.open_channel.call_args.kwargs['timeout'], 45)
        session.__exit__()
        gateway.close.assert_called_once_with()
        hpc.close.assert_called_once_with()

    def test_authentication_rejection_never_tries_backup(self):
        error = observer.transport.paramiko.AuthenticationException('synthetic rejection')
        with patch.object(observer, 'connect_key_client', side_effect=error) as connect:
            with self.assertRaises(observer.transport.paramiko.AuthenticationException):
                observer.KeyObservationSession(self.keys())
        self.assertEqual(connect.call_count, 1)

    def test_missing_identity_stops_before_any_socket(self):
        with patch.object(observer, 'connect_key_client') as connect:
            with self.assertRaises(ValueError):
                observer.KeyObservationSession({'GPU2': Path(__file__).resolve()})
        connect.assert_not_called()


if __name__ == '__main__':
    unittest.main()
