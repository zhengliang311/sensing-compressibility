"""M25 gain only: metadata inputs and assembled command, no production call."""
from pathlib import Path
import shlex
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import submit_stage2_training_controls_once_20261213_r1 as c

W=c.m25_gain


class M25Gain(unittest.TestCase):
    def test_original_dispatch_contract(self):
        desc=c.descriptor(W,"training_gain","node002")
        args=shlex.split(desc["cmd"])
        self.assertEqual(args[-3:],["--case","webtris_l0","--write"])
        self.assertEqual(desc["output"],W.expected("t99002","node002")["output"])
        self.assertEqual(desc["signature"],"sensing-compressibility/"+W.NAME+"/webtris_l0/training_gain")
        self.assertEqual((desc["cpu_cores"],desc["ram_mb"],desc["no_auto_requeue"]),(1,4096,True))
        self.assertEqual([x["name"] for x in c.package(W)[1]],[W.NAME+".py",W.gain.__name__+".py"])
        for w,g in ((W,"support"),(c.m25,"training_gain"),(c.remaining,"training_gain")):
            with self.assertRaises(ValueError):
                c.descriptor(w,g,"node003")

    def test_only_original_fit_and_train_support(self):
        inputs=c.dependencies(W)
        self.assertEqual(len(inputs),23)
        self.assertEqual(inputs["profile_complete"]["path"],str(c.m25.OUTPUT/W.CASE/"complete.json"))
        self.assertEqual(inputs["profile_complete"]["existing_observed_size"],8484)
        self.assertEqual(inputs["fit_complete"]["existing_observed_size"],6502)
        self.assertEqual({k for k in inputs if k.endswith("_source")},set(W.SOURCES))
        self.assertEqual(sum(W.gain.COST),1098)
        self.assertTrue(all("validation" not in row["path"] and "future" not in row["path"]
                            for key,row in inputs.items() if key not in W.SOURCES))
        source=c.node_source(W,"training_gain")
        compile(source,"<gain-admission>","exec")
        self.assertIn("declared=worker.source_inputs(support,raw)",source)
        self.assertNotIn("worker.publish(",source)
        self.assertNotIn("np.load(",source)

    def test_wrong_fit_or_coverage_is_held(self):
        read=c.read
        for stale in ("fit","support"):
            def changed(path):
                value=read(path)
                if stale=="fit" and "terminal_independent_qualification" in str(path):
                    next(r for r in value["cases"] if r["case"]==W.CASE)["task_id"]="t30922"
                if stale=="support" and path==c.path(c.m25,"support","independent"):
                    value["nonempty_patterns_by_budget"][-1]-=1
                return value
            with patch.object(c,"read",side_effect=changed), self.assertRaises(ValueError):
                c.require_gain_inputs()
