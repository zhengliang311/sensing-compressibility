"""Read only the 32 accepted SimBench score JSONs and five identity/point records.

The controller binds original acceptances through t46110. The earlier
segment contrasts are not inputs to this retrospective bus decomposition.
"""
import argparse
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import stage2_simbench_l0_bus_contribution_20261213_r1 as analysis


NAME = "stage2_simbench_l0_bus_contribution_worker_20261213_r1"
CASE,GROUP = "simbench_l0","bus_contribution"
STATE = "SIMBENCH_POSITION_BUS_CONTRIBUTIONS_PENDING_ACCEPTANCE"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT,OUTPUT = ROOT/"code_snapshots"/NAME,ROOT/"data"/NAME
PYTHON = ROOT.parent/"conda_envs/scomp-py310/bin/python"
NODES = tuple(f"node{i:03d}" for i in range(1,7))
RUNTIME = dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1")
RESOURCES = dict(cpu_cores=1,ram_mib=4096,timeout_seconds=3600)
ORIGINALS = {
    "partition":("stage2_simbench_l0_random_sentinel_ids_20261112_r1","t30949","node003",4653),
    "placement":("stage2_simbench_l0_placement_worker_20261213_r1","t46059","node001",38748),
    "primary":("stage2_simbench_l0_retained_service_20261114_r1","t30954","node002",26558),
    "degree":("stage2_simbench_l0_degree_worker_20261213_r1","t46071","node005",27203),
    "points":("stage2_simbench_l0_contrast_worker_20261213_r1","t46076","node001",9625)}


def source_inputs():
    files = {}
    for key,(schema,_,_,n) in ORIGINALS.items():
        base = ROOT/"data"/schema/CASE
        path = base/("placement_orders.json" if key=="placement" else "complete.json")
        files[key] = dict(path=str(path),max_bytes=n,existing_observed_size=n)
        if key in ("primary","degree"):
            for k in analysis.BUDGETS:
                files[f"{key}_{k}_score"] = dict(path=str(base/f"k{k:04d}"/"score.json"),max_bytes=1024**2)
    return files


def bind_sources(reports):
    for key,(schema,task,node,_) in ORIGINALS.items():
        r = reports[key]
        if (r["schema"],r["scheduler_task_id"],r["node"],r["case"])!=(schema,task,node,CASE):
            raise ValueError("wrong bus contribution source: "+key)
    for key in ("primary","degree"):
        r = reports[key]
        if (r["method"],r["fit_task"],r["partition_task"],r["unit"],r["expected_budgets"],r["validation_rows"],
            r["sampling_seconds"],r["validation_first_timestamp_us"],r["validation_last_timestamp_us"],
            r["time_basis"],r["same_information_reference"],r["future_read"])!=(
                "sample_lmmse","t30930","t30949","voltage_pu",analysis.BUDGETS,analysis.ROWS,900,
                1470580200000000,1473741900000000,"original_simulated_calendar_no_timezone_conversion",True,False):
            raise ValueError("original paired voltage curves required")
    d,p = reports["degree"],reports["points"]
    if (d["aliases"] or d["new_predictions"]!=16 or reports["placement"]["partition_task"]!="t30949"
            or (d["primary_task"],d["placement_task"])!=("t30954","t46059")
            or (p["primary_task"],p["placement_task"],p["degree_task"])!=("t30954","t46059","t46071")):
        raise ValueError("original degree placement or point ownership differs")


def compute():
    files = source_inputs()
    def read(role):
        spec = files[role]
        with Path(spec["path"]).open("rb") as f:
            raw = f.read(spec["max_bytes"]+1)
        if not 0<len(raw)<=spec["max_bytes"] or len(raw)!=spec.get("existing_observed_size",len(raw)):
            raise ValueError("missing or wrong-sized original JSON: "+role)
        return json.loads(raw)
    reports = {role:read(role) for role in ORIGINALS}
    bind_sources(reports)
    records = ((read(f"primary_{k}_score"),read(f"degree_{k}_score")) for k in analysis.BUDGETS)
    return analysis.analyze(**reports,records=records)


