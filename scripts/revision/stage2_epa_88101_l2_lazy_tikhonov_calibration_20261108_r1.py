"""Six fixed L2 training-only Tikhonov budget shards; no validation or service entry."""
from __future__ import annotations
import argparse
from dataclasses import dataclass
import importlib.util
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

NAME = "stage2_epa_88101_l2_lazy_tikhonov_calibration_20261108_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = PurePosixPath("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
NODES = tuple("node%03d" % i for i in range(1, 7))
CORE_NAME = "stage2_epa_l2_lazy_tikhonov_core_20261108_r1"
CORE = SNAPSHOT / (CORE_NAME + ".py")
GRID_NAME = "stage1b_four_saved_sampling_stability_20261103_r1"
GRID = ROOT / "code_snapshots" / GRID_NAME / (GRID_NAME + ".py")
ID_NAME = "stage2_epa_88101_baseline_sentinel_ids_20261107_r1"
ID_RECORD = ROOT / "data" / ID_NAME / "two_cases/complete.json"
FIT_NAME = "stage2_epa_88101_train_only_shrinkage_covariance_20261104_r1"
BOUNDARY_NAME = "stage1b_epa_88101_boundaries_20261101_r2"
CALIBRATION = "logs/stage2_epa_88101_training_calibration_definition_adopted_20261107_r1.json"
STATION_RULE = "logs/stage2_epa_88101_baseline_sentinel_rule_adopted_20261107_r1.json"
ID_ACCEPTANCES = ("logs/stage2_epa_88101_baseline_sentinel_ids_scientific_main_20261108_r1.json",
    "logs/stage2_epa_88101_baseline_sentinel_ids_independent_qualification_20261108_r1.json")
MEMORY_BYTES, ROWS = 4 * 1024**3, 35064
LAMBDAS = (1e-4, 1e-3, 1e-2, 1e-1, 1., 10., 100.)
BLOCKS = (("training2018", 0, 8760), ("training2019", 8760, 17520),
    ("training2020", 17520, 26304), ("training2021", 26304, 35064))
CASES = {
    "L2__full_training": dict(N=312, K=272, candidate_capacity=272, sentinel_count=40,
        scale_id="epa_hourly_pm25_us_L2", boundary_task="t26120", graph_task="t26960",
        graph_name="stage1b_epa_88101_seven_training_graphs_20261102_r1", graph_suffix="L2__full_training",
        guidance_task="t28489", fit_task="t28713")}

SHARDS = {"low6": (6,16,31,47,62,94), "k136": (136,), "k156": (156,), "k204": (204,), "k218": (218,), "k272": (272,)}
ALL_BUDGETS = tuple(k for values in SHARDS.values() for k in values)
FAILED_TASK = "t30697"


def specification(case, shard=None):
    item = CASES[case]
    if shard is not None and shard not in SHARDS: raise ValueError("unknown fixed L2 shard")
    return dict(case=case, **item, boundary=(ROOT / "data" / (BOUNDARY_NAME + "__" + case)).as_posix(),
        graph=(ROOT / "data" / item["graph_name"] / item["graph_suffix"]).as_posix(),
        fit=(ROOT / "data" / FIT_NAME / case).as_posix(), output=(OUTPUT / case / shard if shard is not None else OUTPUT / case).as_posix())


