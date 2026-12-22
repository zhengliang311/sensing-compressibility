"""New stored-artifact reader checks using synthetic on-disk NPY/JSON only."""
from contextlib import contextmanager, redirect_stdout
import copy
import io
import json
import math
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch
import uuid
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts/revision'))
import verify_stage2_epa_l1_first_three_stored_once_20261125_r1 as v


def write(path,value):
    path.write_text(json.dumps(value),encoding='utf-8')


@contextmanager
def fixture():
    folder=ROOT/'logs'/('epa_first_three_stored_contract_'+uuid.uuid4().hex)
    folder.mkdir();plan_dir=folder/'plan';normal_dir=folder/'normal'
    plan_dir.mkdir();normal_dir.mkdir()
    day=np.arange(1640995200000000,1672531200000000,86400000000,dtype=np.int64)
    normal_arrays=dict(model_sse=np.ones((365,88),dtype=np.float64),valid_count=np.ones((365,88),dtype=np.int64),day_start_us=day)
    ledger=[]
    budgets=(2,4,8,11,15,23,32,38,47,53,63);methods=('sample_lmmse','tikhonov');views=('all_network','fixed_sentinel')
    for k in budgets:
        for method in methods:
            for view in views:
                col=len(ledger);ledger.append(['L1__full_training',method,k,view,'available',col])
                normal_arrays['valid_count'][:,col]=2 if view=='all_network' else 1
    artifacts={}
    for key,array in normal_arrays.items():
        np.save(normal_dir/(key+'.npy'),array,allow_pickle=False)
        artifacts[key+'.npy']=dict(shape=list(array.shape),dtype=str(array.dtype))
    write(normal_dir/'complete.json',dict(scheduler_task_id='t30919',future_read=False,ledger_rows=ledger,artifacts=artifacts))
    owners={};parts={};all_ledger=[];targets=[]
    for i,(block,task,node) in enumerate(v.TARGETS):
        directory=folder/block;directory.mkdir();key=block+'/owner'
        own=dict(owner_key=key,case='L1__full_training',original_budget=2,method='sample_lmmse',
            failed_physical_ids=[100+i],failed_rows=[i],owner_block=block,source_directory=str(directory))
        owners[key]=own
        first=dict(coordinate_key=key,owner_key=key,case='L1__full_training',original_budget=2,method='sample_lmmse',
            block=block,family='random',weight_numerator=1,weight_denominator=99)
        alias=dict(first,coordinate_key=block+'/alias',owner_key=v.TARGETS[i-1][0]+'/owner' if i else key)
        rows=[first,alias];all_ledger.extend(rows)
        parts[block]=dict(owner_keys=[key],nominal_coordinates=2,new_owner_coordinates=1,
            referenced_owner_blocks=[v.TARGETS[i-1][0],block] if i else [block])
        values=dict(model_sse=np.full((365,2),i+2.,dtype=np.float64),
            matched_reference_sse=np.full((365,2),i+3.,dtype=np.float64),
            valid_count=np.column_stack([np.full(365,2,dtype=np.int64),np.ones(365,dtype=np.int64)]),
            fault_minus_normal_sse=np.full((365,2),i+1.,dtype=np.float64),day_start_us=day)
        decl={}
        for name,array in values.items():
            np.save(directory/(name+'.npy'),array,allow_pickle=False)
            decl[name+'.npy']=dict(shape=list(array.shape),dtype=str(array.dtype))
        columns=[dict(column=j,owner_key=key,case='L1__full_training',original_budget=2,method='sample_lmmse',view=view,
            normal_daily_column=j) for j,view in enumerate(views)]
        totals={}
        summary_views={}
        for j,view in enumerate(views):
            count=int(values['valid_count'][:,j].sum());model=float(values['model_sse'][:,j].sum());reference=float(values['matched_reference_sse'][:,j].sum())
            rmse=math.sqrt(model/count)
            totals[view]=dict(valid_count=count,model_sse=model,matched_reference_sse=reference,rmse_original=rmse,
                matched_gain_MSE=(reference-model)/count,prediction_coverage=1.)
            summary_views[view]=dict(valid_count_values=[count],minimum_model_rmse=rmse,maximum_model_rmse=rmse)
        records=[dict(owner_key=key,original_budget=2,method='sample_lmmse',failed_count=1,daily_columns=[0,1],totals=totals,diagnostics={})]
        external={alias['owner_key']:owners[alias['owner_key']]} if i else {}
        manifest=dict(block=block,owner_plan_task='t38233',future_read=False,owners=[own],nominal_ledger=rows,external_owner_references=external)
        complete=dict(scheduler_task_id=task,node=node,nominal_fault_coordinates=2,computed_owner_coordinates=1,daily_columns=2,
            within_block_alias_coordinates=0 if i else 1,external_alias_coordinates=1 if i else 0,
            referenced_owner_blocks=parts[block]['referenced_owner_blocks'],original_random_weights_preserved=True,artifacts=decl,
            by_budget_method=[dict(original_budget=2,method='sample_lmmse',computed_owners=1,views=summary_views,numerical_maxima={})])
        for name,value in (('block_manifest',manifest),('columns',columns),('owner_records',records),('complete',complete)):
            write(directory/(name+'.json'),value)
        targets.append(dict(block=block,task_id=task,output=str(directory),expected=copy.deepcopy(complete)))
    write(plan_dir/'owner_plan.json',dict(future_read=False,owners=owners,blocks=parts,ledger=all_ledger))
    write(plan_dir/'complete.json',dict(scheduler_task_id='t38233',nominal_fault_coordinates=8800,validation_payload_read=False))
    yield folder,dict(plan=str(plan_dir),normal=str(normal_dir),targets=targets)


