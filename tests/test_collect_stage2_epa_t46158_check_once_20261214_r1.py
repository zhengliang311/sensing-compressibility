"""No queue, credentials, server, project receipts or real check output."""
import base64
import io
import json
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
import stat
from types import SimpleNamespace
import unittest
from unittest.mock import mock_open, patch

from scripts.revision import collect_stage2_epa_t46158_check_once_20261214_r1 as c


class OriginalSummary(unittest.TestCase):
    def setUp(self):
        ids = dict(task_id=c.TASK, node=c.NODE, case=c.CASE, shard=c.SHARD, shard_task_id="t46153")
        self.decision = dict(identity=list(ids.values()), observation=c.OBSERVATION, main=c.PASS,
                             independent=c.PASS, local_exit=0, scientific_acceptance=False,
                             retry_authorized=False, scheduler_change=False,
                             queue=dict(id=c.TASK,node=c.NODE,state="done",exit=0,deferred=None,original=True))
        local = dict(ids, output=c.prior.OUTPUT, status="done", exit_code=0, event_epoch=c.prior.STAMP,
                     queue_binding=True, subsequent_retry_epochs=[], launch_ack_uncertain=False)
        self.meta = dict(ids, local=local, output=c.prior.OUTPUT, state="HOLD_ORIGINAL_LAUNCH_METADATA_ONLY",
                         unbound_attempts=0, summary=c.SUMMARY.copy(), directory=True, log=dict(mtime=1.4),
                         attempts=[dict(timeout_attempt_1=True,queue_binding=False,launch=None,exit=None),
                                   dict(timeout_attempt_1=False,queue_binding=True,
                                        launch=dict(process="PID_ABSENT",started=1.0),
                                        exit=dict(code=0,marker_matches=True,epoch=1.5))])
        self.evidence = c.attribution(self.decision, self.meta)
        self.wanted = dict(task_id="t46153",scheduler_task_id=c.TASK,case=c.CASE,shard=c.SHARD,
                           node=c.NODE,pilot_task_id="t46055",verification_task_id="t46133",
                           map_task_id="t46136",owners=24)
        self.report = dict(self.wanted,elapsed_seconds=0.3,worker_peak_rss_KiB=81920)
        self.body = json.dumps(self.report).encode().ljust(1239)
        self.capture = dict(c.SUMMARY,state="T46158_ORIGINAL_SUMMARY_ONLY",task_id=c.TASK,node=c.NODE,
                            remote_path=c.prior.OUTPUT+"/complete.json",
                            data_base64=base64.b64encode(self.body).decode())

    def test_requires_both_decisions_linked_zero_exit_and_unresolved_first_delivery(self):
        self.assertEqual(self.evidence["first_launch_delivery"],"UNKNOWN")
        self.assertFalse(self.evidence["exit_reread"])
        for obj,key,value in ((self.decision,"independent","HOLD"),(self.meta["attempts"][0],"exit",{}),
                              (self.meta["attempts"][1]["exit"],"marker_matches",False),
                              (self.meta["local"],"subsequent_retry_epochs",[2]),(self.meta,"unbound_attempts",1)):
            with patch.dict(obj,{key:value}), self.assertRaises(ValueError):
                c.attribution(self.decision,self.meta)

    def test_only_the_same_file_read_once_no_node_storage_clock_comparison(self):
        s = SimpleNamespace(st_mode=stat.S_IFREG,st_uid=1004,st_size=1239,st_mtime=c.SUMMARY["mtime"])
        stream = io.StringIO()
        with patch("socket.gethostname",return_value=c.NODE), patch("os.getuid",create=True,return_value=1004), \
                patch("os.getgid",create=True,return_value=1008), patch("pathlib.Path") as paths, redirect_stdout(stream):
            p = paths.return_value
            p.__str__.return_value = self.capture["remote_path"]
            p.stat.return_value = s
            reader = p.open.return_value.__enter__.return_value.read
            reader.return_value = self.body
            exec(c.SOURCE,{})
            paths.assert_called_once_with(self.capture["remote_path"])
            self.assertEqual(json.loads(stream.getvalue()),self.capture)
            s.st_mtime += 1
            with self.assertRaises(ValueError):
                exec(c.SOURCE,{})
            p.open.assert_called_once_with("rb")
            reader.assert_called_once_with(1240)

    def test_report_binding_and_same_node_time_limit(self):
        self.assertEqual(c.checked_body(self.capture,self.wanted,self.evidence),self.body)
        for key,value in (("elapsed_seconds",0.51),("scheduler_task_id","t46153"),("owners",23),
                          ("worker_peak_rss_KiB",4194305)):
            changed = json.dumps(dict(self.report,**{key:value})).encode().ljust(1239)
            with self.assertRaises(ValueError):
                c.checked_body(dict(self.capture,data_base64=base64.b64encode(changed)),self.wanted,self.evidence)
        with self.assertRaises(ValueError):
            c.checked_body(dict(self.capture,mtime=1.3),self.wanted,self.evidence)

    def fake_session(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        use = stack.enter_context
        use(patch.object(c.sys,"argv",["synthetic"]))
        use(patch.object(Path,"cwd",return_value=c.wave.c.LOCAL))
        self.exists = use(patch.object(Path,"exists",return_value=False))
        self.mkdir = use(patch.object(Path,"mkdir"))
        self.open = use(patch.object(Path,"open",mock_open()))
        use(patch.object(Path,"read_bytes",return_value=self.body))
        use(patch.object(c.wave,"reviewed"))
        use(patch.object(c.wave,"read",side_effect=[
            dict(independent="PASS",controller="scripts/revision/"+c.NAME+".py"),
            dict(main="PASS",python_exit=0,test_module="tests.test_"+c.NAME)]))
        use(patch.object(c,"prepare",return_value=(self.wanted,self.evidence)))
        use(patch.object(c.wave.access.transport,"python_command",return_value="synthetic"))
        use(patch.object(c.wave.c.protocol,"keys",return_value={}))
        self.client = use(patch.object(c.wave.access,"KeyObservationSession"))
        self.save = use(patch.object(c.check,"save"))
        session = self.client.return_value.__enter__.return_value
        session.selected_gateway = "synthetic"
        session.node.return_value = SimpleNamespace(returncode=0,stderr="",stdout=json.dumps(self.capture))
        return session

    def test_original_pending_copy_and_separate_attribution(self):
        session = self.fake_session()
        result = c.collect()
        session.node.assert_called_once_with("node003","synthetic",timeout=35)
        records = [(a.args[1],a.args[2]) for a in self.save.call_args_list]
        self.assertEqual([r[0] for r in records],["readback_intent","readback_result","first_copy","collect.disposition"])
        self.assertEqual(records[0][1]["attribution"],self.evidence)
        self.assertEqual(records[2][1],records[3][1])
        self.assertEqual(result,records[2][1])
        self.assertEqual(result["state"],"SHARD_CHECK_FIRST_COPY_PENDING_ACCEPTANCE")
        self.assertFalse(result["scientific_acceptance"])
        self.assertTrue(result["first_copy_bytes_compared"])
        self.assertEqual(result["original_bytes"],1239)
        self.assertEqual(c.wave.c.LOCAL/result["original"],c.TARGET)
        self.mkdir.assert_called_once_with(parents=True,exist_ok=False)
        self.open.assert_called_once_with("xb")

    def test_occupied_or_uncertain_no_retry(self):
        session = self.fake_session()
        self.exists.side_effect = [False,True]
        with self.assertRaises(RuntimeError):
            c.collect()
        self.client.assert_not_called()
        self.exists.side_effect = None
        session.node.return_value.returncode = 1
        with self.assertRaises(RuntimeError):
            c.collect()
        session.node.assert_called_once()
        self.assertEqual([a.args[1] for a in self.save.call_args_list],
                         ["readback_intent","readback_result","collect.disposition"])
        self.assertEqual(self.save.call_args.args[2]["state"],"HOLD_NO_REPLAY")
        self.open.assert_not_called()
