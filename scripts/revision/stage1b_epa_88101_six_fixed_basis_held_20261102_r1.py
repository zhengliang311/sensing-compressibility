"""Six new own-fit EPA held operational-input projections, original score only."""
from __future__ import annotations
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import sys

NAME = "stage1b_epa_88101_six_fixed_basis_held_20261102_r1"
ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
SCORING = ROOT / "code_snapshots/stage1b_epa_fixed_basis_held_operational_20261017_r1/stage1b_epa_fixed_basis_held_operational_20261017.py"
BOUNDARY_NAME = "stage1b_epa_88101_boundaries_20261101_r2"
GRAPH_NAME = "stage1b_epa_88101_seven_training_graphs_20261102_r1"
NODES = tuple("node%03d" % i for i in range(1, 7))
MEMORY_BYTES = 4 * 1024**3
CASES = {
    "L1__train2018_hold2019": (102, 85, 8760, 8760, "t26957", "t26117", 823806),
    "L1__train2018_2019_hold2020": (95, 80, 17520, 8784, "t26958", "t26118", 761757),
    "L1__train2018_2020_hold2021": (84, 69, 26304, 8760, "t26959", "t26119", 679775),
    "L2__train2018_hold2019": (412, 362, 8760, 8760, "t26961", "t26121", 3309599),
    "L2__train2018_2019_hold2020": (371, 327, 17520, 8784, "t26962", "t26122", 2997404),
    "L2__train2018_2020_hold2021": (335, 295, 26304, 8760, "t26963", "t26123", 2756659),
}
ACCEPTANCE = {
    "first_main": "logs/stage1b_epa_88101_first_four_graphs_main_acceptance_20261102_r1.json",
    "first_independent": "logs/stage1b_epa_88101_first_four_graphs_independent_acceptance_20261102_r1.json",
    "remaining_main": "logs/stage1b_epa_88101_remaining_three_graphs_main_acceptance_20261102_r1.json",
    "remaining_independent": "logs/stage1b_epa_88101_remaining_three_graphs_independent_acceptance_20261102_r1.json",
}


def specification(case):
    n, k, fit, held, graph_task, boundary_task, observed = CASES[case]
    scale, view = case.split("__")
    first = 1514764800000000 + fit * 3600000000
    return dict(case=case, scale_id="epa_hourly_pm25_west_us_L1" if scale == "L1" else "epa_hourly_pm25_us_L2",
        view=view, N=n, K_op=k, fitting_rows=fit, held_rows=held, graph_task=graph_task, boundary_task=boundary_task,
        held_first_timestamp_us=first, held_last_timestamp_us=first + (held - 1) * 3600000000,
        held_observed_count=observed, boundary=(ROOT / "data" / (BOUNDARY_NAME + "__" + case)).as_posix(),
        graph=(ROOT / "data" / GRAPH_NAME / case).as_posix(), output=(OUTPUT / case).as_posix())


def binding_definition():
    return dict(schema=NAME, root=ROOT.as_posix(), original_scoring=SCORING.as_posix(), acceptance_records=ACCEPTANCE,
        cases={case: specification(case) for case in CASES}, execution=dict(cpu_cores=1, ram_mib=4096,
            virtual_limit_bytes=MEMORY_BYTES, timeout_seconds=600, blas_threads=1, max_auto_retry=0, result_sync=False),
        numerical_object="full_filled_held_operational_z_energy_after_saved_fitting_analysis_center",
        mask_role="coverage_only_not_filled_values_as_truth", scoring_truth_or_reconstruction_error_claimed=False)


def load_scoring():
    spec = importlib.util.spec_from_file_location("original_epa_operational_score", SCORING)
    module = importlib.util.module_from_spec(spec); sys.modules[spec.name] = module; spec.loader.exec_module(module)
    if Path(module.__file__).resolve() != SCORING.resolve():
        raise RuntimeError("original fixed held-score source origin differs")
    return module


def metadata(case):
    target = specification(case); source, graph = Path(target["boundary"]), Path(target["graph"])
    original = json.loads((graph / "complete.json").read_text(encoding="utf-8"))
    boundary = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    summary = boundary.get("summary", {})
    if ((original.get("schema"), original.get("scheduler_task_id"), original.get("case"), original.get("view"), original.get("scale_id"))
            != (GRAPH_NAME, target["graph_task"], case, target["view"], target["scale_id"])
            or original.get("source_view") != target["boundary"] or original.get("boundary_task_id") != target["boundary_task"]
            or original.get("state") != "TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY"
            or (original.get("summary", {}).get("physical_node_count"), original.get("summary", {}).get("K_op")) != (target["N"], target["K_op"])
            or original.get("summary", {}).get("complete_spectrum") is not True or original.get("summary", {}).get("resolved") is not True
            or boundary.get("schema") != BOUNDARY_NAME or boundary.get("scale_id") != target["scale_id"]
            or (summary.get("case"), summary.get("train_rows"), summary.get("held_rows"), summary.get("retained_stations"),
                summary.get("held_first_timestamp_us"), summary.get("held_last_timestamp_us"), summary.get("held_observed_count"))
                != (case, target["fitting_rows"], target["held_rows"], target["N"], target["held_first_timestamp_us"], target["held_last_timestamp_us"], target["held_observed_count"])
            or boundary.get("source_unit") != "Micrograms/cubic meter (LC)" or boundary.get("source_task_id") != "t24652"
            or boundary.get("training_cohort_definition", {}).get("primary_parameter") != "88101"
            or boundary.get("training_cohort_definition", {}).get("fitting_view") != target["view"]
            or boundary.get("validation_or_future_read") is not False or original.get("held_block_read") is not False):
        raise RuntimeError("accepted own-fit graph/K/center and its own held boundary differ")
    return original, boundary


