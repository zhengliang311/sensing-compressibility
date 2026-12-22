"""New in-memory binding to the small retained observation and synthetic traces."""
import json
from pathlib import Path
import unittest

from scripts.revision import stage1_v10k_seq8_reference_sites_20261213_r1 as sites


START = {unit:(0,0) for unit in ("ks-slice.c","stsolve.c","sinvert.c")}


class CallSites(unittest.TestCase):
    def test_retained_statements_bound_once_no_compilation(self):
        path = Path(__file__).resolve().parents[1]/"logs/stage1_v10k_seq8_phase_call_sites_20261213_r1.observed.json"
        observed = json.loads(path.read_text(encoding="utf-8"))
        proposed = sites.design(observed)
        self.assertEqual(len(proposed),21)
        self.assertEqual(set(sites.proposed_preludes()),set(START))
        for key,row in proposed.items():
            text = row["proposed"]
            call = row["match"].split("CHKERRQ")[0]
            self.assertEqual(text.count(call),1)
            self.assertEqual(text.count("<0 || fflush(stdout)!=0) scomp255failed=1;"),2)
            self.assertEqual(text.count("++scomp255attempts"),2)
            self.assertLess(text.index("fflush"),text.index(call))
            self.assertLess(text.index(call),text.index(f"S255 R {key} "))
            self.assertLess(text.index(f"S255 R {key} "),text.index("CHKERRQ(ierr)"))
        item = observed["items"][proposed[388]["path"]]
        item["rows"] = [r for r in item["rows"] if r[0]!=388]
        with self.assertRaisesRegex(ValueError,"missing"):
            sites.design(observed)

    def test_setup_shift_inside_helper_is_not_inertia(self):
        trace = sites.PhaseTrace("setup")
        for line in ("E 522 1","E 384 4","E 159 6","R 159 6 7 16 0","R 384 4 5 17 0",
                     "E 388 20","R 388 20 21 23 0","R 522 1 2 32 0"):
            trace.feed("S255 "+line)
        report = trace.summary(40,before=START,after={**START,"ks-slice.c":(6,0),"sinvert.c":(2,0)})
        self.assertTrue(report["writer_counts_reconciled"])
        self.assertEqual(report["returned_inertia_ns"],2)
        self.assertEqual(report["returned_span_union_ns"],30)
        self.assertEqual(report["outside_traced_calls_ns"],10)
        by_key = {(r["parent"],r["site"]):r for r in report["by_parent"]}
        self.assertEqual(by_key[522,384]["excluding_traced_children_ns"],3)
        self.assertEqual(by_key[384,159]["inclusive_ns"],9)
        with self.assertRaisesRegex(ValueError,"outer"):
            trace.summary(29)

    def test_blocked_child_keeps_stack_not_a_fabricated_duration(self):
        trace = sites.PhaseTrace("solve")
        for line in ("E 1495 10","E 1014 20","E 27 25","R 27 25 27 32 0","E 27 40"):
            trace.feed("S255 "+line)
        report = trace.summary()
        self.assertEqual(report["unmatched_entries"],[dict(site=s,entry_ns=t) for s,t in
                                                       ((1495,10),(1014,20),(27,40))])
        self.assertEqual(report["returned_span_union_ns"],5)
        self.assertIsNone(report["returned_inertia_ns"])
        self.assertIsNone(report["outside_traced_calls_ns"])
        self.assertFalse(report["writer_counts_reconciled"])
        with self.assertRaisesRegex(ValueError,"incomplete"):
            trace.summary(1000)
        with self.assertRaisesRegex(ValueError,"pair"):
            trace.feed("S255 R 27 25 28 50 0")

    def test_recursive_site_error_and_time_containment(self):
        trace = sites.PhaseTrace("solve")
        for line in ("E 1427 1","E 1427 4","R 1427 4 5 9 77"):
            trace.feed("S255 "+line)
        with self.assertRaisesRegex(ValueError,"containment"):
            trace.feed("S255 R 1427 1 6 20 0")
        trace.feed("S255 R 1427 1 2 20 77")
        result = trace.summary(25,before=START,after={**START,"ks-slice.c":(4,0)})
        self.assertEqual(result["failed_returns"],2)
        self.assertEqual(result["returned_span_union_ns"],18)
        self.assertEqual([r["first_ierr"] for r in result["by_parent"]],[77,77])

    def test_unseen_whole_pair_or_sticky_error_prevents_complete_timing(self):
        trace = sites.PhaseTrace("solve")
        for code,t in ((77,10),(45,20)):
            trace.feed(f"S255 E 27 {t}")
            trace.feed(f"S255 R 27 {t} {t+1} {t+2} {code}")
        before = {**START,"stsolve.c":(8,0)}
        for end in (None,(12,1),(14,0)):
            with self.assertRaisesRegex(ValueError,"writer"):
                trace.summary(20,before=before,after={**START,"stsolve.c":end} if end else None)
        result = trace.summary(20,before=before,after={**START,"stsolve.c":(12,0)})
        self.assertEqual(result["by_parent"][0]["first_ierr"],77)
