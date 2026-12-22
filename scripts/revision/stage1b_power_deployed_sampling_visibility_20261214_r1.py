"""Stat-only data preflight and exact software imports for deployed power sampling."""
from math import isfinite, prod
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage1b_power_deployed_sampling_worker_20261214_r1 as worker
import stage1b_four_saved_sampling_stability_20261103_r1 as sampling
import stage2_three_mature_retained_service_20261112_r1 as texas
import stage2_simbench_l0_retained_service_20261114_r1 as voltage

STATE = "POWER_DEPLOYED_SAMPLING_VISIBILITY_ONLY"
SERVICES = {worker.inputs.TEXAS: texas, worker.inputs.GERMANY: voltage}
# Original sampling study inventory and the two retained service installations.
SERVICE_BYTES = {worker.inputs.TEXAS: 22586, worker.inputs.GERMANY: 16275}


def members():
    files = [Path(m.__file__) for m in (worker, worker.core, worker.inputs, worker.summary)]
    return [dict(name=p.name, bytes=p.stat().st_size) for p in files]


def payload_sizes(case):
    # All selected .npy artifacts contain 8-byte values. The original
    # SimBench ranking has no shape declaration and a larger header allowance.
    src = worker.inputs.source_inputs(case, sampling, SERVICES[case])
    return {k: 8*(1942 if (case==worker.inputs.GERMANY and k=="ranking") else prod(info["shape"])) for k,info in src.items()
            if info["path"].endswith(".npy")}


def request(node, case, installed):
    if node not in worker.NODES or case not in worker.inputs.TASKS:
        raise ValueError("unsupported deployed sampling case or node")
    if installed != dict(state="NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", members=members(),
                         first_copy_bytes_compared=True, scientific_execution=False):
        raise ValueError("the four deployed sampling sources are not bound")
    service = SERVICES[case]
    src = worker.inputs.source_inputs(case, sampling, service)
    paths = {k: v["path"] for k,v in src.items()}
    paths.update(sampling=str(sampling.SNAPSHOT / (sampling.NAME+".py")),
                 service=str(service.SNAPSHOT / (service.NAME+".py")))
    fixed, curve = worker.inputs.TASKS[case]
    return dict(node=node, case=case, output=str(worker.OUTPUT / case), installed=installed,
                inputs=paths, runtime=worker.RUNTIME.copy(),
                source_bytes=dict(sampling=19565, service=SERVICE_BYTES[case]),
                study_task="t11470" if case==worker.inputs.TEXAS else "t28572", partition_task=fixed,
                service_task=curve, python=str(worker.PYTHON), budgets=service.specification(case)["budgets"])


# Inspect the installation manifest, import the modules used by this case,
# and check file visibility. The worker alone opens the scientific inputs.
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
sampling = w.original(w.inputs.SAMPLING)
service = w.original(w.inputs.SERVICES[case])
import numpy as np
sources = {k:v["path"] for k,v in w.inputs.source_inputs(case,sampling,service).items()}
sources.update(sampling=sampling.__file__,service=service.__file__)
if (sources!=q["inputs"] or q["budgets"]!=service.specification(case)["budgets"]
        or w.core.CASES[case]["expected_budgets"]!=q["budgets"]
        or w.inputs.TASKS[case]!=(q["partition_task"],q["service_task"])
        or w.RUNTIME!=q["runtime"]):
    raise ValueError("wrong power sampling sources or grid")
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
    src = worker.inputs.source_inputs(q["case"], sampling, SERVICES[q["case"]])
    sizes, payloads = facts["input_bytes"], payload_sizes(q["case"])
    if (set(sizes) != set(q["inputs"]) or any(sizes[k] != v for k, v in q["source_bytes"].items())
            or any(not 0 < sizes[k] <= v["max_bytes"] for k, v in src.items())
            or any(sizes[k] <= required for k, required in payloads.items())):
        raise ValueError("missing or inconsistent input sizes")
    cpus, load = facts["affinity_cpu_count"], facts["load1m"]
    if (not isfinite(facts["captured_epoch"]) or not isfinite(load) or not 0 <= load <= cpus-1
            or facts["mem_available_kib"] < worker.MEMORY//1024 or facts["available_bytes"] < 128 * 1024**2):
        raise ValueError("insufficient CPU, memory or storage")
    return facts
