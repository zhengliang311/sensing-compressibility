"""FIRST two bindings of the new sole t24653 saved-runtime observation."""
import ast
import copy
import importlib.util
import os
from pathlib import Path
import unittest
from unittest import mock

SOURCE=Path(__file__).resolve().parents[1]/'scripts/revision/observe_stage1_v10k_seq20_upper1_first_runtime_once_20261031_r1.py'
SPEC=importlib.util.spec_from_file_location('sole_seq20_upper1_first_runtime',SOURCE)
q=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(q)


class NewT24653FirstRuntimeContracts(unittest.TestCase):
    def test_actual_sole_receipt_and_not_started_does_not_consume_or_connect(self):
        c=q.dispatch.context();receipt=q.dispatch.load(c,'receipt')
        task=dict(id=q.TASK,signature=c['signature'],cmd=receipt['command'],cwd=q.dispatch.ROOT,
            cpu_cores=12,ram_mb=65536,allowed_nodes=[q.NODE],max_auto_retry=0,status='queued')
        self.assertEqual(q.candidate(receipt,task),'NOT_STARTED_NO_SESSION')
        self.assertEqual(receipt['source_members'],[dict(name=q.dispatch.WORKER,bytes=6940),dict(name='configs/target.json',bytes=5672)])
        with mock.patch.object(q.dispatch,'load',return_value=receipt),mock.patch.object(q.dispatch.records,'exact_queue_records',return_value={q.TASK:task}),\
                mock.patch.object(q.dispatch.access,'KeyObservationSession') as session,mock.patch.object(q,'save') as save:
            result=q.observe()
        self.assertEqual(result['state'],'T24653_NOT_STARTED_NO_SESSION');self.assertEqual(result['remote_requests'],0)
        session.assert_not_called();save.assert_not_called()
        changed=copy.deepcopy(receipt);changed['source_members'][1]['bytes']=5673
        with self.assertRaises(RuntimeError):q.candidate(changed,task)
        with self.assertRaises(RuntimeError):q.candidate(dict(receipt,task_id='t23168'),task)

    def test_actual_manifest_new_metadata_saved_qualify_and_failure_cleanup(self):
        manifest=q.dispatch.load(q.dispatch.context(),'manifest');wanted=q.expected_metadata(manifest)
        self.assertEqual((wanted['scheduler_task_id'],wanted['node'],wanted['sequence'],wanted['child_index'],wanted['preceding_comparison_task']),('t24653','node002',20,2,'t24650'))
        self.assertEqual(wanted['interval'],[1.009375,1.0125]);self.assertIsNone(manifest['expected_count'])
        with self.assertRaises(RuntimeError):q.expected_metadata(dict(manifest,interval=[1.00625,1.009375]))
        value=dict(task_id=q.TASK,node=q.NODE,run_id=q.RUN,prefix=q.dispatch.worker.TARGET['prefix'],interval=[1.009375,1.0125],
            sequence=20,child_index=2,uid=1004,gid=1008,phase='first_runtime',capture_complete=True,
            source_audit=False,arrays_read=False,new_hashes=False,saved_worker_runtime_metadata_only=True,
            live_cpu_fd_chain_observed=False,scientific_execution=False,scientific_acceptance=False,
            worker_exit=None,original_scheduler_exit=None)
        with mock.patch.object(q.pure.saved,'saved_runtime_summary',return_value={'state':'SAVED_RUNTIME_ONLY'}) as summary:
            self.assertEqual(q.qualify(value),{'state':'SAVED_RUNTIME_ONLY'});summary.assert_called_once_with(value)
        with mock.patch.dict(os.environ,{name:'synthetic' for name in q.dispatch.access.PASSWORD_ENVIRONMENTS}),\
                mock.patch.object(q,'observe',side_effect=RuntimeError('selected request failed')),mock.patch.object(q,'save'),mock.patch('builtins.print'):
            self.assertEqual(q.main(['--observe']),2)
            self.assertTrue(all(name not in os.environ for name in q.dispatch.access.PASSWORD_ENVIRONMENTS))
        ast.parse(SOURCE.read_bytes(),feature_version=(3,10))


if __name__=='__main__':unittest.main()