def expected(task,node):
    if (node not in NODES or not re.fullmatch(r"t[0-9]+",task) or task in ("t30930","t46110")
            or any(task==s[1] for s in ORIGINALS.values())):
        raise ValueError("new SimBench bus diagnostic task and CPU node required")
    return dict(schema=NAME,state=STATE,case=CASE,group=GROUP,scheduler_task_id=task,node=node,
                uid=1004,gid=1008,output=str(OUTPUT/CASE),runtime=RUNTIME,method="sample_lmmse",
                sources={key:v[1] for key,v in ORIGINALS.items()},fit_task="t30930",time_evidence_task="t46110",
                validation_rows=analysis.ROWS,N=analysis.N,sentinel_count=analysis.FIXED,
                expected_budgets=analysis.BUDGETS,mse_unit="p.u.^2",sse_unit="p.u.^2",
                retrospective_descriptive_only=True,predictions_or_truth_read=False,refit=False,
                budget_selected=False,paired_uncertainty_estimated=False,future_read=False,scientific_acceptance=False)


def check_counts(report):
    n,t,h = analysis.N,analysis.FIXED,analysis.ROWS
    if (report["metric"]!=analysis.METRIC or report["group_order"]!=list(analysis.GROUPS)
            or report["group_denominator"]!=h*n or [r["budget"] for r in report["contrasts"]]!=analysis.BUDGETS):
        raise ValueError("wrong decomposition grid or denominator")
    for row in report["contrasts"]:
        k = row["budget"]
        shared = row["group_buses"][0]
        parts = row["group_contribution_mse"]
        if (not max(0,2*k-(n-t))<=shared<k or row["group_buses"]!=[shared,k-shared,k-shared,n-t-2*k+shared,t]
                or len(parts)!=5 or not all(map(math.isfinite,parts)) or parts[0]!=0 or parts[1]<0 or parts[2]>0
                or row["direct_retention_mse"]!=math.fsum(parts[1:3])
                or row["shared_unretained_mse"]!=math.fsum(parts[3:])):
            raise ValueError("wrong partition, sign or shared/direct contribution")
        for view,width in zip(analysis.VIEWS,(n,t)):
            r = row["views"][view]
            pos,neg = r["positive_sse"],r["negative_sse"]
            gain = r["position_gain_mse"]
            decomposed = math.fsum(parts) if width==n else parts[-1]*n/t
            tol = 1e-12*(pos-neg)/(width*h)
            if (r["n"]!=width*h or r["omit_n"]!=(width-1)*h
                    or not all(map(math.isfinite,r.values())) or not neg<=0<=pos
                    or r["multilayer_lower"]+r["degree_lower"]+r["equal"]!=width
                    or not 1<=r["largest_ties"]<=width or r["largest_absolute_mse"]<0
                    or not 0<=r["strict_reversals"]<=r["omit_sign_changes"]<=width
                    or r["omit_min_mse"]>r["omit_max_mse"]
                    or abs(gain-decomposed)>tol or abs(gain-(pos+neg)/(width*h))>tol):
                raise ValueError("paired bus denominator, concentration or point closure differs")


def main():
    import resource
    import numpy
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
            or dict(python=sys.version.split()[0],numpy=numpy.__version__,scipy=scipy.__version__)!=RUNTIME
            or any(os.environ.get(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))
            or directory.exists()):
        raise RuntimeError("wrong context or occupied SimBench diagnostic output")
    available = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
    if available<4096*1024 or not os.sched_getaffinity(0):
        raise RuntimeError("insufficient CPU or memory")
    resource.setrlimit(resource.RLIMIT_AS,(4096*1024**2,)*2)
    started = time.monotonic()
    report = dict(fixed,**compute())
    check_counts(report)
    report.update(elapsed_seconds=time.monotonic()-started,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    body = (json.dumps(report,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
    if len(body)>32768:
        raise ValueError("bus contrasts exceed small report bound")
    directory.mkdir(parents=True,exist_ok=False)
    with (directory/"complete.json").open("xb") as out:
        out.write(body)
    print(json.dumps(dict(state=STATE,task_id=fixed["scheduler_task_id"],coordinates=len(report["contrasts"]))),flush=True)


if __name__=="__main__":
    main()
