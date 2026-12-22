"""Only new remaining-block acceptance, metadata planning and submission contracts."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shlex
import socket
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts.revision import prepare_submit_stage2_eea_webtris_matched_placement_random_remaining_once_20261117_r1 as c
from tests.test_stage2_eea_webtris_matched_placement_random_remaining_20261117_r1 import remaining_fixture,w


class RemainingControllerContracts(unittest.TestCase):
    def test_new_bundle_keeps_first_scope_separate_and_reads_actual_first_acceptance_format(self):
        read=c.read
        review=dict(independent='PASS_REMAINING_DIRECT_OWNER_RELEASE_ONLY',reviewed_members=[*c.PATHS,c.first.FREEZE,c.CONTROLLER])
        with patch.object(c,'read',side_effect=lambda p:review if p==c.REVIEW else read(p)),patch.object(c.access,'KeyObservationSession') as remote:
            wire,members=c.checked_bundle()
            self.assertLess(len(wire),65536);self.assertEqual(len(members),2)
            self.assertNotIn('random00_10',c.worker.SHARDS)
            for case,task in [('eea_l0','t30983'),('webtris_l0','t30984')]:
                fact=c.accepted_publication(case,'random00_10')
                self.assertEqual(fact['task_id'],task)
                self.assertEqual(fact['schema'],w.first.NAME)
                self.assertEqual(fact['ledger_rows'],11*len(w.CASES[case]['budgets']))
            self.assertFalse(remote.called)

    def test_metadata_only_plan_uses_two_original_jsons_and_never_arrays(self):
        for case in w.CASES:
            with self.subTest(case=case),remaining_fixture(case) as f:
                records={'complete.json':f.complete,'placement_orders.json':f.orders};reads=[]
                spec=SimpleNamespace(name='remaining_original_order_plan',loader=SimpleNamespace(exec_module=lambda m:None))
                def meta(path,bound):reads.append(Path(path).name);return records[Path(path).name]
                with patch.dict(sys.modules,{}),patch.object(sys,'argv',['plan',case,'node003','installed-new-worker']),\
                        patch.object(socket,'gethostname',return_value='node003'),patch.object(os,'getuid',return_value=1004,create=True),\
                        patch.object(os,'getgid',return_value=1008,create=True),patch.object(importlib.util,'spec_from_file_location',return_value=spec),\
                        patch.object(importlib.util,'module_from_spec',return_value=w),patch.object(w.base,'read_json',side_effect=meta),\
                        patch.object(w.np,'load',side_effect=AssertionError('no scientific arrays in metadata plan')),\
                        contextlib.redirect_stdout(io.StringIO()) as captured:
                    exec(compile(c.PLAN,'<remaining-metadata-plan>','exec'),{})
                result=json.loads(captured.getvalue())
                self.assertEqual(reads,['complete.json','placement_orders.json'])
                self.assertEqual(result['plan'],w.dependency_plan(case,f.orders['orders']))
                self.assertFalse(result['arrays_read']);self.assertFalse(result['validation_or_future_read'])

    def test_each_case_requires_its_actual_first_and_only_its_real_direct_owners(self):
        with remaining_fixture('eea_l0') as f:
            plan=w.dependency_plan('eea_l0',f.orders['orders']);seen=[]
            facts={r['shard']:r for r in f.receipts}
            def accept(case,shard):seen.append(shard);return facts[shard]
            with patch.object(c,'read',return_value=dict(plan=plan)),patch.object(c,'accepted_publication',side_effect=accept):
                got=c.owner_facts('eea_l0','random22_32')
            self.assertEqual(seen[0],'random00_10')
            self.assertNotIn('random11_21',seen)
            required=next(r for r in plan['remaining_ranges'] if r['shard']=='random22_32')['external_owner_keys']
            self.assertEqual({r['shard'] for r in got},set(required))
            with patch.object(c,'accepted_publication',side_effect=RuntimeError('first has no actual acceptance')),\
                    patch.object(c.access,'KeyObservationSession') as remote:
                with self.assertRaisesRegex(RuntimeError,'no actual acceptance'):c.owner_facts('eea_l0','random22_32')
                self.assertFalse(remote.called)

    def test_new_descriptor_binds_original_owner_json_and_not_any_previous_task_command(self):
        with remaining_fixture('webtris_l0') as f:
            item=c.descriptor('webtris_l0','random11_21','node004',f.receipts)
            args=shlex.split(item['cmd'])
            self.assertEqual(json.loads(args[args.index('--owner-receipts-json')+1]),f.receipts)
            self.assertEqual(item['output'],w.output_for('webtris_l0','random11_21').as_posix())
            self.assertEqual(item['allowed_nodes'],['node004']);self.assertEqual(item['max_auto_retry'],0)
            with self.assertRaises(ValueError):c.descriptor('webtris_l0','random00_10','node004',f.receipts)

    def test_measured_block_submit_once_and_selected_failure_stops_without_cli(self):
        for failed in (False,True):
            with self.subTest(selected_failure=failed),remaining_fixture('eea_l0') as f:
                case,shard,node='eea_l0','random11_21','node003';key=c.label(case,shard)
                item=c.descriptor(case,shard,node,f.receipts);saved={};calls=[];tasks={};requests=[]
                inventory=[dict(name=w.NAME+'.py',bytes=1),dict(name=w.NAME+'.json',bytes=1)]
                inputs=dict(w.source_inputs(case,shard,f.receipts),runtime=dict(path=w.PYTHON.as_posix(),kind='runtime'))
                observed=dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node=node,case=case,uid=1004,gid=1008,
                    runtime=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1'),source_bindings=w.expected_source_bindings(),
                    resource_ready=True,arrays_read=False,scientific_execution=False,capacity_reserved=False,
                    inputs=[dict(role=k,path=r['path'],ready=True) for k,r in inputs.items()],
                    mem_available_kib=64*1024**2,affinity_cpu_count=192,load1m=4.,captured_epoch=1234)
                def save(name,value):
                    if name in saved:raise FileExistsError(name)
                    saved[name]=value
                def unattempted(case,shard,item):
                    if key+'.submission_intent' in saved:raise RuntimeError('original remaining block already consumed')
                    return dict(same_node_task_ids=['peer'],pending_reserved_cpu=2,pending_reserved_ram_mib=4096)
                class Session:
                    selected_gateway='GPU2'
                    def __init__(self,keys):pass
                    def __enter__(self):return self
                    def __exit__(self,*a):pass
                    def node(self,n,cmd,timeout):
                        requests.append((n,cmd))
                        return SimpleNamespace(returncode=1 if failed else 0,stderr='',stdout='failure' if failed else json.dumps(observed))
                def submit(argv,**kwargs):
                    calls.append((argv,kwargs));tasks['t987654']=dict(item,id='t987654',status='queued')
                    return SimpleNamespace(returncode=0,stdout='submitted t987654',stderr='')
                peer=dict(id='peer',status='running',node=node,cpu_cores=2,ram_mb=4096)
                with patch.object(c,'checked_bundle',return_value=(b'[]',inventory)),patch.object(c,'owner_facts',return_value=f.receipts),\
                        patch.object(c,'require_unattempted',side_effect=unattempted),patch.object(c,'save',side_effect=save),\
                        patch.object(c,'read',return_value=c.prepared(inventory)),patch.object(c.protocol,'keys',return_value={}),\
                        patch.object(c.access,'KeyObservationSession',Session),patch.object(c.access.transport,'python_command',return_value='new-admission'),\
                        patch.object(c.records,'queue_tasks',return_value=[peer]),patch.object(c.records,'exact_queue_records',side_effect=lambda ids:{t:tasks[t] for t in ids}),\
                        patch.object(c.subprocess,'run',side_effect=submit):
                    if failed:
                        with patch.dict(os.environ,{k:'mock-only' for k in c.access.PASSWORD_ENVIRONMENTS}),contextlib.redirect_stdout(io.StringIO()):
                            self.assertEqual(c.main(['submit','--case',case,'--shard',shard,'--node',node]),2)
                            self.assertTrue(all(k not in os.environ for k in c.access.PASSWORD_ENVIRONMENTS))
                        self.assertFalse(calls);self.assertEqual(saved[key+'.visibility']['returncode'],1)
                    else:
                        receipt=c.submit(case,shard,node)
                        self.assertEqual(receipt['task_id'],'t987654');self.assertEqual(receipt['owner_publication_facts'],f.receipts)
                        self.assertEqual(saved[key+'.fresh_admission']['queue_after']['pending_reserved_ram_mib'],4096)
                        with self.assertRaisesRegex(RuntimeError,'already consumed'):c.submit(case,shard,node)
                        self.assertEqual(len(calls),1)
                        self.assertEqual(calls[0][1]['env']['SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS'],'0')
                    self.assertEqual(len(requests),1)


if __name__=='__main__':unittest.main()
