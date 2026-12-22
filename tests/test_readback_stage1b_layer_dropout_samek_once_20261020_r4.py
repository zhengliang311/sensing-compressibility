"""First new dropout readback contracts; receipts and publications are synthetic."""
import ast
import base64
import contextlib
import io
import json
import os
from pathlib import Path
import socket
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts.revision import readback_stage1b_layer_dropout_samek_once_20261020_r4 as reader
dispatch = reader.dispatch


def fixture():
    config, base = dispatch.definition()
    tasks = [dispatch.task(case, dispatch.NODES) for case in config['cases']]
    prepared = dict(state='ELEVEN_LAYER_DROPOUT_TASKS_PREPARED_NOT_SUBMITTED', tasks=tasks,
                    source_bindings=config, base_source_bindings=base)
    receipts = [dict(item, state='LAYER_DROPOUT_TASK_SUBMITTED_NOT_ACCEPTED', task_id='t' + str(91000 + index),
                     scientific_acceptance=False) for index, item in enumerate(tasks)]
    queue = {row['task_id']: dict(id=row['task_id'], signature=task['signature'], cwd=dispatch.ROOT, cmd=task['command'],
        status='done', node='node001', exit_status_path='/mock/' + row['task_id'] + '.exit',
        exit_status_token='mock_' + row['task_id'], log_path='/mock/' + row['task_id'] + '.log')
        for row, task in zip(receipts, tasks)}
    return config, base, prepared, receipts, queue


def remote_source(receipt, task, expected, files=None, *, code=0, actual_token=None):
    contents = dict(files or {})
    token = task['exit_status_token'] if actual_token is None else actual_token
    contents[task['exit_status_path']] = (str(code) + '\t2026-10-20T00:00:00Z\t' + token + '\n').encode()
    def original_open(path, mode):
        name = path.as_posix()
        if name not in contents: raise FileNotFoundError(name)
        return io.BytesIO(contents[name])
    args = ['mock_scope', task['node'], task['id'], task['exit_status_path'], task['exit_status_token'], task['log_path'],
            receipt['output'], receipt['case'], json.dumps(expected)]
    captured = io.StringIO()
    with patch.object(sys, 'argv', args), patch.object(socket, 'gethostname', return_value=task['node']), \
            patch.object(os, 'getuid', return_value=1004, create=True), patch.object(os, 'getgid', return_value=1008, create=True), \
            patch.object(Path, 'open', original_open), contextlib.redirect_stdout(captured):
        exec(compile(reader.SOURCE, 'new_dropout_readback_scope', 'exec'), {})
    return json.loads(captured.getvalue())


