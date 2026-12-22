"""One M25 training-internal fold and retained prefix, with no truth input.

The caller binds the fold's own fitted assets and station order. model_input
is the full-axis, causally filled log1p signal minus the fold's observed log
centre; observed is the raw mask, not the availability of filled values.
"""
from types import SimpleNamespace

import numpy as np


def predict(core, mean, covariance, center, model_input, observed, retained_rows, *, rcond):
    """Return the exact exponent argument and the original-unit prediction."""
    n = len(mean)
    prefix = np.asarray(retained_rows)
    if (mean.shape != (n,) or covariance.shape != (n, n) or center.shape != (n,)
            or any(a.dtype != np.float64 or not np.isfinite(a).all() for a in (mean, covariance, center))
            or not np.isfinite(rcond) or rcond < core.COVARIANCE_RCOND_LOWER_BOUND_MIN):
        raise ValueError("invalid fold-specific M25 fit")
    if (model_input.ndim != 2 or not len(model_input) or model_input.shape[1] != n
            or observed.shape != model_input.shape or prefix.ndim != 1 or prefix.dtype.kind not in "iu"
            or not 0 < len(prefix) < n or (prefix < 0).any() or (prefix >= n).any()
            or np.unique(prefix).size != len(prefix)):
        raise ValueError("incorrect fold axes or retained prefix")

    # Slice before examining values, exactly as in retained_prefix_input.
    selected = np.array(model_input[:, prefix], order="C", copy=True)
    mask = np.array(observed[:, prefix], order="C", copy=True)
    if not np.isfinite(selected).all():
        raise ValueError("nonfinite retained causal input")
    budget = core.ValidationBudgetInput(len(prefix), selected, mask)
    fit = SimpleNamespace(mean_z=mean, covariance=covariance, covariance_rcond_lower_bound=rcond)
    # The core's identity branch returns prediction_z * 1 + center. Stop
    # there to preserve the pre-expm1 value without a second solve or log.
    log_output = SimpleNamespace(complete_ranking=prefix, training_center_transformed=center,
                                 training_scale_transformed=np.ones(n), inverse_transform="identity")
    log_prediction = core._predict_budget(log_output, fit, budget).prediction_original
    with np.errstate(over="ignore", invalid="ignore"):
        prediction_original = np.expm1(log_prediction)
    if not np.isfinite(prediction_original).all():
        raise core.NumericalGateError("original-unit prediction is non-finite or overflowed")
    return log_prediction, prediction_original
