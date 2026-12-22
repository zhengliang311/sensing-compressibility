"""Small synthetic daily contrasts; no 9,999-replicate run."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import stage2_epa_placement_fault_family_20261213_r1 as family
import stage2_eea_matched_placement_inference_20261120_r1 as paired


def make():
    # Different daily denominators and reversed effects on the second view.
    cell=dict(case="synthetic",arm="physical_degree",budget=3,family="random",
              percent=5,failed_count=1,structural=False,alias_of=None,
              m0=np.array([[2.,3.],[6.,1.]]),c0=np.array([[6.,2.],[14.,1.]]),
              mf=np.array([[3.,6.],[15.,1.]]),cf=np.array([[7.,3.],[16.,2.]]))
    n={"synthetic":np.array([[1,3],[3,1]])}
    w=np.array([[2.,0.],[1.,1.],[0.,2.]])
    return cell,n,w


class JointFamily(unittest.TestCase):
    def test_two_scale_assembly_to_joint_columns(self):
        from tests.test_stage2_epa_placement_fault_four_cells_20261213_r1 import panel, f
        cells, counts = [], {}
        for case in family.TOTALS:
            args = panel(case)
            counts[case] = args[-1]
            cells.extend(f.assemble(*args))
        # Artificial first, last and pooled days, not production draws.
        w = np.zeros((3,365))
        w[0,0] = w[1,-1] = 365
        w[2] = 1
        critical, rows = family._family(cells,counts,w,paired.simultaneous,3)
        self.assertTrue(np.isfinite(critical))
        self.assertEqual(len(rows),1760)
        self.assertEqual(sum(r["structural"] for r in rows),160)
        self.assertEqual(sum(r["alias_of"] is not None for r in rows),176)
        # Here only degradation differs: identical fault SSE, normal control costs 3x.
        self.assertEqual(sum(not r["structural"] and r["alias_of"] is None
                             and r["lower"] is not None for r in rows),712)
        for r in rows:
            j = family.VIEWS.index(r["view"])
            self.assertEqual(r["count"],family.TOTALS[r["case"]][j])
            if r["structural"] or r["endpoint"]=="position_gain":
                self.assertEqual((r["point"],r["lower"]),(0.,None))
            else:
                self.assertAlmostEqual(r["point"],-2*sum(range(1+j,731,2))/r["count"])
                self.assertLess(r["lower"],r["point"])

    def test_position_better_but_degrades_more_and_shared_critical(self):
        cell,n,w=make()
        critical,rows=family._family([cell],n,w,paired.simultaneous,3)
        self.assertEqual([r["point"] for r in rows],[1.25,-1.75,-.5,-.25])
        self.assertEqual(rows[0]["normal_position_gain"],3.)
        self.assertAlmostEqual(rows[0]["rmse_increment"]["primary"],np.sqrt(18/4)-np.sqrt(8/4))
        # Day contrasts per observation: P, R at each view; middle row is pooled.
        draws=np.array([[4.,0.,-1.,-2/3],[1.25,-1.75,-.5,-.25],[1/3,-7/3,1.,1.]])
        scale=draws.std(axis=0,ddof=1)
        correct=np.max(np.abs(draws-draws[1])/scale)
        self.assertAlmostEqual(critical,correct)
        np.testing.assert_allclose([r["lower"] for r in rows],draws[1]-correct*scale)
        np.testing.assert_allclose([r["upper"] for r in rows],draws[1]+correct*scale)

    def test_keep_rounded_aliases_and_separate_full_sets(self):
        cell,n,w=make()
        alias=dict(cell,percent=10,alias_of=5)
        full=dict(cell,budget=63,failed_count=4,structural=True,c0=cell["m0"],cf=cell["mf"])
        _,rows=family._family([cell,alias,full],n,w,paired.simultaneous,3)
        self.assertEqual([x["alias_of"] for x in rows[4:8]],[0,1,2,3])
        self.assertEqual([x["lower"] for x in rows[4:8]],[x["lower"] for x in rows[:4]])
        self.assertTrue(all(x["point"]==0 and x["lower"] is None and
                            x["undefined_reason"]=="structural_zero" for x in rows[8:]))
        with self.assertRaisesRegex(ValueError,"structural alias"):
            family._family([dict(full,cf=cell["cf"])],n,w,paired.simultaneous,3)

    def test_missing_denominator_is_not_zero_variation(self):
        cell,n,w=make()
        n["synthetic"][0,0]=0
        for key in ("m0","c0","mf","cf"):
            cell[key][0,0]=0
        cell["cf"][:,1]=cell["mf"][:,1]
        _,rows=family._family([cell],n,w,paired.simultaneous,3)
        self.assertEqual([r["undefined_reason"] for r in rows],
                         ["no_resampled_denominator"]*2+["zero_bootstrap_sd",None])
        self.assertIsNone(rows[2]["upper"])
        self.assertIsNotNone(rows[3]["upper"])

    def test_incomplete_scales_cannot_start(self):
        with self.assertRaisesRegex(ValueError,"two original scales"):
            family.infer({},None,None,None)
