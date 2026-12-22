"""Pure single-coordinate error-workspace candidate; no production entry.

The caller supplies an owned C-order float64 workspace, distinct from truth
and predictions.  Original masking, retained-value substitution, axis-zero
reductions and time-multiplicity matrix products are preserved.  This removes
two concurrent T-by-N error matrices, not all other T-by-N inputs or copies.
"""

from __future__ import annotations

import numpy as np


def one_coordinate_sufficient_statistics(
    workspace: np.ndarray,
    *,
    truth: np.ndarray,
    prediction: np.ndarray,
    observation_mask: np.ndarray,
    retained_nodes: np.ndarray,
    time_multiplicities: np.ndarray,
) -> dict[str, np.ndarray]:
    """Return original per-node point and paired-draw error statistics.

    On return ``workspace`` contains masked, retained-substituted squared
    errors and can be reused for the next coordinate.  Absolute statistics
    are completed before squaring that same buffer; no time chunking or
    change of the original float64 reduction order is introduced.
    """
    if (
        type(workspace) is not np.ndarray
        or workspace.ndim != 2
        or workspace.dtype != np.dtype("<f8")
        or not workspace.flags.owndata
        or not workspace.flags.c_contiguous
        or not workspace.flags.writeable
    ):
        raise ValueError("workspace must be an owned writable C-order float64 matrix")
    if (
        truth.shape != workspace.shape or truth.dtype != np.dtype("<f8")
        or prediction.shape != workspace.shape or prediction.dtype != np.dtype("<f8")
        or observation_mask.shape != workspace.shape
        or observation_mask.dtype != np.dtype("bool")
        or retained_nodes.ndim != 1 or retained_nodes.dtype != np.dtype("<i8")
        or time_multiplicities.ndim != 2
        or time_multiplicities.shape[1] != workspace.shape[0]
        or time_multiplicities.dtype != np.dtype("<i8")
    ):
        raise ValueError("verified coordinate or original draw dimensions differ")
    if np.shares_memory(workspace, truth) or np.shares_memory(workspace, prediction):
        raise ValueError("workspace must not alias truth or prediction")

    np.subtract(prediction, truth, out=workspace)
    np.copyto(workspace, 0.0, where=~observation_mask)
    workspace[:, retained_nodes] = 0.0
    np.abs(workspace, out=workspace)
    full_absolute = np.sum(workspace, axis=0)
    draw_absolute = time_multiplicities @ workspace
    np.square(workspace, out=workspace)
    full_squared = np.sum(workspace, axis=0)
    draw_squared = time_multiplicities @ workspace
    return {
        "full_squared": full_squared,
        "full_absolute": full_absolute,
        "draw_squared": draw_squared,
        "draw_absolute": draw_absolute,
    }
