"""New conditional-count solver segment; no standalone science or old main replay.

Numerical extraction/sorting follows the retained original solve_interval.
Only the already supported single-partition postsolve count and its truthful
metadata are added. A later new target/entry must explicitly publish item8;
the old seven-item main is not a compatible entry for this segment.
"""
from __future__ import annotations

import time
import numpy as np

NAME = "stage1_v10k_supported_count_solver_20261105_r1"
COUNT_SOURCE_RECORD = "logs/sensing_parallel_prerequisites_observation_20261017_r1.supported_count_semantics_result.json"
COUNT_REVIEW_RECORD = "logs/stage1_supported_count_postsolve_fixture_independent_review_20261017_r3.json"

def solve_interval(csr, lower: float, upper: float, tol: float, *, original):
    """Return the unchanged seven numerical items plus one small count-metadata dict.

    This is a numerical source segment, not a standalone scheduler/CLI entry.
    The explicit original module supplies only its retained matrix/event helpers.
    """
    import slepc4py

    slepc4py.init([])
    from petsc4py import PETSc
    from slepc4py import SLEPc

    if (tuple(PETSc.Sys.getVersion()), tuple(SLEPc.Sys.getVersion())) != ((3, 14, 0), (3, 14, 2)):
        raise RuntimeError('source-bound conditional count requires the retained PETSc/SLEPc lane')
    matrix = original.create_petsc_matrix(csr, PETSc)
    eps = SLEPc.EPS().create(comm=PETSc.COMM_SELF)
    try:
        eps.setOperators(matrix)
        PETSc.Options()["eps_monitor"] = None
        eps.setFromOptions()

        # Apply the scientific contract after user/site PETSc options are parsed.
        eps.setProblemType(SLEPc.EPS.ProblemType.HEP)
        eps.setType(SLEPc.EPS.Type.KRYLOVSCHUR)
        eps.setWhichEigenpairs(SLEPc.EPS.Which.ALL)
        eps.setKrylovSchurPartitions(1)
        eps.setInterval(lower, upper)
        eps.setTolerances(tol=tol, max_it=100000)

        transform = eps.getST()
        transform.setType(SLEPc.ST.Type.SINVERT)
        ksp = transform.getKSP()
        ksp.setType(PETSc.KSP.Type.PREONLY)
        ksp.getPC().setType(PETSc.PC.Type.CHOLESKY)
        original.log_event(
            "slepc_setup_start",
            interval=[lower, upper],
            matrix_shape=list(csr.shape),
            matrix_nnz=int(csr.nnz),
        )
        setup_started = time.monotonic()
        eps.setUp()
        setup_time_s = time.monotonic() - setup_started
        original.log_event("slepc_setup_complete", setup_time_s=setup_time_s)

        original.log_event("slepc_solve_start")
        solve_started = time.monotonic()
        eps.solve()
        solve_time_s = time.monotonic() - solve_started
        partition, interval_count, count_vector = eps.getKrylovSchurSubcommInfo()
        try:
            partition, interval_count = int(partition), int(interval_count)
        finally:
            count_vector.destroy()
        count_metadata = {
            "conditional_interval_count_witness": {
                "kind": "source_bound_conditional_postsolve_interval_count",
                "partition": partition,
                "count": interval_count,
                "read_after_solve": True,
                "independent_of_nconv": False,
                "absolute_endpoint_inertias_observed": False,
                "endpoint_perturbation_stability_observed": False,
                "endpoint_factorization_nonsingularity_independently_observed": False,
                "source_record": COUNT_SOURCE_RECORD,
                "semantics_review_record": COUNT_REVIEW_RECORD,
            },
            "count_captured_after_solve_before_extraction": True,
            "count_captured_before_solve": False,
            "returned_count_vector_destroyed": True,
            "final_nconv_is_not_an_independent_count_witness": True,
        }
        converged_reason = int(eps.getConvergedReason())
        iteration_count = int(eps.getIterationNumber())
        nconv = int(eps.getConverged())
        if partition != 0 or interval_count < 0 or interval_count != nconv:
            raise RuntimeError("source-bound interval count differs from extracted-basis size")
        original.log_event("conditional_interval_count_before_extraction", **count_metadata)
        original.log_event(
            "slepc_solve_complete",
            solve_time_s=solve_time_s,
            converged_reason=converged_reason,
            iteration_count=iteration_count,
            n_eigenpairs=nconv,
        )
        if converged_reason <= 0:
            raise RuntimeError(
                "SLEPc did not converge: "
                f"reason={converged_reason} iterations={iteration_count} nconv={nconv}"
            )

        vector = matrix.createVecRight()
        try:
            evals = np.empty(nconv, dtype=np.float64)
            errors = np.empty(nconv, dtype=np.float64)
            vectors = np.empty((csr.shape[0], nconv), dtype=np.float64)
            for idx in range(nconv):
                value = eps.getEigenpair(idx, vector)
                evals[idx] = float(np.real(value))
                vectors[:, idx] = np.asarray(
                    vector.getArray(readonly=True), dtype=np.float64
                )
                errors[idx] = float(eps.computeError(idx, SLEPc.EPS.ErrorType.RELATIVE))
        finally:
            vector.destroy()

        order = np.argsort(evals, kind="stable")
        return (
            evals[order],
            vectors[:, order],
            errors[order],
            setup_time_s,
            solve_time_s,
            converged_reason,
            iteration_count,
            count_metadata,
        )
    finally:
        eps.destroy()
        matrix.destroy()

