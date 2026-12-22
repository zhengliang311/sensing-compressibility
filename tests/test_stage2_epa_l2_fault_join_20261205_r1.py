"""New join integration contracts on synthetic metadata/daily arrays only."""
import copy
import json
from pathlib import Path
import unittest

import numpy as np

from scripts.revision import stage2_epa_l2_fault_join_20261205_r1 as join


def acceptance():
    return dict(state=join.ACCEPTED_STATE,case=join.CASE,owner_plan_task='t39085',pilot_task='t38232',
        groups=[dict(main_record='logs/synthetic-main.json',independent_record='logs/synthetic-independent.json',
            stored_record_prefix='logs/synthetic-stored.')],
        items=[dict(batch=b,task_id='t'+str(90000+i),node='node001',owners=n,group=0,stored_record=b+'.json')
            for i,(b,_,n) in enumerate(join.BATCH_ROWS)])


def normal_report():
    return dict(scheduler_task_id='t30919',state='DAILY_VALIDATION_SUFFICIENT_STATISTICS_PUBLISHED_NOT_INFERENCE',future_read=False,
        ledger_rows=[[join.CASE,m,k,v,'available',i] for i,(k,m,v) in enumerate(
            (k,m,v) for k in join.BUDGETS for m in join.METHODS for v in join.VIEWS)])


class JoinContracts(unittest.TestCase):
    def test_fixed_config_matches_new_definition(self):
        p=Path(__file__).resolve().parents[1]/'configs'/f'{join.NAME}.json'
        self.assertEqual(json.loads(p.read_text(encoding='utf-8')),join.definition())

    def test_complete245_acceptance_is_required(self):
        good=acceptance(); self.assertEqual(len(join.bind_acceptance(good)),245)
        partial=copy.deepcopy(good); partial['items']=partial['items'][:-2]
        with self.assertRaisesRegex(ValueError,'all245'):
            join.bind_acceptance(partial)
        duplicate=copy.deepcopy(good); duplicate['items'][-1]=duplicate['items'][0]
        with self.assertRaisesRegex(ValueError,'owner scope'):
            join.bind_acceptance(duplicate)

    def test_original_budget_lambda_is_not_substituted(self):
        calibration=[dict(budget=k,selected_lambda=join.LAMBDAS[k]) for k in join.BUDGETS]
        bad=copy.deepcopy(calibration); bad[1]['selected_lambda']=1e-4
        plan=dict(schema=join.PLAN_NAME,case=join.CASE,all_random_replicates_retained=99,future_read=False,
            original_lambda_by_budget=bad)
        complete=dict(scheduler_task_id='t39085',batch_count=245,new_owner_coordinates=7782,
            unique_owner_coordinates=7798,logical_alias_coordinates=1002,batch_rows=[list(r) for r in join.BATCH_ROWS],
            original_lambda_by_budget=calibration)
        with self.assertRaisesRegex(ValueError,'lambda'):
            join.bind_plan(plan,complete)

    def test_352_fault_columns_and44_external_normal_references(self):
        mapping=join.normal_mapping(normal_report()); columns=join.condition_columns(mapping)
        self.assertEqual((len(mapping),len(columns)),(44,352))
        self.assertEqual({r['normal_daily_column'] for r in columns},set(range(44)))
        self.assertEqual({r['family'] for r in columns},{'random','leverage'})
        bad=normal_report(); bad['ledger_rows'][-1][5]=0
        with self.assertRaisesRegex(ValueError,'normal references'):
            join.normal_mapping(bad)

    def test_alias_weights_are99_nominal_not_two_unique_owners(self):
        normal={'valid_count':np.ones((365,2),dtype=np.int64)}
        mapping={(6,'sample_lmmse',v):j for j,v in enumerate(join.VIEWS)}
        targets={(6,'sample_lmmse','random',5,v):j for j,v in enumerate(join.VIEWS)}
        columns=[dict(column=i,case=join.CASE,original_budget=6,method='sample_lmmse',view=join.VIEWS[i%2],
            normal_daily_column=i%2) for i in range(4)]
        arrays=dict(model_sse=np.tile([2.,2.,101.,101.],(365,1)),
            matched_reference_sse=np.full((365,4),200.),valid_count=np.ones((365,4),dtype=np.int64))
        totals={n:np.zeros((365,2)) for n in ('model_sse','matched_reference_sse')}
        owner=dict(original_budget=6,method='sample_lmmse')
        reference=dict(original_budget=6,method='sample_lmmse',family='random',nominal_percent=5)
        join.add_owner(totals,targets,owner,[reference]*98,columns,arrays,[0,1],normal,mapping)
        join.add_owner(totals,targets,owner,[reference],columns,arrays,[2,3],normal,mapping)
        np.testing.assert_array_equal(totals['model_sse']/99,3.)
        np.testing.assert_array_equal((totals['matched_reference_sse']-totals['model_sse'])/99,197.)
        arrays['valid_count'][0,0]=0
        with self.assertRaisesRegex(ValueError,'truth counts'):
            join.add_owner(totals,targets,owner,[reference],columns,arrays,[0,1],normal,mapping)
        arrays['valid_count'][0,0]=1; columns[0]['method']='tikhonov'
        with self.assertRaisesRegex(ValueError,'column identity'):
            join.add_owner(totals,targets,owner,[reference],columns,arrays,[0,1],normal,mapping)

    def test_pooled_gain_preserves_adverse_values_and_original_counts(self):
        mapping=join.normal_mapping(normal_report()); columns=join.condition_columns(mapping)
        count=np.zeros((365,44),dtype=np.int64)
        for (k,m,v),c in mapping.items(): count[0,c]=join.COUNTS[v]
        normal=dict(valid_count=count,model_sse=count.astype(float)*2)
        totals={name:np.zeros((365,352)) for name in ('model_sse','matched_reference_sse')}
        for row in columns:
            c=row['column']; n=join.COUNTS[row['view']]; reps=row['nominal_replicates']
            totals['model_sse'][0,c]=4*n*reps
            totals['matched_reference_sse'][0,c]=3*n*reps
        arrays,details,compact=join.finalize(totals,columns,normal)
        self.assertEqual((arrays['model_sse'].shape,len(details),len(compact)),((365,352),352,176))
        self.assertTrue(all(r['matched_gain_MSE']==-1 and r['rmse_original']==2 for r in details))
        self.assertTrue(all(r['fault_minus_normal_MSE']==2 for r in details))
        self.assertEqual(set(arrays),{'model_sse','matched_reference_sse','valid_count','fault_minus_normal_sse','day_start_us'})


if __name__=='__main__':
    unittest.main()
