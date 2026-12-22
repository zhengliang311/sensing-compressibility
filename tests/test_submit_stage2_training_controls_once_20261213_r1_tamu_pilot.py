"""Local TAMU command and predecessor integration, no installation or submission."""
import json
import shlex
import subprocess
import unittest
from unittest.mock import patch

from scripts.revision import submit_stage2_training_controls_once_20261213_r1 as c

W=c.tamu_pilot


class TamuPilot(unittest.TestCase):
    def test_first_descriptor_binds_accepted_orders_and_primary(self):
        # Only the already retained acceptance metadata, never data or predictions.
        item=c.descriptor(W,"position_k0023","node003")
        cmd=shlex.split(item["cmd"])
        self.assertEqual(cmd[-4:],[str(W.SNAPSHOT/(W.NAME+".py")),"--case","tamu_load_l0","--write"])
        self.assertEqual((item["cpu_cores"],item["ram_mb"],item["allowed_nodes"],item["no_auto_requeue"]),
                         (1,4096,["node003"],True))
        self.assertEqual(item["output"],W.expected("t99000","node003")["output"])
        args=c.validation_arguments(item)
        self.assertNotIn("--allow-cpu-training",args)
        self.assertNotIn("--cpu-training-justification",args)
        self.assertEqual(args[args.index("--ram-resource-family")+1],c.VALIDATION_RAM[W])
        self.assertLess(len(subprocess.list2cmdline(args)),8191)
        with self.assertRaisesRegex(ValueError,"unknown group"):
            c.descriptor(W,"position_k0056","node003")

    def test_denied_before_install_if_predecessor_or_time_pairing_differs(self):
        original=c.read
        for suffix,key,wrong in (
                ("t46114_independent_acceptance_20261213_1649_r1.json","physical_qr_available",False),
                ("tamu_load_l0_20261113_r1_independent_acceptance.json","task_id","t30947"),
                ("pairing_20261213_1649_r1_independent_review.json","independent","PENDING")):
            def read(path):
                obj=original(path)
                return dict(obj,**{key:wrong}) if str(path).endswith(suffix) else obj
            with self.subTest(suffix=suffix), patch.object(c,"read",side_effect=read), \
                 patch.object(c,"require_power_source",wraps=c.require_power_source), \
                 patch.object(c,"save",side_effect=AssertionError), \
                 patch.object(c.access,"KeyObservationSession",side_effect=AssertionError), \
                 self.assertRaisesRegex(ValueError,"training positions|point curve|daily pairing"):
                c.install(W)

    def test_installed_wire_and_exact_admission(self):
        wire,members=c.package(W)
        self.assertEqual([x["name"] for x in json.loads(wire)],
                         [W.NAME+".py",W.owners.__name__+".py",W.sources.__name__+".py"])
        self.assertEqual(c.prior.retained.prepared(members)["members"],members)
        src=c.node_source(W,W.GROUP)
        compile(src,"tamu_position_pilot","exec")
        self.assertIn("worker.sources.load_modules()",src)
        self.assertIn("worker.sources.source_inputs(modules.service,modules.placement)",src)
        self.assertIn("available_output_bytes=available_output_bytes",src)
        self.assertNotIn("load_case(",src)
        deps=c.dependencies(W)
        paths=[d["path"] for d in deps.values()]
        self.assertEqual([p for p in paths if p.endswith("/prediction_original.npy")],
                         [c.eea_service.specification(W.CASE)["output"]+"/k0023/prediction_original.npy"])
        self.assertTrue(any(p.endswith("/placement_orders.json") for p in paths))
        self.assertFalse(any("future" in p or "k0056/" in p for p in paths))
        rows={k:dict(role=k,path=d["path"],ready=True,bytes=d.get("existing_observed_size",200)) for k,d in deps.items()}
        facts=dict(state="NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY",node="node003",case=W.CASE,
                   uid=1004,gid=1008,runtime=dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1"),
                   arrays_read=False,scientific_execution=False,available_output_bytes=96*1024**2,
                   capacity_reserved=False,resource_ready=True,inputs=list(rows.values()))
        item=dict(node="node003",family=W.CASE,group=W.GROUP)
        c.check_admission(item,deps,facts)
        with self.assertRaisesRegex(RuntimeError,"output space"):
            c.check_admission(item,deps,dict(facts,available_output_bytes=40*1024**2))
        missing,=[r for r in facts["inputs"] if r["path"].endswith("/placement_orders.json")]
        missing["ready"]=False
        with self.assertRaisesRegex(RuntimeError,"original files"):
            c.check_admission(item,deps,facts)


if __name__=="__main__":
    unittest.main()
