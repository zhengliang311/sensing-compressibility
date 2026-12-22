"""Synthetic buses only; preserve every original simulated timestamp."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import stage2_simbench_l0_time_stability_20261213_r1 as timecheck


class TimeStability(unittest.TestCase):
    def setUp(self):
        small = patch.multiple(timecheck,N=3,FIXED=1,BUDGETS=[1])
        small.start()
        self.addCleanup(small.stop)
        ids = np.array([4,9,27],dtype=np.int64)
        ticks = 1470580200000000+np.arange(3514,dtype=np.int64)*900_000_000
        truth = np.ones((3514,3))
        m,d = truth.copy(),truth.copy()
        m[:,0], d[:,1] = 21.,31.  # discarded only after coverage check
        m[:,1], d[:,0] = 2.,2.
        m[:,2], d[:,2] = 2.,2.
        d[:672,2] = 3.      # degree minus primary SSE +3 per row
        d[3360:,2] = 1.    # degree minus primary SSE -1 per row
        m.flags.writeable = d.flags.writeable = False
        def meta(task,**kw):
            return dict(case="simbench_l0",scheduler_task_id=task,**kw)
        partition = meta("t30949",summary=dict(fixed_sentinel_row_positions=[2],fixed_sentinel_physical_ids=[27]))
        placement = meta("t46059",budgets=[1],physical_node_ids=ids.tolist(),candidate_rows=[0,1],
                         fixed_sentinel_rows=[2],orders=dict(multilayer_informed_primary=[0,1],physical_degree=[1,0]))
        def arm(retained,extra):
            views = {v:dict(target_observation_count=n,sum_squared_error=s+extra)
                     for v,n,s in (("all_network",10542,7028.),("fixed_sentinel",3514,3514.))}
            return dict(case="simbench_l0",budget=1,unit="voltage_pu",views=views,
                        selected_physical_ids=[retained],fixed_sentinel_physical_ids=[27],
                        sites=[dict(physical_id=i,observed_count=3514) for i in ids.tolist()])
        ms,ds = arm(4,0),arm(9,1862)
        primary = meta("t30954",results=[dict(budget=1,views=ms["views"])])
        degree = meta("t46071",results=[dict(budget=1,views=ds["views"],status="new_degree",owner="physical_degree")])
        points = meta("t46076",metric=timecheck.METRIC,primary_views=[
            dict(view=v,budget=1,n=n,common_retained=0,exact_set_alias=False,position_gain_mse=1862/n)
            for v,n in (("all_network",10542),("fixed_sentinel",3514))])
        self.args = [ticks,truth,ids,partition,placement,primary,degree,points,[(ms,m,ds,d)]]

    def test_original_copy_through_ties_tail_and_weighted_omissions(self):
        result = timecheck.analyze(*self.args)
        self.assertEqual(result["segment_rows"],[672]*5+[154])
        network,fixed = result["contrasts"]
        self.assertEqual(network["weeks"],[1.,0.,0.,0.,0.])
        self.assertEqual(network["remainder"],-1/3)
        self.assertEqual(fixed["weeks"],[3.,0.,0.,0.,0.])
        self.assertEqual(fixed["remainder"],-1.)
        self.assertEqual(fixed["omit"],[-154/2842]+[1862/2842]*4+[2016/3360])

    def test_time_drift_or_changed_degree_prefix(self):
        self.args[0][672] += 1
        with self.assertRaisesRegex(ValueError,"calendar"):
            timecheck.analyze(*self.args)
        self.args[0][672] -= 1
        self.args[-1][0][2]["selected_physical_ids"] = [4]
        with self.assertRaisesRegex(ValueError,"retained"):
            timecheck.analyze(*self.args)

    def test_retained_prediction_still_must_be_finite(self):
        pred = self.args[-1][0][1]
        pred.flags.writeable = True
        pred[0,0] = np.nan
        with self.assertRaisesRegex(ValueError,"incomplete prediction"):
            timecheck.analyze(*self.args)

    def test_parent_sse_count_and_signed_point_required(self):
        v = self.args[5]["results"][0]["views"]["all_network"]
        for field in ("sum_squared_error","target_observation_count"):
            v[field] += 1
            with self.assertRaisesRegex(ValueError,"SSE or count"):
                timecheck.analyze(*self.args)
            v[field] -= 1
        self.args[7]["primary_views"][1]["position_gain_mse"] *= -1
        with self.assertRaisesRegex(ValueError,"signed pooled"):
            timecheck.analyze(*self.args)
