"""New own-case binding and publication tests; no original arrays or remote calls."""
import copy
import io
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
import numpy as np
from scripts.revision import stage2_simbench_l0_retained_service_20261114_r1 as worker
from scripts.revision import stage2_three_mature_retained_service_20261112_r1 as shared

ROOT=Path(__file__).resolve().parents[1]


def metadata_fixture():
    sources=worker.source_inputs();artifacts={}
    for item in sources.values():
        if 'filename' in item:artifacts[item['filename']]=dict(shape=item['shape'],dtype=item['dtype'])
    valid=dict(schema=worker.BOUNDARY_NAME+'_validation_visible',scale_id='simbench_power_L0',
        manifest_sha256=worker.VALIDATION_ID,training_graph_input_manifest_sha256=worker.TRAINING_ID,
        future_evaluation_permitted=False,future_observation_identity_included=False,validation_selection_permitted=True,
        split={'own_fixed_calendar':True},preprocessing=worker.PREPROCESSING,artifacts=artifacts)
    train=dict(valid,schema=worker.BOUNDARY_NAME+'_training_graph_input',manifest_sha256=worker.TRAINING_ID)
    boundary=dict(schema=worker.BOUNDARY_NAME+'_complete',training_graph_input_manifest_sha256=worker.TRAINING_ID,complete_manifest_published_last=True)
    fit=dict(schema=worker.FIT_NAME,scheduler_task_id='t30930',case=worker.CASE,
        state='OWN_TRAINING_COVARIANCE_PUBLISHED_NOT_SERVICE_ACCEPTANCE',training_rows=21082,
        training_manifest_identity=worker.TRAINING_ID,preprocessing=worker.PREPROCESSING,
        shrinkage_policy='analytic_ledoit_wolf_spherical_tau_normalized_v1',validation_or_future_read=False,
        fit_scalars=dict(shrinkage_alpha=1.,spherical_variance=1.,dimensionless_delta=0.,dimensionless_beta=0.,covariance_rcond_lower_bound=1.),artifacts=artifacts)
    sentinel=np.arange(195,dtype=np.int64)
    summary=dict(N=1942,K_op=81,sentinel_count=195,candidate_capacity=1747,budgets=worker.BUDGETS,
        baseline_extra_mandatory_physical_ids=[],fixed_sentinel_row_positions=sentinel.tolist(),fixed_sentinel_physical_ids=sentinel.tolist())
    partition=dict(schema=worker.IDS_NAME,scheduler_task_id='t30949',case=worker.CASE,
        state='ADOPTED_SIMBENCH_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY',summary=summary,artifacts=artifacts)
    records=dict(validation_manifest=valid,training_manifest=train,boundary_complete=boundary,fit_complete=fit,sentinel_complete=partition)
    axis=np.arange(1942,dtype=np.int64)
    arrays=dict(physical_ids=axis,fit_ids=axis,row_indices=axis,
        ranking=np.concatenate((axis[195:],axis[:195])),sentinel_rows=sentinel,sentinel_ids=sentinel,
        timestamps=np.arange(3514,dtype=np.int64)*900000000+1470580200000000,
        model=np.broadcast_to(np.array(0.,dtype=np.float64),(3514,1942)),
        covariance=np.broadcast_to(np.array(0.,dtype=np.float64),(1942,1942)),
        mean_model=np.zeros(1942),center=np.ones(1942),scale=np.ones(1942))
    return records,arrays


