"""Extract one registry-authorized robustness_only window for the temporal runner.

Use --source-pkl for a legacy panel or --source-dir for AirData annual files,
the data/eea directory or PeMS daily station files. Cache masks reflect finite
X_raw values, including any interpolation performed by the legacy producer.
"""
import argparse
import csv
import gzip
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import zipfile

import numpy as np
import pandas as pd

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.v2.materialize_stage3a_hpc import (
    PEMS_META, _Buffer, _StaticCache, _add_hourly, _array_prefix, _axes, _epa_chunks,
    _epa_plain_rows, _external_axes, _norm_col, _ns, _pems_inventory, _powerflow_checkpoint,
    _station_id, restore_volume,
)
from scripts.v2.run_phase3_robustness_temporal import (
    PANELS, PEMS_L2, _calendar, _read_eval, robustness_entry,
)
from sensingcompress.v2.phase3_tier3_webtris_custody import CADENCE_MINUTES, load_train
from sensingcompress.v2.receipts import digest


def _slice_raw(reader, signal, shape, start_row, stop_row):
    """Shift the first read to start_row, keeping the full column stride for F order."""
    if not 0 <= start_row < stop_row <= shape[0]:
        raise ValueError("Window outside X_raw")
    if signal.factory.__name__ == "_frombuffer":  # NumPy protocol 5
        buf, dtype, actual, order = signal.args
    elif signal.factory.__name__ == "_reconstruct":  # protocol 4
        _, actual, dtype, fortran, buf = signal.state
        order = "F" if fortran else "C"
    else:
        raise ValueError("Cannot isolate the X_raw buffer")
    dt = reader._resolve(dtype)
    if (actual != shape or order not in ("F", "C") or not isinstance(buf, _Buffer)
            or dt.kind != "f" or buf.size != shape[0] * shape[1] * dt.itemsize):
        raise ValueError("X_raw layout disagrees with the static axes")
    stride = 1 if order == "F" else shape[1]
    return _array_prefix(reader.stream, buf.offset + start_row * stride * dt.itemsize,
                         shape, dt, order, stop_row - start_row)


def _require_sites(ids, available):
    missing = set(ids).difference(available)
    if missing:
        raise ValueError(f"Source missing {len(missing)} frozen sites, including {min(missing)}")


def _epa_keys(frame):
    def code(name, width):
        return frame[name].astype(str).str.strip().str.zfill(width)
    return code("state_code", 2) + "-" + code("county_code", 3) + "-" + code("site_num", 4)


def _eea_key(row):
    return (row.get("AirQualityStationEoICode") or row.get("AirQualityStation")
            or row.get("SamplingPoint", "")).strip()


def _cache_ids(panel, family, coords, buses):
    if family in ("tamu", "simbench"):
        if buses is not None:
            if len(buses) != len(coords) or ("bus_id" in coords
                                             and not np.array_equal(coords.bus_id, buses)):
                raise ValueError("Inconsistent bus ordering")
            local = buses
        else:
            local = coords.get("bus_id", coords.index)
        if isinstance(local, pd.RangeIndex) and local.name is None:
            raise ValueError("Unresolved bus registry")
        return [_station_id(panel, key, bus=True) for key in local]

    if family == "epa":
        coords = coords.rename(columns=_norm_col)
    for name in ("site_id", "station_id", "node_id", "ID", "id"):
        if name in coords:
            local = coords[name]
            break
    else:
        if family == "epa" and {"state_code", "county_code", "site_num"} <= set(coords):
            local = _epa_keys(coords)
        elif not isinstance(coords.index, pd.RangeIndex) or coords.index.name:
            local = coords.index
        elif family == "eea":
            local = [_eea_key(row) for row in coords.fillna("").to_dict("records")]
        else:
            raise ValueError(f"Unresolved {family} station registry")
    return [_station_id(family, key) for key in local]


class _CompatStaticCache(_StaticCache):
    """Resolve pandas 3 StringDtype(storage, na_value) pickles under pandas 2.x."""

    def _resolve(self, value):
        if (hasattr(value, "factory") and value.factory is pd.StringDtype
                and isinstance(value.args, tuple) and len(value.args) > 1):
            try:
                return super()._resolve(value)
            except TypeError as exc:
                if "StringDtype" not in str(exc):
                    raise
                return pd.StringDtype(self._resolve(value.args[0]))
        return super()._resolve(value)


