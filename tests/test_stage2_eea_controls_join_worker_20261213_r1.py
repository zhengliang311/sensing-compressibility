"""Synthetic EEA join adapter only. No data, fit, installed files or scheduler."""
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from scripts.revision import stage2_eea_controls_join_worker_20261213_r1 as w
from scripts.revision import stage2_eea_train_only_tikhonov_calibration_20261125_r1 as original
from tests.test_stage2_eea_controls_parameter_join_20261213_r1 import fixture


def request():
    plan = w.remaining.plan
    current = dict(task_id="t46070",node="node005",group=w.pilot.SHARD,original=plan.ORIGINAL,
                   original_exit_code=0,selected_lambda=1e-4)
    main = dict(current,main="PASS_TRAINING_CALIBRATION_ONLY",training_profile=plan.PROFILE,
                pooled_unretained_count_per_parameter=3225371)
    other = dict(current,independent="PASS_TRAINING_CALIBRATION_ONLY",
                 annual_unretained_targets=plan.PROFILE["annual_counts"],
                 pooled_unretained_count_per_lambda=3225371,seven_lambda_factorization_coordinates=16163)
    placement = dict(case=w.CASE,task_id="t30981",node="node003",original_exit_code=0,ledger_rows=48,
                     newly_scored=36,original_primary_prediction_reused=12,direct_aliases=0)
    profile = dict(scheduler_task_id="t46058",shard="deterministic",node="node003",case=w.CASE,
                   placement_task="t30979",within_mask_limits=36,blocked=0,
                   eligible_seven_lambda_factorizations=812434,validation_or_future_read=False)
    training = w.remaining.binding(main,other,placement,profile)
    _,ctx,rankings,costs,reports,owners = fixture()
    ctx.training_observation_mask = np.array(w.pilot.YEAR_COUNTS)
    packet = w.binding(training,{k:[t,n,3697] for k,(t,n) in owners.items()})
    by_path = {str(Path(r["output"])/"complete.json"):r for r in reports.values()}
    modules = SimpleNamespace(calibration=original,binder=SimpleNamespace(read_json=lambda path,n:by_path[path]),
                              patterns=SimpleNamespace(BLOCKS=[(str(i),i,i+1) for i in range(4)]))
    return packet,modules,(ctx,rankings,costs)


class EEAJoinWorker(unittest.TestCase):
    def test_existing_inputs_and_real_report_layout(self):
        sources = w.source_inputs(original)
        self.assertEqual(len({s["path"] for s in sources.values()}),67)
        self.assertEqual([sources[k]["existing_observed_size"] for k in
                          ("pilot_complete","remaining_worker","remaining_plan")],[3697,5955,4083])
        packet,modules,inputs = request()
        with patch.object(Path,"stat",return_value=SimpleNamespace(st_size=3697)), \
                patch.object(w.cal,"read_inputs",return_value=inputs) as reader:
            report = w.compute("t90000","node002",json.loads(json.dumps(packet)),modules)
        reader.assert_called_once_with(modules,packet["training"]["profile"])
        self.assertEqual(report["parameters"][6]["task_id"],"t46070")
        self.assertEqual(len(report["parameters"]),36)
        self.assertLess(len(json.dumps(report,separators=(",",":")).encode()),32768)
        self.assertEqual(sum(r["seven_lambda_factorization_coordinates"] for r in report["parameters"]),812434)
        self.assertFalse(report["validation_or_future_read"])
        owners = packet["owners"]
        owners[w.KEYS[0]][1] = "node001"
        with self.assertRaisesRegex(ValueError,"accepted owners"):
            w.check_counts(report,owners)
        report["parameters"][12]["annual_sse"][1] += 1.
        with self.assertRaisesRegex(ValueError,"losses"):
            w.check_counts(report)

    def test_misbound_physical_axis_or_file_size(self):
        packet,modules,inputs = request()
        inputs[0].node_ids[145] = inputs[0].node_ids[144]
        with patch.object(Path,"stat",return_value=SimpleNamespace(st_size=3697)), \
                patch.object(w.cal,"read_inputs",return_value=inputs):
            with self.assertRaisesRegex(ValueError,"physical axis"):
                w.compute("t90000","node002",packet,modules)
            packet["owners"][w.KEYS[0]][2] += 1
            with self.assertRaisesRegex(ValueError,"summary size"):
                w.compute("t90000","node002",packet,modules)

    def test_no_dropped_group_or_unaccepted_pilot(self):
        packet,_,_ = request()
        packet["training"]["independent"]["independent"] = "PENDING"
        with self.assertRaisesRegex(ValueError,"training acceptance"):
            w.binding(**packet)
        packet,_,_ = request()
        packet["owners"].pop(w.KEYS[3])
        with self.assertRaisesRegex(ValueError,"36 distinct"):
            w.binding(**packet)
