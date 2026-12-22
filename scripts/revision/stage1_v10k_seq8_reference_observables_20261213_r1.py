"""Observables for the fixed 255-site Dirichlet reference, not a solver or launcher."""
import json
import math
import time


N = 255
MODES = range(65, 97)
EVENTS = ("MatSolve", "MatCholeskyFctr", "MatCholFctrSym", "MatCholFctrNum",
          "PCSetUp", "PCApply", "KSPSetUp", "KSPSolve")


def eigenvalue(k):
    return 2.0 - 2.0 * math.cos(k * math.pi / (N + 1))


def interval():
    return tuple((eigenvalue(k) + eigenvalue(k + 1)) / 2 for k in (64, 96))


def solution_summary(eps, SLEPc, vector):
    """Read the solved EPS with the caller's work vector, as in the original solver."""
    reason = int(eps.getConvergedReason())
    count = int(eps.getConverged())
    out = dict(reason=reason, iterations=int(eps.getIterationNumber()), count=count,
               expected_count=len(MODES), spectral_quality=False)
    if reason <= 0 or count != len(MODES):
        return dict(out, failure="convergence_or_count")

    # Keep the original index with the two scalar getters, even if the slice is unsorted.
    pairs = []
    for i in range(count):
        z = complex(eps.getEigenpair(i, vector))
        error = float(eps.computeError(i, SLEPc.EPS.ErrorType.RELATIVE))
        if z.imag != 0 or not math.isfinite(z.real) or not math.isfinite(error) or error < 0:
            return dict(out, failure="invalid_real_pair", original_index=i)
        pairs.append((z.real, i, error))
    pairs.sort()
    lo, hi = interval()
    left = pairs[0][0] - lo
    right = hi - pairs[-1][0]
    diffs = [abs(pair[0] - eigenvalue(k)) for k, pair in zip(MODES, pairs)]
    bad = [k for k, d, (_, _, e) in zip(MODES, diffs, pairs) if d > 1e-8 or e > 1e-7]
    increasing = all(a[0] < b[0] for a, b in zip(pairs, pairs[1:]))
    return dict(out, interval=[lo, hi], endpoint_gaps=[left, right],
                max_spectral_error=max(diffs), max_relative_residual=max(p[2] for p in pairs),
                failed_expected_indices=bad, strictly_increasing=increasing,
                ordered_pairs=[[k, i, x, e] for k, (x, i, e) in zip(MODES, pairs)],
                spectral_quality=not bad and increasing and min(left, right) > 1e-8)


def counters(events):
    snapshot = {}
    for name in EVENTS:
        info = events[name].getPerfInfo()
        n, elapsed = info["count"], float(info["time"])
        if n < 0 or int(n) != n or elapsed < 0 or not math.isfinite(elapsed):
            raise ValueError("invalid PETSc statistics: " + name)
        snapshot[name] = (int(n), elapsed)
    return snapshot


def record_phase(phase, operation, events, stream):
    """One setup or solve. The flushed entry survives an interrupted call; no invented exit."""
    if phase not in ("setup", "solve"):
        raise ValueError("reference phase")
    before = counters(events)
    print(json.dumps(dict(phase=phase, state="enter", cumulative=before)),
          file=stream, flush=True)
    start = time.monotonic_ns()
    operation()
    wall = (time.monotonic_ns() - start) / 1e9
    after = counters(events)
    inclusive = {}
    for name in EVENTS:
        calls = after[name][0] - before[name][0]
        elapsed = after[name][1] - before[name][1]
        if calls < 0 or elapsed < 0:
            raise ValueError("PETSc counter reset: " + name)
        inclusive[name] = dict(calls=calls, seconds=elapsed)
    # KSPSolve, PCApply and MatSolve can be nested. A difference is not outer-iteration time.
    report = dict(phase=phase, state="returned", wall_seconds=wall,
                  inclusive=inclusive, independent_inertia_seconds=None)
    print(json.dumps(report), file=stream, flush=True)
    return report
