"""First peer-only control tests: fake Result/Session, no remote or key reads."""

import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.revision import observe_stage1_confirmed_19395_scheduler_key_once_20261015 as peer


def reply(*, complete=True, rc=0, text=None):
    payload = dict(
        job_id='19395', node='node005', sequence=17, phase='normal',
        run_id=peer.RUN_ID, prefix=peer.PREFIX, host='zndx', user='zhengliang01',
        uid=1004, gid=1008, capture_complete=complete,
        receipt=dict(slurm_job_id='19395', node='node005', sequence=17,
                     run_id=peer.RUN_ID, prefix=peer.PREFIX, interval=[0.95, 0.9625]),
    )
    return peer.transport.Result(json.dumps(payload) if text is None else text, 'retained stderr', rc)


class FakeSession:
    selected_gateway = 'GPU2'

    def __init__(self, result):
        self.result = result
        self.commands = []
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.closed = True

    def login(self, command):
        self.commands.append(command)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class PeerControlTests(unittest.TestCase):
    def test_only_original_19395_normal_source(self):
        session = FakeSession(reply())
        report, code = peer.observe_peer(lambda: session)
        source = json.loads(peer.SCOPE_PATH.read_text(encoding='utf-8'))['remote_source']
        self.assertEqual(session.commands, [peer.transport.python_command(
            source, 'normal', environment={'PYTHONDONTWRITEBYTECODE': '1'},
        )])
        self.assertEqual((code, report['capture_complete']), (0, True))
        self.assertEqual([item['job_id'] for item in report['jobs']], ['19395'])
        self.assertTrue(session.closed)
        self.assertFalse(report['scientific_acceptance'])

    def test_failure_or_incomplete_retains_result_and_never_repeats(self):
        for result in (reply(rc=1, text='failed bytes'), reply(text='invalid JSON'),
                       reply(complete=False), reply(text=json.dumps({'job_id': '19391'}))):
            with self.subTest(result=result):
                session = FakeSession(result)
                report, code = peer.observe_peer(lambda: session)
                self.assertEqual((code, len(session.commands), session.closed), (2, 1, True))
                self.assertEqual(report['jobs'][0]['remote_stdout'], result.stdout)
                self.assertEqual(report['jobs'][0]['remote_stderr'], result.stderr)
                self.assertEqual(report['jobs'][0]['remote_returncode'], result.returncode)

    def test_request_exception_has_no_reconnect(self):
        session = FakeSession(OSError('fake selected-session failure'))
        factory_calls = []
        def factory():
            factory_calls.append(True)
            return session
        report, code = peer.observe_peer(factory)
        self.assertEqual((code, len(factory_calls), len(session.commands)), (2, 1, 1))
        self.assertEqual(report['error_type'], 'OSError')

    def test_fixed_pair_reserved_before_session_and_consumption_stops_retry(self):
        with tempfile.TemporaryDirectory() as directory:
            intent, output = Path(directory) / 'intent.json', Path(directory) / 'output.json'
            calls = []
            def factory():
                self.assertTrue(intent.is_file())
                self.assertTrue(output.is_file())
                calls.append(True)
                return FakeSession(reply())
            with patch.object(peer, 'INTENT_PATH', intent), patch.object(peer, 'OUTPUT_PATH', output):
                self.assertEqual(peer.run_once({}, session_factory=factory)[1], 0)
                retained = output.read_bytes()
                self.assertEqual(peer.run_once({}, session_factory=factory)[0]['state'],
                                 'HOLD_ALREADY_CONSUMED_NO_SESSION')
                self.assertEqual(output.read_bytes(), retained)
            self.assertEqual(calls, [True])

    def test_occupied_output_consumes_intent_without_session_or_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            intent, output = Path(directory) / 'intent.json', Path(directory) / 'output.json'
            output.write_text('prior evidence', encoding='utf-8')
            with patch.object(peer, 'INTENT_PATH', intent), patch.object(peer, 'OUTPUT_PATH', output):
                with self.assertRaises(FileExistsError):
                    peer.run_once({}, session_factory=lambda: self.fail('Session must not start'))
            self.assertTrue(intent.is_file())
            self.assertEqual(output.read_text(encoding='utf-8'), 'prior evidence')

    def test_main_preserves_actual_exit_and_clears_all_four_passwords(self):
        argv = [value for flag in ('gpu2', 'gpu1', 'linux311', 'hpc')
                for value in ('--' + flag + '-identity-file', 'unused-key')]
        with patch.dict(os.environ, dict.fromkeys(peer.PASSWORD_ENVIRONMENTS, 'fake-secret')):
            with patch.object(peer, 'run_once', return_value=({'state': 'fake'}, 2)):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(peer.main(argv), 2)
                self.assertFalse(any(name in os.environ for name in peer.PASSWORD_ENVIRONMENTS))


if __name__ == '__main__':
    unittest.main()
