"""Synthetic retained tables only; never invokes the training worker."""
import json
import unittest

import numpy as np

from scripts.revision import stage2_webtris_m25_same_time_20261213_r1 as m


def fixture():
    original = dict(scheduler_task_id="t46075",node="node002",case="webtris_l0",target="5622",
                    fit_task="t30921",profile_task="t46062",calendar=["2024-01-01","2024-02-12"],
                    weeks=6,rows_per_week=672,budgets=list(m.BUDGETS),term_order=list(m.TERMS),
                    all_probes_observed_each_row=True,validation_or_future_read=False,fit_updated=False,
                    nonfinite_rows=0,empty_rows=0,excluded_rows=0,costs=[],cells=[],
                    reference=[[1,0,672,None,None]]+[[w+1,672*w,0,0.,4.] for w in range(1,6)])
    tables = {}
    row = np.arange(4032)
    # Severity is greatest at a different time than the highest fitted response.
    log0 = np.where(row%672==20,8.,2.)
    for i,k in enumerate(m.BUDGETS):
        n = m.COST[i]
        label = np.minimum(row,n-1).astype(np.int64)
        diagnostics = np.broadcast_to([1.e-16,1.e-9],(n,2))
        gain = label*.25+10.
        present = [k>=369,k>=62,k>=492]
        named = np.broadcast_to(present,(4032,3))
        terms = np.zeros((4032,4))
        terms[:,3] = log0-2.
        if k in (492,520):
            terms[np.isin(row%672,[2,7]),:] = [3.,-1.,2.,-1.]
            terms[row%672==20,0] = -2.
        elif k!=372:
            terms[:,3] += np.sin((row+1)*k/672)
        z = 2.+terms.sum(axis=1)
        tables[k] = dict(local_pattern=label,pattern_backward_forward=diagnostics,gain_l1=gain,
                         named_available=named.copy(),signed_terms=terms,fitted_log=z)
        original["costs"].append([k,sum(m.COST[:i]),n,1.e-16,1.e-9,*present])
        for w in range(6):
            b = slice(672*w,672*(w+1))
            g,v = gain[b],z[b]
            out = [int((v<0.).sum()),int((v>4.).sum())] if w else [None,None]
            original["cells"].append([k,w+1,g.mean(),g.max(),v.min(),v.max(),*out,*terms[b].sum(axis=0)])
    return original,tables


class SameTime(unittest.TestCase):
    def test_signed_same_time_ties_and_compact_output(self):
        summary,detail = m.compare(*fixture())
        self.assertLessEqual(len(json.dumps(summary,separators=(",",":"),allow_nan=False).encode()),32768)
        self.assertEqual(len(summary["cells"]),112)
        rows = {(r[0],r[1]):r[2:] for r in summary["cells"]}
        self.assertEqual(rows[372,0],[0,4032,0,0.,0,4032,0.,0,4032])
        self.assertEqual(rows[492,0],[12,4014,6,-2.,20,6,3.,2,12])
        self.assertEqual(rows[520,2],[2,669,1,-2.,692,1,3.,674,2])
        self.assertIn([492,0,1,2,3.,-1.,2.,-1.],summary["focus_changes"])
        ties = detail["ties"]
        ids = ties[(ties[:,:3]==[520,0,1]).all(axis=1),3]
        np.testing.assert_array_equal(ids,(np.arange(6)[:,None]*672+[2,7]).ravel())
        np.testing.assert_array_equal(detail["focus_term_differences"][1,ids],np.tile([3.,-1.,2.,-1.],(12,1)))
        self.assertEqual(detail["closure_residual"].shape,(16,4032))
        self.assertGreater(summary["maximum_absolute_residual"],0.)

    def test_wrong_same_row_terms_despite_unchanged_weekly_sum(self):
        original,tables = fixture()
        terms = tables[492]["signed_terms"]
        terms[[2,3]] = terms[[3,2]]
        with self.assertRaisesRegex(ValueError,"k=492 row=2: signed closure"):
            m.compare(original,tables)

    def test_prefix_pattern_and_probe_ownership(self):
        original,tables = fixture()
        a = tables[520]
        for key in ("local_pattern","gain_l1"):
            a[key][[0,200]] = a[key][[200,0]]
        with self.assertRaisesRegex(ValueError,"pattern ownership"):
            m.compare(original,tables)
        tables[372]["named_available"][0,2] = True
        with self.assertRaisesRegex(ValueError,"retained terms"):
            m.compare(original,tables)

    def test_no_history_not_zero_and_missing_detail(self):
        original,tables = fixture()
        original["cells"][0][6] = 0
        with self.assertRaisesRegex(ValueError,"weekly summary"):
            m.compare(original,tables)
        original["cells"][0][6] = None
        tables[15]["signed_terms"][5,3] = np.nan
        with self.assertRaisesRegex(ValueError,"axes or values"):
            m.compare(original,tables)
