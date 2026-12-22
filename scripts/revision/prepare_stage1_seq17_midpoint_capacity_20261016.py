"""Place the short midpoint comparison on the first truly available CPU core.

The former node005 attempts and installed files remain untouched. Whole-node
load is recorded, not treated as a one-core capacity limit. Scientific inputs,
comparison tolerances and the accepted child's provenance are unchanged.
"""

from __future__ import annotations

import base64
import hashlib
import inspect
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import continue_stage1_seq17_midpoint_installed_20261016 as installed
import prepare_stage1_seq17_midpoint_bindingfix_20261016 as prior

p = installed.prepared
ROOT = p.ROOT
REMOTE_ROOT = p.REMOTE_ROOT
BASE = "logs/stage1_seq17_midpoint_capacity_dispatch_20261016_r3"
SNAPSHOT = "code_snapshots/stage1_seq17_half1_midpoint_compare_capacity_20261016_r3"
WORKER = "scripts/revision/stage1_seq17_half1_midpoint_compare_capacity_20261016.py"
OUTPUT = REMOTE_ROOT + "/logs/stage1_seq17_half1_midpoint_compare_capacity_20261016_r3"
SIGNATURE = "sensing-compressibility/seq17-half1-midpoint-compare-capacity-20261016-r3"
CANDIDATES = ("node001", "node002", "node003", "node004", "node006")
RUNTIME = dict(python_executable=p.PYTHON, python_version="3.10.14", numpy_version="2.1.3")


def choose_core(pairs, occupied, busy, lock_available, frozen_pair=None):
    """Select an actual idle, disjoint, unlocked SMT pair, never another pair post-install."""
    candidates = [frozen_pair] if frozen_pair is not None else sorted(pairs, key=min)
    for pair in candidates:
        if (pair not in pairs or len(pair) != 2 or set(pair) & occupied
                or busy[tuple(pair)] > .05):
            continue
        if lock_available(pair):
            return pair
    return None


