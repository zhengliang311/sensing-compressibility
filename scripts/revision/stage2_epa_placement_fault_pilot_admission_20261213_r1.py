"""EPA location/outage pilots: prepare a wire image and check node metadata only.

The caller supplies the separately reviewed production spec, original installation
receipt, live Scheduleurm checks and one-shot controls. No transport or submission here.
"""
import base64
import json
from math import isfinite
from pathlib import Path

from scripts.revision import stage2_epa_placement_fault_inventory_20261213_r1 as inventory


pilot, LOCAL = inventory.pilot, inventory.LOCAL
BINDING = "configs/stage2_epa_placement_fault_pilot_binding_20261213_r1.json"
REVIEW = "logs/stage2_epa_placement_fault_pilot_binding_20261213_r1_independent_review.json"
NODES = tuple("node%03d" % n for n in range(1, 7))
RUNTIME = dict(python="3.10.14", numpy="2.1.3", scipy="1.13.1")
RESOURCES = dict(cpu_cores=1, ram_mib=4096, virtual_limit_bytes=pilot.MEMORY_BYTES,
                 timeout_seconds=14400, blas_threads=1)
PAIRING = "stage2_epa_placement_fault_inputs_20261213_r1.py"
NAMES = (pilot.NAME + ".py", pilot.NAME + ".json", PAIRING)


def _binding(spec):
    """The reviewed local candidate is not itself deployable."""
    record = json.loads((LOCAL / BINDING).read_bytes())
    review = json.loads((LOCAL / REVIEW).read_bytes())
    if (review["independent"] != "PASS" or review["binding"] != BINDING
            or record["state"] != "LOCAL_CANDIDATE_PENDING_REVIEW" or record["production_ready"] is not False
            or record["snapshot"] != str(pilot.SNAPSHOT) or record["source_modules"] != pilot.source_modules()
            or tuple(m["name"] for m in record["proposed_members"]) != NAMES
            or record["runtime"]["resource_proposal_not_admission"] != RESOURCES):
        raise ValueError("wrong local pilot binding, software or review")
    pilot.validate_spec(spec)
    pending = record["worker_spec"]
    if dict(spec, state=pending["state"], production_ready=pending["production_ready"]) != pending:
        raise ValueError("released pilot differs from reviewed candidate")
    return record


def _wire(spec):
    folder = LOCAL / "scripts/revision"
    bodies = [(folder / NAMES[0]).read_bytes(),
              json.dumps(spec, sort_keys=True, separators=(",", ":"), allow_nan=False).encode(),
              (folder / PAIRING).read_bytes()]
    members = [dict(name=n, bytes=len(b)) for n, b in zip(NAMES, bodies, strict=True)]
    wire = json.dumps([dict(m, body_b64=base64.b64encode(b).decode("ascii"))
                       for m, b in zip(members, bodies, strict=True)], separators=(",", ":")).encode()
    if len(wire) > 65536:
        raise ValueError("pilot installation exceeds 64 KiB")
    return wire, members


def pack(spec):
    """Three protocol.INSTALL members, in memory only; never install the outer candidate."""
    _binding(spec)
    return _wire(spec)


def request(node, case, spec, installed):
    """Use one approved case and its own output. Original data bodies are not read."""
    if node not in NODES or case not in pilot.CASES:
        raise ValueError("one approved node and pilot case required")
    record = _binding(spec)
    _, members = _wire(spec)
    if installed != dict(state="NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", members=members,
                         first_copy_bytes_compared=True, scientific_execution=False):
        raise ValueError("original three-member installation required")
    _, mapping, receipts = inventory.read_metadata()
    resolved = inventory.inventory(case, spec, mapping, receipts)
    old_code = resolved.pop("installed_code_bytes")
    if (resolved != record["inventory"][case] or old_code != record["installed_code_bytes"]
            or len(old_code) != 15 or len(resolved["data"]) != 44):
        raise ValueError("case inventory or installed source differs")
    return dict(node=node, case=case, spec=spec, installed=installed, old_code=old_code,
                modules=record["source_modules"], inputs=resolved["data"], output=resolved["output"])


