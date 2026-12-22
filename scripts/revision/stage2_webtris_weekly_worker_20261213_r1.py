"""Scheduleurm worker for one descriptive WebTRIS validation-window decomposition."""
import argparse
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage2_webtris_weekly_error_20261213_r1 as weekly


NAME = "stage2_webtris_weekly_worker_20261213_r1"
STATE = "WEBTRIS_PRIMARY_WEEKLY_ERROR_PUBLISHED_PENDING_ACCEPTANCE"
CASE = "webtris_l0"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
PYTHON = ROOT.parent / "conda_envs/scomp-py310/bin/python"
SNAPSHOT, OUTPUT = ROOT/"code_snapshots"/NAME, ROOT/"data"/NAME
NODES = tuple(f"node{i:03d}" for i in range(1,7))
RUNTIME = dict(python="3.10.14",numpy="2.1.3")
RESOURCES = dict(cpu_cores=1,ram_mib=4096,timeout_seconds=3600)
BUDGETS = (15,37,62,74,92,111,123,149,154,185,223,246,369,372,492,520)
SOURCE = ROOT/"data/stage2_eea_webtris_matched_placement_scoring_20261117_r1"/CASE/"deterministic"
WINDOW_SOURCE = ROOT/"code_snapshots"/weekly.WINDOW/(weekly.WINDOW+".py")
JSON_KEYS = ("complete","ledger","columns","point_totals")
ARRAY_KEYS = ("day_start_us","model_sse","valid_count")


def source_inputs():
    limits = dict(complete=32768, ledger=1048576, columns=65536, point_totals=131072,
                  day_start_us=21*8+512, model_sse=21*128*8+512, valid_count=21*128*8+512)
    rows = {}
    for key,limit in limits.items():
        name = key+(".json" if key in JSON_KEYS else ".npy")
        rows["deterministic/"+name] = dict(path=str(SOURCE/name),max_bytes=limit)
    # Original installation receipt, not the old local working copy.
    rows["window_source"] = dict(path=str(WINDOW_SOURCE),max_bytes=17355,existing_observed_size=17355)
    return rows


def window_module():
    """Import just the prior snapshot's block reader contract. Never invoke its CLI or merge."""
    row = source_inputs()["window_source"]
    path = Path(row["path"])
    if not path.is_file() or path.resolve()!=path or path.stat().st_size!=row["existing_observed_size"]:
        raise ValueError("original t38207 source differs")
    loader = importlib.util.spec_from_file_location(weekly.WINDOW,path)
    window = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(window)
    required = source_inputs()
    del required["window_source"]
    if (Path(window.__file__).resolve()!=path or (window.ROOT,window.PYTHON,window.CASE,window.NODES,window.BUDGETS)
            != (ROOT,PYTHON,CASE,NODES,BUDGETS) or not callable(window.check_block)
            or weekly.source_inputs(window)!=required):
        raise ValueError("wrong original deterministic block interface")
    return window


def expected(task,node):
    if (node not in NODES or not re.fullmatch(r"t\d+",task)
            or task in ("t30945","t30951","t30982","t38207")):
        raise ValueError("a new verification task and approved CPU node are required")
    return dict(schema=NAME,state=STATE,case=CASE,scheduler_task_id=task,node=node,uid=1004,gid=1008,
                runtime=RUNTIME,output=str(OUTPUT/CASE),source_task="t30982",primary_task="t30945",
                order="multilayer_informed_primary",unit="vehicles_per_15_minute_reporting_interval",
                calendar=["2024-02-12","2024-03-04"],calendar_days=21,weeks_one_based=True,
                original_report_days_zero_based_half_open=[[0,7],[7,14],[14,21]],
                budgets=list(BUDGETS),views=["all_network","fixed_sentinel"],valid_counts=[1326638,135669],
                raw_truth_read=False,prediction_recomputed=False,training_recomputed=False,future_read=False,
                confidence_intervals=False,deployment_selection=False,scientific_acceptance=False)


def run(task,node,window):
    """Only the seven artifacts of the original deterministic block."""
    fixed = expected(task,node)
    refs = source_inputs()
    def path(name):
        row = refs["deterministic/"+name]
        p = Path(row["path"])
        if not p.is_file() or not 0<p.stat().st_size<=row["max_bytes"]:
            raise ValueError("missing or oversized daily block member: "+name)
        return p
    metadata = [json.loads(path(key+".json").read_bytes()) for key in JSON_KEYS]
    arrays = {key:np.load(path(key+".npy"),mmap_mode="r",allow_pickle=False) for key in ARRAY_KEYS}
    result = weekly.decompose(window,*metadata,arrays)
    result["original_report_days_zero_based_half_open"] = [list(pair) for pair in result["original_report_days_zero_based_half_open"]]
    if (any(fixed[key]!=result[key] for key in fixed.keys() & result.keys())
            or [r[:2] for r in result["pooled"]] != [[k,v] for k in BUDGETS for v in fixed["views"]]
            or [r[:3] for r in result["weekly"]] != [[k,v,t] for k in BUDGETS for v in fixed["views"] for t in (1,2,3)]
            or [r[:3] for r in result["changes"]] != [[a,b,v] for a,b in weekly.CHANGES for v in fixed["views"]]):
        raise ValueError("WebTRIS weekly report identity or coordinate coverage differs")
    return {**fixed,**result}


def publish(report):
    body = (json.dumps(report,separators=(",",":"),allow_nan=False)+"\n").encode()
    if len(body)>32768:
        raise ValueError("weekly report exceeds 32 KiB")
    output = Path(OUTPUT/CASE)
    output.mkdir(parents=True,exist_ok=False)
    with (output/"complete.json").open("xb") as stream:
        stream.write(body)
    return len(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write",action="store_true",required=True)
    parser.parse_args()
    task = os.environ.get("SCHEDULEURM_TASK_ID","")
    node = socket.gethostname().split(".",1)[0]
    expected(task,node)
    if (not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or (os.getuid(),os.getgid())!=(1004,1008)
            or Path.cwd().resolve()!=Path(ROOT) or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+".py"))
            or Path(weekly.__file__).resolve()!=Path(SNAPSHOT/(weekly.__name__+".py"))
            or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or dict(python=sys.version.split()[0],numpy=np.__version__)!=RUNTIME
            or any(os.environ.get(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))
            or Path(OUTPUT/CASE).exists()):
        raise RuntimeError("Scheduleurm context, source, runtime or output differs")
    import resource
    started = time.monotonic()
    available = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
    if available < RESOURCES["ram_mib"]*1024 or not os.sched_getaffinity(0):
        raise RuntimeError("insufficient memory or CPU")
    resource.setrlimit(resource.RLIMIT_AS,(RESOURCES["ram_mib"]*1024**2,)*2)
    report = run(task,node,window_module())
    report.update(elapsed_seconds=time.monotonic()-started,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    size = publish(report)
    print(json.dumps(dict(state=STATE,scheduler_task_id=task,complete_bytes=size)))


if __name__=="__main__":
    main()
