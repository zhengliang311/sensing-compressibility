"""Synthetic training summaries; no real observations, outputs or task launch."""
import copy
import json
import unittest

import numpy as np

from scripts.revision import stage2_webtris_m25_training_support_worker_20261213_r1 as w
from scripts.revision import stage2_webtris_raw_training_mean_20261111_r1 as raw


def sample():
    # Two rows per week, each repeated 336 times. One empty first prefix;
    # target absent in week 2's first row. Week 2 also has a new marginal high.
    x = np.zeros((12,743))
    x[0,:15] = np.nan
    x[2,561] = np.nan
    x[2,0] = 1
    s,t = w.support._census(x,np.isfinite(x),np.arange(743),np.array([11,12,456,561]),w.support.BUDGETS,2)
    for key in ("observed","missing","zero","no_prior","below_prior","above_prior","pattern_target_week_counts"):
        t[key] *= 336
    # Remaining missing cells are outside every prefix and all four probes.
    remainder = 14759-int(t["missing"].sum())
    gap = np.clip(remainder-np.arange(20)*500,0,500)
    t["missing"][0,600:620] += gap
    for key in ("observed","zero","no_prior"):
        t[key][0,600:620] -= gap
    for key in ("observed","missing","zero"):
        s[key] = int(t[key].sum())
    s["joint_mask_week_counts"] = (np.array(s["joint_mask_week_counts"])*336).tolist()
    s["rows_per_week"] = 672
    for r in s["cells"]:
        r[6] = r[5]
        for j in (2,3,4,9,10,11,12,13):
            if r[j] is not None:
                r[j] *= 336
    return w.summarize("t900001","node003",s,t)


class TrainingSummary(unittest.TestCase):
    def test_declarations_and_identity(self):
        refs = w.source_inputs()
        self.assertEqual(len(refs),12)
        self.assertEqual(refs.pop("raw_source")["path"],str(w.support.RAW_SOURCE))
        self.assertEqual(refs,w.support.source_inputs(raw))
        with self.assertRaisesRegex(ValueError,"new task"):
            w.expected("t30931","node003")

    def test_joint_target_and_prior_denominators(self):
        report = sample()
        self.assertEqual(report["nonempty_patterns_by_budget"],[1]+[2]*15)
        first,second = [dict(zip(w.COLUMNS,row)) for row in report["cells"][:2]]
        self.assertEqual((first["target_observed"],first["target_observed_with_input"]),(672,336))
        self.assertEqual((second["target_observed_with_input"],second["above_prior_cells"]),(336,336))
        self.assertEqual((first["cells_with_prior"],second["cells_with_prior"]),(0,15*672))
        self.assertNotIn("joint_values",report)
        self.assertLess(len(json.dumps(report,allow_nan=False).encode()),32768)

    def test_mismatch_detected(self):
        original = sample()
        for field,index,subindex in (("weekly",0,1),("probe_weekly",18,2),("cells",1,14),("cells",0,15)):
            report = copy.deepcopy(original)
            report[field][index][subindex] += 1
            with self.assertRaises(ValueError):
                w.check_counts(report)
        original["nonempty_patterns_by_budget"][0] += 1
        with self.assertRaisesRegex(ValueError,"nonempty"):
            w.check_counts(original)
