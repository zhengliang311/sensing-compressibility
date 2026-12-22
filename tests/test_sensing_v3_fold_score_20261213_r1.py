"""Synthetic V3 evaluation: no input, fit, service label or scientific job."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'/'revision'))
import sensing_v3_fold_score_20261213_r1 as score


def fixture(family, gaps):
    saved = dict(holdout_family=family, view='all_network', panel='operational', cases={})
    actual = {}
    b = [2,5,10,15,20,30,50,70]
    for case,gap in zip(score.REAL[family],gaps):
        meta = dict(case_id=case, holdout_family=family, network_type='operational',
                    sentinel_policy='training_tail' if family=='EPA' else 'fixed_random',
                    N=100,K=40,unit='example',s_tr=2.0)
        pred = dict(meta)
        full = sorted(b+[40])
        for kind,budgets,models in [('common',b,score.COMMON),('full',full,score.FULL)]:
            out = {}
            for model in models:
                y = 1 if model=='S' else 1+gap
                out[model] = dict(y=[y]*len(budgets),rmse=[2*y]*len(budgets))
            pred[kind]=dict(budgets=budgets, fractions=[v/100 for v in budgets],
                            below_K=[v<40 for v in budgets],predictions=out,nonincreasing=copy.deepcopy(out))
        saved['cases'][case]=pred
        actual[case]=dict(meta,view='all_network',budgets=full,common_budgets=b,rmse=[0.0]*len(full))
    return saved,actual


class Scores(unittest.TestCase):
    def test_overprediction_and_grid_reversal(self):
        r=score.error_curve([1,4,9],10,2,[0,2,2],[8,4,3])
        self.assertEqual((r['worst_budgets'],r['max_absolute_budgets'],r['max_absolute_error']),([],[1],4))
        self.assertEqual(r['opposite_slope_intervals'],[[1,4]])
        pred,actual=fixture('WebTRIS',[.25])
        k=score.REAL['WebTRIS'][0]
        pred['cases'][k]['full']['predictions']['S']={'rmse':[6]*9,'y':[3]*9}
        flipped=score.evaluate_fold(pred,actual)['cases'][k]['common_to_full_sign_flips']
        self.assertEqual(flipped,{'predictions':['size','B'],'nonincreasing':[]})

    def test_unequal_width_and_worst_optimism(self):
        error = score.error_curve([1,2,5],10,2,[0,0,8],[0,0,0])
        self.assertAlmostEqual(error['E'],1.5)
        self.assertEqual(error['max_underestimate'],4)
        self.assertEqual(error['worst_budgets'],[5])
        self.assertEqual(score.error_curve([1,2],10,2,[0,1],[1,1])['worst_budgets'],[])

    def test_full_grid_extreme_is_retained(self):
        pred,actual = fixture('WebTRIS',[.5])
        key = score.REAL['WebTRIS'][0]
        actual[key]['rmse'][6]=50
        r = score.evaluate_fold(pred,actual)['cases'][key]
        self.assertAlmostEqual(r['common']['predictions']['metrics']['S']['E'],1.0)
        self.assertEqual(r['full']['predictions']['metrics']['S']['worst_budgets'],[40])

    def test_case_then_family_weights_and_delete_one(self):
        folds = [score.evaluate_fold(*fixture(f,g)) for f,g in [('EPA',[0,4]),('EEA',[-.5]),('WebTRIS',[.25])]]
        r = score.decide_priority(folds)
        self.assertAlmostEqual(r['equal_family_average']['B'],1.75/3)
        self.assertAlmostEqual(r['omit_one']['EPA']['B'],-.125)
        self.assertFalse(r['prioritize_S'])
        folds[1] = score.evaluate_fold(*fixture('EEA',[.1]))
        self.assertTrue(score.decide_priority(folds)['prioritize_S'])
        for r in folds:
            r['paired']['common']['predictions']['global_median']=0
        self.assertFalse(score.decide_priority(folds)['prioritize_S'])
        folds[0]['panel']='with_synthetic'
        with self.assertRaises(ValueError):
            score.decide_priority(folds)

    def test_incomplete_or_wrong_target_stops(self):
        pred,actual = fixture('EPA',[1,2])
        key = score.REAL['EPA'][0]
        with self.assertRaises(ValueError):
            score.evaluate_fold(pred,{key:actual[key]})
        for wrong in (dict(view='fixed_sentinel'),dict(unit='different'),dict(common_budgets=list(range(1,9))),
                      dict(rmse=[0.0]*8+[float('nan')])):
            with self.assertRaises(ValueError):
                score.evaluate_fold(pred,dict(actual,**{key:dict(actual[key],**wrong)}))
