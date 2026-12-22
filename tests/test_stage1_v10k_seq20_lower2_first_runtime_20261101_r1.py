"""FIRST one binding of sole t26107; no old runtime/science tests."""
import ast
import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts/revision'))
import observe_stage1_v10k_seq20_lower2_first_runtime_once_20261101_r1 as q


class NewT26107FirstRuntimeBinding(unittest.TestCase):
    def test_actual_candidate_lower_role_metadata_and_unstarted_scope(self):
        c=q.dispatch.context();receipt=q.dispatch.load(c,'receipt');manifest=q.dispatch.load(c,'manifest')
        row=dict(id=q.TASK,signature=c['signature'],cmd=receipt['command'],cwd=q.dispatch.ROOT,
            cpu_cores=12,ram_mb=65536,allowed_nodes=['node002'],max_auto_retry=0,status='queued')
        self.assertEqual(q.candidate(receipt,row),'NOT_STARTED_NO_SESSION')
        wanted=q.expected_metadata(manifest)
        self.assertEqual((wanted['scheduler_task_id'],wanted['node'],wanted['sequence'],wanted['child_index']),('t26107','node002',20,1))
        self.assertEqual(wanted['interval'],[1.009375,1.0109375]);self.assertEqual(wanted['dependency_role'],'failed_child_bisection_lower')
        self.assertEqual(wanted['preceding_comparison_task'],'t24650');self.assertEqual(wanted['failed_parent']['task_id'],'t24653')
        self.assertFalse(wanted['bisection']['shared_midpoint_observed']);self.assertIsNone(manifest['expected_count'])
        changed=copy.deepcopy(receipt);changed['source_members'][1]['bytes']=6131
        with self.assertRaises(RuntimeError):q.candidate(changed,row)
        with self.assertRaises(RuntimeError):q.expected_metadata(dict(manifest,child_index=2))
        with patch.object(q.dispatch,'load',return_value=receipt),patch.object(q.dispatch.records,'exact_queue_records',return_value={q.TASK:row}),\
                patch.object(q.dispatch.access,'KeyObservationSession') as session,patch.object(q,'save') as save:
            result=q.observe()
        self.assertEqual(result['state'],'T26107_NOT_STARTED_NO_SESSION');self.assertEqual(result['remote_requests'],0)
        session.assert_not_called();save.assert_not_called()
        ast.parse(Path(q.__file__).read_bytes(),feature_version=(3,10))


if __name__=='__main__':unittest.main()
