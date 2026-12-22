"""V3 operational fold visibility only. No connection, task creation or label reads."""
import json
from math import isfinite

import sensing_v3_operational_bundle_20261213_r1 as delivery

worker = delivery.worker
PANEL = "operational"


def request(node, packet, installed, family, phase, *, prediction=None):
    """Controller supplies accepted training evidence and, for scoring, the accepted prediction summary."""
    if node not in worker.NODES:
        raise ValueError("not an approved CPU node")
    panel = packet["panel"]
    if panel not in (PANEL,"with_synthetic"):
        raise ValueError("unknown V3 panel")
    # The original eight files remain unchanged. The optional six-case packet
    # is a separate data file at the path already selected by the worker.
    operational = packet
    if panel == "with_synthetic":
        operational = dict(panel=PANEL,cases={k:packet["cases"][k] for k in delivery.TASKS})
        worker.accepted_features(packet,json.loads((delivery.LOCAL/"configs"/worker.TRAIN).read_bytes()),panel,family)
    _, members = delivery.pack(operational)
    if installed != dict(state="V3_OPERATIONAL_SOURCE_INSTALLED_ONLY", members=members,
                         first_copy_bytes_compared=True, scientific_execution=False):
        raise ValueError("missing exact V3 operational installation")
    plan = json.loads((delivery.LOCAL / "configs" / worker.PLAN).read_bytes())
    prior_task = prior_size = None
    if phase == "evaluate":
        prior = worker.specification(plan, panel, family, "predict")
        if (not prediction or prediction["spec"] != prior or prediction["schema"] != worker.NAME
                or prediction["training"] != packet or prediction["state"] != worker.STATE["predict"]
                or prediction["node"] not in worker.NODES or prediction["runtime"] != worker.RUNTIME
                or (prediction["uid"], prediction["gid"]) != (1004, 1008)
                or prediction["future_read"] is not False):
            raise ValueError("wrong preceding operational fold")
        prior_task, prior_size = prediction["scheduler_task_id"], prediction["artifact_bytes"]
        if type(prior_size) is not int or prior_size <= 0 or prior_task in delivery.TASKS.values():
            raise ValueError("wrong forecast size or prediction task")
    elif prediction is not None:
        raise ValueError("prediction cannot receive a preceding forecast")
    spec = worker.specification(plan, panel, family, phase, prior_task)
    inputs = {task:dict(path=path, max_bytes=32768) for rows in spec["response_inputs"].values()
              for task, path in rows.items()}
    if prior_size is not None:
        inputs["forecast"] = dict(path=prior["artifact"], exact_bytes=prior_size)
        inputs["prediction_summary"] = dict(path=prior["complete"], max_bytes=32768)
    return dict(node=node, spec=spec, packet=packet, installed=installed, inputs=inputs)


# The installed first two files are Python modules. Only deployment metadata is opened;
# response, prediction and prior completion files are checked by path and size only.
NODE = r"""
import importlib, json, os, pathlib, socket, sys, time
q = json.loads(sys.argv[1])
node, spec = q["node"], q["spec"]
snapshot, python = pathlib.Path(%r), pathlib.Path(%r)
modules, names = %r, %r
if (node not in %r or (socket.gethostname().split(".",1)[0], os.getuid(), os.getgid()) != (node,1004,1008)
        or pathlib.Path(sys.executable).resolve() != python.resolve() or not os.access(python, os.X_OK)
        or any(os.environ.get(k) != "1" for k in ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS"))):
    raise RuntimeError("V3 node, interpreter or threading differs")
def metadata(name):
    return json.loads((snapshot/name).read_text(encoding="utf-8"))
ready = metadata("SOURCE_READY.json")
if (ready != q["installed"] or tuple(r["name"] for r in ready["members"]) != names
        or any((snapshot/r["name"]).stat().st_size != r["bytes"] for r in ready["members"])):
    raise RuntimeError("V3 source delivery differs")
sys.path.insert(0, str(snapshot))
worker = importlib.import_module(modules[0])
bindings = {k:str(pathlib.Path(sys.modules[k].__file__).resolve()) for k in modules}
runtime = dict(python=sys.version.split()[0], numpy=worker.np.__version__)
if (bindings != {k:str(snapshot/(k+".py")) for k in modules} or runtime != worker.RUNTIME
        or pathlib.Path(worker.SNAPSHOT) != snapshot):
    raise RuntimeError("V3 source or runtime mismatch")
family, phase = spec["holdout_family"], spec["phase"]
panel = q["packet"]["panel"]
if panel not in ("operational","with_synthetic"):
    raise RuntimeError("unexpected V3 panel")
expected = worker.specification(metadata(worker.PLAN), panel, family, phase, spec["prediction_task"])
packet = metadata(panel+".training.json")
if spec != expected or q["packet"] != packet or pathlib.Path(spec["output"]).exists():
    raise RuntimeError("V3 fold scope, packet or output differs")
worker.accepted_features(packet, metadata(worker.TRAIN), panel, family)
paths = {t:p for rows in expected["response_inputs"].values() for t,p in rows.items()}
if phase == "evaluate":
    paths.update(forecast=expected["preceding"]+"/forecast.json", prediction_summary=expected["preceding"]+"/complete.json")
if paths != {k:r["path"] for k,r in q["inputs"].items()}:
    raise RuntimeError("wrong phase-specific V3 input list")
sizes = {}
for key, name in paths.items():
    path = pathlib.Path(name)
    if not path.is_file() or not os.access(path, os.R_OK):
        raise RuntimeError("unavailable V3 input: "+key)
    sizes[key] = path.stat().st_size
mem = next(int(s.split()[1]) for s in pathlib.Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
print(json.dumps(dict(state="V3_NODE_VISIBILITY_ONLY",node=node,spec=spec,source_bindings=bindings,runtime=runtime,
    input_bytes=sizes,mem_available_kib=mem,affinity_cpu_count=len(os.sched_getaffinity(0)),load1m=os.getloadavg()[0],
    captured_epoch=time.time(),response_or_forecast_read=False,scientific_execution=False,capacity_reserved=False),
    allow_nan=False,sort_keys=True))
""" % (str(worker.SNAPSHOT), str(worker.PYTHON), delivery.MODULES, delivery.NAMES, worker.NODES)


def check(query, facts):
    """Validate a single node response; freshness, queue and admission belong to the caller."""
    spec = query["spec"]
    bindings = {k:str(worker.SNAPSHOT/(k+".py")) for k in delivery.MODULES}
    if (facts["state"] != "V3_NODE_VISIBILITY_ONLY" or facts["node"] != query["node"]
            or facts["spec"] != spec or facts["source_bindings"] != bindings or facts["runtime"] != worker.RUNTIME
            or any(facts[k] is not False for k in ("response_or_forecast_read","scientific_execution","capacity_reserved"))
            or set(facts["input_bytes"]) != set(query["inputs"])):
        raise ValueError("V3 node response differs")
    for key, row in query["inputs"].items():
        size = facts["input_bytes"][key]
        if type(size) is not int or not 0 < size <= row.get("max_bytes",size) or size != row.get("exact_bytes",size):
            raise ValueError("V3 dependency size differs: "+key)
    cpu, ram = spec["resources"]["cpu_cores"], spec["resources"]["ram_mib"]
    n, load = facts["affinity_cpu_count"], facts["load1m"]
    if (not isfinite(facts["captured_epoch"]) or not isfinite(load) or not 0 <= load <= n-cpu
            or n < cpu or facts["mem_available_kib"] < ram*1024):
        raise ValueError("V3 node capacity insufficient")
    return facts
