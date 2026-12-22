"""Stage1-guided Stage 2 sensor-selection diagnostics.

This script is the first actionability test after the fullscale Stage 1 and L5
refresh. It keeps the frozen Stage 2 temporal-holdout protocol, but adds a
sensor selector that uses the Stage 1 best graph operator instead of the
train-only Pearson graph used by the baseline GSP-QR method.

The output intentionally goes to a new directory so the frozen Stage 2 baseline
is not overwritten.
"""

from __future__ import annotations

import argparse
import copy
import csv
import math
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.sparse as sp

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_DIR = Path(__file__).resolve().parent
for p in (REPO_ROOT, SCRIPT_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import stage1_fullscale_sweep as s1
import stage1_l5_ablation as l5_stage1
import stage2_temporal_split as s2

from sensingcompress.selection.gsp_optimal import select_via_laplacian


OUT_DIR = REPO_ROOT / "figures" / "revision" / "stage2_stage1_guided"
REGISTRY = REPO_ROOT / "configs" / "fullscale_systems_registry.csv"
STAGE1_STATIC_SUMMARY = REPO_ROOT / "figures" / "revision" / "stage1_fullscale" / "stage1_fullscale_9scales_best_summary.csv"
STAGE1_L5_SUMMARY = REPO_ROOT / "figures" / "revision" / "stage1_l5_ablation" / "stage1_l5_ablation_9scales_best_summary.csv"

DEFAULT_DIAGNOSTIC_SCALE_IDS = (
    "tamu_load_N1125",
    "tamu_voltage_N10000",
    "pems_d4_all_mainline_L1",
    "pems_d4d7_mainline_L2",
    "epa_us_2024_N807",
)
DEFAULT_EPSILONS = (0.05, 0.10, 0.20)
DEFAULT_K_FACTORS = (0.5, 1.0, 2.0, 4.0)
DEFAULT_K_FRAC = (0.05, 0.10, 0.20)

RESULT_COLUMNS = [
    "cache", "system", "scale_id", "scope", "N", "T_total", "signal_key",
    "split_mode", "split_spec", "T_train", "T_test",
    "train_start", "train_end", "test_start", "test_end",
    "method", "seed", "k", "k_frac",
    "stage1_source", "stage1_epsilon", "stage1_k_factor",
    "stage1_subset", "stage1_omega", "stage1_rho", "stage1_k_star",
    "stage1_K_raw", "stage1_K_used", "stage1_layer_count",
    "stage1_l5_collapse",
    "r2_unsel_test", "r2_all_test",
    "selection_path", "elapsed_select_s", "elapsed_eval_s",
]
KEY_COLUMNS = [
    "cache", "split_mode", "split_spec", "method", "seed", "k",
    "stage1_source", "stage1_epsilon", "stage1_k_factor",
]


@dataclass(frozen=True)
class Stage1Config:
    source: str
    epsilon: float
    k_factor: float
    subset: str
    omega: float
    rho: float
    k_star: float
    K_raw: int
    K_used: int
    l5_collapse: str


def safe_stem(text: str) -> str:
    keep = []
    for ch in str(text):
        if ch.isalnum() or ch in ("-", "_", "."):
            keep.append(ch)
        else:
            keep.append("_")
    return "".join(keep).strip("_")[:200]


def read_registry(path: Path = REGISTRY) -> dict[str, dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    return {row["scale_id"]: row for row in rows}


def infer_scale_id(cache_path: Path, registry: dict[str, dict[str, str]]) -> str:
    cache_name = cache_path.name
    for scale_id, row in registry.items():
        reg_path = Path(row.get("cache_path", ""))
        if reg_path.name == cache_name:
            return scale_id
    raise ValueError(f"cannot infer scale_id for cache {cache_path}")


def read_stage1_summary(path: Path, source: str) -> dict[tuple[str, float], dict[str, str]]:
    if not path.exists():
        raise FileNotFoundError(f"missing Stage 1 summary for {source}: {path}")
    df = pd.read_csv(path)
    required = {"scale_id", "epsilon", "best_subset", "best_omega", "best_rho", "best_k_star"}
    missing = required.difference(df.columns)
    if missing:
        raise ValueError(f"{path} missing columns: {sorted(missing)}")
    out: dict[tuple[str, float], dict[str, str]] = {}
    for row in df.to_dict(orient="records"):
        out[(str(row["scale_id"]), round(float(row["epsilon"]), 8))] = row
    return out


def load_stage1_summaries(args: argparse.Namespace) -> dict[str, dict[tuple[str, float], dict[str, str]]]:
    return {
        "static_l1_l4": read_stage1_summary(args.stage1_static_summary, "static_l1_l4"),
        "stable_l5": read_stage1_summary(args.stage1_l5_summary, "stable_l5"),
    }


def stage1_selection_checkpoint_path(
    args: argparse.Namespace,
    cache_path: Path,
    split_mode: str,
    split_spec: str,
    cfg: Stage1Config,
) -> Path:
    # Checkpoint by the actual computational graph and bandwidth, not by the
    # interpretive Stage 1 label. For large systems, many epsilon/factor labels
    # collapse to the same K_used and subset, so this avoids repeated eigensolves.
    name = safe_stem(
        f"{cache_path.stem}__{split_mode}__{split_spec}__"
        f"stage1graph__K{cfg.K_used}__collapse{cfg.l5_collapse}__{cfg.subset}.npz"
    )
    return args.checkpoint_dir / name


def normalize_seed_key(seed: object) -> str:
    return s2.normalize_seed_key(seed)


def existing_completed(out_path: Path) -> set[tuple[str, str, str, str, str, int, str, str, str]]:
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
            str(row.split_mode),
            str(row.split_spec),
            str(row.method),
            normalize_seed_key(row.seed),
            int(row.k),
            str(row.stage1_source),
            f"{float(row.stage1_epsilon):.8g}",
            f"{float(row.stage1_k_factor):.8g}",
        ))
    return done


