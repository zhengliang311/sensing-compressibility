"""Only the two new dispatch-binding contracts; never opens a Session."""
import ast
import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/revision'))
import prepare_submit_stage1b_three_fixed_validation_matched_controls_once_20261105_r1 as dispatch


class NewBindings(unittest.TestCase):
    def test_three_unique_case_descriptors(self):
        values = [dispatch.descriptor('controls', case, node) for case, node in
            zip(('eea_l0','webtris_l0','tamu_load_l0'), ('node003','node004','node005'))]
        self.assertEqual(len({item['signature'] for item in values}), 3)
        self.assertEqual(len({item['output'] for item in values}), 3)
        for item in values:
            self.assertIn(dispatch.NAME, item['command'])
            self.assertIn('--case ' + item['case'], item['command'])
            self.assertEqual((item['cpu_cores'],item['ram_mib'],item['max_auto_retry'],item['result_sync']), (1,4096,0,False))
            self.assertNotIn('20261104_r1.py', item['command'])

    def test_new_node_protocol_calls_exact_case_only(self):
        ast.parse(dispatch.NODE, feature_version=(3,10))
        self.assertIn('worker.load_math(case)', dispatch.NODE)
        self.assertIn('arrays_read=False,scientific_execution=False', dispatch.NODE)
        self.assertIn('pathlib.Path(output).exists()', dispatch.NODE)
        self.assertEqual(dispatch.FAMILIES, {'controls':dispatch.NAME})
        self.assertEqual(dispatch.AUTHORITY, 'logs/' + dispatch.NAME + '_human_authority.json')


if __name__ == '__main__': unittest.main()
