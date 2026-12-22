"""New direct-owner execution contracts, using synthetic arrays only."""
from collections import Counter
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import numpy as np

REPO=Path(__file__).resolve().parents[1];sys.path.insert(0,str(REPO))
from scripts.revision import stage2_epa_l1_fault_blocks_20261125_r1 as worker
from test_stage2_epa_88101_retained_prediction_service_20261108_r1 import synthetic_assets
from test_stage2_epa_persistent_fault_panel_20261125_r2 import original_pilot


def fixture():
    math=worker.modules();binding=math['service'].bind_training_assets(worker.CASE,**synthetic_assets())
    manifest,pilot=original_pilot(math,binding)
    plan=math['panel'].make_owner_plan(binding,manifest,pilot,math)
    complete=dict(math['panel'].specification('l1_plan')['expected_complete'],scheduler_task_id='t38233',
        all_random_weights_preserved=True,blocks=plan['blocks'])
    return math,binding,plan,complete


def reference_metadata(math):
    pilot=math['pilot']
    cal=dict(schema=pilot.CALIBRATION_NAME,state='TRAIN_ONLY_TIKHONOV_LAMBDA_CALIBRATION_PUBLISHED_NOT_SERVICE_ACCEPTANCE',
        scheduler_task_id='t30696',case=worker.CASE,validation_2022_or_future_read=False,
        selected_lambda_by_budget=[dict(budget=k,selected_lambda=v) for k,v in math['service'].SELECTED_LAMBDAS[worker.CASE].items()])
    rows=[]
    for k in worker.BUDGETS:
        for m in worker.METHODS:
            for v in worker.VIEWS:rows.append([worker.CASE,m,k,v,'available',len(rows)])
    normal=dict(schema=pilot.NORMAL_NAME,state='DAILY_VALIDATION_SUFFICIENT_STATISTICS_PUBLISHED_NOT_INFERENCE',
        scheduler_task_id='t30919',future_read=False,ledger_rows=rows)
    return cal,normal


