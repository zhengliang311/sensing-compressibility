"""Three own-case sample-LMMSE curves on the accepted constrained ranking.

One case is one task. Existing fitted arrays and fixed sentinel IDs are reused;
this is not the five-placement comparison or a sensor-count selection.
"""
from __future__ import annotations

import argparse
import importlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
from types import SimpleNamespace

import numpy as np

NAME = "stage2_three_mature_retained_service_20261112_r1"
STATE = "THREE_MATURE_FIXED_RANKING_VALIDATION_SERVICE_PUBLISHED_NOT_SELECTION"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
NODES = tuple("node%03d" % i for i in range(1, 7))
MEMORY_BYTES = 4 * 1024**3
FIT_NAME = "stage2_three_mature_train_only_covariance_20261110_r1"
IDS_NAME = "stage2_three_mature_random_sentinel_ids_20261111_r1"
MEAN_NAME = "stage2_webtris_raw_training_mean_20261111_r1"
NUMERICAL_SNAPSHOT = ROOT / "code_snapshots/stage2_epa_88101_validation_service_20261109_r1"
MODULE_NAMES = dict(lmmse="stage2_train_only_sample_lmmse_validation",
    prefix="stage2_epa_88101_sample_lmmse_prefix_binding_20261105_r1",
    matched="stage2_epa_guideline_scoring_20261109_r1", metrics="stage2_retention_service_validation")
CASES = {
    "eea_l0": dict(N=146, K_op=103, rows=8760, axis_dtype="<U7", unit="ug/m3", sentinel_count=15,
        budgets=[3,7,15,22,29,44,52,73,77,102,103,129], above_capacity_requests=4,
        fit_task="t30920", train_rows=35064, boundary_task="t7160",
        boundary="stage1b_eea_germany_calendar_boundary_20261017_r1",
        input_name="stage1b_eea_l0_fixed_validation_inputs_20261104_r1", input_suffix="", input_task="t28704",
        input_state="FIXED_EEA146_VALIDATION_INPUTS_PUBLISHED_ONLY", observed_count=1259446,
        model="validation_model_input_z.npy", truth="validation_pm25.npy",
        center="train_center_pm25.npy", scale="train_scale_pm25.npy", inverse="identity",
        start="2022-01-01T00:00:00", stop="2023-01-01T00:00:00", step_minutes=60, time_basis="UTC"),
    "webtris_l0": dict(N=743, K_op=123, rows=2016, axis_dtype="<U5", unit="vehicles_per_15_minute_reporting_interval", sentinel_count=75,
        budgets=[15,37,62,74,92,111,123,149,154,185,223,246,369,372,492,520], above_capacity_requests=0,
        fit_task="t30921", train_rows=4032, boundary_task="t7278",
        boundary="stage1b_webtris_m25_training_boundary_20261017_r1",
        input_name="stage1b_webtris_tamu_fixed_validation_inputs_20261104_r1", input_suffix="webtris_l0", input_task="t28705",
        input_state="FIXED_ORIGINAL_COHORT_VALIDATION_INPUT_PUBLISHED_ONLY", observed_count=1326638,
        model="validation_model_input_centered_log1p.npy", truth="validation_volume.npy",
        center="train_center_log1p_volume.npy", scale=None, inverse="expm1",
        start="2024-02-12T00:00:00", stop="2024-03-04T00:00:00", step_minutes=15, time_basis="original_report_calendar_no_timezone_conversion"),
    "tamu_load_l0": dict(N=1125, K_op=951, rows=2208, axis_dtype="int64", unit="MW", sentinel_count=113,
        budgets=[23,56,113,169,225,338,476,563,713,788,951], above_capacity_requests=5,
        fit_task="t30922", train_rows=4368, boundary_task="t8507",
        boundary="stage1b_tamu_load_calendar_boundary_20261018_r1",
        input_name="stage1b_webtris_tamu_fixed_validation_inputs_20261104_r1", input_suffix="tamu_load_l0", input_task="t28706",
        input_state="FIXED_ORIGINAL_COHORT_VALIDATION_INPUT_PUBLISHED_ONLY", observed_count=2484000,
        model="validation_model_input_centered_mw.npy", truth="validation_load_mw.npy",
        center="train_center_mw.npy", scale=None, inverse="identity",
        start="2016-07-01T00:00:00", stop="2016-10-01T00:00:00", step_minutes=60, time_basis="source_unspecified_preserved_calendar_labels")}


