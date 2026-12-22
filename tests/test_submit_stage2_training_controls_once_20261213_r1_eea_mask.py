"""EEA availability: synthetic accepted join -> exact worker args, no scheduler calls."""
import json
from pathlib import Path
import shlex
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts.revision import submit_stage2_training_controls_once_20261213_r1 as c
from tests.test_stage2_eea_controls_join_worker_20261213_r1 import request

W,J=c.eea_mask,c.eea_join


def records():
    packet,modules,inputs=request()
    with patch.object(Path,"stat",return_value=SimpleNamespace(st_size=3697)), \
            patch.object(J.cal,"read_inputs",return_value=inputs):
        joined=J.compute("t90000","node002",packet,modules)
    task=dict(task_id="t90000",node="node002",group=J.GROUP)
    src=f"logs/{J.NAME}_originals/{J.CASE}/{J.GROUP}/complete.json"
    summary=dict(task,original=src,original_exit_code=0,original_bytes=len(json.dumps(joined).encode()))
    files={src:joined,c.path(J,J.GROUP,"receipt"):dict(task,control_owners=packet["owners"],
        control_parameters={g:r["selected_lambda"] for g,r in zip(J.KEYS,joined["parameters"])}),
        c.path(J,J.GROUP,"first_copy"):dict(summary,original_exit_token_matches=True,first_copy_bytes_compared=True)}
    for key in ("main","independent"):
        files[c.path(J,J.GROUP,key)]={**summary,key:"PASS_DETERMINISTIC_TRAINING_JOIN_ONLY"}
    return files


class AnnualPanel(unittest.TestCase):
    def test_real_join_shape_validation_only_projection(self):
        files=records()
        with patch.object(c,"read",side_effect=files.__getitem__):
            item=c.descriptor(W,W.GROUP,"node003")
        args=c.validation_arguments(item)
        self.assertNotIn("--allow-cpu-training",args)
        self.assertNotIn("--cpu-training-justification",args)
        self.assertEqual(args[args.index("--ram-resource-family")+1],c.VALIDATION_RAM[W])
        self.assertLess(len(subprocess.list2cmdline(args)),8191)
        cmd=shlex.split(item["cmd"])
        self.assertEqual(json.loads(cmd[cmd.index("--binding")+1]),item["join_binding"])
        self.assertEqual(len(item["join_binding"]["parameters"]),36)
        self.assertEqual(item["output"],W.expected("t90001","node003")["output"])
        self.assertEqual(c.package(W)[1][1]["name"],W.panel.__name__+".py")
        src=c.node_source(W,W.GROUP)
        compile(src,"mask","exec")
        self.assertIn("worker.source_inputs(worker.load_modules().service)",src)
        self.assertIn("adapter=worker.panel",src)

    def test_control_owner_change_or_partial_verdict_blocks_install(self):
        for wrong_parameter in (False,True):
            files=records()
            if wrong_parameter:
                p=files[c.path(J,J.GROUP,"receipt")]["control_parameters"]
                p[J.KEYS[4]]=0.1 if p[J.KEYS[4]]!=0.1 else 1.
            else:
                files[c.path(J,J.GROUP,"independent")]["independent"]="PENDING"
            with patch.object(c,"read",side_effect=files.__getitem__), \
                    patch.object(c,"save",side_effect=AssertionError), \
                    patch.object(c.access,"KeyObservationSession",side_effect=AssertionError), \
                    self.assertRaisesRegex(ValueError,"decisions required|calibration differs"):
                c.install(W)

    def test_existing_admission_requires_actual_join_size(self):
        with patch.object(c,"read",side_effect=records().__getitem__):
            item=c.descriptor(W,W.GROUP,"node003")
        inputs=c.dependencies(W)
        self.assertEqual(len(inputs),23)
        self.assertIn("mask",inputs)
        self.assertFalse({"truth","prediction","values","model_sse"} & inputs.keys())
        rows={k:dict(role=k,path=v["path"],ready=True,bytes=v.get("existing_observed_size",100))
              for k,v in inputs.items()}
        rows["join"]["bytes"]=item["join_binding"]["original_bytes"]
        facts=dict(state="NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY",node=item["node"],case=W.CASE,
                   uid=1004,gid=1008,runtime=W.RUNTIME,arrays_read=False,scientific_execution=False,
                   capacity_reserved=False,resource_ready=True,inputs=list(rows.values()))
        c.check_admission(item,inputs,facts)
        rows["join"]["bytes"]-=1
        with self.assertRaisesRegex(RuntimeError,"accepted EEA join size"):
            c.check_admission(item,inputs,facts)


if __name__=="__main__":
    unittest.main()
