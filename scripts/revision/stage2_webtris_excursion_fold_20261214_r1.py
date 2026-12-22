"""M25 forward diagnostic: fit once, predict every distinct prefix, then score.

The worker supplies the four historical numerical modules from the original
snapshots. Only training-internal inputs belong here; no file or queue access.
"""
import numpy as np

import stage2_webtris_excursion_prefixes_20261214_r1 as prefixes
from stage2_webtris_excursion_predict_20261214_r1 import predict
from stage2_webtris_training_excursion_20261214_r1 import (
    WEEK, fit_log_upper, flag_excursions, score_weeks,
)


def fit_training(arrays, k, *, ordering, ranking_core, shrinkage):
    """Each basis, mean and covariance belongs to the same leading time block."""
    ids = arrays["boundary_ids"]
    basis, model = arrays["basis"], arrays["train_model"]
    raw, seen, center = arrays["train_volume"], arrays["train_observed"], arrays["center"]
    n = len(ids)
    if (not np.array_equal(ids, arrays["graph_ids"]) or ids.dtype != arrays["graph_ids"].dtype
            or basis.shape != (n, n) or basis.dtype != np.float64 or not 0 < k <= n
            or model.shape != (len(arrays["train_us"]), n) or raw.shape != model.shape
            or center.shape != (n,) or center.dtype != np.float64 or not np.isfinite(center).all()):
        raise ValueError("different fitting axes or training centre")
    upper = fit_log_upper(raw, seen)
    if not (seen.mean(axis=0) >= .70).all():
        raise ValueError("station outside the fitting cohort")
    # Raw observed values determine support. Only the causal centred input,
    # including its original fills, enters the covariance estimate.
    order, ranked_ids, _ = ordering.complete_order(basis[:, :k], ids, np=np, core=ranking_core)
    fit = shrinkage.fit_training_covariance(model, np=np)
    return dict(order=order, ranked_ids=ranked_ids, upper=upper, center=center, fit=fit)


def predict_all(panel, fitted, model, observed, *, decoder):
    """All alerts precede access to held raw truth. Keep large outputs in memory."""
    if model.shape != (2 * WEEK, panel["N"]) or observed.shape != model.shape:
        raise ValueError("different reporting interval or physical axis")
    fit = fitted["fit"]
    predictions = {}
    for b in panel["sources"]:
        log_y, y = predict(decoder, fit["mean_z"], fit["covariance"], fitted["center"],
                           model, observed, panel["candidate_order"][:b],
                           rcond=fit["covariance_rcond_lower_bound"])
        flags = flag_excursions(log_y, fitted["upper"], panel["candidate_order"][:b])
        predictions[b] = (flags, y)
    return predictions


def evaluate(view, arrays, read_held_volume, *, ordering, ranking_core, shrinkage, decoder):
    """Use the input roles from the M25 fold binding. Open raw targets last."""
    length, n, k = prefixes.FOLDS[view]
    if ("held_volume" in arrays or len(arrays["train_us"]) != length
            or arrays["boundary_ids"].shape != (n,)):
        raise ValueError("expected this fold without scoring targets")
    fitted = fit_training(arrays, k, ordering=ordering, ranking_core=ranking_core, shrinkage=shrinkage)
    panel = prefixes.bind(view, arrays["train_us"], arrays["held_us"], arrays["boundary_ids"],
                          arrays["graph_ids"], fitted["order"], fitted["ranked_ids"])
    mask = arrays["held_observed"]
    predictions = predict_all(panel, fitted, arrays["held_model"], mask, decoder=decoder)
    truth = read_held_volume()
    scores = []
    for b, sources in panel["sources"].items():
        flags, y = predictions[b]
        weeks = score_weeks(flags, y, truth, mask)
        scores.append(dict(budget=b, sources=sources, weeks=weeks))
    return dict(view=view, N=n, K_op=k, fitted_rows=length, held_rows=len(mask),
                fixed_sites=len(panel["fixed_rows"]), candidates=len(panel["candidate_order"]),
                shrinkage_alpha=fitted["fit"]["shrinkage_alpha"],
                covariance_rcond_lower_bound=fitted["fit"]["covariance_rcond_lower_bound"],
                budgets=scores)