class SimbenchServiceIntegration(unittest.TestCase):
    def test_exact_config_own_roles_and_no_invented_mask_file(self):
        # Detect mixing the old three-case fit/partition or creating nonexistent masks.
        config=json.loads((ROOT/'configs'/(worker.NAME+'.json')).read_text(encoding='utf-8'))
        self.assertEqual(config,worker.binding_definition())
        sources=worker.source_inputs()
        self.assertEqual(len(sources),19)
        self.assertNotIn('mask',sources)
        self.assertTrue(sources['fit_complete']['path'].endswith(worker.FIT_NAME+'/complete.json'))
        self.assertTrue(sources['sentinel_complete']['path'].endswith(worker.IDS_NAME+'/simbench_l0/complete.json'))
        self.assertEqual(sources['truth']['read_phase'],'downstream_scoring_after_prediction')
        self.assertFalse(any('train_model_input' in s['path'] or 'future' in s['path'] for s in sources.values()))
        self.assertEqual((config['execution']['cpu_cores'],config['execution']['ram_mib'],config['execution']['timeout_seconds']),(1,4096,3600))

    def test_complete_metadata_axis_partition_join_does_not_open_truth(self):
        # Actual loader follows all new metadata joins before any original-unit scoring read.
        records,arrays=metadata_fixture();roles=[]
        numerical=SimpleNamespace(_modules=lambda:{'lmmse':SimpleNamespace(ShrinkageCovarianceFit=lambda **kw:SimpleNamespace(**kw))})
        with patch.object(worker,'_json',side_effect=lambda sources,role:records[role]), \
                patch.object(worker,'_array',side_effect=lambda sources,role,decl:(roles.append(role),arrays[role])[1]), \
                patch.object(worker,'shared_module',return_value=numerical):
            loaded=worker.load_case()
            self.assertNotIn('truth',roles)
            self.assertTrue(loaded.mask.all())
            np.testing.assert_array_equal(loaded.binding.training_mean_original,arrays['center'])
            self.assertEqual(loaded.binding.inverse_transform,'identity')
            records['fit_complete']['scheduler_task_id']='t30921'
            with self.assertRaisesRegex(ValueError,'own fit/partition'):worker.load_case()

    def test_existing_math_linear_pu_inverse_and_matched_reference(self):
        # A tiny synthetic call proves the new case interface uses identity, not expm1.
        modules=shared._modules();fit=modules['lmmse'].ShrinkageCovarianceFit(mean_z=np.zeros(3),covariance=np.eye(3),
            shrinkage_alpha=1.,spherical_variance=1.,dimensionless_delta=0.,dimensionless_beta=0.,covariance_rcond_lower_bound=1.)
        center=np.array([1.,1.01,.99]);scale=np.array([.01,.02,.01]);model=np.array([[1.,2.,3.],[-1.,-2.,-3.]])
        binding=SimpleNamespace(case=worker.CASE,spec=dict(budgets=[1],unit='voltage_pu'),
            complete_ranking=np.arange(3,dtype=np.int64),physical_ids=np.array([10,20,30],dtype=np.int64),
            sentinel_rows=np.array([2]),fit=fit,training_center_transformed=center,training_scale_transformed=scale,
            inverse_transform='identity',training_mean_original=center)
        loaded=SimpleNamespace(binding=binding,model=model,mask=np.ones((2,3),dtype=bool))
        prediction,ids,diagnostic=shared.predict_coordinate(loaded,1)
        truth=model*scale+center
        np.testing.assert_allclose(prediction[:,0],truth[:,0])
        np.testing.assert_allclose(prediction[:,1:],np.broadcast_to(center[1:],(2,2)))
        score=shared.score_coordinate(loaded,1,prediction,truth)
        self.assertEqual(set(score['views']),{'all_network','fixed_sentinel','dynamic_unretained'})
        self.assertEqual(score['views']['all_network']['target_observation_count'],6)
        self.assertEqual(score['views']['fixed_sentinel']['target_observation_count'],2)
        self.assertEqual(score['views']['all_network']['skill'],0.)
        self.assertLessEqual(diagnostic['maximum_normalized_backward_error'],1e-10)

    def test_truth_is_original_finite_voltage_and_exact_saved_transform(self):
        # All-true semantics must fail rather than hide actual missing/raw mismatch.
        center=np.array([1.,1.1]);scale=np.array([.01,.02]);raw=np.array([[1.01,1.08],[.99,1.12]])
        loaded=SimpleNamespace(binding=SimpleNamespace(training_center_transformed=center,training_scale_transformed=scale),
            model=(raw-center)/scale,sources={},truth_artifacts={})
        with patch.object(worker,'_array',return_value=raw):self.assertIs(worker.scoring_truth(loaded),raw)
        for bad in (np.full((2,2),np.nan),raw+.01):
            with patch.object(worker,'_array',return_value=bad),self.assertRaises(ValueError):worker.scoring_truth(loaded)

    def test_full_original_budget_publication_orders_prediction_before_truth(self):
        # Exercise actual publish through all16 unique coordinates and last small completion.
        events=[];written=[];prediction=np.ones((2,3));loaded=SimpleNamespace()
        def predict(obj,budget):events.append(('predict',budget));return prediction,np.array([1]),{'small':True}
        def truth(obj):events.append(('truth',None));return prediction
        def write(path,value,**kwargs):written.append((path,value,kwargs))
        numerical=SimpleNamespace(predict_coordinate=predict,score_coordinate=lambda *a:dict(views={v:{'sum_squared_error':0.} for v in ('all_network','fixed_sentinel','dynamic_unretained')}),
            summary_views=lambda value:value,_write_json=write)
        with patch.object(worker,'shared_module',return_value=numerical),patch.object(worker,'load_case',return_value=loaded), \
                patch.object(worker,'scoring_truth',side_effect=truth),patch.object(Path,'mkdir'), \
                patch.object(Path,'open',side_effect=lambda *a,**k:io.BytesIO()),patch.object(worker.np,'save'),patch('builtins.print'):
            report=worker.publish(task='t900100',node='node002',resources={'synthetic':True})
        self.assertEqual(events[:2],[('predict',worker.BUDGETS[0]),('truth',None)])
        self.assertEqual([budget for kind,budget in events if kind=='predict'],worker.BUDGETS)
        self.assertEqual([r['budget'] for r in report['results']],worker.BUDGETS)
        self.assertEqual(sum(len(r['views']) for r in report['results']),48)
        self.assertEqual(written[-1][0].name,'complete.json')
        self.assertEqual(written[-1][2],{'small':True})
        self.assertEqual((report['fit_task'],report['partition_task']),('t30930','t30949'))
        self.assertFalse(report['formal_inference_or_count_selection'])


if __name__=='__main__':unittest.main()
