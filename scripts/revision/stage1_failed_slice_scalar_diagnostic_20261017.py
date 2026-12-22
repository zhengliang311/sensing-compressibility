"""Small scalar-only diagnostics; no scientific acceptance, merge, or I/O.

For this project's standard Hermitian eigenproblem, SLEPc RELATIVE multiplied
by abs(lambda) gives the residual norm per unit eigenvector norm. In exact
arithmetic its interval contains at least one exact eigenvalue, not necessarily
a distinct eigenvalue for every computed pair. Here reported floating-point
residuals are used, without outward-rounded certification. Observed within-slice
gaps do not certify missing modes, an exterior spectral gap, orthogonality, or a
spectral projector.
"""

from __future__ import annotations

import math
from collections.abc import Sequence


RESIDUAL_THRESHOLD = 1e-7
MAX_REPORTED_MODES = 10


def summarize_slice_scalars(
    eigenvalues: Sequence[float],
    relative_residual: Sequence[float],
    modal_energy: Sequence[float],
    interval: Sequence[float],
    total_energy: float,
) -> dict:
    """Describe existing scalar arrays without changing the 1e-7 criterion.

    The caller retains responsibility for source identity and running any real
    result processing on an approved compute node. This pure function does not
    open archives or accept failed eigenpairs or their modal energies.
    """
    values = [float(value) for value in eigenvalues]
    residuals = [float(value) for value in relative_residual]
    energies = [float(value) for value in modal_energy]
    bounds = [float(value) for value in interval]
    total = float(total_energy)
    if not (len(values) == len(residuals) == len(energies)):
        raise ValueError("scalar arrays must have matching lengths")
    if len(bounds) != 2 or not all(math.isfinite(value) for value in bounds):
        raise ValueError("interval must contain two finite endpoints")
    lower, upper = bounds
    if lower >= upper or not math.isfinite(total) or total <= 0:
        raise ValueError("ordered interval and positive finite total energy required")
    if not all(math.isfinite(value) for value in values + residuals + energies):
        raise ValueError("all eigenvalues, residuals, and modal energies must be finite")
    if any(value < 0 for value in residuals + energies):
        raise ValueError("residuals and modal energies must be nonnegative")
    if any(left > right for left, right in zip(values, values[1:])):
        raise ValueError("eigenvalues must retain the solver's ascending order")

    radii = [error * abs(value) for value, error in zip(values, residuals)]
    enclosures = [[value - radius, value + radius]
                  for value, radius in zip(values, radii)]
    if not all(math.isfinite(value) for pair in enclosures for value in pair):
        raise ValueError("residual-derived enclosures must be finite")
    offending = [index for index, value in enumerate(residuals)
                 if value > RESIDUAL_THRESHOLD]

    def mode(index: int) -> dict:
        left_gap = values[index] - values[index - 1] if index else None
        right_gap = (values[index + 1] - values[index]
                     if index + 1 < len(values) else None)
        return {
            "index_zero_based": index,
            "eigenvalue": values[index],
            "relative_residual": residuals[index],
            "abs_residual_per_unit_vector_norm": radii[index],
            "observed_left_gap": left_gap,
            "observed_right_gap": right_gap,
            "distance_from_lower_endpoint": values[index] - lower,
            "distance_from_upper_endpoint": upper - values[index],
            "hermitian_residual_eigenvalue_enclosure": enclosures[index],
        }

    endpoint_summary = {}
    for name, endpoint in (("lower", lower), ("upper", upper)):
        possible = [index for index, (left, right) in enumerate(enclosures)
                    if left <= endpoint <= right]
        endpoint_summary[name] = {
            "endpoint": endpoint,
            "possible_crossing_or_touch_count": len(possible),
            "first_indices_zero_based": possible[:MAX_REPORTED_MODES],
            "indices_truncated": len(possible) > MAX_REPORTED_MODES,
        }

    offending_energy = math.fsum(energies[index] for index in offending)
    worst = sorted(offending, key=lambda index: (-residuals[index], index))
    overlaps = [[index, index + 1] for index in range(len(values) - 1)
                if enclosures[index][1] >= enclosures[index + 1][0]]
    return {
        "state": "SCALAR_DIAGNOSTIC_ONLY_NOT_SCIENTIFIC_ACCEPTANCE",
        "interval": bounds,
        "n_eigenpairs": len(values),
        "relative_residual_threshold_unchanged": RESIDUAL_THRESHOLD,
        "relative_residual_max": max(residuals, default=None),
        "offending_mode_count": len(offending),
        "worst_offending_modes": [mode(index) for index in worst[:MAX_REPORTED_MODES]],
        "worst_modes_truncated": len(worst) > MAX_REPORTED_MODES,
        "endpoint_residual_enclosure_diagnostic": endpoint_summary,
        "adjacent_residual_enclosure_overlap": {
            "overlap_or_touch_count": len(overlaps),
            "first_index_pairs_zero_based": overlaps[:MAX_REPORTED_MODES],
            "pairs_truncated": len(overlaps) > MAX_REPORTED_MODES,
            "interpretation": "DESCRIPTIVE_ONLY_NOT_DISTINCT_MODE_CERTIFICATION",
        },
        "offending_modal_energy": {
            "interpretation": "DIAGNOSTIC_NOT_ERROR_BOUND",
            "sum": offending_energy,
            "parseval_total_energy": total,
            "fraction_of_total": offending_energy / total,
        },
        "spectral_gap_interpretation": "OBSERVED_WITHIN_SLICE_ONLY; exterior neighbours unavailable",
        "enclosure_interpretation": "Hermitian residual bound in exact arithmetic using reported floating-point residuals, not outward-rounded certification; no one-to-one eigenvalue assignment or completeness claim",
        "projector_orthogonality_or_modal_error_bound_assessed": False,
        "scientific_acceptance_or_merge_performed": False,
    }
