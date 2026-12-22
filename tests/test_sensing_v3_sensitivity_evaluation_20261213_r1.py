"""Only in-memory forecast/score handoffs; the six-case panel is not the primary screen."""
import base64
from contextlib import ExitStack
import json
from pathlib import Path
import shlex
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests.test_sensing_v3_operational_evaluation_20261213_r1 import c, e, queue_row, simulate, PLAN
from tests.test_sensing_v3_fold_worker_20261213_r1 import setup_fold


PANEL = c.SENSITIVITY


class SensitivityEvaluation(unittest.TestCase):
    def setUp(self):
        self.packet = setup_fold(PANEL,"EPA")[0]
        for case,task in {**c.delivery.TASKS,**c.POWER_TASKS}.items():
            self.packet["cases"][case]["task_id"] = task
        members = [dict(name=name,bytes=1234) for name in c.delivery.NAMES]
        self.records = {"configs/"+c.worker.PLAN: PLAN,
            c.path(c.ADDED,"prepared"): c.packet_bytes(self.packet)[1],
            c.path(c.SOURCE,"prepared"): dict(state="V3_OPERATIONAL_SOURCE_INSTALLED_ONLY",
                members=members,first_copy_bytes_compared=True,scientific_execution=False)}
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(c,"read",side_effect=self.records.__getitem__))
        self.stack.enter_context(patch.object(c.delivery,"pack",return_value=(b"",members)))

    def prediction(self,family):
        key = c.scope(PANEL,family)
        item = c.descriptor(family,"node002",PANEL)
        path = e.ORIGINALS.parent/PANEL/family/"predict"/"complete.json"
        rel = path.relative_to(c.LOCAL).as_posix()
        self.records[path] = dict(spec=item["spec"],training=self.packet,schema=c.worker.NAME,
            state=c.worker.STATE["predict"],scheduler_task_id="t80000",node="node002",uid=1004,gid=1008,
            runtime=c.worker.RUNTIME,elapsed_seconds=2,max_rss_kib=1220,artifact_bytes=4210,
            future_read=False,scientific_acceptance=False)
        self.records[c.path(key,"receipt")] = dict(item,task_id="t80000",state=c.original.SUBMITTED,
            result_sync=False,scientific_acceptance=False)
        for label in ("first_copy","collect.disposition"):
            self.records[c.path(key,label)] = dict(original=rel,node="node002",task_id="t80000",
                original_exit_code=0,original_exit_token_matches=True,first_copy_bytes_compared=True,
                original_bytes=3200,state="FIRST_ORIGINAL_SMALL_COPIED_PENDING_ACCEPTANCE")
        fields = dict(panel=PANEL,family=family,task_id="t80000",node="node002",original=rel,
                      original_exit_code=0,artifact_bytes=4210,elapsed_seconds=2,max_rss_kib=1220,future_read=False)
        review = c.path(key,"prediction_independent")
        self.records[review] = dict(fields,independent=e.PASS)
        self.records[c.path(key,"prediction_main")] = dict(fields,main=e.PASS,
            independent_record=review.relative_to(c.LOCAL).as_posix())
        return key

    def test_only_held_originals_and_corresponding_forecast(self):
        for f in (*c.FAMILIES,"TAMU","SimBench"):
            self.prediction(f)
            item,q = e.work_order(f,"node001",self.packet)
            held = {t for k,s in c.worker.route.SOURCES.items()
                    if c.worker.route.predict.GRID[k].family==f for t in s.tasks}
            self.assertEqual(set(q["inputs"]),held|{"forecast","prediction_summary"})
            self.assertTrue(q["inputs"]["forecast"]["path"].endswith(f"/{PANEL}/{f}/predict/forecast.json"))
            self.assertEqual(q["inputs"]["forecast"]["exact_bytes"],4210)
            self.assertEqual(shlex.split(item["cmd"])[-8:],
                ["--panel",PANEL,"--family",f,"--phase","evaluate","--prediction-task","t80000"])
            self.assertTrue(item["signature"].endswith(f"/{PANEL}/{f}/evaluate"))
            self.assertTrue(item["output"].endswith(f"/{PANEL}/{f}/evaluate"))
            self.assertEqual(c.arguments(item)[-2:],["--ram-resource-family",item["signature"]])
            c.visibility.check(q,simulate(q))

    def test_mixed_panel_family_or_unaccepted_forecast(self):
        with patch.object(c.visibility,"request") as admit:
            for label,field,wrong in (("prediction_main","panel","operational"),
                    ("prediction_independent","family","EPA"),("prediction_independent","independent","pending"),
                    ("receipt","task_id","t46046"),("first_copy","original_exit_code",1)):
                key = self.prediction("SimBench")
                self.records[c.path(key,label)][field] = wrong
                with self.assertRaises(ValueError):
                    e.work_order("SimBench","node001",self.packet)
            self.records[c.path(c.ADDED,"prepared")]["bytes"] += 1
            with self.assertRaisesRegex(ValueError,"packet receipt"):
                e.work_order("SimBench","node001",self.packet)
            admit.assert_not_called()

    def test_separate_review_required(self):
        self.records[e.REVIEW+"_independent_review.json"] = dict(independent="PASS",controller=e.CONTROLLER)
        self.records[e.REVIEW+"_tests.json"] = dict(main="PASS",python_exit=0,
            test_module="tests.test_sensing_v3_operational_evaluation_20261213_r1")
        with patch.object(c,"reviewed_packet",return_value=self.packet) as reviewed:
            extra = dict(independent="PASS",controller=e.CONTROLLER,panel="operational")
            self.records[e.SENSITIVITY_REVIEW+"_independent_review.json"] = extra
            self.records[e.SENSITIVITY_REVIEW+"_tests.json"] = dict(main="PASS",python_exit=0,
                test_module=__name__,controller=e.CONTROLLER,panel=PANEL)
            with self.assertRaisesRegex(RuntimeError,"separate"):
                e.reviewed_packet(PANEL)
            reviewed.assert_not_called()
            extra["panel"] = PANEL
            self.assertEqual(e.reviewed_packet(PANEL),self.packet)
            reviewed.assert_called_once_with(PANEL)

    def test_scoped_round_trip_and_launch_hold(self):
        family = "TAMU"
        key = self.prediction(family)+".evaluate"
        item,q = e.work_order(family,"node001",self.packet)
        row = queue_row(item,ram_resource_family=item["signature"])
        def save(scope,label,row):
            self.assertEqual(scope,key)
            path = c.path(scope,label)
            self.assertNotIn(path,self.records)
            self.records[path] = row
        for p in (patch.object(c,"save",side_effect=save),patch.object(c.protocol,"keys"),
                  patch.object(c.original.prior,"no_existing"),patch.object(Path,"exists",return_value=False),
                  patch.object(c.records,"exact_queue_records",return_value={row["id"]:row}),
                  patch.object(c.access.transport,"python_command",return_value="mock")):
            self.stack.enter_context(p)
        session = self.stack.enter_context(patch.object(c.access,"KeyObservationSession"))
        retained = self.stack.enter_context(patch.object(c,"retained",return_value=simulate(q)))
        cli = self.stack.enter_context(patch.object(e.subprocess,"run",return_value=SimpleNamespace(
            returncode=0,stdout="submitted t99999",stderr="")))
        receipt = e.submit(family,"node001",self.packet)
        self.assertEqual(receipt["spec"]["prediction_task"],"t80000")
        self.assertEqual(cli.call_args.args[0][-2:],["--ram-resource-family",item["signature"]])
        row["terminal_transition_deferred"] = True
        with self.assertRaisesRegex(RuntimeError,"reconciliation"):
            e.collect(family,self.packet)
        self.assertNotIn(c.path(key,"readback_intent"),self.records)
        self.assertEqual(session.call_count,1)
        row["terminal_transition_deferred"] = False
        report = dict(schema=c.worker.NAME,state=c.worker.STATE["evaluate"],spec=item["spec"],node="node001",
            scheduler_task_id=row["id"],training=self.packet,uid=1004,gid=1008,runtime=c.worker.RUNTIME,
            future_read=False,scientific_acceptance=False)
        body = json.dumps(report).encode()
        retained.return_value = dict(task_id=row["id"],node="node001",original_exit_code=0,
            original_exit_token_matches=True,state="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY",
            remote_path=item["spec"]["complete"],bytes=len(body),data_base64=base64.b64encode(body).decode())
        with patch.object(e,"work_order",return_value=(item,q)),patch.object(Path,"mkdir"), \
             patch.object(Path,"open") as file,patch.object(Path,"read_bytes",return_value=body):
            result = e.collect(family,self.packet)
            file.assert_called_once_with("xb")
        self.assertTrue(result["original"].endswith("/with_synthetic/TAMU/evaluate/complete.json"))
        self.assertEqual(result["prediction_task"],"t80000")
        self.assertFalse(result["scientific_acceptance"])
        self.assertEqual(cli.call_count,1)
        self.assertTrue(all(call.args[0]==key for call in retained.call_args_list))
