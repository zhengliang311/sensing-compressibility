"""Synthetic saved pairs. No producers, scheduler, stored responses or file writes."""
import json
from pathlib import PurePosixPath
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests.test_sensing_v3_fold_visibility_20261213_r1 import setup, PLAN, TRAINING
from tests.test_verify_sensing_v3_operational_pair_20261213_r1 import fixture
import sensing_v3_operational_check_20261213_r1 as w


def body(value):
    return (json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()


def inputs(family):
    packet, ready, _ = setup(family)
    forecast, scores, _, _ = fixture(family)
    for row in packet["cases"].values():
        row["features"]["s_tr"] = 2.
    for view in forecast["views"].values():
        for k,x in view["cases"].items():
            x.update(packet["cases"][k]["features"])
            for grid in ("common","full"):
                x[grid]["fractions"] = [b/x["N"] for b in x[grid]["budgets"]]
                x[grid]["below_K"] = [b<x["K"] for b in x[grid]["budgets"]]
    tasks = {r["case_id"]:[s["scheduler_task_id"] for s in r["files"]] for r in PLAN["cases"]}
    for obj,key in ((forecast,"training_tasks"),(scores,"held_tasks")):
        obj[key] = {k:tasks[k] for k in obj[key]}
    files = {w.fold.PLAN:body(PLAN),w.fold.TRAIN:body(TRAINING),"SOURCE_READY.json":body(ready),
             "operational.training.json":body(packet)}
    pred, pn = w.ORIGINALS[family]
    args = [family]
    for phase,artifact,task,node in (("predict",forecast,pred,pn),("evaluate",scores,"t99901","node006")):
        spec = w.fold.specification(PLAN,"operational",family,phase,pred if phase=="evaluate" else None)
        stored = files[phase+"."+w.ARTIFACT[phase]] = body(artifact)
        summary = dict(schema=w.FOLD, state=w.fold.STATE[phase], spec=spec, training=packet,
                       runtime=w.fold.RUNTIME, uid=1004,gid=1008,future_read=False,scientific_acceptance=False,
                       scheduler_task_id=task,node=node,artifact_bytes=len(stored),elapsed_seconds=.13,max_rss_kib=43008)
        small = files[phase+".complete.json"] = body(summary)
        copied = dict(state="FIRST_ORIGINAL_SMALL_COPIED_PENDING_ACCEPTANCE",node=node,task_id=task,
            original=f"logs/{w.FOLD}_originals/operational/{family}/{phase}/complete.json",original_bytes=len(small),
            original_exit_code=0, original_exit_token_matches=True,first_copy_bytes_compared=True,scientific_acceptance=False)
        if phase=="evaluate":
            copied["prediction_task"] = pred
        args.extend((copied,summary))
    return [*args,packet,PLAN],files


def checked(req,files):
    paths = {r["path"]:files[k] for k,r in w.required_inputs(req).items() if k!="runtime"}
    class MemoryPath(PurePosixPath):
        def stat(self):
            return SimpleNamespace(st_size=len(paths[str(self)]))
        def read_bytes(self):
            return paths[str(self)]
    with patch.object(w,"Path",MemoryPath):
        return w.check_saved(req)


class SavedOperational(unittest.TestCase):
    def test_two_eligible_families(self):
        self.assertEqual(set(w.modules(production=True)),set(w.source_bindings_expected()))
        for family,n in (("EPA",64),("WebTRIS",32)):
            args,files = inputs(family)
            req = w.original_request(*args)
            result = checked(req,files)
            expected = w.specification(req)["expected_complete"]
            self.assertTrue(all(expected[k]==v for k,v in result.items() if k!="table"))
            table = result["table"]
            self.assertEqual(len(table["rows"]),n)
            rows = [dict(zip(table["columns"],row)) for row in table["rows"]]
            self.assertEqual({x["view"] for x in rows},set(w.verifier.VIEWS))
            for r in rows:
                self.assertEqual(r["paired_minus_S"],None if r["model"]=="S" else r["E"])
                self.assertEqual(r["worst_budgets"],table["cases"][r["case"]][r["grid"]] if r["model"]=="size" else [])
            report = dict(expected,**result,scheduler_task_id="t99902",node="node002",uid=1004,gid=1008,
                          runtime=w.fold.RUNTIME,elapsed_seconds=.1032,max_rss_kib=123456)
            self.assertLessEqual(len(body(report)),32768)
            self.assertNotIn(b'"actual_rmse"',body(report))
            self.assertFalse(report["scientific_acceptance"])

    def test_reject_unauthorized_or_unbound_pair(self):
        args,_ = inputs("EPA")
        req = w.original_request(*args)
        for bad in (dict(req,family="EEA"),dict(req,family="WebTRIS"),
                    dict(req,evaluate=dict(req["evaluate"],original_exit_token_matches=False)),
                    dict(req,predict=dict(req["predict"],original_exit_code=1))):
            with self.assertRaises(ValueError):
                w.specification(bad)
        args[3]["prediction_task"] = "t46050"
        with self.assertRaisesRegex(ValueError,"forecast ID"):
            w.original_request(*args)

    def test_reject_storage_and_scientific_mismatches(self):
        args,files = inputs("WebTRIS")
        req = w.original_request(*args)
        source = files["evaluate.scores.json"]
        altered = source.replace(b'"E":1.0',b'"E":2.0',1)
        self.assertNotEqual(altered,source)
        for key,bad,why in (("evaluate.scores.json",source[:-1],"stored size"),
                            ("evaluate.scores.json",altered,"E"),
                            ("evaluate.complete.json",files["evaluate.complete.json"].replace(b"t99901",b"t99903"),
                             "stored summary")):
            with self.assertRaisesRegex(ValueError,why):
                checked(req,dict(files,**{key:bad}))
