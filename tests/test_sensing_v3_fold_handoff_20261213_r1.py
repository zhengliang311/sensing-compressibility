"""Interfaces from synthetic compact summaries to V3 per-family held-out scores."""
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'/'revision'))
import sensing_v3_fold_handoff_20261213_r1 as route
from tests.test_sensing_v3_response_read_20261213_r1 import PLAN, TRAIN, synthetic


def inputs(panel, family):
    train, held = route.predict.split_cases(family,panel)
    features = {}
    for i,case in enumerate(sorted(train+held)):
        row = dict(TRAIN[case], raw_missing_fraction=i/100,
                   covariance_effective_rank_ratio=1/(2+i), s_tr=2.+i)
        features[case] = {k:row[k] for k in route.predict.FEATURE_KEYS}
    return features, {k:synthetic(k) for k in train}, {k:synthetic(k) for k in held}


def serialize(x):
    return json.dumps(x,allow_nan=False).encode()


class EndToEnd(unittest.TestCase):
    def test_two_separate_phases_over_original_grid(self):
        for panel,kinds in [('operational',1),('with_synthetic',2)]:
            families = route.score.REAL if kinds==1 else {**route.score.REAL,**route.score.SYNTHETIC}
            results = []
            for family in families:
                features,training,target=inputs(panel,family)
                args = dict(panel=panel,family=family)
                p = route.response_paths(PLAN,panel,family,'predict')
                q = route.response_paths(PLAN,panel,family,'evaluate')
                self.assertEqual((set(p),set(q)), (set(training),set(target)))
                left = {path for sources in p.values() for path in sources.values()}
                right = {path for sources in q.values() for path in sources.values()}
                self.assertFalse(left & right)
                frozen=serialize(route.predict_pair(PLAN,features,training,**args))
                out=route.evaluate_pair(PLAN,features,frozen,target,**args)
                results.append(out)
                for j,view in enumerate(route.score.VIEWS):
                    for k in families[family]:
                        full=out['views'][view]['cases'][k]['full']
                        self.assertEqual(full['actual_rmse'],[v+j for v in full['budgets']])
            summary=route.summarize_panel(results,panel)
            self.assertEqual(len(summary['summaries']),32*kinds)
            self.assertEqual(summary['primary_screen'] is None, kinds==2)
            if kinds==1:
                primary = [r for r in summary['summaries'] if r['view']=='all_network'
                           and r['grid']=='common' and r['shape']=='predictions' and r['model']=='S'][0]
                self.assertAlmostEqual(primary['mean_E'],sum(primary['by_family'].values())/3)
            with self.assertRaises(ValueError):
                route.summarize_panel(results[:-1]+results[:1],panel)

    def test_holdout_boundaries_and_stored_forecast(self):
        panel,family='operational','EPA'
        features,training,target=inputs(panel,family)
        args=dict(panel=panel,family=family)
        with self.assertRaisesRegex(ValueError,'holdout'):
            route.predict_pair(PLAN,features,{**training,**target},**args)
        saved=route.predict_pair(PLAN,features,training,**args)
        with self.assertRaisesRegex(ValueError,'holdout'):
            route.evaluate_pair(PLAN,features,serialize(saved),training,**args)
        held='epa_88101_L2'
        with self.assertRaisesRegex(ValueError,'changed training features'):
            route.evaluate_pair(PLAN,{**features,held:dict(features[held],K=1)},serialize(saved),target,**args)
        saved['views']['all_network']['cases'][held]['full']['predictions']['S']['y'][0] += 1
        with self.assertRaisesRegex(ValueError,'query support'):
            route.evaluate_pair(PLAN,features,serialize(saved),target,**args)
