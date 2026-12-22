"""FIRST4: only the new EPA training binding, compact scalar record and caller."""
import ast
import copy
import json
from pathlib import Path
import sys
import unittest
import numpy as np
import scipy.sparse as sp
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts/revision'))
import stage2_epa_88101_train_only_tikhonov_calibration_20261108_r1 as w
import stage2_train_only_graph_signal_validation as core
import stage1b_four_saved_sampling_stability_20261103_r1 as grid
import prepare_submit_stage2_epa_88101_train_only_tikhonov_calibration_once_20261108_r1 as caller


def ID_fixture(case):
    s=w.CASES[case]; n=s['N']; cap=s['candidate_capacity']
    ids=np.asarray(['%011d'%i for i in range(n)],dtype='U11'); rank=list(range(n-1,-1,-1))
    ranked=ids[rank].tolist()
    row=dict(case=case,original_training_N=n,original_K=s['K'],guidance_task=s['guidance_task'],fit_task=s['fit_task'],
        ranking_row_positions=rank,ranked_physical_ids=ranked,baseline_candidate_capacity=cap,fixed_sentinel_count=s['sentinel_count'],
        candidate_row_positions=rank[:cap],candidate_physical_ids=ranked[:cap],fixed_sentinel_row_positions=rank[cap:],
        fixed_sentinel_physical_ids=ranked[cap:],baseline_extra_mandatory_physical_ids=[],original_ranking_rebuilt_or_changed=False,actual_IDs_bound=True)
    return ids,dict(schema=w.ID_NAME,state='ADOPTED_BASELINE_AND_FIXED_SENTINEL_TRAINING_IDS_BOUND_ONLY',scheduler_task_id='t30664',case='two_cases',results=[row])


