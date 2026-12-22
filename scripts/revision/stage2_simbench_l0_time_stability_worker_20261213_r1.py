"""Descriptive stability of the accepted SimBench L0 point contrasts.

The controller first binds the five original decisions. Only the accepted
validation window and saved prediction/score pairs are used on the node.
"""
import argparse
import importlib.util
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import stage2_simbench_l0_time_stability_20261213_r1 as analysis


NAME = "stage2_simbench_l0_time_stability_worker_20261213_r1"
CASE,GROUP = "simbench_l0","time_stability"
STATE = "SIMBENCH_DEGREE_SEGMENT_DIAGNOSTICS_PUBLISHED_PENDING_ACCEPTANCE"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT,OUTPUT = ROOT/"code_snapshots"/NAME,ROOT/"data"/NAME
PYTHON = ROOT.parent/"conda_envs/scomp-py310/bin/python"
NODES = tuple(f"node{i:03d}" for i in range(1,7))
RUNTIME = dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1")
RESOURCES = dict(cpu_cores=1,ram_mib=4096,timeout_seconds=3600)
SERVICE = "stage2_simbench_l0_retained_service_20261114_r1"
ORIGINALS = {
    "sentinel_complete":("stage2_simbench_l0_random_sentinel_ids_20261112_r1","t30949","node003",4653),
    "placement":("stage2_simbench_l0_placement_worker_20261213_r1","t46059","node001",38748),
    "primary":(SERVICE,"t30954","node002",26558),
    "degree":("stage2_simbench_l0_degree_worker_20261213_r1","t46071","node005",27203),
    "points":("stage2_simbench_l0_contrast_worker_20261213_r1","t46076","node001",9625)}
SOURCE = ROOT/"code_snapshots"/SERVICE/(SERVICE+".py")


def load_modules():
    path = Path(SOURCE)
    if path.resolve()!=path or path.stat().st_size!=16275:
        raise ValueError("original service source differs")
    spec = importlib.util.spec_from_file_location(SERVICE,path)
    service = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(service)
    return service


def source_inputs(service):
    if (service.NAME,service.ROOT,service.PYTHON,service.CASE,service.BUDGETS)!=(
            SERVICE,ROOT,PYTHON,CASE,analysis.BUDGETS):
        raise ValueError("wrong SimBench input declaration")
    old = service.source_inputs()
    files = {key:old[key] for key in ("training_manifest","validation_manifest","boundary_complete",
                                     "physical_ids","timestamps","truth")}
    files["service_source"] = dict(path=str(SOURCE),max_bytes=16275,existing_observed_size=16275)
    for role,(schema,_,_,n) in ORIGINALS.items():
        base = ROOT/"data"/schema/CASE
        filename = "placement_orders.json" if role=="placement" else "complete.json"
        files[role] = dict(path=str(base/filename),max_bytes=n,existing_observed_size=n)
        if role in ("primary","degree"):
            for k in analysis.BUDGETS:
                directory = base/f"k{k:04d}"
                files[f"{role}_{k}_score"] = dict(path=str(directory/"score.json"),max_bytes=1024**2)
                files[f"{role}_{k}_prediction"] = dict(path=str(directory/"prediction_original.npy"),
                                                       max_bytes=analysis.ROWS*analysis.N*8+512)
    return files


def bind_sources(service,training,validation,boundary,reports):
    if (training["schema"]!=service.BOUNDARY_NAME+"_training_graph_input"
            or training["manifest_sha256"]!=service.TRAINING_ID
            or (validation["schema"],validation["scale_id"],validation["manifest_sha256"],
                validation["training_graph_input_manifest_sha256"])!=(
                service.BOUNDARY_NAME+"_validation_visible","simbench_power_L0",service.VALIDATION_ID,service.TRAINING_ID)
            or validation["future_evaluation_permitted"] is not False
            or validation["future_observation_identity_included"] is not False
            or validation["validation_selection_permitted"] is not True
            or training["split"]!=validation["split"] or training["preprocessing"]!=validation["preprocessing"]
            or any(validation["preprocessing"][key]!=value for key,value in service.PREPROCESSING.items())
            or boundary["schema"]!=service.BOUNDARY_NAME+"_complete"
            or boundary["training_graph_input_manifest_sha256"]!=service.TRAINING_ID
            or boundary["complete_manifest_published_last"] is not True):
        raise ValueError("original validation window or voltage preprocessing differs")
    for key,(schema,task,node,_) in ORIGINALS.items():
        r = reports[key]
        if (r["schema"],r["scheduler_task_id"],r["node"],r["case"])!=(schema,task,node,CASE):
            raise ValueError("wrong original identity: "+key)
    for key in ("primary","degree"):
        r = reports[key]
        if (r["method"],r["fit_task"],r["partition_task"],r["unit"],r["expected_budgets"],
            r["validation_rows"],r["sampling_seconds"],r["validation_first_timestamp_us"],
            r["validation_last_timestamp_us"],r["time_basis"],r["future_read"])!=(
                "sample_lmmse","t30930","t30949","voltage_pu",analysis.BUDGETS,
                analysis.ROWS,900,analysis.FIRST,analysis.LAST,"original_simulated_calendar_no_timezone_conversion",False):
            raise ValueError("original voltage curve differs")
    degree,points = reports["degree"],reports["points"]
    if (degree["aliases"] or degree["new_predictions"]!=16
            or (degree["primary_task"],degree["placement_task"])!=("t30954","t46059")
            or (points["primary_task"],points["placement_task"],points["degree_task"])!=("t30954","t46059","t46071")
            or reports["placement"]["partition_task"]!="t30949"):
        raise ValueError("paired owners differ")


