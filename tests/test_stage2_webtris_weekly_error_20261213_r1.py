"""Synthetic metadata and error totals only; no observations, predictions or I/O."""
import copy
import json
import math
from unittest import TestCase

from tests.test_stage2_webtris_matched_placement_window_analysis_20261125_r1 import fixture, w
from scripts.revision import stage2_webtris_weekly_error_20261213_r1 as weekly


def rows(result):
    return [dict(zip(result["weekly_columns"],r,strict=True)) for r in result["weekly"]]


def index(k, j=0):
    return w.BUDGETS.index(k)*2+j


class Weekly(TestCase):
    @classmethod
    def setUpClass(cls):
        blocks,_,_ = fixture()
        cls.block = blocks[0][1:]   # original deterministic layout, entirely artificial values
        _,_,_,points,arrays = cls.block
        count, loss = arrays["valid_count"], arrays["model_sse"]
        count[0,::2] += 3000
        count[14,::2] -= 3000
        count[0,1::2] -= 100
        count[14,1::2] += 100
        for k,mse in ((372,(4,4,4)),(492,(1,25,4)),(520,(9,16,4))):
            i = index(k)
            for t,(start,stop) in enumerate(weekly.WEEKS):
                loss[start:stop,i] = count[start:stop,i]*mse[t]
                loss[start:stop,i+1] = count[start:stop,i+1]
        for i,point in enumerate(points):
            point["model_sse"] = float(loss[:,i].sum())

    def test_all_prefixes_view_counts_and_three_weeks_close_to_pooled(self):
        source = weekly.source_inputs(w)
        self.assertEqual(len(source),7)
        self.assertTrue(all(key.startswith("deterministic/") for key in source))
        result = weekly.decompose(w,*self.block)
        self.assertEqual(len(result["weekly"]),96)
        self.assertEqual(len(result["pooled"]),32)
        parts = rows(result)
        for k,view,total,rmse in result["pooled"]:
            group = [r for r in parts if (r["budget"],r["view"])==(k,view)]
            self.assertEqual([r["week"] for r in group],[1,2,3])
            self.assertEqual(sum(r["valid_count"] for r in group),w.COUNTS[w.VIEWS.index(view)])
            self.assertTrue(math.isclose(sum(r["SSE"] for r in group),total))
            self.assertAlmostEqual(sum(r["MSE_contribution_21d"] for r in group),rmse**2)
            self.assertAlmostEqual(sum(r["fraction_of_21d_SSE"] for r in group),1.)
        self.assertLessEqual(len(json.dumps(result,separators=(",",":"),allow_nan=False).encode())+1,32768)

    def test_changes_use_full_denominator_keep_each_week_sign_and_match_adjacent_grids(self):
        out = weekly.decompose(w,*self.block)
        delta = {(k,l,v):[d,*weeks] for k,l,v,d,*weeks in out["changes"]}
        self.assertEqual(len(delta),8)
        jumps = delta[372,492,w.VIEWS[0]]
        counts = self.block[-1]["valid_count"][:,0]
        weighted = [-3 * int(counts[:7].sum())/w.COUNTS[0],21 * int(counts[7:14].sum())/w.COUNTS[0],0.]
        self.assertEqual(jumps[1:],weighted)
        self.assertNotAlmostEqual(jumps[0],(-3+21)/3)
        self.assertEqual(delta[372,492,w.VIEWS[1]],[0.,0.,0.,0.])
        for view in w.VIEWS:
            for i in range(4):
                self.assertAlmostEqual(delta[372,492,view][i]+delta[492,520,view][i],delta[372,520,view][i])

    def test_zero_mass_tied_peak_and_bounds_not_a_point_estimate(self):
        report,ledger,cols,points,arrays = copy.deepcopy(self.block)
        i = index(520)
        arrays["model_sse"][:,i:i+2] = 0.
        arrays["model_sse"][[12,13],i] = 4.*96*(668-520)
        points[i]["model_sse"] = 8.*96*(668-520)
        points[i+1]["model_sse"] = 0.
        result = weekly.decompose(w,report,ledger,cols,points,arrays)
        high = [r for r in rows(result) if r["budget"]==520 and r["week"]==2]
        full, held = high
        self.assertEqual(full["peak_SSE_day_indices"],[12,13])
        self.assertEqual(full["single_day_share_of_week_SSE"],.5)
        self.assertEqual(full["max_abs_error_lower"],2.)
        self.assertEqual(full["max_abs_error_upper"],math.sqrt(4.*96*(668-520)))
        self.assertEqual(held["peak_SSE_day_indices"],[])
        self.assertIsNone(held["fraction_of_21d_SSE"])
        self.assertEqual(held["max_abs_error_upper"],0.)
        self.assertFalse(result["confidence_intervals"])

    def test_wrong_calendar_count_prefix_axis_or_total_stops_before_attribution(self):
        i = index(492)
        expected = {"day":"calendar", "count":"shared valid counts", "prefix":"prefixes",
                    "column":"column attribution", "total":"pooled SSE", "task":"block identity",
                    "not_nested":"sentinel counts or loss"}
        for bad, message in expected.items():
            report,ledger,cols,points,arrays = copy.deepcopy(self.block)
            if bad=="day":
                arrays["day_start_us"][8] += 1
            if bad=="count":
                arrays["valid_count"][0,i] += 1
                arrays["valid_count"][1,i] -= 1
            if bad=="prefix":
                ledger[i//2]["selected_rows"].reverse()
            if bad=="column":
                cols[i],cols[i+1] = cols[i+1],cols[i]
            if bad=="total":
                points[i]["model_sse"] += 1
            if bad=="task":
                report["scheduler_task_id"] = "t30984"
            if bad=="not_nested":
                arrays["model_sse"][12,i] = 1.
                points[i]["model_sse"] = float(arrays["model_sse"][:,i].sum())
            with self.subTest(bad=bad),self.assertRaisesRegex(ValueError,message):
                weekly.decompose(w,report,ledger,cols,points,arrays)
