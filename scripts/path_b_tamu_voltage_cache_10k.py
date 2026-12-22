"""Cache TAMU ACTIVSg10k N=10000 voltage 5-layer Laplacians (mirrors N=2000).

Strict-mirror of scripts/path_b_tamu_voltage_cache.py 鈥?same pipeline, same
layer recipes, same hyperparameters 鈥?applied to ACTIVSg10k. The only
differences from the N=2000 cache are file paths (case_ACTIVSg10k.m,
activsg10k/ topology dir, ACTIVSg10k_load_time_series_*.csv) and the
voltage matrix dimension (8784 脳 10000).

Per 绔嬮」涔?搂10.2 the proposal-aligned PMU sensor signal is bus voltage |V|.
We use the same 0.5% Gaussian PMU noise model (IEEE C37.118-2011) and same
proportional generator dispatch rule as the N=2000 cache.

By default this cache uses the full downloaded 2016 hourly voltage matrix. Earlier drafts used the first 2016 contiguous hours for cross-system comparability; that shortcut is kept only as an optional smoke-test setting.

Compute estimates on a 16-32 core server:
  Layer 1 (Dijkstra K-NN over 10k buses)  : ~5-10 min
  Layer 2 (Pearson)                       : ~1 min
  Layer 3 (MI, sklearn KSG)               : ~10-30 hours  (the long step)
  Layer 4 (Granger fast OLS)              : ~30-60 min
  Layer 5 (12 monthly slices)             : ~10 min
"""

from __future__ import annotations

import os
import pickle
import time
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd
import scipy.sparse as sp
from joblib import Parallel, delayed
from sklearn.feature_selection import mutual_info_regression

from sensingcompress.data.loaders import (
    load_tamu_electrical_graph,
    load_tamu_loads_mw,
    load_tamu_topology,
)
from sensingcompress.graphs import (
    correlation_pearson,
    granger_causality,
    mutual_information,
)

REPO_ROOT  = Path(__file__).resolve().parents[1]
TAMU_DIR   = REPO_ROOT / "data" / "tamu"
TAMU_TOPO  = TAMU_DIR / "activsg10k"
TS_CSV     = TAMU_DIR / "Time Series" / "ACTIVSg10k_load_time_series_MW.csv"
V_NPY      = TAMU_DIR / "voltage_2016_N10000.npy"
BUS_NPY    = TAMU_DIR / "voltage_2016_N10000_bus_ids.npy"
DATES_PKL  = TAMU_DIR / "voltage_2016_N10000_dates.pkl"
CACHE_DIR  = REPO_ROOT / "data" / "path_b_cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

T_SUBSAMPLE: int | None = None    # None = use full downloaded 2016 hourly year


