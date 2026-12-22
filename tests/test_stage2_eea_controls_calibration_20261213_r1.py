"""Artificial eight-row signals and summary counts. No observed EEA files or old jobs."""
from types import SimpleNamespace
import unittest

import numpy as np
import scipy.sparse as sp

from scripts.revision import stage2_eea_controls_calibration_20261213_r1 as w
from scripts.revision import stage2_eea_train_only_tikhonov_calibration_20261125_r1 as original
from scripts.revision import stage2_eea_cross_placement_patterns_20261213_r1 as patterns
from scripts.revision import stage2_train_only_graph_signal_validation as core


def profile():
    report = dict(schema=w.PROFILE,scheduler_task_id=w.TASK,case=w.CASE,shard="deterministic",node="node003",
                  placement_task="t30979",eligible_seven_lambda_factorizations=812434,within_mask_limits=36,
                  blocked=0,validation_or_future_read=False,by_order=[])
    years,costs = [],[]
    for arm,total in zip(w.CONTROL,w.ARM_COSTS):
        # Artificial profile matching only the known per-arm totals.
        small = [4,14,45,120,190,310,580,1110,1150,1800,1820]
        last,extra = divmod(total//7-4*sum(small),4)
        maxima = []
        for k,p in zip(w.GRID,small+[last]):
            by_year = [p+int(k==129 and j<extra) for j in range(4)]
            maxima.append(max(by_year))
            counts = []
            for j,(year,_,_) in enumerate(patterns.BLOCKS):
                n = patterns.YEAR_COUNTS[j]-8400*k
                counts.append(n)
                years.append(dict(order_name=arm,budget=k,year=year,selected_observed_count=8400*k,
                                  unretained_scored_count=n,availability_patterns=by_year[j],empty_input_rows=0))
            costs.append(dict(order_name=arm,budget=k,maximum_year_patterns=max(by_year),
                              pooled_unretained_scored_count=sum(counts),within_all_year_limits=True,
                              seven_lambda_factorization_coordinates=7*sum(by_year)))
        report["by_order"].append(dict(order=arm,maximum_patterns=maxima))
    return report,years,costs


def signal():
    context = SimpleNamespace(node_ids=np.array([str(i) for i in range(146)]),complete_ranking=np.arange(146),
        training_model_input_z=np.zeros((8,146)),training_observation_mask=np.ones((8,146),dtype=bool),
        training_scale_transformed=np.ones(146),lambda_grid=original.LAMBDAS,
        training_tuning_folds=tuple(core.TrainingTuningFold(year,np.array([2*j,2*j+1],dtype=np.int64))
                                    for j,(year,_,_) in enumerate(original.BLOCKS)))
    # Node 0 becomes unretained; it is adjacent to 52, whose other neighbour is 1.
    lap = np.zeros((146,146))
    lap[52,52],lap[0,0],lap[1,1] = 2,1,1
    lap[52,[0,1]] = lap[[0,1],52] = -1
    context.laplacian = sp.csr_matrix(lap)
    context.training_model_input_z[:,52] = 1.
    new_rank = np.r_[np.arange(1,131),0,np.arange(131,146)]
    costs = {w.FIRST:dict(order_name=w.FIRST[0],budget=52,annual_counts=[188]*4)}
    return SimpleNamespace(calibration=original,core=core),context,{w.FIRST[0]:new_rank},costs


class Controls(unittest.TestCase):
    def test_declared_training_only_and_profile(self):
        inputs = w.source_inputs(original)
        self.assertEqual(len(inputs),27)
        self.assertFalse(any("validation_" in k for k in inputs))
        self.assertTrue(inputs["years"]["path"].endswith("eea_l0/deterministic/years.json"))
        report,years,costs = profile()
        plan = w.bind_costs(patterns,report,years,costs)
        self.assertEqual(len(plan),36)
        self.assertEqual(plan[w.FIRST]["seven_lambda_factorization_coordinates"],580*4*7)
        self.assertEqual(sum(r["seven_lambda_factorization_coordinates"] for r in plan.values()),812434)
        years[0]["empty_input_rows"] = 1
        with self.assertRaisesRegex(ValueError,"factorization"):
            w.bind_costs(patterns,report,years,costs)

    def test_non_primary_prefix_selects_own_parameter_and_preserves_context(self):
        args = signal()
        result = w.calibrate(*args,*w.FIRST)
        self.assertEqual(result["selected_rows"],list(range(1,53)))
        self.assertEqual(result["selected_physical_ids"][-1],"52")
        self.assertEqual(result["selected_lambda"],100.)
        np.testing.assert_array_equal(args[1].complete_ranking,np.arange(146))
        result["curve_rows"][3][6] -= 1
        with self.assertRaisesRegex(ValueError,"annual"):
            w.check_curve(result,[188]*4)

    def test_exact_tie_and_excluded_orders(self):
        args = signal()
        args[1].training_model_input_z.fill(0.)
        result = w.calibrate(*args,*w.FIRST)
        self.assertEqual(result["selected_lambda"],1.e-4)
        with self.assertRaisesRegex(ValueError,"smaller"):
            w.check_curve(dict(result,selected_lambda=1.),[188]*4)
        for arm in (patterns.PRIMARY,"uniform_random_00"):
            with self.assertRaisesRegex(ValueError,"deterministic"):
                w.calibrate(*args,arm,52)
        args[2][w.FIRST[0]][[0,131]] = args[2][w.FIRST[0]][[131,0]]
        with self.assertRaisesRegex(ValueError,"sentinel"):
            w.calibrate(*args,*w.FIRST)
