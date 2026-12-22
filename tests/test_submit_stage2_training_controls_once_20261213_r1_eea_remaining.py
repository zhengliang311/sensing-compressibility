"""Only the 35 new EEA controller coordinates. No compute or scientific data."""
import json
from pathlib import Path
import shlex
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import submit_stage2_training_controls_once_20261213_r1 as c


class EEAControls(unittest.TestCase):
    def test_actual_metadata_and_wire(self):
        w=c.remaining
        binding=c.remaining_binding()
        self.assertEqual(binding["placement"]["direct_aliases"],0)
        self.assertEqual(binding["main"]["task_id"],"t46070")
        self.assertEqual(binding["profile"]["scheduler_task_id"],"t46058")
        self.assertEqual(w.binding(**json.loads(c.compact(binding))),binding)
        with patch.object(c,"remaining_binding",return_value=binding):
            items=[c.descriptor(w,g,"node003") for g in c.GROUPS[w]]
        self.assertEqual(len({x["output"] for x in items}),35)
        self.assertEqual(len({x["signature"] for x in items}),35)
        for item in items:
            g=item["group"]
            arm,k=w.GROUPS[g]
            fixed=w.expected(g,"t99001","node003")
            self.assertEqual((fixed["order_name"],fixed["budget"],fixed["output"]),(arm,k,item["output"]))
            args=shlex.split(item["cmd"])
            self.assertEqual(args[-5:-2],["--shard",g,"--binding"])
            self.assertEqual(json.loads(args[-2]),binding)
            self.assertEqual(args[-1],"--write")
            self.assertLess(len(item["cmd"]),5000)
            self.assertEqual((item["cpu_cores"],item["ram_mb"],item["no_auto_requeue"]),(1,4096,True))

    def test_no_pilot_or_foreign_group(self):
        for w,g in ((c.remaining,c.degree.SHARD),(c.remaining,"random00_10"),
                    (c.remaining,"primary_k0003"),(c.degree,"physical_degree_k0003")):
            with self.assertRaises(ValueError):
                c.descriptor(w,g,"node005")
        read=c.read
        def altered(key):
            record=read(key)
            if key==c.path(c.degree,c.degree.SHARD,"independent"):
                record["task_id"]="t46058"
            return record
        with patch.object(c,"read",side_effect=altered), self.assertRaises(ValueError):
            c.remaining_binding()

    def test_admission_has_two_sources_and_prior_pilot(self):
        w=c.remaining
        inputs=c.dependencies(w)
        self.assertEqual(len(inputs),30)
        self.assertEqual(inputs["pilot_complete"]["path"],str(c.degree.OUTPUT/w.CASE/"complete.json"))
        self.assertEqual([x["name"] for x in c.package(w)[1]],[w.NAME+".py",w.plan.__name__+".py"])
        group="physical_only_QR_k0129"
        source=c.node_source(w,group)
        compile(source,"<eea-remaining-admission>","exec")
        self.assertIn("declared=worker.source_inputs(modules.calibration)",source)
        self.assertIn("target=worker.OUTPUT/case/"+repr(group),source)
        self.assertNotIn("worker.compute(",source)
        self.assertNotIn("read_inputs(",source)
