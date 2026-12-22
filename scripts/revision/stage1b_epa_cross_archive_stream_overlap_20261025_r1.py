"""Two parameter-level, training-only cross-archive overlap diagnostics."""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import re
import socket
import sys
import time
import zipfile

ORIGINAL_NAME = "stage1b_epa_training_source_semantics_20261022_r1"
ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
sys.path.insert(0, str(ROOT / "code_snapshots" / ORIGINAL_NAME))
import stage1b_epa_training_source_semantics_20261022_r1 as original

NAME = "stage1b_epa_cross_archive_stream_overlap_20261025_r1"
PARAMETERS = ("88101", "88502")
YEARS, CHUNK_ROWS, RAM_MIB, TIMEOUT_SECONDS = (2018, 2019, 2020, 2021), 100000, 4096, 7200
# Actual accepted small-source calendars; these make the bounded one-pass join complete.
CALENDARS = {
    "88101_2018": {2018: 5515321, 2019: 4340},
    "88101_2019": {2019: 6794710, 2020: 4910},
    "88101_2020": {2020: 7522956, 2021: 5649},
    "88101_2021": {2021: 8614178, 2022: 6329},
    "88502_2018": {2018: 2779172, 2019: 1964},
    "88502_2019": {2019: 2607374, 2020: 1939},
    "88502_2020": {2020: 2494461, 2021: 1899},
    "88502_2021": {2021: 2395259, 2022: 1826},
}
KEY_FIELDS = original.KEY_FIELDS + ("parsed_gmt_nanoseconds",)


def numeric_value(text):
    """Exact decimal comparison is diagnostic, never an aggregation or validity rule."""
    stripped = text.strip()
    if not stripped:
        return "empty", None
    try:
        value = Decimal(stripped)
    except InvalidOperation:
        return "nonnumeric", None
    if value.is_nan():
        return "nan", None
    if not value.is_finite():
        return "nonfinite", None
    return "finite", value


