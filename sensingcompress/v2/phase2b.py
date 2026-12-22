"""Training-only flow transforms and held-site diagnostics for Phase 2B."""
from types import SimpleNamespace

import numpy as np
from scipy.linalg import cholesky, solve_triangular

from . import phase2a, placement
from .decoders import conditional_predict


LAYOUTS = ("P2_phys", "P2_std", "MI", "random")


def _layouts(rotation, names):
    for name in names:
        order = np.asarray(rotation["orders"][name], dtype=int)
        for size in rotation["budgets"]:
            yield name, size, order[:size["effective_b"]]


def _transform(name, y, scale):
    if name == "log1p":
        return np.log1p(np.maximum(y, 0.) / scale)
    return np.arcsinh(y / scale)


def _predict(fit, y, valid, held, sites):
    live = valid[:, sites] & fit.support[sites]
    z = (y[:, sites] - fit.mu[sites]) / fit.sd[sites]
    z_hat = conditional_predict(fit.decoder, sites, z, live, targets=held)
    return fit.mu[held] + z_hat * np.sqrt(fit.target_var[held])


def _fit_transform(name, train, valid, scale, lap, covariance, rotation):
    y = _transform(name, train.y, scale)
    series = SimpleNamespace(y=y, mask=valid, nonnegative=True)
    prefix = phase2a._prefix(series, len(y))
    fit = SimpleNamespace(decoder=placement.fit_covariance(prefix.z, lap, covariance).std,
                          mu=prefix.mu, sd=prefix.sd, support=prefix.support,
                          target_var=prefix.target_var, residual_var={})
    if name == "asinh":
        fit.smearing = {}
    held = np.asarray(rotation["held"])
    observed = valid[:, held]
    counts = observed.sum(0)
    for layout, size, sites in _layouts(rotation, LAYOUTS):
        key = layout, size["effective_b"]
        if key in fit.residual_var:
            continue
        residual = y[:, held] - _predict(fit, y, valid, held, sites)
        fit.residual_var[key] = np.var(residual, axis=0, where=observed)
        if name == "asinh":
            # E[sinh(t + e)] uses two empirical moments when errors are asymmetric.
            e = np.clip(np.where(observed, residual, 0.), -100., 100.)
            fit.smearing[key] = (np.cosh(e).sum(0, where=observed) / counts,
                                 np.sinh(e).sum(0) / counts)
    return fit


def fit_domain_state(panel, train, base_state, base_design, base_params):
    """Seal training statistics and transform fits for the original sentinel draw."""
    valid = train.mask & np.isfinite(train.y)
    metadata = train.metadata
    if train.domain == "power":
        values = train.y[valid]
        groups = metadata.get("group_ids")
        return dict(domain=train.domain, nonnegative=train.nonnegative, unit=train.unit,
                    train_negative_fraction=float(np.mean(values < 0)),
                    train_min=float(values.min()), train_max=float(values.max()),
                    group_ids=groups, has_group_ids=groups is not None,
                    n_groups=len(np.unique(groups)) if groups is not None else 0)
    if train.domain != "hydrology":
        raise ValueError(f"Unsupported Phase 2B domain for {panel}: {train.domain}")

    q10, q25, q50, q75, q90, q95 = np.nanpercentile(
        np.where(valid, train.y, np.nan), [10, 25, 50, 75, 90, 95], axis=0)
    iqr = q75 - q25
    scale = np.where(q50 > 1e-6, q50, np.where(iqr > 1e-6, iqr, 1.))
    transforms = {
        name: _fit_transform(name, train, valid, scale, base_state.basis.L,
                             base_params["decoder_covariance"], base_design["rotations"][0])
        for name in ("log1p", "asinh")
    }
    static = {key: metadata[key] for key in ("drainage_area_km2", "regulation_class", "degimpact")
              if key in metadata}
    return dict(domain=train.domain, q10=q10, q50=q50, q90=q90, q95=q95,
                s_train=scale, transforms=transforms, **static)


