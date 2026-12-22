"""M25 training-internal upper excursions, one forward fold and budget.

The caller binds the fold's own station axis, retained prefix, chronological
weeks and two outputs of the same prediction. No fit, inverse or I/O here.
"""
import numpy as np


WEEK = 7 * 96


def _raw(volume, observed):
    if (volume.ndim != 2 or observed.shape != volume.shape or observed.dtype != np.bool_
            or np.isinf(volume).any() or (volume < 0).any()
            or not np.array_equal(observed, np.isfinite(volume))):
        raise ValueError("expected raw nonnegative counts, NaN gaps and matching mask")


def fit_log_upper(train_volume, train_observed):
    """Stationwise support from the fitting block only. Observed zeros count."""
    _raw(train_volume, train_observed)
    if not train_observed.any(axis=0).all():
        raise ValueError("no fitting observations for a station")
    return np.log1p(np.nanmax(train_volume, axis=0))


def flag_excursions(log_prediction, upper, retained_rows):
    """Flag before scoring. log_prediction is the exact argument to expm1,
    including the fitted centre, not centred predictions or re-logged volumes.
    """
    rows = np.asarray(retained_rows)
    if (log_prediction.ndim != 2 or upper.shape != (log_prediction.shape[1],)
            or not np.isfinite(log_prediction).all() or not np.isfinite(upper).all()
            or rows.ndim != 1 or rows.dtype.kind not in "iu"
            or not 0 < len(rows) < len(upper) or np.unique(rows).size != len(rows)
            or (rows < 0).any() or (rows >= len(upper)).any()):
        raise ValueError("invalid log prediction, station support or retained prefix")
    unretained = np.ones(len(upper), dtype=bool)
    unretained[rows] = False
    return dict(unretained=unretained, flagged=(log_prediction > upper) & unretained)


def score_weeks(excursions, prediction_original, held_volume, held_observed):
    """Score raw nonretained targets only. p is their flagged fraction, q the
    flagged share of their squared error. Zero SSE gives no q; no truth gives
    neither fraction. The missed-error maximum covers all unflagged targets.
    """
    _raw(held_volume, held_observed)
    flags, eligible = excursions["flagged"], excursions["unretained"]
    if (prediction_original.shape != held_volume.shape or flags.shape != held_volume.shape
            or eligible.shape != (held_volume.shape[1],) or not np.isfinite(prediction_original).all()
            or not len(held_volume) or len(held_volume) % WEEK):
        raise ValueError("need aligned finite predictions and complete reporting weeks")
    weeks = []
    for start in range(0, len(held_volume), WEEK):
        block = slice(start, start + WEEK)
        valid = held_observed[block] & eligible
        marked = flags[block][valid]
        with np.errstate(over="raise", invalid="raise"):
            error = prediction_original[block][valid] - held_volume[block][valid]
            missed = np.abs(error[~marked])
            squares = np.square(error)
            flagged_sse = float(squares[marked].sum())
            unflagged_sse = float(squares[~marked].sum())
            sse = float(squares.sum())
        n, high = len(error), int(marked.sum())
        weeks.append(dict(week=start // WEEK + 1,
            unretained_count=WEEK * int(eligible.sum()), flagged_count=int(flags[block].sum()),
            valid_count=n, flagged_valid=high, unflagged_valid=n-high,
            sse=sse, flagged_sse=flagged_sse, unflagged_sse=unflagged_sse,
            p=high/n if n else None, q=flagged_sse/sse if sse else None,
            max_unflagged_abs_error=float(missed.max()) if missed.size else None))
    return weeks
