from __future__ import annotations

import argparse
import os
import pickle
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.sparse as sp
from joblib import Parallel, delayed
from sklearn.feature_selection import mutual_info_regression

from sensingcompress.data.loaders import (
    load_pems_5min_range,
    load_pems_metadata,
    pems_mainline_stations,
)
from sensingcompress.graphs import (
    correlation_pearson,
    freeway_topology,
    granger_causality,
    mutual_information,
    physical_distance_knn,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
PEMS_DIR = REPO_ROOT / "data" / "pems"
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

META_FILES = {
    "d04": "d04_text_meta_2026_04_08.txt",
    "d05": "d05_text_meta_2026_03_27.txt",
    "d06": "d06_text_meta_2024_10_30.txt",
    "d07": "d07_text_meta_2023_12_22.txt",
}


def save_checkpoint(path: Path, **items) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "wb") as f:
        pickle.dump(items, f, protocol=pickle.HIGHEST_PROTOCOL)
    tmp.replace(path)
    print(f"  checkpoint: {path.name} ({path.stat().st_size / 1024 / 1024:.1f} MB)",
          flush=True)


def load_checkpoint(path: Path) -> dict | None:
    if not path.exists():
        return None
    with open(path, "rb") as f:
        data = pickle.load(f)
    print(f"  resume checkpoint: {path.name}", flush=True)
    return data


def sparse_two_hop_candidates(W: sp.spmatrix) -> list[set[int]]:
    A = W.tocsr()
    A.setdiag(0.0)
    A.eliminate_zeros()
    B = (A @ A).tocsr()
    B.setdiag(0.0)
    B.eliminate_zeros()
    candidates: list[set[int]] = []
    for i in range(A.shape[0]):
        cand = set(map(int, A.indices[A.indptr[i]:A.indptr[i + 1]]))
        cand.update(map(int, B.indices[B.indptr[i]:B.indptr[i + 1]]))
        cand.discard(i)
        candidates.append(cand)
    return candidates


def pearson_topk_candidates(X: np.ndarray, k0: int) -> list[set[int]]:
    C = np.corrcoef(X.T)
    C = np.nan_to_num(C, nan=0.0, posinf=0.0, neginf=0.0)
    np.fill_diagonal(C, -np.inf)
    C = np.maximum(0.0, C)
    N = C.shape[0]
    k_eff = min(k0, max(0, N - 1))
    candidates: list[set[int]] = []
    for i in range(N):
        if k_eff == 0:
            candidates.append(set())
            continue
        idx = np.argpartition(C[i], -k_eff)[-k_eff:]
        idx = idx[np.argsort(C[i, idx])[::-1]]
        candidates.append(set(map(int, idx[C[i, idx] > 0])))
    return candidates


