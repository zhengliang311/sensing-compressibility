"""One-shot install and Scheduleurm submission of the new seq17 midpoint check.

Only small source/configuration files are installed. Scientific scalar inputs
stay on the compute node. No old submitter or accepted-result observer is run.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as existing

ROOT = Path(__file__).resolve().parents[2]
REMOTE_ROOT = existing.ROOT
NODE = "node005"
BASE = "logs/stage1_seq17_midpoint_compare_dispatch_20261016_r1"
SNAPSHOT = "code_snapshots/stage1_seq17_half1_midpoint_compare_20261016_r1"
WORKER = "scripts/revision/stage1_seq17_half1_midpoint_compare_direct_20261016.py"
OUTPUT = REMOTE_ROOT + "/logs/stage1_seq17_half1_midpoint_compare_20261016_r1"
PYTHON = existing.transport.REMOTE_PYTHON
CLI = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"
SIGNATURE = "sensing-compressibility/seq17-half1-midpoint-compare-20261016-r1"
ACCEPTANCE = "logs/stage1_t0264_scientific_child_acceptance_20261016_r1.json"
PARENT_JSON = "figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices/all4_w10_0950_0975.json"
CHILD_JSON = "logs/stage1_t0264_terminal_originals_20261016_r1/all4_w10_09500000_09562500_recert_r2.json"

ADMISSION_SOURCE = r'''
import fcntl,json,os,pathlib,socket,sys,time
root=pathlib.Path(sys.argv[1]);snapshot=root/sys.argv[2];output=pathlib.Path(sys.argv[3]);installed=sys.argv[4]=='installed'
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node005',1004,1008):raise RuntimeError('midpoint target identity differs')
if snapshot.exists()!=installed:raise RuntimeError('new midpoint source installation state differs')
if output.exists():raise RuntimeError('new midpoint output identity occupied')
import numpy
runtime=dict(python_executable=sys.executable,python_version=sys.version.split()[0],numpy_version=numpy.__version__)
if runtime!=dict(python_executable='/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python',python_version='3.10.14',numpy_version='2.1.3'):
    raise RuntimeError('previously observed direct numerical runtime differs')
mem={line.split(':',1)[0]:int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines()}
load=os.getloadavg()[0]
if mem['MemAvailable']<2*1024**2 or load>1:raise RuntimeError('midpoint target memory/load admission held')
ignored={os.getpid()};parent=os.getppid()
while parent>1:
    ignored.add(parent)
    try:parent=int(pathlib.Path('/proc',str(parent),'stat').read_text().rsplit(')',1)[1].split()[1])
    except (OSError,ValueError):break
occupied=set();competing=[]
for directory in pathlib.Path('/proc').iterdir():
    if not directory.name.isdigit() or int(directory.name) in ignored:continue
    try:
        if directory.stat().st_uid!=1004:continue
        executable=pathlib.Path(os.readlink(directory/'exe')).name.lower()
        if not executable.startswith(('python','matlab','julia')):continue
        masks=set()
        for entry in (directory/'task').iterdir():
            if entry.name.isdigit():masks.update(os.sched_getaffinity(int(entry.name)))
        occupied.update(masks);competing.append(int(directory.name))
    except (FileNotFoundError,ProcessLookupError):continue
groups={}
for cpu in sorted(os.sched_getaffinity(0)):
    base=pathlib.Path('/sys/devices/system/cpu')/('cpu'+str(cpu))/'topology'
    key=(int((base/'physical_package_id').read_text()),int((base/'core_id').read_text()))
    groups.setdefault(key,[]).append(cpu)
def ticks():
    return {int(line.split()[0][3:]):list(map(int,line.split()[1:])) for line in pathlib.Path('/proc/stat').read_text().splitlines() if line.startswith('cpu') and line[3:4].isdigit()}
first=ticks();time.sleep(.2);last=ticks();selected=None;busy_fraction=None
for pair in sorted(groups.values(),key=min):
    if len(pair)!=2 or set(pair)&occupied:continue
    busy=0;total=0
    for cpu in pair:
        delta=[b-a for a,b in zip(first[cpu],last[cpu])]
        subtotal=sum(delta[:8]);total+=subtotal;busy+=subtotal-delta[3]-delta[4]
    if total<=0 or busy/total>.05:continue
    path=root/'.direct_locks/resources'/('node005.cpu'+str(min(pair)).zfill(3)+'.lock')
    with path.open('ab',buffering=0) as lock:
        try:fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:continue
    selected=pair;busy_fraction=busy/total;break
if selected is None:raise RuntimeError('no presently idle disjoint physical CPU core')
for relative in ('figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices/all4_w10_0950_0975.npz',
                 'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2/all4_w10_09500000_09562500_recert_r2.npz'):
    if not 0<(root/relative).stat().st_size<=262144:raise RuntimeError('required scalar input file is missing or not small')
print(json.dumps(dict(state='FRESH_TARGET_ADMISSION_PASS',node='node005',uid=1004,gid=1008,observed_at=time.time(),logical_cpus=selected,
    physical_cores=1,memory_mib=1024,minimum_available_mib=2048,mem_available_kib=mem['MemAvailable'],load1m=load,
    selected_core_busy_fraction=busy_fraction,competing_own_compute_pids=competing,runtime=runtime,
    scientific_scalar_contents_read=False),sort_keys=True))
'''


def queue_snapshot():
    queue = json.loads(existing.QUEUE_PATH.read_text(encoding="utf-8"))
    return [dict(id=task["id"], status=task["status"], node=task.get("node"),
                 require_node=task.get("require_node"), signature=task.get("signature"))
            for task in queue["tasks"] if task["status"] in ("queued", "launching", "running")
            and (task.get("node") == NODE or task.get("require_node") == NODE)]


def save(label, payload):
    path = ROOT / (BASE + "." + label + ".json")
    with path.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, sort_keys=True)
        stream.write("\n")


def request(session, label, source, *args, node=None):
    command = existing.transport.python_command(source, *args,
                  environment={"PYTHONDONTWRITEBYTECODE": "1", "OPENBLAS_NUM_THREADS": "1",
                               "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"})
    reply = session.node(node, command, timeout=60) if node else session.login(command, timeout=60)
    save(label, dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                     stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode != 0 or reply.stderr:
        raise RuntimeError(label + " incomplete; no subsequent remote action or retry")
    return json.loads(reply.stdout)


def make_binding(admission):
    acceptance = json.loads((ROOT / ACCEPTANCE).read_text(encoding="utf-8"))
    if acceptance["state"] != "SCIENTIFICALLY_ACCEPTED_CHILD_ONLY":
        raise RuntimeError("new half1 has not been accepted")
    return dict(root=REMOTE_ROOT, node=NODE, logical_cpus=admission["logical_cpus"],
                runtime=admission["runtime"], output_directory=OUTPUT,
                parent_npz_sha256="8d7b50301ad8f0467a12fbd72acdb784e0a986a58e2e68f6342e2753868e2c8a",
                accepted_npz_sha256=acceptance["npz_published_original_sha256"],
                parent_summary=json.loads((ROOT / PARENT_JSON).read_text(encoding="utf-8")),
                accepted_summary=json.loads((ROOT / CHILD_JSON).read_text(encoding="utf-8")),
                accepted_acceptance=acceptance)


def run_once():
    if Path.cwd().resolve() != ROOT.resolve():
        raise RuntimeError("run from the project root")
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", scope="NEW_SEQ17_MIDPOINT_COMPARISON",
                        snapshot=SNAPSHOT, output=OUTPUT, node=NODE, automatic_retry=False))
    if queue_snapshot():
        raise RuntimeError("target node has queued or active scheduler work")
    identities = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519")
                  for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with existing.KeyObservationSession(identities) as session:
        admission = request(session, "preinstall_admission", ADMISSION_SOURCE,
                            REMOTE_ROOT, SNAPSHOT, OUTPUT, "uninstalled", node=NODE)
        binding = make_binding(admission)
        save("binding", binding)
        worker_body = (ROOT / WORKER).read_bytes()
        binding_body = (json.dumps(binding, sort_keys=True) + "\n").encode()
        items = [dict(relative=SNAPSHOT + "/" + relative, sha256=hashlib.sha256(body).hexdigest(),
                      body_b64=base64.b64encode(body).decode()) for relative, body in
                 ((WORKER, worker_body), ("configs/compare.json", binding_body))]
        installed = request(session, "installation", existing.INSTALL_SOURCE,
                            REMOTE_ROOT, json.dumps(items))
        if (installed.get("state") != "EXCLUSIVELY_INSTALLED"
                or installed.get("files") != [dict(relative=item["relative"],
                    size=len(base64.b64decode(item["body_b64"])), sha256=item["sha256"]) for item in items]):
            raise RuntimeError("new source installation receipt differs")
        post = request(session, "postinstall_admission", ADMISSION_SOURCE,
                       REMOTE_ROOT, SNAPSHOT, OUTPUT, "installed", node=NODE)
        if post["logical_cpus"] != binding["logical_cpus"] or queue_snapshot():
            raise RuntimeError("fresh core or scheduler placement changed; hold before submit")
    # The actual worker repeats target admission after queue waiting; this is not
    # a promise that the pre-submit resource observation remains current.
    command = ("env PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 "
               + PYTHON + " -u " + REMOTE_ROOT + "/" + SNAPSHOT + "/" + WORKER
               + " --binding-json " + REMOTE_ROOT + "/" + SNAPSHOT + "/configs/compare.json"
               + " --scheduler-task-id \"$SCHEDULEURM_TASK_ID\"")
    arguments = [CLI, "submit", "--cmd", command, "--cwd", REMOTE_ROOT,
                 "--description", "V10k seq17 midpoint scalar boundary analysis",
                 "--signature", SIGNATURE, "--project", "sensing-compressibility",
                 "--require-node", NODE, "--cpu", "1", "--ram-mb", "1024", "--vram", "0",
                 "--max-auto-retry", "0", "--protect-from-auto-eviction",
                 "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none"]
    result = subprocess.run(arguments, cwd=ROOT, capture_output=True, text=True, timeout=60)
    save("submit_result", dict(returncode=result.returncode, stdout=result.stdout, stderr=result.stderr))
    if result.returncode:
        raise RuntimeError("sole Scheduleurm submit failed or uncertain; no replay")
    matches = re.findall(r"submitted (t\d+)", result.stdout, flags=re.IGNORECASE)
    if len(matches) != 1:
        raise RuntimeError("sole Scheduleurm submit identity uncertain; no replay")
    task_id = matches[0]
    queue = json.loads(existing.QUEUE_PATH.read_text(encoding="utf-8"))
    task = next(task for task in queue["tasks"] if task["id"] == task_id)
    if (task.get("signature") != SIGNATURE or task.get("require_node") != NODE
            or task.get("max_auto_retry") != 0 or task.get("ram_mb") != 1024
            or task.get("cpu_cores") != 1 or not task.get("protect_from_auto_eviction")):
        raise RuntimeError("recorded scientific task resource/identity differs; do not replay")
    report = dict(state="SUBMITTED_NEW_BOUNDARY_COMPARISON_NOT_ACCEPTED", task_id=task_id,
                  node=NODE, snapshot=SNAPSHOT, output_directory=OUTPUT,
                  automatic_retry=False, scientific_acceptance=False,
                  half2_dispatch_authorized=False, result_sync_directory=None)
    save("receipt", report)
    return report


if __name__ == "__main__":
    code = 2
    try:
        report = run_once()
        code = 0
        print(json.dumps(report, sort_keys=True))
    except Exception as exc:
        report = dict(state="HOLD_NEW_MIDPOINT_PREPARATION_NO_RECONNECT_NO_REPLAY",
                      error_type=type(exc).__name__, error=str(exc))
        try:
            save("disposition", report)
        except FileExistsError:
            pass
        print(json.dumps(report, sort_keys=True))
    finally:
        for name in existing.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    raise SystemExit(code)
