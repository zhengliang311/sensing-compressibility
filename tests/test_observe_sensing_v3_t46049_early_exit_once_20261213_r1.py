"""Synthetic EEA launch and candidate only. No scheduler, watcher, network or deployment files."""
import hashlib
import io
import json
from contextlib import nullcontext, redirect_stdout
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "revision"))
import observe_sensing_v3_t46049_early_exit_once_20261213_r1 as x


class Earlier(TestCase):
    def setUp(self):
        self.marker = "9"*19 + ":1:2"
        self.status = "/tmp/scheduleurm_exit_t46049_" + hashlib.sha256(self.marker.encode()).hexdigest()[:24] + ".status"
        self.item = dict(cmd="timeout 3600s /python -B /worker.py --panel operational --family EEA --phase predict",
                         cwd="/work", output="/work/EEA/predict")
        self.expected = dict(scheduler_task_id=x.TASK, node=x.NODE, artifact_bytes=17736,
                             spec=dict(complete=self.item["output"] + "/complete.json"), future_read=False)
        self.known = dict(early=21., last=100., summary=dict(size=4849, mtime=500., uid=1004))

    def test_only_original_worker_and_status_identity(self):
        line = ("t46049 error launch exception Command ssh node002 cd /work "
                "SCHEDULEURM_TASK_ID=t46049; SCHEDULEURM_LAUNCH_TOKEN=" + self.marker + "; " +
                self.item["cmd"].replace("python -B", "python -u -B") + " " + self.marker +
                (" " + self.status + ".launch")*5 + (" " + self.status)*3 + " timed out")
        def extract(value):
            stream = io.BytesIO(b"skip" + value.encode() + b"unread")
            with patch.object(x, "OFFSET", 4), patch.object(x, "LENGTH", len(value)):
                return x.early_path(stream, self.item)
        self.assertTrue(extract(line) == self.status)
        for changed in (line.replace("predict", "evaluate"), line.replace("node002", "node003"),
                        line.replace(self.marker, self.marker[:-1]+"3"),
                        line.replace(self.status, self.status.replace(".status", ".different"), 1)):
            with self.assertRaises(ValueError):
                extract(changed)

    def test_prior_uses_only_original_two_exits(self):
        item=self.item
        receipt=dict(item,state=x.c.original.SUBMITTED,task_id=x.TASK,result_sync=False,scientific_acceptance=False)
        attempt=dict(task=x.TASK,node=x.NODE,output=item["output"],read_only=True)
        review=dict(independent="PASS",record=dict(task_id=x.TASK,node=x.NODE,exit_code=1,remote_pids=[77610]))
        obs=dict(task=x.TASK,node=x.NODE,directory={},summary=self.known["summary"],forecast=dict(uid=1004,size=17736),
                 statuses=[dict(acknowledged=True,code=1,time=100.),dict(acknowledged=False,code=0,time=21.)])
        def check():
            return x.prior(item,receipt,attempt,dict(returncode=0,stderr="",stdout=json.dumps(obs)),
                           x.old.disposition(obs),review)
        self.assertEqual(check(),self.known)
        obs["statuses"].append(obs["statuses"][1])
        with self.assertRaises(ValueError):
            check()

    def run_source(self, *, pid=123, marker=None, when=21, mtime=500., task=x.TASK):
        status=Path(self.status)
        launch=Path(self.status+".launch")
        summary=Path(self.expected["spec"]["complete"])
        body=json.dumps(dict(self.expected, scheduler_task_id=task,elapsed_seconds=0.25,max_rss_kib=120)).encode()
        files={status:f"0\t{when}\t{marker or self.marker}\n".encode(),
               launch:f"PID={pid}\nSTARTED_AT=20.75\nSTART_TICKS=150\n".encode(), summary:body.ljust(4849)}
        def stat(p):
            return SimpleNamespace(st_uid=1004,st_size=len(files[p]),st_mtime=mtime)
        opened=[]
        def read(p,mode):
            opened.append(p)
            return io.BytesIO(files[p])
        buf=io.StringIO()
        rc=0
        with patch("sys.argv",["fake",self.status,json.dumps(self.known),json.dumps(self.expected)]), \
             patch("socket.gethostname",return_value="node002"),patch("os.getuid",return_value=1004,create=True), \
             patch("os.getgid",return_value=1008,create=True),patch.object(Path,"stat",stat), \
             patch.object(Path,"open",read),redirect_stdout(buf):
            try:
                exec(x.SOURCE,{})
            except SystemExit as exc:
                rc=exc.code
        self.assertFalse(self.marker in buf.getvalue() or self.status in buf.getvalue())
        self.assertEqual(opened,[launch,status,summary][:len(opened)])
        return rc,json.loads(buf.getvalue()),len(opened)

    def test_exclusive_candidate_is_not_normal_acceptance(self):
        rc,data,n=self.run_source()
        self.assertEqual((rc,n),(0,3))
        captured=io.BytesIO()
        with patch.object(Path,"open",return_value=nullcontext(captured)) as opened, \
             patch.object(Path,"read_bytes",side_effect=captured.getvalue):
            result=x.copy_candidate(data,self.known,self.expected)
        opened.assert_called_once_with("xb")
        self.assertEqual(len(captured.getvalue()),4849)
        self.assertEqual((result["earlier_exit"],result["acknowledged_exit"]),(0,1))
        self.assertTrue(result["first_copy_bytes_compared"])
        self.assertFalse(result["scientific_acceptance"] or result["scoring_authorized"])

    def test_conflicts_hold_before_copy(self):
        for kwargs,reads in ((dict(pid=77610),1),(dict(marker="8"*19+":1:2"),2),
                             (dict(when=22),2),(dict(mtime=499.),2),(dict(task="other"),3)):
            rc,data,n=self.run_source(**kwargs)
            self.assertEqual((rc,n),(2,reads))
            self.assertNotIn("summary_base64",data)
