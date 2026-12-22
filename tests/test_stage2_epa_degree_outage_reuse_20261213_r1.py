"""Bound synthetic metadata only: no archived plans, losses or daily files."""
import unittest

from scripts.revision import stage2_epa_degree_outage_reuse_20261213_r1 as d
from scripts.revision.stage2_epa_placement_fault_expansion_20261213_r1 import build_expansion
from tests.test_stage2_epa_placement_fault_expansion_20261213_r1 import synthetic


def panel(case="L1__full_training"):
    data = synthetic(case)
    return build_expansion(**data),data["orders"],data["plan"]


class HighDegree(unittest.TestCase):
    def test_nominal_grid_and_physical_exposure(self):
        for case, totals in zip(d.GRID, ((480,72,48),(320,16,32))):
            old, orders, plan = panel(case)
            result = d.build_reuse(old,orders,plan)
            self.assertEqual(tuple(result[k] for k in ("nominal_contrasts","rounding_alias_contrasts",
                                                      "structural_full_set_contrasts")),totals)
            self.assertEqual(result["normal"],old["normal"])
            self.assertEqual(result["unavailable"],old["unavailable"])
            self.assertEqual(len(old["ledger"]),100*len(result["ledger"]))
            for r in result["ledger"]:
                k, n = r["original_budget"],r["failed_count"]
                self.assertEqual((r["weight_numerator"],r["weight_denominator"]),(1,1))
                self.assertEqual(n,(k*r["nominal_percent"]+99)//100)
                self.assertEqual(r["realized_fraction"],n/k)
                for side, arm in (("primary",d.PRIMARY),("control",r["arm"])):
                    owner = result["owners"][r[side+"_fault_owner"]]
                    rows = orders[arm][:k]
                    expected = sorted(rows,key=orders[d.DEGREE].index)[:n]
                    self.assertEqual(owner["failed_physical_ids"],[plan["physical_ids"][i] for i in expected])
                    if arm==d.DEGREE:
                        self.assertEqual(owner["failed_rows"],rows[:n])
                    if r["full_set_alias"]:
                        self.assertEqual(r["primary_fault_owner"],r["control_fault_owner"])
                    else:
                        self.assertEqual(owner["survivors"],[i for i in rows if i not in expected])

    def test_direct_columns_pending_expansion_and_rounding(self):
        old, orders, plan = panel()
        result = d.build_reuse(old,orders,plan)
        refs = result["owners"]
        new = [key for group in result["new_by_budget"].values() for key in group]
        self.assertCountEqual(new,[key for key,r in refs.items() if r["source"]=="new"])
        self.assertCountEqual(result["expansion_required"],[key for key,r in refs.items() if r["source"]=="expansion"])
        self.assertEqual(set(result["owner_counts"]),{"primary","placement_pilot","expansion","new"})
        for key, row in refs.items():
            if key in new:
                self.assertNotIn(key,old["owners"])
            elif key in result["expansion_required"]:
                self.assertEqual(old["owners"][key]["source"],"new")
                self.assertNotIn("daily_columns",row)
            else:
                self.assertEqual(row["daily_columns"],old["owners"][key]["daily_columns"])
        small = [r for r in result["ledger"] if r["original_budget"]==2 and r["arm"]==d.DEGREE]
        self.assertEqual([r["alias_of"] for r in small],[None,5,5,5])
        self.assertEqual(len({(r["primary_fault_owner"],r["control_fault_owner"]) for r in small}),1)
        # The same survivor [3] under the QR panel has a different original
        # selection and must not replace the direct spatial owner.
        key = next(r["control_fault_owner"] for r in result["ledger"]
                   if r["original_budget"]==2 and r["arm"]=="spatial_coverage")
        self.assertEqual(refs[key]["survivors"],[3])
        self.assertEqual(refs[key]["selected_rows"],[2,3])
        self.assertTrue(any(r.get("survivors")==[3] and r["selected_rows"]==[3,4]
                            for r in old["owners"].values()))

    def test_missing_direct_source_is_not_new_work(self):
        old, orders, plan = panel()
        del old["owners"][old["ledger"][0]["primary_fault_owner"]]
        with self.assertRaisesRegex(ValueError,"incomplete original"):
            d.build_reuse(old,orders,plan)

    def test_reject_inconsistent_source_order_or_full_normal(self):
        old, orders, plan = panel()
        owner = next(r for r in old["owners"].values() if r["source"]=="placement_pilot")
        owner["survivors"].reverse()
        with self.assertRaisesRegex(ValueError,"solve order"):
            d.build_reuse(old,orders,plan)
        owner["survivors"].reverse()
        old["normal"]["L1__full_training/physical_degree/k63"] = old["normal"]["L1__full_training/physical_degree/k53"]
        with self.assertRaisesRegex(ValueError,"full-set"):
            d.build_reuse(old,orders,plan)
