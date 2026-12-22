"""Only synthetic training-controller contracts. No scheduler, data opening or scientific work."""
import json
from pathlib import Path
import shlex
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import submit_stage2_training_controls_once_20261213_r1 as a


class TrainingController(unittest.TestCase):
    def test_distinct_scopes_packages_and_bindings(self):
        items=[]
        for w,groups,size in ((a.eea,a.eea.GROUPS,19),(a.simbench,["placement"],13)):
            wire, members=a.package(w)
            self.assertEqual([r["name"] for r in json.loads(wire)],[w.NAME+".py",Path(a.algorithm(w).__file__).name])
            inputs=a.dependencies(w)
            self.assertEqual(len(inputs),size)
            self.assertEqual(len(set(r["path"] for r in inputs.values())),size)
            for group in groups:
                item=a.descriptor(w,group,"node003")
                args=a.c.arguments(item)
                self.assertIn("--no-auto-requeue",args)
                self.assertEqual(args[args.index("--allowed-node")+1],"node003")
                self.assertEqual(args[args.index("--ram-mb")+1],"4096")
                self.assertEqual(args[args.index("--cpu")+1],"1")
                cmd=shlex.split(item["cmd"])
                self.assertEqual(cmd[cmd.index("-B")+1:],[str(w.SNAPSHOT/(w.NAME+".py"))]+
                                 (["--shard",group] if w is a.eea else [])+["--write"])
                fixed=w.expected(group,"t90991","node003") if w is a.eea else w.expected("t90991","node003")
                self.assertEqual(item["output"],fixed["output"])
                self.assertFalse(fixed["validation_or_future_read"])
                probe=a.node_source(w,group)
                compile(probe,"<training-admission>","exec")
                self.assertIn("availability.load_modules()" if w is a.eea else "worker.load_modules()",probe)
                self.assertNotIn("worker.read_inputs(",probe)
                items.append(item)
        for k in ("output","signature","cmd"):
            self.assertEqual(len({item[k] for item in items}),11)

    def test_simbench_and_eea_groups_never_mix(self):
        for w,group in ((a.simbench,"deterministic"),(a.eea,"placement"),(a.eea,"random99_109")):
            with self.assertRaises(ValueError):
                a.descriptor(w,group,"node003")

    def test_deterministic_gate_cannot_borrow_other_result(self):
        fixed=dict(task_id="t90991",node="node003",group="deterministic",original="one")
        decision=dict(fixed,main="PASS_TRAINING_MASK_PROFILE_ONLY",independent="PASS_TRAINING_MASK_PROFILE_ONLY")
        first=dict(fixed,first_copy_bytes_compared=True,original_exit_token_matches=True,original_exit_code=0)
        for last in (decision,dict(decision,original="another"),dict(decision,task_id="t90992")):
            with patch.object(a,"read",side_effect=[fixed,first,decision,last]):
                a.require_pilot(a.eea,"deterministic")
                a.require_pilot(a.simbench,"placement")
                if last==decision:
                    a.require_pilot(a.eea,"random00_10")
                else:
                    with self.assertRaises(ValueError):
                        a.require_pilot(a.eea,"random00_10")

    def test_admission_requires_unaltered_stat_and_resources(self):
        w=a.simbench
        item=a.descriptor(w,"placement","node001")
        inputs={"a":{"path":"/training/a","existing_observed_size":500}}
        facts=dict(state="NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY",node="node001",case=w.CASE,uid=1004,gid=1008,
                   runtime=w.RUNTIME,resource_ready=True,arrays_read=False,scientific_execution=False,
                   capacity_reserved=False,inputs=[dict(role="a",path="/training/a",bytes=500,ready=True)])
        a.check_admission(item,inputs,facts)
        for change in (dict(resource_ready=False),dict(arrays_read=True),dict(inputs=[]),
                       dict(inputs=[dict(facts["inputs"][0],bytes=400)])):
            with self.assertRaises(RuntimeError):
                a.check_admission(item,inputs,dict(facts,**change))

    def test_preserve_qr_exclusion(self):
        report=dict(order_names=["multilayer_informed_primary","physical_degree"],order_count=2,
                    physical_qr_available=False,held={"physical_only_QR":"HOLD_CANDIDATE_BASIS_RANK"})
        a.check_training(a.simbench,report)
        with self.assertRaises(ValueError):
            a.check_training(a.simbench,dict(report,physical_qr_available=True))
