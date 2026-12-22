"""Registry-driven Stage 1 fullscale compressibility sweep.

Sparse-first revised Stage 1 entry point. It reads
configs/fullscale_systems_registry.csv, evaluates the layer-subset spectral
compressibility sweep on the full-data cache set, and writes one checkpoint CSV
per scale so interrupted runs resume at the individual layer-subset/omega configuration level.

This version intentionally avoids pandas so it can run in server conda
environments where pandas is unavailable. It also supports portable cache
directories written as X.npy plus sparse W_*.npz files.
"""

from __future__ import annotations

import argparse
import csv
import itertools
import json
import multiprocessing as mp
import pickle
import queue
import sys
import time
import traceback
from pathlib import Path

import numpy as np
import scipy.linalg as dense_linalg
import scipy.sparse as sp
import scipy.sparse.linalg as spla

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from sensingcompress.theory import super_eigendecompose, super_laplacian

REGISTRY = REPO_ROOT / "configs" / "fullscale_systems_registry.csv"
OUT_DIR = REPO_ROOT / "figures" / "revision" / "stage1_fullscale"
EPSILONS = (0.05, 0.10, 0.20, 0.50)
OMEGAS = (1.0, 5.0, 10.0)
LAYER_KEYS = ("L1", "L2", "L3", "L4")
SPECTRAL_CONTRACT = "parseval_full_lifted_projector_v2"
CONFIG_FIELDNAMES = [
    "system", "scale_id", "cache", "N", "T", "sampling", "spatial_scope", "temporal_scope",
    "subset", "subset_size", "omega", "n_modes_max", "solver", "time_s",
    "spectral_contract", "captured_energy_fraction",
]
for _eps in EPSILONS:
    CONFIG_FIELDNAMES.extend([
        f"r_super@{_eps}", f"k_star@{_eps}", f"rho@{_eps}", f"resolved@{_eps}"
    ])



def load_cache(cache_path: Path) -> dict:
    """Load either a pickle cache or a portable cache directory.

    Portable cache directories avoid pickle/pandas/numpy compatibility issues on
    servers. They contain X.npy, optional meta.json, and sparse W_*.npz files.
    """
    if cache_path.is_dir():
        cache: dict = {"X": np.load(cache_path / "X.npy")}
        meta_path = cache_path / "meta.json"
        if meta_path.exists():
            with meta_path.open("r", encoding="utf-8") as f:
                cache["meta"] = json.load(f)
        for sparse_path in sorted(cache_path.glob("W_*.npz")):
            cache[sparse_path.stem] = sp.load_npz(sparse_path).tocsr()
        return cache
    # PeMS caches created by newer pandas versions may carry StringDtype pickle
    # state that older server environments cannot reconstruct directly. Reuse
    # the numeric-cache compatibility shim used by the Stage 2 loader.
    try:
        from scripts.revision.stage2_temporal_split import enable_pandas_pickle_compat
    except ImportError:
        from stage2_temporal_split import enable_pandas_pickle_compat
    enable_pandas_pickle_compat()
    with cache_path.open("rb") as f:
        return pickle.load(f)

def sparse_normalized_laplacian(W) -> sp.csr_matrix:
    if W is None:
        raise ValueError("missing graph layer")
    A = W.tocsr(copy=True) if sp.issparse(W) else sp.csr_matrix(np.asarray(W))
    A = A.astype(np.float64)
    A.setdiag(0.0)
    A.eliminate_zeros()
    A = A.maximum(A.T)
    deg = np.asarray(A.sum(axis=1)).ravel()
    with np.errstate(divide="ignore"):
        inv_sqrt = np.where(deg > 0, 1.0 / np.sqrt(deg), 0.0)
    L = sp.eye(A.shape[0], format="csr") - sp.diags(inv_sqrt) @ A @ sp.diags(inv_sqrt)
    return ((L + L.T) * 0.5).tocsr()


def layer_laplacians(cache: dict) -> dict[str, sp.csr_matrix]:
    layer1 = cache.get("W_road")
    if layer1 is None:
        layer1 = cache.get("W_dist")
    return {
        "L1": sparse_normalized_laplacian(layer1),
        "L2": sparse_normalized_laplacian(cache.get("W_corr")),
        "L3": sparse_normalized_laplacian(cache.get("W_mi")),
        "L4": sparse_normalized_laplacian(cache.get("W_gran")),
    }


