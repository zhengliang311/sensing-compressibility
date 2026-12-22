"""First focused exact random-wave collection tests; all I/O is in memory."""
import base64
from contextlib import ExitStack
import copy
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO/'scripts/revision'))
import readback_stage2_epa_matched_placement_random_first_wave_once_20261115_r1 as reader


def fixture(task='t30961', computed=103):
    case, group, node = reader.TARGETS[task]
    stem = str(reader.control.BASE.relative_to(REPO)) + '.' + case + '.' + group
    receipt = json.loads((REPO/(stem+'.receipt.json')).read_text(encoding='utf-8'))
    item = reader.control.descriptor(case, group, node)
    row = dict(item, id=task, status='done', exit_code=0, exit_status_token='memory-token',
        exit_status_path='/tmp/scheduleurm_exit_'+task+'_memory', log_path='/tmp/sched_'+task+'.log',
        started_at=1000., backend_finished_at=1110., finished_at=1130., peak_ram_mb=0)
    wanted = reader.wanted_summary(item, task)
    value = dict(wanted, status_counts=dict(computed=computed, primary_reuse=0,
        exact_set_alias=121-computed, unavailable=0), daily_columns=2*computed,
        json_outputs=['ledger.json','columns.json','point_totals.json'],
        artifacts={name+'.npy':dict(shape=[365,2*computed],dtype=dtype) for name,dtype in
            (('model_sse','float64'),('matched_reference_sse','float64'),('valid_count','int64'))})
    value['artifacts']['day_start_us.npy'] = dict(shape=[365],dtype='int64')
    body = json.dumps(value).encode()
    observed = dict(task_id=task,node=node,original_exit_code=0,original_exit_token_matches=True,
        original_exit='0\t1110\tmemory-token\n',state='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY',
        remote_path=item['output']+'/complete.json',bytes=len(body),data_base64=base64.b64encode(body).decode())
    return item, receipt, row, wanted, value, body, observed