RESOURCE_BODY = r'''
root=pathlib.Path(sys.argv[1]);snapshot=root/sys.argv[2];output=pathlib.Path(sys.argv[3])
node=sys.argv[4];is_installed=sys.argv[5]=='installed';frozen=json.loads(sys.argv[6]);members=json.loads(sys.argv[7])
if node not in CANDIDATES or (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('capacity target node/account differs')
if output.exists():raise RuntimeError('new capacity comparison output occupied')
visible=[];wait_seconds=0
if is_installed:
    def observe():
        rows=[]
        for relative,size in members:
            path=snapshot/relative
            try:
                attrs=path.stat()
                rows.append(dict(relative=relative,exists=True,size=attrs.st_size,inode=attrs.st_ino,
                    matches=path.is_file() and attrs.st_size==size))
            except FileNotFoundError:rows.append(dict(relative=relative,exists=False,matches=False))
        return rows
    start=time.monotonic();visible=wait_for_visibility(observe,time.monotonic,time.sleep);wait_seconds=time.monotonic()-start
elif snapshot.exists():raise RuntimeError('new capacity comparison snapshot occupied')
import numpy
runtime=dict(python_executable=sys.executable,python_version=sys.version.split()[0],numpy_version=numpy.__version__)
if runtime!=EXPECTED_RUNTIME:raise RuntimeError('previously observed direct runtime differs')
for relative in ('figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices/all4_w10_0950_0975.npz',
                 'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2/all4_w10_09500000_09562500_recert_r2.npz'):
    if not 0<(root/relative).stat().st_size<=262144:raise RuntimeError('required small scalar input unavailable')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
load=os.getloadavg()[0];allowed=set(os.sched_getaffinity(0));groups={}
for cpu in sorted(allowed):
    directory=pathlib.Path('/sys/devices/system/cpu')/('cpu'+str(cpu))/'topology'
    key=tuple(int((directory/name).read_text()) for name in ('physical_package_id','core_id'))
    groups.setdefault(key,[]).append(cpu)
pairs=[]
for pair in groups.values():
    if len(pair)!=2:continue
    for cpu in pair:
        siblings=set()
        for term in pathlib.Path('/sys/devices/system/cpu', 'cpu'+str(cpu),'topology/thread_siblings_list').read_text().strip().split(','):
            ends=[int(value) for value in term.split('-')];siblings.update(range(ends[0],ends[-1]+1))
        if siblings!=set(pair):raise RuntimeError('observed physical-core topology inconsistent')
    pairs.append(pair)
ignored={os.getpid()};parent=os.getppid()
while parent>1:
    ignored.add(parent)
    parent=int(pathlib.Path('/proc',str(parent),'stat').read_text().rsplit(')',1)[1].split()[1])
occupied=set();competing=[]
for directory in pathlib.Path('/proc').iterdir():
    if not directory.name.isdigit() or int(directory.name) in ignored:continue
    try:
        if directory.stat().st_uid!=1004:continue
        stat=(directory/'stat').read_text();fields=stat.rsplit(')',1)[1].split()
        if fields[0]=='Z':continue
        comm=stat.split('(',1)[1].rsplit(')',1)[0].lower()
        seconds=(int(fields[11])+int(fields[12]))/os.sysconf('SC_CLK_TCK')
        if comm.startswith(('python','julia','rscript','java','matlab')) or (seconds>10 and comm not in {'sshd','bash','sh','sleep','tmux'}):
            for thread in (directory/'task').iterdir():
                occupied.update(os.sched_getaffinity(int(thread.name)))
            competing.append(int(directory.name))
    except (FileNotFoundError,ProcessLookupError):
        if directory.exists():raise RuntimeError('own compute thread-affinity observation incomplete')
def ticks():
    return {int(line.split()[0][3:]):list(map(int,line.split()[1:9])) for line in pathlib.Path('/proc/stat').read_text().splitlines()
        if line.startswith('cpu') and line[3:4].isdigit()}
first=ticks();time.sleep(.2);last=ticks();busy={}
for pair in pairs:
    total=used=0
    for cpu in pair:
        delta=[b-a for a,b in zip(first[cpu],last[cpu])];subtotal=sum(delta)
        if subtotal<=0:raise RuntimeError('physical-core kernel interval incomplete')
        total+=subtotal;used+=subtotal-delta[3]-delta[4]
    busy[tuple(pair)]=used/total
def lock_available(pair):
    path=root/'.direct_locks/resources'/(node+'.cpu'+str(min(pair)).zfill(3)+'.lock')
    with path.open('ab',buffering=0) as lock:
        try:fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return False
    return True
selected=choose_core(pairs,occupied,busy,lock_available,frozen) if memory>=2097152 else None
blockers=[]
if memory<2097152:blockers.append('MemAvailable_below_2GiB')
elif selected is None:blockers.append('no_idle_disjoint_unlocked_frozen_core' if frozen is not None else 'no_idle_disjoint_unlocked_core')
report=dict(state='CAPACITY_RESOURCE_OBSERVATION_COMPLETE',node=node,uid=1004,gid=1008,observed_at_epoch=time.time(),
    eligible=selected is not None,blockers=blockers,logical_cpus=selected,physical_cores=1,memory_mib=1024,minimum_available_mib=2048,
    mem_available_kib=memory,load1m=load,load_is_independent_veto=False,available_logical_cpu_count=len(allowed),
    complete_physical_core_count=len(pairs),own_compute_pids=competing,occupied_eligible_logical_cpu_count=len(occupied&allowed),
    selected_core_busy_fraction=busy[tuple(selected)] if selected is not None else None,runtime=runtime,
    installed_members=visible,visibility_wait_seconds=wait_seconds,scientific_scalar_contents_read=False)
print(json.dumps(report,sort_keys=True))
'''


