"""Synthetic interfaces only: no installed worker, EEA files or numerical fit."""
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from scripts.revision import stage2_eea_controls_calibration_worker_20261213_r1 as worker


def request():
    profile = dict(schema=worker.calibration.PROFILE,state="EEA_CONTROL_MASK_PROFILE_ONLY",
        scheduler_task_id="t46058",node="node003",case="eea_l0",shard="deterministic",
        placement_task="t30979",orders=list(worker.calibration.CONTROL),
        budgets=list(worker.calibration.GRID),annual_counts=worker.YEAR_COUNTS,
        validation_or_future_read=False,
        by_order=[dict(order="physical_degree",maximum_patterns=[1]*6+[758]+[1000]*5)])
    fixed = dict(task_id="t46058",node="node003",group="deterministic",original=worker.ORIGINAL)
    return worker.binding(profile,dict(fixed,main=worker.PASS),dict(fixed,independent=worker.PASS))


def synthetic_result():
    counts = [n-400000 for n in worker.YEAR_COUNTS]
    curve = []
    for j,lam in enumerate(worker.calibration.LAMBDAS):
        losses = [float(1+(j-2)**2)]*4
        curve.append([lam,sum(counts),sum(losses),sum(losses)/sum(counts),
                      *[v for pair in zip(counts,losses) for v in pair],0.])
    return dict(selected_lambda=0.01,curve_rows=curve,order_name="physical_degree",budget=52,
        training_profile=dict(order_name="physical_degree",budget=52,maximum_year_patterns=758,
            annual_counts=counts,seven_lambda_factorization_coordinates=15001),
        selected_rows=list(range(52)),fixed_sentinel_rows=list(range(131,146)),
        selected_physical_ids=[f"DE{i:05d}" for i in range(52)])


class EEADegreePilot(unittest.TestCase):
    def test_only_two_matching_decisions_and_fixed_profile(self):
        for role,key,value in (("main","main","PASS"),("independent","original","random"),
                               ("profile","validation_or_future_read",True),("profile","shard","random00_10")):
            req = request()
            req[role][key] = value
            with self.assertRaises(ValueError):
                worker.binding(**req)
        with self.assertRaisesRegex(ValueError,"new calibration"):
            worker.expected("t46058","node003")

    def test_only_one_control_with_annual_counts(self):
        req = json.loads(json.dumps(request()))
        modules = SimpleNamespace(patterns=SimpleNamespace(BLOCKS=[(str(i),i,i+1) for i in range(4)]))
        context = SimpleNamespace(training_observation_mask=np.array(worker.YEAR_COUNTS))
        inputs = context,{"physical_degree":"fixture"},{"fixture":"annual"}
        with patch.object(worker.calibration,"read_inputs",return_value=inputs) as reader, \
                patch.object(worker.calibration,"calibrate",return_value=synthetic_result()) as fit:
            report = worker.compute("t888888","node006",req,modules)
        reader.assert_called_once_with(modules,req["profile"])
        fit.assert_called_once_with(modules,*inputs,"physical_degree",52)
        self.assertEqual(report["output"],str(worker.OUTPUT/"eea_l0"))
        self.assertEqual(report["shard"],"physical_degree_k0052")
        self.assertFalse(report["validation_or_future_read"])
        self.assertLess(len(json.dumps(report,allow_nan=False).encode()),32768)
        report["selected_rows"][0] = 131
        with self.assertRaisesRegex(ValueError,"sentinel"):
            worker.check_counts(report)

    def test_reject_changed_training_axis_before_fit_and_misbound_summary(self):
        modules = SimpleNamespace(patterns=SimpleNamespace(BLOCKS=[(str(i),i,i+1) for i in range(4)]))
        context = SimpleNamespace(training_observation_mask=np.array(worker.YEAR_COUNTS[::-1]))
        with patch.object(worker.calibration,"read_inputs",return_value=(context,{},{})), \
                patch.object(worker.calibration,"calibrate") as fit:
            with self.assertRaisesRegex(ValueError,"marginals"):
                worker.compute("t888888","node006",request(),modules)
            fit.assert_not_called()
        report = dict(worker.expected("t888888","node006"),**synthetic_result(),
                      observed_training_cells=sum(worker.YEAR_COUNTS))
        report["training_profile"]["budget"] = 44
        with self.assertRaisesRegex(ValueError,"profile"):
            worker.check_counts(report)


if __name__=="__main__":
    unittest.main()
