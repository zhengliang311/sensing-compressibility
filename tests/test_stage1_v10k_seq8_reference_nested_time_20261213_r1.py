"""Synthetic S255 lines only; no solver, compiled library or stored runs."""
import unittest

from scripts.revision.stage1_v10k_seq8_reference_nested_time_20261213_r1 import nested_time


MS = 1_000_000
START = {name: (0, 0) for name in ("ks-slice.c", "stsolve.c", "sinvert.c")}


class NestedTiming(unittest.TestCase):
    def test_three_deep_only_direct_spans_reduce_parent(self):
        lines = ["S255 E 522 0", "S255 E 384 2000000", "S255 E 159 4000000",
                 "S255 R 159 4000000 5000000 17000000 0",
                 "S255 R 384 2000000 3000000 19000000 0",
                 "S255 R 522 0 1000000 21000000 0"]
        report = nested_time("setup", lines, wall_ns=23*MS, before=START,
                             after={**START, "ks-slice.c": (4, 0), "sinvert.c": (2, 0)})
        rows = {(r["parent"], r["site"]): r for r in report["by_parent"]}
        for edge, inc, exc in [((None, 522), 20, 4), ((522, 384), 16, 4), ((384, 159), 12, 12)]:
            self.assertEqual(rows[edge]["success_inclusive_ns"], inc*MS)
            self.assertEqual(rows[edge]["success_exclusive_ns"], exc*MS)
        self.assertEqual((report["success_exclusive_ns"], report["unattributed_ns"]), (20*MS, 3*MS))

    def test_success_and_error_at_same_site_not_averaged_or_double_counted(self):
        lines = ["S255 E 522 0", "S255 E 388 2", "S255 R 388 2 3 7 0", "S255 R 522 0 1 8 0",
                 "S255 E 522 9", "S255 E 388 11", "S255 R 388 11 12 14 77", "S255 R 522 9 10 16 77"]
        report = nested_time("setup", lines, wall_ns=20, before=START,
                             after={**START, "ks-slice.c": (8, 0)})
        rows = {r["site"]: r for r in report["by_parent"]}
        self.assertEqual((rows[388]["success_inclusive_ns"], rows[388]["first_ierr"]), (4, 77))
        self.assertEqual((rows[522]["success_exclusive_ns"], rows[522]["failed_exclusive_ns"]), (3, 4))
        self.assertEqual((report["success_exclusive_ns"], report["unattributed_ns"]), (7, 13))
        self.assertEqual(report["outside_traced_calls_ns"], 7)

    def test_unreturned_recursion_and_truncated_record_preserve_last_stack_only(self):
        lines = ["S255 E 1427 1", "S255 E 1427 2", "S255 E 1495 3"]
        report = nested_time("solve", lines)
        self.assertEqual(report["state"], "unreturned")
        self.assertEqual([(r["call_id"], r["parent_id"]) for r in report["last_stack"]],
                         [(1, None), (2, 1), (3, 2)])
        self.assertIsNone(report["unattributed_ns"])
        truncated = nested_time("solve", lines + ["S255 R 1495 3 4"])
        self.assertEqual(truncated["last_stack"], report["last_stack"])
        self.assertEqual(truncated["state"], "invalid")

    def test_missing_records_or_impossible_nesting_do_not_credit_a_success(self):
        for lines in (["S255 E 522 0", "S255 E 388 2", "S255 R 522 0 1 10 0"],
                      ["S255 E 522 0", "S255 E 388 2", "S255 R 388 2 3 7 0", "S255 R 522 0 4 10 0"],
                      ["S255 E 522 0", "S255 R 522 0 1 10 0"]):
            report = nested_time("setup", lines, wall_ns=12, before=START,
                                 after={**START, "ks-slice.c": (4, 0)})
            self.assertEqual((report["state"], report["unattributed_ns"]), ("invalid", 12))
            self.assertIsNone(report["success_exclusive_ns"])
            self.assertEqual(report["by_parent"], [])
