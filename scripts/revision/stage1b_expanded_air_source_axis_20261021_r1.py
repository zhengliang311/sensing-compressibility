"""Four Scheduleurm metadata shards: original air-source axes, not training fits."""
from __future__ import annotations

import argparse
import ast
import csv
import json
import math
import os
from pathlib import Path, PurePosixPath
import socket
import struct
import sys
import zipfile

NAME = "stage1b_expanded_air_source_axis_20261021_r1"
ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
MEMORY_BYTES = 512 * 1024**2
KEYS = ("epa_west_us_L1", "epa_us_L2", "eea_west_central_europe_L1", "eea_europe_L2")


def checked_metadata(case):
    path = Path(case["source_root"]) / case["metadata"]
    if path.stat().st_size != case["metadata_bytes"]:
        raise ValueError("original metadata size changed since its first source observation")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if not rows or len(rows) > 20000:
        raise ValueError("original scale metadata is empty or exceeds the recorded inventory bound")
    return rows


def coordinates(row, latitude, longitude):
    pair = (float(row[latitude]), float(row[longitude]))
    if not all(math.isfinite(value) for value in pair):
        raise ValueError("source physical-station coordinates are not finite")
    return pair


def eea_axis(rows, case):
    """Read original strings; duplicate SamplingPoint rows are not reweighted."""
    grouped, sampling = {}, {}
    duplicates = 0
    for row in rows:
        if row["series_status"] not in ("cached", "built"):
            raise ValueError("larger EEA manifest has a non-cached/non-built source row")
        station, point = row["AirQualityStationEoICode"].strip(), row["SamplingPoint"].strip()
        if not station or not point or station.lower() in ("nan", "none"):
            raise ValueError("EEA physical station or SamplingPoint string is absent")
        pair = coordinates(row, "Latitude", "Longitude")
        if row["UnitOfAirpollutionLevel"].strip() != case["unit"] or row["observationFrequency"].strip() != "hour":
            raise ValueError("larger EEA unit or frequency differs from the shared air policy")
        path = PurePosixPath(row["series_path"])
        if path.parent != PurePosixPath(case["series_directory"]) or path.suffix != ".npz":
            raise ValueError("EEA row does not bind to this scale's exact original series directory")
        identity = (station, pair, path.as_posix(), row["CountryCode"].strip())
        if point in sampling:
            if sampling[point] != identity:
                raise ValueError("duplicate SamplingPoint has conflicting original station/path metadata")
            duplicates += 1
            continue
        sampling[point] = identity
        group = grouped.setdefault(station, dict(coordinates=pair, country=identity[3], sampling=[]))
        if (group["coordinates"], group["country"]) != (pair, identity[3]):
            raise ValueError("streams at one EEA physical station disagree on coordinates or country")
        group["sampling"].append((point, path.as_posix()))
    # Two original SamplingPoints cannot silently count one file twice.
    if len({item[2] for item in sampling.values()}) != len(sampling):
        raise ValueError("distinct SamplingPoints bind to the same original NPZ")
    return grouped, sampling, duplicates


def values_header(stream):
    """The supported producer writes NumPy v1 float32 vectors; no values read."""
    if stream.read(8) != b"\x93NUMPY\x01\x00":
        raise ValueError("EEA values member is not its original NumPy v1 format")
    raw = stream.read(2)
    if len(raw) != 2:
        raise ValueError("EEA values header is truncated")
    size = struct.unpack("<H", raw)[0]
    if not 0 < size <= 4096:
        raise ValueError("EEA values header exceeds the original format bound")
    raw = stream.read(size)
    if len(raw) != size:
        raise ValueError("EEA values header is truncated")
    header = ast.literal_eval(raw.decode("latin1").strip())
    if header != {"descr": "<f4", "fortran_order": False, "shape": (61368,)}:
        raise ValueError("larger EEA values header differs from the producer's fixed hourly vector")
    return 10 + size


def inspect_eea(case, rows):
    grouped, sampling, duplicates = eea_axis(rows, case)
    for _, _, relative, _ in sorted(sampling.values()):
        with zipfile.ZipFile(Path(case["source_root"]) / relative) as archive:
            member = archive.getinfo("values.npy")
            with archive.open(member) as stream:
                header_bytes = values_header(stream)
            if member.file_size != header_bytes + 61368 * 4:
                raise ValueError("EEA declared values member size does not match its complete hourly axis")
    axis = [dict(node_id=station, latitude=group["coordinates"][0], longitude=group["coordinates"][1],
                 unit=case["unit"], country=group["country"], sampling_points=len(group["sampling"]))
            for station, group in sorted(grouped.items())]
    return axis, dict(metadata_rows=len(rows), physical_candidate_stations=len(axis),
        unique_sampling_points=len(sampling), duplicate_sampling_rows_not_reweighted=duplicates,
        original_header_files_checked=len(sampling), original_values_shape=[61368], original_values_dtype="float32",
        frequency="hour", source_unit=case["unit"], stored_timestamps_present=False,
        calendar_basis="fixed original producer hourly_index/UTC reindex, not an observed timestamp member",
        original_validity_filter_arguments_observed=False,
        station_aggregation_for_later_boundary="concurrently available SamplingPoint mean",
        observational_values_decoded=False, validation_future_objects_mechanically_deserialized=False)


