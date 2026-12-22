"""M25 original row-pair projection. No execution of stored commands."""
from pathlib import Path
import shlex
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import submit_stage2_training_controls_once_20261213_r1 as c

w=c.m25_time


class M25Rows(unittest.TestCase):
    def test_accepted_training_only_projection(self):
        self.assertIs(c.CASES["m25_time"],w)
        self.assertEqual(c.GROUPS[w],("same_time",))
        item=c.descriptor(w,w.GROUP,"node001")
        self.assertEqual(item["output"],w.expected("t99999","node001")["output"])
        self.assertTrue(item["no_auto_requeue"])
        self.assertEqual(shlex.split(item["cmd"])[-3:],["--case",w.CASE,"--write"])
        self.assertEqual(c.package(w)[1][1]["name"],w.analysis.__name__+".py")
        projected=c.node_source(w,w.GROUP)
        compile(projected,"m25_time","exec")
        self.assertIn("adapter=worker.analysis",projected)
        self.assertNotIn("worker.load_modules()",projected)
        files=c.dependencies(w)
        self.assertEqual(len(files),97)
        self.assertEqual({v["path"] for v in files.values()},
                         {str(w.ORIGINAL/"complete.json")}|{str(w.ORIGINAL/f"k{k:04d}"/(r+".npy"))
                                                            for r in w.analysis.ROLES for k in w.analysis.BUDGETS})

    def test_no_diagnostics_from_incomplete_parent(self):
        original=c.read
        def changed(p):
            r=original(p)
            if "t46075_gain_independent_acceptance" in str(p):
                return dict(r,budget_weeks=95)
            return r
        with patch.object(c,"read",side_effect=changed),patch.object(c,"save",side_effect=AssertionError), \
             patch.object(c.access,"KeyObservationSession",side_effect=AssertionError),self.assertRaisesRegex(ValueError,"both t46075"):
            c.install(w)


if __name__=="__main__":
    unittest.main()
