"""Compute-node SimBench L0 point contrasts from four stored JSON records.

The controller gates on t30954, t46059 and t46071 acceptance. The original
degree snapshot supplies metadata checks only; never load its numerical stack,
prediction files, scoring arrays or future observations.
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage2_simbench_l0_degree_contrasts_20261213_r1 as contrast


NAME = "stage2_simbench_l0_contrast_worker_20261213_r1"
STATE = "SIMBENCH_DEGREE_POSITION_POINTS_PUBLISHED_PENDING_ACCEPTANCE"
CASE, GROUP = "simbench_l0", "degree_contrast"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
SNAPSHOT, OUTPUT = ROOT/"code_snapshots"/NAME, ROOT/"data"/NAME
PYTHON = ROOT.parent/"conda_envs/scomp-py310/bin/python"
NODES = tuple(f"node{i:03d}" for i in range(1,7))
RUNTIME = dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1")
RESOURCES = dict(cpu_cores=1,ram_mib=4096,timeout_seconds=3600)
DEGREE = "stage2_simbench_l0_degree_worker_20261213_r1"
BINDING = "stage2_simbench_l0_degree_binding_20261213_r1"
SERVICE = "stage2_simbench_l0_retained_service_20261114_r1"
PLACEMENT = "stage2_simbench_l0_placement_worker_20261213_r1"
BUDGETS = [39,41,61,81,97,101,122,162,194,243,291,324,388,583,971,1359]
COUNTS = {"all_network":6824188, "fixed_sentinel":685230}


def source_inputs():
    original = ROOT/"code_snapshots"/DEGREE
    data = ROOT/"data"
    def fixed(path,n):
        return dict(path=str(path),max_bytes=n,existing_observed_size=n)
    return dict(
        degree_source=fixed(original/(DEGREE+".py"),8797),
        binding_source=fixed(original/(BINDING+".py"),8684),
        primary_complete=fixed(data/SERVICE/CASE/"complete.json",26558),
        degree_complete=fixed(data/DEGREE/CASE/"complete.json",27203),
        placement_orders=fixed(data/PLACEMENT/CASE/"placement_orders.json",38748),
        degree_prefixes=dict(path=str(data/DEGREE/CASE/"degree_prefixes.json"),max_bytes=256*1024))


def _path(item):
    path = Path(item["path"])
    size = path.stat().st_size
    if path.resolve()!=path or not 0<size<=item["max_bytes"] or size!=item.get("existing_observed_size",size):
        raise ValueError("original contrast input differs: "+path.name)
    return path


def load_modules():
    files = source_inputs()
    path = _path(files["degree_source"])
    binding = _path(files["binding_source"])
    spec = importlib.util.spec_from_file_location(DEGREE,path)
    worker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(worker)
    d = worker.degree
    if (Path(d.__file__).resolve()!=binding or worker.SNAPSHOT!=path.parent
            or (worker.NAME,worker.ROOT,worker.CASE,worker.PYTHON,worker.RUNTIME)!=(DEGREE,ROOT,CASE,PYTHON,RUNTIME)
            or (d.SERVICE,d.PLACEMENT,d.BUDGETS,d.VIEWS)!=(SERVICE,PLACEMENT,BUDGETS,tuple(COUNTS))):
        raise ValueError("original degree snapshot or grid differs")
    return worker


def expected(task,node):
    if (node not in NODES or not re.fullmatch(r"t[0-9]+",task)
            or task in ("t30930","t30949","t30954","t46059","t46071")):
        raise ValueError("new contrast task on approved CPU node required")
    return dict(schema=NAME,state=STATE,case=CASE,group=GROUP,scheduler_task_id=task,node=node,
                uid=1004,gid=1008,output=str(OUTPUT/CASE),runtime=RUNTIME,
                method="sample_lmmse",primary_task="t30954",primary_node="node002",
                placement_task="t46059",placement_node="node001",degree_task="t46071",degree_node="node005",
                fit_task="t30930",partition_task="t30949",expected_budgets=BUDGETS,
                N=1942,K=81,sentinel_count=195,candidate_capacity=1747,validation_rows=3514,
                arrays_read=False,new_scoring=False,future_read=False,scientific_acceptance=False)


def check_counts(report):
    rows = report["primary_views"]
    other = report["dynamic_unretained_descriptive_only"]
    if (report["metric"]!="physical_degree_minus_multilayer_MSE_pu_squared" or report["rmse_unit"]!="p.u."
            or report["paired_uncertainty_estimated"] is not False or report["budget_selected"] is not False
            or [(r["budget"],r["view"],r["n"]) for r in rows]!=[(k,v,n) for k in BUDGETS for v,n in COUNTS.items()]
            or [(r["budget"],r["n_each"]) for r in other]!=[(k,(1942-k)*3514) for k in BUDGETS]):
        raise ValueError("wrong point comparison coordinates or scope")
    for a,b,c in zip(rows[::2],rows[1::2],other,strict=True):
        k, shared = a["budget"],a["common_retained"]
        if not max(0,2*k-1747)<=shared<=k or b["common_retained"]!=shared or "position_gain_mse" in c:
            raise ValueError("prefix overlap or unpaired secondary view differs")
        for row in a,b,c:
            if not all(math.isfinite(row[key]) and row[key]>=0 for key in ("primary_rmse","degree_rmse")):
                raise ValueError("invalid RMSE")
        for row in a,b:
            if (not math.isfinite(row["position_gain_mse"]) or row["exact_set_alias"] is not (shared==k)
                    or shared==k and (row["position_gain_mse"]!=0 or row["primary_rmse"]!=row["degree_rmse"])):
                raise ValueError("invalid position contrast or alias")


def publish(task,node,started):
    import resource
    fixed = expected(task,node)
    worker = load_modules()
    files = source_inputs()
    args = [json.loads(_path(files[role]).read_text(encoding="utf-8"))
            for role in ("primary_complete","degree_complete","placement_orders","degree_prefixes")]
    report = dict(fixed,**contrast.compare(worker,*args))
    check_counts(report)
    report.update(elapsed_seconds=time.monotonic()-started,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    body = (json.dumps(report,allow_nan=False,sort_keys=True,separators=(",",":"))+"\n").encode()
    if len(body)>32768:
        raise ValueError("point contrast exceeds small report bound")
    directory = Path(fixed["output"])
    directory.mkdir(parents=True,exist_ok=False)
    with (directory/"complete.json").open("xb") as out:
        out.write(body)
    return report


def main():
    import resource
    import numpy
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
            or Path(contrast.__file__).resolve()!=Path(SNAPSHOT/(contrast.__name__+".py"))
            or dict(python=sys.version.split()[0],numpy=numpy.__version__,scipy=scipy.__version__)!=RUNTIME
            or any(os.environ.get(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))
            or directory.exists()):
        raise RuntimeError("wrong context or occupied contrast output")
    available = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
    if available<4096*1024 or not os.sched_getaffinity(0):
        raise RuntimeError("insufficient CPU or memory")
    resource.setrlimit(resource.RLIMIT_AS,(4096*1024**2,)*2)
    report = publish(task,node,time.monotonic())
    print(json.dumps(dict(state=report["state"],task_id=task,coordinates=len(report["primary_views"]))),flush=True)


if __name__=="__main__":
    main()
