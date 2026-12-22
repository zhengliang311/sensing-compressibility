"""Stat-only inputs for the original-node EPA pilot verifier. No task management."""
from math import isfinite, prod

from scripts.revision import stage2_epa_placement_fault_check_20261213_r1 as worker
from scripts.revision import stage2_epa_placement_fault_pilot_admission_20261213_r1 as prior


pilot, verify = prior.pilot, worker.verify
NAMES = (worker.NAME + ".py", worker.VERIFIER + ".py")


def _stored(original, spec):
    report, case = original["expected"], original["case"]
    cfg = spec["cases"][case]
    expected = dict(source_tasks={k:v["task"] for k,v in pilot._references(case,spec).items()},
                    controls=cfg["controls"], priorities=spec["priorities"], nominal_percent=spec["nominal_percent"],
                    failed_counts=cfg["failed_counts"], realized_fractions=[n/cfg["budget"] for n in cfg["failed_counts"]],
                    json_outputs=[k+".json" for k in verify.TABLES])
    if any(report[k] != v for k,v in expected.items()):
        raise ValueError("pilot sources, controls or table list differ")
    folder = pilot.OUTPUT / case
    files = {"pilot.complete":dict(path=str(folder/"complete.json"), max_bytes=32768,
                                    existing_observed_size=original["original_bytes"])}
    for key in verify.TABLES:
        files["pilot."+key] = dict(path=str(folder/(key+".json")), max_bytes=262144)
    shapes = {"day_start_us":[365], **{k:[365,report["daily_columns"]] for k in ("valid_count", *verify.LOSSES)},
              **{k:[365,report["paired_columns"]] for k in verify.DIFFS}}
    declared = {k+".npy":dict(shape=shape,dtype="int64" if k in ("day_start_us","valid_count") else "float64")
                for k,shape in shapes.items()}
    if report["artifacts"] != declared:
        raise ValueError("stored pilot daily or paired declarations differ")
    for k,shape in shapes.items():
        files["pilot."+k] = dict(path=str(folder/(k+".npy")), max_bytes=8*prod(shape)+512)
    return files


def request(original, spec, pilot_installed, check_installed):
    """original is worker.original_request(...), built from the receipt and verified first copy."""
    work = worker.specification(original)
    case, node = work["case"], work["node"]
    source = prior.request(node, case, spec, pilot_installed)
    members = [dict(name=n, bytes=(prior.LOCAL/"scripts/revision"/n).stat().st_size) for n in NAMES]
    if check_installed != dict(state="NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", members=members,
                               first_copy_bytes_compared=True, scientific_execution=False):
        raise ValueError("two original verification modules required")
    # verify_stored opens all five role reports and tables and only the three sets of daily references.
    inputs = {k:v for k,v in source["inputs"].items() if k.partition(".")[0] in pilot.ROLES}
    if len(inputs) != 19:
        raise ValueError("unexpected original comparison input set")
    inputs.update(_stored(original,spec))
    paths = dict(worker=str(worker.SNAPSHOT/NAMES[0]), verifier=str(worker.SNAPSHOT/NAMES[1]),
                 pilot=str(pilot.SNAPSHOT/prior.NAMES[0]), placement=source["modules"]["placement"])
    return dict(node=node, case=case, original=original, spec=spec, output=work["output"], inputs=inputs,
                modules=paths, placement_bytes=source["old_code"][paths["placement"]],
                pilot_installed=pilot_installed, check_installed=check_installed)