def checkpointed_screened_mutual_information(
    X: np.ndarray,
    ckpt_dir: Path,
    physical_graphs: list[sp.spmatrix],
    pearson_screen_k: int = 100,
    k_neighbors: int = 5,
    k: int | None = None,
    threshold: float | None = None,
    random_state: int | None = 0,
    n_jobs: int = -1,
    batch_size: int | None = None,
) -> sp.csr_matrix:
    """Physics-guided screened MI with row-level checkpoints and tqdm ETA.

    Candidate set per detector = 1/2-hop neighbors in road/spatial physical
    graphs union Pearson top-K candidates. MI itself remains sklearn's KSG
    estimator; only the candidate set is restricted for scalability.
    """
    screened_dir = ckpt_dir / f"layer3_screened_mi_K{pearson_screen_k}"
    rows_dir = screened_dir / "rows"
    rows_dir.mkdir(parents=True, exist_ok=True)
    candidates_path = screened_dir / "candidates.pkl"
    N = X.shape[1]

    if candidates_path.exists():
        with open(candidates_path, "rb") as f:
            candidates = pickle.load(f)
        print(f"  resume screened-MI candidates: {candidates_path.name}", flush=True)
    else:
        print(
            f"  building screened-MI candidates: physical 1/2-hop union Pearson top-{pearson_screen_k}",
            flush=True,
        )
        candidates = [set() for _ in range(N)]
        for W in physical_graphs:
            hop = sparse_two_hop_candidates(W)
            for i, cand in enumerate(hop):
                candidates[i].update(cand)
        corr = pearson_topk_candidates(X, pearson_screen_k)
        for i, cand in enumerate(corr):
            candidates[i].update(cand)
        candidates = [np.array(sorted(c - {i}), dtype=np.int32) for i, c in enumerate(candidates)]
        with open(candidates_path.with_suffix(".pkl.tmp"), "wb") as f:
            pickle.dump(candidates, f, protocol=pickle.HIGHEST_PROTOCOL)
        candidates_path.with_suffix(".pkl.tmp").replace(candidates_path)
        sizes = np.array([len(c) for c in candidates])
        print(
            f"  screened-MI candidate sizes: mean={sizes.mean():.1f}, median={np.median(sizes):.1f}, "
            f"max={sizes.max()}, min={sizes.min()}",
            flush=True,
        )

    def row_path(i: int) -> Path:
        return rows_dir / f"row_{i:05d}.npz"

    def valid_row(i: int) -> bool:
        p = row_path(i)
        if not p.exists():
            return False
        try:
            z = np.load(p)
            return "cols" in z and "mi" in z and z["cols"].shape == z["mi"].shape
        except Exception:
            return False

    def compute_row(i: int) -> tuple[int, np.ndarray, np.ndarray]:
        cols = candidates[i]
        if cols.size == 0:
            return i, cols, np.zeros(0, dtype=np.float64)
        mi = mutual_info_regression(
            X[:, cols], X[:, i], n_neighbors=k_neighbors, random_state=random_state,
        )
        return i, cols, mi.astype(np.float64, copy=False)

    done_set = {i for i in range(N) if valid_row(i)}
    pending = [i for i in range(N) if i not in done_set]
    if batch_size is None:
        workers = os.cpu_count() if n_jobs == -1 else max(1, int(n_jobs))
        batch_size = max(1, min(32, workers or 1))

    print(
        f"  L3 screened MI row checkpoints: {len(done_set)}/{N}; "
        f"batch_size={batch_size}; n_jobs={n_jobs}",
        flush=True,
    )
    try:
        from tqdm.auto import tqdm
    except Exception:
        tqdm = None
    progress = tqdm(total=N, initial=len(done_set), unit="row", desc="PeMS screened MI rows") if tqdm else None
    try:
        for start in range(0, len(pending), batch_size):
            batch = pending[start:start + batch_size]
            rows = Parallel(n_jobs=n_jobs, backend="threading")(
                delayed(compute_row)(i) for i in batch
            )
            for i, cols, mi in rows:
                tmp = row_path(i).with_suffix(".npz.tmp")
                with open(tmp, "wb") as f:
                    np.savez_compressed(f, cols=cols, mi=mi)
                tmp.replace(row_path(i))
                if progress is not None:
                    progress.update(1)
            if progress is None:
                done = min(N, len(done_set) + start + len(batch))
                print(f"    screened MI rows checkpointed: {done}/{N}", flush=True)
    finally:
        if progress is not None:
            progress.close()

    print("  assembling screened L3 MI matrix from row checkpoints ...", flush=True)
    rows_out, cols_out, data_out = [], [], []
    for i in range(N):
        z = np.load(row_path(i))
        cols = z["cols"].astype(np.int32, copy=False)
        mi = z["mi"].astype(np.float64, copy=False)
        if k is not None and mi.size > k:
            keep = np.argpartition(mi, -k)[-k:]
            cols = cols[keep]
            mi = mi[keep]
        if threshold is not None:
            mask = mi >= threshold
            cols = cols[mask]
            mi = mi[mask]
        rows_out.extend([i] * len(cols))
        cols_out.extend(map(int, cols))
        data_out.extend(map(float, mi))

    W = sp.csr_matrix((data_out, (rows_out, cols_out)), shape=(N, N))
    W = W.maximum(W.T)
    W.setdiag(0.0)
    W.eliminate_zeros()
    return W.tocsr()