def _cache_window(path, panel, dates, ids, variable, unit, pandas3_python):
    family = panel.split("_", 1)[0]
    with path.open("rb", buffering=0) as stream:
        reader = _StaticCache(stream) if pandas3_python else _CompatStaticCache(stream)
        cache = reader.load()
        meta = cache.get("meta", {})
        buses = reader._resolve(cache["bus_ids"]) if "bus_ids" in cache else None
        if buses is not None and "coords" not in cache:
            coords = pd.DataFrame({"bus_id": buses})
            times = pd.DatetimeIndex(reader._resolve(cache["dates"]))
        else:
            coords, times = _axes(reader, cache, path, pandas3_python)
        ns = _ns(times)
        start = int(ns.searchsorted(dates[0]))
        stop = start + len(dates)
        if not np.array_equal(ns[start:stop], dates):
            raise ValueError(f"{panel}: missing or misaligned robustness_only calendar")
        source = pd.Index(_cache_ids(panel, family, coords, buses))
        if not source.is_unique:
            raise ValueError("Duplicate source site IDs")
        _require_sites(ids, source)
        if family == "pems":
            if meta.get("metric", variable) != variable:
                raise ValueError("Expected PeMS total_flow")
        elif family != "webtris":
            if (meta.get("signal", variable) != variable or meta.get("unit", unit) != unit
                    or meta.get("log1p", False)):
                raise ValueError(f"Expected {variable} in {unit}")
            if family == "epa" and meta.get("time_basis", "gmt").lower() not in ("gmt", "utc"):
                raise ValueError("Expected EPA GMT timestamps")
            # Bus numbers are local to a network and can recur at other scales.
            if family == "simbench" and "scale_id" in meta:
                if meta["scale_id"].replace("simbench_power_", "simbench_") != panel:
                    raise ValueError(f"Wrong SimBench network for {panel}")

        shape = (len(times), len(source))
        checkpoint = _powerflow_checkpoint(path, meta) if family == "simbench" else None
        if checkpoint is not None:
            raw = np.load(checkpoint, mmap_mode="r", allow_pickle=False)
            if raw.shape != shape or raw.dtype.kind != "f":
                raise ValueError("SimBench checkpoint disagrees with the calendar or bus registry")
            y = raw[start:stop]
        else:
            if "X_raw" not in cache:
                raise ValueError("Missing X_raw in legacy cache")
            y = _slice_raw(reader, cache["X_raw"], shape, start, stop)
    if not np.array_equal(source, ids):
        y = y[:, source.get_indexer(ids)]
    y = np.asarray(y, dtype=np.float64)
    if family == "webtris":
        y, _ = restore_volume(y, meta)
    elif family == "pems" and meta.get("log1p", False):
        y = np.expm1(y)
    return y


def _hourly_means(series, dates, ids):
    _require_sites(ids, series)
    y = np.full((len(dates), len(ids)), np.nan)
    for j, key in enumerate(ids):
        sums, counts = series[key]
        np.divide(sums, counts, out=y[:, j], where=counts > 0)
    return y


def _epa_rows(path, want, days):
    if path.suffix == ".csv":
        yield from _epa_chunks(path, want, days)
        return
    # Annual AirData archives can contain a GMT tail. Check each timestamp
    # before passing the measurement to pandas, just as for plain CSVs.
    options = dict(usecols=lambda c: _norm_col(c) in want, dtype=str)
    with zipfile.ZipFile(path) as archive:
        members = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        if len(members) != 1:
            raise ValueError(f"{path}: expected one CSV member")
        with archive.open(members[0]) as member, io.BufferedReader(member) as stream:
            header = stream.readline()
            columns = [_norm_col(c) for c in next(csv.reader([header.decode("utf-8-sig")]))]
            block = bytearray(header)
            for line in _epa_plain_rows(stream, columns, days):
                block += line
                if len(block) >= 32 * 1024**2:
                    yield pd.read_csv(io.BytesIO(block), **options)
                    block = bytearray(header)
            if len(block) > len(header):
                yield pd.read_csv(io.BytesIO(block), **options)


