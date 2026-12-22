"""EPA L2 first fault pilot and L1 training-only global ownership plan.

The accepted L1 pilot is a source, never an execution target. The owner plan
retains every nominal scenario and all99 random weights while assigning each
exact case/budget/decoder/physical-failure set to one computation.
"""
from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time
from types import SimpleNamespace

import numpy as np

NAME = "stage2_epa_persistent_fault_panel_20261125_r2"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
SNAPSHOT, OUTPUT = ROOT / "code_snapshots" / NAME, ROOT / "data" / NAME
PILOT_NAME = "stage2_epa_persistent_fault_pilot_20261125_r1"
PILOT_SOURCE = ROOT / "code_snapshots" / PILOT_NAME / (PILOT_NAME + ".py")
PILOT_OUTPUT = ROOT / "data" / PILOT_NAME / "L1__full_training/k0063"
SERVICE_SNAPSHOT = ROOT / "code_snapshots/stage2_epa_88101_validation_service_20261109_r1"
NORMAL_NAME = "stage2_epa_88101_validation_daily_statistics_20261110_r2"
NORMAL = ROOT / "data" / NORMAL_NAME / "two_cases"
L2_CALIBRATION_NAME = "stage2_epa_88101_l2_lazy_tikhonov_calibration_20261108_r1"
L2_CALIBRATION = ROOT / "data" / L2_CALIBRATION_NAME / "L2__full_training/k272/complete.json"
METHODS, VIEWS = ("sample_lmmse", "tikhonov"), ("all_network", "fixed_sentinel")
PERCENTS = (5, 10, 20, 30)
NODES = tuple("node%03d" % i for i in range(1, 7))
MEMORY_BYTES = 4 * 1024**3
ACTIONS = ("l2_pilot", "l1_plan")
CASES = {
    "L1__full_training": dict(N=76, K=63, sentinel_count=13, case_code=601,
        budgets=[2,4,8,11,15,23,32,38,47,53,63]),
    "L2__full_training": dict(N=312, K=272, sentinel_count=40, case_code=602,
        budgets=[6,16,31,47,62,94,136,156,204,218,272]),
}
BLOCKS = {"base": [0]} | {"random%02d_%02d" % (start, min(start+10,98)):
    list(range(start,min(start+10,98)+1)) for start in range(1,99,11)}
PILOT_STATE = "L2_PERSISTENT_FAULT_PILOT_PUBLISHED_NOT_ACCEPTED_OR_INFERRED"
PLAN_STATE = "L1_TRAINING_ID_FAULT_OWNERSHIP_PLAN_PUBLISHED_NOT_SCORED"


def specification(action, block=None):
    if action not in ACTIONS or block is not None:
        raise ValueError("only the new L2 pilot and L1 owner plan are released")
    case = "L2__full_training" if action == "l2_pilot" else "L1__full_training"
    output = OUTPUT / case / ("pilot_k0272" if action == "l2_pilot" else "owner_plan")
    expected = dict(schema=NAME, action=action, case=case, future_read=False,
        remaining_blocks_released=False)
    if action == "l2_pilot":
        expected.update(state=PILOT_STATE, original_budget=272, scenarios=8, coordinates=16,
            daily_columns=32, fixed_sentinel_count=40, original_calibration_task="t30766",
            normal_daily_task="t30919", normal_prediction_recomputed=False,
            truth_counts_exactly_equal_to_original_daily=True, training_or_lambda_refit=False,
            formal_inference_or_selection=False)
    else:
        expected.update(state=PLAN_STATE, random_replicates=99, nominal_fault_coordinates=8800,
            normal_reference_coordinates=22, training_assets_only=True,
            validation_payload_read=False, prediction_or_scoring_performed=False,
            accepted_pilot_task="t38209", accepted_pilot_recomputed=False,
            exact_owner_key="case,original_budget,method,sorted_failed_physical_IDs")
    return dict(action=action, case=case, output=output.as_posix(), complete=(output/"complete.json").as_posix(),
        resources=dict(cpu_cores=1,ram_mib=4096,timeout_seconds=14400 if action=="l2_pilot" else 3600),
        expected_complete=expected)


