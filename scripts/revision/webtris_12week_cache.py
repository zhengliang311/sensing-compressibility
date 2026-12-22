from __future__ import annotations

import argparse
import json
import pickle
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.sparse as sp
from joblib import Parallel, delayed

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from sensingcompress.graphs import correlation_pearson, freeway_topology, physical_distance_knn

API_BASE = "https://webtris.nationalhighways.co.uk/api/v1.0"
DATA_DIR = REPO_ROOT / "data" / "webtris"
RAW_DIR = DATA_DIR / "raw"
CHECKPOINT_DIR = DATA_DIR / "checkpoints"
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache_external"

L1_ROUTES = ("M25", "M1", "M6", "M4", "M62")


@dataclass(frozen=True)
class ScaleSpec:
    scale_id: str
    scope_label: str
    routes: tuple[str, ...] | None


SCALES = {
    "L0": ScaleSpec("webtris_m25_L0", "m25_L0", ("M25",)),
    "L1": ScaleSpec("webtris_major_motorways_L1", "major_motorways_L1", L1_ROUTES),
    "L2": ScaleSpec("webtris_all_active_L2", "all_active_L2", None),
}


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
    *,
    pearson_screen_k: int,
    k_neighbors: int,
    k: int | None,
    n_jobs: int,
    batch_size: int,
) -> sp.csr_matrix:
    from sklearn.feature_selection import mutual_info_regression

    screened_dir = ckpt_dir / f"layer3_screened_mi_K{pearson_screen_k}"
    rows_dir = screened_dir / "rows"
    rows_dir.mkdir(parents=True, exist_ok=True)
    candidates_path = screened_dir / "candidates.pkl"
    N = X.shape[1]
    if candidates_path.exists():
        with open(candidates_path, "rb") as f:
            candidates = pickle.load(f)
    else:
        candidates = candidate_sets(X, physical_graphs, pearson_screen_k)
        with open(candidates_path.with_suffix(".pkl.tmp"), "wb") as f:
            pickle.dump(candidates, f, protocol=pickle.HIGHEST_PROTOCOL)
        candidates_path.with_suffix(".pkl.tmp").replace(candidates_path)
        sizes = np.array([len(c) for c in candidates])
        print(
            f"  screened-MI candidate sizes: mean={sizes.mean():.1f}, "
            f"median={np.median(sizes):.1f}, max={sizes.max()}",
            flush=True,
        )

    def row_path(i: int) -> Path:
        return rows_dir / f"row_{i:05d}.npz"

    def valid_row(i: int) -> bool:
        path = row_path(i)
        if not path.exists():
            return False
        try:
            z = np.load(path)
            return "cols" in z and "mi" in z and z["cols"].shape == z["mi"].shape
        except Exception:
            return False

    def compute_row(i: int) -> tuple[int, np.ndarray, np.ndarray]:
        cols = candidates[i]
        if cols.size == 0:
            return i, cols, np.zeros(0, dtype=np.float64)
        mi = mutual_info_regression(X[:, cols], X[:, i], n_neighbors=k_neighbors, random_state=0)
        return i, cols, mi.astype(np.float64, copy=False)

    done = {i for i in range(N) if valid_row(i)}
    pending = [i for i in range(N) if i not in done]
    print(f"  L3 screened MI row checkpoints: {len(done)}/{N}", flush=True)
    try:
        from tqdm.auto import tqdm
    except Exception:
        tqdm = None
    progress = tqdm(total=N, initial=len(done), unit="row", desc="WebTRIS screened MI") if tqdm else None
    try:
        for start in range(0, len(pending), batch_size):
            batch = pending[start:start + batch_size]
            rows = Parallel(n_jobs=n_jobs, backend="threading")(delayed(compute_row)(i) for i in batch)
            for i, cols, mi in rows:
                tmp = row_path(i).with_suffix(".npz.tmp")
                with open(tmp, "wb") as f:
                    np.savez_compressed(f, cols=cols, mi=mi)
                tmp.replace(row_path(i))
                if progress is not None:
                    progress.update(1)
            if progress is None:
                print(f"    screened MI rows checkpointed: {min(N, start + len(batch) + len(done))}/{N}", flush=True)
    finally:
        if progress is not None:
            progress.close()

    rows_out, cols_out, data_out = [], [], []
    for i in range(N):
        z = np.load(row_path(i))
        cols = z["cols"].astype(np.int32, copy=False)
        mi = z["mi"].astype(np.float64, copy=False)
        if k is not None and mi.size > k:
            keep = np.argpartition(mi, -k)[-k:]
            cols = cols[keep]
            mi = mi[keep]
        rows_out.extend([i] * len(cols))
        cols_out.extend(map(int, cols))
        data_out.extend(map(float, mi))
    W = sp.csr_matrix((data_out, (rows_out, cols_out)), shape=(N, N))
    W = W.maximum(W.T)
    W.setdiag(0.0)
    W.eliminate_zeros()
    return W.tocsr()


