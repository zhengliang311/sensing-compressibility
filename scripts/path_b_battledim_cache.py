"""Cache BattLeDIM layers for Path B winning config validation.

立项书 §10.3 line 446-449. L-Town water network, 33 pressure sensors at 5-min
resolution, 2019 evaluation year (1 year × 365 d × 288/d ≈ 105k timesteps).
For tractable MI/Granger, we subsample T to 2016 (one week's worth = same
order as PeMS week window) by stride.

Layer 1 ("physical topology"): L-TOWN.inp gives the actual pipe network.
Build pipe-graph adjacency on the 33 sensor nodes via shortest-path through
all pipes, with K-NN of geodesic distance. (Falls back to Euclidean K-NN of
node coordinates if pipe path breaks.)
"""

from __future__ import annotations

import pickle
import time
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd
import scipy.sparse as sp

from sensingcompress.data.loaders import (
    load_battledim_coords,
    load_battledim_pipes,
    load_battledim_pressures,
)
from sensingcompress.graphs import (
    correlation_pearson,
    granger_causality,
    mutual_information,
    physical_distance_knn,
)
from sensingcompress.graphs.multilayer import correlation_pearson  # explicit

REPO_ROOT  = Path(__file__).resolve().parents[1]
BD_DIR     = REPO_ROOT / "data" / "battledim"
CACHE_DIR  = REPO_ROOT / "data" / "path_b_cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

T_SUBSAMPLE = 2016    # match PeMS week scale; stride = 105120/2016 ≈ 52


def build_pipe_distance_graph(
    sensor_ids: list[str],
    coords: pd.DataFrame,
    pipes: pd.DataFrame,
    k: int = 4,
    sigma_m: float = 200.0,
) -> sp.csr_matrix:
    """Layer 1 for water network: K-NN of geodesic distance along pipes.

    Falls back to Euclidean if a pair has no pipe path.
    """
    G = nx.Graph()
    for _, row in pipes.iterrows():
        n1, n2, length = row["Node1"], row["Node2"], row["Length"]
        if not np.isfinite(length):
            length = 1.0
        if G.has_edge(n1, n2):
            G[n1][n2]["weight"] = min(G[n1][n2]["weight"], length)
        else:
            G.add_edge(n1, n2, weight=length)

    N = len(sensor_ids)
    geo_dist = np.full((N, N), np.inf)
    np.fill_diagonal(geo_dist, 0.0)
    for i, ni in enumerate(sensor_ids):
        if ni not in G:
            continue
        try:
            lengths = nx.single_source_dijkstra_path_length(G, ni, weight="weight")
            for j, nj in enumerate(sensor_ids):
                if nj in lengths:
                    geo_dist[i, j] = lengths[nj]
        except nx.NetworkXNoPath:
            pass

    # Fall back to Euclidean if any pairs have no pipe path
    coords_xy = coords.loc[sensor_ids, ["X", "Y"]].to_numpy()
    eucl = np.sqrt(((coords_xy[:, None, :] - coords_xy[None, :, :]) ** 2).sum(-1))
    np.fill_diagonal(eucl, np.inf)
    geo_dist = np.where(np.isfinite(geo_dist), geo_dist, eucl)

    rows, cols, data = [], [], []
    for i in range(N):
        order = np.argsort(geo_dist[i])
        for j in order[:k]:
            if i == j:
                continue
            d = geo_dist[i, j]
            w = float(np.exp(-(d ** 2) / (2 * sigma_m ** 2)))
            rows.append(i); cols.append(int(j)); data.append(w)
    W = sp.csr_matrix((data, (rows, cols)), shape=(N, N))
    W = W.maximum(W.T)
    W.setdiag(0.0); W.eliminate_zeros()
    return W.tocsr()