def inspect_epa(case, rows):
    path = Path(case["source_root"]) / case["source"]
    if path.stat().st_size != case["source_bytes"]:
        raise ValueError("original EPA station-array source size changed")
    # CSV plus stat suffices for this next decision. The original pickle would
    # deserialize future observations, so its body remains entirely unopened.
    by_node = {row["node_id"]: row for row in rows}
    if len(by_node) != len(rows):
        raise ValueError("EPA original physical-station CSV contains duplicate node IDs")
    axis = []
    for node in sorted(by_node):
        row = by_node[node]
        expected = "-".join((row["state_code"].zfill(2), row["county_code"].zfill(3), row["site_num"].zfill(4)))
        if not node or node != expected or row["unit"] != case["unit"]:
            raise ValueError("EPA physical string ID or declared physical unit differs")
        pair = coordinates(row, "latitude", "longitude")
        axis.append(dict(node_id=node, latitude=pair[0], longitude=pair[1], unit=case["unit"],
                         state_code=row["state_code"].zfill(2), sampling_points=row["n_streams_merged"]))
    return axis, dict(metadata_rows=len(rows), physical_candidate_stations=len(axis),
        original_pickle_bytes=path.stat().st_size, source_station_vectors="UNOBSERVED",
        original_values_shape="UNOBSERVED", original_values_dtype="UNOBSERVED", stored_timestamps="UNOBSERVED",
        declared_frequency="hour", source_unit=case["unit"],
        calendar_basis="declared original producer hourly_index(2018..2024); actual pickle dates remain UNOBSERVED",
        pickle_axis_matches_metadata="UNOBSERVED_PENDING_TRAIN_PREFIX_BINDING",
        original_pickle_body_opened=False, observational_values_decoded=False,
        validation_future_objects_mechanically_deserialized=False)


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=KEYS, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    config = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))
    if (config["schema"] != NAME or tuple(case["key"] for case in config["cases"]) != KEYS
            or config["training_years"] != [2018, 2019, 2020, 2021] or config["validation_years"] != [2022]
            or config["future_years"] != [2023, 2024] or config["source_rows"] != 61368 or config["training_rows"] != 35064):
        raise ValueError("fixed source-axis case or time roles differ")
    case = next(case for case in config["cases"] if case["key"] == args.case)
    output = ROOT / ("data/" + NAME + "__" + args.case)
    if not args.write:
        return dict(state="PREPARED_NOT_EXECUTED", case=args.case, output=str(output))
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or not (task.startswith("t") and task[1:].isdigit()) or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path(sys.executable).resolve() != PYTHON.resolve()):
        raise RuntimeError("actual Scheduleurm CPU-node/original runtime identity required")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if available < MEMORY_BYTES // 1024 or affinity < 1:
        raise RuntimeError("source metadata requires one CPU and512MiB; no source arrays are loaded")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    output.mkdir()  # Exclusive before any new source body is opened.
    if sys.version.split()[0] != "3.10.14":
        raise RuntimeError("original shared Python differs")
    rows = checked_metadata(case)
    axis, facts = inspect_epa(case, rows) if case["family"] == "EPA" else inspect_eea(case, rows)
    with (output / "physical_axis.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(axis[0])); writer.writeheader(); writer.writerows(axis)
    state = "INPUT_METADATA_ONLY_PENDING_TRAIN_PREFIX_BINDING" if case["family"] == "EPA" else "SOURCE_PHYSICAL_AXIS_AND_HEADER_CLOSED_ONLY"
    report = dict(schema=NAME, state=state, case=args.case, family=case["family"],
        view=case["view"], source_metadata=str(Path(case["source_root"]) / case["metadata"]),
        physical_axis_file=str(output / "physical_axis.csv"), facts=facts,
        physical_axis_examples=axis[:3], node=node, scheduler_task_id=task, uid=1004, gid=1008,
        start_resources=dict(mem_available_kib=available, affinity_logical_cpus=affinity, virtual_limit_bytes=MEMORY_BYTES),
        runtime=dict(python=sys.version.split()[0], dependencies="stdlib_only"),
        time_roles=dict(training=[2018, 2019, 2020, 2021], validation=[2022], future=[2023, 2024]),
        whole_window_completeness_or_max_gap_used=False, source_observation_statistics_calculated=False,
        training_qualification_or_imputation=False, graph_or_spectral_computation=False,
        validation_or_future_numeric_operations=False, scientific_acceptance=False,
        source_files_modified=False, new_hashes=False)
    write_json(output / "complete.json", report)
    return report


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, allow_nan=False), flush=True)
