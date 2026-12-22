"""In-memory operational scoring handoffs. No forecast files, live queue, connection or model fit."""
from pathlib import Path
import shlex
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import submit_sensing_v3_operational_evaluation_once_20261213_r1 as e
from tests.test_sensing_v3_operational_folds_20261213_r1 import synthetic_records, queue_row
from tests.test_sensing_v3_fold_visibility_20261213_r1 import simulate, PLAN

c = e.c


def fixture(family, packet):
    pred = c.descriptor(family,"node002")
    receipt = dict(pred,state=c.original.SUBMITTED,task_id="t80000",result_sync=False,scientific_acceptance=False)
    summary = dict(schema=e.worker.NAME,state=e.worker.STATE["predict"],spec=pred["spec"],scheduler_task_id="t80000",
                   uid=1004,gid=1008,node="node002",training=packet,runtime=e.worker.RUNTIME,scientific_acceptance=False,
                   future_read=False,artifact_bytes=5210,elapsed_seconds=1.2,max_rss_kib=32456)
    path = e.ORIGINALS/family/"predict"/"complete.json"
    rel = path.relative_to(c.LOCAL).as_posix()
    copied = dict(state="FIRST_ORIGINAL_SMALL_COPIED_PENDING_ACCEPTANCE",task_id="t80000",node="node002",original=rel,
                  original_bytes=2300,original_exit_code=0,original_exit_token_matches=True,first_copy_bytes_compared=True)
    identity = dict(family=family,panel="operational",task_id="t80000",node="node002",original=rel,original_exit_code=0,
                    artifact_bytes=5210,elapsed_seconds=1.2,max_rss_kib=32456,future_read=False)
    independent = c.path(family,"prediction_independent")
    prepared = dict(state="V3_OPERATIONAL_SOURCE_INSTALLED_ONLY",members=c.delivery.pack(packet)[1],
                    first_copy_bytes_compared=True,scientific_execution=False)
    return {c.path(family,"prediction_main"):dict(identity,main=e.PASS,
                independent_record=independent.relative_to(c.LOCAL).as_posix()), independent:dict(identity,independent=e.PASS),
            c.path(family,"receipt"):receipt, c.path(family,"first_copy"):copied,
            c.path(family,"collect.disposition"):dict(copied), path:summary,
            c.path(c.SOURCE,"prepared"):prepared, "configs/"+e.worker.PLAN:PLAN}


class Evaluation(unittest.TestCase):
    def setUp(self):
        main,independent,_ = synthetic_records()
        self.packet = c.bind(main,independent)

    def test_three_distinct_held_scopes_and_reused_forecast(self):
        for family, tasks in [("EPA",{"t30797","t30802","t30798","t30803"}),("EEA",{"t30944"}),("WebTRIS",{"t30945"})]:
            data = fixture(family,self.packet)
            with self.subTest(family=family), patch.object(c,"read",side_effect=data.__getitem__):
                item,q = e.work_order(family,"node001",self.packet)
                self.assertEqual(set(q["inputs"]),tasks|{"prediction_summary","forecast"})
                self.assertEqual(q["inputs"]["forecast"]["exact_bytes"],5210)
                self.assertEqual(item["spec"]["preceding"],data[c.path(family,"receipt")]["output"])
                self.assertEqual(shlex.split(item["cmd"])[-4:],["--phase","evaluate","--prediction-task","t80000"])
                self.assertTrue(item["signature"].endswith("/"+family+"/evaluate"))
                self.assertNotEqual(item["output"],item["spec"]["preceding"])

    def test_wrong_prior_stops_before_admission(self):
        for role,field,value in [("prediction_main","main","pending"),("prediction_independent","task_id","t90000"),
                                  ("prediction_main","artifact_bytes",1),("prediction_independent","max_rss_kib",1),
                                  ("first_copy","original_exit_code",2),("receipt","node","node003")]:
            data = fixture("EPA",self.packet)
            data[c.path("EPA",role)][field]=value
            with self.subTest(field=field), patch.object(c,"read",side_effect=data.__getitem__), \
                 patch.object(c.visibility,"request") as admission, self.assertRaises(ValueError):
                try:
                    e.work_order("EPA","node001",self.packet)
                finally:
                    admission.assert_not_called()

    def test_submission_with_separate_task_and_no_repeat(self):
        data = fixture("EEA",self.packet)
        with patch.object(c,"read",side_effect=data.__getitem__):
            item,q = e.work_order("EEA","node001",self.packet)
            facts=simulate(q)
            row=queue_row(item,status="queued",node=None,started_at=None,finished_at=None,exit_code=None)
            reply=SimpleNamespace(returncode=0,stdout="submitted t99999",stderr="")
            with patch.object(c,"save") as saved, patch.object(c.original.prior,"no_existing") as absent, \
                 patch.object(Path,"exists",return_value=False) as exists,patch.object(c.access,"KeyObservationSession"), \
                 patch.object(c.protocol,"keys"),patch.object(c.access.transport,"python_command",return_value="mock"), \
                 patch.object(c,"retained",return_value=facts),patch.object(c.records,"exact_queue_records",return_value={"t99999":row}), \
                 patch.object(e.subprocess,"run",return_value=reply) as call:
                receipt=e.submit("EEA","node001",self.packet)
                self.assertEqual(receipt["task_id"],"t99999")
                self.assertEqual(receipt["spec"]["prediction_task"],"t80000")
                self.assertEqual(absent.call_count,2)
                self.assertTrue(all(m.args[0]=="EEA.evaluate" for m in saved.call_args_list))
                self.assertIn("--no-auto-requeue",call.call_args.args[0])
                exists.return_value=True
                with self.assertRaisesRegex(RuntimeError,"consumed"):
                    e.submit("EEA","node001",self.packet)
                self.assertEqual(call.call_count,1)

    def test_collect_pending_or_wrong_output(self):
        data = fixture("WebTRIS",self.packet)
        with patch.object(c,"read",side_effect=data.__getitem__):
            item,_ = e.work_order("WebTRIS","node001",self.packet)
            data[c.path("WebTRIS.evaluate","receipt")] = dict(item,task_id="t99999",state=c.original.SUBMITTED,
                                                             result_sync=False,scientific_acceptance=False)
            row=queue_row(item,status="running")
            bad=dict(node="node001",task_id="t99999",original_exit_code=0,original_exit_token_matches=True,
                     state="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY",remote_path=item["spec"]["artifact"])
            with patch.object(c,"save"),patch.object(c.records,"exact_queue_records",return_value={"t99999":row}), \
                 patch.object(Path,"exists",return_value=False),patch.object(c.access,"KeyObservationSession") as session, \
                 patch.object(c.protocol,"keys"),patch.object(c.access.transport,"python_command",return_value="mock"), \
                 patch.object(c,"retained",return_value=bad),patch.object(Path,"mkdir") as create:
                self.assertEqual(e.collect("WebTRIS",self.packet)["state"],c.original.NOT_TERMINAL)
                session.assert_not_called()
                row["status"]="done"
                with self.assertRaisesRegex(RuntimeError,"wrong evaluation summary"):
                    e.collect("WebTRIS",self.packet)
                create.assert_not_called()