def _conditional_variance(fit, held, sites, valid):
    """Schur complement diagonal in transformed units for each actual live set."""
    patterns, index = np.unique(valid[:, sites] & fit.support[sites], axis=0, return_inverse=True)
    cov = fit.decoder
    variances = np.tile(cov.diagonal()[held], (len(patterns), 1))
    for row, pattern in zip(variances, patterns, strict=True):
        live = sites[pattern]
        if len(live):
            factor = cholesky(cov[np.ix_(live, live)], lower=True, check_finite=False)
            cross = solve_triangular(factor, cov[np.ix_(live, held)], lower=True, check_finite=False)
            row -= np.einsum("ij,ij->j", cross, cross)
    return np.maximum(variances[index.reshape(-1)], 0.) * fit.target_var[held]


def _rmse(error, valid):
    return float(np.sqrt(np.mean(error[valid] ** 2))) if valid.any() else None


def _equal_site_rmse(error, valid):
    counts = valid.sum(0)
    present = counts > 0
    if not present.any():
        return None
    sse = np.sum(np.where(valid, error, 0.) ** 2, axis=0)
    return float(np.sqrt(np.mean(sse[present] / counts[present])))


def _score_transform(name, fit, scale, val, valid, held, rotation):
    y = _transform(name, val.y, scale)
    truth, observed = val.y[:, held], valid[:, held]
    rows = []
    for layout, size, sites in _layouts(rotation, LAYOUTS):
        estimate = _predict(fit, y, valid, held, sites)
        error = estimate - y[:, held]
        if name == "log1p":
            variance = _conditional_variance(fit, held, sites, valid)
            # E[exp(t)] = exp(E[t] + Var[t]/2). Bound the exponent before squaring errors.
            naive = np.expm1(np.minimum(estimate, 100.))
            corrected = np.expm1(np.minimum(estimate + .5 * variance, 100.))
        else:
            cosh_e, sinh_e = fit.smearing[layout, size["effective_b"]]
            bounded = np.clip(estimate, -100., 100.)
            naive = np.sinh(bounded)
            corrected = naive * cosh_e + np.cosh(bounded) * sinh_e

        def physical_rmse(pred):
            return _rmse(scale[held] * np.maximum(pred, 0.) - truth, observed)

        rows.append(dict(placement=layout, **size, cells=int(observed.sum()),
                         transformed_rmse=_rmse(error, observed),
                         equal_site_transformed_rmse=_equal_site_rmse(error, observed),
                         backtransformed_naive_rmse=physical_rmse(naive),
                         backtransformed_bias_corrected_rmse=physical_rmse(corrected)))
    return rows


def _strata(state, held, val_aux):
    strata = {}
    if val_aux is not None and "approved_clean_mask" in val_aux:
        clean = np.asarray(val_aux["approved_clean_mask"], dtype=bool)[:, held]
        strata.update(approved_clean=clean, flagged_ice_or_estimated_or_provisional=~clean)
    labels = state.get("regulation_class", state.get("degimpact"))
    if labels is not None:
        labels = np.asarray(labels, dtype=str)[held]
        for label in np.unique(labels):
            if label not in ("", "None", "nan"):
                strata[label] = labels == label
    return strata


