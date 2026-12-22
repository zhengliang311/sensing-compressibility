from __future__ import annotations

import argparse
import csv
import json
import pickle
import time
from pathlib import Path

import numpy as np
import scipy.sparse as sp
from joblib import Parallel, delayed
from sklearn.feature_selection import mutual_info_regression

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT_DIR = REPO_ROOT / "figures" / "revision" / "screened_mi_validation"

DEFAULT_SCALES = {
    "pems_l0": REPO_ROOT / "data" / "path_b_cache_fullscale" / "pems_d4_fwy101_L0_20260413_20260510_N673.pkl",
    "pems_l1": REPO_ROOT / "data" / "path_b_cache_fullscale" / "pems_d4_all_mainline_L1_20260413_20260510_N2291.pkl",
}


def sparse_two_hop_candidates(W: sp.spmatrix) -> list[set[int]]:
    A = W.tocsr(copy=True)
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
    out: list[set[int]] = []
    for i in range(N):
        if k_eff <= 0:
            out.append(set())
            continue
        idx = np.argpartition(C[i], -k_eff)[-k_eff:]
        idx = idx[np.argsort(C[i, idx])[::-1]]
        out.append(set(map(int, idx[C[i, idx] > 0])))
    return out


def build_screen_candidates(X: np.ndarray, physical_graphs: list[sp.spmatrix], pearson_screen_k: int) -> list[np.ndarray]:
    N = X.shape[1]
    candidates = [set() for _ in range(N)]
    for W in physical_graphs:
        hop = sparse_two_hop_candidates(W)
        for i, cand in enumerate(hop):
            candidates[i].update(cand)
    corr = pearson_topk_candidates(X, pearson_screen_k)
    for i, cand in enumerate(corr):
        candidates[i].update(cand)
    return [np.array(sorted(c - {i}), dtype=np.int32) for i, c in enumerate(candidates)]


