"""Stat-only admission for one existing EPA shard on its original node."""
from math import isfinite
from pathlib import Path

from scripts.revision import stage2_epa_placement_fault_shard_check_20261213_r1 as worker
from scripts.revision import stage2_epa_placement_fault_shard_admission_20261213_r1 as prior


NAMES = (worker.NAME+".py", worker.VERIFIER+".py")
STATE = "EPA_SHARD_CHECK_VISIBILITY_ONLY"
shard, mapper = prior.worker, prior.mapper
IDENTITY = ("node", "case", "shard", "task_id", "map_task_id", "pilot_task_id", "verification_task_id", "output")


def _inputs(original):
    report = original["expected"]
    case = report["case"]
    m = original["shard_request"]["map_report"]
    copy = prior.read(f"logs/{mapper.NAME}.{case}.first_copy.json")
    if (m["pilot_task_id"] != mapper.CASES[case]["pilot"] or not 0 < copy["original_bytes"] <= 32768
            or copy != dict(state="MAP_FIRST_COPY_PENDING_ACCEPTANCE", task_id=m["scheduler_task_id"],
                            pilot_task_id=m["pilot_task_id"], verification_task_id=m["verification_task_id"],
                            node=m["node"], case=case, original=f"logs/{mapper.NAME}_originals/{case}/complete.json",
                            original_bytes=copy["original_bytes"], original_exit_code=0,
                            original_exit_token_matches=True, first_copy_bytes_compared=True, scientific_acceptance=False)):
        raise ValueError("different original map publication")
    pilot = worker.ROOT/"data"/worker.PILOT/case
    folder = shard.OUTPUT/case/report["shard"]
    files = {}
    for key, directory, name, size in (
            ("map.complete", mapper.OUTPUT/case, "complete", copy["original_bytes"]),
            ("map.map", mapper.OUTPUT/case, "map", m["map_bytes"]),
            ("shard.complete", folder, "complete", original["first_copy"]["original_bytes"])):
        files[key] = dict(path=str(directory/(name+".json")), max_bytes=size, bytes=size)
    n = report["computed_owner_coordinates"]
    for name, limit in (("owner_records", 8192*n), ("columns", 1024*n),
                        ("references", 400*len(m["controls"])*2048)):
        files["shard."+name] = dict(path=str(folder/(name+".json")), max_bytes=limit)
    for label, directory, width, extra in (
            ("pilot", pilot, 2*m["owner_counts"]["placement_pilot"], ()),
            ("shard", folder, report["daily_columns"], worker.verify.LOSSES)):
        for name in ("day_start_us", "valid_count", *extra):
            payload = 365*8*(1 if name == "day_start_us" else width)
            files[label+"."+name] = dict(path=str(directory/(name+".npy")), max_bytes=payload+512)
    return files


def request(original, installed):
    """Controller binds the original receipt, first copy and accepted map first."""
    spec = worker.specification(original, shard)
    snapshots = {}
    for mod, names in ((worker, NAMES), (shard, prior.NAMES), (mapper, prior.maps.NAMES)):
        receipt = installed if mod is worker else prior.read(f"logs/{mod.NAME}.source.prepared.json")
        members = receipt["members"]
        if (tuple(m["name"] for m in members) != names
                or receipt != dict(state="NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", members=members,
                                   first_copy_bytes_compared=True, scientific_execution=False)
                or (mod is worker and any(Path(__file__).with_name(m["name"]).stat().st_size != m["bytes"]
                                         for m in members))):
            raise ValueError("different installed check dependency: "+mod.NAME)
        snapshots[str(mod.SNAPSHOT)] = receipt
    identity = {k:spec["expected_complete"][k] for k in IDENTITY}
    return dict(identity, packed=worker.encode_request(original), snapshots=snapshots, inputs=_inputs(original))


