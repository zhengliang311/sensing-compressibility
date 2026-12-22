"""New synthetic matrices: residual, subspace and conditional-count failures."""
import json

import numpy as np
import pytest
from scipy.sparse import csr_matrix

from scripts.revision.stage1_interval_reference_diagnostics_20261017 import (
    diagnose_interval, endpoint_counts, true_residuals,
)


def modal(signal, vectors, layer_count):
    collapsed = vectors.reshape(layer_count, signal.shape[1], -1).sum(axis=0)
    return np.sum((signal @ collapsed) ** 2, axis=0), float(layer_count * np.sum(signal ** 2))


def diagnose(a, values, vectors, *, lower=1.5, upper=3.5, counts=(1, 3), signal=None):
    if signal is None:
        signal = np.array([[1., 2., 3., 4.], [-1., -2., -3., -4.]])
    return diagnose_interval(csr_matrix(a), values, vectors, np.zeros(len(values)),
        signal, 1, modal, lower, upper, [lower, upper], counts)


def test_rotated_exact_subspace_has_invariant_energy_and_zero_error():
    a = np.diag([1., 2., 2., 4.])
    rotation = np.array([[.6, -.8], [.8, .6]])
    u = np.eye(4)[:, 1:3] @ rotation
    result = diagnose(a, [2., 2.], u)
    assert result["projector_estimate"]["available"] is True
    assert result["projector_estimate"]["beta"] < 1e-14
    assert result["corrected_captured_energy_fraction"] == pytest.approx(13/30)
    assert abs(result["raw_to_corrected_energy_fraction_change"]) < 1e-14
    assert result["scientific_acceptance_or_merge_performed"] is False
    json.dumps(result, allow_nan=False)


def test_nonorthogonal_vectors_correct_basis_energy_not_raw_column_energy():
    a = np.diag([1., 2., 3., 4.])
    u = np.eye(4)[:, 1:3] @ np.array([[1., 1.], [0., .5]])
    result = diagnose(a, [2., 3.], u)
    assert result["raw_gram_defect_spectral_norm"] > .5
    assert result["corrected_gram_defect_spectral_norm"] < 1e-14
    assert result["raw_captured_energy_fraction"] != pytest.approx(13/30)
    assert result["corrected_captured_energy_fraction"] == pytest.approx(13/30)


def test_external_leakage_bound_covers_actual_projector_and_signal_error():
    a = np.diag([1., 2., 3., 4.])
    angle = .03
    u = np.eye(4)[:, 1:3].copy()
    u[:, 0] = [np.sin(angle), np.cos(angle), 0., 0.]
    result = diagnose(a, [2., 3.], u)
    bound = result["projector_estimate"]
    actual_projector_error = np.linalg.norm(u @ u.T - np.diag([0., 1., 1., 0.]), 2)
    assert actual_projector_error <= bound["beta"]
    assert bound["corrected_energy_fraction_interval"][0] <= 13/30 <= bound["corrected_energy_fraction_interval"][1]
    assert result["raw_true_residual_over_unchanged_limit_count"] == 1
    assert bound["full_stage1_energy_or_cutoff_claim"] is False


def test_incorrect_inertia_disallows_completeness_or_projector_bound():
    result = diagnose(np.diag([1., 2., 3., 4.]), [2., 3.], np.eye(4)[:, 1:3], counts=(1, 4))
    assert result["projector_estimate"]["available"] is False
    assert result["diagnostics_complete"] is False
    assert "count differs" in result["projector_estimate"]["reason"]


def test_rank_deficiency_does_not_let_qr_invent_a_complete_subspace():
    u = np.column_stack((np.eye(4)[:, 1], np.eye(4)[:, 1]))
    result = diagnose(np.diag([1., 2., 3., 4.]), [2., 2.], u)
    assert result["numerical_rank"] == 1
    assert result["projector_estimate"]["available"] is False
    assert "corrected_captured_energy_fraction" not in result


def test_outside_ritz_value_and_missing_endpoints_withhold_bound():
    result = diagnose(np.diag([1., 2., 3., 4.]), [1., 2.], np.eye(4)[:, :2])
    assert result["projector_estimate"]["available"] is False
    assert "outside" in result["projector_estimate"]["reason"]
    assert endpoint_counts([1.5, 3.6], [1, 3], 1.5, 3.5)["available"] is False


