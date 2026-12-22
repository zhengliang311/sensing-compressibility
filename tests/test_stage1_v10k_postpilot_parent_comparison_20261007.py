"""New synthetic contracts only: no real result arrays or evidence-file reads."""

from copy import deepcopy

import numpy as np
import pytest

from scripts.revision import stage1_v10k_postpilot_parent_comparison_20261007 as comparison


def inputs(sequence=2):
    parent, interval, boundary, lower, nl, upper, nu, run, job = comparison.TARGETS[sequence]
    left = np.linspace(interval[0] + 1e-5, boundary - 1e-5, nl)
    right = np.linspace(boundary + 1e-5, interval[1] - 1e-5, nu)
    pv, pe, uv, ue = np.r_[left, right], np.ones(nl + nu), right.copy(), np.ones(nu)
    def summary(values, energy, bounds):
        return dict(comparison.IDENTITY, status="complete", interval=bounds, n_eigenpairs=len(values),
            tol=1e-9, max_relative_residual_allowed=1e-7, parseval_total_energy=comparison.PARSEVAL_TOTAL,
            eigenvalue_min=float(values[0]), eigenvalue_max=float(values[-1]),
            modal_energy_sum=float(np.sum(energy)), relative_residual_max=5e-8,
            captured_energy_fraction=float(np.sum(energy)) / comparison.PARSEVAL_TOTAL,
            validation=dict(performed=False, reason="not requested"))
    ls, us, ps = summary(left, np.ones(nl), [interval[0], boundary]), summary(uv, ue, [boundary, interval[1]]), summary(pv, pe, interval)
    review = dict(sequence=sequence - 1, parent_prefix=parent, boundary=boundary,
        accepted_leaf_prefixes=[lower], accepted_count=nl, parent_diagnostic_count=nl + nu,
        diagnostic_lower_count=nl, boundary_review_passed=True, left_max=float(left[-1]),
        right_min=float(right[0]), gap=float(right[0] - left[-1]),
        spectral_match_max_abs=0., modal_match_max_abs=0.)
    pub = dict(sequence=sequence, prefix=upper, run_id=run, slurm_job_id=job,
        interval=us["interval"], state="COMPLETED", json_published_last=True, tol=1e-9, residual_gate=1e-7,
        validation={key: us[key] for key in ("n_eigenpairs", "eigenvalue_min", "eigenvalue_max",
                    "relative_residual_max", "captured_energy_fraction")})
    return [sequence, review, ls, pub, us, ps, pv, pe, uv, ue]


@pytest.mark.parametrize("sequence", [2, 4])
def test_fixed_targets_return_preparation_only_without_mutation(sequence):
    args = inputs(sequence)
    before = deepcopy(args)
    result = comparison.compare_parent(*args)
    assert result["state"] == "PREPARATION_ONLY" and result["count_difference"] == 0
    assert result["execution_status"] == "HPC_FILE_BINDING/SLURM_ENTRY_PENDING"
    assert result["scientific_execution_authorized"] is False
    assert not any("accept" in key for key in result)
    assert result["total_modal_energy_difference"] == 0
    assert args[:6] == before[:6]
    for actual, old in zip(args[6:], before[6:]):
        np.testing.assert_array_equal(actual, old)


@pytest.mark.parametrize("sequence", [1, 6, 8, 2.0])
def test_other_coordinates_are_rejected(sequence):
    args = inputs()
    args[0] = sequence
    with pytest.raises(ValueError, match="only sequences"):
        comparison.compare_parent(*args)


@pytest.mark.parametrize("index,key,value", [
    (1, "boundary_review_passed", False), (1, "accepted_count", 163),
    (1, "modal_match_max_abs", 2e-6), (2, "interval", [1.04375, 1.046]),
    (3, "state", "RUNNING"), (3, "json_published_last", False),
    (3, "run_id", "other"), (4, "matrix_sha256", "other"),
    (5, "parseval_total_energy", 1.), (5, "n_eigenpairs", 360)])
def test_incorrect_identity_or_settled_dependency_holds(index, key, value):
    args = inputs()
    args[index][key] = value
    with pytest.raises(ValueError):
        comparison.compare_parent(*args)


@pytest.mark.parametrize("kind", ["missing_validation", "wrong_validation", "residual_failure",
    "nan", "wrong_shape", "duplicate", "negative_energy", "boundary", "spectral", "modal"])
def test_new_upper_or_parent_mismatch_holds(kind):
    args = inputs()
    if kind == "missing_validation": args[3].pop("validation")
    elif kind == "wrong_validation": args[3]["validation"]["n_eigenpairs"] -= 1
    elif kind == "residual_failure":
        args[3]["validation"]["relative_residual_max"] = args[4]["relative_residual_max"] = 2e-7
    elif kind == "nan": args[6][3] = np.nan
    elif kind == "wrong_shape": args[9] = args[9][:-1]
    elif kind == "duplicate": args[8][4] = args[8][3]
    elif kind == "negative_energy": args[9][4] = -1.
    elif kind == "boundary": args[6][164] = comparison.TARGETS[2][2]
    elif kind == "spectral": args[8][4] += 2e-8
    elif kind == "modal":
        args[9][4] += 2e-6
        args[4]["modal_energy_sum"] = float(np.sum(args[9]))
        args[4]["captured_energy_fraction"] = args[4]["modal_energy_sum"] / comparison.PARSEVAL_TOTAL
        args[3]["validation"]["captured_energy_fraction"] = args[4]["captured_energy_fraction"]
    with pytest.raises(ValueError):
        comparison.compare_parent(*args)


def test_aggregate_difference_is_reported_not_an_invented_gate():
    args = inputs()
    args[9] += 6e-7
    args[4]["modal_energy_sum"] = float(np.sum(args[9]))
    args[4]["captured_energy_fraction"] = args[4]["modal_energy_sum"] / comparison.PARSEVAL_TOTAL
    args[3]["validation"]["captured_energy_fraction"] = args[4]["captured_energy_fraction"]
    result = comparison.compare_parent(*args)
    assert result["modal_match_max_abs"] < comparison.MODAL_ATOL
    assert result["total_modal_energy_difference"] > comparison.MODAL_ATOL
