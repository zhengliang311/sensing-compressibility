"""One primary-88101 source pass and view-specific fixed-stream selection.

The shared stream array and selection/normalization arrays remain on compute
storage. This does not fit graphs or claim a completed geographic boundary.
"""
from __future__ import annotations
import argparse
import csv
import importlib.util
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = "stage1b_epa_88101_shared_training_source_20261031_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
ORIGINAL_NAME = "stage1b_epa_training_source_semantics_20261022_r1"
ORIGINAL = ROOT / "code_snapshots" / ORIGINAL_NAME / (ORIGINAL_NAME + ".py")
SNAPSHOT = ROOT / "code_snapshots" / NAME
OUTPUT = ROOT / "data" / NAME
CONFIG = NAME + ".json"
NODES = ("node002", "node003", "node006")
WEST = ("06", "41", "53", "32", "04")
FITS = {"full_training": (35064, None), "train2018_hold2019": (8760, 17520),
        "train2018_2019_hold2020": (17520, 26304), "train2018_2020_hold2021": (26304, 35064)}
MEMORY_BYTES = 8 * 1024**3


def source_module():
    spec = importlib.util.spec_from_file_location(ORIGINAL_NAME, ORIGINAL)
    module = importlib.util.module_from_spec(spec)
    sys.modules[ORIGINAL_NAME] = module
    spec.loader.exec_module(module)
    return module


def longest_gap(mask, *, np):
    edges = np.diff(np.r_[False, ~mask, False].astype(np.int8))
    starts, stops = np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)
    return int(np.max(stops - starts)) if len(starts) else 0


