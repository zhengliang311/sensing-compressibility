"""Training geometry only; toy axes and synthetic expansion records."""
from unittest import TestCase
import numpy as np
from scripts.revision import stage2_epa_geographic_exposure_20261213_r1 as geo
from tests.test_stage2_epa_degree_outage_reuse_20261213_r1 import panel, d


def inputs(case):
    mapping, orders, plan = panel(case)
    ids = np.asarray(plan["physical_ids"])
    xy = np.zeros((len(ids),2),dtype=float)
    xy[:,1] = np.linspace(-90,-80,len(ids))
    return dict(case=case,node_ids=ids,coordinates=xy,orders=orders,plan=plan,mapping=mapping,degree=d)


class CommonShocks(TestCase):
    def test_even_lower_median_and_closed_boundary(self):
        # At 20%, rank 2 includes each center. Second-neighbour distances are
        # 0,0,1,1,3,3,5,5 degrees, so the fourth (not the fifth) defines the radius.
        xy = np.zeros((8,2))
        xy[:,1] = [0,0,10,11,20,23,40,45]
        panels = list(geo.discs(xy))
        self.assertEqual([r[0] for r in panels],[5,10,20,30])
        self.assertEqual(panels[0][1],0)
        self.assertTrue(panels[0][2][0,1])
        _,radius,cap = panels[2]
        self.assertAlmostEqual(np.degrees(radius),1)
        self.assertTrue(cap[2,3] and cap[3,2])
        self.assertFalse(cap[4,5])
        # At 30%, ceil(8*0.30)=3, counting the center itself.
        self.assertAlmostEqual(np.degrees(panels[3][1]),10)

    def test_every_center_all_rates_and_common_full_set(self):
        values = inputs("L1__full_training")
        prior = {}
        groups = 0
        for r in geo.exposure(**values):
            groups += 1
            self.assertEqual(r["weight_denominator"],76)
            for arm,stats in r["arms"].items():
                self.assertEqual([v["center_id"] for v in stats["by_center"]],values["node_ids"].tolist())
                pair = (r["budget"],arm)
                counts = stats["failed_count"]
                if pair in prior:
                    self.assertTrue(np.all(counts >= prior[pair]))
                prior[pair] = counts
                self.assertEqual(counts.tolist(),[len(h["failed_ids"]) for h in stats["by_center"]])
                if r["full_set"]:
                    self.assertIs(stats,r["arms"][d.PRIMARY])
            if groups == 1:
                hits = r["arms"][d.PRIMARY]["by_center"]
                self.assertEqual(hits[-1]["source"],"normal")
                self.assertEqual(hits[0]["source"],"no_observation")
        self.assertEqual(groups,44)

    def test_tied_centers_keep_nominal_mass_and_exact_direct_reuse(self):
        v = inputs("L2__full_training")
        # Co-locate all but site 0. The lower-median radius is zero.
        v["coordinates"][1:,1] = 0.
        r = next(geo.exposure(**v))
        self.assertNotIn(d.QR,r["arms"])
        self.assertEqual(r["weight_denominator"],312)
        points = r["arms"][d.PRIMARY]["by_center"]
        self.assertEqual(points[0]["source"],"primary")
        self.assertEqual(points[0]["failed_ids"],[v["node_ids"][0]])
        self.assertEqual(points[1]["owner"],points[-1]["owner"])
        self.assertNotEqual(points[1]["center_id"],points[-1]["center_id"])
        self.assertEqual(r["arms"][d.DEGREE]["by_center"][0]["source"],"normal")
        self.assertEqual(r["arms"][d.DEGREE]["by_center"][1]["source"],"no_observation")
        v["node_ids"] = v["node_ids"][::-1]
        with self.assertRaisesRegex(ValueError,"station axis"):
            next(geo.exposure(**v))
