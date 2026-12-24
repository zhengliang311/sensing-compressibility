"""Build Stage 3A development splits from local HPC inputs. No scheduler or network access."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import zipfile

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))

from scripts.v2.audit_hpc_aliases_and_exposure import CACHE_SPECS, _Buffer, _StaticCache
from scripts.v2.materialize_dev_splits import write_meta
from scripts.v2.materialize_phase2a_canaries import _webtris_window, eligible, pems_graph
from sensingcompress.graphs import freeway_topology, physical_distance_knn
from sensingcompress.v2 import exposure_ledger, receipts
from sensingcompress.v2.data_loading import fit_window


# First included time, validation start, first excluded time, cadence, locked slots.
AIR = ("2018-01-01", "2022-01-01", "2023-01-01", "h", 17544)
CALENDARS = {
    "pems": ("2026-04-13", "2026-04-27", "2026-05-04", "5min", 2016),
    "webtris": ("2024-01-01", "2024-02-12", "2024-03-04", "15min", 2016),
    "epa": AIR, "eea": AIR,
    "tamu": ("2016-01-01", "2016-07-01", "2016-10-01", "h", 2208),
    "simbench": ("2016-01-01", "2016-07-01", "2016-10-01", "15min", 8832),
}
POWER_SIZES = {
    "tamu_load_N1125": 1125, "tamu_voltage_N2000": 2000, "tamu_voltage_N10000": 10000,
    "simbench_L0": 1942, "simbench_L1": 5479, "simbench_L2": 10458,
}
PEMS_META = {4: "2026_04_08", 5: "2026_03_27", 6: "2024_10_30", 7: "2023_12_22"}


def _calendar(family):
    start, split, stop, step, _ = CALENDARS[family]
    dates = pd.date_range(start, stop, inclusive="left", freq=step)
    return dates, dates.get_loc(pd.Timestamp(split))


def _ns(dates):
    return dates.to_numpy(dtype="datetime64[ns]").view(np.int64)


def _training(frame, cutoff, graph_builder, coverage, max_gap):
    train = frame.loc[:cutoff]
    y = train.to_numpy()
    if coverage is None:  # Fixed electrical network, including constant buses.
        indices = np.arange(y.shape[1])
    elif max_gap is None:
        indices = np.flatnonzero(eligible(y, coverage))
    else:
        observed = np.isfinite(y)
        indices = np.flatnonzero(observed.mean(0) >= coverage)
        # Include missing runs at both ends of the training calendar.
        indices = np.array([j for j in indices if
                            np.diff(np.r_[-1, np.flatnonzero(observed[:, j]), len(y)]).max()
                            <= max_gap + 1], dtype=int)
    if not len(indices):
        raise ValueError("No eligible training sites")
    graph = csr_matrix(graph_builder(indices))
    if graph.shape != (len(indices), len(indices)):
        raise ValueError("Physical graph and site registry disagree")
    return indices, train.index, y if len(indices) == y.shape[1] else y[:, indices], graph


def verify_panel_builder_invariance(frame, cutoff_ts, site_ids, graph_builder, *,
                                    coverage=.9, max_gap=None):
    """Perturb development rows after the last training timestamp and rebuild the panel."""
    def build(raw, cutoff):
        idx, times, y, graph = _training(raw, cutoff, graph_builder, coverage, max_gap)
        mask = np.isfinite(y)
        filled, mu, sd = fit_window(y, mask)
        filled -= mu
        filled /= sd
        # The original PeMS audit used observed means. Causal filling can
        # change the fitted mean, so retain both artifacts independently.
        counts = mask.sum(axis=0)
        means = np.sum(y, where=mask, axis=0, dtype=float) / counts.clip(min=1)
        means[counts == 0] = np.nan
        sym = graph.maximum(graph.T).tocsr()
        sym.setdiag(0)
        sym.eliminate_zeros()
        return dict(eligible_sites=np.asarray(site_ids, str)[idx], dates_train_ns=_ns(times),
                    train_means=means, mask_train=mask, Y_train=filled, mu=mu, sd=sd,
                    W_phys=sym, W_phys_directed=graph)

    return exposure_ledger.verify_future_row_invariance(build, frame, cutoff_ts)


def _panel(out_root, panel, family, values, site_ids, coords, graph_builder, *,
           domain, unit, ladder_id, parent_group, variable, verify,
           coverage=.9, max_gap=None, **details):
    dates, cut = _calendar(family)
    if values.shape != (len(dates), len(site_ids)):
        raise ValueError(f"{panel}: unexpected development matrix shape")
    frame = pd.DataFrame(values, index=dates, copy=False)
    cutoff = dates[cut - 1]
    check = None
    if verify:
        check = verify_panel_builder_invariance(frame, cutoff, site_ids, graph_builder,
                                                coverage=coverage, max_gap=max_gap)
    idx, times, train, graph = _training(frame, cutoff, graph_builder, coverage, max_gap)
    val = values[cut:, idx]
    metadata = dict(panel_id=panel, dataset=family, variable=variable, ladder_id=ladder_id,
                    parent_group=parent_group, unit=unit, n_sites=len(idx), n_candidates=len(site_ids),
                    min_train_coverage=coverage, max_gap_hours=max_gap,
                    exposure_status="DEV_EXPOSED" if family == "epa" else "DEV_ONLY",
                    train_date_range=[str(times[0].date()), str(times[-1].date())],
                    val_date_range=[str(dates[cut].date()), str(dates[-1].date())],
                    sampling=CALENDARS[family][3], sealed_windows_untouched=True,
                    future_row_invariance=check, **details)
    folder = out_root / panel
    folder.mkdir(parents=True, exist_ok=True)
    write_meta(folder / "meta.npz", graph, np.asarray(site_ids)[idx], domain=domain,
               unit=unit, nonnegative=True, n_test_locked=CALENDARS[family][-1],
               metadata=metadata, coords=None if coords is None else coords[idx])
    np.savez(folder / "train.npz", Y_train_raw=train, mask_train=np.isfinite(train),
             dates_train_ns=_ns(times))
    np.savez(folder / "val.npz", Y_val_raw=val, mask_val=np.isfinite(val),
             dates_val_ns=_ns(dates[cut:]))
    print(f"{panel}: {len(idx)} sites, {cut} training and {len(val)} validation slots", flush=True)
    return metadata


def _pems_files(root, district):
    dates, _ = _calendar("pems")
    paths = {}
    for day in dates[::288]:
        stem = f"d{district:02d}_text_station_5min_{day:%Y_%m_%d}.txt"
        for name in (stem + ".gz", stem):
            if (root / name).is_file():
                paths[day] = root / name
                break
    return paths


def _pems_inventory(meta):
    return pd.read_csv(meta, sep="\t", usecols=["ID", "Type", "Fwy", "Dir", "Abs_PM",
                                               "Latitude", "Longitude"])


def _pems_district(root, district, files, pandas3_python):
    dates, _ = _calendar("pems")
    meta = root / f"d{district:02d}_text_meta_{PEMS_META[district]}.txt"
    s = _external_axes(meta, pandas3_python)[0] if pandas3_python else _pems_inventory(meta)
    s = s[(s.Type == "ML") & s.Dir.isin(["N", "S", "E", "W"]) & (s.Fwy > 0) &
          s.Latitude.between(-90, 90) & s.Longitude.between(-180, 180) &
          np.isfinite(s.Abs_PM) & s.ID.notna()].sort_values("ID")
    s["ID"] = s.ID.astype(np.int64)
    stations = pd.Index(s.ID)
    y = np.full((len(dates), len(s)), np.nan)
    for i in range(0, len(dates), 288):
        day = dates[i]
        rows = pd.read_csv(files[day], header=None, usecols=[0, 1, 9])
        cols = stations.get_indexer(rows[1])
        keep = cols >= 0
        cols = cols[keep]
        slots = dates[i:i+288]
        t = slots.strftime("%m/%d/%Y %H:%M:%S").get_indexer(rows.loc[keep, 0])
        if (t < 0).any():
            t = slots.get_indexer(pd.to_datetime(rows.loc[keep, 0], format="mixed"))
        if (t < 0).any() or np.bincount(t * len(s) + cols).max(initial=0) > 1:
            raise ValueError(f"Invalid PeMS station-time pairs on {day.date()}")
        y[i + t, cols] = rows.loc[keep, 9]
    return s, y


def pems(work_root, out_root, verify, pandas3_python=None):
    roots = [work_root / f"sensing-compressibility-{name}/data/pems"
             for name in ("v2", "node007")]
    roots.append(work_root / "data/pems")
    sources = {}
    for d in PEMS_META:
        for root in roots:
            files = _pems_files(root, d)
            if len(files) == 21:
                sources[d] = (root, d, files, pandas3_python)
                break
    if 4 not in sources:
        raise FileNotFoundError("Missing PeMS D4 development days")

    def build(name, sites, values):
        return _panel(out_root, name, "pems", values, ["pems::" + str(i) for i in sites.ID],
                      sites[["Latitude", "Longitude"]].to_numpy(float),
                      lambda idx: pems_graph(sites.iloc[idx]), domain="traffic", unit="veh/5min",
                      ladder_id="F1_pems_flow", parent_group="pems", variable="total_flow",
                      verify=verify, source="PeMS published 5-minute mainline flow")

    sites, y = _pems_district(*sources[4])
    fwy = (sites.Fwy == 101).to_numpy()
    l0, l1, l2 = "pems_d4_fwy101_L0", "pems_d4_all_mainline_L1", "pems_04050607_mainline_L2"
    panels = {l0: build(l0, sites[fwy], y[:, fwy]), l1: build(l1, sites, y)}
    missing = [d for d in PEMS_META if d not in sources]
    if missing:
        panels[l2] = dict(status="missing_raw_districts_" + "_".join(f"d{d}" for d in missing),
                          sealed_windows_untouched=True)
    else:
        parts = [(sites, y)] + [_pems_district(*sources[d]) for d in (5, 6, 7)]
        panels[l2] = build(l2, pd.concat([s for s, _ in parts]), np.hstack([v for _, v in parts]))
    return panels


def _export_axes(path):
    """Pandas 3 subprocess entry point. Use the raw static TSV for PeMS."""
    path = Path(path)
    if path.suffix == ".txt":
        coords, times = _pems_inventory(path), []
    else:
        with path.open("rb", buffering=0) as stream:
            reader = _StaticCache(stream)
            cache = reader.load()
            coords = reader._resolve(cache["coords"])
            times = _ns(pd.DatetimeIndex(reader._resolve(cache["dates"]))).tolist()
    print(json.dumps([json.loads(coords.to_json(orient="split", double_precision=15)), times]))


def _external_axes(path, python):
    code = ("import sys; from scripts.v2.materialize_stage3a_hpc import _export_axes; "
            "_export_axes(sys.argv[1])")
    result = subprocess.run([str(python), "-B", "-c", code, str(path.resolve())],
                            cwd=ROOT, check=True, stdout=subprocess.PIPE, encoding="utf-8")
    axes, times = json.loads(result.stdout)
    return pd.DataFrame(**axes), pd.DatetimeIndex(np.asarray(times, dtype="datetime64[ns]"))


def _axes(reader, cache, path, pandas3_python):
    try:
        return reader._resolve(cache["coords"]), pd.DatetimeIndex(reader._resolve(cache["dates"]))
    except TypeError as exc:
        if "StringDtype" not in str(exc) or not pandas3_python:
            raise
        return _external_axes(path, pandas3_python)


def _prefix(reader, signal, shape, stop):
    """Read a time prefix directly in native ndarray order, bypassing pickle frames."""
    if signal.factory.__name__ == "_frombuffer":  # NumPy protocol 5
        buf, dtype, actual, order = signal.args
    elif signal.factory.__name__ == "_reconstruct":  # protocol 4
        _, actual, dtype, fortran, buf = signal.state
        order = "F" if fortran else "C"
    else:
        raise ValueError("Cannot isolate the raw measurement buffer")
    dt = reader._resolve(dtype)
    if (actual != shape or order not in ("F", "C") or not isinstance(buf, _Buffer)
            or dt.kind != "f" or buf.size != shape[0] * shape[1] * dt.itemsize):
        raise ValueError("Raw signal layout disagrees with the static axes")
    y = np.empty((stop, shape[1]), dtype=dt, order=order)
    # In column-major storage each station has its own sealed suffix.
    blocks = y.T if order == "F" else (y,)
    for j, block in enumerate(blocks):
        reader.stream.seek(buf.offset + j * shape[0] * dt.itemsize)
        # A C-contiguous SimBench L2 prefix exceeds Linux's single-read limit.
        remaining = memoryview(block).cast("B")
        while remaining:
            n = reader.stream.readinto(remaining)
            if not n:
                raise ValueError("Incomplete development signal")
            remaining = remaining[n:]
    return y


def read_cache(path, family, pandas3_python=None):
    """Validate calendar before touching X_raw. Never resolve X, totals or fitted graphs."""
    if family not in ("webtris", "tamu", "simbench"):
        raise ValueError("Only WebTRIS and electrical caches have a supported raw prefix")
    expected, _ = _calendar(family)
    with path.open("rb", buffering=0) as stream:
        reader = _StaticCache(stream)
        cache = reader.load()
        sites, dates = _axes(reader, cache, path, pandas3_python)
        if not np.array_equal(_ns(dates[:len(expected)]), _ns(expected)):
            raise ValueError(f"{family}: missing or misaligned development calendar")
        meta = cache["meta"]
        if "bus_ids" in cache:
            ids = reader._resolve(cache["bus_ids"])
            if "bus_id" in sites and not np.array_equal(sites.bus_id, ids):
                raise ValueError("Inconsistent bus ordering")
            sites["bus_id"] = ids
        graph = None if family == "webtris" else reader._resolve(cache["W_road"])
        y = _prefix(reader, cache["X_raw"], (len(dates), len(sites)), len(expected))
    return y, expected, sites, graph, meta


def restore_volume(values, meta):
    """Decode uncentered WebTRIS intervals, rejecting contradictory or ambiguous units."""
    if meta.get("sampling", "15min") != "15min" or meta.get("metric", "total_volume") != "total_volume":
        raise ValueError("Expected 15min total_volume")
    if np.any(values < 0) or np.isinf(values).any():
        raise ValueError("WebTRIS volumes must be nonnegative")
    signal = meta.get("signal")
    logged = meta.get("log1p")
    if signal is not None:
        if signal not in ("log1p(total_volume)", "total_volume"):
            raise ValueError("Unknown WebTRIS signal")
        declared = signal == "log1p(total_volume)"
        if logged is not None and logged != declared:
            raise ValueError("Contradictory log1p metadata")
        logged = declared
    if logged is None:
        # Counts, including sums of duplicate reports, should be integers.
        train = values[:_calendar("webtris")[1]]
        sample = train[np.isfinite(train) & (train > 0)][:10000]
        if not len(sample):
            raise ValueError("Cannot identify volume scale")
        logged = not np.allclose(sample, np.rint(sample), rtol=0, atol=1e-6)
        if logged and (sample.max() > 20 or not np.allclose(np.expm1(sample),
                                                            np.rint(np.expm1(sample)), atol=1e-6)):
            raise ValueError("Ambiguous volume scale")
    if logged and np.nanmax(values) > 20:
        raise ValueError("WebTRIS range incompatible with log1p vehicle counts")
    return (np.expm1(values) if logged else values), bool(logged)


def _webtris_graph(sites):
    if {"route", "direction", "chain_pos"} <= set(sites):
        chainage = sites.chain_pos.fillna(sites.index.to_series())
        return freeway_topology(sites.route.fillna(""), sites.direction.fillna(""),
                                chainage, k=8, sigma_pm=10.)
    return physical_distance_knn(sites.latitude, sites.longitude, k=8, sigma_km=10.)


def webtris(panel, path, out_root, verify, pandas3_python):
    raw, dates, sites, _, meta = read_cache(path, "webtris", pandas3_python)
    values, logged = restore_volume(raw, meta)
    source = "X_raw"
    if "min_completeness" in meta:
        # webtris_12week_cache preselects sites and interpolates both ways.
        # Recover the original cohort and missing cells from date-gated reports.
        scope = panel.removeprefix("webtris_")
        folder = path.parents[1] / "webtris"
        root = folder / "raw" / scope / "20240101_20240324"
        files = {p.name.split("_")[1]: p for p in root.glob("site_*_20240101_20240324.csv.gz")}
        if not files:
            raise FileNotFoundError(f"{root}: interpolated cache needs raw WebTRIS observation masks")
        inventory = pd.read_csv(folder / "webtris_sites.csv", dtype={"site_id": str})
        ids = sorted(files)
        observed = _webtris_window(files, ids, dates)
        positions = pd.Index(ids).get_indexer(sites.site_id.astype(str))
        for j, pos in enumerate(positions):
            if pos < 0:
                raise ValueError("Missing raw report for cached WebTRIS site")
            valid = np.isfinite(observed[:, pos])
            if not np.allclose(values[valid, j], observed[valid, pos], rtol=1e-8, atol=1e-7):
                raise ValueError("WebTRIS cache and observed volumes disagree")
        if np.any(observed < 0):
            raise ValueError("Negative raw WebTRIS volume")
        sites = inventory.set_index("site_id", drop=False).loc[ids].reset_index(drop=True)
        values, source = observed, "raw reports, duplicate finite volumes summed"
    return _panel(out_root, panel, "webtris", values, ["webtris::" + str(i) for i in sites.site_id],
                  sites[["latitude", "longitude"]].to_numpy(float),
                  lambda idx: _webtris_graph(sites.iloc[idx]), domain="traffic", unit="veh/15min",
                  ladder_id="F2_webtris_volume", parent_group="webtris", variable="vehicle_count",
                  source=source, restored_from_log1p=logged, verify=verify)


def power(panel, path, out_root, verify=True, pandas3_python=None):
    family = panel.split("_")[0]
    y, _, sites, graph, meta = read_cache(path, family, pandas3_python)
    sim = family == "simbench"
    load = panel == "tamu_load_N1125"
    unit = "MW" if load else "pu"
    signal = "voltage_vm_pu" if sim else ("load_mw" if load else "voltage_pu")
    if meta.get("signal") != signal or meta.get("unit", unit) != unit:
        raise ValueError(f"{panel} requires {signal} in {unit}")
    n = POWER_SIZES[panel]
    if len(sites) != n or graph.shape != (n, n):
        raise ValueError(f"{panel} requires {n} buses and the corresponding physical graph")
    buses = sites.bus_id if "bus_id" in sites else sites.index
    if pd.isna(buses).any() or (isinstance(buses, pd.RangeIndex) and buses.name is None):
        raise ValueError("Unresolved bus registry")
    ids = [f"{panel}::bus_{i}" for i in buses]
    coords = sites[["lat", "lon"]].to_numpy(float) if {"lat", "lon"} <= set(sites) else None
    ladder = "F6_simbench_voltage_pu" if sim else ("F5_tamu_load_MW" if load else "F5_tamu_voltage_pu")
    return _panel(out_root, panel, family, y, ids, coords, lambda idx: graph,
                  domain="power", unit=unit, ladder_id=ladder, variable=signal, coverage=None,
                  parent_group="simbench_synthetic_eu" if sim else "tamu_synthetic_us",
                  source=path.name, ladder_complete=sim, verify=verify)


def _add_hourly(series, key, length, positions, values):
    if key not in series:
        series[key] = np.zeros(length), np.zeros(length, dtype=np.uint16)
    sums, counts = series[key]
    np.add.at(sums, positions, values)
    np.add.at(counts, positions, 1)


def _epa(root):
    dates, cut = _calendar("epa")
    series, sites = {}, {}
    cols = ["State Code", "County Code", "Site Num", "Date GMT", "Time GMT", "Parameter Code",
            "Sample Measurement", "Latitude", "Longitude"]
    for year in range(2018, 2023):
        path = root / "hourly_pm25_2018_2024" / "raw" / f"hourly_88101_{year}.zip"
        with pd.read_csv(path, usecols=cols, chunksize=250000, dtype={c: str for c in cols[:3]}) as chunks:
            for rows in chunks:
                dt = pd.to_datetime(rows["Date GMT"] + " " + rows["Time GMT"], errors="coerce")
                pos = dates.get_indexer(dt)
                value = pd.to_numeric(rows["Sample Measurement"], errors="coerce")
                valid = (pos >= 0) & (rows["Parameter Code"] == 88101) & np.isfinite(value)
                rows = rows.loc[valid].copy()
                rows["slot"], rows["value"] = pos[valid], value[valid]
                station = (rows["State Code"].str.zfill(2) + "-" + rows["County Code"].str.zfill(3)
                           + "-" + rows["Site Num"].str.zfill(4))
                for key, group in rows.groupby(station, sort=False):
                    _add_hourly(series, key, len(dates), group.slot.to_numpy(), group.value.to_numpy())
                    if key not in sites:
                        train = group.loc[group.slot < cut, ["Latitude", "Longitude"]].dropna()
                        if not train.empty:
                            sites[key] = (key[:2], *train.iloc[0].to_numpy(float))
    return sites, series


def _eea_prefix(path, slots):
    # The producer saves a UTC-hour grid starting in 2018 and two scalar
    # full-history statistics. Read neither the statistics nor the suffix.
    with zipfile.ZipFile(path) as archive, archive.open("values.npy") as stream:
        stream.MIN_READ_SIZE = 1  # Do not inflate a block past the requested prefix.
        if np.lib.format.read_magic(stream) != (1, 0):
            raise ValueError("Unexpected EEA series header")
        shape, _, dtype = np.lib.format.read_array_header_1_0(stream)
        if shape not in ((len(slots),), (61368,)) or dtype.kind != "f":
            raise ValueError(f"{path}: unexpected EEA hourly grid")
        # The original producer uses a fixed 2018 origin even for annual manifests.
        stop = int(slots[-1]) + 1 if shape == (61368,) else len(slots)
        values = np.frombuffer(stream.read(stop * dtype.itemsize), dtype=dtype, count=stop)
        return values[-len(slots):]


def _eea(root):
    dates, cut = _calendar("eea")
    series, sites = {}, {}
    template = "eea_hourly_pm25_europe_L2_{}_{}_series_manifest.csv"
    manifests = root / "metadata"
    # Prefer a development-only export. Legacy NPZs use the same fixed origin.
    ranges = [(year, year) for year in range(2018, 2023)]
    if (manifests / template.format(2018, 2022)).is_file():
        ranges = [(2018, 2022)]
    elif not (manifests / template.format(2018, 2018)).is_file():
        ranges = [(2018, 2024)]
    fields = {"CountryCode", "AirPollutantCode", "AirQualityStationEoICode", "AirQualityStation",
              "SamplingPoint", "Latitude", "Longitude", "series_path", "series_status"}
    for start, end in ranges:
        manifest = manifests / template.format(start, end)
        rows = pd.read_csv(manifest, usecols=fields.__contains__, dtype=str, keep_default_na=False)
        slots = np.flatnonzero((dates.year >= start) & (dates.year <= end))
        for row in rows.drop_duplicates("series_path").to_dict("records"):
            if row["series_status"] not in ("built", "cached") or row["AirPollutantCode"] != "6001":
                continue
            path = Path(row["series_path"])
            if (any(part in {"2023", "2024", "2023_2024"} for part in path.parts)
                    or re.search(r"(?<!\d)202[34](?!\d)", path.name)):
                continue
            if not path.is_absolute():
                path = root.parents[1] / path
            key = (row.get("AirQualityStationEoICode") or row.get("AirQualityStation")
                   or row["SamplingPoint"]).strip()
            if not key or not row["Latitude"] or not row["Longitude"]:
                continue
            values = _eea_prefix(path, slots)
            valid = np.isfinite(values)
            _add_hourly(series, key, len(dates), slots[valid], values[valid])
            if np.any(valid & (slots < cut)):
                sites.setdefault(key, (row["CountryCode"], float(row["Latitude"]), float(row["Longitude"])))
    return sites, series


def air(family, root, out_root, verify):
    if family == "epa":
        sites, series = _epa(root)
        scopes = {"epa_ca_L0": ("06",), "epa_west_us_L1": ("06", "41", "53", "32", "04"),
                  "epa_us_L2": None}
        ladder, sigma = "F3_epa_pm25", 300.
    else:
        sites, series = _eea(root)
        scopes = {"eea_germany_L0": ("DE",), "eea_west_central_eu_L1": ("DE", "FR", "BE", "NL", "LU"),
                  "eea_europe_L2": None}
        ladder, sigma = "F4_eea_pm25", 50.
    for sums, counts in series.values():
        np.divide(sums, counts, out=sums, where=counts > 0)
        sums[counts == 0] = np.nan
    panels = {}
    for panel, region in scopes.items():
        keys = sorted(k for k, (code, lat, lon) in sites.items()
                      if (region is None or code in region) and np.isfinite([lat, lon]).all())
        if not keys:
            raise ValueError(f"{panel}: no training coordinates")
        coords = np.array([sites[k][1:] for k in keys])
        values = np.column_stack([series[k][0] for k in keys])
        panels[panel] = _panel(
            out_root, panel, family, values, [f"{family}::{k}" for k in keys], coords,
            lambda idx: physical_distance_knn(*coords[idx].T, k=8, sigma_km=sigma),
            domain="air", unit="ug/m3", ladder_id=ladder, parent_group=family,
            variable="pm25_concentration", coverage=.5, max_gap=720, verify=verify,
            parameter="88101" if family == "epa" else "6001",
            aggregation="site_mean" if family == "epa" else "station_mean",
            time_basis="UTC", locked_exposure_status="SEALED_ELIGIBLE")
    return panels


def _materialize(args, family):
    work, out, verify = args.work_root, args.out_root, args.verify_invariance
    if family == "pems":
        return pems(work, out, verify, args.pandas3_python)
    paths = {level: work / path for _, _, provider, level, path in CACHE_SPECS if provider == family}
    if family in ("epa", "eea"):
        return air(family, paths["L2"].parents[1] / family, out, verify)
    panels = {}
    for level, path in paths.items():
        if family == "webtris":
            panel = path.stem.removesuffix("_20240101_20240324")
            panels[panel] = webtris(panel, path, out, verify, args.pandas3_python)
        else:
            panel = ("simbench_" + level if family == "simbench" else
                     {"L0": "tamu_load_N1125", "L1": "tamu_voltage_N2000", "L2": "tamu_voltage_N10000"}[level])
            panels[panel] = power(panel, path, out, verify, args.pandas3_python)
    return panels


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", required=True, choices=[*CALENDARS, "all"])
    parser.add_argument("--work-root", type=Path, default=Path("/home/zhengliang01/scheduleurm_work"))
    parser.add_argument("--out-root", type=Path, required=True, help="Dedicated Stage 3A split directory")
    parser.add_argument("--pandas3-python", type=Path, help="Python with pandas 3.0.2 for static axes")
    parser.add_argument("--verify-invariance", action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args(argv)
    out = args.out_root
    path = out / "stage3a_hpc_manifest.json"
    if (out / "manifest.json").exists() and not path.exists():
        parser.error("Choose a dedicated Stage 3A directory to preserve existing splits")
    manifest = receipts.load(path) if path.exists() else dict(panels={}, sha256={}, sealed_windows_untouched=True)
    for family in (CALENDARS if args.family == "all" else [args.family]):
        panels = _materialize(args, family)
        manifest["panels"].update(panels)
        for panel, info in panels.items():
            for name in ("train.npz", "val.npz", "meta.npz"):
                key = f"{panel}/{name}"
                if "n_sites" in info:
                    manifest["sha256"][key] = receipts.digest(out / key)
                else:
                    manifest["sha256"].pop(key, None)
        receipts.write(out / "manifest.json", {"sha256": manifest["sha256"]})
        receipts.write(path, manifest)
        path.with_suffix(".sha256").write_text(receipts.digest(path) + "\n", encoding="ascii")


if __name__ == "__main__":
    main()
