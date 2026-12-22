"""Frozen remaining9/12 natural L5 coordinates, after each own accepted pilot."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import sys
import time

NAME="stage1_l5_tamu_neutral_remaining_20261028_r1"
ROOT=Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
ORIGINAL=ROOT/"code_snapshots/stage1_l5_missing_three_scales_20261020_r2"
PILOT_SOURCE=ROOT/"code_snapshots/stage1_l5_tamu_neutral_pilots_20261028_r1/stage1_l5_tamu_neutral_pilots_20261028_r1.py"
PYTHON=Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
PILOT_STATE="SCIENTIFICALLY_ACCEPTED_STATIC_L5_ALONE_PILOT_ONLY"
GROUPS={"tamu_load":(("best_l1_l4_plus_l5","L1+L2+L3+L4+L5"),("l2_plus_l5","L2+L5"),("l1_l2_plus_l5","L1+L2+L5")),
    "tamu_v2k":(("best_l1_l4_plus_l5","L1+L2+L3+L4+L5"),("best_l1_l4_plus_l5","L1+L3+L4+L5"),("l2_plus_l5","L2+L5"),("l1_l2_plus_l5","L1+L2+L5"))}


def import_file(name,path):
    spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def snapshot(case):return ROOT/"code_snapshots"/(NAME+"__"+case)


def coordinates(case):
    if case not in GROUPS:raise ValueError("only fixed remaining TAMU load/v2k coordinates supported")
    scale="tamu_load_N1125" if case=="tamu_load" else "tamu_voltage_N2000";rows=[]
    for role,subset in GROUPS[case]:
        for omega in (1,5,10):
            key=case+"__"+subset.replace("+","_")+"__w"+str(omega)
            rows.append(dict(case=case,scale_id=scale,role=role,subset=subset,omega=omega,key=key,output=(ROOT/"data"/(NAME+"__"+key)).as_posix()))
    return rows


def validate_pilot(config,loader):
    case=config["case"];item=config["cases"][case];proof=config["accepted_pilot"]
    exact=dict(state=PILOT_STATE,case=case,N=item["N"],T=item["T"],subset="L5",omega=1,original_core_runtime=loader.EXACT_CORE_RUNTIME,
        main="PASS",independent="PASS",scientific_acceptance=True)
    if (any(proof.get(key)!=value for key,value in exact.items()) or not re.fullmatch(r"t\d+",proof.get("task_id",""))
            or not isinstance(proof.get("original"),str) or not proof["original"].startswith("logs/")):
        raise RuntimeError("this case's actual main/independent L5-alone scientific acceptance required")
    if [row["target"] for row in config["targets"]]!=coordinates(case):raise RuntimeError("only this frozen remaining9/12 cohort is released")
    return proof


def execute(row,config,*,task,node,old,s1,l5,loader,np,scipy,pandas):
    target=row["target"];item=config["cases"][target["case"]];output=Path(target["output"]);output.mkdir();started=time.monotonic()
    cache=loader.load_case(item["neutral_directory"]);signal=np.asarray(cache["X"],dtype=np.float64)
    if signal.shape!=(item["T"],item["N"]) or not np.isfinite(signal).all():raise ValueError("original static signal axes/finiteness differ")
    signal=signal-signal.mean(axis=0,keepdims=True)
    temporal,metrics=l5.collapse_layer5(cache,"stable")
    layers=s1.layer_laplacians(cache);layers["L5"]=s1.sparse_normalized_laplacian(temporal)
    selected=[layers[name] for name in target["subset"].split("+")]
    operator,values,basis,complete,solver_call=old.decomposition(selected,cap=item["n_modes_max"],omega=target["omega"],s1=s1)
    quality=old.same_decomposition_quality(operator,values,basis,np=np)
    if not quality["finite"]:raise ValueError("new original L5 decomposition contains nonfinite arrays")
    energy,total=s1.spectral_energy_from_evecs(signal,basis,len(selected))
    ranks,resolved,captured=s1.projector_effective_bandwidths(values,energy,total,spectrum_complete=complete)
    results=[dict(epsilon=eps,r_super=int(ranks[eps]),k_star=float(ranks[eps]/len(selected)),rho=float(1-ranks[eps]/(item["N"]*len(selected))),
        resolved=bool(resolved[eps]),cap_hit=not bool(resolved[eps])) for eps in s1.EPSILONS]
    baselines=old.baseline_rows(ORIGINAL/item["snapshot_baseline"],item)
    report=dict(schema=NAME,state="STATIC_L5_REMAINING_NATURAL_SHARD_CANDIDATE_PUBLISHED",target=target,scheduler_task_id=task,node=node,uid=1004,gid=1008,
        scope=config["scope"],original_failed_task_id=row["original_failed_task_id"],original_failed_output_preserved=row["original_output"],
        original_native_reader_output_preserved=row["native_reader_output"],source_cache=item["cache"],source_neutral_directory=item["neutral_directory"],
        accepted_neutral=config["accepted_neutral"],accepted_pilot=config["accepted_pilot"],original_scientific_adapter=str(ORIGINAL/"stage1_l5_missing_three_scales_20261020_r2.py"),
        baseline_reference=str(ORIGINAL/item["snapshot_baseline"]),baseline_rows_reused_without_recomputation=baselines,N=item["N"],T=item["T"],
        subset_size=len(selected),n_modes_max=item["n_modes_max"],modes_returned=len(values),spectrum_complete=bool(complete),solver_call=solver_call,
        spectral_contract=s1.SPECTRAL_CONTRACT,captured_energy_fraction=float(captured),total_full_lifted_energy=float(total),results=results,
        layer5_metrics={key:float(value) if np.isfinite(value) else None for key,value in metrics.items()},quality=quality,elapsed_seconds=time.monotonic()-started,
        runtime=dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__,pandas=pandas.__version__),
        numerical_package_paths=dict(numpy=np.__file__,scipy=scipy.__file__),decomposition_count=1,epsilon_decompositions_shared=True,
        neutral_complete_load=True,original_pickle_read=False,pilot_recomputed=False,graph_refit=False,static_baseline_recomputed=False,new_hashes_computed=False,
        arrays_published=False,stage1b_or_stage2_science=False,source_cache_modified=False,neutral_source_modified=False,shared_environment_upgrade=False,
        other_case_released_by_this_entry=False,scientific_acceptance=False,global_count_promotion=False)
    text=json.dumps(report,sort_keys=True,allow_nan=False)
    if len(text.encode())>32768:raise RuntimeError("new natural L5 scalar report exceeds32KiB")
    with (output/"complete.json").open("x",encoding="utf-8") as stream:stream.write(text+"\n")
    return report


def run(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--case",choices=tuple(GROUPS),required=True);parser.add_argument("--key",required=True);parser.add_argument("--write",action="store_true");args=parser.parse_args(argv)
    if not args.write:return dict(state="REMAINING_NATURAL_L5_COORDINATE_PREPARED_NOT_EXECUTED",key=args.key),0
    node,task=socket.gethostname().split(".",1)[0],os.environ.get("SCHEDULEURM_TASK_ID","")
    if ((node not in ("node002","node003","node006")) or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r"t\d+",task)
            or not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or Path(sys.executable).resolve()!=PYTHON.resolve() or Path.cwd().resolve()!=ROOT.resolve()
            or Path(__file__).resolve()!=(snapshot(args.case)/(NAME+".py")).resolve()
            or any(os.environ.get(name)!="2" for name in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
        raise RuntimeError("fixed original runtime/two-CPU scheduled natural L5 context required")
    config=json.loads((snapshot(args.case)/(NAME+".json")).read_text())
    if config.get("schema")!=NAME or config.get("case")!=args.case or config.get("original_snapshot")!=str(ORIGINAL):raise RuntimeError("fixed case-only natural L5 work order required")
    matches=[row for row in config["targets"] if row["target"]["key"]==args.key]
    if len(matches)!=1 or matches[0]["target"] not in coordinates(args.case):raise RuntimeError("only a fixed uncomputed natural coordinate may execute")
    available=next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemAvailable:"))
    if len(os.sched_getaffinity(0))<2 or available<8388608:raise RuntimeError("original2CPU/8GiB natural shard admission held")
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(8589934592,8589934592))
    helpers=import_file("unchanged_accepted_neutral_pilot_helpers",PILOT_SOURCE)
    loader=import_file("accepted_tamu_neutral_loader",helpers.LOADER);loader.original_runtime();helpers.conversion_binding(config,loader);validate_pilot(config,loader)
    sys.path.insert(0,str(ORIGINAL))
    import numpy as np
    import scipy
    import pandas
    from scripts.revision import stage1_fullscale_sweep as s1
    from scripts.revision import stage1_l5_ablation as l5
    old=import_file("unchanged_original_static_l5_adapter",ORIGINAL/"stage1_l5_missing_three_scales_20261020_r2.py")
    for name,module in (("numpy",np),("scipy",scipy)):
        if Path(module.__file__).resolve()!=Path(config["original_numerical_paths"][node][name]).resolve():raise RuntimeError("original numerical package path changed")
    for module,relative in ((s1,"scripts/revision/stage1_fullscale_sweep.py"),(l5,"scripts/revision/stage1_l5_ablation.py")):
        if Path(module.__file__).resolve()!=(ORIGINAL/relative).resolve():raise RuntimeError("original installed L5 mathematical source differs")
    return execute(matches[0],config,task=task,node=node,old=old,s1=s1,l5=l5,loader=loader,np=np,scipy=scipy,pandas=pandas),0


if __name__=="__main__":
    report,code=run();print(json.dumps(report,sort_keys=True,allow_nan=False),flush=True);raise SystemExit(code)