# Called with one compact JSON argument, using the original scomp-py310 and ENV.
# Only installation metadata and code are loaded. The 44 inputs are stat-only.
NODE = r"""
import importlib.util, json, os, pathlib, socket, sys, time
P = pathlib.Path
q = json.loads(sys.argv[1])
node, case = q["node"], q["case"]
snapshot, python = P(%r), P(%r)
if (node not in %r or (socket.gethostname().split(".",1)[0],os.getuid(),os.getgid()) != (node,1004,1008)
        or P(sys.executable).resolve() != python.resolve() or not os.access(python, os.X_OK)
        or not sys.dont_write_bytecode
        or any(os.getenv(k) != "1" for k in ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS"))):
    raise RuntimeError("pilot node, interpreter or environment differs")
def size(path):
    p = P(path)
    if not p.is_file() or not os.access(p, os.R_OK):
        raise RuntimeError("unavailable pilot dependency: " + str(p))
    return p.stat().st_size
def metadata(name):
    return json.loads((snapshot/name).read_text(encoding="utf-8"))
installed = metadata("SOURCE_READY.json")
if (installed != q["installed"] or tuple(m["name"] for m in installed["members"]) != %r
        or any(size(snapshot/m["name"]) != m["bytes"] for m in installed["members"])):
    raise RuntimeError("pilot snapshot differs")
code = {path:size(path) for path in q["old_code"]}
if len(code) != 15 or code != q["old_code"]:
    raise RuntimeError("original code member lengths differ")
script, config, helper = [m["name"] for m in installed["members"]]
loader = importlib.util.spec_from_file_location(P(script).stem,snapshot/script)
worker = importlib.util.module_from_spec(loader)
sys.modules[loader.name] = worker
loader.loader.exec_module(worker)
spec = metadata(config)
worker.validate_spec(spec)
output = P(worker.OUTPUT/case)
if (case not in worker.CASES or worker.source_modules() != q["modules"] or P(worker.SNAPSHOT) != snapshot
        or P(worker.PYTHON) != python or spec != q["spec"] or str(output) != q["output"] or output.exists()):
    raise RuntimeError("wrong case, paths, released spec or occupied output")
modules = {k:worker._module(v) for k,v in worker.source_modules().items()}
modules.update(modules["placement"].modules(production=True))
bindings = {k:str(P(v.__file__).resolve()) for k,v in modules.items()}
service = P(modules["placement"].ACCEPTED_SNAPSHOT)
loaded = {str(P(m.__file__).resolve()) for name,m in sys.modules.items()
          if name=="scripts" or name.startswith("scripts.")}
if loaded != {p for p in code if service in P(p).parents}:
    raise RuntimeError("original service import closure differs")
for role, methods in dict(placement=("read_json","bind_orders","predict_selected","daily_statistics"),
        fault=("persistent_fault_design","persistent_input_availability"), pairing=("pair_pilot",),
        files=("source_inputs","load_case","_array"),kernel=("ValidationBudgetInput","_predict_budget"),
        scoring=("matched_information_arrays","hourly_matched_score")).items():
    if not all(callable(getattr(modules[role],name,None)) for name in methods):
        raise RuntimeError("missing original pilot interface: " + role)
import scipy
runtime = dict(python=sys.version.split()[0],numpy=worker.np.__version__,scipy=scipy.__version__)
inputs = worker.source_inputs(case,spec,modules["files"])
if len(inputs)!=44 or inputs!=q["inputs"]:
    raise RuntimeError("case-specific pilot inputs differ")
sizes = {k:size(v["path"]) for k,v in inputs.items()}
mem = next(int(s.split()[1]) for s in P("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
print(json.dumps(dict(state="EPA_PLACEMENT_FAULT_VISIBILITY_ONLY",node=node,case=case,uid=os.getuid(),gid=os.getgid(),
    python=str(python),runtime=runtime,modules=bindings,old_code=code,input_bytes=sizes,output=str(output),
    output_absent=True,mem_available_kib=mem,affinity_cpu_count=len(os.sched_getaffinity(0)),load1m=os.getloadavg()[0],
    captured_epoch=time.time(),data_bodies_read=False,scientific_execution=False,capacity_reserved=False),
    allow_nan=False,sort_keys=True))
""" % (str(pilot.SNAPSHOT), str(pilot.PYTHON), NODES, NAMES)


def check(query, facts):
    """Freshness, full account policy and the actual resource claim remain with the controller."""
    expected = dict(query["modules"])
    for key, stem in (("files", "stage2_epa_88101_service_file_binding_20261109_r1"),
                      ("kernel", "stage2_train_only_sample_lmmse_validation"),
                      ("scoring", "stage2_epa_guideline_scoring_20261109_r1")):
        expected[key], = [path for path in query["old_code"] if Path(path).stem == stem]
    if ((facts["state"], facts["node"], facts["case"], facts["uid"], facts["gid"]) !=
            ("EPA_PLACEMENT_FAULT_VISIBILITY_ONLY", query["node"], query["case"], 1004, 1008)
            or facts["python"] != str(pilot.PYTHON) or facts["runtime"] != RUNTIME
            or facts["modules"] != expected or facts["old_code"] != query["old_code"]
            or facts["output"] != query["output"] or facts["output_absent"] is not True
            or any(facts[k] is not False for k in ("data_bodies_read","scientific_execution","capacity_reserved"))):
        raise ValueError("pilot identity, output, modules or runtime differs")
    sizes = facts["input_bytes"]
    if set(sizes) != set(query["inputs"]):
        raise ValueError("missing or extra pilot input")
    for role, row in query["inputs"].items():
        if type(sizes[role]) is not int or not 0 < sizes[role] <= row["max_bytes"]:
            raise ValueError("unavailable or oversized pilot input: " + role)
    n, load = facts["affinity_cpu_count"], facts["load1m"]
    if (not isfinite(facts["captured_epoch"]) or not isfinite(load) or n < RESOURCES["cpu_cores"]
            or not 0 <= load <= n - RESOURCES["cpu_cores"] or facts["mem_available_kib"] < 1024 * RESOURCES["ram_mib"]):
        raise ValueError("insufficient observed node resources")
    return facts
