from __future__ import annotations

import argparse
import pickle
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import numpy as np
import pandas as pd

from sensingcompress.selection.greedy import mi_greedy
from sensingcompress.selection.gsp_optimal import select_via_laplacian
from sensingcompress.selection.reconstruction import blue_reconstruct, reconstruction_r2, random_baseline
from sensingcompress.graphs import correlation_pearson
from sensingcompress.theory import graph_laplacian

try:
    from tqdm.auto import tqdm
except Exception:  # pragma: no cover - tqdm is optional on servers
    tqdm = None

CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"
FULLSCALE_CACHE_DIR = REPO_ROOT / "data" / "path_b_cache_fullscale"
OUT_DIR = REPO_ROOT / "figures" / "revision" / "stage2_fullscale_split"
OUT_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_K_FRAC = [0.05, 0.10, 0.20, 0.30, 0.50, 0.70]
DEFAULT_PEAK_HOURS = "6-9,16-19"
DEFAULT_OFFPEAK_HOURS = "0-5,10-15,20-23"
SEASON_MONTHS = {
    "winter": {12, 1, 2},
    "spring": {3, 4, 5},
    "summer": {6, 7, 8},
    "fall": {9, 10, 11},
    "autumn": {9, 10, 11},
}
RESULT_COLUMNS = [
    "cache", "system", "scope", "N", "T_total", "signal_key",
    "split_mode", "split_spec", "T_train", "T_test",
    "train_start", "train_end", "test_start", "test_end",
    "method", "seed", "k", "k_frac",
    "r2_unsel_test", "r2_all_test",
    "selection_path", "elapsed_select_s", "elapsed_eval_s",
]
KEY_COLUMNS = ["cache", "split_mode", "split_spec", "method", "seed", "k"]


def progress(iterable, *, enabled: bool, **kwargs):
    if enabled and tqdm is not None:
        return tqdm(iterable, **kwargs)
    return iterable


def enable_pandas_pickle_compat() -> None:
    """Allow pandas-3 StringDtype pickles to load under pandas 2.x.

    Some fullscale PeMS caches were serialized with pandas string dtype state
    that passes an extra ``na_value`` argument when reconstructed. Older pandas
    versions do not accept that argument, even though these experiments only
    need the numeric arrays and sparse graph layers from the cache.
    """
    try:
        from pandas.core.arrays.string_ import StringArray, StringDtype
    except Exception:
        return
    original_init = StringDtype.__init__

    if not getattr(original_init, "_scomp_pickle_compat", False):
        def compat_init(self, storage=None, na_value=None):  # noqa: ANN001
            try:
                if na_value is None:
                    original_init(self, storage=storage)
                else:
                    original_init(self, storage=storage, na_value=na_value)
            except (TypeError, ValueError):
                original_init(self, storage=storage)

        compat_init._scomp_pickle_compat = True  # type: ignore[attr-defined]
        StringDtype.__init__ = compat_init

    original_array_init = StringArray.__init__
    original_setstate = getattr(StringArray, "__setstate__", None)
    if getattr(original_setstate, "_scomp_pickle_compat", False):
        return

    def compat_setstate(self, state):  # noqa: ANN001
        if isinstance(state, tuple) and len(state) >= 2:
            original_array_init(self, state[1], copy=False)
            if len(state) >= 3 and isinstance(state[2], dict):
                self.__dict__.update(state[2])
            return
        if isinstance(state, dict):
            self.__dict__.update(state)
            return
        if original_setstate is not None:
            return original_setstate(self, state)
        raise NotImplementedError(state)

    compat_setstate._scomp_pickle_compat = True  # type: ignore[attr-defined]
    StringArray.__setstate__ = compat_setstate


def load_cache(path: Path) -> dict:
    enable_pandas_pickle_compat()
    with open(path, "rb") as f:
        return pickle.load(f)