def definition():
    return dict(schema=NAME, authority="logs/stage2_epa_persistent_fault_panel_20261125_r2_human_authority.json",
        original_protocol="configs/stage2_epa_service_fault_protocol_20261125_r1.json",
        root=ROOT.as_posix(),python=PYTHON.as_posix(),snapshot=SNAPSHOT.as_posix(),output=OUTPUT.as_posix(),
        actions={action:specification(action) for action in ACTIONS}, cases=CASES,
        methods=list(METHODS),views=list(VIEWS),nominal_positive_percents=list(PERCENTS),
        random_replicates=99,seed_sequence="[20261125,case_code,replicate_id]",
        random_priority="PCG64 permutation of all original candidates sorted by physical ID, then restrict to retained prefix",
        leverage_priority="descending training U_K row-square sum over all candidates; physical-ID tie order; then restrict",
        duration="fixed failed sites for all8760 validation2022 hours",
        original_pilot_source=PILOT_SOURCE.as_posix(),original_L1_pilot=PILOT_OUTPUT.as_posix(),
        L2_original_calibration=L2_CALIBRATION.as_posix(),L2_original_calibration_task="t30766",
        L2_original_k272_lambda=0.0001,L2_failed_counts=[14,28,55,82],
        owner_key="case,original_budget,method,sorted_failed_physical_IDs",
        L1_blocks=BLOCKS,L1_block_execution_released=False,
        ownership_order="accepted L1 pilot owners first; base(random00 and leverage); random01..98 ascending",
        nominal_weight="Each random replicate retains weight1/99 per nominal budget/rate/method even if its owner is shared",
        alias_policy="direct owner only; no cross-budget or cross-method alias; no mean of shard RMSE",
        owner_plan_input_scope="fixed training physical IDs, ranking and basis; accepted pilot small identity metadata; no training observations or validation payload",
        execution=dict(allowed_nodes=list(NODES),blas_threads=1,virtual_limit_bytes=MEMORY_BYTES,max_auto_retry=0,result_sync=False),
        future_read=False,normal_prediction_recomputed=False,business_certification=False,
        inference_or_count_selection=False)


def modules(*, production=False):
    if production:
        spec=importlib.util.spec_from_file_location(PILOT_NAME,PILOT_SOURCE.as_posix())
        pilot=importlib.util.module_from_spec(spec);sys.modules[spec.name]=pilot;spec.loader.exec_module(pilot)
    else:
        sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
        pilot=importlib.import_module("scripts.revision."+PILOT_NAME)
    result=pilot.modules(production=production)
    result["pilot"]=pilot
    return result


def source_bindings_expected():
    names=dict(files="stage2_epa_88101_service_file_binding_20261109_r1",
        service="stage2_epa_88101_retained_prediction_service_20261108_r1",
        scoring="stage2_epa_guideline_scoring_20261109_r1")
    result={role:(SERVICE_SNAPSHOT/"scripts/revision"/(name+".py")).as_posix() for role,name in names.items()}
    daily="stage2_epa_matched_placement_scoring_20261115_r1"
    result.update(daily=(ROOT/"code_snapshots"/daily/(daily+".py")).as_posix(),
        fault=(ROOT/"code_snapshots"/PILOT_NAME/"stage2_epa_persistent_fault_inputs_20261125_r1.py").as_posix(),
        pilot=PILOT_SOURCE.as_posix())
    return result