def _hydrology(state, base, val, valid, rotation, val_aux):
    held = np.asarray(rotation["held"])
    truth, observed = val.y[:, held], valid[:, held]
    area = np.asarray(state.get("drainage_area_km2", np.full(val.y.shape[1], np.nan)), float)[held]
    known = np.isfinite(area) & (area > 0.)
    specific = dict(n_area_sites=int(known.sum()), rows=[])
    q10, q90, q95 = (state[k][held] for k in ("q10", "q90", "q95"))
    regimes = dict(flood_ge_q95=truth >= q95, high_ge_q90=truth >= q90,
                   mid_q10_q90=(truth > q10) & (truth < q90), low_le_q10=truth <= q10)
    strata = _strata(state, held, val_aux)
    tails, quality = [], []
    for layout, size, sites in _layouts(rotation, (*LAYOUTS, "legacy_qr")):
        pred = np.maximum(_predict(base, val.y, valid, held, sites), 0.)
        error = pred - truth
        mm_day = 86.4 * error[:, known] / area[known]
        mask = observed[:, known]
        specific["rows"].append(dict(placement=layout, **size, cells=int(mask.sum()),
                                     pooled_rmse=_rmse(mm_day, mask),
                                     equal_site_rmse=_equal_site_rmse(mm_day, mask)))
        if layout in LAYOUTS:
            for regime, selected in regimes.items():
                mask = observed & selected
                tails.append(dict(placement=layout, **size, regime=regime,
                                  cells=int(mask.sum()), rmse=_rmse(error, mask)))
        for label, selected in strata.items():
            mask = observed & selected
            quality.append(dict(placement=layout, **size, stratum=label,
                                cells=int(mask.sum()), rmse=_rmse(error, mask)))
    transforms = {name: _score_transform(name, fit, state["s_train"], val, valid, held, rotation)
                  for name, fit in state["transforms"].items()}
    return dict(specific_discharge_mm_day=specific, flow_regime_tails=tails,
                quality_and_regulation_strata=quality, transform_sensitivities=transforms)


def _group_check(state, rotations):
    checks = []
    if state["has_group_ids"]:
        groups = np.asarray(state["group_ids"])
        for i, rotation in enumerate(rotations):
            held = np.asarray(rotation["held"])
            pool = np.setdiff1d(np.arange(len(groups)), held)
            shared = np.intersect1d(groups[pool], groups[held])
            if shared.size:
                raise ValueError(f"Sentinel rotation {i} shares {shared.size} groups with the pool")
            checks.append(dict(rotation=i, shared_groups=int(shared.size)))
    return dict(has_group_ids=state["has_group_ids"], n_groups=state["n_groups"],
                rotations=checks, max_shared_groups=max((c["shared_groups"] for c in checks), default=None))


def _signed_regimes(base, val, valid, rotation):
    held = np.asarray(rotation["held"])
    truth, observed = val.y[:, held], valid[:, held]
    export = observed & (truth < 0.)
    fraction = float(export.sum() / observed.sum())
    rows = []
    for layout, size, sites in _layouts(rotation, (*LAYOUTS, "legacy_qr")):
        pred = _predict(base, val.y, valid, held, sites)
        for regime, mask in (("net_import_ge_0", observed & ~export), ("reverse_export_lt_0", export)):
            actual, estimate = truth[mask], pred[mask]
            cells = len(actual)
            rows.append(dict(placement=layout, **size, regime=regime, cells=cells,
                             export_fraction=fraction, rmse=_rmse(pred - truth, mask),
                             mae=np.mean(np.abs(estimate - actual)) if cells else None,
                             sign_match_accuracy=np.mean((estimate < 0.) == (actual < 0.)) if cells else None,
                             pred_min=estimate.min() if cells else None,
                             pred_max=estimate.max() if cells else None))
    return rows


def score_domain_diagnostics(domain_state, base_state, val, design, base_scores, *, val_aux=None):
    """Evaluate sealed decoders on rotation zero and audit every grouped draw."""
    valid = val.mask & np.isfinite(val.y)
    rotations = design["rotations"]
    if domain_state["domain"] == "hydrology":
        return _hydrology(domain_state, base_state, val, valid, rotations[0], val_aux)
    result = {k: v for k, v in domain_state.items() if k != "group_ids"}
    result["group_leakage_check"] = _group_check(domain_state, rotations)
    if not domain_state["nonnegative"]:
        result["signed_flow_regimes"] = _signed_regimes(base_state, val, valid, rotations[0])
    return result
