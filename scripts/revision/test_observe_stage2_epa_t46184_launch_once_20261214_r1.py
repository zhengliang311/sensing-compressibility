"""Synthetic event and metadata fixtures only. No real queue, session or observation."""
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

from scripts.revision import observe_stage2_epa_t46184_launch_once_20261214_r1 as o


def status(letter):
    return "/tmp/scheduleurm_exit_t46184_" + letter*24 + ".status"


def fixture():
    item = dict(case=o.CASE,node=o.NODE,allowed_nodes=[o.NODE],shard=o.SHARD,map_task_id="t46136",
                output=o.OUTPUT,cwd="/work",signature="score",cmd="env /work/python -B fake.py",
                cpu_cores=1,ram_mb=4096,no_auto_requeue=True)
    intent = dict(item,state=o.wave.INTENTS[0],watch_start=946693633)
    receipt = dict(item,state=o.wave.c.original.SUBMITTED,task_id=o.TASK,result_sync=False,
                   scientific_acceptance=False)
    row = dict(item,id=o.TASK,ram_resource_family=item["signature"],status="failed",exit_code=1,
               skip_launch_staging=True,protect_from_auto_eviction=True,est_vram_mb=0,
               started_at=o.STARTED,finished_at=o.FINISHED,log_path="/tmp/sched_t46184.log",
               exit_status_path=status("b"),exit_status_token="2"*19+":3:4")
    msg = ("node005 timed out setsid SCHEDULEURM_TASK_ID=t46184; SCHEDULEURM_LAUNCH_TOKEN="
           +"1"*19+":3:4; "+status("a")+".launch env /work/python -u -B fake.py")
    snap = dict(target_node=o.NODE,task=dict(id=o.TASK,node=o.NODE))
    failure = dict(id=o.TASK,node=o.NODE,log_path=row["log_path"],log_size=640)
    crash = dict(failure,tail="line 146, in main\nRuntimeError: wrong shard context or occupied output")
    forensic = dict(failure,signature=item["signature"],status="failed")
    sequence = (snap,dict(task_id=o.TASK,attempt=1,error=msg),snap,dict(row,status="running"),snap,crash,forensic)
    times = (o.RETRY-.1, o.RETRY, o.ACK-.3, o.ACK, o.ACK+.1, o.CRASH, o.FORENSICS)
    events = [dict(type=k,ts=t,payload=p) for k,t,p in zip(o.KINDS,times,sequence)]
    return item,intent,receipt,row,events


def simulate(args, files):
    script = compile(o.source(),"<synthetic t46184>","exec")
    class Memory(PurePosixPath):
        def stat(self):
            if str(self) not in files:
                raise FileNotFoundError()
            return SimpleNamespace(st_uid=1004,st_size=len(files[str(self)]),st_mtime=70.)
        def is_file(self):
            return str(self) in files
        def is_dir(self):
            return str(self)==o.OUTPUT
        def glob(self,pattern):
            assert pattern in ("scheduleurm_exit_t46184_*.status","scheduleurm_exit_t46184_*.status.launch")
            return [Memory(k) for k in files if Memory(k).parent==self and Memory(k).match(pattern)]
        def open(self,mode):
            assert mode=="rb" and (self.name.endswith((".launch",".status")) or str(self)=="/proc/321/stat")
            return BytesIO(files[str(self)])
    out = StringIO()
    with patch("pathlib.Path",Memory), patch.object(sys,"argv",["fixture",*args]), redirect_stdout(out), \
            patch.object(socket,"gethostname",return_value="node005"), \
            patch.object(os,"getuid",return_value=1004,create=True), patch.object(os,"getgid",return_value=1008,create=True):
        exec(script,{})
    return json.loads(out.getvalue())


