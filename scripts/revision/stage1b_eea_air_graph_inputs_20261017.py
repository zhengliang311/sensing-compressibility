"""Explicit EEA fitting-view binding to the existing common air graph math.

This is a new train-only regional analysis, not reproduction of old EEA graphs.
No EPA input identity, LC concentration unit or whole-window station set is used.
"""
from __future__ import annotations

import json
from pathlib import Path

import stage1b_epa_air_graph_adapter_20261017 as air_math


SCHEMA = "stage1b_eea_air_training_graph_20261017_r1"
BOUNDARY_SCHEMA = "stage1b_eea_germany_calendar_boundary_20261017_r1"
SCALE_ID = "eea_hourly_pm25_germany_L0"
UNIT = "ug/m3"
VIEWS = {"full_training": (35064, 146), "train2018_hold2019": (8760, 149),
         "train2018_2019_hold2020": (17520, 147), "train2018_2020_hold2021": (26304, 144)}
POLICY = air_math.POLICY
POLICY_BINDING = {
    "choice": "same_new_train_only_air_policy_as_EPA_for_cross_region_comparability",
    "fixed_before_any_held_scoring": True,
    "old_EEA_descriptive_assets_modified": False,
    "old_EEA_builder_declared_defaults": {"sigma_km": 50.0, "MI_screen": 100,
        "Granger_screen": 100, "monthly_minimum_hours": 168},
    "old_EEA_actual_execution_arguments_claimed_observed": False,
    "new_EEA_policy": {"sigma_km": 300.0, "MI_screen": 48,
        "Granger_screen": 32, "monthly_minimum_hours": 336},
    "old_EEA_graph_reproduction_claimed": False,
    "result_based_parameter_selection_or_added_sensitivity": False,
}
build_training_graph = air_math.build_training_graph
INPUT_NAMES = ("train_model_input_z.npy", "train_timestamps_us.npy", "coordinates_lat_lon.npy",
               "node_ids.npy", "train_observed.npy")


def read_fitting_arrays(source: Path, view: str, np):
    """Load only this new computation's necessary accepted fitting inputs."""
    with (source / "manifest.json").open("r", encoding="utf-8") as stream:
        manifest = json.load(stream)
    rows, nodes = VIEWS[view]
    if (manifest["schema"] != BOUNDARY_SCHEMA or manifest["scale_id"] != SCALE_ID
            or manifest["source_unit"] != UNIT or manifest["summary"]["name"] != view
            or manifest["summary"]["train_rows"] != rows
            or manifest["summary"]["retained_stations"] != nodes):
        raise RuntimeError("accepted EEA fitting view/schema/physical axis/unit differs")
    arrays = {name: np.load(source / name, mmap_mode="r", allow_pickle=False) for name in INPUT_NAMES}
    expected_shapes = {"train_model_input_z.npy": (rows, nodes), "train_timestamps_us.npy": (rows,),
                       "coordinates_lat_lon.npy": (nodes, 2), "node_ids.npy": (nodes,),
                       "train_observed.npy": (rows, nodes)}
    for name, value in arrays.items():
        record = manifest["artifacts"][name]
        if (value.shape != expected_shapes[name] or list(value.shape) != record["shape"]
                or str(value.dtype) != record["dtype"]):
            raise RuntimeError("EEA fitting artifact differs from its own physical station/calendar axis")
    if arrays["train_observed.npy"].dtype != np.bool_:
        raise RuntimeError("EEA original raw observation mask must remain boolean")
    return arrays, manifest
