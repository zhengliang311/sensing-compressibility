"""Only new target and accepted-input gating of the transfer controller."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/revision'))
import prepare_submit_stage1b_three_saved_cohort_fixed_validation_transfer_once_20261104_r1 as control


class FirstTransferControllerDelta(unittest.TestCase):
    def test_three_new_target_descriptors(self):
        descriptors = [control.descriptor('transfer', case, 'node003') for case in control.CASES['transfer']]
        self.assertEqual(len({row['signature'] for row in descriptors}), 3)
        self.assertEqual(len({row['output'] for row in descriptors}), 3)
        for row in descriptors:
            self.assertIn('--case ' + row['case'] + ' --write', row['command'])
            self.assertIn(control.NAME, row['signature'])
            self.assertNotIn('\\', row['command'] + row['output'])
        wire, _ = control.members('transfer')
        self.assertLessEqual(len(wire), 65536)

    def test_incomplete_or_wrong_input_acceptance_stops_before_session(self):
        authority = dict(state='HUMAN_AUTHORIZED_SECTION62_THREE_FIXED_COHORT_VALIDATION_TRANSFER',
            fixed_tasks=3, families=control.FAMILIES, max_auto_retry=0, result_sync=False)
        review = dict(independent='PASS', reviewed_controller=control.CONTROLLER,
            reviewed_workers={'transfer': control.NAME})
        main = dict(main='PASS_FIXED_COHORT_VALIDATION_INPUTS_ONLY', cases=[
            dict(case=case, task_id=task) for case, task in zip(control.CASES['transfer'], ('t28704', 't28705', 't28706'))])
        for independent in ({}, dict(independent='PASS_INPUTS_ONLY', cases={'eea_l0': dict(task_id='wrong', decision='INPUT_ACCEPTED')})):
            with self.subTest(independent=independent), patch.object(control, 'read', side_effect=[review, authority, main, independent]), patch.object(control.access, 'KeyObservationSession') as session:
                with self.assertRaisesRegex(RuntimeError, 'both actual fixed-input acceptances'):
                    control.prepare('transfer')
                session.assert_not_called()


if __name__ == '__main__': unittest.main()
