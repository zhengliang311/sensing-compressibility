"""Cache TAMU ACTIVSg2000 layers for Path B large-N validation (smart-meter semantics).

Per 立项书 §10.2 line 441 — TAMU/UIUC publish the synthetic 2000-bus Texas grid.
TAMU's published time series covers only the 1125 buses with non-zero load
(Pd > 0 in bus.csv). We treat each load bus as a smart-meter sensor and use
its hourly real-power consumption (MW) as the sensor signal X(t). This is a
quick first pass at large-N (N=1125 vs prior 33/103/673). PMU-voltage semantics
at full N=2000 require an AC power-flow run (separate script, deferred).

Layer 1 ("physical topology") = electrical-distance K-NN: edge weights are
shortest-path total reactance (Σ BR_X) through the actual transmission graph
parsed from branch.csv. This matches Cotilla-Sanchez 2012 'electrical distance'.

By default we now use the full downloaded 2016 hourly time series. Earlier drafts used the first 2016 contiguous hours for cross-system comparability with PeMS; that shortcut is kept only as an optional smoke-test setting.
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
TS_CSV     = TAMU_DIR / "Time Series" / "ACTIVISg2000_load_time_series_MW.csv"
CACHE_DIR  = REPO_ROOT / "data" / "path_b_cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

T_SUBSAMPLE: int | None = None    # None = use full downloaded 2016 hourly year
MIN_NONZERO_FRAC = 0.7            # filter buses with too few active hours


def select_time_window(df: pd.DataFrame) -> pd.DataFrame:
    """Return the analysis window; full year by default, optional prefix for tests."""
    if T_SUBSAMPLE is None or df.shape[0] <= T_SUBSAMPLE:
        print(f"  using all downloaded hours: {df.shape}")
        return df
    out = df.iloc[:T_SUBSAMPLE]
    print(f"  taking first {T_SUBSAMPLE} contiguous hours: {out.shape}")
    print(f"    window: {out.index[0]} -> {out.index[-1]}")
    return out


def build_electrical_distance_knn(
    bus_ids: list[int],
    G_electrical: nx.Graph,
    k: int = 4,
    sigma_pu: float = 0.5,
) -> sp.csr_matrix:
    """Layer 1 for transmission grid: K-NN of electrical (reactance-weighted) distance.

    Computes shortest path total reactance between every pair of bus IDs in the
    electrical graph G, then keeps each row's k nearest neighbours with Gaussian
    weighting w_ij = exp(-d_ij^2 / 2σ²). Symmetrised.
    """
    N = len(bus_ids)
    geo = np.full((N, N), np.inf)
    np.fill_diagonal(geo, 0.0)
    for i, ni in enumerate(bus_ids):
        if ni not in G_electrical:
            continue
        try:
            lengths = nx.single_source_dijkstra_path_length(G_electrical, ni, weight="weight")
            for j, nj in enumerate(bus_ids):
                if nj in lengths:
                    geo[i, j] = lengths[nj]
        except nx.NetworkXNoPath:
            pass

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
    print("=== caching TAMU ACTIVSg2000 full-year hourly loads (path B, N≈1125 smart-meter) ===")

    bus, branch, gen = load_tamu_topology(TAMU_DIR)
    print(f"  topology: {len(bus)} buses, {len(branch)} branches, {len(gen)} generators")

    loads = load_tamu_loads_mw(TS_CSV)
    print(f"  raw load matrix: {loads.shape} (T={loads.shape[0]}, N={loads.shape[1]})")

    # Filter buses with sufficient non-zero activity
    nz_frac = (loads != 0).mean(axis=0)
    keep_buses = list(loads.columns[nz_frac >= MIN_NONZERO_FRAC])
    loads = loads[keep_buses]
    print(f"  after >={MIN_NONZERO_FRAC:.0%} non-zero filter: {loads.shape}")

    loads_sub = select_time_window(loads)

    X_raw = loads_sub.to_numpy(dtype=np.float64)
    X = X_raw - X_raw.mean(axis=0, keepdims=True)
    total_load_mw = loads_sub.sum(axis=1).to_numpy(dtype=np.float64)
    dates = pd.DatetimeIndex(loads_sub.index)
    bus_ids = [int(b) for b in loads_sub.columns]

    # Layer 1: electrical-distance K-NN
    print("  building Layer 1 (electrical-distance K-NN via reactance) ...")
    G_elec = load_tamu_electrical_graph(branch, weight="BR_X")
    W_elec = build_electrical_distance_knn(bus_ids, G_elec, k=4, sigma_pu=0.5)
    print(f"    avg degree: {(W_elec>0).sum(axis=1).A1.mean():.2f}")

    print("  building Layers 2-4 ...")
    t1 = time.time()
    W_corr = correlation_pearson(X, k=4)
    print(f"    Pearson ({time.time()-t1:.1f}s)")
    W_mi   = mutual_information(X, k_neighbors=5, k=4)
    print(f"    + MI ({time.time()-t1:.1f}s)")
    Wg_dir = granger_causality(X, max_lag=3, alpha=0.05)
    W_gran = Wg_dir.maximum(Wg_dir.T)
    print(f"    + Granger ({time.time()-t1:.1f}s)")

    # Layer 5: 12 monthly-equivalent slices
    n_slices = 12
    chunk_size = X.shape[0] // n_slices
    W_layer5 = []
    for i in range(n_slices):
        chunk = X[i * chunk_size : (i + 1) * chunk_size]
        if chunk.shape[0] < 50:
            continue
        W_layer5.append(correlation_pearson(chunk, k=4))
    print(f"    + Layer 5 ({len(W_layer5)} slices, {time.time()-t1:.1f}s)")

    coords = bus.loc[bus_ids, ["BUS_AREA", "BASE_KV", "ZONE"]].copy()
    coords["BUS_I"] = bus_ids
    coords = coords.set_index("BUS_I")

    cache = {
        "X": X,
        "X_raw": X_raw,
        "total_load_mw": total_load_mw,
        "coords": coords,                     # area / zone / kV (no lat/lon yet)
        "dates": dates,
        "W_road": W_elec,                     # Layer 1: electrical-distance K-NN (slot reused)
        "W_dist": W_elec,                     # no separate Euclidean fallback (no lat/lon)
        "W_corr": W_corr,
        "W_mi": W_mi,
        "W_gran": W_gran,
        "W_layer5": W_layer5,
        "meta": {
            "system": "tamu",
            "N": X.shape[1],
            "T": X.shape[0],
            "signal": "load_mw",              # smart-meter semantics
            "year": 2016,
            "time_window": "full_year" if T_SUBSAMPLE is None else f"first_{T_SUBSAMPLE}_hours",
        },
    }
    suffix = "full2016" if T_SUBSAMPLE is None else f"first{T_SUBSAMPLE}"
    out = CACHE_DIR / f"tamu_{suffix}_N{X.shape[1]}.pkl"
    with open(out, "wb") as f:
        pickle.dump(cache, f)
    print(f"  cached: {out} ({out.stat().st_size/1024/1024:.1f} MB)")
    print(f"  total wall time: {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()





