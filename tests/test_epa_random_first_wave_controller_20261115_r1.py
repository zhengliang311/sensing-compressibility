"""New four-opportunity producer tests; every Session and CLI is mocked."""
import contextlib
import copy
import io
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO/'scripts/revision'))
import prepare_submit_stage2_epa_matched_placement_random_once_20261115_r1 as control


class Archive:
    def __init__(self,body=''):self.body=body
    def __truediv__(self,name):return self
    def exists(self):return bool(self.body)
    def open(self,**kwargs):return io.StringIO(self.body)


class FirstWaveContracts(unittest.TestCase):
    def test_exact_four_scopes_original_worker_command_and_frozen_limits(self):
        self.assertEqual(json.loads((REPO/control.CONFIG).read_text()),control.definition())
        self.assertEqual(len(control.GROUPS)*len(control.worker.CASES),4)
        keys=[]
        for case in control.worker.CASES:
            for group in control.GROUPS:
                item=control.descriptor(case,group,'node004');keys.append(item['signature'])
                self.assertIn('--shard '+group,item['cmd']);self.assertIn('timeout 3600s',item['cmd'])
                self.assertIn(control.worker.SNAPSHOT.as_posix(),item['cmd'])
                self.assertEqual((item['cpu_cores'],item['ram_mb'],item['max_auto_retry']),(1,4096,0))
        self.assertEqual(len(set(keys)),4)
        for group in ('deterministic','random_22_32','random_88_98'):
            with self.assertRaises(ValueError):control.descriptor('L1__full_training',group,'node004')
        self.assertEqual(len(control.definition()['remaining_groups']),7)

    def test_both_real_terminal_chain_and_new_verification_required_before_admission(self):
        actual_read=control.read
        acceptance=dict(state='EPA_MATCHED_PLACEMENT_BOTH_PILOTS_ACCEPTED_FOR_RANDOM_SCORING_ONLY',
            case_tasks=control.CASE_TASKS,computed_counts=control.COUNTS,first_copy_bytes_verified=True,
            common_raw_mask_verified=True,alias_owners_verified=True,future_read=False)
        review=dict(independent='PASS_FIRST_FOUR_RANDOM_GROUPS_ONLY',reviewed_controller=control.CONTROLLER,reviewed_config=control.CONFIG)
        prepared=actual_read(str(control.pilot.BASE.relative_to(control.LOCAL))+'.prepared.json')
        def read(path):
            if path==control.VERIFICATION:return acceptance
            if path==control.REVIEW:return review
            return actual_read(path)
        with patch.object(control,'read',side_effect=read),patch.object(control.pilot,'bundle',return_value=(b'',prepared['members'])):
            self.assertEqual(control.require_acceptance(),prepared['members'])
            acceptance['common_raw_mask_verified']=False
            with self.assertRaisesRegex(RuntimeError,'on-server verification'):control.require_acceptance()
            acceptance['common_raw_mask_verified']=True
            acceptance['computed_counts']=dict(control.COUNTS,L2__full_training=30)
            with self.assertRaisesRegex(RuntimeError,'on-server verification'):control.require_acceptance()

    def test_consumed_current_archive_and_aggregate_node_resources(self):
        item=control.descriptor('L1__full_training','random_00_10','node004')
        archive=Archive(json.dumps({'signature':item['signature']}))
        with patch.object(control,'Path',return_value=SimpleNamespace(exists=lambda:False)),patch.object(control.records,'STATE',archive):
            with self.assertRaisesRegex(RuntimeError,'archived'):control.require_unattempted(item)
        with patch.object(control,'Path',return_value=SimpleNamespace(exists=lambda:True)):
            with self.assertRaisesRegex(RuntimeError,'consumed'):control.require_unattempted(item)
        with self.assertRaisesRegex(RuntimeError,'already created'):control.queue_admission(item,[dict(signature=item['signature'],status='done')])
        active=[]
        for i,node in enumerate(('node001','node002','node003','node005')):
            active.append(dict(id='t%d'%i,status='queued',node=None,allowed_nodes=[node],cpu_cores=1,ram_mb=4096,
                signature=f'sensing-compressibility/{control.worker.NAME}/L2__full_training/random_{i}'))
        with self.assertRaisesRegex(RuntimeError,'aggregate four'):control.queue_admission(item,active)
        active[0]['allowed_nodes']=['node004']
        with self.assertRaisesRegex(RuntimeError,'one-random-per-node'):control.queue_admission(item,active[:1])
        other=dict(id='tother',status='running',node='node004',allowed_nodes=['node004'],cpu_cores=12,ram_mb=65536)
        result=control.queue_admission(item,[other])
        self.assertEqual((result['pending_reserved_cpu'],result['pending_reserved_ram_mib']),(12,65536))

    def mocked_submit(self,*,request_failure=False,uncertain_cli=False,reserved_ram=0):
        case,group,node='L1__full_training','random_00_10','node004'
        item=control.descriptor(case,group,node);saved=[];requests=[];cli=[]
        inputs=dict(fixture=dict(path='/original/input',max_bytes=32))
        facts=dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node=node,case=case,uid=1004,gid=1008,
            runtime=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1'),resource_ready=True,arrays_read=False,
            scientific_execution=False,capacity_reserved=False,mem_available_kib=32*1024**2,affinity_cpu_count=192,load1m=10.,
            inputs=[dict(role='fixture',path='/original/input',ready=True),dict(role='runtime',path=control.worker.PYTHON.as_posix(),ready=True)])
        class Session:
            selected_gateway='GPU2'
            def __init__(self,keys):pass
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def node(self,*args,**kwargs):
                requests.append((args,kwargs))
                return SimpleNamespace(returncode=1 if request_failure else 0,stdout='not JSON' if request_failure else json.dumps(facts),
                    stderr='synthetic request failed' if request_failure else '')
        rows=[] if not reserved_ram else [dict(id='tother',status='running',node=node,cpu_cores=1,ram_mb=reserved_ram)]
        def call(argv,**kwargs):
            cli.append((argv,kwargs))
            if uncertain_cli:raise subprocess.TimeoutExpired(argv,60,output='partial local CLI')
            return SimpleNamespace(returncode=0,stdout='submitted t999991',stderr='')
        inventory=[dict(name=control.worker.NAME+'.py',bytes=19645),dict(name=control.worker.NAME+'.json',bytes=4611)]
        with contextlib.ExitStack() as stack:
            for target,name,value in (
                (control,'require_acceptance',lambda:inventory),(control,'save',lambda c,g,l,v:saved.append((c,g,l,v))),
                (control,'Path',lambda p:SimpleNamespace(exists=lambda:False)),(control.worker,'source_inputs',lambda case:inputs),
                (control.records,'STATE',Archive()),(control.records,'queue_tasks',lambda:rows),
                (control.records,'exact_queue_records',lambda ids:{'t999991':dict(item,id='t999991')}),
                (control.access,'KeyObservationSession',Session),(control.protocol,'keys',lambda:{}),
                (control.access.transport,'python_command',lambda *a,**k:'fixed original admission command'),
                (control.subprocess,'run',call)):
                stack.enter_context(patch.object(target,name,value))
            if request_failure or uncertain_cli or reserved_ram>32768:
                with self.assertRaises(RuntimeError):control.submit(case,group,node)
                result=None
            else:result=control.submit(case,group,node)
        return result,saved,requests,cli

    def test_actual_new_path_fresh_admission_then_sole_cli_without_installer(self):
        result,saved,requests,cli=self.mocked_submit()
        self.assertEqual((len(requests),len(cli)),(1,1))
        self.assertEqual([x[2] for x in saved],['submission_intent','visibility','fresh_admission','submission_result','receipt'])
        self.assertEqual(result['task_id'],'t999991');self.assertFalse(result['source_reinstalled'])
        self.assertEqual(cli[0][0][1],'submit');self.assertIn('--max-auto-retry',cli[0][0])
        self.assertTrue(all(k not in cli[0][1]['env'] for k in control.access.PASSWORD_ENVIRONMENTS))

    def test_selected_failure_aggregate_memory_and_uncertain_cli_stop_once(self):
        _,saved,requests,cli=self.mocked_submit(request_failure=True)
        self.assertEqual((len(requests),len(cli)),(1,0));self.assertEqual(saved[-1][2],'visibility')
        self.assertEqual(saved[-1][3]['stdout'],'not JSON')
        _,saved,requests,cli=self.mocked_submit(reserved_ram=65536)
        self.assertEqual((len(requests),len(cli)),(1,0));self.assertEqual(saved[-1][2],'visibility')
        _,saved,requests,cli=self.mocked_submit(uncertain_cli=True)
        self.assertEqual((len(requests),len(cli)),(1,1));self.assertTrue(saved[-1][3]['uncertain'])
        self.assertEqual(saved[-1][2],'submission_result')


if __name__=='__main__':unittest.main()
