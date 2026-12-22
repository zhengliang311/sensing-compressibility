"""Prespecified physical and zero-block-matched controls for eight held folds."""
from __future__ import annotations

import numpy as np


ROOT_SEED = 20261018
REPLICATE_INDICES = tuple(range(99))
SYMMETRY_TOLERANCE = 1.0e-11
PSD_TOLERANCE = 1.0e-9
EIGENSPACE_TOLERANCE = 1.0e-8
ORTHOGONALITY_TOLERANCE = 1.0e-8
RESIDUAL_LIMIT = 1.0e-7
ENERGY_TOLERANCE = 1.0e-8


def original_zero_block(eigenvalues, basis, rank, certified_block_ends):
    """Consume exact zeros already set by the original producer, not a new cut.

    The original node math sets abs(lambda) <= PSD tolerance times its operator
    entry scale to zero before saving eigenvalues.npy. No main eigensolve or
    residual recertification is performed here.
    """
    values, vectors = np.asarray(eigenvalues), np.asarray(basis)
    n = values.size
    if (values.dtype != np.float64 or values.shape != (n,)
            or vectors.dtype != np.float64 or vectors.shape != (n, n)
            or type(rank) is not int or not 1 <= rank <= n):
        raise ValueError("accepted main spectrum, basis or fixed rank axes differ")
    zero = values == 0.0
    q = int(np.count_nonzero(zero))
    if not np.array_equal(zero, np.arange(n) < q) or q > rank:
        raise ValueError("saved main zeros are not a complete low-frequency prefix")
    if q and q not in certified_block_ends:
        raise ValueError("saved main zero prefix is not an accepted complete block")
    return vectors[:, :q]


def projection_fraction(signal, basis, denominator):
    coefficients = signal @ basis
    captured = float(np.einsum("ij,ij->", coefficients, coefficients))
    fraction = captured / denominator
    if not np.isfinite(fraction) or not -ENERGY_TOLERANCE <= fraction <= 1.0 + ENERGY_TOLERANCE:
        raise ValueError("new control energy is inconsistent with an orthonormal subspace")
    return fraction


