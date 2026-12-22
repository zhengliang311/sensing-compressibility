"""FIRST three local contracts for the new three-input dispatch delta only."""
import ast
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/revision'))
import prepare_submit_stage1b_three_saved_cohort_validation_inputs_once_20261104_r1 as control


class NewThreeInputController(unittest.TestCase):
    def test_fixed_cases_posix_commands_and_distinct_outputs(self):
        items = []
        for family, cases in control.CASES.items():
            for case in cases:
                item = control.descriptor(family, case, 'node003'); items.append(item)
                self.assertIn('--case ' + case + ' --write', item['command'])
                self.assertNotIn('\\', item['command'] + item['cwd'] + item['output'])
                self.assertEqual((item['cpu_cores'], item['ram_mib'], item['max_auto_retry'], item['result_sync']), (1, 4096, 0, False))
        self.assertEqual(len({row['signature'] for row in items}), 3)
        self.assertEqual(len({row['output'] for row in items}), 3)
        ast.parse(control.NODE, feature_version=(3, 10))
        self.assertIn("pandas.__version__!='2.2.3'", control.NODE)

    def test_actual_review_required_before_session(self):
        with patch.object(control, 'read', return_value={}), patch.object(control.access, 'KeyObservationSession') as session:
            with self.assertRaisesRegex(RuntimeError, 'independent review'):
                control.prepare('eea')
            session.assert_not_called()

    def test_failed_selected_result_is_retained_before_rejection(self):
        result = SimpleNamespace(returncode=1, stdout='retained partial result', stderr='bounded failure')
        with patch.object(control, 'save') as save:
            with self.assertRaisesRegex(RuntimeError, 'no later remote/CLI/replay'):
                control.retain('synthetic', result, 'GPU2')
            save.assert_called_once_with('synthetic', dict(selected_gateway='GPU2', returncode=1,
                stdout='retained partial result', stderr='bounded failure'))


if __name__ == '__main__': unittest.main()
