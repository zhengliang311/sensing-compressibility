"""New L2 batch contracts; generated arrays only, no remote data or task."""
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid
import numpy as np

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'tests'))
from scripts.revision import stage2_epa_l2_fault_blocks_20261127_r1 as w
from test_stage2_epa_88101_retained_prediction_service_20261108_r1 import synthetic_assets


def fixture():
    math=w.modules();p=math['planner'];binding=math['service'].bind_training_assets(w.CASE,**synthetic_assets(w.CASE))
    manifest=math['panel'].l2_manifest(binding,math);rows=[]
    for scenario in manifest['scenarios']:
        for method in w.METHODS:
            key=scenario['scenario_id']+'/'+method
            rows.append(dict(scenario=scenario['scenario_id'],method=method,status='computed',coordinate_key=key,
                owner_key=key,daily_columns=[2*len(rows),2*len(rows)+1]))
    pilot=dict(schema=p.PANEL_NAME,scheduler_task_id='t38232',case=w.CASE,original_budget=272,
        coordinates=16,daily_columns=32,records=rows,future_read=False)
    plan=p.make_plan(binding,manifest,pilot,p.definition()['original_lambda_by_budget'],math)
    complete=dict(p.specification()['expected_complete'],scheduler_task_id='t39085',batch_count=245,
        all_random_weights_preserved=True,batch_rows=[[k,v['original_budget'],v['new_owner_coordinates']] for k,v in plan['batches'].items()])
    reports={s:dict(schema=p.CALIBRATION_NAME,state='TRAIN_ONLY_L2_TIKHONOV_SHARD_PUBLISHED_PENDING_COMPLETE_SIX_SHARD_JOIN',
        scheduler_task_id=task,case=w.CASE,shard=s,validation_2022_or_future_read=False,
        selected_lambda_by_budget=[dict(budget=k,selected_lambda=p.LAMBDAS[k]) for k in budgets])
        for s,(task,budgets) in p.CALIBRATION_SHARDS.items()}
    normal=dict(schema=math['pilot'].NORMAL_NAME,scheduler_task_id='t30919',
        state='DAILY_VALIDATION_SUFFICIENT_STATISTICS_PUBLISHED_NOT_INFERENCE',future_read=False,
        ledger_rows=[[w.CASE,m,k,v,'available',44+i] for i,(k,m,v) in enumerate(
            (k,m,v) for k in p.BUDGETS for m in w.METHODS for v in w.VIEWS)])
    return math,binding,plan,complete,reports,normal


