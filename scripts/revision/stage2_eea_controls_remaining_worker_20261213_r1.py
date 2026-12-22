"""Single EEA deterministic training coordinate; the degree-52 pilot is never run here."""
import argparse
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import stage2_eea_controls_remaining_20261213_r1 as plan
sys.path.insert(1,str(plan.PREVIOUS))
import stage2_eea_controls_calibration_worker_20261213_r1 as pilot

NAME = "stage2_eea_controls_remaining_worker_20261213_r1"
ROOT,CASE,NODES,PYTHON,RUNTIME = pilot.ROOT,pilot.CASE,pilot.NODES,pilot.PYTHON,pilot.RUNTIME
SNAPSHOT,OUTPUT = ROOT/"code_snapshots"/NAME,ROOT/"data"/NAME
cal = pilot.calibration
GROUPS = plan.groups(cal)
binding = plan.binding


def source_inputs(original_calibration):
    inputs = cal.source_inputs(original_calibration)
    for key,path,size in (("pilot_source",plan.PREVIOUS/(plan.PILOT+".py"),7024),
                          ("pilot_adapter",plan.PREVIOUS/(plan.ADAPTER+".py"),9072),
                          ("pilot_complete",pilot.OUTPUT/CASE/"complete.json",3697)):
        inputs[key] = dict(path=str(path),max_bytes=size,existing_observed_size=size)
    return inputs


def load_modules():
    if (Path(pilot.__file__).resolve()!=Path(plan.PREVIOUS/(plan.PILOT+".py"))
            or Path(cal.__file__).resolve()!=Path(plan.PREVIOUS/(plan.ADAPTER+".py"))):
        raise ValueError("installed pilot modules required")
    return pilot,cal.load_modules()


def expected(group,task,node):
    if group not in GROUPS or task in ("t46070","t30981"):
        raise ValueError("new non-pilot coordinate required")
    arm,k = GROUPS[group]
    return dict(pilot.expected(task,node),schema=NAME,state="EEA_CONTROL_TRAINING_CALIBRATION_ONLY",
                shard=group,order_name=arm,budget=k,output=str(OUTPUT/CASE/group),
                calibration_pilot_task="t46070",placement_ownership_task="t30981")


def check_counts(report):
    fixed = expected(report["shard"],report["scheduler_task_id"],report["node"])
    own,k = report["training_profile"],fixed["budget"]
    counts = own["annual_counts"]
    selected,ids,excluded = report["selected_rows"],report["selected_physical_ids"],report["fixed_sentinel_rows"]
    if (any(report[key]!=v for key,v in fixed.items()) or (own["order_name"],own["budget"])!=(fixed["order_name"],k)
            or report["observed_training_cells"]!=sum(pilot.YEAR_COUNTS)
            or not 1<=own["maximum_year_patterns"]<=4096
            or not 0<own["seven_lambda_factorization_coordinates"]<=28*own["maximum_year_patterns"]
            or own["seven_lambda_factorization_coordinates"]%7
            or len(counts)!=4 or any(not total-k*h<=n<=min(total,(146-k)*h)
                for total,h,n in zip(pilot.YEAR_COUNTS,(8760,8760,8784,8760),counts))
            or len(selected)!=k or len(ids)!=k or len(set(ids))!=k or len(excluded)!=15
            or len(set(selected+excluded))!=k+15 or not set(selected+excluded)<=set(range(146))):
        raise ValueError("control identity, placement, counts or costs differ")
    cal.check_curve(report,counts)


def compute(group,task,node,request,modules):
    fixed = expected(group,task,node)
    profile = binding(**request)["profile"]
    context,rankings,costs = cal.read_inputs(modules,profile)
    prior = modules.binder.read_json(str(pilot.OUTPUT/CASE/"complete.json"),3697)
    remaining = plan.residual_plan(cal,costs,prior)
    if ([int(context.training_observation_mask[a:b].sum()) for _,a,b in modules.patterns.BLOCKS]!=pilot.YEAR_COUNTS
            or prior["selected_rows"]!=rankings["physical_degree"][:52].tolist()
            or prior["fixed_sentinel_rows"]!=sorted(context.complete_ranking[131:].tolist())):
        raise ValueError("training year totals, degree pilot prefix or sentinel rows differ")
    result = cal.calibrate(modules,context,rankings,costs,*GROUPS[group])
    if result["training_profile"]!=remaining[group]:
        raise ValueError("wrong owner cost")
    report = {**fixed, **result, "observed_training_cells":sum(pilot.YEAR_COUNTS)}
    check_counts(report)
    return report


def main():
    import resource
    import socket
    import scipy
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--shard",required=True,choices=GROUPS)
    parser.add_argument("--binding",required=True,type=json.loads)
    parser.add_argument("--write",action="store_true",required=True)
    args = parser.parse_args()
    node,task = socket.gethostname().split(".",1)[0],os.environ.get("SCHEDULEURM_TASK_ID","")
    target = Path(expected(args.shard,task,node)["output"])
    if (not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or (os.getuid(),os.getgid())!=(1004,1008)
            or Path.cwd().resolve()!=Path(ROOT) or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+".py"))
            or Path(plan.__file__).resolve()!=Path(SNAPSHOT/(plan.__name__+".py"))
            or dict(python=sys.version.split()[0],numpy=cal.np.__version__,scipy=scipy.__version__)!=RUNTIME
            or any(os.environ.get(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
        raise RuntimeError("installed worker and compute runtime required")
    started = time.monotonic()
    resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,)*2)
    _,modules = load_modules()
    target.mkdir(parents=True,exist_ok=False)
    report = compute(args.shard,task,node,args.binding,modules)
    report.update(elapsed_seconds=time.monotonic()-started,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    body = (json.dumps(report,allow_nan=False,separators=(",",":"))+"\n").encode()
    if len(body)>32768:
        raise ValueError("oversized calibration summary")
    with (target/"complete.json").open("xb") as stream:
        stream.write(body)
    print(json.dumps(dict(task_id=task,shard=args.shard,complete_bytes=len(body))))


if __name__=="__main__":
    main()