def centered(X: np.ndarray, mean: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    if mean is None:
        mean = X.mean(axis=0, keepdims=True)
    return X - mean, mean


def parse_ranges(spec: str, *, dtype=int) -> list:
    values = []
    for part in str(spec).split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            lo_s, hi_s = part.split("-", 1)
            lo = dtype(lo_s)
            hi = dtype(hi_s)
            if dtype is int:
                values.extend(range(int(lo), int(hi) + 1))
            else:
                values.extend([lo, hi])
        else:
            values.append(dtype(part))
    return values


def parse_int_list(spec: str) -> list[int]:
    out: list[int] = []
    for part in str(spec).split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            lo_s, hi_s = part.split("-", 1)
            out.extend(range(int(lo_s), int(hi_s) + 1))
        else:
            out.append(int(part))
    return sorted(set(out))


def parse_pair(spec: str) -> tuple[float, float]:
    lo_s, hi_s = spec.split(":", 1)
    return float(lo_s), float(hi_s)


def date_mask(dates: pd.DatetimeIndex, spec: str) -> np.ndarray:
    start_s, end_s = spec.split(":", 1)
    start = pd.Timestamp(start_s)
    end = pd.Timestamp(end_s)
    if len(end_s) == 10:
        end = end + pd.Timedelta(days=1) - pd.Timedelta(nanoseconds=1)
    return np.asarray((dates >= start) & (dates <= end), dtype=bool)


def fraction_split(T: int, train_frac: float, val_frac: float = 0.0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    n_train = int(round(T * train_frac))
    n_val = int(round(T * val_frac))
    idx = np.arange(T)
    train = idx[:n_train]
    val = idx[n_train:n_train + n_val]
    test = idx[n_train + n_val:]
    return train, val, test


def split_by_quantile(index: np.ndarray, q_train: tuple[float, float], q_test: tuple[float, float]) -> tuple[np.ndarray, np.ndarray]:
    lo_tr, hi_tr = np.quantile(index, q_train)
    lo_te, hi_te = np.quantile(index, q_test)
    train = np.where((index >= lo_tr) & (index <= hi_tr))[0]
    test = np.where((index >= lo_te) & (index <= hi_te))[0]
    return train, test


def week_indices(dates: pd.DatetimeIndex) -> np.ndarray:
    periods = dates.to_period("W")
    unique = pd.Index(periods.unique()).sort_values()
    mapping = {p: i + 1 for i, p in enumerate(unique)}
    return np.asarray([mapping[p] for p in periods], dtype=int)


def hour_mask(dates: pd.DatetimeIndex, spec: str) -> np.ndarray:
    hours = set(parse_ranges(spec, dtype=int))
    return np.asarray([h in hours for h in dates.hour], dtype=bool)


def season_mask(dates: pd.DatetimeIndex, spec: str) -> np.ndarray:
    wanted: set[int] = set()
    for name in str(spec).split(","):
        key = name.strip().lower()
        if not key:
            continue
        if key not in SEASON_MONTHS:
            raise ValueError(f"unknown season {name!r}; use winter,spring,summer,fall")
        wanted.update(SEASON_MONTHS[key])
    return np.asarray([m in wanted for m in dates.month], dtype=bool)


def year_mask(dates: pd.DatetimeIndex, spec: str) -> np.ndarray:
    years = set(parse_ranges(spec, dtype=int))
    return np.asarray([y in years for y in dates.year], dtype=bool)


def load_index_for_split(cache: dict, X_raw: np.ndarray, args: argparse.Namespace) -> tuple[np.ndarray, str]:
    if "total_load_mw" in cache:
        arr = np.asarray(cache["total_load_mw"], dtype=np.float64)
        return arr, "total_load_mw"
    if args.allow_signal_sum_load_proxy:
        return X_raw.sum(axis=1), "signal_sum_proxy"
    raise ValueError(
        "load-quantile split requires cache['total_load_mw']; "
        "rebuild TAMU caches or pass --allow-signal-sum-load-proxy for diagnostics only"
    )


def choose_split(cache: dict, X_raw: np.ndarray, dates: pd.DatetimeIndex, args: argparse.Namespace) -> tuple[np.ndarray, np.ndarray, str, str]:
    T = X_raw.shape[0]
    if args.train_dates and args.test_dates:
        train = np.where(date_mask(dates, args.train_dates))[0]
        test = np.where(date_mask(dates, args.test_dates))[0]
        return train, test, "date", f"train={args.train_dates};test={args.test_dates}"

    if args.train_load_quantile and args.test_load_quantile:
        idx, source = load_index_for_split(cache, X_raw, args)
        train, test = split_by_quantile(idx, parse_pair(args.train_load_quantile), parse_pair(args.test_load_quantile))
        return train, test, "load_quantile", f"source={source};train={args.train_load_quantile};test={args.test_load_quantile}"

    if args.split_mode == "week":
        wi = week_indices(dates)
        train_weeks = set(parse_ranges(args.train_weeks, dtype=int))
        test_weeks = set(parse_ranges(args.test_weeks, dtype=int))
        train = np.where(np.isin(wi, list(train_weeks)))[0]
        test = np.where(np.isin(wi, list(test_weeks)))[0]
        return train, test, "week", f"train_weeks={args.train_weeks};test_weeks={args.test_weeks}"

    if args.split_mode == "peak":
        train = np.where(hour_mask(dates, args.train_hours))[0]
        test = np.where(hour_mask(dates, args.test_hours))[0]
        return train, test, "peak", f"train_hours={args.train_hours};test_hours={args.test_hours}"

    if args.split_mode == "season":
        train = np.where(season_mask(dates, args.train_seasons))[0]
        test = np.where(season_mask(dates, args.test_seasons))[0]
        return train, test, "season", f"train_seasons={args.train_seasons};test_seasons={args.test_seasons}"

    if args.split_mode == "year":
        train = np.where(year_mask(dates, args.train_years))[0]
        test = np.where(year_mask(dates, args.test_years))[0]
        return train, test, "year", f"train_years={args.train_years};test_years={args.test_years}"

    train, _, test = fraction_split(T, args.train_frac, args.val_frac)
    return train, test, "chronological", f"train_frac={args.train_frac};val_frac={args.val_frac}"


def train_covariance(X_train: np.ndarray, ridge: float) -> np.ndarray:
    sigma = (X_train.T @ X_train) / max(X_train.shape[0] - 1, 1)
    if ridge > 0:
        sigma = sigma + ridge * np.eye(sigma.shape[0])
    return sigma


def evaluate_fixed_selection(X_test: np.ndarray, S: np.ndarray, Sigma_train: np.ndarray, ridge: float) -> tuple[float, float]:
    X_hat = blue_reconstruct(X_test, S, Sigma=Sigma_train, ridge=ridge)
    notS = np.setdiff1d(np.arange(X_test.shape[1]), S)
    return reconstruction_r2(X_test, X_hat, indices=notS), reconstruction_r2(X_test, X_hat)


def resolve_cache(cache_arg: str) -> Path:
    path = Path(cache_arg)
    if path.exists():
        return path
    for base in (FULLSCALE_CACHE_DIR, CACHE_DIR):
        candidate = base / cache_arg
        if candidate.exists():
            return candidate
    raise FileNotFoundError(f"cache not found: {cache_arg}")


def safe_stem(text: str) -> str:
    keep = []
    for ch in text:
        if ch.isalnum() or ch in ("-", "_", "."):
            keep.append(ch)
        else:
            keep.append("_")
    return "".join(keep).strip("_")[:180]


def selection_checkpoint_path(args: argparse.Namespace, cache_path: Path, split_mode: str, split_spec: str, method: str, seed: int | str | None) -> Path:
    seed_s = "none" if seed in (None, "") else str(seed)
    name = safe_stem(f"{cache_path.stem}__{split_mode}__{split_spec}__{method}__seed{seed_s}.npz")
    return args.checkpoint_dir / name


def normalize_seed_key(seed: object) -> str:
    if seed is None:
        return ""
    if isinstance(seed, float) and np.isnan(seed):
        return ""
    seed_s = str(seed).strip()
    if seed_s.lower() in {"", "nan", "none"}:
        return ""
    if seed_s.endswith(".0"):
        head = seed_s[:-2]
        if head.lstrip("-").isdigit():
            return head
    return seed_s


def existing_completed(out_path: Path) -> set[tuple[str, str, str, str, str, int]]:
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


def method_jobs(methods: list[str], random_seeds: list[int]) -> list[tuple[str, int | str | None]]:
    jobs: list[tuple[str, int | str | None]] = []
    for method in methods:
        if method == "random":
            jobs.extend(("random", seed) for seed in random_seeds)
        else:
            jobs.append((method, ""))
    return jobs


def select_sensors(
    cache: dict,
    X_train: np.ndarray,
    Sigma_train: np.ndarray,
    k_max: int,
    method: str,
    *,
    seed: int | str | None,
    args: argparse.Namespace,
    desc: str,
) -> np.ndarray:
    if method == "mi_greedy":
        return np.asarray(mi_greedy(X_train, k_max, progress=not args.no_tqdm, desc=desc), dtype=int)
    if method == "gsp_qr":
        W = correlation_pearson(X_train, k=args.gsp_graph_k)
        L = graph_laplacian(W, normalized=True)
        K = max(k_max, 32)
        return np.asarray(
            select_via_laplacian(L, K=K, k=k_max, criterion="qr_pivot", progress=not args.no_tqdm, desc=desc),
            dtype=int,
        )
    if method == "random":
        return np.asarray(random_baseline(X_train, k_max, seed=int(seed)), dtype=int)
    raise ValueError(f"unknown method: {method}")


def load_or_compute_selection(
    cache: dict,
    cache_path: Path,
    X_train: np.ndarray,
    Sigma_train: np.ndarray,
    k_max: int,
    method: str,
    seed: int | str | None,
    split_mode: str,
    split_spec: str,
    args: argparse.Namespace,
) -> tuple[np.ndarray, Path, float, bool]:
    ckpt = selection_checkpoint_path(args, cache_path, split_mode, split_spec, method, seed)
    if ckpt.exists() and not args.force:
        data = np.load(ckpt, allow_pickle=True)
        S_full = np.asarray(data["S_full"], dtype=int)
        if len(S_full) >= k_max:
            print(f"  resume selection: {ckpt.name} ({len(S_full)} sensors)", flush=True)
            return S_full, ckpt, 0.0, True
    t0 = time.time()
    desc = f"{cache_path.stem}:{method}" + (f":seed{seed}" if method == "random" else "")
    print(f"  selecting {method} seed={seed if seed not in ('', None) else '-'} k_max={k_max}", flush=True)
    S_full = select_sensors(cache, X_train, Sigma_train, k_max, method, seed=seed, args=args, desc=desc)
    elapsed = time.time() - t0
    args.checkpoint_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        ckpt,
        S_full=S_full,
        method=method,
        seed="" if seed is None else str(seed),
        cache=cache_path.name,
        split_mode=split_mode,
        split_spec=split_spec,
        k_max=k_max,
        elapsed_select_s=elapsed,
    )
    print(f"  saved selection checkpoint: {ckpt.name} ({elapsed:.1f}s)", flush=True)
    return S_full, ckpt, elapsed, False


def run_one(cache_path: Path, args: argparse.Namespace, out_path: Path, completed: set) -> list[dict]:
    cache = load_cache(cache_path)
    signal_key = "X_raw" if "X_raw" in cache else "X"
    X_raw = np.asarray(cache[signal_key], dtype=np.float64)
    raw_dates = cache.get("dates", pd.RangeIndex(X_raw.shape[0]))
    dates = pd.DatetimeIndex(raw_dates) if not isinstance(raw_dates, pd.RangeIndex) else raw_dates
    meta = cache.get("meta", {})
    T, N = X_raw.shape

    train_idx, test_idx, split_mode, split_spec = choose_split(cache, X_raw, pd.DatetimeIndex(raw_dates), args)
    if len(train_idx) < 10 or len(test_idx) < 10:
        raise ValueError(f"split too small: train={len(train_idx)}, test={len(test_idx)}; {split_mode} {split_spec}")

    X_train, mu = centered(X_raw[train_idx])
    X_test, _ = centered(X_raw[test_idx], mean=mu)
    Sigma_train = train_covariance(X_train, ridge=0.0)

    k_grid = sorted(set(max(1, min(N - 1, int(round(N * f)))) for f in args.k_frac))
    k_max = max(k_grid)
    train_start = str(dates[train_idx[0]]) if not isinstance(dates, pd.RangeIndex) else str(train_idx[0])
    train_end = str(dates[train_idx[-1]]) if not isinstance(dates, pd.RangeIndex) else str(train_idx[-1])
    test_start = str(dates[test_idx[0]]) if not isinstance(dates, pd.RangeIndex) else str(test_idx[0])
    test_end = str(dates[test_idx[-1]]) if not isinstance(dates, pd.RangeIndex) else str(test_idx[-1])

    print(
        f"\n=== {cache_path.name} ===\n"
        f"  shape: T={T}, N={N}; split={split_mode} {split_spec}; "
        f"train={len(train_idx)}, test={len(test_idx)}; k_grid={k_grid}",
        flush=True,
    )

    all_rows: list[dict] = []
    jobs = method_jobs(args.methods, parse_int_list(args.random_seeds))
    iterator = progress(jobs, enabled=not args.no_tqdm, desc=f"{cache_path.stem} methods", unit="method")
    for method, seed in iterator:
        seed_s = normalize_seed_key(seed)
        missing = [
            k for k in k_grid
            if (cache_path.name, split_mode, split_spec, method, seed_s, int(k)) not in completed
        ]
        if not missing and not args.force:
            print(f"  skip completed method={method} seed={seed_s or '-'}", flush=True)
            continue
        if args.dry_run:
            print(f"  DRY RUN would run method={method} seed={seed_s or '-'} missing_k={missing}", flush=True)
            continue

        S_full, ckpt, elapsed_select, _ = load_or_compute_selection(
            cache, cache_path, X_train, Sigma_train, k_max, method, seed, split_mode, split_spec, args
        )
        if len(S_full) < k_max:
            raise ValueError(f"{method} returned only {len(S_full)} sensors, expected at least {k_max}")

        row_buffer: list[dict] = []
        k_iter = progress(missing, enabled=not args.no_tqdm, desc=f"{cache_path.stem}:{method}:eval", unit="k")
        for k in k_iter:
            t_eval = time.time()
            S = S_full[:k]
            r2_unsel, r2_all = evaluate_fixed_selection(X_test, S, Sigma_train, ridge=args.ridge)
            elapsed_eval = time.time() - t_eval
            row = {
                "cache": cache_path.name,
                "system": meta.get("system", "?"),
                "scope": meta.get("scope", meta.get("signal", "-")),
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
                "method": method,
                "seed": seed_s,
                "k": int(k),
                "k_frac": k / N,
                "r2_unsel_test": r2_unsel,
                "r2_all_test": r2_all,
                "selection_path": str(ckpt.relative_to(REPO_ROOT)) if ckpt.is_relative_to(REPO_ROOT) else str(ckpt),
                "elapsed_select_s": elapsed_select,
                "elapsed_eval_s": elapsed_eval,
            }
            append_rows(out_path, [row])
            completed.add((cache_path.name, split_mode, split_spec, method, seed_s, int(k)))
            row_buffer.append(row)
            print(
                f"    saved {method} seed={seed_s or '-'} k={k} "
                f"r2_unsel={r2_unsel:.4f} r2_all={r2_all:.4f} eval={elapsed_eval:.1f}s",
                flush=True,
            )
        all_rows.extend(row_buffer)
    return all_rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Train-only Stage 2 evaluation with per-method selection checkpoints and per-k result resume.")
    parser.add_argument("--cache", action="append", required=True, help="cache pkl path or name under data/path_b_cache_fullscale or data/path_b_cache; can pass multiple")
    parser.add_argument("--methods", nargs="+", default=["mi_greedy", "gsp_qr", "random"], choices=["mi_greedy", "gsp_qr", "random"])
    parser.add_argument("--k-frac", nargs="+", type=float, default=DEFAULT_K_FRAC)
    parser.add_argument("--train-frac", type=float, default=0.60)
    parser.add_argument("--val-frac", type=float, default=0.0)
    parser.add_argument("--split-mode", choices=["chronological", "week", "peak", "season", "year"], default="chronological")
    parser.add_argument("--train-dates", default=None, help="inclusive range YYYY-MM-DD:YYYY-MM-DD")
    parser.add_argument("--test-dates", default=None, help="inclusive range YYYY-MM-DD:YYYY-MM-DD")
    parser.add_argument("--train-load-quantile", default=None, help="e.g. 0.25:0.75; uses cache['total_load_mw']")
    parser.add_argument("--test-load-quantile", default=None, help="e.g. 0.75:1.0; uses cache['total_load_mw']")
    parser.add_argument("--allow-signal-sum-load-proxy", action="store_true", help="diagnostic fallback if total_load_mw is absent")
    parser.add_argument("--train-weeks", default="1,2")
    parser.add_argument("--test-weeks", default="3,4")
    parser.add_argument("--train-hours", default=DEFAULT_OFFPEAK_HOURS)
    parser.add_argument("--test-hours", default=DEFAULT_PEAK_HOURS)
    parser.add_argument("--train-seasons", default="winter,spring,fall")
    parser.add_argument("--test-seasons", default="summer")
    parser.add_argument("--train-years", default="2018-2022")
    parser.add_argument("--test-years", default="2023-2024")
    parser.add_argument("--ridge", type=float, default=1e-6)
    parser.add_argument("--random-seeds", default="0,1,2", help="comma/range list, e.g. 0-29")
    parser.add_argument("--gsp-graph-k", type=int, default=4, help="Pearson KNN graph degree used for train-only GSP-QR")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    parser.add_argument("--out", default="stage2_fullscale_split_summary.csv")
    parser.add_argument("--checkpoint-dir", type=Path, default=None)
    parser.add_argument("--force", action="store_true", help="recompute even if result rows/checkpoints already exist")
    parser.add_argument("--dry-run", action="store_true", help="print missing jobs without computing")
    parser.add_argument("--no-tqdm", action="store_true")
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.checkpoint_dir is None:
        args.checkpoint_dir = args.out_dir / "selection_checkpoints"
    args.checkpoint_dir.mkdir(parents=True, exist_ok=True)
    out_path = args.out_dir / args.out
    completed = set() if args.force else existing_completed(out_path)
    print(f"output: {out_path}", flush=True)
    print(f"selection checkpoints: {args.checkpoint_dir}", flush=True)
    print(f"already completed rows: {len(completed)}", flush=True)

    all_rows = []
    for c in args.cache:
        path = resolve_cache(c)
        all_rows.extend(run_one(path, args, out_path, completed))
    print(f"done; new rows this run: {len(all_rows)}; output={out_path}", flush=True)


if __name__ == "__main__":
    main()