def _epa(root, dates, ids):
    if (root / "hourly_pm25_2018_2024" / "raw").is_dir():
        root = root / "hourly_pm25_2018_2024" / "raw"
    days = set(dates.normalize().unique().strftime("%Y-%m-%d"))
    want = {"state_code", "county_code", "site_num", "date_gmt", "time_gmt",
            "parameter_code", "sample_measurement"}
    series = {}
    for year in dates.year.unique():
        path = root / f"hourly_88101_{year}.zip"
        if not path.is_file():
            path = path.with_suffix(".csv")
        for rows in _epa_rows(path, want, days):
            rows = rows.rename(columns=_norm_col)
            if not want <= set(rows.columns):
                raise ValueError(f"{path}: missing EPA columns {sorted(want - set(rows.columns))}")
            rows = rows.loc[rows.parameter_code.str.strip() == "88101"].copy()
            rows["key"] = "epa::" + _epa_keys(rows)
            rows = rows.loc[rows.key.isin(ids)].copy()
            stamps = pd.to_datetime(rows.date_gmt + " " + rows.time_gmt, format="mixed")
            rows["slot"] = dates.get_indexer(stamps)
            if (rows.slot < 0).any():
                raise ValueError("EPA timestamp outside the authorized calendar")
            rows["value"] = pd.to_numeric(rows.sample_measurement, errors="coerce")
            for key, group in rows.groupby("key", sort=False):
                values = group.value.to_numpy(float)
                if np.isinf(values).any():
                    raise ValueError("Infinite EPA reading")
                ok = np.isfinite(values)
                _add_hourly(series, key, len(dates), group.slot.to_numpy()[ok], values[ok])
    return _hourly_means(series, dates, ids)


def _eea_values(path, start, count):
    # A single UTC grid from 2018, stored alongside full-history statistics.
    with zipfile.ZipFile(path) as archive, archive.open("values.npy") as stream:
        if np.lib.format.read_magic(stream) != (1, 0):
            raise ValueError(f"{path}: unexpected EEA values header")
        shape, _, dtype = np.lib.format.read_array_header_1_0(stream)
        if shape != (61368,) or dtype.kind != "f" or not 0 <= start < start + count <= shape[0]:
            raise ValueError(f"{path}: unexpected EEA hourly grid")
        stream.seek(start * dtype.itemsize, 1)
        return np.frombuffer(stream.read(count * dtype.itemsize), dtype=dtype, count=count)


def _eea(root, panel, dates, ids):
    scope = panel.removeprefix("eea_")
    template = "eea_hourly_pm25_{}_2018_2024_series_manifest.csv"
    for name in ("europe_L2", scope.replace("central_eu_", "central_europe_"), scope):
        manifest = root / "metadata" / template.format(name)
        if manifest.is_file():
            break
    start = (dates[0] - pd.Timestamp("2018-01-01")) // pd.Timedelta(hours=1)
    series, seen, frozen = {}, set(), set(ids)
    with manifest.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["series_status"] not in ("built", "cached") or row["AirPollutantCode"] != "6001":
                continue
            key = _station_id("eea", _eea_key(row))
            if key not in frozen or row.get("Latitude") == "" or row.get("Longitude") == "":
                continue
            unit = row["UnitOfAirpollutionLevel"].strip().casefold().replace("μ", "u")
            if unit not in ("ug/m3", "ug.m-3", "ug/m³"):
                raise ValueError(f"{key}: expected EEA unit ug/m3")
            path = root.parents[1] / row["series_path"]
            if path in seen:
                continue
            seen.add(path)
            values = _eea_values(path, start, len(dates))
            if np.isinf(values).any():
                raise ValueError(f"{key}: infinite EEA reading")
            valid = np.isfinite(values)
            # An empty selection still registers a known station on the frozen grid.
            _add_hourly(series, key, len(dates), np.flatnonzero(valid), values[valid])
    return _hourly_means(series, dates, ids)


