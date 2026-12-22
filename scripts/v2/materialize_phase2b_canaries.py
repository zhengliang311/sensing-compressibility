"""Build cutoff-only river and distribution feeder panels from acquisition caches.

FeederBW requires cutoff-aligned row groups by default. With straddling groups
enabled, it filters streamed batches before aggregation.
"""
import argparse
from collections import Counter
from datetime import date, timedelta
import gzip
import io
import json
import math
from pathlib import Path
import re
import sys
from time import perf_counter
import zipfile

import networkx as nx
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix

if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.v2 import audit_phase2b_lamah_ce as lama
from scripts.v2.materialize_dev_splits import write_meta
from scripts.v2.materialize_phase2a_canaries import _distance, _sphere, _write_validation
from sensingcompress.v2 import data_loading as dl
from sensingcompress.v2.receipts import digest, load, peak_rss_mb, write

USGS, LAMAH, FEEDER_P, FEEDER_S = dl.PHASE2B
CALENDARS = {
    "usgs": ("2018-01-01", "2021-12-31", "2022-12-31"),
    "lamah": ("2011-01-01", "2014-12-31", "2015-12-31"),
    "feederbw": ("2023-04-01", "2024-06-30", "2024-10-31"),
}


def _calendar(args, name):
    start, stop, end = (getattr(args, name + "_" + key)
                        for key in ("train_start", "train_end", "val_end"))
    step = "h" if name == "feederbw" else "D"
    boundary = stop + timedelta(days=1)
    return (pd.date_range(start, boundary, inclusive="left", freq=step),
            pd.date_range(boundary, end + timedelta(days=1), inclusive="left", freq=step))


def eligible(y, threshold):
    observed = np.isfinite(y)
    keep = (observed.mean(axis=0) >= threshold) & dl.supported_inputs(
        y, observed, min_coverage=.05, min_active_blocks=3)
    if not keep.any():
        raise ValueError("No eligible sites in the training window")
    return keep


def _write_panel(args, panel, ids, graph, train_dates, val_dates, train_y, val_y, metadata,
                 *, domain, unit, nonnegative, n_test_locked, coords=None):
    folder = args.splits_root / panel
    folder.mkdir(parents=True, exist_ok=True)
    metadata.update(train_start=train_dates[0].isoformat(), train_end=train_dates[-1].isoformat(),
                    val_end=val_dates[-1].isoformat(), min_train_coverage=args.min_train_coverage,
                    n_sites=len(ids),
                    train_valid=int(np.isfinite(train_y).sum()), directed_edges=int(graph.nnz))
    write_meta(folder / "meta.npz", graph, ids, domain=domain, unit=unit, nonnegative=nonnegative,
               n_test_locked=n_test_locked, metadata=metadata, coords=coords)
    np.savez(folder / "train.npz", Y_train_raw=train_y, mask_train=np.isfinite(train_y),
             dates_train_ns=train_dates.to_numpy(dtype="datetime64[ns]").view(np.int64))
    _write_validation(args.splits_root, panel, val_dates, val_y)
    print(f"{panel}: {len(ids)} sites, {len(train_dates)} train, {len(val_dates)} validation", flush=True)


def contract_directed_graph(full_ids, full_edges, keep_ids):
    """Suppress excluded gauges, then retain the cover relation of the river DAG."""
    full, keep = set(full_ids), set(keep_ids)
    graph = nx.DiGraph()
    graph.add_nodes_from(full)
    graph.add_edges_from((u, v) for u, v in full_edges if u in full and v in full)
    n_raw = graph.number_of_edges()
    if not nx.is_directed_acyclic_graph(graph):
        raise ValueError("River routing must be a DAG")
    for node in full - keep:
        children = list(graph.successors(node))
        for parent in list(graph.predecessors(node)):
            graph.add_edges_from((parent, child) for child in children)
        graph.remove_node(node)
    edges = sorted(nx.transitive_reduction(graph).edges())
    return edges, dict(n_raw_edges=n_raw, n_contracted_edges=len(edges), is_dag=True)


