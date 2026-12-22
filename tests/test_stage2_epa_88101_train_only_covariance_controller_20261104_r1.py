"""FIRST2 only for the new two-case training-fit dispatch binding delta."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/revision'))
import prepare_submit_stage2_epa_88101_train_only_shrinkage_covariance_once_20261104_r1 as control


class FirstEPATrainingOnlyController(unittest.TestCase):
    def test_first_two_own_full_training_cases_accepted_originals_and_POSIX_commands(self):
        control.require_training_acceptances()
        items = [control.descriptor('covariance', case, 'node003') for case in control.CASES['covariance']]
        self.assertEqual([item['case'] for item in items], ['L1__full_training', 'L2__full_training'])
        self.assertEqual(len({item['signature'] for item in items}), 2)
        self.assertEqual(len({item['output'] for item in items}), 2)
        for item in items:
            self.assertIn('--case ' + item['case'] + ' --write', item['command'])
            self.assertNotIn('\\', item['command'] + item['cwd'] + item['output'])
            self.assertEqual((item['cpu_cores'], item['ram_mib'], item['max_auto_retry'], item['result_sync']), (1, 4096, 0, False))
            self.assertEqual(len(control.worker_module('covariance').source_inputs(item['case'])), 9)

    def test_first_unrelated_validation_acceptance_is_not_a_gate_for_training_only_fit(self):
        original = control.read; opened = []
        def read(path):
            text = str(path); opened.append(text)
            if 'validation_inputs' in text or 'input_main_acceptance' in text or 'input_independent_acceptance' in text:
                raise AssertionError('unrelated validation input gate was requested')
            if path == control.REVIEW: return dict(independent='PASS', reviewed_controller=control.CONTROLLER)
            if path == control.AUTHORITY:
                return dict(state='HUMAN_AUTHORIZED_EPA_TWO_TRAIN_ONLY_SHRINKAGE_FITS', fixed_tasks=2,
                    families=control.FAMILIES, cases=list(control.CASES['covariance']), source_task='t24652',
                    boundary_tasks={'L1__full_training': 't26116', 'L2__full_training': 't26120'}, max_auto_retry=0, result_sync=False)
            return original(path)
        with patch.object(control, 'read', side_effect=read), patch.object(control.access, 'KeyObservationSession') as session:
            worker = control.require_reviews('covariance')
            self.assertEqual(worker.NAME, control.NAME)
            session.assert_not_called()
        self.assertTrue(any('first_main_acceptance' in path for path in opened))
        self.assertTrue(any('remaining_independent_acceptance' in path for path in opened))
        self.assertNotIn('load_math', vars(worker))


if __name__ == '__main__': unittest.main()
