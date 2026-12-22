"""Only artificial expansion metadata and artificial 365-day SSE."""
import unittest

import numpy as np

from scripts.revision import stage2_epa_placement_fault_four_cells_20261213_r1 as f
from scripts.revision.stage2_epa_placement_fault_expansion_20261213_r1 import build_expansion
from tests.test_stage2_epa_placement_fault_expansion_20261213_r1 import synthetic


def panel(case):
    mapping = build_expansion(**synthetic(case))
    totals = np.array(f.TOTALS[case])
    counts = totals//365+(np.arange(365)[:,None]<totals%365)
    # Separate days and views to detect pooling and axis transposition.
    unit = 1.+np.arange(730).reshape(365,2)
    base = f.GRID[case][-1]
    normal = {key:unit if f.PRIMARY in key or key.endswith(f"/k{base}") else 3*unit
              for key in mapping["normal"]}
    faults = {key:unit for key in mapping["owners"]}
    return mapping,normal,faults,counts


class FourCells(unittest.TestCase):
    def test_nominal_multiplicity_and_full_grid(self):
        rows = []
        for case in f.GRID:
            args = panel(case)
            mapping,normal,faults,_ = args
            if case=="L1__full_training":
                # The same owners occur 50 and 49 times; leverage uses a third pair.
                for r in mapping["ledger"]:
                    if (r["arm"],r["original_budget"],r["nominal_percent"])!=("physical_degree",23,5):
                        continue
                    weights = {"random00":(1,4),"random01":(3,8),"leverage":(7,11)}.get(r["priority"])
                    if weights:
                        for key,value in zip(("primary_fault_owner","control_fault_owner"),weights):
                            faults[r[key]] = faults[r[key]]*value
                mapping["ledger"].reverse()
            rows.extend(f.assemble(*args))
        self.assertEqual(len(rows),440)
        self.assertEqual(sum(not r["structural"] for r in rows)*4,1600)
        self.assertEqual(sum(r["structural"] for r in rows)*4,160)
        for r in rows:
            if r["structural"]:
                np.testing.assert_array_equal(r["m0"],r["c0"])
                np.testing.assert_array_equal(r["mf"],r["cf"])
        rand,directed = [r for r in rows if r["arm"]=="physical_degree" and r["budget"]==23 and r["percent"]==5]
        self.assertEqual((rand["family"],directed["family"]),("random","leverage"))
        self.assertEqual(rand["failed_count"],2)
        np.testing.assert_array_equal(rand["mf"],rand["m0"]*(50+49*3)/99)
        np.testing.assert_array_equal(rand["cf"],rand["m0"]*(50*4+49*8)/99)
        np.testing.assert_array_equal(rand["c0"],3*rand["m0"])
        np.testing.assert_array_equal(directed["mf"],7*rand["m0"])
        np.testing.assert_array_equal(directed["cf"],11*rand["m0"])
        self.assertEqual([r["alias_of"] for r in rows[:8]],[None,5,5,5]*2)

    def test_alias_requires_the_same_priority_owners_not_just_equal_sse(self):
        args = panel("L1__full_training")
        a,b = [r for r in args[0]["ledger"] if r["arm"]=="physical_degree" and r["original_budget"]==2
               and r["nominal_percent"]==10 and r["priority"] in ("random00","random01")]
        a["control_fault_owner"] = b["control_fault_owner"]
        with self.assertRaisesRegex(ValueError,"same failure count"):
            f.assemble(*args)

    def test_full_set_source_and_value_and_valid_counts(self):
        args = panel("L2__full_training")
        mapping,normal,faults,counts = args
        key = "L2__full_training/spatial_coverage/k272"
        original = mapping["normal"][key]
        mapping["normal"][key] = dict(original,task="different")
        with self.assertRaisesRegex(ValueError,"full-set normal"):
            f.assemble(*args)
        mapping["normal"][key] = original
        normal[key] = normal[key]+1.
        with self.assertRaisesRegex(ValueError,"full-set normal"):
            f.assemble(*args)
        counts[0,0] -= 1
        with self.assertRaisesRegex(ValueError,"denominators"):
            f.assemble(*args)

    def test_missing_or_reweighted_draw_and_invalid_daily_loss(self):
        args = panel("L1__full_training")
        rows = args[0]["ledger"]
        rows[0]["weight_denominator"] = 1
        with self.assertRaisesRegex(ValueError,"weight"):
            f.assemble(*args)
        rows[0]["weight_denominator"] = 99
        rows.pop()
        with self.assertRaisesRegex(ValueError,"incomplete"):
            f.assemble(*args)
        args[2][rows[0]["control_fault_owner"]] = np.full((365,2),np.nan)
        with self.assertRaisesRegex(ValueError,"daily model SSE"):
            f.assemble(*args)
