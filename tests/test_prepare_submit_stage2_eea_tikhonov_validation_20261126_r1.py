"""Two new controller contracts; no remote or scheduler calls."""
import base64
from contextlib import ExitStack
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts/revision'))
import prepare_submit_stage2_eea_tikhonov_validation_20261126_r1 as c


class PilotControllerContracts(unittest.TestCase):
    def test_actual_12_parameter_acceptances_and_new_fixed_source_contract(self):
        rows=c.accepted_parameters()
        self.assertEqual([(r['budget'],r['calibration_task']) for r in rows],list(zip(c.worker.BUDGETS,c.worker.CALIBRATION_TASKS)))
        self.assertTrue(all(r['lambda_value']==0.0001 for r in rows))
        def missing_main(path):
            value=c.read(path)
            if str(path)==c.NEW_MAIN:value['eea']['main_review']='PENDING'
            return value
        with self.assertRaisesRegex(RuntimeError,'remaining accepted'):c.accepted_parameters(missing_main)
        wire,members=c.members();self.assertLessEqual(len(wire),65536)
        self.assertEqual([r['name'] for r in members],[c.NAME+'.py',c.NAME+'.json'])
        self.assertIn('worker.binding_definition()',c.NODE)
        self.assertIn('source_bindings=worker.load_math()',c.NODE)
        self.assertIn('source_bindings=source_bindings',c.NODE)
        item=c.descriptor('node006')
        self.assertEqual((item['budget'],item['cpu_cores'],item['ram_mb'],item['max_auto_retry']),(3,1,4096,0))
        self.assertIn('--budget 3 --write',item['cmd'])
        self.assertNotIn('--submit',item['cmd'])
        self.assertEqual(c.expected_complete('t990','node006')['calibration_task'],'t38208')

    def test_one_new_submit_and_deferred_original_small_collection_or_request_failure(self):
        root=ROOT/'logs'/('eea_validation_controller_contract_'+uuid.uuid4().hex)
        base=root/'pilot';destination=root/'originals'/'k0003';saved=[];item=c.descriptor('node006');task='t991'
        row=dict(item,id=task,status='queued')
        inputs=dict(c.worker.source_inputs(3),runtime=dict(path=c.worker.PYTHON.as_posix(),kind='runtime'))
        facts=dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node='node006',case='eea_l0',uid=1004,gid=1008,
            runtime=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1'),source_bindings=c.worker.source_bindings_expected(),
            resource_ready=True,arrays_read=False,scientific_execution=False,capacity_reserved=False,
            inputs=[dict(role=k,path=v['path'],ready=True) for k,v in inputs.items()],mem_available_kib=10000000,
            affinity_cpu_count=192,load1m=2.0,captured_epoch=1.0)
        reply=[SimpleNamespace(returncode=0,stderr='',stdout=json.dumps(facts))]
        class Session:
            selected_gateway='GPU2'
            def __enter__(self):return self
            def __exit__(self,*args):return False
            def node(self,*args,**kw):return reply[0]
        _,inventory=c.members()
        local_records={str(base.relative_to(ROOT))+'.prepared.json':c.prepared(inventory)}
        def read(path):return local_records[str(path)]
        def save(label,value):
            saved.append((label,value))
            local_records[str(base.relative_to(ROOT))+'.'+label+'.json']=value
        with ExitStack() as stack:
            stack.enter_context(patch.object(c,'BASE',base));stack.enter_context(patch.object(c,'DESTINATION',destination))
            stack.enter_context(patch.object(c,'read',read));stack.enter_context(patch.object(c,'save',save))
            stack.enter_context(patch.object(c,'require_reviews',return_value=c.worker.binding_definition()['budget_parameters']))
            stack.enter_context(patch.object(c.records,'STATE',root/'state'))
            stack.enter_context(patch.object(c.records,'queue_tasks',return_value=[]))
            stack.enter_context(patch.object(c.records,'exact_queue_records',side_effect=lambda ids:{task:row}))
            stack.enter_context(patch.object(c.access,'KeyObservationSession',return_value=Session()))
            cli=stack.enter_context(patch.object(c.subprocess,'run',return_value=SimpleNamespace(returncode=0,stderr='',stdout='submitted '+task+'\n')))
            receipt=c.submit('node006')
            self.assertEqual(receipt['task_id'],task);self.assertEqual(cli.call_count,1)
            argv=cli.call_args.args[0]
            self.assertEqual(argv[argv.index('--max-auto-retry')+1],'0')
            self.assertEqual(argv[argv.index('--allowed-node')+1],'node006')
            row.update(status='running',terminal_transition_deferred=True,backend_finished_at=2.,exit_code=0,
                exit_status_token='original-token',exit_status_path='/tmp/scheduleurm_exit_'+task+'_original',log_path='/tmp/sched_'+task+'.log')
            body=json.dumps(c.expected_complete(task,'node006')).encode()
            payload=dict(task_id=task,node='node006',original_exit_code=0,original_exit_token_matches=True,
                state='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY',remote_path=item['output']+'/complete.json',
                data_base64=base64.b64encode(body).decode(),bytes=len(body))
            reply[0]=SimpleNamespace(returncode=0,stderr='',stdout=json.dumps(payload))
            result=c.collect();self.assertTrue(result['first_copy_bytes_compared']);self.assertEqual(cli.call_count,1)
            self.assertTrue((destination/'complete.json').is_file())
            with self.assertRaisesRegex(RuntimeError,'collection consumed'):c.collect()
            # A failed selected request is retained and cannot reach the CLI.
            reply[0]=SimpleNamespace(returncode=1,stderr='synthetic request failure',stdout='')
            with self.assertRaisesRegex(RuntimeError,'selected request incomplete'):c.submit('node006')
            self.assertEqual(cli.call_count,1)
            self.assertEqual(saved[-1][0],'visibility');self.assertEqual(saved[-1][1]['returncode'],1)


if __name__=='__main__':unittest.main()
