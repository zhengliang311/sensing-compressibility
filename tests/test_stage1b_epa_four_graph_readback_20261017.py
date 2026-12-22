import ast
import base64
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/revision'))
import readback_stage1b_epa_four_graphs_once_20261017 as scope


class NewSmallScopeTests(unittest.TestCase):
    def observation(self):
        return dict(task_id='t7161', node='node004', view='full_training', uid=1004, gid=1008,
                    original_exit_code=0, original_exit_identity_matches=True,
                    arrays_or_future_payloads_read=False, remote_path='/new_output/complete.json',
                    bytes=3, data_base64=base64.b64encode(b'{}\n').decode())

    def test_new_complete_bytes_and_original_exit_first(self):
        ast.parse(scope.SOURCE, feature_version=(3, 10))
        self.assertLess(scope.SOURCE.index('if len(fields)!=3'), scope.SOURCE.index("path=pathlib.Path(output)"))
        self.assertEqual(scope.decode_original(self.observation(), 'full_training',
                         {'id':'t7161','node':'node004'}, '/new_output'), b'{}\n')

    def test_other_view_or_unconfirmed_exit_is_not_copied_into_batch(self):
        observed = self.observation()
        observed['view'] = 'train2018_hold2019'
        with self.assertRaises(RuntimeError):
            scope.decode_original(observed, 'full_training', {'id':'t7161','node':'node004'}, '/new_output')
        observed = self.observation()
        observed['original_exit_identity_matches'] = False
        with self.assertRaises(RuntimeError):
            scope.decode_original(observed, 'full_training', {'id':'t7161','node':'node004'}, '/new_output')


if __name__ == '__main__':
    unittest.main()
