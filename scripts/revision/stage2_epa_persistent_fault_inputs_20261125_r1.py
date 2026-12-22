"""Pure preparation for fixed-count, whole-window EPA input outages.

No file access, fitting, scoring, scheduler calls or production entry point.
Original truth masks are never changed. Scoring reuses the existing EPA
matched-information routines with the returned surviving retained rows.
"""
from __future__ import annotations

import numpy as np


def failed_count(budget: int, nominal_percent: int) -> int:
    """At-least-requested stress count; callers report count / budget as well."""
    if type(budget) is not int or budget < 1:
        raise ValueError("budget must be a positive original retained count")
    if nominal_percent not in (0, 5, 10, 20, 30):
        raise ValueError("use an original proposed nominal failure percentage")
    return (budget * nominal_percent + 99) // 100


def persistent_fault_design(selected_rows, priority_rows, nominal_percent):
    """Restrict one previously fixed physical priority to a retained set."""
    selected = np.asarray(selected_rows, dtype=np.int64)
    priority = np.asarray(priority_rows, dtype=np.int64)
    if (selected.ndim != 1 or priority.ndim != 1 or not len(selected)
            or len(np.unique(selected)) != len(selected)
            or len(np.unique(priority)) != len(priority)
            or np.any(selected < 0) or np.any(priority < 0)
            or not np.isin(selected, priority).all()):
        raise ValueError("selected rows must be unique members of the fixed priority")
    count = failed_count(len(selected), nominal_percent)
    failed = priority[np.isin(priority, selected)][:count].copy()
    survivors = selected[~np.isin(selected, failed)].copy()
    return dict(failed_rows=failed, surviving_retained_rows=survivors,
                failed_count=count, original_budget=len(selected),
                realized_fraction=count / len(selected),
                normal_result_reuse=(count == 0))


def persistent_input_availability(raw_truth_mask, failed_rows):
    """Create a decoder input mask; keep the raw-valid scoring mask intact."""
    mask = np.asarray(raw_truth_mask)
    failed = np.asarray(failed_rows, dtype=np.int64)
    if (mask.ndim != 2 or mask.dtype != np.bool_ or failed.ndim != 1
            or len(np.unique(failed)) != len(failed)
            or np.any(failed < 0) or np.any(failed >= mask.shape[1])):
        raise ValueError("outage rows must belong to the original boolean site mask")
    available = mask.copy()
    available[:, failed] = False
    return available
