"""Build Stage 3A development splits offline unless --fetch-webtris-dev is requested."""
from __future__ import annotations

import argparse
import csv
import gzip
import inspect
import io
import json
from pathlib import Path
import re
import subprocess
import sys
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit
import zipfile

import numpy as np
import pandas as pd
try:
    import requests
except ImportError:
    requests = None
from scipy.sparse import csr_matrix

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT))

from scripts.v2.audit_hpc_aliases_and_exposure import CACHE_SPECS, _Buffer, _StaticCache
from scripts.v2.materialize_dev_splits import _volumes, write_meta
from scripts.v2.materialize_phase2a_canaries import eligible, pems_graph
from scripts.v2.materialize_phase2b_canaries import _through
from sensingcompress.graphs import freeway_topology, physical_distance_knn
from sensingcompress.v2 import exposure_ledger, phase2a, receipts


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


def _station_id(provider, site, *, bus=False):
    local = str(site).strip().removeprefix(provider + "::").removeprefix(provider + ":")
    if bus:
        local = "bus_" + local.removeprefix("bus_")
    return f"{provider}::{local}"


def _extract_training(raw, cutoff):
    return raw.loc[:cutoff]


def _training(raw, cutoff, graph_builder, *, coverage, max_gap, graph_args, family,
              extract=_extract_training):
    train = extract(raw, cutoff)
    y = train.to_numpy()
    if coverage is None:  # Fixed electrical network, including constant buses.
        indices = np.arange(y.shape[1])
    elif family == "simbench":
        # Apply the producer's completeness criterion to Q1-Q2 only.
        indices = np.flatnonzero(np.isfinite(y).mean(0) >= coverage)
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
    graph = csr_matrix(graph_builder(train, indices, *graph_args))
    if graph.shape != (len(indices), len(indices)):
        raise ValueError("Physical graph and site registry disagree")
    return indices, train.index, y if len(indices) == y.shape[1] else y[:, indices], graph


def verify_panel_builder_invariance(frame, cutoff_ts, site_ids, graph_builder, *,
                                    coverage=.9, max_gap=None, graph_args=(), family=None,
                                    extract=_extract_training):
    """Rebuild from perturbed raw observations, including extraction and cohort selection.

    Pass static geography or topology explicitly in graph_args. A callback closing
    over the original observations could return the same contaminated graph twice.
    """
    for name, fn in (("W_phys", graph_builder), ("extraction", extract)):
        if (not inspect.isfunction(fn) or fn.__closure__ or fn.__defaults__ or fn.__kwdefaults__
                or any(not (inspect.ismodule(obj) or callable(obj))
                       for obj in inspect.getclosurevars(fn).globals.values())):
            raise AssertionError(f"{name} builder must use explicit inputs, without captured data")

    def build(raw, cutoff):
        idx, times, y, graph = _training(raw, cutoff, graph_builder, coverage=coverage,
                                         max_gap=max_gap, graph_args=graph_args,
                                         family=family, extract=extract)
        mask = np.isfinite(y)
        fit = phase2a._prefix(SimpleNamespace(y=y, mask=mask, nonnegative=True), len(y))
        sym = graph.maximum(graph.T).tocsr()
        sym.setdiag(0)
        sym.eliminate_zeros()
        return dict(eligible_sites=np.asarray(site_ids, str)[idx], dates_train_ns=_ns(times),
                    train_means=fit.mu, mask_train=mask, Y_train=fit.z, mu=fit.mu, sd=fit.sd,
                    W_phys=sym, W_phys_directed=graph)

    return exposure_ledger.verify_future_row_invariance(build, frame, cutoff_ts)


