"""Short local Python pipe only: no PETSc, native hooks, matrices or solver."""
import json
import os
import subprocess
import sys
from threading import Timer
from time import monotonic_ns
import unittest

from scripts.revision.stage1_v10k_seq8_reference_observables_20261213_r1 import EVENTS, record_phase
from scripts.revision.stage1_v10k_seq8_reference_phase_stream_20261213_r1 import phase_stream


def emit(mode):
    class EmptyEvent:
        def getPerfInfo(self):
            return {"count": 0, "time": 0.0}

    counts = {key: [0, 0] for key in ("ks-slice.c", "sinvert.c", "stsolve.c")}

    def write(unit, *fields):
        counts[unit][0] += 1
        print("S255", *fields, flush=True)

    def nested(outer, inner, unit):
        entry = monotonic_ns()
        write("ks-slice.c", "E", outer, entry)
        start = monotonic_ns()
        sub = monotonic_ns()
        write(unit, "E", inner, sub)
        if mode == "interrupt" and phase == "solve":
            # Only an acknowledgement of this exact live entry permits abnormal exit.
            os._exit(19 if sys.stdin.readline().strip() == str(sub) else 20)
        write(unit, "R", inner, sub, monotonic_ns(), monotonic_ns(), 0)
        write("ks-slice.c", "R", outer, entry, start, monotonic_ns(), 0)
        if mode != "missing" or phase != "solve":
            print("STATUS", json.dumps([phase, before, counts]), flush=True)

    for phase, pair in (("setup", (519, 125, "sinvert.c")), ("solve", (1014, 23, "stsolve.c"))):
        before = {key: value[:] for key, value in counts.items()}
        record_phase(phase, lambda: nested(*pair), {k: EmptyEvent() for k in EVENTS}, sys.stdout)


class LivePhasePipe(unittest.TestCase):
    def observe(self, mode):
        writers = {}
        command = [sys.executable, "-B", "-c",
                   f"from {__name__} import emit; emit({mode!r})"]
        with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as child:
            def records():
                for line in child.stdout:
                    if line.startswith("STATUS "):
                        phase, before, after = json.loads(line[7:])
                        writers[phase] = before, after
                        continue
                    yield line
                    # The reducer requests the next line only after accepting this entry.
                    if mode == "interrupt" and line.startswith("S255 E 23 "):
                        self.assertIsNone(child.poll())
                        print(line.split()[-1], file=child.stdin, flush=True)

            limit = Timer(5, child.kill)
            limit.start()
            try:
                report = phase_stream(records(), writers=writers)
                self.assertEqual(child.wait(timeout=2), 19 if mode == "interrupt" else 0)
            finally:
                limit.cancel()
        self.assertEqual(report["phases"]["setup"]["state"], "reconciled")
        return report, report["phases"]["solve"]

    def test_both_status_snapshots_delivered(self):
        report, solve = self.observe("normal")
        self.assertEqual(report["state"], "reconciled")
        self.assertEqual(solve["success_exclusive_ns"] + solve["unattributed_ns"], solve["wall_ns"])
        self.assertEqual({r["site"] for r in solve["by_parent"]}, {1014, 23})

    def test_missing_snapshot_preserves_wall_only(self):
        report, solve = self.observe("missing")
        self.assertEqual(report["state"], "unverified")
        self.assertIsNone(solve["success_exclusive_ns"])
        self.assertEqual(solve["unattributed_ns"], solve["wall_ns"])

    def test_live_entry_acknowledged_before_abnormal_exit(self):
        report, solve = self.observe("interrupt")
        self.assertEqual((report["state"], solve["state"]), ("incomplete", "unreturned"))
        self.assertEqual([(r["site"], r["parent_id"]) for r in solve["last_stack"]], [(1014, None), (23, 1)])
        self.assertIsNone(solve["wall_ns"])
        self.assertIsNone(solve["success_exclusive_ns"])
        self.assertIsNone(solve["unattributed_ns"])
