"""FIRST three fixed-target observer deltas; all remote streams/files are RAM."""
import ast
from contextlib import ExitStack,redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

LOCAL=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(LOCAL/"scripts/revision"))
import observe_stage1_three_new_v10k_first_runtime_once_20261028_r1 as entry


def fixtures(item):
    c=entry.dispatch.context(item["key"]);target=c["target"]
    manifest={key:value for key,value in target.items() if key!="run_prefix"}
    manifest.update(target_key=item["key"],run_id=item["run"],code_snapshot=c["snapshot"],expected_count=None,
        execution_protocol="scheduleurm_"+item["key"]+"_verifiedfirst_20261026_r1",startup_order=entry.dispatch.STARTUP_ORDER)
    receipt=dict(state="NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED",target_key=item["key"],task_id=item["task"],run_id=item["run"],
        prefix=target["prefix"],interval=target["interval"],signature=c["signature"],allowed_nodes=[item["node"]],cpu_cores=12,ram_mib=65536,
        max_auto_retry=0,result_sync=False,scientific_acceptance=False,expected_count=None,startup_order=entry.dispatch.STARTUP_ORDER,
        complete_account_source_scope="stage1_v10k_complete_account_source_20261026_r3",
        source_members=[dict(name=entry.dispatch.WORKER,bytes=26148),dict(name="configs/target.json",bytes=item["manifest_bytes"])],
        command=entry.dispatch.phase_command(c,item["run"]))
    task=dict(id=item["task"],signature=c["signature"],cmd=receipt["command"],cwd=entry.dispatch.ROOT,
        cpu_cores=12,ram_mb=65536,allowed_nodes=[item["node"]],max_auto_retry=0,node=item["node"],status="running",
        exit_status_path="/tmp/"+item["task"]+".status",exit_status_token="RAM_TOKEN",log_path="/tmp/"+item["task"]+".log")
    return receipt,manifest,task


