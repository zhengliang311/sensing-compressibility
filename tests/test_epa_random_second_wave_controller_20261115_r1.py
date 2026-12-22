"""Only the new continuation paths; no real Session, CLI, or scientific arrays."""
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
import prepare_submit_stage2_epa_matched_placement_random_second_wave_once_20261115_r1 as control


class Archive:
    def __init__(self,body=''):self.body=body
    def __truediv__(self,name):return self
    def exists(self):return bool(self.body)
    def open(self,**kwargs):return io.StringIO(self.body)


class NewContinuationContracts(unittest.TestCase):
    def test_next_four_preserve_actual_old_command_but_never_release_old_groups(self):
        self.assertEqual(json.loads((REPO/control.CONFIG).read_text()),control.definition())
        keys=set()
        for case in control.worker.CASES:
            for group in control.GROUPS:
                item=control.descriptor(case,group,'node005');keys.add(item['signature'])
                old=control.first.descriptor(case,'random_00_10','node005')
                parts=shlex.split(item['cmd']);parts[parts.index('--shard')+1]='random_00_10'
                self.assertEqual(shlex.join(parts),old['cmd'])
                self.assertEqual((item['cpu_cores'],item['ram_mb'],item['max_auto_retry']),(1,4096,0))
        self.assertEqual(len(keys),4);self.assertEqual(len(control.definition()['unreleased_groups']),5)
        for old in ('deterministic','random_00_10','random_11_21','random_44_54'):
            with self.assertRaises(ValueError):control.descriptor('L1__full_training',old,'node005')

    def test_new_server_acceptance_and_four_actual_original_receipts_before_admission(self):
        actual_read=control.read
        accepted=dict(state='EPA_MATCHED_PLACEMENT_RANDOM_FIRST_WAVE_ACCEPTED_FOR_CONTINUATION_ONLY',
            task_ids=['t30959','t30960','t30961','t30962'],first_copy_bytes_verified=True,
            common_raw_mask_verified=True,alias_owners_verified=True,future_read=False)
        reviewed=dict(independent='PASS_NEXT_FOUR_RANDOM_GROUPS_ONLY',reviewed_controller=control.CONTROLLER,reviewed_config=control.CONFIG)
        def read(path):
            if path==control.VERIFICATION:return accepted
            if path==control.REVIEW:return reviewed
            return actual_read(path)
        with patch.object(control,'read',side_effect=read),patch.object(control.first,'require_acceptance',return_value=['original-source-pair']) as original:
            self.assertEqual(control.require_acceptance(),['original-source-pair']);self.assertEqual(original.call_count,1)
            accepted['alias_owners_verified']=False
            with self.assertRaisesRegex(RuntimeError,'alias owners'):control.require_acceptance()
            self.assertEqual(original.call_count,1)
            accepted['alias_owners_verified']=True;accepted['task_ids']=['t30959','t30960','t30961']
            with self.assertRaises(RuntimeError):control.require_acceptance()

    def test_new_identity_current_archive_and_existing_random_occupancy(self):
        item=control.descriptor('L1__full_training','random_22_32','node005')
        with patch.object(control,'Path',return_value=SimpleNamespace(exists=lambda:True)):
            with self.assertRaisesRegex(RuntimeError,'consumed'):control.require_unattempted(item)
        with patch.object(control,'Path',return_value=SimpleNamespace(exists=lambda:False)),\
             patch.object(control.records,'STATE',Archive(json.dumps({'signature':item['signature']}))):
            with self.assertRaisesRegex(RuntimeError,'archived'):control.require_unattempted(item)
        existing=dict(id='tother',status='running',node='node005',cpu_cores=1,ram_mb=4096,
            signature=f'sensing-compressibility/{control.worker.NAME}/L2__full_training/random_11_21')
        with patch.object(control,'Path',return_value=SimpleNamespace(exists=lambda:False)),\
             patch.object(control.records,'STATE',Archive()),patch.object(control.records,'queue_tasks',return_value=[existing]):
            with self.assertRaisesRegex(RuntimeError,'one-random-per-node'):control.require_unattempted(item)

    def test_actual_continuation_once_and_stop_on_bad_request_or_peer_resources(self):
        for mode in ('success','request_failure','peer_memory'):
            with self.subTest(mode=mode):
                case,group,node='L2__full_training','random_33_43','node005';item=control.descriptor(case,group,node)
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
                        return SimpleNamespace(returncode=1 if mode=='request_failure' else 0,
                            stdout='original selected failure' if mode=='request_failure' else json.dumps(facts),stderr='')
                rows=[] if mode!='peer_memory' else [dict(id='tpeer',status='running',node=node,cpu_cores=12,ram_mb=65536)]
                def cli(argv,**kwargs):
                    calls.append((argv,kwargs));return SimpleNamespace(returncode=0,stdout='submitted t999992',stderr='')
                with contextlib.ExitStack() as stack:
                    for target,name,value in (
                        (control,'require_acceptance',lambda:['original-installed-pair']),
                        (control,'save',lambda c,g,l,v:saved.append((c,g,l,v))),
                        (control,'Path',lambda p:SimpleNamespace(exists=lambda:False)),
                        (control.worker,'source_inputs',lambda case:sources),(control.records,'STATE',Archive()),
                        (control.records,'queue_tasks',lambda:rows),
                        (control.records,'exact_queue_records',lambda ids:{'t999992':dict(item,id='t999992')}),
                        (control.access,'KeyObservationSession',Session),(control.protocol,'keys',lambda:{}),
                        (control.access.transport,'python_command',lambda *a,**k:'same original admission'),
                        (control.subprocess,'run',cli)):
                        stack.enter_context(patch.object(target,name,value))
                    if mode=='success':
                        result=control.submit(case,group,node)
                        self.assertEqual(result['task_id'],'t999992');self.assertFalse(result['source_reinstalled'])
                    else:
                        with self.assertRaises(RuntimeError):control.submit(case,group,node)
                self.assertEqual(len(requests),1)
                self.assertEqual(len(calls),1 if mode=='success' else 0)
                self.assertEqual(saved[0][2],'submission_intent')
                if mode=='success':
                    self.assertEqual(saved[-1][2],'receipt')
                    self.assertEqual([x[2] for x in saved],['submission_intent','visibility','fresh_admission','submission_result','receipt'])
                    self.assertTrue(all(k not in calls[0][1]['env'] for k in control.access.PASSWORD_ENVIRONMENTS))
                else:self.assertEqual(saved[-1][2],'visibility')


if __name__=='__main__':unittest.main()
