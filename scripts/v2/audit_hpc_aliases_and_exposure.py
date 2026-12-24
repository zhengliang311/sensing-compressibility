"""Read-only HPC metadata, physical-gauge alias, harmonization, and cutoff audit.

Strictly inspects static station registries, variable/unit metadata, and timestamp
bounds across existing HPC caches WITHOUT reading or summarizing any post-cutoff
sealed measurement values. Also runs a bounded future-row perturbation invariance
check on developmental PeMS raw files when present.
"""

from __future__ import annotations

import argparse
import gzip
import json
import pickle
import sys
from itertools import combinations, islice
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.v2.materialize_phase2a_canaries import eligible
from sensingcompress.v2 import exposure_ledger as el
from sensingcompress.v2 import receipts
from sensingcompress.v2.data_loading import EPA_PROSPECTIVE


CACHE_SPECS = [
    # F1: US Traffic (PeMS)
    ("F1_pems_L0", "F1", "pems", "L0", "sensing-compressibility-node007/data/path_b_cache_fullscale/pems_d4_fwy101_L0_20260413_20260510_N673.pkl"),
    ("F1_pems_L1", "F1", "pems", "L1", "sensing-compressibility-node007/data/path_b_cache_fullscale/pems_d4_all_mainline_L1_20260413_20260510_N2291.pkl"),
    ("F1_pems_L2", "F1", "pems", "L2", "sensing-compressibility-node007/data/path_b_cache_fullscale/pems_04050607_mainline_20260413_20260510_N5295.pkl"),
    # F2: EU Traffic (WebTRIS UK)
    ("F2_webtris_L0", "F2", "webtris", "L0", "sensing-compressibility-webtris/data/path_b_cache_external/webtris_m25_L0_20240101_20240324.pkl"),
    ("F2_webtris_L1", "F2", "webtris", "L1", "sensing-compressibility-webtris/data/path_b_cache_external/webtris_major_motorways_L1_20240101_20240324.pkl"),
    ("F2_webtris_L2", "F2", "webtris", "L2", "sensing-compressibility-webtris/data/path_b_cache_external/webtris_all_active_L2_20240101_20240324.pkl"),
    # F3: US Air Quality (EPA PM2.5) + historical Round 2 / legacy caches
    ("F3_epa_L0", "F3", "epa", "L0", "sensing-compressibility-node007/data/path_b_cache_external/epa_hourly_pm25_california_L0_site_mean_c050_gap720_gmt_20180101_20241231.pkl"),
    ("F3_epa_L1", "F3", "epa", "L1", "sensing-compressibility-node007/data/path_b_cache_external/epa_hourly_pm25_west_us_L1_site_mean_c050_gap720_gmt_20180101_20241231.pkl"),
    ("F3_epa_L2", "F3", "epa", "L2", "sensing-compressibility-node007/data/path_b_cache_external/epa_hourly_pm25_us_L2_site_mean_c050_gap720_gmt_20180101_20241231.pkl"),
    ("F3_epa_hist_multiyear_N689", "F3", "epa_hist", "HIST", "sensing-compressibility-node007/data/path_b_cache/epa_us_multiyear_N689.pkl"),
    ("F3_epa_hist_2024_N807", "F3", "epa_hist", "HIST", "sensing-compressibility-node007/data/path_b_cache/epa_us_2024_N807.pkl"),
    ("F3_epa_hist_ca_2024_N103", "F3", "epa_hist", "HIST", "sensing-compressibility-node007/data/path_b_cache/epa_ca_2024_N103.pkl"),
    # F4: EU Air Quality (EEA PM2.5)
    ("F4_eea_L0", "F4", "eea", "L0", "sensing-compressibility-webtris/data/path_b_cache_external/eea_hourly_pm25_germany_L0_station_mean_c050_gap720_20180101_20241231.pkl"),
    ("F4_eea_L1", "F4", "eea", "L1", "sensing-compressibility-webtris/data/path_b_cache_external/eea_hourly_pm25_west_central_europe_L1_station_mean_c050_gap720_20180101_20241231.pkl"),
    ("F4_eea_L2", "F4", "eea", "L2", "sensing-compressibility-webtris/data/path_b_cache_external/eea_hourly_pm25_europe_L2_station_mean_c050_gap720_20180101_20241231.pkl"),
    # F5: US Power (TAMU ACTIVSg)
    ("F5_tamu_L0", "F5", "tamu", "L0", "sensing-compressibility-node007/data/path_b_cache_fullscale/tamu_full2016_N1125.pkl"),
    ("F5_tamu_L1", "F5", "tamu", "L1", "sensing-compressibility-node007/data/path_b_cache_fullscale/tamu_voltage_full2016_N2000.pkl"),
    ("F5_tamu_L2", "F5", "tamu", "L2", "sensing-compressibility-node007/data/path_b_cache_fullscale/tamu_voltage_full2016_N10000.pkl"),
    # F6: EU Power (SimBench)
    ("F6_simbench_L0", "F6", "simbench", "L0", "sensing-compressibility-webtris/data/path_b_cache_external/simbench_power_L0_15min_vm_pu_N1942_T35136.pkl"),
    ("F6_simbench_L1", "F6", "simbench", "L1", "sensing-compressibility-webtris/data/path_b_cache_external/simbench_power_L1_15min_vm_pu_N5479_T35136.pkl"),
    ("F6_simbench_L2", "F6", "simbench", "L2", "sensing-compressibility-webtris/data/path_b_cache_external/simbench_power_L2_15min_vm_pu_N10458_T35136.pkl"),
]