# One compact JSON argument through the same scomp-py310 / single-thread environment.
# Only deployment JSON and Python files are opened. All 30 scientific files are stat-only.
NODE = r"""
import importlib.util,json,os,pathlib,socket,sys,time
P = pathlib.Path
q = json.loads(sys.argv[1])
node,case = q["node"],q["case"]
python,checkdir,pilotdir = P(%r),P(%r),P(%r)
if (node != q["original"]["node"] or node not in %r
        or (socket.gethostname().split(".",1)[0],os.getuid(),os.getgid()) != (node,1004,1008)
        or P(sys.executable).resolve()!=python.resolve() or not os.access(python,os.X_OK)
        or not sys.dont_write_bytecode
        or any(os.getenv(k)!="1" for k in ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS"))):
    raise RuntimeError("original verification node or environment differs")
def size(p):
    p = P(p)
    if not p.is_file() or not os.access(p,os.R_OK):
        raise RuntimeError("unreadable verification input: "+str(p))
    return p.stat().st_size
for folder,receipt in ((checkdir,q["check_installed"]),(pilotdir,q["pilot_installed"])):
    if (json.loads((folder/"SOURCE_READY.json").read_bytes())!=receipt
            or any(size(folder/m["name"])!=m["bytes"] for m in receipt["members"])):
        raise RuntimeError("pilot or verifier source differs")
def load(folder,name):
    loader = importlib.util.spec_from_file_location(P(name).stem,folder/name)
    mod = importlib.util.module_from_spec(loader)
    sys.modules[loader.name] = mod
    loader.loader.exec_module(mod)
    return mod
worker = load(checkdir,%r)
pilot = load(pilotdir,%r)
spec = json.loads((pilotdir/%r).read_bytes())
pilot.validate_spec(spec)
work = worker.specification(q["original"])
output = P(work["output"])
if (spec!=q["spec"] or case!=work["case"] or str(output)!=q["output"] or output.exists()
        or P(worker.PYTHON)!=python or P(worker.SNAPSHOT)!=checkdir or P(pilot.SNAPSHOT)!=pilotdir):
    raise RuntimeError("verification scope, configuration or destination differs")
placement_path = pilot.source_modules()["placement"]
if size(placement_path)!=q["placement_bytes"]:
    raise RuntimeError("original placement source differs")
placement = pilot._module(placement_path)
modules = dict(worker=worker,verifier=worker.verify,pilot=pilot,placement=placement)
paths = {k:str(P(m.__file__).resolve()) for k,m in modules.items()}
if paths!=q["modules"] or not all(callable(f) for f in (
        worker.check_saved,worker.verify.verify_stored,pilot._bind_sources,pilot._widths,placement.bind_orders)):
    raise RuntimeError("verification imports differ")
import scipy
runtime = dict(python=sys.version.split()[0],numpy=worker.verify.np.__version__,scipy=scipy.__version__)
sizes = {k:size(v["path"]) for k,v in q["inputs"].items()}
mem = next(int(s.split()[1]) for s in P("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
print(json.dumps(dict(state="EPA_PILOT_CHECK_VISIBILITY_ONLY",node=node,uid=os.getuid(),gid=os.getgid(),
    case=case,task_id=q["original"]["task_id"],python=str(python),runtime=runtime,modules=paths,
    input_bytes=sizes,output=str(output),output_absent=True,mem_available_kib=mem,
    affinity_cpu_count=len(os.sched_getaffinity(0)),load1m=os.getloadavg()[0],captured_epoch=time.time(),
    data_bodies_read=False,scientific_execution=False,capacity_reserved=False),allow_nan=False,sort_keys=True))
""" % (str(worker.PYTHON),str(worker.SNAPSHOT),str(pilot.SNAPSHOT),prior.NODES,NAMES[0],prior.NAMES[0],prior.NAMES[1])


def check(query, facts):
    """The caller separately measures elapsed time, account headroom and duplicate attempts."""
    expected = dict(state="EPA_PILOT_CHECK_VISIBILITY_ONLY",node=query["original"]["node"],
                    uid=1004,gid=1008,case=query["case"],task_id=query["original"]["task_id"],
                    python=str(worker.PYTHON),runtime=worker.RUNTIME,modules=query["modules"],output=query["output"])
    if (any(facts[k]!=v for k,v in expected.items()) or facts["output_absent"] is not True
            or any(facts[k] is not False for k in ("data_bodies_read","scientific_execution","capacity_reserved"))):
        raise ValueError("verification node, source, task or output differs")
    sizes = facts["input_bytes"]
    if len(sizes) != 30 or set(sizes) != set(query["inputs"]):
        raise ValueError("wrong stored verification input set")
    for role,row in query["inputs"].items():
        # All 15 NPY limits are declared payload size + at most 512 header bytes.
        minimum = row["max_bytes"]-512 if row["path"].endswith(".npy") else 0
        if (type(sizes[role]) is not int or not minimum < sizes[role] <= row["max_bytes"]
                or sizes[role] != row.get("existing_observed_size",sizes[role])):
            raise ValueError("stored verification size differs: "+role)
    n,load = facts["affinity_cpu_count"], facts["load1m"]
    if (not isfinite(facts["captured_epoch"]) or not isfinite(load) or n<1
            or not 0<=load<=n-1 or facts["mem_available_kib"]<4096*1024):
        raise ValueError("insufficient observed verification resources")
    return facts