class FirstDirectOwnerBlocks(unittest.TestCase):
    def test_new_actual_plan_summary_counts_are_bound_without_reading_owner_payload(self):
        path=REPO/'logs/stage2_epa_persistent_fault_panel_20261125_r2_originals/l1_plan/complete.json'
        summary=json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(summary['scheduler_task_id'],'t38233')
        self.assertEqual(summary['new_owner_coordinates'],5872)
        self.assertEqual(summary['unique_owner_coordinates'],5888)
        self.assertEqual(summary['accepted_pilot_owner_coordinates'],16)
        self.assertEqual(summary['logical_alias_coordinates'],2912)
        self.assertEqual(sum(worker.ACTUAL_OWNER_COUNTS.values()),5872)
        for block in worker.BLOCKS:
            expected=worker.specification(block)['expected_complete']
            self.assertEqual(expected['computed_owner_coordinates'],summary['blocks'][block]['new_owner_coordinates'])
            self.assertEqual(expected['daily_columns'],2*summary['blocks'][block]['new_owner_coordinates'])
            self.assertEqual(expected['nominal_fault_coordinates'],summary['blocks'][block]['nominal_coordinates'])
        config=json.loads((REPO/'configs'/(worker.NAME+'.json')).read_text(encoding='utf-8'))
        self.assertEqual(config,worker.definition())

    def test_actual_block_publication_uses_real_plan_and_original_statistics_without_peer_reads(self):
        math,binding,plan,complete=fixture();cal,normal=reference_metadata(math)
        truth=np.full((8760,76),2.);mask=np.ones_like(truth,dtype=bool);mask[0,0]=False
        loaded=SimpleNamespace(case=worker.CASE,binding=binding,model_input_z=np.zeros_like(truth),raw_mask=mask,
            physical_ids=binding.physical_ids,timestamps_us=math['service'].START_US+np.arange(8760,dtype=np.int64)*math['service'].HOUR_US,
            sources={},raw_truth_record={})
        counts=np.column_stack([mask[:,np.arange(76) if r[3]=='all_network' else binding.sentinel_rows].reshape(365,24,-1).sum((1,2),dtype=np.int64)
            for r in normal['ledger_rows']])
        arrays=dict(model_sse=np.ones((365,88)),matched_reference_sse=np.ones((365,88)),
            valid_count=np.column_stack([counts,np.zeros((365,44),dtype=np.int64)]),day_start_us=math['daily'].DAY_START_US)
        normal['artifacts']={k+'.npy':dict(shape=list(v.shape),dtype=str(v.dtype)) for k,v in arrays.items()}
        sources=worker.source_inputs('base',math=math)
        expected_reads={sources[k]['path']:v for k,v in [('owner_plan_complete',complete),('owner_plan',plan),
            ('normal_complete',normal),('calibration_complete',cal)]}
        readpaths=[];calls=[];publications={}
        def read(path,limit=32768):
            readpaths.append(str(path));return expected_reads[str(path)]
        def predict(binding,retained,*,method):
            calls.append((retained.budget.k,method))
            return SimpleNamespace(prediction_original=np.zeros_like(truth),selected_observation_mask=retained.budget.selected_observation_mask,
                diagnostics=dict(status='available',maximum_solve_backward_error=1e-15) if method=='tikhonov' else
                    dict(status='available',maximum_normalized_backward_error=1e-16,maximum_conservative_forward_error_bound=1e-15))
        def publish(path,value,*,limit=None):
            if limit:self.assertLessEqual(len(json.dumps(value).encode()),limit)
            publications[Path(path).name]=value
        def raw(*args):
            self.assertEqual(len(calls),1)
            self.assertEqual(args,({},'raw_truth',{},'validation_pm25.npy',(8760,76),'float64'))
            return truth
        resource=SimpleNamespace(RUSAGE_SELF=0,getrusage=lambda _:SimpleNamespace(ru_maxrss=1024))
        with patch.dict(sys.modules,{'resource':resource}),patch.object(worker,'modules',side_effect=AssertionError('reuse bound modules')), \
            patch.object(Path,'stat',return_value=SimpleNamespace(st_size=1000)), \
            patch.object(Path,'open',side_effect=lambda *a,**k:io.BytesIO()), \
            patch.object(np,'load',side_effect=[arrays[k] for k in ('model_sse','matched_reference_sse','valid_count','day_start_us')]), \
            patch.object(math['pilot'],'read_json',side_effect=read),patch.object(math['pilot'],'_write_json',side_effect=publish), \
            patch.object(math['files'],'load_case',return_value=loaded),patch.object(math['files'],'_array',side_effect=raw) as raw_read, \
            patch.object(math['service'],'predict_retained',side_effect=predict):
            result=worker.run(block='base',task='t99999',node='synthetic_only',math=math,runtime={},directory=Path('memory'))
        raw_read.assert_called_once()
        own=plan['blocks']['base']['owner_keys']
        self.assertEqual(len(calls),len(own));self.assertEqual(result['computed_owner_coordinates'],len(own))
        self.assertEqual(result['daily_columns'],2*len(own))
        self.assertEqual(set(readpaths),set(expected_reads));self.assertEqual(len(readpaths),4)
        self.assertFalse(result['peer_results_read']);self.assertFalse(result['accepted_pilot_recomputed'])
        self.assertEqual(len(publications['owner_records.json']),len(own))
        self.assertEqual(len(publications['block_manifest.json']['nominal_ledger']),176)
        self.assertTrue(publications['block_manifest.json']['external_owner_references'])

    def test_actual_plan_owner_selection_alias_ledger_and_static_source_bindings(self):
        math,binding,plan,complete=fixture()
        with patch.object(worker,'modules',side_effect=AssertionError('static binding must not use local imports')):
            paths=worker.source_bindings_expected()
        self.assertEqual(len(paths),7)
        self.assertEqual(paths['panel'],worker.PANEL_SOURCE.as_posix())
        global_owners=[]
        for block in worker.BLOCKS:
            owners,ledger=worker.bind_plan(block,binding,plan,complete)
            self.assertEqual([r['owner_key'] for r in owners],plan['blocks'][block]['owner_keys'])
            self.assertEqual(len(ledger),worker.specification(block)['expected_complete']['nominal_fault_coordinates'])
            self.assertFalse(any(r['owner_block']=='accepted_l1_pilot' for r in owners))
            global_owners.extend(r['owner_key'] for r in owners)
        self.assertEqual(len(set(global_owners)),len(global_owners))
        self.assertEqual(len(global_owners),len(plan['owners'])-16)
        first=plan['owners'][plan['blocks']['base']['owner_keys'][0]]
        first['failed_physical_ids']=['not-an-original-station']
        with self.assertRaisesRegex(ValueError,'physical IDs'):
            worker.bind_plan('base',binding,plan,complete)

    def test_all_original_lambda_and_daily_coordinates_not_low_budget_recalibration(self):
        math,binding,_,_=fixture();cal,normal=reference_metadata(math)
        self.assertEqual(len(worker.bind_references(cal,normal,math)),44)
        cal['selected_lambda_by_budget'][0]['selected_lambda']=.0001
        with self.assertRaisesRegex(ValueError,'lambda mapping'):worker.bind_references(cal,normal,math)
        service=math['service'];z=np.zeros((3,76));mask=np.ones((3,76),dtype=bool)
        mask[:,binding.complete_ranking[0]]=False;z[:,binding.complete_ranking[0]]=1e99
        times=service.START_US+np.arange(3,dtype=np.int64)*service.HOUR_US
        retained=service.retain_inputs(binding,sensor_budget=2,model_input_z=z,raw_mask=mask,
            physical_ids=binding.physical_ids,timestamps_us=times)
        result=service.predict_retained(binding,retained,method='tikhonov')
        self.assertEqual(result.diagnostics['lambda'],10.)

    def test_full_year_scores_only_direct_owners_and_preserves_truth_and_normal(self):
        math,binding,plan,complete=fixture();allowners,_=worker.bind_plan('base',binding,plan,complete)
        owners=[o for o in allowners if o['original_budget'] in (2,4)][:4]
        self.assertEqual(len(owners),4)
        truth=np.full((8760,76),2.);mask=np.ones_like(truth,dtype=bool);mask[0,0]=False
        loaded=SimpleNamespace(case=worker.CASE,binding=binding,model_input_z=np.zeros_like(truth),raw_mask=mask,
            physical_ids=binding.physical_ids,timestamps_us=math['service'].START_US+np.arange(8760,dtype=np.int64)*math['service'].HOUR_US)
        cal,normal=reference_metadata(math);cols=worker.bind_references(cal,normal,math)
        counts=np.column_stack([mask[:,np.arange(76) if r[3]=='all_network' else binding.sentinel_rows].reshape(365,24,-1).sum((1,2),dtype=np.int64)
            for r in normal['ledger_rows']])
        normal_arrays=dict(model_sse=np.ones((365,44)),matched_reference_sse=np.ones((365,44)),valid_count=counts,
            day_start_us=math['daily'].DAY_START_US)
        calls=[];truth_reads=[]
        def predict(binding,retained,*,method):
            calls.append((retained.budget.k,method))
            return SimpleNamespace(prediction_original=np.zeros_like(truth),selected_observation_mask=retained.budget.selected_observation_mask,
                diagnostics={'status':'available','maximum_solve_backward_error':1e-15} if method=='tikhonov' else
                    {'status':'available','maximum_normalized_backward_error':2e-16,'maximum_conservative_forward_error_bound':2e-15})
        def load_truth():
            self.assertEqual(len(calls),1);truth_reads.append(True);return truth
        before=mask.copy()
        with patch.object(math['service'],'predict_retained',side_effect=predict):
            arrays,columns,records,points=worker.evaluate_owners(loaded,owners,normal_arrays,cols,load_truth,math)
        self.assertEqual(Counter(calls),Counter((o['original_budget'],o['method']) for o in owners))
        self.assertEqual(len(truth_reads),1);np.testing.assert_array_equal(mask,before)
        self.assertEqual(arrays['model_sse'].shape,(365,8));self.assertEqual(len(points),4)
        for row in records:
            n=76-row['original_budget']+row['failed_count']
            self.assertEqual(row['totals']['all_network']['model_sse'],4*(8760*n-1))
            self.assertEqual(row['totals']['all_network']['valid_count'],8760*76-1)
            self.assertEqual(row['totals']['fixed_sentinel']['valid_count'],8760*13-1)
        np.testing.assert_array_equal(arrays['fault_minus_normal_sse'],arrays['model_sse']-1)
        summary=worker.compact_statistics(records)
        self.assertEqual(sum(r['computed_owners'] for r in summary),4)
        self.assertTrue(all(r['numerical_maxima'] for r in summary))
        self.assertLess(len(json.dumps(summary).encode()),32768)
        normal_arrays['valid_count'][0,0]-=1
        with patch.object(math['service'],'predict_retained',side_effect=predict):
            with self.assertRaisesRegex(ValueError,'truth counts'):
                worker.evaluate_owners(loaded,owners,normal_arrays,cols,lambda:truth,math)


if __name__=='__main__':unittest.main()
