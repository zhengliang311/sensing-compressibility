"""First local-only mocks for the sole seq17 comparison and bounded readback."""
import base64
import contextlib
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts.revision import readback_stage1_v10k_seq17_replacement_tree_once_20261020_r3 as reader
dispatch = reader.dispatch


def fixture():
    config = dispatch.definition()
    original = dispatch.task(dispatch.NODES)
    prepared = dict(state='SEQ17_COMPARISON_PREPARED_NOT_SUBMITTED', tasks=[original], source_binding=config)
    receipt = dict(original, state='SEQ17_COMPARISON_SUBMITTED_NOT_ACCEPTED', task_id='t80017', scientific_acceptance=False)
    task = dict(id=receipt['task_id'], signature=original['signature'], cwd=dispatch.ROOT, cmd=original['command'],
        status='done', node='node001', exit_status_path='/mock/exit', exit_status_token='mock_launch', log_path='/mock/log')
    return config, prepared, receipt, task


def remote_source(expected, files, *, code=0, actual_token='mock_launch'):
    contents = dict(files, **{'/mock/exit': (str(code) + '\t2026-10-20T00:00:00Z\t' + actual_token + '\n').encode()})
    def original_open(path, mode):
        if path.as_posix() not in contents: raise FileNotFoundError(path.as_posix())
        return io.BytesIO(contents[path.as_posix()])
    args = ['mock_scope', 'node001', 't80017', '/mock/exit', 'mock_launch', '/mock/log', dispatch.OUTPUT, json.dumps(expected)]
    captured = io.StringIO()
    with patch.object(sys, 'argv', args), patch.object(socket, 'gethostname', return_value='node001'), \
            patch.object(os, 'getuid', return_value=1004, create=True), patch.object(os, 'getgid', return_value=1008, create=True), \
            patch.object(Path, 'open', original_open), contextlib.redirect_stdout(captured):
        exec(compile(reader.SOURCE, 'new_seq17_readback_scope', 'exec'), {})
    return json.loads(captured.getvalue())