def spectral_energy_from_evecs(
    X: np.ndarray,
    U: np.ndarray,
    layer_count: int,
) -> tuple[np.ndarray, float]:
    """Modal and total energy for the lifted signal without materialising it.

    The denominator is the Parseval energy of the complete lifted signal,
    ``layer_count * ||X||_F^2``.  Using the energy contained only in a truncated
    eigenspace would force every truncated spectrum to end at one and can
    therefore overstate compressibility.
    """
    if layer_count == 1:
        coeffs = U.T @ X.T
    else:
        N = X.shape[1]
        U_sum = np.zeros((N, U.shape[1]), dtype=np.float64)
        for ell in range(layer_count):
            U_sum += U[ell * N : (ell + 1) * N, :]
        coeffs = U_sum.T @ X.T
    energy = np.einsum("ij,ij->i", coeffs, coeffs)
    total = float(layer_count * np.einsum("ij,ij->", X, X))
    if total <= 0:
        raise ValueError("zero lifted-signal energy")
    return energy, total


def projector_effective_bandwidths(
    evals: np.ndarray,
    modal_energy: np.ndarray,
    total_energy: float,
    *,
    spectrum_complete: bool,
) -> tuple[dict[float, int], dict[float, bool], float]:
    """Evaluate bandwidth only at complete eigenspace boundaries.

    Eigenvectors inside a repeated eigenvalue subspace are not unique.  Energy
    is therefore accumulated by near-degenerate eigenvalue blocks so the
    threshold decision depends on the spectral projector, not on an arbitrary
    basis returned by the eigensolver.
    """
    evals = np.asarray(evals, dtype=np.float64)
    modal_energy = np.asarray(modal_energy, dtype=np.float64)
    if evals.shape != modal_energy.shape:
        raise ValueError("eigenvalue and modal-energy arrays must have equal shape")
    if evals.size == 0:
        raise ValueError("empty eigenspectrum")

    block_ends: list[int] = []
    block_energy: list[float] = []
    start = 0
    for idx in range(1, len(evals) + 1):
        at_end = idx == len(evals)
        if not at_end:
            scale = max(1.0, abs(float(evals[idx - 1])), abs(float(evals[idx])))
            same_block = abs(float(evals[idx] - evals[idx - 1])) <= 1e-8 * scale
            if same_block:
                continue
        block_ends.append(idx)
        block_energy.append(float(modal_energy[start:idx].sum()))
        start = idx

    cumulative = np.cumsum(block_energy) / float(total_energy)
    captured = float(cumulative[-1])
    ranks: dict[float, int] = {}
    resolved: dict[float, bool] = {}
    for eps in EPSILONS:
        hits = np.flatnonzero(cumulative >= 1.0 - eps)
        if len(hits):
            block_idx = int(hits[0])
            ranks[eps] = int(block_ends[block_idx])
            # A threshold reached only in the final truncated block is not
            # certified because that eigenspace may continue beyond the cut.
            resolved[eps] = bool(spectrum_complete or block_idx < len(block_ends) - 1)
        else:
            ranks[eps] = int(len(evals))
            resolved[eps] = False
    return ranks, resolved, captured


def low_spectrum(L: sp.spmatrix, n_modes: int) -> tuple[np.ndarray, np.ndarray, bool]:
    n = L.shape[0]
    k = min(max(2, n_modes), n - 2)
    if n <= 2500 and k >= n - 2:
        evals, U = np.linalg.eigh(L.toarray())
        return evals, U, True
    evals, U = spla.eigsh(L.tocsr(), k=k, which="SM", tol=1e-5, maxiter=20000)
    order = np.argsort(evals)
    return evals[order], U[:, order], False


