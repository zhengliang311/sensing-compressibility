"""FIRST two RAM-only bindings for the genuinely new seq16 upper1 controller."""
import copy
import importlib.util
import os
from pathlib import Path
import unittest
from unittest import mock

SOURCE = Path(__file__).resolve().parents[1] / 'scripts/revision/observe_stage1_v10k_seq16_upper1_first_runtime_once_20261030_r1.py'
SPEC = importlib.util.spec_from_file_location('sole_seq16_upper1_first_runtime', SOURCE)
q = importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(q)


class NewUpper1FirstRuntimeContracts(unittest.TestCase):
    def test_single_controller_binding_and_queued_scope_remains_unconsumed(self):
        c=q.dispatch.context(); target=q.dispatch.worker.TARGET
        receipt=dict(state='NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED',target_key=q.dispatch.worker.KEY,
            task_id=q.TASK,run_id=q.RUN,prefix=target['prefix'],interval=target['interval'],signature=c['signature'],
            allowed_nodes=[q.NODE],cpu_cores=12,ram_mib=65536,max_auto_retry=0,result_sync=False,scientific_acceptance=False,
            expected_count=None,startup_order=q.dispatch.STARTUP_ORDER,
            source_members=[dict(name=q.dispatch.WORKER,bytes=6882),dict(name='configs/target.json',bytes=5634)],
            command=q.dispatch.phase_command(c,q.RUN))
        task=dict(id=q.TASK,signature=c['signature'],cmd=receipt['command'],cwd=q.dispatch.ROOT,
            cpu_cores=12,ram_mb=65536,allowed_nodes=[q.NODE],max_auto_retry=0,status='queued')
        self.assertEqual(q.candidate(receipt,task),'NOT_STARTED_NO_SESSION')
        self.assertFalse(hasattr(q.dispatch,'TARGETS'))
        with self.assertRaises(RuntimeError): q.candidate(dict(receipt,task_id='t23150'),task)
        bad=copy.deepcopy(receipt);bad['source_members'][1]['bytes']=5635
        with self.assertRaises(RuntimeError): q.candidate(bad,task)

    def test_new_upper_metadata_and_actual_failure_cleanup(self):
        c=q.dispatch.context(); manifest=dict(q.dispatch.worker.TARGET,schema=q.dispatch.NAME,target_key=q.dispatch.worker.KEY,
            run_id=q.RUN,code_snapshot=c['snapshot'],expected_count=None,
            execution_protocol='scheduleurm_seq16_upper1_verifiedfirst_20261030_r1',startup_order=q.dispatch.STARTUP_ORDER)
        wanted=q.expected_metadata(manifest)
        self.assertEqual((wanted['sequence'],wanted['child_index'],wanted['preceding_comparison_task']),(16,2,'t23152'))
        with self.assertRaises(RuntimeError): q.expected_metadata(dict(manifest,interval=[.8125,.81875]))
        with mock.patch.dict(os.environ,{name:'synthetic' for name in q.dispatch.access.PASSWORD_ENVIRONMENTS}), \
                mock.patch.object(q,'observe',side_effect=RuntimeError('selected request failed')), \
                mock.patch.object(q,'save'),mock.patch('builtins.print'):
            self.assertEqual(q.main(['--observe']),2)
            self.assertTrue(all(name not in os.environ for name in q.dispatch.access.PASSWORD_ENVIRONMENTS))


if __name__=='__main__':
    unittest.main()
