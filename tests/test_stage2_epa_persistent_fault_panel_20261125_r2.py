"""First new panel contracts: synthetic training assets and validation only."""
import io
import json
from collections import defaultdict
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO))
from scripts.revision import stage2_epa_persistent_fault_panel_20261125_r2 as worker
from test_stage2_epa_88101_retained_prediction_service_20261108_r1 import synthetic_assets


def original_pilot(math,binding):
    manifest=math['pilot'].fault_manifest(binding,math['fault'])
    records=[]
    for row in manifest['scenarios']:
        for method in worker.METHODS:
            key=row['scenario_id']+'/'+method
            records.append(dict(scenario=row['scenario_id'],method=method,status='computed',
                coordinate_key=key,owner_key=key,daily_columns=[2*len(records),2*len(records)+1]))
    complete=dict(schema=worker.PILOT_NAME,scheduler_task_id='t38209',case=binding.case,
        original_budget=63,coordinates=16,records=records)
    return manifest,complete


def l2_metadata():
    calibration=dict(schema=worker.L2_CALIBRATION_NAME,
        state='TRAIN_ONLY_L2_TIKHONOV_SHARD_PUBLISHED_PENDING_COMPLETE_SIX_SHARD_JOIN',
        scheduler_task_id='t30766',case='L2__full_training',shard='k272',
        validation_2022_or_future_read=False,selected_lambda_by_budget=[dict(budget=272,selected_lambda=.0001)])
    normal=dict(schema=worker.NORMAL_NAME,scheduler_task_id='t30919',future_read=False,
        state='DAILY_VALIDATION_SUFFICIENT_STATISTICS_PUBLISHED_NOT_INFERENCE',
        ledger_rows=[['L2__full_training',m,272,v,'available',2*i+j] for i,m in enumerate(worker.METHODS)
            for j,v in enumerate(worker.VIEWS)])
    return calibration,normal