def decompose_super_laplacian(
    L_super: sp.spmatrix,
    *,
    n_modes: int,
    solver: str,
) -> tuple[np.ndarray, np.ndarray]:
    if n_modes >= L_super.shape[0] - 1:
        A = L_super.toarray()
        A = 0.5 * (A + A.T)
        return np.linalg.eigh(A)
    if solver == "eigsh-sm":
        return super_eigendecompose(L_super, n_modes=n_modes)
    if solver == "dense-subset":
        A = L_super.toarray()
        A = 0.5 * (A + A.T)
        return dense_linalg.eigh(
            A,
            subset_by_index=[0, n_modes - 1],
            driver="evr",
            check_finite=False,
        )
    if solver == "shift-invert":
        evals, U = spla.eigsh(
            L_super.tocsr(),
            k=n_modes,
            sigma=1e-6,
            which="LM",
            tol=1e-5,
            maxiter=20000,
        )
        order = np.argsort(evals)
        return evals[order], U[:, order]
    raise ValueError(f"unknown solver: {solver}")


def evaluate_config(
    laps: list[sp.csr_matrix],
    X: np.ndarray,
    omega: float,
    n_modes_max: int,
    solver: str = "eigsh-sm",
) -> tuple[dict[float, int], dict[float, bool], float]:
    layer_count = len(laps)
    if layer_count == 1:
        evals, U, spectrum_complete = low_spectrum(laps[0], n_modes_max)
    else:
        L_super = super_laplacian(
            laps,
            layer_grid_shape=(layer_count, 1),
            inter_layer_omega=omega,
            inter_time_tau=0.0,
            normalized=False,
        )
        if L_super.shape[0] <= 2500 and n_modes_max >= L_super.shape[0]:
            n_modes = L_super.shape[0]
            spectrum_complete = True
        else:
            n_modes = min(n_modes_max, L_super.shape[0] - 2)
            spectrum_complete = False
        evals, U = decompose_super_laplacian(L_super, n_modes=n_modes, solver=solver)
    modal_energy, total_energy = spectral_energy_from_evecs(X, U, layer_count)
    return projector_effective_bandwidths(
        evals,
        modal_energy,
        total_energy,
        spectrum_complete=spectrum_complete,
    )

def _evaluate_config_worker(
    q,
    laps: list[sp.csr_matrix],
    X: np.ndarray,
    omega: float,
    n_modes_max: int,
    solver: str,
) -> None:
    try:
        q.put(("ok", evaluate_config(laps, X, omega, n_modes_max, solver=solver)))
    except BaseException:
        q.put(("error", traceback.format_exc()))


def evaluate_config_with_timeout(
    laps: list[sp.csr_matrix],
    X: np.ndarray,
    omega: float,
    n_modes_max: int,
    timeout_s: float | None,
    solver: str = "eigsh-sm",
) -> dict[float, int]:
    if timeout_s is None or timeout_s <= 0:
        return evaluate_config(laps, X, omega, n_modes_max, solver=solver)
    methods = mp.get_all_start_methods()
    ctx = mp.get_context("fork" if "fork" in methods else "spawn")
    q = ctx.Queue(maxsize=1)
    proc = ctx.Process(target=_evaluate_config_worker, args=(q, laps, X, omega, n_modes_max, solver))
    proc.start()
    proc.join(timeout_s)
    if proc.is_alive():
        proc.terminate()
        proc.join(20)
        if proc.is_alive() and hasattr(proc, "kill"):
            proc.kill()
            proc.join(5)
        raise TimeoutError(f"config exceeded timeout_s={timeout_s:g}")
    try:
        status, payload = q.get_nowait()
    except queue.Empty as exc:
        raise RuntimeError(f"config worker exited without result; exitcode={proc.exitcode}") from exc
    if status == "ok":
        return payload
    raise RuntimeError(str(payload))


def parse_config_spec(spec: str) -> tuple[str, str, str]:
    parts = spec.split(":")
    if len(parts) != 3:
        raise argparse.ArgumentTypeError("expected SCALE_ID:SUBSET:OMEGA, e.g. tamu_voltage_N2000:L2+L4:10")
    scale_id, subset, omega = parts
    try:
        omega_key = f"{float(omega):.12g}"
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid omega in {spec!r}") from exc
    return scale_id, subset, omega_key