def source_inputs(action,block=None,*,files=None):
    spec=specification(action,block)
    source=(modules()["files"] if files is None else files).source_inputs(spec["case"])
    if action=="l1_plan":
        source={k:source[k] for k in ("accepted_ID_metadata","fit_ids","graph_ids","ranking","full_basis","graph_complete")}
        source["pilot_manifest"]=dict(path=(PILOT_OUTPUT/"fault_manifest.json").as_posix(),max_bytes=32768)
        source["pilot_complete"]=dict(path=(PILOT_OUTPUT/"complete.json").as_posix(),max_bytes=32768)
    else:
        source["calibration_complete"]=dict(path=L2_CALIBRATION.as_posix(),max_bytes=32768)
        source["normal_complete"]=dict(path=(NORMAL/"complete.json").as_posix(),max_bytes=32768)
        for key in ("model_sse","matched_reference_sse","valid_count","day_start_us"):
            source["normal_"+key]=dict(path=(NORMAL/(key+".npy")).as_posix(),max_bytes=300000)
    source["accepted_pilot_source"]=dict(path=PILOT_SOURCE.as_posix(),max_bytes=32768)
    return source


def priorities(binding, replicate_ids):
    """One full-candidate priority per replicate; never budget-specific draws."""
    item=CASES[binding.case];candidates=binding.complete_ranking[:item["K"]]
    ids=binding.physical_ids
    canonical=candidates[np.argsort(ids[candidates],kind="stable")]
    leverage=np.sum(binding.stage1_low_frequency_basis**2,axis=1)
    if not np.isfinite(leverage).all():raise ValueError("nonfinite training leverage")
    result={"leverage":candidates[np.lexsort((ids[candidates],-leverage[candidates]))]}
    for rep in replicate_ids:
        rng=np.random.Generator(np.random.PCG64(np.random.SeedSequence([20261125,item["case_code"],rep])))
        result["random%02d"%rep]=rng.permutation(canonical)
    return result


def scenario(binding, priority, budget, percent, fault):
    design=fault.persistent_fault_design(binding.complete_ranking[:budget],priority,percent)
    failed=design["failed_rows"]
    return dict(failed_rows=failed.tolist(),failed_physical_ids=sorted(binding.physical_ids[failed].tolist()),
        failed_count=len(failed),realized_fraction=len(failed)/budget,
        surviving_retained_rows=design["surviving_retained_rows"].tolist())


def coordinate(case,budget,family,rep,percent,method):
    return "%s/k%04d/%s/p%d/%s"%(case,budget,"leverage" if family=="leverage" else "random%02d"%rep,percent,method)