def append_rows(out_path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows)
    for col in RESULT_COLUMNS:
        if col not in df.columns:
            df[col] = ""
    df = df[RESULT_COLUMNS]
    header = not out_path.exists() or out_path.stat().st_size == 0
    df.to_csv(out_path, mode="a", header=header, index=False)


def aggregate_stage1_laplacian(cache: dict, subset: str, l5_collapse: str) -> tuple[sp.csr_matrix, int]:
    static_laps = s1.layer_laplacians(cache)
    laps: list[sp.csr_matrix] = []
    for token in subset.split("+"):
        token = token.strip()
        if not token:
            continue
        if token == "L5":
            W_l5, _ = l5_stage1.collapse_layer5(cache, l5_collapse)
            laps.append(s1.sparse_normalized_laplacian(W_l5))
        else:
            if token not in static_laps:
                raise ValueError(f"unknown Stage 1 layer {token!r} in subset {subset!r}")
            laps.append(static_laps[token])
    if not laps:
        raise ValueError(f"empty Stage 1 subset: {subset!r}")
    L = laps[0].astype(np.float64).copy()
    for extra in laps[1:]:
        L = L + extra.astype(np.float64)
    L = (L * (1.0 / len(laps))).tocsr()
    return ((L + L.T) * 0.5).tocsr(), len(laps)