def read_registry(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    return [
        r for r in rows
        if r.get("role") in {"main", "main_or_ed"} and r.get("cache_status") == "local"
    ]


def safe_scale_id(scale_id: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "_-" else "_" for ch in scale_id)


def write_csv(path: Path, rows: list[dict], fieldnames: list[str] | None = None) -> None:
    if not rows:
        raise ValueError(f"no rows to write: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    if fieldnames is None:
        fieldnames = []
        for row in rows:
            for key in row:
                if key not in fieldnames:
                    fieldnames.append(key)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))



def config_key(row: dict) -> tuple[str, str]:
    return (str(row["subset"]), f"{float(row['omega']):.12g}")


def expected_config_count() -> int:
    total = 0
    for subset_size in range(1, 5):
        combos = len(list(itertools.combinations(LAYER_KEYS, subset_size)))
        total += combos if subset_size == 1 else combos * len(OMEGAS)
    return total

def run_scale(
    row: dict[str, str],
    *,
    out_dir: Path,
    n_modes_max: int,
    force: bool = False,
    skip_configs: set[tuple[str, str, str]] | None = None,
    config_timeout_s: float | None = None,
    only_configs: set[tuple[str, str, str]] | None = None,
    solver: str = "eigsh-sm",
) -> Path:
    scale_id = row["scale_id"]
    skip_configs = skip_configs or set()
    only_configs = only_configs or set()
    out_path = out_dir / f"stage1_{safe_scale_id(scale_id)}_configs.csv"
    if force and out_path.exists():
        out_path.unlink()

    out_rows: list[dict] = []
    completed: set[tuple[str, str]] = set()
    if out_path.exists():
        out_rows = [dict(r) for r in read_csv_rows(out_path)]
        legacy_rows = [r for r in out_rows if r.get("spectral_contract") != SPECTRAL_CONTRACT]
        if legacy_rows:
            raise RuntimeError(
                f"{out_path} contains {len(legacy_rows)} legacy spectral rows. "
                "Use --force or a new --out-dir; v1 and v2 rows must not be mixed."
            )
        completed = {config_key(r) for r in out_rows}
        print(
            f"resume {scale_id}: {len(completed)}/{expected_config_count()} configs from {out_path}",
            flush=True,
        )
        if len(completed) >= expected_config_count():
            print(f"skip complete {scale_id}: {out_path}", flush=True)
            return out_path

    cache_path = REPO_ROOT / row["cache_path"]
    print("\n" + "=" * 78, flush=True)
    print(f"Stage 1 scale={scale_id} cache={cache_path.name if cache_path.is_file() else cache_path}", flush=True)
    print("=" * 78, flush=True)
    cache = load_cache(cache_path)
    X = np.asarray(cache["X"], dtype=np.float64)
    T, N = X.shape
    X = X - X.mean(axis=0, keepdims=True)
    print(f"  X shape: T={T}, N={N}; n_modes_max={n_modes_max}", flush=True)
    layers = layer_laplacians(cache)

    for subset_size in range(1, 5):
        for combo in itertools.combinations(LAYER_KEYS, subset_size):
            laps = [layers[k] for k in combo]
            omega_iter = (OMEGAS[0],) if subset_size == 1 else OMEGAS
            for omega in omega_iter:
                key = ("+".join(combo), f"{float(omega):.12g}")
                config_id = (scale_id, key[0], key[1])
                if only_configs and config_id not in only_configs:
                    continue
                if key in completed:
                    print(f"  skip {scale_id:<28} {key[0]:<11} omega={omega:<4g} checkpointed", flush=True)
                    continue
                if config_id in skip_configs:
                    print(f"  skip {scale_id:<28} {key[0]:<11} omega={omega:<4g} requested", flush=True)
                    continue
                t0 = time.time()
                try:
                    ranks, resolved, captured = evaluate_config_with_timeout(
                        laps, X, omega, n_modes_max=n_modes_max, timeout_s=config_timeout_s, solver=solver
                    )
                except TimeoutError as exc:
                    elapsed = time.time() - t0
                    print(
                        f"  timeout {scale_id:<25} {key[0]:<11} omega={omega:<4g} {elapsed:8.1f}s {exc}",
                        flush=True,
                    )
                    continue
                elapsed = time.time() - t0
                rec: dict[str, str | int | float] = {
                    "system": row["system"],
                    "scale_id": scale_id,
                    "cache": cache_path.name if cache_path.is_file() else str(cache_path.relative_to(REPO_ROOT)),
                    "N": int(N),
                    "T": int(T),
                    "sampling": row.get("sampling", ""),
                    "spatial_scope": row.get("spatial_scope", ""),
                    "temporal_scope": row.get("temporal_scope", ""),
                    "subset": "+".join(combo),
                    "subset_size": int(subset_size),
                    "omega": float(omega),
                    "n_modes_max": int(n_modes_max),
                    "solver": solver if len(laps) > 1 else "single-layer",
                    "time_s": float(elapsed),
                    "spectral_contract": SPECTRAL_CONTRACT,
                    "captured_energy_fraction": float(captured),
                }
                for eps in EPSILONS:
                    r_super = ranks[eps]
                    rec[f"r_super@{eps}"] = int(r_super)
                    rec[f"k_star@{eps}"] = float(r_super / subset_size)
                    rec[f"rho@{eps}"] = float(1.0 - r_super / (N * subset_size))
                    rec[f"resolved@{eps}"] = bool(resolved[eps])
                out_rows.append(rec)
                completed.add(config_key(rec))
                write_csv(out_path, out_rows, fieldnames=CONFIG_FIELDNAMES)
                print(
                    f"  {scale_id:<28} {rec['subset']:<11} omega={omega:<4g} {elapsed:8.1f}s "
                    f"checkpoint {len(completed)}/{expected_config_count()}",
                    flush=True,
                )

    print(f"  wrote {out_path}", flush=True)
    return out_path

