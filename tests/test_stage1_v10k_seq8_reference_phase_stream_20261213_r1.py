"""New synthetic two-phase composition checks; no PETSc or SLEPc."""
import io
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts.revision import stage1_v10k_seq8_reference_observables_20261213_r1 as obs
from scripts.revision.stage1_v10k_seq8_reference_phase_stream_20261213_r1 import phase_stream


def snapshot(count):
    return {"ks-slice.c": (count, 0), "sinvert.c": (0, 0), "stsolve.c": (0, 0)}


WRITERS = {"setup": (snapshot(0), snapshot(2)), "solve": (snapshot(2), snapshot(4))}


def synthetic():
    stream = io.StringIO()
    events = dict.fromkeys(obs.EVENTS, SimpleNamespace(getPerfInfo=lambda: {"count": 6, "time": 3.}))
    with patch.object(obs.time, "monotonic_ns", side_effect=[1, 21, 25, 55]):
        obs.record_phase("setup", lambda: stream.write("S255 E 388 2\nS255 R 388 2 4 17 0\n"), events, stream)
        obs.record_phase("solve", lambda: stream.write("S255 E 388 27\nS255 R 388 27 30 32 0\n"), events, stream)
    return stream.getvalue().splitlines(keepends=True)


class PhaseStream(unittest.TestCase):
    def test_same_site_is_not_merged_across_brackets(self):
        out = phase_stream(iter(synthetic()), writers=WRITERS)
        self.assertEqual(out["state"], "reconciled")
        self.assertEqual([(r["wall_ns"], r["success_exclusive_ns"], r["unattributed_ns"])
                          for r in out["phases"].values()], [(20, 13, 7), (30, 2, 28)])

    def test_inclusive_counters_do_not_replace_independent_writer_status(self):
        out = phase_stream(synthetic())
        self.assertEqual(out["state"], "unverified")
        for r in out["phases"].values():
            self.assertIsNone(r["success_exclusive_ns"])
            self.assertEqual(r["unattributed_ns"], r["wall_ns"])
        reset = dict(WRITERS, solve=WRITERS["setup"])
        out = phase_stream(synthetic(), writers=reset)
        self.assertEqual(out["state"], "invalid")
        self.assertIsNone(out["phases"]["solve"]["success_exclusive_ns"])

    def test_interruption_keeps_only_the_last_complete_entry(self):
        def interrupted():
            yield from synthetic()[:6]
            yield "S255 E 27 31\n"
            raise EOFError
        for stream in (interrupted(), synthetic()[:6]+["S255 E 27 31\n", "S255 R 27 31 32 37 0"]):
            out = phase_stream(stream, writers={"setup":WRITERS["setup"]})
            self.assertEqual(out["state"], "incomplete")
            self.assertEqual(out["phases"]["setup"]["success_exclusive_ns"], 13)
            solve = out["phases"]["solve"]
            self.assertEqual([(r["site"], r["parent_id"]) for r in solve["last_stack"]], [(388,None),(27,1)])
            self.assertIsNone(solve["unattributed_ns"])

    def test_crossed_phase_marker_and_reversed_clock_do_not_assign_time(self):
        lines = synthetic()
        out = phase_stream(lines[:2]+lines[4:], writers=WRITERS)
        self.assertEqual(out["state"], "invalid")
        self.assertNotIn("solve", out["phases"])
        self.assertEqual(out["phases"]["setup"]["last_stack"][0]["site"], 388)
        out = phase_stream(lines[:5]+lines[1:3]+lines[-1:], writers=WRITERS)
        self.assertEqual(out["state"], "invalid")
        self.assertEqual(out["phases"]["solve"]["last_stack"], [])
        self.assertIsNone(out["phases"]["solve"]["success_exclusive_ns"])