def _panel(out_root, panel, family, values, site_ids, coords, graph_builder, *,
           domain, unit, ladder_id, parent_group, variable, verify,
           coverage=.9, max_gap=None, graph_args=(), **details):
    dates, cut = _calendar(family)
    if values.shape != (len(dates), len(site_ids)):
        raise ValueError(f"{panel}: unexpected development matrix shape")
    provider = panel if domain == "power" else family
    site_ids = [_station_id(provider, s, bus=domain == "power") for s in site_ids]
    frame = pd.DataFrame(values, index=dates, copy=False)
    cutoff = dates[cut - 1]
    options = dict(coverage=coverage, max_gap=max_gap, graph_args=graph_args, family=family)
    check = None
    if verify:
        check = verify_panel_builder_invariance(frame, cutoff, site_ids, graph_builder, **options)
    idx, times, train, graph = _training(frame, cutoff, graph_builder, **options)
    val = values[cut:, idx]
    metadata = dict(panel_id=panel, dataset=family, variable=variable, ladder_id=ladder_id,
                    source=provider,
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
        return _panel(out_root, name, "pems", values, sites.ID,
                      sites[["Latitude", "Longitude"]].to_numpy(float),
                      lambda train, idx, s: pems_graph(s.iloc[idx]), graph_args=(sites,),
                      domain="traffic", unit="veh/5min",
                      ladder_id="F1_pems_flow", parent_group="pems", variable="total_flow",
                      verify=verify, input_source="PeMS published 5-minute mainline flow")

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


_EXTERNAL_AXES_CODE = r"""
import json, pickle, sys
from pathlib import Path
from typing import NamedTuple
import numpy as np
import pandas as pd

class _Buffer(NamedTuple):
    offset: int
    size: int
    mutable: bool

class _Deferred:
    def __init__(self, factory, args):
        self.factory, self.args, self.state = factory, args, None
    def __setstate__(self, state):
        self.state = state

class _StaticCache(pickle._Unpickler):
    dispatch = pickle._Unpickler.dispatch.copy()
    dispatch[pickle.FRAME[0]] = lambda self: self.read(8)
    def __init__(self, stream):
        super().__init__(stream)
        self.stream = stream
    def _buffer(self, width, mutable=False):
        size = int.from_bytes(self.read(width), "little")
        offset = self.stream.tell()
        self.stream.seek(size, 1)
        self.append(_Buffer(offset, size, mutable))
    dispatch[pickle.SHORT_BINBYTES[0]] = lambda self: self._buffer(1)
    dispatch[pickle.BINBYTES[0]] = lambda self: self._buffer(4)
    dispatch[pickle.BINBYTES8[0]] = lambda self: self._buffer(8)
    dispatch[pickle.BYTEARRAY8[0]] = lambda self: self._buffer(8, True)
    def _reduce(self):
        args = self.stack.pop()
        self.stack[-1] = _Deferred(self.stack[-1], args)
    def _newobj(self):
        args = self.stack.pop()
        cls = self.stack[-1]
        self.stack[-1] = _Deferred(cls.__new__, (cls, *args))
    dispatch[pickle.REDUCE[0]] = _reduce
    dispatch[pickle.NEWOBJ[0]] = _newobj
    def _resolve(self, value):
        if isinstance(value, _Buffer):
            self.stream.seek(value.offset)
            data = self.stream.read(value.size)
            return bytearray(data) if value.mutable else data
        if isinstance(value, _Deferred):
            obj = value.factory(*self._resolve(value.args))
            if value.state is not None:
                self.stack.extend((obj, self._resolve(value.state)))
                self.load_build()
                self.stack.pop()
            return obj
        if isinstance(value, (list, tuple)):
            return type(value)(self._resolve(item) for item in value)
        if isinstance(value, dict):
            return {k: self._resolve(v) for k, v in value.items()}
        return value

path = Path(sys.argv[1])
if path.suffix == ".txt":
    coords = pd.read_csv(path, sep="\t", usecols=["ID", "Type", "Fwy", "Dir", "Abs_PM", "Latitude", "Longitude"])
    times = []
else:
    with path.open("rb", buffering=0) as stream:
        reader = _StaticCache(stream)
        cache = reader.load()
        coords = reader._resolve(cache["coords"])
        times = pd.DatetimeIndex(reader._resolve(cache["dates"])).to_numpy(dtype="datetime64[ns]").view(np.int64).tolist()
print(json.dumps([json.loads(coords.to_json(orient="split", double_precision=15)), times]))
"""


def _external_axes(path, python):
    result = subprocess.run([str(python), "-B", "-c", _EXTERNAL_AXES_CODE, str(path.resolve())],
                            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")
    if result.returncode != 0:
        raise RuntimeError(f"pandas3 static-axis export failed (rc={result.returncode}): {result.stderr.strip()}")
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
    return _array_prefix(reader.stream, buf.offset, shape, dt, order, stop)


def _array_prefix(stream, offset, shape, dt, order, stop):
    y = np.empty((stop, shape[1]), dtype=dt, order=order)
    # In column-major storage each station has its own sealed suffix.
    blocks = y.T if order == "F" else (y,)
    for j, block in enumerate(blocks):
        stream.seek(offset + j * shape[0] * dt.itemsize)
        # A C-contiguous SimBench L2 prefix exceeds Linux's single-read limit.
        remaining = memoryview(block).cast("B")
        while remaining:
            n = stream.readinto(remaining)
            if not n:
                raise ValueError("Incomplete development signal")
            remaining = remaining[n:]
    return y


def _powerflow_checkpoint(path, meta):
    """Match the cache's network and run tag, including the producer's original layout."""
    scale = meta.get("scale_id", path.stem.partition("_15min_vm_pu_")[0])
    tag = meta.get("checkpoint_tag")
    if tag:
        name = f"{scale}_{tag}_powerflow_X.npy"
        for root in (path.parent, path.parent.parent / "simbench" / "checkpoints" / scale / tag):
            if (root / name).is_file():
                return root / name
    sibling = path.with_name(path.stem + "_powerflow_X.npy")
    if sibling.is_file():
        return sibling
    if not tag:
        matches = list(path.parent.glob(f"{scale}_*powerflow_X.npy"))
        if len(matches) > 1:
            raise ValueError(f"Ambiguous SimBench power-flow checkpoints for {scale}")
        if matches:
            return matches[0]
    return None


def _simbench_prefix(path, reader, cache, sites, shape, stop, meta):
    checkpoint = _powerflow_checkpoint(path, meta)
    if checkpoint is not None:
        with checkpoint.open("rb", buffering=0) as stream:
            if np.lib.format.read_magic(stream) != (1, 0):
                raise ValueError("Unexpected SimBench checkpoint header")
            actual, fortran, dt = np.lib.format.read_array_header_1_0(stream)
            # The producer stores every bus in network order before finite_filter.
            # A narrower cache cannot identify the omitted checkpoint columns.
            if actual != shape or dt.kind != "f":
                raise ValueError("SimBench checkpoint disagrees with the calendar or bus registry")
            meta["powerflow_checkpoint"] = checkpoint.name
            return _array_prefix(stream, stream.tell(), shape, dt, "F" if fortran else "C", stop)

    # A converged power flow can still yield NaNs. The annual finite_filter
    # both selects buses and interpolates across quarter boundaries.
    proof = dict(failed_powerflows=0, pre_filter_nonfinite_cells=0)
    if "pre_filter_n_buses" in meta:
        proof["pre_filter_n_buses"] = len(sites)
    if "pre_filter_dropped_buses" in meta or "pre_filter_n_buses" not in meta:
        proof["pre_filter_dropped_buses"] = 0
    for key, expected in proof.items():
        if type(meta.get(key)) is not int or meta[key] != expected:
            raise ValueError(f"SimBench X_raw requires integer {key}={expected} "
                             "or an unfilled power-flow checkpoint")
    in_service = None
    if "in_service" in sites:
        in_service = bool(sites.in_service.eq(True).fillna(False).all())
        if not in_service:
            raise ValueError("SimBench X_raw requires every retained bus to be in_service")
    y = _prefix(reader, cache["X_raw"], shape, stop)
    if not np.isfinite(y).all():
        raise ValueError("SimBench X_raw requires a finite Q1-Q3 prefix")
    meta["upstream_zero_interpolation_proof"] = dict(
        **proof, all_retained_in_service=in_service, q1_q3_all_finite=True)
    return y


def read_cache(path, family, pandas3_python=None):
    """Validate calendar before touching X_raw. Never resolve X, totals or fitted graphs."""
    if family not in ("webtris", "tamu", "simbench"):
        raise ValueError("Only WebTRIS and electrical caches have a supported raw prefix")
    expected, _ = _calendar(family)
    with path.open("rb", buffering=0) as stream:
        reader = _StaticCache(stream)
        cache = reader.load()
        meta = cache["meta"]
        if family == "webtris" and "min_completeness" in meta:
            # Neither the full-period cohort nor its interpolated values are inputs.
            return None, expected, None, None, meta
        sites, dates = _axes(reader, cache, path, pandas3_python)
        if not np.array_equal(_ns(dates[:len(expected)]), _ns(expected)):
            raise ValueError(f"{family}: missing or misaligned development calendar")
        if "bus_ids" in cache:
            ids = reader._resolve(cache["bus_ids"])
            if "bus_id" in sites and not np.array_equal(sites.bus_id, ids):
                raise ValueError("Inconsistent bus ordering")
            sites["bus_id"] = ids
        graph = None if family == "webtris" else reader._resolve(cache["W_road"])
        shape = (len(dates), len(sites))
        if family == "simbench":
            y = _simbench_prefix(path, reader, cache, sites, shape, len(expected), meta)
        else:
            y = _prefix(reader, cache["X_raw"], shape, len(expected))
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


WEBTRIS_DEV = "20240101_20240303"
WEBTRIS_START, WEBTRIS_END = "2024-01-01", "2024-03-03"
WEBTRIS_DAYS = {d.strftime("%Y-%m-%d"): 96 * i
                for i, d in enumerate(pd.date_range(WEBTRIS_START, WEBTRIS_END))}


def _webtris_manifest(root):
    path = root / "partition_manifest.json"
    if not path.is_file():
        return {}
    manifest = receipts.load(path)
    if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), dict):
        raise ValueError(f"Invalid WebTRIS partition manifest: {path}")
    return manifest["files"]


