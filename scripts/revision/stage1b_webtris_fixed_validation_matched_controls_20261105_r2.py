"""One new WebTRIS control continuation with the actual graph publication schema."""
from __future__ import annotations
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = "stage1b_webtris_fixed_validation_matched_controls_20261105_r2"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
NODES = tuple("node%03d" % i for i in range(1, 7))
CASE, MEMORY_BYTES = "webtris_l0", 4 * 1024**3
BASE_NAME = "stage1b_three_fixed_validation_matched_controls_20261105_r1"
TRANSFER_NAME = "stage1b_three_saved_cohort_fixed_validation_transfer_20261104_r1"
BASE_SOURCE = ROOT / "code_snapshots" / BASE_NAME / (BASE_NAME + ".py")
TRANSFER = ROOT / "code_snapshots" / TRANSFER_NAME / (TRANSFER_NAME + ".py")
CONTROL = ROOT / "code_snapshots/stage1b_fixed_basis_paired_controls_20261018_r1/stage1b_fixed_basis_paired_controls_20261018.py"
CASES = {CASE: dict(N=743, K=123, rows=2016, axis_dtype="<U5", graph_task="t8397", primary_task="t28710", input_task="t28705",
    graph_name="stage1b_webtris_traffic_graph_20261018_r1", graph_schema="stage1b_webtris_traffic_training_graph_20261018_r1",
    model="validation_model_input_centered_log1p.npy", center="analysis_center_model_input.npy",
    family_index=2, fold_index=3, root_seed=20261018, algorithm="direct_projected_gaussian_thin_qr",
    numerator=1846491.9009079323, denominator=1981943.4441374398, fraction=0.9316572106887453,
    source_unit="vehicles_per_15_minute_reporting_interval")}


def specification(case=CASE):
    if case != CASE: raise ValueError("only the uncomputed WebTRIS case is authorized")
    return dict(case=case, **CASES[case], view="full_training", physical="W_dist.npz", previous_failed_task="t28742",
        input=(ROOT / "data/stage1b_webtris_tamu_fixed_validation_inputs_20261104_r1/webtris_l0").as_posix(),
        graph=(ROOT / "data" / (CASES[case]["graph_name"] + "__full_training")).as_posix(),
        boundary_path=(ROOT / "data/stage1b_webtris_m25_training_boundary_20261017_r1/full_training").as_posix(),
        primary=(ROOT / "data" / TRANSFER_NAME / case / "complete.json").as_posix(), output=(OUTPUT / case).as_posix())