def api_get_json(
    path: str,
    params: dict[str, object] | None = None,
    retries: int = 4,
    sleep_s: float = 1.0,
    *,
    insecure_ssl: bool = False,
) -> dict:
    query = urllib.parse.urlencode(params or {})
    url = f"{API_BASE}/{path.lstrip('/')}" + (f"?{query}" if query else "")
    last_exc: Exception | None = None
    context = ssl._create_unverified_context() if insecure_ssl else None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "sensing-compressibility/1.0"})
            with urllib.request.urlopen(req, timeout=90, context=context) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # network/API transient
            last_exc = exc
            if attempt == retries:
                break
            time.sleep(sleep_s * attempt)
    raise RuntimeError(f"WebTRIS API failed after {retries} attempts: {url}") from last_exc


def route_from_description(description: str) -> str:
    return str(description).split("/", 1)[0].strip().upper()


def marker_from_description(description: str) -> float:
    m = re.search(r"/(\d+(?:\.\d+)?)", str(description))
    return float(m.group(1)) if m else np.nan


def direction_from_name(name: str) -> str:
    tail = str(name).split(";")[-1].strip().lower()
    if "anti" in tail:
        return "ACW"
    if "clockwise" in tail:
        return "CW"
    if "north" in tail:
        return "N"
    if "south" in tail:
        return "S"
    if "east" in tail:
        return "E"
    if "west" in tail:
        return "W"
    return tail.upper()[:16] or "UNK"


def link_from_name(name: str) -> str:
    m = re.search(r"\blink\s+([0-9A-Za-z_-]+)", str(name))
    return m.group(1) if m else ""


def fetch_sites(refresh: bool = False, *, insecure_ssl: bool = False) -> pd.DataFrame:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = DATA_DIR / "webtris_sites.csv"
    if path.exists() and not refresh:
        return pd.read_csv(path)

    payload = api_get_json("sites", insecure_ssl=insecure_ssl)
    sites = payload.get("sites", payload)
    rows = []
    for item in sites:
        desc = str(item.get("Description", ""))
        name = str(item.get("Name", ""))
        rows.append({
            "site_id": str(item.get("Id", "")),
            "site_name": name,
            "description": desc,
            "route": route_from_description(desc),
            "chain_pos": marker_from_description(desc),
            "direction": direction_from_name(name),
            "link": link_from_name(name),
            "latitude": float(item.get("Latitude", np.nan)),
            "longitude": float(item.get("Longitude", np.nan)),
            "status": str(item.get("Status", "")),
        })
    df = pd.DataFrame(rows)
    df.to_csv(path, index=False)
    print(f"sites cached: {path} ({len(df)} rows)", flush=True)
    return df


def select_sites(sites: pd.DataFrame, scale: str, max_sites: int | None = None) -> pd.DataFrame:
    spec = SCALES[scale]
    df = sites.copy()
    df["site_id"] = df["site_id"].astype(str)
    df = df[df["status"].str.lower().eq("active")]
    df = df[np.isfinite(df["latitude"]) & np.isfinite(df["longitude"])]
    if spec.routes is not None:
        df = df[df["route"].isin(spec.routes)]
    df = df.sort_values(["route", "direction", "chain_pos", "site_id"], na_position="last")
    if max_sites is not None:
        df = df.head(max_sites)
    return df.reset_index(drop=True)


def webtris_date(s: pd.Timestamp) -> str:
    return s.strftime("%d%m%Y")


