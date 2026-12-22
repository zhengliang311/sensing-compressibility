"""One scheduled EEA fitting view; no held, validation, future or Stage2 work."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import sys


ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
BOUNDARY = ROOT / "data/stage1b_eea_germany_calendar_boundary_20261017_r1"
VIEWS = ("full_training", "train2018_hold2019", "train2018_2019_hold2020", "train2018_2020_hold2021")
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
MEMORY_BYTES = 8 * 1024**3


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def publish(output, source, view, arrays, original, result, adapter, np, sp, runtime, execution):
    artifacts = {}
    for name, value in result.layers.items():
        matrices = (zip(result.summary["monthly_slice_labels"], value) if name == "W_layer5"
                    else ((None, value),))
        for label, matrix in matrices:
            filename = ("W_layer5__" + label if label is not None else name) + ".npz"
            with (output / filename).open("xb") as stream:
                sp.save_npz(stream, matrix)
            artifacts[filename] = {"format": "scipy_csr_npz", "shape": list(matrix.shape),
                                   "dtype": str(matrix.dtype), "nnz": int(matrix.nnz)}
    with (output / "normalized_node_operator.npz").open("xb") as stream:
        sp.save_npz(stream, result.operator)
    artifacts["normalized_node_operator.npz"] = {"format": "scipy_csr_npz",
        "shape": list(result.operator.shape), "dtype": str(result.operator.dtype), "nnz": int(result.operator.nnz)}
    for name, value in dict(result.node_arrays, **{name: arrays[name] for name in
                                                 ("node_ids.npy", "coordinates_lat_lon.npy")}).items():
        with (output / name).open("xb") as stream:
            np.save(stream, value, allow_pickle=False)
        artifacts[name] = {"shape": list(value.shape), "dtype": str(value.dtype)}
    report = dict(schema=adapter.SCHEMA, state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY",
        view=view, scale_id=adapter.SCALE_ID, source_view=str(source),
        source_manifest=str(source / "manifest.json"), source_unit=original["source_unit"],
        raw_observation_mask=str(source / "train_observed.npy"),
        source_model_z=str(source / "train_model_input_z.npy"),
        graph_policy=adapter.POLICY, common_air_math_source=str(Path(adapter.air_math.__file__).resolve()),
        graph_policy_binding=adapter.POLICY_BINDING,
        policy_scope="new_common_air_training_policy_not_old_EEA_graph_reproduction",
        summary=result.summary, artifacts=artifacts, runtime=runtime, **execution,
        held_block_read=False, validation_or_future_read=False,
        source_boundary_reaccepted_or_modified=False, complete_stage1b_mechanism=False,
        stage2_prediction_or_budget_selection=False, scientific_acceptance=False)
    write_json(output / "complete.json", report)
    return report


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--view", choices=VIEWS, required=True)
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    output = ROOT / ("data/stage1b_eea_air_graph_20261017_r1__" + args.view)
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
    affinity = len(os.sched_getaffinity(0))
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                     if line.startswith("MemAvailable:"))
    if args.jobs < 1 or affinity < args.jobs or available < MEMORY_BYTES // 1024:
        raise RuntimeError("EEA graph requires its explicit affinity CPUs and at least 8GiB available memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import pandas
    import scipy
    import scipy.sparse as sp
    import sklearn
    import joblib
    import stage1b_eea_air_graph_inputs_20261017 as adapter
    if sys.version.split()[0] != "3.10.14" or np.__version__ != "2.1.3":
        raise RuntimeError("original shared Python/NumPy runtime differs")
    if not output.parent.is_dir():
        raise RuntimeError("formal data parent absent")
    output.mkdir()
    partial = output / "new_row_checkpoints"
    partial.mkdir()
    arrays, original = adapter.read_fitting_arrays(source, args.view, np)
    result = adapter.build_training_graph(arrays["train_model_input_z.npy"],
        arrays["train_timestamps_us.npy"], arrays["coordinates_lat_lon.npy"], arrays["node_ids.npy"],
        workspace=partial, jobs=args.jobs)
    runtime = dict(python=sys.version.split()[0], numpy=np.__version__, pandas=pandas.__version__,
                   scipy=scipy.__version__, sklearn=sklearn.__version__, joblib=joblib.__version__)
    execution = dict(scheduler_task_id=task, node=node, uid=1004, gid=1008, jobs=args.jobs,
        start_resources=dict(mem_available_kib=available, affinity_cpu_count=affinity,
                             virtual_limit_bytes=MEMORY_BYTES))
    report = publish(output, source, args.view, arrays, original, result, adapter, np, sp, runtime, execution)
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True)


if __name__ == "__main__":
    run()
