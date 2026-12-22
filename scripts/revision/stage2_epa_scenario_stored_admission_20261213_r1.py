"""Visibility for checking the saved EPA scenario vectors on their original node."""
from pathlib import Path

from scripts.revision import stage2_epa_scenario_admission_20261213_r1 as prior
from scripts.revision import stage2_epa_scenario_stored_20261213_r1 as worker


NAMES = (worker.NAME+".py",)
STATE = prior.STATE
SCOPE = "STORED_SCENARIO_CHECK_ONLY"


def request(original, installed, prior_installed):
    """Caller matches the original receipt, first-copy disposition and checked summary."""
    copy, report = original["first_copy"], original["expected"]
    case, task, node = copy["case"], copy["task_id"], copy["node"]
    source = prior.worker
    wanted = source.expected(case, task, node)
    size, detail = copy["original_bytes"], report["detail_bytes"]
    if (any(report[k]!=v for k,v in wanted.items()) or not 0<size<=32768 or not 0<detail<=1048576
            or copy != dict(state="SCENARIO_FIRST_COPY_PENDING_ACCEPTANCE", task_id=task,
                case=case, node=node, join_task=wanted["join_task"], original_bytes=size,
                original=f"logs/{source.NAME}_originals/{case}/complete.json", original_exit_code=0,
                original_exit_token_matches=True, first_copy_bytes_compared=True, scientific_acceptance=False)):
        raise ValueError("wrong original scenario identity, exit or output sizes")
    q = prior.request(node, case, prior_installed)
    member = dict(name=NAMES[0], bytes=Path(worker.__file__).stat().st_size)
    if (worker.PRIOR_SNAPSHOT!=source.SNAPSHOT
            or installed!=dict(state="NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", members=[member],
                               first_copy_bytes_compared=True, scientific_execution=False)):
        raise ValueError("different scenario verifier installation")
    q["modules"]["stored"] = str(worker.SNAPSHOT/NAMES[0])
    # Replace the descriptive reference by the two saved products, never send their contents.
    q.update(scope=SCOPE, task_id=task, original_bytes=size, detail_bytes=detail,
             stored_installed=installed, output=str(worker.OUTPUT/case), input_count=q["input_count"]+1)
    return q


NODE = r"""
import importlib,json,os,socket,sys,time
from pathlib import Path,PurePosixPath
q=json.loads(sys.argv[1])
node,case=q["node"],q["case"]
python,folder,old=Path(%r),Path(%r),Path(%r)
if ((socket.gethostname().split(".",1)[0],os.getuid(),os.getgid())!=(node,1004,1008)
        or Path(sys.executable).resolve()!=python.resolve() or not os.access(python,os.X_OK)
        or not sys.dont_write_bytecode
        or any(os.getenv(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
    raise RuntimeError("wrong original scenario node or environment")
def size(path):
    p=Path(path)
    if not p.is_file() or not os.access(p,os.R_OK):
        raise RuntimeError("unreadable scenario check input: "+str(p))
    return p.stat().st_size
for root,m in ((folder,q["stored_installed"]),(old,q["installed"])):
    if (json.loads((root/"SOURCE_READY.json").read_bytes())!=m
            or any(size(root/r["name"])!=r["bytes"] for r in m["members"])):
        raise RuntimeError("scenario check installation differs")
sys.path.insert(0,str(folder))
v=importlib.import_module(%r)
w=v.load_worker()
join,io=w.modules(case)
mods=dict(stored=v,worker=w,dist=w.dist,records=w.records)
mods.update({io.CASE:io,join.CASE:join})
paths={k:str(Path(m.__file__).resolve()) for k,m in mods.items()}
out=Path(v.OUTPUT/case)
parent=out.parent if out.parent.exists() else out.parent.parent
if (paths!=q["modules"] or Path(v.PYTHON)!=python or Path(v.SNAPSHOT)!=folder or Path(w.SNAPSHOT)!=old
        or not all(callable(f) for f in (v.verify,w.records._sources,w.dist._index,w.dist._losses))
        or node not in v.NODES or w.records.JOINS[case]!=q["join_task"] or str(out)!=q["output"]
        or out.exists() or not parent.is_dir() or not os.access(parent,os.W_OK|os.X_OK)):
    raise RuntimeError("scenario check imports, case or destination differ")
binding=io.read_json(w.INPUTS,65536)
batches=io.read_json(w.BATCHES,65536) if case==w.dist.L2 else None
sources=w.source_files(join,binding,batches)
del sources[PurePosixPath(join.specification()["output"])/"descriptive.json"]
if len(sources)+2!=q["input_count"]:
    raise RuntimeError("incomplete original scenario inputs")
for p,limit in sources.items():
    if not 0<size(p)<=limit:
        raise RuntimeError("original source size differs: "+str(p))
saved=w.OUTPUT/case
import scipy
runtime=dict(python=sys.version.split()[0],numpy=io.np.__version__,scipy=scipy.__version__)
mem=next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
print(json.dumps(dict(state=%r,scope=%r,task_id=q["task_id"],node=node,case=case,uid=os.getuid(),gid=os.getgid(),
    python=str(python),join_task=w.records.JOINS[case],runtime=runtime,modules=paths,input_count=len(sources)+2,
    original_bytes=size(saved/"complete.json"),detail_bytes=size(saved/"empirical.json"),
    output=str(out),output_absent=True,mem_available_kib=mem,affinity_cpu_count=len(os.sched_getaffinity(0)),
    load1m=os.getloadavg()[0],captured_epoch=time.time(),data_bodies_read=False,
    scientific_execution=False,capacity_reserved=False),allow_nan=False,sort_keys=True))
""" % (str(worker.PYTHON), str(worker.SNAPSHOT), str(worker.PRIOR_SNAPSHOT), worker.NAME, STATE, SCOPE)


def check(q, facts):
    if any(facts[k]!=q[k] for k in ("scope","task_id","original_bytes","detail_bytes")):
        raise ValueError("different original scenario or saved sizes")
    return prior.check(q, facts)