def raw_site_path(raw_dir: Path, site_id: str, start: pd.Timestamp, end: pd.Timestamp) -> Path:
    return raw_dir / f"site_{site_id}_{start.strftime('%Y%m%d')}_{end.strftime('%Y%m%d')}.csv.gz"


def download_site_report(
    site_id: str,
    raw_dir: Path,
    start: pd.Timestamp,
    end: pd.Timestamp,
    *,
    page_size: int,
    refresh: bool,
    sleep_s: float,
    insecure_ssl: bool,
) -> Path:
    raw_dir.mkdir(parents=True, exist_ok=True)
    out = raw_site_path(raw_dir, site_id, start, end)
    if out.exists() and not refresh:
        return out

    all_rows: list[dict] = []
    page = 1
    while True:
        payload = api_get_json(
            "reports/daily",
            {
                "sites": site_id,
                "start_date": webtris_date(start),
                "end_date": webtris_date(end),
                "page": page,
                "page_size": page_size,
            },
            sleep_s=max(1.0, sleep_s),
            insecure_ssl=insecure_ssl,
        )
        rows = payload.get("Rows", [])
        for row in rows:
            row = dict(row)
            row["site_id"] = str(site_id)
            all_rows.append(row)
        links = payload.get("Header", {}).get("links", []) or []
        has_next = any(str(link.get("rel", "")).lower() == "nextpage" for link in links)
        if not has_next:
            break
        page += 1
        time.sleep(sleep_s)

    tmp = out.with_suffix(out.suffix + ".tmp")
    pd.DataFrame(all_rows).to_csv(tmp, index=False, compression="gzip")
    tmp.replace(out)
    time.sleep(sleep_s)
    return out


def download_reports(
    selected: pd.DataFrame,
    raw_dir: Path,
    start: pd.Timestamp,
    end: pd.Timestamp,
    args: argparse.Namespace,
) -> list[Path]:
    paths: list[Path] = []
    failures: list[dict[str, str]] = []
    failure_path = raw_dir / "_failed_sites.csv"
    try:
        from tqdm.auto import tqdm
    except Exception:
        tqdm = None
    site_ids = selected["site_id"].astype(str).tolist()

    def fetch_one(site_id: str) -> tuple[Path | None, dict[str, str] | None]:
        try:
            path = download_site_report(
                site_id, raw_dir, start, end,
                page_size=args.page_size,
                refresh=args.refresh_reports,
                sleep_s=args.sleep,
                insecure_ssl=args.insecure_ssl,
            )
            return path, None
        except Exception as exc:
            if args.fail_fast:
                raise
            return None, {"site_id": site_id, "error": str(exc)}

    def record_result(path: Path | None, failure: dict[str, str] | None) -> None:
        if path is not None:
            paths.append(path)
        if failure is not None:
            failures.append(failure)
            pd.DataFrame(failures).to_csv(failure_path, index=False)

    if args.download_jobs <= 1:
        progress = tqdm(site_ids, desc=f"WebTRIS download {args.scale}", unit="site") if tqdm else site_ids
        for n, site_id in enumerate(progress, start=1):
            path, failure = fetch_one(site_id)
            if failure is not None:
                print(f"  WARN skip failed WebTRIS site {site_id}: {failure['error']}", flush=True)
            record_result(path, failure)
            if tqdm is None and (n % 25 == 0 or n == len(site_ids)):
                print(f"  downloaded/reused {n}/{len(site_ids)} site reports", flush=True)
    else:
        batch_size = max(1, int(args.download_batch_size))
        progress = tqdm(total=len(site_ids), desc=f"WebTRIS download {args.scale}", unit="site") if tqdm else None
        for start_i in range(0, len(site_ids), batch_size):
            batch = site_ids[start_i:start_i + batch_size]
            results = Parallel(n_jobs=args.download_jobs, backend="threading")(
                delayed(fetch_one)(site_id) for site_id in batch
            )
            for site_id, (path, failure) in zip(batch, results):
                if failure is not None:
                    print(f"  WARN skip failed WebTRIS site {site_id}: {failure['error']}", flush=True)
                record_result(path, failure)
            if progress is not None:
                progress.update(len(batch))
            else:
                print(f"  downloaded/reused {min(len(site_ids), start_i + len(batch))}/{len(site_ids)} site reports", flush=True)
        if progress is not None:
            progress.close()
    if failures:
        print(f"  failed WebTRIS sites: {len(failures)} (logged to {failure_path})", flush=True)
    return paths


