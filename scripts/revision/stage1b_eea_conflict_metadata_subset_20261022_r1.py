"""Two CSV-only subsets for the actual18/30 conflicting EoI station keys."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
from datetime import date
import json
import os
from pathlib import Path
import socket
import sys

NAME = "stage1b_eea_conflict_metadata_subset_20261022_r1"
ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SOURCE_ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris")
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
CASES = {"eea_west_central_europe_L1": dict(scope="west_central_europe_L1", conflicts=18, details_bytes=27202,
            diagnostic="t18101", csv_bytes={"rawdata_links": 459489, "series_manifest": 587836, "download_manifest": 682393}),
         "eea_europe_L2": dict(scope="europe_L2", conflicts=30, details_bytes=44993,
            diagnostic="t18102", csv_bytes={"rawdata_links": 1696280, "series_manifest": 1706570, "download_manifest": 2545185})}
FIELDS = ("AirQualityStationEoICode", "AirQualityStation", "AQStationName", "SamplingPoint", "CountryCode",
          "Latitude", "Longitude", "OperationalActivityBegin", "OperationalActivityEnd", "ProcessActivityBegin",
          "ProcessActivityEnd", "ReportingYear", "years_seen", "n_metadata_rows", "RawData", "local_path")
START, STOP = date(2018, 1, 1), date(2022, 1, 1)
EXCLUDED = ("EXCLUDED_BY_POST_TRAINING_BEGIN", "EXCLUDED_BY_PRE_TRAINING_END")


def input_paths(key):
    case = CASES[key]
    items = [dict(role=role, path=(SOURCE_ROOT / ("data/eea/metadata/eea_hourly_pm25_" + case["scope"] + "_2018_2024_" + role + ".csv")).as_posix(), bytes=size)
             for role, size in case["csv_bytes"].items()]
    items.append(dict(role="conflict_details", path=(ROOT / ("data/stage1b_eea_station_conflicts_20261021_r1__" + key + "/details.json")).as_posix(), bytes=case["details_bytes"]))
    return items


def period_evidence(row):
    """Only literal activity-interval exclusions; missing ends do not prove activity."""
    begins, ends = [], []
    for field in ("OperationalActivityBegin", "OperationalActivityEnd", "ProcessActivityBegin", "ProcessActivityEnd"):
        text = row.get(field, "").strip()
        if not text:
            continue
        try:
            parsed = date.fromisoformat(text[:10])
        except ValueError:
            return "UNRESOLVED_EFFECTIVE_DATE_FORMAT"
        (begins if field.endswith("Begin") else ends).append(parsed)
    first, last = max(begins, default=None), min(ends, default=None)
    if first is not None and last is not None and first > last:
        return "UNRESOLVED_CONTRADICTORY_ACTIVITY_INTERVAL"
    if first is not None and first >= STOP:
        return EXCLUDED[0]
    # Source end-point inclusivity is unobserved, so equality is not an exclusion.
    if last is not None and last < START:
        return EXCLUDED[1]
    if not begins and not ends:
        return "UNKNOWN_MISSING_ACTIVITY_INTERVAL"
    return "TRAINING_OVERLAP_NOT_EXCLUDED_HISTORY_UNVERIFIED"


def extract_rows(rows, ids, role):
    selected = []
    for number, row in enumerate(rows, 2):
        if row["AirQualityStationEoICode"].strip() not in ids:
            continue
        record = dict(source_role=role, original_csv_row=str(number), **{field: row.get(field, "") for field in FIELDS})
        record["training_period_evidence"] = period_evidence(row)
        selected.append(record)
    return selected


def summarize(records, ids):
    grouped = defaultdict(list)
    for record in records:
        grouped[record["AirQualityStationEoICode"].strip()].append(record)
    summaries = []
    for station in sorted(ids):
        # All source rows remain in subset.csv. Here only identical copies of
        # metadata across the three manifests are counted once as evidence.
        unique = {tuple(row[field] for field in FIELDS): row for row in grouped[station]}
        rows = list(unique.values())
        all_pairs = {(float(row["Latitude"]), float(row["Longitude"])) for row in rows}
        not_excluded = {(float(row["Latitude"]), float(row["Longitude"])) for row in rows
                        if row["training_period_evidence"] not in EXCLUDED}
        summaries.append(dict(eoi=station, retained_source_rows=len(grouped[station]),
            distinct_metadata_evidence_rows=len(rows), sampling_points=len({row["SamplingPoint"] for row in rows}),
            coordinate_variants_all=len(all_pairs), coordinate_variants_not_excluded=len(not_excluded),
            period_evidence=dict(Counter(row["training_period_evidence"] for row in rows))))
    return summaries


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--case", choices=tuple(CASES), required=True)
    parser.add_argument("--write", action="store_true"); args = parser.parse_args(argv)
    key, case = args.case, CASES[args.case]
    output = ROOT / ("data/" + NAME + "__" + key)
    if not args.write:
        return dict(state="PREPARED_NOT_EXECUTED", case=key, inputs=input_paths(key), output=str(output))
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(2, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or not (task.startswith("t") and task[1:].isdigit()) or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path(sys.executable).resolve() != PYTHON.resolve() or sys.version.split()[0] != "3.10.14"):
        raise RuntimeError("actual new Scheduleurm CPU metadata context required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    if memory < 524288 or len(os.sched_getaffinity(0)) < 1:
        raise RuntimeError("EEA metadata subset needs one CPU and512MiB")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (536870912, 536870912))
    paths = input_paths(key)
    if any(not Path(item["path"]).is_file() or Path(item["path"]).stat().st_size != item["bytes"] for item in paths):
        raise RuntimeError("fixed eight-input visibility facts changed before subset extraction")
    output.mkdir()
    details = json.loads(Path(paths[-1]["path"]).read_text(encoding="utf-8"))
    ids = {row["station"] for row in details["conflicts"]}
    if (details.get("case") != key or details.get("metadata_only") is not True
            or details.get("no_observational_files_opened") is not True
            or len(ids) != case["conflicts"] or len(details["conflicts"]) != len(ids)):
        raise RuntimeError("actual published18/30 conflict-key source differs")
    records, counts = [], {}
    for item in paths[:-1]:
        with Path(item["path"]).open(encoding="utf-8-sig", newline="") as stream:
            selected = extract_rows(csv.DictReader(stream), ids, item["role"])
        if {row["AirQualityStationEoICode"].strip() for row in selected} != ids:
            raise RuntimeError("original manifest does not cover every declared conflicting EoI key")
        counts[item["role"]] = len(selected); records.extend(selected)
    with (output / "subset.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0])); writer.writeheader(); writer.writerows(records)
    stations = summarize(records, ids)
    examples = []
    for row in sorted(records, key=lambda row: (row["AirQualityStationEoICode"], row["SamplingPoint"], row["source_role"])):
        if len(examples) == 2:
            break
        examples.append(row)
    report = dict(schema=NAME, state="EEA_CONFLICT_METADATA_SUBSET_PUBLISHED_ONLY", case=key,
        linked_diagnostic_task=case["diagnostic"], scheduler_task_id=task, node=node, uid=1004, gid=1008,
        conflict_eoi_keys=len(ids), retained_rows_by_manifest=counts, all_retained_source_rows=len(records),
        station_evidence=stations, deterministic_first_two_row_examples=examples,
        subset_rows_server_only=str(output / "subset.csv"), time_roles=dict(training=[2018, 2019, 2020, 2021], validation=[2022], future=[2023, 2024]),
        years_seen_or_missing_ReportingYear_used_as_year_evidence=False,
        original_pre_groupby_metadata_versions_recovered=False,
        annual_historical_station_mapping="UNOBSERVED",
        activity_interval_overlap_is_observation_availability_proof=False,
        coordinate_chosen_averaged_or_tolerance_applied=False, cohort_modified=False,
        source_axis_accepted=False, training_acceptance=False, scientific_acceptance=False,
        series_header_values_or_future_observations_opened=False, source_modified=False, new_hashes=False)
    if len(json.dumps(report, sort_keys=True).encode()) > 16384:
        raise RuntimeError("fixed EEA subset summary exceeds16KiB; full subset preserved server-only")
    write_json(output / "complete.json", report); return report


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, allow_nan=False), flush=True)