class FirstThreeNewTargetObserverDelta(unittest.TestCase):
    def test_exact_three_bindings_no_queued_session_or_cross_target_metadata(self):
        self.assertEqual([row["task"] for row in entry.TARGETS],["t21122","t21124","t21125"])
        self.assertEqual([row["node"] for row in entry.TARGETS],["node002","node003","node006"])
        for item in entry.TARGETS:
            receipt,manifest,task=fixtures(item)
            self.assertEqual(entry.candidate(item,receipt,task),"STARTED_CANDIDATE")
            wanted=entry.expected_metadata(item,manifest)
            self.assertEqual((wanted["scheduler_task_id"],wanted["run_id"],wanted["node"]),(item["task"],item["run"],item["node"]))
            self.assertEqual(wanted["dependency_role"],entry.dispatch.TARGETS[item["key"]]["execution_role"])
            self.assertIn(item["key"],wanted["execution_protocol"])
            self.assertEqual(entry.candidate(item,receipt,dict(task,status="queued",node=None)),"NOT_STARTED_NO_SESSION")
            with self.assertRaisesRegex(RuntimeError,"manifest differs"):
                entry.expected_metadata(item,dict(manifest,run_id="old_unrelated_run"))
        item=entry.TARGETS[0];receipt,manifest,task=fixtures(item)
        with patch.object(entry.dispatch.records,"exact_queue_records",return_value={item["task"]:dict(task,status="queued",node=None)}),patch.object(
                entry.dispatch,"load",return_value=receipt),patch.object(entry.dispatch.access,"KeyObservationSession",side_effect=AssertionError("queued must stop before Session")),patch.object(
                entry,"save",side_effect=AssertionError("queued must not consume intent or disposition")),patch.dict(
                os.environ,{name:"RAM_ONLY" for name in entry.dispatch.access.PASSWORD_ENVIRONMENTS}):
            output=io.StringIO()
            with redirect_stdout(output):code=entry.main(["--observe"])
            self.assertTrue(all(name not in os.environ for name in entry.dispatch.access.PASSWORD_ENVIRONMENTS))
        self.assertEqual(code,0);value=json.loads(output.getvalue())
        self.assertEqual((value["remote_requests"],value["not_started_task"]),(0,"t21122"))

    def test_one_session_fixed_order_retains_bad_second_before_parse_and_stops_third(self):
        records={};local={};results={};calls=[]
        for item in entry.TARGETS:
            receipt,manifest,task=fixtures(item);records[item["task"]]=task;local[item["key"]]=dict(receipt=receipt,manifest=manifest)
        class Session:
            selected_gateway="GPU2"
            def __enter__(self):return self
            def __exit__(self,*args):return False
            def node(self,node,command,timeout):
                calls.append(node)
                if len(calls)==2:return SimpleNamespace(returncode=2,stdout="not JSON",stderr="")
                item=entry.TARGETS[0];target=entry.dispatch.TARGETS[item["key"]]
                value=dict(task_id=item["task"],node=node,run_id=item["run"],prefix=target["prefix"],interval=target["interval"],sequence=18,child_index=1,
                    uid=1004,gid=1008,phase="first_runtime",capture_complete=True,source_audit=False,arrays_read=False,new_hashes=False,
                    saved_worker_runtime_metadata_only=True,live_cpu_fd_chain_observed=False,scientific_execution=False,scientific_acceptance=False,
                    receipt=None,latest_heartbeat=None,worker_exit=None,original_scheduler_exit=None)
                return SimpleNamespace(returncode=0,stdout=json.dumps(value),stderr="")
        def save(label,value):self.assertNotIn(label,results);results[label]=value
        with ExitStack() as stack:
            stack.enter_context(patch.object(entry.dispatch.records,"exact_queue_records",return_value=records))
            stack.enter_context(patch.object(entry.dispatch,"load",side_effect=lambda c,label:local[c["key"]][label]))
            session=stack.enter_context(patch.object(entry.dispatch.access,"KeyObservationSession",return_value=Session()))
            stack.enter_context(patch.object(entry.dispatch.access.transport,"python_command",return_value="RAM_ONLY"))
            stack.enter_context(patch.object(entry,"save",side_effect=save))
            stack.enter_context(patch.dict(os.environ,{name:"RAM_ONLY" for name in entry.dispatch.access.PASSWORD_ENVIRONMENTS}))
            with redirect_stdout(io.StringIO()):code=entry.main(["--observe"])
            self.assertTrue(all(name not in os.environ for name in entry.dispatch.access.PASSWORD_ENVIRONMENTS))
        self.assertEqual(code,2);session.assert_called_once()
        self.assertEqual(calls,["node002","node003"])
        self.assertIn("t21122_capture",results)
        self.assertEqual(results["t21124_result"]["stdout"],"not JSON")
        self.assertNotIn("t21124_capture",results);self.assertNotIn("t21125_result",results)
        self.assertEqual(results["disposition"]["state"],"HOLD_THREE_NEW_FIRST_RUNTIME_NO_LATER_REQUEST_OR_REPLAY")

    def test_new_terminal_without_worker_metadata_is_complete_log_only_not_acceptance_ast310(self):
        item=entry.TARGETS[1];_receipt,manifest,task=fixtures(item);wanted=entry.expected_metadata(item,manifest)
        bodies={task["exit_status_path"]:b"1\t1793149900\tRAM_TOKEN\n",task["log_path"]:b"a"*6000}
        class RamPath:
            def __init__(self,value):self.value=str(value)
            def __truediv__(self,value):return RamPath(self.value.rstrip("/")+"/"+str(value))
            @property
            def name(self):return self.value.rsplit("/",1)[-1]
            def open(self,mode):
                if self.value not in bodies:raise FileNotFoundError(self.value)
                return io.BytesIO(bodies[self.value])
            def glob(self,pattern):return []
        with ExitStack() as stack:
            stack.enter_context(patch("pathlib.Path",RamPath))
            stack.enter_context(patch.object(socket,"gethostname",return_value=item["node"]))
            stack.enter_context(patch.object(os,"getuid",return_value=1004,create=True));stack.enter_context(patch.object(os,"getgid",return_value=1008,create=True))
            stack.enter_context(patch.object(sys,"argv",["RAM",item["node"],task["exit_status_path"],task["exit_status_token"],task["log_path"],json.dumps(wanted)]))
            output=io.StringIO()
            with redirect_stdout(output),self.assertRaises(SystemExit) as finished:exec(entry.SOURCE,{"__name__":"RAM_REMOTE"})
        self.assertEqual(finished.exception.code,0)
        value=json.loads(output.getvalue());self.assertTrue(value["capture_complete"])
        self.assertIsNone(value["receipt"]);self.assertIsNone(value["latest_heartbeat"])
        self.assertEqual(value["original_scheduler_exit"]["exit_code"],1)
        self.assertTrue(value["original_scheduler_exit"]["token_matches"])
        self.assertEqual(len(value["tails"]["scheduler.log"]["tail"].encode()),2048)
        self.assertEqual(entry.qualify(item,value)["state"],"TERMINAL_CANDIDATE_REQUIRES_SEPARATE_NEW_TERMINAL_SCOPE")
        self.assertFalse(value["scientific_acceptance"])
        for source in (Path(entry.__file__).read_bytes(),Path(__file__).read_bytes(),entry.SOURCE):ast.parse(source,feature_version=(3,10))


if __name__=="__main__":unittest.main()