class Seq17ControlIOTests(unittest.TestCase):
    def test_fixed_known_parent_size_mismatch_stops_remote_and_local_metadata(self):
        config = dispatch.definition()
        record = config['files']['parent_json']
        args = ['mock_scope', 'node001', dispatch.SNAPSHOT, dispatch.OUTPUT, dispatch.PYTHON,
                dispatch.OLD_COMPARISON, '[]', json.dumps({'parent_json': record})]
        with patch.object(sys, 'argv', args), patch.object(socket, 'gethostname', return_value='node001'), \
                patch.object(os, 'getuid', return_value=1004, create=True), patch.object(os, 'getgid', return_value=1008, create=True), \
                patch.object(os, 'access', return_value=True), patch.object(Path, 'is_file', return_value=True), \
                patch.object(Path, 'stat', return_value=SimpleNamespace(st_size=record['existing_observed_size'] + 1)):
            with self.assertRaisesRegex(RuntimeError, 'fixed known original scalar size differs: parent_json'):
                exec(compile(dispatch.VISIBILITY, 'new_seq17_size_visibility_scope', 'exec'), {})
        inventory = [dict(name=name, bytes=1) for name in dispatch.NAMES]
        installed = dict(state='SEQ17_NEW_WORKER_CONFIG_INSTALLED_ONLY', members=inventory, first_copy_bytes_compared=True)
        observed = [dict(role=role, path=item['path'], max_bytes=item['max_bytes'],
                         bytes=item.get('existing_observed_size', 100)) for role, item in config['files'].items()]
        next(row for row in observed if row['role'] == 'parent_json')['bytes'] += 1
        facts = dict(state='SEQ17_SCALAR_DEPENDENCIES_VISIBLE_ONLY', node='node001', uid=1004, gid=1008, inputs=observed,
                     arrays_read=False, old_input_hashes_recomputed=False, runtime_reimported=False, scientific_execution=False)
        stream = SimpleNamespace(read=lambda limit: b'', channel=SimpleNamespace(recv_exit_status=lambda: 0))
        writer = SimpleNamespace(write=lambda value: None, flush=lambda: None, close=lambda: None,
                                 channel=SimpleNamespace(shutdown_write=lambda: None))
        class Session:
            selected_gateway = 'mock_gateway'
            hpc = SimpleNamespace(exec_command=lambda *a, **k: (writer, stream, stream))
            calls = 0
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def node(self, *args, **kwargs):
                self.calls += 1
                return SimpleNamespace(returncode=0, stdout='', stderr='')
        session = Session()
        with patch.object(dispatch, 'definition', return_value=config), patch.object(dispatch, 'require_new_family'), \
                patch.object(dispatch, 'source_batch', return_value=(b'[]', inventory)), patch.object(dispatch, 'save'), \
                patch.object(dispatch, 'retain', side_effect=[installed, facts]), \
                patch.object(dispatch.transport, 'python_command', return_value='mock_command'), \
                patch.object(dispatch, 'KeyObservationSession', return_value=session):
            with self.assertRaisesRegex(RuntimeError, 'scalar metadata visibility scope differs'): dispatch.prepare()
        self.assertEqual(session.calls, 1)

    def test_exact_two_new_members_ten_scalar_bounds_and_fixed_single_task(self):
        config = dispatch.definition()
        wire, inventory = dispatch.source_batch()
        self.assertEqual([item['name'] for item in inventory], list(dispatch.NAMES))
        self.assertLess(len(wire), 131072)
        self.assertEqual(len(config['files']), 10)
        self.assertEqual(set(dispatch.worker().input_paths(config)),
                         {dispatch.PYTHON, dispatch.OLD_COMPARISON, *[record['path'] for record in config['files'].values()]})
        item = dispatch.task(dispatch.NODES)
        self.assertIn('timeout 300s env', item['command'])
        self.assertTrue(item['command'].endswith('--write'))
        self.assertNotIn('--case', item['command'])
        self.assertEqual((item['cpu_cores'], item['ram_mib'], item['max_auto_retry'], item['result_sync']), (1, 1024, 0, False))
        self.assertEqual(item['allowed_nodes'], list(dispatch.NODES))

    def test_prepare_one_session_six_metadata_probes_and_raw_result_before_parse(self):
        config = dispatch.definition()
        inventory = [dict(name=name, bytes=1) for name in dispatch.NAMES]
        installed = json.dumps(dict(state='SEQ17_NEW_WORKER_CONFIG_INSTALLED_ONLY', members=inventory,
            first_copy_bytes_compared=True)).encode()
        labels = []
        class Input:
            channel = SimpleNamespace(shutdown_write=lambda: None)
            def write(self, value): labels.append('wire')
            def flush(self): pass
            def close(self): pass
        class Output:
            channel = SimpleNamespace(recv_exit_status=lambda: 0)
            def read(self, limit): return installed
        class Error:
            def read(self, limit): return b''
        class Session:
            selected_gateway = 'mock_gateway'
            malformed = False
            def __init__(self):
                self.calls = []
                self.hpc = SimpleNamespace(exec_command=lambda *a, **k: (Input(), Output(), Error()))
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def node(self, node, command, **kwargs):
                self.calls.append(node)
                observed = [dict(role=role, path=record['path'], max_bytes=record['max_bytes'], bytes=record.get('existing_observed_size', 100))
                            for role, record in config['files'].items()]
                facts = dict(state='SEQ17_SCALAR_DEPENDENCIES_VISIBLE_ONLY', node=node, uid=1004, gid=1008,
                    inputs=observed, arrays_read=False, old_input_hashes_recomputed=False, runtime_reimported=False,
                    scientific_execution=False, resource_ready_at_capture=True)
                return SimpleNamespace(returncode=0, stderr='', stdout='{' if self.malformed else json.dumps(facts))
        for malformed in (False, True):
            labels.clear()
            session = Session(); session.malformed = malformed
            with patch.object(dispatch, 'definition', return_value=config), patch.object(dispatch, 'require_new_family'), \
                    patch.object(dispatch, 'source_batch', return_value=(b'[]', inventory)), \
                    patch.object(dispatch, 'save', side_effect=lambda label, value: labels.append(label)), \
                    patch.object(dispatch.transport, 'python_command', return_value='mock_command'), \
                    patch.object(dispatch, 'KeyObservationSession', return_value=session) as sessions:
                if malformed:
                    with self.assertRaises(json.JSONDecodeError): dispatch.prepare()
                    self.assertEqual(session.calls, ['node001'])
                    self.assertEqual(labels[-1], 'prepared_node001')
                else:
                    self.assertEqual(dispatch.prepare()['tasks'], 1)
                    self.assertEqual(session.calls, list(dispatch.NODES))
                    self.assertLess(labels.index('installation_intent'), labels.index('wire'))
                sessions.assert_called_once()

    def test_sole_submit_timeout_is_retained_without_retry(self):
        config, prepared, _, _ = fixture()
        labels = []
        with patch.object(dispatch, 'definition', return_value=config), patch.object(dispatch, 'load', return_value=prepared), \
                patch.object(dispatch, 'require_new_family'), patch.object(dispatch, 'save', side_effect=lambda label, value: labels.append(label)), \
                patch.object(dispatch.subprocess, 'run', side_effect=subprocess.TimeoutExpired('mock', 60)) as cli:
            with self.assertRaisesRegex(RuntimeError, 'uncertain'): dispatch.submit()
        cli.assert_called_once()
        self.assertEqual(labels, ['submission_intent', 'submission_result'])
        self.assertEqual(cli.call_args.kwargs['env']['SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS'], '0')
        self.assertFalse(any(name in cli.call_args.kwargs['env'] for name in dispatch.PASSWORD_ENVIRONMENTS))

    def test_actual_receipt_and_queue_binding_terminal_before_session(self):
        config, prepared, receipt, task = fixture()
        def load(label): return prepared if label == 'prepared' else [receipt]
        with patch.object(dispatch, 'definition', return_value=config), patch.object(dispatch, 'load', side_effect=load), \
                patch.object(dispatch.records, 'exact_queue_records', return_value={task['id']: task}):
            self.assertEqual(reader.candidates()[1]['id'], 't80017')
            task['status'] = 'running'
            self.assertIsNone(reader.candidates())
            task['cmd'] += ' wrong'
            with self.assertRaisesRegex(RuntimeError, 'queue task/signature/cwd/command'): reader.candidates()
        with patch.object(reader, 'candidates', return_value=None), patch.object(reader, 'DESTINATION', Path('unused_mock_seq17')), \
                patch.object(dispatch, 'KeyObservationSession', side_effect=AssertionError('early Session')), \
                patch.object(reader, 'save', side_effect=AssertionError('early intent')):
            self.assertEqual(reader.run()['state'], 'SEQ17_TASK_NOT_TERMINAL_NO_SESSION')

    def test_false_comparison_is_captured_and_first_copied_as_finished_not_accepted(self):
        config, _, receipt, task = fixture()
        expected = reader.expected_complete(task, config)
        body = json.dumps(dict(expected, comparison_passed=False, comparison=dict(disposition='SCALAR_DISAGREEMENT_HOLD'))).encode()
        body += b' ' * (reader.MAX_FILE_BYTES - len(body))
        observed = remote_source(expected, {dispatch.OUTPUT + '/complete.json': body})
        observed['remote_path'] = receipt['output'] + '/complete.json'  # The production source runs on Linux.
        self.assertFalse(observed['comparison_passed'])
        self.assertEqual(base64.b64decode(observed['data_base64']), body)
        writes, labels = [], []
        class File:
            def open(self, mode):
                if mode != 'xb': raise AssertionError(mode)
                return self
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def write(self, value): writes.append(value)
            def read_bytes(self): return b''.join(writes)
            def relative_to(self, root): return Path('mock_originals/complete.json')
        class Destination:
            def exists(self): return False
            def mkdir(self): pass
            def __truediv__(self, name): return File()
        class Session:
            selected_gateway = 'mock_gateway'
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def node(self, *args, **kwargs): return SimpleNamespace(returncode=0, stderr='', stdout=json.dumps(observed))
        with patch.object(reader, 'candidates', return_value=(receipt, task, config)), patch.object(reader, 'DESTINATION', Destination()), \
                patch.object(reader, 'save', side_effect=lambda label, value: labels.append(label)), \
                patch.object(dispatch, 'KeyObservationSession', return_value=Session()):
            result = reader.run()
        self.assertFalse(result['comparison_passed'])
        self.assertFalse(result['scientific_acceptance'])
        self.assertTrue(result['first_copy_bytes_compared'])
        self.assertEqual(labels, ['intent', 'result', 'disposition'])
        self.assertEqual(writes, [body])

    def test_exit_token_first_four_kib_failure_tail_bounds_and_main_cleanup(self):
        tail = b'F' * 4096
        failed = remote_source({}, {'/mock/log': b'old' * 2000 + tail}, code=1)
        self.assertEqual(failed['log_tail'], tail.decode())
        self.assertNotIn('data_base64', failed)
        with self.assertRaisesRegex(RuntimeError, 'launch token'):
            remote_source({}, {}, code=1, actual_token='different_mock_launch')
        with self.assertRaisesRegex(RuntimeError, 'oversized'):
            remote_source({}, {dispatch.OUTPUT + '/complete.json': b' ' * 65537})
        for module, args, action in ((dispatch, ['prepare'], 'prepare'), (reader, ['--execute'], 'run')):
            with patch.dict(os.environ, {name: 'synthetic_unit_value' for name in dispatch.PASSWORD_ENVIRONMENTS}), \
                    patch.object(module, action, side_effect=RuntimeError('mock failure')), patch.object(module, 'save'), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(module.main(args), 2)
                self.assertTrue(all(name not in os.environ for name in dispatch.PASSWORD_ENVIRONMENTS))


if __name__ == '__main__':
    unittest.main()
