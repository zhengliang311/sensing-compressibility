"""First local-only mocks for the four frozen EPA omega submissions."""
import base64
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts.revision import prepare_submit_stage1_t0_epa_representative_once_20261020_r3 as dispatch


def fixture():
    config = dispatch.definition()
    prepared = dict(state='FOUR_T0_EPA_SHARDS_PREPARED_NOT_SUBMITTED',
        tasks=[dispatch.task(index, dispatch.NODES) for index in dispatch.INDICES], source_bindings=config)
    return config, prepared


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


class T0EpaControllerTests(unittest.TestCase):
    def test_two_new_members_and_four_fixed_shards_use_original_input_paths(self):
        config, prepared = fixture()
        wire, inventory = dispatch.source_batch()
        self.assertLess(len(wire), 131072)
        self.assertEqual([item['name'] for item in inventory], list(dispatch.NAMES))
        self.assertEqual(len(json.loads(wire)), 2)
        self.assertEqual(json.loads(base64.b64decode(json.loads(wire)[1]['payload_b64'])), config)
        paths = dispatch.needed_files(config)
        self.assertEqual(paths, dispatch.worker().input_paths(config))
        self.assertEqual(len(paths), 69)
        self.assertIn(dispatch.PYTHON, paths)
        self.assertIn(config['source_refs']['boundary_root_complete'], paths)
        self.assertIn(config['source_refs']['boundary_directory'] + '/train_timestamps_us.npy', paths)
        self.assertEqual(sum('/W_layer5__' in path for path in paths), 48)
        self.assertEqual([item['omega_index'] for item in dispatch.prepared_tasks(prepared, config)], [0, 1, 2, 3])
        self.assertEqual([item['omega'] for item in prepared['tasks']], [0, .001, 1, 100])
        for index, item in enumerate(prepared['tasks']):
            self.assertIn('--omega-index ' + str(index) + ' --write', item['command'])
            self.assertNotIn('--case', item['command'])
            self.assertIn('OMP_NUM_THREADS=2', item['command'])
            self.assertEqual((item['cpu_cores'], item['ram_mib'], item['max_auto_retry'],
                item['result_sync'], item['new_supra_eigensolves']), (2, 4096, 0, False, 61))
            self.assertEqual(item['output'], dispatch.ROOT + '/data/' + dispatch.NAME + '__omega' + str(index))
        prepared['tasks'].reverse()
        with self.assertRaisesRegex(RuntimeError, 'exact four frozen EPA'):
            dispatch.prepared_tasks(prepared, config)

    def test_four_sole_cli_calls_use_exclusive_file_sinks_and_actual_mock_ids(self):
        config, prepared = fixture()
        events, saved, files, calls = [], {}, {}, []
        def launch(argv, **kwargs):
            index = len(calls)
            calls.append((argv, kwargs))
            events.append('cli_' + str(index))
            self.assertNotIn('capture_output', kwargs)
            self.assertNotIn('text', kwargs)
            self.assertNotEqual(kwargs['stdout'], subprocess.PIPE)
            self.assertNotEqual(kwargs['stderr'], subprocess.PIPE)
            self.assertEqual(kwargs['cwd'], dispatch.LOCAL)
            self.assertEqual(argv, prepared['tasks'][index]['argv'])
            kwargs['stdout'].write(('submitted t' + str(95000 + index) + '\n').encode())
            return SimpleNamespace(wait=lambda timeout: 0)
        def capture(label, value):
            events.append(label)
            if label in saved:
                raise AssertionError('exclusive record reused')
            saved[label] = value
        with patch.object(dispatch, 'definition', return_value=config), \
                patch.object(Path, 'read_text', return_value=json.dumps(prepared)), \
                patch.object(dispatch, 'require_new_family'), patch.object(dispatch, 'save', side_effect=capture), \
                patch.object(Path, 'open', binary_file_mock(files)), \
                patch.dict(os.environ, {key: 'synthetic_only' for key in dispatch.shared.PASSWORD_ENVIRONMENTS}), \
                patch.object(dispatch.subprocess, 'Popen', side_effect=launch) as command:
            result = dispatch.submit()
        self.assertEqual(command.call_count, 4)
        self.assertEqual(result['task_ids'], ['t95000', 't95001', 't95002', 't95003'])
        self.assertFalse(result['scientific_acceptance'])
        for index, (argv, kwargs) in enumerate(calls):
            label = 'submission_omega' + str(index)
            self.assertEqual(events[events.index(label + '_intent') + 1], 'cli_' + str(index))
            self.assertLess(events.index(label + '_result'), events.index(label + '_receipt'))
            self.assertEqual(saved[label + '_receipt']['task_id'], result['task_ids'][index])
            self.assertEqual(kwargs['env']['SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS'], '0')
            self.assertFalse(any(key in kwargs['env'] for key in dispatch.shared.PASSWORD_ENVIRONMENTS))
            self.assertEqual(files[str(dispatch.BASE) + '.' + label + '.stdout.txt'],
                ('submitted t' + str(95000 + index) + '\n').encode())
        self.assertEqual(len(files), 8)

    def test_parent_timeout_retains_partial_file_output_and_stops_first_without_receipt(self):
        config, prepared = fixture()
        files, saved, waits, kills = {}, {}, [], []
        def launch(argv, **kwargs):
            kwargs['stdout'].write(b'submitted t95999\n')
            def wait(timeout):
                waits.append(timeout)
                raise subprocess.TimeoutExpired('synthetic_parent_inherited_handles', timeout)
            return SimpleNamespace(wait=wait, kill=lambda: kills.append('parent_only'))
        with patch.object(dispatch, 'definition', return_value=config), \
                patch.object(Path, 'read_text', return_value=json.dumps(prepared)), \
                patch.object(dispatch, 'require_new_family'), \
                patch.object(dispatch, 'save', side_effect=lambda key, value: saved.setdefault(key, value)), \
                patch.object(Path, 'open', binary_file_mock(files)), \
                patch.object(dispatch.subprocess, 'run', side_effect=AssertionError('no pipe-backed run')), \
                patch.object(dispatch.subprocess, 'Popen', side_effect=launch) as command:
            with self.assertRaisesRegex(RuntimeError, 'uncertain'):
                dispatch.submit()
        self.assertEqual(command.call_count, 1)
        self.assertEqual(waits, [60, 5])
        self.assertEqual(kills, ['parent_only'])
        result = saved['submission_omega0_result']
        self.assertTrue(result['uncertain'])
        self.assertIsNone(result['returncode'])
        self.assertEqual(result['stdout'], 'submitted t95999\n')
        self.assertEqual(files[str(dispatch.BASE) + '.submission_omega0.stdout.txt'], b'submitted t95999\n')
        self.assertFalse(any(key.endswith('_receipt') or key == 'receipts' for key in saved))
        self.assertFalse(any('omega1' in key for key in saved))

    def test_main_failure_has_nonzero_exit_and_clears_four_password_variables(self):
        with patch.dict(os.environ, {key: 'synthetic_only' for key in dispatch.shared.PASSWORD_ENVIRONMENTS}), \
                patch.object(dispatch, 'prepare', side_effect=RuntimeError('synthetic_input_failure')), \
                patch.object(dispatch, 'save') as save, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(dispatch.main(['prepare']), 2)
            self.assertTrue(all(key not in os.environ for key in dispatch.shared.PASSWORD_ENVIRONMENTS))
        self.assertEqual(save.call_args.args[0], 'prepare_disposition')
        self.assertEqual(save.call_args.args[1]['state'], 'HOLD_T0_EPA_NO_LATER_ACTION_OR_REPLAY')


if __name__ == '__main__':
    unittest.main()