def _epsg3035_to_wgs84(x, y):
    """Exact inverse Lambert Azimuthal Equal-Area (EPSG:3035 GRS80) -> (lat, lon) deg."""
    a = 6378137.0
    f = 1.0 / 298.257222101
    e2 = 2.0 * f - f * f
    e = math.sqrt(e2)
    phi0 = math.radians(52.0)
    lam0 = math.radians(10.0)
    fe, fn = 4321000.0, 3210000.0

    def q_of(phi):
        s = math.sin(phi)
        return (1.0 - e2) * (s / (1.0 - e2 * s * s) - math.log((1.0 - e * s) / (1.0 + e * s)) / (2.0 * e))

    qp = q_of(math.pi / 2.0)
    q0 = q_of(phi0)
    beta0 = math.asin(q0 / qp)
    rq = a * math.sqrt(qp / 2.0)
    d_scale = a * math.cos(phi0) / (math.sqrt(1.0 - e2 * math.sin(phi0) ** 2) * rq * math.cos(beta0))

    dx = (np.asarray(x, dtype=float) - fe) / d_scale
    dy = (np.asarray(y, dtype=float) - fn) * d_scale
    rho = np.hypot(dx, dy)
    ce = 2.0 * np.arcsin(np.clip(rho / (2.0 * rq), -1.0, 1.0))
    sin_c, cos_c = np.sin(ce), np.cos(ce)
    safe_rho = np.where(rho > 0, rho, 1.0)
    beta = np.where(rho > 0, np.arcsin(np.clip(cos_c * math.sin(beta0) + dy * sin_c * math.cos(beta0) / safe_rho, -1.0, 1.0)), beta0)
    lam = lam0 + np.where(rho > 0, np.arctan2(dx * sin_c, rho * math.cos(beta0) * cos_c - dy * math.sin(beta0) * sin_c), 0.0)
    e4, e6 = e2 * e2, e2 * e2 * e2
    phi = (beta
           + (e2 / 3.0 + 31.0 * e4 / 180.0 + 517.0 * e6 / 5040.0) * np.sin(2.0 * beta)
           + (23.0 * e4 / 360.0 + 251.0 * e6 / 3780.0) * np.sin(4.0 * beta)
           + (761.0 * e6 / 45360.0) * np.sin(6.0 * beta))
    return np.column_stack((np.degrees(phi), np.degrees(lam)))


def _normalize_wgs84_coords(coords):
    """Return WGS84 (lat, lon) degrees array or None; converts EPSG:3035 meters automatically."""
    if not np.isfinite(coords).all():
        return None, "missing_fallback_graph_hops"
    lat, lon = coords[:, 0], coords[:, 1]
    if (np.abs(lat) <= 90.0).all() and (np.abs(lon) <= 180.0).all():
        return coords, "EPSG:4326"
    # LamaH-CE Gauge_attributes.csv stores EPSG:3035 ETRS89/LAEA meters in lon(x)/lat(y) columns.
    if ((lon >= 2.5e6) & (lon <= 7.5e6) & (lat >= 1.3e6) & (lat <= 5.5e6)).all():
        return _epsg3035_to_wgs84(lon, lat), "EPSG:3035->EPSG:4326"
    return None, "non_wgs84_fallback_graph_hops"


def _routing(full_ids, full_edges, ids, sites, *, weighted):
    edges, stats = contract_directed_graph(full_ids, full_edges, ids)
    index = {site: i for i, site in enumerate(ids)}
    src = [index[u] for u, _ in edges]
    dst = [index[v] for _, v in edges]
    raw_coords = np.array([[lama._number(site.get(name)) for name in ("lat", "lon")]
                           for site in sites], dtype=float)
    coords, crs_note = _normalize_wgs84_coords(raw_coords)
    stats["coords_crs"] = crs_note
    weights = np.ones(len(edges))
    if weighted and coords is not None and len(edges):
        km = _distance(_sphere(coords), src, dst)
        known = np.isfinite(km)
        weights[known] = np.exp(-km[known] / 50.)
        stats["n_missing_distance"] = int((~known).sum())
    graph = csr_matrix((weights, (src, dst)), shape=(len(ids), len(ids)))
    # Sentinel stratification uses graph hops without a complete set of WGS84 positions.
    return graph, stats, coords


def _through(stream, delimiter, count=1):
    """Consume just the requested fields, including their final delimiter."""
    data = bytearray()
    while char := stream.read(1):
        data += char
        if char == delimiter:
            count -= 1
            if not count:
                break
    return data


