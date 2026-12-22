"""No original assets; inspect declarations and use synthetic metadata only."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import stage2_simbench_l0_time_stability_worker_20261213_r1 as w
import stage2_simbench_l0_retained_service_20261114_r1 as service


def metadata():
    common = dict(split={},preprocessing=service.PREPROCESSING,artifacts={})
    train = dict(common,schema=service.BOUNDARY_NAME+"_training_graph_input",manifest_sha256=service.TRAINING_ID)
    valid = dict(common,schema=service.BOUNDARY_NAME+"_validation_visible",scale_id="simbench_power_L0",
                 manifest_sha256=service.VALIDATION_ID,training_graph_input_manifest_sha256=service.TRAINING_ID,
                 future_evaluation_permitted=False,future_observation_identity_included=False,validation_selection_permitted=True)
    boundary = dict(schema=service.BOUNDARY_NAME+"_complete",training_graph_input_manifest_sha256=service.TRAINING_ID,
                    complete_manifest_published_last=True)
    data = {role:dict(schema=name,scheduler_task_id=task,node=node,case=w.CASE)
            for role,(name,task,node,_) in w.ORIGINALS.items()}
    for role in ("primary","degree"):
        data[role].update(method="sample_lmmse",fit_task="t30930",partition_task="t30949",unit="voltage_pu",
                          expected_budgets=service.BUDGETS,validation_rows=3514,sampling_seconds=900,
                          validation_first_timestamp_us=service.SPEC["first_timestamp_us"],
                          validation_last_timestamp_us=service.SPEC["last_timestamp_us"],
                          time_basis=service.SPEC["time_basis"],future_read=False)
    data["degree"].update(aliases=[],new_predictions=16,primary_task="t30954",placement_task="t46059")
    data["points"].update(primary_task="t30954",placement_task="t46059",degree_task="t46071")
    data["placement"].update(partition_task="t30949")
    return train,valid,boundary,data


class TimeWorker(unittest.TestCase):
    def test_only_saved_validation_and_score_pairs(self):
        src = w.source_inputs(service)
        self.assertEqual(len(src),76)
        self.assertEqual(src["truth"]["path"],str(service.VALIDATION/"validation_voltage_pu.npy"))
        self.assertEqual(src["placement"]["path"].split("/")[-1],"placement_orders.json")
        self.assertEqual(src["points"]["existing_observed_size"],9625)
        self.assertFalse(set(src)&{"model","fit_complete","covariance","center","scale"})
        for k in service.BUDGETS:
            for arm in ("primary","degree"):
                for member,file in (("prediction","prediction_original.npy"),("score","score.json")):
                    expected=w.ROOT/"data"/w.ORIGINALS[arm][0]/w.CASE/f"k{k:04d}"/file
                    self.assertEqual(src[f"{arm}_{k}_{member}"]["path"],str(expected))

    def test_future_or_wrong_curve_rejected(self):
        train,valid,boundary,data = metadata()
        w.bind_sources(service,train,valid,boundary,data)
        with self.assertRaisesRegex(ValueError,"validation window"):
            w.bind_sources(service,train,dict(valid,future_evaluation_permitted=True),boundary,data)
        data["degree"]["unit"]="MW"
        with self.assertRaisesRegex(ValueError,"voltage curve"):
            w.bind_sources(service,train,valid,boundary,data)

    def test_nonpositive_truth_stops_before_prediction_files(self):
        train,valid,boundary,data = metadata()
        data.update(training_manifest=train,validation_manifest=valid,boundary_complete=boundary)
        fake = SimpleNamespace(**vars(service))
        fake._path = lambda files,k: SimpleNamespace(stat=lambda:SimpleNamespace(st_size=files[k]["existing_observed_size"]))
        fake._json = lambda files,k:data[k]
        fake._array = lambda files,k,a:np.array([0.])
        with self.assertRaisesRegex(ValueError,"must be positive"):
            w.run(fake)

    def test_small_signed_segment_summary_and_incomplete_omission(self):
        rows = [dict(budget=k,view=v,weeks=[-1e-15,0.,2e-14,0.,1e-12],remainder=-1e-12,omit=[1e-12]*6)
                for k in service.BUDGETS for v in ("all_network","fixed_sentinel")]
        report = dict(w.expected("t90001","node001"),metric=w.analysis.METRIC,segment_rows=[672]*5+[154],contrasts=rows)
        self.assertLess(len(json.dumps(report,allow_nan=False).encode()),32768)
        w.check_counts(report)
        rows[-1]["omit"].pop()
        with self.assertRaisesRegex(ValueError,"leave-one-out"):
            w.check_counts(report)