def binding_definition():
    return dict(schema=NAME, cases={CASE: specification()},
        scope="One new WebTRIS metadata-only continuation; original t28742 and source remain consumed and unchanged",
        delta="Graph publication schema is an explicit own field, not inferred from the storage-directory name",
        original_math=dict(validation_identity_and_calendar=TRANSFER.as_posix(), physical_zero_and_direct_random=CONTROL.as_posix(),
            unchanged_control_computation=BASE_SOURCE.as_posix() + "::compute_controls"),
        replicate_indices=list(range(99)),
        execution=dict(cpu_cores=1, ram_mib=4096, virtual_limit_bytes=MEMORY_BYTES, timeout_seconds=7200,
            blas_threads=1, allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        main_graph_basis_K_score_ranking_or_controls_math_changed=False, raw_archive_future_or_TAMU_read=False,
        EEA_or_TAMU_successful_controls_repeated=False, formal_p_value_or_service_performance=False)


def source_inputs(case=CASE):
    item = specification(case); own, graph = PurePosixPath(item["input"]), PurePosixPath(item["graph"])
    n, rows = item["N"], item["rows"]
    return dict(input_complete=dict(path=(own / "complete.json").as_posix(), max_bytes=32768),
        validation_model=dict(path=(own / item["model"]).as_posix(), max_bytes=rows * n * 8 + 512),
        timestamps=dict(path=(own / "validation_timestamps_us.npy").as_posix(), max_bytes=rows * 8 + 512),
        validation_ids=dict(path=(own / "node_ids.npy").as_posix(), max_bytes=n * 20 + 512),
        graph_complete=dict(path=(graph / "complete.json").as_posix(), max_bytes=65536),
        graph_ids=dict(path=(graph / "node_ids.npy").as_posix(), max_bytes=n * 20 + 512),
        full_basis=dict(path=(graph / "node_basis.npy").as_posix(), max_bytes=n * n * 8 + 512),
        eigenvalues=dict(path=(graph / "eigenvalues.npy").as_posix(), max_bytes=n * 8 + 512),
        analysis_center=dict(path=(graph / item["center"]).as_posix(), max_bytes=n * 8 + 512),
        physical=dict(path=(graph / "W_dist.npz").as_posix(), max_bytes=n * n * 20 + 65536),
        primary_complete=dict(path=item["primary"], max_bytes=32768),
        original_transfer_math=dict(path=TRANSFER.as_posix(), max_bytes=32768),
        original_control_math=dict(path=CONTROL.as_posix(), max_bytes=32768),
        unchanged_computation_source=dict(path=BASE_SOURCE.as_posix(), max_bytes=32768, existing_observed_size=18153))


def load_math(case=CASE):
    specification(case)
    modules = []
    for name, path in (("_web_validation_identity", TRANSFER), ("_web_validation_controls", CONTROL), ("_web_unchanged_computation", BASE_SOURCE)):
        spec = importlib.util.spec_from_file_location(name, Path(path)); module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module; spec.loader.exec_module(module); modules.append(module)
    return modules


def validate_graph(graph, case=CASE):
    item = specification(case); summary = graph.get("summary", {})
    if ((graph.get("schema"), graph.get("state"), graph.get("scheduler_task_id"), graph.get("view")) !=
            (item["graph_schema"], "TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY", item["graph_task"], "full_training")
            or graph.get("source_view") != item["boundary_path"] or graph.get("source_unit") != item["source_unit"]
            or (summary.get("physical_node_count"), summary.get("K_op"), summary.get("complete_spectrum"), summary.get("resolved"))
                != (item["N"], item["K"], True, True)
            or graph.get("held_block_read") is not False or graph.get("validation_or_future_read") is not False):
        raise RuntimeError("exact own WebTRIS graph publication schema or other source fields differ")


def read_inputs(case, transfer, base, *, np, sp):
    item, inputs = specification(case), source_inputs(case)
    read = lambda role: json.loads(Path(inputs[role]["path"]).read_text(encoding="utf-8"))
    record, graph, primary = read("input_complete"), read("graph_complete"), read("primary_complete")
    transfer.validate_input_record(case, record); energy = base.validate_primary(case, primary, transfer); validate_graph(graph, case)
    arrays = {role: np.load(inputs[role]["path"], mmap_mode="r", allow_pickle=False) for role in
        ("validation_model", "timestamps", "validation_ids", "graph_ids", "full_basis", "eigenvalues", "analysis_center")}
    transfer.validate_time_axis(case, arrays["timestamps"], np=np)
    n, rows = item["N"], item["rows"]
    declarations = {"graph_ids": ("node_ids.npy", [n], "<U5"), "full_basis": ("node_basis.npy", [n, n], "float64"),
        "eigenvalues": ("eigenvalues.npy", [n], "float64"), "analysis_center": (item["center"], [n], "float64")}
    for role, (filename, shape, dtype) in declarations.items():
        value = arrays[role]
        if (graph.get("artifacts", {}).get(filename) != dict(shape=shape, dtype=dtype)
                or list(value.shape) != shape or str(value.dtype) != dtype): raise RuntimeError("own saved WebTRIS array declaration differs: " + role)
    if (arrays["validation_model"].dtype != np.float64 or arrays["validation_model"].shape != (rows, n)
            or arrays["validation_ids"].dtype != arrays["graph_ids"].dtype
            or not np.array_equal(arrays["validation_ids"], arrays["graph_ids"])
            or not np.isfinite(arrays["analysis_center"]).all()): raise RuntimeError("own WebTRIS physical axis/center differs")
    physical = sp.load_npz(inputs["physical"]["path"]); declared = graph.get("artifacts", {}).get("W_dist.npz", {})
    if (declared.get("format") != "scipy_csr_npz" or declared.get("shape") != [n, n]
            or declared.get("dtype") != "float64" or not sp.isspmatrix_csr(physical)
            or physical.shape != (n, n) or physical.dtype != np.float64 or physical.nnz != declared.get("nnz")):
        raise RuntimeError("own saved WebTRIS geographic adjacency differs")
    arrays["physical"] = physical.toarray(); return arrays, graph, energy


def publish(case, *, modules, np, sp, task, node, resources):
    transfer, controls, base = modules; item = specification(case)
    arrays, graph, energy = read_inputs(case, transfer, base, np=np, sp=sp)
    result = base.compute_controls(arrays, graph, energy, rank=item["K"],
        coordinates={key: item[key] for key in ("family_index", "fold_index", "algorithm")}, controls=controls, tamu_random=None, np=np)
    result.update(schema=NAME, state="WEBTRIS_FIXED_VALIDATION_SAME_K_CONTROLS_PUBLISHED_ONLY", case=case, target=item,
        scheduler_task_id=task, node=node, uid=1004, gid=1008, previous_failed_task="t28742",
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__), start_resources=resources,
        graph_schema_only_correction=True, original_main_summary_referenced_not_modified=True,
        main_method_rescored=False, main_basis_refit=False, main_K_reselected=False, held_mean_reestimated=False,
        rolling_controls_replayed=False, mask_role="coverage_only_not_filled_values_as_truth", operational_filled_signal_is_raw_truth=False,
        raw_archives_future_or_new_observations_read=False, ranking_sampling_SVD_or_budget_repeated=False,
        independent_network_replicates_or_formal_p_values=False, decoder_service_or_sensor_count_result=False,
        successful_EEA_TAMU_controls_repeated=False, scientific_acceptance=False)
    body = json.dumps(result, sort_keys=True, allow_nan=False).encode("utf-8") + b"\n"
    if len(body) > 32768: raise RuntimeError("WebTRIS small control summary exceeds32KiB")
    output = Path(item["output"]); output.mkdir(parents=True)
    with (output / "complete.json").open("xb") as stream: stream.write(body)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--case", choices=tuple(CASES), required=True)
    parser.add_argument("--write", action="store_true"); args = parser.parse_args(argv)
    if not args.write: print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", target=specification(args.case)))); return 0
    if json.loads(Path(SNAPSHOT / (NAME + ".json")).read_text(encoding="utf-8")) != binding_definition(): raise RuntimeError("new WebTRIS binding differs")
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r"t\d+", task) is None
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + ".py")).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm compute/source/runtime/BLAS1 context required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:")); affinity = len(os.sched_getaffinity(0))
    if memory < MEMORY_BYTES // 1024 or affinity < 1: raise RuntimeError("WebTRIS controls need1CPU and4GiB actual memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import scipy
    import scipy.sparse as sp
    if (sys.version.split()[0], np.__version__, scipy.__version__) != ("3.10.14", "2.1.3", "1.13.1"): raise RuntimeError("original control runtime differs")
    result = publish(args.case, modules=load_math(args.case), np=np, sp=sp, task=task, node=node,
        resources=dict(mem_available_kib=memory, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES))
    print(json.dumps(result, sort_keys=True, allow_nan=False), flush=True); return 0


if __name__ == "__main__": raise SystemExit(main())
