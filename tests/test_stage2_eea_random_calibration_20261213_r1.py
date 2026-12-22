"""Synthetic profile and eight-row inputs only; no file, node or job reads."""
import json
from types import SimpleNamespace
import unittest

import numpy as np
import scipy.sparse as sp

from scripts.revision import stage2_eea_controls_calibration_20261213_r1 as adapter
from scripts.revision import stage2_eea_cross_placement_patterns_20261213_r1 as patterns
from scripts.revision import stage2_eea_random_calibration_20261213_r1 as w
from scripts.revision import stage2_eea_train_only_tikhonov_calibration_20261125_r1 as original
from scripts.revision import stage2_train_only_graph_signal_validation as core


def profile():
    result = dict(schema=w.PROFILE,state="EEA_CONTROL_MASK_PROFILE_ONLY",case="eea_l0",
        shard="random00_10",scheduler_task_id="t46060",node="node003",placement_task="t30979",
        orders=list(w.ORDERS),budgets=list(w.GRID),training_rows=35064,
        annual_counts=list(patterns.YEAR_COUNTS),pattern_limit=4096,placement_budgets=132,
        training_year_cells=528,within_mask_limits=132,blocked=0,eligible_seven_lambda_factorizations=3154291,
        primary_profiled=False,calibration_performed=False,validation_or_future_read=False,by_order=[])
    # Synthetic annual pattern counts sharing the published pilot and shard totals.
    years,costs = [],[]
    for i,name in enumerate(w.ORDERS):
        n = 41169 if i==0 else 40944+int(i<=4)
        result["by_order"].append(dict(order=name,maximum_patterns=w.PILOT_PEAKS,
                                        eligible_cost=7*n,blocked_budgets=[]))
        other = [65*p//100 for p in w.PILOT_PEAKS[:-1]]
        last,remainder = divmod(n-sum(w.PILOT_PEAKS)-3*sum(other),3)
        for k,peak,small in zip(w.GRID,w.PILOT_PEAKS,other+[last],strict=True):
            pooled = bill = empty = 0
            for h,((label,a,b),total) in enumerate(zip(patterns.BLOCKS,patterns.YEAR_COUNTS)):
                nonempty = peak if not h else small+int(k==129 and h<=remainder)
                zero = int(k==3 and h==1)
                kept = total*k//146
                years.append(dict(order_name=name,budget=k,year=label,rows=b-a,
                    availability_patterns=nonempty+zero,empty_input_rows=zero,
                    largest_pattern_rows=b-a-nonempty-zero+1,selected_observed_count=kept,
                    unretained_scored_count=total-kept,pattern_limit=4096,within_pattern_limit=True,
                    nonempty_factorizations_per_lambda=nonempty))
                pooled += total-kept
                bill += 7*nonempty
                empty += zero
            costs.append(dict(order_name=name,budget=k,within_all_year_limits=True,blocked_years=[],
                maximum_year_patterns=peak,total_empty_input_rows=empty,
                pooled_unretained_scored_count=pooled,seven_lambda_factorization_coordinates=bill))
    return result,years,costs


def signal():
    # Fixed sentinels in a deliberately unsorted tail. Only row 0 and a
    # sentinel carry signal; the pilot never retains either in its 12 prefixes.
    tail = np.arange(145,130,-1,dtype=np.int64)
    base = np.r_[np.arange(131),tail]
    rank = np.r_[np.arange(1,131),0,tail]
    x = np.zeros((8,146))
    x[:,0],x[:,145] = 2.,1.
    mask = np.ones_like(x,dtype=bool)
    mask[0,145] = False
    x[0,145] = 0.
    context = SimpleNamespace(node_ids=np.array([str(i) for i in range(146)]),complete_ranking=base,
        training_model_input_z=x,training_observation_mask=mask,training_scale_transformed=np.ones(146),
        laplacian=sp.eye(146,format="csr"),lambda_grid=original.LAMBDAS,
        training_tuning_folds=tuple(core.TrainingTuningFold(y,np.arange(2*i,2*i+2,dtype=np.int64))
                                    for i,(y,_,_) in enumerate(original.BLOCKS)))
    charges = {k:dict(annual_counts=[2*(146-k)-1]+[2*(146-k)]*3) for k in w.GRID}
    return adapter,SimpleNamespace(calibration=original,core=core),context,rank,charges


class RandomCalibration(unittest.TestCase):
    def test_new_profile_sizes_and_nonempty_owner_counts(self):
        inputs = w.source_inputs(adapter,original)
        self.assertEqual(len(inputs),28)
        report,years,costs = profile()
        for key,table in (("years",years),("costs",costs)):
            self.assertTrue(inputs[key]["path"].endswith("/eea_l0/random00_10/"+key+".json"))
            self.assertLess(len(json.dumps(table,separators=(",",":"))),inputs[key]["max_bytes"])
        self.assertEqual(inputs["profile_complete"]["existing_observed_size"],2712)
        charges = w.bind_costs(patterns,report,years,costs)
        self.assertEqual(list(charges),list(w.GRID))
        self.assertEqual(sum(r["seven_lambda_factorization_coordinates"] for r in charges.values()),288183)
        self.assertEqual(charges[3]["annual_nonempty_patterns"],[7,4,4,4])
        years[1]["empty_input_rows"] = 0
        with self.assertRaisesRegex(ValueError,"annual profile"):
            w.bind_costs(patterns,report,years,costs)

    def test_partial_and_nonpilot_corruption_fail_before_calibration(self):
        report,years,costs = profile()
        with self.assertRaisesRegex(ValueError,"profile"):
            w.bind_costs(patterns,report,years[:48],costs[:12])
        costs[-1]["seven_lambda_factorization_coordinates"] += 7
        with self.assertRaisesRegex(ValueError,"cost differs"):
            w.bind_costs(patterns,report,years,costs)
        years[-1]["order_name"] = w.PILOT
        with self.assertRaisesRegex(ValueError,"annual profile"):
            w.bind_costs(patterns,report,years,costs)

    def test_real_calibration_on_tiny_signal_all_twelve_budgets(self):
        args = signal()
        rows = w._calibrate(*args)
        self.assertEqual([r["budget"] for r in rows],list(w.GRID))
        for row in rows:
            k = row["budget"]
            self.assertEqual(row["selected_rows"],list(range(1,k+1)))
            self.assertEqual(row["coordinate_key"],f"eea_l0/uniform_random_00/k{k}")
            self.assertEqual(row["selected_lambda"],1e-4)  # exact tie
            self.assertEqual([r[0] for r in row["curve_rows"]],list(original.LAMBDAS))
            for r in row["curve_rows"]:
                self.assertEqual(r[5:12:2],[9.,10.,10.,10.])
                self.assertEqual(r[3],39./(8*(146-k)-1))
        self.assertEqual(args[2].complete_ranking[0],0)

    def test_wrong_tail_or_denominator_stops(self):
        args = signal()
        args[3][131:] = np.sort(args[3][131:])
        with self.assertRaisesRegex(ValueError,"sentinel"):
            w._calibrate(*args)
        args = signal()
        args[4][129]["annual_counts"][-1] += 1
        with self.assertRaisesRegex(ValueError,"counts differ"):
            w._calibrate(*args)


if __name__=="__main__":
    unittest.main()
