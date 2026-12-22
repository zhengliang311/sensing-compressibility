"""Reference-only Hermitian interval diagnostics, evaluated before releasing U.

The projector estimate uses endpoint inertia, not observed internal spacings.
All estimates are floating-point a posteriori diagnostics, not outward-rounded
certificates or acceptance of the original failed interval.
"""
from __future__ import annotations

import numpy as np


def true_residuals(operator, values, vectors):
    """Original-problem residuals per unit vector norm, independent of SLEPc."""
    norms = np.linalg.norm(vectors, axis=0)
    if np.any(norms == 0):
        raise ValueError("zero eigenvector cannot define a relative residual")
    residual = operator @ vectors - vectors * values[np.newaxis, :]
    absolute = np.linalg.norm(residual, axis=0) / norms
    relative = absolute / np.abs(values)
    return absolute, relative, norms


def _summary(values):
    return {"min": float(np.min(values)), "max": float(np.max(values)),
            "median": float(np.median(values))}


def endpoint_counts(shifts, inertias, lower, upper):
    """Use only explicitly returned endpoint inertias; no inferred counts."""
    shifts = np.asarray(shifts, dtype=float)
    counts = np.asarray(inertias)
    if (shifts.ndim != 1 or counts.shape != shifts.shape
            or not np.isfinite(shifts).all() or not np.isfinite(counts).all()
            or not np.equal(counts, np.floor(counts)).all()):
        return {"available": False, "reason": "invalid solver inertia output"}
    li, ui = np.flatnonzero(shifts == lower), np.flatnonzero(shifts == upper)
    if len(li) != 1 or len(ui) != 1:
        return {"available": False, "reason": "exact endpoint shifts unavailable"}
    lower_count, upper_count = int(counts[li[0]]), int(counts[ui[0]])
    if lower_count < 0 or upper_count < lower_count:
        return {"available": False, "reason": "invalid endpoint inertia ordering"}
    return {"available": True, "lower": lower_count, "upper": upper_count,
            "difference": upper_count - lower_count,
            "interpretation": "SLEPc floating-point endpoint inertia count"}


