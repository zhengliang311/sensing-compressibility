"""EPA scenario visibility only. Expand original source paths on the chosen node."""
from math import isfinite
from pathlib import Path

from scripts.revision import stage2_epa_scenario_worker_20261213_r1 as worker


NAMES = tuple(Path(m.__file__).name for m in (worker, worker.dist, worker.records))
STATE = "EPA_SCENARIO_VISIBILITY_ONLY"
COUNTS = {worker.dist.L1: 25, worker.dist.L2: 497}


def request(node, case, installed):
    if node not in worker.NODES or case not in COUNTS:
        raise ValueError("approved EPA case and node required")
    members = [dict(name=n, bytes=Path(__file__).with_name(n).stat().st_size) for n in NAMES]
    if installed != dict(state="NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", members=members,
                         first_copy_bytes_compared=True, scientific_execution=False):
        raise ValueError("three installed scenario sources required")
    paths = {role: str(worker.SNAPSHOT/n) for role, n in zip(("worker","dist","records"), NAMES)}
    for scale in dict.fromkeys((worker.dist.L1, case)):
        name = worker.JOINS[scale]
        paths[scale] = str(worker.CODE/name/(name+".py"))
    return dict(node=node, case=case, output=str(worker.OUTPUT/case), installed=installed,
                modules=paths, join_task=worker.records.JOINS[case], input_count=COUNTS[case])


# Only the installation record and accepted binding manifests are parsed.
# All other JSONs (including complete and owner_records) are stat-only.
NODE = r"""
import importlib,json,os,socket,sys,time
from pathlib import Path
q = json.loads(sys.argv[1])
node,case = q["node"],q["case"]
python,folder = Path(%r),Path(%r)
if ((socket.gethostname().split(".",1)[0],os.getuid(),os.getgid()) != (node,1004,1008)
        or Path(sys.executable).resolve()!=python.resolve() or not os.access(python,os.X_OK)
        or not sys.dont_write_bytecode
        or any(os.getenv(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
    raise RuntimeError("scenario node or environment differs")
def size(p):
    p = Path(p)
    if not p.is_file() or not os.access(p,os.R_OK):
        raise RuntimeError("unreadable scenario input: "+str(p))
    return p.stat().st_size
if (json.loads((folder/"SOURCE_READY.json").read_bytes())!=q["installed"]
        or any(size(folder/m["name"])!=m["bytes"] for m in q["installed"]["members"])):
    raise RuntimeError("scenario installation differs")
sys.path.insert(0,str(folder))
w = importlib.import_module(%r)
output = Path(w.OUTPUT/case)
parent = output.parent if output.parent.exists() else output.parent.parent
if (node not in w.NODES or case not in w.JOINS or w.records.JOINS[case]!=q["join_task"]
        or Path(w.PYTHON)!=python or Path(w.SNAPSHOT)!=folder or str(output)!=q["output"]
        or output.exists() or not parent.is_dir() or not os.access(parent,os.W_OK|os.X_OK)):
    raise RuntimeError("scenario worker or destination differs")
join,io = w.modules(case)
mods = dict(worker=w,dist=w.dist,records=w.records)
mods.update({io.CASE:io,join.CASE:join})
paths = {k:str(Path(m.__file__).resolve()) for k,m in mods.items()}
if paths!=q["modules"] or not all(callable(f) for f in (
        io.read_json,w.source_files,w.records.recover,w.records.compact,w.dist.restore)):
    raise RuntimeError("scenario imports differ")
import scipy
runtime = dict(python=sys.version.split()[0],numpy=io.np.__version__,scipy=scipy.__version__)
binding = io.read_json(w.INPUTS,65536)
batches = io.read_json(w.BATCHES,65536) if case==w.dist.L2 else None
sources = w.source_files(join,binding,batches)
if len(sources)!=q["input_count"]:
    raise RuntimeError("incomplete scenario source list")
for source,limit in sources.items():
    if not 0<size(source)<=limit:
        raise RuntimeError("scenario input size differs: "+str(source))
mem = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
print(json.dumps(dict(state=%r,node=node,case=case,uid=os.getuid(),gid=os.getgid(),python=str(python),
    join_task=w.records.JOINS[case],runtime=runtime,modules=paths,input_count=len(sources),
    output=str(output),output_absent=True,mem_available_kib=mem,affinity_cpu_count=len(os.sched_getaffinity(0)),
    load1m=os.getloadavg()[0],captured_epoch=time.time(),data_bodies_read=False,
    scientific_execution=False,capacity_reserved=False),allow_nan=False,sort_keys=True))
""" % (str(worker.PYTHON), str(worker.SNAPSHOT), worker.NAME, STATE)


def check(q, facts):
    """Caller retains the observation, checks freshness and prevents duplicate dispatch."""
    expected = {k:q[k] for k in ("node","case","join_task","modules","output","input_count")}
    expected.update(state=STATE, uid=1004, gid=1008, python=str(worker.PYTHON), runtime=worker.RUNTIME)
    if (any(facts[k]!=v for k,v in expected.items()) or facts["output_absent"] is not True
            or any(facts[k] is not False for k in ("data_bodies_read","scientific_execution","capacity_reserved"))):
        raise ValueError("scenario scope, runtime or destination differs")
    n, load = facts["affinity_cpu_count"], facts["load1m"]
    if (not isfinite(facts["captured_epoch"]) or not isfinite(load) or n<1
            or not 0<=load<=n-1 or facts["mem_available_kib"]<4096*1024):
        raise ValueError("insufficient observed scenario resources")
    return facts
