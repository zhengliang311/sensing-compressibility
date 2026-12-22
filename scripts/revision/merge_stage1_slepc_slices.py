"""Merge verified SLEPc spectral slices under the Parseval-v2 contract."""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path

import numpy as np

from scripts.revision.stage1_fullscale_sweep import (
    EPSILONS,
    SPECTRAL_CONTRACT,
    projector_effective_bandwidths,
)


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


def normalize_prefix(path: Path) -> Path:
    return path.with_suffix("") if path.suffix in {".json", ".npz"} else path


def load_slice(prefix: Path) -> tuple[dict, dict[str, np.ndarray]]:
    prefix = normalize_prefix(prefix)
    metadata = json.loads(prefix.with_suffix(".json").read_text(encoding="utf-8"))
    if metadata.get("status") != "complete":
        raise ValueError(f"incomplete slice: {prefix}")
    if metadata.get("spectral_contract") != SPECTRAL_CONTRACT:
        raise ValueError(f"unexpected spectral contract in {prefix}")
    with np.load(prefix.with_suffix(".npz")) as source:
        arrays = {name: np.asarray(source[name], dtype=np.float64) for name in source.files}
    required = {"eigenvalues", "modal_energy", "relative_residual"}
    if not required.issubset(arrays):
        raise ValueError(f"missing arrays in {prefix}: {sorted(required - arrays.keys())}")
    count = int(metadata["n_eigenpairs"])
    if any(arrays[name].shape != (count,) for name in required):
        raise ValueError(f"array length mismatch in {prefix}")
    for name in required:
        if not np.all(np.isfinite(arrays[name])):
            raise ValueError(f"non-finite values in {name} for {prefix}")
    if np.any(arrays["relative_residual"] < 0):
        raise ValueError(f"negative relative residual in {prefix}")
    if np.any(arrays["modal_energy"] < -1e-12):
        raise ValueError(f"negative modal energy in {prefix}")
    if count:
        actual_residual_max = float(np.max(arrays["relative_residual"]))
        recorded_residual_max = float(metadata.get("relative_residual_max", math.nan))
        if not math.isfinite(recorded_residual_max) or not math.isclose(
            recorded_residual_max,
            actual_residual_max,
            rel_tol=1e-12,
            abs_tol=1e-15,
        ):
            raise ValueError(f"relative residual metadata mismatch in {prefix}")
    return metadata, arrays


def finite_float(value: object, label: str, *, positive: bool = False) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid numeric metadata for {label}: {value!r}") from exc
    if not math.isfinite(number) or (positive and number <= 0):
        qualifier = "positive finite" if positive else "finite"
        raise ValueError(f"metadata {label} must be {qualifier}: {value!r}")
    return number


def optional_common_identity(loaded: list[tuple[dict, dict]], key: str) -> object | None:
    """Return an optional common identity, accepting all-missing legacy slices."""

    values = [metadata.get(key) for metadata, _ in loaded]
    present = [value for value in values if value is not None]
    if not present:
        return None
    if len(present) != len(values) or any(value != present[0] for value in present[1:]):
        raise ValueError(f"slice identity mismatch for {key}")
    return present[0]


def optional_environment_identity(
    loaded: list[tuple[dict, dict]], key: str = "environment_digest"
) -> object | None:
    """Compare declared identities, but do not label legacy omissions as known."""

    present = [metadata[key] for metadata, _ in loaded if metadata.get(key) is not None]
    if not present:
        return None
    if any(value != present[0] for value in present[1:]):
        raise ValueError(f"slice identity mismatch for {key}")
    return present[0] if len(present) == len(loaded) else None


