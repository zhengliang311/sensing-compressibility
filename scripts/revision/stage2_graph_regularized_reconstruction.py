"""Graph-regularized Stage 2 reconstruction diagnostics.

This script tests the next link in the revision chain: whether the Stage 1
graph operator can improve reconstruction itself, not only sensor selection.

For a fixed selected set S, the new reconstruction backend solves

    min_x ||P_S x - y_S||_2^2 + lambda x^T L_stage1 x,

with lambda selected on a validation block and evaluated once on the held-out
test block. The frozen BLUE / linear-MMSE reconstruction is reported on the
same selected sensors for reference.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import math
import sys
import time
from dataclasses import dataclass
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

import stage2_temporal_split as s2
import stage2_stage1_guided as guided
import stage2_train_only_prior as train_prior

from sensingcompress.selection.reconstruction import reconstruction_r2


OUT_DIR = REPO_ROOT / "figures" / "revision" / "stage2_graph_regularized"
REGISTRY = REPO_ROOT / "configs" / "fullscale_systems_registry.csv"
STAGE1_L5_SUMMARY = REPO_ROOT / "figures" / "revision" / "stage1_l5_ablation" / "stage1_l5_ablation_9scales_best_summary.csv"
STAGE1_L5_ALL_CONFIGS = REPO_ROOT / "figures" / "revision" / "stage1_l5_ablation" / "stage1_l5_ablation_9scales_all_configs.csv"
STAGE1_SELECTION_CHECKPOINT_DIR = REPO_ROOT / "figures" / "revision" / "stage2_train_only" / "selection_checkpoints"
TRAIN_STAGE1_L5_SUMMARY = REPO_ROOT / "figures" / "revision" / "stage2_train_only" / "stage1_l5" / "stage2_train_l5_best_summary.csv"
TRAIN_STAGE1_L5_ALL_CONFIGS = REPO_ROOT / "figures" / "revision" / "stage2_train_only" / "stage1_l5" / "stage2_train_l5_all_configs.csv"

DEFAULT_DIAGNOSTIC_SCALE_IDS = (
    "tamu_load_N1125",
    "tamu_voltage_N10000",
    "pems_d4_all_mainline_L1",
    "pems_d4d7_mainline_L2",
    "epa_us_2024_N807",
)
DEFAULT_K_FRAC = (0.05, 0.10, 0.20)
DEFAULT_LAMBDA_GRID = (1e-4, 1e-3, 1e-2, 1e-1, 1.0, 10.0, 100.0, 1000.0)

RESULT_COLUMNS = [
    "cache", "system", "scale_id", "scope", "N", "T_total", "signal_key",
    "split_mode", "split_spec", "T_train", "T_val", "T_test",
    "train_start", "train_end", "val_start", "val_end", "test_start", "test_end",
    "selection_method", "seed", "k", "k_frac",
    "stage1_source", "stage1_epsilon", "stage1_subset", "stage1_omega",
    "stage1_rho", "stage1_k_star", "stage1_layer_count", "stage1_l5_collapse",
    "graph_prior_contract", "graph_fingerprint", "selection_fingerprint",
    "best_lambda", "val_r2_graph_unsel", "val_r2_blue_unsel",
    "test_r2_graph_unsel", "test_r2_graph_all",
    "test_r2_blue_unsel", "test_r2_blue_all",
    "selection_path", "elapsed_select_s", "elapsed_val_s", "elapsed_test_s",
]
VAL_COLUMNS = [
    "cache", "scale_id", "selection_method", "seed", "k", "k_frac",
    "stage1_source", "stage1_epsilon", "stage1_subset", "graph_prior_contract",
    "graph_fingerprint", "selection_fingerprint", "lambda",
    "val_r2_graph_unsel", "val_r2_graph_all", "elapsed_s",
]
KEY_COLUMNS = [
    "cache", "scale_id", "selection_method", "seed", "k",
    "stage1_source", "stage1_epsilon", "stage1_subset", "graph_prior_contract",
    "graph_fingerprint", "selection_fingerprint",
]


@dataclass(frozen=True)
class Split3:
    train: np.ndarray
    val: np.ndarray
    test: np.ndarray
    mode: str
    spec: str


@dataclass(frozen=True)
class Stage1Prior:
    source: str
    epsilon: float
    subset: str
    omega: float
    rho: float
    k_star: float
    layer_count: int
    l5_collapse: str
    L: sp.csr_matrix
    contract: str
    graph_fingerprint: str
    graph_cache: dict
    cache_path: Path


def selection_fingerprint(selected: np.ndarray) -> str:
    """Hash an unordered physical-sensor set using a stable binary encoding."""
    values = np.asarray(selected, dtype=np.int64).reshape(-1)
    if len(np.unique(values)) != len(values):
        raise ValueError("selected sensor indices must be unique")
    values = np.sort(values).astype("<i8", copy=False)
    digest = hashlib.sha256()
    digest.update(b"selected_sensor_indices_v1\0")
    digest.update(np.asarray([len(values)], dtype="<i8").tobytes())
    digest.update(values.tobytes(order="C"))
    return digest.hexdigest()


def read_registry(path: Path = REGISTRY) -> dict[str, dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    return {row["scale_id"]: row for row in rows}


def cache_for_scale(scale_id: str, registry: dict[str, dict[str, str]]) -> Path:
    if scale_id not in registry:
        raise KeyError(f"unknown scale_id {scale_id!r}")
    rel = registry[scale_id].get("cache_path", "")
    if not rel:
        raise ValueError(f"registry has no cache_path for {scale_id}")
    return REPO_ROOT / rel


def infer_scale_id(cache_path: Path, registry: dict[str, dict[str, str]]) -> str:
    cache_name = cache_path.name
    for scale_id, row in registry.items():
        if Path(row.get("cache_path", "")).name == cache_name:
            return scale_id
    raise ValueError(f"cannot infer scale_id for cache {cache_path}")


def normalize_seed_key(seed: object) -> str:
    return s2.normalize_seed_key(seed)


def existing_completed(out_path: Path) -> set[tuple[str, str, str, str, int, str, str, str, str, str, str]]:
    if not out_path.exists():
        return set()
    try:
        df = pd.read_csv(out_path)
    except pd.errors.EmptyDataError:
        return set()
    if not set(KEY_COLUMNS).issubset(df.columns):
        return set()
    done = set()
    for row in df[KEY_COLUMNS].itertuples(index=False):
        done.add((
            str(row.cache),
            str(row.scale_id),
            str(row.selection_method),
            normalize_seed_key(row.seed),
            int(row.k),
            str(row.stage1_source),
            f"{float(row.stage1_epsilon):.8g}",
            str(row.stage1_subset),
            str(row.graph_prior_contract),
            str(row.graph_fingerprint),
            str(row.selection_fingerprint),
        ))
    return done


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
    if not header:
        existing_columns = list(pd.read_csv(out_path, nrows=0).columns)
        if existing_columns != columns:
            raise RuntimeError(
                f"refusing to mix result schemas in {out_path}; use a new output directory "
                "for the training-only fingerprinted experiment"
            )
    df.to_csv(out_path, mode="a", header=header, index=False)


def date_label(dates, idx: np.ndarray) -> tuple[str, str]:
    if len(idx) == 0:
        return "", ""
    if isinstance(dates, pd.RangeIndex):
        return str(int(idx[0])), str(int(idx[-1]))
    return str(dates[idx[0]]), str(dates[idx[-1]])


def split_threeway(scale_id: str, dates: pd.DatetimeIndex | pd.RangeIndex, T: int) -> Split3:
    if scale_id.startswith("pems_"):
        week = s2.week_indices(pd.DatetimeIndex(dates))
        train = np.where(np.isin(week, [1, 2]))[0]
        val = np.where(week == 3)[0]
        test = np.where(week == 4)[0]
        return Split3(train, val, test, "week_val", "train_weeks=1,2;val_weeks=3;test_weeks=4")
    if scale_id.startswith("webtris_"):
        week = s2.week_indices(pd.DatetimeIndex(dates))
        train = np.where(np.isin(week, [1, 2, 3, 4, 5, 6, 7, 8]))[0]
        val = np.where(np.isin(week, [9, 10]))[0]
        test = np.where(np.isin(week, [11, 12]))[0]
        return Split3(train, val, test, "week_val", "train_weeks=1-8;val_weeks=9-10;test_weeks=11-12")
    if scale_id in {"epa_ca_2024_N103", "epa_us_2024_N807"}:
        dti = pd.DatetimeIndex(dates)
        train = np.where(np.isin(dti.month, [1, 2, 3, 4, 5, 12]))[0]
        val = np.where(np.isin(dti.month, [9, 10, 11]))[0]
        test = np.where(np.isin(dti.month, [6, 7, 8]))[0]
        return Split3(train, val, test, "season_val", "train=winter,spring;val=fall;test=summer")
    if (
        scale_id.startswith("eea_hourly_pm25_")
        or scale_id.startswith("eea_daily_pm25_")
        or scale_id.startswith("epa_hourly_pm25_")
    ):
        dti = pd.DatetimeIndex(dates)
        train = np.where((dti.year >= 2018) & (dti.year <= 2022))[0]
        val = np.where(dti.year == 2023)[0]
        test = np.where(dti.year == 2024)[0]
        return Split3(train, val, test, "year_val", "train_years=2018-2022;val_year=2023;test_year=2024")
    n_train = int(round(T * 0.60))
    n_val = int(round(T * 0.10))
    idx = np.arange(T)
    train = idx[:n_train]
    val = idx[n_train:n_train + n_val]
    test = idx[n_train + n_val:]
    return Split3(train, val, test, "chronological_val", "train_frac=0.60;val_frac=0.10;test_frac=0.30")


def load_stage1_prior(
    cache: dict,
    cache_path: Path,
    scale_id: str,
    split: Split3,
    dates: pd.DatetimeIndex | pd.RangeIndex,
    registry_row: dict[str, str],
    args: argparse.Namespace,
) -> Stage1Prior:
    if args.graph_prior_contract == "train_only_v1":
        policy = train_prior.policy_for_scale(scale_id, registry_row, cache)
        fingerprint = train_prior.graph_artifact_fingerprint(scale_id, split.train, policy, cache)
        prior_path = train_prior.artifact_path(args.train_graph_dir, scale_id, fingerprint)
        if not prior_path.exists():
            raise FileNotFoundError(
                f"missing training-only graph artifact for {scale_id}: {prior_path}\n"
                "Build it with scripts/revision/stage2_train_only_prior.py before Stage 2."
            )
        prior_cache = s2.load_cache(prior_path)
        train_prior.validate_artifact(prior_cache, fingerprint=fingerprint, train_idx=split.train)
        summary_path = args.train_stage1_l5_summary
        all_configs_path = args.train_stage1_l5_all_configs
        source_label = "train_only_stable_l5"
        contract = train_prior.CONTRACT
    else:
        prior_cache = cache
        prior_path = cache_path
        fingerprint = "legacy_full_window"
        summary_path = args.stage1_l5_summary
        all_configs_path = args.stage1_l5_all_configs
        source_label = "stable_l5_legacy_full_window"
        contract = "legacy_full_window"

    summary = guided.read_stage1_summary(summary_path, source_label)
    key = (scale_id, round(float(args.stage1_epsilon), 8))
    if key not in summary:
        raise KeyError(f"Stage 1 summary missing stable_l5 {scale_id} epsilon={args.stage1_epsilon}")
    row = summary[key]
    subset = str(getattr(args, "stage1_subset_override", None) or row["best_subset"])
    omega = float(row["best_omega"])
    rho = float(row["best_rho"])
    k_star = float(row["best_k_star"])
    source = source_label
    if getattr(args, "stage1_subset_override", None):
        source = f"{source_label}_override"
        all_configs_path = Path(all_configs_path)
        if all_configs_path.exists():
            all_df = pd.read_csv(all_configs_path)
            eps_token = f"{float(args.stage1_epsilon):g}"
            rho_col = f"rho@{eps_token}"
            k_col = f"k_star@{eps_token}"
            q = all_df[(all_df["scale_id"] == scale_id) & (all_df["subset"] == subset)].copy()
            if getattr(args, "stage1_omega_override", None) is not None:
                q = q[np.isclose(q["omega"].astype(float), float(args.stage1_omega_override))]
            if len(q) and rho_col in q.columns and k_col in q.columns:
                q = q.sort_values([rho_col, k_col], ascending=[False, True])
                cfg_row = q.iloc[0]
                omega = float(cfg_row["omega"])
                rho = float(cfg_row[rho_col])
                k_star = float(cfg_row[k_col])
        if getattr(args, "stage1_omega_override", None) is not None:
            omega = float(args.stage1_omega_override)
    L, layer_count = guided.aggregate_stage1_laplacian(prior_cache, subset, args.layer5_collapse)
    return Stage1Prior(
        source=source,
        epsilon=float(args.stage1_epsilon),
        subset=subset,
        omega=omega,
        rho=rho,
        k_star=k_star,
        layer_count=int(layer_count),
        l5_collapse=args.layer5_collapse,
        L=L,
        contract=contract,
        graph_fingerprint=fingerprint,
        graph_cache=prior_cache,
        cache_path=prior_path,
    )


def stage1_cfg_for_selection(prior: Stage1Prior, N: int, k_max: int, args: argparse.Namespace) -> guided.Stage1Config:
    k_factor = float(args.stage1_k_factor)
    K_raw = max(1, int(math.ceil(prior.k_star * k_factor)))
    K_used = min(N - 1, max(K_raw, k_max, args.min_bandwidth))
    return guided.Stage1Config(
        source=prior.source,
        epsilon=prior.epsilon,
        k_factor=k_factor,
        subset=prior.subset,
        omega=prior.omega,
        rho=prior.rho,
        k_star=prior.k_star,
        K_raw=K_raw,
        K_used=K_used,
        l5_collapse=prior.l5_collapse,
    )


def select_or_resume(
    cache: dict,
    cache_path: Path,
    X_train: np.ndarray,
    Sigma_train: np.ndarray,
    split: Split3,
    prior: Stage1Prior,
    k_max: int,
    method: str,
    seed: str,
    args: argparse.Namespace,
) -> tuple[np.ndarray, Path, float]:
    if method in {"mi_greedy", "gsp_qr", "random"}:
        method_seed: int | str | None = int(seed) if method == "random" else ""
        S_full, ckpt, elapsed, _ = s2.load_or_compute_selection(
            cache, cache_path, X_train, Sigma_train, k_max,
            method, method_seed, split.mode, split.spec, args
        )
        return np.asarray(S_full, dtype=int), ckpt, float(elapsed)
    if method == "stage1_guided_gsp_qr":
        cfg = stage1_cfg_for_selection(prior, X_train.shape[1], k_max, args)
        if not args.force and args.stage1_selection_checkpoint_dir:
            pattern = (
                f"{prior.cache_path.stem}__*stage1graph__K{cfg.K_used}__"
                f"collapse{cfg.l5_collapse}__*.npz"
            )
            for candidate in sorted(Path(args.stage1_selection_checkpoint_dir).glob(pattern)):
                try:
                    data = np.load(candidate, allow_pickle=True)
                    subset = str(data.get("stage1_subset", ""))
                    fingerprint = str(data.get("graph_fingerprint", ""))
                    S_full = np.asarray(data["S_full"], dtype=int)
                except Exception:
                    continue
                if (
                    subset == cfg.subset
                    and fingerprint == prior.graph_fingerprint
                    and len(S_full) >= k_max
                ):
                    print(
                        f"  reuse stage1 selection from previous checkpoint: "
                        f"{candidate.name} ({len(S_full)} sensors)",
                        flush=True,
                    )
                    return S_full, candidate, 0.0
        S_full, ckpt, elapsed, _, _ = guided.load_or_compute_stage1_selection(
            prior.graph_cache, prior.cache_path, split.mode, split.spec, cfg, k_max, args
        )
        with np.load(ckpt, allow_pickle=True) as data:
            payload = {key: data[key] for key in data.files}
        payload["graph_prior_contract"] = prior.contract
        payload["graph_fingerprint"] = prior.graph_fingerprint
        np.savez_compressed(ckpt, **payload)
        return np.asarray(S_full, dtype=int), ckpt, float(elapsed)
    raise ValueError(f"unknown selection method: {method}")


def graph_tikhonov_reconstruct(
    X: np.ndarray,
    S: np.ndarray,
    L: sp.csr_matrix,
    lam: float,
    *,
    ridge: float,
    data_weight: float,
    chunk_size: int,
) -> np.ndarray:
    T, N = X.shape
    S = np.asarray(S, dtype=int)
    diag = np.full(N, float(ridge), dtype=np.float64)
    diag[S] += float(data_weight)
    A = (float(lam) * L).tocsc() + sp.diags(diag, format="csc")
    solve = spla.factorized(A)

    X_hat = np.empty_like(X, dtype=np.float64)
    for start in range(0, T, chunk_size):
        stop = min(start + chunk_size, T)
        width = stop - start
        B = np.zeros((N, width), dtype=np.float64)
        B[S, :] = data_weight * X[start:stop, S].T
        X_hat[start:stop, :] = solve(B).T
    return X_hat


def eval_r2_pair(X: np.ndarray, X_hat: np.ndarray, S: np.ndarray) -> tuple[float, float]:
    notS = np.setdiff1d(np.arange(X.shape[1]), np.asarray(S, dtype=int))
    return reconstruction_r2(X, X_hat, indices=notS), reconstruction_r2(X, X_hat)


def choose_lambda(
    X_val: np.ndarray,
    S: np.ndarray,
    prior: Stage1Prior,
    args: argparse.Namespace,
    val_path: Path,
    base_row: dict,
) -> tuple[float, float, list[dict], float]:
    rows: list[dict] = []
    best_lam = None
    best_r2 = -np.inf
    t0 = time.time()
    iterator = s2.progress(args.lambda_grid, enabled=not args.no_tqdm, desc="lambda", unit="lam")
    for lam in iterator:
        t_lam = time.time()
        X_hat = graph_tikhonov_reconstruct(
            X_val, S, prior.L, float(lam),
            ridge=args.graph_ridge,
            data_weight=args.data_weight,
            chunk_size=args.solve_chunk_size,
        )
        r2_unsel, r2_all = eval_r2_pair(X_val, X_hat, S)
        elapsed = time.time() - t_lam
        row = {
            **base_row,
            "lambda": float(lam),
            "val_r2_graph_unsel": r2_unsel,
            "val_r2_graph_all": r2_all,
            "elapsed_s": elapsed,
        }
        rows.append(row)
        append_rows(val_path, [row], VAL_COLUMNS)
        if r2_unsel > best_r2:
            best_r2 = float(r2_unsel)
            best_lam = float(lam)
    if best_lam is None:
        raise RuntimeError("lambda grid produced no candidates")
    return best_lam, best_r2, rows, time.time() - t0


def run_one(cache_path: Path, args: argparse.Namespace, out_path: Path, val_path: Path, completed: set) -> list[dict]:
    registry = read_registry(args.registry)
    scale_id = args.scale_id_override or guided.infer_scale_id(cache_path, registry)
    cache = s2.load_cache(cache_path)
    signal_key = "X_raw" if "X_raw" in cache else "X"
    X_raw = np.asarray(cache[signal_key], dtype=np.float64)
    raw_dates = cache.get("dates", pd.RangeIndex(X_raw.shape[0]))
    dates = pd.DatetimeIndex(raw_dates) if not isinstance(raw_dates, pd.RangeIndex) else raw_dates
    meta = cache.get("meta", {})
    T, N = X_raw.shape
    split = split_threeway(scale_id, dates, T)
    if min(len(split.train), len(split.val), len(split.test)) < 10:
        raise ValueError(
            f"split too small for {scale_id}: train={len(split.train)} "
            f"val={len(split.val)} test={len(split.test)}"
        )

    X_train, mu = s2.centered(X_raw[split.train])
    X_val, _ = s2.centered(X_raw[split.val], mean=mu)
    X_test, _ = s2.centered(X_raw[split.test], mean=mu)
    Sigma_train = s2.train_covariance(X_train, ridge=0.0)
    registry_row = registry.get(scale_id, {})
    prior = load_stage1_prior(cache, cache_path, scale_id, split, dates, registry_row, args)
    k_grid = sorted(set(max(1, min(N - 1, int(round(N * f)))) for f in args.k_frac))
    k_max = max(k_grid)

    train_start, train_end = date_label(dates, split.train)
    val_start, val_end = date_label(dates, split.val)
    test_start, test_end = date_label(dates, split.test)

    print(
        f"\n=== {scale_id} | {cache_path.name} ===\n"
        f"  shape: T={T}, N={N}; split={split.mode} {split.spec}; "
        f"train={len(split.train)}, val={len(split.val)}, test={len(split.test)}; "
        f"k_grid={k_grid}; prior={prior.subset} eps={prior.epsilon:g}",
        flush=True,
    )

    all_rows: list[dict] = []
    seeds_by_method = {
        "random": [str(s) for s in s2.parse_int_list(args.random_seeds)],
    }
    for method in args.selection_methods:
        seeds = seeds_by_method.get(method, [""])
        for seed in seeds:
            if args.dry_run:
                for k in k_grid:
                    print(f"  DRY RUN would evaluate {method} seed={seed or '-'} k={k}", flush=True)
                continue
            S_full, ckpt, elapsed_select = select_or_resume(
                cache, cache_path, X_train, Sigma_train, split, prior, k_max, method, seed, args
            )
            for k in k_grid:
                S = np.asarray(S_full[:k], dtype=int)
                selected_fingerprint = selection_fingerprint(S)
                key = (
                    cache_path.name, scale_id, method, normalize_seed_key(seed), int(k),
                    prior.source, f"{prior.epsilon:.8g}", prior.subset,
                    prior.contract, prior.graph_fingerprint, selected_fingerprint,
                )
                if key in completed and not args.force:
                    print(f"  skip completed {method} seed={seed or '-'} k={k}", flush=True)
                    continue

                t_blue_val = time.time()
                X_blue_val = s2.blue_reconstruct(X_val, S, Sigma=Sigma_train, ridge=args.blue_ridge)
                val_blue_unsel, _ = eval_r2_pair(X_val, X_blue_val, S)
                elapsed_blue_val = time.time() - t_blue_val

                base_row = {
                    "cache": cache_path.name,
                    "scale_id": scale_id,
                    "selection_method": method,
                    "seed": normalize_seed_key(seed),
                    "k": int(k),
                    "k_frac": k / N,
                    "stage1_source": prior.source,
                    "stage1_epsilon": prior.epsilon,
                    "stage1_subset": prior.subset,
                    "graph_prior_contract": prior.contract,
                    "graph_fingerprint": prior.graph_fingerprint,
                    "selection_fingerprint": selected_fingerprint,
                }
                best_lam, val_graph_unsel, _, elapsed_val = choose_lambda(
                    X_val, S, prior, args, val_path, base_row
                )
                elapsed_val += elapsed_blue_val

                t_test = time.time()
                X_graph_test = graph_tikhonov_reconstruct(
                    X_test, S, prior.L, best_lam,
                    ridge=args.graph_ridge,
                    data_weight=args.data_weight,
                    chunk_size=args.solve_chunk_size,
                )
                test_graph_unsel, test_graph_all = eval_r2_pair(X_test, X_graph_test, S)
                X_blue_test = s2.blue_reconstruct(X_test, S, Sigma=Sigma_train, ridge=args.blue_ridge)
                test_blue_unsel, test_blue_all = eval_r2_pair(X_test, X_blue_test, S)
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
                    "seed": normalize_seed_key(seed),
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
                    "graph_prior_contract": prior.contract,
                    "graph_fingerprint": prior.graph_fingerprint,
                    "selection_fingerprint": selected_fingerprint,
                    "best_lambda": best_lam,
                    "val_r2_graph_unsel": val_graph_unsel,
                    "val_r2_blue_unsel": val_blue_unsel,
                    "test_r2_graph_unsel": test_graph_unsel,
                    "test_r2_graph_all": test_graph_all,
                    "test_r2_blue_unsel": test_blue_unsel,
                    "test_r2_blue_all": test_blue_all,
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
                    f"lambda={best_lam:g} val_graph={val_graph_unsel:.4f} "
                    f"test_graph={test_graph_unsel:.4f} test_blue={test_blue_unsel:.4f}",
                    flush=True,
                )
    return all_rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", action="append", help="cache pkl path/name; if omitted, --scale-id diagnostics are used")
    parser.add_argument("--scale-id", action="append", help="registry scale_id; defaults to five diagnostic systems")
    parser.add_argument("--scale-id-override", default=None)
    parser.add_argument("--selection-methods", nargs="+", default=["stage1_guided_gsp_qr", "gsp_qr", "mi_greedy"], choices=["stage1_guided_gsp_qr", "gsp_qr", "mi_greedy", "random"])
    parser.add_argument("--k-frac", nargs="+", type=float, default=list(DEFAULT_K_FRAC))
    parser.add_argument("--lambda-grid", nargs="+", type=float, default=list(DEFAULT_LAMBDA_GRID))
    parser.add_argument("--stage1-epsilon", type=float, default=0.05)
    parser.add_argument("--stage1-k-factor", type=float, default=1.0)
    parser.add_argument("--layer5-collapse", choices=["stable", "mean", "persistence"], default="stable")
    parser.add_argument("--min-bandwidth", type=int, default=32)
    parser.add_argument("--gsp-graph-k", type=int, default=4)
    parser.add_argument("--blue-ridge", type=float, default=1e-6)
    parser.add_argument("--graph-ridge", type=float, default=1e-8)
    parser.add_argument("--data-weight", type=float, default=1.0)
    parser.add_argument("--solve-chunk-size", type=int, default=256)
    parser.add_argument("--random-seeds", default="0-2")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--out", default="stage2_graph_regularized_5diagnostics.csv")
    parser.add_argument("--val-out", default="stage2_graph_regularized_5diagnostics_lambda_validation.csv")
    parser.add_argument("--checkpoint-dir", type=Path, default=None)
    parser.add_argument("--stage1-selection-checkpoint-dir", type=Path, default=STAGE1_SELECTION_CHECKPOINT_DIR)
    parser.add_argument("--registry", type=Path, default=REGISTRY)
    parser.add_argument(
        "--graph-prior-contract",
        choices=["train_only_v1", "legacy_full_window"],
        default="train_only_v1",
    )
    parser.add_argument("--train-graph-dir", type=Path, default=train_prior.DEFAULT_ARTIFACT_ROOT)
    parser.add_argument("--train-stage1-l5-summary", type=Path, default=TRAIN_STAGE1_L5_SUMMARY)
    parser.add_argument("--train-stage1-l5-all-configs", type=Path, default=TRAIN_STAGE1_L5_ALL_CONFIGS)
    parser.add_argument("--stage1-l5-summary", type=Path, default=STAGE1_L5_SUMMARY)
    parser.add_argument("--stage1-l5-all-configs", type=Path, default=STAGE1_L5_ALL_CONFIGS)
    parser.add_argument("--stage1-subset-override", default=None)
    parser.add_argument("--stage1-omega-override", type=float, default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-tqdm", action="store_true")
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.checkpoint_dir is None:
        args.checkpoint_dir = args.out_dir / "selection_checkpoints"
    args.checkpoint_dir.mkdir(parents=True, exist_ok=True)
    out_path = args.out_dir / args.out
    val_path = args.out_dir / args.val_out
    completed = set() if args.force else existing_completed(out_path)

    registry = read_registry(args.registry)
    cache_paths: list[Path] = []
    if args.cache:
        cache_paths.extend(s2.resolve_cache(c) for c in args.cache)
    else:
        scale_ids = args.scale_id or list(DEFAULT_DIAGNOSTIC_SCALE_IDS)
        for scale_id in scale_ids:
            cache_paths.append(cache_for_scale(scale_id, registry))

    print(f"output: {out_path}", flush=True)
    print(f"validation output: {val_path}", flush=True)
    print(f"selection checkpoints: {args.checkpoint_dir}", flush=True)
    print(f"already completed rows: {len(completed)}", flush=True)
    print(f"selection_methods: {args.selection_methods}", flush=True)
    print(f"k_frac: {args.k_frac}", flush=True)
    print(f"lambda_grid: {args.lambda_grid}", flush=True)
    print(f"caches: {len(cache_paths)}", flush=True)

    all_rows: list[dict] = []
    for cache_path in cache_paths:
        all_rows.extend(run_one(cache_path, args, out_path, val_path, completed))
    print(f"done; new rows this run: {len(all_rows)}; output={out_path}", flush=True)


if __name__ == "__main__":
    main()