def _webtris_window(files, ids, dates):
    """Only accept development partitions. Even within them, inspect the date first."""
    if not dates.equals(_calendar("webtris")[0]):
        raise ValueError("Expected the WebTRIS development calendar")
    if not ids:
        raise ValueError("No WebTRIS development reports")
    root = files[ids[0]].parent
    manifest = _webtris_manifest(root) if any(files[s].suffix == ".gz" for s in ids) else {}
    # Gzip can inflate a whole block on the first read. Qualify the complete
    # partition against the fetcher's compressed-file digests before opening it.
    for site in ids:
        path = files[site]
        name = f"site_{site}_{WEBTRIS_DEV}.csv"
        if root.name != WEBTRIS_DEV or path.parent != root or path.name not in (name, name + ".gz"):
            raise ValueError(f"WebTRIS requires development-only {WEBTRIS_DEV} reports")
        if path.suffix == ".gz":
            entry = manifest.get(path.name)
            if (not isinstance(entry, dict) or entry.get("date_start") != WEBTRIS_START
                    or entry.get("date_end") != WEBTRIS_END
                    or entry.get("sealed_windows_excluded") is not True or not entry.get("sha256")):
                raise ValueError(f"Uncertified WebTRIS report {path.name} in partition_manifest.json")
            receipts.verify(path, entry["sha256"])
    offsets = {day.encode(): slot for day, slot in WEBTRIS_DAYS.items()}

    def rows(stream):
        # Reports may be paginated out of order. Never skip a late row by
        # consuming its remaining fields to advance to the next record.
        while first := _through(stream, b","):
            day = stream.read(10)
            if day not in offsets:
                raise ValueError(f"WebTRIS date {day!r} outside 2024-01-01 through 2024-03-03")
            yield bytes(first) + day + stream.readline()

    y = np.empty((len(dates), len(ids)), order="F")
    for j, site in enumerate(ids):
        path = files[site]
        with (gzip.open(path, "rb") if path.suffix == ".gz" else path.open("rb", buffering=0)) as stream:
            header = stream.readline().strip().split(b",")
            if (header[1:4:2] != [b"Report Date", b"Time Interval"]
                    or header[-2:] != [b"Total Volume", b"site_id"]):
                raise ValueError("Unexpected WebTRIS report format")
            y[:, j] = _volumes(rows(stream), str(site).encode(), offsets, len(dates))
    return y


