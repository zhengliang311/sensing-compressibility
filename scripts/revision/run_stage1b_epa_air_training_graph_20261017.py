"""One scheduled EPA fitting view; exclusive new graph/structure publication."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import sys


ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
BOUNDARY = ROOT / "data/stage1b_epa_california_calendar_boundary_20261017_r1"
VIEWS = {"full_training": (35064, 81), "train2018_hold2019": (8760, 97),
         "train2018_2019_hold2020": (17520, 94), "train2018_2020_hold2021": (26304, 88)}
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
MEMORY_BYTES = 8 * 1024**3


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def read_fitting_arrays(source, view, np):
    # This is new computation's necessary input load, not renewed boundary acceptance.
    with (source / "manifest.json").open("r", encoding="utf-8") as stream:
        manifest = json.load(stream)
    rows, nodes = VIEWS[view]
    if (manifest["schema"] != "stage1b_epa_california_calendar_boundary_20261017_r1"
            or manifest["scale_id"] != "epa_hourly_pm25_california_L0"
            or manifest["source_unit"] != "Micrograms/cubic meter (LC)"
            or manifest["summary"]["name"] != view
            or manifest["summary"]["train_rows"] != rows
            or manifest["summary"]["retained_stations"] != nodes):
        raise RuntimeError("accepted EPA fitting view differs")
    names = ("train_model_input_z.npy", "train_timestamps_us.npy", "coordinates_lat_lon.npy",
             "node_ids.npy", "train_observed.npy")
    arrays = {name: np.load(source / name, mmap_mode="r", allow_pickle=False) for name in names}
    for name, value in arrays.items():
        record = manifest["artifacts"][name]
        if list(value.shape) != record["shape"] or str(value.dtype) != record["dtype"]:
            raise RuntimeError("EPA graph input axis differs from the accepted boundary")
    mask = arrays["train_observed.npy"]
    if mask.dtype != np.bool_ or mask.shape != (rows, nodes):
        raise RuntimeError("original raw observation mask axes differ")
    return arrays, manifest


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--view", choices=tuple(VIEWS), required=True)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    output = ROOT / ("data/stage1b_epa_air_graph_20261017_r1__" + args.view)
    source = BOUNDARY / args.view
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", view=args.view, source=str(source),
                              output=str(output), held_or_future_read=False)))
        return
    node = socket.gethostname().split(".", 1)[0]
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7))
            or (os.getuid(), os.getgid()) != (1004, 1008)
            or not (task.startswith("t") and task[1:].isdigit())
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path(sys.executable).resolve() != PYTHON.resolve()):
        raise RuntimeError("actual scheduled CPU-node/original runtime context required")
    if args.jobs < 1 or len(os.sched_getaffinity(0)) < args.jobs:
        raise RuntimeError("explicit graph parallelism exceeds current affinity")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                     if line.startswith("MemAvailable:"))
    if available < MEMORY_BYTES // 1024:
        raise RuntimeError("EPA graph requires at least 8GiB available memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import scipy
    import sklearn
    import joblib
    import pandas
    import scipy.sparse as sp
    import stage1b_epa_air_graph_adapter_20261017 as adapter
    if sys.version.split()[0] != "3.10.14" or np.__version__ != "2.1.3":
        raise RuntimeError("original shared Python/NumPy runtime differs")
    if not output.parent.is_dir():
        raise RuntimeError("formal data parent absent")
    output.mkdir()  # Consumed before fitting inputs; incomplete output stays occupied.
    partial = output / "new_row_checkpoints"
    partial.mkdir()
    arrays, original = read_fitting_arrays(source, args.view, np)
    result = adapter.build_training_graph(arrays["train_model_input_z.npy"],
        arrays["train_timestamps_us.npy"], arrays["coordinates_lat_lon.npy"], arrays["node_ids.npy"],
        workspace=partial, jobs=args.jobs)
    for name, value in result.layers.items():
        if name == "W_layer5":
            for label, matrix in zip(result.summary["monthly_slice_labels"], value):
                with (output / ("W_layer5__" + label + ".npz")).open("xb") as stream:
                    sp.save_npz(stream, matrix)
        else:
            with (output / (name + ".npz")).open("xb") as stream:
                sp.save_npz(stream, value)
    with (output / "normalized_node_operator.npz").open("xb") as stream:
        sp.save_npz(stream, result.operator)
    for name, value in result.node_arrays.items():
        with (output / name).open("xb") as stream:
            np.save(stream, value, allow_pickle=False)
    for name in ("node_ids.npy", "coordinates_lat_lon.npy"):
        with (output / name).open("xb") as stream:
            np.save(stream, arrays[name], allow_pickle=False)
    artifacts = {name: {"shape": list(value.shape), "dtype": str(value.dtype)}
                 for name, value in result.node_arrays.items()}
    for name in ("node_ids.npy", "coordinates_lat_lon.npy"):
        artifacts[name] = {"shape": list(arrays[name].shape), "dtype": str(arrays[name].dtype)}
    for name, value in result.layers.items():
        matrices = (zip(result.summary["monthly_slice_labels"], value) if name == "W_layer5"
                    else ((None, value),))
        for label, matrix in matrices:
            filename = ("W_layer5__" + label if label is not None else name) + ".npz"
            artifacts[filename] = {"format": "scipy_csr_npz", "shape": list(matrix.shape),
                                   "dtype": str(matrix.dtype), "nnz": int(matrix.nnz)}
    artifacts["normalized_node_operator.npz"] = {"format": "scipy_csr_npz",
        "shape": list(result.operator.shape), "dtype": str(result.operator.dtype), "nnz": int(result.operator.nnz)}
    report = dict(schema=adapter.SCHEMA, state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY",
        view=args.view, scale_id="epa_hourly_pm25_california_L0", source_view=str(source),
        source_manifest=str(source / "manifest.json"), source_unit=original["source_unit"],
        raw_observation_mask=str(source / "train_observed.npy"),
        source_model_z=str(source / "train_model_input_z.npy"),
        scheduler_task_id=task, node=node, uid=1004, gid=1008, jobs=args.jobs,
        start_resources=dict(mem_available_kib=available, affinity_cpu_count=len(os.sched_getaffinity(0)),
                             virtual_limit_bytes=MEMORY_BYTES),
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__,
                     sklearn=sklearn.__version__, joblib=joblib.__version__, pandas=pandas.__version__),
        graph_policy=adapter.POLICY, summary=result.summary,
        artifacts=artifacts,
        held_block_read=False, validation_or_future_read=False,
        source_boundary_reaccepted_or_modified=False, complete_stage1b_mechanism=False,
        stage2_prediction_or_budget_selection=False, scientific_acceptance=False)
    write_json(output / "complete.json", report)
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True)


if __name__ == "__main__":
    run()
