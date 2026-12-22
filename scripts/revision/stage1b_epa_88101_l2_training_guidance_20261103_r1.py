"""One complete ordering and joined guidance for the accepted EPA L2 fit."""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import sys

NAME = "stage1b_epa_88101_l2_training_guidance_20261103_r1"
ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
PYTHON = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
GRAPH_NAME = "stage1b_epa_88101_seven_training_graphs_20261102_r1"
CASE, SCALE = "L2__full_training", "epa_hourly_pm25_us_L2"
GRAPH = ROOT / "data" / GRAPH_NAME / CASE
BOUNDARY = ROOT / "data/stage1b_epa_88101_boundaries_20261101_r2__L2__full_training"
RANKING_SNAPSHOT = ROOT / "code_snapshots/stage1b_full_training_complete_ranking_20261020_r1"
GUIDANCE_SOURCE = ROOT / "code_snapshots/stage1b_source_bound_train_only_guidance_20261020_r2/stage1b_source_bound_train_only_guidance_20261020_r2.py"
N, K, ROWS = 312, 272, 35064
NODES = tuple("node%03d" % number for number in range(1, 7))
MEMORY_BYTES = 4 * 1024**3
ACCEPTANCE = dict(main="logs/stage1b_epa_88101_remaining_three_graphs_main_acceptance_20261102_r1.json",
    independent="logs/stage1b_epa_88101_remaining_three_graphs_independent_acceptance_20261102_r1.json")


def source_definition():
    return dict(schema=NAME, case=CASE, scale_id=SCALE, view="full_training", N=N, K_op=K,
        deployable_capacity=N, graph_task="t26960", boundary_task="t26120", shared_source_task="t24652",
        source_unit="Micrograms/cubic meter (LC)", physical_id_dtype="<U11",
        row_coordinate="zero_based_row_index_into_original_physical_node_axis",
        source_records=dict(graph=(GRAPH / "complete.json").as_posix(), boundary=(BOUNDARY / "manifest.json").as_posix()),
        arrays=dict(physical_node_ids=(GRAPH / "node_ids.npy").as_posix(), boundary_node_ids=(BOUNDARY / "node_ids.npy").as_posix(),
            full_node_basis=(GRAPH / "node_basis.npy").as_posix(), basis_columns=[0, K],
            normalized_node_operator=(GRAPH / "normalized_node_operator.npz").as_posix(),
            analysis_center=(GRAPH / "analysis_center_z.npy").as_posix(), complete_ranking=(OUTPUT / "ranking.npy").as_posix(),
            ranked_physical_node_ids=(OUTPUT / "ranked_node_ids.npy").as_posix()),
        preprocessing=dict(graph_coordinate="filled_pm25_z", boundary_coordinate="filled_pm25_z",
            boundary_to_graph="identity", filling="causal_forward_fill_initialized_by_this_fitting_view_observed_mean",
            fitted_parameter_files=dict(center=(BOUNDARY / "train_center_pm25.npy").as_posix(), scale=(BOUNDARY / "train_scale_pm25.npy").as_posix()),
            analysis_center_operation="subtract_original_fitting_analysis_center_only_never_held_recenter"),
        mandatory_nodes=[], reserved_nodes=[], all_budgets_use_one_saved_ranking_prefix=True,
        observation_or_held_or_future_arrays_required=False, legacy_digest_schema_claimed=False)


def binding_definition():
    return dict(schema=NAME, source_definition=source_definition(), acceptance_records=ACCEPTANCE,
        original_math=dict(ranking_publisher=(RANKING_SNAPSHOT / "stage1b_full_training_complete_ranking_20261020_r1.py").as_posix(),
            ranking_core=(RANKING_SNAPSHOT / "stage2_stage1_guided_complete_ranking.py").as_posix(), guidance_source=GUIDANCE_SOURCE.as_posix()),
        execution=dict(cpu_cores=1, ram_mib=4096, timeout_seconds=600, blas_threads=1,
            allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False))


def source_inputs():
    """Only the twelve necessary existing files; no observation arrays are inputs."""
    binding = binding_definition()
    spec = binding["source_definition"]
    inputs = {"graph_complete": dict(path=spec["source_records"]["graph"], max_bytes=65536),
        "boundary_manifest": dict(path=spec["source_records"]["boundary"], max_bytes=65536)}
    inputs.update({key: dict(path=path, max_bytes=65536) for key, path in binding["original_math"].items()})
    for key in ("physical_node_ids", "boundary_node_ids", "full_node_basis", "normalized_node_operator", "analysis_center"):
        inputs[key] = dict(path=spec["arrays"][key], max_bytes=1048576)
    for key, path in spec["preprocessing"]["fitted_parameter_files"].items():
        inputs["fitted_" + key] = dict(path=path, max_bytes=65536)
    return inputs


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    if Path(module.__file__).resolve() != Path(path).resolve():
        raise RuntimeError("installed pure-math source origin differs")
    return module


