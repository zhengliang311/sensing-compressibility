"""One Scheduleurm EPA held operational-input projection, using accepted assets."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import sys


ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
BOUNDARY = ROOT / "data/stage1b_epa_california_calendar_boundary_20261017_r1"
GRAPH_PREFIX = "data/stage1b_epa_air_graph_20261017_r1__"
OUTPUT_PREFIX = "data/stage1b_epa_fixed_basis_held_operational_20261017_r1__"
FOLDS = {"train2018_hold2019": (97, 81, 8760), "train2018_2019_hold2020": (94, 81, 8784),
         "train2018_2020_hold2021": (88, 74, 8760)}
HELD_STARTS = {"train2018_hold2019": "2019-01-01T00", "train2018_2019_hold2020": "2020-01-01T00",
               "train2018_2020_hold2021": "2021-01-01T00"}
GRAPH_TASKS = {"train2018_hold2019": "t7162", "train2018_2019_hold2020": "t7163", "train2018_2020_hold2021": "t7164"}
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
MEMORY_BYTES = 4 * 1024**3


def read_inputs(source, graph, view, np):
    """Necessary new projection inputs, not repeated acceptance of old science."""
    with (graph / "complete.json").open("r", encoding="utf-8") as stream:
        complete = json.load(stream)
    nodes, rank, rows = FOLDS[view]
    if (complete["schema"] != "stage1b_epa_air_training_graph_20261017_r1"
            or complete["state"] != "TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY"
            or complete["scale_id"] != "epa_hourly_pm25_california_L0" or complete["view"] != view
            or complete["scheduler_task_id"] != GRAPH_TASKS[view]
            or complete["source_view"] != str(source)
            or complete["source_unit"] != "Micrograms/cubic meter (LC)"
            or complete["summary"]["physical_node_count"] != nodes
            or complete["summary"]["K_op"] != rank or complete["summary"]["resolved"] is not True):
        raise RuntimeError("accepted original EPA fitting graph view/K/physical axis differs")
    held = np.load(source / "held_training_model_input_z.npy", mmap_mode="r", allow_pickle=False)
    mask = np.load(source / "held_training_observed.npy", mmap_mode="r", allow_pickle=False)
    ticks = np.load(source / "held_training_timestamps_us.npy", mmap_mode="r", allow_pickle=False)
    source_ids = np.load(source / "node_ids.npy", allow_pickle=False)
    graph_ids = np.load(graph / "node_ids.npy", allow_pickle=False)
    basis = np.load(graph / "node_basis.npy", mmap_mode="r", allow_pickle=False)
    center = np.load(graph / "analysis_center_z.npy", allow_pickle=False)
    if (held.shape != (rows, nodes) or mask.shape != held.shape or ticks.shape != (rows,)
            or ticks.dtype != np.int64 or not np.all(np.diff(ticks) == 3600000000)
            or ticks[0] != np.datetime64(HELD_STARTS[view], "us").astype(np.int64)
            or ticks[-1] >= np.datetime64("2022-01-01T00", "us").astype(np.int64)
            or basis.shape != (nodes, nodes) or source_ids.shape != (nodes,)
            or not np.array_equal(source_ids, graph_ids)):
        raise RuntimeError("new held projection's calendar or physical node axis differs")
    return held, basis, center, mask, complete, (int(ticks[0]), int(ticks[-1]))


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--view", choices=tuple(FOLDS), required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    source, graph, output = BOUNDARY / args.view, ROOT / (GRAPH_PREFIX + args.view), ROOT / (OUTPUT_PREFIX + args.view)
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", view=args.view,
            source=str(source), graph=str(graph), output=str(output))))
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
        raise RuntimeError("EPA held projection requires one affinity CPU and 4GiB available memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import stage1b_epa_fixed_basis_held_operational_20261017 as scoring
    if sys.version.split()[0] != "3.10.14" or np.__version__ != "2.1.3":
        raise RuntimeError("original shared Python/NumPy runtime differs")
    if not output.parent.is_dir():
        raise RuntimeError("formal data parent absent")
    output.mkdir()
    held, basis, center, mask, original, time_bounds = read_inputs(source, graph, args.view, np)
    report = scoring.score_fixed_subspace(held, basis, center, mask, rank=FOLDS[args.view][1])
    report.update(state="FIXED_BASIS_HELD_OPERATIONAL_INPUT_DIAGNOSTIC_PUBLISHED_ONLY", view=args.view,
        scale_id="epa_hourly_pm25_california_L0", source_unit=original["source_unit"],
        original_fitting_graph_task=original["scheduler_task_id"], original_graph_complete=str(graph / "complete.json"),
        input_paths=dict(held_model_z=str(source / "held_training_model_input_z.npy"),
            original_observation_mask=str(source / "held_training_observed.npy"),
            basis=str(graph / "node_basis.npy"), fitted_analysis_center_z=str(graph / "analysis_center_z.npy")),
        held_first_timestamp_us=time_bounds[0], held_last_timestamp_us=time_bounds[1],
        scheduler_task_id=task, node=node, uid=1004, gid=1008,
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__),
        start_resources=dict(mem_available_kib=available, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES),
        old_graph_scientific_acceptance_repeated=False, validation_or_future_read=False,
        old_PeMS_SimBench_each_block_centered_results_modified=False, scientific_acceptance=False)
    with (output / "complete.json").open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True)


if __name__ == "__main__":
    run()
