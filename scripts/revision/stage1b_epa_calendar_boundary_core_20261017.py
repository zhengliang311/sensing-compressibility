"""Pure EPA training-boundary operations; no file, network or process access."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np


SCHEMA = "stage1b_epa_california_calendar_boundary_20261017_r1"
START = "2018-01-01T00"
TRAIN_STOP = "2022-01-01T00"
VALIDATION_STOP = "2023-01-01T00"
END = "2025-01-01T00"
MIN_COMPLETENESS = 0.50
MAX_GAP_HOURS = 720
SCALE_FLOOR = 1.0e-6
FOLDS = (("train2018_hold2019", "2019-01-01T00", "2020-01-01T00"),
         ("train2018_2019_hold2020", "2020-01-01T00", "2021-01-01T00"),
         ("train2018_2020_hold2021", "2021-01-01T00", TRAIN_STOP))


@dataclass(frozen=True)
class BoundaryView:
    arrays: dict[str, np.ndarray]
    summary: dict[str, Any]


def calendar_roles(dates: np.ndarray) -> dict[str, Any]:
    """Check the source's documented full hourly calendar, not its observations."""
    ticks = np.asarray(dates).astype("datetime64[h]")
    expected = np.arange(np.datetime64(START), np.datetime64(END), np.timedelta64(1, "h"))
    # Checking at us resolution also rejects a half-hour axis silently floored to h.
    if (ticks.shape != expected.shape
            or not np.array_equal(np.asarray(dates).astype("datetime64[us]"),
                                  expected.astype("datetime64[us]"))):
        raise ValueError("EPA source does not have the fixed 2018-2024 hourly GMT calendar")
    boundaries = [0] + [int(np.searchsorted(ticks, np.datetime64(end)))
                        for end in (TRAIN_STOP, VALIDATION_STOP, END)]
    roles = {}
    for name, first, stop in zip(("training", "validation", "future"),
                                boundaries[:-1], boundaries[1:]):
        roles[name] = {"half_open_rows": [first, stop], "count": stop - first,
                       "first": str(ticks[first]), "last": str(ticks[stop - 1])}
    return roles


def longest_missing_run(mask: np.ndarray) -> int:
    missing = ~np.asarray(mask, dtype=bool)
    edges = np.diff(np.r_[False, missing, False].astype(np.int8))
    first, stop = np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)
    return int(np.max(stop - first)) if len(first) else 0


def forward_fill(values: np.ndarray, initial: np.ndarray) -> np.ndarray:
    """Use the last available value; never inspect a later evaluation row."""
    values = np.asarray(values, dtype=np.float64)
    initial = np.asarray(initial, dtype=np.float64)
    if values.ndim != 2 or initial.shape != (values.shape[1],) or not np.all(np.isfinite(initial)):
        raise ValueError("fill shape or initial values differ")
    if np.any(np.isinf(values)):
        raise ValueError("EPA training-period observations contain infinity")
    filled = np.empty_like(values)
    for column in range(values.shape[1]):
        observed = np.isfinite(values[:, column])
        indexes = np.maximum.accumulate(np.where(observed, np.arange(len(values)), -1))
        present = indexes >= 0
        filled[:, column] = initial[column]
        filled[present, column] = values[indexes[present], column]
    return filled