class T46184(TestCase):
    def test_failed_route_rejects_wrong_row_or_crash_log(self):
        for field,change in ((0,dict(map_task_id="t46137")), (1,dict(watch_start=1)),
                             (2,dict(task_id="t46173")), (3,dict(exit_status_path=status("a"))),
                             (3,dict(launch_ack_uncertain=True)), (3,dict(exit_code=0)), (3,dict(started_at=o.ACK))):
            args = fixture()
            args[field].update(change)
            with self.assertRaises((ValueError,RuntimeError)):
                o.bind(*args)
        for index,change in ((1,dict(error="cwd probe failed")), (3,dict(node="node002")),
                             (4,dict(target_node="node003")), (5,dict(log_size=1))):
            args = fixture()
            args[-1][index]["payload"].update(change)
            with self.assertRaises(ValueError):
                o.bind(*args)
        *args,events = fixture()
        with self.assertRaises(ValueError):
            o.bind(*args,events+[events[1]])

    def test_failed_route_exact_seven_events_and_combined_guard(self):
        for i in (1,3,5,6):
            args = fixture()
            args[-1][i]["ts"] += .01
            with self.assertRaises(ValueError):
                o.bind(*args)
        item,intent,receipt,row,events = fixture()
        with self.assertRaises(ValueError):
            o.bind(item,intent,receipt,dict(row,status="running",exit_code=None),events[:-1])
        for entry,delta in ((row,dict(status="done",exit_code=0)),(row,dict(finished_at=o.ACK)),
                            (events[5],dict(type="task_failed")),(events[5]["payload"],dict(tail="other")),
                            (events[6]["payload"],dict(signature="different"))):
            with patch.dict(entry,delta),self.assertRaises(ValueError):
                o.bind(item,intent,receipt,row,events)
        local,_ = o.bind(item,intent,receipt,row,events)
        self.assertEqual((local["status"],local["exit_code"]),("failed",1))
        self.assertTrue(local["first_delivery_unknown"])
        self.assertNotIn("RuntimeError",json.dumps(local))

    def test_failed_route_absent_first_is_not_first_nondelivery(self):
        local,args = o.bind(*fixture())
        files = {status("b"):("1\t80.0\t"+args[3]).encode(),
                 o.OUTPUT+"/complete.json":b"unopened","/tmp/sched_t46184.log":b"unopened"}
        result = o.disposition(local,simulate(args,files))
        first,last = result["attempts"]
        self.assertTrue(first["timeout_attempt_1"] and first["exit"] is None)
        self.assertTrue(last["queue_binding"] and last["exit"]["marker_matches"])
        self.assertEqual(last["exit"]["code"],1)
        self.assertEqual(result["summary"]["mtime"],70.)
        self.assertFalse(result["writer_resolved"] or result["retry_authorized"] or result["scientific_acceptance"])
        for private in (*args,"unopened","fake.py"):
            self.assertNotIn(private,json.dumps(result))

    def test_failed_route_even_matching_earlier_zero_cannot_release_first_copy(self):
        local,args = o.bind(*fixture())
        files = {status("a"):("0\t65.0\t"+args[1]).encode(),status("b"):("1\t80.0\t"+args[3]).encode(),
                 o.OUTPUT+"/complete.json":b"unopened","/tmp/sched_t46184.log":b"x"*640}
        result = o.disposition(local,simulate(args,files))
        self.assertEqual([a["exit"]["code"] for a in result["attempts"]],[0,1])
        self.assertEqual(result["state"],"HOLD_FAILED_LAUNCH_METADATA_ONLY")
        self.assertFalse(result["writer_resolved"] or result["first_copy_authorized"]
                         or result["retry_authorized"] or result["scientific_acceptance"])

    def test_live_first_and_unbound_attempt_remain_unknown(self):
        local,args = o.bind(*fixture())
        files = {status("a")+".launch":b"PID=321\nSTARTED_AT=10.0\nSTART_TICKS=17\n",
                 "/proc/321/stat":b"321 (example) S "+b"0 "*18+b"17",
                 status("b"):b"0\t80.0\tmismatch",status("c"):b"0\t30.0\tother"}
        result = o.disposition(local,simulate(args,files))
        first,last,extra = result["attempts"]
        self.assertEqual(first["launch"]["process"],"LAUNCH_PROCESS_PRESENT")
        self.assertFalse(last["exit"]["marker_matches"])
        self.assertIsNone(extra["exit"]["marker_matches"])
        self.assertEqual(result["unbound_attempts"],1)
        self.assertTrue(result["state"].startswith("HOLD"))
        with self.assertRaises(ValueError):
            o.disposition(local,dict(result,shard="k0038_0000_0120"))
