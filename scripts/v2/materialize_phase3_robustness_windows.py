"""Extract one registry-authorized robustness_only window for the temporal runner.

Use --source-pkl for a legacy panel or --source-dir for AirData annual files,
the data/eea directory, WebTRIS reports or PeMS daily station files. Cache masks
reflect finite X_raw values, including interpolation by the legacy producer.
In the manifest, observed_site_counts counts finite output slots per site.
WebTRIS valid_observations and missing_observations count in-window source rows
before aggregating duplicate intervals.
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


def _record_sources(provenance, ids, available, paths):
    """Source membership is independent of whether any readings were finite."""
    if provenance is not None:
        known = set(available)
        provenance.update(matched_sites=[key for key in ids if key in known],
                          absent_sites=[key for key in ids if key not in known],
                          source_files_checked=[str(path) for path in paths])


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
    """Resolve pandas 3 StringDtype / StringArray pickles under pandas 2.x."""

    def _resolve(self, value):
        if (hasattr(value, "factory") and value.factory is pd.StringDtype
                and isinstance(value.args, tuple) and len(value.args) > 1):
            try:
                return super()._resolve(value)
            except TypeError as exc:
                if "StringDtype" not in str(exc):
                    raise
                return pd.StringDtype(self._resolve(value.args[0]))
        try:
            return super()._resolve(value)
        except NotImplementedError:
            if (hasattr(value, "state") and isinstance(value.state, tuple)
                    and len(value.state) == 2):
                arr = self._resolve(value.state[1])
                return pd.array(arr, dtype="string")
            raise


def _cache_window(path, panel, dates, ids, variable, unit, pandas3_python, *, provenance=None):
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
    _record_sources(provenance, ids, source, [path] if checkpoint is None else [path, checkpoint])
    return y


def _hourly_means(series, dates, ids):
    _require_sites(ids, series)
    y = np.full((len(dates), len(ids)), np.nan)
    for j, key in enumerate(ids):
        sums, counts = series[key]
        np.divide(sums, counts, out=y[:, j], where=counts > 0)
    return y


def _epa_rows(path, want, days, *, skip_gmt_boundary_tail=False):
    if path.suffix == ".csv":
        yield from _epa_chunks(path, want, days)
        return
    # Annual AirData archives can contain a Jan-1 GMT tail from US western time zones
    # on Dec 31 local time; drop only when explicitly opted in via --skip-gmt-boundary-tail.
    spillover_day = f"{int(max(days)[:4]) + 1}-01-01"
    with zipfile.ZipFile(path) as archive:
        members = [name for name in archive.namelist()
                   if not name.endswith("/") and name.lower().endswith(".csv")]
        if len(members) != 1:
            raise ValueError(f"{path}: expected one CSV member")
        with archive.open(members[0]) as member, io.TextIOWrapper(
            member, encoding="utf-8-sig", newline=""
        ) as text_stream:
            reader = csv.reader(text_stream)
            header = [_norm_col(c) for c in next(reader)]
            if not want <= set(header):
                raise ValueError(f"{path}: missing EPA columns {sorted(want - set(header))}")
            day_idx = header.index("date_gmt")
            time_idx = header.index("time_gmt")
            keep_cols = [(c, header.index(c)) for c in sorted(want)]
            chunk = []
            for row in reader:
                if not row or len(row) <= max(day_idx, time_idx):
                    continue
                day_val = row[day_idx].strip()
                if day_val not in days:
                    if skip_gmt_boundary_tail and day_val == spillover_day:
                        continue
                    raise ValueError(f"EPA date {day_val} outside authorized GMT calendar")
                time_val = row[time_idx].strip()
                if skip_gmt_boundary_tail and not (time_val.endswith(":00") or time_val.endswith(":00:00")):
                    continue
                chunk.append([row[i] for _, i in keep_cols])
                if len(chunk) >= 250000:
                    yield pd.DataFrame(chunk, columns=[c for c, _ in keep_cols])
                    chunk.clear()
            if chunk:
                yield pd.DataFrame(chunk, columns=[c for c, _ in keep_cols])


def _epa(root, dates, ids, *, skip_gmt_boundary_tail=False, require_complete_roster=True,
         provenance=None):
    if (root / "hourly_pm25_2018_2024" / "raw").is_dir():
        root = root / "hourly_pm25_2018_2024" / "raw"
    days = set(dates.normalize().unique().strftime("%Y-%m-%d"))
    want = {"state_code", "county_code", "site_num", "date_gmt", "time_gmt",
            "parameter_code", "sample_measurement"}
    paths = []
    for year in dates.year.unique():
        path = root / f"hourly_88101_{year}.zip"
        if not path.is_file():
            path = path.with_suffix(".csv")
        if not path.is_file():
            raise FileNotFoundError(f"Missing annual EPA archive for {year} in {root}")
        paths.append(path)

    series = {}
    for path in paths:
        for rows in _epa_rows(path, want, days, skip_gmt_boundary_tail=skip_gmt_boundary_tail):
            rows = rows.rename(columns=_norm_col)
            if not want <= set(rows.columns):
                raise ValueError(f"{path}: missing EPA columns {sorted(want - set(rows.columns))}")
            rows = rows.loc[rows.parameter_code.str.strip() == "88101"].copy()
            rows["key"] = "epa::" + _epa_keys(rows)
            rows = rows.loc[rows.key.isin(ids)].copy()
            if rows.empty:
                continue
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
    _record_sources(provenance, ids, series, paths)
    if provenance is not None:
        provenance.update(require_complete_roster=require_complete_roster,
                          skip_gmt_boundary_tail=skip_gmt_boundary_tail)
    if require_complete_roster:
        _require_sites(ids, series)
    if not series:
        raise ValueError("No matching frozen EPA sites found in raw source")
    y = np.full((len(dates), len(ids)), np.nan)
    for j, key in enumerate(ids):
        if key in series:
            sums, counts = series[key]
            np.divide(sums, counts, out=y[:, j], where=counts > 0)
    return y


def _webtris_report(path, local, day_offsets, n_slots):
    """Check identity and coverage before accepting a site's observations."""
    opener = gzip.open if path.suffix == ".gz" else open
    sums = np.zeros(n_slots)
    counts = np.zeros(n_slots, dtype=np.int32)
    in_window = 0
    with opener(path, "rt", encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        header = [c.strip() for c in next(reader, [])]
        day_i = header.index("Report Date")
        slot_i = header.index("Time Interval")
        vol_i = header.index("Total Volume")
        # The legacy downloader adds the requested site_id to each provider row.
        # A local tag alone cannot override a conflicting provider Site ID.
        site_cols = [i for i, key in enumerate(header) if key in ("site_id", "Site ID")]
        if not site_cols:
            raise ValueError(f"Missing WebTRIS site ID in {path.name}")
        for row in reader:
            if not row:
                continue
            if len(row) <= max(day_i, slot_i, vol_i, *site_cols):
                raise ValueError(f"Incomplete WebTRIS row in {path.name}")
            if any(row[i].strip() != local for i in site_cols):
                raise ValueError(f"WebTRIS report site mismatch in {path.name}")
            offset = day_offsets.get(row[day_i].strip()[:10])
            if offset is None:
                continue
            slot = int(row[slot_i].strip())
            if not 0 <= slot < 96:
                raise ValueError(f"Invalid WebTRIS interval {slot} in {path.name}")
            idx = offset + slot
            if idx >= n_slots:
                raise ValueError(f"WebTRIS interval outside authorized calendar in {path.name}")
            in_window += 1
            vol_str = row[vol_i].strip()
            if not vol_str:
                continue
            val = float(vol_str)
            if not np.isfinite(val):
                continue
            if val < 0:
                raise ValueError(f"Negative WebTRIS volume in {path.name}")
            sums[idx] += val
            counts[idx] += 1
    sums[counts == 0] = np.nan
    return sums, in_window, int(counts.sum())


def _webtris_raw(root, dates, ids, *, allow_absent_sites=None, provenance=None):
    """Read strictly authorized WebTRIS dates from raw per-site CSV/GZ reports."""
    day_offsets = {d.strftime("%Y-%m-%d"): 96 * i for i, d in enumerate(dates[::96])}
    y = np.full((len(dates), len(ids)), np.nan, dtype=np.float64)
    candidates = {}
    for path in sorted(root.glob("site_*.csv*")):
        if path.name.endswith((".csv", ".csv.gz")) and path.is_file():
            stem = path.name.removeprefix("site_").removesuffix(".gz").removesuffix(".csv")
            candidates.setdefault(stem.partition("_")[0], []).append(path)
    allowed = {str(key).removeprefix("webtris::") for key in (allow_absent_sites or ())}
    matched, checked, per_site = set(), [], {}
    for j, full_id in enumerate(ids):
        local = str(full_id).removeprefix("webtris::")
        per_site[full_id] = dict(source_file=None, in_window_rows=0,
                                 valid_observations=0, missing_observations=0)
        for path in candidates.get(local, ()):
            checked.append(path)
            values, rows, valid = _webtris_report(path, local, day_offsets, len(dates))
            if not rows:
                continue
            if full_id in matched:
                raise ValueError(f"Ambiguous in-window WebTRIS reports for {full_id}")
            matched.add(full_id)
            y[:, j] = values
            per_site[full_id] = dict(source_file=str(path), in_window_rows=rows,
                                     valid_observations=valid, missing_observations=rows - valid)
    _record_sources(provenance, ids, matched, checked)
    if provenance is not None:
        provenance["per_site"] = per_site
    for full_id in ids:
        if full_id not in matched and str(full_id).removeprefix("webtris::") not in allowed:
            raise ValueError(f"Missing in-window WebTRIS report for {full_id}")
    return y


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


def _eea(root, panel, dates, ids, *, provenance=None):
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
    _record_sources(provenance, ids, series, [manifest, *sorted(seen)])
    return _hourly_means(series, dates, ids)


def _pems(root, panel, dates, ids, pandas3_python, *, provenance=None):
    districts = (4, 5, 6, 7) if panel == PEMS_L2 else (4,)
    columns = {key.removeprefix("pems::").encode(): j for j, key in enumerate(ids)}
    y = np.full((len(dates), len(ids)), np.nan)
    seen = np.zeros(y.shape, dtype=bool)
    known = set()
    paths = []
    width = 1440 // CADENCE_MINUTES["pems"]
    for district in districts:
        meta = root / f"d{district:02d}_text_meta_{PEMS_META[district]}.txt"
        if meta.is_file():
            paths.append(meta)
            inventory = (_external_axes(meta, pandas3_python)[0] if pandas3_python
                         else _pems_inventory(meta))
            known.update(_station_id("pems", int(x)) for x in inventory.ID.dropna())
        for start in range(0, len(dates), width):
            day = dates[start:start + width]
            path = root / f"d{district:02d}_text_station_5min_{day[0]:%Y_%m_%d}.txt.gz"
            if not path.is_file():
                path = path.with_suffix("")
            paths.append(path)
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
    _record_sources(provenance, ids, known, paths)
    return y


def materialize(dev_root, panel, registry_entry_id, out_dir, *, source_pkl=None,
                source_dir=None, pandas3_python=None, skip_gmt_boundary_tail=False,
                allow_inactive_epa_sites=False):
    entry = robustness_entry(registry_entry_id)
    if panel not in PANELS[entry["provider"]]:
        raise ValueError("Stage 3A panel outside the authorized robustness_only cohort")
    if (source_pkl is None) == (source_dir is None):
        raise ValueError("Provide exactly one of --source-pkl and --source-dir")
    family = panel.split("_", 1)[0]
    dates, _, calendar = _calendar(entry, family)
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

    provenance = {}
    if source_pkl is not None:
        y = _cache_window(Path(source_pkl).resolve(), panel, dates, ids, variable, unit,
                          pandas3_python, provenance=provenance)
    else:
        root = Path(source_dir).resolve()
        grid = pd.DatetimeIndex(dates.view("datetime64[ns]"))
        if family == "epa":
            y = _epa(root, grid, ids, skip_gmt_boundary_tail=skip_gmt_boundary_tail,
                     require_complete_roster=not allow_inactive_epa_sites, provenance=provenance)
        elif family == "eea":
            y = _eea(root, panel, grid, ids, provenance=provenance)
        elif family == "pems":
            y = _pems(root, panel, grid, ids, pandas3_python, provenance=provenance)
        elif family == "webtris":
            y = _webtris_raw(root, grid, ids, provenance=provenance)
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
        provenance["observed_site_counts"] = dict(zip(ids, mask.sum(axis=0).tolist()))
        np.savez(pending, site_ids=ids, dates_eval_ns=dates, Y_eval_raw=y, mask_eval=mask, **identity)
        del y, mask
        _read_eval(pending, dates, ids, identity)
        checksum = digest(pending)
        receipt = pending.with_suffix(".sha256")
        receipt.write_bytes((checksum + "\n").encode())
        manifest = pending.with_suffix(".manifest.json")
        metadata = dict(**identity, calendar=calendar, **provenance)
        manifest.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        pending.replace(output)
        manifest.replace(output.with_suffix(".manifest.json"))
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
    parser.add_argument("--skip-gmt-boundary-tail", action="store_true",
                        help="Drop Jan-1 GMT timezone spillover and non-:00 minutes in raw EPA AirData ZIPs")
    parser.add_argument("--allow-inactive-epa-sites", action="store_true",
                        help="Record inactive frozen sites absent from complete annual EPA sources")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--source-pkl", type=Path)
    source.add_argument("--source-dir", type=Path)
    return materialize(**vars(parser.parse_args(argv)))


if __name__ == "__main__":
    main()
