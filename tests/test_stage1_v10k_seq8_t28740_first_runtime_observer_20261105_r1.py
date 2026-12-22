"""FIRST1 only for the new confirmed task and actual lower2 receipt/manifest."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/revision'))
import observe_stage1_v10k_seq8_t28740_first_runtime_once_20261105_r1 as observer


class FirstConfirmedLower2Observer(unittest.TestCase):
    def test_first_new_task_manifest_interval_null_predecessor_and_not_started_no_session(self):
        c = observer.dispatch.context(); receipt = observer.dispatch.load(c, 'receipt')
        task = dict(id=observer.TASK, signature=c['signature'], cmd=receipt['command'], cwd=observer.dispatch.ROOT,
            cpu_cores=12, ram_mb=65536, allowed_nodes=[observer.NODE], max_auto_retry=0, node=None, status='launching')
        self.assertEqual(observer.candidate(receipt, task), 'NOT_STARTED_NO_SESSION')
        task.update(node=observer.NODE, status='running', exit_status_path='/tmp/scheduleurm_exit_t28740_fixture.status',
            exit_status_token='new-task-fixture-token', log_path='/tmp/sched_t28740.log')
        self.assertEqual(observer.candidate(receipt, task), 'STARTED_CANDIDATE')
        metadata = observer.expected_metadata(observer.dispatch.load(c, 'manifest'))
        self.assertEqual((metadata['scheduler_task_id'], metadata['node'], metadata['run_id']),
            ('t28740', 'node002', 'seq8_lower2_verifiedfirst_09875000_09906250_r3_scheduleurm_20261105T024832Z'))
        self.assertEqual(metadata['interval'], [.9875, .990625])
        self.assertEqual(metadata['failed_parent']['task_id'], 't28714')
        self.assertEqual(metadata['bisection']['upper_interval'], [.990625, .99375])
        self.assertIsNone(metadata['preceding_comparison_task'])
        self.assertIsNone(metadata['scientific_binding']['scalar']['task_id'])
        self.assertEqual(metadata['dependency_binding']['scalar']['source_record'], observer.dispatch.worker.RELEASE)
        self.assertEqual((observer.WORKER_BYTES, observer.REMOTE_MANIFEST_BYTES), (9843, 7610))
        self.assertEqual(observer.SOURCE, observer.pure.SOURCE)
        self.assertNotIn('t28714', observer.SOURCE)


if __name__ == '__main__': unittest.main()