def make_owner_plan(binding,pilot_manifest,pilot_complete,math):
    case=binding.case;item=CASES[case]
    if case!="L1__full_training":raise ValueError("only L1 panel planning is released")
    # This is a new reuse-identity join, not a rerun of accepted numerical science.
    if pilot_manifest!=math["pilot"].fault_manifest(binding,math["fault"]):
        raise ValueError("new full-candidate priorities do not reproduce the accepted pilot failure IDs")
    if (pilot_complete.get("schema"),pilot_complete.get("scheduler_task_id"),pilot_complete.get("case"),
        pilot_complete.get("original_budget"),pilot_complete.get("coordinates"))!=(PILOT_NAME,"t38209",case,63,16):
        raise ValueError("accepted original L1 pilot metadata differs")
    priority=priorities(binding,range(99));owners={};identity_to_owner={};ledger=[]
    def identity(k,method,failed_ids):return (case,k,method,tuple(failed_ids))
    # Seed every actual accepted pilot owner before choosing any new owner.
    for row in pilot_complete["records"]:
        own=next(s for s in pilot_manifest["scenarios"] if s["scenario_id"]==row["scenario"])
        fam="leverage" if own["family"]=="highest_training_leverage" else "random"
        key=coordinate(case,63,fam,0,own["nominal_percent"],row["method"])
        failed_ids=sorted(own["failed_physical_ids"])
        ident=identity(63,row["method"],failed_ids)
        if row["status"]!="computed" or row["owner_key"]!=row["coordinate_key"] or ident in identity_to_owner:
            raise ValueError("accepted pilot has a different direct-owner layout")
        identity_to_owner[ident]=key
        owners[key]=dict(owner_key=key,case=case,original_budget=63,method=row["method"],failed_physical_ids=failed_ids,
            failed_rows=own["failed_rows"],owner_block="accepted_l1_pilot",source_directory=PILOT_OUTPUT.as_posix(),
            daily_columns=row["daily_columns"],original_task="t38209")
    for block,reps in BLOCKS.items():
        groups=[("random",rep,priority["random%02d"%rep]) for rep in reps]
        if block=="base":groups.append(("leverage",None,priority["leverage"]))
        for family,rep,order in groups:
            for budget in item["budgets"]:
                for percent in PERCENTS:
                    fault=scenario(binding,order,budget,percent,math["fault"])
                    for method in METHODS:
                        key=coordinate(case,budget,family,rep,percent,method)
                        ident=identity(budget,method,fault["failed_physical_ids"])
                        if ident not in identity_to_owner:
                            identity_to_owner[ident]=key
                            owners[key]=dict(owner_key=key,case=case,original_budget=budget,method=method,
                                failed_physical_ids=fault["failed_physical_ids"],failed_rows=fault["failed_rows"],
                                owner_block=block,source_directory=(OUTPUT/case/"blocks"/block).as_posix(),daily_columns=None)
                        owner=identity_to_owner[ident]
                        ledger.append(dict(coordinate_key=key,case=case,original_budget=budget,method=method,
                            family=family,replicate=rep,nominal_percent=percent,failed_count=fault["failed_count"],
                            realized_fraction=fault["realized_fraction"],block=block,owner_key=owner,
                            weight_numerator=1,weight_denominator=99 if family=="random" else 1))
    if len(ledger)!=8800 or len({r["coordinate_key"] for r in ledger})!=8800:
        raise ValueError("full nominal fault panel differs from8800 coordinates")
    # Owners store direct results; later aliases never point to another alias.
    for row in ledger:
        owner=owners[row["owner_key"]]
        if (owner["case"],owner["original_budget"],owner["method"])!=(case,row["original_budget"],row["method"]):
            raise ValueError("cross-case/budget/decoder reuse is forbidden")
    blocks={}
    for block,reps in BLOCKS.items():
        rows=[r for r in ledger if r["block"]==block]
        own=[v for v in owners.values() if v["owner_block"]==block]
        blocks[block]=dict(random_replicates=reps,nominal_coordinates=len(rows),new_owner_coordinates=len(own),
            referenced_owner_blocks=sorted({owners[r["owner_key"]]["owner_block"] for r in rows}),
            owner_keys=[v["owner_key"] for v in own],nominal_coordinate_keys=[r["coordinate_key"] for r in rows])
    return dict(schema=NAME,case=case,physical_ids=binding.physical_ids.tolist(),
        complete_training_ranking=binding.complete_ranking.tolist(),fixed_sentinel_rows=binding.sentinel_rows.tolist(),
        full_candidate_priorities={k:v.tolist() for k,v in priority.items()},owners=owners,ledger=ledger,blocks=blocks,
        normal_references=[dict(case=case,original_budget=k,method=m,source_task="t30919",source_directory=NORMAL.as_posix())
            for k in item["budgets"] for m in METHODS],
        all_random_replicates_retained=99,validation_errors_used_to_choose_owners=False,
        peer_results_needed_to_compute_own_rows=False,all_owner_results_required_for_final_merge=True,future_read=False)