def test_independent_true_residual_normalizes_vector_length():
    a = csr_matrix(np.diag([1., 2.]))
    u = np.array([[2.], [2.]])
    absolute, relative, norms = true_residuals(a, np.array([1.5]), u)
    assert norms[0] == pytest.approx(np.sqrt(8))
    assert absolute[0] == pytest.approx(.5)
    assert relative[0] == pytest.approx(1/3)


def test_frozen_multilayer_energy_uses_full_lift_normalization():
    a = np.diag([1., 2., 3., 4.])
    signal = np.array([[1., 2.], [-1., -2.]])
    result = diagnose_interval(csr_matrix(a), np.array([2., 3.]), np.eye(4)[:, 1:3],
        np.zeros(2), signal, 2, modal, 1.5, 3.5, [1.5, 3.5], [1, 3])
    assert result["parseval_total_energy"] == 20
    assert result["corrected_captured_energy_fraction"] == pytest.approx(.5)


@pytest.mark.parametrize("distance,passed", [(1e-9, False), (2e-8, True)])
def test_strict_interior_does_not_replace_unchanged_boundary_exclusion(distance, passed):
    value = 1.5 + distance
    result = diagnose(np.diag([1., value, 3., 4.]), [value, 3.], np.eye(4)[:, 1:3])
    assert result["projector_estimate"]["available"] is True
    assert result["unchanged_boundary_exclusion"] == 1e-8
    assert result["unchanged_boundary_exclusion_satisfied"] is passed


@pytest.mark.parametrize("corrected,boundary,status,code", [
    (1e-8, True, "reference_completed", 0),
    (3e-7, True, "reference_residual_failed", 1),
    (1e-8, False, "reference_diagnostic_hold", 1),
])
def test_reference_exit_records_raw_failure_but_uses_corrected_requirement(
        monkeypatch, corrected, boundary, status, code):
    from types import SimpleNamespace
    from scripts.revision import stage1_t4124_reference_solver_20261017 as solver
    operator = csr_matrix(np.diag([.96, .961]))
    original = SimpleNamespace(REGISTRY="synthetic_registry",
        load_scale=lambda *args: ({"system": "synthetic", "cache_path": "synthetic"},
                                  {"X": np.array([[1., 2.], [-1., -2.]])}),
        build_operator=lambda *args: operator, modal_energy=modal)
    monkeypatch.setattr(solver, "load_original", lambda path: original)
    monkeypatch.setattr(solver, "solve_reference", lambda *args: (
        np.array([.96, .961]), np.eye(2), np.array([3e-7, 1e-8]),
        {"eps_converged_reason": 1, "inertia_shifts": [.95625, .9625], "inertia_counts": [0, 2]}))
    monkeypatch.setattr(solver, "diagnose_interval", lambda *args, **kwargs: ({
        "raw_true_relative_residual": {"max": 3e-7},
        "reported_relative_residual": {"max": 3e-7},
        "corrected_true_relative_residual": {"max": corrected},
        "corrected_modal_energy_sum": 1., "diagnostics_complete": True,
        "unchanged_boundary_exclusion_satisfied": boundary}, {
            "eigenvalues": np.array([.96, .961]), "modal_energy": np.array([.5, .5]),
            "relative_residual": np.array([corrected, corrected])}))
    monkeypatch.setattr(solver, "write_scalar_archive", lambda *args: None)
    report = {}
    monkeypatch.setattr(solver, "write_report", lambda output, value: report.update(value))
    monkeypatch.setattr("sys.argv", ["solver", "--original-solver", "synthetic.py",
                                   "--out-prefix", "synthetic_reference_no_file"])
    assert solver.main() == code
    assert report["status"] == status
    assert report["raw_baseline_residual_requirement_satisfied"] is False
    assert report["scientific_acceptance_or_merge_performed"] is False


