"""WebTRIS training-internal held log1p-input projection at an accepted fixed rank."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import sys


ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
BOUNDARY = ROOT / "data/stage1b_webtris_m25_training_boundary_20261017_r1"
GRAPH_PREFIX = "data/stage1b_webtris_traffic_graph_20261018_r1__"
OUTPUT_PREFIX = "data/stage1b_webtris_fixed_basis_held_operational_20261018_r1__"
SCHEMA = "stage1b_webtris_fixed_basis_held_operational_20261018_r1"
SCALE_ID = "webtris_m25_L0"
UNIT = "vehicles_per_15_minute_reporting_interval"
MODEL_UNIT = "log1p_of_vehicles_per_15_minute_reporting_interval"
FOLDS = {
    "train2w_hold2w": dict(nodes=749, fixed_k=73, graph_task="t8398", held_start="2024-01-15T00:00", held_stop="2024-01-29T00:00"),
    "train4w_hold2w": dict(nodes=746, fixed_k=109, graph_task="t8399", held_start="2024-01-29T00:00", held_stop="2024-02-12T00:00"),
}
HELD_ROWS = 1344
HELD_INPUT = "held_training_model_input_centered_log1p.npy"
MASK_INPUT = "held_training_observed.npy"
TICKS_INPUT = "held_training_timestamps_us.npy"
CENTER_INPUT = "analysis_center_model_input.npy"
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
MEMORY_BYTES = 4 * 1024**3
PROTOCOL = dict(
    endpoint="filled_operational_log1p_input_energy_at_accepted_fixed_K",
    centering="boundary_training_observed_log1p_center_then_existing_fitted_graph_analysis_center_only",
    denominator="full_held_operational_log1p_input_energy",
    frozen_before_first_WebTRIS_held_score=True,
    informed_by_already_observed_EPA_and_EEA_diagnostics=True,
    entirely_untouched_external_confirmation_claimed=False,
    concrete_negative_controls_or_CI_added=False,
)


def read_inputs(source, graph, view, fixed_k, np):
    """Consume this new projection's accepted graph and exact held input axes."""
    complete = json.loads((graph / "complete.json").read_text(encoding="utf-8"))
    fold = FOLDS[view]
    nodes = fold["nodes"]
    if (type(fixed_k) is not int or fixed_k != fold["fixed_k"]
            or complete["schema"] != "stage1b_webtris_traffic_training_graph_20261018_r1"
            or complete["state"] != "TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY"
            or complete["scale_id"] != SCALE_ID or complete["view"] != view
            or complete["scheduler_task_id"] != fold["graph_task"]
            or complete["source_view"] != str(source) or complete["source_unit"] != UNIT
            or complete["source_model_input"] != str(source / "train_model_input_centered_log1p.npy")
            or complete["summary"]["physical_node_count"] != nodes
            or complete["summary"]["K_op"] != fixed_k or complete["summary"]["resolved"] is not True
            or complete["held_block_read"] is not False or complete["validation_or_future_read"] is not False):
        raise RuntimeError("accepted WebTRIS graph identity, fixed K, unit or physical axis differs")
    held = np.load(source / HELD_INPUT, mmap_mode="r", allow_pickle=False)
    mask = np.load(source / MASK_INPUT, mmap_mode="r", allow_pickle=False)
    ticks = np.load(source / TICKS_INPUT, mmap_mode="r", allow_pickle=False)
    source_ids = np.load(source / "node_ids.npy", allow_pickle=False)
    graph_ids = np.load(graph / "node_ids.npy", allow_pickle=False)
    basis = np.load(graph / "node_basis.npy", mmap_mode="r", allow_pickle=False)
    center = np.load(graph / CENTER_INPUT, allow_pickle=False)
    start = np.datetime64(fold["held_start"], "us").astype(np.int64)
    stop = np.datetime64(fold["held_stop"], "us").astype(np.int64)
    if (held.shape != (HELD_ROWS, nodes) or mask.shape != held.shape or ticks.shape != (HELD_ROWS,)
            or ticks.dtype != np.int64 or not np.all(np.diff(ticks) == 900000000)
            or ticks[0] != start or ticks[-1] != stop - 900000000
            or basis.shape != (nodes, nodes) or source_ids.shape != (nodes,)
            or not np.array_equal(source_ids, graph_ids)):
        raise RuntimeError("new WebTRIS held projection calendar or physical axis differs")
    return held, basis, center, mask, complete, (int(ticks[0]), int(ticks[-1]))


def score_inputs(held, basis, center, mask, fixed_k, scoring):
    report = scoring.score_fixed_subspace(held, basis, center, mask, rank=fixed_k)
    report.update(schema=SCHEMA, scale_id=SCALE_ID, source_unit=UNIT, model_input_unit=MODEL_UNIT,
        centering="subtract_existing_fitted_analysis_center_model_input_only",
        shared_scoring_math_source=str(Path(scoring.__file__).resolve()), protocol=PROTOCOL)
    return report


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--view", choices=tuple(FOLDS), required=True)
    parser.add_argument("--fixed-k", type=int, required=True,
                        help="Rank already accepted from this view's original graph complete; never selected on held values")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    source = BOUNDARY / args.view
    graph, output = ROOT / (GRAPH_PREFIX + args.view), ROOT / (OUTPUT_PREFIX + args.view)
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", view=args.view, fixed_K=args.fixed_k,
            source=str(source), graph=str(graph), output=str(output), schema=SCHEMA, protocol=PROTOCOL)))
        return
    node = socket.gethostname().split(".", 1)[0]
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or not (task.startswith("t") and task[1:].isdigit()) or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path(sys.executable).resolve() != PYTHON.resolve()):
        raise RuntimeError("actual Scheduleurm CPU-node/original runtime context required")
    affinity = len(os.sched_getaffinity(0))
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                     if line.startswith("MemAvailable:"))
    if affinity < 1 or available < MEMORY_BYTES // 1024:
        raise RuntimeError("WebTRIS held projection requires one affinity CPU and 4GiB available memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import stage1b_epa_fixed_basis_held_operational_20261017 as scoring
    if sys.version.split()[0] != "3.10.14" or np.__version__ != "2.1.3":
        raise RuntimeError("original shared Python/NumPy runtime differs")
    if not output.parent.is_dir():
        raise RuntimeError("formal data parent absent")
    output.mkdir()
    held, basis, center, mask, original, time_bounds = read_inputs(source, graph, args.view, args.fixed_k, np)
    report = score_inputs(held, basis, center, mask, args.fixed_k, scoring)
    report.update(state="FIXED_BASIS_HELD_OPERATIONAL_INPUT_DIAGNOSTIC_PUBLISHED_ONLY", view=args.view,
        original_fitting_graph_task=original["scheduler_task_id"], original_graph_complete=str(graph / "complete.json"),
        input_paths=dict(held_model_input_centered_log1p=str(source / HELD_INPUT),
            original_observation_mask=str(source / MASK_INPUT), basis=str(graph / "node_basis.npy"),
            fitted_analysis_center_model_input=str(graph / CENTER_INPUT)),
        sampling_minutes=15, held_first_timestamp_us=time_bounds[0], held_last_timestamp_us=time_bounds[1],
        scheduler_task_id=task, node=node, uid=1004, gid=1008,
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__),
        start_resources=dict(mem_available_kib=available, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES),
        old_graph_scientific_acceptance_repeated=False, validation_or_future_read=False,
        original_EPA_EEA_PeMS_SimBench_diagnostics_modified=False, scientific_acceptance=False)
    with (output / "complete.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True)


if __name__ == "__main__":
    run()
