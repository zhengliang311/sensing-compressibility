"""EEA L0 training availability: original control groups, no solver or validation."""
import argparse
import json
import os
from pathlib import Path
import re
import socket
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage2_eea_cross_placement_patterns_20261213_r1 as patterns


NAME = "stage2_eea_cross_pattern_worker_20261213_r1"
ROOT = patterns.ROOT
CASE = patterns.CASE
PYTHON = ROOT.parent/"conda_envs/scomp-py310/bin/python"
SNAPSHOT, OUTPUT = ROOT/"code_snapshots"/NAME, ROOT/"data"/NAME
NODES = tuple(f"node{i:03d}" for i in range(1,7))
RUNTIME = dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1")
GROUPS = {"deterministic":patterns.CONTROLS[:3]}
for start in range(0,99,11):
    GROUPS[f"random{start:02d}_{start+10:02d}"] = patterns.CONTROLS[3+start:3+start+11]
STATE = "EEA_CONTROL_MASK_PROFILE_ONLY"


def expected(shard, task, node):
    if (not re.fullmatch(r"t\d+",task) or task in ("t30979","t38231","t46049") or node not in NODES):
        raise ValueError("expected a new task on a compute node")
    names = GROUPS[shard]
    return dict(state=STATE, schema=NAME, case=CASE, shard=shard, scheduler_task_id=task,
                node=node, uid=1004, gid=1008, runtime=RUNTIME, output=str(OUTPUT/CASE/shard),
                orders=list(names), budgets=list(patterns.BUDGETS), placement_task="t30979",
                annual_counts=list(patterns.YEAR_COUNTS), training_rows=35064, pattern_limit=4096,
                placement_budgets=12*len(names), training_year_cells=48*len(names),
                primary_profiled=False, calibration_performed=False, validation_or_future_read=False)


def summarize(shard, task, node, details, costs, summary):
    fixed = expected(shard,task,node)
    names = GROUPS[shard]
    pairs = [(n,k) for n in names for k in patterns.BUDGETS]
    if (any(summary[k]!=fixed[k] for k in fixed.keys() & summary.keys())
            or [(r["order_name"],r["budget"]) for r in costs]!=pairs
            or [(r["order_name"],r["budget"],r["year"]) for r in details]!=
               [(n,k,y) for n,k in pairs for y,_,_ in patterns.BLOCKS]):
        raise ValueError("missing or misbound original combination")
    # Keep every exclusion identifiable in the small return. No time extrapolation.
    by_order = []
    for i, name in enumerate(names):
        group = costs[i*12:(i+1)*12]
        by_order.append(dict(order=name, maximum_patterns=[r["maximum_year_patterns"] for r in group],
            blocked_budgets=[r["budget"] for r in group if not r["within_all_year_limits"]],
            eligible_cost=sum(r["seven_lambda_factorization_coordinates"] for r in group
                              if r["within_all_year_limits"])))
    result = {**fixed, **summary, "by_order":by_order}
    check_counts(result)
    return result


def check_counts(report):
    rolls = report["by_order"]
    if (report["orders"] != [r["order"] for r in rolls]
            or report["blocked"] != sum(len(r["blocked_budgets"]) for r in rolls)
            or report["blocked"] + report["within_mask_limits"] != report["placement_budgets"]
            or report["eligible_seven_lambda_factorizations"] != sum(r["eligible_cost"] for r in rolls)):
        raise ValueError("shard totals differ")
    for r in rolls:
        peak = r["maximum_patterns"]
        if (len(peak)!=12 or min(peak)<1 or r["blocked_budgets"] !=
                [k for k,m in zip(patterns.BUDGETS,peak) if m>4096]):
            raise ValueError("eligibility is bounded by the worst training year")


def coverage(reports):
    """After per-task checks, require an exact partition of the original controls."""
    if len(reports)!=len(GROUPS) or {r["shard"] for r in reports}!=set(GROUPS):
        raise ValueError("need all ten different mask groups")
    if len({r["scheduler_task_id"] for r in reports})!=len(GROUPS):
        raise ValueError("repeated task")
    for r in reports:
        expected_fields = expected(r["shard"], r["scheduler_task_id"], r["node"])
        if any(r[k]!=v for k,v in expected_fields.items()):
            raise ValueError("profile identity or scope differs")
        check_counts(r)
    names = [n for r in reports for n in r["orders"]]
    if len(set(names))!=len(names) or set(names)!=set(patterns.CONTROLS):
        raise ValueError("control order coverage differs")
    return {k:sum(r[k] for r in reports) for k in ("placement_budgets","training_year_cells",
            "blocked","within_mask_limits","eligible_seven_lambda_factorizations")}


def main():
    import resource
    import scipy
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--shard",choices=GROUPS,required=True)
    ap.add_argument("--write",action="store_true",required=True)
    shard=ap.parse_args().shard
    task=os.environ.get("SCHEDULEURM_TASK_ID","")
    node=socket.gethostname().split(".",1)[0]
    target=Path(expected(shard,task,node)["output"])
    if (not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or (os.getuid(),os.getgid())!=(1004,1008)
            or Path.cwd().resolve()!=Path(ROOT) or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+".py"))
            or Path(patterns.__file__).resolve()!=Path(SNAPSHOT/(patterns.NAME+".py"))
            or dict(python=sys.version.split()[0],numpy=patterns.np.__version__,scipy=scipy.__version__)!=RUNTIME
            or any(os.environ.get(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))
            or target.exists()):
        raise RuntimeError("wrong execution context or occupied output")
    start=time.monotonic()
    resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,)*2)
    availability,binder=patterns.modules()
    mask,rankings=patterns.read_inputs(availability,binder)
    rows,costs,stats=patterns.profile_controls(availability, mask, rankings, GROUPS[shard])
    report=summarize(shard,task,node,rows,costs,stats)
    target.mkdir(parents=True,exist_ok=False)
    for name,body in (("years",rows),("costs",costs)):
        with (target/(name+".json")).open("x", encoding="utf-8") as stream:
            json.dump(body,stream,allow_nan=False,separators=(",",":"))
    report.update(elapsed_seconds=time.monotonic()-start,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    data=(json.dumps(report,allow_nan=False,separators=(",",":"))+"\n").encode()
    if len(data)>32768:
        raise ValueError("oversized summary")
    with (target/"complete.json").open("xb") as stream:
        stream.write(data)
    print(json.dumps(dict(task_id=task,shard=shard,state=STATE,complete_bytes=len(data))))


if __name__=="__main__":
    main()
