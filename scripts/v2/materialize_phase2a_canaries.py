"""Build observation-date development panels from raw reports and static inventories."""
import argparse
from datetime import date
import gzip
from pathlib import Path
import sys
from time import perf_counter

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from scipy.spatial import cKDTree

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.v2.materialize_dev_splits import _volumes, write_meta
from sensingcompress.v2.data_loading import (
    DATA, PHASE2A, SPLITS, parse_panels, phase2a_manifest, supported_inputs,
)
from sensingcompress.v2.receipts import digest, load, peak_rss_mb, write

M25, ASPUB, OBS100 = PHASE2A
EARTH_KM = 6371.


def eligible(values, threshold):
    finite = np.isfinite(values)
    return (finite.mean(axis=0) >= threshold) & supported_inputs(values, finite)


def observed_flow(flow, pct, samples):
    return np.where(np.isfinite(flow) & (pct == 100) & (samples > 0), flow, np.nan)


def _sphere(coords):
    lat, lon = np.radians(coords).T
    return np.column_stack((np.cos(lat)*np.cos(lon), np.cos(lat)*np.sin(lon), np.sin(lat)))


def _distance(xyz, src, dst):
    return 2 * EARTH_KM * np.arcsin(np.linalg.norm(xyz[src] - xyz[dst], axis=1) / 2)


def _weighted(xyz, src, dst):
    weights = np.exp(-.5 * (_distance(xyz, src, dst) / 2.)**2)
    return csr_matrix((weights, (src, dst)), shape=(len(xyz), len(xyz)))


def pems_graph(sites):
    """Order longitudinal links by traffic direction. Break postmile ties by ID."""
    xyz = _sphere(sites[["Latitude", "Longitude"]].to_numpy())
    routes = sites.Fwy.to_numpy()
    src, dst = [], []
    for (_, direction), group in sites.reset_index(drop=True).groupby(["Fwy", "Dir"]):
        order = group.sort_values(["Abs_PM", "ID"], ascending=[direction in ("N", "E"), True]).index
        src.extend(order[:-1])
        dst.extend(order[1:])
    # A proximity link represents a possible interchange, not known ramp connectivity.
    i, j = cKDTree(xyz).query_pairs(2 * np.sin(1 / EARTH_KM), output_type="ndarray").T
    cross = routes[i] != routes[j]
    return _weighted(xyz, np.concatenate([np.asarray(src, int), i[cross], j[cross]]),
                     np.concatenate([np.asarray(dst, int), j[cross], i[cross]]))


def m25_graph(sites):
    """Connect consecutive sensors by carriageway, using proximity off the ring."""
    xyz = _sphere(sites[["latitude", "longitude"]].to_numpy())
    src, dst = [], []
    marked = sites.reset_index(drop=True).dropna(subset=["chain_pos"])
    for direction in ("CW", "ACW"):
        group = marked[marked.direction == direction]
        order = group.sort_values(["chain_pos", "site_id"], ascending=[direction == "CW", True]).index
        # Alternate chainages near junctions can jump across the ring.
        close = _distance(xyz, order[:-1], order[1:]) <= 8
        src.extend(order[:-1][close])
        dst.extend(order[1:][close])
    for i in sorted(set(range(len(sites))) - set(src) - set(dst)):
        distance = np.linalg.norm(xyz - xyz[i], axis=1)
        distance[i] = np.inf
        src.append(i)
        dst.append(int(distance.argmin()))
    return _weighted(xyz, src, dst)


def _webtris_window(files, ids, dates):
    if dates.min().date() < date(2024, 1, 1) or dates.max().date() >= date(2024, 3, 4):
        raise ValueError("WebTRIS date outside development calendar")
    # Mixed reports have out-of-order pages. Gate on the date bytes before
    # parsing any observation fields, including the interval and site ID.
    offsets = {d.strftime("%Y-%m-%d").encode(): 96*i for i, d in enumerate(dates[::96])}
    y = np.empty((len(dates), len(ids)), order="F")
    for j, site in enumerate(ids):
        with gzip.open(files[site]) as stream:
            header = next(stream).strip().split(b",")
            if header[1:4:2] != [b"Report Date", b"Time Interval"] or header[-2:] != [b"Total Volume", b"site_id"]:
                raise ValueError("Unexpected WebTRIS report format")
            allowed = (row for row in stream if row[(start := row.find(b",")+1):start+10] in offsets)
            y[:, j] = _volumes(allowed, str(site).encode(), offsets, len(dates))
    return y


