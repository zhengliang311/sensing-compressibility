"""Synthetic station-hours. Compare all starts against literal day substitution."""
from unittest import TestCase
import numpy as np
from scripts.revision.stage2_epa_communication_windows_20261213_r1 import windows, DURATIONS


class Communication(TestCase):
    def setUp(self):
        self.n = np.tile([5, 2], (365, 1))
        self.n[1] = [10, 3]
        self.n[2] = [5, 0]
        self.cell = {k:self.n.astype(float)*v for k,v in (("m0", 4),("c0", 1),("mf", 1),("cf", 3))}
        self.cell["cf"][-1] += [14, 3]

    def test_full_calendar_direct_substitution(self):
        for d in (*DURATIONS, 365):
            r = windows(self.cell, self.n, d)
            self.assertEqual(len(r["start_day"]), 366-d)
            for prefix in ("m","c"):
                direct = []
                for i in r["start_day"]:
                    x = self.cell[prefix+"0"].copy()
                    x[i:i+d] = self.cell[prefix+"f"][i:i+d]
                    direct.append(x.sum(axis=0) / self.n.sum(axis=0))
                np.testing.assert_allclose(r["annual_mse"][prefix+"f"],direct)
            w, y, n = r["window_mse"], r["annual_mse"], r["valid_count"]
            np.testing.assert_allclose(y["RF"], np.nan_to_num(w["RF"]) * n / self.n.sum(axis=0))
            if d == 365:
                np.testing.assert_allclose(w["PF"],y["PF"])

    def test_reversal_and_zero_coverage_are_different(self):
        r = windows(self.cell, self.n, 1)
        w, y = r["window_mse"], r["annual_mse"]
        self.assertEqual(w["PF"][1,0], 2)
        self.assertLess(y["PF"][1,0], 0)
        self.assertEqual(w["RF"][1,0], 5)
        self.assertAlmostEqual(y["RF"][1,0], 50/1830)
        self.assertTrue(np.isnan(w["RF"][2,1]))
        self.assertEqual(y["RF"][2,1], 0)
        self.cell["mf"][2,1] = 1
        with self.assertRaises(ValueError):
            windows(self.cell, self.n, 1)

    def test_structural_identity(self):
        cell = dict(self.cell,c0=self.cell["m0"],cf=self.cell["mf"])
        r = windows(cell, self.n, 7)
        for p in ("window_mse","annual_mse"):
            for field in ("P0","PF","RF"):
                np.testing.assert_array_equal(r[p][field], 0)

    def test_unchanged_window_cannot_create_a_sign(self):
        m, c = self.n * 0.1243, self.n * 2.911
        mf, cf = 2*m, 3*c
        mf[1], cf[1] = m[1], c[1]
        y = windows(dict(m0=m,c0=c,mf=mf,cf=cf), self.n, 1)["annual_mse"]
        for i, v in ((1,0),(1,1),(2,1)):
            self.assertEqual(y["RF"][i,v], 0.)
            self.assertEqual(y["PF"][i,v], y["P0"][i,v])
