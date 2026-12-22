"""EEA-only training calibration, one original budget per Scheduleurm task.

Reuse the accepted EEA boundary/partition and original Tikhonov mathematics.
This entry neither predicts validation observations nor chooses a sensor count.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time
from types import SimpleNamespace

NAME = "stage2_eea_train_only_tikhonov_calibration_20261125_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
TRAIN_NAME = "stage2_three_mature_train_only_covariance_20261110_r1"
TRAIN_BINDER = ROOT / "code_snapshots" / TRAIN_NAME / (TRAIN_NAME + ".py")
CORE = ROOT / "code_snapshots/stage2_epa_88101_train_only_tikhonov_calibration_20261108_r1/stage2_train_only_graph_signal_validation.py"
BOUNDARY = ROOT / "data/stage1b_eea_germany_calendar_boundary_20261017_r1"
GRAPH = ROOT / "data/stage1b_eea_air_graph_20261017_r1__full_training"
GUIDANCE = ROOT / "data/stage1b_source_bound_train_only_guidance_20261020_r2__eea_l0"
IDS_NAME = "stage2_three_mature_random_sentinel_ids_20261111_r1"
PARTITION = ROOT / "data" / IDS_NAME / "three_cases"
CASE, N, ROWS, CAPACITY = "eea_l0", 146, 35064, 131
BUDGETS = (3, 7, 15, 22, 29, 44, 52, 73, 77, 102, 103, 129)
LAMBDAS = (1e-4, 1e-3, 1e-2, 1e-1, 1., 10., 100.)
BLOCKS = (("training2018", 0, 8760), ("training2019", 8760, 17520),
          ("training2020", 17520, 26304), ("training2021", 26304, 35064))
NODES = tuple("node%03d" % i for i in range(1, 7))
MEMORY_BYTES = 4 * 1024**3


def binding_definition():
    return dict(schema=NAME, case=CASE, N=N, K_op=103, training_rows=ROWS,
        training_window_utc=["2018-01-01T00:00:00Z", "2022-01-01T00:00:00Z"],
        boundary=BOUNDARY.as_posix(), graph=GRAPH.as_posix(), partition=PARTITION.as_posix(),
        boundary_task="t7160", graph_task="t7273", partition_task="t30932",
        physical_id_dtype="<U7", candidate_capacity=CAPACITY, fixed_sentinel_count=15,
        budgets=list(BUDGETS), lambda_grid=list(LAMBDAS),
        training_blocks=[dict(id=i, row_slice=[a,b]) for i,a,b in BLOCKS],
        training_binding_source=TRAIN_BINDER.as_posix(), mathematical_core=CORE.as_posix(),
        objective="pooled_original_observed_unretained_PM25_SSE_divided_by_count",
        tie="exact_pooled_MSE_tie_then_smaller_lambda",
        calibration_role="fixed_full_training_graph_parameter_calibration_not_independent_cross_validation",
        execution=dict(natural_shards=12, cpu_cores=1, ram_mib=4096,
            virtual_limit_bytes=MEMORY_BYTES, proposed_pilot_timeout_seconds=7200,
            pilot_budget=3, blas_threads=1, allowed_nodes=list(NODES),
            max_auto_retry=0, result_sync=False),
        validation_or_future_read=False, graph_preprocessing_or_ranking_refit=False,
        count_or_deployment_selected=False, output=OUTPUT.as_posix())


def source_inputs():
    paths = {
        "training_binding_source": (TRAIN_BINDER, 65536), "mathematical_core": (CORE, 131072),
        "boundary_manifest": (BOUNDARY / "full_training/manifest.json", 32768),
        "boundary_complete": (BOUNDARY / "complete.json", 32768),
        "guidance_complete": (GUIDANCE / "complete.json", 32768),
        "graph_complete": (GRAPH / "complete.json", 65536),
        "partition_complete": (PARTITION / "complete.json", 32768),
        "operator": (GRAPH / "normalized_node_operator.npz", 8*1024**2)}
    for role, filename, size in (("model", "train_model_input_z.npy", ROWS*N*8),
            ("mask", "train_observed.npy", ROWS*N), ("timestamps", "train_timestamps_us.npy", ROWS*8),
            ("ids", "node_ids.npy", N*28), ("center", "train_center_pm25.npy", N*8),
            ("scale", "train_scale_pm25.npy", N*8)):
        paths[role] = (BOUNDARY / "full_training" / filename, size+512)
    paths["guidance_physical_ids"] = (GRAPH / "node_ids.npy", N*28+512)
    paths["ranking"] = (PARTITION / CASE / "constrained_ranking_rows.npy", N*8+512)
    paths["sentinels"] = (PARTITION / CASE / "fixed_sentinel_row_positions.npy", 15*8+512)
    return {role: dict(path=path.as_posix(), max_bytes=bound) for role,(path,bound) in paths.items()}


def import_existing(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def bind_partition(record, physical_ids, ranking, sentinels, *, np):
    if (record.get("schema"), record.get("scheduler_task_id"), record.get("state")) != (
            IDS_NAME, "t30932", "ADOPTED_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY"):
        raise ValueError("original EEA random partition identity differs")
    matches = [r for r in record.get("results", []) if r.get("case") == CASE]
    if len(matches) != 1:
        raise ValueError("EEA partition case is missing or duplicated")
    row = matches[0]
    if ((row.get("N"), row.get("K_op"), row.get("ranking_task"), row.get("candidate_capacity"),
            row.get("fixed_sentinel_count"), row.get("original_budgets"), row.get("baseline_extra_mandatory_physical_ids")) !=
            (N, 103, "t11468", CAPACITY, 15, list(BUDGETS), [])
            or physical_ids.shape != (N,) or physical_ids.dtype != np.dtype("U7")
            or len(np.unique(physical_ids)) != N or ranking.shape != (N,) or ranking.dtype != np.int64
            or not np.array_equal(np.sort(ranking), np.arange(N, dtype=np.int64))
            or sentinels.shape != (15,) or sentinels.dtype != np.int64
            or sentinels.tolist() != row.get("fixed_sentinel_row_positions")
            or not np.array_equal(np.sort(ranking[CAPACITY:]), sentinels)
            or physical_ids[sentinels].tolist() != row.get("fixed_sentinel_physical_ids")):
        raise ValueError("EEA physical axis, random sentinels or original budgets differ")
    return ranking


def bind_graph(record):
    if ((record.get("schema"), record.get("scheduler_task_id"), record.get("state"),
            record.get("view"), record.get("scale_id"), record.get("source_view")) !=
            ("stage1b_eea_air_training_graph_20261017_r1", "t7273", "TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY",
             "full_training", "eea_hourly_pm25_germany_L0", (BOUNDARY / "full_training").as_posix())
            or record.get("validation_or_future_read") is not False or record.get("held_block_read") is not False
            or any(record.get("summary", {}).get(k) != v for k,v in
                dict(physical_node_count=N, K_op=103, fitting_rows=ROWS).items())):
        raise ValueError("accepted EEA graph identity differs (schema is not its directory name)")


def read_context(core, training, *, np, sp):
    paths = source_inputs()
    def checked(role):
        item = paths[role]; path = Path(item["path"])
        if not path.is_file() or not 0 < path.stat().st_size <= item["max_bytes"]:
            raise ValueError("bound EEA training input absent or oversized: " + role)
        return path
    metadata = {key: json.loads(checked(key).read_text(encoding="utf-8")) for key in
                ("boundary_manifest", "boundary_complete", "guidance_complete", "graph_complete", "partition_complete")}
    training.validate_metadata(CASE, metadata["boundary_manifest"], metadata["boundary_complete"], metadata["guidance_complete"])
    bind_graph(metadata["graph_complete"])
    arrays = {key: np.load(checked(key), mmap_mode="r", allow_pickle=False) for key in
              (*training.array_contract(CASE), "guidance_physical_ids", "ranking", "sentinels")}
    training.validate_training_arrays(training.specification(CASE), arrays)
    rank = bind_partition(metadata["partition_complete"], arrays["ids"], arrays["ranking"], arrays["sentinels"], np=np)
    laplacian = sp.load_npz(checked("operator"))
    declaration = metadata["graph_complete"]["artifacts"].get("normalized_node_operator.npz")
    if (not sp.isspmatrix_csr(laplacian) or laplacian.shape != (N,N) or laplacian.dtype != np.float64
            or not np.isfinite(laplacian.data).all() or declaration !=
            dict(format="scipy_csr_npz", shape=[N,N], dtype="float64", nnz=laplacian.nnz)):
        raise ValueError("original EEA normalized operator declaration differs")
    folds = tuple(core.TrainingTuningFold(i, np.arange(a,b,dtype=np.int64)) for i,a,b in BLOCKS)
    return SimpleNamespace(node_ids=arrays["ids"], complete_ranking=rank,
        training_model_input_z=arrays["model"], training_observation_mask=arrays["mask"],
        training_scale_transformed=arrays["scale"], laplacian=laplacian,
        training_tuning_folds=folds, lambda_grid=LAMBDAS)


def calibrate_budget(context, budget, *, core):
    if budget not in BUDGETS:
        raise ValueError("not an original EEA feasible budget")
    selected, curve = core._select_tikhonov_lambda(context, k=budget)
    rows = []
    for entry in curve:
        folds = entry["folds"]
        if [f["fold_id"] for f in folds] != [i for i,_,_ in BLOCKS]:
            raise ValueError("four original training blocks are not complete")
        rows.append([entry["lambda"], entry["pooled_scored_observation_count"],
            entry["pooled_sum_squared_error_centered_transformed"], entry["pooled_mean_squared_error_centered_transformed"],
            *[x for f in folds for x in (f["scored_observation_count"],f["sum_squared_error_centered_transformed"])],
            max(f["maximum_solve_backward_error"] for f in folds)])
    return dict(budget=budget, selected_lambda=selected, lambda_coordinates=len(rows),
        training_block_coordinates=sum(len(row["folds"]) for row in curve),
        curve_columns=["lambda","pooled_count","pooled_SSE","pooled_MSE",
            *[x for i,_,_ in BLOCKS for x in (i+"_count",i+"_SSE")], "max_solve_backward_error"],
        curve_rows=rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--budget", type=int, choices=BUDGETS)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state="LOCAL_PREPARATION_NOT_EXECUTED", binding=binding_definition(), inputs=source_inputs())))
        return 0
    if args.budget is None:
        parser.error("--write requires one --budget")
    import numpy as np
    import scipy
    import scipy.sparse as sp
    import resource
    node, task = socket.gethostname().split(".",1)[0], os.environ.get("SCHEDULEURM_TASK_ID", "")
    if (node not in NODES or (os.getuid(),os.getgid()) != (1004,1008) or not re.fullmatch(r"t\d+",task)
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT/(NAME+".py")).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or (sys.version.split()[0],np.__version__,scipy.__version__) != ("3.10.14","2.1.3","1.13.1")
            or any(os.environ.get(k) != "1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
        raise RuntimeError("original Scheduleurm compute-node, task or numerical runtime differs")
    if json.loads(Path(SNAPSHOT/(NAME+".json")).read_text(encoding="utf-8")) != binding_definition():
        raise RuntimeError("installed EEA training-only calibration definition differs")
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES,MEMORY_BYTES))
    started = time.monotonic()
    core = import_existing("eea_original_tikhonov_core", str(CORE))
    training = import_existing("eea_original_training_binding", str(TRAIN_BINDER))
    directory = Path(OUTPUT / ("k%04d" % args.budget))
    directory.mkdir(parents=True, exist_ok=False)
    context = read_context(core, training, np=np, sp=sp)
    print(json.dumps(dict(state="EEA_TRAIN_ONLY_BUDGET_STARTED",budget=args.budget)),flush=True)
    result = calibrate_budget(context, args.budget, core=core)
    report = dict(schema=NAME, state="EEA_TRAIN_ONLY_LAMBDA_PUBLISHED_NOT_SERVICE_ACCEPTANCE",
        case=CASE, scheduler_task_id=task, node=node, definition=binding_definition(), **result,
        runtime=dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__),
        elapsed_seconds=time.monotonic()-started, peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        observed_training_cells=int(context.training_observation_mask.sum()),
        selected_inputs="original_retained_values_and_raw_availability_only",
        truth="original_observed_unretained_centered_PM25_not_filled_truth",
        validation_or_future_read=False, graph_preprocessing_or_ranking_refit=False,
        count_or_deployment_selected=False, independent_generalization_evidence=False)
    body = json.dumps(report, separators=(",",":"), allow_nan=False)+"\n"
    if len(body.encode("utf-8")) > 32768:
        raise RuntimeError("calibration summary exceeds the original small-result bound")
    with (directory/"complete.json").open("x",encoding="utf-8") as stream:
        stream.write(body)
    print(json.dumps(dict(state=report["state"],budget=args.budget,complete=str(directory/"complete.json"))),flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