def _pems_window(ids, dates, data_root=DATA):
    stations = pd.Index(ids)
    published = np.full((len(dates), len(ids)), np.nan)
    observed = np.full_like(published, np.nan)
    for first in range(0, len(dates), 288):
        day = dates[first]
        if not date(2026, 4, 13) <= day.date() <= date(2026, 5, 3):
            raise ValueError("PeMS day outside development calendar")
        raw = pd.read_csv(data_root / f"pems/d04_text_station_5min_{day:%Y_%m_%d}.txt.gz",
                          header=None, usecols=[0, 1, 7, 8, 9])
        raw.columns = ["time", "station", "samples", "pct", "flow"]
        columns = stations.get_indexer(raw.station)
        keep = columns >= 0
        j = columns[keep]
        t = dates[first:first+288].strftime("%m/%d/%Y %H:%M:%S").get_indexer(raw.time[keep])
        if (t < 0).any() or np.bincount(t * len(ids) + j).max(initial=0) > 1:
            raise ValueError(f"Ambiguous PeMS timestamps on {day}")
        published[first+t, j] = raw.flow[keep]
        observed[first+t, j] = observed_flow(raw.flow[keep], raw.pct[keep], raw.samples[keep])
    return published, observed


def _write_training(splits_root, panel, ids, coords, graph, dates, y, metadata):
    folder = splits_root / panel
    folder.mkdir(parents=True, exist_ok=True)
    valid = np.isfinite(y)
    metadata.update(n_supported=int(supported_inputs(y, valid).sum()), train_valid=int(valid.sum()),
                    train_end=dates[-1].isoformat(), n_sites=len(ids), directed_edges=int(graph.nnz))
    write_meta(folder / "meta.npz", graph, ids, domain="traffic",
               unit="veh/15min" if panel == M25 else "veh/5min", nonnegative=True,
               n_test_locked=2016, metadata=metadata, coords=coords)
    np.savez(folder / "train.npz", Y_train_raw=y, mask_train=valid,
             dates_train_ns=dates.to_numpy(dtype="datetime64[ns]").view(np.int64))
    print(panel, metadata, flush=True)


def _write_validation(splits_root, panel, dates, y):
    np.savez(splits_root / panel / "val.npz", Y_val_raw=y, mask_val=np.isfinite(y),
             dates_val_ns=dates.to_numpy(dtype="datetime64[ns]").view(np.int64))


def webtris(data_root, splits_root):
    folder = data_root / "webtris/raw/m25_L0/20240101_20240324"
    files = {int(f.name.split("_")[1]): f for f in folder.glob("site_*_20240101_20240324.csv.gz")}
    if len(files) != 988:
        raise ValueError("Expected 988 WebTRIS site reports")
    inventory = pd.read_csv(data_root / "webtris/webtris_sites.csv",
                            usecols=["site_id", "direction", "chain_pos", "latitude", "longitude"])
    train = pd.date_range("2024-01-01", "2024-02-12", inclusive="left", freq="15min")
    ids = np.array(sorted(files))
    measurements = _webtris_window(files, ids, train)
    keep = eligible(measurements, .70)
    ids = ids[keep]
    sites = inventory.set_index("site_id", drop=False).loc[ids]
    coords = sites[["latitude", "longitude"]].to_numpy()
    _write_training(splits_root, M25, ids, coords, m25_graph(sites), train, measurements[:, keep],
                    dict(source="WebTRIS raw reports, duplicate finite volumes summed", variable="vehicle_count",
                         membership="Weeks 1-6, coverage >= 0.70 and observed std > 1e-12",
                         inventory="webtris_sites.csv", raw_sites=len(files), delta_vs_735=len(ids)-735,
                         graph="CW increasing and ACW decreasing chainage within 8 km, isolated sites to "
                               "nearest site, Gaussian great-circle weights with sigma 2 km"))
    val = pd.date_range("2024-02-12", "2024-03-04", inclusive="left", freq="15min")
    _write_validation(splits_root, M25, val, _webtris_window(files, ids, val))