def load_math():
    # Definitions only: neither the old publisher nor any retired case entry runs.
    return (load_module("epa_l2_original_order_math", RANKING_SNAPSHOT / "stage1b_full_training_complete_ranking_20261020_r1.py"),
        load_module("epa_l2_original_ranking_core", RANKING_SNAPSHOT / "stage2_stage1_guided_complete_ranking.py"),
        load_module("epa_l2_original_guidance_math", GUIDANCE_SOURCE))


def read_metadata():
    graph = json.loads((GRAPH / "complete.json").read_text(encoding="utf-8"))
    boundary = json.loads((BOUNDARY / "manifest.json").read_text(encoding="utf-8"))
    summary, cohort = graph.get("summary", {}), boundary.get("training_cohort_definition", {})
    if ((graph.get("schema"), graph.get("scheduler_task_id"), graph.get("case"), graph.get("scale_id"), graph.get("view"))
            != (GRAPH_NAME, "t26960", CASE, SCALE, "full_training")
            or graph.get("state") != "TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY"
            or graph.get("source_view") != BOUNDARY.as_posix() or graph.get("boundary_task_id") != "t26120"
            or (summary.get("physical_node_count"), summary.get("K_op"), summary.get("fitting_rows")) != (N, K, ROWS)
            or summary.get("complete_spectrum") is not True or summary.get("resolved") is not True
            or graph.get("held_block_read") is not False or graph.get("validation_or_future_read") is not False
            or boundary.get("schema") != "stage1b_epa_88101_boundaries_20261101_r2"
            or boundary.get("scale_id") != SCALE or boundary.get("source_unit") != "Micrograms/cubic meter (LC)"
            or boundary.get("source_task_id") != "t24652"
            or (boundary.get("summary", {}).get("case"), boundary.get("summary", {}).get("retained_stations"),
                boundary.get("summary", {}).get("train_rows")) != (CASE, N, ROWS)
            or (cohort.get("primary_parameter"), cohort.get("fitting_view"), cohort.get("source_task_id")) != ("88101", "full_training", "t24652")
            or boundary.get("validation_or_future_read") is not False):
        raise RuntimeError("accepted EPA L2 full-training own-cohort source differs")
    for name, record in {"node_ids.npy": dict(shape=[N], dtype="<U11"),
            "node_basis.npy": dict(shape=[N, N], dtype="float64"), "analysis_center_z.npy": dict(shape=[N], dtype="float64")}.items():
        if graph.get("artifacts", {}).get(name) != record:
            raise RuntimeError("accepted L2 physical-axis/basis/center declaration differs")
    if boundary.get("artifacts", {}).get("node_ids.npy") != dict(shape=[N], dtype="<U11"):
        raise RuntimeError("accepted L2 boundary physical-axis declaration differs")
    return graph, boundary


def read_guidance_assets(np, sp):
    arrays = source_definition()["arrays"]
    ids = np.load(arrays["physical_node_ids"], allow_pickle=False)
    source_ids = np.load(arrays["boundary_node_ids"], allow_pickle=False)
    basis = np.load(arrays["full_node_basis"], mmap_mode="r", allow_pickle=False)
    center = np.load(arrays["analysis_center"], allow_pickle=False)
    parameters = {key: np.load(path, allow_pickle=False) for key, path in source_definition()["preprocessing"]["fitted_parameter_files"].items()}
    operator = sp.load_npz(arrays["normalized_node_operator"])
    if (ids.shape != (N,) or str(ids.dtype) != "<U11" or len(np.unique(ids)) != N
            or source_ids.dtype != ids.dtype or not np.array_equal(source_ids, ids)
            or basis.shape != (N, N) or basis.dtype != np.float64
            or center.shape != (N,) or center.dtype != np.float64 or not np.isfinite(center).all()
            or operator.shape != (N, N) or operator.dtype != np.float64 or not sp.isspmatrix_csr(operator)
            or not np.isfinite(operator.data).all()
            or any(value.shape != (N,) or value.dtype != np.float64 or not np.isfinite(value).all() for value in parameters.values())
            or np.any(parameters["scale"] <= 0)):
        raise RuntimeError("actual L2 physical-axis/preprocessing join differs")
    return ids, basis, center, parameters, operator


