"""Validate Stage 1 eigensolver equivalence on one immutable fullscale cache."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np

try:
    from scripts.revision.stage1_fullscale_sweep import (
        decompose_super_laplacian,
        layer_laplacians,
        load_cache,
        projector_effective_bandwidths,
        read_registry,
        spectral_energy_from_evecs,
        super_laplacian,
    )
except ImportError:
    from stage1_fullscale_sweep import (
        decompose_super_laplacian,
        layer_laplacians,
        load_cache,
        projector_effective_bandwidths,
        read_registry,
        spectral_energy_from_evecs,
        super_laplacian,
    )


REPO_ROOT = Path(__file__).resolve().parents[2]
VALID_LAYERS = ("L1", "L2", "L3", "L4")


def sha256_file(path: Path, block_size: int = 8 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while block := handle.read(block_size):
            digest.update(block)
    return digest.hexdigest()


def parse_subset(value: str) -> tuple[str, ...]:
    layers = tuple(value.split("+"))
    if not layers or len(set(layers)) != len(layers):
        raise argparse.ArgumentTypeError(f"invalid layer subset: {value}")
    if any(layer not in VALID_LAYERS for layer in layers):
        raise argparse.ArgumentTypeError(f"invalid layer subset: {value}")
    return layers


def solver_result(L, X: np.ndarray, layer_count: int, n_modes: int, solver: str):
    started = time.time()
    evals, basis = decompose_super_laplacian(L, n_modes=n_modes, solver=solver)
    elapsed = time.time() - started
    order = np.argsort(evals)
    evals = np.asarray(evals[order], dtype=np.float64)
    basis = np.asarray(basis[:, order], dtype=np.float64)
    modal_energy, total_energy = spectral_energy_from_evecs(X, basis, layer_count)
    ranks, resolved, captured = projector_effective_bandwidths(
        evals,
        modal_energy,
        total_energy,
        spectrum_complete=False,
    )
    residual = L @ basis - basis * evals[np.newaxis, :]
    residual_norms = np.linalg.norm(residual, axis=0)
    return {
        "solver": solver,
        "time_s": elapsed,
        "evals": evals,
        "basis": basis,
        "captured_energy_fraction": captured,
        "ranks": ranks,
        "resolved": resolved,
        "residual_abs_max": float(residual_norms.max()),
        "residual_abs_median": float(np.median(residual_norms)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", default="configs/fullscale_systems_registry.csv")
    parser.add_argument("--scale-id", required=True)
    parser.add_argument("--subset", required=True, type=parse_subset)
    parser.add_argument("--omega", required=True, type=float)
    parser.add_argument("--n-modes", required=True, type=int)
    parser.add_argument("--solver-a", default="eigsh-sm")
    parser.add_argument("--solver-b", default="shift-invert")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()

    registry = Path(args.registry)
    if not registry.is_absolute():
        registry = REPO_ROOT / registry
    rows = [row for row in read_registry(registry) if row["scale_id"] == args.scale_id]
    if len(rows) != 1:
        raise SystemExit(f"expected one registry row for {args.scale_id}, found {len(rows)}")
    cache_path = REPO_ROOT / rows[0]["cache_path"]
    cache = load_cache(cache_path)
    X = np.asarray(cache["X"], dtype=np.float64)
    X -= X.mean(axis=0, keepdims=True)
    layers = layer_laplacians(cache)
    laps = [layers[layer] for layer in args.subset]
    L = super_laplacian(
        laps,
        layer_grid_shape=(len(laps), 1),
        inter_layer_omega=args.omega,
        inter_time_tau=0.0,
        normalized=False,
    ).tocsr()

    first = solver_result(L, X, len(laps), args.n_modes, args.solver_a)
    second = solver_result(L, X, len(laps), args.n_modes, args.solver_b)
    overlap = first["basis"].T @ second["basis"]
    singular_values = np.linalg.svd(overlap, compute_uv=False)
    singular_values = np.clip(singular_values, 0.0, 1.0)
    max_angle_deg = float(np.degrees(np.arccos(singular_values.min())))
    eval_abs_diff = np.abs(first["evals"] - second["evals"])

    def compact(item):
        return {
            "solver": item["solver"],
            "time_s": item["time_s"],
            "captured_energy_fraction": item["captured_energy_fraction"],
            "ranks": {str(k): int(v) for k, v in item["ranks"].items()},
            "resolved": {str(k): bool(v) for k, v in item["resolved"].items()},
            "residual_abs_max": item["residual_abs_max"],
            "residual_abs_median": item["residual_abs_median"],
        }

    report = {
        "scale_id": args.scale_id,
        "subset": "+".join(args.subset),
        "omega": args.omega,
        "n_modes": args.n_modes,
        "cache_path": str(cache_path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "cache_sha256": sha256_file(cache_path),
        "matrix_shape": list(L.shape),
        "matrix_nnz": int(L.nnz),
        "solver_a": compact(first),
        "solver_b": compact(second),
        "eigenvalue_abs_diff_max": float(eval_abs_diff.max()),
        "eigenvalue_abs_diff_median": float(np.median(eval_abs_diff)),
        "captured_energy_abs_diff": abs(
            first["captured_energy_fraction"] - second["captured_energy_fraction"]
        ),
        "subspace_min_singular_value": float(singular_values.min()),
        "subspace_median_singular_value": float(np.median(singular_values)),
        "subspace_max_principal_angle_deg": max_angle_deg,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
