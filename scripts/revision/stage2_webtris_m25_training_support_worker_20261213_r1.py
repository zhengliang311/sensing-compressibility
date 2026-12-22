"""Training-only M25 support census; numerical details stay on the compute node."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import sys
import time

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage2_webtris_m25_training_support_20261213_r1 as support


NAME = "stage2_webtris_m25_training_support_worker_20261213_r1"
STATE = "M25_TRAINING_SUPPORT_PUBLISHED_PENDING_ACCEPTANCE"
ROOT, CASE = support.ROOT, support.CASE
PYTHON = ROOT.parent/"conda_envs/scomp-py310/bin/python"
SNAPSHOT, OUTPUT = ROOT/"code_snapshots"/NAME, ROOT/"data"/NAME
SOURCE = SNAPSHOT/(NAME+".py")
NODES = tuple(f"node{i:03d}" for i in range(1,7))
RUNTIME = dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1")
RESOURCES = dict(cpu_cores=1,ram_mib=4096,timeout_seconds=3600)
JSON_KEYS = ("boundary_manifest","boundary_complete","partition_complete")
COLUMNS = ["budget","week","rows","target_observed","empty_rows","patterns","patterns_repeated_in_week",
           "patterns_seen_earlier","patterns_new","rows_new","available_cells","no_prior_cells",
           "below_prior_cells","above_prior_cells","cells_with_prior","target_observed_with_input"]


def source_inputs():
    """Static declarations only; compare against the installed raw binder in load_modules."""
    parent = ROOT/"data/stage1b_webtris_m25_training_boundary_20261017_r1"
    full = parent/"full_training"
    partition = ROOT/"data"/support.PARTITION/"three_cases"
    out = dict(raw_source=dict(path=str(support.RAW_SOURCE),max_bytes=9815,existing_observed_size=9815))
    for key, path in zip(JSON_KEYS,(full/"manifest.json",parent/"complete.json",partition/"complete.json")):
        out[key] = dict(path=str(path),max_bytes=32768)
    for key, filename, size in (("raw","train_volume.npy",4032*743*8),("mask","train_observed.npy",4032*743),
                                ("timestamps","train_timestamps_us.npy",4032*8),("ids","node_ids.npy",743*20)):
        out[key] = dict(path=str(full/filename),max_bytes=size+512)
    for key,(filename,shape,dtype) in support.AXES.items():
        out[key] = dict(path=str(partition/CASE/filename),max_bytes=shape[0]*np.dtype(dtype).itemsize+512)
    return out


def load_modules():
    refs = source_inputs()
    source = refs.pop("raw_source")
    path = Path(source["path"])
    if not path.is_file() or path.resolve()!=path or path.stat().st_size!=source["existing_observed_size"]:
        raise ValueError("original t30931 raw binding differs")
    spec = importlib.util.spec_from_file_location(support.RAW,path)
    raw = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(raw)
    if (support.source_inputs(raw)!=refs or raw.PYTHON!=PYTHON or not callable(raw.validate_metadata)
            or (raw.N,raw.ROWS,raw.OBSERVED)!=(support.N,support.ROWS,support.COUNT)):
        raise ValueError("raw training boundary interface differs")
    return raw


def expected(task,node):
    if node not in NODES or not re.fullmatch(r"t\d+",task) or task in ("t7278","t11469","t30931","t30932"):
        raise ValueError("expected a new task on a compute node")
    return dict(schema=NAME,state=STATE,case=CASE,scheduler_task_id=task,node=node,uid=1004,gid=1008,
                runtime=RUNTIME,output=str(OUTPUT/CASE),boundary_task="t7278",partition_task="t30932",
                ranking_task="t11469",calendar=["2024-01-01","2024-02-12"],weeks=6,rows_per_week=672,
                stations=743,observed=2981017,missing=14759,budgets=list(support.BUDGETS),
                probes=list(support.PROBES),target_id="5622",probe_mask_bits="little",columns=COLUMNS,
                weekly_columns=["week","observed","missing","zero"],
                probe_columns=["id","week","observed","zero","cells_with_prior","below_prior","above_prior"],
                calibration_performed=False,validation_or_future_read=False,scientific_acceptance=False)


def summarize(task,node,summary,tables):
    fixed = expected(task,node)
    if summary["columns"]!=COLUMNS[:-2] or any(summary[k]!=fixed[k] for k in (summary.keys() & fixed.keys())-{"columns"}):
        raise ValueError("training census identity differs")
    weekly = [[w+1,*[int(tables[key][w].sum()) for key in ("observed","missing","zero")]] for w in range(6)]
    probes = []
    for name,j in zip(support.PROBES,tables["probe_rows"],strict=True):
        for w in range(6):
            obs,zero,no,low,high = (int(tables[k][w,j]) for k in ("observed","zero","no_prior","below_prior","above_prior"))
            probes.append([name,w+1,obs,zero,obs-no,low,high])
    cells = []
    for i in range(len(support.BUDGETS)):
        segment = slice(*tables["pattern_offset"][i:i+2])
        active = tables["pattern_bits"][segment].any(axis=1)
        co = tables["pattern_target_week_counts"][segment][active].sum(axis=0)
        for w in range(6):
            row = summary["cells"][6*i+w]
            cells.append([*row,row[10]-row[11],int(co[w])])
    report = {**summary,**fixed,"weekly":weekly,"probe_weekly":probes,"cells":cells}
    check_counts(report)
    return report


def check_counts(report):
    weeks, joint = report["weekly"], np.asarray(report["joint_mask_week_counts"])
    if (len(weeks)!=6 or any(t!=w+1 or o+m!=672*743 or not 0<=z<=o for w,(t,o,m,z) in enumerate(weeks))
            or [sum(col) for col in list(zip(*weeks))[1:]]!=[2981017,14759,report["zero"]]
            or joint.shape!=(16,6) or (joint<0).any() or not (joint.sum(axis=0)==672).all()):
        raise ValueError("weekly census denominators differ")
    if len(report["probe_weekly"])!=24 or len(report["cells"])!=96 or report["columns"]!=COLUMNS:
        raise ValueError("incomplete training report")
    for i,(name,t,o,z,den,low,high) in enumerate(report["probe_weekly"]):
        probe,w = divmod(i,6)
        if ((name,t)!=(support.PROBES[probe],w+1) or o!=joint[(np.arange(16)>>probe)&1==1,w].sum()
                or not 0<=z<=o or min(low,high)<0 or not low+high<=den<=o or (not w and den)):
            raise ValueError("probe observations or prior range differs")
    target = joint[8:].sum(axis=0)
    for i,(k,cost,retained) in enumerate(zip(support.BUDGETS,report["nonempty_patterns_by_budget"],
                                             report["probe_retained_by_budget"],strict=True)):
        group = report["cells"][6*i:6*i+6]
        if (len(retained)!=4 or retained[-1] or cost!=group[0][5]+sum(r[8] for r in group[1:])-int(any(r[4] for r in group))):
            raise ValueError("nonempty mask count or target membership differs")
        for w,(budget,t,n,h,empty,p,repeated,seen,new,novel,obs,no,low,high,den,co) in enumerate(group):
            if ((budget,t,n,h)!=(k,w+1,672,target[w]) or not 0<=empty<=n or not 1<=p<=n
                    or not 0<=repeated<=min(p,n-p) or not 0<=co<=min(n-empty,h) or h-co>empty
                    or not n-empty<=obs<=(n-empty)*k or obs-no!=den or min(low,high,no)<0 or low+high>den
                    or (not w and ((seen,new,novel)!=(None,None,None) or den))
                    or (w and (seen+new!=p or not 0<=new<=novel<=n-seen or seen<0))):
                raise ValueError("budget-week coverage, prior references or joint availability differ")


def run(task,node,raw):
    refs = source_inputs()
    del refs["raw_source"]
    inputs = {}
    for key,ref in refs.items():
        path = Path(ref["path"])
        if not path.is_file() or not 0<path.stat().st_size<=ref["max_bytes"]:
            raise ValueError("missing or oversized training input: "+key)
        inputs[key] = json.loads(path.read_bytes()) if key in JSON_KEYS else np.load(path,mmap_mode="r",allow_pickle=False)
    metadata = [inputs.pop(key) for key in JSON_KEYS]
    summary,tables = support.training_support(raw,*metadata,inputs)
    return summarize(task,node,summary,tables),tables


def main():
    import resource
    import scipy
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write",action="store_true",required=True)
    parser.parse_args()
    task,node = os.environ.get("SCHEDULEURM_TASK_ID",""),socket.gethostname().split(".",1)[0]
    directory = Path(expected(task,node)["output"])
    if (not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or (os.getuid(),os.getgid())!=(1004,1008)
            or Path.cwd().resolve()!=Path(ROOT) or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or Path(__file__).resolve()!=Path(SOURCE)
            or Path(support.__file__).resolve()!=Path(SNAPSHOT/(support.__name__+".py"))
            or dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__)!=RUNTIME
            or any(os.environ.get(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))
            or directory.exists()):
        raise RuntimeError("wrong execution context or occupied output")
    started = time.monotonic()
    available = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
    if available<4096*1024 or not os.sched_getaffinity(0):
        raise RuntimeError("insufficient memory or CPU")
    resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,)*2)
    report,tables = run(task,node,load_modules())
    directory.mkdir(parents=True,exist_ok=False)
    for name,table in tables.items():
        with (directory/(name+".npy")).open("xb") as stream:
            np.save(stream,table,allow_pickle=False)
    report.update(elapsed_seconds=time.monotonic()-started,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    body = (json.dumps(report,separators=(",",":"),allow_nan=False)+"\n").encode()
    if len(body)>32768:
        raise ValueError("training summary exceeds 32 KiB")
    with (directory/"complete.json").open("xb") as stream:
        stream.write(body)
    print(json.dumps(dict(state=STATE,scheduler_task_id=task,complete_bytes=len(body))))


if __name__=="__main__":
    main()