def _usgs_records(path, offsets):
    """Read the acquirer's data array of [day, value, unit, approval, [qualifiers]]."""
    with gzip.open(path, "rb") as raw, io.BufferedReader(raw) as stream:
        _through(stream, b"[")
        while token := stream.read(1):
            if token == b"]":
                return
            if token != b"[":
                continue
            prefix = _through(stream, b",")
            day = bytes(prefix[:-1].strip(b' \r\n\t"'))
            if day > b"2022-12-31":
                return
            # OGC pages within development need not arrive in date order.
            rest = _through(stream, b"]", 2)
            if day in offsets:
                yield offsets[day], json.loads(token + prefix + rest)


def _usgs_window(root, ids, dates, *, validation=False):
    offsets = {day.encode(): i for i, day in enumerate(dates.strftime("%Y-%m-%d"))}
    y = np.full((len(dates), len(ids)), np.nan)
    clean = np.zeros(y.shape, dtype=bool) if validation else None
    counts = dict(negative=0, nonfinite=0, duplicate_site_days=0, duplicate_value_conflicts=0)
    for j, site in enumerate(ids):
        path = root / "daily_by_site" / f"{site}.json.gz"
        by_day = {}
        for i, (day, raw, unit, status, qualifiers) in _usgs_records(path, offsets):
            flow = lama._number(raw)
            if flow is None:
                counts["nonfinite"] += 1
            elif flow < 0:
                counts["negative"] += 1
            elif unit != "ft^3/s":
                raise ValueError(f"{site} {day}: expected ft^3/s, found {unit!r}")
            else:
                flags = {str(q).upper() for q in qualifiers}
                approved = status == "Approved"
                is_clean = approved and not {"ICE", "E", "ESTIMATED"} & flags
                by_day.setdefault(i, []).append((flow * .028316846592, is_clean, approved, flags))
        for i, records in by_day.items():
            if len(records) == 1:
                value, is_clean, _, _ = records[0]
            else:
                counts["duplicate_site_days"] += 1
                flows = [record[0] for record in records]
                if max(flows) - min(flows) > 1e-12:
                    counts["duplicate_value_conflicts"] += 1
                tiers = {}
                for flow, is_clean, approved, flags in records:
                    # BACKWATER lowers priority but does not itself invalidate the clean mask.
                    tier = 2 if is_clean and "BACKWATER" not in flags else int(approved)
                    tiers.setdefault(tier, []).append((flow, is_clean))
                tier_flows, tier_clean = zip(*tiers[max(tiers)])
                value = float(np.median(tier_flows))
                is_clean = all(tier_clean)
            y[i, j] = value
            if validation:
                clean[i, j] = is_clean
    return y, clean, counts


def usgs(args):
    root = args.data_root / "usgs_huc05_l0"
    audit = root / "raw_provenance_audit.json"
    if audit.is_file() and load(audit)["dev_val"]["end"] > "2022-12-31":
        raise ValueError("USGS cache contains locked observations after 2022-12-31")
    train, val = _calendar(args, "usgs")
    cohort = load(root / "cutoff_cohort.json")
    with gzip.open(root / "monitoring_locations.json.gz") as stream:
        inventory = {loc["id"]: loc for loc in json.load(stream)["data"]}
    topology = load(root / "nldi_topology.json")
    y, _, invalid = _usgs_window(root, cohort, train)
    keep = eligible(y, args.min_train_coverage)
    ids = np.asarray(cohort)[keep]
    sites = [inventory[site] for site in ids]
    graph, stats, coords = _routing(cohort, topology["edges"], ids, sites, weighted=True)
    areas = [lama._number(site.get("drainage_area")) for site in sites]
    meta = dict(source="USGS OGC HUC 05 Ohio River Basin, 00060/00003",
                variable="daily_mean_discharge", ft3_s_to_m3_s=.028316846592,
                graph="NHDPlusV2 NLDI downstream mainstem, exp(-km/50), unit weight if unknown",
                raw_sites=len(cohort), train_invalid=invalid, **stats,
                drainage_area_km2=[a * 2.589988110336 if a and a > 0 else None for a in areas],
                huc8=[site.get("hydrologic_unit_code") for site in sites],
                state_name=[site.get("state_name") for site in sites])
    val_y, clean, val_invalid = _usgs_window(root, ids, val, validation=True)
    _write_panel(args, USGS, ids, graph, train, val, y[:, keep], val_y, meta, coords=coords,
                 domain="hydrology", unit="m^3/s", nonnegative=True, n_test_locked=731)
    np.savez(args.splits_root / USGS / "val_flags.npz", approved_clean_mask=clean)
    return val_invalid


