"""First local-only mocks of the new eleven-task controller and small readback."""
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

from scripts.revision import readback_stage1b_all_single_layer_samek_once_20261020_r2 as reader

dispatch = reader.dispatch


def fixtures():
    config = dispatch.definition()
    tasks = [dispatch.task(case, list(dispatch.NODES)) for case in config['cases']]
    receipts = [dict(item, state='SINGLE_LAYER_TASK_SUBMITTED_NOT_ACCEPTED', task_id='t' + str(80000 + index),
        scientific_acceptance=False) for index, item in enumerate(tasks)]
    queue = {receipt['task_id']: dict(id=receipt['task_id'], signature=item['signature'], cwd=dispatch.ROOT,
        cmd=item['command'], status='done', node=dispatch.NODES[0], exit_status_path='/mock/' + receipt['task_id'] + '.exit',
        exit_status_token='mock_' + receipt['task_id'], log_path='/mock/' + receipt['task_id'] + '.log')
        for receipt, item in zip(receipts, tasks)}
    prepared = dict(state='ELEVEN_SINGLE_LAYER_TASKS_PREPARED_NOT_SUBMITTED', tasks=tasks, source_bindings=config)
    return config, receipts, prepared, queue


def execute_source(expected, files=None, *, code=0, token='mock_launch', actual_token='mock_launch'):
    exit_path, log_path, output = '/mock/exit', '/mock/log', '/mock/output'
    contents = dict(files or {})
    contents[exit_path] = (str(code) + '\t2026-10-20T00:00:00Z\t' + actual_token + '\n').encode()
    def original_open(path, mode):
        name = path.as_posix()
        if name not in contents:
            raise FileNotFoundError(name)
        return io.BytesIO(contents[name])
    args = ['mock_scope', 'node001', 't80000', str(exit_path), token, str(log_path), str(output),
            'epa_train2018_hold2019', json.dumps(expected)]
    captured = io.StringIO()
    with patch.object(sys, 'argv', args), patch.object(socket, 'gethostname', return_value='node001'), \
            patch.object(os, 'getuid', return_value=1004, create=True), patch.object(os, 'getgid', return_value=1008, create=True), \
            patch.object(Path, 'open', original_open), \
            contextlib.redirect_stdout(captured):
        exec(compile(reader.SOURCE, 'new_single_layer_readback_scope', 'exec'), {})
    return json.loads(captured.getvalue())


