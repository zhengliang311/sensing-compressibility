"""Synthetic t46049 collision. No queue, remote call or production artifact."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import observe_sensing_v3_t46049_collision_once_20261213_r1 as x


class Collision(TestCase):
    def test_changed_worker_not_observed(self):
        item=x.c.descriptor("EEA", x.NODE)
        receipt=dict(item,state=x.c.original.SUBMITTED,task_id=x.TASK,result_sync=False,scientific_acceptance=False)
        observed=dict(id=x.TASK,node=x.NODE,status="failed",exit_code=1,remote_pids=[77610],started_at=1,finished_at=2)
        row=dict(item,**{k:v for k,v in observed.items() if k!="node"},dispatch_attempt_count=4,
                 protect_from_auto_eviction=True,skip_launch_staging=True,est_vram_mb=0,
                 log_path="/tmp/sched_t46049.log",exit_status_path="/tmp/scheduleurm_exit_t46049_"+"a"*24+".status",
                 exit_status_token="synthetic")
        self.assertEqual(x.prepare(row,receipt,observed),item["output"])
        with self.assertRaises(RuntimeError):
            x.prepare(dict(row,remote_pids=[55]),receipt,observed)

    def test_earlier_zero_and_two_files_are_not_acceptance(self):
        known,other=[Path("/tmp/scheduleurm_exit_t46049_"+k*24+".status") for k in "ab"]
        files={known:b"1\t100\tcurrent",other:b"0\t20\tearlier"}
        opened=[]
        def read_status(path,mode):
            opened.append(path)
            return io.BytesIO(files[path])
        buf=io.StringIO()
        with patch("sys.argv",["fake",str(known),"current","/fake/EEA/predict"]), \
             patch("socket.gethostname",return_value="node002"),patch("os.getuid",return_value=1004,create=True), \
             patch("os.getgid",return_value=1008,create=True),patch.object(Path,"glob",return_value=list(files)), \
             patch.object(Path,"open",read_status),patch.object(Path,"stat",return_value=SimpleNamespace(
                 st_uid=1004,st_size=555,st_mtime=19)),redirect_stdout(buf):
            exec(x.SOURCE,{})
        self.assertEqual(opened,[known,other])
        self.assertNotIn("current",buf.getvalue())
        result=x.disposition(json.loads(buf.getvalue()))
        self.assertEqual(result["other_unbound_statuses"][0]["code"],0)
        self.assertEqual(result["state"],"HOLD_WRITER_ATTRIBUTION")
        self.assertFalse(result["scientific_acceptance"])

    def test_missing_or_different_last_exit_is_held(self):
        for status in ([],[dict(acknowledged=True,code=0,time=20)]):
            with self.assertRaises(RuntimeError):
                x.disposition(dict(task=x.TASK,node=x.NODE,statuses=status))
