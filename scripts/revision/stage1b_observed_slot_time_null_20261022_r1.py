"""Exact mean of independent observed-slot time permutations; pure RAM math."""
from __future__ import annotations

import numpy as np


ENERGY_TOLERANCE = 1.0e-8


def conditional_time_null(signal, observed, fitted_basis, *, rank,
                          accepted_main_fraction, accepted_denominator):
    """Keep missing cells fixed and uniformly permute each observed column.

    The caller supplies the original fitted-centered signal and accepted basis,
    rank, numerator/fraction and full denominator. No original main projection,
    eigensolve, graph fit, basis certification or simulation is repeated here.
    """
    y, mask, basis = np.asarray(signal), np.asarray(observed), np.asarray(fitted_basis)
    if (y.dtype != np.float64 or y.ndim != 2 or min(y.shape) < 1
            or mask.dtype != np.bool_ or mask.shape != y.shape
            or basis.dtype != np.float64 or basis.shape != (y.shape[1], y.shape[1])
            or type(rank) is not int or not 1 <= rank <= y.shape[1]
            or not np.isfinite(y).all() or not np.isfinite(basis).all()
            or not np.isfinite(accepted_main_fraction) or not 0 <= accepted_main_fraction <= 1
            or not np.isfinite(accepted_denominator) or accepted_denominator <= 0):
        raise ValueError("original held signal/mask, accepted complete basis or main scalar differs")
    total = float(np.einsum("ij,ij->", y, y))
    if not np.isclose(total, accepted_denominator, rtol=ENERGY_TOLERANCE, atol=ENERGY_TOLERANCE):
        raise ValueError("time-null must retain the original complete held denominator")
    mean_input = y.copy()
    counts = mask.sum(axis=0)
    population_sums = np.zeros(y.shape[1], dtype=np.float64)
    for column in range(y.shape[1]):
        values = y[mask[:, column], column]
        if len(values):
            varying = bool(np.any(values != values[0]))
            mean = float(values.mean()) if varying else float(values[0])
            if varying:
                centered = values - mean
                population_sums[column] = float(centered @ centered)
            mean_input[mask[:, column], column] = mean
    prefix = basis[:, :rank]
    leverage = np.einsum("ij,ij->i", prefix, prefix)
    coefficients = mean_input @ prefix
    fixed_mean_energy = float(np.einsum("ij,ij->", coefficients, coefficients))
    permuted_population_energy = float(leverage @ population_sums)
    expected_energy = fixed_mean_energy + permuted_population_energy
    expected_fraction = expected_energy / accepted_denominator
    if (not np.isfinite(expected_fraction)
            or not -ENERGY_TOLERANCE <= expected_fraction <= 1 + ENERGY_TOLERANCE):
        raise ValueError("time-null expected energy exceeds the original energy tolerance")
    effective = int(np.count_nonzero((counts > 1) & (population_sums > 0)))
    status = ("uninformative_full_rank" if rank == y.shape[1] else
              "not_identified_no_effective_temporal_variation" if effective == 0 else
              "identified_conditional_time_permutation_expectation")
    return dict(state="EXACT_CONDITIONAL_TIME_NULL_MEAN_ONLY", status=status,
        physical_nodes=y.shape[1], held_rows=y.shape[0], fixed_K=rank,
        accepted_main_fraction=float(accepted_main_fraction),
        accepted_full_held_denominator=float(accepted_denominator),
        computed_full_held_energy=total, expected_time_null_energy=expected_energy,
        expected_time_null_fraction=expected_fraction,
        delta_original_minus_time_null=float(accepted_main_fraction) - expected_fraction,
        fixed_mask_mean_projection_energy=fixed_mean_energy,
        independent_observed_population_energy=permuted_population_energy,
        observed_counts=counts.tolist(), zero_observed_columns=int(np.count_nonzero(counts == 0)),
        one_observed_columns=int(np.count_nonzero(counts == 1)),
        effective_temporal_variation_columns=effective,
        observed_population_sums=population_sums.tolist(),
        simulated_instances=0, root_seed=None, formal_p_value_or_confidence_interval=False,
        main_projection_recomputed=False, basis_refit=False, K_reselected=False,
        analysis_center_changed=False, missing_calendar_or_filled_cells_changed=False,
        phase_or_autocorrelation_preserved=False)