def test_fixture_error_is_retained_without_loading_original_data(monkeypatch):
    from scripts.revision import stage1_t4124_reference_solver_20261017 as solver
    monkeypatch.setattr(solver, "load_original", lambda *args: pytest.fail("fixture loaded project data"))
    def unsupported():
        raise RuntimeError("synthetic missing inertia API")
    monkeypatch.setattr(solver, "fixture_only", unsupported)
    report = {}
    monkeypatch.setattr(solver, "write_report", lambda output, value: report.update(value))
    monkeypatch.setattr("sys.argv", ["solver", "--fixture-only"])
    assert solver.main() == 1
    assert report["status"] == "fixture_error"
    assert report["project_scientific_data_read"] is False


def test_runtime_mismatch_holds_before_petsc_matrix_or_setup(monkeypatch):
    from types import SimpleNamespace
    from scripts.revision import stage1_t4124_reference_solver_20261017 as solver
    petsc = SimpleNamespace(Sys=SimpleNamespace(getVersion=lambda: (3, 99, 0)))
    slepc = SimpleNamespace(Sys=SimpleNamespace(getVersion=lambda: (3, 14, 2)))
    monkeypatch.setitem(__import__("sys").modules, "petsc4py", SimpleNamespace(PETSc=petsc))
    monkeypatch.setitem(__import__("sys").modules, "slepc4py", SimpleNamespace(init=lambda args: None, SLEPc=slepc))
    with pytest.raises(RuntimeError, match="original reference runtime differs") as exc:
        solver.solve_reference(csr_matrix(np.eye(4)))
    assert '"petsc": "3.99.0"' in str(exc.value)


@pytest.mark.parametrize("node,uid,task", [("node007", 1004, "t9000"),
    ("node004", 0, "t9000"), ("node004", 1004, "")])
def test_fixture_context_rejection_precedes_any_slepc_call(monkeypatch, node, uid, task):
    from scripts.revision import stage1_t4124_reference_solver_20261017 as solver
    monkeypatch.setattr(solver.socket, "gethostname", lambda: node)
    monkeypatch.setattr(solver.os, "getuid", lambda: uid, raising=False)
    monkeypatch.setattr(solver.os, "getgid", lambda: 1008, raising=False)
    monkeypatch.setenv("SCHEDULEURM_TASK_ID", task)
    monkeypatch.setattr(solver, "solve_reference", lambda *args, **kwargs: pytest.fail("unexpected SLEPc request"))
    with pytest.raises(RuntimeError, match="scheduled CPU compute-node context"):
        solver.fixture_only()


@pytest.mark.parametrize("rank_deficient", [False, True])
def test_reference_scalar_payload_retains_new_results_without_vectors(rank_deficient):
    from io import BytesIO
    values = np.array([2., 3.])
    vectors = np.eye(4)[:, 1:3].copy()
    if rank_deficient:
        vectors[:, 1] = vectors[:, 0]
        values[1] = values[0]
    signal = np.array([[1., 2., 3., 4.], [-1., -2., -3., -4.]])
    result, payload = diagnose_interval(csr_matrix(np.diag([1., 2., 3., 4.])),
        values, vectors, np.array([3e-7, 1e-8]), signal, 1, modal,
        1.5, 3.5, [1.5, 3.5], [1, 3], return_reference_scalars=True)
    assert all(array.shape == (2,) for array in payload.values())
    assert np.array_equal(payload["raw_eigenvalues"], values)
    assert np.array_equal(payload["raw_reported_relative_residual"], [3e-7, 1e-8])
    assert not any("vector" in name and name != "raw_vector_norm" for name in payload)
    if rank_deficient:
        assert result["numerical_rank"] == 1
        assert "eigenvalues" not in payload
        assert "modal_energy" not in payload
        assert "relative_residual" not in payload
    else:
        assert np.array_equal(payload["eigenvalues"], [2., 3.])
        assert payload["modal_energy"].sum() == pytest.approx(result["corrected_modal_energy_sum"])
        assert payload["relative_residual"].max() == pytest.approx(result["corrected_true_relative_residual"]["max"])
    stream = BytesIO()
    np.savez(stream, **payload)
    assert stream.tell() < 65536
    stream.seek(0)
    with np.load(stream, allow_pickle=False) as archive:
        assert set(archive.files) == set(payload)
        assert all(archive[name].shape == (2,) for name in archive.files)