def make_stage1_configs(
    scale_id: str,
    summaries: dict[str, dict[tuple[str, float], dict[str, str]]],
    args: argparse.Namespace,
    *,
    N: int,
    k_max: int,
) -> list[Stage1Config]:
    configs: list[Stage1Config] = []
    for source in args.stage1_source:
        summary = summaries[source]
        for eps in args.stage1_epsilon:
            key = (scale_id, round(float(eps), 8))
            if key not in summary:
                raise KeyError(f"Stage 1 summary missing {source} {scale_id} epsilon={eps}")
            row = summary[key]
            k_star = float(row["best_k_star"])
            for factor in args.stage1_k_factor:
                K_raw = max(1, int(math.ceil(k_star * float(factor))))
                K_used = min(N - 1, max(K_raw, k_max, args.min_bandwidth))
                configs.append(Stage1Config(
                    source=source,
                    epsilon=float(eps),
                    k_factor=float(factor),
                    subset=str(row["best_subset"]),
                    omega=float(row["best_omega"]),
                    rho=float(row["best_rho"]),
                    k_star=k_star,
                    K_raw=K_raw,
                    K_used=K_used,
                    l5_collapse=args.layer5_collapse,
                ))
    # Deduplicate identical computational configs, while preserving distinct
    # source/epsilon/factor labels for output interpretation.
    seen: set[tuple] = set()
    unique: list[Stage1Config] = []
    for cfg in configs:
        sig = (cfg.source, cfg.epsilon, cfg.k_factor, cfg.subset, cfg.K_used, cfg.l5_collapse)
        if sig in seen:
            continue
        seen.add(sig)
        unique.append(cfg)
    return unique


def load_or_compute_stage1_selection(
    cache: dict,
    cache_path: Path,
    split_mode: str,
    split_spec: str,
    cfg: Stage1Config,
    k_max: int,
    args: argparse.Namespace,
) -> tuple[np.ndarray, Path, float, bool, int]:
    ckpt = stage1_selection_checkpoint_path(args, cache_path, split_mode, split_spec, cfg)
    if ckpt.exists() and not args.force:
        data = np.load(ckpt, allow_pickle=True)
        S_full = np.asarray(data["S_full"], dtype=int)
        if len(S_full) >= k_max:
            print(f"  resume stage1 selection: {ckpt.name} ({len(S_full)} sensors)", flush=True)
            return S_full, ckpt, 0.0, True, int(data.get("stage1_layer_count", 0))

    t0 = time.time()
    L, layer_count = aggregate_stage1_laplacian(cache, cfg.subset, cfg.l5_collapse)
    print(
        f"  selecting stage1_guided source={cfg.source} eps={cfg.epsilon:g} "
        f"factor={cfg.k_factor:g} subset={cfg.subset} K_raw={cfg.K_raw} "
        f"K_used={cfg.K_used} k_max={k_max}",
        flush=True,
    )
    S_full = np.asarray(
        select_via_laplacian(
            L,
            K=cfg.K_used,
            k=k_max,
            criterion="qr_pivot",
            progress=not args.no_tqdm,
            desc=f"{cache_path.stem}:stage1:{cfg.source}:eps{cfg.epsilon:g}:x{cfg.k_factor:g}",
        ),
        dtype=int,
    )
    elapsed = time.time() - t0
    if len(S_full) < k_max:
        raise ValueError(f"stage1 selector returned {len(S_full)} sensors, expected at least {k_max}")

    args.checkpoint_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        ckpt,
        S_full=S_full,
        method="stage1_guided_gsp_qr",
        cache=cache_path.name,
        split_mode=split_mode,
        split_spec=split_spec,
        stage1_source=cfg.source,
        stage1_epsilon=cfg.epsilon,
        stage1_k_factor=cfg.k_factor,
        stage1_subset=cfg.subset,
        stage1_omega=cfg.omega,
        stage1_rho=cfg.rho,
        stage1_k_star=cfg.k_star,
        stage1_K_raw=cfg.K_raw,
        stage1_K_used=cfg.K_used,
        stage1_layer_count=layer_count,
        stage1_l5_collapse=cfg.l5_collapse,
        elapsed_select_s=elapsed,
    )
    print(f"  saved stage1 selection checkpoint: {ckpt.name} ({elapsed:.1f}s)", flush=True)
    return S_full, ckpt, elapsed, False, layer_count


