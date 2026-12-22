"""Hybrid covariance-and-graph Stage 2 reconstruction diagnostics.

This script tests the deployable version of the Stage-1-guided reconstruction
idea.  The frozen Stage 2 baseline uses a covariance plug-in linear-MMSE
reconstructor (implemented in the codebase as ``blue_reconstruct``).  The
graph-only diagnostic solves a pure Stage-1 graph Tikhonov problem and can
rescue some failure modes, but it also destroys strong covariance cases.

For a fixed selected set S, this hybrid backend solves

    min_x ||P_S x - y_S||_2^2
        + alpha ||x - x_linear||_2^2
        + lambda x^T L_stage1 x,

where x_linear is the train-covariance linear-MMSE reconstruction.  Hyper-
parameters are selected on the validation block only and evaluated once on the
held-out test block.
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.sparse as sp
import scipy.sparse.linalg as spla

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
for p in (REPO_ROOT, SCRIPT_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import stage2_graph_regularized_reconstruction as gr
import stage2_temporal_split as s2

from sensingcompress.selection.reconstruction import reconstruction_r2


OUT_DIR = REPO_ROOT / "figures" / "revision" / "stage2_hybrid_graph"
GRAPH_SELECTION_CHECKPOINT_DIR = (
    REPO_ROOT / "figures" / "revision" / "stage2_graph_regularized" / "selection_checkpoints"
)

DEFAULT_ALPHA_GRID = (0.1, 1.0, 10.0)
DEFAULT_LAMBDA_GRID = (0.0, 1e-5, 1e-4, 1e-3, 1e-2)

RESULT_COLUMNS = [
    "cache", "system", "scale_id", "scope", "N", "T_total", "signal_key",
    "split_mode", "split_spec", "T_train", "T_val", "T_test",
    "train_start", "train_end", "val_start", "val_end", "test_start", "test_end",
    "selection_method", "seed", "k", "k_frac",
    "stage1_source", "stage1_epsilon", "stage1_subset", "stage1_omega",
    "stage1_rho", "stage1_k_star", "stage1_layer_count", "stage1_l5_collapse",
    "best_alpha", "best_lambda",
    "val_r2_hybrid_unsel", "val_r2_linear_unsel",
    "test_r2_hybrid_unsel", "test_r2_hybrid_all",
    "test_r2_linear_unsel", "test_r2_linear_all",
    "test_delta_hybrid_minus_linear",
    "selection_path", "elapsed_select_s", "elapsed_val_s", "elapsed_test_s",
]

VAL_COLUMNS = [
    "cache", "scale_id", "selection_method", "seed", "k", "k_frac",
    "stage1_source", "stage1_epsilon", "stage1_subset",
    "alpha", "lambda", "val_r2_hybrid_unsel", "val_r2_hybrid_all",
    "elapsed_s",
]

KEY_COLUMNS = [
    "cache", "scale_id", "selection_method", "seed", "k",
    "stage1_source", "stage1_epsilon", "stage1_subset",
]


def append_rows(out_path: Path, rows: list[dict], columns: list[str]) -> None:
    if not rows:
        return
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows)
    for col in columns:
        if col not in df.columns:
            df[col] = ""
    df = df[columns]
    header = not out_path.exists() or out_path.stat().st_size == 0
    df.to_csv(out_path, mode="a", header=header, index=False)


def existing_completed(out_path: Path) -> set[tuple[str, str, str, str, int, str, str, str]]:
    if not out_path.exists():
        return set()
    try:
        df = pd.read_csv(out_path)
    except pd.errors.EmptyDataError:
        return set()
    if not set(KEY_COLUMNS).issubset(df.columns):
        return set()
    done: set[tuple[str, str, str, str, int, str, str, str]] = set()
    for row in df[KEY_COLUMNS].itertuples(index=False):
        done.add((
            str(row.cache),
            str(row.scale_id),
            str(row.selection_method),
            s2.normalize_seed_key(row.seed),
            int(row.k),
            str(row.stage1_source),
            f"{float(row.stage1_epsilon):.8g}",
            str(row.stage1_subset),
        ))
    return done


def hybrid_graph_reconstruct(
    X: np.ndarray,
    S: np.ndarray,
    L: sp.csr_matrix,
    X_linear: np.ndarray,
    alpha: float,
    lam: float,
    *,
    ridge: float,
    data_weight: float,
    chunk_size: int,
) -> np.ndarray:
    """Solve the anchored graph reconstruction problem for all time rows."""
    if alpha <= 0:
        raise ValueError("alpha must be positive for the hybrid anchor")
    T, N = X.shape
    S = np.asarray(S, dtype=int)
    diag = np.full(N, float(ridge) + float(alpha), dtype=np.float64)
    diag[S] += float(data_weight)

    if float(lam) == 0.0:
        X_hat = (float(alpha) * X_linear) / diag[None, :]
        X_hat[:, S] = (
            float(alpha) * X_linear[:, S] + float(data_weight) * X[:, S]
        ) / diag[S][None, :]
        return X_hat

    A = (float(lam) * L).tocsc() + sp.diags(diag, format="csc")
    solve = spla.factorized(A)

    X_hat = np.empty_like(X, dtype=np.float64)
    for start in range(0, T, chunk_size):
        stop = min(start + chunk_size, T)
        B = float(alpha) * X_linear[start:stop, :].T
        B[S, :] += float(data_weight) * X[start:stop, S].T
        X_hat[start:stop, :] = solve(B).T
    return X_hat


def eval_r2_pair(X: np.ndarray, X_hat: np.ndarray, S: np.ndarray) -> tuple[float, float]:
    notS = np.setdiff1d(np.arange(X.shape[1]), np.asarray(S, dtype=int))
    return reconstruction_r2(X, X_hat, indices=notS), reconstruction_r2(X, X_hat)


def choose_hyperparams(
    X_val: np.ndarray,
    S: np.ndarray,
    prior: gr.Stage1Prior,
    X_linear_val: np.ndarray,
    args: argparse.Namespace,
    val_path: Path,
    base_row: dict,
) -> tuple[float, float, float, float]:
    best_alpha: float | None = None
    best_lam: float | None = None
    best_r2 = -np.inf
    t0 = time.time()

    combos = [(float(a), float(lam)) for a in args.alpha_grid for lam in args.lambda_grid]
    iterator = s2.progress(combos, enabled=not args.no_tqdm, desc="alpha/lambda", unit="cfg")
    for alpha, lam in iterator:
        if alpha <= 0:
            continue
        t_cfg = time.time()
        X_hat = hybrid_graph_reconstruct(
            X_val, S, prior.L, X_linear_val, alpha, lam,
            ridge=args.hybrid_ridge,
            data_weight=args.data_weight,
            chunk_size=args.solve_chunk_size,
        )
        r2_unsel, r2_all = eval_r2_pair(X_val, X_hat, S)
        elapsed = time.time() - t_cfg
        row = {
            **base_row,
            "alpha": alpha,
            "lambda": lam,
            "val_r2_hybrid_unsel": r2_unsel,
            "val_r2_hybrid_all": r2_all,
            "elapsed_s": elapsed,
        }
        append_rows(val_path, [row], VAL_COLUMNS)
        if r2_unsel > best_r2:
            best_r2 = float(r2_unsel)
            best_alpha = alpha
            best_lam = lam

    if best_alpha is None or best_lam is None:
        raise RuntimeError("alpha/lambda grid produced no valid candidates")
    return best_alpha, best_lam, best_r2, time.time() - t0


def run_one(cache_path: Path, args: argparse.Namespace, out_path: Path, val_path: Path, completed: set) -> list[dict]:
    registry = gr.read_registry(args.registry)
    scale_id = args.scale_id_override or gr.infer_scale_id(cache_path, registry)
    cache = s2.load_cache(cache_path)
    signal_key = "X_raw" if "X_raw" in cache else "X"
    X_raw = np.asarray(cache[signal_key], dtype=np.float64)
    raw_dates = cache.get("dates", pd.RangeIndex(X_raw.shape[0]))
    dates = pd.DatetimeIndex(raw_dates) if not isinstance(raw_dates, pd.RangeIndex) else raw_dates
    meta = cache.get("meta", {})
    T, N = X_raw.shape
    split = gr.split_threeway(scale_id, dates, T)
    if min(len(split.train), len(split.val), len(split.test)) < 10:
        raise ValueError(
            f"split too small for {scale_id}: train={len(split.train)} "
            f"val={len(split.val)} test={len(split.test)}"
        )

    X_train, mu = s2.centered(X_raw[split.train])
    X_val, _ = s2.centered(X_raw[split.val], mean=mu)
    X_test, _ = s2.centered(X_raw[split.test], mean=mu)
    Sigma_train = s2.train_covariance(X_train, ridge=0.0)
    prior = gr.load_stage1_prior(cache, scale_id, args)
    k_grid = sorted(set(max(1, min(N - 1, int(round(N * f)))) for f in args.k_frac))
    k_max = max(k_grid)

    train_start, train_end = gr.date_label(dates, split.train)
    val_start, val_end = gr.date_label(dates, split.val)
    test_start, test_end = gr.date_label(dates, split.test)

    print(
        f"\n=== {scale_id} | {cache_path.name} ===\n"
        f"  shape: T={T}, N={N}; split={split.mode} {split.spec}; "
        f"train={len(split.train)}, val={len(split.val)}, test={len(split.test)}; "
        f"k_grid={k_grid}; prior={prior.subset} eps={prior.epsilon:g}",
        flush=True,
    )

    all_rows: list[dict] = []
    seeds_by_method = {"random": [str(s) for s in s2.parse_int_list(args.random_seeds)]}
    for method in args.selection_methods:
        seeds = seeds_by_method.get(method, [""])
        for seed in seeds:
            if args.dry_run:
                for k in k_grid:
                    print(f"  DRY RUN would evaluate {method} seed={seed or '-'} k={k}", flush=True)
                continue

            S_full, ckpt, elapsed_select = gr.select_or_resume(
                cache, cache_path, X_train, Sigma_train, split, prior, k_max, method, seed, args
            )
            for k in k_grid:
                key = (
                    cache_path.name, scale_id, method, s2.normalize_seed_key(seed), int(k),
                    prior.source, f"{prior.epsilon:.8g}", prior.subset,
                )
                if key in completed and not args.force:
                    print(f"  skip completed {method} seed={seed or '-'} k={k}", flush=True)
                    continue

                S = np.asarray(S_full[:k], dtype=int)
                t_linear_val = time.time()
                X_linear_val = s2.blue_reconstruct(X_val, S, Sigma=Sigma_train, ridge=args.linear_ridge)
                val_linear_unsel, _ = eval_r2_pair(X_val, X_linear_val, S)
                elapsed_linear_val = time.time() - t_linear_val

                base_row = {
                    "cache": cache_path.name,
                    "scale_id": scale_id,
                    "selection_method": method,
                    "seed": s2.normalize_seed_key(seed),
                    "k": int(k),
                    "k_frac": k / N,
                    "stage1_source": prior.source,
                    "stage1_epsilon": prior.epsilon,
                    "stage1_subset": prior.subset,
                }
                best_alpha, best_lam, val_hybrid_unsel, elapsed_val = choose_hyperparams(
                    X_val, S, prior, X_linear_val, args, val_path, base_row
                )
                elapsed_val += elapsed_linear_val

                t_test = time.time()
                X_linear_test = s2.blue_reconstruct(X_test, S, Sigma=Sigma_train, ridge=args.linear_ridge)
                test_linear_unsel, test_linear_all = eval_r2_pair(X_test, X_linear_test, S)
                X_hybrid_test = hybrid_graph_reconstruct(
                    X_test, S, prior.L, X_linear_test, best_alpha, best_lam,
                    ridge=args.hybrid_ridge,
                    data_weight=args.data_weight,
                    chunk_size=args.solve_chunk_size,
                )
                test_hybrid_unsel, test_hybrid_all = eval_r2_pair(X_test, X_hybrid_test, S)
                elapsed_test = time.time() - t_test

                row = {
                    "cache": cache_path.name,
                    "system": meta.get("system", registry.get(scale_id, {}).get("system", "?")),
                    "scale_id": scale_id,
                    "scope": meta.get("scope", meta.get("signal", registry.get(scale_id, {}).get("spatial_scope", "-"))),
                    "N": N,
                    "T_total": T,
                    "signal_key": signal_key,
                    "split_mode": split.mode,
                    "split_spec": split.spec,
                    "T_train": len(split.train),
                    "T_val": len(split.val),
                    "T_test": len(split.test),
                    "train_start": train_start,
                    "train_end": train_end,
                    "val_start": val_start,
                    "val_end": val_end,
                    "test_start": test_start,
                    "test_end": test_end,
                    "selection_method": method,
                    "seed": s2.normalize_seed_key(seed),
                    "k": int(k),
                    "k_frac": k / N,
                    "stage1_source": prior.source,
                    "stage1_epsilon": prior.epsilon,
                    "stage1_subset": prior.subset,
                    "stage1_omega": prior.omega,
                    "stage1_rho": prior.rho,
                    "stage1_k_star": prior.k_star,
                    "stage1_layer_count": prior.layer_count,
                    "stage1_l5_collapse": prior.l5_collapse,
                    "best_alpha": best_alpha,
                    "best_lambda": best_lam,
                    "val_r2_hybrid_unsel": val_hybrid_unsel,
                    "val_r2_linear_unsel": val_linear_unsel,
                    "test_r2_hybrid_unsel": test_hybrid_unsel,
                    "test_r2_hybrid_all": test_hybrid_all,
                    "test_r2_linear_unsel": test_linear_unsel,
                    "test_r2_linear_all": test_linear_all,
                    "test_delta_hybrid_minus_linear": test_hybrid_unsel - test_linear_unsel,
                    "selection_path": str(ckpt.relative_to(REPO_ROOT)) if ckpt.is_relative_to(REPO_ROOT) else str(ckpt),
                    "elapsed_select_s": elapsed_select,
                    "elapsed_val_s": elapsed_val,
                    "elapsed_test_s": elapsed_test,
                }
                append_rows(out_path, [row], RESULT_COLUMNS)
                completed.add(key)
                all_rows.append(row)
                print(
                    f"  saved {method} seed={seed or '-'} k={k} "
                    f"alpha={best_alpha:g} lambda={best_lam:g} "
                    f"val_hybrid={val_hybrid_unsel:.4f} "
                    f"test_hybrid={test_hybrid_unsel:.4f} "
                    f"test_linear={test_linear_unsel:.4f}",
                    flush=True,
                )
    return all_rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", action="append", help="cache pkl path/name; if omitted, --scale-id diagnostics are used")
    parser.add_argument("--scale-id", action="append", help="registry scale_id; defaults to five diagnostic systems")
    parser.add_argument("--scale-id-override", default=None)
    parser.add_argument("--selection-methods", nargs="+", default=["stage1_guided_gsp_qr", "gsp_qr", "mi_greedy"], choices=["stage1_guided_gsp_qr", "gsp_qr", "mi_greedy", "random"])
    parser.add_argument("--k-frac", nargs="+", type=float, default=list(gr.DEFAULT_K_FRAC))
    parser.add_argument("--alpha-grid", nargs="+", type=float, default=list(DEFAULT_ALPHA_GRID))
    parser.add_argument("--lambda-grid", nargs="+", type=float, default=list(DEFAULT_LAMBDA_GRID))
    parser.add_argument("--stage1-epsilon", type=float, default=0.05)
    parser.add_argument("--stage1-k-factor", type=float, default=1.0)
    parser.add_argument("--layer5-collapse", choices=["stable", "mean", "persistence"], default="stable")
    parser.add_argument("--min-bandwidth", type=int, default=32)
    parser.add_argument("--gsp-graph-k", type=int, default=4)
    parser.add_argument("--linear-ridge", type=float, default=1e-6)
    parser.add_argument("--hybrid-ridge", type=float, default=1e-8)
    parser.add_argument("--data-weight", type=float, default=1.0)
    parser.add_argument("--solve-chunk-size", type=int, default=256)
    parser.add_argument("--random-seeds", default="0-2")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--out", default="stage2_hybrid_graph_5diagnostics.csv")
    parser.add_argument("--val-out", default="stage2_hybrid_graph_5diagnostics_validation.csv")
    parser.add_argument("--checkpoint-dir", type=Path, default=GRAPH_SELECTION_CHECKPOINT_DIR)
    parser.add_argument("--stage1-selection-checkpoint-dir", type=Path, default=gr.STAGE1_SELECTION_CHECKPOINT_DIR)
    parser.add_argument("--registry", type=Path, default=gr.REGISTRY)
    parser.add_argument("--stage1-l5-summary", type=Path, default=gr.STAGE1_L5_SUMMARY)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-tqdm", action="store_true")
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    args.checkpoint_dir.mkdir(parents=True, exist_ok=True)
    out_path = args.out_dir / args.out
    val_path = args.out_dir / args.val_out
    completed = set() if args.force else existing_completed(out_path)

    registry = gr.read_registry(args.registry)
    cache_paths: list[Path] = []
    if args.cache:
        cache_paths.extend(s2.resolve_cache(c) for c in args.cache)
    else:
        scale_ids = args.scale_id or list(gr.DEFAULT_DIAGNOSTIC_SCALE_IDS)
        for scale_id in scale_ids:
            cache_paths.append(gr.cache_for_scale(scale_id, registry))

    print(f"output: {out_path}", flush=True)
    print(f"validation output: {val_path}", flush=True)
    print(f"selection checkpoints: {args.checkpoint_dir}", flush=True)
    print(f"already completed rows: {len(completed)}", flush=True)
    print(f"selection_methods: {args.selection_methods}", flush=True)
    print(f"k_frac: {args.k_frac}", flush=True)
    print(f"alpha_grid: {args.alpha_grid}", flush=True)
    print(f"lambda_grid: {args.lambda_grid}", flush=True)
    print(f"caches: {len(cache_paths)}", flush=True)

    all_rows: list[dict] = []
    for cache_path in cache_paths:
        all_rows.extend(run_one(cache_path, args, out_path, val_path, completed))
    print(f"done; new rows this run: {len(all_rows)}; output={out_path}", flush=True)


if __name__ == "__main__":
    main()