def _lamah_days(stream, start, end):
    """Read the ordered daily prefix, stopping on the last validation date itself."""
    columns, delimiter = lama._header(stream)
    keys = [lama._key(c) for c in columns]
    year, month, day, q = (keys.index(k) for k in ("yyyy", "mm", "dd", "qobs"))
    sep = delimiter.encode()
    date_fields = max(year, month, day) + 1
    values = np.full((end - start).days + 1, np.nan)
    previous = None
    while fields := _through(stream, sep, date_fields).strip():
        prefix = fields.split(sep)
        when = date(*(int(prefix[i].strip(b' "')) for i in (year, month, day)))
        if when > end:
            break
        line = fields + stream.readline()
        if when < start:
            continue
        if previous and when <= previous:
            raise ValueError(f"Duplicate or unordered LamaH date {when}")
        previous = when
        flow = lama._number(line.split(sep)[q].strip().strip(b'"'))
        if flow is not None and flow >= 0:  # -999 and other negative sentinels stay NaN.
            values[(when - start).days] = flow
        if when == end:
            break
    return values


def lamah(args):
    root = args.data_root / "lamah_ce"
    archive = root / "extracted"
    if not archive.is_dir():
        archive = root / "2_LamaH-CE_daily.tar.gz"
    train, val = _calendar(args, "lamah")
    daily, tables, b_routing = {}, {}, {}
    for path, stream in lama._members(archive, Counter()):
        match = lama.DAILY.search(path.as_posix())
        if match:
            site = lama._identifier(match.group(1))
            if site in daily:
                raise ValueError(f"Duplicate LamaH daily file for gauge {site}")
            daily[site] = _lamah_days(stream, args.lamah_train_start, args.lamah_val_end)
        elif any(p.lower().startswith("b_basins") for p in path.parts):
            # B_basins_intermediate_all holds the complete directed gauge hierarchy (NEXTDOWNID)
            # without overwriting A_basins total upstream area_calc.
            if path.name.lower() in ("gauge_hierarchy.csv", "stream_dist.csv"):
                b_routing[path.name.lower()] = lama._read_metadata(stream)[1]
        elif not any(p.lower().startswith("c_basins") for p in path.parts):
            # Use total upstream area (A) and D_gauges attributes; never C_basins subset.
            tables[path.name.lower()] = lama._read_metadata(stream)[1]
    if not daily:
        raise ValueError("No LamaH D_gauges daily runoff files found")
    attrs = {}
    for name in ("catchment_attributes.csv", "gauge_attributes.csv"):
        for row in tables.get(name, []):
            site = lama._identifier(row["id"])
            attrs.setdefault(site, {}).update({k: v for k, v in row.items() if v})
    routing_candidates = [
        ("B_basins_intermediate_all/1_attributes/Gauge_hierarchy.csv", b_routing.get("gauge_hierarchy.csv")),
        ("B_basins_intermediate_all/1_attributes/Stream_dist.csv", b_routing.get("stream_dist.csv")),
        ("gauge_attributes.csv", tables.get("gauge_attributes.csv")),
        ("stream_dist.csv", tables.get("stream_dist.csv")),
        ("catchment_attributes.csv", tables.get("catchment_attributes.csv")),
    ]
    for name, rows in routing_candidates:
        if rows and "nextdownid" in rows[0]:
            edges = [(lama._identifier(r["id"]), lama._identifier(r["nextdownid"])) for r in rows
                     if r.get("id") and r.get("nextdownid") and lama._identifier(r["nextdownid"]) not in ("", "0")]
            break
    else:
        raise ValueError("No LamaH gauge routing table with nextdown_id")
    cohort = sorted(daily)
    y = np.column_stack([daily[site] for site in cohort])
    keep = eligible(y[:len(train)], args.min_train_coverage)
    ids = np.asarray(cohort)[keep]
    sites = [attrs.get(site, {}) for site in ids]
    full_ids = set(attrs) | set(daily) | {u for u, _ in edges} | {v for _, v in edges}
    graph, stats, coords = _routing(full_ids, edges, ids, sites, weighted=True)
    meta = dict(source="LamaH-CE daily, Zenodo 5153305", variable="qobs",
                graph=f"{name} NEXTDOWNID, exp(-km/50) WGS84 (converted from EPSG:3035)", **stats,
                raw_sites=len(cohort), locked_length="unknown, stopped at validation cutoff",
                drainage_area_km2=[lama._number(site.get("areacalc")) for site in sites])
    for key, field in (("degimpact", "degimpact"), ("regulationclass", "regulation_class")):
        if any(key in site for site in sites):
            meta[field] = [site.get(key) for site in sites]
    _write_panel(args, LAMAH, ids, graph, train, val, y[:len(train), keep], y[len(train):, keep],
                 meta, coords=coords, domain="hydrology", unit="m^3/s", nonnegative=True,
                 n_test_locked=-1)