def _fetch_webtris_report(site, path):
    """Reuse the bounded query for each page. Publish only after all pages validate."""
    if requests is None:
        raise RuntimeError("requests is required when --fetch-webtris-dev is enabled")
    url = "https://webtris.nationalhighways.co.uk/api/v1.0/reports/daily"
    params = dict(sites=site, start_date="01012024", end_date="03032024", page_size=10000)
    rows = []
    page = 1
    while True:
        response = requests.get(url, params=dict(params, page=page), timeout=120, allow_redirects=False)
        response.raise_for_status()
        if response.is_redirect:
            raise ValueError("Refusing WebTRIS redirect without verified development filters")
        payload = response.json()
        header = payload["Header"]
        if int(header.get("page", page)) != page:
            raise ValueError("Unexpected WebTRIS page number")
        for row in payload["Rows"]:
            day = str(row["Report Date"])[:10]
            if day not in WEBTRIS_DAYS:
                raise ValueError(f"WebTRIS date {day} outside 2024-01-01 through 2024-03-03")
            if str(row.get("Site ID", site)) != site:
                raise ValueError("WebTRIS report site mismatch")
            rows.append((site, day, row.get("Time Period Ending"), row["Time Interval"],
                         row.get("Avg Speed"), row["Total Volume"], site))
        link = next((item for item in header.get("links") or []
                     if item["rel"].lower() == "nextpage"), None)
        if link is None:
            break
        page += 1
        query = parse_qs(urlsplit(link.get("href", "")).query, keep_blank_values=True)
        expected = dict(params, page=page)
        if not payload["Rows"] or any(k.lower() in expected and v != [str(expected[k.lower()])]
                                      for k, v in query.items()):
            raise ValueError("WebTRIS pagination changed the page or development filters")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".gz.tmp")
    pd.DataFrame(rows, columns=["Site ID", "Report Date", "Time Period Ending", "Time Interval",
                                "Avg Speed", "Total Volume", "site_id"]).to_csv(
        tmp, index=False, compression="gzip")
    tmp.replace(path)
    return dict(sha256=receipts.digest(path), date_start=WEBTRIS_START, date_end=WEBTRIS_END,
                sealed_windows_excluded=True)