def prepare_view(values: np.ndarray, dates: np.ndarray, node_ids: np.ndarray,
                 coordinates: np.ndarray, *, train_stop: int, held_stop: int | None,
                 name: str) -> BoundaryView:
    """Eligibility, mean and scale depend only on this view's fitting block.

    ``values`` must contain only 2018-2021 observations, never validation/future.
    The three held blocks are within that same permitted training period.
    """
    values = np.asarray(values, dtype=np.float64)
    dates = np.asarray(dates).astype("datetime64[us]")
    node_ids = np.asarray(node_ids)
    coordinates = np.asarray(coordinates, dtype=np.float64)
    if (values.ndim != 2 or values.shape != (len(dates), len(node_ids))
            or coordinates.shape != (len(node_ids), 2)
            or len(set(map(str, node_ids))) != len(node_ids)
            or not 0 < train_stop <= len(values)
            or (held_stop is not None and not train_stop < held_stop <= len(values))):
        raise ValueError("training-boundary shapes, identity or rows differ")
    if len(dates) and dates[-1] >= np.datetime64(TRAIN_STOP, "us"):
        raise ValueError("validation or future observations cannot enter the pure boundary core")
    train = values[:train_stop]
    if np.any(np.isinf(train)):
        raise ValueError("EPA fitting observations contain infinity")
    mask = np.isfinite(train)
    completeness = mask.mean(axis=0)
    gaps = np.asarray([longest_missing_run(mask[:, j]) for j in range(train.shape[1])])
    eligible = ((completeness >= MIN_COMPLETENESS) & (gaps <= MAX_GAP_HOURS)
                & np.all(np.isfinite(coordinates), axis=1))
    if int(eligible.sum()) < 2:
        raise ValueError("fewer than two stations meet the prespecified training-only qualification")
    train, mask = train[:, eligible], mask[:, eligible]
    center = np.nanmean(train, axis=0)
    scale = np.maximum(np.nanstd(train, axis=0), SCALE_FLOOR)
    # Initial gaps in the fitting block use its fitted mean. This is a fitted
    # training preprocessing operation, not a claim of online training-time inference.
    filled = forward_fill(train, center)
    arrays = {
        "node_ids.npy": node_ids[eligible].astype("U"),
        "coordinates_lat_lon.npy": coordinates[eligible],
        "train_pm25.npy": train,
        "train_observed.npy": mask,
        "train_model_input_z.npy": (filled - center) / scale,
        "train_center_pm25.npy": center,
        "train_scale_pm25.npy": scale,
        "train_timestamps_us.npy": dates[:train_stop].astype(np.int64),
    }
    summary: dict[str, Any] = {
        "name": name, "source_candidate_stations": int(len(node_ids)),
        "retained_stations": int(eligible.sum()), "train_rows": train_stop,
        "train_first": str(dates[0]), "train_last": str(dates[train_stop - 1]),
        "training_observed_count": int(mask.sum()),
        "minimum_training_completeness": float(completeness[eligible].min()),
        "largest_training_gap_hours": int(gaps[eligible].max()),
        "training_zero_variance_stations": int(np.sum(np.nanstd(train, axis=0) == 0)),
        "eligibility_fit_partition": "this_view_training_block_only",
        "location_scale_fit_partition": "this_view_training_block_observed_values_only",
        "fitting_initial_gap_fill": "training_observed_mean_then_forward_fill",
        "held_block_fill": "last_training_or_current_or_earlier_held_observation_only",
        "scoring_truth": "raw_observed_mask_only_not_imputed_values",
    }
    if held_stop is not None:
        held = values[train_stop:held_stop, eligible]
        held_mask = np.isfinite(held)
        held_filled = forward_fill(held, filled[-1])
        arrays.update({"held_training_pm25.npy": held,
                       "held_training_observed.npy": held_mask,
                       "held_training_model_input_z.npy": (held_filled - center) / scale,
                       "held_training_timestamps_us.npy": dates[train_stop:held_stop].astype(np.int64)})
        summary.update(held_rows=held_stop - train_stop, held_first=str(dates[train_stop]),
                       held_last=str(dates[held_stop - 1]), held_role="training_period_roll_forward_only")
    return BoundaryView(arrays, summary)


def prepare_training_views(values: np.ndarray, dates: np.ndarray, node_ids: np.ndarray,
                           coordinates: np.ndarray) -> dict[str, BoundaryView]:
    dates = np.asarray(dates).astype("datetime64[h]")
    result = {"full_training": prepare_view(values, dates, node_ids, coordinates,
               train_stop=len(dates), held_stop=None, name="full_training")}
    for name, first, last in FOLDS:
        train_stop = int(np.searchsorted(dates, np.datetime64(first)))
        held_stop = int(np.searchsorted(dates, np.datetime64(last)))
        result[name] = prepare_view(values, dates, node_ids, coordinates,
                                  train_stop=train_stop, held_stop=held_stop, name=name)
    return result
