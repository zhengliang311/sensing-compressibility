"""New controller contracts: real source interfaces, synthetic transport/queue only."""
import base64
from contextlib import contextmanager, redirect_stdout
import io
import json
import os
from pathlib import Path
import pathlib
import socket
import subprocess
import sys
from types import SimpleNamespace
import unittest
import uuid
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts/revision'))
import prepare_submit_stage2_eea_tikhonov_pilot_once_20261125_r1 as c


@contextmanager
def temporary_fixture(prefix,dir):
    # tempfile's mode0700 directory ACL is inaccessible in this Windows sandbox.
    # Keep these small synthetic fixtures, separate from actual dispatch evidence.
    path=Path(dir)/(prefix+uuid.uuid4().hex)
    path.mkdir(mode=0o777)
    yield str(path)


class EEAPilotControllerContracts(unittest.TestCase):
    def review_records(self):
        return {
            c.WORKER_REVIEW:dict(independent='PASS',reviewed_worker=c.WORKER,reviewed_config=c.CONFIG),
            c.REVIEW:dict(independent='PASS',reviewed_controller=c.CONTROLLER),
            c.AUTHORITY:dict(state='HUMAN_AUTHORIZED_EEA_TRAIN_ONLY_TIKHONOV_K3_PILOT',case='eea_l0',budget=3,
                remaining_budgets_released=False,max_auto_retry=0,result_sync=False),
            c.CONFIG:c.worker.binding_definition(),
        }

    def facts(self,node):
        return dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node=node,case='eea_l0',uid=1004,gid=1008,
            inputs=[dict(role=role,path=row['path'],ready=True) for role,row in c.required_inputs().items()],
            runtime=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1'),source_bindings=c.expected_sources(),
            resource_ready=True,arrays_read=False,scientific_execution=False,capacity_reserved=False,
            mem_available_kib=32*1024**2,affinity_cpu_count=8,load1m=0.,captured_epoch=1.)

    def session_factory(self,reply):
        session=Mock(selected_gateway='GPU1')
        session.__enter__=Mock(return_value=session);session.__exit__=Mock(return_value=False)
        session.node.return_value=reply
        return Mock(return_value=session),session

    def test_real_eea_binding_and_original_imports_replace_shared_optional_load(self):
        self.assertFalse(hasattr(c.worker,'definition'))
        self.assertFalse(hasattr(c.worker,'load_math'))
        sources={role:dict(path=str(ROOT/'scripts/revision'/name)) for role,name in (
            ('mathematical_core','stage2_train_only_graph_signal_validation.py'),
            ('training_binding_source','stage2_three_mature_train_only_covariance_20261110_r1.py'))}
        namespace=dict(pathlib=pathlib)
        exec(c.LOAD_SOURCES,namespace)
        actual=namespace['load_actual_sources'](c.worker,sources)
        self.assertEqual(actual['training_case'],'eea_l0')
        self.assertEqual(actual['lambda_grid'],list(c.worker.LAMBDAS))
        self.assertEqual(actual['mathematical_core'],str(Path(sources['mathematical_core']['path']).resolve()))
        self.assertNotIn("if hasattr(worker,'load_math')",c.NODE)
        self.assertIn('binding!=worker.binding_definition()',c.NODE)
        self.assertIn('source_bindings=load_actual_sources(worker,inputs)',c.NODE)
        compile(c.NODE,'eea-pilot-node','exec')
        self.assertEqual(len(c.required_inputs()),18)
        records=self.review_records();c.require_reviews(records.__getitem__)
        records[c.AUTHORITY]['budget']=7
        with self.assertRaisesRegex(RuntimeError,'k3-only'):c.require_reviews(records.__getitem__)

    def test_sole_submit_retains_output_exact_queue_receipt_and_stops_failed_admission(self):
        original_review=c.require_reviews
        with temporary_fixture(prefix='eea_controller_contract_',dir=ROOT/'logs') as tmp:
            temporary=Path(tmp);item=c.descriptor('node003');task_id='t999001'
            queue_row=dict(item,id=task_id)
            local_records=SimpleNamespace(STATE=temporary,CLI='mock-scheduleurm.cmd',queue_tasks=Mock(return_value=[]),
                exact_queue_records=Mock(return_value={task_id:queue_row}))
            result=c.access.transport.Result(json.dumps(self.facts('node003')),'',0)
            factory,session=self.session_factory(result)
            cli=Mock(return_value=subprocess.CompletedProcess([],0,'submitted '+task_id+'\n',''))
            with patch.object(c,'BASE',temporary/'good'),patch.object(c,'records',local_records), \
                    patch.object(c,'require_reviews',lambda:original_review(self.review_records().__getitem__)), \
                    patch.object(c.access,'KeyObservationSession',factory),patch.object(c.subprocess,'run',cli):
                _,inventory=c.members();c.save('prepared',c.prepared(inventory))
                receipt=c.submit('node003')
                self.assertEqual(receipt,dict(item,state=c.SUBMITTED,task_id=task_id,result_sync=False,scientific_acceptance=False))
                self.assertEqual(json.loads((temporary/'good.submission_result.json').read_text())['stdout'],'submitted '+task_id+'\n')
                self.assertEqual(json.loads((temporary/'good.receipt.json').read_text()),receipt)
                argv=cli.call_args.args[0]
                for key,value in (('--cpu','1'),('--ram-mb','4096'),('--max-auto-retry','0'),('--allowed-node','node003')):
                    self.assertEqual(argv[argv.index(key)+1],value)
                self.assertIn('--skip-launch-staging',argv)
                self.assertEqual(cli.call_args.kwargs['env']['SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS'],'0')
                self.assertFalse(any(k in cli.call_args.kwargs['env'] for k in c.access.PASSWORD_ENVIRONMENTS))
                self.assertEqual(session.node.call_count,1)
                with self.assertRaisesRegex(RuntimeError,'consumed'):c.submit('node003')
                self.assertEqual(cli.call_count,1)
                with self.assertRaisesRegex(RuntimeError,'identity/resources'):
                    c.check_row(dict(queue_row,cmd=item['cmd'].replace('--budget 3','--budget 7')),item,task_id)
            failed=c.access.transport.Result('retained incomplete result','remote failure',2)
            failed_factory,failed_session=self.session_factory(failed);cli.reset_mock()
            with patch.object(c,'BASE',temporary/'failed'),patch.object(c,'records',local_records), \
                    patch.object(c,'require_reviews',lambda:original_review(self.review_records().__getitem__)), \
                    patch.object(c.access,'KeyObservationSession',failed_factory),patch.object(c.subprocess,'run',cli), \
                    patch.dict(os.environ,{k:'synthetic-test-only' for k in c.access.PASSWORD_ENVIRONMENTS}),redirect_stdout(io.StringIO()):
                c.save('prepared',c.prepared(inventory));code=c.main(['submit','--node','node003'])
                self.assertEqual(code,2);cli.assert_not_called();self.assertEqual(failed_session.node.call_count,1)
                self.assertFalse(any(k in os.environ for k in c.access.PASSWORD_ENVIRONMENTS))
                self.assertEqual(json.loads((temporary/'failed.visibility.json').read_text())['stdout'],'retained incomplete result')

    def test_original_small_reader_checks_actual_worker_summary_and_exit_token(self):
        wanted=c.expected_complete('t999002','node003')
        self.assertTrue({'uid','gid','output','launch_token'}.isdisjoint(wanted))
        with temporary_fixture(prefix='eea_small_reader_contract_',dir=ROOT/'logs') as tmp:
            temporary=Path(tmp);output=temporary/'worker_output';output.mkdir()
            complete=output/'complete.json';complete.write_text(json.dumps(wanted),encoding='utf-8')
            exit_path=temporary/'original.exit';exit_path.write_text('0\t1000\tsynthetic-token\n',encoding='utf-8')
            log=temporary/'original.log'
            argv=['reader','node003','t999002',str(exit_path),'synthetic-token',str(log),str(output),'0',json.dumps(wanted)]
            def execute():
                stream=io.StringIO()
                with patch.object(sys,'argv',argv),patch.object(socket,'gethostname',return_value='node003'), \
                        patch.object(os,'getuid',return_value=1004,create=True),patch.object(os,'getgid',return_value=1008,create=True),redirect_stdout(stream):
                    exec(c.protocol.SMALL_SOURCE,{})
                return json.loads(stream.getvalue())
            result=execute()
            self.assertEqual(result['original_exit_code'],0);self.assertTrue(result['original_exit_token_matches'])
            self.assertEqual(base64.b64decode(result['data_base64']),complete.read_bytes())
            wrong=dict(wanted,case='epa_88101_l1');complete.write_text(json.dumps(wrong),encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError,'identity/scope'):execute()
            exit_path.write_text('1\t1000\tsynthetic-token\n',encoding='utf-8');log.write_text('synthetic failure before publication',encoding='utf-8');argv[7]='1'
            failed=execute()
            self.assertEqual(failed['state'],'NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY')
            self.assertNotIn('data_base64',failed)
            argv[4]='different-token'
            with self.assertRaisesRegex(RuntimeError,'token/time'):execute()

    def test_collector_first_copy_is_not_acceptance_and_cannot_repeat(self):
        original_review=c.require_reviews
        with temporary_fixture(prefix='eea_collect_contract_',dir=ROOT/'logs') as tmp:
            temporary=Path(tmp);task_id='t999003';item=c.descriptor('node003')
            receipt=dict(item,state=c.SUBMITTED,task_id=task_id,result_sync=False,scientific_acceptance=False)
            row=dict(item,id=task_id,status='done',exit_code=0,exit_status_token='synthetic-token',
                exit_status_path='/tmp/scheduleurm_exit_'+task_id+'_token',log_path='/tmp/sched_'+task_id+'.log')
            body=json.dumps(dict(c.expected_complete(task_id,'node003'),selected_lambda=.01,lambda_coordinates=7,training_block_coordinates=28)).encode()
            captured=dict(state='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY',task_id=task_id,node='node003',original_exit_code=0,
                original_exit_token_matches=True,remote_path=item['output']+'/complete.json',bytes=len(body),data_base64=base64.b64encode(body).decode())
            factory,session=self.session_factory(c.access.transport.Result(json.dumps(captured),'',0))
            local_records=SimpleNamespace(exact_queue_records=Mock(return_value={task_id:row}))
            with patch.object(c,'BASE',temporary/'collection'),patch.object(c,'DESTINATION',temporary/'originals'/'k0003'), \
                    patch.object(c,'records',local_records),patch.object(c.access,'KeyObservationSession',factory), \
                    patch.object(c,'require_reviews',lambda:original_review(self.review_records().__getitem__)):
                c.save('receipt',receipt);report=c.collect()
                self.assertEqual((c.DESTINATION/'complete.json').read_bytes(),body)
                self.assertEqual(report['state'],'EEA_K3_ORIGINAL_FIRST_COPIED_PENDING_ACCEPTANCE')
                self.assertFalse(report['scientific_acceptance']);self.assertTrue(report['first_copy_bytes_compared'])
                self.assertEqual(session.node.call_count,1)
                with self.assertRaisesRegex(RuntimeError,'consumed'):c.collect()
                self.assertEqual(session.node.call_count,1)


if __name__=='__main__':unittest.main()