class L2BatchContracts(unittest.TestCase):
    def test_three_actual_plan_scopes_weights_and_no_pilot_or_peer_input(self):
        math,binding,plan,complete,reports,normal=fixture()
        self.assertEqual(json.loads((ROOT/'configs'/(w.NAME+'.json')).read_text()),w.definition())
        calibration,columns=w.bind_references(reports,normal,math)
        self.assertEqual([r['selected_lambda'] for r in calibration[:3]],[1.,10.,10.]);self.assertEqual(len(columns),44)
        for batch,k in w.BATCHES.items():
            owners,ledger=w.bind_plan(batch,binding,plan,complete,math)
            self.assertEqual(len(owners),32)
            self.assertEqual([r['owner_key'] for r in owners],plan['batches'][batch]['owner_keys'])
            self.assertTrue(all(r['owner_batch']==batch and r['original_budget']==k and r['daily_columns'] is None for r in owners))
            self.assertTrue(all(r['weight_denominator']==(99 if r['family']=='random' else 1) for r in ledger))
            inputs=w.source_inputs(batch,math=math)
            self.assertEqual(len(inputs),40)
            self.assertTrue(all(r.get('max_bytes',0)>0 for r in inputs.values()))
            self.assertFalse(any('pilot_' in role for role in inputs))
            self.assertFalse(any('/pilot_k0272/' in r['path'] or '/batches/' in r['path'] for r in inputs.values()))
            self.assertEqual(w.specification(batch)['output'],plan['batches'][batch]['output'])
        with self.assertRaisesRegex(ValueError,'three released'):w.specification('k0016_p000')
        bad=copy.deepcopy(plan);key=bad['batches']['k0006_p000']['owner_keys'][0]
        bad['owners'][key]['failed_physical_ids']=['wrong-original-id']
        with self.assertRaisesRegex(ValueError,'failure IDs'):w.bind_plan('k0006_p000',binding,bad,complete,math)
        bad=copy.deepcopy(reports);bad['low6']['selected_lambda_by_budget'][0]['selected_lambda']=1e-4
        with self.assertRaisesRegex(ValueError,'per-budget'):w.bind_references(bad,normal,math)

    def test_real_l2_math_all_three_nominal_lambdas_and_failed_inputs_are_not_observed(self):
        math,binding,plan,complete,_,_=fixture();service=math['service']
        z=np.zeros((3,312));raw=np.ones_like(z,dtype=bool);ticks=service.START_US+np.arange(3,dtype=np.int64)*service.HOUR_US
        for batch,k in w.BATCHES.items():
            owners,_=w.bind_plan(batch,binding,plan,complete,math)
            selected={m:next(r for r in owners if r['method']==m) for m in w.METHODS}
            for method,own in selected.items():
                mask=math['fault'].persistent_input_availability(raw,own['failed_rows'])
                altered=z.copy();altered[:,own['failed_rows']]=1e99
                retained=service.retain_inputs(binding,sensor_budget=k,model_input_z=altered,raw_mask=mask,
                    physical_ids=binding.physical_ids,timestamps_us=ticks)
                result=service.predict_retained(binding,retained,method=method)
                self.assertTrue(np.isfinite(result.prediction_original).all())
                self.assertFalse(result.selected_observation_mask[:,np.isin(binding.complete_ranking[:k],own['failed_rows'])].any())
                if method=='tikhonov':self.assertEqual(result.diagnostics['lambda'],math['planner'].LAMBDAS[k])
                limits=w.definition()['numerical_limits']
                if method=='sample_lmmse':
                    self.assertLessEqual(result.diagnostics['maximum_normalized_backward_error'],limits['sample_normalized_backward'])
                    self.assertLessEqual(result.diagnostics['maximum_conservative_forward_error_bound'],limits['sample_conservative_forward'])
                else:self.assertLessEqual(result.diagnostics['maximum_solve_backward_error'],limits['tikhonov_backward'])

    def test_full_worker_original_helpers_publish32_owners64_daily_columns_without_pilot_read(self):
        math,binding,plan,complete,reports,normal=fixture();batch='k0006_p000'
        directory=ROOT/'logs'/('epa_l2_batch_contract_'+uuid.uuid4().hex);directory.mkdir()
        output=directory/'output';output.mkdir()
        truth=np.full((8760,312),2.);mask=np.ones_like(truth,dtype=bool);mask[0,0]=False
        loaded=SimpleNamespace(case=w.CASE,binding=binding,model_input_z=np.zeros_like(truth),raw_mask=mask,
            physical_ids=binding.physical_ids,timestamps_us=math['service'].START_US+np.arange(8760,dtype=np.int64)*math['service'].HOUR_US,
            sources={},raw_truth_record={})
        counts=np.column_stack([mask[:,np.arange(312) if r[3]=='all_network' else binding.sentinel_rows].reshape(365,24,-1).sum((1,2),dtype=np.int64)
            for r in normal['ledger_rows']])
        arrays=dict(model_sse=np.ones((365,88)),matched_reference_sse=np.ones((365,88)),
            valid_count=np.column_stack([np.zeros((365,44),dtype=np.int64),counts]),day_start_us=math['daily'].DAY_START_US)
        normal['artifacts']={k+'.npy':dict(shape=list(v.shape),dtype=str(v.dtype)) for k,v in arrays.items()}
        sources=w.source_inputs(batch,math=math)
        for key,array in arrays.items():
            path=directory/(key+'.npy');np.save(path,array,allow_pickle=False)
            sources['normal_'+key]=dict(path=str(path),max_bytes=300000)
        metadata={sources[k]['path']:v for k,v in [('owner_plan',plan),('owner_plan_complete',complete),('normal_complete',normal)]}
        metadata.update({sources['calibration_'+s]['path']:v for s,v in reports.items()})
        reads=[];calls=[]
        def read(path,**kwargs):reads.append(str(path));return metadata[str(path)]
        def predict(binding,retained,*,method):
            calls.append((retained.budget.k,method))
            return SimpleNamespace(prediction_original=np.zeros_like(truth),selected_observation_mask=retained.budget.selected_observation_mask,
                diagnostics=dict(status='available',maximum_solve_backward_error=1e-15) if method=='tikhonov' else
                    dict(status='available',maximum_normalized_backward_error=1e-16,maximum_conservative_forward_error_bound=1e-15))
        def truth_load(*args):
            self.assertEqual(len(calls),1)
            self.assertEqual(args,({},'raw_truth',{},'validation_pm25.npy',(8760,312),'float64'));return truth
        resource=SimpleNamespace(RUSAGE_SELF=0,getrusage=lambda _:SimpleNamespace(ru_maxrss=1024))
        with patch.dict(sys.modules,{'resource':resource}),patch.object(w,'source_inputs',return_value=sources), \
            patch.object(math['pilot'],'read_json',side_effect=read),patch.object(math['files'],'load_case',return_value=loaded), \
            patch.object(math['files'],'_array',side_effect=truth_load) as loadtruth,patch.object(math['service'],'predict_retained',side_effect=predict):
            report=w.run(batch=batch,task='t999271',node='synthetic_only',math=math,runtime={},directory=output)
        loadtruth.assert_called_once();self.assertEqual(len(calls),32);self.assertEqual(set(reads),set(metadata));self.assertEqual(len(reads),9)
        self.assertEqual((report['computed_owner_coordinates'],report['daily_columns']),(32,64))
        self.assertEqual(np.load(output/'model_sse.npy').shape,(365,64))
        manifest=json.loads((output/'batch_manifest.json').read_text());records=json.loads((output/'owner_records.json').read_text())
        self.assertEqual(len(manifest['owners']),32);self.assertEqual(len(records),32)
        columns=json.loads((output/'columns.json').read_text())
        self.assertEqual([r['column'] for r in columns],list(range(64)))
        self.assertTrue(all(r['case']==w.CASE and r['original_budget']==6 for r in columns))
        for record in records:
            own_columns=[columns[j] for j in record['daily_columns']]
            self.assertEqual([r['view'] for r in own_columns],list(w.VIEWS))
            self.assertTrue(all(r['owner_key']==record['owner_key'] and r['method']==record['method'] for r in own_columns))
        self.assertFalse(report['accepted_pilot_read']);self.assertFalse(report['peer_results_read']);self.assertFalse(report['future_read'])
        for row in records:
            self.assertEqual(row['totals']['all_network']['valid_count'],8760*312-1)
            self.assertEqual(row['totals']['fixed_sentinel']['valid_count'],8760*40-1)
            self.assertEqual(row['totals']['all_network']['model_sse'],4*(8760*(312-6+row['failed_count'])-1))
        self.assertLessEqual((output/'complete.json').stat().st_size,32768)
        bad=copy.deepcopy(records);bad[0]['diagnostics']['maximum_normalized_backward_error']=2e-10
        with self.assertRaisesRegex(ValueError,'quality limit'):w.compact_statistics(bad)


if __name__=='__main__':unittest.main()