def resource_source():
    return ("import fcntl,json,os,pathlib,socket,sys,time\nCANDIDATES=" + repr(CANDIDATES)
            + "\nEXPECTED_RUNTIME=" + repr(RUNTIME) + "\n" + inspect.getsource(choose_core)
            + inspect.getsource(installed.wait_for_visibility) + RESOURCE_BODY)


def save(label, value):
    with (ROOT / (BASE + "." + label + ".json")).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write("\n")


def check_new_identity(before_install=False):
    for suffix in ("installation", "actual_submit_intent", "submit_result", "receipt"):
        if (ROOT / (prior.BASE + "." + suffix + ".json")).exists():
            raise RuntimeError("prior bindingfix installation/submit record exists; no replay")
    suffixes = ("actual_submit_intent", "submit_result", "receipt") + (("installation",) if before_install else ())
    if any((ROOT / (BASE + "." + suffix + ".json")).exists() for suffix in suffixes):
        raise RuntimeError("capacity installation/submit record already exists; no replay")
    tasks = json.loads(p.existing.QUEUE_PATH.read_text(encoding="utf-8"))["tasks"]
    if any(task.get("signature") in (prior.SIGNATURE, SIGNATURE) for task in tasks):
        raise RuntimeError("prior or capacity scientific identity already has a task")