def save_pickle_atomic(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("wb") as f:
        pickle.dump(obj, f, protocol=pickle.HIGHEST_PROTOCOL)
    tmp.replace(path)


def load_or_build_candidates(cache: dict, scale_id: str, ckpt_dir: Path, pearson_screen_k: int) -> list[np.ndarray]:
    path = ckpt_dir / f"{scale_id}_candidates_K{pearson_screen_k}.pkl"
    if path.exists():
        with path.open("rb") as f:
            candidates = pickle.load(f)
        print(f"  resume candidates: {path.name}", flush=True)
        return candidates
    X = cache["X"]
    physical_graphs = [cache["W_road"], cache["W_dist"]]
    print(f"  building candidates: road/spatial 1-2 hop union Pearson top-{pearson_screen_k}", flush=True)
    candidates = build_screen_candidates(X, physical_graphs, pearson_screen_k)
    save_pickle_atomic(path, candidates)
    sizes = np.array([len(c) for c in candidates])
    print(
        f"  candidate sizes: mean={sizes.mean():.1f}, median={np.median(sizes):.1f}, "
        f"p95={np.quantile(sizes, 0.95):.1f}, max={sizes.max()}, fraction={sizes.mean() / (X.shape[1]-1):.4f}",
        flush=True,
    )
    return candidates


def choose_targets(N: int, n_targets: int, seed: int) -> np.ndarray:
    if n_targets <= 0 or n_targets >= N:
        return np.arange(N, dtype=np.int32)
    rng = np.random.default_rng(seed)
    return np.array(sorted(rng.choice(N, size=n_targets, replace=False)), dtype=np.int32)


def row_npz_path(rows_dir: Path, i: int) -> Path:
    return rows_dir / f"row_{i:05d}.npz"


def valid_row(path: Path) -> bool:
    if not path.exists():
        return False
    try:
        z = np.load(path)
        return "cols" in z and "mi" in z and z["cols"].shape == z["mi"].shape
    except Exception:
        return False


def compute_full_mi_row(X: np.ndarray, i: int, k_neighbors: int, random_state: int) -> tuple[int, np.ndarray, np.ndarray]:
    N = X.shape[1]
    cols = np.array([j for j in range(N) if j != i], dtype=np.int32)
    mi = mutual_info_regression(X[:, cols], X[:, i], n_neighbors=k_neighbors, random_state=random_state)
    return i, cols, mi.astype(np.float64, copy=False)


def compute_screened_mi_row(
    X: np.ndarray,
    i: int,
    candidates: list[np.ndarray],
    k_neighbors: int,
    random_state: int,
) -> tuple[int, np.ndarray, np.ndarray]:
    cols = candidates[i]
    if cols.size == 0:
        return i, cols, np.zeros(0, dtype=np.float64)
    mi = mutual_info_regression(X[:, cols], X[:, i], n_neighbors=k_neighbors, random_state=random_state)
    return i, cols, mi.astype(np.float64, copy=False)


def checkpoint_rows(
    X: np.ndarray,
    targets: np.ndarray,
    rows_dir: Path,
    mode: str,
    candidates: list[np.ndarray] | None,
    k_neighbors: int,
    random_state: int,
    n_jobs: int,
    batch_size: int,
) -> None:
    rows_dir.mkdir(parents=True, exist_ok=True)
    pending = [int(i) for i in targets if not valid_row(row_npz_path(rows_dir, int(i)))]
    print(f"  {mode} row checkpoints: {len(targets) - len(pending)}/{len(targets)} complete", flush=True)
    try:
        from tqdm.auto import tqdm
    except Exception:
        tqdm = None
    progress = tqdm(total=len(pending), unit="row", desc=f"{mode} MI rows") if tqdm else None
    try:
        for start in range(0, len(pending), batch_size):
            batch = pending[start:start + batch_size]
            if mode == "full":
                rows = Parallel(n_jobs=n_jobs, backend="threading")(
                    delayed(compute_full_mi_row)(X, i, k_neighbors, random_state) for i in batch
                )
            else:
                assert candidates is not None
                rows = Parallel(n_jobs=n_jobs, backend="threading")(
                    delayed(compute_screened_mi_row)(X, i, candidates, k_neighbors, random_state) for i in batch
                )
            for i, cols, mi in rows:
                tmp = row_npz_path(rows_dir, i).with_suffix(".npz.tmp")
                with tmp.open("wb") as f:
                    np.savez_compressed(f, cols=cols, mi=mi)
                tmp.replace(row_npz_path(rows_dir, i))
                if progress is not None:
                    progress.update(1)
            if progress is None:
                print(f"    {mode}: {min(start + len(batch), len(pending))}/{len(pending)} pending rows done", flush=True)
    finally:
        if progress is not None:
            progress.close()


def topk_from_row(path: Path, k: int) -> tuple[np.ndarray, np.ndarray]:
    z = np.load(path)
    cols = z["cols"].astype(np.int32, copy=False)
    mi = z["mi"].astype(np.float64, copy=False)
    if mi.size > k:
        keep = np.argpartition(mi, -k)[-k:]
        keep = keep[np.argsort(mi[keep])[::-1]]
        cols = cols[keep]
        mi = mi[keep]
    else:
        order = np.argsort(mi)[::-1]
        cols = cols[order]
        mi = mi[order]
    return cols, mi


def rank_map(cols: np.ndarray) -> dict[int, int]:
    return {int(c): r + 1 for r, c in enumerate(cols)}


def summarize_rows(
    scale_id: str,
    targets: np.ndarray,
    candidates: list[np.ndarray],
    full_dir: Path,
    screened_dir: Path,
    k: int,
    N: int,
) -> tuple[list[dict], dict]:
    rows = []
    for i in targets:
        i = int(i)
        full_cols, full_mi = topk_from_row(row_npz_path(full_dir, i), k)
        scr_cols, scr_mi = topk_from_row(row_npz_path(screened_dir, i), k)
        full_set = set(map(int, full_cols))
        scr_set = set(map(int, scr_cols))
        cand_set = set(map(int, candidates[i]))
        inter = full_set & scr_set
        union = full_set | scr_set
        cand_recall = len(full_set & cand_set) / max(1, len(full_set))
        topk_overlap = len(inter) / max(1, len(full_set))
        jaccard = len(inter) / max(1, len(union))
        ranks_full = rank_map(full_cols)
        ranks_scr = rank_map(scr_cols)
        rank_abs_diff = [abs(ranks_full[c] - ranks_scr[c]) for c in inter]
        rows.append({
            "scale_id": scale_id,
            "target": i,
            "N": N,
            "k": k,
            "candidate_count": len(cand_set),
            "candidate_fraction": len(cand_set) / max(1, N - 1),
            "full_topk_candidate_recall": cand_recall,
            "screened_topk_overlap": topk_overlap,
            "screened_topk_jaccard": jaccard,
            "shared_topk_count": len(inter),
            "mean_abs_rank_diff_shared": float(np.mean(rank_abs_diff)) if rank_abs_diff else np.nan,
            "full_topk": " ".join(map(str, full_cols.tolist())),
            "screened_topk": " ".join(map(str, scr_cols.tolist())),
        })
    numeric = ["candidate_count", "candidate_fraction", "full_topk_candidate_recall", "screened_topk_overlap", "screened_topk_jaccard", "shared_topk_count"]
    summary = {"scale_id": scale_id, "N": N, "k": k, "n_targets": len(rows)}
    for key in numeric:
        vals = np.array([float(r[key]) for r in rows], dtype=float)
        summary[f"{key}_mean"] = float(np.nanmean(vals))
        summary[f"{key}_median"] = float(np.nanmedian(vals))
        summary[f"{key}_p05"] = float(np.nanquantile(vals, 0.05))
        summary[f"{key}_p95"] = float(np.nanquantile(vals, 0.95))
    return rows, summary


def edge_set(W: sp.spmatrix) -> set[tuple[int, int]]:
    W = sp.triu(W.tocsr(), k=1).tocoo()
    return set(zip(W.row.astype(int).tolist(), W.col.astype(int).tolist()))


def assemble_full_matrix(N: int, rows_dir: Path, targets: np.ndarray, k: int) -> sp.csr_matrix:
    rows_out, cols_out, data = [], [], []
    for i in targets:
        cols, mi = topk_from_row(row_npz_path(rows_dir, int(i)), k)
        rows_out.extend([int(i)] * len(cols))
        cols_out.extend(map(int, cols))
        data.extend(map(float, mi))
    W = sp.csr_matrix((data, (rows_out, cols_out)), shape=(N, N))
    W = W.maximum(W.T)
    W.setdiag(0.0)
    W.eliminate_zeros()
    return W


def maybe_full_matrix_summary(cache: dict, targets: np.ndarray, full_dir: Path, k: int) -> dict:
    X = cache["X"]
    N = X.shape[1]
    if len(targets) != N:
        return {}
    W_full = assemble_full_matrix(N, full_dir, targets, k)
    W_screened = cache["W_mi"].tocsr()
    E_full = edge_set(W_full)
    E_screen = edge_set(W_screened)
    inter = E_full & E_screen
    union = E_full | E_screen
    return {
        "full_matrix_edges": len(E_full),
        "screened_cache_edges": len(E_screen),
        "edge_intersection": len(inter),
        "edge_recall_vs_full": len(inter) / max(1, len(E_full)),
        "edge_precision_vs_full": len(inter) / max(1, len(E_screen)),
        "edge_jaccard": len(inter) / max(1, len(union)),
    }


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def load_cache(cache_path: Path) -> dict:
    if cache_path.is_dir():
        meta_path = cache_path / "meta.json"
        meta = {}
        if meta_path.exists():
            with meta_path.open("r", encoding="utf-8") as f:
                meta = json.load(f)
        return {
            "X": np.load(cache_path / "X.npy"),
            "W_road": sp.load_npz(cache_path / "W_road.npz"),
            "W_dist": sp.load_npz(cache_path / "W_dist.npz"),
            "W_mi": sp.load_npz(cache_path / "W_mi.npz"),
            "meta": meta,
        }
    with cache_path.open("rb") as f:
        return pickle.load(f)


def run_scale(name: str, cache_path: Path, args: argparse.Namespace) -> dict:
    print(f"=== {name}: {cache_path} ===", flush=True)
    t0 = time.time()
    cache = load_cache(cache_path)
    X = np.asarray(cache["X"], dtype=np.float64)
    N = X.shape[1]
    k = int(args.k)
    scale_dir = args.out_dir / name
    ckpt_dir = scale_dir / "checkpoints"
    candidates = load_or_build_candidates(cache, name, ckpt_dir, args.pearson_screen_k)

    n_targets = args.n_targets
    if args.full_matrix_when_possible and N <= args.full_matrix_max_n:
        n_targets = N
    targets = choose_targets(N, n_targets, args.seed)
    print(f"  X={X.shape}; validating {len(targets)} target rows; k={k}", flush=True)

    full_dir = ckpt_dir / f"full_rows_knn{args.mi_neighbors}"
    screened_dir = ckpt_dir / f"screened_rows_K{args.pearson_screen_k}_knn{args.mi_neighbors}"
    checkpoint_rows(X, targets, full_dir, "full", None, args.mi_neighbors, args.seed, args.n_jobs, args.batch_size)
    checkpoint_rows(X, targets, screened_dir, "screened", candidates, args.mi_neighbors, args.seed, args.n_jobs, args.batch_size)

    row_rows, summary = summarize_rows(name, targets, candidates, full_dir, screened_dir, k, N)
    matrix_summary = maybe_full_matrix_summary(cache, targets, full_dir, k)
    summary.update(matrix_summary)
    summary.update({
        "cache_path": str(cache_path),
        "mi_neighbors": args.mi_neighbors,
        "pearson_screen_k": args.pearson_screen_k,
        "wall_time_sec": round(time.time() - t0, 3),
    })

    write_csv(scale_dir / f"{name}_row_metrics.csv", row_rows)
    with (scale_dir / f"{name}_summary.json").open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
    print(json.dumps(summary, indent=2), flush=True)
    return summary


def smoke_test(args: argparse.Namespace) -> None:
    rng = np.random.default_rng(0)
    T, N = 80, 24
    z = rng.normal(size=(T, 4))
    X = rng.normal(scale=0.2, size=(T, N))
    for j in range(N):
        X[:, j] += z[:, j % 4]
    rows, cols = [], []
    for i in range(N):
        for j in [max(0, i - 1), min(N - 1, i + 1)]:
            if i != j:
                rows.append(i); cols.append(j)
    W = sp.csr_matrix((np.ones(len(rows)), (rows, cols)), shape=(N, N))
    W = W.maximum(W.T)
    cache = {"X": X, "W_road": W, "W_dist": W, "W_mi": W}
    tmp = args.out_dir / "_smoke_cache.pkl"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    with tmp.open("wb") as f:
        pickle.dump(cache, f)
    old_targets, old_full = args.n_targets, args.full_matrix_when_possible
    args.n_targets = 8
    args.full_matrix_when_possible = False
    run_scale("smoke", tmp, args)
    args.n_targets, args.full_matrix_when_possible = old_targets, old_full
    print("smoke test completed", flush=True)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate PeMS screened MI against full pairwise MI row audits.")
    parser.add_argument("--scales", nargs="+", default=["pems_l0", "pems_l1"], choices=sorted(DEFAULT_SCALES))
    parser.add_argument("--cache", action="append", default=[], help="Override/add scale as name=path")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--n-targets", type=int, default=200, help="Sampled target rows for full all-node MI audit; <=0 means all.")
    parser.add_argument("--full-matrix-when-possible", action="store_true", help="Use all targets when N <= --full-matrix-max-n, enabling graph-level comparison.")
    parser.add_argument("--full-matrix-max-n", type=int, default=800)
    parser.add_argument("--pearson-screen-k", type=int, default=100)
    parser.add_argument("--mi-neighbors", type=int, default=5)
    parser.add_argument("--k", type=int, default=8, help="Final MI top-k for PeMS caches.")
    parser.add_argument("--seed", type=int, default=20260522)
    parser.add_argument("--n-jobs", type=int, default=4)
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args()
    args.out_dir = args.out_dir.resolve()
    return args


def main() -> None:
    args = parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    if args.smoke_test:
        smoke_test(args)
        return

    scale_paths = dict(DEFAULT_SCALES)
    for item in args.cache:
        if "=" not in item:
            raise SystemExit(f"--cache must be name=path, got {item!r}")
        name, path = item.split("=", 1)
        scale_paths[name] = Path(path)

    summaries = []
    for name in args.scales:
        summaries.append(run_scale(name, scale_paths[name], args))
    write_csv(args.out_dir / "screened_mi_validation_summary.csv", summaries)
    print(f"wrote summary: {args.out_dir / 'screened_mi_validation_summary.csv'}", flush=True)


if __name__ == "__main__":
    main()
