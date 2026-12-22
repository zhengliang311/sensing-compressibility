"""US101 train-only views using the unchanged PeMS parser/preprocessing primitives."""
import math
import numpy as np

SCHEMA = "stage1b_pems_d4_us101_training_boundary_20261018_r1"
SCALE_ID = "pems_d4_us101_L0"
UNIT = "vehicles_per_5_minute_reporting_interval"
PREPROCESSING = dict(source_signal="total_flow_vehicles_per_5_minute_reporting_interval",
    observation_mask="finite_nonnegative_total_flow_and_samples_gt0_and_percent_observed_eq100",
    eligibility_fraction=.70, eligibility_partition="this_view_fitting_rows_only",
    modeling_transform="log1p(total_flow)", missing_input_method="fitting_observed_median_log1p",
    center="fitting_observed_mean_log1p", scale="fitting_observed_population_std_or_one_if_le1e-12",
    held_preprocessing_refit=False, validation_or_future_input=False)


def select_us101_metadata(payload, core):
    metadata = core.parse_detector_metadata(payload)
    selected = np.flatnonzero(metadata.freeway == 101)
    if len(selected) == 0:
        raise ValueError("original D04 metadata has no US101 mainline candidates")
    return core._subset_metadata(metadata, selected)


def prepare_view(metadata, raw, *, fitting_rows, held_stop, core):
    """Fit this view independently; no dummy validation/future blocks or global edits."""
    core._validate_raw_block(raw, "new_L0_training_source")
    if (not np.array_equal(raw.detector_ids, metadata.detector_ids)
            or not 0 < fitting_rows <= held_stop <= len(raw.timestamps_us)):
        raise ValueError("new L0 fitting/held view axes differ")
    counts = raw.observation_mask[:fitting_rows].sum(axis=0, dtype=np.int64)
    minimum = math.ceil(.70 * fitting_rows)
    selected = np.flatnonzero(counts >= minimum)
    if len(selected) == 0:
        raise ValueError("new L0 fitting-only eligibility removed all candidates")
    retained = core._subset_metadata(metadata, selected)
    target = np.ascontiguousarray(raw.target_flow[:fitting_rows, selected])
    mask = np.ascontiguousarray(raw.observation_mask[:fitting_rows, selected])
    modeled = core._masked_log1p(target, mask)
    impute = np.nanmedian(modeled, axis=0)
    center = np.nanmean(modeled, axis=0)
    standard_deviation = np.nanstd(modeled, axis=0, ddof=0)
    scale = np.where(standard_deviation > core.MIN_SCALE, standard_deviation, 1.0)
    if not all(np.isfinite(value).all() for value in (impute, center, scale)):
        raise ValueError("new L0 fitting preprocessing is nonfinite")
    arrays = dict(core._metadata_arrays(retained))
    arrays.update({"candidate_detector_ids.npy": metadata.detector_ids,
        "candidate_training_observed_counts.npy": counts, "candidate_eligible_mask.npy": counts >= minimum,
        "train_target_flow.npy": target, "train_observed.npy": mask,
        "train_percent_observed.npy": np.ascontiguousarray(raw.percent_observed[:fitting_rows, selected]),
        "train_timestamps_us.npy": np.ascontiguousarray(raw.timestamps_us[:fitting_rows]),
        "train_model_input_z.npy": core._transform_block(target, mask, impute, center, scale),
        "train_impute_log1p.npy": impute, "train_center_log1p.npy": center, "train_scale_log1p.npy": scale})
    held_rows = held_stop - fitting_rows
    if held_rows:
        held_target = np.ascontiguousarray(raw.target_flow[fitting_rows:held_stop, selected])
        held_mask = np.ascontiguousarray(raw.observation_mask[fitting_rows:held_stop, selected])
        arrays.update({"held_training_target_flow.npy": held_target, "held_training_observed.npy": held_mask,
            "held_training_percent_observed.npy": np.ascontiguousarray(raw.percent_observed[fitting_rows:held_stop, selected]),
            "held_training_timestamps_us.npy": np.ascontiguousarray(raw.timestamps_us[fitting_rows:held_stop]),
            "held_training_model_input_z.npy": core._transform_block(held_target, held_mask, impute, center, scale)})
    summary = dict(candidate_stations=len(metadata.detector_ids), retained_stations=len(selected),
        fitting_rows=fitting_rows, held_training_rows=held_rows, minimum_fitting_observed_count=minimum,
        fitting_observed_count=int(mask.sum()), fitting_observed_fraction=float(mask.mean()),
        fitting_first_timestamp_us=int(raw.timestamps_us[0]), fitting_last_timestamp_us=int(raw.timestamps_us[fitting_rows - 1]),
        preprocessing_fit_partition="this_view_fitting_rows_only", validation_or_future_values_read=False,
        inherited_L1_935_station_filter=False)
    if held_rows:
        summary.update(held_first_timestamp_us=int(raw.timestamps_us[fitting_rows]),
            held_last_timestamp_us=int(raw.timestamps_us[held_stop - 1]), held_observed_count=int(held_mask.sum()),
            held_observed_fraction=float(held_mask.mean()))
    return arrays, summary
