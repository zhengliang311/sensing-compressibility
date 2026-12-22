"""Artificial whole-year availability only; no truth, model or service read."""
from itertools import combinations, islice
from types import SimpleNamespace
import unittest

import numpy as np
import scipy.sparse as sp

from scripts.revision import stage2_eea_control_validation_panel_20261213_r1 as panel


def fixture():
    ids = np.array([f"DE{i:05d}" for i in range(146)])
    primary = np.r_[np.arange(130,-1,-1),np.arange(145,130,-1)]
    b = SimpleNamespace(case="eea_l0",physical_ids=ids,complete_ranking=primary,
                        sentinel_rows=np.arange(131,146),training_scale_transformed=np.ones(146),
                        training_center_transformed=np.zeros(146),inverse_transform="identity")
    mask = np.ones((8760,146),dtype=bool)
    mask[:1508,131] = False
    # 4095 different triples plus the full pattern at k44. One more
    # pattern appears at k52. Balance totals outside the degree prefixes.
    triples = np.array(list(islice(combinations(range(44),3),4095)))
    mask[np.arange(4095)[:,None],triples] = False
    mask[4095,[48,49,50]] = False
    mask[:5718,130] = False
    loaded = SimpleNamespace(binding=b,mask=mask,
                             timestamps=np.arange(1640995200000000,1672531200000000,3600000000,dtype=np.int64))
    orders = {arm:np.roll(np.arange(131),-i*13).tolist() for i,arm in enumerate(panel.ORDERS)}
    fits = [dict(order_name=arm,budget=k,task_id=f"synthetic-{i}-{k}",selected_lambda=(1e-4,0.1,10.)[i])
            for i,arm in enumerate(panel.ORDERS) for k in panel.BUDGETS]
    joined = dict(state="EEA_DETERMINISTIC_TRAINING_PARAMETERS_JOINED_ONLY",case=b.case,
                  physical_ids=ids.tolist(),fixed_sentinel_rows=b.sentinel_rows.tolist(),
                  candidate_rows={a:o[:] for a,o in orders.items()},parameters=fits,validation_or_future_read=False)
    orders["multilayer_informed_primary"] = primary[:131].tolist()
    return loaded,joined,orders,ids.copy(),sp.eye(146,format="csr")


class ControlPanel(unittest.TestCase):
    def test_shared_solver_axis_own_fits_counts_and_unavailable(self):
        args = fixture()
        loaded,_,orders,_,lap = args
        primary = loaded.binding.complete_ranking.copy()
        cells = panel.bind_panel(*args)
        self.assertEqual(len(cells),36)
        for i,arm in enumerate(panel.ORDERS):
            item = cells[arm,3]
            self.assertTrue(item.eligible)
            self.assertIs(item.loaded.binding.complete_ranking,item.context.complete_ranking)
            self.assertIs(item.context.laplacian,lap)
            self.assertEqual(item.context.complete_ranking.tolist(),orders[arm]+primary[131:].tolist())
            self.assertEqual(item.selected_rows.tolist(),orders[arm][:3])
            self.assertEqual(item.calibration_task,f"synthetic-{i}-3")
            self.assertEqual(item.lam,(1e-4,0.1,10.)[i])
        np.testing.assert_array_equal(loaded.binding.complete_ranking,primary)
        self.assertEqual(cells[panel.ORDERS[0],3].empty_availability_observation_count,1)
        last,bad = cells[panel.ORDERS[0],44],cells[panel.ORDERS[0],52]
        self.assertEqual((last.availability_pattern_count,last.eligible),(4096,True))
        self.assertEqual((bad.availability_pattern_count,bad.eligible),(4097,False))
        self.assertIsNone(bad.context)
        self.assertIsNone(bad.loaded)
        self.assertEqual(last.daily_valid_count.shape,(365,2))
        self.assertEqual(last.daily_valid_count[0].tolist(),[24*(146-3-2),24*14])

    def test_changed_clock_or_view_denominator(self):
        args = fixture()
        args[0].timestamps[5] += 1
        with self.assertRaisesRegex(ValueError,"UTC"):
            panel.bind_panel(*args)
        args[0].timestamps[5] -= 1
        args[0].mask[0,[130,132]] = [True,False]
        with self.assertRaisesRegex(ValueError,"denominators"):
            panel.bind_panel(*args)

    def test_mismatch_before_any_fit_can_be_used(self):
        loaded,joined,orders,ids,lap = fixture()
        with self.assertRaisesRegex(ValueError,"physical axis"):
            panel.bind_panel(loaded,joined,orders,ids[::-1],lap)
        joined["candidate_rows"]["physical_degree"].reverse()
        with self.assertRaisesRegex(ValueError,"candidate orders"):
            panel.bind_panel(loaded,joined,orders,ids,lap)
        joined["parameters"].pop()
        with self.assertRaisesRegex(ValueError,"distinct training"):
            panel.bind_panel(loaded,joined,orders,ids,lap)
