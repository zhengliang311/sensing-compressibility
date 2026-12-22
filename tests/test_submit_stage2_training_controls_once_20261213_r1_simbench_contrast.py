"""SimBench summary comparison only: metadata and mocked result collection."""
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
from tests.test_stage2_simbench_l0_contrast_worker_20261213_r1 import report

w = c.sim_contrast
node,task = "node003","t90001"


class Comparison(unittest.TestCase):
    def test_metadata_and_projection(self):
        item = c.descriptor(w,w.GROUP,node)
        self.assertIs(c.CASES["simbench_contrast"],w)
        self.assertEqual(len(c.dependencies(w)),6)
        self.assertEqual(item["output"],w.expected(task,node)["output"])
        self.assertEqual(shlex.split(item["cmd"])[-3:],["--case",w.CASE,"--write"])
        self.assertEqual(item["ram_resource_family"],c.POINT_RAM_FAMILY)
        args = c.validation_arguments(item)
        self.assertNotIn("--allow-cpu-training",args)
        self.assertNotIn("--cpu-training-justification",args)
        self.assertIn("--no-auto-requeue",args)
        self.assertEqual([args[args.index(k)+1] for k in ("--ram-resource-family","--allowed-node","--ram-mb","--cpu")],
                         [c.POINT_RAM_FAMILY,node,"4096","1"])
        self.assertEqual([x["name"] for x in c.package(w)[1]],[w.NAME+".py",w.contrast.__name__+".py"])
        src = c.node_source(w,w.GROUP)
        compile(src,"projection","exec")
        self.assertIn("adapter=worker.contrast",src)
        self.assertIn("declared=worker.source_inputs()",src)
        self.assertNotIn("._modules()",src)

    def test_no_transfer_from_other_curve_or_family(self):
        original = c.read
        def read(path):
            r = original(path)
            if "t46071_control_independent_acceptance" in str(path):
                r = dict(r,task_id="t30954")
            return r
        with patch.object(c,"read",side_effect=read),patch.object(c,"save",side_effect=AssertionError), \
             patch.object(c.access,"KeyObservationSession",side_effect=AssertionError),self.assertRaisesRegex(ValueError,"both t46071"):
            c.install(w)
        item=c.descriptor(w,w.GROUP,node)
        with self.assertRaisesRegex(RuntimeError,"resource family"):
            c.match(w,dict(ram_resource_family=c.SIM_RAM_FAMILY,ram_mb=4096),item,task)

    def test_collect_only_new_contrast_summary(self):
        item=c.descriptor(w,w.GROUP,node)
        receipt=dict(item,state=c.c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
        body=c.compact(report()).encode()
        value=dict(task_id=task,node=node,original_exit_code=0,original_exit_token_matches=True,
                   state="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY",remote_path=item["output"]+"/complete.json",
                   bytes=len(body),data_base64=base64.b64encode(body).decode())
        row=dict(node=node,status="done",exit_code=0,started_at=1,finished_at=2,exit_status_token="sample",
                 exit_status_path="/tmp/scheduleurm_exit_"+task+"_example",log_path="/tmp/sched_"+task+".log",
                 ram_resource_family=c.POINT_RAM_FAMILY,ram_mb=4096)
        with patch.object(c,"require_simbench_contrast"),patch.object(c,"read",return_value=receipt), \
             patch.object(c.records,"exact_queue_records",return_value={task:row}),patch.object(c,"save"), \
             patch.object(c.c,"match",return_value={}),patch.object(c.access,"KeyObservationSession") as session, \
             patch.object(c.c.protocol,"keys",return_value={}),patch.object(Path,"exists",return_value=False), \
             patch.object(Path,"mkdir"),patch.object(Path,"open") as target,patch.object(Path,"read_bytes",return_value=body):
            call=session.return_value.__enter__.return_value.node
            call.return_value=SimpleNamespace(returncode=0,stdout=json.dumps(value),stderr="")
            first=c.collect(w,w.GROUP)
            call.assert_called_once()
            target.assert_called_once_with("xb")
            self.assertFalse(first["scientific_acceptance"])
            self.assertEqual(first["ram_resource_family"],c.POINT_RAM_FAMILY)
