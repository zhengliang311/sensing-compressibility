"""Seven fixed own-fit EPA graphs; one natural view per scheduled task."""
from __future__ import annotations

import argparse
import importlib
import json
import os
from pathlib import Path
import socket
import sys

NAME = "stage1b_epa_88101_seven_training_graphs_20261102_r1"
ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
GRAPH_CLOSURE = ROOT / "code_snapshots/stage1b_epa_air_graph_20261017_r1"
BOUNDARY_SCHEMA = "stage1b_epa_88101_boundaries_20261101_r2"
NODES = tuple("node%03d" % number for number in range(1, 7))
TRAIN_FILES = ("train_model_input_z.npy", "train_timestamps_us.npy", "coordinates_lat_lon.npy", "node_ids.npy", "train_observed.npy")
CASES = {
    "L1__train2018_hold2019": (102, 8760, "t26117", 864796),
    "L1__train2018_2019_hold2020": (95, 17520, "t26118", 1611093),
    "L1__train2018_2020_hold2021": (84, 26304, "t26119", 2145344),
    "L2__full_training": (312, 35064, "t26120", 10551193),
    "L2__train2018_hold2019": (412, 8760, "t26121", 3451275),
    "L2__train2018_2019_hold2020": (371, 17520, "t26122", 6249622),
    "L2__train2018_2020_hold2021": (335, 26304, "t26123", 8490535),
}
RECORDS = {
    "main": "logs/stage1b_epa_88101_boundaries_r2_remaining_main_acceptance_20261101_r1.json",
    "independent": "logs/stage1b_epa_88101_boundaries_r2_remaining_independent_acceptance_20261101_r1.json",
    "first_graph_main": "logs/stage1b_epa_88101_l1_graph_t26934_training_precursor_main_acceptance_20261102_r1.json",
    "first_graph_independent": "logs/stage1b_epa_88101_l1_graph_t26934_training_precursor_independent_acceptance_20261102_r1.json",
}


def specification(case):
    n, rows, task, observed = CASES[case]
    scale, view = case.split("__")
    return dict(case=case, scale=scale, view=view, N=n, train_rows=rows, boundary_task_id=task,
        training_observed_count=observed, train_first_timestamp_us=1514764800000000,
        train_last_timestamp_us=1514764800000000 + (rows - 1) * 3600000000,
        scale_id="epa_hourly_pm25_west_us_L1" if scale == "L1" else "epa_hourly_pm25_us_L2",
        boundary=(ROOT / "data" / (BOUNDARY_SCHEMA + "__" + case)).as_posix(),
        output=(OUTPUT / case).as_posix())


