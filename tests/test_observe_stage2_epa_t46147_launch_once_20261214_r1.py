"""Synthetic launch markers and paths only; no real node, log, queue or controller."""
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
import os
from pathlib import PurePosixPath
import socket
import sys
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import observe_stage2_epa_t46147_launch_once_20261214_r1 as o


def path(letter):
    return "/tmp/scheduleurm_exit_t46147_"+letter*24+".status"


def fixture():
    item = o.stored.descriptor(dict(first_copy=dict(case=o.CASE,node=o.NODE,task_id="t46143",original_bytes=14630),
                                    expected=dict(detail_bytes=366527)))
    cmd = item["cmd"]
    row = dict(item, id=o.TASK, ram_resource_family=item["signature"], status="done",
               skip_launch_staging=True, est_vram_mb=0, protect_from_auto_eviction=True,
               exit_status_path=path("b"), exit_status_token="2"*19+":4:6", exit_code=1)
    receipt = dict(item, state=o.stored.c.original.SUBMITTED, task_id=o.TASK,
                   result_sync=False, scientific_acceptance=False)
    msg = ("timed out node001 setsid SCHEDULEURM_TASK_ID=t46147; SCHEDULEURM_LAUNCH_TOKEN="
           +"1"*19+":4:5; "+path("a")+".launch "+cmd.replace("python -B", "python -u -B"))
    event = dict(ts=o.STAMP, type="task_launch_retry", payload=dict(task_id=o.TASK, attempt=1, error=msg))
    return row, dict(item,state="CONSUMED_BEFORE_STORED_SCENARIO_ADMISSION",watch_start=945429523), receipt, event


def simulate(args, files):
    class Memory(PurePosixPath):
        def stat(self):
            if str(self) not in files:
                raise FileNotFoundError()
            return SimpleNamespace(st_uid=1004, st_size=len(files[str(self)]), st_mtime=42)
        def is_file(self):
            return str(self) in files
        def is_dir(self):
            return str(self) == o.OUTPUT
        def glob(self, pattern):
            assert pattern in ("scheduleurm_exit_t46147_*.status","scheduleurm_exit_t46147_*.status.launch")
            return [Memory(k) for k in files if Memory(k).parent == self and Memory(k).match(pattern)]
        def open(self, mode):
            assert mode == "rb" and (self.name.endswith((".launch", ".status")) or str(self)=="/proc/123/stat")
            return BytesIO(files[str(self)])
    out = StringIO()
    with patch("pathlib.Path", Memory), patch.object(sys,"argv",["fake", *args]), \
         patch.object(socket,"gethostname",return_value=o.NODE), redirect_stdout(out), \
         patch.object(os,"getuid",return_value=1004,create=True),patch.object(os,"getgid",return_value=1008,create=True):
        exec(compile(o.SOURCE,"<synthetic t46147>","exec"),{})
    return json.loads(out.getvalue())


class Observation(TestCase):
    def test_exact_timeout_not_cwd_or_different_node(self):
        row, intent, receipt, event = fixture()
        with self.assertRaisesRegex(RuntimeError,"node"):
            o.bind(dict(row,node="node004"),intent,receipt,event)
        for delta in (dict(attempt=2),dict(error="timed out cwd"),dict(task_id="t46146")):
            with self.assertRaisesRegex(ValueError,"event"):
                o.bind(row,intent,receipt,dict(event,payload=dict(event["payload"],**delta)))

    def test_attempts_never_pooled_or_released(self):
        local, args = o.bind(*fixture())
        files = {path("a")+".launch":b"PID=123\nSTARTED_AT=40.0\nSTART_TICKS=700\n",
                 "/proc/123/stat":b"123 (fake) S "+b"0 "*18+b"700",
                 path("b"):("1\t42.0\t"+args[3]+"\n").encode(), path("c"):b"0\t41.0\tunbound\n",
                 o.OUTPUT+"/complete.json":b"not read",
                 "/tmp/sched_t46147.log":b"not read"}
        result = o.disposition(local,simulate(args,files))
        first, later, unknown = result["attempts"]
        self.assertTrue(first["timeout_attempt_1"])
        self.assertEqual(first["launch"]["process"],"LAUNCH_PROCESS_PRESENT")
        self.assertTrue(later["queue_binding"] and later["exit"]["marker_matches"])
        self.assertIsNone(unknown["exit"]["marker_matches"])
        self.assertEqual((result["unbound_attempts"],result["summary"]["bytes"]),(1,8))
        self.assertFalse(result["writer_resolved"] or result["retry_authorized"] or result["scientific_acceptance"])
        for hidden in (*args, "not read", "--source-task"):
            self.assertNotIn(hidden,json.dumps(result))

    def test_no_markers_is_not_evidence_of_no_launch(self):
        row, intent, receipt, event = fixture()
        row.update(node=None,status="queued",exit_code=None,exit_status_path=None,exit_status_token=None)
        local, args = o.bind(row,intent,receipt,event)
        result = o.disposition(local,simulate(args,{}))
        self.assertIsNone(result["attempts"][0]["launch"])
        self.assertIsNone(result["attempts"][0]["exit"])
        self.assertTrue(result["state"].startswith("HOLD"))
        self.assertFalse(result["retry_authorized"])
    def test_only_t46143_stored_order(self):
        row, intent, receipt, event = fixture()
        for delta in (dict(source_task="t46141"), dict(watch_start=944705158), dict(case="L1__full_training")):
            with self.assertRaisesRegex(ValueError,"different original"):
                o.bind(row, dict(intent, **delta), receipt, event)
