"""New EEA24 source-map and sign contracts only; no science or old math reruns."""
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import stage2_eea_decoder_inference_20261205_r1 as w
import prepare_submit_stage2_eea_decoder_inference_once_20261205_r1 as c


def fixture():
    days=np.arange(1640995200000000,1672531200000000,86400000000,dtype=np.int64)
    count=np.tile(np.asarray(w.COUNTS,dtype=np.int64)//365,(365,1))
    count[0]+=np.asarray(w.COUNTS)%365
    sample=dict(day_start_us=days,valid_count=np.tile(count,(1,48)),
        model_sse=np.tile(count.astype(float)*2,(1,48)),matched_reference_sse=np.tile(count.astype(float)*4,(1,48)))
    report=dict(schema=w.SAMPLE_NAME,state='EEA_WEBTRIS_MATCHED_PLACEMENT_DAILY_LOSSES_PUBLISHED_NOT_INFERENCE',
        shard='deterministic',case=w.CASE,scheduler_task_id='t30981',node='node003',uid=1004,gid=1008,
        output=w.SAMPLE.as_posix(),budgets=list(w.BUDGETS),views=list(w.VIEWS),calendar_days=365,daily_columns=96,
        primary_task='t30944',fit_task='t30920',partition_task='t30932',future_read=False)
    ledger=[];columns=[{} for _ in range(96)];pairs=[]
    for i,target in enumerate(w.targets()):
        budget=target['budget'];key=f'{w.CASE}/{w.PRIMARY}/k{budget}'
        ledger.append(dict(coordinate_key=key,owner_key=key,status='primary_saved_prediction',daily_columns=target['sample_daily_columns']))
        for view,column in target['sample_daily_columns'].items():columns[column]=dict(coordinate_key=key,view=view)
        r=dict(schema=w.TIK_NAME,state='EEA_FIXED_LAMBDA_VALIDATION_DAILY_SCORES_PUBLISHED_NOT_INFERENCE',
            case=w.CASE,budget=budget,scheduler_task_id=target['task_id'],node=target['node'],uid=1004,gid=1008,
            output=target['output'],calibration_task=target['calibration_task'],selected_lambda=.0001,
            sample_daily_task='t30981',sample_daily_source=w.SAMPLE.as_posix(),sample_daily_columns=target['sample_daily_columns'],
            calendar_days=365,validation_rows=8760,paired_daily_counts_equal=True,matched_reference_equal=True,
            sample_prediction_recomputed=False,future_read=False,selected_physical_ids=['p%d'%j for j in range(budget)],
            fixed_sentinel_physical_ids=['s%d'%j for j in range(15)])
        a=dict(day_start_us=days.copy(),valid_count=count.copy(),model_sse=count.astype(float)*(i+3),
               matched_reference_sse=count.astype(float)*4)
        pairs.append((r,a))
    return report,ledger,columns,sample,pairs


class NewContracts(unittest.TestCase):
    def test_original_budget_view_join_and_bound_configuration(self):
        value=fixture();tik,sample,count=w.bind_pairs(*value)
        self.assertEqual(tik.shape,(365,24));self.assertEqual(sample.shape,(365,24))
        self.assertTrue(np.array_equal(count.sum(axis=0),np.tile(w.COUNTS,12)))
        for i in range(12):self.assertTrue(np.array_equal(tik[:,2*i:2*i+2],value[4][i][1]['model_sse']))
        self.assertEqual(w.definition()['targets'],w.targets())

    def test_missing_duplicate_budget_or_owner_is_rejected(self):
        for mode in ('missing','duplicate_budget','duplicate_owner'):
            value=fixture()
            if mode=='missing':value[4].pop()
            elif mode=='duplicate_budget':value[4][1]=value[4][0]
            else:value[1].append(copy.deepcopy(value[1][0]))
            with self.subTest(mode=mode),self.assertRaises(ValueError):w.bind_pairs(*value)

    def test_swapped_view_counts_reference_and_physical_prefix_are_rejected(self):
        for mode in ('view','count','reference','physical'):
            value=fixture()
            if mode=='view':value[2][2],value[2][3]=value[2][3],value[2][2]
            elif mode=='count':value[4][1][1]['valid_count'][0,0]+=1
            elif mode=='reference':value[4][1][1]['matched_reference_sse'][0,0]+=1
            else:value[4][1][0]['selected_physical_ids'][0]='different'
            with self.subTest(mode=mode),self.assertRaises(ValueError):w.bind_pairs(*value)

    def test_frozen_sampler_sign_and_interval_labels(self):
        tik,sample,count=w.bind_pairs(*fixture());calls=[]
        def draws(**kwargs):
            self.assertEqual(kwargs,dict(quarter_days=(90,91,92,92),length=14,replicates=9999,seed=20261120))
            calls.append('draw');return 'shared_weights'
        def simultaneous(primary,controls,counts,weights,rank):
            self.assertIs(primary,tik);self.assertIs(controls,sample);self.assertIs(counts,count)
            self.assertEqual((weights,rank),('shared_weights',9500));calls.append('paired')
            point=np.tile([-2.,2.],12);variable=np.ones(24,dtype=bool);variable[-1]=False
            return point,np.full(24,.25),variable,1.96
        rows,critical=w.infer(tik,sample,count,SimpleNamespace(common_draw_weights=draws,simultaneous=simultaneous))
        self.assertEqual(calls,['draw','paired']);self.assertEqual(critical,1.96)
        self.assertEqual(rows[0]['classification'],'sample_lmmse_lower_mse')
        self.assertEqual(rows[1]['classification'],'tikhonov_lower_mse')
        self.assertEqual((rows[2]['budget'],rows[2]['view']),(7,'all_network'))
        self.assertIsNone(rows[-1]['simultaneous_lower']);self.assertEqual(rows[-1]['interval_status'],'unavailable_zero_variance')

    def test_new_controller_never_recollects_nonterminal_task(self):
        item=c.descriptor('node002');receipt=dict(item,state=c.SUBMITTED,task_id='t99999',result_sync=False,scientific_acceptance=False)
        with patch.object(c,'checked_bundle'),patch.object(c.original,'read',return_value=receipt),\
                patch.object(Path,'exists',return_value=False),patch.object(c.records,'exact_queue_records',return_value={'t99999':dict(status='running')}),\
                patch.object(c.original.first,'check_row'),patch.object(c.access,'KeyObservationSession') as session:
            result=c.collect()
        self.assertEqual(result['state'],'NOT_TERMINAL_NO_SESSION');session.assert_not_called()

    def test_actual_acceptance_record_binding_and_review_hold_before_session(self):
        read=c.original.read
        review=dict(independent='PASS_EEA24_NEW_SOURCE_AND_FROZEN_BINDING',worker=c.WORKER,config=c.CONFIG,
            controller='scripts/revision/prepare_submit_stage2_eea_decoder_inference_once_20261205_r1.py',synthetic_tests_exit=0)
        authority=dict(state='HUMAN_AUTHORIZED_NEXT_ROUND_EEA24_EPA_REMAINING',eea24_inference=True,future_read=False)
        def supplied(path):
            if path==c.SOURCE_REVIEW:return review
            if path==c.AUTHORITY:return authority
            return read(path)
        with patch.object(c.original,'read',side_effect=supplied):
            wire,members=c.checked_bundle()
            self.assertEqual([m['name'] for m in members],[w.NAME+'.py',w.NAME+'.json'])
            self.assertEqual(len(json.loads(wire)),2);self.assertLessEqual(len(wire),65536)
            review['independent']='NOT_REVIEWED'
            with patch.object(c,'save') as save,patch.object(c.access,'KeyObservationSession') as session:
                with self.assertRaises(RuntimeError):c.prepare()
                save.assert_not_called();session.assert_not_called()

    def test_failed_selected_result_is_retained_before_stop(self):
        reply=SimpleNamespace(returncode=1,stdout='partial original output',stderr='original failure')
        with patch.object(c,'save') as save:
            with self.assertRaises(RuntimeError):c.retain('visibility',reply,'GPU2')
        save.assert_called_once_with('visibility',dict(selected_gateway='GPU2',returncode=1,
            stderr='original failure',stdout='partial original output'))


if __name__=='__main__':unittest.main()