# Only the seven modules and their deployment manifests are opened. The twelve
# data files below are measured, never loaded, during this resource observation.
NODE = r"""
import importlib.util,json,os,socket,sys,time
from pathlib import Path
q=json.loads(sys.argv[1])
python,folder=Path(%r),Path(%r)
if ((socket.gethostname().split(".",1)[0],os.getuid(),os.getgid())!=(q["node"],1004,1008)
        or Path(sys.executable).resolve()!=python.resolve() or not os.access(python,os.X_OK)
        or not sys.dont_write_bytecode
        or any(os.getenv(k)!="1" for k in ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS"))):
    raise RuntimeError("wrong original shard node or environment")
def size(path):
    p=Path(path)
    if not p.is_file() or not os.access(p,os.R_OK):
        raise RuntimeError("unreadable verification input: "+str(p))
    return p.stat().st_size
paths=set()
for directory,receipt in q["snapshots"].items():
    root=Path(directory)
    if (json.loads((root/"SOURCE_READY.json").read_bytes())!=receipt
            or any(size(root/m["name"])!=m["bytes"] for m in receipt["members"])):
        raise RuntimeError("verification source differs")
    paths.update(root/m["name"] for m in receipt["members"])
loader=importlib.util.spec_from_file_location(%r,folder/%r)
w=importlib.util.module_from_spec(loader)
loader.loader.exec_module(w)
s=w.load_worker()
m=s.load_mapper()
mods=(w,w.verify,s,s.shards,m,m.inputs,m.expansion)
if (paths!={Path(mod.__file__).resolve() for mod in mods}
        or Path(w.PYTHON)!=python or Path(w.SNAPSHOT)!=folder
        or not all(callable(f) for f in (w.check_saved,w.verify.verify_values,s.expected,m.encode,m.decode_request))):
    raise RuntimeError("wrong check imports")
work=w.specification(m.decode_request(q["packed"]),s)
identity={k:work["expected_complete"][k] for k in %r}
out=Path(work["output"])
if (any(v!=q[k] for k,v in identity.items()) or out.exists()
        or m.CASES[work["case"]]["pilot"]!=identity["pilot_task_id"]):
    raise RuntimeError("wrong node, original or occupied output")
sizes={k:size(v["path"]) for k,v in q["inputs"].items()}
import scipy
runtime=dict(python=sys.version.split()[0],numpy=w.verify.np.__version__,scipy=scipy.__version__)
mem=next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
print(json.dumps(dict(identity,state=%r,uid=os.getuid(),gid=os.getgid(),python=str(python),runtime=runtime,
    input_bytes=sizes,output_absent=True,mem_available_kib=mem,affinity_cpu_count=len(os.sched_getaffinity(0)),
    load1m=os.getloadavg()[0],captured_epoch=time.time(),data_bodies_read=False,scientific_execution=False,
    capacity_reserved=False),allow_nan=False,sort_keys=True))
""" % (str(worker.PYTHON), str(worker.SNAPSHOT), worker.NAME, NAMES[0], IDENTITY, STATE)


def check(query, facts):
    """No live claim here: freshness, exclusion and account policy belong to the caller."""
    expected = {k:query[k] for k in IDENTITY}
    expected.update(state=STATE, uid=1004, gid=1008, python=str(worker.PYTHON), runtime=worker.RUNTIME)
    if (any(facts[k] != v for k,v in expected.items()) or facts["output_absent"] is not True
            or any(facts[k] is not False for k in ("data_bodies_read", "scientific_execution", "capacity_reserved"))):
        raise ValueError("wrong stored check identity, environment or output")
    sizes = facts["input_bytes"]
    if len(sizes) != 12 or set(sizes) != set(query["inputs"]):
        raise ValueError("stored check input set differs")
    for key, row in query["inputs"].items():
        minimum = row["max_bytes"]-512 if row["path"].endswith(".npy") else 0
        n = sizes[key]
        if type(n) is not int or not minimum < n <= row["max_bytes"] or n != row.get("bytes", n):
            raise ValueError("stored check size differs: "+key)
    n, load = facts["affinity_cpu_count"], facts["load1m"]
    if (not isfinite(facts["captured_epoch"]) or not isfinite(load) or n < 1
            or not 0 <= load <= n-1 or facts["mem_available_kib"] < 4096*1024):
        raise ValueError("insufficient observed verification resources")
    return facts