def save_checkpoint(path: Path, **items) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "wb") as f:
        pickle.dump(items, f, protocol=pickle.HIGHEST_PROTOCOL)
    tmp.replace(path)
    print(f"    checkpoint: {path.name} ({path.stat().st_size/1024/1024:.1f} MB)",
          flush=True)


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

    Candidate set per node = 1/2-hop neighbors in the supplied physical graphs
    union Pearson top-K candidates. MI itself is still sklearn's KSG estimator;
    only the candidate set is restricted for scalability.
    """
    screened_dir = ckpt_dir / f"layer3_screened_mi_K{pearson_screen_k}"
    rows_dir = screened_dir / "rows"
    rows_dir.mkdir(parents=True, exist_ok=True)
    candidates_path = screened_dir / "candidates.pkl"
    N = X.shape[1]

    if candidates_path.exists():
        with open(candidates_path, "rb") as f:
            candidates = pickle.load(f)
        print(f"    resume screened-MI candidates: {candidates_path.name}", flush=True)
    else:
        print(
            f"    building screened-MI candidates: physical 1/2-hop union Pearson top-{pearson_screen_k}",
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
            f"    screened-MI candidate sizes: mean={sizes.mean():.1f}, median={np.median(sizes):.1f}, "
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
        f"    L3 screened MI row checkpoints: {len(done_set)}/{N}; "
        f"batch_size={batch_size}; n_jobs={n_jobs}",
        flush=True,
    )
    try:
        from tqdm.auto import tqdm
    except Exception:
        tqdm = None
    progress = tqdm(total=N, initial=len(done_set), unit="row", desc="V10k screened MI rows") if tqdm else None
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
                print(f"      screened MI rows checkpointed: {done}/{N}", flush=True)
    finally:
        if progress is not None:
            progress.close()

    print("    assembling screened L3 MI matrix from row checkpoints ...", flush=True)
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


def load_checkpoint(path: Path) -> dict | None:
    if not path.exists():
        return None
    with open(path, "rb") as f:
        data = pickle.load(f)
    print(f"    resume checkpoint: {path.name}", flush=True)
    return data


def build_electrical_distance_knn(
    bus_ids: list[int],
    G_electrical: nx.Graph,
    k: int = 4,
    sigma_pu: float = 0.5,
) -> sp.csr_matrix:
    """K-NN of shortest-path electrical distance via reactance-weighted graph.

    IDENTICAL to the N=2000 cache's helper, kept inline so the script is
    self-contained for server deployment.
    """
    N = len(bus_ids)
    geo = np.full((N, N), np.inf)
    np.fill_diagonal(geo, 0.0)
    print(f"    Dijkstra over {N} buses ...", flush=True)
    for i, ni in enumerate(bus_ids):
        if ni not in G_electrical:
            continue
        try:
            lengths = nx.single_source_dijkstra_path_length(
                G_electrical, ni, weight="weight")
            for j, nj in enumerate(bus_ids):
                if nj in lengths:
                    geo[i, j] = lengths[nj]
        except nx.NetworkXNoPath:
            pass
        if (i + 1) % 1000 == 0:
            print(f"      [{i+1}/{N}] sources processed", flush=True)
    rows, cols, data = [], [], []
    for i in range(N):
        order = np.argsort(geo[i])
        cnt = 0
        for j in order:
            if cnt >= k:
                break
            if i == j or not np.isfinite(geo[i, j]):
                continue
            d = geo[i, j]
            w = float(np.exp(-(d ** 2) / (2 * sigma_pu ** 2)))
            rows.append(i); cols.append(int(j)); data.append(w)
            cnt += 1
    W = sp.csr_matrix((data, (rows, cols)), shape=(N, N))
    W = W.maximum(W.T)
    W.setdiag(0.0); W.eliminate_zeros()
    return W.tocsr()


def main() -> None:
    t0 = time.time()
    print("=== caching TAMU ACTIVSg10k full-year 2016 voltages (path B, N=10000, 5 layers) ===",
          flush=True)

    bus, branch, gen = load_tamu_topology(TAMU_TOPO)
    print(f"  topology: {len(bus)} buses, {len(branch)} branches, "
          f"{len(gen)} generators", flush=True)

    V = np.load(V_NPY)
    bus_ids_full = np.load(BUS_NPY).astype(int).tolist()
    dates_full = pd.read_pickle(DATES_PKL)
    print(f"  voltage matrix: shape={V.shape}; "
          f"window {dates_full.iloc[0]} -> {dates_full.iloc[-1]}", flush=True)
    print(f"  V stats: min={V.min():.3f}, max={V.max():.3f}, "
          f"mean={V.mean():.3f}, std={V.std():.4f}", flush=True)

    if T_SUBSAMPLE is None or V.shape[0] <= T_SUBSAMPLE:
        V_sub = V
        dates = dates_full
        print(f"  using all downloaded hours: {V_sub.shape}", flush=True)
    else:
        V_sub = V[:T_SUBSAMPLE]
        dates = dates_full.iloc[:T_SUBSAMPLE]
        print(f"  taking first {T_SUBSAMPLE} contiguous hours: {V_sub.shape}", flush=True)
    total_load_full = load_tamu_loads_mw(TS_CSV).sum(axis=1)
    total_load = total_load_full.reindex(pd.DatetimeIndex(dates))
    if total_load.isna().any():
        raise ValueError("could not align total load series to voltage dates")
    total_load_mw = total_load.to_numpy(dtype=np.float64)

    X_raw = V_sub.astype(np.float64)
    X = X_raw - X_raw.mean(axis=0, keepdims=True)
    bus_ids = bus_ids_full

    suffix = "full2016" if T_SUBSAMPLE is None else f"first{T_SUBSAMPLE}"
    ckpt_dir = CACHE_DIR / "checkpoints" / f"tamu_voltage_{suffix}_N{X.shape[1]}"

    # Layer 1: electrical-distance K-NN (identical recipe to N=2000)
    print("  building Layer 1 (electrical-distance K-NN via reactance) ...",
          flush=True)
    t = time.time()
    ckpt = load_checkpoint(ckpt_dir / "layer1_electrical.pkl")
    if ckpt is None:
        G_elec = load_tamu_electrical_graph(branch, weight="BR_X")
        W_elec = build_electrical_distance_knn(bus_ids, G_elec, k=4, sigma_pu=0.5)
        save_checkpoint(ckpt_dir / "layer1_electrical.pkl", W_elec=W_elec)
    else:
        W_elec = ckpt["W_elec"]
    print(f"    Layer 1 done ({time.time()-t:.1f}s); "
          f"avg degree {(W_elec>0).sum(axis=1).A1.mean():.2f}", flush=True)

    # Layers 2-4 (identical recipe to N=2000)
    print("  building Layers 2-4 ...", flush=True)
    t1 = time.time()
    ckpt = load_checkpoint(ckpt_dir / "layer2_pearson.pkl")
    if ckpt is None:
        W_corr = correlation_pearson(X, k=4)
        save_checkpoint(ckpt_dir / "layer2_pearson.pkl", W_corr=W_corr)
    else:
        W_corr = ckpt["W_corr"]
    print(f"    L2 Pearson ({time.time()-t1:.1f}s)", flush=True)

    ckpt = load_checkpoint(ckpt_dir / "layer3_mi.pkl")
    if ckpt is None:
        W_mi = checkpointed_screened_mutual_information(
            X, ckpt_dir=ckpt_dir, physical_graphs=[W_elec],
            pearson_screen_k=100, k_neighbors=5, k=4, n_jobs=-1
        )
        save_checkpoint(ckpt_dir / "layer3_mi.pkl", W_mi=W_mi)
    else:
        W_mi = ckpt["W_mi"]
    print(f"    L3 MI ({time.time()-t1:.1f}s) - the long step at N=10000",
          flush=True)

    ckpt = load_checkpoint(ckpt_dir / "layer4_granger.pkl")
    if ckpt is None:
        Wg_dir = granger_causality(X, max_lag=3, alpha=0.05)
        W_gran = Wg_dir.maximum(Wg_dir.T)
        save_checkpoint(ckpt_dir / "layer4_granger.pkl", W_gran=W_gran)
    else:
        W_gran = ckpt["W_gran"]
    print(f"    L4 Granger ({time.time()-t1:.1f}s)", flush=True)

    # Layer 5: 12 monthly slices Pearson
    n_slices = 12
    chunk_size = X.shape[0] // n_slices
    ckpt = load_checkpoint(ckpt_dir / "layer5_temporal.pkl")
    if ckpt is None:
        W_layer5 = []
        for i in range(n_slices):
            chunk = X[i * chunk_size : (i + 1) * chunk_size]
            if chunk.shape[0] < 50:
                continue
            W_layer5.append(correlation_pearson(chunk, k=4))
        save_checkpoint(ckpt_dir / "layer5_temporal.pkl", W_layer5=W_layer5)
    else:
        W_layer5 = ckpt["W_layer5"]
    print(f"    L5 ({len(W_layer5)} slices, {time.time()-t1:.1f}s)", flush=True)

    coords = bus.loc[bus_ids, ["BUS_AREA", "BASE_KV", "ZONE"]].copy()
    coords["BUS_I"] = bus_ids
    coords = coords.set_index("BUS_I")

    cache = {
        "X": X,
        "X_raw": X_raw,
        "total_load_mw": total_load_mw,
        "coords": coords,
        "dates": pd.DatetimeIndex(dates),
        "W_road": W_elec,
        "W_dist": W_elec,
        "W_corr": W_corr,
        "W_mi":   W_mi,
        "W_gran": W_gran,
        "W_layer5": W_layer5,
        "meta": {
            "mi_mode": "physics_guided_screened",
            "mi_candidates": "electrical_distance_knn_1hop_2hop_union_pearson_top100",
            "system": "tamu",
            "N": X.shape[1],
            "T": X.shape[0],
            "signal": "voltage_pu",
            "year": 2016,
            "noise_rel": 0.005,
            "time_window": "full_year" if T_SUBSAMPLE is None else f"first_{T_SUBSAMPLE}_hours",
            "case": "ACTIVSg10k",
        },
    }
    out = CACHE_DIR / f"tamu_voltage_{suffix}_N{X.shape[1]}.pkl"
    with open(out, "wb") as f:
        pickle.dump(cache, f)
    print(f"  cached: {out} ({out.stat().st_size/1024/1024:.1f} MB)", flush=True)
    print(f"  total wall time: {(time.time()-t0)/60:.1f} min", flush=True)


if __name__ == "__main__":
    main()



