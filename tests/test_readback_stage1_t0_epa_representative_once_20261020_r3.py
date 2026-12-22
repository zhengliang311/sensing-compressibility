"""First focused, wholly synthetic contract for the new four-shard reader."""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import patch

from scripts.revision import readback_stage1_t0_epa_representative_once_20261020_r3 as reader


class T0EpaOriginalTests(unittest.TestCase):
    def test_exit_and_token_precede_complete_and_negative_science_is_preserved(self):
        task = dict(id='t99001', node='node001')
        config = dict(representative=dict(graph_task='t7161'),
            source_refs=dict(boundary_directory='/synthetic/full_training', graph_directory='/synthetic/graph__full_training'),
            runtime=dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1'))
        expected = reader.expected_complete(0, task, config)
        value = copy.deepcopy(expected['top'])
        value.update({key: copy.deepcopy(item) for key, item in expected.items() if key != 'top'})
        value['path_order_sensitivity'].update(numerically_qualified_spectra=58, numerical_failures=2,
            exact_K_identified=50, exact_K_not_identified=8)
        for key in ('original_layer_order', 'whole_replication'):
            value[key].update(spectrum=dict(status='new_spectrum_quality_failed'),
                primary=dict(status='not_identified_numerical_failure'), secondary=None)
        body = json.dumps(value).encode()
        output = reader.dispatch.outputs()['0']
        def capture(exit_body, complete=body):
            opened = []
            def open_file(path, mode):
                self.assertEqual(mode, 'rb')
                opened.append(path.name)
                if path.name == 'original.exit': return io.BytesIO(exit_body)
                if path.name == 'original.log': return io.BytesIO(b'x' * 5000)
                if path.name == 'complete.json': return io.BytesIO(complete)
                raise AssertionError('details or arrays must not be read')
            printed = io.StringIO()
            with patch.object(sys, 'argv', ['source', 'node001', 't99001', '/synthetic/original.exit',
                    'synthetic_token', '/synthetic/original.log', output, '0', json.dumps(expected)]), \
                    patch.object(socket, 'gethostname', return_value='node001'), \
                    patch.object(os, 'getuid', return_value=1004, create=True), \
                    patch.object(os, 'getgid', return_value=1008, create=True), \
                    patch.object(Path, 'open', open_file), contextlib.redirect_stdout(printed):
                exec(compile(reader.SOURCE, '<new_t0_epa_original_source>', 'exec'), {})
            return json.loads(printed.getvalue()), opened
        observed, opened = capture(b'0\t1700000000\tsynthetic_token\n')
        self.assertEqual(opened, ['original.exit', 'complete.json'])
        self.assertEqual(observed['state'], 'T0_EPA_SMALL_ORIGINAL_CAPTURED_ONLY')
        self.assertEqual(observed['bytes'], len(body))
        self.assertFalse(value['scientific_acceptance'])
        failed, opened = capture(b'1\t1700000000\tsynthetic_token\n')
        self.assertEqual(opened, ['original.exit', 'original.log'])
        self.assertEqual(failed['state'], 'FAILED_T0_EPA_ORIGINAL_EXIT_ONLY')
        self.assertEqual(len(failed['log_tail']), 4096)
        with self.assertRaisesRegex(RuntimeError, 'launch token'):
            capture(b'0\t1700000000\twrong_token\n', b'not JSON')


if __name__ == '__main__':
    unittest.main()
