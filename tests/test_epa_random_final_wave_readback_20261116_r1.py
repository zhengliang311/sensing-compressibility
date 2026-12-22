"""First new three-task collector checks; remote/copies are memory-only."""
import base64
from contextlib import ExitStack
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO/'scripts/revision'))
import readback_stage2_epa_matched_placement_random_final_wave_once_20261116_r1 as reader


def fixture(task='t30974'):
    case,group,node=reader.TARGETS[task]
    stem=str(reader.control.BASE.relative_to(REPO))+'.'+case+'.'+group
    receipt=json.loads((REPO/(stem+'.receipt.json')).read_text(encoding='utf-8'))
    item=reader.control.descriptor(case,group,node)
    row=dict(item,id=task,status='done',exit_code=0,exit_status_token='memory-token',
        exit_status_path='/tmp/scheduleurm_exit_'+task+'_memory',log_path='/tmp/sched_'+task+'.log',
        started_at=1000.,backend_finished_at=1200.,finished_at=1230.,peak_ram_mb=0)
    wanted=reader.first.wanted_summary(item,task)
    value=dict(wanted,status_counts=dict(computed=104,primary_reuse=0,exact_set_alias=17,unavailable=0),
        daily_columns=208,json_outputs=['ledger.json','columns.json','point_totals.json'],
        artifacts={name+'.npy':dict(shape=[365,208],dtype=dtype) for name,dtype in
            (('model_sse','float64'),('matched_reference_sse','float64'),('valid_count','int64'))})
    value['artifacts']['day_start_us.npy']=dict(shape=[365],dtype='int64')
    body=json.dumps(value).encode()
    observed=dict(task_id=task,node=node,original_exit_code=0,original_exit_token_matches=True,
        original_exit='0\t1200\tmemory-token\n',state='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY',
        remote_path=item['output']+'/complete.json',bytes=len(body),data_base64=base64.b64encode(body).decode())
    return item,receipt,row,body,observed