def webtris(panel, path, out_root, verify, pandas3_python, *, fetch_webtris_dev=False):
    raw, dates, sites, _, meta = read_cache(path, "webtris", pandas3_python)
    if "min_completeness" in meta:
        # webtris_12week_cache preselects sites and interpolates both ways.
        # Recover the cohort and missing cells independently of that cache.
        scope = panel.removeprefix("webtris_")
        folder = path.parents[1] / "webtris"
        root = folder / "raw" / scope / WEBTRIS_DEV
        files = {}
        for suffix in (".csv.gz", ".csv"):
            for report in root.glob(f"site_*_{WEBTRIS_DEV}{suffix}"):
                site = report.name.split("_")[1]
                if site in files:
                    raise ValueError(f"Duplicate WebTRIS development reports for site {site}")
                files[site] = report
        if not files and not fetch_webtris_dev:
            raise ValueError(f"WebTRIS requires development-only reports in {root}. "
                             "Mixed 12-week gzip reports are prohibited under the zero-touch "
                             "sealed-window policy. Use --fetch-webtris-dev on a networked host.")
        inventory = pd.read_csv(folder / "webtris_sites.csv", dtype={"site_id": str})
        if fetch_webtris_dev:
            from scripts.revision.webtris_12week_cache import select_sites

            manifest = _webtris_manifest(root)
            fetched = {}
            try:
                for site in select_sites(inventory, scope.split("_")[-1]).site_id:
                    if site not in files:
                        target = root / f"site_{site}_{WEBTRIS_DEV}.csv.gz"
                        fetched[target.name] = _fetch_webtris_report(site, target)
                        files[site] = target
            finally:
                # Preserve completed sites if a later page fails. Never certify
                # pre-existing files by inspecting their compressed bytes alone.
                if fetched:
                    tmp = root / "partition_manifest.json.tmp"
                    receipts.write(tmp, {"files": manifest | fetched})
                    tmp.replace(root / "partition_manifest.json")
        ids = sorted(files)
        values = _webtris_window(files, ids, dates)
        if np.any(values < 0):
            raise ValueError("Negative raw WebTRIS volume")
        sites = inventory.set_index("site_id", drop=False).loc[ids].reset_index(drop=True)
        source, logged = "development-only raw reports, duplicate finite volumes summed", False
    else:
        values, logged = restore_volume(raw, meta)
        source = "X_raw"
    return _panel(out_root, panel, "webtris", values, sites.site_id,
                  sites[["latitude", "longitude"]].to_numpy(float),
                  lambda train, idx, s: _webtris_graph(s.iloc[idx]), graph_args=(sites,),
                  domain="traffic", unit="veh/15min",
                  ladder_id="F2_webtris_volume", parent_group="webtris", variable="vehicle_count",
                  input_source=source, restored_from_log1p=logged, verify=verify)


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
    coverage, details = None, {}
    if sim:
        if "powerflow_checkpoint" in meta:
            coverage = float(meta.get("min_completeness", .95))
        else:
            details["upstream_zero_interpolation_proof"] = meta["upstream_zero_interpolation_proof"]
    coords = sites[["lat", "lon"]].to_numpy(float) if {"lat", "lon"} <= set(sites) else None
    ladder = "F6_simbench_voltage_pu" if sim else ("F5_tamu_load_MW" if load else "F5_tamu_voltage_pu")
    return _panel(out_root, panel, family, y, buses, coords,
                  lambda train, idx, g: g[idx][:, idx], graph_args=(csr_matrix(graph),),
                  domain="power", unit=unit, ladder_id=ladder, variable=signal, coverage=coverage,
                  parent_group="simbench_synthetic_eu" if sim else "tamu_synthetic_us",
                  input_source=meta.get("powerflow_checkpoint", path.name),
                  ladder_complete=sim, verify=verify, **details)