def load_plan_binding(math,sources):
    files=math["files"];files._compute_node();case="L1__full_training";item=CASES[case]
    ids=np.load(files._path(sources,"fit_ids"),mmap_mode="r",allow_pickle=False)
    graph_ids=np.load(files._path(sources,"graph_ids"),mmap_mode="r",allow_pickle=False)
    rank=math["service"].identity.bind_IDs(case,files._json(sources,"accepted_ID_metadata"),ids,np=np)
    saved_rank=np.load(files._path(sources,"ranking"),mmap_mode="r",allow_pickle=False)
    graph=files._json(sources,"graph_complete")
    if graph.get("scheduler_task_id")!="t26934" or not np.array_equal(ids,graph_ids) or not np.array_equal(rank,saved_rank):
        raise ValueError("accepted training graph/ranking/physical axis differs")
    basis=files._array(sources,"full_basis",graph["artifacts"],"node_basis.npy",(item["N"],item["N"]),"float64")
    return SimpleNamespace(case=case,K_op=item["K"],physical_ids=ids,complete_ranking=rank,
        sentinel_rows=rank[item["K"]:],stage1_low_frequency_basis=basis[:,:item["K"]])


def run_plan(*,task,node,math,runtime,directory):
    started=time.monotonic();sources=source_inputs("l1_plan",files=math["files"])
    binding=load_plan_binding(math,sources)
    plan=make_owner_plan(binding,math["pilot"].read_json(sources["pilot_manifest"]["path"]),
        math["pilot"].read_json(sources["pilot_complete"]["path"]),math)
    math["pilot"]._write_json(directory/"owner_plan.json",plan)
    blocks={k:{name:v[name] for name in ("random_replicates","nominal_coordinates","new_owner_coordinates","referenced_owner_blocks")}
        for k,v in plan["blocks"].items()}
    report=dict(specification("l1_plan")["expected_complete"],scheduler_task_id=task,node=node,uid=1004,gid=1008,
        runtime=runtime,elapsed_seconds=time.monotonic()-started,blocks=blocks,
        unique_owner_coordinates=len(plan["owners"]),accepted_pilot_owner_coordinates=16,
        new_owner_coordinates=len(plan["owners"])-16,
        logical_alias_coordinates=8800-len(plan["owners"]),
        owner_plan_bytes=(directory/"owner_plan.json").stat().st_size,
        full_candidate_priority_count=100,all_random_weights_preserved=True,
        cross_budget_aliases=0,cross_method_aliases=0,indirect_aliases=0,
        peer_results_needed_to_compute_own_rows=False,all_owner_results_required_for_final_merge=True)
    math["pilot"]._write_json(directory/"complete.json",report,limit=32768)
    return report


def bind_l2_references(calibration,normal,service):
    if (calibration.get("schema"),calibration.get("state"),calibration.get("scheduler_task_id"),calibration.get("case"),
        calibration.get("shard"),calibration.get("validation_2022_or_future_read"))!=(L2_CALIBRATION_NAME,
        "TRAIN_ONLY_L2_TIKHONOV_SHARD_PUBLISHED_PENDING_COMPLETE_SIX_SHARD_JOIN","t30766","L2__full_training","k272",False):
        raise ValueError("accepted L2 original k272 calibration differs")
    if calibration.get("selected_lambda_by_budget")!=[dict(budget=272,selected_lambda=.0001)] or service.SELECTED_LAMBDAS["L2__full_training"][272]!=.0001:
        raise ValueError("original L2 nominal-budget lambda differs")
    if (normal.get("schema"),normal.get("scheduler_task_id"),normal.get("state"),normal.get("future_read"))!=(NORMAL_NAME,"t30919",
        "DAILY_VALIDATION_SUFFICIENT_STATISTICS_PUBLISHED_NOT_INFERENCE",False):raise ValueError("accepted normal daily source differs")
    columns={}
    for method in METHODS:
        for view in VIEWS:
            found=[r for r in normal["ledger_rows"] if r[:4]==["L2__full_training",method,272,view]]
            if len(found)!=1 or found[0][4]!="available" or type(found[0][5]) is not int:raise ValueError("L2 normal coordinate missing")
            columns[(method,view)]=found[0][5]
    if len(set(columns.values()))!=4:raise ValueError("L2 normal source columns duplicated")
    return columns


