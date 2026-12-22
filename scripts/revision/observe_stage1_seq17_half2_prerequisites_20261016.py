"""One new small prerequisite observation for the unreleased seq17 second half."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as transport

ROOT = Path(__file__).resolve().parents[2]
BASE = "logs/stage1_seq17_half2_prerequisites_20261016_r1"
PREFIX = "all4_w10_09562500_09625000_recert_r2"
SNAPSHOT = "code_snapshots/stage1_v10k_seq17_half2_direct_20261016"
NODES = tuple(f"node{i:03d}" for i in range(1, 7))
NODE_SOURCE = r'''
import fcntl,json,os,pathlib,socket,sys,time
root=pathlib.Path(sys.argv[1]);node=sys.argv[2];required=json.loads(sys.argv[3])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('half2 prerequisite node/account differs')
import numpy,scipy
from petsc4py import PETSc
from slepc4py import SLEPc
runtime=dict(python=sys.version.split()[0],numpy=numpy.__version__,scipy=scipy.__version__,
             petsc=list(PETSc.Sys.getVersion()),slepc=list(SLEPc.Sys.getVersion()))
if runtime['python']!='3.10.14' or runtime['numpy']!='2.1.3' or runtime['petsc']!=[3,14,0] or runtime['slepc']!=[3,14,2] or PETSc.COMM_SELF.getSize()!=1:
    raise RuntimeError('half2 actual numerical environment differs')
files=[]
for relative in required:
    path=root/relative;attrs=path.stat()
    if not path.is_file() or attrs.st_size<=0:raise RuntimeError('required original input/source absent')
    if relative.endswith('tamu_voltage_full2016_N10000.pkl') and attrs.st_size!=2231800531:
        raise RuntimeError('original TAMU cache bytes differ')
    files.append(dict(relative=relative,size=attrs.st_size))
allowed=sorted(os.sched_getaffinity(0));groups={}
for cpu in allowed:
    p=pathlib.Path('/sys/devices/system/cpu')/('cpu'+str(cpu))/'topology'
    key=tuple(int((p/name).read_text()) for name in ('physical_package_id','core_id'))
    groups.setdefault(key,[]).append(cpu)
ignored={os.getpid()};parent=os.getppid()
while parent>1:
    ignored.add(parent)
    parent=int(pathlib.Path('/proc',str(parent),'stat').read_text().rsplit(')',1)[1].split()[1])
own=[]
for d in pathlib.Path('/proc').iterdir():
    if not d.name.isdigit() or int(d.name) in ignored:continue
    try:
        if d.stat().st_uid!=1004:continue
        stat=(d/'stat').read_text();fields=stat.rsplit(')',1)[1].split()
        if fields[0]=='Z':continue
        comm=stat.split('(',1)[1].rsplit(')',1)[0]
        if not comm.lower().startswith(('python','julia','rscript','java','matlab')):continue
        masks={};explicit=set();unbound=0
        for tid in (d/'task').iterdir():
            mask=os.sched_getaffinity(int(tid.name))
            if set(allowed).issubset(mask):unbound+=1
            else:explicit.update(mask)
        argv=(d/'cmdline').read_bytes()[:8192]
        own.append(dict(pid=int(d.name),pgid=int(fields[2]),comm=comm,
          explicit_pinned_cpus=sorted(explicit),unbound_threads=unbound,
          is_v10k=b'stage1_slepc_spectrum_slice' in argv or b'stage1_v10k_' in argv))
    except (FileNotFoundError,ProcessLookupError):
        if d.exists():raise RuntimeError('own-account process metadata incomplete')
def free(path,shared=False):
    if not path.exists():return True
    with path.open('r+b',buffering=0) as f:
        try:fcntl.flock(f.fileno(),(fcntl.LOCK_SH if shared else fcntl.LOCK_EX)|fcntl.LOCK_NB)
        except BlockingIOError:return False
        fcntl.flock(f.fileno(),fcntl.LOCK_UN);return True
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
print(json.dumps(dict(node=node,uid=os.getuid(),gid=os.getgid(),captured_at_epoch=time.time(),
 runtime=runtime,required_files=files,mem_available_kib=memory,load_1m=os.getloadavg()[0],
 logical_cpu_count=len(allowed),complete_physical_core_count=sum(len(v)==2 for v in groups.values()),
 own_compute=own,shared_guard_available=free(root/'.direct_locks/stage1_v10k.lock',True),
 node_lock_available=free(root/'.direct_locks/resources'/(node+'.v10k.lock')),
 scientific_contents_read=False,observation_complete=True),sort_keys=True))
'''


def save(label, value):
    with (ROOT / (BASE + "." + label + ".json")).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write("\n")


def request(session, label, source, *args, node=None, environment=None):
    command = transport.transport.python_command(source, *args, environment=environment)
    reply = session.node(node, command, timeout=60) if node else session.login(command, timeout=60)
    save(label, dict(selected_gateway=session.selected_gateway, stdout=reply.stdout,
                     stderr=reply.stderr, returncode=reply.returncode))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError(label + " incomplete; stop all remote actions")
    return json.loads(reply.stdout)


def run_once():
    if Path.cwd().resolve() != ROOT.resolve():
        raise RuntimeError("canonical project cwd required")
    old = json.loads((ROOT / "logs/stage1_seq17_direct_half1_control3_install_20261015_r1.json").read_text())["manifest"]
    required = list(old["scientific_dependencies"]) + [p for p in old["files"] if not p.endswith("stage1_v10k_seq17_direct_worker_20261015.py")]
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", prefix=PREFIX,
         scope="NEW_HALF2_TARGET_AND_SIX_CPU_NODE_RUNTIME_RESOURCE_OBSERVATION_ONLY", scientific_execution=False))
    save("scheduler_before", json.loads(transport.QUEUE_PATH.read_text()))
    keys = {key: Path(r"C:\Users\Liang\.ssh\id_ed25519") for key in ("GPU2", "GPU1", "311linux", "HPC")}
    environment=dict(PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
      PETSC_DIR="/cm/shared/apps/petsc-3.14.0", PETSC_ARCH="test",
      SLEPC_DIR="/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2",
      PYTHONPATH="/home/zhengliang01/scheduleurm_work/python_pkgs/slepc314-current",
      LD_LIBRARY_PATH="/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2/test/lib:/cm/shared/apps/petsc-3.14.0/test/lib")
    with transport.KeyObservationSession(keys) as session:
        account = request(session, "account", transport.ACCOUNT_SOURCE, transport.ROOT, PREFIX, SNAPSHOT, "0")
        if account["existing"] or not account["coordinate_family_complete"]:
            raise RuntimeError("new half2 target is occupied or incompletely reconciled")
        facts = [request(session, node, NODE_SOURCE, transport.ROOT, node, json.dumps(required),
                         node=node, environment=environment) for node in NODES]
    save("scheduler_after", json.loads(transport.QUEUE_PATH.read_text()))
    report=dict(state="NEW_HALF2_PREREQUISITES_OBSERVED_NOT_SUBMITTED", prefix=PREFIX,
      nodes=[dict(node=x["node"],load_1m=x["load_1m"],mem_available_kib=x["mem_available_kib"],
        own_compute_count=len(x["own_compute"]),v10k_count=sum(p["is_v10k"] for p in x["own_compute"]),
        node_lock_available=x["node_lock_available"]) for x in facts],scientific_execution=False)
    save("receipt",report)
    return report


if __name__ == "__main__":
    code=2
    try:
        print(json.dumps(run_once(),sort_keys=True));code=0
    except Exception as exc:
        report=dict(state="HOLD_PREREQUISITES_NO_REPLAY",error_type=type(exc).__name__,error=str(exc))
        try:save("disposition",report)
        except FileExistsError:pass
        print(json.dumps(report,sort_keys=True))
    finally:
        for name in transport.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    raise SystemExit(code)