def _add_hourly(series, key, length, positions, values):
    if key not in series:
        series[key] = np.zeros(length), np.zeros(length, dtype=np.uint16)
    sums, counts = series[key]
    np.add.at(sums, positions, values)
    np.add.at(counts, positions, 1)


def _norm_col(name):
    return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")


def _epa_inputs(raw, days):
    """Qualify the entire compressed partition before opening any ZIP member."""
    manifest = raw / "epa_dev_manifest.json"
    cert = receipts.load(manifest) if manifest.is_file() else {"files": {}}
    if not isinstance(cert, dict) or not isinstance(cert.get("files"), dict):
        raise ValueError(f"Invalid EPA development manifest: {manifest}")
    paths = []
    for year in range(2018, 2023):
        path = raw / f"hourly_88101_{year}.zip"
        entry = cert["files"].get(path.name)
        plain = path.with_suffix(".csv")
        if plain.is_file() and (entry is None or not path.is_file()):
            paths.append(plain)
            continue
        if (not isinstance(entry, dict) or entry.get("sealed_windows_excluded") is not True
                or entry.get("date_gmt_start") not in days or entry.get("date_gmt_end") not in days
                or entry["date_gmt_start"] > entry["date_gmt_end"] or not entry.get("sha256")):
            raise ValueError(f"Uncertified EPA archive {path.name} in epa_dev_manifest.json")
        receipts.verify(path, entry["sha256"])
        paths.append(path)
    return paths


def _epa_plain_rows(stream, columns, days):
    """Consume the two GMT fields before reading the rest of each AirData row."""
    day, hour = columns.index("date_gmt"), columns.index("time_gmt")
    if max(day, hour) >= columns.index("sample_measurement"):
        raise ValueError("EPA CSV requires GMT fields before sample_measurement")
    hours = {f"{h:02d}:00{suffix}".encode() for h in range(24) for suffix in ("", ":00")}
    while first := stream.read(1):
        prefix = bytearray()
        for i in range(max(day, hour) + 1):
            char = first if i == 0 else stream.read(1)
            field = bytearray()
            quoted = False
            while quoted or char != b",":
                if char in (b"", b"\r", b"\n"):
                    raise ValueError("Incomplete EPA GMT fields")
                if char == b'"':
                    quoted = not quoted
                elif i == day or i == hour:
                    field += char
                    # Stop on the last ISO date byte, even before the next delimiter.
                    if i == day and len(field) == 10 and field.decode("ascii") not in days:
                        raise ValueError(f"EPA date {field.decode('ascii')} outside development GMT calendar")
                prefix += char
                char = stream.read(1)
            if i == hour and bytes(field) not in hours:
                raise ValueError("Invalid EPA GMT hour")
            if i == day and len(field) != 10:
                raise ValueError("Invalid EPA GMT date")
            prefix += char
        yield prefix + stream.readline()