def l2_manifest(binding,math):
    if (binding.case,len(binding.physical_ids),binding.K_op,len(binding.sentinel_rows))!=("L2__full_training",312,272,40):
        raise ValueError("original L2 axis or retained/sentinel partition differs")
    orders=priorities(binding,[0]);rows=[]
    for family,order in orders.items():
        for percent in PERCENTS:
            rows.append(dict(scenario_id=family+"/p%d"%percent,family=family,nominal_percent=percent,
                **scenario(binding,order,272,percent,math["fault"])))
    return dict(case=binding.case,original_budget=272,original_physical_ids=binding.physical_ids.tolist(),
        fixed_sentinel_rows=binding.sentinel_rows.tolist(),priorities={k:v.tolist() for k,v in orders.items()},
        random_seed_sequence=[20261125,602,0],scenarios=rows,validation_errors_used=False,future_read=False)


def evaluate_l2(loaded,manifest,normal_arrays,normal_columns,truth_loader,math):
    columns=[];records=[];values=[];scores={};cache={};truth=None
    for scenario_row in manifest["scenarios"]:
        available=math["fault"].persistent_input_availability(loaded.raw_mask,scenario_row["failed_rows"])
        retained=math["service"].retain_inputs(loaded.binding,sensor_budget=272,model_input_z=loaded.model_input_z,
            raw_mask=available,physical_ids=loaded.physical_ids,timestamps_us=loaded.timestamps_us)
        for method in METHODS:
            key=scenario_row["scenario_id"]+"/"+method
            identity=(method,tuple(scenario_row["failed_physical_ids"]))
            if identity in cache:
                owner,arrays,totals,diagnostics=cache[identity];status="exact_failed_set_alias"
            else:
                predicted=math["service"].predict_retained(loaded.binding,retained,method=method)
                if not np.array_equal(predicted.selected_observation_mask,available[:,loaded.binding.complete_ranking[:272]]):
                    raise ValueError("L2 failed input mask differs")
                if truth is None:truth=truth_loader()
                arrays,totals,site_scores=math["pilot"].score_fault(loaded,predicted.prediction_original,truth,
                    scenario_row["surviving_retained_rows"],math)
                diagnostics={k:v for k,v in predicted.diagnostics.items() if k!="blocks"}
                if "blocks" in predicted.diagnostics:diagnostics["block_count"]=len(predicted.diagnostics["blocks"])
                site_scores["numerical_diagnostics"]=predicted.diagnostics;scores[key]=site_scores
                owner=key;cache[identity]=(owner,arrays,totals,diagnostics);status="computed"
            first=len(columns)
            for j,view in enumerate(VIEWS):
                normal_column=normal_columns[(method,view)]
                if not np.array_equal(arrays["valid_count"][:,j],normal_arrays["valid_count"][:,normal_column]):
                    raise ValueError("fault changed original L2 daily truth counts")
                columns.append(dict(column=len(columns),case=loaded.case,original_budget=272,scenario=scenario_row["scenario_id"],
                    method=method,view=view,owner_key=owner,normal_daily_column=normal_column,failed_count=scenario_row["failed_count"]))
                values.append({k:v[:,j] for k,v in arrays.items()})
            records.append(dict(coordinate_key=key,status=status,owner_key=owner,method=method,scenario=scenario_row["scenario_id"],
                failed_count=scenario_row["failed_count"],daily_columns=[first,first+1],totals=totals,diagnostics=diagnostics))
    if len(records)!=16 or len(columns)!=32:raise ValueError("L2 first-pilot coverage differs")
    arrays={name:np.column_stack([v[name] for v in values]) for name in ("model_sse","matched_reference_sse","valid_count")}
    arrays["fault_minus_normal_sse"]=arrays["model_sse"]-np.column_stack([normal_arrays["model_sse"][:,r["normal_daily_column"]] for r in columns])
    arrays["day_start_us"]=normal_arrays["day_start_us"].copy()
    return arrays,columns,records,scores


