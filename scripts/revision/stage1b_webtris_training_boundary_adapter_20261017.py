"""WebTRIS M25 training-only volume parsing and frozen 6/3/3-week views."""
from __future__ import annotations

import csv
from dataclasses import dataclass
import gzip
import json
from pathlib import Path
import re

import numpy as np
import pandas as pd

from stage1b_epa_calendar_boundary_core_20261017 import forward_fill

SCHEMA = "stage1b_webtris_m25_training_boundary_20261017_r1"
SOURCE = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/data/stage1b_webtris_m25_raw_20261017_r1")
START, TRAIN_STOP, VALIDATION_STOP, END = "2024-01-01T00:00", "2024-02-12T00:00", "2024-03-04T00:00", "2024-03-25T00:00"
TRAIN_ROWS = 4032
MIN_COMPLETENESS = 0.70
FOLDS = (("train2w_hold2w", 1344, 2688), ("train4w_hold2w", 2688, 4032))
UNIT = "vehicles_per_15_minute_reporting_interval"
MODEL_SIGNAL = "log1p_volume_centered_by_this_view_training_observed_mean"


@dataclass(frozen=True)
class BoundaryView:
    arrays: dict
    summary: dict


def calendar_roles():
    dates = np.arange(np.datetime64(START), np.datetime64(END), np.timedelta64(15, "m"))
    endpoints = (0, 4032, 6048, 8064)
    return {name: dict(half_open_rows=[first, stop], count=stop - first,
                      first=str(dates[first]), last=str(dates[stop - 1]))
            for name, first, stop in zip(("training", "validation", "future"), endpoints[:-1], endpoints[1:])}


def metadata_candidates(rows):
    selected, seen = [], set()
    for row in rows:
        if row["status"].strip().lower() != "active" or row["route"].strip() != "M25":
            continue
        coordinates = (float(row["latitude"] or "nan"), float(row["longitude"] or "nan"))
        if not np.all(np.isfinite(coordinates)):
            continue
        site = row["site_id"].strip()
        if not site or site in seen:
            raise ValueError("WebTRIS candidate physical site_id is absent or duplicated")
        seen.add(site)
        chain = float(row["chain_pos"] or "nan")
        selected.append(dict(site_id=site, route="M25", direction=row["direction"].strip(),
                             chain_pos=chain, latitude=coordinates[0], longitude=coordinates[1]))
    selected.sort(key=lambda row: (row["route"], row["direction"],
                                  row["chain_pos"] if np.isfinite(row["chain_pos"]) else np.inf,
                                  row["site_id"]))
    return selected


def parse_training_rows(rows, site_id, date_cache=None):
    """Scan dates in streamed records; never inspect a non-training volume cell.

    Original report pagination does not promise sorted rows, so encountering a
    later date cannot safely terminate the scan. Only date/identity strings are
    used outside the training window, not their Total Volume values.
    """
    cache = {} if date_cache is None else date_cache
    sums = np.zeros(TRAIN_ROWS, dtype=np.float64)
    counts = np.zeros(TRAIN_ROWS, dtype=np.int32)
    facts = dict(training_records=0, nontraining_date_rows_ignored=0, invalid_timestamp_rows=0)
    for row in rows:
        if row["site_id"].strip() != site_id:
            raise ValueError("WebTRIS report row does not match its physical source site_id")
        text = row["Report Date"].strip()
        if text not in cache:
            value = pd.to_datetime(text, errors="coerce")
            cache[text] = None if pd.isna(value) else np.datetime64(value.normalize().to_datetime64(), "D")
        date = cache[text]
        if date is None:
            facts["invalid_timestamp_rows"] += 1
            continue
        if not np.datetime64(START, "D") <= date < np.datetime64(TRAIN_STOP, "D"):
            facts["nontraining_date_rows_ignored"] += 1
            continue
        try:
            interval = float(row["Time Interval"])
        except ValueError:
            interval = np.nan
        if not np.isfinite(interval) or interval != int(interval) or not 0 <= interval < 96:
            facts["invalid_timestamp_rows"] += 1
            continue
        index = int((date - np.datetime64(START, "D")).astype(int)) * 96 + int(interval)
        facts["training_records"] += 1
        try:
            volume = float(row["Total Volume"])
        except ValueError:
            volume = np.nan  # Original producer's to_numeric(errors='coerce').
        if np.isinf(volume) or (np.isfinite(volume) and volume < 0):
            raise ValueError("WebTRIS training Total Volume is infinite or negative; source interpretation required")
        if np.isfinite(volume):
            sums[index] += volume
            counts[index] += 1
    values = np.full(TRAIN_ROWS, np.nan)
    values[counts > 0] = sums[counts > 0]
    facts["duplicate_observed_training_records_summed"] = int(np.maximum(counts - 1, 0).sum())
    return values, facts


