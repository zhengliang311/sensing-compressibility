"""Synthetic handoff and in-memory saved pairs. Never read a real forecast, summary or score."""
import json
from pathlib import PurePosixPath
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests.test_verify_sensing_v3_sensitivity_pair_20261213_r1 import fixture
import sensing_v3_sensitivity_check_20261213_r1 as w


def encode(value):
    return (json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()


def example(family):
    forecast, scores, plan, x = fixture(family)
    training = dict(cases=[dict(v,fit_task="mock"+k) for k,v in x.items()])
    packet = dict(panel=w.PANEL,cases={k:dict(case_id=k,task_id=w.TRAINING[k],fit_task="mock"+k,
        features=v,unavailable=[],same_fit_variance=True,scientific_acceptance=True,
        main_record="synthetic/main",independent_record="synthetic/independent") for k,v in x.items()})
    ready = dict(state="V3_OPERATIONAL_SOURCE_INSTALLED_ONLY",first_copy_bytes_compared=True)
    files = {w.fold.PLAN:encode(plan), w.fold.TRAIN:encode(training), "SOURCE_READY.json":encode(ready),
             w.PANEL+".training.json":encode(packet)}
    inputs = dict(family=family,packet=packet,plan=plan)
    pred,node = w.ORIGINALS[family]
    for phase,task,target,artifact in (("predict",pred,node,forecast),("evaluate","t99901","node002",scores)):
        spec = w.fold.specification(plan,w.PANEL,family,phase,pred if phase=="evaluate" else None)
        body = files[phase+"."+w.ARTIFACT[phase]] = encode(artifact)
        summary = dict(schema=w.fold.NAME,state=w.fold.STATE[phase],spec=spec,scheduler_task_id=task,node=target,
            uid=1004,gid=1008,runtime=w.fold.RUNTIME,training=packet,artifact_bytes=len(body),
            elapsed_seconds=.75,max_rss_kib=35172,future_read=False,scientific_acceptance=False)
        original = f"logs/{w.fold.NAME}_originals/{w.PANEL}/{family}/{phase}/complete.json"
        small = files[phase+".complete.json"] = encode(summary)
        copied = dict(state="FIRST_ORIGINAL_SMALL_COPIED_PENDING_ACCEPTANCE",original=original,original_bytes=len(small),
            task_id=task,node=target,original_exit_code=0,original_exit_token_matches=True,
            first_copy_bytes_compared=True,scientific_acceptance=False)
        if phase=="predict":
            decision = dict(family=family,panel=w.PANEL,task_id=task,node=target,original=original,original_exit_code=0,
                artifact_bytes=len(body),max_rss_kib=35172,elapsed_seconds=.75,future_read=False)
            path = f"logs/sensing_v3_operational_folds_20261213_r1.with_synthetic.{family}.prediction_independent.json"
            inputs.update(prediction_copy=copied,prediction_summary=summary,
                          main=dict(decision,main=w.DECISION,independent_record=path),
                          independent=dict(decision,independent=w.DECISION))
        else:
            copied["prediction_task"] = pred
            receipt = dict(family=family,node=target,task_id=task,state=w.SUBMITTED,spec=spec,output=spec["output"],
                           result_sync=False,scientific_acceptance=False,no_auto_requeue=True)
            inputs.update(evaluation_copy=copied,evaluation_summary=summary,evaluation_receipt=receipt)
    return inputs,files


def checked(request,files):
    paths = {r["path"]:files[k] for k,r in w.required_inputs(request).items() if k!="runtime"}
    class MemoryPath(PurePosixPath):
        def stat(self):
            return SimpleNamespace(st_size=len(paths[str(self)]))
        def read_bytes(self):
            return paths[str(self)]
    with patch.object(w,"Path",MemoryPath):
        return w.check_saved(request)


class SensitivityCheck(unittest.TestCase):
    def test_all_families_use_separate_sensitivity_sources(self):
        self.assertIs(w.compact,w.prior.compact)
        self.assertEqual(set(w.modules(production=True)),set(w.source_bindings_expected()))
        self.assertNotEqual(w.OUTPUT,w.prior.OUTPUT)
        for family,full in (("EPA",44),("EEA",24),("WebTRIS",32),("TAMU",22),("SimBench",32)):
            with self.subTest(family=family):
                args,files = example(family)
                request = w.original_request(**args)
                inputs = w.required_inputs(request)
                self.assertEqual(set(inputs),set(files)|{"runtime"})
                self.assertIn("/with_synthetic/"+family+"/predict/",inputs["predict.forecast.json"]["path"])
                self.assertIn("/with_synthetic/"+family+"/evaluate/",inputs["evaluate.scores.json"]["path"])
                result = checked(request,files)
                expected = w.specification(request)["expected_complete"]
                self.assertTrue(all(expected[k]==v for k,v in result.items() if k!="table"))
                self.assertEqual(result["full_coordinates"],full)
                self.assertEqual(result["common_coordinates"],32 if family=="EPA" else 16)
                self.assertEqual(len(result["table"]["rows"]),64 if family=="EPA" else 32)
                self.assertEqual({row[1] for row in result["table"]["rows"]},set(w.verifier.VIEWS))
                report = dict(expected,**result,scheduler_task_id="t99902",node="node004",uid=1004,gid=1008,
                              runtime=w.fold.RUNTIME,elapsed_seconds=.1,max_rss_kib=54321)
                self.assertLessEqual(len(encode(report)),32768)
                self.assertNotIn(b'"actual_rmse"',encode(report))
                self.assertFalse(report["scientific_acceptance"])

    def test_no_forecast_decision_substitutes_or_unmatched_receipts(self):
        for label in ("hold","identity","receipt","prior","copy","panel","training","resources"):
            args,_ = example("TAMU")
            if label=="hold": args["independent"]["independent"] = "HOLD"
            if label=="identity": args["main"]["node"] = "node006"
            if label=="receipt": args["evaluation_receipt"]["task_id"] = "t99902"
            if label=="prior": args["evaluation_copy"]["prediction_task"] = w.ORIGINALS["EPA"][0]
            if label=="copy": args["prediction_copy"]["original_exit_token_matches"] = False
            if label=="panel": args["evaluation_summary"]["spec"]["panel"] = "operational"
            if label=="training": args["packet"]["cases"]["epa_88101_L2"]["task_id"] = "t99904"
            if label=="resources": args["evaluation_summary"]["max_rss_kib"] = 4096*1024+1
            with self.subTest(label=label),self.assertRaises(ValueError):
                w.original_request(**args)

    def test_stored_prior_size_and_content(self):
        args,files = example("SimBench")
        request = w.original_request(**args)
        report = files["evaluate.complete.json"]
        scores = files["evaluate.scores.json"]
        altered = scores.replace(b'"E":1.0',b'"E":2.0',1)
        self.assertNotEqual(scores,altered)
        for key,bad,reason in (("evaluate.complete.json",report.replace(b"t99901",b"t99903"),"stored summary"),
                               ("evaluate.scores.json",scores[:-1],"stored size"),
                               ("evaluate.scores.json",altered,"E")):
            with self.subTest(reason=reason),self.assertRaisesRegex(ValueError,reason):
                checked(request,dict(files,**{key:bad}))