def select_view(values, stream_keys, *, fit_stop, state_codes, np):
    """Select using fitting coverage/gaps only; never choose a tied monitor."""
    by_site, diagnostics = {}, []
    for column, key in enumerate(stream_keys):
        if state_codes is not None and key[0] not in state_codes:
            continue
        observed = np.isfinite(values[:fit_stop, column])
        count, gap = int(observed.sum()), longest_gap(observed, np=np)
        eligible = count >= math.ceil(0.50 * fit_stop) and gap <= 720
        row = dict(source_column=column, site="-".join(key[:3]), stream_key=list(key),
                   fitting_observed_hours=count, fitting_calendar_hours=fit_stop,
                   longest_fitting_missing_hours=gap, coverage_gap_eligible=eligible)
        diagnostics.append(row)
        by_site.setdefault(row["site"], []).append(row)
    selected, ties, unavailable = [], [], []
    for site, candidates in sorted(by_site.items()):
        eligible = [row for row in candidates if row["coverage_gap_eligible"]]
        if not eligible:
            unavailable.append(site)
            continue
        best = max(row["fitting_observed_hours"] for row in eligible)
        winners = [row for row in eligible if row["fitting_observed_hours"] == best]
        if len(winners) != 1:
            ties.append(dict(site=site, fitting_observed_hours=best,
                             source_columns=[row["source_column"] for row in winners]))
            continue
        selected.append(winners[0])
    columns = np.asarray([row["source_column"] for row in selected], dtype=np.int64)
    fitting = values[:fit_stop, columns]
    center = np.nanmean(fitting, axis=0) if len(columns) else np.empty(0, dtype=np.float64)
    scale = np.maximum(np.nanstd(fitting, axis=0), 1e-6) if len(columns) else np.empty(0, dtype=np.float64)
    return dict(selected=selected, tied_sites=ties, no_eligible_sites=unavailable,
        stream_coverage_gap=diagnostics), columns, center, scale


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def read_primary(original, output, *, np, pd):
    """Read each of the four original primary ZIPs once; never88502."""
    import zipfile
    fields = original.FIELDS + ("latitude", "longitude")
    values, coordinates, archives, counts = {}, {}, {}, []
    start = pd.Timestamp("2018-01-01")
    with (output / "primary_nonhour_rows.csv").open("x", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(("archive_case", *original.FIELDS))
        for year in (2018, 2019, 2020, 2021):
            case = "88101_" + str(year)
            item = original.input_spec(case)
            path = Path(item["path"])
            if not path.is_file() or path.stat().st_size != item["bytes"]:
                raise RuntimeError("fixed original primary archive visibility/size differs")
            total = exact = nonhour = outside = 0
            with zipfile.ZipFile(path) as archive:
                member = next((name for name in archive.namelist() if name.lower().endswith(".csv")), None)
                if member != item["csv_member"]:
                    raise RuntimeError("fixed primary archive member differs")
                with archive.open(member) as source:
                    for frame in pd.read_csv(source, chunksize=100000, dtype=str, keep_default_na=False,
                            low_memory=False, usecols=lambda name: original.normalize(name) in fields):
                        data = frame.rename(columns={name: original.normalize(name) for name in frame.columns})
                        if not set(fields).issubset(data.columns):
                            raise RuntimeError("primary measurement/coordinate fields absent")
                        total += len(data)
                        for name in original.KEY_FIELDS + ("date_gmt", "time_gmt"):
                            data[name] = data[name].astype(str).str.strip()
                        for name, width in (("state_code", 2), ("county_code", 3), ("site_num", 4)):
                            data[name] = data[name].map(lambda x: x.zfill(width) if x else "")
                        dates = pd.to_datetime(data["date_gmt"] + " " + data["time_gmt"], format="mixed", errors="raise")
                        training = (dates >= start) & (dates < pd.Timestamp("2022-01-01"))
                        outside += int((~training).sum())
                        aligned = training & dates.eq(dates.dt.floor("h"))
                        for row in data.loc[training & ~aligned, list(original.FIELDS)].itertuples(index=False, name=None):
                            writer.writerow((case, *row))
                        nonhour += int((training & ~aligned).sum())
                        retained = data.loc[aligned, list(fields)].copy()
                        retained["hour"] = ((dates.loc[aligned] - start) / pd.Timedelta(hours=1)).astype(np.int64)
                        # No numeric measurement conversion occurs outside training.
                        retained["value"] = pd.to_numeric(retained["sample_measurement"], errors="raise")
                        retained["lat"] = pd.to_numeric(retained["latitude"], errors="coerce")
                        retained["lon"] = pd.to_numeric(retained["longitude"], errors="coerce")
                        if retained["parameter_code"].ne("88101").any() or not np.isfinite(retained["value"]).all():
                            raise RuntimeError("primary parameter or recorded finite-value contract differs")
                        exact += len(retained)
                        for key, group in retained.groupby(list(original.KEY_FIELDS), sort=False, dropna=False):
                            key = tuple(map(str, key))
                            if key not in values:
                                values[key] = np.full(35064, np.nan, dtype=np.float64)
                            column = values[key]
                            positions = group["hour"].to_numpy(dtype=np.int64)
                            if len(np.unique(positions)) != len(positions) or np.isfinite(column[positions]).any():
                                raise RuntimeError("new source assembly would overwrite a full stream/hour; no averaging")
                            column[positions] = group["value"].to_numpy(dtype=np.float64)
                            archives.setdefault(key, set()).add(case)
                            pairs = coordinates.setdefault(key, {})
                            for (latitude, longitude), rows in group.groupby(["lat", "lon"], sort=False):
                                if math.isfinite(latitude) and math.isfinite(longitude):
                                    pair = (float(latitude), float(longitude))
                                    pairs[pair] = min(pairs.get(pair, 35064), int(rows["hour"].min()))
            counts.append(dict(case=case, source_rows=total, exact_hour_training_rows=exact,
                               nonhour_training_rows=nonhour, excluded_training_outside_rows=outside))
    keys = sorted(values)
    matrix = np.column_stack([values[key] for key in keys])
    del values
    stream_records = [dict(source_column=i, stream_key=list(key), site="-".join(key[:3]),
        archives=sorted(archives[key]), coordinate_candidates=[dict(latitude=pair[0], longitude=pair[1],
            first_fitting_hour=first) for pair, first in sorted(coordinates[key].items())])
        for i, key in enumerate(keys)]
    return matrix, keys, stream_records, counts


def run(output, original, *, np, pd):
    values, keys, stream_records, counts = read_primary(original, output, np=np, pd=pd)
    expected = (28458012, 4052, 6329)
    observed = tuple(sum(row[name] for row in counts) for name in
                     ("exact_hour_training_rows", "nonhour_training_rows", "excluded_training_outside_rows"))
    if observed != expected or int(np.isfinite(values).sum()) != expected[0]:
        raise RuntimeError("new primary source assembly does not preserve the recorded training scope")
    with (output / "primary_stream_values.npy").open("xb") as stream:
        np.save(stream, values, allow_pickle=False)
    ticks = np.arange(np.datetime64("2018-01-01T00", "us"), np.datetime64("2022-01-01T00", "us"), np.timedelta64(1, "h")).astype(np.int64)
    with (output / "training_timestamps_us.npy").open("xb") as stream:
        np.save(stream, ticks, allow_pickle=False)
    write_json(output / "primary_streams.json", dict(streams=stream_records, value_shape=list(values.shape),
        value_dtype="float64", observed_definition="isfinite(raw stream value); absent isNaN, negative/zero retained"))
    views = []
    for scale, states in (("L1", WEST), ("L2", None)):
        for view, (stop, held_stop) in FITS.items():
            selection, columns, center, spread = select_view(values, keys, fit_stop=stop, state_codes=states, np=np)
            directory = output / (scale + "__" + view)
            directory.mkdir()
            ids = np.asarray([row["site"] for row in selection["selected"]], dtype="U11")
            for filename, array in (("node_ids.npy", ids), ("source_column_indices.npy", columns),
                    ("train_center_pm25.npy", center), ("train_scale_pm25.npy", spread)):
                with (directory / filename).open("xb") as stream:
                    np.save(stream, array, allow_pickle=False)
            geometry = []
            for column in columns:
                candidates = [row for row in stream_records[int(column)]["coordinate_candidates"] if row["first_fitting_hour"] < stop]
                geometry.append(dict(source_column=int(column), candidates=candidates,
                    state="UNIQUE_FINITE_FITTING_PAIR" if len(candidates) == 1 else "GEOMETRY_UNRESOLVED"))
            write_json(directory / "selection.json", dict(scale=scale, view=view, fitting_rows=stop,
                held_stop_rows=held_stop, selection=selection, selected_stream_coordinate_candidates=geometry,
                selection_scope="coverage_gap_eligibility_and_unique_fixed_POC_only_not_completed_geographic_boundary"))
            views.append(dict(scale=scale, view=view, selected_sites=len(columns), tied_sites=len(selection["tied_sites"]),
                no_eligible_sites=len(selection["no_eligible_sites"]),
                selected_geometry_unresolved=sum(row["state"] == "GEOMETRY_UNRESOLVED" for row in geometry)))
    return dict(primary_source_counts=counts, exact_hour_training_observations=expected[0],
        nonhour_observations_preserved=expected[1], distinct_streams=len(keys), views=views)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="PRIMARY_SOURCE_AND_SELECTION_PREPARED_NOT_EXECUTED", output=str(OUTPUT))))
        return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r"t\d+", task) is None
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or any(os.environ.get(name) != "1" for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm CPU/source/runtime/BLAS1 context required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    if memory < MEMORY_BYTES // 1024 or len(os.sched_getaffinity(0)) < 1:
        raise RuntimeError("shared primary source needs one CPU and8GiB actual memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import pandas as pd
    if (sys.version.split()[0], np.__version__, pd.__version__) != ("3.10.14", "2.1.3", "2.2.3"):
        raise RuntimeError("original EPA source runtime differs")
    order = json.loads(Path(SNAPSHOT / CONFIG).read_text(encoding="utf-8"))
    if (order.get("schema") != NAME or order.get("primary_parameter") != "88101"
            or order.get("human_adoption_record") != "logs/stage1b_epa_training_definition_human_adoption_20261031_r1.json"
            or order.get("fitting_views") != {name: dict(fitting_rows=first, held_stop_rows=last) for name, (first, last) in FITS.items()}
            or order.get("western_state_codes") != list(WEST)
            or (order.get("minimum_fitting_completeness"), order.get("maximum_fitting_missing_gap_hours"), order.get("scale_floor")) != (0.50, 720, 1e-6)
            or order.get("ties") != "NOT_SELECTED" or order.get("geographic_boundary_claimed") is not False):
        raise RuntimeError("human-adopted primary source work order differs")
    output = Path(OUTPUT)
    output.mkdir()
    report = run(output, source_module(), np=np, pd=pd)
    report.update(schema=NAME, state="PRIMARY_STREAM_SOURCE_AND_FIT_SELECTION_PUBLISHED_ONLY", scheduler_task_id=task,
        node=node, uid=1004, gid=1008, runtime=dict(python=sys.version.split()[0], numpy=np.__version__, pandas=pd.__version__),
        physical_variable="PM2.5 at a fixed88101 stream in original Micrograms/cubic meter (LC)",
        training_gmt_interval=["2018-01-01T00:00:00", "2022-01-01T00:00:00"], timestamp_unit="microseconds",
        source_passes_per_primary_archive=1, parameter88502_archives_opened=False, nonhour_timestamps_rounded=False,
        held_or_future_used_for_selection_or_center=False, raw_negative_zero_or_missingness_changed=False,
        graph_fit=False, eigensolve=False, training_guidance_interface_accepted=False,
        scientific_acceptance=False, geographic_boundary_published=False,
        limitations="Coverage/gap POC selection and source normalization only. Coordinate candidates are retained per fitting view, unresolved geometry is not silently averaged, and no formal graph or deployment result follows.")
    if len(json.dumps(report).encode()) > 32768:
        raise RuntimeError("small primary-source summary exceeds32KiB")
    write_json(output / "complete.json", report)
    print(json.dumps(report, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
