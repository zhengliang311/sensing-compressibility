"""One new reference-only solve of t4124's fixed interval; never publishes science."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import socket
import sys
import time
import traceback

import numpy as np

try:
    from stage1_interval_reference_diagnostics_20261017 import diagnose_interval
except ModuleNotFoundError:
    from scripts.revision.stage1_interval_reference_diagnostics_20261017 import diagnose_interval

LOWER, UPPER, TOL, RESIDUAL_LIMIT = 0.95625, 0.9625, 1e-9, 1e-7
SCALE, SUBSET, OMEGA = "tamu_voltage_N10000", ("L1", "L2", "L3", "L4"), 10.0


def load_original(path):
    spec = importlib.util.spec_from_file_location("original_stage1_slepc_reference", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("original installed solver module unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _event(event, **fields):
    print(json.dumps({"event": event, **fields}, sort_keys=True), flush=True)


def solve_reference(csr, original=None, lower=LOWER, upper=UPPER):
    """Original solver core plus inertia/vector diagnostics before EPS destruction."""
    import slepc4py
    slepc4py.init([])
    from petsc4py import PETSc
    from slepc4py import SLEPc

    runtime = {"python": sys.version.split()[0], "numpy": np.__version__,
               "petsc": ".".join(map(str, PETSc.Sys.getVersion())),
               "slepc": ".".join(map(str, SLEPc.Sys.getVersion()))}
    expected_runtime = {"python": "3.10.14", "numpy": "2.1.3",
                        "petsc": "3.14.0", "slepc": "3.14.2"}
    if runtime != expected_runtime:
        raise RuntimeError("original reference runtime differs: " + json.dumps(runtime, sort_keys=True))
    if original is not None:
        matrix = original.create_petsc_matrix(csr, PETSc)
    else:
        if PETSc.COMM_WORLD.getSize() != 1:
            raise RuntimeError("reference fixture requires one MPI rank")
        matrix = PETSc.Mat().createAIJ(size=csr.shape,
            csr=(csr.indptr, csr.indices, csr.data), comm=PETSc.COMM_SELF)
    eps = SLEPc.EPS().create(comm=PETSc.COMM_SELF)
    try:
        eps.setOperators(matrix)
        PETSc.Options()["eps_monitor"] = None
        eps.setFromOptions()
        eps.setProblemType(SLEPc.EPS.ProblemType.HEP)
        eps.setType(SLEPc.EPS.Type.KRYLOVSCHUR)
        eps.setWhichEigenpairs(SLEPc.EPS.Which.ALL)
        eps.setInterval(lower, upper)
        eps.setTolerances(tol=TOL, max_it=100000)
        transform = eps.getST()
        transform.setType(SLEPc.ST.Type.SINVERT)
        ksp = transform.getKSP()
        ksp.setType(PETSc.KSP.Type.PREONLY)
        ksp.getPC().setType(PETSc.PC.Type.CHOLESKY)
        if not hasattr(eps, "getKrylovSchurInertias"):
            raise RuntimeError("installed SLEPc lacks required endpoint inertia API")
        _event("reference_slepc_setup_start", interval=[lower, upper])
        started = time.monotonic()
        eps.setUp()
        setup_s = time.monotonic() - started
        _event("reference_slepc_setup_complete", setup_time_s=setup_s)
        started = time.monotonic()
        eps.solve()
        solve_s = time.monotonic() - started
        reason, iterations, count = int(eps.getConvergedReason()), int(eps.getIterationNumber()), int(eps.getConverged())
        shifts, inertias = eps.getKrylovSchurInertias()
        _event("reference_slepc_solve_complete", solve_time_s=solve_s,
                           converged_reason=reason, iteration_count=iterations, n_eigenpairs=count)
        values, errors = np.empty(count), np.empty(count)
        vectors = np.empty((csr.shape[0], count))
        vector = matrix.createVecRight()
        try:
            for index in range(count):
                values[index] = float(np.real(eps.getEigenpair(index, vector)))
                vectors[:, index] = np.asarray(vector.getArray(readonly=True), dtype=float)
                errors[index] = float(eps.computeError(index, SLEPc.EPS.ErrorType.RELATIVE))
        finally:
            vector.destroy()
        order = np.argsort(values, kind="stable")
        return values[order], vectors[:, order], errors[order], {
            "setup_time_s": setup_s, "solve_time_s": solve_s,
            "eps_converged_reason": reason, "eps_iteration_count": iterations,
            "inertia_shifts": np.asarray(shifts).tolist(), "inertia_counts": np.asarray(inertias).tolist(),
            "true_residual_convergence_option_requested": False,
            "runtime": runtime,
        }
    finally:
        eps.destroy()
        matrix.destroy()


def fixture_only():
    """Exercise the actual installed SLEPc path, without any project data."""
    node = socket.gethostname().split(".", 1)[0]
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7))
            or (os.getuid(), os.getgid()) != (1004, 1008)
            or not (task.startswith("t") and task[1:].isdigit())):
        raise RuntimeError("reference fixture requires the scheduled CPU compute-node context")
    from scipy.sparse import diags
    lower, upper = .401, .449
    operator = diags(np.arange(1, 257, dtype=float) / 256.0, format="csr")
    values, vectors, errors, timing = solve_reference(operator, lower=lower, upper=upper)
    # A synthetic signal only; this mode never imports the original module/cache.
    signal = np.vstack((np.ones(256), -np.ones(256)))

    def fixture_modal(centered, u, layer_count):
        return np.sum((centered @ u) ** 2, axis=0), float(np.sum(centered ** 2))

    result = diagnose_interval(operator, values, vectors, errors, signal, 1,
        fixture_modal, lower, upper, timing["inertia_shifts"], timing["inertia_counts"])
    counts = result["endpoint_inertia"]
    expected_values = np.arange(103, 115, dtype=float) / 256.0
    passed = (timing["eps_converged_reason"] > 0 and len(values) == 12
        and counts.get("lower") == 102 and counts.get("upper") == 114
        and np.max(np.abs(values - expected_values)) <= TOL
        and result["diagnostics_complete"]
        and result["raw_true_relative_residual"]["max"] <= RESIDUAL_LIMIT
        and result["corrected_true_relative_residual"]["max"] <= RESIDUAL_LIMIT
        and result["reported_relative_residual"]["max"] <= RESIDUAL_LIMIT)
    return {"status": "fixture_pass" if passed else "fixture_failed",
            "fixture_only": True, "project_scientific_data_read": False,
            "scientific_acceptance_or_merge_performed": False,
            "scheduler_task_id": task, "node": node, "uid": 1004, "gid": 1008,
            "interval": [lower, upper], "tol": TOL,
            "max_relative_residual_allowed": RESIDUAL_LIMIT,
            "expected_count": 12, "n_eigenpairs": len(values),
            "expected_endpoint_inertias": [102, 114],
            "expected_eigenvalue_abs_difference_max": float(np.max(np.abs(values - expected_values))) if len(values) == 12 else None,
            "timing_and_solver": timing, "diagnostics": result}, (0 if passed else 1)


def write_report(output, report):
    encoded = json.dumps(report, sort_keys=True, allow_nan=False)
    if len(encoded.encode("utf-8")) > 65536:
        raise RuntimeError("reference diagnostic summary exceeds 64 KiB")
    if output is not None:
        with output.open("x", encoding="utf-8") as stream:
            stream.write(encoded + "\n")
    print(encoded, flush=True)


def write_scalar_archive(path, scalars):
    """Preserve new reference scalars remotely; never vectors or canonical output."""
    with path.open("xb") as stream:
        np.savez(stream, **scalars)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original-solver", type=Path)
    parser.add_argument("--out-prefix", type=Path)
    parser.add_argument("--fixture-only", action="store_true")
    args = parser.parse_args()
    output = args.out_prefix.with_suffix(".json") if args.out_prefix is not None else None
    if output is not None and output.exists():
        raise RuntimeError("reference output already exists; never overwrite or replay")
    if args.fixture_only:
        try:
            report, code = fixture_only()
        except Exception as exc:
            report, code = {"status": "fixture_error", "fixture_only": True,
                "project_scientific_data_read": False,
                "scientific_acceptance_or_merge_performed": False,
                "error_type": type(exc).__name__, "error": str(exc)}, 1
            traceback.print_exc()
        write_report(output, report)
        return code
    if args.original_solver is None or output is None:
        parser.error("normal reference mode requires --original-solver and --out-prefix")
    scalar_archive = args.out_prefix.with_suffix(".npz")
    if scalar_archive.exists():
        raise RuntimeError("reference scalar archive already exists; never overwrite or replay")
    report = {
        "status": "reference_error", "reference_only": True,
        "scientific_acceptance_or_merge_performed": False,
        "scale_id": SCALE, "subset": "+".join(SUBSET), "omega": OMEGA,
        "interval": [LOWER, UPPER], "tol": TOL,
        "max_relative_residual_allowed": RESIDUAL_LIMIT,
        "spectral_contract": "parseval_full_lifted_projector_v2",
        "source_solver": str(args.original_solver),
        "old_failed_results_read": False, "eigenvectors_saved": False,
        "full_stage1_energy_or_cutoff_claim": False,
        "run_started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    code = 1
    try:
        original = load_original(args.original_solver)
        row, cache = original.load_scale(SCALE, original.REGISTRY)
        signal = np.asarray(cache["X"], dtype=float)
        centered = signal - signal.mean(axis=0, keepdims=True)
        operator = original.build_operator(cache, SUBSET, OMEGA)
        values, vectors, errors, timing = solve_reference(operator, original)
        report.update(timing, matrix_shape=list(operator.shape), matrix_nnz=int(operator.nnz),
                      system=row["system"], cache_path=row["cache_path"], n_eigenpairs=len(values))
        diagnostics, scalars = diagnose_interval(operator, values, vectors, errors, centered,
            len(SUBSET), original.modal_energy, LOWER, UPPER,
            timing["inertia_shifts"], timing["inertia_counts"], RESIDUAL_LIMIT,
            return_reference_scalars=True)
        report["diagnostics"] = diagnostics
        write_scalar_archive(scalar_archive, scalars)
        report.update(reference_scalar_archive=str(scalar_archive),
            reference_scalar_archive_fields=sorted(scalars),
            reference_scalar_archive_reference_only=True,
            reference_scalar_archive_has_corrected=all(
                name in scalars for name in ("eigenvalues", "modal_energy", "relative_residual")))
        report["raw_true_relative_residual_max"] = diagnostics["raw_true_relative_residual"]["max"]
        report["raw_baseline_residual_requirement_satisfied"] = (
            diagnostics["raw_true_relative_residual"]["max"] <= RESIDUAL_LIMIT
            and diagnostics["reported_relative_residual"]["max"] <= RESIDUAL_LIMIT)
        corrected = diagnostics.get("corrected_true_relative_residual")
        report["corrected_true_relative_residual_max"] = corrected["max"] if corrected else None
        # The retained scalar is descriptive; no original archive is re-read.
        report["comparison_with_retained_failed_summary"] = {
            "source_task": "t4124", "original_failed_modal_energy_sum": 114.99563753915194,
            "original_failed_parseval_total_energy": 15915.344416774478,
            "corrected_minus_original_modal_energy_sum": diagnostics.get("corrected_modal_energy_sum", 0.0) - 114.99563753915194 if corrected else None,
            "interpretation": "Aggregate comparison only; not old-versus-new projector agreement",
        }
        if (report["eps_converged_reason"] <= 0 or not diagnostics["diagnostics_complete"]
                or not diagnostics["unchanged_boundary_exclusion_satisfied"]):
            report["status"] = "reference_diagnostic_hold"
        elif report["corrected_true_relative_residual_max"] > RESIDUAL_LIMIT:
            report["status"] = "reference_residual_failed"
        else:
            # The new orthonormal Rayleigh--Ritz reference is evaluated here.
            # Raw baseline failures remain recorded, never accepted retroactively.
            report["status"] = "reference_completed"
            code = 0
    except Exception as exc:
        report.update(error_type=type(exc).__name__, error=str(exc))
        traceback.print_exc()
    report["run_finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    write_report(output, report)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
