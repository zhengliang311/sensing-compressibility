"""Build matched development controls from local Phase 2B acquisition caches."""
import argparse
import csv
from datetime import date
from pathlib import Path, PurePosixPath
import re
import sys
import tarfile
import zipfile

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial.distance import cdist

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.v2 import audit_phase2b_lamah_ce as lama
from scripts.v2 import materialize_phase2b_canaries as base
from sensingcompress.v2 import data_loading as dl, phase2c_controls as controls
from sensingcompress.v2.receipts import digest, write
from sensingcompress.v2.representation import _adjacency


FEEDER = ("feederbw_4ch_p_mean", "feederbw_4ch_abs_p_mean",
          "feederbw_4ch_mean_abs_p", "feederbw_4ch_s_mean")
LAMAH = ("lamah_ce_L0_q_aspub", "lamah_ce_L0_q_qc_strict")
TASKS = {"feederbw-4ch": ("feederbw", "feederbw4ch", FEEDER),
         "lamah-qc": ("lamah", "lamah_qc", LAMAH),
         "usgs-det": ("usgs", "usgs_det", (base.USGS,))}
VOLTAGE = "voltage_one_phase_V"
REACTIVE = "reactive_power_kVar"


def _minutes(frame, dates, val_start, min_hour_coverage, sample):
    """One common minute population and one hour acceptance decision for P and S."""
    frame = frame.loc[(frame.index >= dates[0]) & (frame.index < dates[-1] + pd.Timedelta(hours=1))]
    frame = frame.rename(columns={"active_power_kW": "P", "apparent_power_kVA": "S"})
    frame = frame.where(np.isfinite(frame))
    frame.index = frame.index.floor("min")
    voltage = frame.loc[(frame.index < val_start) & (frame.index <= sample[-1]), VOLTAGE]
    power = frame.loc[frame.P.notna() & frame.S.ge(0)].drop(columns=VOLTAGE)
    if not frame.index.is_unique:
        voltage = voltage.groupby(level=0).mean()
        power = power.groupby(level=0).mean()
    power["abs_P"] = power.P.abs()
    hours = power.groupby(power.index.floor("h"))
    means = hours[["P", "abs_P", "S"]].mean()
    means = means.loc[hours.size() >= np.ceil(60 * min_hour_coverage)].reindex(dates)
    means.insert(1, "abs_mean", means.P.abs())
    train = means.loc[means.index < val_start]
    cancellation = (train.abs_P - train.abs_mean).mean()
    intensity = None
    if REACTIVE in power:
        past = power.loc[(power.index < val_start) & power[REACTIVE].notna()]
        if not past.empty:
            intensity = float((past[REACTIVE].abs() / past.P.abs().clip(lower=1.)).median())
    return (means.to_numpy(dtype=float), voltage.reindex(sample).to_numpy(dtype=float),
            intensity, lama._number(cancellation))


def voltage_groups(traces):
    """Pairwise-complete Pearson correlation, then exact median distance for candidates."""
    live = np.isfinite(traces)
    obs = live.astype(float)
    # Center first to avoid cancellation around nominal line voltage. All moments
    # below are restricted to the intersection of the two observation masks.
    x = np.where(live, traces - 230., 0.)
    n = obs @ obs.T
    sums = x @ obs.T
    denom = n.clip(min=1)
    ss = (x * x) @ obs.T - sums**2 / denom
    cross = x @ x.T - sums * sums.T / denom
    norm = np.sqrt(ss.clip(min=0) * ss.T.clip(min=0))
    candidates = (n >= 500) & (norm > 0) & (cross >= .999 * norm)
    linked = np.zeros_like(candidates)
    for i, j in zip(*np.where(np.triu(candidates, k=1))):
        overlap = live[i] & live[j]
        linked[i, j] = np.median(np.abs(x[i, overlap] - x[j, overlap])) <= .15
    count, labels = connected_components(csr_matrix(linked), directed=False)
    sizes = np.bincount(labels)
    return [f"vg_{label:03d}" for label in labels], dict(
        n_groups=count, n_multi_feeder_groups=int((sizes > 1).sum()), max_group_size=int(sizes.max()))