def checkpointed_granger_causality(
    X: np.ndarray,
    ckpt_dir: Path,
    max_lag: int = 3,
    alpha: float = 0.05,
    standardize: bool = True,
    n_jobs: int = 1,
    batch_size: int | None = None,
) -> sp.csr_matrix:
    """Pairwise Granger graph with target-row checkpoints and tqdm ETA.

    The numerical test matches sensingcompress.graphs.granger_causality: for
    each target j, fit the restricted lag-only model once and test every cause
    i by the same partial-residual F-test. Checkpoints store one target column
    per file, so interrupted runs resume without recomputing finished targets.
    """
    from scipy.stats import f as f_dist

    granger_dir = ckpt_dir / f"layer4_granger_rows_lag{max_lag}_alpha{alpha:g}"
    rows_dir = granger_dir / "targets"
    rows_dir.mkdir(parents=True, exist_ok=True)

    T, N = X.shape
    X_work = X
    if standardize:
        X_work = (X_work - X_work.mean(axis=0, keepdims=True)) / (X_work.std(axis=0, keepdims=True) + 1e-12)

    p = max_lag
    n = T - p
    if n <= 2 * p + 1:
        raise ValueError(f"T={T} too small for max_lag={p}")

    X_lag = np.empty((n, p, N), dtype=np.float64)
    for lag in range(p):
        X_lag[:, lag, :] = X_work[p - 1 - lag : T - 1 - lag, :]
    Y = X_work[p:, :]
    df1 = p
    df2 = n - 2 * p - 1
    log10_eps = 1e-300

    def row_path(j: int) -> Path:
        return rows_dir / f"target_{j:05d}.npz"

    def valid_target(j: int) -> bool:
        path = row_path(j)
        if not path.exists():
            return False
        try:
            z = np.load(path)
            return "causes" in z and "weights" in z and z["causes"].shape == z["weights"].shape
        except Exception:
            return False

    def compute_target(j: int) -> tuple[int, np.ndarray, np.ndarray]:
        Z_r = X_lag[:, :, j]
        ZrT_Zr = Z_r.T @ Z_r
        try:
            ZrT_Zr_inv = np.linalg.inv(ZrT_Zr + 1e-12 * np.eye(p))
        except np.linalg.LinAlgError:
            return j, np.zeros(0, dtype=np.int32), np.zeros(0, dtype=np.float64)
        beta_r = ZrT_Zr_inv @ (Z_r.T @ Y[:, j])
        e_r = Y[:, j] - Z_r @ beta_r
        rss_r = float(e_r @ e_r)
        if rss_r <= 0:
            return j, np.zeros(0, dtype=np.int32), np.zeros(0, dtype=np.float64)

        ZrT_X = np.einsum("nl,nki->lki", Z_r, X_lag)
        proj = np.einsum("lki,jl->jki", ZrT_X, Z_r @ ZrT_Zr_inv)
        X_perp = X_lag - proj

        causes: list[int] = []
        weights: list[float] = []
        for i in range(N):
            if i == j:
                continue
            Zi_perp = X_perp[:, :, i]
            ZpT_Zp = Zi_perp.T @ Zi_perp
            try:
                ZpT_Zp_inv = np.linalg.inv(ZpT_Zp + 1e-12 * np.eye(p))
            except np.linalg.LinAlgError:
                continue
            beta_i = ZpT_Zp_inv @ (Zi_perp.T @ e_r)
            e_f = e_r - Zi_perp @ beta_i
            rss_f = float(e_f @ e_f)
            if rss_f <= 0:
                continue
            F = ((rss_r - rss_f) / df1) / (rss_f / df2)
            if F <= 0 or not np.isfinite(F):
                continue
            pval = 1.0 - f_dist.cdf(F, df1, df2)
            if pval < alpha:
                causes.append(i)
                weights.append(-float(np.log10(pval + log10_eps)))
        return j, np.asarray(causes, dtype=np.int32), np.asarray(weights, dtype=np.float64)

    done_set = {j for j in range(N) if valid_target(j)}
    pending = [j for j in range(N) if j not in done_set]
    if batch_size is None:
        batch_size = max(1, min(8, abs(int(n_jobs)) if n_jobs else 1))
    print(
        f"  L4 Granger target checkpoints: {len(done_set)}/{N}; batch_size={batch_size}; n_jobs={n_jobs}",
        flush=True,
    )
    try:
        from tqdm.auto import tqdm
    except Exception:
        tqdm = None
    progress = tqdm(total=N, initial=len(done_set), unit="target", desc="PeMS Granger targets") if tqdm else None
    try:
        for start in range(0, len(pending), batch_size):
            batch = pending[start:start + batch_size]
            rows = Parallel(n_jobs=n_jobs, backend="threading")(
                delayed(compute_target)(j) for j in batch
            )
            for j, causes, weights in rows:
                tmp = row_path(j).with_suffix(".npz.tmp")
                with open(tmp, "wb") as f:
                    np.savez_compressed(f, causes=causes, weights=weights)
                tmp.replace(row_path(j))
                if progress is not None:
                    progress.update(1)
            if progress is None:
                done = min(N, len(done_set) + start + len(batch))
                print(f"    Granger targets checkpointed: {done}/{N}", flush=True)
    finally:
        if progress is not None:
            progress.close()

    print("  assembling L4 Granger matrix from target checkpoints ...", flush=True)
    rows_out: list[int] = []
    cols_out: list[int] = []
    data_out: list[float] = []
    for j in range(N):
        z = np.load(row_path(j))
        causes = z["causes"].astype(np.int32, copy=False)
        weights = z["weights"].astype(np.float64, copy=False)
        rows_out.extend(map(int, causes))
        cols_out.extend([j] * len(causes))
        data_out.extend(map(float, weights))
    return sp.csr_matrix((data_out, (rows_out, cols_out)), shape=(N, N))