def _pems(root, panel, dates, ids, pandas3_python):
    districts = (4, 5, 6, 7) if panel == PEMS_L2 else (4,)
    columns = {key.removeprefix("pems::").encode(): j for j, key in enumerate(ids)}
    y = np.full((len(dates), len(ids)), np.nan)
    seen = np.zeros(y.shape, dtype=bool)
    known = set()
    width = 1440 // CADENCE_MINUTES["pems"]
    for district in districts:
        meta = root / f"d{district:02d}_text_meta_{PEMS_META[district]}.txt"
        if meta.is_file():
            inventory = (_external_axes(meta, pandas3_python)[0] if pandas3_python
                         else _pems_inventory(meta))
            known.update(_station_id("pems", int(x)) for x in inventory.ID.dropna())
        for start in range(0, len(dates), width):
            day = dates[start:start + width]
            path = root / f"d{district:02d}_text_station_5min_{day[0]:%Y_%m_%d}.txt.gz"
            if not path.is_file():
                path = path.with_suffix("")
            slots = {stamp.encode(): i for i, t in enumerate(day, start)
                     for stamp in (t.strftime("%m/%d/%Y %H:%M:%S"), str(t))}
            last_hour = day[-1].strftime("%H").encode()
            partial = len(day) < width
            opener = gzip.open if path.suffix == ".gz" else open
            with opener(path, "rb") as stream:
                # Daily station files are time ordered. Stop at the hour prefix
                # of the UTC-excluded tail, before consuming any of its flows.
                while prefix := stream.read(13 if partial else 19):
                    if partial and prefix[11:] > last_hour:
                        break
                    stamp = prefix + stream.read(6) if partial else prefix
                    if stamp not in slots:
                        raise ValueError(f"{path}: unexpected PeMS timestamp {stamp!r}")
                    fields = stream.readline().split(b",", 10)
                    if len(fields) < 10 or fields[0]:
                        raise ValueError(f"{path}: invalid PeMS station row")
                    j = columns.get(fields[1])
                    if j is None:
                        continue
                    i = slots[stamp]
                    if seen[i, j]:
                        raise ValueError(f"{path}: duplicate PeMS station-time pair")
                    seen[i, j] = True
                    flow = fields[9].strip()
                    if flow:
                        y[i, j] = float(flow)
    known.update(ids[seen.any(axis=0)])
    _require_sites(ids, known)
    return y


def materialize(dev_root, panel, registry_entry_id, out_dir, *, source_pkl=None,
                source_dir=None, pandas3_python=None):
    entry = robustness_entry(registry_entry_id)
    if panel not in PANELS[entry["provider"]]:
        raise ValueError("Stage 3A panel outside the authorized robustness_only cohort")
    if (source_pkl is None) == (source_dir is None):
        raise ValueError("Provide exactly one of --source-pkl and --source-dir")
    family = panel.split("_", 1)[0]
    dates, _, _ = _calendar(entry, family)
    train = load_train(Path(dev_root), panel, entry)
    ids, unit, variable = train.site_ids, train.unit, train.metadata["variable"]
    del train
    if entry["provider"] == "tamu_and_simbench":
        expected = ("voltage_vm_pu" if family == "simbench" else
                    "load_mw" if panel == "tamu_load_N1125" else "voltage_pu")
        quantity = f"{family}_{expected}"
        expected_unit = entry["unit"][quantity]
    else:
        quantity = expected = entry["quantity"]
        expected_unit = entry["unit"]
    if variable != expected or unit != expected_unit:
        raise ValueError("Training product or unit differs from the robustness_only registry")
    identity = dict(panel_id=panel, registry_entry_id=registry_entry_id, quantity=quantity, unit=unit)

    if source_pkl is not None:
        y = _cache_window(Path(source_pkl), panel, dates, ids, variable, unit, pandas3_python)
    else:
        root = Path(source_dir).resolve()
        grid = pd.DatetimeIndex(dates.view("datetime64[ns]"))
        if family == "epa":
            y = _epa(root, grid, ids)
        elif family == "eea":
            y = _eea(root, panel, grid, ids)
        elif family == "pems":
            y = _pems(root, panel, grid, ids, pandas3_python)
        else:
            raise ValueError(f"{panel} requires --source-pkl")

    if np.isinf(y).any():
        raise ValueError("Infinite later-window reading")
    if quantity in ("vehicle_count", "total_flow") and (y < 0).any():
        raise ValueError("Negative traffic count")
    output = Path(out_dir) / f"eval_{panel}_{registry_entry_id}.npz"
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as folder:
        pending = Path(folder) / output.name
        mask = np.isfinite(y)
        observed = float(mask.mean())
        np.savez(pending, site_ids=ids, dates_eval_ns=dates, Y_eval_raw=y, mask_eval=mask, **identity)
        del y, mask
        _read_eval(pending, dates, ids, identity)
        checksum = digest(pending)
        receipt = pending.with_suffix(".sha256")
        receipt.write_bytes((checksum + "\n").encode())
        pending.replace(output)
        receipt.replace(output.with_suffix(".sha256"))
    print(json.dumps(dict(panel=panel, registry_entry_id=registry_entry_id, n_slots=len(dates),
                          n_sites=len(ids), observed_fraction=observed, eval_npz_sha256=checksum)))
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--registry-entry-id", required=True)
    parser.add_argument("--panel", required=True)
    parser.add_argument("--dev-root", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--pandas3-python", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--source-pkl", type=Path)
    source.add_argument("--source-dir", type=Path)
    return materialize(**vars(parser.parse_args(argv)))


if __name__ == "__main__":
    main()
