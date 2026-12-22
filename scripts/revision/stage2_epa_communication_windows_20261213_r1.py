"""Continuous communication loss, candidate design for fixed hourly sample-LMMSE.

Consume one paired daily SSE cell from four_cells.assemble and the aligned
two-view counts. No I/O, approval, fit, resampling, or claim of independence.
"""
import numpy as np


DURATIONS = (1, 7, 28)


def windows(cell, counts, days):
    """All nonwrapping starts, ordered from Jan 1; 365 is a validation identity."""
    if days not in (*DURATIONS, 365) or counts.shape != (365, 2) or counts.dtype.kind not in "iu":
        raise ValueError("expected aligned GMT year, both views and whole-day outage")
    yearly_n = counts.sum(axis=0)
    if np.any(counts < 0) or np.any(counts[:, 1] > counts[:, 0]) or np.any(yearly_n == 0):
        raise ValueError("invalid target counts")

    def rolling(x):
        return np.lib.stride_tricks.sliding_window_view(x, days, axis=0).sum(axis=-1)

    n = rolling(counts)
    local, annual = {}, {}
    for prefix in ("m", "c"):
        normal, fault = (cell[prefix + flag] for flag in ("0", "f"))
        for x in (normal, fault):
            if (x.shape != counts.shape or not np.isfinite(x).all()
                    or np.any(x < 0) or np.any(x[counts == 0] != 0)):
                raise ValueError("daily losses inconsistent with scored targets")
        base, lost = rolling(normal), rolling(fault)
        for flag, total in (("0", base), ("f", lost)):
            local[prefix+flag] = np.divide(total, n, out=np.full(n.shape, np.nan), where=n > 0)
        # Sum the disjoint outside and inside pieces, avoiding cancellation.
        left = np.vstack([np.zeros(2), np.cumsum(normal[:-days], axis=0)])
        right = np.vstack([np.cumsum(normal[days:][::-1], axis=0)[::-1], np.zeros(2)])
        annual[prefix+"0"] = np.broadcast_to(normal.sum(axis=0) / yearly_n, n.shape)
        combined = (left + lost + right) / yearly_n
        annual[prefix+"f"] = np.where(base == lost, annual[prefix+"0"], combined)
    for panel in (local, annual):
        panel["P0"] = panel["c0"] - panel["m0"]
        panel["PF"] = panel["cf"] - panel["mf"]
    local["RF"] = local["PF"] - local["P0"]
    # Use the paired identity: differencing two annual totals can introduce a
    # spurious sign for days with no targets or unchanged squared errors.
    annual["RF"] = np.where(n > 0, local["RF"] * (n / yearly_n), 0.)
    return dict(start_day=np.arange(len(n)), valid_count=n, window_mse=local, annual_mse=annual)
