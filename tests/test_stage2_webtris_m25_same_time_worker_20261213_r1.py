"""Synthetic input declarations and compact diagnostic handoff only."""
import json
from pathlib import Path
import sys
import unittest

from scripts.revision import stage2_webtris_m25_same_time_worker_20261213_r1 as w
from scripts.revision import stage2_webtris_m25_training_gain_worker_20261213_r1 as original
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_stage2_webtris_m25_same_time_20261213_r1 import fixture


class SameTimeWorker(unittest.TestCase):
    def test_exact_source_and_only_required_detail(self):
        src = w.source_inputs()
        self.assertEqual(len(src),97)
        self.assertEqual(src["complete"]["existing_observed_size"],15988)
        for k in original.BUDGETS:
            for key in original.DETAIL[:-1]:
                path = original.OUTPUT/original.CASE/f"k{k:04d}"/(key+".npy")
                self.assertEqual(src[f"{k}_{key}"]["path"],str(path))
            self.assertNotIn(f"{k}_fitted_volume",src)
        with self.assertRaisesRegex(ValueError,"new M25"):
            w.expected("t46075","node002")

    def test_producer_contract_and_wrong_source(self):
        base = original.expected("t46075","node002")
        w.bind(base)
        for change in (dict(node="node003"),dict(validation_or_future_read=True),dict(contribution_unit="volume")):
            with self.assertRaisesRegex(ValueError,"identity"):
                w.bind(dict(base,**change))

    def test_signed_and_pooled_ties_survive_handoff(self):
        summary,arrays = w.analysis.compare(*fixture())
        report = dict(w.expected("t90001","node003"),**summary)
        wire = json.dumps(report,allow_nan=False,separators=(",",":"))
        self.assertLess(len(wire),32768)
        w.check_counts(json.loads(wire))
        self.assertEqual(arrays["ties"].shape,(report["tie_count"],4))
        self.assertEqual(arrays["focus_term_differences"].shape,(2,4032,4))
        self.assertEqual(arrays["closure_residual"].shape,(16,4032))
        report["focus_changes"][0][3]+=1
        with self.assertRaisesRegex(ValueError,"ownership"):
            w.check_counts(report)
        report["focus_changes"][0][3]-=1
        row = next(r for r in report["cells"] if r[:2]==[492,0])
        row[2]+=1
        row[4]-=1
        with self.assertRaisesRegex(ValueError,"pooled"):
            w.check_counts(report)