def _field_name(name):
    return re.sub("[^a-z0-9]", "", name.lower())


def _power_columns(names, symbol):
    """Prefer the total. Otherwise sum all three phases in kW or kVA."""
    label, unit = ("activepower", "w") if symbol == "P" else ("apparentpower", "va")
    phases = {}
    for name in sorted(names, key=lambda n: _field_name(n) != symbol.lower()):
        key = _field_name(name)
        match = re.fullmatch(fr"(?:{symbol.lower()}|{label})(?:total|tot|sum|(?:phase|l)?([123]))?"
                             fr"(?:([km]?){unit})?", key)
        if match:
            phase, prefix = match.groups()
            item = (name, {None: 1., "k": 1., "": .001, "m": 1000.}[prefix])
            if phase is None:
                return [item]
            phases[phase] = item
    if len(phases) == 3:
        return list(phases.values())
    raise ValueError(f"Expected total {symbol} or all three {symbol} phases. Found columns {names}")


def _timestamp_column(schema):
    import pyarrow as pa

    stamp = next((f.name for f in schema if pa.types.is_timestamp(f.type)), None)
    if stamp is not None:
        return stamp
    for pattern in (r"^timestamp_?utc$", r"utc", r"timestamp|date|time"):
        stamp = next((f.name for f in schema if re.search(pattern, f.name, re.I)), None)
        if stamp is not None:
            return stamp
    return None


def _parquet_window(parquet, dates, columns=None, *, weather_stop=None, allow_straddling=False):
    """Select development rows while sealing locked observations after dates[-1]."""
    schema = parquet.schema_arrow
    stamp = _timestamp_column(schema)
    if stamp is None:
        if weather_stop is not None:
            return pd.DataFrame()
        raise ValueError(f"Expected a Parquet timestamp column. Found {schema.names}")
    start, locked = dates[0], dates[-1] + pd.Timedelta(hours=1)
    stop = locked if weather_stop is None else weather_stop
    groups = []
    straddled = False
    for i in range(parquet.num_row_groups):
        stats = parquet.metadata.row_group(i).column(schema.get_field_index(stamp)).statistics
        if stats is None or not stats.has_min_max:
            if weather_stop is not None and not allow_straddling:
                return pd.DataFrame()
            if not allow_straddling:
                raise ValueError(f"Missing timestamp statistics for row group {i}. Cannot isolate locked data")
            groups.append(i)
            straddled = True
            continue
        lo, hi = (v.decode() if isinstance(v, (bytes, bytearray)) else v for v in (stats.min, stats.max))
        first, last = pd.to_datetime([lo, hi], utc=True).tz_localize(None)
        if first >= stop or last < start:
            continue
        if last >= locked:
            if not allow_straddling:
                if weather_stop is not None:
                    return pd.DataFrame()
                raise ValueError(f"Parquet row group {i} straddles the locked cutoff at {locked} UTC. "
                                 "Supply cutoff-aligned row groups")
            straddled = True
        groups.append(i)
    if not groups:
        return pd.DataFrame(index=pd.DatetimeIndex([]))
    fields = None if columns is None else [stamp, *columns]
    if straddled:
        # Stream batches and immediately discard rows >= stop (never aggregating locked rows).
        # Do not break early because multi-feeder weather tables may be ordered by feeder, not time.
        chunks = []
        for batch in parquet.iter_batches(batch_size=65536, row_groups=groups, columns=fields,
                                          use_threads=False):
            part = batch.to_pandas(ignore_metadata=True)
            ts = pd.to_datetime(part.pop(stamp), utc=True).dt.tz_localize(None)
            keep = (ts >= start) & (ts < stop)
            if keep.any():
                kept = part.loc[keep].copy()
                kept.index = ts[keep]
                chunks.append(kept)
        if not chunks:
            return pd.DataFrame(index=pd.DatetimeIndex([]))
        return pd.concat(chunks, axis=0).sort_index()
    frame = parquet.read_row_groups(groups, columns=fields, use_threads=False).to_pandas(
        ignore_metadata=True)
    frame.index = pd.to_datetime(frame.pop(stamp), utc=True).dt.tz_localize(None)
    return frame.loc[(frame.index >= start) & (frame.index < stop)].sort_index()