def _epa_chunks(path, want, days):
    options = dict(usecols=lambda c: _norm_col(c) in want, dtype=str)
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as archive:
            csv_members = [m for m in archive.namelist()
                           if not m.endswith("/") and m.lower().endswith(".csv")]
            if len(csv_members) != 1:
                raise ValueError(f"{path}: expected 1 CSV member, found {csv_members}")
            with archive.open(csv_members[0]) as raw_csv, pd.read_csv(
                raw_csv, chunksize=250000, **options
            ) as chunks:
                yield from chunks
        return
    with path.open("rb", buffering=0) as stream:
        header = stream.readline()
        columns = [_norm_col(c) for c in next(csv.reader([header.decode("utf-8-sig")]))]
        block = bytearray(header)
        for n, line in enumerate(_epa_plain_rows(stream, columns, days), 1):
            block += line
            if n % 250000 == 0:
                yield pd.read_csv(io.BytesIO(block), **options)
                block = bytearray(header)
        if len(block) > len(header):
            yield pd.read_csv(io.BytesIO(block), **options)


def _epa(root):
    dates, cut = _calendar("epa")
    days = set(dates[::24].strftime("%Y-%m-%d"))
    series, sites = {}, {}
    want = {"state_code", "county_code", "site_num", "date_gmt", "time_gmt",
            "parameter_code", "sample_measurement", "latitude", "longitude"}
    for path in _epa_inputs(root / "hourly_pm25_2018_2024" / "raw", days):
        for rows in _epa_chunks(path, want, days):
            rows = rows.rename(columns={c: _norm_col(c) for c in rows.columns})
            if not want <= set(rows.columns):
                raise ValueError(f"{path}: missing EPA columns {sorted(want - set(rows.columns))}")
            dt = pd.to_datetime(rows["date_gmt"] + " " + rows["time_gmt"], errors="coerce")
            pos = dates.get_indexer(dt)
            if (pos < 0).any():
                raise ValueError(f"{path}: observation outside development GMT calendar")
            selected = rows["parameter_code"].str.strip() == "88101"
            if not selected.any():
                continue
            rows = rows.loc[selected].copy()
            slot = pos[selected]
            value = pd.to_numeric(rows["sample_measurement"], errors="coerce")
            ok = np.isfinite(value)
            if not ok.any():
                continue
            rows = rows.loc[ok].copy()
            rows["slot"], rows["value"] = slot[ok], value[ok].to_numpy(float)
            station = (rows["state_code"].str.strip().str.zfill(2) + "-"
                       + rows["county_code"].str.strip().str.zfill(3) + "-"
                       + rows["site_num"].str.strip().str.zfill(4))
            for key, group in rows.groupby(station, sort=False):
                _add_hourly(series, key, len(dates), group.slot.to_numpy(), group.value.to_numpy())
                if key not in sites:
                    train = group.loc[group.slot < cut, ["latitude", "longitude"]].apply(
                        pd.to_numeric, errors="coerce"
                    ).dropna()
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
              "SamplingPoint", "Latitude", "Longitude", "series_path", "series_status",
              "UnitOfAirpollutionLevel"}
    for start, end in ranges:
        manifest = manifests / template.format(start, end)
        rows = pd.read_csv(manifest, usecols=fields.__contains__, dtype=str, keep_default_na=False)
        slots = np.flatnonzero((dates.year >= start) & (dates.year <= end))
        seen = set()
        for row in rows.to_dict("records"):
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
            unit = row.get("UnitOfAirpollutionLevel", "").strip().casefold().replace("μ", "u")
            if unit not in ("ug/m3", "ug.m-3", "ug/m³"):
                raise ValueError(f"{key}: expected EEA UnitOfAirpollutionLevel in ug/m3, got {unit!r}")
            if path in seen:
                continue
            seen.add(path)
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
            out_root, panel, family, values, keys, coords,
            lambda train, idx, xy, km: physical_distance_knn(*xy[idx].T, k=8, sigma_km=km),
            graph_args=(coords, sigma),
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
            panels[panel] = webtris(panel, path, out, verify, args.pandas3_python,
                                    fetch_webtris_dev=args.fetch_webtris_dev)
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
    parser.add_argument("--fetch-webtris-dev", action="store_true",
                        help="Fetch missing WebTRIS reports for 2024-01-01 through 2024-03-03")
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