def expected_index(start: pd.Timestamp, end: pd.Timestamp) -> pd.DatetimeIndex:
    return pd.date_range(start.normalize(), end.normalize() + pd.Timedelta(hours=23, minutes=45), freq="15min")


def load_site_series(path: Path) -> pd.Series:
    if not path.exists() or path.stat().st_size == 0:
        return pd.Series(dtype=np.float64)
    df = pd.read_csv(path, compression="gzip")
    if df.empty:
        return pd.Series(dtype=np.float64)
    report_date = pd.to_datetime(df["Report Date"], errors="coerce").dt.normalize()
    interval = pd.to_numeric(df["Time Interval"], errors="coerce")
    ts = report_date + pd.to_timedelta(interval.fillna(-1).astype(int) * 15, unit="min")
    values = pd.to_numeric(df["Total Volume"], errors="coerce")
    s = pd.Series(values.to_numpy(dtype=np.float64), index=ts)
    s = s[np.isfinite(s.index.view("int64"))]
    return s.groupby(level=0).sum(min_count=1)


def build_signal_matrix(
    selected: pd.DataFrame,
    raw_dir: Path,
    start: pd.Timestamp,
    end: pd.Timestamp,
    min_completeness: float,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    idx = expected_index(start, end)
    selected = selected.copy()
    selected["site_id"] = selected["site_id"].astype(str)
    cols = {}
    completeness = {}
    for site_id in selected["site_id"].astype(str):
        s = load_site_series(raw_site_path(raw_dir, site_id, start, end)).reindex(idx)
        cols[site_id] = s
        completeness[site_id] = float(s.notna().mean())
    frame = pd.DataFrame(cols, index=idx)
    completeness_s = pd.Series(completeness).sort_index()
    keep_ids = completeness_s[completeness_s >= min_completeness].index.tolist()
    if not keep_ids:
        raise RuntimeError(f"no WebTRIS sites pass min_completeness={min_completeness}")
    frame = frame[keep_ids]
    coords = selected.set_index("site_id").loc[keep_ids].reset_index()
    frame = frame.interpolate(axis=0, limit_direction="both")
    return frame, coords, completeness_s.loc[keep_ids]


def save_checkpoint(path: Path, **items) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "wb") as f:
        pickle.dump(items, f, protocol=pickle.HIGHEST_PROTOCOL)
    tmp.replace(path)
    print(f"  checkpoint: {path.name} ({path.stat().st_size / 1024 / 1024:.1f} MB)", flush=True)


def load_checkpoint(path: Path) -> dict | None:
    if not path.exists():
        return None
    with open(path, "rb") as f:
        data = pickle.load(f)
    print(f"  resume checkpoint: {path.name}", flush=True)
    return data


def candidate_sets(X: np.ndarray, physical_graphs: list[sp.spmatrix], pearson_screen_k: int) -> list[np.ndarray]:
    N = X.shape[1]
    candidates = [set() for _ in range(N)]
    for W in physical_graphs:
        for i, cand in enumerate(sparse_two_hop_candidates(W)):
            candidates[i].update(cand)
    for i, cand in enumerate(pearson_topk_candidates(X, pearson_screen_k)):
        candidates[i].update(cand)
    return [np.array(sorted(c - {i}), dtype=np.int32) for i, c in enumerate(candidates)]


