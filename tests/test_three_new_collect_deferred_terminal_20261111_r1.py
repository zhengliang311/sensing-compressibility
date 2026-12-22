"""FIRST focused deferred-terminal gate tests; no Session, CLI or old suites."""
import unittest
from unittest.mock import patch

from scripts.revision import prepare_submit_stage1_v10k_seq14_cut0921875_scalar_once_20261111_r1 as scalar
from scripts.revision import prepare_submit_stage2_simbench_l0_train_only_covariance_once_20261111_r1 as simbench
from scripts.revision import prepare_submit_stage2_webtris_raw_training_mean_once_20261111_r1 as webtris

CONTROLLERS=(scalar,simbench,webtris)


class DeferredTerminalGate(unittest.TestCase):
    def test_actual_deferred_backend_exit_is_only_a_readback_candidate(self):
        actual=dict(status='running',terminal_transition_deferred=True,exit_code=0,backend_finished_at=1794399144.0)
        for controller in CONTROLLERS:
            with self.subTest(controller=controller.NAME):
                self.assertTrue(controller.terminal_exit_candidate(actual))
                self.assertTrue(controller.terminal_exit_candidate(dict(actual,exit_code=1)))
                self.assertTrue(controller.terminal_exit_candidate(dict(actual,backend_finished_at=1794399144)))
                self.assertTrue(controller.terminal_exit_candidate(dict(status='done')))
                self.assertTrue(controller.terminal_exit_candidate(dict(status='failed')))

    def test_running_or_exit_zero_without_all_backend_facts_stays_no_session(self):
        actual=dict(status='running',terminal_transition_deferred=True,exit_code=0,backend_finished_at=1794399144.0)
        candidates=[dict(status='running'),dict(status='running',exit_code=0),
            *[{k:v for k,v in actual.items() if k!=missing} for missing in ('terminal_transition_deferred','exit_code','backend_finished_at')],
            dict(actual,terminal_transition_deferred=False),dict(actual,terminal_transition_deferred=1),
            dict(actual,exit_code=None),dict(actual,exit_code=False),dict(actual,exit_code='0'),
            dict(actual,backend_finished_at=0),dict(actual,backend_finished_at=-1),
            dict(actual,backend_finished_at=True),dict(actual,backend_finished_at='1794399144.0'),
            dict(actual,status='queued'),dict(actual,status='unknown')]
        for controller in CONTROLLERS:
            for candidate in candidates:
                with self.subTest(controller=controller.NAME,candidate=candidate):
                    self.assertFalse(controller.terminal_exit_candidate(candidate))

    def test_deferred_candidate_still_reaches_original_exit_token_checks(self):
        states=('SEQ14_DIAGNOSTIC_CUT_SUBMITTED_NOT_ACCEPTED','OWN_TRAINING_FIT_SUBMITTED_NOT_ACCEPTED','RAW_TRAINING_REFERENCE_SUBMITTED_NOT_ACCEPTED')
        for controller,state in zip(CONTROLLERS,states):
            item=controller.descriptor('node003');task_id='t1'
            receipt=dict(item,state=state,task_id=task_id,scientific_acceptance=False)
            task=dict(id=task_id,signature=item['signature'],cmd=item['command'],cwd=item['cwd'],
                cpu_cores=item['cpu_cores'],ram_mb=item['ram_mib'],allowed_nodes=['node003'],max_auto_retry=0,
                node='node003',status='running',terminal_transition_deferred=True,exit_code=0,backend_finished_at=1794399144.0,
                exit_status_path='/tmp/scheduleurm_exit_t1_mock.status',log_path='/tmp/sched_t1.log')
            # This new candidate must still be rejected by the unchanged original
            # exit/token chain. No readback intent or remote request is allowed.
            with self.subTest(controller=controller.NAME),patch.object(controller,'require_reviews'),patch.object(controller,'read',return_value=receipt),\
                    patch.object(controller.records,'exact_queue_records',return_value={task_id:task}),\
                    patch.object(controller.access,'KeyObservationSession') as session,patch.object(controller,'save') as save:
                with self.assertRaisesRegex(RuntimeError,'exit/token'):controller.collect()
                session.assert_not_called();save.assert_not_called()


if __name__=='__main__':unittest.main()
