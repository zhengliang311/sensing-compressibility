"""Read-only M25 training-fold visibility. No input body or payload reads."""
from math import isfinite
from pathlib import Path

from scripts.revision import stage2_webtris_excursion_worker_20261214_r1 as worker


NAMES = tuple(Path(m.__file__).name for m in (worker, *worker.NEW))
STATE = "M25_TRAINING_EXCURSION_VISIBILITY_ONLY"
# Original ranking, analytic covariance and sample-LMMSE installation inventories.
SOURCE_BYTES = dict(ordering=13633, ranking_core=23488, shrinkage=16010, decoder=81931)


def request(node, view, installed):
    if node not in worker.NODES or view not in worker.assets.GRAPHS:
        raise ValueError("expected an M25 forward fold and CPU node")
    members = [dict(name=n, bytes=Path(__file__).with_name(n).stat().st_size) for n in NAMES]
    if installed != dict(state="NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", members=members,
                         first_copy_bytes_compared=True, scientific_execution=False):
        raise ValueError("different M25 six-member installation")
    return dict(node=node, view=view, graph_task=worker.assets.GRAPHS[view], installed=installed,
                sources={k:str(p) for k,p in worker.SOURCES.items()}, source_bytes=SOURCE_BYTES,
                output=str(worker.OUTPUT/view), input_count=15)


# Only the software installation record is opened. The fold manifest, both
# producer summaries and all 12 arrays, including scoring truth, are stat-only.
NODE = r"""
import importlib,json,os,socket,sys,time
from pathlib import Path
q = json.loads(sys.argv[1])
node,view = q["node"],q["view"]
python,folder = Path(%r),Path(%r)
if ((socket.gethostname().split(".",1)[0],os.getuid(),os.getgid())!=(node,1004,1008)
        or Path(sys.executable).resolve()!=python.resolve() or not os.access(python,os.X_OK)
        or not sys.dont_write_bytecode
        or any(os.getenv(k)!="1" for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"))):
    raise RuntimeError("wrong M25 node or environment")
def size(path):
    p = Path(path)
    if not p.is_file() or not os.access(p,os.R_OK):
        raise RuntimeError("unreadable M25 input: "+str(p))
    return p.stat().st_size
installed = q["installed"]
if (json.loads((folder/"SOURCE_READY.json").read_bytes())!=installed
        or any(size(folder/m["name"])!=m["bytes"] for m in installed["members"])):
    raise RuntimeError("M25 installation differs")
sys.path.insert(0,str(folder))
w = importlib.import_module(%r)
out = Path(w.OUTPUT/view)
parent = out.parent if out.parent.exists() else out.parent.parent
if (node not in w.NODES or w.assets.GRAPHS[view]!=q["graph_task"]
        or Path(w.PYTHON)!=python or Path(w.SNAPSHOT)!=folder
        or str(out)!=q["output"] or out.exists() or not parent.is_dir() or not os.access(parent,os.W_OK|os.X_OK)):
    raise RuntimeError("wrong M25 fold, worker or destination")
new = [str(Path(m.__file__).resolve()) for m in (w,*w.NEW)]
if (new!=[str(folder/m["name"]) for m in installed["members"]]
        or {k:str(p) for k,p in w.SOURCES.items()}!=q["sources"]
        or any(size(w.SOURCES[k])!=n for k,n in q["source_bytes"].items())):
    raise RuntimeError("M25 source installation or numerical dependencies differ")
mods = w.load_modules()
sources = {k:str(Path(m.__file__).resolve()) for k,m in mods.items()}
if sources!=q["sources"] or not all(callable(f) for f in (
        w.compute,w.assets.bind,w.fold.evaluate,w.assets.prefixes.bind,w.prediction.predict,w.metrics.score_weeks,
        mods["ordering"].complete_order,mods["ranking_core"].validate_complete_ranking,
        mods["shrinkage"].fit_training_covariance,mods["decoder"]._predict_budget)):
    raise RuntimeError("different M25 numerical imports")
import scipy
runtime = dict(python=sys.version.split()[0],numpy=w.np.__version__,scipy=scipy.__version__)
if runtime!=w.RUNTIME:
    raise RuntimeError("M25 Python or numerical library version differs")
inputs = w.assets.paths(view)
observed = {role:size(p) for role,p in inputs.items()}
space = os.statvfs(parent)
mem = next(int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemAvailable:"))
print(json.dumps(dict(state=%r,node=node,view=view,graph_task=w.assets.GRAPHS[view],uid=os.getuid(),gid=os.getgid(),
    python=str(python),runtime=runtime,new_sources=new,sources=sources,source_bytes=q["source_bytes"],
    input_count=len(inputs),inputs=inputs,input_bytes=observed,output=str(out),output_absent=True,
    mem_available_kib=mem,affinity_cpu_count=len(os.sched_getaffinity(0)),load1m=os.getloadavg()[0],
    available_bytes=space.f_bavail*space.f_frsize,captured_epoch=time.time(),data_bodies_read=False,
    scientific_execution=False,capacity_reserved=False),allow_nan=False,sort_keys=True))
""" % (str(worker.PYTHON), str(worker.SNAPSHOT), worker.NAME, STATE)


def check(q, facts):
    """Caller retains the observation and applies freshness and queue policy."""
    expected = {k:q[k] for k in ("node","view","graph_task","output","input_count","sources","source_bytes")}
    expected.update(state=STATE, uid=1004, gid=1008, python=str(worker.PYTHON), runtime=worker.RUNTIME,
                    new_sources=[str(worker.SNAPSHOT/n) for n in NAMES])
    if (any(facts[k]!=v for k,v in expected.items()) or facts["output_absent"] is not True
            or any(facts[k] is not False for k in ("data_bodies_read","scientific_execution","capacity_reserved"))):
        raise ValueError("M25 visibility scope, installation, runtime or output differs")
    t,n,_ = worker.assets.prefixes.FOLDS[q["view"]]
    # Original float64, bool, int64 ticks and <U5 station IDs; allow the
    # same .npy header margin as the original training covariance reader.
    payload = dict(train_us=t*8, held_us=1344*8, boundary_ids=n*20, graph_ids=n*20, basis=n*n*8, center=n*8)
    for block,rows in (("train",t),("held",1344)):
        for role in ("volume","model","observed"):
            payload[block+"_"+role] = rows*n*(1 if role=="observed" else 8)
    sizes = facts["input_bytes"]
    if (facts["inputs"]!=worker.assets.paths(q["view"]) or set(sizes)!=set(facts["inputs"])
            or any(not 0<sizes[k]<=65536 for k in ("boundary_complete","manifest","graph_complete"))
            or any(not count<sizes[k]<=count+512 for k,count in payload.items())):
        raise ValueError("M25 input coverage or sizes differ")
    cpus, load = facts["affinity_cpu_count"], facts["load1m"]
    if (not isfinite(facts["captured_epoch"]) or not isfinite(load) or cpus<1
            or not 0<=load<=cpus-1 or facts["mem_available_kib"]<4096*1024 or facts["available_bytes"]<32768):
        raise ValueError("insufficient measured M25 resources")
    return facts
