"""FIRST3 new t28708 identity/absent-receipt/selected-failure contracts only."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/revision'))
import observe_stage1_v10k_seq8_t28708_first_runtime_once_20261104_r1 as observer


def actual_receipt_and_fixture_task():
    c = observer.dispatch.context(); receipt = observer.dispatch.load(c, 'receipt')
    return receipt, dict(id=observer.TASK, signature=c['signature'], cmd=receipt['command'], cwd=observer.dispatch.ROOT,
        cpu_cores=12, ram_mb=65536, allowed_nodes=[observer.NODE], max_auto_retry=0, node=observer.NODE,
        status='failed', exit_status_path='/tmp/scheduleurm_exit_t28708_fixture', exit_status_token='fixture-token',
        log_path='/tmp/sched_t28708.log')


class FirstExactObserver(unittest.TestCase):
    def test_first_confirmed_sole_actual_receipt_and_new_task_binding(self):
        receipt, task = actual_receipt_and_fixture_task()
        self.assertEqual(observer.candidate(receipt, task), 'STARTED_CANDIDATE')
        with self.assertRaises(RuntimeError): observer.candidate(receipt, {**task, 'id': 't26107'})
        self.assertEqual(observer.SOURCE, observer.pure.SOURCE)
        self.assertNotIn('t26107', observer.SOURCE)

    def test_first_original_record_predecessor_and_absent_receipt_terminal_are_not_runtime_acceptance(self):
        manifest = observer.dispatch.load(observer.dispatch.context(), 'manifest')
        metadata = observer.expected_metadata(manifest)
        self.assertEqual(metadata['sequence'], 8)
        self.assertEqual(metadata['prefix'], 'all4_w10_09875000_09937500_recert_r3')
        self.assertNotIn('preceding_comparison_task', metadata)
        self.assertEqual(metadata['scientific_binding']['scalar']['source_record'], observer.dispatch.worker.RELEASE)
        value = dict(task_id=observer.TASK, node=observer.NODE, run_id=observer.RUN, prefix=metadata['prefix'],
            interval=metadata['interval'], sequence=8, child_index=1, uid=1004, gid=1008, phase='first_runtime',
            capture_complete=True, source_audit=False, arrays_read=False, new_hashes=False,
            saved_worker_runtime_metadata_only=True, live_cpu_fd_chain_observed=False, scientific_execution=False,
            scientific_acceptance=False, receipt=None, latest_heartbeat=None, worker_exit=None,
            original_scheduler_exit=dict(exit_code=1, token_matches=True))
        result = observer.qualify(value)
        self.assertFalse(result['worker_receipt_observed'])
        self.assertFalse(result['initial_saved_CPU_lock_AS_affinity_chain_accepted'])
        self.assertFalse(result['scientific_acceptance'])

    def test_first_selected_failure_result_retained_and_no_reconnect(self):
        receipt, task = actual_receipt_and_fixture_task(); session = Mock()
        session.selected_gateway = 'GPU2'
        session.node.return_value = SimpleNamespace(returncode=1, stdout='partial retained', stderr='bounded failure')
        manager = Mock(); manager.__enter__ = Mock(return_value=session); manager.__exit__ = Mock(return_value=False)
        review = dict(independent='PASS', reviewed_observer=observer.OBSERVER)
        with patch.object(observer.dispatch, 'read_record', return_value=review), \
                patch.object(observer.dispatch.records, 'exact_queue_records', return_value={observer.TASK: task}), \
                patch.object(observer.dispatch.access, 'KeyObservationSession', return_value=manager) as opening, \
                patch.object(observer, 'save') as saved:
            with self.assertRaisesRegex(RuntimeError, 'no later request/reconnect/replay'): observer.observe()
            self.assertEqual(opening.call_count, 1); self.assertEqual(session.node.call_count, 1)
            self.assertEqual(saved.call_args_list[-1].args, ('result', dict(selected_gateway='GPU2', returncode=1,
                stdout='partial retained', stderr='bounded failure')))


if __name__ == '__main__': unittest.main()
