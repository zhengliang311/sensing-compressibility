"""M25 retrospective training diagnostic from the original t46075 row tables.

Bind both t46075 decisions in the controller. Tables have producer ordinals,
not independent timestamps. No event lookup, fitting, or validation input.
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

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import stage2_webtris_m25_same_time_20261213_r1 as analysis


NAME = "stage2_webtris_m25_same_time_worker_20261213_r1"
CASE,GROUP = "webtris_l0","same_time"
STATE = "M25_TRAINING_SAME_ROW_DIAGNOSTIC_PUBLISHED_PENDING_ACCEPTANCE"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT,OUTPUT = ROOT/"code_snapshots"/NAME,ROOT/"data"/NAME
PYTHON = ROOT.parent/"conda_envs/scomp-py310/bin/python"
NODES = tuple(f"node{i:03d}" for i in range(1,7))
RUNTIME = dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1")
RESOURCES = dict(cpu_cores=1,ram_mib=4096,timeout_seconds=3600)
SOURCE = "stage2_webtris_m25_training_gain_worker_20261213_r1"
ORIGINAL = ROOT/"data"/SOURCE/CASE
DETAIL = ("closure_residual","focus_term_differences","ties")


def source_inputs():
    files = dict(complete=dict(path=str(ORIGINAL/"complete.json"),max_bytes=15988,existing_observed_size=15988))
    n = analysis.N
    for k,cost in zip(analysis.BUDGETS,analysis.COST,strict=True):
        folder = ORIGINAL/f"k{k:04d}"
        # Original signed pattern labels come from subtracting an int64 offset.
        sizes = (8*n,16*cost,8*n,3*n,32*n,8*n)
        for role,size in zip(analysis.ROLES,sizes,strict=True):
            files[f"{k}_{role}"] = dict(path=str(folder/(role+".npy")),max_bytes=size+512)
    return files


def bind(original):
    wanted = dict(schema=SOURCE,state="M25_TRAINING_CONDITIONAL_GAIN_PUBLISHED_PENDING_ACCEPTANCE",
        case=CASE,scheduler_task_id="t46075",node="node002",uid=1004,gid=1008,output=str(ORIGINAL),
        runtime=RUNTIME,boundary_task="t7278",ranking_task="t11469",partition_task="t30932",
        fit_task="t30921",profile_task="t46062",gain_norm="L1",contribution_unit="centered_log1p",
        observed=2981017,stations=743,target="5622",weeks=6,rows_per_week=672,
        calendar=["2024-01-01","2024-02-12"],budgets=list(analysis.BUDGETS),term_order=list(analysis.TERMS),
        fit_updated=False,validation_or_future_read=False)
    if any(original[key]!=value for key,value in wanted.items()):
        raise ValueError("t46075 training identity differs")


def expected(task,node):
    if (node not in NODES or not re.fullmatch(r"t[0-9]+",task)
            or task in ("t7278","t11469","t30921","t30931","t30932","t46062","t46075")):
        raise ValueError("new M25 diagnostic task on approved CPU node required")
    return dict(schema=NAME,state=STATE,case=CASE,group=GROUP,scheduler_task_id=task,node=node,uid=1004,gid=1008,
                runtime=RUNTIME,output=str(OUTPUT/CASE),source="t46075",source_node="node002",
                profile_task="t46062",fit_task="t30921",target="5622",calendar=["2024-01-01","2024-02-12"],
                weeks=6,rows_per_week=672,week_zero="all_six_weeks",row_origin=0,
                coordinate="fitted_log_k_minus_fitted_log_372",reference=372,focus=[492,520],
                budgets=list(analysis.BUDGETS),term_order=list(analysis.TERMS),
                weekly_cells_checked=96,patterns_checked=1098,retrospective_descriptive_only=True,
                fit_updated=False,validation_or_future_read=False,scientific_acceptance=False)


def check_counts(report):
    rows = report["cells"]
    if ([(r[0],r[1]) for r in rows]!=[(k,w) for k in analysis.BUDGETS for w in range(7)]
            or not 0<=report["maximum_absolute_residual"]<=report["maximum_screen_bound"]<math.inf):
        raise ValueError("incomplete training cells or closure failure")
    expected_probes = []
    ties = 0
    for row in rows:
        k,w,pos,zero,neg,lo,first_min,n_min,hi,first_max,n_max = row
        start,stop = ((w-1)*672,w*672) if w else (0,4032)
        n = stop-start
        if (min(pos,zero,neg)<0 or pos+zero+neg!=n or not -math.inf<lo<=hi<math.inf
                or (k==372 and (zero!=n or lo!=0 or hi!=0))
                or (lo==hi and (n_min,n_max,first_min,first_max)!=(n,n,start,start))):
            raise ValueError("wrong signs or reference comparison")
        for side,first,count in ((-1,first_min,n_min),(1,first_max,n_max)):
            if not start<=first<stop or not 1<=count<=stop-first:
                raise ValueError("invalid global tie row or count")
            ties += count
            if k in analysis.FOCUS:
                expected_probes.append([k,w,side,first])
    for i in range(0,len(rows),7):
        if any(rows[i][j]!=sum(r[j] for r in rows[i+1:i+7]) for j in (2,3,4)):
            raise ValueError("pooled and weekly signs disagree")
    probes = report["focus_changes"]
    if (ties!=report["tie_count"] or [p[:4] for p in probes]!=expected_probes
            or any(len(p)!=8 or not all(math.isfinite(v) for v in p[4:]) for p in probes)):
        raise ValueError("tie ownership or signed probe rows differ")


def run(task,node):
    fixed = expected(task,node)
    files = source_inputs()
    def path(key):
        item = files[key]
        p = Path(item["path"])
        size = p.stat().st_size
        if not 0<size<=item["max_bytes"] or size!=item.get("existing_observed_size",size):
            raise ValueError("t46075 input size differs: "+key)
        return p
    original = json.loads(path("complete").read_text(encoding="utf-8"))
    bind(original)
    tables = {k:{role:np.load(path(f"{k}_{role}"),mmap_mode="r",allow_pickle=False)
                 for role in analysis.ROLES} for k in analysis.BUDGETS}
    summary,arrays = analysis.compare(original,tables)
    if any(summary[key]!=fixed[key] for key in summary.keys() & fixed.keys()):
        raise ValueError("unexpected training contrast definition")
    report = dict(fixed,**summary)
    check_counts(report)
    return report,arrays


def publish(report,arrays,started):
    import resource
    target = Path(report["output"])
    shapes = ((16,4032),(2,4032,4),(report["tie_count"],4))
    target.mkdir(parents=True,exist_ok=False)
    report["artifacts"] = {}
    for key,shape in zip(DETAIL,shapes,strict=True):
        value = arrays[key]
        if value.shape!=shape or value.dtype!=(np.int64 if key=="ties" else np.float64):
            raise ValueError("unexpected training detail: "+key)
        name = key+".npy"
        with (target/name).open("xb") as stream:
            np.save(stream,value,allow_pickle=False)
        report["artifacts"][name] = dict(shape=list(shape),dtype=str(value.dtype))
    report.update(elapsed_seconds=time.monotonic()-started,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    body = (json.dumps(report,separators=(",",":"),allow_nan=False)+"\n").encode()
    if len(body)>32768:
        raise ValueError("same-time summary exceeds 32 KiB")
    with (target/"complete.json").open("xb") as out:
        out.write(body)


def main():
    import resource
    import scipy
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--case",choices=[CASE],required=True)
    parser.add_argument("--write",action="store_true",required=True)
    parser.parse_args()
    task,node = os.environ.get("SCHEDULEURM_TASK_ID",""),socket.gethostname().split(".",1)[0]
    directory = Path(expected(task,node)["output"])
    if (not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or (os.getuid(),os.getgid())!=(1004,1008)
            or Path.cwd().resolve()!=Path(ROOT) or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+".py"))
            or Path(analysis.__file__).resolve()!=Path(SNAPSHOT/(analysis.__name__+".py"))
            or dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__)!=RUNTIME
            or any(os.environ.get(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))
            or directory.exists()):
        raise RuntimeError("wrong M25 diagnostic context or occupied output")
    available = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
    if available<4096*1024 or not os.sched_getaffinity(0):
        raise RuntimeError("insufficient CPU or memory")
    resource.setrlimit(resource.RLIMIT_AS,(4096*1024**2,)*2)
    started = time.monotonic()
    report,arrays = run(task,node)
    publish(report,arrays,started)
    print(json.dumps(dict(task=task,state=STATE,tie_count=report["tie_count"])),flush=True)


if __name__=="__main__":
    main()