def physical_control(signal, adjacency, rank, denominator, main_fraction):
    """Single-layer symmetric normalization, new dense solve, complete blocks.

    This is the original D^-1/2(D-W)D^-1/2 convention, including zero diagonal
    for isolated nodes. Only the physical control is solved; the old main basis
    is neither recomputed nor rescored.
    """
    weights = np.array(adjacency, dtype=np.float64, copy=True)
    n = signal.shape[1]
    if weights.shape != (n, n) or not np.isfinite(weights).all():
        raise ValueError("physical adjacency has invalid node axes or values")
    scale = max(1.0, float(np.max(np.abs(weights))))
    if np.max(np.abs(weights - weights.T)) > SYMMETRY_TOLERANCE * scale:
        raise ValueError("physical adjacency is not symmetric")
    if np.min(weights) < -SYMMETRY_TOLERANCE * scale:
        raise ValueError("physical adjacency has negative weights")
    weights[weights < 0.0] = 0.0
    np.fill_diagonal(weights, 0.0)
    weights = (weights + weights.T) * 0.5
    degree = weights.sum(axis=1)
    positive = degree > 0.0
    inverse = np.zeros(n, dtype=np.float64)
    inverse[positive] = 1.0 / np.sqrt(degree[positive])
    operator = np.diag(positive.astype(np.float64)) - inverse[:, None] * weights * inverse[None, :]
    values, vectors = np.linalg.eigh(operator)
    operator_scale = max(1.0, float(np.max(np.abs(operator))))
    if values[0] < -PSD_TOLERANCE * operator_scale:
        raise ValueError("new physical operator is not positive semidefinite")
    values[np.abs(values) <= PSD_TOLERANCE * operator_scale] = 0.0
    gram = vectors.T @ vectors
    if not np.allclose(gram, np.eye(n), rtol=ORTHOGONALITY_TOLERANCE, atol=ORTHOGONALITY_TOLERANCE):
        raise ValueError("new physical basis fails the original Gram tolerance")
    gram_error = float(np.linalg.norm(gram - np.eye(n), ord=2))
    residual = operator @ vectors - vectors * values[None, :]
    relative = np.linalg.norm(residual, axis=0) / np.maximum(1.0, np.abs(values))
    maximum_residual = float(np.max(relative))
    if not np.isfinite(maximum_residual) or maximum_residual > RESIDUAL_LIMIT:
        raise ValueError("new physical basis fails the original residual limit")
    perturbation = float(np.linalg.norm(residual)) + max(1.0, float(np.max(np.abs(values)))) * gram_error
    ends = [index for index in range(1, n)
            if values[index] - values[index - 1] > EIGENSPACE_TOLERANCE
            * max(1.0, abs(float(values[index - 1])), abs(float(values[index]))) + 2.0 * perturbation]
    ends.append(n)
    lower = max([0] + [value for value in ends if value <= rank])
    upper = min(value for value in ends if value >= rank)
    low_fraction = projection_fraction(signal, vectors[:, :lower], denominator)
    high_fraction = projection_fraction(signal, vectors[:, :upper], denominator)
    identified = lower == upper
    return dict(exact_rank_K_status="identified" if identified else "not_identified",
        fixed_K=rank, lower_complete_block_rank=lower, upper_complete_block_rank=upper,
        captured_fraction_lower=low_fraction, captured_fraction_upper=high_fraction,
        captured_fraction_at_fixed_K=low_fraction if identified else None,
        delta_physical_at_fixed_K=main_fraction - low_fraction if identified else None,
        delta_physical_bounds=[main_fraction - high_fraction, main_fraction - low_fraction],
        physical_edges=int(np.count_nonzero(weights) // 2), isolated_nodes=int(np.count_nonzero(~positive)),
        complete_spectrum=True, maximum_relative_residual=maximum_residual,
        basis_orthogonality_error=gram_error, spectral_perturbation_bound=perturbation,
        certified_complete_block_ends=ends,
        normalization="D^-1/2(D-W_dist)D^-1/2_isolated_diagonal_zero")


def matched_random_basis(zero_basis, rank, family, fold, replicate):
    n, q = zero_basis.shape
    if not 0 <= q <= rank <= n:
        raise ValueError("main zero block and matched rank differ")
    if q == rank:
        return zero_basis
    rng = np.random.default_rng(np.random.SeedSequence([ROOT_SEED, family, fold, replicate]))
    gaussian = rng.standard_normal((n, rank - q))
    complement = gaussian - zero_basis @ (zero_basis.T @ gaussian) if q else gaussian
    orthogonal, _ = np.linalg.qr(complement, mode="reduced")
    result = np.column_stack((zero_basis, orthogonal))
    if not np.allclose(result.T @ result, np.eye(rank), rtol=ORTHOGONALITY_TOLERANCE,
                       atol=ORTHOGONALITY_TOLERANCE):
        raise ValueError("new matched random basis fails the original Gram tolerance")
    return result


def random_controls(signal, zero_basis, rank, denominator, main_fraction, family, fold):
    q = zero_basis.shape[1]
    if q == rank:
        fraction = projection_fraction(signal, zero_basis, denominator)
        return dict(zero_block_dimension=q, degenerate_fixed_subspace=True, replicate_count=0,
            replicate_indices=[], replicates=[], fixed_subspace_fraction=fraction,
            delta_random=main_fraction - fraction, descriptive_rank=None)
    records = []
    for index in REPLICATE_INDICES:
        basis = matched_random_basis(zero_basis, rank, family, fold, index)
        fraction = projection_fraction(signal, basis, denominator)
        records.append(dict(replicate=index, fraction=fraction, delta=main_fraction - fraction))
    fractions = np.array([record["fraction"] for record in records])
    lower = int(np.count_nonzero(fractions < main_fraction))
    equal = int(np.count_nonzero(fractions == main_fraction))
    return dict(zero_block_dimension=q, degenerate_fixed_subspace=False, root_seed=ROOT_SEED,
        seed_sequence_fields=["root_seed", "family", "fold", "replicate"], family_index=family,
        fold_index=fold, replicate_count=99, replicate_indices=list(REPLICATE_INDICES), replicates=records,
        mean_fraction=float(fractions.mean()), delta_random=main_fraction - float(fractions.mean()),
        descriptive_quantiles={str(value): float(np.quantile(fractions, value)) for value in (.05, .25, .5, .75, .95)},
        descriptive_rank=dict(comparison_items=100, main_ascending_rank_bounds=[lower + 1, lower + equal + 1],
                              resolution=0.01, formal_p_value=False, confidence_interval=False))


def paired_controls(held, center, physical_adjacency, main_values, main_basis, main_block_ends,
                    *, rank, accepted_main_fraction, accepted_denominator, family, fold):
    held, center = np.asarray(held), np.asarray(center)
    if (held.dtype != np.float64 or held.ndim != 2 or center.dtype != np.float64
            or center.shape != (held.shape[1],) or not np.isfinite(held).all()
            or not np.isfinite(center).all() or not np.isfinite(accepted_main_fraction)
            or not 0.0 <= accepted_main_fraction <= 1.0):
        raise ValueError("paired held model input, fitted center or accepted main fraction differs")
    signal = held - center[None, :]
    total = float(np.einsum("ij,ij->", signal, signal))
    if (not np.isfinite(total) or total <= 0.0 or not np.isclose(total, accepted_denominator,
            rtol=ENERGY_TOLERANCE, atol=ENERGY_TOLERANCE)):
        raise ValueError("new controls do not share the accepted complete held denominator")
    zeros = original_zero_block(main_values, main_basis, rank, main_block_ends)
    return dict(physical_nodes=held.shape[1], held_rows=held.shape[0], fixed_K=rank,
        accepted_main_fraction=accepted_main_fraction, accepted_full_held_denominator=accepted_denominator,
        control_full_held_denominator=accepted_denominator, control_computed_full_held_energy=total,
        physical=physical_control(signal, physical_adjacency, rank, accepted_denominator, accepted_main_fraction),
        random=random_controls(signal, zeros, rank, accepted_denominator, accepted_main_fraction, family, fold),
        main_method_rescored=False, main_basis_refit=False, main_K_reselected=False,
        held_mean_reestimated=False, mask_role="coverage_only_not_filled_values_as_truth",
        formal_p_value_or_confidence_interval=False, complete_stage1b_mechanism=False,
        detector_quantity_or_service_performance=False)


def merge_eight_folds(records, expected):
    """Merge only eight complete scalar summaries bound to sole real receipts.

    ``expected`` is supplied after actual dispatch: each family/view key binds
    its new task id and original nodes/rank/rows/graph task/primary task. Nothing
    is pooled across the overlapping folds and no partial replicate set is used.
    """
    if len(expected) != 8 or len(records) != 8:
        raise ValueError("exactly eight prescribed folds and sole receipts are required")
    keyed = {record["family"] + "/" + record["view"]: record for record in records}
    if len(keyed) != 8 or set(keyed) != set(expected):
        raise ValueError("fold coverage has a missing, repeated or extra coordinate")
    rows = []
    for key, target in expected.items():
        result = keyed[key]
        identity = (result["scheduler_task_id"], result["physical_nodes"], result["fixed_K"],
                    result["held_rows"], result["original_graph_task"], result["original_primary_task"])
        if identity != (target["task_id"], target["nodes"], target["rank"], target["rows"],
                        target["graph_task"], target["primary_task"]):
            raise ValueError("fold identity differs from its sole receipt/original binding")
        if result["state"] != "PAIRED_TRAINING_INTERNAL_CONTROLS_PUBLISHED_ONLY":
            raise ValueError("fold is not a complete paired-control publication")
        primary = result["accepted_main_fraction"]
        physical, random = result["physical"], result["random"]
        bounds = physical["delta_physical_bounds"]
        expected_bounds = [primary - physical["captured_fraction_upper"],
                           primary - physical["captured_fraction_lower"]]
        if not np.allclose(bounds, expected_bounds, rtol=0.0, atol=1.0e-12):
            raise ValueError("physical paired bounds do not match this fold's main fraction")
        low, high, rank = physical["lower_complete_block_rank"], physical["upper_complete_block_rank"], target["rank"]
        if physical["exact_rank_K_status"] == "identified":
            if low != rank or high != rank:
                raise ValueError("point physical comparison does not have exact matched rank")
        elif (physical["exact_rank_K_status"] != "not_identified" or not low < rank < high
              or physical["captured_fraction_at_fixed_K"] is not None):
            raise ValueError("physical degeneracy has not retained its complete-block interval")
        if random["degenerate_fixed_subspace"]:
            if (random["zero_block_dimension"] != rank or random["replicate_count"] != 0
                    or random["replicate_indices"] or random["replicates"]):
                raise ValueError("degenerate random control fabricates independent replicates")
            random_fraction = random["fixed_subspace_fraction"]
        else:
            if (random["replicate_count"] != 99 or random["replicate_indices"] != list(REPLICATE_INDICES)
                    or [item["replicate"] for item in random["replicates"]] != list(REPLICATE_INDICES)):
                raise ValueError("random indices must cover 0..98 exactly once within each fold")
            fractions = np.array([item["fraction"] for item in random["replicates"]])
            if not np.isfinite(fractions).all():
                raise ValueError("random scalar fractions are not finite")
            random_fraction = float(fractions.mean())
        if not np.isclose(random["delta_random"], primary - random_fraction, rtol=0.0, atol=1.0e-12):
            raise ValueError("random paired difference does not match this fold's complete controls")
        rows.append(dict(key=key, task_id=target["task_id"], N=target["nodes"], K=rank,
            main_fraction=primary, physical_rank_status=physical["exact_rank_K_status"],
            delta_physical_at_fixed_K=physical["delta_physical_at_fixed_K"],
            delta_physical_bounds=bounds, zero_block_dimension=random["zero_block_dimension"],
            random_replicates=random["replicate_count"], random_fraction=random_fraction,
            delta_random=random["delta_random"]))
    return dict(state="EIGHT_FOLD_PAIRED_CONTROL_SCALAR_MERGE_ONLY", folds=rows,
        fold_count=8, folds_pooled_as_independent_networks=False, formal_p_value_or_confidence_interval=False,
        complete_stage1b_mechanism=False, detector_quantity_or_service_performance=False)