def run_l2(*,task,node,math,runtime,directory):
    import resource
    started=time.monotonic();normal=math["pilot"].read_json(NORMAL/"complete.json")
    columns=bind_l2_references(math["pilot"].read_json(L2_CALIBRATION),normal,math["service"])
    normal_arrays={}
    for key in ("model_sse","matched_reference_sse","valid_count","day_start_us"):
        path=Path((NORMAL/(key+".npy")).as_posix())
        if path.stat().st_size>300000:raise ValueError("normal daily source exceeds original bound")
        value=np.load(path,mmap_mode="r",allow_pickle=False);declaration=normal["artifacts"][path.name]
        if list(value.shape)!=declaration["shape"] or str(value.dtype)!=declaration["dtype"]:raise ValueError("normal artifact differs")
        normal_arrays[key]=value
    if normal_arrays["model_sse"].shape!=(365,88) or not np.array_equal(normal_arrays["day_start_us"],math["daily"].DAY_START_US):
        raise ValueError("original daily source calendar differs")
    loaded=math["files"].load_case("L2__full_training");manifest=l2_manifest(loaded.binding,math)
    math["pilot"]._write_json(directory/"fault_manifest.json",manifest)
    def truth_loader():return math["files"]._array(loaded.sources,"raw_truth",loaded.raw_truth_record,
        "validation_pm25.npy",(8760,312),"float64")
    arrays,columns,records,scores=evaluate_l2(loaded,manifest,normal_arrays,columns,truth_loader,math)
    artifacts={}
    for key,value in arrays.items():
        with (directory/(key+".npy")).open("xb") as stream:np.save(stream,value,allow_pickle=False)
        artifacts[key+".npy"]=dict(shape=list(value.shape),dtype=str(value.dtype))
    math["pilot"]._write_json(directory/"columns.json",columns)
    math["pilot"]._write_json(directory/"point_scores.json",scores)
    report=dict(specification("l2_pilot")["expected_complete"],scheduler_task_id=task,node=node,uid=1004,gid=1008,
        runtime=runtime,artifacts=artifacts,records=records,elapsed_seconds=time.monotonic()-started,
        worker_peak_rss_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    math["pilot"]._write_json(directory/"complete.json",report,limit=32768)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--action",choices=ACTIONS,required=True)
    parser.add_argument("--write",action="store_true");args=parser.parse_args(argv);spec=specification(args.action)
    if not args.write:
        print(json.dumps(dict(state="PREPARED_NOT_EXECUTED",binding=definition(),specification=spec)));return 0
    import resource
    node=socket.gethostname().split(".",1)[0];task=os.environ.get("SCHEDULEURM_TASK_ID","")
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r"t\d+",task)
        or Path.cwd()!=Path(ROOT.as_posix()) or Path(sys.executable).resolve()!=Path(PYTHON.as_posix()).resolve()
        or Path(__file__).resolve()!=Path((SNAPSHOT/(NAME+".py")).as_posix()).resolve()
        or any(os.environ.get(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
        raise RuntimeError("fixed EPA new worker/node/account/runtime differs")
    config=json.loads(Path((SNAPSHOT/(NAME+".json")).as_posix()).read_text(encoding="utf-8"))
    if config!=definition():raise RuntimeError("new installed EPA scope differs")
    _,hard=resource.getrlimit(resource.RLIMIT_AS);resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,hard))
    math=modules(production=True)
    import scipy
    if (sys.version.split()[0],np.__version__,scipy.__version__)!=("3.10.14","2.1.3","1.13.1"):
        raise RuntimeError("original accepted numerical environment differs")
    directory=Path(spec["output"]);directory.mkdir(parents=True,exist_ok=False)
    runtime=dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__,virtual_limit_bytes=MEMORY_BYTES,
        imported_sources={k:m.__file__ for k,m in math.items()})
    report=(run_l2 if args.action=="l2_pilot" else run_plan)(task=task,node=node,math=math,runtime=runtime,directory=directory)
    print(json.dumps(dict(state=report["state"],action=args.action,complete=spec["complete"])));return 0


if __name__=="__main__":raise SystemExit(main())