def _weather_graph(root, ids, dates, stop):
    """Gaussian k=8 weather proxy. Fit both profiles and scaling on [start, stop)."""
    sites = base._load_feeder_metadata(root / "feeder_metadata.csv",
                                       (stop - pd.Timedelta(seconds=1)).date()).reindex(ids)
    profiles = base._weather_profiles(root / "weather_data.parquet", sites, dates, stop,
                                      allow_straddling=True)
    if profiles.empty or profiles.isna().all(axis=1).any():
        raise ValueError(f"Incomplete feeder weather coverage before {stop}")
    sd = profiles.std(ddof=0)
    profiles = profiles.loc[:, sd > 0]
    if profiles.empty:
        return csr_matrix((len(ids), len(ids)))
    z = ((profiles - profiles.mean()) / sd[sd > 0]).fillna(0.).to_numpy(dtype=float)
    return csr_matrix(_adjacency(np.exp(-.5 * cdist(z, z, "sqeuclidean") / z.shape[1])))


def feederbw(args):
    import pyarrow.parquet as pq

    root = args.data_root / "feederbw"
    train, val = base._calendar(args, "feederbw")
    t = len(train)
    if args.origin_stops:
        stops = sorted(set(args.origin_stops))
        if not 0 < stops[0] <= stops[-1] < t:
            raise ValueError("Weather origins must be exclusive row offsets inside training")
    else:
        cv, replay = controls.calendar_plan(t)
        stops = [cv[0], *replay[:-1]]
    # Sentinel groups are fixed at the first selection origin, before any replay.
    grouping_cutoff = train[stops[0]]
    stride = 15 if stops[0] * 60 >= 500 * 15 else 1
    sample = pd.date_range(train[0], grouping_cutoff, freq=f"{stride}min", inclusive="left")
    dates = train.append(val)
    sites = base._load_feeder_metadata(root / "feeder_metadata.csv", args.feederbw_train_end)
    readings = {}
    for path in sorted(root.glob("feeder_measurement_data_*.zip")):
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                if not name.lower().endswith(".parquet"):
                    continue
                site = base._match_feeder_id(name, sites.index)
                if site not in sites.index or site in readings:
                    raise ValueError(f"Expected one metadata record and one Parquet member for {name}")
                with archive.open(name) as stream:
                    parquet = pq.ParquetFile(stream)
                    columns = ["active_power_kW", "apparent_power_kVA", VOLTAGE]
                    if REACTIVE in parquet.schema_arrow.names:
                        columns.append(REACTIVE)
                    frame = base._parquet_window(parquet, dates, columns, allow_straddling=True)
                    if not frame.empty:
                        readings[site] = _minutes(frame, dates, val[0], args.min_hour_coverage, sample)
    if not readings:
        raise ValueError(f"No development feeder measurements in {root}")
    ids = np.array(sorted(readings))
    power = np.stack([readings[site][0] for site in ids], axis=1)
    keep = base.eligible(power[:t, :, 0], args.min_train_coverage)
    ids = ids[keep]
    groups, stats = voltage_groups(np.stack([readings[site][1] for site in ids]))
    graph = _weather_graph(root, ids, dates, val[0])
    origins = {}
    for end in stops:
        edges = _weather_graph(root, ids, dates, train[end]).tocoo()
        upper = edges.row < edges.col
        origins[str(end)] = dict(origin_stop=train[end].isoformat(),
                                 edges=list(zip(edges.row[upper].tolist(), edges.col[upper].tolist(),
                                                edges.data[upper].tolist())))
    write(args.splits_root / "origin_weather_graphs.json",
          dict(site_ids=ids.tolist(), timezone="UTC", directed=False, origins=origins))
    meta = dict(source="Netze BW, Zenodo 17831177", timezone="UTC", status="DEV_ONLY",
                graph="Training weather profiles, standardized Gaussian k=8 proxy",
                locked_length="Unknown, straddling batches filtered before aggregation at exclusive UTC cutoff",
                exclusive_stop=(val[-1] + pd.Timedelta(hours=1)).isoformat(),
                min_hour_coverage=args.min_hour_coverage, voltage_sample_minutes=stride,
                voltage_grouping_cutoff_utc=grouping_cutoff.isoformat(),
                voltage_group_ids=groups, group_ids=groups, group_column="voltage_group_ids", **stats,
                reactive_intensity=[readings[site][2] for site in ids],
                within_hour_cancellation=[readings[site][3] for site in ids])
    for i, panel in enumerate(FEEDER):
        y = power[:, keep, i]
        base._write_panel(args, panel, ids, graph, train, val, y[:t], y[t:],
                          dict(meta, variable=panel.removeprefix("feederbw_4ch_")), domain="power",
                          unit="kVA" if i == 3 else "kW", nonnegative=i != 0, n_test_locked=-1)
    return ["origin_weather_graphs.json"]