class SingleLayerControlIOTests(unittest.TestCase):
    def test_two_new_members_actual_input_paths_and_fixed_resource_commands(self):
        config = dispatch.definition()
        wire, inventory = dispatch.source_batch()
        self.assertEqual([item['name'] for item in inventory], list(dispatch.NAMES))
        self.assertLess(len(wire), 128 * 1024)
        self.assertEqual(len(config['cases']), 11)
        self.assertEqual([len(item['task_ids']) for item in dispatch.accepted_dependencies(config)], [8, 3])
        inputs = dispatch.needed_files(config)
        self.assertTrue(set(dispatch.OLD_SOURCES).issubset(inputs))
        self.assertTrue(all('\\' not in name for name in inputs))
        self.assertIn(str(dispatch.worker().PEMS_HELPER), inputs)
        for case in config['cases']:
            item = dispatch.task(case, dispatch.NODES)
            self.assertIn('timeout 7200s env', item['command'])
            self.assertEqual(item['allowed_nodes'], list(dispatch.NODES))
            self.assertEqual((item['cpu_cores'], item['ram_mib'], item['max_auto_retry'], item['result_sync']),
                             (1, 4096, 0, False))
            self.assertEqual(item['output'], str(dispatch.worker().paths_for(config, case)[4]))

    def test_one_prepare_session_six_probes_and_raw_reply_before_parse_failure(self):
        config = dispatch.definition()
        inventory = [dict(name=name, bytes=1) for name in dispatch.NAMES]
        events = []
        class Input:
            channel = SimpleNamespace(shutdown_write=lambda: None)
            def write(self, value): events.append('wire')
            def flush(self): pass
            def close(self): pass
        installed = json.dumps(dict(state='SINGLE_LAYER_WORKER_CONFIG_INSTALLED_ONLY', members=inventory,
            first_copy_bytes_compared=True, scientific_execution=False)).encode()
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
                stdout = '{' if self.malformed else json.dumps(dict(state='SINGLE_LAYER_DEPENDENCIES_VISIBLE_ONLY',
                    node=node, uid=1004, gid=1008, arrays_read=False, scientific_execution=False,
                    resource_ready_at_capture=True))
                return SimpleNamespace(returncode=0, stdout=stdout, stderr='')
        for malformed in (False, True):
            session = Session()
            session.malformed = malformed
            events.clear()
            with patch.object(dispatch, 'definition', return_value=config), patch.object(dispatch, 'accepted_dependencies', return_value=[]), \
                    patch.object(dispatch, 'require_new_family'), patch.object(dispatch, 'source_batch', return_value=(b'[]', inventory)), \
                    patch.object(dispatch, 'needed_files', return_value=['/mock/input']), \
                    patch.object(dispatch, 'save', side_effect=lambda label, value: events.append(label)), \
                    patch.object(dispatch.shared.transport, 'python_command', return_value='mock_command'), \
                    patch.object(dispatch.shared, 'KeyObservationSession', return_value=session) as sessions:
                if malformed:
                    with self.assertRaises(json.JSONDecodeError): dispatch.prepare()
                    self.assertEqual(session.calls, [dispatch.NODES[0]])
                    self.assertEqual(events[-1], 'prepared_' + dispatch.NODES[0])
                else:
                    self.assertEqual(dispatch.prepare()['tasks'], 11)
                    self.assertEqual(session.calls, list(dispatch.NODES))
                    self.assertLess(events.index('installation_intent'), events.index('wire'))
                    self.assertLess(events.index('prepared_node001_intent'), events.index('prepared_node001'))
                sessions.assert_called_once()

    def test_submission_uncertainty_stops_after_the_sole_first_cli_call(self):
        config, _, prepared, _ = fixtures()
        saved = []
        with patch.object(dispatch, 'definition', return_value=config), \
                patch.object(Path, 'read_text', return_value=json.dumps(prepared)), patch.object(dispatch, 'require_new_family'), \
                patch.object(dispatch, 'save', side_effect=lambda label, value: saved.append(label)), \
                patch.object(dispatch.subprocess, 'run', side_effect=subprocess.TimeoutExpired('mock', 60)) as cli:
            with self.assertRaisesRegex(RuntimeError, 'uncertain'): dispatch.submit()
        cli.assert_called_once()
        self.assertEqual(saved, ['submission_phase_intent', 'submission_epa_train2018_hold2019_intent',
                                 'submission_epa_train2018_hold2019_result'])
        self.assertEqual(cli.call_args.kwargs['env']['SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS'], '0')
        self.assertFalse(any(name in cli.call_args.kwargs['env'] for name in dispatch.shared.PASSWORD_ENVIRONMENTS))

    def test_receipts_bind_all_terminal_queue_coordinates_before_any_session(self):
        config, receipts, prepared, queue = fixtures()
        def local_read(path, **kwargs):
            return json.dumps(receipts if str(path).endswith('.receipts.json') else prepared)
        with patch.object(dispatch, 'definition', return_value=config), patch.object(Path, 'read_text', local_read), \
                patch.object(dispatch.shared.records, 'exact_queue_records', return_value=queue):
            selected, captured = reader.candidates()
            self.assertEqual([r['case'] for r, _ in selected], list(config['cases']))
            self.assertEqual(captured, config)
            queue[receipts[-1]['task_id']]['status'] = 'running'
            self.assertIsNone(reader.candidates())
            queue[receipts[0]['task_id']]['cmd'] += ' wrong'
            with self.assertRaisesRegex(RuntimeError, 'queue task/signature/cwd/command'): reader.candidates()
        with patch.object(reader, 'candidates', return_value=None), patch.object(reader, 'DESTINATION', Path('unused_mock_single_layers')), \
                patch.object(dispatch.shared, 'KeyObservationSession', side_effect=AssertionError('early Session')), \
                patch.object(reader, 'save', side_effect=AssertionError('early intent')):
            self.assertEqual(reader.run()['state'], 'ELEVEN_SINGLE_LAYER_TASKS_NOT_ALL_TERMINAL_NO_SESSION')

    def test_remote_complete_allows64k_and_checks_source_panel_rank_complete_layers(self):
        config, receipts, _, queue = fixtures()
        expected = reader.expected_complete(receipts[0]['case'], queue[receipts[0]['task_id']], config)
        value = dict(expected['top'], single_layers={layer: dict(metadata, result=dict(fixed_K=expected['top']['fixed_K']))
            for layer, metadata in expected['layers'].items()})
        body = json.dumps(value).encode()
        body += b' ' * (reader.MAX_FILE_BYTES - len(body))
        report = execute_source(expected, {'/mock/output/complete.json': body})
        self.assertEqual(base64.b64decode(report['data_base64']), body)
        self.assertEqual(report['bytes'], 65536)
        self.assertLessEqual(len(json.dumps(report).encode()), reader.MAX_RESPONSE_BYTES)
        value['fixed_K'] = True
        with self.assertRaisesRegex(RuntimeError, 'metadata differs: fixed_K'):
            execute_source(expected, {'/mock/output/complete.json': json.dumps(value).encode()})
        value['fixed_K'] = expected['top']['fixed_K']
        value['single_layers'].pop('W_corr')
        with self.assertRaisesRegex(RuntimeError, 'primary layer set'):
            execute_source(expected, {'/mock/output/complete.json': json.dumps(value).encode()})
        with self.assertRaisesRegex(RuntimeError, 'oversized'):
            execute_source(expected, {'/mock/output/complete.json': b' ' * (reader.MAX_FILE_BYTES + 1)})

    def test_original_exit_token_first_failure_tail_only_and_both_main_cleanup(self):
        tail = b'F' * 4096
        report = execute_source({}, {'/mock/log': b'old' * 2000 + tail}, code=124)
        self.assertEqual(report['log_tail'], tail.decode())
        self.assertNotIn('data_base64', report)
        with self.assertRaisesRegex(RuntimeError, 'launch token'):
            execute_source({}, code=124, actual_token='different_mock_launch')
        names = dispatch.shared.PASSWORD_ENVIRONMENTS
        for module, argument, action in ((dispatch, ['prepare'], 'prepare'), (reader, ['--execute'], 'run')):
            with patch.dict(os.environ, {name: 'synthetic_unit_value' for name in names}), \
                    patch.object(module, action, side_effect=RuntimeError('mock failure')), patch.object(module, 'save'), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(module.main(argument), 2)
                self.assertTrue(all(name not in os.environ for name in names))


if __name__ == '__main__':
    unittest.main()
