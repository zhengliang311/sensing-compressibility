"""Proposed compute-node preflight for two deployed sampling diagnostics."""
from math import isfinite
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage1b_deployed_sampling_worker_20261214_r1 as worker
import stage1b_two_actual_mask_sampling_stability_20261106_r1 as study
import stage2_three_mature_retained_service_20261112_r1 as service


STATE = "DEPLOYED_SAMPLING_VISIBILITY_ONLY"
RUNTIME = dict(python="3.10.14", numpy="2.1.3")
# Original installation inventories and the size recorded in the mask study.
SIZES = dict(study=20373, service=22586, original_input_math=20633, original_sampling_math=19565)


def members():
    files = [Path(m.__file__) for m in (worker, worker.core, worker.inputs, worker.summary)]
    return [dict(name=p.name, bytes=p.stat().st_size) for p in files]


def payload_sizes(case):
    sources = worker.inputs.source_inputs(case, study, service)
    # Both producer specifications use a 512-byte allowance for .npy headers.
    return {k: info["max_bytes"]-512 for k, info in sources.items() if info["path"].endswith(".npy")}


def request(node, case, installed):
    if node not in worker.NODES or case not in worker.inputs.TASKS:
        raise ValueError("unsupported deployed sampling case or node")
    if installed != dict(state="NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", members=members(),
                         first_copy_bytes_compared=True, scientific_execution=False):
        raise ValueError("the four deployed sampling sources are not bound")
    src = worker.inputs.source_inputs(case, study, service)
    paths = {k: r["path"] for k, r in src.items()}
    paths.update(study=str(study.SNAPSHOT / (study.NAME + ".py")),
                 service=str(service.SNAPSHOT / (service.NAME + ".py")))
    old, curve, _ = worker.inputs.TASKS[case]
    return dict(node=node, case=case, output=str(worker.OUTPUT / case), installed=installed,
                inputs=paths, runtime=RUNTIME.copy(), source_bytes=SIZES.copy(), study_task=old,
                service_task=curve, python=str(worker.PYTHON), budgets=service.CASES[case]["budgets"].copy())


# Import the four new modules and the same four historical numerical sources as
# the worker. Only the software manifest is read; data dependencies are stat-only.
NODE = r"""
import importlib,json,os,socket,sys,time
from pathlib import Path
q = json.loads(sys.argv[1])
folder = Path(%r)
if (socket.gethostname().split(".",1)[0] != q["node"] or (os.getuid(),os.getgid()) != (1004,1008)
        or not sys.dont_write_bytecode or Path(sys.executable).resolve() != Path(q["python"]).resolve()
        or any(os.getenv(k)!="1" for k in ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS"))):
    raise RuntimeError("wrong compute environment")
def size(p):
    p = Path(p)
    if not p.is_file() or not os.access(p,os.R_OK):
        raise ValueError("unreadable sampling input")
    return p.stat().st_size
if (json.loads((folder/"SOURCE_READY.json").read_bytes()) != q["installed"]
        or any(size(folder/p["name"]) != p["bytes"] for p in q["installed"]["members"])):
    raise ValueError("different software installation")
sys.path.insert(0,str(folder))
w = importlib.import_module(%r)
case = q["case"]
out = Path(w.OUTPUT/case)
if (q["node"] not in w.NODES or case not in w.inputs.TASKS or str(w.PYTHON)!=q["python"]
        or Path(w.SNAPSHOT)!=folder or out.exists() or str(out)!=q["output"]
        or not out.parent.is_dir() or not os.access(out.parent,os.W_OK|os.X_OK)
        or [Path(x.__file__).resolve() for x in (w,w.core,w.inputs,w.summary)] !=
           [folder/x["name"] for x in q["installed"]["members"]]):
    raise ValueError("sampling snapshot, case or output differs")
sizes = {k:size(p) for k,p in q["inputs"].items()}
if any(sizes[k]!=v for k,v in q["source_bytes"].items()):
    raise ValueError("different sampling dependencies")
old,service = w.original(w.STUDY),w.original(w.SERVICE)
calendar,sampling = old.load_math(case)
import numpy as np
sources = {k:v["path"] for k,v in w.inputs.source_inputs(case,old,service).items()}
sources.update(study=old.__file__,service=service.__file__)
if (sources!=q["inputs"] or sources["original_input_math"]!=calendar.__file__
        or sources["original_sampling_math"]!=sampling.__file__ or q["budgets"]!=service.CASES[case]["budgets"]
        or w.inputs.TASKS[case][:2]!=(q["study_task"],q["service_task"])):
    raise ValueError("wrong inputs or operator")
q["runtime"] = dict(python=sys.version.split()[0],numpy=np.__version__)
free = os.statvfs(out.parent)
mem = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
print(json.dumps(dict(**q,state=%r,uid=os.getuid(),gid=os.getgid(),output_absent=True,
    data_bodies_read=False,scientific_execution=False,capacity_reserved=False,
    input_bytes=sizes,mem_available_kib=mem,affinity_cpu_count=len(os.sched_getaffinity(0)),
    load1m=os.getloadavg()[0],available_bytes=free.f_bavail*free.f_frsize,captured_epoch=time.time()),
    allow_nan=False,sort_keys=True))
""" % (str(worker.SNAPSHOT), worker.NAME, STATE)


def check(q, facts):
    """The single-use caller must additionally check measurement age and queue capacity."""
    expected = dict(q, state=STATE, uid=1004, gid=1008, output_absent=True,
                    data_bodies_read=False, scientific_execution=False, capacity_reserved=False)
    if any(facts[k] != v for k, v in expected.items()):
        raise ValueError("wrong node, identity, installation, task, environment or destination")
    src = worker.inputs.source_inputs(q["case"], study, service)
    sizes, payloads = facts["input_bytes"], payload_sizes(q["case"])
    if (set(sizes) != set(q["inputs"]) or any(sizes[k] != v for k, v in SIZES.items())
            or any(not 0 < sizes[k] <= v["max_bytes"] for k, v in src.items())
            or any(sizes[k] <= required for k, required in payloads.items())):
        raise ValueError("missing or inconsistent input sizes")
    cpus, load = facts["affinity_cpu_count"], facts["load1m"]
    if (not isfinite(facts["captured_epoch"]) or not isfinite(load) or not 0 <= load <= cpus-1
            or facts["mem_available_kib"] < worker.MEMORY//1024 or facts["available_bytes"] < 128 * 1024**2):
        raise ValueError("insufficient CPU, memory or storage")
    return facts
