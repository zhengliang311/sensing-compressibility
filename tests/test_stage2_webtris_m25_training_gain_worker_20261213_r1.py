"""Artificial budget-week summaries only. No worker invocation or training reads."""
import json
import unittest

from scripts.revision import stage2_webtris_m25_training_gain_worker_20261213_r1 as w
from scripts.revision import stage2_webtris_m25_training_support_20261213_r1 as support
from scripts.revision import stage2_webtris_raw_training_mean_20261111_r1 as raw


def synthetic(i):
    k = w.BUDGETS[i]
    retained = [True,True,k>=492,False]
    rows = [dict(week=j+1,rows=672,empty=0,gain_defined=672,gain_mean=2.472347847654,
                gain_max=7.980132698802342,named_available=[672*flag for flag in retained[:3]],
                fitted_log_range=[-2.345212874564132,8.876514539724919],
                signed_sums=[-12.12547897455213,42.5487785421479,-5.6742554782 if retained[2] else 0.,-16.823576312398],
                prior_observed=672*j,no_history=0 if j else 672,earlier_log_range=[0.,6.23] if j else [None,None],
                below=23 if j else None,above=3 if j else None) for j in range(6)]
    return dict(case=w.CASE,profile_task="t46062",fit_task="t30921",target="5622",fit_updated=False,
                term_order=["4212","508","3802","all_other_available"],validation_or_future_read=False,
                nonfinite_rows=0,excluded_rows=0,weeks=rows,budget=k,nonempty=w.gain.COST[i],patterns=w.gain.COST[i],
                global_pattern_start=sum(w.gain.COST[:i]),backward_max=1e-12,forward_max=1e-6),retained


class TrainingGainWorker(unittest.TestCase):
    def test_source_roles_and_unique_task(self):
        roles = w.source_inputs(support,raw)
        self.assertEqual(len(roles),23)
        self.assertEqual(roles["profile_complete"]["existing_observed_size"],8484)
        self.assertEqual(roles["fit_complete"]["existing_observed_size"],6502)
        self.assertTrue(roles["numerical_source"]["path"].endswith(w.gain.NUMERICAL))
        self.assertFalse(any("/validation_visible/" in ref["path"] or "prediction" in ref["path"]
                             or "future" in ref["path"] for ref in roles.values()))
        with self.assertRaisesRegex(ValueError,"new training"):
            w.expected("t46062","node003")

    def test_compact_six_weeks_by_sixteen_and_range_limits(self):
        out = dict(w.expected("t99440","node002"),costs=[],cells=[])
        for i in range(16):
            w.append_budget(out,*synthetic(i))
        w.check_counts(out)
        self.assertLess(len(json.dumps(out,allow_nan=False,separators=(",",":")).encode()),32000)
        self.assertEqual(out["cells"][0][6:8],[None,None])
        self.assertLess(out["cells"][-1][-2],0.)
        self.assertEqual(sum(r[2] for r in out["costs"]),1098)
        out["cells"][-1][7] = 650
        with self.assertRaisesRegex(ValueError,"range departure"):
            w.check_counts(out)

    def test_reject_wrong_prefix_coverage_and_reused_pattern_offset(self):
        out = dict(w.expected("t99440","node002"),costs=[],cells=[])
        summary,retained = synthetic(0)
        summary["weeks"][0]["named_available"][0] -= 1
        with self.assertRaisesRegex(ValueError,"coverage"):
            w.append_budget(out,summary,retained)
        out = dict(w.expected("t99440","node002"),costs=[],cells=[])
        for i in range(16):
            w.append_budget(out,*synthetic(i))
        out["costs"][1][1] = 0
        with self.assertRaisesRegex(ValueError,"ownership"):
            w.check_counts(out)
