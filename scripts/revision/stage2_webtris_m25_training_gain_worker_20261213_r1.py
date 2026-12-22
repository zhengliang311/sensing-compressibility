"""M25 fixed-fit training sensitivity for 5622. No validation inputs.

The submitting controller binds both acceptance decisions for t30921 and
t46062. One task owns all prefixes and retains the per-row detail on the node.
"""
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

sys.path.insert(0,str(Path(__file__).resolve().parent))
import stage2_webtris_m25_training_gain_20261213_r1 as gain


NAME = "stage2_webtris_m25_training_gain_worker_20261213_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
CASE = "webtris_l0"
STATE = "M25_TRAINING_CONDITIONAL_GAIN_PUBLISHED_PENDING_ACCEPTANCE"
PYTHON = ROOT.parent/"conda_envs/scomp-py310/bin/python"
SNAPSHOT, OUTPUT = ROOT/"code_snapshots"/NAME, ROOT/"data"/NAME
NODES = tuple(f"node{i:03d}" for i in range(1,7))
RUNTIME = dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1")
RESOURCES = dict(cpu_cores=1,ram_mib=4096,timeout_seconds=3600)
BUDGETS = [15,37,62,74,92,111,123,149,154,185,223,246,369,372,492,520]
PROBES = ["4212","508","3802","5622"]
RAW = "stage2_webtris_raw_training_mean_20261111_r1"
SOURCES = {"support_source":(ROOT/gain.SUPPORT,11274),
           "raw_source":(ROOT/"code_snapshots"/RAW/(RAW+".py"),9815),
           "numerical_source":(ROOT/gain.NUMERICAL,81931)}
DETAIL = ("local_pattern","pattern_backward_forward","gain_l1","named_available",
          "signed_terms","fitted_log","fitted_volume")


def source_inputs(support,raw):
    files = gain.source_inputs(support,raw)
    for key,(path,size) in SOURCES.items():
        files[key] = dict(path=str(path),max_bytes=size,existing_observed_size=size)
    files["fit_complete"]["existing_observed_size"] = 6502
    files["profile_complete"]["existing_observed_size"] = 8484
    return files


def load_modules():
    """Check original source locations and APIs only; no scientific inputs."""
    modules = []
    for path,size in SOURCES.values():
        if Path(path).resolve()!=Path(path) or Path(path).stat().st_size!=size:
            raise ValueError("installed source differs: "+path.name)
        spec = importlib.util.spec_from_file_location(path.stem,str(path))
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module  # original numerical dataclasses
        spec.loader.exec_module(module)
        modules.append(module)
    support,raw,core = modules
    if (support.ROOT!=ROOT or support.CASE!=CASE or support.RAW_SOURCE!=SOURCES["raw_source"][0]
            or list(support.BUDGETS)!=BUDGETS or list(support.PROBES)!=PROBES or raw.PYTHON!=PYTHON
            or not callable(raw.validate_metadata) or not callable(support._bind_partition)
            or not callable(core._normalized_backward_error) or not callable(core._conservative_forward_error_bound)
            or (core.SOLVE_BACKWARD_ERROR_MAX,core.SOLVE_CONSERVATIVE_FORWARD_ERROR_BOUND_MAX,
                core.SHRINKAGE_POLICY)!=(1e-10,1e-4,"analytic_ledoit_wolf_spherical_tau_normalized_v1")):
        raise ValueError("wrong original training, support or numerical binding")
    return support,raw,core


def expected(task,node):
    if (node not in NODES or not re.fullmatch(r"t[0-9]+",task)
            or task in ("t7278","t11469","t30921","t30931","t30932","t46062")):
        raise ValueError("new training diagnostic task on approved CPU node required")
    return dict(schema=NAME,state=STATE,case=CASE,scheduler_task_id=task,node=node,uid=1004,gid=1008,
        output=str(OUTPUT/CASE),runtime=RUNTIME,boundary_task="t7278",ranking_task="t11469",
        partition_task="t30932",fit_task="t30921",profile_task="t46062",calendar=["2024-01-01","2024-02-12"],
        weeks=6,rows_per_week=672,stations=743,observed=2981017,budgets=BUDGETS,target="5622",
        term_order=PROBES[:3]+["all_other_available"],gain_norm="L1",contribution_unit="centered_log1p",
        budget_columns=["budget","global_pattern_start","nonempty","backward_max","forward_max",
                        "4212_retained","508_retained","3802_retained"],
        reference_columns=["week","prior_observed","no_history","prior_log_min","prior_log_max"],
        week_columns=["budget","week","gain_mean","gain_max","fitted_log_min","fitted_log_max",
                      "below_prior","above_prior","sum_4212","sum_508","sum_3802","sum_others"],
        all_probes_observed_each_row=True,empty_rows=0,excluded_rows=0,nonfinite_rows=0,
        fit_updated=False,validation_or_future_read=False,scientific_acceptance=False)


