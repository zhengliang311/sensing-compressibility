"""Compute an exact Stage 1 spectral interval with SLEPc spectrum slicing.

This is an independent continuation backend. It reuses the frozen Stage 1
graph construction and Parseval signal contract, while writing one atomic
checkpoint per spectral interval.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spla

REPO_ROOT_OVERRIDE = os.environ.get("SENSINGCOMPRESS_REPO_ROOT")
if REPO_ROOT_OVERRIDE:
    REPO_ROOT = Path(REPO_ROOT_OVERRIDE).resolve()
else:
    REPO_ROOT = Path(__file__).resolve().parents[2]
if not (REPO_ROOT / "scripts/revision/stage1_fullscale_sweep.py").is_file():
    raise RuntimeError(f"invalid sensing-compressibility repository root: {REPO_ROOT}")
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.revision.stage1_fullscale_sweep import (  # noqa: E402
    REGISTRY,
    layer_laplacians,
    load_cache,
    read_registry,
)
from sensingcompress.theory import super_laplacian  # noqa: E402

SPECTRAL_CONTRACT = "parseval_full_lifted_projector_v2"


def utc_timestamp() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def log_event(event: str, **fields: object) -> None:
    payload = {"event": event, "timestamp_utc": utc_timestamp(), **fields}
    print(json.dumps(payload, sort_keys=True), flush=True)


def matrix_sha256(matrix: sp.csr_matrix) -> str:
    digest = hashlib.sha256()
    for value in (matrix.shape, matrix.indptr, matrix.indices, matrix.data):
        array = np.ascontiguousarray(value)
        digest.update(str(array.dtype).encode("ascii"))
        digest.update(np.asarray(array.shape, dtype=np.int64).tobytes())
        digest.update(array.tobytes())
    return digest.hexdigest()


def atomic_save_npz(path: Path, **arrays: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with temp.open("wb") as stream:
        np.savez(stream, **arrays)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, path)


def atomic_write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    with temp.open("w", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, path)


def validate_checkpoint(
    npz_path: Path,
    json_path: Path,
    expected: dict,
) -> tuple[bool, str]:
    if not npz_path.exists() and not json_path.exists():
        return False, "absent"
    if not npz_path.exists() or not json_path.exists():
        return False, "checkpoint is missing its JSON or NPZ half"
    try:
        metadata = json.loads(json_path.read_text(encoding="utf-8"))
        for key, value in expected.items():
            if metadata.get(key) != value:
                return (
                    False,
                    f"metadata mismatch for {key}: {metadata.get(key)!r} != {value!r}",
                )
        count = int(metadata["n_eigenpairs"])
        with np.load(npz_path) as arrays:
            required = ("eigenvalues", "modal_energy", "relative_residual")
            if any(name not in arrays for name in required):
                return False, "checkpoint NPZ is missing required arrays"
            if any(np.asarray(arrays[name]).shape != (count,) for name in required):
                return False, "checkpoint array length disagrees with n_eigenpairs"
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        return False, f"checkpoint could not be validated: {exc}"
    return True, "complete"


def load_scale(scale_id: str, registry_path: Path) -> tuple[dict[str, str], dict]:
    rows = [row for row in read_registry(registry_path) if row["scale_id"] == scale_id]
    if len(rows) != 1:
        raise ValueError(f"expected one registry row for {scale_id}, found {len(rows)}")
    row = rows[0]
    return row, load_cache(REPO_ROOT / row["cache_path"])


def build_operator(cache: dict, subset: tuple[str, ...], omega: float) -> sp.csr_matrix:
    layers = layer_laplacians(cache)
    missing = [name for name in subset if name not in layers]
    if missing:
        raise ValueError(f"unknown layers: {missing}")
    laps = [layers[name] for name in subset]
    if len(laps) == 1:
        operator = laps[0]
    else:
        operator = super_laplacian(
            laps,
            layer_grid_shape=(len(laps), 1),
            inter_layer_omega=omega,
            inter_time_tau=0.0,
            normalized=False,
        )
    operator = operator.astype(np.float64).tocsr()
    return ((operator + operator.T) * 0.5).tocsr()


def create_petsc_matrix(csr: sp.csr_matrix, PETSc):
    if PETSc.COMM_WORLD.getSize() != 1:
        raise RuntimeError(
            "interval checkpoints currently require one MPI rank per slice"
        )
    return PETSc.Mat().createAIJ(
        size=csr.shape,
        csr=(csr.indptr, csr.indices, csr.data),
        comm=PETSc.COMM_SELF,
    )


def solve_interval(csr: sp.csr_matrix, lower: float, upper: float, tol: float):
    import slepc4py

    slepc4py.init([])
    from petsc4py import PETSc
    from slepc4py import SLEPc

    matrix = create_petsc_matrix(csr, PETSc)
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


def modal_energy(
    centered_signal: np.ndarray,
    vectors: np.ndarray,
    layer_count: int,
) -> tuple[np.ndarray, float]:
    node_count = centered_signal.shape[1]
    if layer_count == 1:
        collapsed = vectors
    else:
        collapsed = np.zeros((node_count, vectors.shape[1]), dtype=np.float64)
        for layer_idx in range(layer_count):
            start = layer_idx * node_count
            collapsed += vectors[start : start + node_count]
    coefficients = centered_signal @ collapsed
    energy = np.einsum("ij,ij->j", coefficients, coefficients)
    total = float(layer_count * np.einsum("ij,ij->", centered_signal, centered_signal))
    return energy, total


def scipy_validation(
    csr: sp.csr_matrix,
    centered_signal: np.ndarray,
    layer_count: int,
    evals: np.ndarray,
    modal: np.ndarray,
) -> dict:
    count = len(evals)
    if count == 0:
        return {"performed": False, "reason": "empty interval"}
    if count >= csr.shape[0] - 1:
        return {"performed": False, "reason": "interval contains full spectrum"}
    started = time.time()
    scipy_evals, scipy_vectors = spla.eigsh(
        csr,
        k=count,
        which="SM",
        tol=1e-8,
        maxiter=50000,
    )
    order = np.argsort(scipy_evals)
    scipy_evals = scipy_evals[order]
    scipy_vectors = scipy_vectors[:, order]
    scipy_modal, _ = modal_energy(centered_signal, scipy_vectors, layer_count)
    return {
        "performed": True,
        "time_s": time.time() - started,
        "eigenvalue_abs_diff_max": float(np.max(np.abs(evals - scipy_evals))),
        "eigenvalue_abs_diff_median": float(np.median(np.abs(evals - scipy_evals))),
        "modal_energy_sum_relative_diff": float(
            abs(modal.sum() - scipy_modal.sum()) / max(abs(scipy_modal.sum()), 1e-30)
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=REGISTRY)
    parser.add_argument("--scale-id", required=True)
    parser.add_argument("--subset", required=True)
    parser.add_argument("--omega", type=float, required=True)
    parser.add_argument("--lower", type=float, required=True)
    parser.add_argument("--upper", type=float, required=True)
    parser.add_argument("--tol", type=float, default=1e-9)
    parser.add_argument("--max-relative-residual", type=float, default=1e-7)
    parser.add_argument("--out-prefix", type=Path, required=True)
    parser.add_argument("--validate-scipy", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    if not args.lower < args.upper:
        raise ValueError("--lower must be less than --upper")
    if args.max_relative_residual <= 0:
        raise ValueError("--max-relative-residual must be positive")
    npz_path = args.out_prefix.with_suffix(".npz")
    json_path = args.out_prefix.with_suffix(".json")
    subset = tuple(part.strip() for part in args.subset.split("+") if part.strip())
    row, cache = load_scale(args.scale_id, args.registry)
    signal = np.asarray(cache["X"], dtype=np.float64)
    centered = signal - signal.mean(axis=0, keepdims=True)
    operator = build_operator(cache, subset, args.omega)
    operator_hash = matrix_sha256(operator)
    expected_checkpoint = {
        "status": "complete",
        "scale_id": args.scale_id,
        "subset": "+".join(subset),
        "omega": args.omega,
        "interval": [args.lower, args.upper],
        "tol": args.tol,
        "max_relative_residual_allowed": args.max_relative_residual,
        "matrix_sha256": operator_hash,
        "spectral_contract": SPECTRAL_CONTRACT,
    }
    checkpoint_ok, checkpoint_reason = validate_checkpoint(
        npz_path, json_path, expected_checkpoint
    )
    if checkpoint_ok and not args.force:
        print(f"checkpoint complete and verified: {args.out_prefix}", flush=True)
        return
    if checkpoint_reason != "absent" and not args.force:
        raise RuntimeError(
            f"refusing inconsistent checkpoint {args.out_prefix}: {checkpoint_reason}; "
            "use --force only after reviewing the mismatch"
        )
    print(
        f"SLEPc slice scale={args.scale_id} subset={args.subset} omega={args.omega:g} "
        f"shape={operator.shape} nnz={operator.nnz} interval=[{args.lower:g},{args.upper:g}]",
        flush=True,
    )

    run_started_utc = utc_timestamp()
    (
        evals,
        vectors,
        errors,
        setup_time_s,
        solve_time_s,
        converged_reason,
        iteration_count,
    ) = solve_interval(operator, args.lower, args.upper, args.tol)
    modal, total = modal_energy(centered, vectors, len(subset))
    residual_max = float(errors.max()) if len(errors) else None
    quality_ok = residual_max is None or (
        np.isfinite(residual_max) and residual_max <= args.max_relative_residual
    )
    validation = (
        scipy_validation(operator, centered, len(subset), evals, modal)
        if args.validate_scipy
        else {"performed": False, "reason": "not requested"}
    )
    metadata = {
        "status": "complete" if quality_ok else "quality_gate_failed",
        "scale_id": args.scale_id,
        "system": row["system"],
        "cache_path": row["cache_path"],
        "subset": "+".join(subset),
        "layer_count": len(subset),
        "omega": args.omega,
        "interval": [args.lower, args.upper],
        "tol": args.tol,
        "max_relative_residual_allowed": args.max_relative_residual,
        "matrix_shape": list(operator.shape),
        "matrix_nnz": int(operator.nnz),
        "matrix_sha256": operator_hash,
        "n_eigenpairs": int(len(evals)),
        "eigenvalue_min": float(evals[0]) if len(evals) else None,
        "eigenvalue_max": float(evals[-1]) if len(evals) else None,
        "relative_residual_max": residual_max,
        "relative_residual_median": float(np.median(errors)) if len(errors) else None,
        "modal_energy_sum": float(modal.sum()),
        "parseval_total_energy": total,
        "captured_energy_fraction": float(modal.sum() / total),
        "setup_time_s": setup_time_s,
        "solve_time_s": solve_time_s,
        "eps_converged_reason": converged_reason,
        "eps_iteration_count": iteration_count,
        "run_started_utc": run_started_utc,
        "run_finished_utc": utc_timestamp(),
        "spectral_contract": SPECTRAL_CONTRACT,
        "backend": "slepc-3.14.2-krylovschur-spectrum-slicing",
        "validation": validation,
    }
    atomic_save_npz(
        npz_path,
        eigenvalues=evals,
        modal_energy=modal,
        relative_residual=errors,
    )
    atomic_write_json(json_path, metadata)
    print(json.dumps(metadata, indent=2, sort_keys=True), flush=True)
    if not quality_ok:
        raise RuntimeError(
            "relative residual quality gate failed: "
            f"{residual_max:.6e} > {args.max_relative_residual:.6e}"
        )


if __name__ == "__main__":
    main()