class FirstNewFaultPanel(unittest.TestCase):
    def test_frozen_actions_and_training_only_visibility(self):
        self.assertEqual(json.loads((REPO/'configs'/(worker.NAME+'.json')).read_text(encoding='utf-8')),worker.definition())
        self.assertEqual(worker.ACTIONS,('l2_pilot','l1_plan'))
        self.assertEqual(len(worker.source_bindings_expected()),6)
        source=worker.source_inputs('l1_plan')
        self.assertEqual(set(source),{'accepted_ID_metadata','fit_ids','graph_ids','ranking','full_basis',
            'graph_complete','pilot_manifest','pilot_complete','accepted_pilot_source'})
        self.assertEqual(worker.source_inputs('l2_pilot')['calibration_complete']['path'],worker.L2_CALIBRATION.as_posix())
        self.assertTrue(worker.specification('l1_plan')['expected_complete']['training_assets_only'])
        with self.assertRaises(ValueError):worker.specification('l1_plan','base')

    def test_global_owners_preserve_99_weights_and_accepted_pilot_without_cross_budget_alias(self):
        math=worker.modules();binding=math['service'].bind_training_assets('L1__full_training',**synthetic_assets())
        manifest,complete=original_pilot(math,binding)
        plan=worker.make_owner_plan(binding,manifest,complete,math)
        self.assertEqual(len(plan['ledger']),8800)
        self.assertEqual(len(plan['full_candidate_priorities']),100)
        self.assertEqual(len(plan['normal_references']),22)
        self.assertEqual(sum(o['owner_block']=='accepted_l1_pilot' for o in plan['owners'].values()),16)
        self.assertFalse(plan['peer_results_needed_to_compute_own_rows'])
        grouped=defaultdict(list);identities=set()
        for owner in plan['owners'].values():
            ident=(owner['case'],owner['original_budget'],owner['method'],tuple(owner['failed_physical_ids']))
            self.assertNotIn(ident,identities);identities.add(ident)
        for row in plan['ledger']:
            owner=plan['owners'][row['owner_key']]
            self.assertEqual((row['case'],row['original_budget'],row['method']),
                (owner['case'],owner['original_budget'],owner['method']))
            if row['family']=='random':
                self.assertEqual((row['weight_numerator'],row['weight_denominator']),(1,99))
                grouped[(row['original_budget'],row['nominal_percent'],row['method'])].append(row['replicate'])
        self.assertEqual(len(grouped),88)
        self.assertTrue(all(sorted(v)==list(range(99)) for v in grouped.values()))
        for method in worker.METHODS:
            rows=[r for r in plan['ledger'] if r['original_budget']==2 and r['family']=='random'
                and r['replicate']==0 and r['method']==method]
            self.assertEqual(len({r['owner_key'] for r in rows}),1)
        # Each accepted pilot coordinate refers to the original daily owner, not a new job.
        for row in plan['ledger']:
            if row['original_budget']==63 and (row['family']=='leverage' or row['replicate']==0):
                self.assertEqual(plan['owners'][row['owner_key']]['original_task'],'t38209')
        self.assertLess(len(json.dumps({k:{f:v[f] for f in ('random_replicates','nominal_coordinates',
            'new_owner_coordinates','referenced_owner_blocks')} for k,v in plan['blocks'].items()})),32768)

    def test_actual_plan_loader_reads_only_training_basis_and_run_uses_bound_modules(self):
        math=worker.modules();assets=synthetic_assets();ids=assets['physical_ids'];rank=np.arange(75,-1,-1)
        basis=np.column_stack([assets['low_frequency_basis'],np.zeros((76,13))])
        sources=worker.source_inputs('l1_plan');graph=dict(scheduler_task_id='t26934',artifacts={})
        with patch.object(math['files'],'_compute_node'),patch.object(math['files'],'_path',side_effect=lambda s,r:r), \
            patch.object(math['files'],'_json',side_effect=[assets['id_record'],graph]), \
            patch.object(np,'load',side_effect=[ids,ids.copy(),rank]), \
            patch.object(math['files'],'_array',return_value=basis) as array:
            binding=worker.load_plan_binding(math,sources)
        array.assert_called_once_with(sources,'full_basis',{},'node_basis.npy',(76,76),'float64')
        manifest,complete=original_pilot(math,binding);publications={}
        def publish(path,value,*,limit=None):
            if limit:self.assertLessEqual(len(json.dumps(value).encode()),limit)
            publications[Path(path).name]=value
        with patch.object(worker,'modules',side_effect=AssertionError('production must reuse bound modules')), \
            patch.object(worker,'load_plan_binding',return_value=binding), \
            patch.object(math['pilot'],'read_json',side_effect=[manifest,complete]), \
            patch.object(math['pilot'],'_write_json',side_effect=publish), \
            patch.object(Path,'stat',return_value=SimpleNamespace(st_size=1234)):
            report=worker.run_plan(task='t99999',node='synthetic_only',math=math,runtime={},directory=Path('memory'))
        self.assertEqual(report['nominal_fault_coordinates'],8800)
        self.assertEqual(report['accepted_pilot_owner_coordinates'],16)
        self.assertFalse(report['validation_payload_read'])
        self.assertFalse(report['prediction_or_scoring_performed'])
        self.assertEqual(set(publications),{'owner_plan.json','complete.json'})

    def test_original_l2_predictors_hide_failed_values_and_bind_original_lambda(self):
        math=worker.modules();service=math['service']
        binding=service.bind_training_assets('L2__full_training',**synthetic_assets('L2__full_training'))
        manifest=worker.l2_manifest(binding,math)
        self.assertEqual([r['failed_count'] for r in manifest['scenarios']],[14,28,55,82]*2)
        cal,normal=l2_metadata();self.assertEqual(len(worker.bind_l2_references(cal,normal,service)),4)
        cal['scheduler_task_id']='t30696'
        with self.assertRaisesRegex(ValueError,'L2 original'):worker.bind_l2_references(cal,normal,service)
        cal['scheduler_task_id']='t30766';cal['selected_lambda_by_budget'][0]['selected_lambda']=.01
        with self.assertRaisesRegex(ValueError,'lambda'):worker.bind_l2_references(cal,normal,service)
        row=manifest['scenarios'][0];mask=math['fault'].persistent_input_availability(np.ones((3,312),bool),row['failed_rows'])
        z=np.zeros((3,312));z[:,row['failed_rows']]=1e8
        times=service.START_US+np.arange(3,dtype=np.int64)*service.HOUR_US
        def retained(values):return service.retain_inputs(binding,sensor_budget=272,model_input_z=values,
            raw_mask=mask,physical_ids=binding.physical_ids,timestamps_us=times)
        for method in worker.METHODS:
            one=service.predict_retained(binding,retained(z),method=method)
            z[:,row['failed_rows']]*=-2
            two=service.predict_retained(binding,retained(z),method=method)
            np.testing.assert_array_equal(one.prediction_original,two.prediction_original)
            self.assertEqual(one.budget,272)
            if method=='tikhonov':self.assertEqual(one.diagnostics['lambda'],.0001)

    def test_l2_publisher_counts_survivors_zero_reuse_and_original_file_contract(self):
        math=worker.modules();service=math['service']
        binding=service.bind_training_assets('L2__full_training',**synthetic_assets('L2__full_training'))
        truth=np.full((8760,312),2.,dtype=np.float64);mask=np.ones_like(truth,dtype=bool);mask[0,0]=False
        loaded=SimpleNamespace(case=binding.case,binding=binding,model_input_z=np.zeros_like(truth),raw_mask=mask,
            physical_ids=binding.physical_ids,timestamps_us=service.START_US+np.arange(8760,dtype=np.int64)*service.HOUR_US,
            sources={},raw_truth_record={})
        counts=np.column_stack([mask[:,nodes].reshape(365,24,-1).sum((1,2),dtype=np.int64)
            for m in worker.METHODS for nodes in (np.arange(312),binding.sentinel_rows)])
        arrays=dict(model_sse=np.ones((365,4)),matched_reference_sse=np.ones((365,4)),valid_count=counts,
            day_start_us=math['daily'].DAY_START_US)
        for key in ('model_sse','matched_reference_sse','valid_count'):
            arrays[key]=np.column_stack([arrays[key],np.zeros((365,84),dtype=arrays[key].dtype)])
        cal,normal=l2_metadata();normal['artifacts']={k+'.npy':dict(shape=list(v.shape),dtype=str(v.dtype)) for k,v in arrays.items()}
        calls=[];publications={}
        def predict(binding,retained,*,method):
            calls.append((method,retained.budget.k))
            return SimpleNamespace(prediction_original=np.zeros_like(truth),
                selected_observation_mask=retained.budget.selected_observation_mask,
                diagnostics=dict(lambda_at_original_budget=.0001 if method=='tikhonov' else None))
        def raw(*args):
            self.assertEqual(len(calls),1)
            self.assertEqual(args,({},'raw_truth',{},'validation_pm25.npy',(8760,312),'float64'))
            return truth
        def publish(path,value,*,limit=None):
            if limit:self.assertLessEqual(len(json.dumps(value).encode()),limit)
            publications[Path(path).name]=value
        resource=SimpleNamespace(RUSAGE_SELF=0,getrusage=lambda _:SimpleNamespace(ru_maxrss=1024))
        with patch.dict(sys.modules,{'resource':resource}),patch.object(Path,'stat',return_value=SimpleNamespace(st_size=1000)), \
            patch.object(Path,'open',side_effect=lambda *a,**k:io.BytesIO()), \
            patch.object(math['pilot'],'read_json',side_effect=[normal,cal]), \
            patch.object(math['pilot'],'_write_json',side_effect=publish), \
            patch.object(np,'load',side_effect=[arrays[k] for k in ('model_sse','matched_reference_sse','valid_count','day_start_us')]), \
            patch.object(math['files'],'load_case',return_value=loaded) as load, \
            patch.object(math['files'],'_array',side_effect=raw) as raw_read, \
            patch.object(service,'predict_retained',side_effect=predict):
            result=worker.run_l2(task='t99999',node='synthetic_only',math=math,runtime={},directory=Path('memory'))
        load.assert_called_once_with('L2__full_training');raw_read.assert_called_once()
        self.assertEqual(len(calls),16);self.assertEqual(result['coordinates'],16)
        self.assertFalse(result['normal_prediction_recomputed'])
        self.assertEqual(result['original_calibration_task'],'t30766')
        for row in result['records']:
            self.assertEqual(row['totals']['all_network']['valid_count'],8760*312-1)
            self.assertEqual(row['totals']['fixed_sentinel']['valid_count'],8760*40-1)
            self.assertEqual(row['totals']['all_network']['model_sse'],4*(8760*(40+row['failed_count'])-1))
            self.assertEqual(row['totals']['fixed_sentinel']['model_sse'],4*(8760*40-1))
        self.assertEqual(len(publications['columns.json']),32)
        self.assertEqual(result['artifacts']['fault_minus_normal_sse.npy']['shape'],[365,32])


if __name__=='__main__':unittest.main()
