"""M25 forward-fold sources and their recorded contracts. No file reads.

Fit only on the train block. Select retained columns of held_model and
held_observed before prediction. held_volume is exclusively scoring truth.
"""
from pathlib import PurePosixPath

import numpy as np
import stage2_webtris_excursion_prefixes_20261214_r1 as prefixes


ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SCHEMA = "stage1b_webtris_m25_training_boundary_20261017_r1"
BOUNDARY = ROOT/"data"/SCHEMA
GRAPHS = {"train2w_hold2w": "t8398", "train4w_hold2w": "t8399"}
UNIT = "vehicles_per_15_minute_reporting_interval"
FILES = dict(train_us="train_timestamps_us.npy", held_us="held_training_timestamps_us.npy",
             boundary_ids="node_ids.npy", train_volume="train_volume.npy",
             train_observed="train_observed.npy", train_model="train_model_input_centered_log1p.npy",
             center="train_center_log1p_volume.npy", held_model="held_training_model_input_centered_log1p.npy",
             held_observed="held_training_observed.npy", held_volume="held_training_volume.npy")


def paths(view):
    if view not in prefixes.FOLDS:
        raise ValueError("expected an M25 internal forward fold")
    graph = ROOT/"data"/("stage1b_webtris_traffic_graph_20261018_r1__"+view)
    files = dict(boundary_complete=BOUNDARY/"complete.json", manifest=BOUNDARY/view/"manifest.json",
                 graph_complete=graph/"complete.json", graph_ids=graph/"node_ids.npy", basis=graph/"node_basis.npy")
    files.update({role: BOUNDARY/view/name for role, name in FILES.items()})
    return {role: str(path) for role, path in files.items()}


def bind(view, boundary_complete, manifest, graph_complete):
    """Return the 12 required array declarations; actual axis checks belong to prefixes.bind."""
    p = paths(view)
    t, n, k = prefixes.FOLDS[view]
    start = np.datetime64("2024-01-01", "us")
    step = np.timedelta64(15, "m")
    split, stop = start + t*step, start + (t+1344)*step
    source = str(ROOT/"data/stage1b_webtris_m25_raw_20261017_r1")
    for item in (boundary_complete, manifest):
        if (item.get("schema") != SCHEMA or item.get("scale_id") != "webtris_m25_L0"
                or item.get("source") != source or item.get("source_unit") != UNIT
                or item.get("source_scope") != str(BOUNDARY/"source_input_scope.json")
                or item.get("old_full_window_completeness_or_interpolated_cache_used") is not False
                or item.get("validation_or_future_volume_cells_numerically_parsed") is not False):
            raise ValueError("different M25 training source or scope")
    summary = manifest["summary"]
    expected = dict(name=view, retained_stations=n, train_rows=t, held_rows=1344,
                    train_first=str(start), train_last=str(split-step),
                    held_first=str(split), held_last=str(stop-step),
                    held_role="training_internal_roll_forward_only", raw_flow_unit=UNIT,
                    eligibility="this_view_training_completeness_at_least_0.70",
                    model_signal="log1p_volume_centered_by_this_view_training_observed_mean",
                    fitting_initial_gap_fill="training_observed_log1p_mean_then_forward_fill",
                    held_fill="last_training_or_current_or_earlier_held_observation_only",
                    scoring_truth="raw_observed_volume_mask_only")
    if (boundary_complete.get("scheduler_task_id") != "t7278"
            or boundary_complete.get("state") != "TRAINING_BOUNDARY_PUBLISHED_ONLY"
            or boundary_complete["views"].get(view) != summary
            or any(summary.get(key) != val for key, val in expected.items())):
        raise ValueError("different fitting or held calendar, station count or signal")
    g = graph_complete
    graph = dict(schema="stage1b_webtris_traffic_training_graph_20261018_r1",
                 state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY",
                 scheduler_task_id=GRAPHS[view], view=view, scale_id="webtris_m25_L0",
                 source_unit=UNIT, source_view=str(BOUNDARY/view), source_manifest=p["manifest"],
                 source_model_input=p["train_model"], raw_observation_mask=p["train_observed"])
    fit = dict(physical_node_count=n, K_op=k, epsilon=.05, fitting_rows=t, sampling_minutes=15,
               first_fitting_timestamp_us=int(start.astype(np.int64)),
               last_fitting_timestamp_us=int((split-step).astype(np.int64)))
    if (any(g.get(key) != val for key, val in graph.items())
            or any(g["summary"].get(key) != val for key, val in fit.items())
            or g["summary"].get("resolved") is not True or g["summary"].get("complete_spectrum") is not True
            or g.get("held_block_read") is not False or g.get("validation_or_future_read") is not False):
        raise ValueError("different fold, basis or training graph provenance")

    expected = dict(train_us=([t], "int64"), held_us=([1344], "int64"), center=([n], "float64"),
                    boundary_ids=([n], "<U5"), graph_ids=([n], "<U5"), basis=([n, n], "float64"))
    for block, length in (("train", t), ("held", 1344)):
        for suffix in ("volume", "model", "observed"):
            expected[block+"_"+suffix] = ([length, n], "bool" if suffix == "observed" else "float64")
    required = {}
    for role, (shape, dtype) in expected.items():
        declarations = manifest["artifacts"] if role in FILES else g["artifacts"]
        record = dict(shape=shape, dtype=dtype)
        if declarations.get(PurePosixPath(p[role]).name) != record:
            raise ValueError("wrong M25 array declaration: "+role)
        required[role] = record
    return required
