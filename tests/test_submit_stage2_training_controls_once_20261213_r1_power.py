"""Two new power cases: pin predecessors and check the real local-to-node projection."""
from pathlib import Path
import shlex
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import submit_stage2_training_controls_once_20261213_r1 as c


class PowerInputs(unittest.TestCase):
    def test_distinct_original_outputs_and_visibility(self):
        for key,w,n,module in (("tamu_order",c.tamu_order,14,"order"),("simbench_time",c.sim_time,76,"analysis")):
            with self.subTest(key=key):
                self.assertIs(c.CASES[key],w)
                self.assertEqual(c.GROUPS[w],(w.GROUP,))
                item=c.descriptor(w,w.GROUP,"node003")
                self.assertEqual(item["output"],w.expected("t99999","node003")["output"])
                self.assertEqual(shlex.split(item["cmd"])[-3:],["--case",w.CASE,"--write"])
                self.assertTrue(item["no_auto_requeue"])
                self.assertEqual(c.package(w)[1][1]["name"],getattr(w,module).__name__+".py")
                visibility=c.node_source(w,w.GROUP)
                compile(visibility,key,"exec")
                self.assertIn("adapter=worker."+module,visibility)
                self.assertIn("declared=worker.source_inputs("+("worker.load_modules()" if w is c.sim_time else "")+")",visibility)
                files=c.dependencies(w)
                self.assertEqual(len(set(p["path"] for p in files.values())),n)
                self.assertNotIn("future",c.compact(files).lower())
                self.assertFalse(set(files)&{"model","covariance","bus","branch"})
                if w is c.sim_time:
                    self.assertEqual(item["ram_resource_family"],c.TIME_RAM_FAMILY)
                    args=c.validation_arguments(item)
                    self.assertNotIn("--allow-cpu-training",args)
                    self.assertIn("--no-auto-requeue",args)
                    self.assertEqual(args[args.index("--ram-resource-family")+1],c.TIME_RAM_FAMILY)
                    with self.assertRaisesRegex(RuntimeError,"resource family"):
                        c.match(w,dict(ram_resource_family=c.POINT_RAM_FAMILY,ram_mb=4096),item,"t99999")
                else:
                    self.assertNotIn("ram_resource_family",item)
                    self.assertIn("distance",files)

    def test_no_install_from_unavailable_distances_or_another_curve(self):
        original=c.read
        def changed(p):
            r=original(p)
            if "t46079_topology_independent_acceptance" in str(p):
                return dict(r,topology=dict(r["topology"],path_status="UNAVAILABLE_DISCONNECTED_TARGETS"))
            if "t46076_contrast_main_acceptance" in str(p):
                return dict(r,source_tasks=["t30954","t30954","t46059","t30949","t30930"])
            return r
        with patch.object(c,"read",side_effect=changed),patch.object(c,"save",side_effect=AssertionError), \
                patch.object(c.access,"KeyObservationSession",side_effect=AssertionError):
            for w in (c.tamu_order,c.sim_time):
                with self.subTest(case=w.CASE),self.assertRaisesRegex(ValueError,"accepted "):
                    c.install(w)


if __name__=="__main__":
    unittest.main()