def add_best_single_and_deltas(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    by_scale: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        by_scale.setdefault(row["scale_id"], []).append(row)
    best_single: dict[tuple[str, float], tuple[float, str] | None] = {}
    for scale_id, sub in by_scale.items():
        singles = [r for r in sub if int(float(r["subset_size"])) == 1]
        for eps in EPSILONS:
            key = f"rho@{eps}"
            resolved_key = f"resolved@{eps}"
            resolved_singles = [
                r for r in singles
                if str(r.get(resolved_key, "False")).strip().lower() in {"true", "1"}
            ]
            if not resolved_singles:
                best_single[(scale_id, eps)] = None
                continue
            best = max(resolved_singles, key=lambda r: float(r[key]))
            best_single[(scale_id, eps)] = (float(best[key]), best["subset"])
    out: list[dict[str, str]] = []
    for row in rows:
        new = dict(row)
        scale_id = row["scale_id"]
        for eps in EPSILONS:
            rho = float(row[f"rho@{eps}"])
            single = best_single[(scale_id, eps)]
            if single is None:
                new[f"best_single_rho@{eps}"] = "nan"
                new[f"best_single_subset@{eps}"] = "unresolved"
                new[f"delta_rho@{eps}"] = "nan"
            else:
                b_rho, b_subset = single
                new[f"best_single_rho@{eps}"] = f"{b_rho:.12g}"
                new[f"best_single_subset@{eps}"] = b_subset
                new[f"delta_rho@{eps}"] = f"{rho - b_rho:.12g}"
        out.append(new)
    return out


def summarize(paths: list[Path], out_dir: Path, prefix: str) -> None:
    rows: list[dict[str, str]] = []
    for path in paths:
        rows.extend(read_csv_rows(path))
    full = add_best_single_and_deltas(rows)
    all_csv = out_dir / f"{prefix}_all_configs.csv"
    best_csv = out_dir / f"{prefix}_best_summary.csv"
    write_csv(all_csv, full)

    best_rows: list[dict] = []
    scales = sorted({r["scale_id"] for r in full})
    for scale_id in scales:
        sub = [r for r in full if r["scale_id"] == scale_id]
        for eps in EPSILONS:
            rho_key = f"rho@{eps}"
            resolved_key = f"resolved@{eps}"
            candidates = [
                r for r in sub
                if str(r.get(resolved_key, "True")).strip().lower() in {"true", "1"}
            ]
            if not candidates:
                raise RuntimeError(
                    f"no spectrally resolved configuration for {scale_id} at epsilon={eps}; "
                    "increase --n-modes-max"
                )
            best = max(candidates, key=lambda r: (float(r[rho_key]), -int(float(r["subset_size"]))))
            unresolved = [
                r for r in sub
                if str(r.get(resolved_key, "False")).strip().lower() not in {"true", "1"}
            ]
            unresolved_upper = max(
                (float(r[rho_key]) for r in unresolved),
                default=float("-inf"),
            )
            best_rho = float(best[rho_key])
            certified = not unresolved or best_rho >= unresolved_upper - 1e-12
            if not certified:
                raise RuntimeError(
                    f"best resolved configuration for {scale_id} at epsilon={eps} "
                    f"has rho={best_rho:.8g}, below unresolved upper bound "
                    f"{unresolved_upper:.8g}; increase --n-modes-max"
                )
            best_rows.append({
                "system": best["system"],
                "scale_id": scale_id,
                "N": int(float(best["N"])),
                "T": int(float(best["T"])),
                "epsilon": eps,
                "best_subset": best["subset"],
                "best_subset_size": int(float(best["subset_size"])),
                "best_omega": float(best["omega"]),
                "best_rho": best_rho,
                "best_k_star": float(best[f"k_star@{eps}"]),
                "spectral_contract": best.get("spectral_contract", SPECTRAL_CONTRACT),
                "resolved": True,
                "best_single_rho": float(best[f"best_single_rho@{eps}"]),
                "best_single_subset": best[f"best_single_subset@{eps}"],
                "delta_rho": float(best[f"delta_rho@{eps}"]),
                "best_certified": bool(certified),
                "max_unresolved_rho_upper_bound": (
                    unresolved_upper if unresolved else float("nan")
                ),
            })
    best_rows.sort(key=lambda r: (r["system"], r["scale_id"], r["epsilon"]))
    write_csv(best_csv, best_rows)
    print(f"\nAll configs:  {all_csv}", flush=True)
    print(f"Best summary: {best_csv}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run fullscale Stage 1 compressibility sweep from registry.")
    parser.add_argument("--registry", default=str(REGISTRY))
    parser.add_argument("--out-dir", default=str(OUT_DIR))
    parser.add_argument("--out-prefix", default="stage1_fullscale")
    parser.add_argument("--scale-id", action="append", default=None, help="Run only selected scale_id; repeatable.")
    parser.add_argument("--n-modes-max", type=int, default=800)
    parser.add_argument(
        "--solver",
        choices=("eigsh-sm", "dense-subset", "shift-invert"),
        default="eigsh-sm",
        help="Multilayer eigensolver; default preserves the original Stage 1 method.",
    )
    parser.add_argument(
        "--only-config",
        action="append",
        type=parse_config_spec,
        default=[],
        help="Run only one config as SCALE_ID:SUBSET:OMEGA; repeatable.",
    )
    parser.add_argument(
        "--skip-config",
        action="append",
        type=parse_config_spec,
        default=[],
        help="Skip one config as SCALE_ID:SUBSET:OMEGA; repeatable.",
    )
    parser.add_argument(
        "--config-timeout-s",
        type=float,
        default=0.0,
        help="Wall-time cutoff per unfinished config; 0 disables. Timed-out configs are not checkpointed.",
    )
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = read_registry(Path(args.registry))
    if args.scale_id:
        keep = set(args.scale_id)
        rows = [r for r in rows if r["scale_id"] in keep]
    if not rows:
        raise SystemExit("no registry rows selected")
    print("Selected Stage 1 fullscale rows:", flush=True)
    for r in rows:
        print(f"  {r['system']:<8} {r['scale_id']:<30} T={r['T']} N={r['N']} cache={r['cache_path']}", flush=True)
    if args.dry_run:
        return

    skip_configs = set(args.skip_config or [])
    only_configs = set(args.only_config or [])
    config_timeout_s = args.config_timeout_s if args.config_timeout_s and args.config_timeout_s > 0 else None
    paths = [
        run_scale(
            r,
            out_dir=out_dir,
            n_modes_max=args.n_modes_max,
            force=args.force,
            skip_configs=skip_configs,
            config_timeout_s=config_timeout_s,
            only_configs=only_configs,
            solver=args.solver,
        )
        for r in rows
    ]
    summarize(paths, out_dir, args.out_prefix)


if __name__ == "__main__":
    main()






