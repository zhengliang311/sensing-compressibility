"""TAMU topology admission with local decisions; no historical output or server reads."""
import base64
import json
from pathlib import Path
import shlex
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import submit_stage2_training_controls_once_20261213_r1 as c

w = c.tamu
task,node = "t900226","node002"


class Topology(unittest.TestCase):
    def test_accepted_roles_and_installed_inputs(self):
        self.assertIs(c.CASES["tamu_topology"],w)
        item=c.descriptor(w,w.GROUP,node)
        self.assertEqual(item["output"],w.expected(task,node)["output"])
        self.assertEqual(shlex.split(item["cmd"])[-3:],["--case",w.CASE,"--write"])
        self.assertTrue(item["no_auto_requeue"])
        self.assertEqual([x["name"] for x in c.package(w)[1]],[w.NAME+".py",w.paths.__name__+".py"])
        src=c.node_source(w,w.GROUP)
        compile(src,"projection","exec")
        for expression in ("pd,nx=worker.load_modules()","pandas=pd.__version__","networkx=nx.__version__","adapter=worker.paths"):
            self.assertIn(expression,src)
        self.assertNotIn("np.load(",src)
        inputs = c.dependencies(w)
        self.assertEqual(len(inputs),12)
        facts=dict(state="NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY",node=node,case=w.CASE,uid=1004,gid=1008,
                   runtime=w.RUNTIME,resource_ready=True,arrays_read=False,scientific_execution=False,capacity_reserved=False,
                   pandas="X",networkx="Y",available_output_bytes=16*1024**2,
                   inputs=[dict(role=k,path=v["path"],ready=True,bytes=v.get("existing_observed_size",1))
                           for k,v in inputs.items()])
        c.check_admission(item,inputs,facts)
        for bad in ({"networkx":""},{"available_output_bytes":10000000}):
            with self.assertRaisesRegex(RuntimeError,"imports or distance"):
                c.check_admission(item,inputs,dict(facts,**bad))

    def test_changed_id_decision_is_not_an_install(self):
        original=c.read
        def read(path):
            obj=original(path)
            if str(path).endswith("_terminal_independent_qualification.json"):
                obj["task_id"]="t30921"
            return obj
        with patch.object(c,"read",side_effect=read),patch.object(c,"save",side_effect=AssertionError), \
             patch.object(c.access,"KeyObservationSession",side_effect=AssertionError),self.assertRaisesRegex(ValueError,"fixed panel"):
            c.install(w)

    def test_runtime_match_and_unavailable_original(self):
        item=c.descriptor(w,w.GROUP,node)
        receipt=dict(item,state=c.c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
        row=dict(node=node,status="done",exit_code=0,started_at=1,finished_at=2,exit_status_token="sample",
                 exit_status_path="/tmp/scheduleurm_exit_"+task+"_example",log_path="/tmp/sched_"+task+".log")
        topology=dict(full_components=2,target_components=2,candidate_components=1,all_targets_reachable=False,
                      all_candidates_reachable=True,path_status="UNAVAILABLE_DISCONNECTED_TARGETS",
                      artifact=None,branch_rows=2400,undirected_edges=2398,parallel_reductions=2,reactance_fallback_rows=1)
        versions={"pandas":"X","networkx":"Y"}
        report=dict(w.expected(task,node),**versions,topology=topology,elapsed_seconds=.1,peak_rss_kib=20000)
        body=c.compact(report).encode()
        value=dict(task_id=task,node=node,original_exit_code=0,original_exit_token_matches=True,
                   state="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY",remote_path=item["output"]+"/complete.json",
                   bytes=len(body),data_base64=base64.b64encode(body).decode())
        def read(p):
            return receipt if str(p).endswith("receipt.json") else {"stdout":json.dumps(versions)}
        with patch.object(c,"require_tamu_topology"),patch.object(c,"read",side_effect=read), \
             patch.object(c.records,"exact_queue_records",return_value={task:row}),patch.object(c,"save"), \
             patch.object(c.c,"match",return_value={}),patch.object(c.access,"KeyObservationSession") as session, \
             patch.object(c.c.protocol,"keys",return_value={}),patch.object(Path,"exists",return_value=False), \
             patch.object(Path,"mkdir"),patch.object(Path,"open") as target,patch.object(Path,"read_bytes",return_value=body):
            call=session.return_value.__enter__.return_value.node
            call.return_value=SimpleNamespace(returncode=0,stdout=json.dumps(value),stderr="")
            first=c.collect(w,w.GROUP)
            self.assertFalse(first["scientific_acceptance"])
            versions["pandas"]="other"
            with self.assertRaisesRegex(ValueError,"runtime differs"):
                c.collect(w,w.GROUP)
            target.assert_called_once_with("xb")