def merge_slices(prefixes: list[Path], residual_limit: float = 1e-7) -> tuple[dict, dict]:
    loaded = [load_slice(prefix) for prefix in prefixes]
    loaded.sort(key=lambda item: float(item[0]["interval"][0]))
    if not loaded:
        raise ValueError("no slices supplied")
    residual_limit = finite_float(residual_limit, "residual_limit", positive=True)

    first_meta = loaded[0][0]
    identity_keys = (
        "scale_id",
        "subset",
        "layer_count",
        "omega",
        "matrix_shape",
        "matrix_sha256",
        "parseval_total_energy",
        "spectral_contract",
    )
    for metadata, _ in loaded[1:]:
        for key in identity_keys:
            if metadata.get(key) != first_meta.get(key):
                raise ValueError(f"slice identity mismatch for {key}")

    tol = optional_common_identity(loaded, "tol")
    if tol is not None:
        tol = finite_float(tol, "tol", positive=True)
    backend = optional_common_identity(loaded, "backend")
    environment_digest = optional_environment_identity(loaded)
    declared_residual_limits = [
        finite_float(
            metadata.get("max_relative_residual_allowed", residual_limit),
            "max_relative_residual_allowed",
            positive=True,
        )
        for metadata, _ in loaded
    ]
    if any(value != declared_residual_limits[0] for value in declared_residual_limits[1:]):
        raise ValueError("slice identity mismatch for max_relative_residual_allowed")
    if declared_residual_limits[0] != residual_limit:
        raise ValueError(
            "slice identity mismatch for max_relative_residual_allowed: "
            f"{declared_residual_limits[0]} != merge limit {residual_limit}"
        )

    finite_float(first_meta.get("omega"), "omega")
    total_energy = finite_float(
        first_meta.get("parseval_total_energy"), "parseval_total_energy", positive=True
    )

    previous_upper = None
    all_evals: list[np.ndarray] = []
    all_modal: list[np.ndarray] = []
    all_errors: list[np.ndarray] = []
    slice_rows: list[dict] = []
    for metadata, arrays in loaded:
        try:
            interval = metadata["interval"]
            if len(interval) != 2:
                raise ValueError
            lower = finite_float(interval[0], "interval lower")
            upper = finite_float(interval[1], "interval upper")
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"invalid slice interval: {metadata.get('interval')!r}") from exc
        if not lower < upper:
            raise ValueError(f"invalid slice interval: [{lower}, {upper}]")
        boundary_tol = 1e-8 * max(1.0, abs(lower), abs(upper))
        if previous_upper is not None and abs(lower - previous_upper) > boundary_tol:
            raise ValueError(f"non-contiguous intervals: {previous_upper} then {lower}")
        evals = arrays["eigenvalues"]
        if len(evals):
            if np.any(np.diff(evals) < -boundary_tol):
                raise ValueError(f"unsorted eigenvalues in interval [{lower}, {upper}]")
            if evals[0] < lower - boundary_tol or evals[-1] > upper + boundary_tol:
                raise ValueError(f"eigenvalue outside declared interval [{lower}, {upper}]")
            if previous_upper is not None and abs(evals[0] - lower) <= boundary_tol:
                raise ValueError(f"slice boundary {lower} intersects an eigenspace")
            if abs(evals[-1] - upper) <= boundary_tol:
                raise ValueError(f"slice boundary {upper} intersects an eigenspace")
        errors = arrays["relative_residual"]
        if len(errors) and float(np.max(errors)) > residual_limit:
            raise ValueError(
                f"residual limit exceeded in [{lower}, {upper}]: {float(np.max(errors))}"
            )
        all_evals.append(evals)
        modal_energy = arrays["modal_energy"]
        modal_sum = float(np.sum(modal_energy, dtype=np.float64))
        if not math.isfinite(modal_sum):
            raise ValueError(f"non-finite modal-energy sum in [{lower}, {upper}]")
        solve_time = finite_float(metadata.get("solve_time_s"), "solve_time_s")
        if solve_time < 0:
            raise ValueError(f"metadata solve_time_s must be nonnegative: {solve_time}")
        all_modal.append(modal_energy)
        all_errors.append(errors)
        slice_rows.append(
            {
                "interval": [lower, upper],
                "n_eigenpairs": int(len(evals)),
                "captured_energy_fraction": float(modal_sum / total_energy),
                "relative_residual_max": float(errors.max()) if len(errors) else None,
                "solve_time_s": solve_time,
            }
        )
        previous_upper = upper

    evals = np.concatenate(all_evals)
    modal = np.concatenate(all_modal)
    errors = np.concatenate(all_errors)
    order = np.argsort(evals, kind="stable")
    evals = evals[order]
    modal = modal[order]
    errors = errors[order]
    if not math.isfinite(float(np.sum(modal, dtype=np.float64))):
        raise ValueError("non-finite merged modal-energy sum")
    ranks, resolved, captured = projector_effective_bandwidths(
        evals,
        modal,
        total_energy,
        spectrum_complete=False,
    )

    layer_count = int(first_meta["layer_count"])
    node_count = int(first_meta["matrix_shape"][0]) // layer_count
    metrics = {}
    for epsilon in EPSILONS:
        rank = int(ranks[epsilon])
        metrics[str(epsilon)] = {
            "r_super": rank,
            "k_star": float(rank / layer_count),
            "rho": float(1.0 - rank / (node_count * layer_count)),
            "resolved": bool(resolved[epsilon]),
        }
    summary = {
        "status": "complete",
        "scale_id": first_meta["scale_id"],
        "subset": first_meta["subset"],
        "layer_count": layer_count,
        "omega": first_meta["omega"],
        "node_count": node_count,
        "matrix_shape": first_meta["matrix_shape"],
        "matrix_sha256": first_meta["matrix_sha256"],
        "interval_coverage": [loaded[0][0]["interval"][0], loaded[-1][0]["interval"][1]],
        "n_eigenpairs": int(len(evals)),
        "captured_energy_fraction": captured,
        "relative_residual_max": float(errors.max()) if len(errors) else None,
        "parseval_total_energy": total_energy,
        "spectral_contract": SPECTRAL_CONTRACT,
        "metrics": metrics,
        "slices": slice_rows,
        "max_relative_residual_allowed": residual_limit,
    }
    if tol is not None:
        summary["tol"] = tol
    if backend is not None:
        summary["backend"] = backend
    if environment_digest is not None:
        summary["environment_digest"] = environment_digest
    arrays = {"eigenvalues": evals, "modal_energy": modal, "relative_residual": errors}
    return summary, arrays


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--out-prefix", required=True, type=Path)
    parser.add_argument("--residual-limit", type=float, default=1e-7)
    args = parser.parse_args()

    summary, arrays = merge_slices(args.inputs, residual_limit=args.residual_limit)
    atomic_save_npz(args.out_prefix.with_suffix(".npz"), **arrays)
    atomic_write_json(args.out_prefix.with_suffix(".json"), summary)
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