def main() -> None:
    t0 = time.time()
    print("=== caching BattLeDIM L-Town 2019 pressures (path B) ===")

    pm = load_battledim_pressures(BD_DIR / "2019_SCADA_Pressures.csv")
    print(f"  raw matrix: {pm.shape} (T={pm.shape[0]}, N={pm.shape[1]})")
    sensor_ids = list(pm.columns)
    print(f"  sensor IDs: {sensor_ids[:6]}... ({len(sensor_ids)} total)")

    # Subsample T by stride
    stride = max(1, len(pm) // T_SUBSAMPLE)
    pm_sub = pm.iloc[::stride].iloc[:T_SUBSAMPLE]
    pm_sub = pm_sub.dropna(axis=1, thresh=int(0.7 * pm_sub.shape[0]))
    pm_sub = pm_sub.interpolate(axis=0, limit_direction="both").bfill().ffill()
    print(f"  after stride-{stride} subsample + clean: {pm_sub.shape}")

    X = pm_sub.to_numpy(dtype=np.float64)
    X = X - X.mean(axis=0, keepdims=True)
    dates = pd.DatetimeIndex(pm_sub.index)

    coords = load_battledim_coords(BD_DIR / "L-TOWN.inp")
    pipes  = load_battledim_pipes(BD_DIR / "L-TOWN.inp")
    print(f"  network: {len(coords)} junctions, {len(pipes)} pipes")
    keep_ids = [s for s in sensor_ids if s in coords.index]
    if len(keep_ids) != len(sensor_ids):
        print(f"  warning: {len(sensor_ids)-len(keep_ids)} sensors not found in INP")
    coords_sub = coords.loc[keep_ids]
    X = pm_sub[keep_ids].to_numpy(dtype=np.float64)
    X = X - X.mean(axis=0, keepdims=True)

    # Layer 1: pipe-distance K-NN
    print("  building Layer 1 (pipe-network distance K-NN) ...")
    W_pipe = build_pipe_distance_graph(keep_ids, coords, pipes, k=4, sigma_m=200.0)
    # Optional fallback: Euclidean K-NN baseline
    W_eucl = physical_distance_knn(
        coords_sub["X"].to_numpy(), coords_sub["Y"].to_numpy(),
        k=4, sigma_km=0.2,         # X/Y are already in metres -> "km" param interpreted as 200 m
    )
    print(f"    pipe-graph avg degree: {(W_pipe>0).sum(axis=1).A1.mean():.2f}")

    print("  building Layers 2-4 ...")
    t1 = time.time()
    W_corr = correlation_pearson(X, k=4)
    print(f"    Pearson ({time.time()-t1:.1f}s)")
    W_mi   = mutual_information(X, k_neighbors=5, k=4)
    print(f"    + MI ({time.time()-t1:.1f}s)")
    Wg_dir = granger_causality(X, max_lag=3, alpha=0.05)
    W_gran = Wg_dir.maximum(Wg_dir.T)
    print(f"    + Granger ({time.time()-t1:.1f}s)")

    # Layer 5: 12 monthly-equivalent slices (= ~T/12 each)
    n_slices = 12
    chunk_size = X.shape[0] // n_slices
    W_layer5 = []
    for i in range(n_slices):
        chunk = X[i * chunk_size : (i + 1) * chunk_size]
        if chunk.shape[0] < 50:
            continue
        W_layer5.append(correlation_pearson(chunk, k=4))
    print(f"    + Layer 5 ({len(W_layer5)} slices, {time.time()-t1:.1f}s)")

    cache = {
        "X": X,
        "coords": coords_sub.rename(columns={"X": "Latitude", "Y": "Longitude"}),
        "dates": dates,
        "W_road": W_pipe,         # use 'W_road' slot for Layer 1 physical
        "W_dist": W_eucl,         # Euclidean fallback
        "W_corr": W_corr,
        "W_mi": W_mi,
        "W_gran": W_gran,
        "W_layer5": W_layer5,
        "meta": {"system": "battledim", "N": X.shape[1], "T": X.shape[0]},
    }
    out = CACHE_DIR / f"battledim_2019_N{X.shape[1]}.pkl"
    with open(out, "wb") as f:
        pickle.dump(cache, f)
    print(f"  cached: {out} ({out.stat().st_size/1024/1024:.1f} MB)")
    print(f"  total wall time: {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