def _members(archive):
    """Include the auxiliary tables skipped by the Phase 2B discharge reader."""
    def wanted(path):
        name = path.as_posix()
        return (lama.DAILY.search(name) or path.name.lower() in lama.ATTRIBUTES
                or re.search("gap|interp|missing|appendix", name, re.I))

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


def _daily(stream, start, end):
    """Inspect only a date prefix if the ordered file skips the final development day."""
    columns, delimiter = lama._header(stream)
    keys = [lama._key(c) for c in columns]
    ymd = [keys.index(k) for k in ("yyyy", "mm", "dd")]
    q, eq, outlier = (keys.index(k) for k in ("qobs", "qceq", "qcol"))
    sep = delimiter.encode()
    n = (end - start).days + 1
    values = np.full(n, np.nan)
    flags = np.zeros((n, 2), dtype=bool)
    previous = None
    while prefix := base._through(stream, sep, max(ymd) + 1).strip():
        fields = prefix.split(sep)
        day = date(*(int(fields[i].strip(b' "')) for i in ymd))
        if day > end:
            break
        rest = stream.readline()
        if day < start:
            continue
        if previous is not None and day <= previous:
            raise ValueError(f"Duplicate or unordered LamaH day {day}")
        previous = day
        fields = (prefix + rest).split(sep)
        i = (day - start).days
        flow = lama._number(fields[q].strip().strip(b'"'))
        if flow is not None and flow >= 0:
            values[i] = flow
        flags[i] = [lama._number(fields[j].strip().strip(b'"')) == 1 for j in (eq, outlier)]
        if day == end:
            break
    return values, flags


def _gap_summary(path, stream, start, boundary, end):
    """Summarize dated original-gap records independently of the two daily flags."""
    result = dict(path=path.as_posix(), status="inventory_only")
    if path.suffix.lower() not in (".csv", ".tsv", ".txt"):
        return result
    header = stream.readline().decode("utf-8-sig", errors="replace").strip()
    sep = max((";", ",", "\t"), key=header.count)
    keys = [lama._key(k) for k in header.split(sep)]
    stamp = next((k for k in ("date", "datetime", "timestamp", "start", "startdate",
                               "gapstart", "datestart") if k in keys), None)
    ymd = all(k in keys for k in ("yyyy", "mm", "dd"))
    if "qobs" in keys or not (ymd or stamp):
        return result
    duration = next((k for k in ("hours", "durationh", "durationhours", "gaphours") if k in keys), None)
    finish = next((k for k in ("end", "enddate", "gapend", "dateend") if k in keys), None)
    date_idx = [keys.index(k) for k in ("yyyy", "mm", "dd")] if ymd else [keys.index(stamp)]
    date_fields = max(date_idx) + 1
    has_tail = date_fields < len(keys)
    multi_gauge = any(k in keys for k in ("id", "gauge", "gaugeid", "stationid"))
    sep_bytes = sep.encode()
    counts = dict(before_train=0, train=0, val=0)
    first = last = None
    short = 0
    while prefix := (base._through(stream, sep_bytes, date_fields) if has_tail else stream.readline()):
        if not prefix.strip():
            continue
        fields = prefix.split(sep_bytes)
        parts = [fields[i].strip().strip(b'"') for i in date_idx]
        day = date(*map(int, parts)) if ymd else pd.Timestamp(parts[0].decode()).date()
        if day > end:
            if not multi_gauge:
                break
            # Dates can restart at the next gauge. Discard this tail as raw bytes.
            if has_tail:
                stream.readline()
            continue
        line = prefix + stream.readline() if has_tail else prefix
        row = dict(zip(keys, next(csv.reader([line.decode().lstrip("\r\n")], delimiter=sep))))
        if finish and row.get(finish) and pd.Timestamp(row[finish]).date() > end:
            continue
        counts["before_train" if day < start else "train" if day < boundary else "val"] += 1
        first = min(first or day, day)
        last = max(last or day, day)
        hours = lama._number(row.get(duration))
        if hours is not None and 0 < hours <= 6:
            short += 1
    result.update(status="dated_records", counts=counts, n_records=sum(counts.values()),
                  first=first and first.isoformat(), last=last and last.isoformat(),
                  n_at_most_6h=short if duration else None, post_cutoff_payload_parsed=False)
    return result


