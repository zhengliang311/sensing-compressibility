"""First local-only controller mocks for the eleven fixed layer-dropout tasks."""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts.revision import prepare_submit_stage1b_layer_dropout_samek_once_20261020_r4 as dispatch


def fixture():
    config, base = dispatch.definition()
    prepared = dict(state='ELEVEN_LAYER_DROPOUT_TASKS_PREPARED_NOT_SUBMITTED',
        tasks=[dispatch.task(case, dispatch.NODES) for case in config['cases']],
        source_bindings=config, base_source_bindings=base)
    return config, base, prepared


def binary_file_mock(files):
    def open_file(path, mode):
        key = str(path)
        if mode == 'rb':
            return io.BytesIO(files[key])
        if mode != 'xb' or key in files:
            raise AssertionError('only first exclusive binary output sinks are permitted')
        class Sink(io.BytesIO):
            def __exit__(self, *args):
                files[key] = self.getvalue()
                return super().__exit__(*args)
        return Sink()
    return open_file


class LayerDropoutControllerTests(unittest.TestCase):
    def test_new_two_member_wire_and_exact_old_dependencies_without_main_basis(self):
        config, base, _ = fixture()
        wire, inventory = dispatch.source_batch()
        self.assertEqual([item['name'] for item in inventory], list(dispatch.NAMES))
        self.assertLess(len(wire), 131072)
        self.assertEqual(list(config['cases']), list(base['cases']))
        self.assertEqual(len(config['cases']), 11)
        paths = dispatch.needed_files(config, base)
        self.assertIn(str(dispatch.worker().BASE_SOURCE), paths)
        self.assertIn(str(dispatch.worker().BASE_CONFIG), paths)
        self.assertIn(dispatch.PYTHON, paths)
        self.assertFalse(any(path.endswith(('node_basis.npy', 'eigenvalues.npy')) for path in paths))
        self.assertEqual(sum(path.endswith('/normalized_node_operator.npz') for path in paths), 11)
        for case in config['cases']:
            item = dispatch.single.case_definition(base, case)
            _, graph, _, _, _ = dispatch.single.paths_for(base, case)
            if item['reused_layer'] is not None:
                self.assertIn(str(graph / (item['reused_layer'] + '.npz')), paths)
            task = dispatch.task(case, dispatch.NODES)
            self.assertIn('timeout 7200s env', task['command'])
            self.assertEqual((task['cpu_cores'], task['ram_mib'], task['max_auto_retry'], task['result_sync']), (1, 4096, 0, False))

    def test_only_named_accepted_scope_is_read_and_original_eleven_mapping_is_kept(self):
        config, base, _ = fixture()
        acceptance = dict(state='SCIENTIFICALLY_ACCEPTED_COMPLETE_SAME_K_SINGLE_LAYER_COMPARISONS_ONLY',
            main='PASS', coordinates=54, original_files=11, old_eight_fold_panel={}, new_three_fold_panel={})
        reads = []
        def only_acceptance(path, **kwargs):
            self.assertEqual(path, dispatch.LOCAL / dispatch.ACCEPTANCE)
            reads.append(path)
            return json.dumps(acceptance)
        with patch.object(Path, 'read_text', only_acceptance):
            reference = dispatch.accepted_dependencies(config, base)
            self.assertEqual(len(reads), 1)
            mapping = reference['original_case_bindings']
            self.assertEqual([row['case'] for row in mapping], list(base['cases']))
            self.assertEqual([row['control_task'] for row in mapping], [row['control_task'] for row in base['cases'].values()])
            self.assertEqual([row['panel'] for row in mapping], ['old_eight_fold_followup_separate'] * 8 + ['new_three_fold_followup_separate'] * 3)
            changed = copy.deepcopy(config)
            changed['cases'][next(iter(changed['cases']))]['graph_task'] = 'mock_wrong_graph'
            with self.assertRaisesRegex(RuntimeError, 'eleven original graph/main/control/panel'):
                dispatch.accepted_dependencies(changed, base)
            acceptance['main'] = 'HOLD'
            with self.assertRaisesRegex(RuntimeError, 'accepted complete single-layer dependency scope'):
                dispatch.accepted_dependencies(config, base)

    def test_one_session_six_probes_resource_pool_and_saved_raw_reply_before_parse(self):
        config, base, _ = fixture()
        inventory = [dict(name=name, bytes=1) for name in dispatch.NAMES]
        installed = json.dumps(dict(state='LAYER_DROPOUT_WORKER_CONFIG_INSTALLED_ONLY', members=inventory,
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
                facts = dict(state='LAYER_DROPOUT_DEPENDENCIES_VISIBLE_ONLY', node=node, uid=1004, gid=1008,
                    arrays_read=False, scientific_execution=False, resource_ready_at_capture=node != 'node006')
                return SimpleNamespace(returncode=0, stdout='{' if self.malformed else json.dumps(facts), stderr='')
        for malformed in (False, True):
            labels.clear()
            session = Session(); session.malformed = malformed
            with patch.object(dispatch, 'definition', return_value=(config, base)), \
                    patch.object(dispatch, 'accepted_dependencies', return_value={}), patch.object(dispatch, 'require_new_family'), \
                    patch.object(dispatch, 'source_batch', return_value=(b'[]', inventory)), \
                    patch.object(dispatch, 'needed_files', return_value=['/mock/input']), \
                    patch.object(dispatch, 'save', side_effect=lambda label, value: labels.append(label)), \
                    patch.object(dispatch.shared.transport, 'python_command', return_value='mock_command'), \
                    patch.object(dispatch.shared, 'KeyObservationSession', return_value=session) as sessions:
                if malformed:
                    with self.assertRaises(json.JSONDecodeError): dispatch.prepare()
                    self.assertEqual(session.calls, ['node001'])
                    self.assertEqual(labels[-1], 'prepared_node001')
                else:
                    result = dispatch.prepare()
                    self.assertEqual(result['tasks'], 11)
                    self.assertEqual(result['allowed_nodes'], list(dispatch.NODES[:-1]))
                    self.assertEqual(session.calls, list(dispatch.NODES))
                    self.assertLess(labels.index('preparation_intent'), labels.index('installation_intent'))
                    self.assertLess(labels.index('installation_intent'), labels.index('wire'))
                sessions.assert_called_once()

    def test_eleven_sole_cli_calls_and_uncertainty_stops_after_first(self):
        config, base, prepared = fixture()
        for uncertain in (False, True):
            events, files = [], {}
            def cli(argv, **kwargs):
                events.append('cli')
                kwargs['stdout'].write(('submitted t' + str(90000 + events.count('cli'))).encode())
                def wait(timeout):
                    if uncertain and timeout == 60:
                        raise subprocess.TimeoutExpired('mock', 60)
                    return -9 if uncertain else 0
                return SimpleNamespace(wait=wait, kill=lambda: None)
            with patch.object(dispatch, 'definition', return_value=(config, base)), \
                    patch.object(Path, 'read_text', return_value=json.dumps(prepared)), patch.object(dispatch, 'require_new_family'), \
                    patch.object(dispatch, 'save', side_effect=lambda label, value: events.append(label)), \
                    patch.object(Path, 'open', binary_file_mock(files)), \
                    patch.object(dispatch.subprocess, 'Popen', side_effect=cli) as command:
                if uncertain:
                    with self.assertRaisesRegex(RuntimeError, 'uncertain'): dispatch.submit()
                    self.assertEqual(command.call_count, 1)
                    self.assertEqual(events[-1], 'submission_epa_train2018_hold2019_result')
                else:
                    self.assertEqual(len(dispatch.submit()['task_ids']), 11)
                    self.assertEqual(command.call_count, 11)
                    for case in config['cases']:
                        position = events.index('submission_' + case + '_intent')
                        self.assertEqual(events[position + 1], 'cli')
                environment = command.call_args.kwargs['env']
                self.assertEqual(environment['SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS'], '0')
                self.assertFalse(any(name in environment for name in dispatch.shared.PASSWORD_ENVIRONMENTS))

    def test_file_sinks_keep_partial_output_and_bound_parent_timeout_without_later_cli(self):
        config, base, prepared = fixture()
        files, saved, waits, kills = {}, {}, [], []
        first_case = next(iter(config['cases']))
        label = 'submission_' + first_case
        partial = b'submitted t99999\n'
        def launch(argv, **kwargs):
            self.assertNotIn('capture_output', kwargs)
            self.assertNotIn('text', kwargs)
            self.assertNotEqual(kwargs['stdout'], subprocess.PIPE)
            self.assertNotEqual(kwargs['stderr'], subprocess.PIPE)
            kwargs['stdout'].write(partial)
            def wait(timeout):
                waits.append(timeout)
                raise subprocess.TimeoutExpired('synthetic_parent_with_inherited_handles', timeout)
            return SimpleNamespace(wait=wait, kill=lambda: kills.append('parent_only'))
        with patch.object(dispatch, 'definition', return_value=(config, base)), \
                patch.object(Path, 'read_text', return_value=json.dumps(prepared)), patch.object(dispatch, 'require_new_family'), \
                patch.object(Path, 'open', binary_file_mock(files)), \
                patch.object(dispatch, 'save', side_effect=lambda key, value: saved.setdefault(key, value)), \
                patch.object(dispatch.subprocess, 'run', side_effect=AssertionError('pipe-backed run is prohibited')), \
                patch.object(dispatch.subprocess, 'Popen', side_effect=launch) as process:
            with self.assertRaisesRegex(RuntimeError, 'uncertain'):
                dispatch.submit()
        self.assertEqual(process.call_count, 1)
        self.assertEqual(waits, [60, 5])
        self.assertEqual(kills, ['parent_only'])
        self.assertEqual(files[str(dispatch.BASE) + '.' + label + '.stdout.txt'], partial)
        self.assertEqual(files[str(dispatch.BASE) + '.' + label + '.stderr.txt'], b'')
        self.assertTrue(saved[label + '_result']['uncertain'])
        self.assertIsNone(saved[label + '_result']['returncode'])
        self.assertEqual(saved[label + '_result']['stdout'], partial.decode())
        self.assertFalse(any(key.endswith('_receipt') or key == 'receipts' for key in saved))

    def test_prepared_order_is_exact_and_main_nonzero_exit_clears_four_variables(self):
        config, base, prepared = fixture()
        self.assertEqual(len(dispatch.prepared_tasks(prepared, config, base)), 11)
        prepared['tasks'].reverse()
        with self.assertRaisesRegex(RuntimeError, 'exact eleven original-fold prepared'):
            dispatch.prepared_tasks(prepared, config, base)
        with patch.dict(os.environ, {name: 'synthetic_unit_value' for name in dispatch.shared.PASSWORD_ENVIRONMENTS}), \
                patch.object(dispatch, 'prepare', side_effect=RuntimeError('mock failure')), patch.object(dispatch, 'save'), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(dispatch.main(['prepare']), 2)
            self.assertTrue(all(name not in os.environ for name in dispatch.shared.PASSWORD_ENVIRONMENTS))


if __name__ == '__main__':
    unittest.main()
