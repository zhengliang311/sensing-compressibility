"""Only the two-confirmed-target delta, including an A pre-worker exit."""
import ast
import contextlib
import importlib.util
import io
import json
from pathlib import Path, PurePosixPath
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LOCAL=Path(__file__).resolve().parents[1]
FILE=LOCAL/"scripts/revision/observe_stage1_seq19_t18093_seq18lower_t18098_joint_normal_once_20261021_r1.py"
spec=importlib.util.spec_from_file_location("two_actual_normal",FILE)
c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)


def fixtures():
    receipts,tasks={},{}
    for job in c.JOBS:
        receipt=dict(state=job["submit_state"],task_id=job["task_id"],run_id=job["run_id"],prefix=job["prefix"],
            interval=job["interval"],signature=job["signature"],allowed_nodes=job["allowed_nodes"],cpu_cores=12,
            ram_mib=65536,max_auto_retry=0,result_sync=False,scientific_acceptance=False,command="fixed-"+job["task_id"])
        task=dict(id=job["task_id"],node=job["node"],signature=job["signature"],cmd=receipt["command"],
            cpu_cores=12,ram_mb=65536,exit_status_path=job["exit_status_path"],exit_status_token=job["exit_status_token"],
            log_path=job["log_path"],status="running")
        receipts[job["receipt"]]=receipt;tasks[job["task_id"]]=task
    return receipts,tasks


class NewTwoActualNormalDelta(unittest.TestCase):
    def test_first_seq19_failure_retains_result_and_never_requests_actual_A(self):
        receipts,tasks=fixtures();saved=[];requests=[]
        class Session:
            selected_gateway="GPU2"
            def __enter__(self):return self
            def __exit__(self,*args):return False
            def node(self,node,command,**kwargs):
                requests.append(node)
                if len(requests)>1:raise AssertionError("no A request after first failure")
                return SimpleNamespace(returncode=7,stdout="first retained",stderr="first failed")
        def read(path,*args,**kwargs):return json.dumps(receipts[str(path.relative_to(LOCAL)).replace("\\","/")])
        with patch.object(Path,"read_text",new=read),patch.object(c.records,"exact_queue_records",return_value=tasks), \
                patch.object(c,"save",side_effect=lambda label,value:saved.append((label,value))), \
                patch.object(c.access,"KeyObservationSession",side_effect=lambda keys:Session()):
            with self.assertRaisesRegex(RuntimeError,"selected request incomplete"):c.observe()
        self.assertEqual(requests,["node006"])
        self.assertEqual([label for label,_ in saved],["intent","t18093_result"])
        self.assertEqual(saved[-1][1]["stdout"],"first retained")
        ast.parse(FILE.read_text(),feature_version=(3,10));ast.parse(c.SOURCE,feature_version=(3,10))

    def test_actual_A_original_exit_one_is_complete_without_worker_receipt_or_heartbeat(self):
        job=c.JOBS[1]
        bodies={job["exit_status_path"]:("1\t1792578100\t"+job["exit_status_token"]+"\n").encode(),
            job["log_path"]:b"worker rejected before science: measured resource hold\n"}
        class MemoryPath:
            def __init__(self,path):self.value=PurePosixPath(path)
            def __truediv__(self,item):return MemoryPath(self.value/item)
            @property
            def name(self):return self.value.name
            def open(self,*args,**kwargs):
                key=str(self.value)
                if key not in bodies:raise FileNotFoundError(key)
                return io.BytesIO(bodies[key])
            def glob(self,pattern):return []
        output=io.StringIO()
        modules={"pathlib":SimpleNamespace(Path=MemoryPath),
            "os":SimpleNamespace(getuid=lambda:1004,getgid=lambda:1008),
            "socket":SimpleNamespace(gethostname=lambda:"node002")}
        with patch.dict(sys.modules,modules),patch.object(sys,"argv",["remote",json.dumps(job)]), \
                contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit) as ended:exec(compile(c.SOURCE,"<new-two-job-normal>","exec"),{})
        self.assertEqual(ended.exception.code,0)
        captured=json.loads(output.getvalue())
        self.assertTrue(captured["capture_complete"])
        self.assertIsNone(captured["receipt"])
        self.assertIsNone(captured["latest_heartbeat"])
        self.assertEqual(captured["original_scheduler_exit"]["exit_code"],1)
        self.assertIn("TERMINAL_OBSERVATION_ONLY",captured["state"])
        self.assertFalse(captured["scientific_acceptance"])
        c.qualify(job,captured)


if __name__=="__main__":unittest.main()
