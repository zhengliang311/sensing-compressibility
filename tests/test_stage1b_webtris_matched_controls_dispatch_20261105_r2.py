"""New single-case authority and descriptor only; no Session or science."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/revision'))
import prepare_submit_stage1b_webtris_fixed_validation_matched_controls_once_20261105_r2 as dispatch


class NewSingleCaseBinding(unittest.TestCase):
    def test_explicit_new_web_only_authority_and_descriptor(self):
        worker = dispatch.require_reviews('controls')
        self.assertEqual(dispatch.CASES, {'controls': ('webtris_l0',)})
        self.assertEqual(worker.binding_definition()['cases']['webtris_l0']['graph_schema'],
                         'stage1b_webtris_traffic_training_graph_20261018_r1')
        item = dispatch.descriptor('controls', 'webtris_l0', 'node004')
        self.assertEqual((item['cpu_cores'], item['ram_mib'], item['max_auto_retry'], item['result_sync']),
                         (1, 4096, 0, False))
        self.assertIn(dispatch.NAME + '.py', item['command'])
        self.assertIn(dispatch.NAME, item['output'])
        for peer in ('eea_l0', 'tamu_load_l0'):
            with self.assertRaises(ValueError):
                dispatch.descriptor('controls', peer, 'node004')


if __name__ == '__main__':
    unittest.main()
