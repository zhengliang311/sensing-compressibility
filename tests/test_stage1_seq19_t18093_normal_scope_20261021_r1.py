"""Only this newly confirmed task's bounded normal scope; no science or remote."""
import ast
import copy
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

LOCAL=Path(__file__).resolve().parents[1]
FILE=LOCAL/"scripts/revision/observe_stage1_seq19_t18093_normal_once_20261021_r1.py"
spec=importlib.util.spec_from_file_location("new_seq19_normal",FILE)
c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)


def receipt_and_task():
    receipt=dict(state="SEQ19_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED",task_id=c.TASK,run_id=c.RUN,
        prefix=c.PREFIX,interval=c.INTERVAL,signature=c.SIGNATURE,allowed_nodes=[c.NODE],cpu_cores=12,
        ram_mib=65536,max_auto_retry=0,result_sync=False,scientific_acceptance=False,command="fixed-new-seq19-command")
    task=dict(id=c.TASK,node=c.NODE,signature=c.SIGNATURE,cmd=receipt["command"],cpu_cores=12,
        ram_mb=65536,exit_status_path=c.EXIT,exit_status_token=c.TOKEN,log_path=c.LOG,status="running")
    return receipt,task


class NewNormalScope(unittest.TestCase):
    def test_only_confirmed_run_node_and_original_exit_binding_is_eligible(self):
        receipt,task=receipt_and_task();c.fixed_binding(receipt,task)
        for key,value in (("node","node005"),("exit_status_token","other"),("id","t_other")):
            with self.assertRaises(RuntimeError):c.fixed_binding(receipt,dict(task,**{key:value}))
        changed=copy.deepcopy(receipt);changed["interval"]=[.9625,.96875]
        with self.assertRaises(RuntimeError):c.fixed_binding(changed,task)
        tree=ast.parse(c.SOURCE,feature_version=(3,10));ast.parse(FILE.read_text(),feature_version=(3,10))
        calls=[node.func.id for node in ast.walk(tree) if isinstance(node,ast.Call) and isinstance(node.func,ast.Name)]
        self.assertNotIn("live_chain",calls)
        self.assertNotIn("process",calls)
        self.assertNotIn("solver.json",c.SOURCE)
        self.assertNotIn("heartbeat_000000.json",c.SOURCE)
        self.assertNotIn("read_bytes",c.SOURCE)

    def test_one_failed_result_is_retained_before_parse_and_no_later_request(self):
        receipt,task=receipt_and_task();saved=[];calls=[]
        class Session:
            selected_gateway="GPU2"
            def __enter__(self):return self
            def __exit__(self,*args):return False
            def node(self,*args,**kwargs):
                calls.append(args)
                if len(calls)!=1:raise AssertionError("no second request")
                return SimpleNamespace(returncode=7,stdout="retained stdout",stderr="retained stderr")
        with patch.object(c.RECEIPT.__class__,"read_text",return_value=__import__("json").dumps(receipt)), \
                patch.object(c.records,"exact_queue_records",return_value={c.TASK:task}), \
                patch.object(c,"save",side_effect=lambda label,value:saved.append((label,value))), \
                patch.object(c.access,"KeyObservationSession",side_effect=lambda keys:Session()):
            with self.assertRaisesRegex(RuntimeError,"request incomplete"):c.observe()
        self.assertEqual(len(calls),1)
        self.assertEqual([label for label,_ in saved],["intent","result"])
        self.assertEqual(saved[-1][1]["stdout"],"retained stdout")
        self.assertEqual(saved[-1][1]["returncode"],7)


if __name__=="__main__":unittest.main()