def parse_date_from_name(path: Path) -> pd.Timestamp:
    # Example: d04_text_station_5min_2026_04_13.txt.gz
    stem = path.name.replace(".txt.gz", "").replace(".txt", "")
    parts = stem.split("_")
    y, m, d = map(int, parts[-3:])
    return pd.Timestamp(datetime(y, m, d))


def discover_daily_files(district: str, start: pd.Timestamp, end: pd.Timestamp) -> list[Path]:
    files = sorted(PEMS_DIR.glob(f"{district}_text_station_5min_*.txt*"))
    out = []
    for p in files:
        dt = parse_date_from_name(p)
        if start <= dt <= end:
            out.append(p)
    return out


def load_mainline_metadata(districts: list[str]) -> pd.DataFrame:
    parts = []
    for d in districts:
        meta_path = PEMS_DIR / META_FILES[d]
        meta = load_pems_metadata(meta_path)
        ml = pems_mainline_stations(meta)
        print(f"  {d} mainline metadata: {len(ml)} stations from {meta_path.name}", flush=True)
        parts.append(ml)
    ml_all = pd.concat(parts, axis=0).sort_index()
    if not ml_all.index.is_unique:
        raise ValueError("PeMS station IDs are not unique across selected districts")
    return ml_all


def build_cache(args: argparse.Namespace) -> Path:
    t0 = time.time()
    districts = [d.lower() for d in args.districts]
    start = pd.Timestamp(args.start)
    end = pd.Timestamp(args.end)
    if end < start:
        raise ValueError("--end must be on or after --start")

    print("=== PeMS multi-week D4-D7 cache ===", flush=True)
    print(f"  districts={districts}; window={start.date()}..{end.date()}; metric={args.metric}", flush=True)
    ml = load_mainline_metadata(districts)
    if args.freeways:
        keep_fwys = {int(f) for f in args.freeways}
        before = len(ml)
        ml = ml[ml["Fwy"].astype("Int64").astype(int).isin(keep_fwys)].copy()
        print(
            f"  freeway filter={sorted(keep_fwys)}: {before} -> {len(ml)} mainline stations",
            flush=True,
        )
        if ml.empty:
            raise ValueError("--freeways removed all stations")

    daily_files: list[Path] = []
    for d in districts:
        files = discover_daily_files(d, start, end)
        print(f"  {d}: {len(files)} daily files", flush=True)
        daily_files.extend(files)
    expected = (end - start).days + 1
    expected_total = expected * len(districts)
    if len(daily_files) != expected_total:
        missing_msg = f"expected {expected_total} files ({expected} days x {len(districts)} districts), found {len(daily_files)}"
        if args.strict_files:
            raise FileNotFoundError(missing_msg)
        print(f"  WARNING: {missing_msg}", flush=True)

    station_ids = [int(s) for s in ml.index.astype("Int64").dropna().tolist()]
    pm = load_pems_5min_range([str(p) for p in daily_files], metric=args.metric, station_filter=station_ids)
    print(f"  raw matrix: {pm.shape}", flush=True)

    min_obs = int(args.completeness * pm.shape[0])
    pm = pm.dropna(axis=1, thresh=min_obs)
    pm = pm.interpolate(axis=0, limit_direction="both").bfill().ffill()
    print(f"  after >={args.completeness:.0%} completeness + interpolate: {pm.shape}", flush=True)

    coords = ml.loc[pm.columns, ["Latitude", "Longitude", "Fwy", "Dir", "Abs_PM", "District", "Lanes"]].copy()
    coords["Latitude"] = coords["Latitude"].astype(float)
    coords["Longitude"] = coords["Longitude"].astype(float)
    coords["Abs_PM"] = coords["Abs_PM"].astype(float)
    coords["Fwy"] = coords["Fwy"].astype("Int64").astype(int)
    coords["District"] = coords["District"].astype("Int64").astype(int)
    coords["Lanes"] = coords["Lanes"].astype("Int64").astype(float)
    coords["Dir"] = coords["Dir"].astype(str)

    X_raw = np.log1p(pm.to_numpy(dtype=np.float64)) if args.log1p else pm.to_numpy(dtype=np.float64)
    X = X_raw - X_raw.mean(axis=0, keepdims=True)
    dates = pd.DatetimeIndex(pm.index)
    print(f"  X: T={X.shape[0]}, N={X.shape[1]}, dates={dates[0]}..{dates[-1]}", flush=True)

    districts_tag = "".join(d[-2:] for d in districts)
    date_tag = f"{start:%Y%m%d}_{end:%Y%m%d}"
    if args.scope_label:
        out_stem = f"pems_{args.scope_label}_{date_tag}_N{X.shape[1]}"
    else:
        out_stem = f"pems_{districts_tag}_mainline_{date_tag}_N{X.shape[1]}"
    out = CACHE_DIR / f"{out_stem}.pkl"
    ckpt_dir = CACHE_DIR / "checkpoints" / out.stem

    print("  building graph layers...", flush=True)
    ckpt = load_checkpoint(ckpt_dir / "layer1_physical.pkl")
    if ckpt is None:
        W_road = freeway_topology(coords["Fwy"].to_numpy(), coords["Dir"].to_numpy(), coords["Abs_PM"].to_numpy(), k=args.k, sigma_pm=args.sigma_pm)
        W_dist = physical_distance_knn(coords["Latitude"].to_numpy(), coords["Longitude"].to_numpy(), k=args.k, sigma_km=args.sigma_km)
        save_checkpoint(ckpt_dir / "layer1_physical.pkl", W_road=W_road, W_dist=W_dist)
    else:
        W_road = ckpt["W_road"]
        W_dist = ckpt["W_dist"]

    ckpt = load_checkpoint(ckpt_dir / "layer2_pearson.pkl")
    if ckpt is None:
        W_corr = correlation_pearson(X, k=args.k)
        save_checkpoint(ckpt_dir / "layer2_pearson.pkl", W_corr=W_corr)
    else:
        W_corr = ckpt["W_corr"]

    ckpt = load_checkpoint(ckpt_dir / "layer3_mi.pkl")
    if ckpt is None:
        W_mi = checkpointed_screened_mutual_information(
            X, ckpt_dir=ckpt_dir, physical_graphs=[W_road, W_dist],
            pearson_screen_k=args.mi_screen_k, k_neighbors=args.mi_neighbors, k=args.k, n_jobs=-1
        )
        save_checkpoint(ckpt_dir / "layer3_mi.pkl", W_mi=W_mi)
    else:
        W_mi = ckpt["W_mi"]

    ckpt = load_checkpoint(ckpt_dir / "layer4_granger.pkl")
    if ckpt is None:
        Wg_dir = checkpointed_granger_causality(
            X, ckpt_dir=ckpt_dir, max_lag=args.granger_lag, alpha=args.granger_alpha,
            n_jobs=args.granger_jobs, batch_size=args.granger_batch_size,
        )
        W_gran = Wg_dir.maximum(Wg_dir.T)
        save_checkpoint(ckpt_dir / "layer4_granger.pkl", W_gran=W_gran)
    else:
        W_gran = ckpt["W_gran"]

    ckpt = load_checkpoint(ckpt_dir / "layer5_temporal.pkl")
    if ckpt is None:
        W_layer5 = []
        if args.temporal_slices == "day":
            labels = pd.Series(dates.date).reset_index(drop=True)
        elif args.temporal_slices == "week":
            labels = pd.Series(dates.to_period("W").astype(str)).reset_index(drop=True)
        else:
            labels = pd.Series(np.zeros(len(dates), dtype=int))
        for label in sorted(labels.unique()):
            chunk = X[(labels == label).to_numpy()]
            if chunk.shape[0] >= args.min_slice_t:
                W_layer5.append(correlation_pearson(chunk, k=args.k))
        save_checkpoint(ckpt_dir / "layer5_temporal.pkl", W_layer5=W_layer5)
    else:
        W_layer5 = ckpt["W_layer5"]
    print(f"  temporal slices: {len(W_layer5)}", flush=True)

    cache = {
        "X": X,
        "X_raw": X_raw,
        "coords": coords,
        "dates": dates,
        "W_road": W_road,
        "W_dist": W_dist,
        "W_corr": W_corr,
        "W_mi": W_mi,
        "W_gran": W_gran,
        "W_layer5": W_layer5,
        "meta": {
            "mi_mode": "physics_guided_screened",
            "mi_candidates": "road_1hop_2hop_union_spatial_1hop_2hop_union_pearson_topK",
            "mi_screen_k": int(args.mi_screen_k),
            "system": "pems",
            "scope": args.scope_label or f"{'+'.join(districts)}_mainline_multweek",
            "N": int(X.shape[1]),
            "T": int(X.shape[0]),
            "metric": args.metric,
            "start": str(dates[0]),
            "end": str(dates[-1]),
            "districts": [int(d[1:]) for d in districts],
            "freeways": [int(f) for f in args.freeways] if args.freeways else None,
            "fwys": int(coords.Fwy.nunique()),
            "sampling": "5min",
            "log1p": bool(args.log1p),
        },
    }
    with open(out, "wb") as f:
        pickle.dump(cache, f)
    print(f"  cached: {out} ({out.stat().st_size / 1024 / 1024:.1f} MB)", flush=True)
    print(f"  wall time: {(time.time() - t0) / 60:.1f} min", flush=True)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a multi-week PeMS D4-D7 mainline cache from downloaded daily files.")
    parser.add_argument("--districts", nargs="+", default=["d04", "d05", "d06", "d07"])
    parser.add_argument("--freeways", nargs="+", type=int, default=None,
                        help="Optional freeway-number filter after mainline filtering, e.g. --freeways 101 for PeMS L0.")
    parser.add_argument("--scope-label", default=None,
                        help="Optional stable output/metadata label, e.g. d4_fwy101_L0 or d4_all_mainline_L1.")
    parser.add_argument("--start", required=True, help="YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="YYYY-MM-DD, inclusive")
    parser.add_argument("--metric", default="total_flow", choices=["total_flow", "avg_speed", "avg_occupancy"])
    parser.add_argument("--completeness", type=float, default=0.70)
    parser.add_argument("--k", type=int, default=8)
    parser.add_argument("--sigma-pm", type=float, default=1.0)
    parser.add_argument("--sigma-km", type=float, default=2.0)
    parser.add_argument("--mi-neighbors", type=int, default=5)
    parser.add_argument("--mi-screen-k", type=int, default=100)
    parser.add_argument("--granger-lag", type=int, default=3)
    parser.add_argument("--granger-alpha", type=float, default=0.05)
    parser.add_argument("--granger-jobs", type=int, default=1,
                        help="Parallel target jobs for checkpointed Granger. Use conservatively to limit memory.")
    parser.add_argument("--granger-batch-size", type=int, default=None)
    parser.add_argument("--temporal-slices", choices=["day", "week", "none"], default="week")
    parser.add_argument("--min-slice-t", type=int, default=50)
    parser.add_argument("--strict-files", action="store_true")
    parser.add_argument("--no-log1p", dest="log1p", action="store_false")
    parser.set_defaults(log1p=True)
    args = parser.parse_args()
    build_cache(args)


if __name__ == "__main__":
    main()
