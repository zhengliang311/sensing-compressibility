"""Artificial training metadata only; no calibration, files or scheduler."""
import json
import unittest

from scripts.revision import stage2_eea_controls_remaining_worker_20261213_r1 as w
from scripts.revision import stage2_eea_train_only_tikhonov_calibration_20261125_r1 as original


class Remaining(unittest.TestCase):
    def test_distinct_owners_and_old_snapshot(self):
        paths = w.source_inputs(original)
        self.assertEqual(len(paths),30)
        self.assertEqual(paths["pilot_complete"]["path"],str(w.pilot.OUTPUT/w.CASE/"complete.json"))
        self.assertEqual(len({w.expected(g,"t99001","node003")["output"] for g in w.GROUPS}),35)
        for bad in ("physical_degree_k0052","multilayer_informed_primary_k0052","uniform_random_00_k0003"):
            with self.assertRaisesRegex(ValueError,"non-pilot"):
                w.expected(bad,"t99001","node003")

    def test_two_decisions_and_no_alias(self):
        current = dict(task_id="t46070",node="node005",group="physical_degree_k0052",
                       original=w.plan.ORIGINAL,original_exit_code=0,selected_lambda=1e-4)
        main = dict(current,main="PASS_TRAINING_CALIBRATION_ONLY",training_profile=w.plan.PROFILE,
                    pooled_unretained_count_per_parameter=3225371)
        other = dict(current,independent="PASS_TRAINING_CALIBRATION_ONLY",
                     annual_unretained_targets=[791088,802219,817493,814571],
                     pooled_unretained_count_per_lambda=3225371,seven_lambda_factorization_coordinates=16163)
        prior = dict(case=w.CASE,task_id="t30981",node="node003",original_exit_code=0,ledger_rows=48,
                     newly_scored=36,original_primary_prediction_reused=12,direct_aliases=0)
        profile = dict(scheduler_task_id="t46058",shard="deterministic",node="node003",case=w.CASE,
                       placement_task="t30979",within_mask_limits=36,blocked=0,
                       eligible_seven_lambda_factorizations=812434,validation_or_future_read=False)
        request = w.binding(main,other,prior,profile)
        self.assertEqual(w.binding(**json.loads(json.dumps(request))),request)
        with self.assertRaisesRegex(ValueError,"ownership"):
            w.binding(main,other,dict(prior,direct_aliases=1),profile)
        with self.assertRaisesRegex(ValueError,"denominators"):
            w.binding(main,dict(other,pooled_unretained_count_per_lambda=0),prior,profile)

    def test_cost_and_annual_target_closure(self):
        costs = {pair:dict(order_name=pair[0],budget=pair[1],seven_lambda_factorization_coordinates=22750)
                 for pair in w.GROUPS.values()}
        costs["physical_degree",3]["seven_lambda_factorization_coordinates"] += 21
        costs[w.cal.FIRST] = w.plan.PROFILE
        previous = dict(schema=w.plan.PILOT,scheduler_task_id="t46070",node="node005",shard=w.pilot.SHARD,
                        training_profile=w.plan.PROFILE,selected_lambda=1e-4)
        remaining = w.plan.residual_plan(w.cal,costs,previous)
        self.assertNotIn(w.pilot.SHARD,remaining)
        group = "physical_only_QR_k0129"
        profile = dict(remaining[group],annual_counts=[100000]*4,maximum_year_patterns=3433)
        result = dict(w.expected(group,"t99001","node003"),training_profile=profile,
                      observed_training_cells=4949852,selected_rows=list(range(129)),fixed_sentinel_rows=list(range(131,146)),
                      selected_physical_ids=list(range(129)),selected_lambda=1e-4,
                      curve_rows=[[v,400000,0.,0.,*([100000,0.]*4),0.] for v in w.cal.LAMBDAS])
        with self.assertRaisesRegex(ValueError,"counts"):
            w.check_counts(result)
        profile["annual_counts"] = [140000]*4
        result["curve_rows"] = [[v,560000,0.,0.,*([140000,0.]*4),0.] for v in w.cal.LAMBDAS]
        w.check_counts(result)
        costs["physical_degree",3]["seven_lambda_factorization_coordinates"] -= 7
        with self.assertRaisesRegex(ValueError,"cost"):
            w.plan.residual_plan(w.cal,costs,previous)