def _infer_unit(name: str, meta_dict: dict[str, Any]) -> str:
    joined = " ".join(
        str(v)
        for v in (
            name,
            meta_dict.get("unit"),
            meta_dict.get("quantity"),
            meta_dict.get("variable"),
            meta_dict.get("signal"),
            meta_dict.get("target_col"),
            meta_dict.get("value_col"),
        )
        if v is not None
    ).lower()
    if "vm_pu" in joined or "voltage" in joined or " pu" in joined or joined.endswith("pu"):
        return "pu"
    if "tamu" in joined and ("load" in joined or "mw" in joined or "p_mw" in joined):
        return "MW"
    if "pm25" in joined or "ug/m3" in joined:
        return "ug/m3"
    if "flow" in joined or "pems" in joined or "webtris" in joined:
        return "veh/interval"
    return str(meta_dict.get("unit") or "unknown")


def _extract_coords(meta_obj: Any, n_sites: int) -> tuple[list[float | None], list[float | None]]:
    lats: list[float | None] = [None] * n_sites
    lons: list[float | None] = [None] * n_sites
    if isinstance(meta_obj, pd.DataFrame) and len(meta_obj) == n_sites:
        cols = {str(c).lower(): c for c in meta_obj.columns}
        lat_col = next((cols[k] for k in ("lat", "latitude", "y") if k in cols), None)
        lon_col = next((cols[k] for k in ("lon", "lng", "longitude", "x") if k in cols), None)
        if lat_col is not None and lon_col is not None:
            lats = [float(v) if pd.notna(v) else None for v in meta_obj[lat_col].to_list()]
            lons = [float(v) if pd.notna(v) else None for v in meta_obj[lon_col].to_list()]
    return lats, lons


_ID_FIELDS = ("station_ids", "site_ids", "bus_ids", "node_ids", "columns", "sensor_ids", "ids", "names")
_DATE_FIELDS = ("dates", "timestamps", "time_index", "index", "time")
_SIGNALS = ("X", "X_raw", "Y", "Y_raw", "y", "data", "values", "matrix", "df", "panel")
_META_FIELDS = ("unit", "quantity", "variable", "signal", "target_col", "value_col", "dataset",
                "cutoff", "T", "N", "date_start", "date_end", "start", "end", "temporal_scope")


class _Buffer(NamedTuple):
    offset: int
    size: int
    mutable: bool