def records(service,files):
    """Memory map one pair at a time, always following the original arm order."""
    for k in analysis.BUDGETS:
        pair = []
        for arm in ("primary","degree"):
            pair.append(service._json(files,f"{arm}_{k}_score"))
            path = service._path(files,f"{arm}_{k}_prediction")
            pair.append(np.load(path,mmap_mode="r",allow_pickle=False))
        yield tuple(pair)


def run(service):
    files = source_inputs(service)
    for key,(_,_,_,size) in ORIGINALS.items():
        if service._path(files,key).stat().st_size!=size:
            raise ValueError("original size differs: "+key)
    training,validation,boundary = (service._json(files,key) for key in
                                    ("training_manifest","validation_manifest","boundary_complete"))
    reports = {key:service._json(files,key) for key in ORIGINALS}
    bind_sources(service,training,validation,boundary,reports)
    ids = service._array(files,"physical_ids",training["artifacts"])
    timestamps = service._array(files,"timestamps",validation["artifacts"])
    truth = service._array(files,"truth",validation["artifacts"])
    # The original service already verified the inverse transform; no need
    # to reopen model inputs. analyze separately checks all values are finite.
    if np.any(truth<=0):
        raise ValueError("original validation voltage must be positive")
    return analysis.analyze(timestamps,truth,ids,reports["sentinel_complete"],reports["placement"],
                            reports["primary"],reports["degree"],reports["points"],records(service,files))


def expected(task,node):
    if (node not in NODES or not re.fullmatch(r"t[0-9]+",task)
            or task=="t30930" or any(task==s[1] for s in ORIGINALS.values())):
        raise ValueError("new SimBench segment task and CPU node required")
    return dict(schema=NAME,state=STATE,case=CASE,group=GROUP,scheduler_task_id=task,node=node,
                uid=1004,gid=1008,output=str(OUTPUT/CASE),runtime=RUNTIME,
                sources={key:v[1] for key,v in ORIGINALS.items()},fit_task="t30930",method="sample_lmmse",
                validation_rows=analysis.ROWS,sampling_seconds=900,N=analysis.N,sentinel_count=analysis.FIXED,
                expected_budgets=analysis.BUDGETS,unit="p.u.^2",retrospective_descriptive_only=True,
                refit=False,new_predictions=False,budget_selected=False,paired_uncertainty_estimated=False,
                future_read=False,scientific_acceptance=False)


def check_counts(report):
    rows = report["contrasts"]
    if (report["metric"]!=analysis.METRIC or report["segment_rows"]!=[672]*5+[154]
            or [(r["budget"],r["view"]) for r in rows]!=[(k,v) for k in analysis.BUDGETS for v in analysis.VIEWS]):
        raise ValueError("incomplete time contrast coverage")
    for r in rows:
        values = r["weeks"]+[r["remainder"]]+r["omit"]
        if len(r["weeks"])!=5 or len(r["omit"])!=6 or not all(math.isfinite(x) for x in values):
            raise ValueError("missing segment or leave-one-out comparison")


def main():
    import resource
    import scipy
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--case",choices=[CASE],required=True)
    parser.add_argument("--write",action="store_true",required=True)
    parser.parse_args()
    fixed = expected(os.environ.get("SCHEDULEURM_TASK_ID",""),socket.gethostname().split(".",1)[0])
    directory = Path(fixed["output"])
    if (not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or (os.getuid(),os.getgid())!=(1004,1008)
            or Path.cwd().resolve()!=Path(ROOT) or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+".py"))
            or Path(analysis.__file__).resolve()!=Path(SNAPSHOT/(analysis.__name__+".py"))
            or dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__)!=RUNTIME
            or any(os.environ.get(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))
            or directory.exists()):
        raise RuntimeError("wrong context or occupied SimBench diagnostic output")
    available = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
    if available<4096*1024 or not os.sched_getaffinity(0):
        raise RuntimeError("insufficient CPU or memory")
    resource.setrlimit(resource.RLIMIT_AS,(4096*1024**2,)*2)
    started = time.monotonic()
    report = dict(fixed,**run(load_modules()))
    check_counts(report)
    report.update(elapsed_seconds=time.monotonic()-started,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    body = (json.dumps(report,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
    if len(body)>32768:
        raise ValueError("time contrasts exceed small report bound")
    directory.mkdir(parents=True,exist_ok=False)
    with (directory/"complete.json").open("xb") as out:
        out.write(body)
    print(json.dumps(dict(state=STATE,task_id=fixed["scheduler_task_id"],coordinates=len(report["contrasts"]))),flush=True)


if __name__=="__main__":
    main()
