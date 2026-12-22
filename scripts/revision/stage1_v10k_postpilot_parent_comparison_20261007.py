"""Preparation-only, in-memory comparison of frozen sequence 2/4 parent modes.

No files, residual arrays, eigensolver, execution entry or acceptance publication
are used here. A future reviewed compute entry must bind every supplied input.
"""

import math

import numpy as np

BOUNDARY_ATOL = SPECTRAL_ATOL = 1e-8
MODAL_ATOL = 1e-6
PARSEVAL_TOTAL = 15915.344416774478
IDENTITY = dict(scale_id="tamu_voltage_N10000", subset="L1+L2+L3+L4", omega=10.0,
    matrix_sha256="ce40e2cc6a0d160bc7f79b32b43a1d9abeedb91327c813589c4d7cbbfc7a28c1",
    spectral_contract="parseval_full_lifted_projector_v2")
# Parent prefix, interval, boundary, lower prefix/count, upper prefix/count, run/job.
TARGETS = {
    2: ("all4_w10_104375_105000", [1.04375, 1.05], 1.046875,
        "all4_w10_10437500_10468750_recert_r2", 164,
        "all4_w10_10468750_10500000_recert_r2", 197,
        "seq2_10468750_10500000_r2_slurm_20261006T074837Z", "19254"),
    4: ("all4_w10_105000_105625", [1.05, 1.05625], 1.053125,
        "all4_w10_10500000_10531250_recert_r3", 183,
        "all4_w10_10531250_10562500_recert_r2", 175,
        "seq4_10531250_10562500_r2_slurm_20261006T080942Z", "19261"),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def same(record, expected, label):
    require(all(record.get(key) == value for key, value in expected.items()),
            f"{label} binding differs")


def scalar(record, key):
    value = float(record[key])
    require(math.isfinite(value), f"nonfinite {key}")
    return value


def close(actual, expected, label, absolute=1e-14):
    require(math.isclose(actual, expected, rel_tol=1e-12, abs_tol=absolute),
            f"{label} summary differs")


def compare_parent(sequence, lower_review, lower_summary, upper_publication,
                   upper_summary, parent_summary, parent_values, parent_energy,
                   upper_values, upper_energy):
    """Compare new upper modes; reuse, rather than recompute, the settled lower review."""
    require(type(sequence) is int and sequence in TARGETS, "only sequences 2/4 are supported")
    parent, interval, boundary, lower, nl, upper, nu, run, job = TARGETS[sequence]
    for summary in (lower_summary, upper_summary, parent_summary):
        same(summary, IDENTITY, "canonical identity")
        close(scalar(summary, "parseval_total_energy"), PARSEVAL_TOTAL, "Parseval total", 1e-9)
        require(scalar(summary, "modal_energy_sum") >= 0, "negative summary energy")
    same(parent_summary, dict(interval=interval, n_eigenpairs=nl + nu), "historical parent")
    for summary, bounds, count in ((lower_summary, [interval[0], boundary], nl),
                                   (upper_summary, [boundary, interval[1]], nu)):
        same(summary, dict(status="complete", interval=bounds, n_eigenpairs=count,
             tol=1e-9, max_relative_residual_allowed=1e-7), "accepted child summary")
    same(lower_review, dict(sequence=sequence - 1, parent_prefix=parent, boundary=boundary,
        accepted_leaf_prefixes=[lower], accepted_count=nl, parent_diagnostic_count=nl + nu,
        diagnostic_lower_count=nl, boundary_review_passed=True), "settled lower review")
    for key, limit in (("spectral_match_max_abs", SPECTRAL_ATOL),
                       ("modal_match_max_abs", MODAL_ATOL)):
        require(0 <= scalar(lower_review, key) <= limit, "settled lower comparison differs")
    same(upper_publication, dict(sequence=sequence, prefix=upper, run_id=run,
        slurm_job_id=job, interval=[boundary, interval[1]], state="COMPLETED",
        json_published_last=True, tol=1e-9, residual_gate=1e-7), "upper publication")
    validation = upper_publication.get("validation", {})
    for key in ("n_eigenpairs", "eigenvalue_min", "eigenvalue_max",
                "relative_residual_max", "captured_energy_fraction"):
        require(key in validation and validation[key] == upper_summary[key],
                "original upper all-record validation differs")
    require(0 <= scalar(validation, "relative_residual_max") <= 1e-7,
            "original upper residual validation failed")
    # These are scalar mode arrays supplied by a caller, never loaded here.
    pv, pe, uv, ue = [np.asarray(array, dtype=np.float64) for array in
                     (parent_values, parent_energy, upper_values, upper_energy)]
    for values, energy, count in ((pv, pe, nl + nu), (uv, ue, nu)):
        require(values.shape == energy.shape == (count,) and
                np.all(np.isfinite(values)) and np.all(np.isfinite(energy)),
                "mode array shape/count/finite contract differs")
        require(np.all(np.diff(values) > 0), "mode spectrum is not strictly ordered")
        require(np.all(energy >= 0), "negative modal energy")
    mask = pv > boundary
    require(np.count_nonzero(pv < boundary) == nl and np.count_nonzero(mask) == nu,
            "parent diagnostic boundary split differs")
    for summary, values, energy in ((parent_summary, pv, pe), (upper_summary, uv, ue)):
        close(scalar(summary, "eigenvalue_min"), float(values[0]), "mode minimum")
        close(scalar(summary, "eigenvalue_max"), float(values[-1]), "mode maximum")
        close(scalar(summary, "modal_energy_sum"), float(np.sum(energy)), "mode energy", 1e-9)
    left = scalar(lower_summary, "eigenvalue_max")
    close(scalar(lower_review, "left_max"), left, "settled left maximum")
    close(scalar(lower_review, "right_min"), float(pv[mask][0]), "diagnostic right minimum")
    close(scalar(lower_review, "gap"), float(pv[mask][0]) - left, "settled boundary gap")
    require(scalar(lower_summary, "eigenvalue_min") > interval[0] + BOUNDARY_ATOL
            and left < boundary - BOUNDARY_ATOL and uv[0] > boundary + BOUNDARY_ATOL
            and pv[nl - 1] < boundary - BOUNDARY_ATOL and pv[nl] > boundary + BOUNDARY_ATOL
            and pv[0] > interval[0] + BOUNDARY_ATOL
            and max(pv[-1], uv[-1]) < interval[1] - BOUNDARY_ATOL,
            "declared coverage boundary intersects the spectrum")
    spectral = float(np.max(np.abs(uv - pv[mask])))
    modal = float(np.max(np.abs(ue - pe[mask])))
    require(spectral <= SPECTRAL_ATOL and modal <= MODAL_ATOL,
            "upper per-mode parent comparison differs")
    child_energy = scalar(lower_summary, "modal_energy_sum") + float(np.sum(ue))
    return dict(state="PREPARATION_ONLY", execution_status="HPC_FILE_BINDING/SLURM_ENTRY_PENDING",
        scientific_execution_authorized=False, sequence=sequence, parent_prefix=parent,
        child_prefixes=[lower, upper], parent_interval=list(interval), boundary=boundary,
        child_count=nl + nu, parent_diagnostic_count=pv.size, count_difference=0,
        boundary_gap=float(uv[0]) - left, spectral_match_max_abs=spectral,
        modal_match_max_abs=modal, child_modal_energy_sum=child_energy,
        parent_diagnostic_modal_energy_sum=float(np.sum(pe)),
        total_modal_energy_difference=child_energy - float(np.sum(pe)),
        upper_modal_energy_difference=float(np.sum(ue)) - float(np.sum(pe[mask])))