def split_for_named_experiment(scale_id: str, args: argparse.Namespace) -> list[str]:
    if scale_id.startswith("pems_"):
        return ["--split-mode", "week", "--train-weeks", "1,2,3", "--test-weeks", "4"]
    if scale_id.startswith("webtris_"):
        return ["--split-mode", "week", "--train-weeks", "1,2,3,4,5,6,7,8", "--test-weeks", "11,12"]
    if scale_id == "epa_us_2024_N807":
        return ["--split-mode", "season", "--train-seasons", "winter,spring,fall", "--test-seasons", "summer"]
    if scale_id == "epa_us_multiyear_N689":
        return ["--split-mode", "year", "--train-years", "2018-2022", "--test-years", "2023-2024"]
    return ["--split-mode", "chronological", "--train-frac", "0.70"]


def args_with_baseline_split(args: argparse.Namespace, scale_id: str) -> argparse.Namespace:
    if not args.auto_split_by_scale:
        return args
    run_args = copy.copy(args)
    if scale_id.startswith("pems_"):
        run_args.split_mode = "week"
        run_args.train_weeks = "1,2,3"
        run_args.test_weeks = "4"
    elif scale_id.startswith("webtris_"):
        run_args.split_mode = "week"
        run_args.train_weeks = "1,2,3,4,5,6,7,8"
        run_args.test_weeks = "11,12"
    elif scale_id in {"epa_ca_2024_N103", "epa_us_2024_N807"}:
        run_args.split_mode = "season"
        run_args.train_seasons = "winter,spring,fall"
        run_args.test_seasons = "summer"
    elif scale_id == "epa_us_multiyear_N689":
        run_args.split_mode = "year"
        run_args.train_years = "2018-2022"
        run_args.test_years = "2023-2024"
    else:
        run_args.split_mode = "chronological"
        run_args.train_frac = 0.70
        run_args.val_frac = 0.0
    return run_args


def cache_for_scale(scale_id: str, registry: dict[str, dict[str, str]]) -> Path:
    if scale_id not in registry:
        raise KeyError(f"unknown scale_id {scale_id!r}")
    rel = registry[scale_id].get("cache_path", "")
    if not rel:
        raise ValueError(f"registry has no cache_path for {scale_id}")
    return REPO_ROOT / rel