def _hourly_power(stream, dates, val_start, min_coverage, *, allow_straddling=False):
    import pyarrow.parquet as pq

    parquet = pq.ParquetFile(stream)
    channels = [_power_columns(parquet.schema_arrow.names, symbol) for symbol in ("P", "S")]
    frame = _parquet_window(parquet, dates, [col for parts in channels for col, _ in parts],
                            allow_straddling=allow_straddling)
    # Neither cadence nor hour validity for training can depend on validation.
    train = frame.index[frame.index < val_start].unique()
    if len(train) < 2:
        return np.full((len(dates), 2), np.nan)
    step = (train[1:] - train[:-1]).value_counts().index[0].total_seconds()
    minimum = math.ceil(3600 * min_coverage / step)
    values = pd.DataFrame({key: sum(frame[col] * scale for col, scale in parts)
                           for key, parts in zip(("P", "S"), channels)}, index=frame.index)
    values = values.where(np.isfinite(values))
    values.loc[values.S < 0, "S"] = np.nan
    if values.index.has_duplicates:
        values = values.groupby(level=0).mean()
    hours = values.groupby(values.index.floor("h"))
    return hours.mean().where(hours.count() >= minimum).reindex(dates).to_numpy(dtype=float)


def _weather_profiles(path, sites, dates, val_start, *, allow_straddling=False):
    import pyarrow.parquet as pq

    weather = _parquet_window(pq.ParquetFile(path), dates, weather_stop=val_start,
                              allow_straddling=allow_straddling)
    # Wide tables have one column per feeder. Long tables share meteorological
    # variables and identify each feeder or its weather station/grid cell.
    if set(sites.index).issubset(weather.columns):
        return weather[sites.index].T
    weather.columns = [_field_name(name) for name in weather]
    for key in ("feeder", "feederid", "weatherstationid", "weathergridid", "stationid", "gridid"):
        if key in weather and (key in ("feeder", "feederid") or key in sites):
            ids = sites.index if key in ("feeder", "feederid") else sites[key]
            labels = weather.pop(key).astype(str).str.strip().str.removesuffix(".0")
            values = weather.filter(regex="^(?!.*id$)").select_dtypes(include="number")
            if values.empty:
                return pd.DataFrame()
            return values.groupby(labels).agg(["mean", "std"]).reindex(ids)
    return pd.DataFrame()