def diagnose_interval(operator, values, vectors, reported_relative_residual,
                      centered_signal, layer_count, modal_energy,
                      lower, upper, shifts, inertias, residual_limit=1e-7,
                      return_reference_scalars=False):
    """Return small scalar diagnostics only, with no science acceptance action.

    With an orthonormal Ritz basis V and residual columns r_i, exterior true
    eigenvalues lie at least delta_i=min(theta_i-a,b-theta_i) away. Thus
    ||(I-P)V||_2 <= sqrt(sum_i(||r_i||/delta_i)^2). Equal rank established by
    endpoint inertia gives the same bound on ||P-VV^T||_2. Dividing the lifted
    signal's projected squared norm by its total energy yields error <= beta.
    The implementation reports the Gram defect and finite-precision qualification.
    """
    values = np.asarray(values, dtype=float)
    vectors = np.asarray(vectors, dtype=float)
    reported = np.asarray(reported_relative_residual, dtype=float)
    count = len(values)
    if (values.ndim != 1 or count == 0 or vectors.shape != (operator.shape[0], count)
            or reported.shape != values.shape or not lower < upper
            or not all(np.isfinite(x).all() for x in (values, vectors, reported))):
        raise ValueError("invalid or empty reference eigensystem")
    if np.any(values == 0):
        raise ValueError("relative residual is undefined for zero eigenvalues")
    raw_abs, raw_rel, norms = true_residuals(operator, values, vectors)
    raw_modal, total = modal_energy(centered_signal, vectors, layer_count)
    scalars = {"raw_eigenvalues": values, "raw_modal_energy": np.asarray(raw_modal),
        "raw_reported_relative_residual": reported,
        "raw_true_relative_residual": raw_rel, "raw_true_absolute_residual": raw_abs,
        "raw_vector_norm": norms}
    if not np.isfinite(total) or total <= 0:
        raise ValueError("positive finite frozen-lift total energy required")
    q, r = np.linalg.qr(vectors, mode="reduced")
    singular = np.linalg.svd(r, compute_uv=False)
    rank_tol = max(vectors.shape) * np.finfo(float).eps * singular[0]
    rank = int(np.count_nonzero(singular > rank_tol))
    counts = endpoint_counts(shifts, inertias, lower, upper)
    result = {
        "reference_only": True, "scientific_acceptance_or_merge_performed": False,
        "n_eigenpairs": count, "numerical_rank": rank,
        "numerical_rank_tolerance": float(rank_tol),
        "raw_vector_norm": _summary(norms),
        "raw_gram_defect_spectral_norm": float(np.linalg.norm(
            vectors.T @ vectors - np.eye(count), ord=2)),
        "reported_relative_residual": _summary(reported),
        "raw_true_absolute_residual": _summary(raw_abs),
        "raw_true_relative_residual": _summary(raw_rel),
        "raw_true_residual_over_unchanged_limit_count": int(np.count_nonzero(raw_rel > residual_limit)),
        "raw_modal_energy_sum": float(np.sum(raw_modal)),
        "raw_captured_energy_fraction": float(np.sum(raw_modal) / total),
        "parseval_total_energy": float(total), "endpoint_inertia": counts,
        "unchanged_boundary_exclusion": 1e-8,
        "unchanged_boundary_exclusion_satisfied": False,
        "projector_estimate": {"available": False, "reason": "rank deficient"},
        "diagnostics_complete": False,
        "interpretation": "REFERENCE_ONLY; floating-point diagnostics, not outward-rounded certification",
    }
    if rank != count:
        return (result, scalars) if return_reference_scalars else result
    projected = q.T @ (operator @ q)
    theta, rotation = np.linalg.eigh((projected + projected.T) * 0.5)
    v = q @ rotation
    corrected_abs, corrected_rel, corrected_norms = true_residuals(operator, theta, v)
    corrected_modal, corrected_total = modal_energy(centered_signal, v, layer_count)
    scalars.update(eigenvalues=theta, modal_energy=np.asarray(corrected_modal),
                   relative_residual=corrected_rel, absolute_residual=corrected_abs)
    if corrected_total != total:
        raise ValueError("frozen lift returned inconsistent total energy")
    fraction = float(np.sum(corrected_modal) / total)
    defect = float(np.linalg.norm(v.T @ v - np.eye(count), ord=2))
    result.update(
        corrected_ritz_eigenvalue_min=float(theta[0]),
        corrected_ritz_eigenvalue_max=float(theta[-1]),
        corrected_gram_defect_spectral_norm=defect,
        corrected_true_absolute_residual=_summary(corrected_abs),
        corrected_true_relative_residual=_summary(corrected_rel),
        corrected_true_residual_over_unchanged_limit_count=int(np.count_nonzero(corrected_rel > residual_limit)),
        corrected_modal_energy_sum=float(np.sum(corrected_modal)),
        corrected_captured_energy_fraction=fraction,
        raw_to_corrected_energy_fraction_change=float(fraction - result["raw_captured_energy_fraction"]),
        unchanged_boundary_exclusion_satisfied=bool(np.all(
            (theta - lower > 1e-8) & (upper - theta > 1e-8))),
    )
    reason = None
    if not counts["available"]:
        reason = counts["reason"]
    elif counts["difference"] != count:
        reason = "endpoint inertia count differs from basis dimension"
    elif not np.all((theta > lower) & (theta < upper)):
        reason = "a corrected Ritz value is outside the open interval"
    elif defect >= 1.0:
        reason = "corrected Gram defect does not ensure full rank"
    if reason is not None:
        result["projector_estimate"] = {"available": False, "reason": reason}
        return (result, scalars) if return_reference_scalars else result
    distance = np.minimum(theta - lower, upper - theta)
    # For the computed, not exactly orthonormal V, use its polar basis.
    # sigma_min(V) >= sqrt(1-alpha), and its energy differs by <= alpha.
    uncapped = float(np.linalg.norm(corrected_abs * corrected_norms / distance)
                     / np.sqrt(1.0 - defect))
    beta = min(1.0, uncapped)
    halfwidth = beta + defect
    energy_interval = [max(0.0, fraction - halfwidth), min(1.0, fraction + halfwidth)]
    result["projector_estimate"] = {
        "available": True, "beta": beta, "uncapped_residual_bound": uncapped,
        "gram_defect_correction": defect, "energy_fraction_halfwidth": halfwidth,
        "minimum_ritz_to_endpoint_distance": float(distance.min()),
        "corrected_energy_fraction_interval": energy_interval,
        "energy_fraction_interval_width": energy_interval[1] - energy_interval[0],
        "interpretation": "Exact-arithmetic polar-basis bound with computed Gram-defect correction, evaluated in floating point; conditional on solver endpoint inertia, not an outward-rounded certificate",
        "full_stage1_energy_or_cutoff_claim": False,
    }
    result["diagnostics_complete"] = True
    return (result, scalars) if return_reference_scalars else result