class NewRandomFirstWaveReadback(unittest.TestCase):
    def run_collect(self, task='t30961', *, result=None, row_update=None, consumed=False):
        item,receipt,row,wanted,value,body,observed = fixture(task)
        if row_update: row.update(row_update)
        answer = result or SimpleNamespace(returncode=0,stderr='',stdout=json.dumps(observed))
        saved,calls,files = [],[],{}
        class Session:
            selected_gateway='GPU2'
            def __init__(self,keys): calls.append(('Session',keys))
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def node(self,*args,**kwargs): calls.append(('node',args,kwargs));return answer
        def read(path):
            if path==reader.REVIEW:
                return dict(independent='PASS_FIRST_WAVE_SMALL_ORIGINALS_ONLY',
                    reviewed_reader=reader.READER,task_ids=list(reader.TARGETS))
            return receipt
        def open_memory(path,mode,*args,**kwargs):
            self.assertEqual(mode,'xb')
            self.assertNotIn(str(path),files)
            class File(io.BytesIO):
                def close(self): files[str(path)]=self.getvalue();super().close()
            return File()
        with ExitStack() as stack:
            stack.enter_context(patch.object(reader.control,'read',side_effect=read))
            stack.enter_context(patch.object(reader.control,'save',side_effect=lambda *args:saved.append(args)))
            stack.enter_context(patch.object(reader.control.records,'exact_queue_records',return_value={task:row}))
            stack.enter_context(patch.object(reader.control.access,'KeyObservationSession',Session))
            stack.enter_context(patch.object(reader.protocol,'keys',return_value={}))
            command=stack.enter_context(patch.object(reader.control.access.transport,'python_command',return_value='fixed-small-request'))
            stack.enter_context(patch.object(Path,'exists',return_value=consumed))
            stack.enter_context(patch.object(Path,'mkdir'))
            stack.enter_context(patch.object(Path,'open',open_memory))
            stack.enter_context(patch.object(Path,'read_bytes',lambda path:files[str(path)]))
            try: outcome=reader.collect(task);error=None
            except Exception as exc: outcome=None;error=exc
        return outcome,error,saved,calls,files,command,body

    def test_all_four_real_receipts_identity_and_variable_alias_counts(self):
        for task in reader.TARGETS:
            item,receipt,row,wanted,value,*_=fixture(task)
            self.assertEqual(reader.bind_task(task,receipt,row),item)
            bad=dict(row,signature='other-signature')
            with self.assertRaisesRegex(RuntimeError,'identity'):reader.bind_task(task,receipt,bad)
        for computed in (0,97,110):
            _,_,_,wanted,value,*_=fixture(computed=computed)
            self.assertEqual(reader.check_summary(value,wanted)['computed'],computed)
            bad=copy.deepcopy(value);bad['status_counts']['unavailable']=1
            with self.assertRaisesRegex(RuntimeError,'ownership'):reader.check_summary(bad,wanted)
            bad=copy.deepcopy(value);bad['artifacts']['valid_count.npy']['dtype']='float64'
            with self.assertRaisesRegex(RuntimeError,'declarations'):reader.check_summary(bad,wanted)

    def test_success_full_path_keeps_original_bytes_and_unobserved_peak(self):
        result,error,saved,calls,files,command,body=self.run_collect()
        self.assertIsNone(error)
        self.assertEqual([r[2] for r in saved],['readback_intent','readback_result','first_copy'])
        self.assertEqual(len(calls),2)
        self.assertEqual(next(iter(files.values())),body)
        self.assertTrue(result['first_copy_bytes_compared'])
        self.assertFalse(result['daily_axis_counts_alias_owners_verified'])
        self.assertFalse(result['scientific_acceptance'])
        self.assertEqual(result['summary_status_counts']['computed'],103)
        self.assertEqual(result['resource_observations']['original_backend_elapsed_s'],110.)
        self.assertEqual(result['resource_observations']['scheduler_accounted_elapsed_s'],130.)
        self.assertIsNone(result['resource_observations']['sampled_peak_ram_mib'])
        self.assertIs(command.call_args.args[0],reader.protocol.SMALL_SOURCE)
        self.assertEqual(command.call_args.args[1:3],('node003','t30961'))
        self.assertEqual(reader.first_copy_path('t30961').name,
            reader.control.NAME+'.L2__full_training.random_11_21.first_copy.json')

    def test_consumed_or_nonterminal_never_creates_session(self):
        for kwargs in (dict(consumed=True),dict(row_update=dict(status='running',exit_code=None))):
            result,error,saved,calls,files,_,_=self.run_collect(**kwargs)
            self.assertEqual(calls,[]);self.assertEqual(saved,[]);self.assertEqual(files,{})
            if kwargs.get('consumed'):self.assertIsInstance(error,RuntimeError)
            else:self.assertEqual(result['state'],'RANDOM_TASK_NOT_TERMINAL_NO_SESSION')

    def test_transport_or_original_failure_retained_and_no_copy_or_followup(self):
        failed=SimpleNamespace(returncode=1,stderr='synthetic transport failure',stdout='not JSON')
        result,error,saved,calls,files,_,_=self.run_collect(result=failed)
        self.assertRegex(str(error),'incomplete')
        self.assertEqual([r[2] for r in saved],['readback_intent','readback_result'])
        self.assertEqual(saved[-1][-1]['stdout'],'not JSON')
        self.assertEqual(len(calls),2);self.assertEqual(files,{})
        *_,observed=fixture()
        observed.update(original_exit_code=1,original_exit='1\t1110\tmemory-token\n',
            state='NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY',log_tail='original failed',log_bytes=15)
        for key in ('remote_path','bytes','data_base64'):observed.pop(key)
        answer=SimpleNamespace(returncode=0,stderr='',stdout=json.dumps(observed))
        result,error,saved,calls,files,_,_=self.run_collect(result=answer,row_update=dict(exit_code=1,status='failed',peak_ram_mb=122))
        self.assertRegex(str(error),'task failed')
        self.assertEqual([r[2] for r in saved],['readback_intent','readback_result','failure'])
        self.assertEqual(saved[-1][-1]['resource_observations']['sampled_peak_ram_mib'],122)
        self.assertEqual(len(calls),2);self.assertEqual(files,{})

    def test_actual_exit_and_four_credential_cleanup(self):
        values={key:'memory-only' for key in reader.control.access.PASSWORD_ENVIRONMENTS}
        with patch.dict(os.environ,values), patch.object(reader,'collect',side_effect=RuntimeError('stop')), \
                patch('sys.stdout',new_callable=io.StringIO) as output:
            self.assertEqual(reader.main(['--task','t30959','--execute']),2)
            self.assertTrue(all(key not in os.environ for key in values))
            self.assertEqual(json.loads(output.getvalue())['state'],'HOLD_STOP_RUN_NO_LATER_REMOTE_OR_REPLAY')


if __name__=='__main__':unittest.main()
