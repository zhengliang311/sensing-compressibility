"""Audit the daily LamaH-CE archive (Zenodo 5153305) without extracting it."""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import tarfile
from collections import Counter, defaultdict
from datetime import date
from graphlib import CycleError, TopologicalSorter
from pathlib import Path, PurePosixPath

import numpy as np

DEFAULT_CUTOFF = "2015-12-31"
ATTRIBUTES = ("gauge_attributes.csv", "catchment_attributes.csv", "gauge_hierarchy.csv", "stream_dist.csv")
DAILY = re.compile(r"(?:^|/)D_gauges/2_timeseries/daily/ID_([^/]+)\.csv$", re.I)


def _members(archive: Path, inventory: Counter):
    """Open just the requested tables, in archive order to avoid gzip rewinds."""
    def wanted(path):
        inventory[path.parts[:2]] += 1
        return path.name.lower() in ATTRIBUTES or DAILY.search(path.as_posix())

    if archive.is_dir():
        for file in sorted(archive.rglob("*")):
            path = PurePosixPath(file.relative_to(archive))
            if file.is_file() and wanted(path):
                with file.open("rb") as stream:
                    yield path, stream
    else:
        with tarfile.open(archive, "r:gz") as tar:
            for member in tar:
                path = PurePosixPath(member.name)
                if member.isfile() and wanted(path):
                    with tar.extractfile(member) as stream:
                        yield path, stream


def _top_level_counts(inventory):
    roots = {parts[0] for parts in inventory}
    wrapped = len(roots) == 1 and any(
        len(parts) == 2 and parts[1].lower() == "d_gauges" for parts in inventory
    )
    counts = Counter()
    for parts, n in inventory.items():
        counts[parts[1] if wrapped else parts[0]] += n
    return dict(counts)


def _header(stream):
    line = stream.readline().decode("utf-8-sig").strip()
    delimiter = ";" if ";" in line else ","
    return [s.strip() for s in next(csv.reader([line], delimiter=delimiter))], delimiter


def _key(name):
    return re.sub("[^a-z0-9]", "", name.lower())


def _identifier(value):
    value = value.strip().removesuffix(".0")
    return str(int(value)) if value.isdecimal() else value