class StoredFirstThreeContracts(unittest.TestCase):
    def test_actual_small_bindings_fit_one_request_and_synthetic_stored_join_passes(self):
        spec=v.bindings()
        command='timeout 40s '+v.access.transport.python_command(v.REMOTE,'node003',json.dumps(spec,separators=(',',':')),environment=v.original.ENV)
        self.assertLessEqual(len(command.encode()),65536)
        self.assertEqual([t['task_id'] for t in spec['targets']],['t38238','t38239','t38240'])
        self.assertEqual([t['expected']['computed_owner_coordinates'] for t in spec['targets']],[136,746,672])
        compile(v.REMOTE,'fixed-three-remote','exec')
        with fixture() as (_,synthetic):
            report=v.verify_stored(synthetic)
            self.assertEqual((report['checked_direct_owners'],report['checked_nominal_coordinates'],report['checked_daily_columns']),(3,6,6))
            self.assertEqual(sum(r['external_aliases'] for r in report['blocks']),2)
            self.assertTrue(report['stored_daily_counts_exact'])
            self.assertFalse(report['full_panel_assembled'])

    def test_daily_count_alias_weight_and_stored_sse_corruption_are_rejected(self):
        with fixture() as (folder,spec):
            count_path=folder/'base/valid_count.npy'
            counts=np.load(count_path,allow_pickle=False);counts[0,0]+=1;np.save(count_path,counts,allow_pickle=False)
            with self.assertRaisesRegex(ValueError,'daily valid count'):v.verify_stored(spec)
        with fixture() as (folder,spec):
            plan_path=folder/'plan/owner_plan.json';plan=json.loads(plan_path.read_text())
            plan['ledger'][1]['weight_denominator']=98;write(plan_path,plan)
            manifest_path=folder/'base/block_manifest.json';manifest=json.loads(manifest_path.read_text())
            manifest['nominal_ledger'][1]['weight_denominator']=98;write(manifest_path,manifest)
            with self.assertRaisesRegex(ValueError,'random weight'):v.verify_stored(spec)
        with fixture() as (folder,spec):
            path=folder/'random01_11/model_sse.npy';array=np.load(path,allow_pickle=False)
            array[0,0]=-1.;np.save(path,array,allow_pickle=False)
            with self.assertRaisesRegex(ValueError,'negative stored SSE'):v.verify_stored(spec)

    def test_single_request_failure_retained_before_parse_no_replay_and_environment_cleanup(self):
        with fixture() as (folder,spec):
            session=Mock(selected_gateway='GPU2');session.__enter__=Mock(return_value=session);session.__exit__=Mock(return_value=False)
            session.node.return_value=v.access.transport.Result('retained partial verifier stdout','request failed',2)
            factory=Mock(return_value=session)
            with patch.object(v,'BASE',folder/'one_shot'),patch.object(v,'bindings',return_value=spec), \
                    patch.object(v.original,'read',return_value=dict(independent='PASS',reviewed_consumer=v.SCRIPT)), \
                    patch.object(v.access,'KeyObservationSession',factory), \
                    patch.dict(os.environ,{name:'synthetic-only' for name in v.access.PASSWORD_ENVIRONMENTS}),redirect_stdout(io.StringIO()):
                self.assertEqual(v.main(['--node','node003','--execute']),2)
                self.assertEqual(session.node.call_count,1)
                retained=json.loads((folder/'one_shot.result.json').read_text())
                self.assertEqual(retained['stdout'],'retained partial verifier stdout')
                self.assertFalse(any(name in os.environ for name in v.access.PASSWORD_ENVIRONMENTS))
                self.assertEqual(v.main(['--node','node003','--execute']),2)
                self.assertEqual(session.node.call_count,1)


if __name__=='__main__':unittest.main()
