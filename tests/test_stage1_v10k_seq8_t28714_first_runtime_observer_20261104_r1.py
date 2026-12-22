"""FIRST1 only: new confirmed observer identity and explicit null predecessor."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts/revision'))
import observe_stage1_v10k_seq8_t28714_first_runtime_once_20261104_r1 as observer


class FirstNewConfirmedObserver(unittest.TestCase):
    def test_first_actual_new_receipt_manifest_and_null_predecessor_scope(self):
        c = observer.dispatch.context(); receipt = observer.dispatch.load(c, 'receipt')
        task = dict(id=observer.TASK, signature=c['signature'], cmd=receipt['command'], cwd=observer.dispatch.ROOT,
            cpu_cores=12, ram_mb=65536, allowed_nodes=[observer.NODE], max_auto_retry=0, node=observer.NODE,
            status='running', exit_status_path='/tmp/scheduleurm_exit_t28714_fixture', exit_status_token='fixture-token',
            log_path='/tmp/sched_t28714.log')
        self.assertEqual(observer.candidate(receipt, task), 'STARTED_CANDIDATE')
        metadata = observer.expected_metadata(observer.dispatch.load(c, 'manifest'))
        self.assertEqual((metadata['scheduler_task_id'], metadata['node'], metadata['run_id']),
            ('t28714', 'node002', 'seq8_lower1_scalar_metadata_continuation_09875000_09937500_r3_scheduleurm_20261104T080638Z'))
        self.assertIsNone(metadata['preceding_comparison_task'])
        self.assertIsNone(metadata['scientific_binding']['scalar']['task_id'])
        self.assertEqual(metadata['dependency_binding']['scalar']['source_record'], observer.dispatch.worker.RELEASE)
        self.assertEqual((observer.WORKER_BYTES, observer.REMOTE_MANIFEST_BYTES), (9055, 6940))
        self.assertEqual(observer.SOURCE, observer.pure.SOURCE)
        self.assertNotIn('t28708', observer.SOURCE)
        self.assertNotEqual(c['snapshot'], 'code_snapshots/stage1_v10k_seq8_lower1_verifiedfirst_20261104_r1')


if __name__ == '__main__': unittest.main()