def _feeder_graph(root, sites, dates, val_start, *, allow_straddling=False):
    from scipy.spatial.distance import cdist
    from sensingcompress.v2.representation import _adjacency

    weather = root / "weather_data.parquet"
    profiles = (_weather_profiles(weather, sites, dates, val_start, allow_straddling=allow_straddling)
                if weather.exists() else pd.DataFrame())
    source = "train-window weather_data.parquet"
    if profiles.empty or profiles.isna().all(axis=1).any() or not (profiles.nunique() > 1).any():
        source = "pre-cutoff feeder_metadata.csv asset"
        assets = sites.filter(regex="pv|photovoltaic|solar|batter|storage|hp|heatpump|heater|ev|charg|"
                                    "capacity|asset|customer|consumer|house|housing|industry|chp|"
                                    "lighting|kwh|kw|meter|connection|length")
        profiles = assets.apply(pd.to_numeric, errors="coerce")
    sd = profiles.std(ddof=0)
    profiles = profiles.loc[:, sd > 0]
    note = "Netze BW anonymizes feeder coordinates and electrical edges for GDPR. "
    if profiles.empty:
        return csr_matrix((len(sites), len(sites))), note + "No varying proxy features available."
    z = ((profiles - profiles.mean()) / sd[sd > 0]).fillna(0.).to_numpy(dtype=float)
    weights = np.exp(-.5 * cdist(z, z, "sqeuclidean") / z.shape[1])
    return csr_matrix(_adjacency(weights)), note + f"Standardized {source} profiles, Gaussian k=8 proxy."


def _load_feeder_metadata(path, train_end):
    """Collapse time-varying FeederBW metadata strictly to the latest row <= train_end."""
    sites = pd.read_csv(path, sep=None, engine="python", dtype=str)
    sites.columns = [_field_name(name) for name in sites]
    id_col = next((name for name in ("feederid", "feeder", "id") if name in sites), sites.columns[0])
    sites[id_col] = sites[id_col].astype(str).str.strip()
    date_col = next((name for name in ("date", "timestamp", "validfrom") if name in sites), None)
    if date_col is not None:
        parsed = pd.to_datetime(sites[date_col], errors="raise").dt.date
        cutoff = parsed <= train_end
        if not cutoff.any():
            raise ValueError(f"No metadata rows on or before train_end={train_end}")
        sites = sites.loc[cutoff].assign(_meta_date=parsed[cutoff])
        sites = sites.sort_values([id_col, "_meta_date"], kind="mergesort").drop(columns=["_meta_date"])
        sites = sites.groupby(id_col, sort=False).last()
    else:
        sites = sites.set_index(id_col)
        if not sites.index.is_unique:
            raise ValueError("Expected one metadata row per feeder")
    return sites


def _match_feeder_id(member_name, index):
    site = Path(member_name).stem
    if site in index:
        return site
    stripped = re.sub(r"^feeder(?:_measurement_data)?[_-]", "", site, flags=re.I)
    if stripped in index:
        return stripped
    if stripped.isdigit():
        unpadded = stripped.lstrip("0") or "0"
        if unpadded in index:
            return unpadded
        padded = stripped.zfill(3)
        if padded in index:
            return padded
    return stripped


