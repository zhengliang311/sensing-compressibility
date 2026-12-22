"""Synthetic end-to-end split, saved forecast and scorer; no empirical labels."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'/'revision'))
import sensing_v3_fold_predict_20261213_r1 as pred
import sensing_v3_fold_score_20261213_r1 as score


def records(name):
    plan=json.loads((ROOT/'configs'/('sensing_v3_'+name+'_20261213_r1.json')).read_text(encoding='utf-8'))
    return {r['case_id']:r for r in plan['cases']}


class HandOff(unittest.TestCase):
    def test_train_predict_save_then_evaluate(self):
        # The manifests provide identities and geometry only. All numeric responses
        # and scale/covariance estimates here are synthetic.
        catalog=records('training_inputs')
        targets=records('response_sources')
        self.assertEqual(set(targets),set(pred.GRID))
        self.assertEqual(set(catalog),set(pred.GRID))
        inputs={}
        for j,(case,row) in enumerate(catalog.items()):
            source=targets[case]
            for k in ('source_case','holdout_family','unit'):
                self.assertEqual(row[k],source[k])
            common=[source['full_budgets'][i] for i in source['common_indices_0based']]
            self.assertEqual(tuple(common),pred.GRID[case].common)
            x = dict(row,s_tr=1.0+j,raw_missing_fraction=j/100,covariance_effective_rank_ratio=1/(2+j))
            inputs[case]={k:x[k] for k in pred.FEATURE_KEYS}
        operational=[]
        for panel,families in [('operational',score.REAL),('with_synthetic',{**score.REAL,**score.SYNTHETIC})]:
            for family in families:
                train,held=pred.split_cases(family,panel)
                self.assertEqual(set(held),set(families[family]))
                for view in score.VIEWS:
                    fit_input = {k:dict(view=view,budgets=list(pred.GRID[k].common),
                                        rmse=[(i+1)/10 for i in range(8)]) for k in train}
                    result=pred.predict_fold(holdout_family=family,view=view,panel=panel,
                                             features={k:inputs[k] for k in train+held},training_rmse=fit_input,
                                             target_budgets={k:targets[k]['full_budgets'] for k in held})
                    frozen=json.dumps(result,sort_keys=True,allow_nan=False)
                    # No evaluation data exists in the predicting call.
                    truth={k:dict(inputs[k],view=view,budgets=targets[k]['full_budgets'],
                                  common_budgets=list(pred.GRID[k].common),
                                  rmse=[0.0]*pred.GRID[k].full_grid_n) for k in held}
                    saved=json.loads(frozen)
                    fold=score.evaluate_fold(saved,truth)
                    truth[held[0]]['rmse'][-1]=200.0
                    changed=score.evaluate_fold(saved,truth)
                    self.assertNotEqual(fold['cases'][held[0]],changed['cases'][held[0]])
                    self.assertEqual(json.dumps(saved,sort_keys=True,allow_nan=False),frozen)
                    if panel=='operational' and view=='all_network':
                        operational.append(fold)
        self.assertEqual(score.decide_priority(operational)['scope'],'retrospective_screen_only')
