"""Cache TAMU ACTIVSg2000 N=2000 voltage 5-layer Laplacians (PMU semantics).

Companion to scripts/tamu_acpf.py: that script ran 8784-hour AC power flow on
ACTIVSg2000 driven by the public hourly load profiles, producing a voltage
matrix V (8784, 2000) with 0.5% PMU Gaussian noise. This script reads that
matrix and builds the same 5-layer Laplacian cache as path_b_tamu_cache.py
(which used N=1125 load semantics) 鈥?same Layer 1 electrical-distance K-NN,
same Pearson / MI / Granger / temporal-slice layers 鈥?but now at full N=2000
with bus voltage as the sensor signal (PMU-aligned, per 绔嬮」涔?搂10.2 line 444).

By default this cache uses the full downloaded 2016 hourly voltage matrix. Earlier drafts used the first 2016 contiguous hours for cross-system comparability; that shortcut is kept only as an optional smoke-test setting.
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
V_NPY      = TAMU_DIR / "voltage_2016_N2000.npy"
BUS_NPY    = TAMU_DIR / "voltage_2016_N2000_bus_ids.npy"
DATES_PKL  = TAMU_DIR / "voltage_2016_N2000_dates.pkl"
CACHE_DIR  = REPO_ROOT / "data" / "path_b_cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

T_SUBSAMPLE: int | None = None    # None = use full downloaded 2016 hourly year


def build_electrical_distance_knn(
    bus_ids: list[int],
    G_electrical: nx.Graph,
    k: int = 4,
    sigma_pu: float = 0.5,
) -> sp.csr_matrix:
    """K-NN of shortest-path electrical distance via reactance-weighted graph."""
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
    print("=== caching TAMU ACTIVSg2000 full-year hourly voltages (path B, N=2000 PMU) ===")

    bus, branch, gen = load_tamu_topology(TAMU_DIR)
    print(f"  topology: {len(bus)} buses, {len(branch)} branches, {len(gen)} generators")

    V = np.load(V_NPY)                                             # (T_full, 2000)
    bus_ids_full = np.load(BUS_NPY).astype(int).tolist()
    dates_full = pd.read_pickle(DATES_PKL)
    print(f"  voltage matrix: shape={V.shape}; window {dates_full.iloc[0]} -> {dates_full.iloc[-1]}")
    print(f"  V stats: min={V.min():.3f}, max={V.max():.3f}, mean={V.mean():.3f}, std={V.std():.4f}")

    if T_SUBSAMPLE is None or V.shape[0] <= T_SUBSAMPLE:
        V_sub = V
        dates = dates_full
        print(f"  using all downloaded hours: {V_sub.shape}")
    else:
        V_sub = V[:T_SUBSAMPLE]
        dates = dates_full.iloc[:T_SUBSAMPLE]
        print(f"  taking first {T_SUBSAMPLE} contiguous hours: {V_sub.shape}")
    total_load_full = load_tamu_loads_mw(TS_CSV).sum(axis=1)
    total_load = total_load_full.reindex(pd.DatetimeIndex(dates))
    if total_load.isna().any():
        raise ValueError("could not align total load series to voltage dates")
    total_load_mw = total_load.to_numpy(dtype=np.float64)

    X_raw = V_sub.astype(np.float64)
    X = X_raw - X_raw.mean(axis=0, keepdims=True)
    bus_ids = bus_ids_full

    # Layer 1: electrical-distance K-NN (same construction as N=1125)
    print("  building Layer 1 (electrical-distance K-NN via reactance) ...", flush=True)
    G_elec = load_tamu_electrical_graph(branch, weight="BR_X")
    W_elec = build_electrical_distance_knn(bus_ids, G_elec, k=4, sigma_pu=0.5)
    print(f"    avg degree: {(W_elec>0).sum(axis=1).A1.mean():.2f}")

    print("  building Layers 2-4 ...", flush=True)
    t1 = time.time()
    W_corr = correlation_pearson(X, k=4)
    print(f"    Pearson ({time.time()-t1:.1f}s)", flush=True)
    W_mi   = mutual_information(X, k_neighbors=5, k=4)
    print(f"    + MI ({time.time()-t1:.1f}s) [N=2000 expensive: ~3-4 hr expected]", flush=True)
    Wg_dir = granger_causality(X, max_lag=3, alpha=0.05)
    W_gran = Wg_dir.maximum(Wg_dir.T)
    print(f"    + Granger ({time.time()-t1:.1f}s)", flush=True)

    # Layer 5: 12 monthly slices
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
        "coords": coords,
        "dates": pd.DatetimeIndex(dates),
        "W_road": W_elec,
        "W_dist": W_elec,
        "W_corr": W_corr,
        "W_mi":   W_mi,
        "W_gran": W_gran,
        "W_layer5": W_layer5,
        "meta": {
            "system": "tamu",
            "N": X.shape[1],
            "T": X.shape[0],
            "signal": "voltage_pu",         # PMU semantics
            "year": 2016,
            "noise_rel": 0.005,
            "time_window": "full_year" if T_SUBSAMPLE is None else f"first_{T_SUBSAMPLE}_hours",
        },
    }
    suffix = "full2016" if T_SUBSAMPLE is None else f"first{T_SUBSAMPLE}"
    out = CACHE_DIR / f"tamu_voltage_{suffix}_N{X.shape[1]}.pkl"
    with open(out, "wb") as f:
        pickle.dump(cache, f)
    print(f"  cached: {out} ({out.stat().st_size/1024/1024:.1f} MB)")
    print(f"  total wall time: {(time.time()-t0)/60:.1f} min")


if __name__ == "__main__":
    main()



