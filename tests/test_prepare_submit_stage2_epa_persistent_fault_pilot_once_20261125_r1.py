"""New EPA pilot-controller contracts only; synthetic execution, no real data."""
from contextlib import contextmanager, redirect_stdout
import base64
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts/revision'))
import prepare_submit_stage2_epa_persistent_fault_pilot_once_20261125_r1 as c


@contextmanager
def fixture():
    path=ROOT/'logs'/('epa_fault_controller_contract_'+uuid.uuid4().hex)
    path.mkdir(mode=0o777)
    yield path  # Retain only these small synthetic files, never an actual receipt.


class EPAFaultPilotControllerContracts(unittest.TestCase):
    def reviews(self):
        return {
            c.WORKER_REVIEW:dict(independent='PASS',reviewed_worker=c.WORKER,reviewed_config=c.CONFIG,reviewed_helper=c.HELPER),
            c.REVIEW:dict(independent='PASS',reviewed_controller=c.CONTROLLER),
            c.AUTHORITY:json.loads((ROOT/c.AUTHORITY).read_text(encoding='utf-8')),
            c.CONFIG:c.worker.definition(),
        }

    def session(self,reply):
        instance=Mock(selected_gateway='GPU1')
        instance.__enter__=Mock(return_value=instance);instance.__exit__=Mock(return_value=False)
        instance.node.return_value=reply
        return Mock(return_value=instance),instance

    def test_actual_epa_definition_and_production_imports_match_new_node_protocol(self):
        self.assertFalse(hasattr(c.worker,'binding_definition'))
        self.assertFalse(hasattr(c.worker,'load_math'))
        with patch.object(c.worker,'SERVICE_SNAPSHOT',ROOT), \
                patch.object(c.worker,'DAILY_SOURCE',ROOT/'scripts/revision'/(c.worker.DAILY_NAME+'.py')), \
                patch.object(c.worker,'SNAPSHOT',ROOT/'scripts/revision'):
            actual=c.worker.modules(production=True)
            wanted=c.expected_sources()
            self.assertEqual(set(actual),{'files','service','scoring','daily','fault'})
            for role,module in actual.items():self.assertEqual(Path(module.__file__).resolve(),Path(wanted[role]).resolve())
        self.assertIn('binding!=worker.definition()',c.NODE)
        self.assertIn('sys.path.insert(0,str(snapshot))',c.NODE)
        self.assertIn('loaded=worker.modules(production=True)',c.NODE)
        self.assertNotIn('worker.binding_definition()',c.NODE)
        compile(c.NODE,'epa-fault-node','exec')
        sources=c.required_inputs()
        self.assertIn('normal_model_sse',sources);self.assertIn('raw_truth',sources)
        self.assertNotIn('future',sources)
        records=self.reviews();c.require_reviews(records.__getitem__)
        records[c.AUTHORITY]['first_pilot']['original_budget']=25
        with self.assertRaisesRegex(RuntimeError,'first pilot only'):c.require_reviews(records.__getitem__)

    def test_original_installer_preserves_worker_config_helper_order_and_bytes(self):
        wire,inventory=c.members()
        self.assertEqual([r['name'] for r in inventory],[Path(c.WORKER).name,Path(c.CONFIG).name,Path(c.HELPER).name])
        self.assertLessEqual(len(wire),65536)
        with fixture() as tmp:
            snapshot=tmp/'snapshot';output=tmp/'output'
            argv=['install',str(snapshot),json.dumps([r['name'] for r in inventory]),str(output)]
            stream=io.StringIO()
            with patch.object(sys,'argv',argv),patch.object(sys,'stdin',SimpleNamespace(buffer=io.BytesIO(wire))), \
                    patch.object(socket,'gethostname',return_value='zndx'),patch.object(os,'getuid',return_value=1004,create=True), \
                    patch.object(os,'getgid',return_value=1008,create=True),redirect_stdout(stream):
                exec(c.protocol.INSTALL,{})
            self.assertEqual(json.loads(stream.getvalue()),c.prepared(inventory))
            for original in (c.WORKER,c.CONFIG,c.HELPER):
                self.assertEqual((snapshot/Path(original).name).read_bytes(),(ROOT/original).read_bytes())
            self.assertFalse(output.exists())

    def test_sole_submit_binds_epa_allocation_and_captures_failed_admission_before_cli(self):
        original_review=c.require_reviews
        with fixture() as tmp:
            item=c.descriptor('node002');task='t999011'
            records=SimpleNamespace(STATE=tmp,CLI='mock-scheduleurm.cmd',queue_tasks=Mock(return_value=[]),
                exact_queue_records=Mock(return_value={task:dict(item,id=task)}))
            inputs=c.required_inputs()
            facts=dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node='node002',case='L1__full_training',uid=1004,gid=1008,
                runtime=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1'),source_bindings=c.expected_sources(),
                inputs=[dict(role=key,path=row['path'],ready=True) for key,row in inputs.items()],
                resource_ready=True,arrays_read=False,scientific_execution=False,capacity_reserved=False,
                mem_available_kib=32*1024**2,affinity_cpu_count=8,load1m=0.,captured_epoch=1.)
            factory,session=self.session(c.access.transport.Result(json.dumps(facts),'',0))
            cli=Mock(return_value=subprocess.CompletedProcess([],0,'submitted '+task+'\n',''))
            with patch.object(c,'BASE',tmp/'good'),patch.object(c,'records',records),patch.object(c.access,'KeyObservationSession',factory), \
                    patch.object(c,'require_reviews',lambda:original_review(self.reviews().__getitem__)),patch.object(c.subprocess,'run',cli):
                _,inventory=c.members();c.save('prepared',c.prepared(inventory));receipt=c.submit('node002')
                self.assertEqual(receipt,dict(item,state=c.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False))
                self.assertIn('timeout 14400s',receipt['cmd']);self.assertNotIn('--budget',receipt['cmd'])
                self.assertTrue(receipt['output'].endswith('/L1__full_training/k0063'))
                self.assertEqual(json.loads((tmp/'good.submission_result.json').read_text())['stdout'],'submitted '+task+'\n')
                argv=cli.call_args.args[0]
                for key,value in (('--cpu','1'),('--ram-mb','4096'),('--max-auto-retry','0'),('--allowed-node','node002')):
                    self.assertEqual(argv[argv.index(key)+1],value)
                self.assertEqual(cli.call_args.kwargs['env']['SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS'],'0')
                with self.assertRaisesRegex(RuntimeError,'consumed'):c.submit('node002')
                self.assertEqual(cli.call_count,1);self.assertEqual(session.node.call_count,1)
            factory,session=self.session(c.access.transport.Result('original partial','request failed',2));cli.reset_mock()
            with patch.object(c,'BASE',tmp/'failed'),patch.object(c,'records',records),patch.object(c.access,'KeyObservationSession',factory), \
                    patch.object(c,'require_reviews',lambda:original_review(self.reviews().__getitem__)),patch.object(c.subprocess,'run',cli), \
                    patch.dict(os.environ,{key:'synthetic-only' for key in c.access.PASSWORD_ENVIRONMENTS}),redirect_stdout(io.StringIO()):
                c.save('prepared',c.prepared(inventory));self.assertEqual(c.main(['submit','--node','node002']),2)
                cli.assert_not_called();self.assertEqual(session.node.call_count,1)
                self.assertFalse(any(key in os.environ for key in c.access.PASSWORD_ENVIRONMENTS))
                self.assertEqual(json.loads((tmp/'failed.visibility.json').read_text())['stdout'],'original partial')

    def test_epa_original_reader_and_first_copy_bind_pilot_without_acceptance(self):
        task='t999012';item=c.descriptor('node002');wanted=c.expected_complete(task,'node002')
        self.assertNotIn('definition',wanted);self.assertEqual((wanted['coordinates'],wanted['daily_columns']),(16,32))
        original_review=c.require_reviews
        with fixture() as tmp:
            output=tmp/'worker_output';output.mkdir();body=json.dumps(wanted).encode()
            (output/'complete.json').write_bytes(body)
            exit_path=tmp/'original.exit';exit_path.write_text('0\t1000\tsynthetic-token\n',encoding='utf-8')
            argv=['read','node002',task,str(exit_path),'synthetic-token',str(tmp/'not_read.log'),str(output),'0',json.dumps(wanted)]
            stream=io.StringIO()
            with patch.object(sys,'argv',argv),patch.object(socket,'gethostname',return_value='node002'), \
                    patch.object(os,'getuid',return_value=1004,create=True),patch.object(os,'getgid',return_value=1008,create=True),redirect_stdout(stream):
                exec(c.protocol.SMALL_SOURCE,{})
            readback=json.loads(stream.getvalue())
            self.assertEqual(readback['original_exit_code'],0)
            self.assertEqual(base64.b64decode(readback['data_base64']),body)
            # The local Windows fixture path is replaced by the real remote path
            # only in the synthetic transport boundary used by collect().
            readback['remote_path']=item['output']+'/complete.json'
            factory,session=self.session(c.access.transport.Result(json.dumps(readback),'',0))
            row=dict(item,id=task,status='done',exit_code=0,exit_status_token='synthetic-token',
                exit_status_path='/tmp/scheduleurm_exit_'+task+'_token',log_path='/tmp/sched_'+task+'.log')
            records=SimpleNamespace(exact_queue_records=Mock(return_value={task:row}))
            with patch.object(c,'BASE',tmp/'collect'),patch.object(c,'DESTINATION',tmp/'originals'),patch.object(c,'records',records), \
                    patch.object(c.access,'KeyObservationSession',factory),patch.object(c,'require_reviews',lambda:original_review(self.reviews().__getitem__)):
                c.save('receipt',dict(item,state=c.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False))
                result=c.collect()
                self.assertEqual((c.DESTINATION/'complete.json').read_bytes(),body)
                self.assertFalse(result['scientific_acceptance']);self.assertTrue(result['first_copy_bytes_compared'])
                with self.assertRaisesRegex(RuntimeError,'consumed'):c.collect()
                self.assertEqual(session.node.call_count,1)

    def test_resource_delta_queue_eligibility_is_not_node_reservation(self):
        item=c.descriptor('node002')
        rows=[dict(id='t900001',status='queued',node=None,allowed_nodes=['node002','node003'],cpu_cores=192,ram_mb=180000),
            dict(id='t900002',status='running',node='node002',cpu_cores=32,ram_mb=64000),
            dict(id='t900003',status='starting',node='node003',allowed_nodes=['node002','node003'],cpu_cores=64,ram_mb=128000),
            dict(id='t900004',status='done',node='node002',cpu_cores=1,ram_mb=4096)]
        audit=c.queue_audit(item,rows)
        self.assertEqual(audit['target_node_bound_task_ids'],['t900002'])
        self.assertEqual(audit['unassigned_eligible_task_ids'],['t900001'])
        self.assertFalse(audit['capacity_reserved'])
        self.assertEqual(audit['resource_admission'],'original_scheduleurm_live_gate_headroom_and_claims')
        self.assertNotIn('pending_reserved_ram_mib',audit)
        self.assertNotIn('pending_reserved_cpu',audit)
        rows.append(dict(id='t900005',status='done',signature=item['signature']))
        with self.assertRaisesRegex(RuntimeError,'identity already exists'):c.queue_audit(item,rows)

    def test_resource_delta_live_basic_gate_remains_and_scheduler_owns_final_admission(self):
        original_review=c.require_reviews
        with fixture() as tmp:
            item=c.descriptor('node002');task='t999013'
            peers=[dict(id='t900001',status='queued',node=None,allowed_nodes=['node002','node003'],cpu_cores=192,ram_mb=180000),
                dict(id='t900002',status='running',node='node002',cpu_cores=32,ram_mb=64000)]
            records=SimpleNamespace(STATE=tmp,CLI='mock-scheduleurm.cmd',queue_tasks=Mock(return_value=peers),
                exact_queue_records=Mock(return_value={task:dict(item,id=task)}))
            inputs=c.required_inputs()
            facts=dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node='node002',case='L1__full_training',uid=1004,gid=1008,
                runtime=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1'),source_bindings=c.expected_sources(),
                inputs=[dict(role=key,path=row['path'],ready=True) for key,row in inputs.items()],
                resource_ready=True,arrays_read=False,scientific_execution=False,capacity_reserved=False,
                mem_available_kib=8*1024**2,affinity_cpu_count=4,load1m=0.,captured_epoch=1.)
            factory,session=self.session(c.access.transport.Result(json.dumps(facts),'',0))
            cli=Mock(return_value=subprocess.CompletedProcess([],0,'submitted '+task+'\n',''))
            with patch.object(c,'BASE',tmp/'good'),patch.object(c,'records',records),patch.object(c.access,'KeyObservationSession',factory), \
                    patch.object(c,'require_reviews',lambda:original_review(self.reviews().__getitem__)),patch.object(c.subprocess,'run',cli):
                _,inventory=c.members();c.save('prepared',c.prepared(inventory));receipt=c.submit('node002')
                self.assertEqual(receipt['task_id'],task)
                self.assertEqual(cli.call_count,1)
                self.assertEqual(session.node.call_count,1)
                argv=cli.call_args.args[0]
                self.assertEqual(argv[argv.index('--cpu')+1],'1')
                self.assertEqual(argv[argv.index('--ram-mb')+1],'4096')
                self.assertNotIn('--force',argv)
            facts['resource_ready']=False
            factory,session=self.session(c.access.transport.Result(json.dumps(facts),'',0));cli.reset_mock()
            with patch.object(c,'BASE',tmp/'held'),patch.object(c,'records',records),patch.object(c.access,'KeyObservationSession',factory), \
                    patch.object(c,'require_reviews',lambda:original_review(self.reviews().__getitem__)),patch.object(c.subprocess,'run',cli):
                c.save('prepared',c.prepared(inventory))
                with self.assertRaisesRegex(RuntimeError,'admission incomplete'):c.submit('node002')
                cli.assert_not_called()
                self.assertEqual(session.node.call_count,1)

    def test_deferred_terminal_delta_uses_original_exit_reader_without_relaunch(self):
        task='t999014';item=c.descriptor('node003');wanted=c.expected_complete(task,'node003')
        original_review=c.require_reviews
        with fixture() as tmp:
            output=tmp/'worker_output';output.mkdir();body=json.dumps(wanted).encode()
            (output/'complete.json').write_bytes(body)
            exit_path=tmp/'original.exit';exit_path.write_bytes(b'0\t1795575909\tsynthetic-token\n')
            argv=['read','node003',task,str(exit_path),'synthetic-token',str(tmp/'unused.log'),str(output),'0',json.dumps(wanted)]
            stream=io.StringIO()
            with patch.object(sys,'argv',argv),patch.object(socket,'gethostname',return_value='node003'), \
                    patch.object(os,'getuid',return_value=1004,create=True),patch.object(os,'getgid',return_value=1008,create=True),redirect_stdout(stream):
                exec(c.protocol.SMALL_SOURCE,{})
            readback=json.loads(stream.getvalue())
            self.assertEqual(readback['original_exit'],'0\t1795575909\tsynthetic-token\n')
            self.assertTrue(readback['original_exit_token_matches'])
            readback['remote_path']=item['output']+'/complete.json'
            factory,session=self.session(c.access.transport.Result(json.dumps(readback),'',0))
            row=dict(item,id=task,status='running',exit_code=0,terminal_transition_deferred=False,
                backend_finished_at=1795575909.0,exit_status_token='synthetic-token',
                exit_status_path='/tmp/scheduleurm_exit_'+task+'_token',log_path='/tmp/sched_'+task+'.log')
            records=SimpleNamespace(exact_queue_records=Mock(return_value={task:row}))
            with patch.object(c,'BASE',tmp/'collect'),patch.object(c,'DESTINATION',tmp/'originals'),patch.object(c,'records',records), \
                    patch.object(c.access,'KeyObservationSession',factory),patch.object(c,'require_reviews',lambda:original_review(self.reviews().__getitem__)), \
                    patch.object(c.access.transport,'python_command',wraps=c.access.transport.python_command) as command:
                c.save('receipt',dict(item,state=c.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False))
                self.assertEqual(c.collect()['state'],'EPA_L1_K63_FAULT_PILOT_NOT_TERMINAL_NO_SESSION')
                factory.assert_not_called()
                row['terminal_transition_deferred']=True
                result=c.collect()
                self.assertEqual(session.node.call_count,1)
                self.assertEqual(command.call_args.args,(c.protocol.SMALL_SOURCE,'node003',task,row['exit_status_path'],
                    'synthetic-token',row['log_path'],item['output'],'0',json.dumps(wanted)))
                self.assertEqual(result['original_exit_code'],0)
                self.assertTrue(result['original_exit_token_matches'])
                self.assertFalse(result['scientific_acceptance'])
                self.assertEqual((c.DESTINATION/'complete.json').read_bytes(),body)


if __name__=='__main__':unittest.main()