class DropoutReadbackContractTests(unittest.TestCase):
    def test_new_source_ast_and_all54_expected_removals_preserve_original_bindings(self):
        ast.parse(reader.SOURCE, feature_version=(3, 10))
        ast.parse(Path(reader.__file__).read_bytes(), feature_version=(3, 10))
        config, base, _, receipts, queue = fixture()
        coordinates = 0
        for receipt in receipts:
            task, case = queue[receipt['task_id']], receipt['case']
            expected = reader.expected_complete(case, task, config, base)
            item = dispatch.single.case_definition(base, case)
            self.assertEqual(set(expected['layers']), set(item['layers']))
            self.assertEqual(expected['top']['fixed_K'], item['K'])
            self.assertEqual(expected['top']['panel'], item['panel'])
            self.assertEqual(expected['top']['original_graph_task'], item['graph_task'])
            self.assertEqual(expected['top']['original_primary_task'], item['primary_task'])
            self.assertEqual(expected['top']['scheduler_task_id'], task['id'])
            coordinates += len(expected['layers'])
        self.assertEqual(coordinates, 54)

    def test_exact_prepared_receipts_queue_and_cached_nonterminal_prevent_session(self):
        config, base, prepared, receipts, queue = fixture()
        def local_read(path, **kwargs):
            return json.dumps(receipts if str(path).endswith('.receipts.json') else prepared)
        with patch.object(dispatch, 'definition', return_value=(config, base)), patch.object(Path, 'read_text', local_read), \
                patch.object(dispatch.shared.records, 'exact_queue_records', return_value=queue):
            selected, captured, captured_base = reader.candidates()
            self.assertEqual([task['id'] for _, task in selected], [row['task_id'] for row in receipts])
            self.assertEqual((captured, captured_base), (config, base))
            queue[receipts[-1]['task_id']]['status'] = 'running'
            self.assertIsNone(reader.candidates())
            queue[receipts[0]['task_id']]['cmd'] += ' wrong'
            with self.assertRaises(RuntimeError): reader.candidates()
        with patch.object(reader, 'candidates', return_value=None), patch.object(reader, 'DESTINATION', Path('unused_mock_dropout_originals')), \
                patch.object(dispatch.shared, 'KeyObservationSession', side_effect=AssertionError('early Session')), \
                patch.object(reader, 'save', side_effect=AssertionError('early intent')):
            self.assertIn('NOT_ALL_TERMINAL', reader.run()['state'])

    def test_original_exit_token_first_and64k_not_identified_negative_summary_is_captured(self):
        config, base, _, receipts, queue = fixture()
        receipt = receipts[0]; task = queue[receipt['task_id']]
        expected = reader.expected_complete(receipt['case'], task, config, base)
        result = dict(fixed_K=expected['top']['fixed_K'], exact_rank_K_status='not_identified',
            captured_fraction_at_fixed_K=None, delta_main_minus_dropout_at_fixed_K=None,
            lower_complete_block_rank=0, upper_complete_block_rank=expected['top']['physical_nodes'],
            captured_fraction_lower=.1, captured_fraction_upper=.9, delta_main_minus_dropout_bounds=[-.3, .5])
        value = dict(expected['top'], dropouts={layer: dict(metadata, result=result) for layer, metadata in expected['layers'].items()})
        body = json.dumps(value).encode()
        body += b' ' * (65536 - len(body))
        captured = remote_source(receipt, task, expected, {receipt['output'] + '/complete.json': body})
        self.assertEqual(captured['state'], 'LAYER_DROPOUT_SMALL_ORIGINAL_CAPTURED_ONLY')
        self.assertEqual(captured['bytes'], 65536)
        self.assertEqual(base64.b64decode(captured['data_base64']), body)
        self.assertLessEqual(len(json.dumps(captured).encode()), 131072)
        self.assertFalse(captured['arrays_read'])
        tail = b'F' * 4096
        failed = remote_source(receipt, task, {}, {task['log_path']: b'old' * 2000 + tail}, code=124)
        self.assertEqual(failed['state'], 'FAILED_LAYER_DROPOUT_ORIGINAL_EXIT_ONLY')
        self.assertEqual(failed['log_tail'], tail.decode())
        self.assertNotIn('data_base64', failed)
        with self.assertRaisesRegex(RuntimeError, 'token'):
            remote_source(receipt, task, {}, code=124, actual_token='different_mock_launch')
        with self.assertRaisesRegex(RuntimeError, 'oversized'):
            remote_source(receipt, task, expected, {receipt['output'] + '/complete.json': b' ' * 65537})

    def test_first_failure_saves_raw_result_stops_later_requests_and_cleans_four_variables(self):
        config, base, _, receipts, queue = fixture()
        selected = [(receipt, queue[receipt['task_id']]) for receipt in receipts]
        first, task = selected[0]
        observed = remote_source(first, task, {}, {task['log_path']: b'mock failed original'}, code=1)
        labels = []
        class Session:
            selected_gateway = 'mock_gateway'
            calls = 0
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def node(self, *args, **kwargs):
                self.calls += 1
                return SimpleNamespace(returncode=0, stdout=json.dumps(observed), stderr='')
        session = Session()
        with patch.object(reader, 'candidates', return_value=(selected, config, base)), \
                patch.object(reader, 'DESTINATION', Path('unused_mock_dropout_originals')), \
                patch.object(reader, 'save', side_effect=lambda label, value: labels.append((label, value))), \
                patch.object(dispatch.shared, 'KeyObservationSession', return_value=session):
            with self.assertRaisesRegex(RuntimeError, 'nonzero'): reader.run()
        self.assertEqual(session.calls, 1)
        result_label, failure_label = first['case'] + '_result', first['case'] + '_failure'
        self.assertLess([label for label, _ in labels].index(result_label), [label for label, _ in labels].index(failure_label))
        self.assertIn('stdout', next(value for label, value in labels if label == result_label))
        with patch.dict(os.environ, {name: 'synthetic_unit_value' for name in dispatch.shared.PASSWORD_ENVIRONMENTS}), \
                patch.object(reader, 'run', side_effect=RuntimeError('mock failure')), patch.object(reader, 'save'), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(reader.main(['--execute']), 2)
            self.assertTrue(all(name not in os.environ for name in dispatch.shared.PASSWORD_ENVIRONMENTS))


if __name__ == '__main__':
    unittest.main()