def lamah(args):
    root = args.data_root / "lamah_ce"
    archive = args.archive or root / "extracted"
    if not args.archive and not archive.is_dir():
        archive = root / "2_LamaH-CE_daily.tar.gz"
    train, val = base._calendar(args, "lamah")
    start, boundary, end = train[0].date(), val[0].date(), val[-1].date()
    daily, attrs, routing, gaps = {}, {}, [], []
    for path, stream in _members(archive):
        match = lama.DAILY.search(path.as_posix())
        name = path.name.lower()
        if match:
            site = lama._identifier(match.group(1))
            if site in daily:
                raise ValueError(f"Duplicate daily file for gauge {site}")
            daily[site] = _daily(stream, start, end)
        elif name not in lama.ATTRIBUTES:
            gaps.append(_gap_summary(path, stream, start, boundary, end))
        elif not any(p.lower().startswith("c_basins") for p in path.parts):
            intermediate = any(p.lower().startswith("b_basins") for p in path.parts)
            rows = lama._read_metadata(stream)[1]
            if rows and "nextdownid" in rows[0]:
                routing.append((not intermediate, name != "gauge_hierarchy.csv", str(path), rows))
            if not intermediate and name in ("gauge_attributes.csv", "catchment_attributes.csv"):
                for row in rows:
                    site = lama._identifier(row["id"])
                    attrs.setdefault(site, {}).update({k: v for k, v in row.items() if v})
    if not daily or not routing:
        raise ValueError("Expected daily LamaH discharge and NEXTDOWNID routing")
    _, _, source, routes = min(routing)
    edges = [(lama._identifier(r["id"]), lama._identifier(r["nextdownid"])) for r in routes
             if r.get("id") and r.get("nextdownid") and lama._identifier(r["nextdownid"]) != "0"]
    cohort = sorted(daily)
    y = np.column_stack([daily[site][0] for site in cohort])
    flags = np.stack([daily[site][1] for site in cohort], axis=1)
    t = len(train)
    keep = base.eligible(y[:t], args.min_train_coverage)
    ids = np.asarray(cohort)[keep]
    sites = [attrs.get(site, {}) for site in ids]
    full = set(attrs) | set(cohort) | {node for edge in edges for node in edge}
    graph, stats, coords = base._routing(full, edges, ids, sites, weighted=True)

    def counts(block):
        return dict(qceq=int(block[..., 0].sum()), qcol=int(block[..., 1].sum()),
                    either=int(block.any(axis=-1).sum()))

    def periods(data):
        return dict(train=counts(data[:t]), val=counts(data[t:]))

    audit = dict(train_start=start.isoformat(), val_start=boundary.isoformat(),
                 val_end=end.isoformat(), gap_members=gaps, global_counts=periods(flags),
                 per_gauge={site: periods(daily[site][1]) for site in cohort},
                 cohort_counts=periods(flags[:, keep]), raw_gauges=len(cohort), kept_gauges=len(ids))
    write(args.splits_root / "lamah_qc_audit.json", audit)
    meta = dict(source="LamaH-CE daily, Zenodo 5153305", variable="qobs",
                graph=f"{source} NEXTDOWNID, exp(-km/50)", **stats,
                locked_length="Unknown, stopped at validation cutoff",
                drainage_area_km2=[lama._number(site.get("areacalc")) for site in sites],
                degimpact=[site.get("degimpact") for site in sites],
                degimpact_policy="retrospective_diagnostic_only_never_prospective")
    y, flags = y[:, keep], flags[:, keep]
    clean = np.isfinite(y) & ~flags.any(axis=-1)
    for panel, values in zip(LAMAH, (y, np.where(clean, y, np.nan))):
        base._write_panel(args, panel, ids, graph, train, val, values[:t], values[t:],
                          dict(meta, qc_policy=panel.removeprefix("lamah_ce_L0_q_")), coords=coords,
                          domain="hydrology", unit="m^3/s", nonnegative=True, n_test_locked=-1)
    mask_path = f"{LAMAH[1]}/val_qc_mask.npz"
    np.savez(args.splits_root / mask_path, val_qc_mask=clean[t:],
             qceq=flags[t:, :, 0], qcol=flags[t:, :, 1])
    return ["lamah_qc_audit.json", mask_path]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", required=True, choices=TASKS)
    parser.add_argument("--data-root", type=Path, default=Path("data_phase2b"))
    parser.add_argument("--splits-root", type=Path, help="Defaults to a task-specific Phase 2C directory")
    parser.add_argument("--archive", type=Path, help="LamaH daily tar.gz or extracted directory")
    parser.add_argument("--min-train-coverage", type=float, default=.70)
    parser.add_argument("--min-hour-coverage", type=float, default=.75)
    parser.add_argument("--origin-stops", type=lambda s: [int(v) for v in s.split(",")],
                        help="Comma-separated exclusive training row offsets for weather graphs")
    for domain, calendar in base.CALENDARS.items():
        for key, day in zip(("train-start", "train-end", "val-end"), calendar):
            parser.add_argument(f"--{domain}-{key}", type=date.fromisoformat, default=day)
    args = parser.parse_args(argv)
    domain, label, panels = TASKS[args.task]
    start, stop, end = (getattr(args, f"{domain}_{k}") for k in ("train_start", "train_end", "val_end"))
    if not start <= stop < end <= date.fromisoformat(base.CALENDARS[domain][-1]):
        parser.error(f"Require train_start <= train_end < val_end <= {base.CALENDARS[domain][-1]}")
    if not (0 <= args.min_train_coverage <= 1 and 0 < args.min_hour_coverage <= 1):
        parser.error("Invalid training or hourly coverage")
    root = args.splits_root = args.splits_root or dl.DATA / f"v2_splits_phase2c_{label}"
    manifest = root / f"manifest_phase2c_{label}.json"
    if domain == "usgs" and (root.resolve() == dl.SPLITS.resolve() or
                             (root / "manifest_phase2b.json").exists() or (root / base.USGS).exists()):
        parser.error("USGS re-materialization needs a clean, separate Phase 2C splits root")
    root.mkdir(parents=True, exist_ok=True)
    if domain == "usgs":
        invalid = base.usgs(args)
        write(root / "usgs_validation_invalid.json", invalid)
        extras = [f"{base.USGS}/val_flags.npz", "usgs_validation_invalid.json"]
    elif domain == "lamah":
        extras = lamah(args)
    else:
        extras = feederbw(args)
    # Keep the split inventory compatible with receipts.verify_splits.
    files = [f"{panel}/{part}.npz" for panel in panels for part in ("meta", "train", "val")]
    files.extend(key for key in extras if key.endswith(".npz") or key == "origin_weather_graphs.json")
    write(manifest, dict(panels=panels, auxiliary_files=extras,
                         sha256={key: digest(root / key) for key in files}))


if __name__ == "__main__":
    main()
