"""In-memory t46158 metadata only; no queue, real markers, session or observation."""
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

from scripts.revision import observe_stage2_epa_t46158_launch_once_20261214_r1 as o


def status(letter):
    return "/tmp/scheduleurm_exit_t46158_" + letter*24 + ".status"


def fixture():
    item = dict(case=o.CASE,node=o.NODE,allowed_nodes=[o.NODE],shard=o.SHARD,shard_task_id="t46153",
                output=o.OUTPUT,cwd="/work",signature="check",cmd="env /work/python -B fake.py",
                cpu_cores=1,ram_mb=4096,no_auto_requeue=True)
    intent = dict(item,state=o.wave.INTENTS[1],watch_start=945738058)
    receipt = dict(item,state=o.wave.c.original.SUBMITTED,task_id=o.TASK,result_sync=False,
                   scientific_acceptance=False)
    row = dict(item,id=o.TASK,ram_resource_family=item["signature"],status="failed",exit_code=1,
               skip_launch_staging=True,protect_from_auto_eviction=True,est_vram_mb=0,
               exit_status_path=status("b"),exit_status_token="2"*19+":3:4")
    msg = ("node003 timed out setsid SCHEDULEURM_TASK_ID=t46158; SCHEDULEURM_LAUNCH_TOKEN="
           +"1"*19+":3:4; "+status("a")+".launch env /work/python -u -B fake.py")
    event = dict(type="task_launch_retry",ts=1797193783.8587437,
                 payload=dict(task_id=o.TASK,attempt=1,error=msg))
    return item,intent,receipt,row,[event]


def simulate(args, files):
    script = compile(o.source(),"<synthetic t46158>","exec")
    class Memory(PurePosixPath):
        def stat(self):
            if str(self) not in files:
                raise FileNotFoundError()
            return SimpleNamespace(st_uid=1004,st_size=len(files[str(self)]),st_mtime=100.)
        def is_file(self):
            return str(self) in files
        def is_dir(self):
            return str(self) == o.OUTPUT
        def glob(self,pattern):
            assert pattern in ("scheduleurm_exit_t46158_*.status","scheduleurm_exit_t46158_*.status.launch")
            return [Memory(k) for k in files if Memory(k).parent == self and Memory(k).match(pattern)]
        def open(self,mode):
            assert mode == "rb" and (self.name.endswith((".launch",".status")) or str(self)=="/proc/321/stat")
            return BytesIO(files[str(self)])
    out = StringIO()
    with patch("pathlib.Path",Memory), patch.object(sys,"argv",["fixture",*args]), redirect_stdout(out), \
            patch.object(socket,"gethostname",return_value="node003"), \
            patch.object(os,"getuid",return_value=1004,create=True), patch.object(os,"getgid",return_value=1008,create=True):
        exec(script,{})
    return json.loads(out.getvalue())


class T46158(TestCase):
    def test_bound_to_first_launch_of_original_check_only(self):
        for field, change in ((0,dict(shard_task_id="t46150")), (1,dict(watch_start=1)),
                              (2,dict(task_id="t46156")), (3,dict(node="node005"))):
            args = fixture()
            args[field].update(change)
            with self.assertRaises((ValueError,RuntimeError)):
                o.bind(*args)
        for delta in (dict(attempt=2),dict(task_id="t46153"),dict(error="cwd probe failed")):
            *args, events = fixture()
            events[0]["payload"].update(delta)
            with self.assertRaises(ValueError):
                o.bind(*args,events)

    def test_independent_attempts_and_metadata_only(self):
        local, args = o.bind(*fixture())
        files = {status("a")+".launch":b"PID=321\nSTARTED_AT=10.0\nSTART_TICKS=17\n",
                 "/proc/321/stat":b"321 (example) S "+b"0 "*18+b"17",
                 status("b"):("1\t100.0\t"+args[3]).encode(),status("c"):b"0\t43.0\tunknown",
                 o.OUTPUT+"/complete.json":b"not opened","/tmp/sched_t46158.log":b"not opened"}
        result = o.disposition(local,simulate(args,files))
        first, last, unknown = result["attempts"]
        self.assertTrue(first["timeout_attempt_1"])
        self.assertEqual(first["launch"]["process"],"LAUNCH_PROCESS_PRESENT")
        self.assertTrue(last["queue_binding"] and last["exit"]["marker_matches"])
        self.assertIsNone(unknown["exit"]["marker_matches"])
        self.assertEqual(result["unbound_attempts"],1)
        for part in (*args,"not opened","fake.py"):
            self.assertNotIn(part,json.dumps(result))
        self.assertFalse(result["writer_resolved"] or result["retry_authorized"] or result["scientific_acceptance"])

    def test_second_uncertain_retry_and_no_files_stay_unresolved(self):
        item,intent,receipt,row,events = fixture()
        row.update(node=None,status="queued",exit_code=None,exit_status_path=None,exit_status_token=None,
                   launch_ack_uncertain=True)
        events.append(dict(ts=o.STAMP+10,type="task_launch_retry",payload=dict(task_id=o.TASK,attempt=2)))
        local,args = o.bind(item,intent,receipt,row,events)
        result = o.disposition(local,simulate(args,{}))
        self.assertTrue(local["launch_ack_uncertain"])
        self.assertEqual(local["subsequent_retry_epochs"],[o.STAMP+10])
        self.assertIsNone(result["attempts"][0]["launch"])
        self.assertIsNone(result["attempts"][0]["exit"])
        self.assertFalse(result["writer_resolved"] or result["retry_authorized"])
        self.assertTrue(result["state"].startswith("HOLD"))

    def test_ack_disagreement_and_cross_range_evidence_rejected(self):
        args = fixture()
        args[3]["exit_status_path"] = status("a")
        with self.assertRaisesRegex(ValueError,"inconsistent"):
            o.bind(*args)
        local,params = o.bind(*fixture())
        data = simulate(params,{})
        with self.assertRaisesRegex(ValueError,"incomplete"):
            o.disposition(local,dict(data,shard="k0023_0000_0024"))