def append_budget(report,summary,retained):
    i = len(report["costs"])
    k = BUDGETS[i]
    if (any(summary[key]!=report[key] for key in ("case","target","fit_task","profile_task","term_order",
                                                  "fit_updated","validation_or_future_read","nonfinite_rows","excluded_rows"))
            or summary["budget"]!=k or not summary["patterns"]==summary["nonempty"]==gain.COST[i]
            or len(summary["weeks"])!=6 or len(retained)!=4 or retained[-1]):
        raise ValueError("wrong prefix, training ownership or missing week")
    report["costs"].append([k,summary["global_pattern_start"],summary["nonempty"],
                            summary["backward_max"],summary["forward_max"],*retained[:3]])
    refs = []
    for row in summary["weeks"]:
        if ((row["rows"],row["empty"],row["gain_defined"])!=(672,0,672)
                or row["named_available"]!=[672*flag for flag in retained[:3]]):
            raise ValueError("earlier census and training input coverage disagree")
        refs.append([row["week"],row["prior_observed"],row["no_history"],*row["earlier_log_range"]])
        report["cells"].append([k,row["week"],row["gain_mean"],row["gain_max"],*row["fitted_log_range"],
                                row["below"],row["above"],*row["signed_sums"]])
    if report.setdefault("reference",refs)!=refs:
        raise ValueError("target history differs across budgets")


def check_counts(report):
    if (len(report["costs"]),len(report["reference"]),len(report["cells"]))!=(16,6,96):
        raise ValueError("incomplete budget-week coverage")
    for w,(week,n,missing,lo,hi) in enumerate(report["reference"]):
        if ((week,n,missing)!=(w+1,672*w,0 if w else 672)
                or (w and not 0<=lo<=hi) or (not w and (lo,hi)!=(None,None))):
            raise ValueError("target prior history differs")
    for i,(k,start,count,back,forward,a,b,c) in enumerate(report["costs"]):
        if ((k,start,count)!=(BUDGETS[i],sum(gain.COST[:i]),gain.COST[i])
                or not 0<=back<=1e-10 or not 0<=forward<=1e-4):
            raise ValueError("training pattern ownership or numerical diagnostics differ")
        for w in range(6):
            budget,week,mean,peak,lo,hi,below,above,*sums = report["cells"][6*i+w]
            if ((budget,week)!=(k,w+1) or not 0<=mean<=peak or not lo<=hi or len(sums)!=4
                    or not np.isfinite([mean,peak,lo,hi,*sums]).all()
                    or any(not present and val!=0 for present,val in zip((a,b,c),sums))
                    or (w and not 0<=below<=below+above<=672) or (not w and (below,above)!=(None,None))):
                raise ValueError("gain, signed terms or range departure counts differ")


def publish(task,node,modules,started):
    import resource
    support,raw,core = modules
    report = dict(expected(task,node),costs=[],cells=[])
    metadata,arrays = {},{}
    for key,ref in source_inputs(support,raw).items():
        if key in SOURCES:
            continue
        path = Path(ref["path"])
        size = path.stat().st_size
        if not 0<size<=ref["max_bytes"] or size!=ref.get("existing_observed_size",size):
            raise ValueError("training input size differs: "+key)
        if key in gain.JSON_KEYS:
            metadata[key] = json.loads(path.read_bytes())
        else:
            arrays[key] = np.load(path,mmap_mode="r",allow_pickle=False)
    directory = Path(report["output"])
    directory.mkdir(parents=True,exist_ok=False)
    for i,k in enumerate(BUDGETS):
        summary,tables = gain.training_gain(support,raw,core,metadata,arrays,k)
        append_budget(report,summary,metadata["profile_complete"]["probe_retained_by_budget"][i])
        own = directory/f"k{k:04d}"
        own.mkdir()
        for key in DETAIL:
            with (own/(key+".npy")).open("xb") as stream:
                np.save(stream,tables[key],allow_pickle=False)
    check_counts(report)
    report.update(elapsed_seconds=time.monotonic()-started,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    body = (json.dumps(report,separators=(",",":"),allow_nan=False)+"\n").encode()
    if len(body)>32768:
        raise ValueError("gain summary exceeds 32 KiB")
    with (directory/"complete.json").open("xb") as stream:
        stream.write(body)
    return len(body)


def main():
    import resource
    import scipy
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--case",choices=[CASE],default=CASE)
    parser.add_argument("--write",action="store_true",required=True)
    parser.parse_args()
    task,node = os.environ.get("SCHEDULEURM_TASK_ID",""),socket.gethostname().split(".",1)[0]
    target = Path(expected(task,node)["output"])
    if (not os.environ.get("SCHEDULEURM_LAUNCH_TOKEN") or (os.getuid(),os.getgid())!=(1004,1008)
            or Path.cwd().resolve()!=Path(ROOT) or Path(sys.executable).resolve()!=Path(PYTHON).resolve()
            or Path(__file__).resolve()!=Path(SNAPSHOT/(NAME+".py"))
            or Path(gain.__file__).resolve()!=Path(SNAPSHOT/(gain.__name__+".py"))
            or dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__)!=RUNTIME
            or any(os.environ.get(key)!="1" for key in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))
            or target.exists()):
        raise RuntimeError("wrong training diagnostic context or occupied output")
    started = time.monotonic()
    available = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
    if available<4096*1024 or not os.sched_getaffinity(0):
        raise RuntimeError("insufficient CPU or memory")
    resource.setrlimit(resource.RLIMIT_AS,(4096*1024**2,)*2)
    size = publish(task,node,load_modules(),started)
    print(json.dumps(dict(state=STATE,task_id=task,complete_bytes=size)),flush=True)


if __name__=="__main__":
    main()
