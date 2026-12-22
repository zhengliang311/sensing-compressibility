"""Local binding checks for the new TAMU ten budgets; no execution of workers."""
import json
import shlex
import subprocess
import unittest
from unittest.mock import patch

from scripts.revision import submit_stage2_training_controls_once_20261213_r1 as c

W=c.tamu_remaining


class TamuPairs(unittest.TestCase):
    def test_complete_disjoint_descriptors_and_origin(self):
        budgets=[]
        outputs=set()
        wire,members=c.package(W)
        self.assertEqual([r["name"] for r in json.loads(wire)],[W.NAME+".py",W.panel.__name__+".py"])
        self.assertEqual(c.prior.retained.prepared(members)["members"],members)
        for group in c.GROUPS[W]:
            item=c.descriptor(W,group,"node003")
            orig=W.expected(group,"t99000","node003")
            budgets.extend(orig["budgets"])
            self.assertEqual(shlex.split(item["cmd"])[-4:],[str(W.SNAPSHOT/(W.NAME+".py")),"--shard",group,"--write"])
            self.assertEqual((item["cpu_cores"],item["ram_mb"],item["allowed_nodes"],item["no_auto_requeue"]),
                             (1,4096,["node003"],True))
            self.assertEqual(item["output"],orig["output"])
            self.assertEqual(item["pilot_bytes"],7441)
            outputs.add(item["output"])
            args=c.validation_arguments(item)
            self.assertEqual(args[args.index("--ram-resource-family")+1],c.VALIDATION_RAM[W]+"/"+group)
            self.assertNotIn("--allow-cpu-training",args)
            self.assertLess(len(subprocess.list2cmdline(args)),8191)
        self.assertEqual(len(outputs),5)
        self.assertEqual([23]+budgets,W.pilot.owners.BUDGETS)
        with self.assertRaisesRegex(ValueError,"unknown group"):
            c.descriptor(W,W.pilot.GROUP,"node003")

    def test_different_solve_dimensions_have_distinct_memory_estimates(self):
        items=[c.descriptor(W,g,"node005") for g in c.GROUPS[W]]
        self.assertEqual(len({i["ram_resource_family"] for i in items}),5)
        self.assertEqual(c.validation_family(W.pilot,W.pilot.GROUP),c.VALIDATION_RAM[W.pilot])
        row=dict(ram_mb=4096,ram_resource_family=items[0]["ram_resource_family"])
        with self.assertRaisesRegex(RuntimeError,"TAMU validation"):
            c.match(W,row,items[-1],"t99001")
        with self.assertRaisesRegex(RuntimeError,"TAMU validation"):
            c.match(W,dict(row,ram_mb=512),items[0],"t99001")

    def test_predecessor_changes_stop_before_install_or_intent(self):
        original=c.read
        for field,value in (("independent","PENDING"),("original_bytes",7440),("point_n",[1,2]),("new_predictions",4)):
            def read(path):
                obj=original(path)
                return dict(obj,**{field:value}) if "t46115_independent_acceptance" in str(path) else obj
            with self.subTest(field=field), patch.object(c,"read",side_effect=read), \
                 patch.object(c,"save",side_effect=AssertionError), \
                 patch.object(c.access,"KeyObservationSession",side_effect=AssertionError), \
                 self.assertRaisesRegex(ValueError,"t46115"):
                c.install(W)

    def test_preflight_requires_exact_pair_pilot_size_and_free_space(self):
        for group,pair in W.GROUPS.items():
            src=c.node_source(W,group)
            compile(src,"paired","exec")
            self.assertIn("worker.load_modules()",src)
            self.assertIn("target=worker.OUTPUT/case/"+repr(group),src)
            self.assertIn("pathlib.Path(output).exists()",src)
            self.assertNotIn("load_case(",src)
            deps=c.dependencies(W,group)
            self.assertEqual(len(deps),48)
            paths=[d["path"] for d in deps.values()]
            root=c.eea_service.specification(W.CASE)["output"]
            for name in ("prediction_original.npy","score.json"):
                self.assertEqual(sorted(p for p in paths if p.endswith("/"+name)),[f"{root}/k{k:04d}/{name}" for k in pair])
            self.assertFalse(any("future" in p for p in paths))
            rows={k:dict(role=k,path=d["path"],ready=True,bytes=d.get("existing_observed_size",200)) for k,d in deps.items()}
            rows["pilot_complete"]["bytes"]=7441
            facts=dict(state="NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY",node="node003",case=W.CASE,
                       uid=1004,gid=1008,runtime=dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1"),
                       arrays_read=False,scientific_execution=False,available_output_bytes=192*1024**2,
                       capacity_reserved=False,resource_ready=True,inputs=list(rows.values()))
            item=dict(node="node003",family=W.CASE,group=group,pilot_bytes=7441)
            c.check_admission(item,deps,facts)
            with self.assertRaisesRegex(RuntimeError,"output space"):
                c.check_admission(item,deps,dict(facts,available_output_bytes=128*1024**2))
            rows["pilot_complete"]["bytes"]-=1
            with self.assertRaisesRegex(RuntimeError,"pilot size"):
                c.check_admission(item,deps,facts)


if __name__=="__main__":
    unittest.main()
