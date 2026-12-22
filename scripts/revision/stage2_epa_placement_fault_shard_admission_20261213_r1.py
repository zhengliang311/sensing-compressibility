"""Stat-only input and import admission for one new EPA fault-owner slice."""
import json
from math import isfinite
from pathlib import Path

from scripts.revision import stage2_epa_placement_fault_shard_worker_20261213_r1 as worker
from scripts.revision import stage2_epa_placement_fault_pilot_admission_20261213_r1 as prior
from scripts.revision import stage2_epa_placement_fault_map_admission_20261213_r1 as maps


NAMES = (worker.NAME+".py", Path(worker.shards.__file__).name)
STATE = "EPA_PLACEMENT_FAULT_SHARD_VISIBILITY_ONLY"
mapper, pilot = maps.worker, prior.pilot


def read(path):
    return json.loads((prior.LOCAL/path).read_bytes())


def request(node, case, req, installed):
    """Caller binds both map decisions, exact original report and disjoint ranges."""
    part = worker.coordinate(case,req)
    report = req["map_report"]
    cfg = mapper.CASES[case]
    if (node not in worker.NODES or report["pilot_task_id"]!=cfg["pilot"]
            or report["priority_plan_task"]!=cfg["priority_plan"] or report["nominal_join_task"]!=cfg["joined"]
            or report["budgets"]!=list(mapper.expansion.GRID[case])):
        raise ValueError("map sources, grid or node differ")
    copy = read(f"logs/{mapper.NAME}.{case}.first_copy.json")
    if (not 0<copy["original_bytes"]<=32768 or copy!=dict(
            state="MAP_FIRST_COPY_PENDING_ACCEPTANCE",task_id=report["scheduler_task_id"],
            pilot_task_id=cfg["pilot"],verification_task_id=report["verification_task_id"],
            node=report["node"],case=case,original=f"logs/{mapper.NAME}_originals/{case}/complete.json",
            original_bytes=copy["original_bytes"],original_exit_code=0,original_exit_token_matches=True,
            first_copy_bytes_compared=True,scientific_acceptance=False)):
        raise ValueError("original map publication differs")
    spec = read(mapper.inputs.SPEC)
    original = prior._binding(spec)
    if report["controls"]!=spec["cases"][case]["controls"]:
        raise ValueError("wrong map controls")
    sources = original["inventory"][case]["data"]
    inputs = {k:v for k,v in sources.items() if "." not in k or k.startswith("placement.")}
    for name,n in (("complete",copy["original_bytes"]),("map",report["map_bytes"])):
        inputs["map."+name] = dict(path=str(mapper.OUTPUT/case/(name+".json")),bytes=n,max_bytes=n)
    if len(inputs)!=29:
        raise ValueError("wrong shard dependencies")
    snapshots = {}
    for mod,names in ((worker,NAMES),(mapper,maps.NAMES),(pilot,prior.NAMES)):
        receipt = installed if mod is worker else read(f"logs/{mod.NAME}.source.prepared.json")
        members = receipt["members"]
        if (tuple(m["name"] for m in members)!=names
                or receipt!=dict(state="NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY",members=members,
                                first_copy_bytes_compared=True,scientific_execution=False)
                or (mod is worker and any(m["bytes"]!=Path(__file__).with_name(m["name"]).stat().st_size
                                          for m in members))):
            raise ValueError("wrong installed snapshot: "+mod.NAME)
        snapshots[str(mod.SNAPSHOT)] = receipt
    return dict(node=node,case=case,shard=part["shard"],map_task_id=copy["task_id"],
                output=str(worker.OUTPUT/case/part["shard"]),inputs=inputs,snapshots=snapshots,
                spec=spec,old_code=original["installed_code_bytes"])


