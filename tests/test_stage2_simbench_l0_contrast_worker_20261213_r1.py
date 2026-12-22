"""Synthetic payload only; no worker entry, installed snapshots or server data."""
import json
from pathlib import Path, PurePosixPath
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_stage2_simbench_l0_degree_contrasts_20261213_r1 import inputs, worker as degree
import stage2_simbench_l0_contrast_worker_20261213_r1 as w


def report():
    synthetic = w.contrast.compare(degree,*inputs())
    return dict(w.expected("t90001","node003"),**synthetic,elapsed_seconds=.2,peak_rss_kib=8192)


class SimBenchContrastWorker(unittest.TestCase):
    def test_installed_declarations_and_new_identity(self):
        files = w.source_inputs()
        self.assertEqual(len(files),6)
        for role,name,size in (("primary_complete",degree.degree.SERVICE,26558),
                               ("degree_complete",degree.NAME,27203),
                               ("placement_orders",degree.degree.PLACEMENT,38748)):
            filename = "complete.json" if role.endswith("_complete") else "placement_orders.json"
            self.assertEqual(files[role],dict(path=str(degree.ROOT/"data"/name/degree.CASE/filename),
                                              max_bytes=size,existing_observed_size=size))
        self.assertEqual(files["degree_prefixes"],
                         dict(path=str(degree.OUTPUT/degree.CASE/"degree_prefixes.json"),max_bytes=262144))
        for role,module in (("degree_source",degree),("binding_source",degree.degree)):
            self.assertEqual(PurePosixPath(files[role]["path"]),degree.SNAPSHOT/(module.__name__+".py"))
        for task in ("t30954","t46059","t46071"):
            with self.assertRaisesRegex(ValueError,"new contrast"):
                w.expected(task,"node001")

    def test_compact_round_trip_with_both_directions(self):
        body=(json.dumps(report(),sort_keys=True,allow_nan=False,separators=(",",":"))+"\n").encode()
        self.assertLessEqual(len(body),32768)
        saved=json.loads(body)
        w.check_counts(saved)
        self.assertEqual([r["position_gain_mse"] for r in saved["primary_views"][::2][:3]],[0,-3,5])
        self.assertEqual((saved["degree_task"],saved["degree_node"]),("t46071","node005"))
        self.assertFalse(saved["scientific_acceptance"])

    def test_collection_rejects_missing_view_alias_change_or_paired_dynamic(self):
        source=report()
        pairs=source["primary_views"]
        pairs[0]["position_gain_mse"]=1.
        with self.assertRaisesRegex(ValueError,"alias"):
            w.check_counts(source)
        pairs[0]["position_gain_mse"]=0.
        source["dynamic_unretained_descriptive_only"][2]["position_gain_mse"]=0.
        with self.assertRaisesRegex(ValueError,"unpaired"):
            w.check_counts(source)
        pairs.pop()
        with self.assertRaisesRegex(ValueError,"coordinates"):
            w.check_counts(source)