def input_specs(case):
    target = specification(case); n, rows = target["N"], target["held_rows"]
    return dict(held_training_model_input_z=("held_training_model_input_z.npy", target["boundary"], [rows, n], "float64"),
        held_training_observed=("held_training_observed.npy", target["boundary"], [rows, n], "bool"),
        held_training_timestamps_us=("held_training_timestamps_us.npy", target["boundary"], [rows], "int64"),
        boundary_ids=("node_ids.npy", target["boundary"], [n], "<U11"),
        graph_ids=("node_ids.npy", target["graph"], [n], "<U11"),
        basis=("node_basis.npy", target["graph"], [n, n], "float64"),
        center=("analysis_center_z.npy", target["graph"], [n], "float64"))


def read_inputs(case, np):
    original, boundary = metadata(case)
    arrays = {}
    for role, (filename, directory, shape, dtype) in input_specs(case).items():
        record = (original if role in ("graph_ids", "basis", "center") else boundary)["artifacts"].get(filename)
        value = np.load(Path(directory) / filename, mmap_mode="r", allow_pickle=False)
        if record != dict(shape=shape, dtype=dtype) or list(value.shape) != shape or str(value.dtype) != dtype:
            raise RuntimeError("new held score input header differs from its own saved axis")
        arrays[role] = value
    target = specification(case); ticks = arrays["held_training_timestamps_us"]
    if (not np.array_equal(arrays["boundary_ids"], arrays["graph_ids"])
            or not np.all(np.diff(ticks) == 3600000000) or ticks[0] != target["held_first_timestamp_us"]
            or ticks[-1] != target["held_last_timestamp_us"] or ticks[-1] >= 1640995200000000):
        raise RuntimeError("new held score physical axis or fixed pre2022 hourly window differs")
    return arrays


def score(case, arrays, scoring):
    return scoring.score_fixed_subspace(arrays["held_training_model_input_z"], arrays["basis"], arrays["center"],
        arrays["held_training_observed"], rank=specification(case)["K_op"])


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--case", choices=tuple(CASES), required=True)
    parser.add_argument("--write", action="store_true"); args = parser.parse_args(argv); target = specification(args.case)
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", target=target))); return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r"t\d+", task) is None
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve() != ROOT.resolve()
            or Path(sys.executable).resolve() != PYTHON.resolve() or Path(__file__).resolve() != (SNAPSHOT / (NAME + ".py")).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("actual original Scheduleurm CPU-node/runtime/source context required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if memory < MEMORY_BYTES // 1024 or affinity < 1:
        raise RuntimeError("held primary score needs one CPU and4GiB actual memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3"):
        raise RuntimeError("original held-score Python/NumPy differs")
    binding = json.loads((SNAPSHOT / (NAME + ".json")).read_text(encoding="utf-8"))
    if binding != binding_definition():
        raise RuntimeError("fixed six own-fit held work order differs")
    output = Path(target["output"]); output.mkdir()
    scoring = load_scoring(); result = score(args.case, read_inputs(args.case, np), scoring)
    if result["observed_coverage"]["count"] != target["held_observed_count"]:
        raise RuntimeError("held raw observation coverage differs from original accepted boundary")
    result.update(schema=NAME, scientific_schema=scoring.SCHEMA, state="FIXED_BASIS_HELD_OPERATIONAL_INPUT_DIAGNOSTIC_PUBLISHED_ONLY",
        target=target, scheduler_task_id=task, node=node, uid=1004, gid=1008,
        original_scoring=SCORING.as_posix(), original_fitting_graph_task=target["graph_task"], original_boundary_task=target["boundary_task"],
        input_paths={role: (Path(directory) / filename).as_posix() for role, (filename, directory, _, _) in input_specs(args.case).items()},
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__),
        start_resources=dict(mem_available_kib=memory, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES),
        numerical_object=binding["numerical_object"], scoring_truth_or_reconstruction_error_claimed=False,
        graph_basis_or_ranking_recomputed=False, accepted_graph_revalidated=False, validation_or_future_read=False,
        original_cohorts_or_old_results_replaced=False, matched_controls_run=False, scientific_acceptance=False)
    with (output / "complete.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, sort_keys=True, allow_nan=False); stream.write("\n")
    print(json.dumps(result, sort_keys=True, allow_nan=False), flush=True); return 0


if __name__ == "__main__":
    raise SystemExit(run())
