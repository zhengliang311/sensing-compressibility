"""Only new pre-CLI hold continuation and new-receipt collection contracts."""
import base64
from contextlib import contextmanager, redirect_stdout
import copy
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts/revision'))
import continue_stage2_eea_tikhonov_pilot_after_resource_accounting_hold_once_20261125_r1 as c


@contextmanager
def fixture():
    path=ROOT/'logs'/('eea_continuation_contract_'+uuid.uuid4().hex);path.mkdir(mode=0o777)
    yield path


def session_for(reply):
    session=Mock(selected_gateway='GPU2')
    session.__enter__=Mock(return_value=session);session.__exit__=Mock(return_value=False)
    session.node.return_value=reply
    return Mock(return_value=session),session


class EEAResourceHoldContinuationContracts(unittest.TestCase):
    def test_actual_original_hold_allows_one_new_cli_not_queued_candidate_reservations(self):
        old_base=c.original.BASE;item=c.original_hold()
        self.assertEqual((item['node'],item['budget'],item['cpu_cores'],item['ram_mb']),('node004',3,1,4096))
        raw=json.loads(Path(str(old_base)+'.visibility.json').read_text(encoding='utf-8'))
        facts=json.loads(raw['stdout']);facts['captured_epoch']=time.time()
        with self.assertRaisesRegex(RuntimeError,'reached CLI'):
            c.original_hold(exists=lambda path:path.name.endswith('.submission_result.json'))
        original_records={Path(str(old_base)+'.'+label+'.json').relative_to(ROOT).as_posix():
            json.loads(Path(str(old_base)+'.'+label+'.json').read_text(encoding='utf-8'))
            for label in ('submission_intent','visibility','submit.disposition')}
        altered=copy.deepcopy(original_records)
        altered[Path(str(old_base)+'.submit.disposition.json').relative_to(ROOT).as_posix()]['error']='uncertain submit'
        with self.assertRaisesRegex(RuntimeError,'pre-CLI resource hold differs'):
            c.original_hold(read_record=altered.__getitem__,exists=lambda path:False)
        with fixture() as tmp:
            task='t999021'
            queue=[dict(id='t999099',signature='other-task',status='queued',node=None,allowed_nodes=['node004','node005'],
                cpu_cores=1000,ram_mb=999999)]
            records=SimpleNamespace(STATE=tmp,CLI='mock-scheduleurm.cmd',queue_tasks=Mock(return_value=queue),
                exact_queue_records=Mock(return_value={task:dict(item,id=task)}))
            factory,session=session_for(c.access.transport.Result(json.dumps(facts),'',0))
            cli=Mock(return_value=subprocess.CompletedProcess([],0,'submitted '+task+'\n',''))
            with patch.object(c,'BASE',tmp/'dispatch'),patch.object(c,'records',records),patch.object(c,'require_review'), \
                    patch.object(c.access,'KeyObservationSession',factory),patch.object(c.subprocess,'run',cli):
                receipt=c.submit()
                self.assertEqual(receipt,c.receipt_for(item,task))
                self.assertEqual(c.original.BASE,old_base)
                self.assertEqual(json.loads((tmp/'dispatch.submission_result.json').read_text())['stdout'],'submitted '+task+'\n')
                self.assertTrue(json.loads((tmp/'dispatch.fresh_admission.json').read_text())['queued_candidate_requests_not_counted_as_per_node_reservations'])
                self.assertEqual(session.node.call_count,1);self.assertEqual(cli.call_count,1)
                with self.assertRaisesRegex(RuntimeError,'consumed'):c.submit()
                self.assertEqual(cli.call_count,1)
                records.queue_tasks.return_value=[dict(item,id='t999022')]
                with self.assertRaisesRegex(RuntimeError,'current task'):c.no_existing_task(item)

    def test_new_receipt_only_and_original_small_exit_collector(self):
        item=c.original.descriptor('node004');task='t999023';wanted=c.original.expected_complete(task,'node004')
        with fixture() as tmp:
            output=tmp/'worker';output.mkdir();body=json.dumps(wanted).encode();(output/'complete.json').write_bytes(body)
            exit_path=tmp/'original.exit';exit_path.write_text('0\t1000\tsynthetic-token\n',encoding='utf-8')
            args=['read','node004',task,str(exit_path),'synthetic-token',str(tmp/'unread.log'),str(output),'0',json.dumps(wanted)]
            stream=io.StringIO()
            with patch.object(sys,'argv',args),patch.object(socket,'gethostname',return_value='node004'), \
                    patch.object(os,'getuid',return_value=1004,create=True),patch.object(os,'getgid',return_value=1008,create=True),redirect_stdout(stream):
                exec(c.original.protocol.SMALL_SOURCE,{})
            captured=json.loads(stream.getvalue());self.assertEqual(base64.b64decode(captured['data_base64']),body)
            captured['remote_path']=item['output']+'/complete.json'  # Synthetic transport maps the local fixture path.
            factory,session=session_for(c.access.transport.Result(json.dumps(captured),'',0))
            row=dict(item,id=task,status='running',exit_code=None)
            records=SimpleNamespace(exact_queue_records=Mock(return_value={task:row}))
            with patch.object(c,'BASE',tmp/'continuation'),patch.object(c,'DESTINATION',tmp/'originals'), \
                    patch.object(c,'require_review'),patch.object(c,'records',records),patch.object(c.access,'KeyObservationSession',factory):
                c.save('receipt',c.receipt_for(item,task))
                result=c.collect();self.assertEqual(result['state'],'EEA_K3_CONTINUATION_NOT_TERMINAL_NO_SESSION')
                factory.assert_not_called()
                row.update(status='done',exit_code=0,exit_status_token='synthetic-token',
                    exit_status_path='/tmp/scheduleurm_exit_'+task+'_token',log_path='/tmp/sched_'+task+'.log')
                result=c.collect()
                self.assertEqual((c.DESTINATION/'complete.json').read_bytes(),body)
                self.assertFalse(result['scientific_acceptance']);self.assertTrue(result['original_exit_token_matches'])
                self.assertEqual(session.node.call_count,1)
                with self.assertRaisesRegex(RuntimeError,'consumed'):c.collect()
                self.assertEqual(session.node.call_count,1)


if __name__=='__main__':unittest.main()