def binding_definition():
    return dict(schema=NAME, cases={c: specification(c) for c in CASES}, root=ROOT.as_posix(),
        fixed_shards={key:list(values) for key,values in SHARDS.items()}, original_unique_budgets=list(ALL_BUDGETS),
        shard_unit="whole_budget_seven_lambdas_all_four_training_years", failed_predecessor=FAILED_TASK,
        old_partial_progress_rows_accepted=False, grouping_change="lazy_Tikhonov_availability_group_iteration_only",
        actual_training_ID_record=ID_RECORD.as_posix(), accepted_ID_records=list(ID_ACCEPTANCES),
        adopted_training_calibration=CALIBRATION, adopted_station_rule=STATION_RULE,
        mathematical_core=CORE.as_posix(), original_budget_core=GRID.as_posix(),
        training_gmt=["2018-01-01T00:00:00", "2022-01-01T00:00:00"], training_rows=ROWS,
        blocks=[dict(id=i, row_slice=[a,b]) for i,a,b in BLOCKS], lambda_grid=list(LAMBDAS),
        objective="pooled_unretained_real_observation_mse_in_centered_transformed_space_across_training_time_blocks",
        tie="original_core_min_pooled_mse_then_smaller_lambda_no_new_tolerance",
        coordinate="saved_filled_z_times_saved_training_scale_equals_centered_PM25; no_graph_analysis_recenter",
        target_mask="raw_observed_and_unretained; never_causal_fill_as_truth",
        execution=dict(cpu_cores=1, ram_mib=4096, virtual_limit_bytes=MEMORY_BYTES, timeout_seconds=172800,
            blas_threads=1, allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        saved_fit_role="accepted_sample_LMMSE_fit_metadata_reference_only; Tikhonov_does_not_read_or_refit_covariance",
        validation_or_future_read=False, annual_graph_covariance_or_preprocessing_refit=False,
        sensor_count_service_or_event_selected=False)


def source_inputs(case):
    s = specification(case); n = s["N"]
    b, g, fit = PurePosixPath(s["boundary"]), PurePosixPath(s["graph"]), PurePosixPath(s["fit"])
    values = dict(boundary_manifest=dict(path=(b / "manifest.json").as_posix(), max_bytes=65536),
        boundary_complete=dict(path=(b / "complete.json").as_posix(), max_bytes=65536),
        graph_complete=dict(path=(g / "complete.json").as_posix(), max_bytes=65536),
        accepted_ID_metadata=dict(path=ID_RECORD.as_posix(), max_bytes=32768),
        accepted_fit_metadata=dict(path=(fit / "complete.json").as_posix(), max_bytes=32768),
        original_budget_core=dict(path=GRID.as_posix(), max_bytes=32768, existing_observed_size=19565),
        original_math_core=dict(path=CORE.as_posix(), max_bytes=131072))
    for role, name, size in (("z","train_model_input_z.npy",ROWS*n*8), ("mask","train_observed.npy",ROWS*n),
            ("timestamps","train_timestamps_us.npy",ROWS*8), ("physical_ids","node_ids.npy",n*44),
            ("center","train_center_pm25.npy",n*8), ("scale","train_scale_pm25.npy",n*8)):
        values[role] = dict(path=(b/name).as_posix(), max_bytes=size+65536)
    values["graph_physical_ids"] = dict(path=(g/"node_ids.npy").as_posix(), max_bytes=n*44+65536)
    values["operator"] = dict(path=(g/"normalized_node_operator.npz").as_posix(), max_bytes=8*1024**2)
    return values


def import_source(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec); sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def load_math():
    # Only definitions; never call the legacy full-context builder or any old entry.
    return import_source("epa_l2_lazy_tikhonov_core", CORE), import_source("epa_train_original_grid", GRID)


@dataclass(frozen=True)
class EPATrainingCalibrationContext:
    """Only original pure training solver attributes, not a protected service context."""
    node_ids: object
    complete_ranking: object
    training_model_input_z: object
    training_observation_mask: object
    training_scale_transformed: object
    laplacian: object
    training_tuning_folds: tuple
    lambda_grid: tuple


def bind_IDs(case, record, physical_ids, *, np):
    s = CASES[case]; n, cap = s["N"], s["candidate_capacity"]
    if ((record.get("schema"), record.get("state"), record.get("scheduler_task_id"), record.get("case")) !=
            (ID_NAME, "ADOPTED_BASELINE_AND_FIXED_SENTINEL_TRAINING_IDS_BOUND_ONLY", "t30664", "two_cases")):
        raise ValueError("accepted actual training-ID source differs")
    matches = [row for row in record.get("results", []) if row.get("case") == case]
    if len(matches) != 1: raise ValueError("own accepted ID case missing/duplicated")
    row = matches[0]; rank = np.asarray(row["ranking_row_positions"], dtype=np.int64)
    if (physical_ids.shape != (n,) or physical_ids.dtype != np.dtype("U11") or len(np.unique(physical_ids)) != n
            or rank.shape != (n,) or not np.array_equal(np.sort(rank), np.arange(n, dtype=np.int64))
            or (row.get("original_training_N"),row.get("original_K"),row.get("guidance_task"),row.get("fit_task"),
                row.get("baseline_candidate_capacity"),row.get("fixed_sentinel_count")) !=
                (n,s["K"],s["guidance_task"],s["fit_task"],cap,s["sentinel_count"])
            or row.get("ranked_physical_ids") != physical_ids[rank].tolist()
            or row.get("candidate_row_positions") != rank[:cap].tolist()
            or row.get("candidate_physical_ids") != physical_ids[rank[:cap]].tolist()
            or row.get("fixed_sentinel_row_positions") != rank[cap:].tolist()
            or row.get("fixed_sentinel_physical_ids") != physical_ids[rank[cap:]].tolist()
            or row.get("baseline_extra_mandatory_physical_ids") != []
            or row.get("original_ranking_rebuilt_or_changed") is not False or row.get("actual_IDs_bound") is not True):
        raise ValueError("accepted full physical-ID prefix/tail binding differs")
    return rank


def bind_metadata(case, manifest, complete, graph, fit):
    s = specification(case); n = s["N"]; summary = manifest.get("summary", {})
    if ((manifest.get("schema"),manifest.get("scale_id"),manifest.get("source_task_id")) != (BOUNDARY_NAME,s["scale_id"],"t24652")
            or (summary.get("case"),summary.get("view"),summary.get("retained_stations"),summary.get("train_rows")) != (case,"full_training",n,ROWS)
            or manifest.get("source_unit") != "Micrograms/cubic meter (LC)"
            or manifest.get("validation_or_future_read") is not False
            or manifest.get("fitting_center_or_scale_recomputed") is not False
            or manifest.get("POC_selection_or_eligibility_recomputed") is not False
            or manifest.get("training_cohort_definition",{}).get("primary_parameter") != "88101"
            or (complete.get("schema"),complete.get("scheduler_task_id"),complete.get("case"),complete.get("state")) !=
                (BOUNDARY_NAME,s["boundary_task"],case,"OWN_FIT_PRIMARY88101_BOUNDARY_PUBLISHED_ONLY")
            or complete.get("summary") != summary or complete.get("validation_or_future_read") is not False):
        raise ValueError("accepted own training boundary metadata differs")
    gs = graph.get("summary",{})
    if ((graph.get("schema"),graph.get("scheduler_task_id"),graph.get("case"),graph.get("view"),graph.get("scale_id"),
            graph.get("state"),graph.get("source_view"),graph.get("boundary_task_id")) !=
            (s["graph_name"],s["graph_task"],case,"full_training",s["scale_id"],"TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY",s["boundary"],s["boundary_task"])
            or (gs.get("physical_node_count"),gs.get("K_op"),gs.get("fitting_rows")) != (n,s["K"],ROWS)
            or graph.get("held_block_read") is not False or graph.get("validation_or_future_read") is not False):
        raise ValueError("accepted saved training graph metadata differs")
    if ((fit.get("schema"),fit.get("scheduler_task_id"),fit.get("case"),fit.get("state"),fit.get("source_task"),fit.get("training_rows")) !=
            (FIT_NAME,s["fit_task"],case,"TRAIN_ONLY_SHRINKAGE_COVARIANCE_PUBLISHED_NOT_SERVICE_ACCEPTANCE","t24652",ROWS)
            or fit.get("target",{}).get("N") != n or fit.get("target",{}).get("boundary_task") != s["boundary_task"]
            or fit.get("validation_or_future_read") is not False):
        raise ValueError("saved sample-LMMSE fit metadata reference differs")


def read_context(case, core, *, np, sp):
    inputs = source_inputs(case)
    read = lambda role: json.loads(Path(inputs[role]["path"]).read_text(encoding="utf-8"))
    manifest, complete, graph, fit = [read(role) for role in ("boundary_manifest","boundary_complete","graph_complete","accepted_fit_metadata")]
    bind_metadata(case, manifest, complete, graph, fit)
    arrays = {role: np.load(inputs[role]["path"], allow_pickle=False) for role in
        ("z","mask","timestamps","physical_ids","center","scale","graph_physical_ids")}
    n = CASES[case]["N"]; z, mask, scale = arrays["z"], arrays["mask"], arrays["scale"]
    expected = {"z":((ROWS,n),np.dtype("float64"),"train_model_input_z.npy"),
        "mask":((ROWS,n),np.dtype("bool"),"train_observed.npy"), "timestamps":((ROWS,),np.dtype("int64"),"train_timestamps_us.npy"),
        "physical_ids":((n,),np.dtype("U11"),"node_ids.npy"), "center":((n,),np.dtype("float64"),"train_center_pm25.npy"),
        "scale":((n,),np.dtype("float64"),"train_scale_pm25.npy")}
    for role,(shape,dtype,filename) in expected.items():
        value = arrays[role]
        if value.shape != shape or value.dtype != dtype or manifest["artifacts"].get(filename) != dict(shape=list(shape),dtype=str(dtype)):
            raise ValueError("saved training artifact declaration/shape/dtype differs: " + role)
    ticks = np.arange(np.datetime64("2018-01-01T00","h"),np.datetime64("2022-01-01T00","h"),np.timedelta64(1,"h")).astype("datetime64[us]").astype(np.int64)
    if (not np.array_equal(arrays["timestamps"],ticks) or not np.isfinite(z).all() or not np.isfinite(arrays["center"]).all()
            or not np.isfinite(scale).all() or np.any(scale < 1e-6)
            or int(mask.sum()) != manifest["summary"]["training_observed_count"]
            or arrays["graph_physical_ids"].dtype != np.dtype("U11")
            or not np.array_equal(arrays["physical_ids"],arrays["graph_physical_ids"])):
        raise ValueError("original training time/physical axis/raw mask/center-scale differs")
    rank = bind_IDs(case,read("accepted_ID_metadata"),arrays["physical_ids"],np=np)
    laplacian = sp.load_npz(inputs["operator"]["path"])
    declaration = graph["artifacts"].get("normalized_node_operator.npz")
    if (not sp.isspmatrix_csr(laplacian) or laplacian.shape != (n,n) or laplacian.dtype != np.float64
            or not np.isfinite(laplacian.data).all() or declaration != dict(format="scipy_csr_npz",shape=[n,n],dtype="float64",nnz=laplacian.nnz)):
        raise ValueError("accepted normalized operator asset differs")
    folds = tuple(core.TrainingTuningFold(i,np.arange(a,b,dtype=np.int64)) for i,a,b in BLOCKS)
    context = EPATrainingCalibrationContext(np.arange(n,dtype=np.int64),rank,z,mask,scale,laplacian,folds,LAMBDAS)
    return context, dict(training_raw_observed_count=int(mask.sum()), physical_ID_count=n,
        fixed_center_scale_and_physical_axis_bound=True, original_fit_metadata_task=CASES[case]["fit_task"])


def compact_curve(k, curve):
    rows = []
    for row in curve:
        folds = row["folds"]
        if [f["fold_id"] for f in folds] != [i for i,_,_ in BLOCKS]: raise ValueError("four training blocks missing or reordered")
        values = [k,row["lambda"],row["pooled_scored_observation_count"],row["pooled_sum_squared_error_centered_transformed"],
            row["pooled_mean_squared_error_centered_transformed"]]
        for fold in folds: values += [fold["scored_observation_count"],fold["sum_squared_error_centered_transformed"]]
        values.append(max(f["maximum_solve_backward_error"] for f in folds)); rows.append(values)
    return rows


def calibrate(context, *, core, grid, capacity, k_op, shard):
    budgets, requests = grid.original_grid(len(context.node_ids),k_op,capacity)
    if shard not in SHARDS or tuple(budgets) != ALL_BUDGETS: raise ValueError("fixed L2 shard/original grid differs")
    selected_budgets = list(SHARDS[shard])
    rows, chosen = [], []
    for k in selected_budgets:
        started = time.monotonic()
        print(json.dumps(dict(state="TRAIN_ONLY_BUDGET_STARTED",budget=k,started_monotonic=started)),flush=True)
        lam, curve = core._select_tikhonov_lambda(context,k=k)
        rows.extend(compact_curve(k,curve)); chosen.append(dict(budget=k,selected_lambda=lam))
        print(json.dumps(dict(state="TRAIN_ONLY_BUDGET_CALIBRATED",budget=k,selected_lambda=lam,elapsed_seconds=time.monotonic()-started)),flush=True)
    return dict(original_requests=requests, unique_feasible_budgets=budgets, shard_budgets=selected_budgets, selected_lambda_by_budget=chosen,
        curve_columns=["budget","lambda","pooled_count","pooled_SSE","pooled_MSE",*[x for i,_,_ in BLOCKS for x in (i+"_count",i+"_SSE")],"max_solve_backward_error"],
        curve_rows=rows, lambda_coordinate_count=len(rows), block_coordinate_count=len(rows)*len(BLOCKS))


def report_for(case, *, shard, task, node, runtime, binding, result):
    return dict(schema=NAME,state="TRAIN_ONLY_L2_TIKHONOV_SHARD_PUBLISHED_PENDING_COMPLETE_SIX_SHARD_JOIN",
        scheduler_task_id=task,node=node,uid=1004,gid=1008,case=case,shard=shard,source_binding=specification(case,shard),
        actual_ID_task="t30664",training_rows=ROWS,training_blocks=[dict(id=i,row_slice=[a,b]) for i,a,b in BLOCKS],
        runtime=runtime,binding=binding,**result,mathematical_core=CORE.as_posix(),original_budget_core=GRID.as_posix(),lambda_grid=list(LAMBDAS),
        truth="raw_observed_unretained_only_in_original_centered_transformed_coordinates",
        selected_inputs="retained_prefix_values_and_raw_masks_only; original_missing_observation_solver_policy",
        annual_graph_covariance_ranking_or_preprocessing_refit=False,covariance_payload_read=False,
        graph_analysis_center_subtracted=False,validation_2022_or_future_read=False,
        service_threshold_event_or_sensor_count_selected=False,independent_generalization_evidence=False,
        numpy_array_artifacts_returned_locally=False, old_failed_task=FAILED_TASK, old_partial_progress_rows_accepted=False)



def join_reports(reports, terminal_evidence, *, grid):
    """Mechanical scalar join only; no arrays, scientific refit, or file access."""
    if len(reports) != len(SHARDS) or set(terminal_evidence) != set(SHARDS):
        raise ValueError("all six original shards and terminal evidence required")
    by_shard = {}
    for report in reports:
        shard = report.get("shard")
        if shard not in SHARDS or shard in by_shard: raise ValueError("wrong or duplicate shard")
        by_shard[shard] = report
    if set(by_shard) != set(SHARDS): raise ValueError("missing fixed shard")
    budgets, requests = grid.original_grid(312,272,272)
    if tuple(budgets) != ALL_BUDGETS: raise ValueError("original grid differs")
    columns = ["budget","lambda","pooled_count","pooled_SSE","pooled_MSE",
        *[x for i,_,_ in BLOCKS for x in (i+"_count",i+"_SSE")],"max_solve_backward_error"]
    rows, selected, tasks, nodes = [], [], [], []
    common = None
    for shard in SHARDS:
        report, evidence = by_shard[shard], terminal_evidence[shard]
        task, node = report.get("scheduler_task_id"), report.get("node")
        if (not isinstance(task,str) or not re.fullmatch(r"t\d+",task) or task == FAILED_TASK or task in tasks or node not in NODES
                or evidence.get("task_id") != task or evidence.get("node") != node
                or evidence.get("original_exit_code") != 0 or evidence.get("original_exit_token_matches") is not True
                or evidence.get("first_copy_bytes_compared") is not True
                or not isinstance(evidence.get("original"),str) or not evidence["original"]):
            raise ValueError("original terminal task/node/exit/token/copy evidence required")
        if ((report.get("schema"),report.get("state"),report.get("case"),report.get("uid"),report.get("gid"))
                != (NAME,"TRAIN_ONLY_L2_TIKHONOV_SHARD_PUBLISHED_PENDING_COMPLETE_SIX_SHARD_JOIN","L2__full_training",1004,1008)
                or report.get("source_binding") != specification("L2__full_training",shard)
                or report.get("actual_ID_task") != "t30664" or report.get("training_rows") != ROWS
                or report.get("training_blocks") != [dict(id=i,row_slice=[a,b]) for i,a,b in BLOCKS]
                or report.get("lambda_grid") != list(LAMBDAS) or report.get("original_requests") != requests
                or report.get("unique_feasible_budgets") != budgets or report.get("shard_budgets") != list(SHARDS[shard])
                or report.get("curve_columns") != columns or report.get("old_failed_task") != FAILED_TASK):
            raise ValueError("original training identity/grid/shard binding differs")
        for key in ("annual_graph_covariance_ranking_or_preprocessing_refit","covariance_payload_read",
                "graph_analysis_center_subtracted","validation_2022_or_future_read",
                "service_threshold_event_or_sensor_count_selected","independent_generalization_evidence",
                "numpy_array_artifacts_returned_locally","old_partial_progress_rows_accepted"):
            if report.get(key) is not False: raise ValueError("scientific scope differs: " + key)
        shared = {key:report.get(key) for key in ("runtime","binding","mathematical_core","original_budget_core","truth","selected_inputs")}
        if (shared["runtime"] != dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1")
                or shared["mathematical_core"] != CORE.as_posix() or shared["original_budget_core"] != GRID.as_posix()
                or shared["truth"] != "raw_observed_unretained_only_in_original_centered_transformed_coordinates"
                or shared["selected_inputs"] != "retained_prefix_values_and_raw_masks_only; original_missing_observation_solver_policy"):
            raise ValueError("fixed original runtime/core/scientific coordinates differ")
        if common is None: common=shared
        if shared != common: raise ValueError("shared original runtime/source/scientific definition differs")
        shard_rows = report.get("curve_rows",[])
        expected = [(k,lam) for k in SHARDS[shard] for lam in LAMBDAS]
        if (len(shard_rows) != len(expected) or [(row[0],row[1]) for row in shard_rows if len(row)==14] != expected
                or report.get("lambda_coordinate_count") != len(expected) or report.get("block_coordinate_count") != 4*len(expected)):
            raise ValueError("missing/duplicate/reordered budget lambda coordinates")
        for row in shard_rows:
            if (any(type(row[j]) is not int or row[j] <= 0 for j in (2,5,7,9,11))
                    or any(not isinstance(v,(int,float)) or not math.isfinite(v) or v < 0 for v in row[2:])
                    or row[13] > 1e-9
                    or row[2] != sum(row[j] for j in (5,7,9,11))
                    or not math.isclose(row[3],sum(row[j] for j in (6,8,10,12)),rel_tol=1e-12,abs_tol=1e-12)
                    or not math.isclose(row[4],row[3]/row[2],rel_tol=1e-12,abs_tol=1e-12)):
                raise ValueError("invalid finite/count/SSE pooled scalar arithmetic")
        choices = [dict(budget=k,selected_lambda=min((r for r in shard_rows if r[0]==k),key=lambda r:(r[4],r[1]))[1]) for k in SHARDS[shard]]
        if report.get("selected_lambda_by_budget") != choices: raise ValueError("original minimum-MSE smaller-lambda choice differs")
        tasks.append(task); nodes.append(node); rows.extend(shard_rows); selected.extend(choices)
    return dict(schema=NAME+"_six_shard_join",state="COMPLETE_TRAIN_ONLY_SCALAR_JOIN_PENDING_INDEPENDENT_ACCEPTANCE",
        case="L2__full_training",original_requests=requests,unique_feasible_budgets=budgets,
        source_binding=specification("L2__full_training"),actual_ID_task="t30664",training_rows=ROWS,
        training_blocks=[dict(id=i,row_slice=[a,b]) for i,a,b in BLOCKS],lambda_grid=list(LAMBDAS),
        curve_columns=columns,curve_rows=rows,selected_lambda_by_budget=selected,
        lambda_coordinate_count=len(rows),block_coordinate_count=4*len(rows),
        original_task_evidence=terminal_evidence,source_tasks=tasks,source_nodes=nodes,
        **common,validation_2022_or_future_read=False,old_failed_task=FAILED_TASK,
        old_partial_progress_rows_accepted=False,scientific_recomputation=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--case",choices=tuple(CASES),required=True); parser.add_argument("--write",action="store_true")
    parser.add_argument("--shard",choices=tuple(SHARDS),required=True)
    args = parser.parse_args(argv)
    if not args.write: print(json.dumps(dict(state="PREPARED_NOT_EXECUTED",binding=binding_definition()))); return 0
    import resource
    import numpy as np
    import scipy
    import scipy.sparse as sp
    node = socket.gethostname().split(".",1)[0]; task = os.environ.get("SCHEDULEURM_TASK_ID","")
    if (node not in NODES or (os.getuid(),os.getgid()) != (1004,1008) or not re.fullmatch(r"t\d+",task)
            or Path.cwd() != Path(ROOT.as_posix()) or Path(sys.executable).resolve() != Path(PYTHON.as_posix()).resolve()
            or Path(__file__).resolve() != Path((SNAPSHOT/(NAME+".py")).as_posix()).resolve()
            or (sys.version.split()[0],np.__version__,scipy.__version__) != ("3.10.14","2.1.3","1.13.1")
            or any(os.environ.get(k) != "1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
        raise RuntimeError("fixed compute node/task/source/original numerical runtime differs")
    if json.loads(Path((SNAPSHOT/(NAME+".json")).as_posix()).read_text(encoding="utf-8")) != binding_definition():
        raise RuntimeError("installed fixed calibration config differs")
    _,hard = resource.getrlimit(resource.RLIMIT_AS); resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,hard))
    directory = Path(specification(args.case,args.shard)["output"]); directory.mkdir(parents=True,exist_ok=False)
    core, grid = load_math(); context, binding = read_context(args.case,core,np=np,sp=sp)
    result = calibrate(context,core=core,grid=grid,capacity=CASES[args.case]["candidate_capacity"],k_op=CASES[args.case]["K"],shard=args.shard)
    report = report_for(args.case,shard=args.shard,task=task,node=node,runtime=dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__),binding=binding,result=result)
    body = json.dumps(report,sort_keys=True,allow_nan=False,separators=(",",":")) + "\n"
    if len(body.encode()) > 32768: raise RuntimeError("new calibration complete exceeds small-result bound")
    with (directory/"complete.json").open("x",encoding="utf-8") as stream: stream.write(body)
    print(json.dumps(dict(state=report["state"],case=args.case,shard=args.shard,complete=(directory/"complete.json").as_posix())),flush=True); return 0


if __name__ == "__main__": raise SystemExit(main())