def checkpointed_screened_granger(
    X: np.ndarray,
    ckpt_dir: Path,
    physical_graphs: list[sp.spmatrix],
    *,
    pearson_screen_k: int,
    max_lag: int,
    alpha: float,
    n_jobs: int,
    batch_size: int,
) -> sp.csr_matrix:
    """Candidate-screened Granger graph with target-level checkpoints."""
    from scipy.stats import f as f_dist

    out_dir = ckpt_dir / f"layer4_screened_granger_lag{max_lag}_alpha{alpha:g}_K{pearson_screen_k}"
    rows_dir = out_dir / "targets"
    rows_dir.mkdir(parents=True, exist_ok=True)
    cand_path = out_dir / "candidates.pkl"
    T, N = X.shape
    X_work = (X - X.mean(axis=0, keepdims=True)) / (X.std(axis=0, keepdims=True) + 1e-12)
    if cand_path.exists():
        with open(cand_path, "rb") as f:
            candidates = pickle.load(f)
    else:
        candidates = candidate_sets(X_work, physical_graphs, pearson_screen_k)
        with open(cand_path.with_suffix(".pkl.tmp"), "wb") as f:
            pickle.dump(candidates, f, protocol=pickle.HIGHEST_PROTOCOL)
        cand_path.with_suffix(".pkl.tmp").replace(cand_path)
        sizes = np.array([len(c) for c in candidates])
        print(
            f"  screened-Granger candidate sizes: mean={sizes.mean():.1f}, "
            f"median={np.median(sizes):.1f}, max={sizes.max()}",
            flush=True,
        )

    p = int(max_lag)
    n = T - p
    if n <= 2 * p + 1:
        raise ValueError(f"T={T} too small for max_lag={p}")
    X_lag = np.empty((n, p, N), dtype=np.float64)
    for lag in range(p):
        X_lag[:, lag, :] = X_work[p - 1 - lag:T - 1 - lag, :]
    Y = X_work[p:, :]
    df1 = p
    df2 = n - 2 * p - 1
    log10_eps = 1e-300

    def row_path(j: int) -> Path:
        return rows_dir / f"target_{j:05d}.npz"

    def valid_row(j: int) -> bool:
        path = row_path(j)
        if not path.exists():
            return False
        try:
            z = np.load(path)
            return "cols" in z and "weights" in z
        except Exception:
            return False

    def compute_target(j: int) -> tuple[int, np.ndarray, np.ndarray]:
        causes = candidates[j]
        if causes.size == 0:
            return j, causes, np.zeros(0, dtype=np.float64)
        Z_r = X_lag[:, :, j]
        ZrT_Zr_inv = np.linalg.inv(Z_r.T @ Z_r + 1e-12 * np.eye(p))
        beta_r = ZrT_Zr_inv @ (Z_r.T @ Y[:, j])
        e_r = Y[:, j] - Z_r @ beta_r
        rss_r = float(e_r @ e_r)
        if rss_r <= 0:
            return j, np.zeros(0, dtype=np.int32), np.zeros(0, dtype=np.float64)
        weights_cols = []
        weights = []
        ZrT_X = np.einsum("nl,nki->lki", Z_r, X_lag[:, :, causes])
        proj = np.einsum("lki,jl->jki", ZrT_X, Z_r @ ZrT_Zr_inv)
        X_perp = X_lag[:, :, causes] - proj
        for local, i in enumerate(causes):
            Zi = X_perp[:, :, local]
            try:
                inv = np.linalg.inv(Zi.T @ Zi + 1e-12 * np.eye(p))
            except np.linalg.LinAlgError:
                continue
            beta_i = inv @ (Zi.T @ e_r)
            e_f = e_r - Zi @ beta_i
            rss_f = float(e_f @ e_f)
            if rss_f <= 0:
                continue
            F = ((rss_r - rss_f) / df1) / (rss_f / df2)
            if F <= 0 or not np.isfinite(F):
                continue
            pval = 1.0 - f_dist.cdf(F, df1, df2)
            if pval < alpha:
                weights_cols.append(int(i))
                weights.append(-float(np.log10(pval + log10_eps)))
        return j, np.asarray(weights_cols, dtype=np.int32), np.asarray(weights, dtype=np.float64)

    done = {j for j in range(N) if valid_row(j)}
    pending = [j for j in range(N) if j not in done]
    print(f"  L4 screened Granger target checkpoints: {len(done)}/{N}", flush=True)
    try:
        from tqdm.auto import tqdm
    except Exception:
        tqdm = None
    progress = tqdm(total=N, initial=len(done), unit="target", desc="WebTRIS screened Granger") if tqdm else None
    try:
        for start in range(0, len(pending), batch_size):
            batch = pending[start:start + batch_size]
            rows = Parallel(n_jobs=n_jobs, backend="threading")(
                delayed(compute_target)(j) for j in batch
            )
            for j, cols, weights in rows:
                tmp = row_path(j).with_suffix(".npz.tmp")
                with open(tmp, "wb") as f:
                    np.savez_compressed(f, cols=cols, weights=weights)
                tmp.replace(row_path(j))
                if progress is not None:
                    progress.update(1)
            if progress is None:
                print(f"    screened Granger targets checkpointed: {min(N, start + len(batch) + len(done))}/{N}", flush=True)
    finally:
        if progress is not None:
            progress.close()

    rows_out, cols_out, data_out = [], [], []
    for j in range(N):
        z = np.load(row_path(j))
        causes = z["cols"].astype(np.int32, copy=False)
        weights = z["weights"].astype(np.float64, copy=False)
        rows_out.extend(map(int, causes))
        cols_out.extend([j] * len(causes))
        data_out.extend(map(float, weights))
    W = sp.csr_matrix((data_out, (rows_out, cols_out)), shape=(N, N))
    W.setdiag(0.0)
    W.eliminate_zeros()
    return W.maximum(W.T).tocsr()