def request(session, label, source, *args, node=None):
    command = p.existing.transport.python_command(source, *args,
        environment={"PYTHONDONTWRITEBYTECODE": "1", "OPENBLAS_NUM_THREADS": "1",
                     "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"})
    reply = session.node(node, command, timeout=60) if node else session.login(command, timeout=60)
    save(label, dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                     stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError(label + " incomplete; stop all remote requests without replay")
    return json.loads(reply.stdout)


def validate_capture(report, node):
    if (report.get("state") != "CAPACITY_RESOURCE_OBSERVATION_COMPLETE"
            or (report.get("node"), report.get("uid"), report.get("gid")) != (node, 1004, 1008)
            or report.get("runtime") != RUNTIME or type(report.get("eligible")) is not bool
            or report.get("scientific_scalar_contents_read") is not False):
        raise RuntimeError("resource capture identity/completeness differs; no further remote request")
    if report["eligible"] and (report.get("mem_available_kib", 0) < 2097152
            or report.get("selected_core_busy_fraction", 1) > .05
            or not isinstance(report.get("logical_cpus"), list) or len(report["logical_cpus"]) != 2):
        raise RuntimeError("resource eligibility differs from measured conditions")


def run_once():
    if Path.cwd().resolve() != ROOT.resolve():
        raise RuntimeError("run from the project root")
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", purpose="MEASURED_DISJOINT_CORE_PLACEMENT",
                        candidates=CANDIDATES, snapshot=SNAPSHOT, output=OUTPUT, automatic_retry=False))
    check_new_identity(before_install=True)
    binding = json.loads((ROOT / (prior.BASE + ".binding.json")).read_text(encoding="utf-8"))
    identities = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519")
                  for name in ("GPU2", "GPU1", "311linux", "HPC")}
    node = None
    source = resource_source()
    with p.existing.KeyObservationSession(identities) as session:
        for candidate in CANDIDATES:
            observed = request(session, "candidate_" + candidate, source, REMOTE_ROOT,
                               SNAPSHOT, OUTPUT, candidate, "uninstalled", "null", "[]", node=candidate)
            validate_capture(observed, candidate)
            if observed["eligible"]:
                node = candidate
                binding.update(node=node, logical_cpus=observed["logical_cpus"], output_directory=OUTPUT)
                break
        if node is None:
            save("capacity_hold", dict(state="NO_OBSERVED_ELIGIBLE_CORE", candidates=CANDIDATES,
                                       scientific_submission=False))
            return dict(state="HOLD_NO_ELIGIBLE_CORE_NO_SUBMISSION", scientific_submission=False)
        save("binding", binding)
        bodies = ((WORKER, (ROOT / WORKER).read_bytes()),
                  ("configs/compare.json", (json.dumps(binding, sort_keys=True) + "\n").encode()))
        items = [dict(relative=SNAPSHOT + "/" + relative, sha256=hashlib.sha256(body).hexdigest(),
                      body_b64=base64.b64encode(body).decode()) for relative, body in bodies]
        check_new_identity(before_install=True)
        installation = request(session, "installation", p.existing.INSTALL_SOURCE, REMOTE_ROOT, json.dumps(items))
        expected = [dict(relative=item["relative"], size=len(body), sha256=item["sha256"])
                    for item, (_, body) in zip(items, bodies)]
        if installation.get("state") != "EXCLUSIVELY_INSTALLED" or installation.get("files") != expected:
            raise RuntimeError("capacity two-member installation differs; stop without replay")
        post = request(session, "postinstall_admission", source, REMOTE_ROOT, SNAPSHOT, OUTPUT, node,
                       "installed", json.dumps(binding["logical_cpus"]),
                       json.dumps([(name, len(body)) for name, body in bodies]), node=node)
        validate_capture(post, node)
        if (not post["eligible"] or post["logical_cpus"] != binding["logical_cpus"]
                or post["runtime"] != binding["runtime"]):
            raise RuntimeError("frozen core/runtime no longer eligible; no submit or other candidate")
    check_new_identity()
    command = ("env PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 "
               + p.PYTHON + " -u " + REMOTE_ROOT + "/" + SNAPSHOT + "/" + WORKER
               + " --binding-json " + REMOTE_ROOT + "/" + SNAPSHOT + "/configs/compare.json"
               + " --scheduler-task-id \"$SCHEDULEURM_TASK_ID\"")
    save("actual_submit_intent", dict(state="SOLE_SUBMIT_CONSUMED_BEFORE_CLI", signature=SIGNATURE,
                                      node=node, command=command, automatic_retry=False))
    args = [p.CLI, "submit", "--cmd", command, "--cwd", REMOTE_ROOT,
            "--description", "V10k seq17 midpoint comparison on a measured disjoint core", "--signature", SIGNATURE,
            "--project", "sensing-compressibility", "--require-node", node, "--cpu", "1", "--ram-mb", "1024",
            "--vram", "0", "--max-auto-retry", "0", "--protect-from-auto-eviction", "--allow-no-ckpt",
            "--skip-launch-staging", "--env-spec", "none"]
    try:
        reply = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        save("submit_result", dict(uncertain=True, stdout=str(exc.stdout), stderr=str(exc.stderr)))
        raise RuntimeError("capacity submit uncertain; no replay") from exc
    save("submit_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode:
        raise RuntimeError("capacity sole submit failed; no replay")
    ids = re.findall(r"submitted (t\d+)", reply.stdout, re.IGNORECASE)
    if len(ids) != 1:
        raise RuntimeError("capacity submitted identity uncertain; no replay")
    task = next(task for task in json.loads(p.existing.QUEUE_PATH.read_text())["tasks"] if task["id"] == ids[0])
    if (task.get("signature") != SIGNATURE or task.get("require_node") != node
            or task.get("max_auto_retry") != 0 or task.get("cpu_cores") != 1
            or task.get("ram_mb") != 1024 or not task.get("protect_from_auto_eviction")):
        raise RuntimeError("capacity task resource/identity differs")
    report = dict(state="SUBMITTED_CAPACITY_MIDPOINT_COMPARISON_ONCE", task_id=ids[0], node=node,
                  logical_cpus=binding["logical_cpus"], snapshot=SNAPSHOT, output_directory=OUTPUT,
                  scientific_acceptance=False, half2_dispatch_authorized=False, automatic_retry=False)
    save("receipt", report)
    return report


if __name__ == "__main__":
    code = 2
    try:
        print(json.dumps(run_once(), sort_keys=True))
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_CAPACITY_NO_RECONNECT_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
        try:
            save("disposition", report)
        except FileExistsError:
            pass
        print(json.dumps(report, sort_keys=True))
    finally:
        for name in p.existing.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    raise SystemExit(code)
