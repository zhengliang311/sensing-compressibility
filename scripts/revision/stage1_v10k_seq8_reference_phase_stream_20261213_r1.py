"""In-memory prototype for one serial 255-site setup then solve trace.

Only newline-terminated record_phase markers and S255 records belong here.
Independent writer snapshots, if actually available, are supplied by phase as
(before, after) mappings of translation unit to (attempts, failed). Cumulative
PETSc counts never substitute for them. No executable, clock or I/O is used.
"""
import json
from math import isfinite

from scripts.revision.stage1_v10k_seq8_reference_nested_time_20261213_r1 import nested_time
from scripts.revision.stage1_v10k_seq8_reference_observables_20261213_r1 import EVENTS


def _marker(line, phase, state):
    try:
        record = json.loads(line)
    except ValueError:
        return None
    if not isinstance(record, dict) or (record.get("phase"), record.get("state")) != (phase, state):
        return None
    table = record.get("cumulative" if state == "enter" else "inclusive")
    if not isinstance(table, dict) or set(table) != set(EVENTS):
        return None
    if state == "returned":
        seconds = record.get("wall_seconds")
        if type(seconds) not in (int, float) or not isfinite(seconds) or seconds < 0:
            return None
    return record


def phase_stream(lines, *, writers=None):
    """Consume ordered lines once. Stop on an ambiguous boundary, retaining the valid prefix."""
    stream = iter(lines)
    phases = {}
    last_ns = -1
    previous_after = None

    def read():
        try:
            return next(stream, None)
        except (EOFError, OSError):
            return ""

    def result(state, reason=None):
        return dict(state=state, reason=reason, phases=phases)

    for phase in ("setup", "solve"):
        line = read()
        if not line or not line.endswith("\n"):
            return result("incomplete", "missing complete "+phase+" entry")
        if _marker(line, phase, "enter") is None:
            return result("invalid", "expected "+phase+" entry")
        wall = problem = None

        def events():
            nonlocal wall, problem, last_ns
            while True:
                line = read()
                if not line or not line.endswith("\n"):
                    problem = ("incomplete", "missing complete "+phase+" return")
                    return
                if not line.startswith("S255 "):
                    marker = _marker(line, phase, "returned")
                    if marker is None:
                        problem = ("invalid", "expected "+phase+" return")
                    else:
                        wall = round(marker["wall_seconds"] * 1_000_000_000)
                    return
                fields = line.split()
                if len(fields) == 4 and fields[1] == "E" and fields[3].isdigit() and int(fields[3]) < last_ns:
                    problem = ("invalid", "nonmonotone entry clock")
                    return
                yield line
                # The reducer resumes this iterator only after accepting the record.
                last_ns = int(fields[3] if fields[1] == "E" else fields[5])

        def finish():
            nonlocal previous_after, problem
            before, after = (writers or {}).get(phase, (None, None))
            if previous_after is not None and before is not None and before != previous_after:
                problem = problem or ("invalid", "writer statuses disagree across phases")
                return wall, None, None
            previous_after = after
            return wall, before, after

        report = nested_time(phase, events(), finish=finish)
        phases[phase] = dict(report, wall_ns=wall)
        if problem:
            return result(*problem)
        if wall is None or report["state"] in ("invalid", "unreturned"):
            return result("invalid", report.get("reason") or "invalid "+phase+" return")
    if read() is not None:
        return result("invalid", "unexpected record after solve")
    return result("reconciled" if all(r["state"] == "reconciled" for r in phases.values()) else "unverified")
