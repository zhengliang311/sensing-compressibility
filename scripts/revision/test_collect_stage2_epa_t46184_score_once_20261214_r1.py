"""Synthetic t46184 first intake; no real scheduler, SSH, files or scientific data."""
import base64
import io
import json
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
import stat
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import mock_open, patch

from scripts.revision import collect_stage2_epa_t46184_score_once_20261214_r1 as c


class T46184Score(TestCase):
    def setUp(self):
        ids = dict(task_id=c.TASK,node=c.NODE,case=c.CASE,shard=c.SHARD,map_task_id="t46136")
        log,summary = dict(bytes=len(c.SUCCESS.encode()),mtime=49.),dict(bytes=1700,mtime=100.)
        self.decision = dict(identity=list(ids.values()),observation=c.OBSERVATION,main=c.PASS,
                             node_started=10.,node_exit=50.,log=log.copy(),summary=summary.copy(),
                             independent=c.PASS,local_exit=0,scientific_acceptance=False,retry_authorized=False,
                             scheduler_change=False,queue=dict(id=c.TASK,node=c.NODE,state="done",exit=0,
                                                              deferred=None,original=True))
        local = dict(ids,output=c.prior.OUTPUT,status="done",exit_code=0,event_epoch=c.prior.RETRY,
                     ack_epoch=c.prior.ACK,watch_start=c.prior.OFFSET,queue_started=c.prior.STARTED,
                     read_only=True,first_delivery_unknown=True)
        self.meta = dict(ids,local=local,output=c.prior.OUTPUT,state="HOLD_ORIGINAL_LAUNCH_METADATA_ONLY",
                         unbound_attempts=0,summary=summary.copy(),directory=True,log=log.copy(),
                         observed_epoch=60.,writer_resolved=False,data_read=False,scientific_acceptance=False,
                         remote_writes=False,retry_authorized=False,
                         attempts=[dict(timeout_attempt_1=True,queue_binding=False,launch=None,exit=None),
                                   dict(timeout_attempt_1=False,queue_binding=True,
                                        launch=dict(process="PID_ABSENT",started=10.),
                                        exit=dict(code=0,marker_matches=True,epoch=50.))])
        self.evidence = c.attribution(self.decision,self.meta)
        self.wanted = dict(scheduler_task_id=c.TASK,node=c.NODE,case=c.CASE,shard=c.SHARD,
                           pilot_task_id="t46055",verification_task_id="t46133",map_task_id="t46136",
                           computed_owner_coordinates=211,calendar_days=365)
        arrays = {"day_start_us.npy":dict(shape=[365],dtype="int64")}
        for role in ("valid_count","model_sse","matched_reference_sse"):
            arrays[role+".npy"] = dict(shape=[365,422],dtype="int64" if role=="valid_count" else "float64")
        self.report = dict(self.wanted,elapsed_seconds=39.,cpu_seconds=36.,worker_peak_rss_KiB=77777,
                           nominal_reference_rows=214,random_reference_rows=204,leverage_reference_rows=10,
                           alias_rows=3,input_blocks=0,output_blocks=1,artifacts=arrays,source_tasks={"test":"owner"},
                           diagnostic_maxima=dict(maximum_normalized_backward_error=1e-15,
                                                  maximum_conservative_forward_error_bound=1e-11))
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(c.edge,"pilot_report",return_value={"source_tasks":{"test":"owner"}}))
        self.body = json.dumps(self.report).encode().ljust(1700)
        self.capture = dict(state="T46184_ORIGINAL_SCORE_AND_SUCCESS_LINE",task_id=c.TASK,node=c.NODE,
                            remote_path=c.prior.OUTPUT+"/complete.json",summary=self.evidence["summary"].copy(),log=self.evidence["log"].copy(),
                            success_line=c.SUCCESS,data_base64=base64.b64encode(self.body).decode())

    def test_decisions_and_same_node_exit_not_shared_storage_clock(self):
        self.assertEqual(self.evidence["first_launch_delivery"],"UNKNOWN")
        self.assertFalse(self.evidence["exit_reread"])
        self.assertGreater(self.meta["summary"]["mtime"],self.meta["attempts"][1]["exit"]["epoch"])
        for obj,key,value in ((self.decision,"independent","HOLD"),(self.meta["attempts"][0],"launch",{}),
                              (self.meta["attempts"][1]["exit"],"marker_matches",False),
                              (self.meta["local"],"first_delivery_unknown",False),(self.meta,"unbound_attempts",1),
                              (self.decision,"node_exit",49.),(self.meta["summary"],"bytes",1699),
                              (self.meta["attempts"][1]["exit"],"code",1),(self.meta["attempts"][1],"exit",None)):
            with patch.dict(obj,{key:value}),self.assertRaises(ValueError):
                c.attribution(self.decision,self.meta)

    def test_node_checks_exact_success_first_then_same_summary_without_exit_reread(self):
        self.assertEqual(len(c.SUCCESS.encode()),150)
        log = "/tmp/sched_t46184.log"
        target = self.capture["remote_path"]
        bindings = {log:self.evidence["log"].copy(),target:self.evidence["summary"].copy()}
        contents = {log:c.SUCCESS.encode(),target:self.body}
        opened = []
        def path(name):
            m = bindings[name]
            def read(mode):
                self.assertEqual(mode,"rb")
                opened.append(name)
                return io.BytesIO(contents[name])
            return SimpleNamespace(stat=lambda:SimpleNamespace(st_mode=stat.S_IFREG,st_uid=1004,
                                   st_size=m["bytes"],st_mtime=m["mtime"]),open=read)
        with patch("socket.gethostname",return_value=c.NODE),patch("os.getuid",create=True,return_value=1004), \
                patch("os.getgid",create=True,return_value=1008),patch("pathlib.Path",side_effect=path):
            out = io.StringIO()
            with redirect_stdout(out):
                exec(c.source(self.evidence),{})
            self.assertEqual(json.loads(out.getvalue()),self.capture)
            self.assertEqual(opened,[log,target])
            with patch.dict(contents,{log:c.SUCCESS.replace("t46184","t90000").encode()}),self.assertRaises(ValueError):
                exec(c.source(self.evidence),{})
            with patch.dict(bindings[target],mtime=1.),self.assertRaises(ValueError):
                exec(c.source(self.evidence),{})
            self.assertEqual(opened,[log,target,log,log])

    def test_same_task_counts_timing_and_success_line(self):
        self.assertEqual(c.checked_body(self.capture,self.wanted,self.evidence),self.body)
        for key,value in (("elapsed_seconds",40.265),("scheduler_task_id","t90000"),("alias_rows",0)):
            body = json.dumps(dict(self.report,**{key:value})).encode().ljust(1700)
            with self.assertRaises(ValueError):
                c.checked_body(dict(self.capture,data_base64=base64.b64encode(body)),self.wanted,self.evidence)
        with self.assertRaises(ValueError):
            c.checked_body(dict(self.capture,success_line="other"),self.wanted,self.evidence)

    def fake(self):
        use = self.stack.enter_context
        use(patch.object(c.sys,"argv",["synthetic"]))
        use(patch.object(Path,"cwd",return_value=c.wave.c.LOCAL))
        self.exists = use(patch.object(Path,"exists",return_value=False))
        self.mkdir = use(patch.object(Path,"mkdir"))
        self.open = use(patch.object(Path,"open",mock_open()))
        use(patch.object(Path,"read_bytes",return_value=self.body))
        use(patch.object(c.wave,"reviewed"))
        use(patch.object(c.wave,"read",side_effect=[
            dict(independent="PASS",controller="scripts/revision/"+c.NAME+".py"),
            dict(main="PASS",python_exit=0,test_module="scripts.revision.test_"+c.NAME)]))
        use(patch.object(c,"prepare",return_value=(self.wanted,self.evidence)))
        use(patch.object(c.wave.access.transport,"python_command",return_value="synthetic"))
        use(patch.object(c.wave.c.protocol,"keys",return_value={}))
        self.client = use(patch.object(c.wave.access,"KeyObservationSession"))
        self.save = use(patch.object(c.edge,"save"))
        session = self.client.return_value.__enter__.return_value
        session.selected_gateway = "synthetic"
        session.node.return_value = SimpleNamespace(returncode=0,stderr="",stdout=json.dumps(self.capture))
        return session

    def test_unique_pending_score_for_later_stored_check(self):
        session = self.fake()
        result = c.collect()
        session.node.assert_called_once_with("node005","synthetic",timeout=35)
        records = [(a.args[1],a.args[2]) for a in self.save.call_args_list]
        self.assertEqual([k for k,v in records],["readback_intent","readback_result","first_copy","collect.disposition"])
        self.assertEqual(records[0][1]["attribution"],self.evidence)
        self.assertEqual(records[2][1],records[3][1])
        self.assertEqual(result,records[2][1])
        self.assertEqual(result["state"],"SHARD_FIRST_COPY_PENDING_STORED_CHECK")
        self.assertFalse(result["scientific_acceptance"])
        self.assertEqual(c.wave.c.LOCAL/result["original"],c.TARGET)
        self.assertEqual(result["original_bytes"],1700)
        self.mkdir.assert_called_once_with(parents=True,exist_ok=False)
        self.open.assert_called_once_with("xb")

    def test_occupied_or_failed_no_replay(self):
        session = self.fake()
        self.exists.side_effect = [False,True]
        with self.assertRaises(RuntimeError):
            c.collect()
        self.client.assert_not_called()
        self.exists.side_effect = None
        session.node.return_value.returncode = 1
        with self.assertRaises(RuntimeError):
            c.collect()
        session.node.assert_called_once()
        self.assertEqual(self.save.call_args.args[2]["state"],"HOLD_NO_REPLAY")
        self.open.assert_not_called()
