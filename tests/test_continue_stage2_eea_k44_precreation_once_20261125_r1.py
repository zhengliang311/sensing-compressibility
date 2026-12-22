"""New44 pre-creation authority and new receipt/collection contracts; no remote."""
import base64
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts/revision'))
import continue_stage2_eea_k44_precreation_once_20261125_r1 as c


class New44ContinuationContracts(unittest.TestCase):
    def temporary(self):
        path=ROOT/'logs'/('eea44_new_continuation_contract_'+uuid.uuid4().hex)
        path.mkdir(mode=0o777)
        return path

    def test_exact_failure_authority_receipt_absence_and_current_archive_exclusion(self):
        tmp=self.temporary()
        documents={key:json.loads((ROOT/key).read_text(encoding='utf-8'))
            for key in (c.AUTHORITY,c.FAILURE,c.OLD_INTENT,c.OLD_RESULT)}
        documents[c.REVIEW]=dict(independent='PASS',reviewed_controller=c.CONTROLLER)
        with patch.object(c.prior,'require_review'),patch.object(c,'OLD_RECEIPT',tmp/'old.receipt.json'):
            c.require_review(documents.__getitem__)
            wrong=copy.deepcopy(documents);wrong[c.FAILURE]['main']='PENDING_ROOT'
            with self.assertRaisesRegex(RuntimeError,'failure proof'):c.require_review(wrong.__getitem__)
            wrong=copy.deepcopy(documents);wrong[c.FAILURE]['new_task_created_by_this_invocation']=True
            with self.assertRaisesRegex(RuntimeError,'failure proof'):c.require_review(wrong.__getitem__)
            with (tmp/'old.receipt.json').open('x',encoding='utf-8') as stream:stream.write('{}')
            with self.assertRaisesRegex(RuntimeError,'receipt absence'):c.require_review(documents.__getitem__)
        item=c.prior.descriptor(44,'node002')
        self.assertEqual(item['signature'],documents[c.OLD_INTENT]['signature'])
        self.assertEqual((item['cpu_cores'],item['ram_mb'],item['max_auto_retry']),(1,4096,0))
        self.assertIn('timeout 7200s',item['cmd']);self.assertIn('--budget 44 --write',item['cmd'])
        scheduler=SimpleNamespace(STATE=tmp,queue_tasks=Mock(return_value=[]))
        with patch.object(c.prior,'records',scheduler):
            c.prior.no_existing_task(item)
            scheduler.queue_tasks.return_value=[dict(signature=item['signature'])]
            with self.assertRaisesRegex(RuntimeError,'current task'):c.prior.no_existing_task(item)
            scheduler.queue_tasks.return_value=[]
            with (tmp/'queue_archive.jsonl').open('x',encoding='utf-8') as stream:
                stream.write(json.dumps(dict(signature=item['signature']))+'\n')
            with self.assertRaisesRegex(RuntimeError,'archived'):c.prior.no_existing_task(item)

    def test_single_new_receipt_original18_admission_deferred_collection_and_failure_stop(self):
        tmp=self.temporary();base=tmp/'new';destination=tmp/'originals'/'k0044'
        profile=c.prior.admitted_profile(44)
        item=c.prior.descriptor(44,'node002');task='t999044'
        row=dict(item,id=task,status='running')
        scheduler=SimpleNamespace(STATE=tmp,CLI='mock-scheduleurm.cmd',queue_tasks=Mock(return_value=[]),
            exact_queue_records=Mock(return_value={task:row}))
        inputs=c.original.required_inputs();self.assertEqual(len(inputs),18)
        facts=dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node='node002',case='eea_l0',uid=1004,gid=1008,
            runtime=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1'),source_bindings=c.original.expected_sources(),
            resource_ready=True,arrays_read=False,scientific_execution=False,capacity_reserved=False,
            inputs=[dict(role=key,path=value['path'],ready=True) for key,value in inputs.items()],
            mem_available_kib=32*1024**2,affinity_cpu_count=8,load1m=0.,captured_epoch=1.)
        session=Mock(selected_gateway='GPU1');session.__enter__=Mock(return_value=session);session.__exit__=Mock(return_value=False)
        session.node.return_value=c.access.transport.Result(json.dumps(facts),'',0)
        factory=Mock(return_value=session)
        cli=Mock(return_value=subprocess.CompletedProcess([],0,'submitted '+task+'\n',''))
        with patch.object(c,'BASE',base),patch.object(c,'DESTINATION',destination),patch.object(c,'records',scheduler), \
                patch.object(c.prior,'records',scheduler),patch.object(c,'require_review'), \
                patch.object(c.prior,'save',side_effect=AssertionError('old entry must not write')), \
                patch.object(c.access,'KeyObservationSession',factory),patch.object(c.subprocess,'run',cli):
            receipt=c.submit('node002')
            self.assertEqual(receipt,c.receipt_for(item,task,profile))
            self.assertFalse(receipt['original_failed_entry_replayed']);self.assertFalse(receipt['original_calibration_source_reinstalled'])
            self.assertEqual(json.loads(Path(str(base)+'.submission_result.json').read_text())['stdout'],'submitted '+task+'\n')
            self.assertEqual(cli.call_count,1);self.assertEqual(session.node.call_count,1)
            self.assertEqual(cli.call_args.kwargs['env']['SCHEDULEURM_STATE_DIR'],str(tmp))
            self.assertEqual(cli.call_args.kwargs['env']['SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS'],'0')
            self.assertTrue(all(key not in cli.call_args.kwargs['env'] for key in c.access.PASSWORD_ENVIRONMENTS))
            with self.assertRaisesRegex(RuntimeError,'consumed'):c.submit('node002')
            self.assertEqual(c.collect()['state'],c.NOT_TERMINAL);self.assertEqual(session.node.call_count,1)
            row.update(status='running',terminal_transition_deferred=True,backend_finished_at=1.,exit_code=0,
                exit_status_token='synthetic-token',exit_status_path='/tmp/scheduleurm_exit_'+task+'_token',log_path='/tmp/sched_'+task+'.log')
            body=json.dumps(c.prior.expected_complete(44,task,'node002')).encode()
            captured=dict(state='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY',task_id=task,node='node002',original_exit_code=0,
                original_exit_token_matches=True,remote_path=item['output']+'/complete.json',bytes=len(body),
                data_base64=base64.b64encode(body).decode())
            session.node.return_value=c.access.transport.Result(json.dumps(captured),'',0)
            report=c.collect();self.assertEqual((ROOT/report['original']).read_bytes(),body)
            self.assertFalse(report['scientific_acceptance']);self.assertEqual(report['budget'],44)
            self.assertEqual(session.node.call_count,2)
            with self.assertRaisesRegex(RuntimeError,'consumed'):c.collect()
            failure_base=tmp/'failed_new'
            session.node.return_value=c.access.transport.Result('retained incomplete','remote diagnostic',1)
            with patch.object(c,'BASE',failure_base):
                for key in c.access.PASSWORD_ENVIRONMENTS:os.environ[key]='synthetic-test-only'
                code=c.main(['submit','--node','node002'])
                self.assertEqual(code,2)
                self.assertTrue(all(key not in os.environ for key in c.access.PASSWORD_ENVIRONMENTS))
                result=json.loads(Path(str(failure_base)+'.visibility.json').read_text())
                self.assertEqual((result['returncode'],result['stdout']),(1,'retained incomplete'))
                self.assertFalse(Path(str(failure_base)+'.receipt.json').exists())
                self.assertEqual(cli.call_count,1);self.assertEqual(session.node.call_count,3)


if __name__=='__main__':unittest.main()