class Overlap:
    def __init__(self, parameter):
        self.parameter = parameter
        self.limit = sum(n for year in YEARS for actual, n in CALENDARS[f"{parameter}_{year}"].items()
                         if actual in YEARS and actual != year)
        self.groups = {}
        self.times = set()
        self.per_file = []
        self.foreign_rows = 0

    def add_candidate(self, key, year, text, foreign):
        if foreign:
            self.foreign_rows += 1
            if self.foreign_rows > self.limit:
                raise RuntimeError("actual foreign-year rows exceed the accepted bounded calendar scope")
            if key not in self.groups:
                self.groups[key] = dict(files=Counter(), rows=0, first_literal=text, literal_equal=True,
                    first_numeric=None, all_finite=True, numeric_equal=True, classes=Counter(),
                    negative_finite_rows=0, zero_finite_rows=0, examples=[])
                self.times.add(key[-1])
        entry = self.groups.get(key)
        if entry is None:
            return
        kind, numeric = numeric_value(text)
        entry["files"][year] += 1
        entry["rows"] += 1
        entry["classes"][kind] += 1
        entry["literal_equal"] &= text == entry["first_literal"]
        if kind != "finite":
            entry["all_finite"] = False
        else:
            if entry["first_numeric"] is None:
                entry["first_numeric"] = numeric
            entry["numeric_equal"] &= numeric == entry["first_numeric"]
            entry["negative_finite_rows"] += int(numeric < 0)
            entry["zero_finite_rows"] += int(numeric == 0)
        # Two original literals per source at most; counters/verdicts use every row.
        examples = [item for item in entry["examples"] if item["file_year"] == year]
        if not examples or (len(examples) == 1 and text != examples[0]["measurement_literal"]):
            entry["examples"].append(dict(file_year=year, measurement_literal=text))

    def add_frame(self, frame, year, counts, calendar):
        import pandas as pd
        data = frame.rename(columns={name: original.normalize(name) for name in frame.columns})
        if not set(original.FIELDS).issubset(data.columns):
            raise RuntimeError("fixed original EPA observation fields missing")
        data = data.loc[:, list(original.FIELDS)].copy()
        for name in original.FIELDS[:-1]:
            data[name] = data[name].astype(str).str.strip()
        for name, width in (("state_code", 2), ("county_code", 3), ("site_num", 4)):
            data[name] = data[name].map(lambda value: value.zfill(width) if value else "")
        dt = pd.to_datetime(data["date_gmt"] + " " + data["time_gmt"], format="mixed", errors="coerce")
        parsed = dt.notna()
        training = parsed & (dt >= pd.Timestamp("2018-01-01")) & (dt < pd.Timestamp("2022-01-01"))
        aligned = dt == dt.dt.floor("h")
        calendar.update({int(k): int(v) for k, v in dt.loc[parsed].dt.year.value_counts().items()})
        counts.update(source_rows=len(data), invalid_gmt_rows=int((~parsed).sum()),
            training_gmt_rows=int(training.sum()), outside_training_gmt_rows=int((parsed & ~training).sum()),
            non_hour_training_gmt_rows=int((training & ~aligned).sum()),
            parameter_mismatch_rows=int(data["parameter_code"].ne(self.parameter).sum()),
            missing_site_code_rows=int(data[list(original.KEY_FIELDS[:3])].eq("").any(axis=1).sum()))
        foreign = training & dt.dt.year.ne(year)
        # Only a foreign-year row can overlap an archive with a different nominal year.
        # Accepted calendars have future-year spill only; own-year matches occur later.
        if (training & dt.dt.year.lt(year)).any():
            raise RuntimeError("earlier-year source rows invalidate the chronological bounded join")
        stamps = dt.astype("datetime64[ns]").astype("int64")
        selected = training & (foreign | stamps.isin(self.times))
        for position in selected.to_numpy().nonzero()[0]:
            row = data.iloc[position]
            key = tuple(row[name] for name in original.KEY_FIELDS) + (int(stamps.iloc[position]),)
            # Never inspect a measurement outside training; no rounding of non-hour GMT.
            self.add_candidate(key, year, str(row["sample_measurement"]), bool(foreign.iloc[position]))

    def finish_file(self, year, counts, calendar):
        expected = CALENDARS[f"{self.parameter}_{year}"]
        expected_training = sum(n for actual, n in expected.items() if actual in YEARS)
        if (dict(calendar) != expected or counts["source_rows"] != sum(expected.values())
                or counts["training_gmt_rows"] != expected_training or counts["invalid_gmt_rows"]
                or counts["parameter_mismatch_rows"] or counts["missing_site_code_rows"]
                or counts["non_hour_training_gmt_rows"] != (4052 if (self.parameter, year) == ("88101", 2021) else 0)):
            raise RuntimeError("new observation calendar/key counts differ from the accepted bounded source scope")
        self.per_file.append(dict(case=f"{self.parameter}_{year}", source_row_counts=dict(counts),
            parsed_gmt_calendar_year_row_counts={str(k): v for k, v in sorted(calendar.items())}))

    def finish(self):
        if len(self.per_file) != 4 or self.foreign_rows != self.limit:
            raise RuntimeError("all four exact files and accepted foreign-year rows are required")
        categories, pairs = Counter(), Counter()
        cross_rows = negative = zero = 0
        details = []
        for key, entry in sorted(self.groups.items()):
            if len(entry["files"]) < 2:
                continue
            if entry["literal_equal"]:
                category = "identical_measurement_literal"
            elif entry["all_finite"]:
                category = "literal_difference_decimal_agreement" if entry["numeric_equal"] else "finite_decimal_conflict"
            else:
                category = "nonfinite_or_nonnumeric_literal_conflict"
            categories[category] += 1
            cross_rows += entry["rows"]
            negative += entry["negative_finite_rows"]
            zero += entry["zero_finite_rows"]
            years = sorted(entry["files"])
            for index, left in enumerate(years):
                for right in years[index + 1:]:
                    pairs[f"{left}:{right}"] += 1
            details.append(dict(zip(KEY_FIELDS, key), rows=entry["rows"],
                per_file_rows={str(k): v for k, v in sorted(entry["files"].items())}, category=category,
                all_measurement_literals_identical=entry["literal_equal"], all_values_finite=entry["all_finite"],
                all_finite_decimal_values_equal=entry["numeric_equal"] if entry["all_finite"] else None,
                measurement_classes=dict(entry["classes"]), examples=entry["examples"], examples_exhaustive=False))
        summary = dict(parameter=self.parameter, per_file=self.per_file,
            accepted_foreign_training_rows=self.limit, actual_foreign_training_rows=self.foreign_rows,
            retained_candidate_keys=len(self.groups), cross_archive_keys=len(details), cross_archive_rows=cross_rows,
            cross_archive_additional_rows=cross_rows - len(details),
            cross_archive_key_categories=dict(categories), archive_pair_key_counts=dict(pairs),
            cross_archive_negative_finite_rows=negative, cross_archive_zero_finite_rows=zero,
            unmatched_foreign_candidate_keys=len(self.groups) - len(details))
        return summary, details


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parameter", choices=PARAMETERS, required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    inputs = [original.input_spec(f"{args.parameter}_{year}") for year in YEARS]
    output = ROOT / ("data/" + NAME + "__" + args.parameter)
    if not args.write:
        return dict(state="PREPARED_NOT_EXECUTED", parameter=args.parameter, inputs=inputs, output=str(output))
    node = socket.gethostname().split(".", 1)[0]
    task, token = os.environ.get("SCHEDULEURM_TASK_ID", ""), os.environ.get("SCHEDULEURM_LAUNCH_TOKEN", "")
    if (node not in tuple(f"node{i:03d}" for i in range(2, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or not re.fullmatch(r"t\d+", task) or not token or Path(sys.executable).resolve() != original.PYTHON.resolve()
            or sys.version.split()[0] != "3.10.14"):
        raise RuntimeError("fixed Scheduleurm CPU source-diagnostic context required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    if memory < RAM_MIB * 1024 or len(os.sched_getaffinity(0)) < 1:
        raise RuntimeError("EPA cross-archive diagnostic requires one CPU and4GiB")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (RAM_MIB * 1024 * 1024, RAM_MIB * 1024 * 1024))
    import numpy as np
    import pandas as pd
    output.mkdir()
    write_json(output / "intent.json", dict(parameter=args.parameter, scheduler_task_id=task, launch_token=token, inputs=inputs))
    started = time.monotonic(); diagnostic = Overlap(args.parameter)
    for year, item in zip(YEARS, inputs):
        source = Path(item["path"])
        if not source.is_file() or source.stat().st_size != item["bytes"]:
            raise RuntimeError("fixed original EPA ZIP missing or observed size differs")
        counts, calendar = Counter(), Counter()
        with zipfile.ZipFile(source) as archive:
            first_csv = next((name for name in archive.namelist() if name.lower().endswith(".csv")), None)
            if first_csv != item["csv_member"]:
                raise RuntimeError("fixed original EPA first CSV member differs")
            with archive.open(first_csv) as stream:
                for frame in pd.read_csv(stream, chunksize=CHUNK_ROWS, dtype=str, keep_default_na=False, low_memory=False,
                                         usecols=lambda name: original.normalize(name) in original.FIELDS):
                    diagnostic.add_frame(frame, year, counts, calendar)
        diagnostic.finish_file(year, counts, calendar)
    summary, details = diagnostic.finish()
    details_path = output / "cross_archive_details.json"
    write_json(details_path, dict(schema=NAME, parameter=args.parameter, stream_time_key=KEY_FIELDS,
        candidates=details, examples_exhaustive=False, observations_or_cohort_constructed=False))
    report = dict(summary, schema=NAME, state="EPA_CROSS_ARCHIVE_STREAM_OVERLAP_DIAGNOSTIC_ONLY",
        scheduler_task_id=task, launch_token=token, node=node, uid=1004, gid=1008, inputs=inputs,
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__, pandas=pd.__version__, executable=sys.executable),
        chunk_rows=CHUNK_ROWS, stream_time_key=list(KEY_FIELDS), training_years=list(YEARS),
        source_passes_per_archive=1, retained_foreign_row_bound=diagnostic.limit,
        detail_server_only=str(details_path), elapsed_seconds=time.monotonic() - started,
        measurement_literal_rule="Original CSV-decoded string, without trimming; exact equality only",
        numeric_rule="Exact Decimal equality for finite candidate values only; not a validity or aggregation rule",
        non_hour_gmt_rounded=False, negative_zero_or_nonhour_rows_dropped=False,
        future_or_validation_archives_opened=False, out_of_training_measurements_compared=False,
        rows_deduplicated_averaged_or_units_poc_merged=False, cohort_selected=False,
        training_arrays_written=False, old_inputs_modified=False, training_source_accepted=False,
        scientific_acceptance=False, new_hashes=False)
    if len(json.dumps(report, sort_keys=True).encode()) > 16384:
        raise RuntimeError("EPA cross-archive complete exceeds16KiB; details remain server-only")
    write_json(output / "complete.json", report)
    return report


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, allow_nan=False), flush=True)
