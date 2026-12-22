"""TAMU load training-only parsing, complete-contribution masks and MW centering."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timedelta
import json
from pathlib import Path
import re

import numpy as np
from stage1b_epa_calendar_boundary_core_20261017 import forward_fill

SCHEMA = "stage1b_tamu_load_calendar_boundary_20261018_r1"
SOURCE = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/data/stage1b_tamu_load_raw_20261018_r1")
CSV_NAME = "Time Series/ACTIVISg2000_load_time_series_MW.csv"
UNIT = "MW"
MODEL_SIGNAL = "causally_filled_MW_minus_this_view_fitting_complete_observation_mean_MW"
START, TRAIN_STOP, VALIDATION_STOP, END = "2016-01-01T00", "2016-07-01T00", "2016-10-01T00", "2017-01-01T00"
TRAIN_ROWS, YEAR_ROWS = 4368, 8784
MIN_ACTIVE_FRACTION = 0.70
FOLDS = (("train_janfeb_hold_marapr", 1440, 2904), ("train_janapr_hold_mayjun", 2904, 4368))
EXPECTED_HEADER = dict(first_header_columns=1356, second_header_columns=1356, date_index=0, time_index=1,
    metadata_labels=["Date", "Time", "Num Load", "Total MW Load", "Total Mvar Load"],
    MW_contribution_columns=1350, distinct_BUS_I=1125, multiple_contribution_bus_count=180,
    maximum_contributions_per_bus=5, duplicate_contribution_keys=0,
    first_calendar_label=dict(Date="1/1/2016", Time="12:00:00 AM"))


@dataclass(frozen=True)
class BoundaryView:
    arrays: dict
    summary: dict


def calendar_roles():
    dates = np.arange(np.datetime64(START), np.datetime64(END), np.timedelta64(1, "h"))
    return {name: dict(half_open_rows=[first, stop], count=stop - first,
        first=str(dates[first]), last=str(dates[stop - 1]))
        for name, first, stop in (("training", 0, 4368), ("validation", 4368, 6576), ("future", 6576, 8784))}


def aggregate_complete_contributions(values, contribution_bus_ids):
    """A bus-hour is observed only when every named contribution is finite."""
    values = np.asarray(values, dtype=np.float64)
    contribution_bus_ids = np.asarray(contribution_bus_ids, dtype=np.int64)
    if values.ndim != 2 or contribution_bus_ids.shape != (values.shape[1],):
        raise ValueError("TAMU contribution axes differ")
    nodes = np.unique(contribution_bus_ids)
    finite = np.isfinite(values)
    aggregated = np.full((values.shape[0], len(nodes)), np.nan)
    observed = np.zeros(aggregated.shape, dtype=bool)
    for column, bus in enumerate(nodes):
        members = contribution_bus_ids == bus
        complete = finite[:, members].all(axis=1)
        sums = np.where(finite[:, members], values[:, members], 0.0).sum(axis=1)
        observed[:, column] = complete & np.isfinite(sums)
        aggregated[observed[:, column], column] = sums[observed[:, column]]
    return aggregated, observed, finite, nodes


def prepare_view(bus_values, bus_observed, contribution_observed, node_ids, contribution_bus_ids,
                 contribution_load_ids, dates, *, train_stop, held_stop, name):
    dates = np.asarray(dates).astype("datetime64[us]")
    values = np.asarray(bus_values, dtype=np.float64)
    mask = np.asarray(bus_observed, dtype=bool)
    contribution_mask = np.asarray(contribution_observed, dtype=bool)
    node_ids = np.asarray(node_ids, dtype=np.int64)
    contribution_bus_ids = np.asarray(contribution_bus_ids, dtype=np.int64)
    contribution_load_ids = np.asarray(contribution_load_ids, dtype=np.int64)
    if (values.shape != (len(dates), len(node_ids)) or mask.shape != values.shape
            or not np.array_equal(np.isfinite(values), mask)
            or contribution_mask.shape != (len(dates), len(contribution_bus_ids))
            or contribution_load_ids.shape != contribution_bus_ids.shape
            or not 0 < train_stop <= len(dates)
            or (held_stop is not None and not train_stop < held_stop <= len(dates))
            or dates[-1] >= np.datetime64(TRAIN_STOP, "us")):
        raise ValueError("TAMU training-only contribution/bus/calendar axes differ")
    train, train_mask = values[:train_stop], mask[:train_stop]
    activity = (train_mask & (train != 0.0)).mean(axis=0)
    coverage = train_mask.mean(axis=0)
    keep = activity >= MIN_ACTIVE_FRACTION
    if keep.sum() < 2:
        raise ValueError("fewer than two buses meet this fitting block's70% complete-nonzero activity")
    train, train_mask = train[:, keep], train_mask[:, keep]
    center = np.nanmean(train, axis=0)
    filled = forward_fill(train, center)
    retained = node_ids[keep]
    selected_contributions = np.isin(contribution_bus_ids, retained)
    arrays = {"node_ids.npy": retained, "candidate_bus_ids.npy": node_ids,
        "candidate_activity_fraction.npy": activity, "candidate_complete_observation_fraction.npy": coverage,
        "candidate_eligible.npy": keep, "contribution_bus_ids.npy": contribution_bus_ids[selected_contributions],
        "contribution_load_ids.npy": contribution_load_ids[selected_contributions],
        "train_load_mw.npy": train, "train_observed.npy": train_mask,
        "train_contribution_observed.npy": contribution_mask[:train_stop, selected_contributions],
        "train_center_mw.npy": center, "train_model_input_centered_mw.npy": filled - center,
        "train_timestamps_us.npy": dates[:train_stop].astype(np.int64)}
    summary = dict(name=name, candidate_buses=len(node_ids), retained_buses=int(keep.sum()),
        retained_contributions=int(selected_contributions.sum()), train_rows=train_stop,
        train_first=str(dates[0]), train_last=str(dates[train_stop - 1]), source_unit=UNIT, model_signal=MODEL_SIGNAL,
        training_complete_observed_bus_hours=int(train_mask.sum()),
        training_missing_bus_hours=int((~train_mask).sum()),
        training_observed_zero_bus_hours=int((train_mask & (train == 0.0)).sum()),
        training_observed_negative_bus_hours=int((train_mask & (train < 0.0)).sum()),
        training_zero_variance_buses=int((np.nanvar(train, axis=0) == 0.0).sum()),
        minimum_retained_training_activity_fraction=float(activity[keep].min()),
        minimum_retained_training_complete_observation_fraction=float(coverage[keep].min()),
        eligibility="complete_observed_nonzero_hours_divided_by_this_fitting_block_total_hours_at_least0.70",
        location_fit_partition="this_view_fitting_complete_bus_observations_only",
        contribution_aggregation="sum_only_if_all_named_contributions_finite_else_missing",
        zero_load_is_valid_observation=True, standard_deviation_scaling=False, log1p_applied=False,
        fitting_initial_fill="this_fitting_complete_observation_mean_then_forward_fill",
        held_fill="last_filled_training_MW_then_current_or_earlier_held_complete_observations_only",
        scoring_truth="original_complete_bus_observation_mask_not_filled_truth")
    if held_stop is not None:
        held, held_mask = values[train_stop:held_stop, keep], mask[train_stop:held_stop, keep]
        arrays.update({"held_training_load_mw.npy": held, "held_training_observed.npy": held_mask,
            "held_training_contribution_observed.npy": contribution_mask[train_stop:held_stop, selected_contributions],
            "held_training_model_input_centered_mw.npy": forward_fill(held, filled[-1]) - center,
            "held_training_timestamps_us.npy": dates[train_stop:held_stop].astype(np.int64)})
        summary.update(held_rows=held_stop - train_stop, held_first=str(dates[train_stop]),
            held_last=str(dates[held_stop - 1]), held_complete_observed_bus_hours=int(held_mask.sum()),
            held_missing_bus_hours=int((~held_mask).sum()), held_role="training_internal_roll_forward_only")
    return BoundaryView(arrays, summary)


def load_training_source():
    publication = json.loads((SOURCE / "complete.json").read_text())
    if (publication.get("schema") != "stage1b_tamu_existing_load_source_transfer_20261018_r1"
            or publication.get("state") != "TAMU_EXISTING_LOAD_SOURCE_TRANSFER_COMPLETE"
            or publication.get("owner") != "stage1b_tamu_load_source_stream_upload_20261018_r1"
            or publication.get("target") != str(SOURCE)
            or publication.get("file_count") != 3 or publication.get("payload_bytes") != 107115910
            or publication.get("destination_readback_digests_match") is not True
            or publication.get("complete_published_last") is not True
            or publication.get("load_header") != EXPECTED_HEADER):
        raise ValueError("accepted new TAMU source publication/header differs")
    with (SOURCE / "bus.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    static_ids = [int(row["BUS_I"]) for row in rows]
    if len(set(static_ids)) != len(static_ids):
        raise ValueError("original TAMU static BUS_I axis duplicated")
    quality = dict(training_missing_or_unparseable_contribution_cells=0,
        training_numeric_nonfinite_contribution_cells=0, training_negative_finite_contribution_cells=0,
        training_zero_finite_contribution_cells=0)
    first = datetime(2016, 1, 1)
    count = 0
    with (SOURCE / CSV_NAME).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        header0, labels = next(reader), next(reader)
        pattern = re.compile(r"^Bus\s+(\d+)\s+#(\d+)\s+(MW|MVAR)$")
        matches = [(index, pattern.fullmatch(label)) for index, label in enumerate(labels)]
        columns = [(index, int(match[1]), int(match[2])) for index, match in matches if match and match[3] == "MW"]
        buses = np.asarray([bus for index, bus, load in columns], dtype=np.int64)
        loads = np.asarray([load for index, bus, load in columns], dtype=np.int64)
        unique, counts = np.unique(buses, return_counts=True)
        header = dict(first_header_columns=len(header0), second_header_columns=len(labels), date_index=labels.index("Date"),
            time_index=labels.index("Time"), metadata_labels=labels[:5], MW_contribution_columns=len(columns),
            distinct_BUS_I=len(unique), multiple_contribution_bus_count=int((counts > 1).sum()),
            maximum_contributions_per_bus=int(counts.max()), duplicate_contribution_keys=len(columns) - len(set(zip(buses, loads))),
            first_calendar_label=EXPECTED_HEADER["first_calendar_label"])
        if (header != EXPECTED_HEADER or any(match and match[3] != "MW" for index, match in matches)
                or not set(map(int, unique)).issubset(static_ids)):
            raise ValueError("new TAMU contribution header/static physical BUS_I binding differs")
        values = np.full((TRAIN_ROWS, len(columns)), np.nan)
        for index, row in enumerate(reader):
            if (index >= YEAR_ROWS or len(row) != len(labels)
                    or datetime.strptime(row[0] + " " + row[1], "%m/%d/%Y %I:%M:%S %p") != first + timedelta(hours=index)):
                raise ValueError("original TAMU calendar is not the fixed continuous2016 hourly year")
            if index == 0 and dict(Date=row[0], Time=row[1]) != EXPECTED_HEADER["first_calendar_label"]:
                raise ValueError("new TAMU first Date/Time label differs from delivered header metadata")
            count += 1
            if index >= TRAIN_ROWS:
                continue  # Dates/width only outside training; no load-cell float conversion.
            for column, (source_column, bus, load) in enumerate(columns):
                try:
                    value = float(row[source_column])
                except ValueError:
                    quality["training_missing_or_unparseable_contribution_cells"] += 1
                    continue
                if not np.isfinite(value):
                    quality["training_numeric_nonfinite_contribution_cells"] += 1
                elif value < 0.0:
                    quality["training_negative_finite_contribution_cells"] += 1
                elif value == 0.0:
                    quality["training_zero_finite_contribution_cells"] += 1
                values[index, column] = value
    if count != YEAR_ROWS:
        raise ValueError("original TAMU hourly year is incomplete")
    scope = dict(source=str(SOURCE), source_csv=str(SOURCE / CSV_NAME), source_publication=str(SOURCE / "complete.json"),
        delivered_header=header, full_calendar_rows=count, calendar_continuous_hourly=True,
        calendar_timezone="source_unspecified_preserved_calendar_labels", static_bus_rows=len(static_ids),
        all_contribution_bus_ids_in_static_bus_table=True, training_numeric_rows=TRAIN_ROWS,
        validation_or_future_numeric_cells_parsed=False, nontraining_cells_mechanically_tokenized=True,
        future_access_isolation_established=False, source_first_copy_reverified=False, branch_values_read=False,
        old_cache_or_full_window_eligibility_used=False, training_contribution_quality=quality)
    return values, buses, loads, scope


def prepare_training_views(values, contribution_bus_ids, contribution_load_ids):
    if values.shape[0] != TRAIN_ROWS:
        raise ValueError("fixed TAMU Jan-Jun training prefix required")
    bus_values, bus_mask, contribution_mask, nodes = aggregate_complete_contributions(values, contribution_bus_ids)
    dates = np.arange(np.datetime64(START), np.datetime64(TRAIN_STOP), np.timedelta64(1, "h"))
    arguments = (bus_values, bus_mask, contribution_mask, nodes, contribution_bus_ids, contribution_load_ids, dates)
    views = {"full_training": prepare_view(*arguments, train_stop=TRAIN_ROWS, held_stop=None, name="full_training")}
    for name, train_stop, held_stop in FOLDS:
        views[name] = prepare_view(*arguments, train_stop=train_stop, held_stop=held_stop, name=name)
    return views
