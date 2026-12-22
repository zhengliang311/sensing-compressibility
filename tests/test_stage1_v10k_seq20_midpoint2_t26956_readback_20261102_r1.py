"""FIRST2 fixed t26956 small-original binding and first-copy contracts."""
import ast
import base64
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import readback_stage1_v10k_seq20_midpoint2_t26956_once_20261102_r1 as reader


def actual_records():
    control = reader.control
    read = lambda suffix: json.loads(Path(str(control.BASE) + '.' + suffix + '.json').read_text(encoding='utf-8'))
    item = control.task([reader.NODE])
    row = dict(id=reader.TASK_ID, signature=control.SIGNATURE, cmd=item['command'], cwd=control.ROOT,
        cpu_cores=1, ram_mb=1024, allowed_nodes=[reader.NODE], max_auto_retry=0, status='done', exit_code=0,
        node=reader.NODE, exit_status_path=reader.EXIT_PATH, exit_status_token=reader.EXIT_TOKEN, log_path=reader.LOG_PATH)
    return read('prepared'), read('submission_receipt'), row, json.loads(control.CONFIG.read_text(encoding='utf-8'))


class FirstFixedReadbackContracts(unittest.TestCase):
    def test_first1_real_sole_receipt_fixed_terminal_and_small_only_source(self):
        prepared, receipt, row, config = actual_records()
        item = reader.bind_task(prepared, receipt, row, config)
        self.assertEqual(item['allowed_nodes'], ['node002'])
        self.assertIsNone(reader.bind_task(prepared, receipt, dict(row, status='running'), config))
        for changes in (dict(id='t26955'), dict(exit_status_token='wrong'), dict(node='node003'), dict(exit_code=1)):
            with self.assertRaises(RuntimeError): reader.bind_task(prepared, receipt, dict(row, **changes), config)
        expected = reader.expected_complete(config)
        self.assertEqual(expected['accepted_lower_task'], 't26107')
        self.assertEqual(expected['failed_parent_task'], 't24653')
        self.assertFalse(expected['scientific_acceptance'])
        self.assertIn('stream.read(16385)', reader.SOURCE)
        self.assertIn('stream.read(4097)', reader.SOURCE)
        self.assertIn('stream.read(4096)', reader.SOURCE)
        self.assertNotIn('np.load', reader.SOURCE)
        ast.parse(reader.SOURCE, feature_version=(3, 10))
        ast.parse(Path(reader.__file__).read_text(encoding='utf-8'), feature_version=(3, 10))
        with patch.dict(os.environ, {name: 'temporary-test' for name in reader.control.access.PASSWORD_ENVIRONMENTS}), \
                patch.object(reader, 'execute', side_effect=RuntimeError('held')), patch.object(reader, 'save'), redirect_stdout(io.StringIO()):
            self.assertEqual(reader.main(['--execute']), 2)
            self.assertTrue(all(name not in os.environ for name in reader.control.access.PASSWORD_ENVIRONMENTS))

    def test_first2_one_mocked_original_raw_exit_copy_and_failure_stop(self):
        _, _, row, config = actual_records(); item = reader.control.task([reader.NODE]); expected = reader.expected_complete(config)
        summary = dict(expected, comparison_passed=False, comparison=dict(comparison_passed=False),
            start_resources=dict(cpu=1, virtual_limit_bytes=1073741824))
        body = (json.dumps(summary, sort_keys=True) + '\n').encode()
        observed = dict(state='MIDPOINT2_SMALL_COMPLETE_CAPTURED_ONLY', task_id=reader.TASK_ID, node=reader.NODE, uid=1004, gid=1008,
            original_exit='0\t1793588509\t' + reader.EXIT_TOKEN + '\n', original_exit_code=0,
            original_exit_token_matches=True, array_bodies_read=False, remote_path=item['output'] + '/complete.json',
            bytes=len(body), data_base64=base64.b64encode(body).decode('ascii'))
        self.assertEqual(reader.decode_complete(observed, item, expected)[0], body)
        for changes in (dict(original_exit='0\t1793588509\twrong\n'), dict(bytes=len(body) + 1)):
            with self.assertRaises(RuntimeError): reader.decode_complete(dict(observed, **changes), item, expected)
        events = []; replies = [SimpleNamespace(returncode=0, stdout=json.dumps(observed), stderr='')]
        calls = []
        class Session:
            selected_gateway = 'GPU2'
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def node(self, node, command, timeout):
                calls.append(node); return replies[0]
        class MemoryFile:
            data = None
            open_mode = None
            def open(self, mode):
                self.open_mode = mode
                if mode != 'xb' or self.data is not None: raise FileExistsError('exclusive memory original')
                destination = self
                class Writer(io.BytesIO):
                    def __exit__(self, *args):
                        destination.data = self.getvalue(); self.close(); return False
                return Writer()
            def read_bytes(self): return self.data
            def relative_to(self, root): return Path('logs/memory_only/complete.json')
        class MemoryDestination:
            def __init__(self): self.created = False; self.file = MemoryFile()
            def exists(self): return self.created
            def mkdir(self):
                if self.created: raise FileExistsError('exclusive memory destination')
                self.created = True
            def __truediv__(self, name):
                if name != 'complete.json': raise AssertionError('one fixed original only')
                return self.file
        destination = MemoryDestination()
        with patch.object(reader, 'DESTINATION', destination), patch.object(reader.Path, 'exists', return_value=False), \
                patch.object(reader, 'save', side_effect=lambda label, value: events.append((label, value))), \
                patch.object(reader.control.records, 'exact_queue_records', return_value={reader.TASK_ID: row}), \
                patch.object(reader.control.access, 'KeyObservationSession', return_value=Session()):
            report = reader.execute()
            self.assertEqual(destination.file.read_bytes(), body)
            self.assertEqual(destination.file.open_mode, 'xb')
            self.assertTrue(report['first_copy_bytes_compared'])
            self.assertFalse(report['comparison_reported_passed'])
            self.assertFalse(report['scientific_acceptance'])
        self.assertEqual(calls, ['node002']); self.assertEqual(events[1][0], 'result')
        self.assertEqual(events[1][1]['stdout'], replies[0].stdout)
        replies[0] = SimpleNamespace(returncode=2, stdout='partial retained', stderr='fixed failure'); calls.clear(); events.clear()
        absent = MemoryDestination()
        with patch.object(reader, 'DESTINATION', absent), patch.object(reader.Path, 'exists', return_value=False), \
                patch.object(reader, 'save', side_effect=lambda label, value: events.append((label, value))), \
                patch.object(reader.control.records, 'exact_queue_records', return_value={reader.TASK_ID: row}), \
                patch.object(reader.control.access, 'KeyObservationSession', return_value=Session()), patch.object(reader, 'decode_complete') as decode:
            with self.assertRaises(RuntimeError): reader.execute()
            decode.assert_not_called()
            self.assertEqual(events[-1][1]['stdout'], 'partial retained')
            self.assertEqual(calls, ['node002'])
            self.assertFalse(absent.created)


if __name__ == '__main__': unittest.main()