def load_training_source():
    # These accepted transfer records are consumed for file coverage, not rehashed
    # or recertified. Payloads below are first decoded only on the compute node.
    complete = json.loads((SOURCE / "complete.json").read_text())
    if (complete.get("state"), complete.get("file_count"), complete.get("payload_bytes")) != (
            "WEBTRIS_EXISTING_SOURCE_TRANSFER_COMPLETE", 989, 84804587):
        raise ValueError("published fixed WebTRIS source transfer record differs")
    records = json.loads((SOURCE / "file_manifest.json").read_text())["files"]
    reports = {}
    for record in records:
        match = re.fullmatch(r"raw/20240101_20240324/site_([0-9]+)_20240101_20240324\.csv\.gz", record["relative_path"])
        if match:
            reports[match.group(1)] = record["relative_path"]
    if len(records) != 989 or len(reports) != 988:
        raise ValueError("fixed WebTRIS accepted source file coverage differs")
    with (SOURCE / "webtris_sites.csv").open(encoding="utf-8-sig", newline="") as stream:
        candidates = metadata_candidates(list(csv.DictReader(stream)))
    selected = [row for row in candidates if row["site_id"] in reports]
    missing = [row["site_id"] for row in candidates if row["site_id"] not in reports]
    if len(selected) < 2:
        raise ValueError("fewer than two M25 metadata candidates have an original report")
    columns, aggregate, date_cache = [], {}, {}
    for row in selected:
        with gzip.open(SOURCE / reports[row["site_id"]], "rt", encoding="utf-8-sig", newline="") as stream:
            values, facts = parse_training_rows(csv.DictReader(stream), row["site_id"], date_cache)
        columns.append(values)
        for name, count in facts.items():
            aggregate[name] = aggregate.get(name, 0) + count
    metadata = {"node_ids.npy": np.asarray([row["site_id"] for row in selected], dtype="U"),
                "coordinates_lat_lon.npy": np.asarray([[row["latitude"], row["longitude"]] for row in selected]),
                "route.npy": np.asarray([row["route"] for row in selected], dtype="U"),
                "direction.npy": np.asarray([row["direction"] for row in selected], dtype="U"),
                "chain_pos.npy": np.asarray([row["chain_pos"] for row in selected])}
    source_scope = dict(candidate_active_geolocated_m25=len(candidates),
                        candidates_with_original_report=len(selected),
                        missing_original_report_site_ids=missing, parser_counts=aggregate)
    return np.column_stack(columns), metadata, source_scope


def prepare_view(values, dates, metadata, *, train_stop, held_stop, name):
    values = np.asarray(values, dtype=np.float64)
    dates = np.asarray(dates).astype("datetime64[us]")
    n = len(metadata["node_ids.npy"])
    if (values.shape != (len(dates), n) or not 0 < train_stop <= len(values)
            or (held_stop is not None and not train_stop < held_stop <= len(values))
            or len(set(map(str, metadata["node_ids.npy"]))) != n
            or any(len(array) != n for array in metadata.values())
            or (len(dates) and dates[-1] >= np.datetime64(TRAIN_STOP, "us"))):
        raise ValueError("WebTRIS training-only view axes or calendar differ")
    train = values[:train_stop]
    if np.any(np.isinf(train)) or np.any(train[np.isfinite(train)] < 0):
        raise ValueError("WebTRIS fitting volumes must be nonnegative finite counts or missing")
    observed = np.isfinite(train)
    completeness = observed.mean(axis=0)
    keep = completeness >= MIN_COMPLETENESS
    if keep.sum() < 2:
        raise ValueError("fewer than two sites meet this fitting block's 70% completeness")
    train, observed = train[:, keep], observed[:, keep]
    logged = np.log1p(train)
    center = np.nanmean(logged, axis=0)
    filled = forward_fill(logged, center)
    arrays = {name: array[keep] for name, array in metadata.items()}
    arrays.update({"train_volume.npy": train, "train_observed.npy": observed,
                   "train_model_input_centered_log1p.npy": filled - center,
                   "train_center_log1p_volume.npy": center,
                   "train_timestamps_us.npy": dates[:train_stop].astype(np.int64)})
    summary = dict(name=name, candidate_stations=n, retained_stations=int(keep.sum()),
        train_rows=train_stop, train_first=str(dates[0]), train_last=str(dates[train_stop - 1]),
        minimum_training_completeness=float(completeness[keep].min()),
        training_observed_count=int(observed.sum()), eligibility="this_view_training_completeness_at_least_0.70",
        maximum_gap_eligibility_rule=None, raw_flow_unit=UNIT, model_signal=MODEL_SIGNAL,
        duplicate_timestamp_aggregation="sum_min_count_1", fitting_initial_gap_fill="training_observed_log1p_mean_then_forward_fill",
        held_fill="last_training_or_current_or_earlier_held_observation_only", scoring_truth="raw_observed_volume_mask_only")
    if held_stop is not None:
        held = values[train_stop:held_stop, keep]
        if np.any(np.isinf(held)) or np.any(held[np.isfinite(held)] < 0):
            raise ValueError("WebTRIS held-training volumes must be nonnegative finite counts or missing")
        arrays.update({"held_training_volume.npy": held,
                       "held_training_observed.npy": np.isfinite(held),
                       "held_training_model_input_centered_log1p.npy": forward_fill(np.log1p(held), filled[-1]) - center,
                       "held_training_timestamps_us.npy": dates[train_stop:held_stop].astype(np.int64)})
        summary.update(held_rows=held_stop - train_stop, held_first=str(dates[train_stop]),
                       held_last=str(dates[held_stop - 1]), held_role="training_internal_roll_forward_only")
    return BoundaryView(arrays, summary)


def prepare_training_views(values, metadata):
    dates = np.arange(np.datetime64(START), np.datetime64(TRAIN_STOP), np.timedelta64(15, "m"))
    if values.shape[0] != TRAIN_ROWS:
        raise ValueError("WebTRIS fixed six-week training prefix required")
    views = {"full_training": prepare_view(values, dates, metadata, train_stop=TRAIN_ROWS,
                                           held_stop=None, name="full_training")}
    for name, train_stop, held_stop in FOLDS:
        views[name] = prepare_view(values, dates, metadata, train_stop=train_stop, held_stop=held_stop, name=name)
    return views