class _Deferred:
    """Keep a pickle constructor and its state inert until a static field needs it."""

    def __init__(self, factory, args):
        self.factory, self.args = factory, args
        self.state = None

    def __setstate__(self, state):
        self.state = state


class _StaticCache(pickle._Unpickler):
    """Stream the producers' protocol 4/5 caches without reading array buffers.

    As in materialize_dev_splits._DevCache, bypass eager frame reads. Defer
    constructors too, since a dtype or constructor memoized under X may be
    referenced again by coords. Only resolve the static fields after STOP.
    """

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
                # Reuse normal BUILD semantics for NumPy and pandas metadata.
                self.stack.extend((obj, self._resolve(value.state)))
                self.load_build()
                self.stack.pop()
            return obj
        if isinstance(value, (list, tuple)):
            return type(value)(self._resolve(item) for item in value)
        if isinstance(value, dict):
            return {k: self._resolve(v) for k, v in value.items()}
        return value

    def metadata(self):
        if self.stream.read(2) not in (b"\x80\x04", b"\x80\x05"):
            raise ValueError("Expected a protocol 4 or 5 cache")
        self.stream.seek(0)
        cache = self.load()
        if not isinstance(cache, dict):
            cache = {"panel": cache}
        fields = {k: self._resolve(cache[k]) for k in (*_ID_FIELDS, *_DATE_FIELDS, "coords", "shape")
                  if k in cache}
        for name in ("meta", "metadata", "info", "config", "provenance", "header"):
            meta = cache.get(name)
            if isinstance(meta, dict):
                fields.update({k: v for k, v in meta.items() if k in _META_FIELDS})
            elif ("coords" not in fields and isinstance(meta, _Deferred)
                  and meta.args and meta.args[0] is pd.DataFrame):
                fields["coords"] = self._resolve(meta)
        fields.update({k: v for k, v in cache.items() if k in _META_FIELDS})
        for name in _SIGNALS:
            signal = cache.get(name)
            if signal is None:
                continue
            # NumPy stores shape before the bytes in v4 and after them in v5.
            if isinstance(signal, _Deferred) and signal.args and signal.args[0] is pd.DataFrame:
                columns, dates = self._resolve(signal.state["_mgr"].args[1])
                fields.setdefault("columns", columns)
                fields.setdefault("dates", dates)
                shape = (len(dates), len(columns))
            elif isinstance(signal, _Deferred) and signal.factory.__name__ == "_frombuffer":
                shape = signal.args[2]
            elif isinstance(signal, _Deferred) and signal.factory.__name__ == "_reconstruct":
                shape = signal.state[1]
            else:
                raise ValueError(f"Cannot separate static axes of {name}")
            fields["shape"] = list(shape)
            break
        return fields


def _registry(fields):
    coords = fields.get("coords")
    if isinstance(coords, (dict, list)):
        coords = pd.DataFrame(coords)
        if list(coords.columns) == [0, 1]:
            coords.columns = ["latitude", "longitude"]
    ids = None
    if isinstance(coords, pd.DataFrame):
        if "site_id" in coords:
            ids = coords["site_id"]
        elif "bus_id" in coords:
            ids = coords["bus_id"]
        elif not isinstance(coords.index, pd.RangeIndex) or coords.index.name is not None:
            ids = coords.index
        else:
            ids = next((coords[c] for c in ("station_id", "id", "ID", "node_id", "code")
                        if c in coords), None)
    if ids is None:
        ids = next((fields[k] for k in _ID_FIELDS if fields.get(k) is not None), None)
    if ids is None or isinstance(ids, (str, bytes)) or any(pd.isna(x) for x in ids):
        return [], coords
    if isinstance(ids, pd.RangeIndex) and ids.name is None:
        return [], coords
    ids = [str(x).strip() for x in ids]
    return (ids if all(ids) and len(set(ids)) == len(ids) else []), coords


