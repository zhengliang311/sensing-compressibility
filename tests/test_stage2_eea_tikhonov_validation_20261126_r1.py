"""New fixed-lambda validation contracts; synthetic arrays only."""
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

import numpy as np
import scipy.sparse as sp

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts/revision'))
import stage2_eea_tikhonov_validation_20261126_r1 as w
import stage2_eea_train_only_tikhonov_calibration_20261125_r1 as calibration
import stage2_train_only_graph_signal_validation as core
import stage2_eea_webtris_matched_placement_scoring_20261117_r1 as daily
import stage2_epa_guideline_scoring_20261109_r1 as scoring


class ValidationContracts(unittest.TestCase):
    def test_actual_fixed_config_parameters_and_source_roles_do_not_open_sample_predictions(self):
        self.assertEqual(json.loads((ROOT/'configs'/(w.NAME+'.json')).read_text()),w.binding_definition())
        self.assertEqual(len(w.binding_definition()['budget_parameters']),12)
        for k,task in zip(w.BUDGETS,w.CALIBRATION_TASKS):
            r=dict(schema=w.CALIBRATION_NAME,state='EEA_TRAIN_ONLY_LAMBDA_PUBLISHED_NOT_SERVICE_ACCEPTANCE',case=w.CASE,
                budget=k,scheduler_task_id=task,selected_lambda=0.0001,definition=calibration.binding_definition(),
                lambda_coordinates=7,training_block_coordinates=28,validation_or_future_read=False,
                graph_preprocessing_or_ranking_refit=False,count_or_deployment_selected=False)
            self.assertEqual(w.bind_parameter(r,k,calibration),0.0001)
            for change in ({'case':'L1__full_training'},{'budget':999},{'selected_lambda':0.001},{'scheduler_task_id':'t0'}):
                wrong=dict(r,**change)
                with self.assertRaisesRegex(ValueError,'own-budget'):w.bind_parameter(wrong,k,calibration)
        paths=w.source_inputs(3)
        self.assertNotIn('prediction_original.npy',' '.join(r['path'] for r in paths.values()))
        self.assertNotIn('train_model_input',' '.join(r['path'] for r in paths.values()))
        self.assertIn('sample_model_sse.npy',paths)
        self.assertEqual(paths['truth']['read_phase'],'downstream_scoring_after_prediction')
        self.assertEqual(w.modules(production=False)['service'].CASES[w.CASE]['budgets'],list(w.BUDGETS))

    def test_new_prediction_uses_original_math_and_same_raw_mask_and_information(self):
        n,t=w.N,w.ROWS;sentinels=np.arange(131,n,dtype=np.int64);rank=np.arange(n,dtype=np.int64)
        z=(np.arange(t*n,dtype=np.float64).reshape(t,n)%29)/10
        mask=np.ones((t,n),dtype=bool)
        missing_s=np.arange(t*15)<1508;mask[:,sentinels]=(~missing_s).reshape(t,15)
        missing_c=np.arange(t*131)<18006;mask[:,:131]=(~missing_c).reshape(t,131)
        center=np.linspace(5,7,n);scale=np.linspace(1,2,n)
        truth=z*scale+center;truth[~mask]=np.nan
        z=z.copy();z[~mask]=99999.
        b=SimpleNamespace(complete_ranking=rank,sentinel_rows=sentinels,training_mean_original=center)
        timestamps=np.arange(np.datetime64('2022-01-01T00:00:00','us'),np.datetime64('2023-01-01T00:00:00','us'),np.timedelta64(1,'h')).astype(np.int64)
        loaded=SimpleNamespace(binding=b,model=z,mask=mask,timestamps=timestamps)
        context=SimpleNamespace(node_ids=np.arange(n),complete_ranking=rank,laplacian=sp.csr_matrix((n,n),dtype=np.float64),
            training_scale_transformed=scale,training_center_transformed=center,inverse_transform='identity')
        sample=np.broadcast_to(center+0.5,(t,n)).copy()
        saved,_=daily.daily_statistics(w.CASE,truth,sample,mask,center,rank[:3],sentinels,timestamps,scoring)
        read=[]
        def truth_loader():read.append('truth');return truth
        arrays,views,diagnostic=w.evaluate(3,loaded,context,0.0001,core,daily,scoring,truth_loader,saved)
        self.assertEqual(read,['truth']);self.assertEqual(diagnostic['lambda'],0.0001)
        self.assertLessEqual(diagnostic['maximum_solve_backward_error'],1e-9)
        self.assertGreater(diagnostic['empty_availability_observation_count'],0)
        np.testing.assert_array_equal(arrays['valid_count'],saved['valid_count'])
        self.assertEqual(tuple(arrays['valid_count'].sum(0)),w.COUNTS)
        for j,v in enumerate(w.VIEWS):
            observed=mask[:,sentinels] if j else mask
            ref=np.broadcast_to(center,(t,n)).copy()
            for c in rank[:3]:ref[mask[:,c],c]=truth[mask[:,c],c]
            nodes=sentinels if j else np.arange(n)
            want=float((np.where(observed,ref[:,nodes]-truth[:,nodes],0.)**2).sum())
            self.assertAlmostEqual(views[v]['tikhonov_sse'],want,places=5)
        wrong=dict(saved,valid_count=saved['valid_count'].copy());wrong['valid_count'][0,0]+=1
        with self.assertRaisesRegex(ValueError,'daily raw-valid counts'):w.evaluate(3,loaded,context,0.0001,core,daily,scoring,truth_loader,wrong)

    def test_saved_primary_column_binding_rejects_other_placement_and_duplicate_owner(self):
        report=dict(schema=w.DAILY_NAME,state='EEA_WEBTRIS_MATCHED_PLACEMENT_DAILY_LOSSES_PUBLISHED_NOT_INFERENCE',
            case=w.CASE,shard='deterministic',scheduler_task_id='t30981',node='node003',uid=1004,gid=1008,
            output=w.SAMPLE.as_posix(),budgets=list(w.BUDGETS),views=list(w.VIEWS),calendar_days=w.DAYS,daily_columns=96,
            primary_task='t30944',fit_task='t30920',partition_task='t30932',primary_prediction_recomputed=False,future_read=False)
        key='eea_l0/multilayer_informed_primary/k3'
        row=dict(coordinate_key=key,case=w.CASE,budget=3,order_name=w.PRIMARY,owner_key=key,status='primary_saved_prediction',
            selected_rows=[2,4,6],daily_columns=dict(all_network=0,fixed_sentinel=1))
        columns=[None]*96;points=[None]*96
        a=dict(day_start_us=np.arange(np.datetime64('2022-01-01'),np.datetime64('2023-01-01')).astype('datetime64[us]').astype(np.int64),
            model_sse=np.zeros((365,96)),matched_reference_sse=np.zeros((365,96)),valid_count=np.zeros((365,96),dtype=np.int64))
        for j,v in enumerate(w.VIEWS):
            ident=dict(coordinate_key=key,view=v);columns[j]=ident
            a['valid_count'][0,j]=w.COUNTS[j];a['model_sse'][0,j]=100+j;a['matched_reference_sse'][0,j]=200+j
            points[j]=dict(ident,valid_count=w.COUNTS[j],model_sse=100+j,matched_reference_sse=200+j)
        saved,indices=w.bind_sample(3,[2,4,6],report,[row],columns,points,a)
        self.assertEqual(indices,[0,1]);self.assertEqual(saved['model_sse'].shape,(365,2))
        with self.assertRaisesRegex(ValueError,'same fixed physical placement'):w.bind_sample(3,[2,4,7],report,[row],columns,points,a)
        with self.assertRaisesRegex(ValueError,'duplicated'):w.bind_sample(3,[2,4,6],report,[row,copy.deepcopy(row)],columns,points,a)
        bad=copy.deepcopy(columns);bad[1]['view']='dynamic_unretained'
        with self.assertRaisesRegex(ValueError,'view ownership'):w.bind_sample(3,[2,4,6],report,[row],bad,points,a)


if __name__=='__main__':unittest.main()
