"""Fixed-basis held filled-input energy diagnostic; no refitting or controls."""
from __future__ import annotations

import numpy as np


SCHEMA = "stage1b_epa_fixed_basis_held_operational_20261017_r1"


def score_fixed_subspace(held_model_z, fitted_basis, fit_analysis_center_z, observed_mask, *, rank):
    """Evaluate the given prefix using full input energy as denominator.

    The input is an explicitly filled operational model signal, not latent raw
    concentration truth. The observation mask describes coverage only.
    """
    held = np.asarray(held_model_z)
    basis = np.asarray(fitted_basis)
    center = np.asarray(fit_analysis_center_z)
    mask = np.asarray(observed_mask)
    if (held.dtype != np.float64 or held.ndim != 2 or not min(held.shape)
            or basis.dtype != np.float64 or basis.ndim != 2 or basis.shape[0] != held.shape[1]
            or center.dtype != np.float64 or center.shape != (held.shape[1],)
            or mask.dtype != np.bool_ or mask.shape != held.shape
            or type(rank) is not int or not 1 <= rank <= basis.shape[1]
            or not np.isfinite(held).all() or not np.isfinite(basis).all()
            or not np.isfinite(center).all()):
        raise ValueError("fixed held model input, fitted basis/center, rank or mask axes differ")
    signal = held - center[None, :]
    total = float(np.einsum("ij,ij->", signal, signal))
    if not np.isfinite(total) or total <= 0.0:
        raise ValueError("held operational-input energy is zero or invalid")
    coefficients = signal @ basis[:, :rank]
    captured = float(np.einsum("ij,ij->", coefficients, coefficients))
    fraction = captured / total
    if not np.isfinite(fraction) or not -1.0e-8 <= fraction <= 1.0 + 1.0e-8:
        raise ValueError("new held projection is inconsistent with an accepted orthonormal prefix")
    per_node_coverage = mask.mean(axis=0)
    return dict(schema=SCHEMA, physical_nodes=held.shape[1], held_rows=held.shape[0], fixed_K=rank,
        supplied_basis_columns=basis.shape[1], held_operational_input_energy=total,
        captured_operational_input_energy=captured, captured_fraction_at_fixed_K=fraction,
        tail_fraction_at_fixed_K=1.0 - fraction, prespecified_energy_target=0.95,
        point_fraction_meets_energy_target=bool(fraction >= 0.95),
        centering="subtract_existing_fitted_analysis_center_z_only",
        denominator="full_held_operational_input_energy_not_energy_in_supplied_modes",
        observed_coverage=dict(count=int(mask.sum()), possible=int(mask.size),
            fraction=float(mask.mean()), minimum_station_fraction=float(per_node_coverage.min()),
            maximum_station_fraction=float(per_node_coverage.max())),
        mask_role="coverage_only_not_filled_values_as_truth", basis_refit=False, K_reselected=False,
        held_mean_reestimated=False, raw_latent_signal_energy_claimed=False,
        confidence_interval_or_random_control=False, complete_stage1b_mechanism=False,
        detector_quantity_or_service_performance=False)
