"""Targeted L5 temporal-layer ablation for the fullscale Stage 1 revision.

This script deliberately does not run the full five-layer combinatorial sweep.
It evaluates a small set of diagnostic configurations that test whether the
cached temporal-slice layer (W_layer5) adds spectral compressibility beyond the
current L1-L4 static multilayer baseline.
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

import numpy as np
import scipy.sparse as sp


REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.revision import stage1_fullscale_sweep as s1


OUT_DIR = REPO_ROOT / "figures" / "revision" / "stage1_l5_ablation"
BEST_SUMMARY = REPO_ROOT / "figures" / "revision" / "stage1_fullscale" / "stage1_fullscale_9scales_best_summary.csv"
EPSILONS = s1.EPSILONS
OMEGAS = s1.OMEGAS
FIELDNAMES = [
    "system", "scale_id", "cache", "N", "T", "sampling", "spatial_scope", "temporal_scope",
    "config_role", "subset", "subset_size", "omega", "layer5_collapse", "n_l5_slices",
    "n_modes_max", "solver", "time_s", "spectral_contract", "captured_energy_fraction",
    "l5_adjacent_jaccard_mean", "l5_allpair_jaccard_mean",
    "l5_mean_edge_persistence", "l5_persistent_all_frac", "l5_persistent_half_frac",
]
for _eps in EPSILONS:
    FIELDNAMES.extend([
        f"r_super@{_eps}", f"k_star@{_eps}", f"rho@{_eps}", f"resolved@{_eps}"
    ])
for _eps in EPSILONS:
    FIELDNAMES.append(f"cap_hit@{_eps}")


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(path)


def safe_scale_id(scale_id: str) -> str:
    return s1.safe_scale_id(scale_id)


def config_key(row: dict) -> tuple[str, str, str, str, str]:
    return (
        str(row["subset"]),
        f"{float(row['omega']):.12g}",
        str(row.get("layer5_collapse", "")),
        str(row.get("n_modes_max", "")),
        str(row.get("solver", "")),
    )


def sym_no_diag(W) -> sp.csr_matrix:
    A = W.tocsr(copy=True) if sp.issparse(W) else sp.csr_matrix(np.asarray(W))
    A = A.astype(np.float64)
    A.setdiag(0.0)
    A.eliminate_zeros()
    return A.maximum(A.T).tocsr()


def upper_binary(W: sp.csr_matrix) -> sp.csr_matrix:
    B = sp.triu(W, k=1).tocsr()
    if B.nnz:
        B.data = np.ones_like(B.data, dtype=np.float64)
    return B


def mean_jaccard(binary_slices: list[sp.csr_matrix], *, adjacent_only: bool) -> float:
    if len(binary_slices) < 2:
        return float("nan")
    values: list[float] = []
    pairs = zip(binary_slices[:-1], binary_slices[1:]) if adjacent_only else (
        (binary_slices[i], binary_slices[j])
        for i in range(len(binary_slices))
        for j in range(i + 1, len(binary_slices))
    )
    for A, B in pairs:
        inter = A.multiply(B).nnz
        union = A.nnz + B.nnz - inter
        values.append(float(inter / union) if union else 1.0)
    return float(np.mean(values)) if values else float("nan")


def collapse_layer5(cache: dict, mode: str) -> tuple[sp.csr_matrix, dict[str, float]]:
    raw = cache.get("W_layer5")
    if not isinstance(raw, list) or not raw:
        raise ValueError("cache has no non-empty W_layer5 list")

    slices = [sym_no_diag(W) for W in raw]
    n = len(slices)
    binary = [upper_binary(W) for W in slices]

    W_sum = slices[0].copy()
    for W in slices[1:]:
        W_sum = W_sum + W
    W_mean = (W_sum * (1.0 / n)).tocsr()

    B_count = binary[0].copy()
    for B in binary[1:]:
        B_count = B_count + B
    B_count.eliminate_zeros()
    union_edges = max(B_count.nnz, 1)
    persistence_upper = (B_count * (1.0 / n)).tocsr()
    persistence = (persistence_upper + persistence_upper.T).tocsr()

    if mode == "mean":
        W = W_mean
    elif mode == "persistence":
        W = persistence
    elif mode == "stable":
        W = W_mean.multiply(persistence).tocsr()
    else:
        raise ValueError(f"unknown layer5 collapse mode: {mode}")
    W.setdiag(0.0)
    W.eliminate_zeros()

    metrics = {
        "n_l5_slices": float(n),
        "l5_adjacent_jaccard_mean": mean_jaccard(binary, adjacent_only=True),
        "l5_allpair_jaccard_mean": mean_jaccard(binary, adjacent_only=False),
        "l5_mean_edge_persistence": float(persistence_upper.data.mean()) if persistence_upper.nnz else 0.0,
        "l5_persistent_all_frac": float(np.mean(B_count.data >= n)) if B_count.nnz else 0.0,
        "l5_persistent_half_frac": float(np.mean(B_count.data >= (0.5 * n))) if B_count.nnz else 0.0,
    }
    return W, metrics


def load_best_l1_l4(path: Path) -> dict[str, list[str]]:
    rows = read_csv(path)
    out: dict[str, list[str]] = {}
    for row in rows:
        scale = row["scale_id"]
        subset = row["best_subset"]
        out.setdefault(scale, [])
        if subset not in out[scale]:
            out[scale].append(subset)
    return out


def targeted_configs(scale_id: str, best_by_scale: dict[str, list[str]]) -> list[tuple[str, str]]:
    configs: list[tuple[str, str]] = [("l5_alone", "L5")]
    best_subsets = best_by_scale.get(scale_id, [])
    for subset in best_subsets:
        configs.append(("best_l1_l4", subset))
        with_l5 = "+".join([*subset.split("+"), "L5"])
        configs.append(("best_l1_l4_plus_l5", with_l5))
    configs.extend([
        ("l2_plus_l5", "L2+L5"),
        ("l1_l2_plus_l5", "L1+L2+L5"),
        ("all_static_plus_l5", "L1+L2+L3+L4+L5"),
    ])

    seen: set[str] = set()
    unique: list[tuple[str, str]] = []
    for role, subset in configs:
        tokens = subset.split("+")
        canonical = "+".join(dict.fromkeys(tokens))
        if canonical not in seen:
            seen.add(canonical)
            unique.append((role, canonical))
    return unique


def omegas_for_subset(subset: str) -> tuple[float, ...]:
    return (OMEGAS[0],) if len(subset.split("+")) == 1 else OMEGAS


def run_scale(
    row: dict[str, str],
    *,
    best_by_scale: dict[str, list[str]],
    out_dir: Path,
    n_modes_max: int,
    layer5_collapse: str,
    force: bool,
    dry_run: bool,
    config_timeout_s: float | None,
    solver: str,
) -> Path:
    scale_id = row["scale_id"]
    out_path = out_dir / f"stage1_l5_{safe_scale_id(scale_id)}_{layer5_collapse}_m{n_modes_max}_configs.csv"
    if force and out_path.exists():
        out_path.unlink()

    out_rows = [dict(r) for r in read_csv(out_path)]
    legacy_rows = [r for r in out_rows if r.get("spectral_contract") != s1.SPECTRAL_CONTRACT]
    if legacy_rows:
        raise RuntimeError(
            f"{out_path} contains legacy spectral rows; use --force or a new --out-dir"
        )
    completed = {config_key(r) for r in out_rows}

    cache_path = REPO_ROOT / row["cache_path"]
    cache = s1.load_cache(cache_path)
    X = np.asarray(cache["X"], dtype=np.float64)
    X = X - X.mean(axis=0, keepdims=True)
    T, N = X.shape
    static_laps = s1.layer_laplacians(cache)
    W_l5, l5_metrics = collapse_layer5(cache, layer5_collapse)
    layers = dict(static_laps)
    layers["L5"] = s1.sparse_normalized_laplacian(W_l5)

    print("\n" + "=" * 78, flush=True)
    print(f"L5 ablation scale={scale_id} cache={cache_path.name} T={T} N={N}", flush=True)
    print(f"collapse={layer5_collapse} slices={int(l5_metrics['n_l5_slices'])}", flush=True)
    print("=" * 78, flush=True)

    configs = targeted_configs(scale_id, best_by_scale)
    for role, subset in configs:
        for omega in omegas_for_subset(subset):
            key = (subset, f"{float(omega):.12g}", layer5_collapse, str(n_modes_max), solver if len(subset.split("+")) > 1 else "single-layer")
            if key in completed:
                print(f"  skip {subset:<18} omega={omega:<4g} checkpointed", flush=True)
                continue
            if dry_run:
                print(f"  dry-run {role:<22} {subset:<18} omega={omega:<4g}", flush=True)
                continue
            laps = [layers[token] for token in subset.split("+")]
            t0 = time.time()
            ranks, resolved, captured = s1.evaluate_config_with_timeout(
                laps,
                X,
                omega,
                n_modes_max=n_modes_max,
                timeout_s=config_timeout_s,
                solver=solver,
            )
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
                "config_role": role,
                "subset": subset,
                "subset_size": len(subset.split("+")),
                "omega": float(omega),
                "layer5_collapse": layer5_collapse,
                "n_l5_slices": int(l5_metrics["n_l5_slices"]),
                "n_modes_max": int(n_modes_max),
                "solver": solver if len(laps) > 1 else "single-layer",
                "time_s": float(elapsed),
                "spectral_contract": s1.SPECTRAL_CONTRACT,
                "captured_energy_fraction": float(captured),
                **l5_metrics,
            }
            for eps in EPSILONS:
                r_super = int(ranks[eps])
                subset_size = len(subset.split("+"))
                rec[f"r_super@{eps}"] = r_super
                rec[f"k_star@{eps}"] = float(r_super / subset_size)
                rec[f"rho@{eps}"] = float(1.0 - r_super / (N * subset_size))
                rec[f"resolved@{eps}"] = bool(resolved[eps])
                rec[f"cap_hit@{eps}"] = not bool(resolved[eps])
            out_rows.append(rec)
            completed.add(key)
            write_csv(out_path, out_rows)
            print(
                f"  {subset:<18} omega={omega:<4g} {elapsed:8.1f}s "
                f"checkpoint {len(completed)}",
                flush=True,
            )
    if dry_run:
        print(f"  dry-run complete: {len(configs)} target subsets", flush=True)
    else:
        print(f"  wrote {out_path}", flush=True)
    return out_path


def summarize(paths: list[Path], out_dir: Path, prefix: str) -> None:
    rows: list[dict[str, str]] = []
    for path in paths:
        rows.extend(read_csv(path))
    if not rows:
        print("no completed rows to summarize", flush=True)
        return

    best_rows: list[dict] = []
    scales = sorted({r["scale_id"] for r in rows})
    for scale_id in scales:
        sub = [r for r in rows if r["scale_id"] == scale_id]
        for eps in EPSILONS:
            rho_key = f"rho@{eps}"
            resolved_key = f"resolved@{eps}"
            candidates = [
                r for r in sub
                if str(r.get(resolved_key, "False")).strip().lower() in {"true", "1"}
            ]
            if not candidates:
                raise RuntimeError(
                    f"no spectrally resolved L5 configuration for {scale_id} at epsilon={eps}; "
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
                    f"best resolved L5 configuration for {scale_id} at epsilon={eps} "
                    f"has rho={best_rho:.8g}, below unresolved upper bound "
                    f"{unresolved_upper:.8g}; increase --n-modes-max"
                )
            baseline_candidates = [
                r for r in sub
                if r["config_role"] in {"best_l1_l4"} and "L5" not in r["subset"]
            ]
            baseline = max(baseline_candidates, key=lambda r: float(r[rho_key])) if baseline_candidates else None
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
                "spectral_contract": best.get("spectral_contract", s1.SPECTRAL_CONTRACT),
                "resolved": True,
                "baseline_l1_l4_rho": float(baseline[rho_key]) if baseline else float("nan"),
                "delta_rho_vs_best_l1_l4": float(best[rho_key]) - float(baseline[rho_key]) if baseline else float("nan"),
                "l5_adjacent_jaccard_mean": float(best["l5_adjacent_jaccard_mean"]),
                "l5_allpair_jaccard_mean": float(best["l5_allpair_jaccard_mean"]),
                "l5_mean_edge_persistence": float(best["l5_mean_edge_persistence"]),
                "best_certified": bool(certified),
                "max_unresolved_rho_upper_bound": (
                    unresolved_upper if unresolved else float("nan")
                ),
            })
            for cap_eps in EPSILONS:
                best_rows[-1][f"cap_hit@{cap_eps}"] = str(best.get(f"cap_hit@{cap_eps}", ""))

    s1.write_csv(out_dir / f"{prefix}_all_configs.csv", rows)
    s1.write_csv(out_dir / f"{prefix}_best_summary.csv", best_rows)
    print(f"summary: {out_dir / f'{prefix}_all_configs.csv'}", flush=True)
    print(f"summary: {out_dir / f'{prefix}_best_summary.csv'}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=s1.REGISTRY)
    parser.add_argument("--best-summary", type=Path, default=BEST_SUMMARY)
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--scale-id", action="append", default=None)
    parser.add_argument("--n-modes-max", type=int, default=800)
    parser.add_argument("--layer5-collapse", choices=["stable", "mean", "persistence"], default="stable")
    parser.add_argument("--solver", choices=["eigsh-sm", "dense-subset", "shift-invert"], default="eigsh-sm")
    parser.add_argument("--config-timeout-s", type=float, default=0.0)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--summary-prefix", default="stage1_l5_ablation")
    args = parser.parse_args()

    rows = s1.read_registry(args.registry)
    if args.scale_id:
        wanted = set(args.scale_id)
        rows = [r for r in rows if r["scale_id"] in wanted]
    if not rows:
        raise SystemExit("no registry rows selected")

    best_by_scale = load_best_l1_l4(args.best_summary)
    timeout = args.config_timeout_s if args.config_timeout_s and args.config_timeout_s > 0 else None
    paths: list[Path] = []
    for row in rows:
        path = run_scale(
            row,
            best_by_scale=best_by_scale,
            out_dir=args.out_dir,
            n_modes_max=args.n_modes_max,
            layer5_collapse=args.layer5_collapse,
            force=args.force,
            dry_run=args.dry_run,
            config_timeout_s=timeout,
            solver=args.solver,
        )
        paths.append(path)

    if not args.dry_run:
        summarize(paths, args.out_dir, args.summary_prefix)


if __name__ == "__main__":
    main()