def build_cache(args: argparse.Namespace) -> Path:
    start = pd.Timestamp(args.start)
    end = start + pd.Timedelta(days=7 * args.weeks - 1)
    spec = SCALES[args.scale]
    raw_dir = RAW_DIR / spec.scope_label / f"{start.strftime('%Y%m%d')}_{end.strftime('%Y%m%d')}"
    ckpt_dir = CHECKPOINT_DIR / spec.scope_label / f"{start.strftime('%Y%m%d')}_{end.strftime('%Y%m%d')}"
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    sites = fetch_sites(refresh=args.refresh_sites, insecure_ssl=args.insecure_ssl)
    selected = select_sites(sites, args.scale, max_sites=args.max_sites)
    print(
        f"=== WebTRIS 12-week traffic cache {args.scale} ===\n"
        f"  scale_id={spec.scale_id}; window={start.date()}..{end.date()}; "
        f"selected active sites before completeness={len(selected)}",
        flush=True,
    )
    if args.dry_run:
        print(selected.groupby("route").size().sort_values(ascending=False).head(20), flush=True)
        return Path()

    download_reports(selected, raw_dir, start, end, args)
    if args.download_only:
        return raw_dir

    pm, coords, completeness = build_signal_matrix(selected, raw_dir, start, end, args.min_completeness)
    X_raw = np.log1p(pm.to_numpy(dtype=np.float64)) if args.log1p else pm.to_numpy(dtype=np.float64)
    X = X_raw - X_raw.mean(axis=0, keepdims=True)
    dates = pd.DatetimeIndex(pm.index)
    print(f"  X: T={X.shape[0]}, N={X.shape[1]}, completeness mean={completeness.mean():.3f}", flush=True)

    ckpt = load_checkpoint(ckpt_dir / "layer1_physical.pkl")
    if ckpt is None:
        W_road = freeway_topology(
            coords["route"].to_numpy(),
            coords["direction"].to_numpy(),
            coords["chain_pos"].fillna(coords.index.to_series()).to_numpy(dtype=np.float64),
            k=args.k,
            sigma_pm=args.sigma_route,
        )
        W_dist = physical_distance_knn(
            coords["latitude"].to_numpy(dtype=np.float64),
            coords["longitude"].to_numpy(dtype=np.float64),
            k=args.k,
            sigma_km=args.sigma_km,
        )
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
            X,
            ckpt_dir=ckpt_dir,
            physical_graphs=[W_road, W_dist],
            pearson_screen_k=args.mi_screen_k,
            k_neighbors=args.mi_neighbors,
            k=args.k,
            n_jobs=args.n_jobs,
            batch_size=args.mi_batch_size,
        )
        save_checkpoint(ckpt_dir / "layer3_mi.pkl", W_mi=W_mi)
    else:
        W_mi = ckpt["W_mi"]

    ckpt = load_checkpoint(ckpt_dir / "layer4_granger.pkl")
    if ckpt is None:
        W_gran = checkpointed_screened_granger(
            X,
            ckpt_dir=ckpt_dir,
            physical_graphs=[W_road, W_dist],
            pearson_screen_k=args.granger_screen_k,
            max_lag=args.granger_max_lag,
            alpha=args.granger_alpha,
            n_jobs=args.n_jobs,
            batch_size=args.granger_batch_size,
        )
        save_checkpoint(ckpt_dir / "layer4_granger.pkl", W_gran=W_gran)
    else:
        W_gran = ckpt["W_gran"]

    ckpt = load_checkpoint(ckpt_dir / "layer5_temporal.pkl")
    if ckpt is None:
        W_layer5 = []
        block = int(args.layer5_block)
        for t0 in range(0, X.shape[0], block):
            chunk = X[t0:min(t0 + block, X.shape[0])]
            if chunk.shape[0] >= max(12, args.granger_max_lag + 2):
                W_layer5.append(correlation_pearson(chunk, k=args.k))
        save_checkpoint(ckpt_dir / "layer5_temporal.pkl", W_layer5=W_layer5)
    else:
        W_layer5 = ckpt["W_layer5"]

    out = CACHE_DIR / f"{spec.scale_id}_{start.strftime('%Y%m%d')}_{end.strftime('%Y%m%d')}.pkl"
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
            "system": "webtris",
            "scale_id": spec.scale_id,
            "scope": spec.scope_label,
            "source": "National Highways WebTRIS API",
            "api_base": API_BASE,
            "sampling": "15min",
            "temporal_scope": f"{start.date()}..{end.date()}",
            "signal": "log1p(total_volume)" if args.log1p else "total_volume",
            "metric": "total_volume",
            "log1p": bool(args.log1p),
            "mi_mode": "physics_guided_screened",
            "granger_mode": "physics_guided_screened",
            "mi_candidates": "road_1hop_2hop_union_spatial_1hop_2hop_union_pearson_topK",
            "N_before_completeness": int(len(selected)),
            "N": int(X.shape[1]),
            "T": int(X.shape[0]),
            "min_completeness": float(args.min_completeness),
        },
    }
    tmp = out.with_suffix(out.suffix + ".tmp")
    with open(tmp, "wb") as f:
        pickle.dump(cache, f, protocol=pickle.HIGHEST_PROTOCOL)
    tmp.replace(out)
    print(f"  cached: {out} ({out.stat().st_size / 1024 / 1024:.1f} MB)", flush=True)
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Build WebTRIS 12-week traffic fullscale caches.")
    parser.add_argument("--scale", choices=sorted(SCALES), required=True)
    parser.add_argument("--start", default="2024-01-01", help="Start date; end is start + 12 weeks - 1 day by default.")
    parser.add_argument("--weeks", type=int, default=12)
    parser.add_argument("--max-sites", type=int, default=None, help="Smoke-test cap after scale selection.")
    parser.add_argument("--min-completeness", type=float, default=0.70)
    parser.add_argument("--k", type=int, default=8)
    parser.add_argument("--sigma-route", type=float, default=10.0)
    parser.add_argument("--sigma-km", type=float, default=10.0)
    parser.add_argument("--mi-screen-k", type=int, default=100)
    parser.add_argument("--mi-neighbors", type=int, default=5)
    parser.add_argument("--mi-batch-size", type=int, default=16)
    parser.add_argument("--granger-screen-k", type=int, default=100)
    parser.add_argument("--granger-max-lag", type=int, default=3)
    parser.add_argument("--granger-alpha", type=float, default=0.05)
    parser.add_argument("--granger-batch-size", type=int, default=8)
    parser.add_argument("--layer5-block", type=int, default=672, help="672=one week at 15-min sampling.")
    parser.add_argument("--n-jobs", type=int, default=-1)
    parser.add_argument("--download-jobs", type=int, default=1)
    parser.add_argument("--download-batch-size", type=int, default=64)
    parser.add_argument("--page-size", type=int, default=10000)
    parser.add_argument("--sleep", type=float, default=0.05)
    parser.add_argument("--refresh-sites", action="store_true")
    parser.add_argument("--refresh-reports", action="store_true")
    parser.add_argument("--fail-fast", action="store_true", help="Abort on the first WebTRIS site download failure.")
    parser.add_argument(
        "--insecure-ssl",
        action="store_true",
        help="Disable SSL certificate verification for WebTRIS API requests. Use only on SSL-intercepted HPC networks.",
    )
    parser.add_argument("--download-only", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--log1p", action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args()
    build_cache(args)


if __name__ == "__main__":
    main()