# One compact JSON argument in the original single-thread environment. Only
# SOURCE_READY manifests, Python sources and the released pilot config are read.
NODE = r"""
import importlib.util,json,os,socket,sys,time
from pathlib import Path
q=json.loads(sys.argv[1])
node,case=q["node"],q["case"]
snapshot,python=Path(%r),Path(%r)
if ((socket.gethostname().split(".",1)[0],os.getuid(),os.getgid())!=(node,1004,1008)
        or Path(sys.executable).resolve()!=python.resolve() or not os.access(python,os.X_OK)
        or not sys.dont_write_bytecode
        or any(os.getenv(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
    raise RuntimeError("shard node or runtime differs")
def size(path):
    p=Path(path)
    if not p.is_file() or not os.access(p,os.R_OK):
        raise RuntimeError("unreadable shard dependency: "+str(p))
    return p.stat().st_size
for directory,receipt in q["snapshots"].items():
    root=Path(directory)
    if (json.loads((root/"SOURCE_READY.json").read_bytes())!=receipt
            or any(size(root/m["name"])!=m["bytes"] for m in receipt["members"])):
        raise RuntimeError("installed snapshot differs")
code={p:size(p) for p in q["old_code"]}
if len(code)!=15 or code!=q["old_code"]:
    raise RuntimeError("service or placement source differs")
loader=importlib.util.spec_from_file_location(%r,snapshot/%r)
worker=importlib.util.module_from_spec(loader)
loader.loader.exec_module(worker)
mapper=worker.load_mapper()
pilot=mapper.load_pilot()
if ({str(m.SNAPSHOT) for m in (worker,mapper,pilot)}!=set(q["snapshots"])
        or Path(worker.shards.__file__).resolve()!=snapshot/%r or Path(worker.PYTHON)!=python
        or node not in worker.NODES or case not in mapper.CASES):
    raise RuntimeError("shard dependencies or node differ")
spec=json.loads(Path(pilot.SNAPSHOT/(pilot.NAME+".json")).read_bytes())
pilot.validate_spec(spec)
out=Path(worker.OUTPUT/case/q["shard"])
if spec!=q["spec"] or str(out)!=q["output"] or out.exists():
    raise RuntimeError("wrong pilot spec or occupied shard")
paths=pilot.source_modules()
placement,fault=(pilot._module(paths[k]) for k in ("placement","fault"))
core=placement.modules(production=True)
loaded={str(Path(m.__file__).resolve()) for name,m in sys.modules.items()
        if name=="scripts" or name.startswith("scripts.")}
if (loaded!={p for p in code if Path(placement.ACCEPTED_SNAPSHOT) in Path(p).parents}
        or any(str(Path(m.__file__).resolve()) not in code for m in (placement,fault))
        or not all(callable(f) for f in (worker.select_piece,worker.compute,worker.shards.evaluate,
            mapper.decode_request,mapper.encode,pilot.publish,placement.bind_orders,placement.read_json,
            placement.predict_selected,placement.daily_statistics,fault.persistent_input_availability,
            core["files"].load_case,core["files"]._array,core["kernel"].ValidationBudgetInput,
            core["kernel"]._predict_budget,core["scoring"].matched_information_arrays,
            core["scoring"].hourly_matched_score))):
    raise RuntimeError("original numerical source imports differ")
files=core["files"].source_inputs(case)
folder=pilot.ROOT/"data"/spec["cases"][case]["placement"]["directory"]
files["placement.complete"]=dict(path=str(folder/"complete.json"),max_bytes=32768)
files["placement.placement_orders"]=dict(path=str(folder/"placement_orders.json"),max_bytes=524288)
for key in ("complete","map"):
    n=q["inputs"]["map."+key]["bytes"]
    files["map."+key]=dict(path=str(mapper.OUTPUT/case/(key+".json")),bytes=n,max_bytes=n)
if files!=q["inputs"]:
    raise RuntimeError("case input declarations differ")
sizes={k:size(v["path"]) for k,v in files.items()}
import scipy
runtime=dict(python=sys.version.split()[0],numpy=pilot.np.__version__,scipy=scipy.__version__)
mem=next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
print(json.dumps(dict(state=%r,node=node,case=case,shard=q["shard"],map_task_id=q["map_task_id"],
    uid=os.getuid(),gid=os.getgid(),python=str(python),runtime=runtime,old_code=code,input_bytes=sizes,
    output=str(out),output_absent=True,mem_available_kib=mem,affinity_cpu_count=len(os.sched_getaffinity(0)),
    load1m=os.getloadavg()[0],captured_epoch=time.time(),data_bodies_read=False,scientific_execution=False,
    capacity_reserved=False),allow_nan=False,sort_keys=True))
""" % (str(worker.SNAPSHOT),str(worker.PYTHON),worker.NAME,NAMES[0],NAMES[1],STATE)


def check(query, facts):
    """The controller independently binds freshness, duplicate checks and live headroom."""
    expected = {k:query[k] for k in ("node","case","shard","map_task_id","output","old_code")}
    expected.update(state=STATE,uid=1004,gid=1008,python=str(worker.PYTHON),runtime=worker.RUNTIME)
    if (any(facts[k]!=v for k,v in expected.items()) or facts["output_absent"] is not True
            or any(facts[k] is not False for k in ("data_bodies_read","scientific_execution","capacity_reserved"))):
        raise ValueError("wrong shard scope, runtime or output")
    sizes = facts["input_bytes"]
    if len(sizes)!=29 or set(sizes)!=set(query["inputs"]):
        raise ValueError("shard inputs differ")
    for role,row in query["inputs"].items():
        n = sizes[role]
        if type(n) is not int or not 0<n<=row["max_bytes"] or n!=row.get("bytes",n):
            raise ValueError("shard input size differs: "+role)
    n,load = facts["affinity_cpu_count"],facts["load1m"]
    if (not isfinite(facts["captured_epoch"]) or not isfinite(load) or n<1
            or not 0<=load<=n-1 or facts["mem_available_kib"]<4096*1024):
        raise ValueError("insufficient observed shard resources")
    return facts