def resource_plan(case):
    """Conservative allocation from actual shapes and the unchanged estimator temporaries.

    Granger keeps standardized X and lag-3 X; each threaded target may hold
    advanced-indexed lag causes, projection and residual arrays. Four lag arrays
    per target bound this peak. MI also copies its sampled candidate matrix.
    The node-basis phase is separate, so take the maximum, not their sum.
    This is an allocation estimate, not an observed peak-RSS measurement.
    """
    n, rows, _, _ = CASES[case]
    jobs = 4 if case.startswith("L1__") else 8
    signal = rows * n * 8
    lag = (rows - 3) * 3 * n * 8
    monthly = (12 if rows == 8760 else 24 if rows == 17520 else 36 if rows == 26304 else 48) * n * n * 8
    granger = 5 * signal + jobs * (4 * lag + (rows - 3) * 16 * 8) + monthly
    mi = signal + min(rows, 20000) * n * 8 * (2 + 4 * jobs) + monthly
    node = 12 * signal + 32 * n * n * 8 + monthly
    estimate = 2 * 1024**3 + max(granger, mi, node)
    quantum = 4 * 1024**3
    # Preserve the accepted complete-graph runtime's 8GiB AS floor. The
    # shape model can increase it; smaller RSS does not justify shrinking AS.
    allocated = max(8 * 1024**3, ((5 * estimate + 4 * quantum - 1) // (4 * quantum)) * quantum)
    return dict(cpu_cores=jobs, jobs=jobs, ram_mib=allocated // 1024**2,
        virtual_limit_bytes=allocated, blas_threads=1, timeout_seconds=86400,
        max_auto_retry=0, result_sync=False, shape_model_bytes=estimate,
        memory_margin_numerator=5, memory_margin_denominator=4,
        allocation_quantum_bytes=quantum, peak_rss_observed=False)


def validate_binding(binding):
    expected = dict(schema=NAME, root=ROOT.as_posix(), graph_closure=GRAPH_CLOSURE.as_posix(),
        graph_adapter=(GRAPH_CLOSURE / "stage1b_epa_air_graph_adapter_20261017.py").as_posix(),
        acceptance_records=RECORDS, cases={case: specification(case) for case in CASES},
        resources={case: resource_plan(case) for case in CASES}, allowed_nodes=list(NODES))
    if binding != expected:
        raise RuntimeError("exact seven accepted own-fit view bindings and shape-derived resources required")


def array_specs(case):
    n, rows, _, _ = CASES[case]
    return {"train_model_input_z.npy": ([rows, n], "float64"),
        "train_timestamps_us.npy": ([rows], "int64"), "coordinates_lat_lon.npy": ([n, 2], "float64"),
        "node_ids.npy": ([n], "<U11"), "train_observed.npy": ([rows, n], "bool")}


def validate_manifest(case, manifest):
    wanted = specification(case)
    summary, cohort = manifest["summary"], manifest["training_cohort_definition"]
    if (manifest.get("schema") != BOUNDARY_SCHEMA or manifest.get("scale_id") != wanted["scale_id"]
            or manifest.get("source_unit") != "Micrograms/cubic meter (LC)"
            or manifest.get("source_task_id") != "t24652" or manifest.get("physical_axis") != "node_ids.npy"
            or manifest.get("timestamp_unit") != "microseconds"
            or any(summary.get(key) != wanted[key] for key in ("case", "scale", "view", "train_rows",
                "train_first_timestamp_us", "train_last_timestamp_us", "training_observed_count"))
            or summary.get("retained_stations") != wanted["N"] or summary.get("selected_geometry_unresolved") != 0
            or cohort.get("primary_parameter") != "88101" or cohort.get("fitting_view") != wanted["view"]
            or cohort.get("source_task_id") != "t24652" or cohort.get("original_static_cohort_replaced") is not False
            or any(manifest.get(key) is not False for key in ("POC_selection_or_eligibility_recomputed",
                "fitting_center_or_scale_recomputed", "source_arrays_modified", "validation_or_future_read"))):
        raise RuntimeError("accepted own-fit physical/time/observed-mask manifest differs")
    for name, (shape, dtype) in array_specs(case).items():
        if manifest["artifacts"].get(name) != dict(shape=shape, dtype=dtype):
            raise RuntimeError("accepted fitting file header metadata differs")


def load_adapter():
    sys.path.insert(0, str(GRAPH_CLOSURE))
    adapter = importlib.import_module("stage1b_epa_air_graph_adapter_20261017")
    if (Path(adapter.__file__).resolve() != (GRAPH_CLOSURE / "stage1b_epa_air_graph_adapter_20261017.py").resolve()
            or any(not Path(module.__file__).resolve().is_relative_to(GRAPH_CLOSURE.resolve())
                   for module in (adapter.air, adapter.estimators, adapter.node_math))):
        raise RuntimeError("original installed EPA mathematics closure origins differ")
    return adapter


def read_fitting_arrays(case, binding, np):
    validate_binding(binding)
    source = Path(specification(case)["boundary"])
    with (source / "manifest.json").open(encoding="utf-8") as stream:
        manifest = json.load(stream)
    validate_manifest(case, manifest)
    arrays = {name: np.load(Path(source / name), mmap_mode="r", allow_pickle=False) for name in TRAIN_FILES}
    for name, (shape, dtype) in array_specs(case).items():
        if list(arrays[name].shape) != shape or str(arrays[name].dtype) != dtype:
            raise RuntimeError("actual fitting arrays differ from their own fixed physical/time axis")
    ticks = arrays["train_timestamps_us.npy"]
    wanted = specification(case)
    if int(ticks[0]) != wanted["train_first_timestamp_us"] or int(ticks[-1]) != wanted["train_last_timestamp_us"]:
        raise RuntimeError("actual own-fit hourly endpoints differ")
    return arrays, manifest


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def fit_graph(case, arrays, workspace, adapter):
    return adapter.build_training_graph(arrays["train_model_input_z.npy"], arrays["train_timestamps_us.npy"],
        arrays["coordinates_lat_lon.npy"], arrays["node_ids.npy"], workspace=workspace,
        jobs=resource_plan(case)["jobs"])


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=tuple(CASES), required=True)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    wanted, resources = specification(args.case), resource_plan(args.case)
    output = Path(wanted["output"])
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", **wanted, execution=resources)))
        return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008)
            or not (task.startswith("t") and task[1:].isdigit()) or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path.cwd().resolve() != ROOT.resolve() or Path(sys.executable).resolve() != PYTHON.resolve()
            or Path(__file__).resolve() != (SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("actual scheduled CPU-node/original runtime context required")
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                     if line.startswith("MemAvailable:"))
    if available < resources["ram_mib"] * 1024 or len(os.sched_getaffinity(0)) < resources["jobs"]:
        raise RuntimeError("actual selected view lacks its shape-derived CPU/RAM allocation")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (resources["virtual_limit_bytes"], resources["virtual_limit_bytes"]))
    import numpy as np
    import scipy
    import scipy.sparse as sp
    import sklearn
    import pandas
    import joblib
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3"):
        raise RuntimeError("original shared Python/NumPy runtime differs")
    with (SNAPSHOT / (NAME + ".json")).open(encoding="utf-8") as stream:
        binding = json.load(stream)
    validate_binding(binding)
    adapter = load_adapter()
    output.mkdir()  # Exclusive per-view occupation; partial results cannot become a replay.
    workspace = output / "new_row_checkpoints"
    workspace.mkdir()
    arrays, manifest = read_fitting_arrays(args.case, binding, np)
    result = fit_graph(args.case, arrays, workspace, adapter)
    artifacts = {}
    for name, value in result.layers.items():
        matrices = zip(result.summary["monthly_slice_labels"], value) if name == "W_layer5" else ((None, value),)
        for label, matrix in matrices:
            filename = ("W_layer5__" + label if label is not None else name) + ".npz"
            with (output / filename).open("xb") as stream:
                sp.save_npz(stream, matrix)
            artifacts[filename] = dict(format="scipy_csr_npz", shape=list(matrix.shape), dtype=str(matrix.dtype), nnz=int(matrix.nnz))
    with (output / "normalized_node_operator.npz").open("xb") as stream:
        sp.save_npz(stream, result.operator)
    artifacts["normalized_node_operator.npz"] = dict(format="scipy_csr_npz", shape=list(result.operator.shape),
        dtype=str(result.operator.dtype), nnz=int(result.operator.nnz))
    values = dict(result.node_arrays, **{name: arrays[name] for name in ("node_ids.npy", "coordinates_lat_lon.npy")})
    for name, value in values.items():
        with (output / name).open("xb") as stream:
            np.save(stream, value, allow_pickle=False)
        artifacts[name] = dict(shape=list(value.shape), dtype=str(value.dtype))
    report = dict(schema=NAME, scientific_schema=adapter.SCHEMA,
        state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY", case=args.case, view=wanted["view"],
        scale_id=wanted["scale_id"], source_view=wanted["boundary"], source_manifest=wanted["boundary"] + "/manifest.json",
        source_unit=manifest["source_unit"], training_cohort_definition=manifest["training_cohort_definition"],
        boundary_task_id=wanted["boundary_task_id"], boundary_acceptance_records=RECORDS,
        raw_observation_mask=wanted["boundary"] + "/train_observed.npy", source_model_z=wanted["boundary"] + "/train_model_input_z.npy",
        scheduler_task_id=task, node=node, uid=1004, gid=1008, jobs=resources["jobs"], execution=resources,
        start_resources=dict(mem_available_kib=available, affinity_cpu_count=len(os.sched_getaffinity(0)),
                             virtual_limit_bytes=resources["virtual_limit_bytes"]),
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__,
            sklearn=sklearn.__version__, pandas=pandas.__version__, joblib=joblib.__version__),
        graph_policy=adapter.POLICY, summary=result.summary, artifacts=artifacts,
        held_block_read=False, validation_or_future_read=False, source_boundary_reaccepted_or_modified=False,
        complete_stage1b_mechanism=False, stage2_prediction_or_budget_selection=False, scientific_acceptance=False)
    write_json(output / "complete.json", report)
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