class NewFinalWaveReadback(unittest.TestCase):
    def run_collect(self,*,task='t30974',result=None,row_update=None,consumed=False):
        item,receipt,row,body,observed=fixture(task)
        if row_update:row.update(row_update)
        answer=result or SimpleNamespace(returncode=0,stderr='',stdout=json.dumps(observed))
        saved,calls,files=[],[],{}
        class Session:
            selected_gateway='GPU2'
            def __init__(self,keys):calls.append(('Session',keys))
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def node(self,*args,**kwargs):calls.append(('node',args,kwargs));return answer
        def read(path):
            if path==reader.REVIEW:return dict(independent='PASS_THREE_FINAL_WAVE_SMALL_ORIGINALS_ONLY',
                reviewed_reader=reader.READER,task_ids=list(reader.TARGETS))
            return receipt
        def open_memory(path,mode,*args,**kwargs):
            self.assertEqual(mode,'xb');self.assertNotIn(str(path),files)
            class File(io.BytesIO):
                def close(self):files[str(path)]=self.getvalue();super().close()
            return File()
        with ExitStack() as stack:
            stack.enter_context(patch.object(reader.control,'read',side_effect=read))
            stack.enter_context(patch.object(reader.control,'save',side_effect=lambda *args:saved.append(args)))
            stack.enter_context(patch.object(reader.control.records,'exact_queue_records',return_value={task:row}))
            stack.enter_context(patch.object(reader.control.access,'KeyObservationSession',Session))
            stack.enter_context(patch.object(reader.protocol,'keys',return_value={}))
            command=stack.enter_context(patch.object(reader.control.access.transport,'python_command',return_value='small-request'))
            stack.enter_context(patch.object(Path,'exists',return_value=consumed))
            stack.enter_context(patch.object(Path,'mkdir'))
            stack.enter_context(patch.object(Path,'open',open_memory))
            stack.enter_context(patch.object(Path,'read_bytes',lambda path:files[str(path)]))
            try:outcome=reader.collect(task);error=None
            except Exception as exc:outcome=None;error=exc
        return outcome,error,saved,calls,files,command,body

    def test_three_actual_receipts_bind_new_groups_and_old_task_excluded(self):
        for task in reader.TARGETS:
            item,receipt,row,_,_=fixture(task)
            self.assertEqual(reader.bind_task(task,receipt,row),item)
            wanted=reader.first.wanted_summary(item,task)
            self.assertEqual(wanted['order_names'],list(reader.worker.orders_in_shard(item['shard'])))
            self.assertTrue(reader.first_copy_path(task).name.endswith(item['case']+'.'+item['shard']+'.first_copy.json'))
            with self.assertRaisesRegex(RuntimeError,'identity'):
                reader.bind_task(task,receipt,dict(row,signature='old-first-wave-signature'))
        self.assertEqual(list(reader.TARGETS),['t30974','t30975','t30976'])

    def test_new_full_success_uses_fixed_small_source_and_original_time(self):
        result,error,saved,calls,files,command,body=self.run_collect()
        self.assertIsNone(error);self.assertEqual(len(calls),2)
        self.assertEqual([r[2] for r in saved],['readback_intent','readback_result','first_copy'])
        self.assertEqual(next(iter(files.values())),body)
        self.assertIn('_random_final_wave_originals_20261116_r1/',result['original'])
        self.assertEqual(result['summary_status_counts']['computed'],104)
        self.assertEqual(result['resource_observations']['original_backend_elapsed_s'],200.)
        self.assertEqual(result['resource_observations']['scheduler_accounted_elapsed_s'],230.)
        self.assertIsNone(result['resource_observations']['sampled_peak_ram_mib'])
        self.assertFalse(result['scientific_acceptance'])
        self.assertFalse(result['daily_axis_counts_alias_owners_verified'])
        self.assertIs(command.call_args.args[0],reader.protocol.SMALL_SOURCE)
        self.assertEqual(command.call_args.args[1:3],('node002','t30974'))

    def test_consumed_nonterminal_and_incomplete_request_stop(self):
        for kwargs in (dict(consumed=True),dict(row_update=dict(status='running',exit_code=None))):
            result,error,saved,calls,files,_,_=self.run_collect(**kwargs)
            self.assertEqual(calls,[]);self.assertEqual(saved,[]);self.assertEqual(files,{})
            if kwargs.get('consumed'):self.assertIsInstance(error,RuntimeError)
            else:self.assertEqual(result['state'],'RANDOM_TASK_NOT_TERMINAL_NO_SESSION')
        answer=SimpleNamespace(returncode=1,stderr='synthetic interruption',stdout='not JSON')
        result,error,saved,calls,files,_,_=self.run_collect(result=answer)
        self.assertRegex(str(error),'incomplete')
        self.assertEqual([r[2] for r in saved],['readback_intent','readback_result'])
        self.assertEqual(saved[-1][-1]['stdout'],'not JSON');self.assertEqual(len(calls),2);self.assertEqual(files,{})

    def test_t30976_verified_deferred_terminal_uses_original_exit_not_running_label(self):
        result,error,saved,calls,files,command,body=self.run_collect(task='t30976',
            row_update=dict(status='running',terminal_transition_deferred=True,exit_code=0,backend_finished_at=1200.))
        self.assertIsNone(error)
        self.assertEqual(result['task_id'],'t30976')
        self.assertEqual(command.call_args.args[1:3],('node006','t30976'))
        self.assertEqual([r[2] for r in saved],['readback_intent','readback_result','first_copy'])
        self.assertEqual(next(iter(files.values())),body)
        self.assertEqual(len(calls),2)
        self.assertEqual(result['resource_observations']['original_backend_elapsed_s'],200.)

    def test_original_failure_retained_and_main_cleans_environment(self):
        *_,observed=fixture()
        observed.update(original_exit_code=1,original_exit='1\t1200\tmemory-token\n',
            state='NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY',log_tail='original failed',log_bytes=15)
        for key in ('remote_path','bytes','data_base64'):observed.pop(key)
        answer=SimpleNamespace(returncode=0,stderr='',stdout=json.dumps(observed))
        result,error,saved,calls,files,_,_=self.run_collect(result=answer,row_update=dict(exit_code=1,status='failed',peak_ram_mb=122))
        self.assertRegex(str(error),'task failed');self.assertEqual(len(calls),2);self.assertEqual(files,{})
        self.assertEqual([r[2] for r in saved],['readback_intent','readback_result','failure'])
        self.assertEqual(saved[-1][-1]['resource_observations']['sampled_peak_ram_mib'],122)
        with patch.dict(os.environ,{k:'memory-only' for k in reader.control.access.PASSWORD_ENVIRONMENTS}), \
                patch.object(reader,'collect',side_effect=RuntimeError('stop')),patch('sys.stdout',new_callable=io.StringIO):
            self.assertEqual(reader.main(['--task','t30974','--execute']),2)
            self.assertTrue(all(k not in os.environ for k in reader.control.access.PASSWORD_ENVIRONMENTS))


if __name__=='__main__':unittest.main()
