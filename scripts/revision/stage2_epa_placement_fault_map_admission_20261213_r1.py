"""Visibility for one accepted EPA pilot's owner map. No map execution or dispatch."""
from math import isfinite
from pathlib import Path

from scripts.revision import stage2_epa_placement_fault_map_worker_20261213_r1 as worker


NAMES = tuple(Path(m.__file__).name for m in (worker, worker.inputs, worker.expansion))
STATE = "EPA_PLACEMENT_FAULT_MAP_VISIBILITY_ONLY"


def request(node, case, req, installed):
    """req must come from map_binding.request(case), not submission metadata."""
    if (node not in worker.NODES or case not in worker.CASES
            or set(req) != {"spec", "accepted_inputs", "main", "independent", "original", "checked"}
            or any(req[role].get(role) != "PASS_PLACEMENT_FAULT_PILOT_ONLY" for role in ("main", "independent"))):
        raise ValueError("accepted pilot on an approved map node required")
    worker.inputs._decisions(case, req["main"], req["independent"], req["original"], req["checked"])
    members = [dict(name=name, bytes=Path(__file__).with_name(name).stat().st_size) for name in NAMES]
    if installed != dict(state="NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", members=members,
                         first_copy_bytes_compared=True, scientific_execution=False):
        raise ValueError("three installed map sources required")
    inputs = worker.source_inputs(case, req)
    inputs["pilot.complete"]["bytes"] = req["checked"]["original_bytes"]
    modules = {k:str(worker.SNAPSHOT/name) for k,name in zip(("worker","inputs","expansion"), NAMES)}
    modules.update(pilot=str(worker.PILOT), placement=str(worker.PLACEMENT))
    return dict(node=node, case=case, pilot_task_id=req["original"]["scheduler_task_id"],
                verification_task_id=req["checked"]["scheduler_task_id"], output=str(worker.OUTPUT/case),
                inputs=inputs, modules=modules, installed=installed)


# One JSON argument. Only the installation manifest and code are opened;
# the twelve original metadata JSONs are stat-only.
NODE = r"""
import importlib.util,json,os,socket,sys,time
from pathlib import Path
q = json.loads(sys.argv[1])
node,case = q["node"],q["case"]
python,folder = Path(%r),Path(%r)
if ((socket.gethostname().split(".",1)[0],os.getuid(),os.getgid()) != (node,1004,1008)
        or Path(sys.executable).resolve()!=python.resolve() or not os.access(python,os.X_OK)
        or not sys.dont_write_bytecode
        or any(os.getenv(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
    raise RuntimeError("map node or environment differs")
def size(p):
    p = Path(p)
    if not p.is_file() or not os.access(p,os.R_OK):
        raise RuntimeError("unreadable map input: "+str(p))
    return p.stat().st_size
if (json.loads((folder/"SOURCE_READY.json").read_bytes())!=q["installed"]
        or any(size(folder/m["name"])!=m["bytes"] for m in q["installed"]["members"])):
    raise RuntimeError("map installation differs")
loader = importlib.util.spec_from_file_location(%r, folder/%r)
worker = importlib.util.module_from_spec(loader)
loader.loader.exec_module(worker)
output = Path(worker.OUTPUT/case)
if (node not in worker.NODES or worker.CASES[case]["pilot"]!=q["pilot_task_id"]
        or Path(worker.PYTHON)!=python or Path(worker.SNAPSHOT)!=folder
        or str(output)!=q["output"] or output.exists()):
    raise RuntimeError("map worker, case or output differs")
pilot = worker.load_pilot()
placement = pilot._module(pilot.source_modules()["placement"])
mods = dict(worker=worker,inputs=worker.inputs,expansion=worker.expansion,pilot=pilot,placement=placement)
paths = {k:str(Path(m.__file__).resolve()) for k,m in mods.items()}
if paths!=q["modules"] or not all(callable(f) for f in (
        worker.summarize,worker.inputs.assemble,worker.expansion.build_expansion,
        pilot.validate_spec,placement.read_json,placement.bind_orders)):
    raise RuntimeError("map imports differ")
import scipy
runtime = dict(python=sys.version.split()[0],numpy=pilot.np.__version__,scipy=scipy.__version__)
sizes = {k:size(v["path"]) for k,v in q["inputs"].items()}
mem = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
print(json.dumps(dict(state=%r,node=node,case=case,uid=os.getuid(),gid=os.getgid(),python=str(python),
    pilot_task_id=q["pilot_task_id"],verification_task_id=q["verification_task_id"],runtime=runtime,
    modules=paths,input_bytes=sizes,output=str(output),output_absent=True,mem_available_kib=mem,
    affinity_cpu_count=len(os.sched_getaffinity(0)),load1m=os.getloadavg()[0],captured_epoch=time.time(),
    data_bodies_read=False,scientific_execution=False,capacity_reserved=False),allow_nan=False,sort_keys=True))
""" % (str(worker.PYTHON), str(worker.SNAPSHOT), worker.NAME, NAMES[0], STATE)


def check(q, facts):
    """Caller checks freshness, account headroom and absence of a previous submission."""
    expected = {k:q[k] for k in ("node","case","pilot_task_id","verification_task_id","modules","output")}
    expected.update(state=STATE, uid=1004, gid=1008, python=str(worker.PYTHON), runtime=worker.RUNTIME)
    if (any(facts[k]!=v for k,v in expected.items()) or facts["output_absent"] is not True
            or any(facts[k] is not False for k in ("data_bodies_read","scientific_execution","capacity_reserved"))):
        raise ValueError("map scope, runtime or destination differs")
    sizes = facts["input_bytes"]
    if len(sizes)!=14 or set(sizes)!=set(q["inputs"]):
        raise ValueError("wrong map roles")
    for key, row in q["inputs"].items():
        n = sizes[key]
        if type(n) is not int or not 0<n<=row["max_bytes"] or n!=row.get("bytes", n):
            raise ValueError("wrong map input size: "+key)
    n, load = facts["affinity_cpu_count"], facts["load1m"]
    if (not isfinite(facts["captured_epoch"]) or not isfinite(load) or n<1
            or not 0<=load<=n-1 or facts["mem_available_kib"]<4096*1024):
        raise ValueError("insufficient observed map resources")
    return facts