def _modules():
    return {key: importlib.import_module("scripts.revision." + name) for key, name in MODULE_NAMES.items()}


def load_math():
    """Only import the already installed numerical closure; no input is opened."""
    sys.path.insert(0, str(NUMERICAL_SNAPSHOT))
    modules = _modules()
    paths = {key: str(Path(module.__file__).resolve()) for key, module in modules.items()}
    for key, name in MODULE_NAMES.items():
        expected = Path(NUMERICAL_SNAPSHOT / "scripts/revision" / (name + ".py")).resolve()
        if Path(paths[key]) != expected:
            raise RuntimeError("existing numerical closure location differs: " + key)
    return paths


def specification(case):
    s = dict(CASES[case]); own = OUTPUT / case
    return dict(s, case=case, method="sample_lmmse", placement="accepted_stage1_ranking_excluding_fixed_sentinels",
        candidate_capacity=s["N"]-s["sentinel_count"], output=own.as_posix(), complete=(own / "complete.json").as_posix())


def binding_definition():
    return dict(schema=NAME, cases={case: specification(case) for case in CASES},
        numerical_snapshot=NUMERICAL_SNAPSHOT.as_posix(), numerical_modules=MODULE_NAMES,
        fit_acceptance="logs/stage2_three_mature_train_only_covariance_terminal_acceptance_20261110_r1.json",
        sentinel_acceptance="logs/stage2_three_mature_random_sentinel_ids_20261111_r1_terminal_acceptance.json",
        reference_acceptance="logs/sensing_three_prerequisites_terminal_acceptance_20261111_r1.json",
        execution=dict(tasks=3, cpu_cores=1, ram_mib=4096, virtual_limit_bytes=MEMORY_BYTES,
            timeout_seconds=3600, blas_threads=1, allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        prediction_window="one_complete_case_budget_call_reuses_original_availability_groups",
        scoring="raw_valid_original_units; both_model_and_training_mean_use_same_observed_retained_values",
        primary_views=["all_network", "fixed_sentinel"], secondary_views=["dynamic_unretained"],
        output_policy="predictions_and_site_scores_server_only; complete_json_max32768B_written_last",
        still_unbound=["other_four_placement_arms_and_random_replicate_family", "domain_service_or_risk_requirements", "simultaneous_inference"],
        five_placement_comparison=False, count_selection=False, retraining=False, future_read=False)


def source_inputs(case):
    s = CASES[case]; n, t = s["N"], s["rows"]
    own = ROOT / "data" / s["input_name"] / s["input_suffix"]
    boundary = ROOT / "data" / s["boundary"] / "full_training"
    fit = ROOT / "data" / FIT_NAME / case
    ids = ROOT / "data" / IDS_NAME / "three_cases"
    mean = ROOT / "data" / MEAN_NAME / "webtris_l0"
    paths = {role: dict(path=(parent / "complete.json").as_posix(), max_bytes=32768, read_phase="metadata")
        for role, parent in (("input_complete", own), ("fit_complete", fit), ("sentinel_complete", ids))}
    paths["boundary_manifest"] = dict(path=(boundary / "manifest.json").as_posix(), max_bytes=65536, read_phase="metadata")
    def add(role, parent, filename, shape, dtype, phase):
        paths[role] = dict(path=(parent / filename).as_posix(), filename=filename, shape=shape, dtype=dtype,
            max_bytes=int(np.prod(shape))*np.dtype(dtype).itemsize+512, read_phase=phase)
    for role, filename, shape, dtype in (("validation_ids","node_ids.npy",[n],s["axis_dtype"]),
            ("timestamps","validation_timestamps_us.npy",[t],"int64"),
            ("model",s["model"],[t,n],"float64"), ("mask","validation_observed.npy",[t,n],"bool")):
        add(role, own, filename, shape, dtype, "retained_input")
    add("truth", own, s["truth"], [t,n], "float64", "downstream_scoring_after_prediction")
    for role, filename, shape, dtype in (("mean_model","mean_model.npy",[n],"float64"),
            ("covariance","covariance.npy",[n,n],"float64"), ("fit_ids","physical_node_ids.npy",[n],s["axis_dtype"]),
            ("row_indices","row_indices.npy",[n],"int64")):
        add(role, fit, filename, shape, dtype, "accepted_training_fit")
    add("boundary_ids", boundary, "node_ids.npy", [n], s["axis_dtype"], "accepted_training_axis")
    add("center", boundary, s["center"], [n], "float64", "accepted_inverse")
    if s["scale"]: add("scale", boundary, s["scale"], [n], "float64", "accepted_inverse")
    for role, filename, size, dtype in (("ranking","constrained_ranking_rows.npy",n,"int64"),
            ("sentinel_rows","fixed_sentinel_row_positions.npy",s["sentinel_count"],"int64"),
            ("sentinel_ids","fixed_sentinel_physical_ids.npy",s["sentinel_count"],s["axis_dtype"])):
        add(role, ids / case, filename, [size], dtype, "accepted_fixed_partition")
    if case == "webtris_l0":
        paths["reference_complete"] = dict(path=(mean / "complete.json").as_posix(), max_bytes=32768, read_phase="metadata")
        add("reference", mean, "mean_raw_volume.npy", [n], "float64", "accepted_raw_training_mean")
        add("reference_ids", mean, "physical_node_ids.npy", [n], s["axis_dtype"], "accepted_training_axis")
    return paths


def _compute_node():
    if socket.gethostname().split(".",1)[0] not in NODES or (os.getuid(),os.getgid()) != (1004,1008):
        raise RuntimeError("service arrays require the approved compute account/node")


def _path(sources, role):
    item = sources[role]; path = Path(item["path"])
    if not 0 < path.stat().st_size <= item["max_bytes"]: raise ValueError("bound asset size differs: " + role)
    return path


def _json(sources, role):
    return json.loads(_path(sources,role).read_text(encoding="utf-8"))


def _array(sources, role, artifacts):
    item = sources[role]; expected = dict(shape=item["shape"], dtype=item["dtype"])
    if artifacts.get(item["filename"]) != expected: raise ValueError("array declaration differs: " + role)
    value = np.load(_path(sources,role), mmap_mode="r", allow_pickle=False)
    if list(value.shape) != item["shape"] or value.dtype != np.dtype(item["dtype"]):
        raise ValueError("actual array shape/dtype differs: " + role)
    return value


def load_case(case):
    """Join accepted axes and fit; never open raw truth, training series or future."""
    _compute_node(); s = specification(case); sources = source_inputs(case); n = s["N"]
    records = {role: _json(sources,role) for role in ("input_complete","fit_complete","sentinel_complete","boundary_manifest")}
    inp, fit, partition, boundary = (records[role] for role in ("input_complete","fit_complete","sentinel_complete","boundary_manifest"))
    if ((inp.get("schema"),inp.get("scheduler_task_id"),inp.get("case"),inp.get("state")) !=
            (s["input_name"],s["input_task"],case,s["input_state"]) or inp.get("future_numeric_values_read") is not False
            or (fit.get("schema"),fit.get("scheduler_task_id"),fit.get("case"),fit.get("state"),fit.get("training_rows")) !=
                (FIT_NAME,s["fit_task"],case,"OWN_TRAINING_COVARIANCE_PUBLISHED_NOT_SERVICE_ACCEPTANCE",s["train_rows"])
            or fit.get("shrinkage_policy") != "analytic_ledoit_wolf_spherical_tau_normalized_v1"
            or fit.get("target",{}).get("boundary_task") != s["boundary_task"] or fit.get("validation_or_future_read") is not False
            or (partition.get("schema"),partition.get("scheduler_task_id"),partition.get("state")) !=
                (IDS_NAME,"t30932","ADOPTED_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY")
            or boundary.get("schema") != s["boundary"]):
        raise ValueError("own accepted input/fit/partition metadata identity differs")
    selected = [row for row in partition["results"] if row["case"] == case]
    if len(selected) != 1: raise ValueError("accepted partition case is not unique")
    p = selected[0]
    if (p["N"],p["fixed_sentinel_count"],p["candidate_capacity"],p["original_budgets"],p["baseline_extra_mandatory_physical_ids"]) != (
            n,s["sentinel_count"],s["candidate_capacity"],s["budgets"],[]): raise ValueError("fixed partition or budget differs")
    a = {}
    groups = ((inp["artifacts"],("validation_ids","timestamps","model","mask")),
        (fit["artifacts"],("mean_model","covariance","fit_ids","row_indices")),
        (boundary["artifacts"],("boundary_ids","center",*( ("scale",) if s["scale"] else ()))),
        (p["artifacts"],("ranking","sentinel_rows","sentinel_ids")))
    for declarations, roles in groups:
        for role in roles: a[role] = _array(sources,role,declarations)
    ids, ranking, sentinels = a["validation_ids"], a["ranking"], a["sentinel_rows"]
    expected_ticks = np.arange(np.datetime64(s["start"],"us"),np.datetime64(s["stop"],"us"),np.timedelta64(s["step_minutes"],"m")).astype(np.int64)
    if (len(np.unique(ids)) != n or any(not np.array_equal(ids,a[key]) for key in ("fit_ids","boundary_ids"))
            or not np.array_equal(a["row_indices"],np.arange(n,dtype=np.int64))
            or not np.array_equal(np.sort(ranking),a["row_indices"])
            or sentinels.tolist() != p["fixed_sentinel_row_positions"]
            or a["sentinel_ids"].tolist() != p["fixed_sentinel_physical_ids"]
            or not np.array_equal(ids[sentinels],a["sentinel_ids"])
            or not np.array_equal(np.sort(ranking[s["candidate_capacity"]:]),sentinels)
            or not np.array_equal(a["timestamps"],expected_ticks) or int(a["mask"].sum()) != s["observed_count"]):
        raise ValueError("joined own physical axis, fixed partition, calendar or raw mask differs")
    scale = a.get("scale",np.ones(n,dtype=np.float64)); reference = a["center"]
    if case == "webtris_l0":
        ref = _json(sources,"reference_complete")
        if (ref.get("schema"),ref.get("scheduler_task_id"),ref.get("case"),ref.get("available_station_count")) != (MEAN_NAME,"t30931",case,n):
            raise ValueError("accepted original-unit M25 arithmetic reference differs")
        reference = _array(sources,"reference",ref["artifacts"])
        if not np.array_equal(_array(sources,"reference_ids",ref["artifacts"]),ids): raise ValueError("M25 reference physical axis differs")
    if not all(np.isfinite(x).all() for x in (a["mean_model"],a["covariance"],a["center"],scale,reference)) or np.any(scale <= 0):
        raise ValueError("saved fitted parameter or original-unit reference is nonfinite")
    modules = _modules(); core = modules["lmmse"]
    fitted = core.ShrinkageCovarianceFit(mean_z=a["mean_model"],covariance=a["covariance"],**fit["fit_scalars"])
    binding = SimpleNamespace(case=case, spec=s, complete_ranking=ranking, physical_ids=ids,
        sentinel_rows=sentinels, fit=fitted, training_center_transformed=a["center"], training_scale_transformed=scale,
        inverse_transform=s["inverse"], training_mean_original=reference)
    return SimpleNamespace(binding=binding,sources=sources,truth_artifacts=inp["artifacts"],
        model=a["model"],mask=a["mask"],timestamps=a["timestamps"])


def predict_coordinate(loaded, budget):
    b = loaded.binding
    if budget not in b.spec["budgets"]: raise ValueError("not an original feasible budget")
    modules = _modules(); core = modules["lmmse"]
    axes = dict(physical_node_ids=b.physical_ids,complete_ranking_rows=b.complete_ranking)
    retained, selected_ids = modules["prefix"].retained_prefix_input(axes,model_input_z=loaded.model,
        raw_observation_mask=loaded.mask,input_physical_ids=b.physical_ids,sensor_budget=budget)
    result = core._predict_budget(b,b.fit,retained)
    return result.prediction_original, selected_ids, {key:result.diagnostics[key] for key in (
        "maximum_normalized_backward_error","maximum_conservative_forward_error_bound")}


def score_coordinate(loaded, budget, prediction, truth):
    b = loaded.binding; mask = loaded.mask; modules = _modules(); rows = b.complete_ranking[:budget]
    if truth.shape != prediction.shape or truth.shape != mask.shape or truth.dtype != np.float64:
        raise ValueError("raw scoring truth shape/dtype differs")
    model, reference = modules["matched"].matched_information_arrays(truth,prediction,mask,b.training_mean_original,rows)
    views = dict(all_network=np.arange(len(b.physical_ids)),fixed_sentinel=b.sentinel_rows,
        dynamic_unretained=b.complete_ranking[budget:])
    scores = {}
    for name, nodes in views.items():
        matched = modules["matched"].hourly_matched_score(truth,model,reference,mask,nodes)
        descriptive = modules["metrics"].service_metrics(truth,model,b.training_mean_original,node_indices=nodes,observation_mask=mask) if matched["target_observation_count"] else {}
        scores[name] = dict(matched,requested_target_count=int(mask[:,nodes].size),
            zero_observation_node_count=int((mask[:,nodes].sum(axis=0)==0).sum()),
            **{key:descriptive.get(key) for key in ("rmse_original","mae_original","worst_decile_rmse_original","worst_decile_mae_original")})
    residual = np.where(mask,model-truth,0.); ref_residual = np.where(mask,reference-truth,0.)
    count = mask.sum(axis=0,dtype=np.int64); sse = np.sum(residual**2,axis=0); ref_sse = np.sum(ref_residual**2,axis=0)
    sae = np.sum(np.abs(residual),axis=0)
    sites = [dict(physical_id=b.physical_ids[i].item(),observed_count=int(count[i]),
        rmse=float(np.sqrt(sse[i]/count[i])) if count[i] else None,mae=float(sae[i]/count[i]) if count[i] else None,
        sum_squared_error=float(sse[i]) if count[i] else None,matched_reference_sum_squared_error=float(ref_sse[i]) if count[i] else None,
        skill=float(1-sse[i]/ref_sse[i]) if count[i] and ref_sse[i] else None,
        skill_undefined_reason="no_observed_truth" if not count[i] else "zero_matched_reference_SSE" if not ref_sse[i] else None)
        for i in range(len(count))]
    return dict(case=b.case,budget=budget,unit=b.spec["unit"],selected_physical_ids=b.physical_ids[rows].tolist(),
        fixed_sentinel_physical_ids=b.physical_ids[b.sentinel_rows].tolist(),views=scores,sites=sites)


def _write_json(path, value, *, small=False):
    body = (json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
    if small and len(body)>32768: raise RuntimeError("complete exceeds32768B")
    with path.open("xb") as stream: stream.write(body)


def summary_views(views):
    # Full per-budget scores stay remote; these fields are derivable in the small summary.
    redundant = {"requested_target_count", "prediction_on_observed_count", "matched_reference_rmse_original"}
    return {name: {key: value for key, value in scores.items() if key not in redundant}
        for name, scores in views.items()}


def publish(case, *, task, node, resources):
    s = specification(case); directory = Path(s["output"]); directory.mkdir(parents=True,exist_ok=False)
    loaded = load_case(case); results = []
    for budget in s["budgets"]:
        own = directory / ("k%04d" % budget); own.mkdir()
        prediction, selected_ids, diagnostic = predict_coordinate(loaded,budget)
        with (own / "prediction_original.npy").open("xb") as stream: np.save(stream,prediction,allow_pickle=False)
        # The retained-input prediction has returned and is saved before truth is opened.
        truth = _array(loaded.sources,"truth",loaded.truth_artifacts)
        score = score_coordinate(loaded,budget,prediction,truth)
        _write_json(own / "score.json",score)
        results.append(dict(budget=budget,views=summary_views(score["views"]),numerical_diagnostics=diagnostic))
        print(json.dumps(dict(state="SERVICE_COORDINATE_PUBLISHED",case=case,budget=budget)),flush=True)
        del prediction, truth, score
    if [r["budget"] for r in results] != s["budgets"]: raise RuntimeError("case budget coverage differs")
    report = dict(schema=NAME,state=STATE,case=case,method="sample_lmmse",placement=s["placement"],
        scheduler_task_id=task,node=node,uid=1004,gid=1008,expected_budgets=s["budgets"],results=results,
        original_above_capacity_requests=s["above_capacity_requests"],validation_rows=s["rows"],N=s["N"],
        unit=s["unit"],validation_interval=[s["start"],s["stop"]],time_basis=s["time_basis"],
        candidate_capacity=s["candidate_capacity"],sentinel_count=s["sentinel_count"],fit_task=s["fit_task"],partition_task="t30932",
        output=s["output"],prediction_and_site_scores="kNNNN/prediction_original.npy and kNNNN/score.json; server_only",
        runtime=dict(python=sys.version.split()[0],numpy=np.__version__),start_resources=resources,
        raw_valid_truth_only=True,same_information_reference=True,five_placement_comparison=False,
        formal_inference_or_count_selection=False,training_or_ID_redraw=False,future_read=False,scientific_acceptance=False)
    _write_json(directory / "complete.json",report,small=True)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--case",choices=tuple(CASES),required=True)
    parser.add_argument("--write",action="store_true");args=parser.parse_args(argv)
    if not args.write: print(json.dumps(dict(state="PREPARED_NOT_EXECUTED",target=specification(args.case))));return 0
    _compute_node();task=os.environ.get("SCHEDULEURM_TASK_ID","");node=socket.gethostname().split(".",1)[0]
    if (json.loads(Path(SNAPSHOT/(NAME+".json")).read_text(encoding="utf-8"))!=binding_definition()
            or re.fullmatch(r"t\d+",task) is None or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN")
            or Path.cwd().resolve()!=Path(ROOT).resolve() or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+".py")).resolve()
            or Path(sys.executable).resolve()!=Path(PYTHON).resolve() or (sys.version.split()[0],np.__version__)!=("3.10.14","2.1.3")
            or any(os.environ.get(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
        raise RuntimeError("fixed Scheduleurm source/runtime/BLAS1 context required")
    memory=next(int(x.split()[1]) for x in Path("/proc/meminfo").read_text().splitlines() if x.startswith("MemAvailable:"))
    affinity=len(os.sched_getaffinity(0))
    if memory<MEMORY_BYTES//1024 or affinity<1: raise RuntimeError("case service requires1CPU and4GiB actual memory")
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,MEMORY_BYTES));load_math()
    report=publish(args.case,task=task,node=node,resources=dict(mem_available_kib=memory,affinity_cpu_count=affinity,virtual_limit_bytes=MEMORY_BYTES))
    print(json.dumps(dict(state=report["state"],complete=specification(args.case)["complete"])),flush=True);return 0


if __name__=="__main__": raise SystemExit(main())