class FirstEPACalibration(unittest.TestCase):
    def test_first_scale_rawmask_fourblock_pooled_count_SSE_and_original_lambda_tie(self):
        # Unequal block target counts make an unweighted average of annual MSE wrong.
        z=np.arange(33,dtype=np.float64).reshape(11,3)/10
        mask=np.ones_like(z,dtype=bool); mask[1::2,2]=False; mask[3,0]=False
        z[~mask]=999.0
        scale=np.asarray([2.,3.,5.]); rank=np.arange(3,dtype=np.int64)
        spans=((0,2),(2,5),(5,7),(7,11))
        folds=tuple(core.TrainingTuningFold(i,np.arange(a,b,dtype=np.int64)) for (i,_,_),(a,b) in zip(w.BLOCKS,spans))
        context=w.EPATrainingCalibrationContext(rank,rank,z,mask,scale,sp.csr_matrix((3,3),dtype=np.float64),folds,w.LAMBDAS)
        selected=z[:,:1].copy(); observed=mask[:,:1].copy()
        pred,_=core._tikhonov_z(context,selected,observed,lam=1.)
        np.testing.assert_allclose(pred[observed[:,0],0],selected[observed[:,0],0]*2/(1+core.TIKHONOV_RIDGE))
        self.assertEqual(pred[3,0],0.); self.assertTrue(np.all(pred[:,1:]==0))
        chosen,curve=core._select_tikhonov_lambda(context,k=1)
        self.assertEqual(chosen,min(w.LAMBDAS)); self.assertEqual(len(curve),7)
        compact=w.compact_curve(1,curve)
        for raw,row in zip(curve,compact):
            target=mask.copy(); target[:,0]=False
            expected_count=int(target.sum()); expected_SSE=float(np.dot((z*scale)[target],(z*scale)[target]))
            self.assertEqual(row[2],expected_count); self.assertAlmostEqual(row[3],expected_SSE)
            self.assertAlmostEqual(row[4],expected_SSE/expected_count)
            self.assertEqual(row[2],sum(row[j] for j in (5,7,9,11)))
            self.assertAlmostEqual(row[3],sum(row[j] for j in (6,8,10,12)))
            self.assertNotAlmostEqual(row[4],sum(f['mean_squared_error_centered_transformed'] for f in raw['folds'])/4)
        empty=mask.copy(); empty[:2,1:]=False
        wrong=w.EPATrainingCalibrationContext(rank,rank,z,empty,scale,context.laplacian,folds,w.LAMBDAS)
        with self.assertRaisesRegex(core.ContractError,'no real unretained target'):core._select_tikhonov_lambda(wrong,k=1)

    def test_first_actual_ID_tail_capacity_and_original_grid_requests_not_clipped(self):
        expected={'L1__full_training':[2,4,8,11,15,23,32,38,47,53,63],
            'L2__full_training':[6,16,31,47,62,94,136,156,204,218,272]}
        for case,s in w.CASES.items():
            ids,record=ID_fixture(case); rank=w.bind_IDs(case,record,ids,np=np)
            self.assertEqual(rank[:s['candidate_capacity']].tolist(),record['results'][0]['candidate_row_positions'])
            self.assertEqual(len(rank[s['candidate_capacity']:]),s['sentinel_count'])
            budgets,requests=grid.original_grid(s['N'],s['K'],s['candidate_capacity'])
            self.assertEqual(budgets,expected[case]); self.assertEqual(len(requests),16)
            self.assertEqual(sum(r['status']=='unavailable' for r in requests),5)
            self.assertEqual(len(budgets),len(set(budgets))); self.assertLess(max(budgets),s['N'])
            wrong=copy.deepcopy(record); wrong['results'][0]['candidate_row_positions'][-1]=int(rank[-1])
            with self.assertRaisesRegex(ValueError,'prefix/tail'):w.bind_IDs(case,wrong,ids,np=np)
            wrong=copy.deepcopy(record); wrong['results'][0]['ranked_physical_ids'][0]='99999999999'
            with self.assertRaisesRegex(ValueError,'prefix/tail'):w.bind_IDs(case,wrong,ids,np=np)

    def test_first_complete_scalar_shape_fits_original_32KiB_and_no_array_output(self):
        for case,s in w.CASES.items():
            budgets,requests=grid.original_grid(s['N'],s['K'],s['candidate_capacity'])
            rows=[[k,lam,10939968,1.2345678901234567e+100,1.2345678901234567e+99,
                *[v for _ in range(4) for v in (2734992,1.2345678901234567e+100)],1.2345678901234567e-10] for k in budgets for lam in w.LAMBDAS]
            result=dict(original_requests=requests,unique_feasible_budgets=budgets,selected_lambda_by_budget=[dict(budget=k,selected_lambda=1e-4) for k in budgets],
                curve_columns=['budget','lambda','pooled_count','pooled_SSE','pooled_MSE',*[x for i,_,_ in w.BLOCKS for x in (i+'_count',i+'_SSE')],'max_solve_backward_error'],curve_rows=rows,lambda_coordinate_count=77,block_coordinate_count=308)
            report=w.report_for(case,task='t99999',node='node002',runtime=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1'),
                binding=dict(training_raw_observed_count=10939968,physical_ID_count=s['N'],fixed_center_scale_and_physical_axis_bound=True,original_fit_metadata_task=s['fit_task']),result=result)
            size=len(json.dumps(report,separators=(',',':'),allow_nan=False).encode())
            self.assertLessEqual(size,32768); self.assertEqual(len(rows),77); self.assertFalse(report['validation_2022_or_future_read'])
            self.assertFalse(report['covariance_payload_read']); self.assertFalse(report['numpy_array_artifacts_returned_locally'])
            print('synthetic_complete_bound',case,size)

    def test_first_config_bundle_and_controller_exact_authority_beforeSession(self):
        self.assertEqual(json.loads((ROOT/'configs'/(w.NAME+'.json')).read_text()),w.binding_definition())
        wire,inventory=caller.members('calibration')
        self.assertEqual([r['name'] for r in inventory],[w.NAME+'.py',w.NAME+'.json',w.CORE_NAME+'.py'])
        self.assertLessEqual(len(wire),2097152); self.assertGreater(len(wire),65536)
        self.assertNotIn('SOURCE_READY',caller.NODE); ast.parse(caller.NODE,feature_version=(3,10))
        for case in w.CASES:
            inputs=w.source_inputs(case); self.assertEqual(len(inputs),15)
            self.assertTrue(all(r['path'].startswith(w.ROOT.as_posix()+'/') and '\\' not in r['path'] for r in inputs.values()))
            self.assertTrue(all('2022_fixed' not in r['path'] and 'covariance.npy' not in r['path'] and 'mean_z.npy' not in r['path'] for r in inputs.values()))
            item=caller.descriptor('calibration',case,'node003')
            self.assertEqual((item['cpu_cores'],item['ram_mib'],item['max_auto_retry'],item['result_sync']),(1,4096,0,False))
            self.assertIn('172800s',item['command']); self.assertIn('--case '+case,item['command'])
        records={p:json.loads((ROOT/p).read_text()) for p in (*w.ID_ACCEPTANCES,w.STATION_RULE,w.CALIBRATION)}
        records[caller.AUTHORITY]=dict(state='HUMAN_AUTHORIZED_SECTION76_TWO_EPA_TRAIN_ONLY_TIKHONOV_CALIBRATIONS',
            fixed_cases=list(w.CASES),actual_ID_task='t30664',training_calendar_years=[2018,2019,2020,2021],max_auto_retry=0,result_sync=False)
        caller.require_predecessors(w,read_record=lambda p:records[p])
        wrong=copy.deepcopy(records); wrong[caller.AUTHORITY]['actual_ID_task']='t0'
        with self.assertRaisesRegex(RuntimeError,'authority'):caller.require_predecessors(w,read_record=lambda p:wrong[p])
        wrong=copy.deepcopy(records); wrong[w.CALIBRATION]['tikhonov_lambda_grid']=[1.]
        with self.assertRaisesRegex(RuntimeError,'seven lambdas'):caller.require_predecessors(w,read_record=lambda p:wrong[p])
        self.assertFalse(caller.fresh_local_request(0,121)); self.assertTrue(caller.fresh_local_request(0,120))
        print('three_member_bundle_bytes',[(r['name'],r['bytes']) for r in inventory],'wire',len(wire))


if __name__=='__main__':unittest.main()
