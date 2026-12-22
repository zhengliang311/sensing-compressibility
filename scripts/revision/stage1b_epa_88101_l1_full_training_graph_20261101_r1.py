"""One scheduled EPA fitting view; exclusive new graph/structure publication."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import sys


ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
NAME = "stage1b_epa_88101_l1_full_training_graph_20261101_r1"
CASE, VIEW, ROWS, N = "L1__full_training", "full_training", 35064, 76
SCALE_ID = "epa_hourly_pm25_west_us_L1"
BOUNDARY_SCHEMA = "stage1b_epa_88101_boundaries_20261101_r2"
BOUNDARY = ROOT / "data" / (BOUNDARY_SCHEMA + "__" + CASE)
SNAPSHOT = ROOT / "code_snapshots" / NAME
OUTPUT = ROOT / "data" / NAME
GRAPH_CLOSURE = ROOT / "code_snapshots/stage1b_epa_air_graph_20261017_r1"
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
NODES = ("node002", "node003", "node006")
TRAIN_FILES = ("train_model_input_z.npy", "train_timestamps_us.npy", "coordinates_lat_lon.npy", "node_ids.npy", "train_observed.npy")
MAIN_ACCEPTANCE = "logs/stage1b_epa_88101_boundaries_r2_first_main_acceptance_20261101_r1.json"
INDEPENDENT_ACCEPTANCE = "logs/stage1b_epa_88101_boundaries_r2_first_independent_acceptance_20261101_r1.json"
MEMORY_BYTES = 8 * 1024**3


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def validate_binding(binding):
    exact = dict(schema=NAME, case=CASE, boundary=BOUNDARY.as_posix(), output=OUTPUT.as_posix(),
        graph_closure=GRAPH_CLOSURE.as_posix(), graph_adapter=(GRAPH_CLOSURE / "stage1b_epa_air_graph_adapter_20261017.py").as_posix(),
        acceptance_records=dict(main=MAIN_ACCEPTANCE, independent=INDEPENDENT_ACCEPTANCE),
        execution=dict(cpu_cores=4, ram_mib=8192, jobs=4, blas_threads=1, timeout_seconds=86400,
            allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False))
    if any(binding.get(key) != value for key, value in exact.items()):
        raise RuntimeError("only the new accepted own-fit L1 full-training graph is released")
    proof = dict(state="ACCEPTED_R2_FIRST_OWN_FIT_BOUNDARY_ONLY", case=CASE, task_id="t26116", node="node006",
        schema=BOUNDARY_SCHEMA, source_task_id="t24652", output=BOUNDARY.as_posix(), manifest=(BOUNDARY / "manifest.json").as_posix(),
        original_exit_code=0, original_exit_token_matches=True, first_copy_bytes_compared=True,
        runtime=dict(python="3.10.14", numpy="2.1.3"), retained_stations=N, train_rows=ROWS,
        train_first_timestamp_us=1514764800000000, train_last_timestamp_us=1640991600000000,
        training_observed_count=2587278, selected_geometry_unresolved=0, graph_or_guidance_accepted=False)
    for role in ("main", "independent"):
        record = binding.get("boundary_acceptance", {}).get(role, {})
        if record.get(role) != "PASS" or any(record.get(key) != value for key, value in proof.items()):
            raise RuntimeError("actual first r2 boundary acceptance is required before graph input access")


def load_adapter():
    import importlib
    sys.path.insert(0, str(GRAPH_CLOSURE))
    adapter = importlib.import_module("stage1b_epa_air_graph_adapter_20261017")
    modules = (adapter, adapter.air, adapter.estimators, adapter.node_math)
    if (Path(adapter.__file__).resolve() != (GRAPH_CLOSURE / "stage1b_epa_air_graph_adapter_20261017.py").resolve()
            or any(not Path(module.__file__).resolve().is_relative_to(GRAPH_CLOSURE.resolve()) for module in modules)):
        raise RuntimeError("original installed EPA graph closure origins differ")
    return adapter


def read_fitting_arrays(source, binding, np):
    validate_binding(binding)
    with (source / "manifest.json").open("r", encoding="utf-8") as stream:
        manifest = json.load(stream)
    summary, cohort = manifest["summary"], manifest["training_cohort_definition"]
    if (manifest["schema"] != BOUNDARY_SCHEMA or manifest["scale_id"] != SCALE_ID
            or manifest["source_unit"] != "Micrograms/cubic meter (LC)" or manifest["source_task_id"] != "t24652"
            or summary["case"] != CASE or summary["view"] != VIEW or summary["scale"] != "L1"
            or summary["train_rows"] != ROWS or summary["retained_stations"] != N
            or cohort.get("primary_parameter") != "88101" or cohort.get("fitting_view") != VIEW
            or cohort.get("source_task_id") != "t24652" or cohort.get("original_static_cohort_replaced") is not False):
        raise RuntimeError("accepted own-fit r2 boundary/physical cohort differs")
    arrays = {name: np.load(Path(source / name), mmap_mode="r", allow_pickle=False) for name in TRAIN_FILES}
    expected = {"train_model_input_z.npy": ([ROWS,N],"float64"), "train_timestamps_us.npy": ([ROWS],"int64"),
        "coordinates_lat_lon.npy": ([N,2],"float64"), "node_ids.npy": ([N],"<U11"), "train_observed.npy": ([ROWS,N],"bool")}
    for name, value in arrays.items():
        shape, dtype = expected[name]; record = manifest["artifacts"][name]
        if list(value.shape) != shape or str(value.dtype) != dtype or record != dict(shape=shape,dtype=dtype):
            raise RuntimeError("graph input axes differ from the accepted own-fit boundary")
    return arrays, manifest


def prepare_workspace(output):
    output.mkdir()
    partial = output / "new_row_checkpoints"
    partial.mkdir()
    return partial


def fit_graph(arrays, workspace, adapter):
    return adapter.build_training_graph(arrays["train_model_input_z.npy"], arrays["train_timestamps_us.npy"],
        arrays["coordinates_lat_lon.npy"], arrays["node_ids.npy"], workspace=workspace, jobs=4)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, choices=(4,), default=4)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    output = ROOT / "data" / NAME
    source = BOUNDARY
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", view=VIEW, source=str(source),
                              output=str(output), held_or_future_read=False)))
        return
    node = socket.gethostname().split(".", 1)[0]
    task = os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES
            or (os.getuid(), os.getgid()) != (1004, 1008)
            or not (task.startswith("t") and task[1:].isdigit())
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path(sys.executable).resolve() != PYTHON.resolve()
            or Path.cwd().resolve() != ROOT.resolve() or Path(__file__).resolve() != (SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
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
    adapter = load_adapter()
    if sys.version.split()[0] != "3.10.14" or np.__version__ != "2.1.3":
        raise RuntimeError("original shared Python/NumPy runtime differs")
    with (SNAPSHOT / (NAME + ".json")).open(encoding="utf-8") as stream:
        binding = json.load(stream)
    validate_binding(binding)
    if not output.parent.is_dir():
        raise RuntimeError("formal data parent absent")
    partial = prepare_workspace(output)  # Consumed before inputs; incomplete output stays occupied.
    arrays, original = read_fitting_arrays(source, binding, np)
    result = fit_graph(arrays, partial, adapter)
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
    report = dict(schema=NAME, scientific_schema=adapter.SCHEMA, case=CASE, state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY",
        view=VIEW, scale_id=SCALE_ID, source_view=str(source),
        training_cohort_definition=original["training_cohort_definition"], boundary_task_id="t26116",
        boundary_acceptance_records=binding["acceptance_records"],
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