def _date_bounds(fields):
    for key in _DATE_FIELDS:
        dates = fields.get(key)
        if dates is not None and len(dates):
            values = dates.iloc if isinstance(dates, pd.Series) else dates
            return str(values[0]), str(values[-1])
    if ".." in str(fields.get("temporal_scope")):
        return fields["temporal_scope"].split("..", 1)
    return fields.get("date_start", fields.get("start")), fields.get("date_end", fields.get("end"))


def inspect_cache_metadata(path: Path, panel_id: str, family: str, provider: str, level: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Read a static sidecar or only the axes and metadata of a producer cache."""
    info = dict(panel_id=panel_id, family=family, provider=provider, level=level, path=str(path),
                exists=path.is_file(), station_ids_resolved=False, post_cutoff_values_read=False,
                sealed_payload_untouched=True, payload_buffers_skipped=True)
    if not info["exists"]:
        return info, []

    info["size_bytes"] = path.stat().st_size
    sidecar = path.with_suffix(".meta.json")
    fields = {}
    if sidecar.is_file():
        try:
            loaded = receipts.load(sidecar)
            if not isinstance(loaded, dict):
                raise ValueError("Expected a JSON object")
            fields = loaded
            info["sidecar_meta_keys"] = sorted(fields)
        except (OSError, ValueError) as exc:
            info["sidecar_meta_error"] = str(exc)

    try:
        if _registry(fields)[0]:
            info["metadata_source"] = "sidecar"
        else:
            info["metadata_source"] = "selective_pickle"
            with path.open("rb", buffering=0) as stream:
                fields = {**_StaticCache(stream).metadata(), **fields}
        station_ids, coords = _registry(fields)
        shape = fields.get("shape")
        if shape is None and "T" in fields and "N" in fields:
            shape = [fields["T"], fields["N"]]
        n_sites = int(shape[1] if shape is not None else fields.get("N", len(station_ids)))
        if len(station_ids) != n_sites:
            station_ids = []
        date_start, date_end = _date_bounds(fields)
        lats, lons = _extract_coords(coords, n_sites)
    except Exception as exc:
        info.update(status="unresolved_requires_static_metadata", error=str(exc))
        if "StringDtype" in str(exc) or "pandas" in str(exc).lower():
            info.update(status="unreadable_pandas_compat",
                        reader_note="Use the selective reader with scomp-py310 / pandas-3.0.2.")
        return info, []

    meta = {k: fields[k] for k in _META_FIELDS if isinstance(fields.get(k), (str, int, float, bool))}
    unit = _infer_unit(path.name, meta)
    if provider == "tamu" and unit == "unknown":
        unit = "MW" if "voltage" not in path.name.lower() else "pu"
    if provider in ("simbench", "tamu"):
        # Bus numbers are local to each network. Match the Stage 3A panel names.
        network = {
            "F5_tamu_L0": "tamu_load_N1125",
            "F5_tamu_L1": "tamu_voltage_N2000",
            "F5_tamu_L2": "tamu_voltage_N10000",
        }.get(panel_id, panel_id.removeprefix("F6_"))
        station_ids = [f"{network}::bus_{sid}" for sid in station_ids]
    spans_locked = bool(date_end and str(date_end)[:4] >= "2023" and family in ("F3", "F4"))
    info.update(
        status="ok" if station_ids else "unresolved_requires_static_metadata",
        station_ids_resolved=bool(station_ids), shape=shape, n_sites=n_sites,
        n_station_ids=len(station_ids), sample_station_ids=station_ids[:5],
        date_start=date_start, date_end=date_end, unit=unit, meta_summary=meta,
        spans_sealed_2023_2024=spans_locked,
        requires_cutoff_rematerialization=spans_locked or (
            family in ("F1", "F2", "F3", "F4") and "cutoff" not in path.name.lower()
        ),
    )
    records = [dict(station_id=sid, panel_id=panel_id, family=family, provider=provider,
                    level=level, lat=lats[i], lon=lons[i], embargo_status=None)
               for i, sid in enumerate(station_ids)]
    return info, records


_TRAIN = pd.date_range("2026-04-13", "2026-04-27", freq="5min", inclusive="left")
_VALIDATION = pd.Timestamp("2026-04-27")
_LOCKED = pd.Timestamp("2026-05-04")


def _pems_artifacts(df, cutoff):
    sub = df.loc[df["timestamp"] <= cutoff]
    # The production coverage denominator includes missing slots and days.
    published = sub.pivot(index="timestamp", columns="station_id", values="flow").reindex(_TRAIN)
    values = published.to_numpy(dtype=np.float64)
    keep = eligible(values, .90)
    return {
        "eligible_stations": published.columns[keep].tolist(),
        "train_means": np.nanmean(values[:, keep], axis=0),
        "n_train_rows": len(sub),
    }


def run_pems_raw_cutoff_invariance(raw_dir: Path, max_files: int = 21,
                                   rows_per_file: int | None = None) -> dict[str, Any]:
    """Sample stations over the full training grid and perturb developmental validation rows."""
    if not raw_dir.exists():
        return {"status": "skipped", "reason": f"raw_dir not found: {raw_dir}"}
    # Construct the permitted filenames before any open, including gzip headers.
    days = pd.date_range(_TRAIN[0], _LOCKED, inclusive="left")
    files = {d: raw_dir / f"d04_text_station_5min_{d:%Y_%m_%d}.txt.gz" for d in days}
    train = [d for d in files if d < _VALIDATION and files[d].is_file()]
    val = [d for d in files if d >= _VALIDATION and files[d].is_file()]
    if not train or not val:
        return {"status": "skipped", "reason": "need training and validation files", "files_sampled": []}
    train = train[:max(1, max_files - 1)]
    chosen = train + val[:max(1, max_files - len(train))]
    rows, stations = [], set()
    for day in chosen:
        # Keep a bounded station sample, not just the first instant of each training day.
        times = {key: t for t in pd.date_range(day, periods=288, freq="5min")
                 for key in (t.strftime("%m/%d/%Y %H:%M:%S"), str(t))}
        limit = rows_per_file if rows_per_file is not None or day < _VALIDATION else 200
        with gzip.open(files[day], "rt", encoding="utf-8") as fh:
            for line in islice(fh, limit):
                timestamp, _, rest = line.partition(",")
                ts = times.get(timestamp)
                if ts is None:
                    continue
                sid, _, rest = rest.partition(",")
                if day < _VALIDATION and len(stations) >= 200 and sid not in stations:
                    continue
                parts = rest.split(",", 8)
                if not sid or len(parts) < 8:
                    continue
                try:
                    flow = float(parts[7].strip() or "nan")
                except ValueError:
                    continue
                if day < _VALIDATION:
                    stations.add(sid)
                rows.append((ts, sid, flow))
    result = dict(files_sampled=[files[d].name for d in chosen], n_rows_sampled=len(rows),
                  cutoff_ts=str(_TRAIN[-1]))
    raw = pd.DataFrame(rows, columns=["timestamp", "station_id", "flow"])
    n_train = int((raw.timestamp <= _TRAIN[-1]).sum())
    if not 0 < n_train < len(raw):
        return dict(result, status="skipped", reason="need training and validation timestamps")
    digests = el.verify_future_row_invariance(_pems_artifacts, raw, _TRAIN[-1])
    artifacts = _pems_artifacts(raw, _TRAIN[-1])
    return dict(result, status="ok", n_train_rows=n_train, n_validation_rows=len(raw) - n_train,
                training_slots=len(_TRAIN), eligible_stations=artifacts["eligible_stations"],
                artifact_digests=digests)


def _prospective_registry(work_root: Path, path: Path | None):
    if path is None:
        paths = (work_root / folder / "data" / "v2_splits" / EPA_PROSPECTIVE / name
                 for folder in ("", "sensing-compressibility-v2", "sensing-compressibility-node007")
                 for name in ("meta.json", "meta.npz"))
        path = next((p for p in paths if p.is_file()), None)
    info = dict(panel_id=EPA_PROSPECTIVE, path=str(path) if path else None,
                status="unresolved_requires_static_metadata", n_station_ids=None)
    if path is None:
        return info, None
    try:
        if path.suffix == ".npz":
            # Round 2 write_meta stores the physical graph in separate NPZ members.
            with np.load(path, allow_pickle=False) as meta:
                fields = {"site_ids": meta["site_ids"]}
        else:
            fields = receipts.load(path)
        ids, _ = _registry(fields)
        if not ids:
            raise ValueError("No unique prospective site IDs")
    except Exception as exc:
        info["error"] = str(exc)
        return info, None
    info.update(status="ok", n_station_ids=len(ids))
    return info, set(ids)


def _epa_exposure(panels, stations, cohort):
    """Apply the Round 2 outcome only to the same AQS IDs and evaluation year."""
    windows = {}
    for panel in panels:
        if panel["family"] != "F3" or not panel["exists"]:
            continue
        pid = panel["panel_id"]
        ids = stations.get(pid)
        start, end = panel.get("date_start"), panel.get("date_end")
        if not (str(start)[:4].isdigit() and str(end)[:4].isdigit()):
            windows[pid] = {"status": "unknown_missing_dates"}
            continue
        first, last = int(str(start)[:4]), int(str(end)[:4])
        counts = {}
        if first <= 2022 <= last:
            if ids is None or cohort is None:
                counts["2022"] = {"status": "unknown_missing_station_ids"}
            else:
                exposed = len(ids & cohort)
                counts["2022"] = {"DEV_EXPOSED": exposed, "NONE": len(ids) - exposed}
        if first <= 2024 and last >= 2023:
            counts["2023-2024"] = {"status": "SEALED_ELIGIBLE", "n_stations": len(ids) if ids else None}
        windows[pid] = counts
    return windows


def _overlap_summary(panels, records, stations):
    # Physical neighbourhoods describe alias overlap. They must not extend a
    # year-specific EPA outcome to other IDs or other years.
    walk = el.AliasCrosswalk(records, max_km=1.0, max_area_rel_diff=0.05)
    components = {}
    for row in walk.records:
        components.setdefault(row["panel_id"], set()).add(row["alias_component"])
    pairwise = {}
    for a, b in combinations(sorted(panels), 2):
        key = f"{a}__vs__{b}"
        if a not in components or b not in components:
            pairwise[key] = {"status": "unknown_missing_station_ids"}
            continue
        left, right = components[a], components[b]
        shared = len(left & right)
        pairwise[key] = dict(
            status="ok", n_a=len(left), n_b=len(right),
            shared_station_ids=len(stations[a] & stations[b]), shared_alias_components=shared,
            frac_of_a_in_b=round(shared / len(left), 6), frac_of_b_in_a=round(shared / len(right), 6),
            jaccard=round(shared / len(left | right), 6),
        )
    return dict(total_unique_alias_components=len(set(walk.components.values())),
                panel_component_counts={pid: len(c) for pid, c in components.items()},
                pairwise_overlap=pairwise)


def audit_hpc(work_root: Path, pems_raw_dir: Path | None = None,
              epa_prospective_meta: Path | None = None) -> dict[str, Any]:
    panels = []
    family_records = {}
    stations = {}
    for panel_id, family, provider, level, rel in CACHE_SPECS:
        info, recs = inspect_cache_metadata(work_root / rel, panel_id, family, provider, level)
        panels.append(info)
        if info["exists"]:
            family_records.setdefault(family, []).extend(recs)
        if recs:
            stations[panel_id] = {r["station_id"] for r in recs}

    overlap_summary = {}
    for family, recs in family_records.items():
        pids = [p["panel_id"] for p in panels if p["family"] == family and p["exists"]]
        overlap_summary[family] = _overlap_summary(pids, recs, stations)

    prospective, cohort = _prospective_registry(work_root, epa_prospective_meta)
    epa_ids = {EPA_PROSPECTIVE: cohort, **{f"F3_epa_L{i}": stations.get(f"F3_epa_L{i}") for i in range(3)}}
    prospective["station_intersections"] = {
        f"{a}__vs__{b}": len(left & right) if left is not None and right is not None else None
        for (a, left), (b, right) in combinations(epa_ids.items(), 2)
    }
    if "F3" in overlap_summary:
        windows = _epa_exposure(panels, stations, cohort)
        overlap_summary["F3"].update(
            exposure_by_window=windows, embargo_window="2022",
            propagated_embargo_counts={pid: w["2022"] for pid, w in windows.items() if "2022" in w},
        )

    # Check harmonization guards on discovered TAMU and SimBench/FeederBW specs
    harmonization_checks: dict[str, Any] = {}
    tamu_rows = [
        {"dataset": p["panel_id"], "ladder_id": "F5_tamu", "unit": p["unit"], "harmonized_quantity_split": False}
        for p in panels
        if p["family"] == "F5" and "unit" in p
    ]
    if tamu_rows:
        try:
            el.validate_panel_harmonization(tamu_rows)
            harmonization_checks["tamu_naive_single_ladder"] = {
                "passed": True,
                "units": sorted({r["unit"] for r in tamu_rows}),
                "message": "single unit ladder",
            }
        except ValueError as exc:
            harmonization_checks["tamu_naive_single_ladder"] = {
                "passed": False,
                "units": sorted({r["unit"] for r in tamu_rows}),
                "guard_triggered": str(exc),
            }
            split_rows = [
                dict(r, ladder_id=f"F5_tamu_{r['unit']}", harmonized_quantity_split=True)
                for r in tamu_rows
            ]
            el.validate_panel_harmonization(split_rows)
            harmonization_checks["tamu_split_quantity_ladders"] = {
                "passed": True,
                "message": "separated MW and pu ladders accepted",
            }

    simbench_feederbw_naive = [
        {"dataset": "simbench_L0", "parent_group": "eu_power_combined", "unit": "pu"},
        {"dataset": "feederbw_L0_p", "parent_group": "eu_power_combined", "unit": "kW"},
    ]
    try:
        el.validate_panel_harmonization(simbench_feederbw_naive)
        harmonization_checks["simbench_feederbw_guard"] = {"passed": False, "error": "guard did not trigger"}
    except ValueError as exc:
        harmonization_checks["simbench_feederbw_guard"] = {"passed": True, "guard_triggered": str(exc)}

    raw_dir = pems_raw_dir or (work_root / "sensing-compressibility-v2/data/pems")
    pems_invariance = run_pems_raw_cutoff_invariance(raw_dir)

    return {
        "schema_version": "phase2c_hpc_alias_exposure_audit_v1",
        "work_root": str(work_root),
        "post_cutoff_values_read": False,
        "sealed_payload_untouched": True,
        "epa_prospective": prospective,
        "default_exposure_ledger": el.DEFAULT_EXPOSURE_LEDGER,
        "panels": panels,
        "alias_crosswalk_summary": overlap_summary,
        "harmonization_checks": harmonization_checks,
        "pems_raw_cutoff_invariance": pems_invariance,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only HPC alias, harmonization & exposure audit")
    hpc_root = Path("/home/zhengliang01/scheduleurm_work")
    parser.add_argument("--work-root", type=Path, default=hpc_root)
    parser.add_argument("--pems-raw-dir", type=Path, default=None)
    parser.add_argument("--epa-prospective-meta", type=Path, help="Round 2 meta.json or meta.npz")
    parser.add_argument("--require-found", action="store_true",
                        help="Fail on zero cache panels (automatic at the default HPC root)")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    result = audit_hpc(args.work_root, args.pems_raw_dir, args.epa_prospective_meta)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    receipts.write(args.out, result)
    receipt = {
        "artifact": str(args.out),
        "sha256": receipts.digest(args.out),
        "panels_found": sum(1 for p in result["panels"] if p["exists"]),
        "panels_total": len(result["panels"]),
        "post_cutoff_values_read": False,
    }
    receipts.write(args.out.with_suffix(".receipt.json"), receipt)
    print(json.dumps(receipt, indent=2))
    if (args.require_found or args.work_root == hpc_root) and not receipt["panels_found"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
