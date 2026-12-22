"""Full temporal-block L5 ablation for the fullscale Stage 1 revision.

This is an extended validation, not the primary L5 analysis. Unlike
stage1_l5_ablation.py, which collapses the temporal-slice list into one stable
N x N graph, this script keeps each W_layer5 slice as an independent block in
the supra-Laplacian.

Because adding many temporal blocks changes the denominator of rho, the output
always reports both rho and per-sensor-equivalent k_star = r_star / block_count.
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


OUT_DIR = REPO_ROOT / "figures" / "revision" / "stage1_l5_temporal_block"
BEST_SUMMARY = REPO_ROOT / "figures" / "revision" / "stage1_fullscale" / "stage1_fullscale_9scales_best_summary.csv"
EPSILONS = s1.EPSILONS
DEFAULT_OMEGAS = (1.0,)


FIELDNAMES = [
    "system", "scale_id", "cache", "N", "T", "sampling", "spatial_scope", "temporal_scope",
    "config_role", "subset", "static_subset", "block_count", "n_l5_slices", "omega",
    "n_modes_max", "solver", "time_s", "spectral_contract", "captured_energy_fraction",
    "l5_adjacent_jaccard_mean", "l5_allpair_jaccard_mean",
    "l5_mean_edge_persistence", "l5_persistent_all_frac", "l5_persistent_half_frac",
]
for _eps in EPSILONS:
    FIELDNAMES.extend([
        f"r_super@{_eps}",
        f"k_star@{_eps}",
        f"rho@{_eps}",
        f"resolved@{_eps}",
        f"cap_hit@{_eps}",
    ])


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


def config_key(row: dict) -> tuple[str, str, str, str]:
    return (
        str(row["subset"]),
        f"{float(row['omega']):.12g}",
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


def load_l5_slices(cache: dict) -> tuple[list[sp.csr_matrix], dict[str, float]]:
    raw = cache.get("W_layer5")
    if not isinstance(raw, list) or not raw:
        raise ValueError("cache has no non-empty W_layer5 list")
    slices = [sym_no_diag(W) for W in raw]
    binary = [upper_binary(W) for W in slices]
    B_count = binary[0].copy()
    for B in binary[1:]:
        B_count = B_count + B
    B_count.eliminate_zeros()
    n = len(slices)
    persistence_upper = (B_count * (1.0 / n)).tocsr()
    metrics = {
        "n_l5_slices": float(n),
        "l5_adjacent_jaccard_mean": mean_jaccard(binary, adjacent_only=True),
        "l5_allpair_jaccard_mean": mean_jaccard(binary, adjacent_only=False),
        "l5_mean_edge_persistence": float(persistence_upper.data.mean()) if persistence_upper.nnz else 0.0,
        "l5_persistent_all_frac": float(np.mean(B_count.data >= n)) if B_count.nnz else 0.0,
        "l5_persistent_half_frac": float(np.mean(B_count.data >= (0.5 * n))) if B_count.nnz else 0.0,
    }
    return slices, metrics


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


def target_configs(scale_id: str, best_by_scale: dict[str, list[str]], include_all_static: bool) -> list[tuple[str, str]]:
    configs: list[tuple[str, str]] = [("l5_blocks_alone", "L5blocks")]
    for subset in best_by_scale.get(scale_id, []):
        configs.append(("best_l1_l4", subset))
        configs.append(("best_l1_l4_plus_l5_blocks", subset + "+L5blocks"))
    if include_all_static:
        configs.append(("all_static_plus_l5_blocks", "L1+L2+L3+L4+L5blocks"))

    seen: set[str] = set()
    unique: list[tuple[str, str]] = []
    for role, subset in configs:
        tokens = subset.split("+")
        canonical = "+".join(dict.fromkeys(tokens))
        if canonical not in seen:
            seen.add(canonical)
            unique.append((role, canonical))
    return unique


def parse_omegas(spec: str) -> tuple[float, ...]:
    vals = []
    for part in spec.split(","):
        part = part.strip()
        if part:
            vals.append(float(part))
    return tuple(vals) or DEFAULT_OMEGAS


def layers_for_subset(
    subset: str,
    static_laps: dict[str, sp.csr_matrix],
    l5_laps: list[sp.csr_matrix],
) -> tuple[list[sp.csr_matrix], str]:
    laps: list[sp.csr_matrix] = []
    static_tokens: list[str] = []
    for token in subset.split("+"):
        if token == "L5blocks":
            laps.extend(l5_laps)
        else:
            laps.append(static_laps[token])
            static_tokens.append(token)
    return laps, "+".join(static_tokens)


def run_scale(
    row: dict[str, str],
    *,
    best_by_scale: dict[str, list[str]],
    out_dir: Path,
    n_modes_max: int,
    omegas: tuple[float, ...],
    include_all_static: bool,
    force: bool,
    dry_run: bool,
    config_timeout_s: float | None,
    solver: str,
) -> Path:
    scale_id = row["scale_id"]
    omega_tag = "-".join(f"{o:g}" for o in omegas).replace(".", "p")
    out_path = out_dir / f"stage1_l5_temporal_blocks_{safe_scale_id(scale_id)}_m{n_modes_max}_omega{omega_tag}_configs.csv"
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
    l5_slices, l5_metrics = load_l5_slices(cache)
    l5_laps = [s1.sparse_normalized_laplacian(W) for W in l5_slices]

    print("\n" + "=" * 78, flush=True)
    print(
        f"L5 temporal-block scale={scale_id} cache={cache_path.name} T={T} N={N} "
        f"slices={len(l5_laps)}",
        flush=True,
    )
    print("=" * 78, flush=True)

    for role, subset in target_configs(scale_id, best_by_scale, include_all_static):
        for omega in omegas:
            laps, static_subset = layers_for_subset(subset, static_laps, l5_laps)
            solver_key = solver if len(laps) > 1 else "single-layer"
            key = (subset, f"{float(omega):.12g}", str(n_modes_max), solver_key)
            if key in completed:
                print(f"  skip {subset:<28} omega={omega:<4g} checkpointed", flush=True)
                continue
            if dry_run:
                print(
                    f"  dry-run {role:<30} {subset:<28} omega={omega:<4g} "
                    f"blocks={len(laps)} super_n={N * len(laps)}",
                    flush=True,
                )
                continue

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
            block_count = len(laps)
            rec: dict[str, str | int | float | bool] = {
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
                "static_subset": static_subset,
                "block_count": int(block_count),
                "n_l5_slices": int(l5_metrics["n_l5_slices"]),
                "omega": float(omega),
                "n_modes_max": int(n_modes_max),
                "solver": solver_key,
                "time_s": float(elapsed),
                "spectral_contract": s1.SPECTRAL_CONTRACT,
                "captured_energy_fraction": float(captured),
                **l5_metrics,
            }
            for eps in EPSILONS:
                r_super = int(ranks[eps])
                rec[f"r_super@{eps}"] = r_super
                rec[f"k_star@{eps}"] = float(r_super / block_count)
                rec[f"rho@{eps}"] = float(1.0 - r_super / (N * block_count))
                rec[f"resolved@{eps}"] = bool(resolved[eps])
                rec[f"cap_hit@{eps}"] = not bool(resolved[eps])
            out_rows.append(rec)
            completed.add(key)
            write_csv(out_path, out_rows)
            print(
                f"  {subset:<28} omega={omega:<4g} blocks={block_count:<3d} "
                f"{elapsed:8.1f}s checkpoint {len(completed)}",
                flush=True,
            )

    if not dry_run:
        print(f"  wrote {out_path}", flush=True)
    return out_path


def summarize(paths: list[Path], out_dir: Path, prefix: str, best_l1_l4_path: Path) -> None:
    rows: list[dict[str, str]] = []
    for path in paths:
        rows.extend(read_csv(path))
    if not rows:
        print("no completed rows to summarize", flush=True)
        return

    frozen = read_csv(best_l1_l4_path)
    frozen_rho = {
        (r["scale_id"], float(r["epsilon"])): float(r["best_rho"])
        for r in frozen
    }

    best_rows: list[dict] = []
    for scale_id in sorted({r["scale_id"] for r in rows}):
        sub = [r for r in rows if r["scale_id"] == scale_id]
        for eps in EPSILONS:
            rho_key = f"rho@{eps}"
            best = max(sub, key=lambda r: (float(r[rho_key]), -int(float(r["block_count"]))))
            base = frozen_rho.get((scale_id, eps), float("nan"))
            row = {
                "system": best["system"],
                "scale_id": scale_id,
                "N": int(float(best["N"])),
                "T": int(float(best["T"])),
                "epsilon": eps,
                "best_subset": best["subset"],
                "best_role": best["config_role"],
                "best_block_count": int(float(best["block_count"])),
                "n_l5_slices": int(float(best["n_l5_slices"])),
                "best_omega": float(best["omega"]),
                "best_rho": float(best[rho_key]),
                "best_k_star": float(best[f"k_star@{eps}"]),
                "frozen_l1_l4_rho": base,
                "delta_rho_vs_frozen_l1_l4": float(best[rho_key]) - base,
                "l5_adjacent_jaccard_mean": float(best["l5_adjacent_jaccard_mean"]),
                "l5_allpair_jaccard_mean": float(best["l5_allpair_jaccard_mean"]),
                "l5_mean_edge_persistence": float(best["l5_mean_edge_persistence"]),
            }
            for cap_eps in EPSILONS:
                row[f"cap_hit@{cap_eps}"] = str(best.get(f"cap_hit@{cap_eps}", ""))
            best_rows.append(row)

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
    parser.add_argument("--omegas", default="1", help="Comma-separated omegas. Default: 1")
    parser.add_argument("--include-all-static", action="store_true")
    parser.add_argument("--solver", choices=["eigsh-sm", "dense-subset", "shift-invert"], default="eigsh-sm")
    parser.add_argument("--config-timeout-s", type=float, default=0.0)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--summary-prefix", default="stage1_l5_temporal_blocks")
    args = parser.parse_args()

    rows = s1.read_registry(args.registry)
    if args.scale_id:
        wanted = set(args.scale_id)
        rows = [r for r in rows if r["scale_id"] in wanted]
    if not rows:
        raise SystemExit("no registry rows selected")

    best_by_scale = load_best_l1_l4(args.best_summary)
    omegas = parse_omegas(args.omegas)
    timeout = args.config_timeout_s if args.config_timeout_s and args.config_timeout_s > 0 else None

    paths: list[Path] = []
    for row in rows:
        paths.append(run_scale(
            row,
            best_by_scale=best_by_scale,
            out_dir=args.out_dir,
            n_modes_max=args.n_modes_max,
            omegas=omegas,
            include_all_static=args.include_all_static,
            force=args.force,
            dry_run=args.dry_run,
            config_timeout_s=timeout,
            solver=args.solver,
        ))

    if not args.dry_run:
        summarize(paths, args.out_dir, args.summary_prefix, args.best_summary)


if __name__ == "__main__":
    main()
