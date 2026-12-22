"""One EEA training-only Tikhonov control: physical degree, 52 retained sites."""
import argparse
import json
import os
from pathlib import Path
import re
import socket
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage2_eea_controls_calibration_20261213_r1 as calibration


NAME = "stage2_eea_controls_calibration_worker_20261213_r1"
ROOT, CASE = calibration.ROOT, calibration.CASE
PYTHON = ROOT.parent/"conda_envs/scomp-py310/bin/python"
SNAPSHOT, OUTPUT = ROOT/"code_snapshots"/NAME, ROOT/"data"/NAME
SHARD = "physical_degree_k0052"
NODES = tuple(f"node{i:03d}" for i in range(1,7))
RUNTIME = dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1")
ORIGINAL = "logs/"+calibration.PROFILE+"_originals/eea_l0/deterministic/complete.json"
PASS = "PASS_TRAINING_MASK_PROFILE_ONLY"
YEAR_COUNTS = [1202899,1214592,1268903,1263458]
STATE = "EEA_DEGREE_52_TRAINING_CALIBRATION_ONLY"


def binding(profile, main, independent):
    """The controller supplies both original decisions and the accepted small profile."""
    decisions = {}
    for role, record in (("main",main),("independent",independent)):
        keys = (role,"task_id","node","group","original")
        if tuple(record.get(k) for k in keys)!=(PASS,"t46058","node003","deterministic",ORIGINAL):
            raise ValueError("original deterministic mask acceptance required: "+role)
        decisions[role] = {k:record[k] for k in keys}
    if (calibration.FIRST!=("physical_degree",52) or
            (profile["schema"],profile["state"],profile["scheduler_task_id"],profile["node"],
             profile["case"],profile["shard"],profile["placement_task"])!=
            (calibration.PROFILE,"EEA_CONTROL_MASK_PROFILE_ONLY","t46058","node003",CASE,"deterministic","t30979")
            or profile["orders"]!=list(calibration.CONTROL) or profile["budgets"]!=list(calibration.GRID)
            or profile["annual_counts"]!=YEAR_COUNTS or profile["validation_or_future_read"] is not False
            or profile["by_order"][0]["order"]!="physical_degree"
            or profile["by_order"][0]["maximum_patterns"][calibration.GRID.index(52)]!=758):
        raise ValueError("physical-degree pilot not bound to the original profile")
    return dict(profile=profile, **decisions)


def expected(task,node):
    if not re.fullmatch(r"t\d+",task) or task in ("t46058","t30979","t46049") or node not in NODES:
        raise ValueError("new calibration task on an approved compute node required")
    return dict(schema=NAME,state=STATE,case=CASE,shard=SHARD,scheduler_task_id=task,node=node,
                uid=1004,gid=1008,runtime=RUNTIME,output=str(OUTPUT/CASE),
                order_name="physical_degree",budget=52,profile_task="t46058",placement_task="t30979",
                graph_task="t7273",partition_task="t30932",boundary_task="t7160",
                training_rows=35064,annual_observed_counts=YEAR_COUNTS,candidate_capacity=131,
                fixed_sentinel_count=15,lambda_coordinates=7,training_block_coordinates=28,
                objective="pooled_original_observed_unretained_PM25_SSE_divided_by_count",
                tie="exact_pooled_MSE_tie_then_smaller_lambda",
                graph_preprocessing_or_ranking_refit=False,count_or_deployment_selected=False,
                validation_or_future_read=False,independent_generalization_evidence=False)


def check_counts(report):
    fixed = expected(report["scheduler_task_id"],report["node"])
    if any(report[k]!=v for k,v in fixed.items()):
        raise ValueError("wrong case, task, arm or training scope")
    fit = report["training_profile"]
    counts = fit["annual_counts"]
    if ((fit["order_name"],fit["budget"],fit["maximum_year_patterns"])!=("physical_degree",52,758)
            or len(counts)!=4 or any(not total-52*hours<=count<=total
                for total,hours,count in zip(YEAR_COUNTS,(8760,8760,8784,8760),counts))
            or report["observed_training_cells"]!=sum(YEAR_COUNTS)):
        raise ValueError("training targets or profile differ from pilot")
    selected, excluded = report["selected_rows"], report["fixed_sentinel_rows"]
    ids = report["selected_physical_ids"]
    if (len(selected)!=52 or len(ids)!=52 or len(set(ids))!=52 or len(excluded)!=15
            or len(set(selected+excluded))!=67 or not set(selected+excluded)<=set(range(146))):
        raise ValueError("retained site count or fixed sentinel exclusion differs")
    calibration.check_curve(report,counts)


def compute(task,node,request,modules):
    fixed = expected(task,node)
    accepted = binding(**request)
    context,rankings,costs = calibration.read_inputs(modules,accepted["profile"])
    if tuple(int(context.training_observation_mask[a:b].sum()) for _,a,b in modules.patterns.BLOCKS)!=tuple(YEAR_COUNTS):
        raise ValueError("original training year marginals differ")
    result = calibration.calibrate(modules,context,rankings,costs,*calibration.FIRST)
    report = {**fixed, **result, "observed_training_cells":sum(YEAR_COUNTS)}
    check_counts(report)
    return report


def main():
    import resource
    import scipy
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--case",required=True,choices=["eea_calibration"])
    parser.add_argument("--binding",required=True,type=json.loads)
    parser.add_argument("--write",action="store_true",required=True)
    request = parser.parse_args().binding
    task = os.environ.get("SCHEDULEURM_TASK_ID","")
    node = socket.gethostname().split(".",1)[0]
    target = Path(expected(task,node)["output"])
    if (not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or (os.getuid(),os.getgid())!=(1004,1008)
            or Path.cwd().resolve()!=Path(ROOT) or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+".py"))
            or Path(calibration.__file__).resolve()!=Path(SNAPSHOT/(calibration.NAME+".py"))
            or dict(python=sys.version.split()[0],numpy=calibration.np.__version__,scipy=scipy.__version__)!=RUNTIME
            or any(os.environ.get(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
        raise RuntimeError("original compute task, installed sources or training environment required")
    started = time.monotonic()
    resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,)*2)
    modules = calibration.load_modules()
    target.mkdir(parents=True,exist_ok=False)
    report = compute(task,node,request,modules)
    report.update(elapsed_seconds=time.monotonic()-started,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    data = (json.dumps(report,separators=(",",":"),allow_nan=False)+"\n").encode()
    if len(data)>32768:
        raise ValueError("training-only summary exceeds small-result bound")
    with (target/"complete.json").open("xb") as stream:
        stream.write(data)
    print(json.dumps(dict(task_id=task,shard=SHARD,state=STATE,complete_bytes=len(data))))


if __name__=="__main__":
    main()
