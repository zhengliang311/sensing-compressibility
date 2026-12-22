"""New incremental original-group producer paths, entirely local and mocked."""
import contextlib
import io
import json
from pathlib import Path
import shlex
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO/'scripts/revision'))
import prepare_submit_stage2_epa_matched_placement_random_remaining_once_20261115_r1 as control


class Archive:
    def __init__(self,body=''):self.body=body
    def __truediv__(self,name):return self
    def exists(self):return bool(self.body)
    def open(self,**kwargs):return io.StringIO(self.body)


class RemainingOriginalGroups(unittest.TestCase):
    def test_exact_eleven_scopes_and_inherited_original_command(self):
        self.assertEqual(json.loads((REPO/control.CONFIG).read_text()),control.definition())
        self.assertEqual([len(x) for x in control.PENDING.values()],[6,5])
        signatures=[]
        for case,groups in control.PENDING.items():
            for group in groups:
                item=control.descriptor(case,group,'node003');signatures.append(item['signature'])
                original=control.first.descriptor(case,'random_00_10','node003')
                command=shlex.split(item['cmd']);command[command.index('--shard')+1]='random_00_10'
                self.assertEqual(shlex.join(command),original['cmd'])
                self.assertEqual((item['cpu_cores'],item['ram_mb'],item['max_auto_retry']),(1,4096,0))
        self.assertEqual(len(set(signatures)),11)
        for case,group in (('L1__full_training','random_22_32'),('L2__full_training','random_33_43')):
            with self.assertRaises(ValueError):control.descriptor(case,group,'node003')

    def test_second_wave_acceptance_real_receipts_and_explicit_terminal_provenance(self):
        actual_read=control.read
        accepted=dict(state='EPA_MATCHED_PLACEMENT_RANDOM_SECOND_WAVE_ACCEPTED_FOR_CONTINUATION_ONLY',
            task_ids=['t30963','t30964','t30965'],first_copy_bytes_verified=True,common_raw_mask_verified=True,
            alias_owners_verified=True,future_read=False,original_terminal={k:{} for k in ('t30963','t30964','t30965')})
        review=dict(independent='PASS_ELEVEN_PENDING_GROUPS_CASE_ORDERED_ONLY',reviewed_controller=control.CONTROLLER,reviewed_config=control.CONFIG)
        def read(path):
            if path==control.VERIFICATION:return accepted
            if path==control.REVIEW:return review
            return actual_read(path)
        with patch.object(control,'read',side_effect=read),patch.object(control.second,'require_acceptance',return_value=['original-installed-pair']) as inherited:
            self.assertEqual(control.require_acceptance(),['original-installed-pair']);self.assertEqual(inherited.call_count,1)
            accepted['alias_owners_verified']=False
            with self.assertRaisesRegex(RuntimeError,'owner closure'):control.require_acceptance()
            accepted['alias_owners_verified']=True;accepted['original_terminal']={}
            with self.assertRaisesRegex(RuntimeError,'terminal provenance'):control.require_acceptance()
            self.assertEqual(inherited.call_count,1)

    def test_case_local_order_requires_actual_new_receipt_and_no_known_failure(self):
        first_item=control.descriptor('L1__full_training','random_33_43','node003')
        self.assertEqual(len(control.require_case_order(first_item)),3)
        target=control.descriptor('L1__full_training','random_44_54','node003')
        with patch.object(Path,'exists',return_value=False):
            with self.assertRaisesRegex(RuntimeError,'no confirmed original receipt'):control.require_case_order(target)
        previous=control.descriptor('L1__full_training','random_33_43','node001')
        receipt=dict(previous,state='ORIGINAL_RANDOM_GROUP_SUBMITTED_NOT_ACCEPTED',task_id='t999993',
            result_sync=False,source_reinstalled=False,scientific_acceptance=False)
        row=dict(previous,id='t999993',status='queued',exit_code=None)
        with patch.object(Path,'exists',return_value=True),patch.object(control,'read',return_value=receipt),\
             patch.object(control.records,'exact_queue_records',side_effect=lambda ids:{'t999993':row}):
            ledger=control.require_case_order(target)
            self.assertEqual(ledger[-1]['state'],'ORIGINAL_TASK_CONFIRMED_NOT_SCIENTIFIC_ACCEPTANCE')
            row['status']='failed';row['exit_code']=1
            with self.assertRaisesRegex(RuntimeError,'known failure'):control.require_case_order(target)
            row['status']='done';row['exit_code']=None
            with self.assertRaisesRegex(RuntimeError,'incomplete terminal'):control.require_case_order(target)
            row['status']='done';row['exit_code']=0;row['signature']='wrong coordinate'
            with self.assertRaisesRegex(RuntimeError,'binding differs'):control.require_case_order(target)

    def test_earlier_entry_consumption_archive_and_active_node_limit(self):
        item=control.descriptor('L1__full_training','random_33_43','node003')
        old=str(control.second.BASE)
        with patch.object(control,'Path',side_effect=lambda p:SimpleNamespace(exists=lambda:str(p).startswith(old))):
            with self.assertRaisesRegex(RuntimeError,'earlier opportunity'):control.require_unattempted(item)
        with patch.object(control,'Path',return_value=SimpleNamespace(exists=lambda:False)),\
             patch.object(control.records,'STATE',Archive(json.dumps({'signature':item['signature']}))):
            with self.assertRaisesRegex(RuntimeError,'archived'):control.require_unattempted(item)
        peer=dict(id='tpeer',status='running',node='node003',cpu_cores=1,ram_mb=4096,
            signature=f'sensing-compressibility/{control.worker.NAME}/L2__full_training/random_22_32')
        with patch.object(control,'Path',return_value=SimpleNamespace(exists=lambda:False)),\
             patch.object(control.records,'STATE',Archive()),patch.object(control.records,'queue_tasks',return_value=[peer]):
            with self.assertRaisesRegex(RuntimeError,'one-random-per-node'):control.require_unattempted(item)

    def test_actual_incremental_submit_path_once_and_selected_failure_stops(self):
        for failure in (False,True):
            with self.subTest(selected_failure=failure):
                case,group,node='L1__full_training','random_33_43','node003';item=control.descriptor(case,group,node)
                saved=[];requests=[];calls=[];sources=dict(fixture=dict(path='/original/input',max_bytes=32))
                facts=dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node=node,case=case,uid=1004,gid=1008,
                    runtime=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1'),resource_ready=True,
                    arrays_read=False,scientific_execution=False,capacity_reserved=False,
                    mem_available_kib=32*1024**2,affinity_cpu_count=192,load1m=10.,
                    inputs=[dict(role='fixture',path='/original/input',ready=True),dict(role='runtime',path=control.worker.PYTHON.as_posix(),ready=True)])
                class Session:
                    selected_gateway='GPU2'
                    def __init__(self,keys):pass
                    def __enter__(self):return self
                    def __exit__(self,*args):pass
                    def node(self,*args,**kwargs):
                        requests.append(args)
                        return SimpleNamespace(returncode=1 if failure else 0,stdout='selected failure' if failure else json.dumps(facts),stderr='')
                def cli(argv,**kwargs):
                    calls.append((argv,kwargs));return SimpleNamespace(returncode=0,stdout='submitted t999994',stderr='')
                with contextlib.ExitStack() as stack:
                    for target,name,value in (
                        (control,'require_acceptance',lambda:['original-installed-pair']),
                        (control,'save',lambda c,g,l,v:saved.append((c,g,l,v))),
                        (control,'Path',lambda p:SimpleNamespace(exists=lambda:False)),
                        (control.worker,'source_inputs',lambda case:sources),(control.records,'STATE',Archive()),
                        (control.records,'queue_tasks',lambda:[]),
                        (control.records,'exact_queue_records',lambda ids:{'t999994':dict(item,id='t999994')}),
                        (control.access,'KeyObservationSession',Session),(control.protocol,'keys',lambda:{}),
                        (control.access.transport,'python_command',lambda *a,**k:'same original admission'),
                        (control.subprocess,'run',cli)):
                        stack.enter_context(patch.object(target,name,value))
                    if failure:
                        with self.assertRaises(RuntimeError):control.submit(case,group,node)
                    else:self.assertEqual(control.submit(case,group,node)['task_id'],'t999994')
                self.assertEqual(len(requests),1);self.assertEqual(len(calls),0 if failure else 1)
                self.assertEqual(saved[0][2],'submission_intent');self.assertEqual(len(saved[0][3]['predecessors']),3)
                self.assertEqual(saved[-1][2],'visibility' if failure else 'receipt')


if __name__=='__main__':unittest.main()
