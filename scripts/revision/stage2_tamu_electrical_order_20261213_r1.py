"""TAMU load L0 electrical coverage, conditional on accepted full paths and IDs.

Use the target matrix on the original t10578 row axis, and the t30932
partition already bound by the topology worker. The caller checks that the
distance artifact is available and belongs to those IDs. No I/O or selection
of a budget. The same order supplies every feasible prefix.
"""
import numpy as np


def electrical_order(target_distances, target_ids, candidate_rows, fixed_sentinel_rows):
    """Return (original rows, BUS_I IDs) in candidate medoid/farthest-first order."""
    n = 1125
    for axis, size in ((target_ids,n),(candidate_rows,1012),(fixed_sentinel_rows,113)):
        if axis.shape!=(size,) or axis.dtype!=np.int64:
            raise ValueError("wrong TAMU physical axis or partition size")
    if (not np.all(target_ids[1:]>target_ids[:-1])
            or not np.array_equal(np.sort(np.r_[candidate_rows,fixed_sentinel_rows]),np.arange(n))):
        raise ValueError("original BUS_I order or disjoint candidate partition differs")
    if (target_distances is None or target_distances.shape!=(n,n) or target_distances.dtype!=np.float64
            or not np.isfinite(target_distances).all() or np.any(target_distances<0)
            or np.any(np.diag(target_distances)) or np.count_nonzero(target_distances)!=n*(n-1)):
        raise ValueError("complete reachable TAMU target distances required")

    # The EPA coverage_order starts with geographic coordinates. Here only the
    # endpoint set is restricted: intermediate buses in the original paths stay.
    rows = np.sort(candidate_rows)
    distances = target_distances[np.ix_(rows,rows)]
    pick = int(np.argmin(distances.sum(axis=1)))
    order = np.empty_like(rows)
    remaining = np.ones(len(rows),dtype=bool)
    nearest = distances[:,pick].copy()
    for i in range(len(rows)):
        if i:
            available = np.flatnonzero(remaining)
            # First exact maximum in ascending original row order.
            pick = available[np.argmax(nearest[available])]
            np.minimum(nearest,distances[:,pick],out=nearest)
        order[i] = rows[pick]
        remaining[pick] = False
    return order,target_ids[order]
