"""Two new metadata-only diagnostics of EEA physical-station conflicts."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
import json
import math
import os
from pathlib import Path
import socket
import sys

NAME = "stage1b_eea_station_conflicts_20261021_r1"
ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SOURCE_ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris")
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
CASES = {"eea_west_central_europe_L1": ("west_central_europe_L1", 587836, "t18096"),
         "eea_europe_L2": ("europe_L2", 1706570, "t18097")}
FIELDS = ("AirQualityStationEoICode", "AirQualityStation", "AQStationName", "SamplingPoint", "CountryCode",
          "Latitude", "Longitude", "ReportingYear", "years_seen", "n_metadata_rows", "AssessmentMethodId",
          "OperationalActivityBegin", "OperationalActivityEnd", "ProcessActivityBegin", "ProcessActivityEnd")


def metadata_path(key):
    return SOURCE_ROOT / ("data/eea/metadata/eea_hourly_pm25_" + CASES[key][0] + "_2018_2024_series_manifest.csv")


def distance_meters(first, second):
    lat1, lon1, lat2, lon2 = map(math.radians, (*first, *second))
    value = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 6371000 * 2 * math.asin(math.sqrt(min(1.0, max(0.0, value))))


def analyze_rows(rows):
    grouped, point_stations = defaultdict(list), defaultdict(set)
    for row in rows:
        station, sampling = row["AirQualityStationEoICode"].strip(), row["SamplingPoint"].strip()
        if not station or not sampling or station.lower() in ("nan", "none"):
            raise ValueError("EEA original physical station/SamplingPoint identity absent")
        pair = (float(row["Latitude"]), float(row["Longitude"]))
        if not all(math.isfinite(value) for value in pair):
            raise ValueError("EEA source coordinates are not finite")
        grouped[station].append(({name: row.get(name, "") for name in FIELDS}, pair))
        point_stations[sampling].add(station)
    conflicts, format_only, countries = [], 0, Counter()
    for station, records in sorted(grouped.items()):
        pairs = sorted({pair for _, pair in records})
        raw_pairs = {(row["Latitude"], row["Longitude"]) for row, _ in records}
        country_codes = sorted({row["CountryCode"].strip() for row, _ in records})
        countries.update(country_codes)
        coordinate_conflict, country_conflict = len(pairs) > 1, len(country_codes) > 1
        if not coordinate_conflict and len(raw_pairs) > 1:
            format_only += 1
        if not coordinate_conflict and not country_conflict:
            continue
        span = max((distance_meters(a, b) for index, a in enumerate(pairs) for b in pairs[index+1:]), default=0.0)
        conflicts.append(dict(station=station, rows=len(records), unique_sampling_points=len({row["SamplingPoint"] for row, _ in records}),
            numeric_coordinate_conflict=coordinate_conflict, country_conflict=country_conflict,
            country_codes=country_codes, unique_numeric_coordinates=[list(pair) for pair in pairs],
            latitude_range_degrees=[min(pair[0] for pair in pairs), max(pair[0] for pair in pairs)],
            longitude_range_degrees=[min(pair[1] for pair in pairs), max(pair[1] for pair in pairs)],
            maximum_coordinate_separation_meters=span, records=[row for row, _ in records]))
    collisions = [dict(sampling_point=point, station_keys=sorted(stations))
                  for point, stations in sorted(point_stations.items()) if len(stations) > 1]
    summary = dict(metadata_rows=len(rows), distinct_eoi_station_keys=len(grouped), unique_sampling_points=len(point_stations),
        conflicting_station_keys=len(conflicts), numeric_coordinate_conflict_station_keys=sum(row["numeric_coordinate_conflict"] for row in conflicts),
        country_conflict_station_keys=sum(row["country_conflict"] for row in conflicts),
        same_numeric_coordinates_different_text_station_keys=format_only,
        sampling_points_with_multiple_eoi_keys=len(collisions), country_station_key_counts=dict(countries),
        maximum_station_coordinate_separation_meters=max((row["maximum_coordinate_separation_meters"] for row in conflicts), default=0.0),
        no_automatic_rounding_tolerance=True, no_coordinate_selection_or_merge=True,
        coordinate_difference_cause="UNRESOLVED: raw representation, geography, station-name/key and source-year evidence require substantive review")
    return summary, conflicts, collisions


def compact_examples(conflicts):
    # Deterministic first IDs, not the most favorable or smallest conflicts.
    result = []
    for row in conflicts[:3]:
        result.append({key: value for key, value in row.items() if key not in ("records", "unique_numeric_coordinates")})
        result[-1]["records_examples"] = [{key: value[:80] for key, value in record.items()}
                                          for record in row["records"][:2]]
        result[-1]["unique_numeric_coordinates_examples"] = row["unique_numeric_coordinates"][:3]
    return result


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--case", choices=tuple(CASES), required=True)
    parser.add_argument("--write", action="store_true"); args = parser.parse_args(argv)
    output = ROOT / ("data/" + NAME + "__" + args.case)
    if not args.write:
        return dict(state="PREPARED_NOT_EXECUTED", case=args.case, source=str(metadata_path(args.case)), output=str(output))
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(2, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or not (task.startswith("t") and task[1:].isdigit()) or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path(sys.executable).resolve() != PYTHON.resolve() or sys.version.split()[0] != "3.10.14"):
        raise RuntimeError("new scheduled CPU metadata task/runtime context required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    if memory < 524288 or len(os.sched_getaffinity(0)) < 1:
        raise RuntimeError("metadata diagnostics require one CPU and512MiB")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (536870912, 536870912))
    output.mkdir()  # New identity, never the two consumed failed outputs.
    source = metadata_path(args.case)
    if source.stat().st_size != CASES[args.case][1]:
        raise ValueError("original EEA metadata bytes changed since the failed source check")
    with source.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if not 0 < len(rows) <= 20000:
        raise ValueError("fixed EEA metadata source is empty or exceeds original bound")
    summary, conflicts, collisions = analyze_rows(rows)
    details = dict(case=args.case, conflicts=conflicts, sampling_point_key_collisions=collisions,
        source_fields_retained=list(FIELDS), metadata_only=True, no_observational_files_opened=True)
    write_json(output / "details.json", details)
    report = dict(schema=NAME, state="EEA_STATION_CONFLICT_METADATA_DIAGNOSIS_ONLY", case=args.case,
        source=str(source), source_bytes=source.stat().st_size, linked_failed_task=CASES[args.case][2],
        scheduler_task_id=task, node=node, uid=1004, gid=1008, summary=summary,
        conflict_examples=compact_examples(conflicts), sampling_point_collision_examples=collisions[:3],
        full_details_server_only=str(output / "details.json"), scientific_acceptance=False,
        source_axis_accepted=False, training_acceptance=False, original_failed_tasks_replayed=False,
        original_source_modified=False, series_or_header_or_values_opened=False, new_hashes=False)
    if len(json.dumps(report, sort_keys=True).encode()) > 16384:
        raise RuntimeError("fixed conflict summary exceeds16KiB; details preserved server-only")
    write_json(output / "complete.json", report)
    return report


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, allow_nan=False), flush=True)
