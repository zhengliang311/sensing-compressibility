"""Synthetic distances and bus IDs; no server or original network input."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
from stage2_tamu_electrical_order_20261213_r1 import electrical_order


class ElectricalOrder(unittest.TestCase):
    def setUp(self):
        self.ids = 10000+3*np.arange(1125,dtype=np.int64)
        self.fixed = np.r_[506,np.arange(1013,1125,dtype=np.int64)].astype(np.int64)
        self.candidates = np.setdiff1d(np.arange(1125,dtype=np.int64),self.fixed)[::-1]

    def test_candidate_medoid_and_full_paths_through_excluded_bus(self):
        x = np.arange(1125,dtype=np.float64)
        matrix = np.abs(x[:,None]-x)
        # The two middle candidates 505 and 507 tie. Row 506 is not eligible,
        # but its path length still matters when selecting the fourth point.
        rows,ids = electrical_order(matrix,self.ids,self.candidates,self.fixed)
        self.assertEqual(rows[:4].tolist(),[505,1012,0,758])
        np.testing.assert_array_equal(np.sort(rows),self.candidates[::-1])
        np.testing.assert_array_equal(ids,self.ids[rows])

    def test_exact_ties_ignore_input_ranking(self):
        matrix = np.ones((1125,1125))
        np.fill_diagonal(matrix,0)
        rows,_ = electrical_order(matrix,self.ids,self.candidates,self.fixed)
        np.testing.assert_array_equal(rows,self.candidates[::-1])

    def test_no_replacement_for_disconnected_sentinels_or_changed_axes(self):
        matrix = np.ones((1125,1125))
        np.fill_diagonal(matrix,0)
        bad = self.candidates.copy()
        bad[0] = self.fixed[0]
        for ids,rows in ((self.ids,bad),(self.ids[::-1],self.candidates)):
            with self.assertRaisesRegex(ValueError,"partition"):
                electrical_order(matrix,ids,rows,self.fixed)
        matrix[506,0] = matrix[0,506] = np.inf
        for missing in (None,matrix):
            with self.assertRaisesRegex(ValueError,"reachable"):
                electrical_order(missing,self.ids,self.candidates,self.fixed)
