"""New training-support branch and preservation of the two already-submitted identities."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import submit_stage2_training_controls_once_20261213_r1 as c
import stage2_webtris_raw_training_mean_20261111_r1 as raw


class M25Controller(unittest.TestCase):
    def test_raw_source_and_training_support_only(self):
        w=c.m25
        inputs=dict(c.dependencies(w))
        self.assertEqual(len(inputs),12)
        source=inputs.pop("raw_source")
        self.assertEqual(source["path"],str(w.support.RAW_SOURCE))
        self.assertEqual(inputs,w.support.source_inputs(raw))
        self.assertEqual(c.package(w)[1][1]["name"],w.support.__name__+".py")
        desc=c.descriptor(w,"support","node003")
        wanted=w.expected("t99000","node003")
        self.assertEqual(desc["output"],wanted["output"])
        self.assertEqual(desc["signature"],"sensing-compressibility/"+w.NAME+"/webtris_l0/support")
        self.assertTrue(desc["cmd"].endswith(w.NAME+".py --write"))
        self.assertFalse(wanted["validation_or_future_read"])
        probe=c.node_source(w,"support")
        compile(probe,"<m25-admission>","exec")
        self.assertIn("adapter=worker.support",probe)
        self.assertIn("worker.load_modules()",probe)
        self.assertNotIn("worker.run(",probe)
        self.assertNotIn("adapter=worker.sim",probe)

    def test_groups_and_review_names_are_distinct(self):
        for case,unexpected in ((c.m25,"deterministic"),(c.m25,"placement"),(c.eea,"support"),(c.simbench,"support")):
            with self.assertRaises(ValueError):
                c.descriptor(case,unexpected,"node003")
        self.assertEqual(c.algorithm(c.eea).__name__,"stage2_eea_cross_placement_patterns_20261213_r1")
        self.assertEqual(c.algorithm(c.simbench).__name__,c.simbench.ALGORITHM)
        self.assertEqual(c.algorithm(c.m25).__name__,"stage2_webtris_m25_training_support_20261213_r1")
