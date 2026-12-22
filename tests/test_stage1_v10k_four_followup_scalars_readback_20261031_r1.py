"""FIRST own-four summary binding and no-Session waiting; metadata only."""
import ast
import base64
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts/revision'))
import readback_stage1_v10k_four_followup_scalars_once_20261031_r1 as readback


class NewFourSummaryContracts(unittest.TestCase):
    def fixture(self):
        control=readback.control;config=json.loads(control.CONFIG.read_text(encoding='utf-8'))
        items=[control.task(case,['node002']) for case in readback.CASES]
        prepared=dict(state='FOUR_NEW_FOLLOWUP_SCALARS_PREPARED_NOT_SUBMITTED',source_binding=config,tasks=items)
        receipts=[dict(item,state='NEW_SCALAR_FOLLOWUP_SUBMITTED_NOT_ACCEPTED',task_id='t'+str(99001+i),scientific_acceptance=False) for i,item in enumerate(items)]
        rows={}
        for receipt in receipts:
            task=receipt['task_id'];rows[task]=dict(id=task,signature=receipt['signature'],cmd=receipt['command'],cwd=control.ROOT,
                cpu_cores=1,ram_mb=1024,allowed_nodes=['node002'],max_auto_retry=0,status='done',node='node002',exit_code=0,
                exit_status_path='/synthetic/'+task+'.exit',exit_status_token='synthetic-token-'+task,log_path='/synthetic/'+task+'.log')
        return prepared,receipts,rows,config

    def test_own_four_receipts_and_bounded_complete_including_diagnostic_hold(self):
        prepared,receipts,rows,config=self.fixture();bound=readback.bind_tasks(prepared,receipts,rows,config)
        self.assertEqual([case for case,_item,_row in bound],list(readback.CASES))
        for case,item,row in bound:
            wanted=readback.expected_complete(config,case,row)
            result=(dict(comparison_passed=None,diagnostic_only=True,original_modal_disagreement_hold_remains=True)
                if case=='seq14_modal_diagnostic' else dict(comparison_passed=case!='seq16_tree'))
            value=dict(wanted,result=result,start_resources=dict(cpu=1,virtual_limit_bytes=1073741824))
            body=json.dumps(value).encode();self.assertLessEqual(len(body),16384)
            observed=dict(state='FOLLOWUP_SCALAR_SMALL_COMPLETE_CAPTURED_ONLY',task_id=row['id'],node='node002',uid=1004,gid=1008,
                original_exit='0\t1793450000.0\t'+row['exit_status_token'],original_exit_code=0,original_exit_token_matches=True,array_bodies_read=False,
                remote_path=item['output']+'/complete.json',bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
            captured,decoded=readback.decode_complete(observed,row,item,wanted)
            self.assertEqual(captured,body);self.assertEqual(decoded['result'],result)
            observed['bytes']=16385
            with self.assertRaisesRegex(RuntimeError,'byte bound'):readback.decode_complete(observed,row,item,wanted)
        ast.parse(readback.SOURCE,feature_version=(3,10));ast.parse(Path(readback.__file__).read_bytes(),feature_version=(3,10))

    def test_one_unfinished_own_task_means_no_session_or_consumption(self):
        prepared,receipts,rows,config=self.fixture();rows[receipts[-1]['task_id']]['status']='queued'
        with patch.object(readback.control,'read_record',side_effect=[prepared,receipts,config]),patch.object(readback.control.records,'exact_queue_records',return_value=rows),\
                patch.object(readback.control.access,'KeyObservationSession') as session,patch.object(readback,'save') as save:
            report=readback.execute()
        self.assertEqual(report['state'],readback.WAIT);self.assertEqual(report['remote_requests'],0)
        session.assert_not_called();save.assert_not_called()


if __name__=='__main__':unittest.main()
