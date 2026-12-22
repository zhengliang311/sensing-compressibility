"""One scheduled PeMS L0 fitting graph; no held/validation/future values."""
import argparse
import json
import os
from pathlib import Path
import socket
import sys

ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SHARED = ROOT / "code_snapshots/stage1b_epa_air_graph_20261017_r1/scripts/revision"
BOUNDARY = ROOT / "data/stage1b_pems_d4_us101_training_boundary_20261018_r1"
SNAPSHOT = ROOT / "code_snapshots/stage1b_pems_l0_training_graph_20261018_r1"
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
VIEWS = {"full_training": (4032, 303), "train1w_hold1w": (2016, 320)}
MEMORY_BYTES = 8 * 1024**3
INPUTS = ("train_target_flow.npy", "train_observed.npy", "train_timestamps_us.npy",
    "detector_ids.npy", "detector_freeway.npy", "detector_direction.npy", "detector_absolute_postmile.npy",
    "detector_latitude.npy", "detector_longitude.npy", "detector_district.npy")


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def read_fitting_arrays(source, view, np):
    manifest = json.loads((source / "manifest.json").read_text())
    rows, nodes = VIEWS[view]
    if (manifest.get("schema") != "stage1b_pems_d4_us101_training_boundary_20261018_r1"
            or manifest.get("scale_id") != "pems_d4_us101_L0"
            or manifest.get("source_unit") != "vehicles_per_5_minute_reporting_interval"
            or manifest["summary"].get("name") != view
            or manifest["summary"]["fitting_rows"] != rows
            or manifest["summary"]["retained_stations"] != nodes
            or manifest["summary"].get("validation_or_future_values_read") is not False):
        raise RuntimeError("accepted PeMS L0 fitting view/calendar/unit binding differs")
    arrays = {name: np.load(source / name, mmap_mode="r", allow_pickle=False) for name in INPUTS}
    for name, value in arrays.items():
        record = manifest["artifacts"][name]
        if list(value.shape) != record["shape"] or str(value.dtype) != record["dtype"]:
            raise RuntimeError("PeMS L0 fitting input differs from accepted own-view axes")
    return arrays, manifest


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--view", choices=tuple(VIEWS), required=True)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    source = BOUNDARY / args.view
    output = ROOT / ("data/stage1b_pems_l0_training_graph_20261018_r1__" + args.view)
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", view=args.view, source=str(source), output=str(output))))
        return
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in tuple(f"node{i:03d}" for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or not (task.startswith("t") and task[1:].isdigit()) or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path(sys.executable).resolve() != PYTHON.resolve() or args.jobs != 4):
        raise RuntimeError("actual Scheduleurm CPU-node/original-runtime/four-CPU context required")
    output.mkdir()
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import scipy
    import scipy.sparse as sp
    import stage1b_pems_l0_training_graph_adapter_20261018 as adapter
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3"):
        raise RuntimeError("observed original PeMS Python/NumPy runtime differs")
    expected = ((adapter, SNAPSHOT / "stage1b_pems_l0_training_graph_adapter_20261018.py"),
        (adapter.pems, ROOT / "scripts/revision/stage2_train_only_multilayer_v2.py"),
        (adapter.parallel, ROOT / "scripts/revision/stage2_train_only_multilayer_cpu_parallel.py"),
        (adapter.node_math, SHARED / "stage2_actionable_node_bandwidth.py"))
    if any(Path(module.__file__).resolve() != path.resolve() for module, path in expected):
        raise RuntimeError("PeMS graph composition did not import its explicit existing source assets")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                     if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if available < MEMORY_BYTES // 1024 or affinity < args.jobs:
        raise RuntimeError("PeMS L0 graph requires eight GiB available and four affinity CPUs")
    arrays, original = read_fitting_arrays(source, args.view, np)
    metadata = {name: arrays[name] for name in adapter.METADATA}
    result = adapter.build_training_graph(arrays["train_target_flow.npy"], arrays["train_observed.npy"],
        arrays["train_timestamps_us.npy"], metadata, view=args.view, jobs=args.jobs)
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
    artifacts["normalized_node_operator.npz"] = dict(format="scipy_csr_npz", shape=list(result.operator.shape),
        dtype=str(result.operator.dtype), nnz=int(result.operator.nnz))
    for name, value in dict(result.node_arrays, **metadata).items():
        with (output / name).open("xb") as stream:
            np.save(stream, value, allow_pickle=False)
        artifacts[name] = dict(shape=list(value.shape), dtype=str(value.dtype))
    report = dict(schema=adapter.SCHEMA, state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY",
        view=args.view, scale_id="pems_d4_us101_L0", source_view=str(source), source_manifest=str(source / "manifest.json"),
        source_unit=original["source_unit"], source_target_flow=str(source / "train_target_flow.npy"),
        raw_observation_mask=str(source / "train_observed.npy"), source_timestamps=str(source / "train_timestamps_us.npy"),
        source_boundary_reaccepted_or_modified=False, scheduler_task_id=task, node=node, uid=1004, gid=1008, jobs=args.jobs,
        graph_policy=adapter.POLICY, summary=result.summary, artifacts=artifacts,
        actual_source_assets={module.__name__: str(path) for module, path in expected},
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__),
        start_resources=dict(mem_available_kib=available, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES),
        held_block_read=False, validation_or_future_read=False, complete_stage1b_mechanism=False,
        stage2_prediction_or_budget_selection=False, scientific_acceptance=False)
    write_json(output / "complete.json", report)
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True)


if __name__ == "__main__":
    run()
