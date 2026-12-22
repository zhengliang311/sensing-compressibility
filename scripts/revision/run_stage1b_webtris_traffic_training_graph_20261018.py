"""One scheduled WebTRIS fitting-view graph; no held/validation/future read."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import sys

ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
BOUNDARY = ROOT / "data/stage1b_webtris_m25_training_boundary_20261017_r1"
VIEWS = {"full_training": (4032, 743), "train2w_hold2w": (1344, 749), "train4w_hold2w": (2688, 746)}
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
MEMORY_BYTES = 8 * 1024**3
INPUTS = ("train_model_input_centered_log1p.npy", "train_timestamps_us.npy", "node_ids.npy",
          "coordinates_lat_lon.npy", "route.npy", "direction.npy", "chain_pos.npy", "train_observed.npy")


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def read_fitting_arrays(source, view, np):
    manifest = json.loads((source / "manifest.json").read_text())
    rows, nodes = VIEWS[view]
    if (manifest.get("schema") != "stage1b_webtris_m25_training_boundary_20261017_r1"
            or manifest.get("scale_id") != "webtris_m25_L0"
            or manifest.get("source_unit") != "vehicles_per_15_minute_reporting_interval"
            or manifest["summary"]["name"] != view or manifest["summary"]["train_rows"] != rows
            or manifest["summary"]["retained_stations"] != nodes
            or manifest.get("validation_or_future_volume_cells_numerically_parsed") is not False):
        raise RuntimeError("accepted WebTRIS fitting-view/source/unit binding differs")
    arrays = {name: np.load(source / name, mmap_mode="r", allow_pickle=False) for name in INPUTS}
    for name, value in arrays.items():
        record = manifest["artifacts"][name]
        if list(value.shape) != record["shape"] or str(value.dtype) != record["dtype"]:
            raise RuntimeError("WebTRIS fitting input differs from its accepted view axes")
    if (arrays["train_model_input_centered_log1p.npy"].shape != (rows, nodes)
            or arrays["train_observed.npy"].shape != (rows, nodes)
            or arrays["train_observed.npy"].dtype != np.bool_
            or not np.all(arrays["route.npy"] == "M25")):
        raise RuntimeError("WebTRIS fitting physical cohort/raw mask axes differ")
    return arrays, manifest


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--view", choices=tuple(VIEWS), required=True)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    source = BOUNDARY / args.view
    output = ROOT / ("data/stage1b_webtris_traffic_graph_20261018_r1__" + args.view)
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", view=args.view, source=str(source), output=str(output))))
        return
    node = socket.gethostname().split(".", 1)[0]
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or not (task.startswith("t") and task[1:].isdigit()) or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path(sys.executable).resolve() != PYTHON.resolve() or args.jobs != 4):
        raise RuntimeError("actual Scheduleurm CPU-node/original-runtime/four-CPU context required")
    if not output.parent.is_dir():
        raise RuntimeError("formal output parent is absent")
    output.mkdir()
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import scipy as scipy
    import scipy.sparse as sp
    import stage1b_webtris_traffic_graph_adapter_20261018 as adapter
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3"):
        raise RuntimeError("observed original Python/NumPy runtime differs")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                     if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if available < MEMORY_BYTES // 1024 or affinity < args.jobs:
        raise RuntimeError("WebTRIS graph fit requires eight GiB available and four affinity CPUs")
    arrays, original = read_fitting_arrays(source, args.view, np)
    metadata = {name: arrays[name] for name in ("node_ids.npy", "coordinates_lat_lon.npy", "route.npy", "direction.npy", "chain_pos.npy")}
    result = adapter.build_training_graph(arrays["train_model_input_centered_log1p.npy"], arrays["train_timestamps_us.npy"],
                                         metadata, workspace=output, jobs=args.jobs)
    artifacts = {}
    for name, value in result.layers.items():
        matrices = enumerate(value) if name == "W_layer5" else ((None, value),)
        for week, matrix in matrices:
            filename = f"W_layer5__week{week:02d}.npz" if week is not None else name + ".npz"
            with (output / filename).open("xb") as stream:
                sp.save_npz(stream, matrix)
            artifacts[filename] = dict(format="scipy_csr_npz", shape=list(matrix.shape), dtype=str(matrix.dtype), nnz=int(matrix.nnz))
    with (output / "normalized_node_operator.npz").open("xb") as stream:
        sp.save_npz(stream, result.operator)
    artifacts["normalized_node_operator.npz"] = dict(format="scipy_csr_npz", shape=list(result.operator.shape), dtype=str(result.operator.dtype), nnz=int(result.operator.nnz))
    for name, value in dict(result.node_arrays, **metadata).items():
        with (output / name).open("xb") as stream:
            np.save(stream, value, allow_pickle=False)
        artifacts[name] = dict(shape=list(value.shape), dtype=str(value.dtype))
    report = dict(schema=adapter.SCHEMA, state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY",
        view=args.view, scale_id="webtris_m25_L0", source_view=str(source), source_manifest=str(source / "manifest.json"),
        source_unit=original["source_unit"], source_model_input=str(source / "train_model_input_centered_log1p.npy"),
        raw_observation_mask=str(source / "train_observed.npy"), source_boundary_reaccepted_or_modified=False,
        scheduler_task_id=task, node=node, uid=1004, gid=1008, jobs=args.jobs,
        graph_policy=adapter.POLICY, summary=result.summary, artifacts=artifacts,
        traffic_estimator_source=str(Path(adapter.estimators.__file__).resolve()),
        node_math_source=str(Path(adapter.node_math.__file__).resolve()),
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__),
        start_resources=dict(mem_available_kib=available, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES),
        held_block_read=False, validation_or_future_read=False, complete_stage1b_mechanism=False,
        stage2_prediction_or_budget_selection=False, scientific_acceptance=False)
    write_json(output / "complete.json", report)
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True)


if __name__ == "__main__":
    run()