def feederbw(args, manifest):
    root = args.data_root / "feederbw"
    allow_straddling = getattr(args, "allow_straddling_row_groups", False)
    sites = _load_feeder_metadata(root / "feeder_metadata.csv", args.feederbw_train_end)
    train, val = _calendar(args, "feederbw")
    dates = train.append(val)
    # Separate subset requests may extend the same signed/apparent comparison.
    paired_ids = None
    for other in (FEEDER_P, FEEDER_S):
        key = f"{other}/meta.npz"
        if other not in args.panels and key in manifest["sha256"]:
            with np.load(args.splits_root / key, allow_pickle=False) as previous:
                info = json.loads(previous["metadata_json"].item())
                paired_ids = previous["site_ids"]
            calendar = (info["train_start"], info["train_end"], info["val_end"])
            if calendar != (train[0].isoformat(), train[-1].isoformat(), val[-1].isoformat()):
                raise ValueError("FeederBW calendar changed. Materialize P and S together.")
    readings = {}
    for path in sorted(root.glob("feeder_measurement_data_*.zip")):
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                if not name.lower().endswith(".parquet"):
                    continue
                site = _match_feeder_id(name, sites.index)
                if site not in sites.index or site in readings:
                    raise ValueError(f"Expected one metadata record and one Parquet member for {name}")
                with archive.open(name) as stream:
                    readings[site] = _hourly_power(
                        stream, dates, val[0], args.min_hour_coverage,
                        allow_straddling=allow_straddling,
                    )
    if not readings:
        raise ValueError(f"No feeder Parquet members in {root}")
    ids = np.array(sorted(readings))
    power = np.stack([readings[site] for site in ids], axis=1)
    del readings
    keep = eligible(power[:len(train), :, 0], args.min_train_coverage)
    ids = ids[keep]
    if paired_ids is not None and not np.array_equal(paired_ids, ids):
        raise ValueError("FeederBW cohort changed. Materialize P and S together.")
    sites = sites.loc[ids]
    graph, description = _feeder_graph(
        root, sites, dates, val[0],
        allow_straddling=allow_straddling,
    )
    meta = dict(source="Netze BW, Zenodo 17831177", graph=description, timezone="UTC",
                min_hour_coverage=args.min_hour_coverage, membership="Training active power (P)",
                row_group_cutoff_isolation=(
                    "stream_filtered_before_aggregation_locked_discarded"
                    if allow_straddling else "strict_row_group_boundary"
                ),
                locked_length=(
                    "Unknown; single-row-group Parquet batches stream-filtered at < locked UTC prior to aggregation"
                    if allow_straddling else "Unknown, no locked observations decoded"
                ))
    for key in ("groupid", "substationid", "transformerid", "electricalgridid"):
        if key in sites and sites[key].notna().any():
            meta.update(group_column=key, group_ids=sites[key].fillna(pd.Series(ids, index=ids)).tolist())
            break
    for i, (panel, unit) in enumerate(((FEEDER_P, "kW"), (FEEDER_S, "kVA"))):
        if panel in args.panels:
            y = power[:, keep, i]
            _write_panel(args, panel, ids, graph, train, val, y[:len(train)], y[len(train):],
                         dict(meta, variable=("active_power", "apparent_power")[i]),
                         domain="power", unit=unit, nonnegative=(panel == FEEDER_S), n_test_locked=-1)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=Path("data_phase2b"))
    parser.add_argument("--splits-root", type=Path, default=dl.SPLITS)
    parser.add_argument("--panels", type=dl.parse_phase2b_panels, default=list(dl.PHASE2B))
    parser.add_argument("--manifest-path", type=Path, help="Default: <splits-root>/manifest_phase2b.json")
    for name, dates in CALENDARS.items():
        for key, day in zip(("train-start", "train-end", "val-end"), dates):
            parser.add_argument(f"--{name}-{key}", type=date.fromisoformat, default=day)
    parser.add_argument("--min-train-coverage", type=float, default=.70)
    parser.add_argument("--min-hour-coverage", type=float, default=.75)
    parser.add_argument("--allow-straddling-row-groups", action="store_true",
                        help="Stream-filter single-row-group FeederBW Parquets strictly at < locked cutoff")
    args = parser.parse_args(argv)
    path = dl.phase2b_manifest(args.splits_root, args.manifest_path)
    if path.resolve().name.lower() in ("manifest.json", "manifest_phase2a.json"):
        parser.error("Choose a separate Phase 2B manifest")
    if args.usgs_val_end > date(2022, 12, 31):
        parser.error("USGS validation must end by 2022-12-31")
    for name in CALENDARS:
        start, stop, end = (getattr(args, name + "_" + key)
                            for key in ("train_start", "train_end", "val_end"))
        if not start <= stop < end:
            parser.error(f"{name}: require train_start <= train_end < val_end")
    if not (0 <= args.min_train_coverage <= 1 and 0 < args.min_hour_coverage <= 1):
        parser.error("Require 0 <= min_train_coverage <= 1 and 0 < min_hour_coverage <= 1")
    manifest = load(path) if path.exists() else {"sha256": {}}
    start_time = perf_counter()
    audit = {}
    if USGS in args.panels:
        audit["usgs_validation_invalid"] = usgs(args)
    if LAMAH in args.panels:
        lamah(args)
    if FEEDER_P in args.panels or FEEDER_S in args.panels:
        feederbw(args, manifest)
    for panel in args.panels:
        files = ["meta.npz", "train.npz", "val.npz"]
        if panel == USGS:
            files.append("val_flags.npz")
        for name in files:
            key = f"{panel}/{name}"
            manifest["sha256"][key] = digest(args.splits_root / key)
    path.parent.mkdir(parents=True, exist_ok=True)
    write(path, manifest)
    write(args.splits_root / "phase2b_materialization.json",
          dict(panels=args.panels, seconds=perf_counter()-start_time, peak_rss_mb=peak_rss_mb(),
               manifest_path=str(path), **audit))


if __name__ == "__main__":
    main()
