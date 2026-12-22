"""Join the accepted deterministic EEA fits on a compute node. No scoring or fitting."""
import argparse
import json
import math
import os
from pathlib import Path, PurePosixPath
import sys
import time

NAME = "stage2_eea_controls_join_worker_20261213_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT,OUTPUT = ROOT/"code_snapshots"/NAME,ROOT/"data"/NAME
PREVIOUS = ROOT/"code_snapshots"/"stage2_eea_controls_remaining_worker_20261213_r1"
sys.path.insert(0,str(Path(__file__).resolve().parent))
import stage2_eea_controls_parameter_join_20261213_r1 as join
sys.path.insert(1,str(PREVIOUS))
import stage2_eea_controls_remaining_worker_20261213_r1 as remaining

CASE,NODES,PYTHON,RUNTIME = remaining.CASE,remaining.NODES,remaining.PYTHON,remaining.RUNTIME
GROUP = "parameter_join"
pilot,cal = remaining.pilot,remaining.cal
KEYS = tuple(f"{a}_k{k:04d}" for a in cal.CONTROL for k in cal.GRID)


def source_inputs(original_calibration):
    sources = remaining.source_inputs(original_calibration)
    for key,name,n in (("remaining_worker",PREVIOUS.name,5955),
                       ("remaining_plan","stage2_eea_controls_remaining_20261213_r1",4083)):
        sources[key] = dict(path=str(PREVIOUS/(name+".py")),max_bytes=n,existing_observed_size=n)
    for key in remaining.GROUPS:
        sources[key] = dict(path=str(remaining.OUTPUT/CASE/key/"complete.json"),max_bytes=32768)
    return sources


def load_modules():
    _,modules = remaining.load_modules()
    sources = source_inputs(modules.calibration)
    for module,key in ((remaining,"remaining_worker"),(remaining.plan,"remaining_plan")):
        path = Path(module.__file__).resolve()
        if str(path)!=sources[key]["path"] or path.stat().st_size!=sources[key]["existing_observed_size"]:
            raise ValueError("installed remaining-calibration sources differ")
    return modules


def _owners(owners):
    if (set(owners)!=set(KEYS) or len({t for t,_,_ in owners.values()})!=36
            or tuple(owners[pilot.SHARD])!=("t46070","node005",3697)):
        raise ValueError("36 distinct control owners including the original pilot required")
    for key,(task,node,n) in owners.items():
        if key!=pilot.SHARD:
            remaining.expected(key,task,node)
        if type(n) is not int or not 0<n<=32768:
            raise ValueError("original complete.json size required")
    return {k:list(owners[k]) for k in KEYS}


def binding(training,owners):
    """The controller resolves each owner triple from the original first copy and both decisions."""
    return dict(training=remaining.binding(**training),owners=_owners(owners))


def expected(task,node):
    pilot.expected(task,node)
    if task in ("t46070","t30981"):
        raise ValueError("new join task required")
    return dict(schema=NAME,state="EEA_DETERMINISTIC_TRAINING_PARAMETERS_JOINED_ONLY",case=CASE,shard=GROUP,
                scheduler_task_id=task,node=node,uid=1004,gid=1008,runtime=RUNTIME,output=str(OUTPUT/CASE),
                profile_task=cal.TASK,placement_task="t30979",placement_ownership_task="t30981",
                graph_task="t7273",partition_task="t30932",boundary_task="t7160",
                orders=list(cal.CONTROL),budgets=list(cal.GRID),annual_observed_counts=pilot.YEAR_COUNTS,
                parameter_count=36,lambda_coordinates=252,training_block_coordinates=1008,
                seven_lambda_factorization_coordinates=812434,refit=False,validation_or_future_read=False,
                independent_generalization_evidence=False)