def pems(data_root, splits_root, panels):
    columns = ["ID", "Type", "Fwy", "Dir", "Abs_PM", "Latitude", "Longitude"]
    inventory = pd.read_csv(data_root / "pems/d04_text_meta_2026_04_08.txt", sep="\t", usecols=columns)
    valid = ((inventory.Type == "ML") & inventory.Dir.isin(["N", "S", "E", "W"]) &
             inventory.Latitude.between(-90, 90) & inventory.Longitude.between(-180, 180) &
             (inventory.Fwy > 0) & np.isfinite(inventory.Abs_PM) & inventory.ID.notna())
    sites = inventory[valid].sort_values("ID")
    sites["ID"] = sites.ID.astype(np.int64)
    train = pd.date_range("2026-04-13", "2026-04-27", inclusive="left", freq="5min")
    pub, obs = _pems_window(sites.ID, train, data_root)
    # Both tiers use the same cohort, including sites with no observed-only training support.
    keep = eligible(pub, .90)
    sites = sites[keep]
    graph = pems_graph(sites)
    coords = sites[["Latitude", "Longitude"]].to_numpy()
    for panel, y, quality in ((ASPUB, pub, "finite published flow"),
                              (OBS100, obs, "finite flow with pct_observed == 100 and samples > 0")):
        if panel not in panels:
            continue
        _write_training(splits_root, panel, sites.ID, coords, graph, train, y[:, keep],
                        dict(source="PeMS D4 " + quality, variable="total_flow",
                             inventory="d04_text_meta_2026_04_08.txt", inventory_ml=int(valid.sum()),
                             membership="Apr 13-26, published coverage >= 0.90 and published std > 1e-12",
                             graph="Consecutive freeway-direction stations by absolute postmile, N/E increasing "
                                   "and S/W decreasing, ID ties ascending. Bidirectional cross-freeway "
                                   "proximity within 2 km. Gaussian great-circle weights with sigma 2 km"))
    del pub, obs, y
    val = pd.date_range("2026-04-27", "2026-05-04", inclusive="left", freq="5min")
    pub, obs = _pems_window(sites.ID, val, data_root)
    for panel, y in ((ASPUB, pub), (OBS100, obs)):
        if panel in panels:
            _write_validation(splits_root, panel, val, y)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=DATA)
    parser.add_argument("--splits-root", type=Path, default=SPLITS)
    parser.add_argument("--panels", type=parse_panels, default=list(PHASE2A),
                        help="Comma-separated subset of " + ", ".join(PHASE2A))
    parser.add_argument("--manifest-path", type=Path, help="Default: <splits-root>/manifest_phase2a.json")
    args = parser.parse_args(argv)
    path = phase2a_manifest(args.splits_root, args.manifest_path)
    manifest = load(path) if path.exists() else {"sha256": {}}
    if "round2_audits_sha256" in manifest or path.resolve() == (SPLITS / "manifest.json").resolve():
        parser.error("Choose a separate Phase 2A manifest to preserve the Round 2 split inventory.")
    start = perf_counter()
    timings = {}
    if M25 in args.panels:
        webtris(args.data_root, args.splits_root)
        timings["webtris_seconds"] = perf_counter() - start
    if ASPUB in args.panels or OBS100 in args.panels:
        before = perf_counter()
        pems(args.data_root, args.splits_root, args.panels)
        timings["pems_seconds"] = perf_counter() - before
    for panel in args.panels:
        for name in ("meta.npz", "train.npz", "val.npz"):
            key = f"{panel}/{name}"
            manifest["sha256"][key] = digest(args.splits_root / key)
    path.parent.mkdir(parents=True, exist_ok=True)
    write(path, manifest)
    receipt = dict(panels=args.panels, **timings, seconds=perf_counter()-start,
                   peak_rss_mb=peak_rss_mb(), manifest_path=str(path))
    write(args.splits_root / "phase2a_materialization.json", receipt)
    print(receipt)


if __name__ == "__main__":
    main()
