"""Separate successful and failed call time in one serial S255 reference phase.

Input is the ordered, phase-specific S255 stream, not PETSc counter deltas.
Only a reconciled phase assigns wall time. A call's residual includes tracing
and uninstrumented work; a site is not a backend, shift ID or iteration number.
"""
from scripts.revision.stage1_v10k_seq8_reference_sites_20261213_r1 import PhaseTrace


def nested_time(phase, lines, *, wall_ns=None, before=None, after=None, finish=None):
    """Reduce without retaining the stream. Entry ordinals are local to this phase.

    PhaseTrace enforces LIFO and monotonic containment: immediate sibling
    intervals cannot overlap, so their sum is their union. Its per-edge totals
    include errors. Split off those intervals before crediting successful calls.
    For a live iterator finish() supplies the bracket only after its last line.
    """
    trace = PhaseTrace(phase)
    errors = {}
    serial = 0
    first = None

    def incomplete(state, reason):
        # This is the stack at the last valid record, not evidence that any
        # later return did or did not occur. Never extend a span to a timeout.
        stack = [dict(call_id=r["call_id"], parent_id=r["parent_id"],
                      site=r["site"], entry_ns=r["entry_ns"]) for r in trace.pending]
        return dict(phase=phase, state=state, reason=reason, last_stack=stack,
                    success_exclusive_ns=None, unattributed_ns=wall_ns, by_parent=[])

    for line in lines:
        frame = trace.pending[-1] if trace.pending else None
        depth = len(trace.pending)
        try:
            trace.feed(line)
        except ValueError as exc:
            return incomplete("invalid", str(exc))
        if len(trace.pending) > depth:
            serial += 1
            trace.pending[-1].update(call_id=serial, parent_id=frame["call_id"] if frame else None)
            if first is None:
                first = trace.last_ns
        else:
            start, stop, ierr = map(int, line.split()[-3:])
            if ierr:
                edge = (trace.pending[-1]["site"] if trace.pending else None, frame["site"])
                failed = errors.setdefault(edge, [0, 0])
                failed[0] += stop - start
                failed[1] += stop - start - frame["child_ns"]

    if finish is not None:
        wall_ns, before, after = finish()
    if trace.pending:
        return incomplete("unreturned", "no matching return observed")
    if wall_ns is None:
        return incomplete("unverified", "no enclosing phase duration")
    if first is not None and trace.last_ns - first > wall_ns:
        return incomplete("invalid", "visible span exceeds enclosing wall")
    if finish is not None and (before is None or after is None):
        return incomplete("unverified", "missing independent writer status")
    try:
        summary = trace.summary(wall_ns, before=before, after=after)
    except ValueError as exc:
        return incomplete("invalid", str(exc))

    rows = []
    for r in summary["by_parent"]:
        inc, exc = errors.get((r["parent"], r["site"]), (0, 0))
        rows.append(dict(parent=r["parent"], site=r["site"],
                         successes=r["returned"] - r["failures"],
                         success_inclusive_ns=r["inclusive_ns"] - inc,
                         success_exclusive_ns=r["excluding_traced_children_ns"] - exc,
                         failures=r["failures"], first_ierr=r["first_ierr"],
                         failed_inclusive_ns=inc, failed_exclusive_ns=exc))
    success = sum(r["success_exclusive_ns"] for r in rows)
    # Failed residuals and time outside all visible calls remain unattributed.
    return dict(phase=phase, state="reconciled", by_parent=rows, last_stack=[],
                success_exclusive_ns=success, unattributed_ns=wall_ns - success,
                outside_traced_calls_ns=summary["outside_traced_calls_ns"])