def write_json(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def publish(*, np, sp, math, task, node, resources):
    graph, _ = read_metadata()
    ids, basis, center, parameters, operator = read_guidance_assets(np, sp)
    OUTPUT.mkdir()
    order_math, core, guidance_math = math
    ranking, ranked_ids, ranking_summary = order_math.complete_order(basis[:, :K], ids, np=np, core=core)
    definition = source_definition()
    guidance = guidance_math.Guidance(ids, np.arange(N, dtype=np.int64), basis[:, :K], ranking,
        ranked_ids, operator, center, parameters, definition)
    for supplied in (guidance.graph_signal_guidance(), guidance.sample_lmmse_guidance()):
        if (supplied["low_frequency_basis"].shape != (N, K) or supplied["complete_ranking"] is not ranking
                or not np.array_equal(supplied["node_ids"], np.arange(N, dtype=np.int64))):
            raise RuntimeError("L2 numerical consumers did not receive the original joined assets")
    for name, value in (("ranking.npy", ranking), ("ranked_node_ids.npy", ranked_ids)):
        with (OUTPUT / name).open("xb") as stream:
            np.save(stream, value, allow_pickle=False)
    write_json(OUTPUT / "guidance.json", definition)
    report = dict(schema=NAME, state="EPA_L2_COMPLETE_RANKING_AND_TRAIN_ONLY_GUIDANCE_PUBLISHED_ONLY",
        case=CASE, scale_id=SCALE, view="full_training", graph_task="t26960", boundary_task="t26120", N=N, K_op=K,
        scheduler_task_id=task, node=node, uid=1004, gid=1008, source_definition=definition,
        ranking_summary=ranking_summary, guidance_summary=dict(original_axis_join=True, original_analysis_center_loaded=True,
            fitted_parameter_names=sorted(parameters), graph_signal_guidance_loaded=True, sample_lmmse_guidance_loaded=True,
            low_frequency_basis_shape=[N, K], operator_shape=list(operator.shape), operator_nnz=int(operator.nnz),
            physical_id_dtype=str(ids.dtype), row_index_dtype="int64", ranked_id_join=bool(np.array_equal(ranked_ids, ids[ranking]))),
        artifacts={"ranking.npy": dict(shape=[N], dtype="int64"), "ranked_node_ids.npy": dict(shape=[N], dtype=str(ids.dtype))},
        original_operator_identity=graph["summary"]["operator_construction"]["operator_sha256"],
        full_ranking_computations=1, ranking_rebuilt_for_verification=False, existing_math_source=binding_definition()["original_math"],
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__), start_resources=resources,
        new_hashes_computed=False, old_public_core_modified=False, graph_refit=False, eigensolve_run=False,
        K_reselected=False, analysis_center_recomputed=False, original_numerical_acceptance_repeated=False,
        observations_or_held_or_future_arrays_read=False, matched_controls_or_stage2_run=False,
        sensor_quantity_or_service_requirement_selected=False, complete_stage1b_mechanism=False, scientific_acceptance=False)
    write_json(OUTPUT / "complete.json", report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    config = json.loads((SNAPSHOT / (NAME + ".json")).read_text(encoding="utf-8")) if args.write else binding_definition()
    if config != binding_definition():
        raise RuntimeError("only the accepted N312/K272 primary88101 L2 cohort is released")
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED", binding=config))); return 0
    node, task = socket.gethostname().split(".", 1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r"t\d+", task) is None
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve() != ROOT.resolve()
            or Path(__file__).resolve() != (SNAPSHOT / (NAME + ".py")).resolve()
            or Path(sys.executable).resolve() != PYTHON.resolve()
            or any(os.environ.get(key) != "1" for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm CPU-node/new L2 source/runtime context required")
    memory = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    affinity = len(os.sched_getaffinity(0))
    if memory < MEMORY_BYTES // 1024 or affinity < 1:
        raise RuntimeError("new L2 ranking/guidance needs one CPU and4GiB actual available memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import scipy.sparse as sp
    if (sys.version.split()[0], np.__version__) != ("3.10.14", "2.1.3"):
        raise RuntimeError("accepted Python/NumPy runtime differs")
    report = publish(np=np, sp=sp, math=load_math(), task=task, node=node,
        resources=dict(mem_available_kib=memory, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES))
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True); return 0


if __name__ == "__main__":
    raise SystemExit(main())