def check_counts(report,owners=None):
    task = report["scheduler_task_id"]
    fixed = expected(task,report["node"])
    rows = report["parameters"]
    if (any(report[k]!=v for k,v in fixed.items()) or
            [(r["order_name"],r["budget"]) for r in rows]!=[(a,k) for a in cal.CONTROL for k in cal.GRID]):
        raise ValueError("wrong training join identity or control grid")
    actual = _owners({key:[r["task_id"],r["node"],r["original_bytes"]] for key,r in zip(KEYS,rows)})
    if task in {v[0] for v in actual.values()} or (owners is not None and _owners(owners)!=actual):
        raise ValueError("original accepted owners differ")
    ids,excluded,orders = report["physical_ids"],report["fixed_sentinel_rows"],report["candidate_rows"]
    if (len(ids)!=146 or len(set(ids))!=146 or len(excluded)!=15 or set(orders)!=set(cal.CONTROL)
            or any(sorted(order+excluded)!=list(range(146)) for order in orders.values())):
        raise ValueError("physical axis, candidate orders or fixed sentinels differ")
    totals = dict.fromkeys(cal.CONTROL,0)
    for r in rows:
        counts,errors = r["annual_unretained_count"],r["annual_sse"]
        total = 0.
        for x in errors:
            total += x
        if (len(counts)!=4 or len(errors)!=4 or any(n<=0 for n in counts)
                or any(not math.isfinite(x) or x<0 for x in errors)
                or total/sum(counts)!=r["pooled_training_mse"] or r["selected_lambda"] not in cal.LAMBDAS):
            raise ValueError("chosen parameter, annual denominators or losses differ")
        totals[r["order_name"]] += r["seven_lambda_factorization_coordinates"]
    if tuple(totals.values())!=cal.ARM_COSTS or sum(totals.values())!=812434:
        raise ValueError("original arm costs differ")


def compute(task,node,request,modules):
    fixed = expected(task,node)
    accepted = binding(**request)
    owners = accepted["owners"]
    sources = source_inputs(modules.calibration)
    reports = {}
    for key,(_,_,n) in owners.items():
        path = Path(sources["pilot_complete" if key==pilot.SHARD else key]["path"])
        if path.stat().st_size!=n:
            raise ValueError("original accepted summary size differs: "+key)
        reports[key] = modules.binder.read_json(str(path),n)
    context,rankings,costs = cal.read_inputs(modules,accepted["training"]["profile"])
    if [int(context.training_observation_mask[a:b].sum()) for _,a,b in modules.patterns.BLOCKS]!=pilot.YEAR_COUNTS:
        raise ValueError("EEA training marginals differ")
    rows = join.controls(remaining,context,rankings,costs,reports,{k:(t,h) for k,(t,h,_) in owners.items()})
    for key,row in zip(KEYS,rows,strict=True):
        fit = reports[key]
        chosen = fit["curve_rows"][cal.LAMBDAS.index(row["selected_lambda"])]
        row.update(node=fit["node"],original_bytes=owners[key][2],annual_sse=chosen[5:12:2],
                   seven_lambda_factorization_coordinates=fit["training_profile"]["seven_lambda_factorization_coordinates"])
    report = dict(fixed,parameters=rows,physical_ids=context.node_ids.tolist(),
                  fixed_sentinel_rows=sorted(context.complete_ranking[131:].tolist()),
                  candidate_rows={a:rankings[a][:131].tolist() for a in cal.CONTROL})
    check_counts(report,owners)
    return report


def main():
    import resource
    import socket
    import scipy
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--case",required=True,choices=[CASE])
    parser.add_argument("--binding",required=True,type=json.loads)
    parser.add_argument("--write",action="store_true",required=True)
    args = parser.parse_args()
    task,node = os.environ.get("SCHEDULEURM_TASK_ID",""),socket.gethostname().split(".",1)[0]
    target = Path(expected(task,node)["output"])
    if (not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or (os.getuid(),os.getgid())!=(1004,1008)
            or Path.cwd().resolve()!=Path(ROOT) or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+".py"))
            or Path(join.__file__).resolve()!=Path(SNAPSHOT/(join.__name__+".py"))
            or dict(python=sys.version.split()[0],numpy=cal.np.__version__,scipy=scipy.__version__)!=RUNTIME
            or any(os.environ.get(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
        raise RuntimeError("installed join and original compute environment required")
    started = time.monotonic()
    resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,)*2)
    modules = load_modules()
    target.mkdir(parents=True,exist_ok=False)
    report = compute(task,node,args.binding,modules)
    report.update(elapsed_seconds=time.monotonic()-started,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    body = (json.dumps(report,separators=(",",":"),allow_nan=False)+"\n").encode()
    if len(body)>32768:
        raise ValueError("oversized EEA training join summary")
    with (target/"complete.json").open("xb") as stream:
        stream.write(body)
    print(json.dumps(dict(task_id=task,shard=GROUP,complete_bytes=len(body))))


if __name__=="__main__":
    main()
