"""Eight training-ZIP source-semantics diagnostics; never construct signal arrays."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import socket
import sys
import zipfile

NAME = "stage1b_epa_training_source_semantics_20261022_r1"
ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
RAW = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/data/epa/hourly_pm25_2018_2024/raw")
CHUNK_ROWS, RAM_MIB = 100000, 4096
TRAIN_YEARS = (2018, 2019, 2020, 2021)
SPECS = {
    "88101_2018": (43306381, "hourly_88101_2018.csv"),
    "88101_2019": (53544761, "hourly_88101_2019.csv"),
    "88101_2020": (56817102, "hourly_88101_2020/hourly_88101_2020.csv"),
    "88101_2021": (62926845, "hourly_88101_2021/hourly_88101_2021.csv"),
    "88502_2018": (22121060, "hourly_88502_2018.csv"),
    "88502_2019": (20656630, "hourly_88502_2019.csv"),
    "88502_2020": (19918295, "hourly_88502_2020.csv"),
    "88502_2021": (19217805, "hourly_88502_2021.csv"),
}
KEY_FIELDS = ("state_code", "county_code", "site_num", "parameter_code", "poc", "units_of_measure")
FIELDS = KEY_FIELDS + ("date_gmt", "time_gmt", "sample_measurement")
FLAGS = ("source_rows", "invalid_gmt_rows", "outside_training_gmt_rows", "outside_file_year_gmt_rows",
         "training_gmt_rows", "non_hour_training_gmt_rows", "empty_measurement_training_rows",
         "nonnumeric_or_nan_training_rows", "nonfinite_numeric_training_rows", "finite_training_rows",
         "negative_finite_training_rows", "zero_finite_training_rows", "aligned_training_rows",
         "aligned_finite_training_rows")


def normalize(name):
    return re.sub(r"[^0-9a-zA-Z]+", "_", name.strip().lower()).strip("_")


def input_spec(case):
    size, member = SPECS[case]
    return dict(path=(RAW / ("hourly_" + case + ".zip")).as_posix(), bytes=size, csv_member=member)


def hours_in(year):
    return int((datetime(year + 1, 1, 1) - datetime(year, 1, 1)).total_seconds() // 3600)


def coverage(mask, year):
    count = mask.bit_count()
    first = (mask & -mask).bit_length() - 1 if mask else None
    last = mask.bit_length() - 1 if mask else None
    stamp = lambda pos: (datetime(year, 1, 1) + timedelta(hours=pos)).isoformat() if pos is not None else None
    return dict(distinct_hours=count, calendar_hours=hours_in(year), first_gmt=stamp(first), last_gmt=stamp(last))


class Diagnostic:
    def __init__(self, case):
        self.case = case
        self.parameter, text_year = case.split("_")
        self.year = int(text_year)
        self.rows = Counter()
        self.literal = {name: Counter() for name in ("parameter_code", "poc", "units_of_measure")}
        self.calendar_year_rows = Counter()
        self.streams = {}

    def add(self, frame):
        import numpy as np
        import pandas as pd
        data = frame.rename(columns={name: normalize(name) for name in frame.columns}).copy()
        if not set(FIELDS).issubset(data.columns):
            raise RuntimeError("actual EPA training columns differ from the observed header contract")
        data = data.loc[:, list(FIELDS)].copy()
        for name in FIELDS:
            data[name] = data[name].astype(str).str.strip()
        for name, width in (("state_code", 2), ("county_code", 3), ("site_num", 4)):
            data[name] = data[name].map(lambda value: value.zfill(width) if value else "")
        for name in self.literal:
            self.literal[name].update(data[name])
        dt = pd.to_datetime(data["date_gmt"] + " " + data["time_gmt"], format="mixed", errors="coerce")
        parsed = dt.notna()
        training = parsed & (dt >= pd.Timestamp("2018-01-01")) & (dt < pd.Timestamp("2022-01-01"))
        aligned = training & (dt == dt.dt.floor("h"))
        self.calendar_year_rows.update(int(value) for value in dt.loc[parsed].dt.year)
        data["source_rows"] = 1
        data["invalid_gmt_rows"] = ~parsed
        data["outside_training_gmt_rows"] = parsed & ~training
        data["outside_file_year_gmt_rows"] = parsed & (dt.dt.year != self.year)
        data["training_gmt_rows"] = training
        data["non_hour_training_gmt_rows"] = training & ~aligned
        # Never convert or compute measurement statistics outside the training interval.
        numeric = pd.Series(np.nan, index=data.index, dtype="float64")
        numeric.loc[training] = pd.to_numeric(data.loc[training, "sample_measurement"], errors="coerce")
        finite = training & np.isfinite(numeric)
        empty = data["sample_measurement"].eq("")
        data["empty_measurement_training_rows"] = training & empty
        data["nonnumeric_or_nan_training_rows"] = training & ~empty & numeric.isna()
        data["nonfinite_numeric_training_rows"] = training & numeric.notna() & ~np.isfinite(numeric)
        data["finite_training_rows"] = finite
        data["negative_finite_training_rows"] = finite & numeric.lt(0)
        data["zero_finite_training_rows"] = finite & numeric.eq(0)
        data["aligned_training_rows"] = aligned
        data["aligned_finite_training_rows"] = aligned & finite
        data["gmt_year"] = dt.dt.year
        data["gmt_position"] = ((dt - pd.to_datetime(dt.dt.year.astype("Int64").astype(str) + "-01-01", errors="coerce"))
                                / pd.Timedelta(hours=1))
        for flag in FLAGS:
            self.rows[flag] += int(data[flag].sum())
        self.rows["parameter_mismatch_rows"] += int(data["parameter_code"].ne(self.parameter).sum())
        self.rows["missing_site_code_rows"] += int(data[list(KEY_FIELDS[:3])].eq("").any(axis=1).sum())
        for key, sub in data.groupby(list(KEY_FIELDS), sort=False, dropna=False):
            entry = self.streams.setdefault(tuple(key), dict(counts=Counter(), all_hours={}, finite_hours={}))
            for flag in FLAGS:
                entry["counts"][flag] += int(sub[flag].sum())
            for year, within in sub.loc[sub["aligned_training_rows"]].groupby("gmt_year", sort=False):
                year = int(year)
                for label, selected in (("all_hours", within), ("finite_hours", within.loc[within["aligned_finite_training_rows"]])):
                    mask = 0
                    for position in np.unique(selected["gmt_position"].to_numpy(dtype=np.int64)):
                        mask |= 1 << int(position)
                    entry[label][year] = entry[label].get(year, 0) | mask

    def finish(self):
        streams = []
        total_all = total_finite = 0
        for key, entry in sorted(self.streams.items()):
            annual = []
            for year in TRAIN_YEARS:
                all_hours = coverage(entry["all_hours"].get(year, 0), year)
                finite_hours = coverage(entry["finite_hours"].get(year, 0), year)
                total_all += all_hours["distinct_hours"]
                total_finite += finite_hours["distinct_hours"]
                annual.append(dict(year=year, all_rows=all_hours, finite_values=finite_hours))
            counts = dict(entry["counts"])
            counts["duplicate_aligned_rows"] = counts["aligned_training_rows"] - sum(row["all_rows"]["distinct_hours"] for row in annual)
            counts["duplicate_aligned_finite_rows"] = counts["aligned_finite_training_rows"] - sum(row["finite_values"]["distinct_hours"] for row in annual)
            streams.append(dict(zip(KEY_FIELDS, key), counts=counts, annual_gmt_coverage=annual))
        summary = dict(case=self.case, source_row_counts=dict(self.rows), literal_field_row_counts={name: dict(sorted(counts.items())) for name, counts in self.literal.items()},
            parsed_gmt_calendar_year_row_counts={str(year): count for year, count in sorted(self.calendar_year_rows.items())},
            distinct_source_site_code_triples=len({key[:3] for key in self.streams}), distinct_streams=len(streams),
            summed_stream_distinct_training_hours=total_all, summed_stream_distinct_finite_training_hours=total_finite)
        return summary, streams


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=tuple(SPECS), required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    item, output = input_spec(args.case), ROOT / ("data/" + NAME + "__" + args.case)
    if not args.write:
        return dict(state="PREPARED_NOT_EXECUTED", case=args.case, input=item, output=str(output))
    node, task, token = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", ""), os.environ.get("SCHEDULEURM_LAUNCH_TOKEN", "")
    if (node not in tuple(f"node{i:03d}" for i in range(2, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or not re.fullmatch(r"t\d+", task) or not token or Path(sys.executable).resolve() != PYTHON.resolve()
            or sys.version.split()[0] != "3.10.14"):
        raise RuntimeError("actual Scheduleurm CPU training-source diagnostic context required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    if memory < RAM_MIB * 1024 or len(os.sched_getaffinity(0)) < 1:
        raise RuntimeError("EPA source diagnostic requires one available CPU and4GiB")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (RAM_MIB * 1024 * 1024, RAM_MIB * 1024 * 1024))
    import numpy as np
    import pandas as pd
    source = Path(item["path"])
    if not source.is_file() or source.stat().st_size != item["bytes"]:
        raise RuntimeError("original observed EPA training ZIP is not visible/unchanged")
    output.mkdir()
    write_json(output / "intent.json", dict(case=args.case, scheduler_task_id=task, launch_token=token, input=item))
    diagnostic = Diagnostic(args.case)
    with zipfile.ZipFile(source) as archive:
        first_csv = next((name for name in archive.namelist() if name.lower().endswith(".csv")), None)
        if first_csv != item["csv_member"]:
            raise RuntimeError("original observed EPA first CSV member differs")
        with archive.open(first_csv) as stream:
            for chunk in pd.read_csv(stream, chunksize=CHUNK_ROWS, dtype=str, keep_default_na=False, low_memory=False,
                                     usecols=lambda name: normalize(name) in FIELDS):
                diagnostic.add(chunk)
    summary, streams = diagnostic.finish()
    details = output / "stream_metadata.json"
    write_json(details, dict(schema=NAME, case=args.case, stream_key_fields=KEY_FIELDS, streams=streams,
        observation_values_or_hourly_masks_written=False, source_modified=False))
    report = dict(summary, schema=NAME, state="EPA_TRAINING_SOURCE_SEMANTICS_DIAGNOSTIC_COMPLETE_ONLY",
        scheduler_task_id=task, launch_token=token, node=node, uid=1004, gid=1008, input=item,
        runtime=dict(python=sys.version.split()[0], executable=sys.executable, pandas=pd.__version__, numpy=np.__version__),
        chunk_rows=CHUNK_ROWS, station_stream_details_server_only=str(details), training_years=list(TRAIN_YEARS),
        future_or_validation_archives_opened=False, out_of_training_values_classified=False,
        stream_values_merged_or_units_converted=False, cohort_selected=False, training_arrays_written=False,
        old_inputs_modified=False, training_source_accepted=False, scientific_acceptance=False, new_hashes=False)
    if len(json.dumps(report, sort_keys=True).encode()) > 16384:
        raise RuntimeError("EPA source diagnostic summary exceeds16KiB; detailed metadata remain server-only")
    write_json(output / "complete.json", report)
    return report


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, allow_nan=False), flush=True)