def _number(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _read_daily(stream, name, cutoff, schemas, flags, sentinels):
    columns, delimiter = _header(stream)
    schemas[tuple(columns), delimiter] += 1
    keys = [_key(c) for c in columns]
    try:
        y, m, d, q = (keys.index(c) for c in ("yyyy", "mm", "dd", "qobs"))
    except ValueError as exc:
        raise ValueError(f"{name}: expected YYYY, MM, DD and qobs in {columns}") from exc
    quality = {i: flags[c] for i, c in enumerate(columns)
               if re.search("flag|qc|check|qual|interp|fill|gap", c, re.I)}
    separator = delimiter.encode()
    last_date_field = max(y, m, d)

    def calendar_day(line):
        prefix = line.split(separator, last_date_field + 1)
        return date(*(int(prefix[i].strip(b'"')) for i in (y, m, d)))

    start = end = None
    rows = 0
    valid = Counter()
    for line in stream:
        if not line.strip():
            continue
        day = calendar_day(line)
        if start is None:
            start = day
        if day > cutoff:
            # Ordered daily files: after the cutoff only read the final date prefix.
            tail = line
            for remaining in stream:
                if remaining.strip():
                    tail = remaining
            end = calendar_day(tail)
            break
        if end is not None and day <= end:
            raise ValueError(f"{name}: duplicate or unordered development date {day}")
        end = day
        rows += 1
        fields = line.decode("utf-8").rstrip("\r\n").split(delimiter)
        for i, counts in quality.items():
            counts[fields[i].strip(' "')] += 1
        flow = _number(fields[q].strip(' "'))
        if flow is None:
            continue
        if flow < 0:
            sentinels[str(int(flow)) if flow.is_integer() else str(flow)] += 1
            continue
        valid[day.year] += 1
    return start, end, rows, valid


def _summarize_daily(observations, cutoff, schemas, flags, sentinels):
    start = min((s for s, _, _, _ in observations.values() if s), default=None)
    end = max((e for _, e, _, _ in observations.values() if e), default=None)
    rows = sum(n for _, _, n, _ in observations.values())
    n_valid = sum(sum(v.values()) for _, _, _, v in observations.values())
    # Shared calendar denominators also charge gauges for absent days and late starts.
    years = list(range(start.year, cutoff.year + 1)) if rows else []
    days = [(min(cutoff, date(y, 12, 31)) - max(start, date(y, 1, 1))).days + 1
            for y in years]
    total_days = sum(days)
    return {
        "n_files": len(observations),
        "schemas": [{"columns": list(cols), "delimiter": sep, "n_files": n}
                    for (cols, sep), n in sorted(schemas.items())],
        "min_date": start.isoformat() if start else None,
        "max_date": end.isoformat() if end else None,
        "n_dev_rows": rows, "n_valid": n_valid, "n_missing": rows - n_valid,
        "missing_fraction": (rows - n_valid) / rows if rows else None,
        "negative_sentinel_counts": dict(sentinels),
        "n_minus_999": sentinels["-999"],
        "minus_999_fraction": sentinels["-999"] / rows if rows else None,
        "quality_flags": dict(flags),
        "coverage_start": start.isoformat() if rows else None,
        "coverage_end": cutoff.isoformat(),
        "coverage_by_gauge": {
            g: sum(v.values()) / total_days if total_days else None
            for g, (_, _, _, v) in observations.items()
        },
        "years": years, "calendar_days_by_year": days,
        "valid_days_by_year": {
            g: [v[y] for y in years] for g, (_, _, _, v) in observations.items()
        },
    }


def _read_metadata(stream):
    columns, delimiter = _header(stream)
    keys = [_key(c) for c in columns]
    with io.TextIOWrapper(stream, encoding="utf-8", errors="replace") as text:
        rows = [dict(zip(keys, row)) for row in csv.reader(text, delimiter=delimiter) if row]
    return columns, rows


def _routing(tables, gauges):
    """Prefer explicit gauge routing (Gauge_hierarchy / B_basins Stream_dist), never C_basins low-impact subset."""
    def route_priority(path):
        parts = [p.lower() for p in path.parts]
        name = path.name.lower()
        is_c = any(p.startswith("c_basins") for p in parts)
        is_b = any(p.startswith("b_basins") for p in parts)
        rank = {"gauge_hierarchy.csv": 0, "stream_dist.csv": 1, "gauge_attributes.csv": 2,
                "catchment_attributes.csv": 3}.get(name, 9)
        return (is_c, not is_b and name != "gauge_attributes.csv", rank, str(path))

    source = None
    edges = set()
    for path in sorted(tables, key=route_priority):
        columns, rows = tables[path]
        keys = {_key(c) for c in columns}
        up = next((k for k in ("idup", "upid", "idupstream", "fromid", "idfrom", "id")
                   if k in keys), None)
        down = next((k for k in ("nextdownid", "idnext", "iddown", "downid", "iddownstream",
                                 "toid", "idto")
                     if k in keys), None)
        if up and down:
            source = str(path)
            edges = {(_identifier(r[up]), _identifier(r[down])) for r in rows
                     if r.get(up) and r.get(down) and _identifier(r[down]) not in ("", "0")}
            break
    graph = {g: set() for g in gauges}
    sorter = TopologicalSorter()
    internal = {(u, v) for u, v in edges if u in gauges and v in gauges}
    for u, v in internal:
        sorter.add(v, u)
        graph[u].add(v)
        graph[v].add(u)
    try:
        sorter.prepare()
        is_dag = True
    except CycleError:
        is_dag = False
    components = 0
    unseen = set(gauges)
    while unseen:
        components += 1
        stack = [unseen.pop()]
        while stack:
            for neighbor in graph[stack.pop()]:
                if neighbor in unseen:
                    unseen.remove(neighbor)
                    stack.append(neighbor)
    return {
        "routing_source": source, "n_directed_edges": len(internal),
        "is_dag": is_dag if source else None, "n_components": components if source else None,
    }


def _summarize_metadata(tables, observations):
    all_tables = dict(tables)

    def priority(path):
        # A contains total upstream catchments. B/C describe intermediate areas.
        return (ATTRIBUTES.index(path.name.lower()),
                not any(p.lower().startswith("a_basins") for p in path.parts), str(path))

    selected = {}
    for path in sorted(tables, key=priority):
        selected.setdefault(path.name.lower(), path)
    tables = {path: tables[path] for path in selected.values()}

    def records(kind):
        if kind not in selected:
            return {}
        return {_identifier(row["id"]): row for row in tables[selected[kind]][1]}

    stations = records("gauge_attributes.csv")
    basins = records("catchment_attributes.csv")
    gauges = set(stations) or set(basins) or set(observations)
    attributes = {}
    for gauge in gauges:
        attrs = basins.get(gauge, {}).copy()
        attrs.update({k: v for k, v in stations.get(gauge, {}).items() if v})
        attributes[gauge] = attrs
    areas, coordinates, projected = [], [], []
    for row in attributes.values():
        area = _number(row.get("areacalc"))
        if area is not None and area > 0:
            areas.append(area)
        lon = _number(row.get("lon", row.get("longitude")))
        lat = _number(row.get("lat", row.get("latitude")))
        if lon is not None and lat is not None:
            if abs(lon) <= 180 and abs(lat) <= 90:
                coordinates.append((lon, lat))
            elif 2.5e6 <= lon <= 7.5e6 and 1.3e6 <= lat <= 5.5e6:
                projected.append((lon, lat))
    area_summary = {"n": len(areas)}
    if areas:
        area_summary.update(zip(("min", "p25", "median", "p75", "max"),
                                np.percentile(areas, [0, 25, 50, 75, 100]).tolist()))
    coords = {"n_lon_lat": len(coordinates), "n_projected_epsg3035": len(projected)}
    if coordinates:
        lon, lat = zip(*coordinates)
        coords.update(lon=[min(lon), max(lon)], lat=[min(lat), max(lat)])
    summary = {
        "metadata_columns": {str(p): cols for p, (cols, _) in tables.items()},
        "n_gauges": len(gauges), "n_gauges_without_daily": len(gauges - observations.keys()),
        "n_extra_daily_files": len(observations.keys() - gauges),
        "area_calc": area_summary, "coordinates": coords,
        **{k: dict(Counter(r[k] for r in attributes.values() if k in r))
           for k in ("degimpact", "typimpact", "crs", "epsg")},
        **_routing(all_tables, gauges),
    }
    return summary, gauges


def audit_lamah_ce(archive: Path, dev_cutoff_date: str = DEFAULT_CUTOFF) -> dict:
    """Return raw date bounds and development-only flow availability and flags."""
    cutoff = date.fromisoformat(dev_cutoff_date)
    inventory, schemas, sentinels = Counter(), Counter(), Counter()
    flags = defaultdict(Counter)
    tables, observations = {}, {}
    for path, stream in _members(Path(archive), inventory):
        match = DAILY.search(path.as_posix())
        if match:
            gauge = _identifier(match.group(1))
            if gauge in observations:
                raise ValueError(f"Multiple daily runoff files for gauge {gauge}")
            observations[gauge] = _read_daily(stream, path, cutoff, schemas, flags, sentinels)
        else:
            tables[path] = _read_metadata(stream)
    if not observations:
        raise ValueError("No D_gauges/2_timeseries/daily/ID_*.csv files found")
    metadata, gauges = _summarize_metadata(tables, observations)
    daily = _summarize_daily(observations, cutoff, schemas, flags, sentinels)
    for gauge in gauges - observations.keys():
        daily["coverage_by_gauge"][gauge] = None
        daily["valid_days_by_year"][gauge] = None
    return {
        "zenodo_record": 5153305, "dev_cutoff_date": cutoff.isoformat(),
        "top_level_file_counts": _top_level_counts(inventory),
        "metadata_files": sorted(str(p) for p in tables),
        **metadata, "daily": daily,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--out-json", type=Path)
    parser.add_argument("--dev-cutoff-date", default=DEFAULT_CUTOFF)
    args = parser.parse_args(argv)
    report = audit_lamah_ce(args.archive, args.dev_cutoff_date)
    output = args.out_json or args.archive.parent / "raw_provenance_audit.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    part = output.with_name(output.name + ".part")
    part.write_text(json.dumps(report, allow_nan=False, sort_keys=True) + "\n", encoding="utf-8")
    part.replace(output)
    print(f"Wrote {output}", flush=True)


if __name__ == "__main__":
    main()
