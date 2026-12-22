"""One authorized V10k narrower lower child, with the accepted new inner-residual SLEPc.

The original operator, Parseval projection, ordering and residual computation are
retained. The independent library and actual scientific C marker are mandatory.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import time

import numpy as np
import scipy.sparse as sp
import slepc4py
slepc4py.init([])
from petsc4py import PETSc
from slepc4py import SLEPc

ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007")
ORIGINAL = ROOT / "code_snapshots/stage1_v10k_seq17_half1_direct_20261015/scripts/revision/stage1_slepc_spectrum_slice.py"
NEW_SLEPC = Path("/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2-seq8-inner-true-residual-20261108-r1/src/test/lib/libslepc.so.3.14.2")
ORIGINAL_PETSC = Path("/cm/shared/apps/petsc-3.14.0/test/lib/libpetsc.so.3.14.0")
MARKER = "SCOMP_SEQ8_INNER_TRUE_RESIDUAL_20261108_R1"
PREFIX = "all4_w10_09875000_09890625_recert_r3"
METHOD = "accepted_inner_true_residual_library_20261108_r1"


def actual_runtime_binding():
    """Check the libraries actually loaded, before any scientific matrix/cache."""
    libraries = set()
    with open("/proc/self/maps", encoding="utf-8") as stream:
        for line in stream:
            fields = line.split(None, 5)
            if len(fields) == 6 and re.search(r"/lib(?:slepc|petsc)[^/ ]*\.so", fields[5]):
                libraries.add(str(Path(fields[5].strip()).resolve()))
    expected = {str(NEW_SLEPC.resolve()), str(ORIGINAL_PETSC.resolve())}
    if libraries != expected:
        raise RuntimeError("actual scientific new-SLEPc/original-PETSc mapping differs")
    if (sys.version.split()[0] != "3.10.14" or np.__version__ != "2.1.3"
            or tuple(SLEPc.Sys.getVersion()) != (3, 14, 2)
            or tuple(PETSc.Sys.getVersion()) != (3, 14, 0)
            or PETSc.COMM_WORLD.getSize() != 1):
        raise RuntimeError("accepted scientific runtime versions or MPI size differ")
    return dict(method=METHOD, new_slepc_mapped=str(NEW_SLEPC.resolve()),
        original_petsc_mapped=str(ORIGINAL_PETSC.resolve()), python=sys.version.split()[0],
        numpy=np.__version__, slepc=list(SLEPc.Sys.getVersion()), petsc=list(PETSc.Sys.getVersion()),
        numpy_imported_first=True, mapped_before_scientific_cache_and_matrix=True)


def inner_evidence_from_own_stdout():
    # The reviewed worker binds stdout to its new regular solver.stdout.log.
    # This reads only this scientific process's small C/software events.
    sys.stdout.flush()
    with open("/proc/self/fd/1", "rb") as stream:
        body = stream.read(65537)
    if len(body) > 65536:
        raise RuntimeError("new scientific stdout exceeds the fixed evidence bound")
    text = body.decode("utf-8"); lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if '"event": "slepc_setup_start"' in line]
    ends = [i for i, line in enumerate(lines) if '"event": "slepc_solve_complete"' in line]
    markers = [i for i, line in enumerate(lines) if MARKER in line]
    if (len(starts) != 1 or len(ends) != 1 or not markers
            or any(lines[i].strip() != MARKER + " outer=1 inner=1"
                   or not starts[0] < i < ends[0] for i in markers)):
        raise RuntimeError("actual scientific inner true-residual getter evidence absent or inconsistent")
    return dict(marker=MARKER, outer=1, inner=1, occurrences=len(markers),
        observed_in_this_scientific_process_stdout=True, synthetic_evidence_reused=False)


# Import retained pure scientific functions; never mutate this module or call its main.
spec = importlib.util.spec_from_file_location("seq8_retained_numerical_functions", ORIGINAL)
legacy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legacy)
log_event = legacy.log_event

def solve_interval(csr: sp.csr_matrix, lower: float, upper: float, tol: float):
    matrix = legacy.create_petsc_matrix(csr, PETSc)
    eps = SLEPc.EPS().create(comm=PETSc.COMM_SELF)
    try:
        eps.setOperators(matrix)
        PETSc.Options()["eps_monitor"] = None
        eps.setFromOptions()

        # Apply the scientific contract after user/site PETSc options are parsed.
        eps.setProblemType(SLEPc.EPS.ProblemType.HEP)
        eps.setType(SLEPc.EPS.Type.KRYLOVSCHUR)
        eps.setWhichEigenpairs(SLEPc.EPS.Which.ALL)
        eps.setInterval(lower, upper)
        eps.setTolerances(tol=tol, max_it=100000)

        transform = eps.getST()
        transform.setType(SLEPc.ST.Type.SINVERT)
        ksp = transform.getKSP()
        ksp.setType(PETSc.KSP.Type.PREONLY)
        ksp.getPC().setType(PETSc.PC.Type.CHOLESKY)
        eps.setTrueResidual(True)
        if not eps.getTrueResidual():
            raise RuntimeError("new scientific outer true-residual setting is not effective")
        log_event(
            "slepc_setup_start",
            interval=[lower, upper],
            matrix_shape=list(csr.shape),
            matrix_nnz=int(csr.nnz),
        )
        setup_started = time.monotonic()
        eps.setUp()
        setup_time_s = time.monotonic() - setup_started
        log_event("slepc_setup_complete", setup_time_s=setup_time_s)

        log_event("slepc_solve_start")
        solve_started = time.monotonic()
        eps.solve()
        solve_time_s = time.monotonic() - solve_started
        converged_reason = int(eps.getConvergedReason())
        iteration_count = int(eps.getIterationNumber())
        nconv = int(eps.getConverged())
        log_event(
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
        )
    finally:
        eps.destroy()
        matrix.destroy()



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--scale-id", required=True)
    parser.add_argument("--subset", required=True)
    parser.add_argument("--omega", type=float, required=True)
    parser.add_argument("--lower", type=float, required=True)
    parser.add_argument("--upper", type=float, required=True)
    parser.add_argument("--tol", type=float, required=True)
    parser.add_argument("--max-relative-residual", type=float, required=True)
    parser.add_argument("--out-prefix", type=Path, required=True)
    args = parser.parse_args()
    if (Path.cwd() != ROOT or args.registry != Path("configs/fullscale_systems_registry.csv")
            or args.scale_id != "tamu_voltage_N10000" or args.subset != "L1+L2+L3+L4"
            or args.omega != 10 or [args.lower,args.upper] != [.9875,.9890625]
            or args.tol != 1e-9 or args.max_relative_residual != 1e-7
            or args.out_prefix.name != PREFIX
            or args.out_prefix.parts[:2] != (".scheduleurm_runs","stage1_v10k")):
        raise RuntimeError("only the one fixed new failed-leaf numerical call is released")
    npz_path, json_path = args.out_prefix.with_suffix(".npz"), args.out_prefix.with_suffix(".json")
    if npz_path.exists() or json_path.exists():
        raise RuntimeError("new scientific staging is occupied; no checkpoint reuse or force")
    runtime = actual_runtime_binding()
    log_event("scientific_runtime_binding", **runtime)
    subset = tuple(args.subset.split("+"))
    row, cache = legacy.load_scale(args.scale_id, args.registry)
    signal = np.asarray(cache["X"], dtype=np.float64)
    centered = signal - signal.mean(axis=0, keepdims=True)
    operator = legacy.build_operator(cache, subset, args.omega)
    operator_hash = legacy.matrix_sha256(operator)  # Original scientific identity, unchanged.
    run_started = legacy.utc_timestamp()
    evals, vectors, errors, setup_time, solve_time, reason, iterations = solve_interval(
        operator, args.lower, args.upper, args.tol)
    inner = inner_evidence_from_own_stdout()
    modal, total = legacy.modal_energy(centered, vectors, len(subset))
    residual_max = float(errors.max()) if len(errors) else None
    quality_ok = residual_max is None or (np.isfinite(residual_max) and residual_max <= 1e-7)
    metadata = dict(status="complete" if quality_ok else "quality_gate_failed",
        scale_id=args.scale_id, system=row["system"], cache_path=row["cache_path"],
        subset=args.subset, layer_count=len(subset), omega=args.omega,
        interval=[args.lower,args.upper], tol=args.tol, max_relative_residual_allowed=1e-7,
        matrix_shape=list(operator.shape), matrix_nnz=int(operator.nnz), matrix_sha256=operator_hash,
        n_eigenpairs=int(len(evals)), eigenvalue_min=float(evals[0]) if len(evals) else None,
        eigenvalue_max=float(evals[-1]) if len(evals) else None,
        relative_residual_max=residual_max,
        relative_residual_median=float(np.median(errors)) if len(errors) else None,
        modal_energy_sum=float(modal.sum()), parseval_total_energy=total,
        captured_energy_fraction=float(modal.sum()/total), setup_time_s=setup_time,
        solve_time_s=solve_time, eps_converged_reason=reason, eps_iteration_count=iterations,
        run_started_utc=run_started, run_finished_utc=legacy.utc_timestamp(),
        spectral_contract=legacy.SPECTRAL_CONTRACT,
        backend="slepc-3.14.2-krylovschur-spectrum-slicing",
        validation=dict(performed=False,reason="not requested"),
        numerical_method=METHOD, scientific_runtime_binding=runtime,
        inner_true_residual_observation=inner)
    legacy.atomic_save_npz(npz_path,eigenvalues=evals,modal_energy=modal,relative_residual=errors)
    legacy.atomic_write_json(json_path,metadata)
    print(json.dumps(metadata,indent=2,sort_keys=True),flush=True)
    if not quality_ok:
        raise RuntimeError(f"relative residual quality gate failed: {residual_max:.6e} > {1e-7:.6e}")


if __name__ == "__main__":
    main()