def run_one(cache_path: Path, args: argparse.Namespace, out_path: Path, completed: set) -> list[dict]:
    registry = read_registry(args.registry)
    scale_id = args.scale_id_override or infer_scale_id(cache_path, registry)
    run_args = args_with_baseline_split(args, scale_id)
    cache = s2.load_cache(cache_path)
    signal_key = "X_raw" if "X_raw" in cache else "X"
    X_raw = np.asarray(cache[signal_key], dtype=np.float64)
    raw_dates = cache.get("dates", pd.RangeIndex(X_raw.shape[0]))
    dates = pd.DatetimeIndex(raw_dates) if not isinstance(raw_dates, pd.RangeIndex) else raw_dates
    meta = cache.get("meta", {})
    T, N = X_raw.shape

    train_idx, test_idx, split_mode, split_spec = s2.choose_split(cache, X_raw, pd.DatetimeIndex(raw_dates), run_args)
    if len(train_idx) < 10 or len(test_idx) < 10:
        raise ValueError(f"split too small: train={len(train_idx)}, test={len(test_idx)}; {split_mode} {split_spec}")

    X_train, mu = s2.centered(X_raw[train_idx])
    X_test, _ = s2.centered(X_raw[test_idx], mean=mu)
    Sigma_train = s2.train_covariance(X_train, ridge=0.0)

    k_grid = sorted(set(max(1, min(N - 1, int(round(N * f)))) for f in args.k_frac))
    k_max = max(k_grid)
    summaries = load_stage1_summaries(args)
    stage1_configs = make_stage1_configs(scale_id, summaries, run_args, N=N, k_max=k_max)

    train_start = str(dates[train_idx[0]]) if not isinstance(dates, pd.RangeIndex) else str(train_idx[0])
    train_end = str(dates[train_idx[-1]]) if not isinstance(dates, pd.RangeIndex) else str(train_idx[-1])
    test_start = str(dates[test_idx[0]]) if not isinstance(dates, pd.RangeIndex) else str(test_idx[0])
    test_end = str(dates[test_idx[-1]]) if not isinstance(dates, pd.RangeIndex) else str(test_idx[-1])

    print(
        f"\n=== {scale_id} | {cache_path.name} ===\n"
        f"  shape: T={T}, N={N}; split={split_mode} {split_spec}; "
        f"train={len(train_idx)}, test={len(test_idx)}; k_grid={k_grid}; "
        f"stage1_configs={len(stage1_configs)}",
        flush=True,
    )

    all_rows: list[dict] = []
    iterator = s2.progress(stage1_configs, enabled=not run_args.no_tqdm, desc=f"{scale_id}:stage1 configs", unit="cfg")
    for cfg in iterator:
        missing = [
            k for k in k_grid
            if (
                cache_path.name, split_mode, split_spec, "stage1_guided_gsp_qr", "", int(k),
                cfg.source, f"{cfg.epsilon:.8g}", f"{cfg.k_factor:.8g}",
            ) not in completed
        ]
        if not missing and not args.force:
            print(f"  skip completed stage1 source={cfg.source} eps={cfg.epsilon:g} factor={cfg.k_factor:g}", flush=True)
            continue
        if run_args.dry_run:
            print(
                f"  DRY RUN would run source={cfg.source} eps={cfg.epsilon:g} "
                f"factor={cfg.k_factor:g} subset={cfg.subset} K={cfg.K_used} missing_k={missing}",
                flush=True,
            )
            continue

        S_full, ckpt, elapsed_select, _, layer_count = load_or_compute_stage1_selection(
            cache, cache_path, split_mode, split_spec, cfg, k_max, run_args
        )
        row_buffer: list[dict] = []
        k_iter = s2.progress(missing, enabled=not run_args.no_tqdm, desc=f"{scale_id}:stage1:eval", unit="k")
        for k in k_iter:
            t_eval = time.time()
            S = S_full[:k]
            r2_unsel, r2_all = s2.evaluate_fixed_selection(X_test, S, Sigma_train, ridge=run_args.ridge)
            elapsed_eval = time.time() - t_eval
            row = {
                "cache": cache_path.name,
                "system": meta.get("system", registry.get(scale_id, {}).get("system", "?")),
                "scale_id": scale_id,
                "scope": meta.get("scope", meta.get("signal", registry.get(scale_id, {}).get("spatial_scope", "-"))),
                "N": N,
                "T_total": T,
                "signal_key": signal_key,
                "split_mode": split_mode,
                "split_spec": split_spec,
                "T_train": len(train_idx),
                "T_test": len(test_idx),
                "train_start": train_start,
                "train_end": train_end,
                "test_start": test_start,
                "test_end": test_end,
                "method": "stage1_guided_gsp_qr",
                "seed": "",
                "k": int(k),
                "k_frac": k / N,
                "stage1_source": cfg.source,
                "stage1_epsilon": cfg.epsilon,
                "stage1_k_factor": cfg.k_factor,
                "stage1_subset": cfg.subset,
                "stage1_omega": cfg.omega,
                "stage1_rho": cfg.rho,
                "stage1_k_star": cfg.k_star,
                "stage1_K_raw": cfg.K_raw,
                "stage1_K_used": cfg.K_used,
                "stage1_layer_count": layer_count,
                "stage1_l5_collapse": cfg.l5_collapse,
                "r2_unsel_test": r2_unsel,
                "r2_all_test": r2_all,
                "selection_path": str(ckpt.relative_to(REPO_ROOT)) if ckpt.is_relative_to(REPO_ROOT) else str(ckpt),
                "elapsed_select_s": elapsed_select,
                "elapsed_eval_s": elapsed_eval,
            }
            append_rows(out_path, [row])
            completed.add((
                cache_path.name, split_mode, split_spec, "stage1_guided_gsp_qr", "", int(k),
                cfg.source, f"{cfg.epsilon:.8g}", f"{cfg.k_factor:.8g}",
            ))
            row_buffer.append(row)
            print(
                f"    saved stage1 source={cfg.source} eps={cfg.epsilon:g} "
                f"factor={cfg.k_factor:g} k={k} r2_unsel={r2_unsel:.4f} "
                f"r2_all={r2_all:.4f} eval={elapsed_eval:.1f}s",
                flush=True,
            )
        all_rows.extend(row_buffer)
    return all_rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", action="append", help="cache pkl path or name; if omitted, --scale-id diagnostics are used")
    parser.add_argument("--scale-id", action="append", help="registry scale_id; defaults to five diagnostic systems")
    parser.add_argument("--scale-id-override", default=None, help="manual scale_id for a custom --cache")
    parser.add_argument("--stage1-source", nargs="+", choices=["stable_l5", "static_l1_l4"], default=["stable_l5"])
    parser.add_argument("--stage1-epsilon", nargs="+", type=float, default=list(DEFAULT_EPSILONS))
    parser.add_argument("--stage1-k-factor", nargs="+", type=float, default=list(DEFAULT_K_FACTORS))
    parser.add_argument("--layer5-collapse", choices=["stable", "mean", "persistence"], default="stable")
    parser.add_argument("--k-frac", nargs="+", type=float, default=list(DEFAULT_K_FRAC))
    parser.add_argument("--min-bandwidth", type=int, default=32)
    parser.add_argument("--train-frac", type=float, default=0.60)
    parser.add_argument("--val-frac", type=float, default=0.0)
    parser.add_argument("--split-mode", choices=["chronological", "week", "peak", "season", "year"], default="chronological")
    parser.add_argument("--train-dates", default=None)
    parser.add_argument("--test-dates", default=None)
    parser.add_argument("--train-load-quantile", default=None)
    parser.add_argument("--test-load-quantile", default=None)
    parser.add_argument("--allow-signal-sum-load-proxy", action="store_true")
    parser.add_argument("--train-weeks", default="1,2,3")
    parser.add_argument("--test-weeks", default="4")
    parser.add_argument("--train-hours", default=s2.DEFAULT_OFFPEAK_HOURS)
    parser.add_argument("--test-hours", default=s2.DEFAULT_PEAK_HOURS)
    parser.add_argument("--train-seasons", default="winter,spring,fall")
    parser.add_argument("--test-seasons", default="summer")
    parser.add_argument("--train-years", default="2018-2022")
    parser.add_argument("--test-years", default="2023-2024")
    parser.add_argument("--ridge", type=float, default=1e-6)
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--out", default="stage2_stage1_guided_diagnostics.csv")
    parser.add_argument("--checkpoint-dir", type=Path, default=None)
    parser.add_argument("--registry", type=Path, default=REGISTRY)
    parser.add_argument("--stage1-static-summary", type=Path, default=STAGE1_STATIC_SUMMARY)
    parser.add_argument("--stage1-l5-summary", type=Path, default=STAGE1_L5_SUMMARY)
    parser.add_argument("--no-auto-split-by-scale", dest="auto_split_by_scale", action="store_false", help="use the explicit split arguments instead of the frozen per-scale Stage 2 split")
    parser.set_defaults(auto_split_by_scale=True)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-tqdm", action="store_true")
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.checkpoint_dir is None:
        args.checkpoint_dir = args.out_dir / "selection_checkpoints"
    args.checkpoint_dir.mkdir(parents=True, exist_ok=True)
    out_path = args.out_dir / args.out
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
    print(f"selection checkpoints: {args.checkpoint_dir}", flush=True)
    print(f"already completed rows: {len(completed)}", flush=True)
    print(f"stage1_source: {args.stage1_source}", flush=True)
    print(f"stage1_epsilon: {args.stage1_epsilon}", flush=True)
    print(f"stage1_k_factor: {args.stage1_k_factor}", flush=True)
    print(f"caches: {len(cache_paths)}", flush=True)

    all_rows: list[dict] = []
    for cache_path in cache_paths:
        all_rows.extend(run_one(cache_path, args, out_path, completed))
    print(f"done; new rows this run: {len(all_rows)}; output={out_path}", flush=True)


if __name__ == "__main__":
    main()
