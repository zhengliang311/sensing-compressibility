"""First EEA degree calibration: local metadata contracts, no node or training reads."""
import json
from pathlib import Path
import shlex
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import submit_stage2_training_controls_once_20261213_r1 as c


class DegreeController(unittest.TestCase):
    def test_original_binding_to_single_pilot(self):
        w=c.degree
        item=c.descriptor(w,w.SHARD,"node003")
        args=shlex.split(item["cmd"])
        self.assertEqual(args[-5:-2],["--case","eea_calibration","--binding"])
        self.assertEqual(args[-1],"--write")
        binding=json.loads(args[-2])
        self.assertEqual(w.binding(**binding),binding)
        self.assertEqual(item["output"],w.expected("t99000","node003")["output"])
        self.assertEqual(item["family"],"eea_l0")
        self.assertTrue(item["signature"].endswith("/eea_l0/physical_degree_k0052"))
        self.assertEqual([item[k] for k in ("cpu_cores","ram_mb","no_auto_requeue")],[1,4096,True])
        self.assertLess(len(item["cmd"]),4096)
        for case,shard in ((c.eea,w.SHARD),(w,"deterministic"),(w,"physical_degree_k0053")):
            with self.assertRaises(ValueError):
                c.descriptor(case,shard,"node003")

    def test_wrong_original_does_not_release(self):
        w=c.degree
        read=c.read
        def wrong(path):
            obj=read(path)
            if path==c.path(c.eea,"deterministic","independent"):
                obj["task_id"]="t46049"
            return obj
        with patch.object(c,"read",side_effect=wrong), self.assertRaises(ValueError):
            c.descriptor(w,w.SHARD,"node003")

    def test_node_imports_and_predecessors(self):
        w=c.degree
        inputs=c.dependencies(w)
        self.assertEqual(len(inputs),27)
        self.assertEqual(inputs["profile_complete"]["path"],str(c.eea.OUTPUT/w.CASE/"deterministic"/"complete.json"))
        self.assertEqual([r["name"] for r in c.package(w)[1]],[w.NAME+".py",w.calibration.NAME+".py"])
        source=c.node_source(w,w.SHARD)
        compile(source,"<eea-degree-admission>","exec")
        self.assertIn("declared=adapter.source_inputs(modules.calibration)",source)
        self.assertNotIn("compute(",source)
        self.assertNotIn("read_inputs(",source)
        self.assertIn("target=worker.OUTPUT/case\n",source)
