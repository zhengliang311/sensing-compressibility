"""Launch one bounded parallel V10k child beside the frozen active slot-2 run.

The default invocation is read-only.  ``--launch`` is single-use: after the
parallel transition claim is created, every ambiguous outcome is reported as
UNKNOWN_ACTIVE and must be reconciled rather than retried.
"""

from __future__ import annotations

import argparse
import ast
import base64
import hashlib
import json
import math
import secrets
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import dispatch_stage1_v10k_direct_via_gpu2_r2 as direct
import stage1_v10k_slot2_r3 as slot2

PREFIX = "all4_w10_09750000_09875000_recert_r2"
LOWER, UPPER = 0.975, 0.9875
RUNNER_REL = Path("scripts/revision/stage1_v10k_parallel_runner_v3.py")
SOLVER_REL = Path("scripts/revision/stage1_slepc_spectrum_slice.py")
LOCAL_ROOT = direct.LOCAL_ROOT
ROOT = direct.REMOTE_ROOT
CPU_NODES = tuple(f"node{i:03d}" for i in range(2, 7))
EXECUTION_PROTOCOL = "parallel_v3"
RESOURCE_LOCK_PROTOCOL = "one_v10k_per_node_plus_12_cpu_locks_v1"
BATCH_ID = "stage1_v10k_parallel_v3_20260901"
MAX_CONCURRENT_EXECUTIONS = 3

ACTIVE_PREFIX = "all4_w10_07500000_07750000_recert_r3"
ACTIVE_RUN_ID = "slot2_07500000_07750000_r3_20260913T143813Z"
ACTIVE_NODE = "node001"
ACTIVE_CPUS = (0, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12)
ACTIVE_IDENTITIES = {
    "supervisor": (303005, 157649495),
    "time_wrapper": (303030, 157650251),
    "python_solver": (303031, 157650253),
}
ACTIVE_BOOT_ID = "26cfeb69-1acd-406a-bb76-0b63763f48da"
ACTIVE_RUNNER_SHA256 = "cc8db424a00bc58d0f3e0901172bcd9bdebf3a73da25cbf09789ebcf2a8b6cf4"
ACTIVE_BUNDLE_MANIFEST_SHA256 = "112b76081153935c95a8c63ddd0dad0fc2b96fbfd25c786aa87be4bd00c0fcfc"
ACTIVE_SOLVER_SHA256 = "450459815d115f22a819183c1c8420529ab4c75b51083eea831d62e787d81390"
ACTIVE_TERMINAL_AT = "2026-09-14T04:29:38Z"
ACTIVE_TERMINAL_HASHES = {
    "json": "9babf21a46188f3e47eda25542c716546afd5f6754558956ebb72677bd6f0dc2",
    "npz": "112f2a87d9d6b0097e68a1356d412886f110f9725c2dd7652d08257ba3141b97",
    "time": "bc7a72677662d82e20b8c112a6a07edcf129c42ed10c83d309d51d04e2c803c0",
}
ACTIVE_TERMINAL_VALIDATION = {
    "captured_energy_fraction": 0.017474149703536567,
    "eigenvalue_min": 0.7500304916676709,
    "eigenvalue_max": 0.7749167779329489,
    "n_eigenpairs": 245,
    "relative_residual_max": 1.4323793178329385e-08,
}
HEARTBEAT_MAX_AGE_SECONDS = 900
ADMISSION_LOCK = f"{ROOT}/.direct_locks/stage1_v10k_admission_v3.lock"
ADMISSION_HOLD_SECONDS = 1800


NODE_PROBE = r"""
import json, os, pathlib, re, socket, subprocess, time
P = pathlib.Path
active=[]
for p in P('/proc').glob('[0-9]*'):
    try:
        argv=(p/'cmdline').read_bytes().split(b'\0')
        names=[P(os.fsdecode(a)).name.encode() for a in argv if a]
        if any(re.search(rb'(stage1_(v10k|slepc)|ACTIVSg10k)', a) for a in names):
            active.append(int(p.name))
    except (OSError, ValueError):
        continue
def times():
    out={}
    for line in P('/proc/stat').read_text().splitlines():
        f=line.split()
        if re.fullmatch(r'cpu\d+',f[0]):
            v=list(map(int,f[1:])); out[int(f[0][3:])]=(sum(v),v[3]+v[4])
    return out
a=times(); time.sleep(1); b=times()
busy={i: 1-(b[i][1]-a[i][1])/(b[i][0]-a[i][0]) for i in a if b[i][0]>a[i][0]}
cores={}
for i in sorted(os.sched_getaffinity(0)):
    t=P('/sys/devices/system/cpu')/f'cpu{i}'/'topology'
    key=((t/'physical_package_id').read_text().strip(),(t/'core_id').read_text().strip())
    cores.setdefault(key,[]).append(i)
groups=sorted((max(busy.get(i,1) for i in group),group) for group in cores.values())
selected=groups[:12]
mem={}
for line in P('/proc/meminfo').read_text().splitlines():
    f=line.split()
    if f[0] in ('MemAvailable:','MemTotal:'): mem[f[0].rstrip(':')]=int(f[1])
node=socket.gethostname().split('.')[0]
q=subprocess.run(['/cm/shared/apps/slurm/19.05.7/bin/squeue','-h','-w',node,'-o','%i'],capture_output=True,text=True)
if q.returncode: raise RuntimeError('scheduler query failed: '+q.stderr)
print(json.dumps(dict(node=node,active=sorted(active),queue=q.stdout.split(),
    logical_cpus=os.cpu_count(),load1=float(P('/proc/loadavg').read_text().split()[0]),
    mem_available_kib=mem['MemAvailable'],cpus=[g[1][0] for g in selected],
    core_busy=[g[0] for g in selected])))
"""


CLUSTER_V10K_QUEUE_PROBE = r"""
import json, re, subprocess
command=['/cm/shared/apps/slurm/19.05.7/bin/squeue','-h','-u','zhengliang01',
         '-o','%A|%u|%j|%T|%N|%R']
result=subprocess.run(command,capture_output=True,text=True)
if result.returncode: raise RuntimeError('cluster scheduler query failed: '+result.stderr)
pattern=re.compile(r'(?:slepc|v10k|s1.*slice|stage1.*slice)',re.I)
conflicts=[]
for line in result.stdout.splitlines():
    fields=line.split('|',5)
    if len(fields)>=4 and pattern.search(fields[2]): conflicts.append(line)
print(json.dumps({'conflicts':conflicts},sort_keys=True))
if conflicts: raise SystemExit(45)
"""


PATH_PROBE = r"""
import json, os, pathlib, sys
r=pathlib.Path(sys.argv[1]); prefix=sys.argv[2]
result=r/'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2'
targets=list(result.glob(prefix+'*'))+list((r/'logs').glob(prefix+'*'))
for rel in ['.direct_claims/stage1_v10k/'+prefix,
            '.direct_launch_intents/stage1_v10k/'+prefix+'.json',
            '.direct_transition_claims/stage1_v10k_by_prefix/'+prefix+'.json',
            '.direct_locks/stage1_v10k_orphan_block.json']:
    if (r/rel).exists(): targets.append(r/rel)
orphans=r/'.direct_locks/stage1_v10k_orphans'
orphan_entries=[] if not orphans.exists() else [str(p) for p in orphans.iterdir()]
required=['data/path_b_cache_fullscale/tamu_voltage_full2016_N10000.pkl',
          'configs/fullscale_systems_registry.csv']
missing=[s for s in required if not (r/s).is_file() or not os.access(r/s,os.R_OK)]
disk=os.statvfs(r)
print(json.dumps(dict(targets=[str(p) for p in targets],missing=missing,
    orphan_entries=orphan_entries,cache_bytes=(r/required[0]).stat().st_size,
    free_disk_kib=disk.f_bavail*disk.f_frsize//1024)))
"""


ACTIVE_AUX_PROBE = r"""
import hashlib, json, pathlib, sys
r=pathlib.Path(sys.argv[1]); run_id=sys.argv[2]; prefix=sys.argv[3]
run_dir=r/'.direct_runs/stage1_v10k'/run_id
stderr=run_dir/'solver.stderr.log'
result=r/'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2'
def read(path):
    try: return json.loads(path.read_text())
    except (OSError,ValueError): return None
def sha256(path):
    try: return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError: return None
canonical={
    'json':result/(prefix+'.json'),
    'npz':result/(prefix+'.npz'),
    'time':result/(prefix+'.time.txt'),
}
print(json.dumps(dict(
    stderr_exists=stderr.is_file(),
    stderr_bytes=stderr.stat().st_size if stderr.is_file() else None,
    canonical_outputs=sorted(str(p) for p in result.glob(prefix+'*')),
    canonical_sha256={name:sha256(path) for name,path in canonical.items()},
    canonical_metadata=read(canonical['json']),
    orphan_block=(r/'.direct_locks/stage1_v10k_orphan_block.json').exists(),
    launch_intent=read(r/'.direct_launch_intents/stage1_v10k'/(prefix+'.json')),
    prefix_claim=read(r/'.direct_claims/stage1_v10k'/prefix/'claim.json'),
    complete=read(r/'.direct_claims/stage1_v10k'/prefix/'complete.json'),
    published=read(run_dir/'published.json'),
)))
"""


ADMISSION_HOLDER = r"""
import base64, fcntl, json, os, select, sys
path = base64.urlsafe_b64decode(sys.argv[1].encode()).decode()
token, seconds = sys.argv[2], int(sys.argv[3])
os.makedirs(os.path.dirname(path), exist_ok=True)
fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
try:
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    print(json.dumps({'state':'blocked','token':token}), flush=True)
    raise SystemExit(45)
info=os.fstat(fd)
print(json.dumps({'state':'held','token':token,'inode':int(info.st_ino)},sort_keys=True),flush=True)
ready,_,_=select.select([sys.stdin],[],[],seconds)
reason='timeout'
if ready:
    request=sys.stdin.readline().strip()
    if request!='release '+token:
        print(json.dumps({'state':'invalid_release','token':token},sort_keys=True),flush=True)
        os.close(fd); raise SystemExit(46)
    reason='controller_release'
print(json.dumps({'state':'released','token':token,'reason':reason},sort_keys=True),flush=True)
os.close(fd)
"""


RESOURCE_LOCK_PROBE = r"""
import fcntl, json, os, pathlib, sys
root=pathlib.Path(sys.argv[1]); node=sys.argv[2]; cpus=tuple(map(int,sys.argv[3].split(',')))
paths=[root/'.direct_locks/resources'/(node+'.v10k.lock')]
paths += [root/'.direct_locks/resources'/('%s.cpu%03d.lock'%(node,cpu)) for cpu in cpus]
records=[]; streams=[]
try:
    for path in paths:
        if not path.is_file():
            records.append({'path':str(path),'available':True,'absent':True}); continue
        stream=path.open('ab',buffering=0); streams.append(stream)
        try: fcntl.flock(stream.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: available=False
        else: available=True
        records.append({'path':str(path),'available':available,'absent':False})
finally:
    for stream in streams: stream.close()
payload={'records':records,'all_available':all(r['available'] for r in records)}
print(json.dumps(payload,sort_keys=True))
if len(records)!=13 or not all(r['available'] for r in records):
    raise SystemExit(45)
"""


LATE_RESOURCE_CHECK = r"""
import json, os, pathlib, re, socket, subprocess, sys, time
P=pathlib.Path; wanted=tuple(map(int,sys.argv[1].split(',')))
def sample():
    out={}
    for line in P('/proc/stat').read_text().splitlines():
        f=line.split()
        if re.fullmatch(r'cpu\d+',f[0]):
            v=list(map(int,f[1:])); out[int(f[0][3:])]=(sum(v),v[3]+v[4])
    return out
a=sample(); time.sleep(1); b=sample()
busy={i:1-(b[i][1]-a[i][1])/(b[i][0]-a[i][0]) for i in wanted}
active=[]
for p in P('/proc').glob('[0-9]*'):
    try:
        raw=(p/'cmdline').read_bytes().split(b'\0')
        names=[P(os.fsdecode(v)).name.encode() for v in raw if v]
        if any(re.search(rb'(stage1_(v10k|slepc)|ACTIVSg10k)', v) for v in names):
            active.append(int(p.name))
    except (OSError,ValueError): pass
node=socket.gethostname().split('.')[0]
q=subprocess.run(['/cm/shared/apps/slurm/19.05.7/bin/squeue','-h','-w',node,'-o','%i'],capture_output=True,text=True)
mem={}
for line in P('/proc/meminfo').read_text().splitlines():
    if line.startswith('MemAvailable:'):
        mem['MemAvailable']=int(line.split()[1])
ok=(q.returncode==0 and not q.stdout.split() and not active and
    float(P('/proc/loadavg').read_text().split()[0])+12 <= (os.cpu_count() or 0)*0.8 and
    mem['MemAvailable']>=100663296 and max(busy.values())<=0.90 and
    sum(busy.values())/len(busy)<=0.35)
print(json.dumps(dict(ok=ok,node=node,active=active,queue=q.stdout.split(),
    busy=busy,mem_available_kib=mem['MemAvailable'])))
if not ok: raise SystemExit(41)
"""


LAUNCH = r"""
import fcntl, json, os, pathlib, resource, subprocess, sys
p=json.loads(sys.argv[1]); root=pathlib.Path(sys.argv[2]); os.chdir(root)
claimed=False
try:
    admission_path=root/'.direct_locks/stage1_v10k_admission_v3.lock'
    admission=admission_path.open('ab',buffering=0)
    try: fcntl.flock(admission.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError: pass
    else:
        admission.close()
        raise RuntimeError('parallel admission holder is absent')
    claim=root/'.direct_transition_claims/stage1_v10k'/(p['transition_id']+'.json')
    index=root/'.direct_transition_claims/stage1_v10k_by_prefix'/(p['prefix']+'.json')
    intent=root/'.direct_launch_intents/stage1_v10k'/(p['prefix']+'.json')
    for parent in (claim.parent,index.parent,intent.parent):
        parent.mkdir(parents=True,exist_ok=True)
    if any(path.exists() for path in (claim,index,intent)):
        raise FileExistsError('transition claim, prefix index or launch intent exists')
    payload=p['transition_claim']
    raw=(json.dumps(payload,sort_keys=True,separators=(',',':'))+'\n').encode()
    f=claim.open('xb'); claimed=True
    with f: f.write(raw); f.flush(); os.fsync(f.fileno())
    with index.open('xb') as f: f.write(raw); f.flush(); os.fsync(f.fileno())
    with intent.open('x') as f: json.dump(p,f,sort_keys=True); f.flush(); os.fsync(f.fileno())
    resource.setrlimit(resource.RLIMIT_AS,(p['memory_limit_bytes'],p['memory_limit_bytes']))
    env=os.environ.copy(); env.update(DIRECT_EXECUTION_MODE='guarded_direct_ssh',
        PYTHONDONTWRITEBYTECODE='1',PYTHONPATH=str(root))
    with open(p['log'],'xb',buffering=0) as log:
        proc=subprocess.Popen(p['command'],stdin=subprocess.DEVNULL,stdout=log,
            stderr=log,env=env,start_new_session=True)
    fields=pathlib.Path('/proc',str(proc.pid),'stat').read_text().rsplit(')',1)[1].split()
    print(json.dumps(dict(state='STARTED',pid=proc.pid,start_ticks=int(fields[19]),
        intent=str(intent),transition_claim=str(claim),plan=p)))
except BaseException as exc:
    may_exist=claimed or ('claim' in locals() and claim.exists())
    print(json.dumps(dict(state='UNKNOWN_ACTIVE' if may_exist else 'BLOCKED',
        claimed=may_exist,error=type(exc).__name__,automatic_retry_forbidden=may_exist)))
    raise
"""


def admission_holder_command(token: str) -> str:
    encoded_lock = base64.urlsafe_b64encode(ADMISSION_LOCK.encode()).decode()
    return direct.python_command(
        ADMISSION_HOLDER,
        encoded_lock,
        token,
        str(ADMISSION_HOLD_SECONDS),
    )


def acquire_admission(session: direct.Session, node: str) -> tuple[Any, Any, Any, dict[str, Any]]:
    if session.hpc is None:
        raise direct.SafetyError("HPC connection is closed")
    token = secrets.token_hex(16)
    stdin, stdout, stderr = session.hpc.exec_command(
        session.wrap_node(
            node,
            admission_holder_command(token),
        ),
        timeout=ADMISSION_HOLD_SECONDS + 120,
    )
    stdout.channel.settimeout(30)
    held = direct.json_output(
        direct.channel_text(stdout.readline(), "admission holder first line"),
        "admission holder",
    )
    if held.get("state") != "held" or held.get("token") != token:
        stdin.close()
        raise direct.SafetyError(f"parallel admission lock was not acquired: {held}")
    return stdin, stdout, stderr, held


def finish_admission(holder: tuple[Any, Any, Any, dict[str, Any]]) -> dict[str, Any]:
    stdin, stdout, stderr, held = holder
    stdin.write(f"release {held['token']}\n")
    stdin.flush()
    stdin.close()
    stdout.channel.settimeout(ADMISSION_HOLD_SECONDS + 60)
    tail = direct.channel_text(stdout.read(), "admission holder tail")
    error = direct.channel_text(stderr.read(), "admission holder stderr")
    return_code = stdout.channel.recv_exit_status()
    released = direct.json_output(tail, "admission release")
    if (
        return_code
        or error
        or released.get("state") != "released"
        or released.get("token") != held.get("token")
        or released.get("reason") != "controller_release"
    ):
        raise direct.SafetyError("parallel admission lock did not release cleanly")
    return released


def resource_locks_available(session: direct.Session, node: str, cpus: list[int]) -> dict[str, Any]:
    result = session.node(
        node,
        direct.python_command(
            RESOURCE_LOCK_PROBE,
            ROOT,
            node,
            ",".join(map(str, sorted(cpus))),
            environment={"PYTHONDONTWRITEBYTECODE": "1"},
        ),
        timeout=60,
    ).require("target node and CPU lock availability")
    payload = json.loads(result.stdout)
    if payload.get("all_available") is not True or len(payload.get("records", [])) != 13:
        raise direct.SafetyError("target node or CPU lock is held")
    return payload


def validate_parallel_started(
    live: dict[str, Any], plan_record: dict[str, Any], launch_record: dict[str, Any]
) -> dict[str, Any]:
    receipt = live.get("receipt")
    runner = live.get("runner")
    if not isinstance(receipt, dict) or not isinstance(runner, dict):
        raise direct.SafetyError("parallel runner has not published its live identity")
    if live.get("exit") is not None:
        raise direct.SafetyError(f"parallel runner exited during startup: {live['exit']}")
    node = plan_record["node"]
    cpus = plan_record["cpus"]
    supervisor_pid = int(launch_record["pid"])
    supervisor_ticks = int(launch_record["start_ticks"])
    if (
        receipt.get("run_id") != plan_record["run_id"]
        or receipt.get("node") != node
        or receipt.get("cpu_set") != cpus
        or receipt.get("lower") != LOWER
        or receipt.get("upper") != UPPER
        or receipt.get("canonical_prefix") != f"{direct.RESULT_DIR}/{PREFIX}"
        or receipt.get("supervisor_pid") != supervisor_pid
        or receipt.get("supervisor_start_ticks") != supervisor_ticks
        or receipt.get("runner_sha256") != plan_record["runner_sha256"]
        or receipt.get("execution_protocol") != EXECUTION_PROTOCOL
        or receipt.get("resource_lock_protocol") != RESOURCE_LOCK_PROTOCOL
        or receipt.get("transition_id") != plan_record["transition_id"]
        or runner.get("run_id") != plan_record["run_id"]
        or runner.get("node") != node
        or runner.get("transition_id") != plan_record["transition_id"]
    ):
        raise direct.SafetyError("parallel startup durable identity differs")
    locks = runner.get("inherited_lock_fds")
    expected_paths = [f"{ROOT}/.direct_locks/resources/{node}.v10k.lock"] + [
        f"{ROOT}/.direct_locks/resources/{node}.cpu{cpu:03d}.lock" for cpu in cpus
    ]
    if (
        not isinstance(locks, list)
        or locks != receipt.get("inherited_lock_fds")
        or [item.get("path") for item in locks] != expected_paths
        or len({(item.get("device"), item.get("inode")) for item in locks}) != 13
    ):
        raise direct.SafetyError("parallel startup 13-lock identity differs")
    supervisor = live.get("supervisor")
    wrapper = live.get("time_wrapper")
    solver = live.get("python_solver")
    if not all(isinstance(item, dict) for item in (supervisor, wrapper, solver)):
        raise direct.SafetyError("parallel startup process chain is incomplete")
    assert isinstance(supervisor, dict) and isinstance(wrapper, dict) and isinstance(solver, dict)
    wrapper_pid = runner.get("time_wrapper_pid")
    solver_pid = runner.get("python_solver_pid")
    expected_processes = {
        "supervisor": (supervisor, supervisor_pid, supervisor_ticks),
        "time_wrapper": (wrapper, wrapper_pid, runner.get("time_wrapper_start_ticks")),
        "python_solver": (solver, solver_pid, runner.get("python_solver_start_ticks")),
    }
    wanted_paths = set(expected_paths)
    for label, (process, pid, ticks) in expected_processes.items():
        if (
            process.get("alive") is not True
            or process.get("pid") != pid
            or process.get("start_ticks") != ticks
            or process.get("affinity") != cpus
            or not _locks_valid(process, wanted_paths)
        ):
            raise direct.SafetyError(f"parallel startup {label} identity differs")
    if (
        supervisor.get("argv") != plan_record["command"][3:]
        or "--force" in supervisor.get("argv", [])
        or wrapper.get("ppid") != supervisor_pid
        or wrapper.get("pgid") != wrapper_pid
        or wrapper.get("sid") != wrapper_pid
        or solver.get("ppid") != wrapper_pid
        or solver.get("pgid") != wrapper_pid
        or solver.get("sid") != wrapper_pid
        or wrapper.get("argv") != runner.get("time_wrapper_argv")
        or solver.get("argv") != runner.get("python_solver_argv")
        or live.get("computation_group_members")
        != sorted([wrapper, solver], key=lambda item: int(item["pid"]))
    ):
        raise direct.SafetyError("parallel startup process tree or argv differs")
    return {
        "state": "RUNNING",
        "run_id": plan_record["run_id"],
        "node": node,
        "cpu_set": cpus,
        "supervisor_pid": supervisor_pid,
        "time_wrapper_pid": wrapper_pid,
        "python_solver_pid": solver_pid,
        "locks_verified": 13,
    }


def wait_parallel_started(
    session: direct.Session, plan_record: dict[str, Any], launch_record: dict[str, Any]
) -> dict[str, Any]:
    deadline = time.monotonic() + 45
    last_error = "runner identity not yet available"
    while time.monotonic() < deadline:
        probe = session.node(
            plan_record["node"],
            direct.python_command(
                direct.LIVE_PROBE,
                ROOT,
                plan_record["run_id"],
                str(launch_record["pid"]),
                environment={"PYTHONDONTWRITEBYTECODE": "1"},
            ),
            timeout=60,
        ).require("parallel startup probe")
        live = json.loads(probe.stdout)
        try:
            return validate_parallel_started(live, plan_record, launch_record)
        except direct.SafetyError as exc:
            if live.get("exit") is not None:
                raise
            last_error = str(exc)
            time.sleep(2)
    raise direct.SafetyError(f"parallel startup was not verified: {last_error}")


def _canonical_sha256(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def parallel_bundle() -> direct.Bundle:
    expected = LOCAL_ROOT.resolve(strict=True)
    if Path.cwd().resolve(strict=True) != expected:
        raise direct.SafetyError("current directory is not the canonical repository")
    if Path(sys.executable).resolve() != direct.CONTROLLER_PYTHON.resolve():
        raise direct.SafetyError(f"controller must use {direct.CONTROLLER_PYTHON}")
    completed = subprocess.run(
        ["git", "-C", str(LOCAL_ROOT), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if completed.returncode or Path(completed.stdout.strip()).resolve() != expected:
        raise direct.SafetyError("Git root is not the canonical repository")
    runner_data = (LOCAL_ROOT / RUNNER_REL).read_bytes()
    solver_data = (LOCAL_ROOT / SOLVER_REL).read_bytes()
    tree = ast.parse(runner_data, filename=str(RUNNER_REL))
    ast.parse(solver_data, filename=str(SOLVER_REL))
    literals: dict[str, Any] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    try:
                        literals[target.id] = ast.literal_eval(node.value)
                    except (TypeError, ValueError):
                        pass
    runner_sha = hashlib.sha256(runner_data).hexdigest()
    solver_sha = hashlib.sha256(solver_data).hexdigest()
    required = {
        "EXPECTED_SOLVER_SHA256": solver_sha,
        "HEARTBEAT_SECONDS": 300,
        "WATCHDOG_SECONDS": 82800,
        "EXECUTION_PROTOCOL": EXECUTION_PROTOCOL,
        "RESOURCE_LOCK_PROTOCOL": RESOURCE_LOCK_PROTOCOL,
        "BATCH_ID": BATCH_ID,
    }
    if any(literals.get(key) != value for key, value in required.items()):
        raise direct.SafetyError("parallel runner scientific/resource contract differs")
    members = (
        direct.Member(RUNNER_REL.name, runner_data, runner_sha),
        direct.Member(SOLVER_REL.name, solver_data, solver_sha),
    )
    manifest = json.dumps(
        [{"name": item.name, "sha256": item.sha256} for item in members],
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return direct.Bundle(
        members=members,
        manifest_sha256=hashlib.sha256(manifest).hexdigest(),
        runner_sha256=runner_sha,
        solver_sha256=solver_sha,
    )


def _locks_valid(process: dict[str, Any], wanted_paths: set[str]) -> bool:
    locks = process.get("lock_fds")
    return bool(
        isinstance(locks, list)
        and len(locks) == 13
        and {str(item.get("path")) for item in locks} == wanted_paths
        and all(
            item.get("present") is True
            and item.get("matches") is True
            and item.get("path_present") is True
            and item.get("path_matches") is True
            for item in locks
        )
    )


def validate_active_peer(
    observations: list[dict[str, Any]],
    live: dict[str, Any],
    auxiliary: dict[str, Any],
    local_prerequisites: dict[str, Any],
    *,
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    exit_record = live.get("exit")
    if exit_record is not None:
        if not isinstance(exit_record, dict):
            raise direct.SafetyError("slot2 peer terminal state is malformed")
        return validate_terminal_peer(
            observations,
            live,
            auxiliary,
            local_prerequisites,
        )

    by_node = {item.get("node"): item for item in observations}
    if set(by_node) != set(direct.ALL_NODES):
        raise direct.SafetyError("all-node V10k observation is incomplete")
    expected_pids = sorted(pid for pid, _ticks in ACTIVE_IDENTITIES.values())
    for node, item in by_node.items():
        expected = expected_pids if node == ACTIVE_NODE else []
        if item.get("active") != expected:
            raise direct.SafetyError(f"unexpected V10k process set on {node}")

    receipt = live.get("receipt")
    runner = live.get("runner")
    heartbeat = live.get("heartbeat")
    if not all(isinstance(item, dict) for item in (receipt, runner, heartbeat)):
        raise direct.SafetyError("active slot2 durable identity is incomplete")
    assert isinstance(receipt, dict) and isinstance(runner, dict) and isinstance(heartbeat, dict)
    if live.get("exit") is not None:
        raise direct.SafetyError("active slot2 already has a terminal record")
    canonical_prefix = f"{direct.RESULT_DIR}/{ACTIVE_PREFIX}"
    if (
        receipt.get("run_id") != ACTIVE_RUN_ID
        or receipt.get("node") != ACTIVE_NODE
        or receipt.get("canonical_prefix") != canonical_prefix
        or receipt.get("lower") != 0.75
        or receipt.get("upper") != 0.775
        or receipt.get("cpu_set") != list(ACTIVE_CPUS)
        or receipt.get("supervisor_pid") != ACTIVE_IDENTITIES["supervisor"][0]
        or receipt.get("supervisor_start_ticks") != ACTIVE_IDENTITIES["supervisor"][1]
        or runner.get("time_wrapper_pid") != ACTIVE_IDENTITIES["time_wrapper"][0]
        or runner.get("time_wrapper_start_ticks") != ACTIVE_IDENTITIES["time_wrapper"][1]
        or runner.get("python_solver_pid") != ACTIVE_IDENTITIES["python_solver"][0]
        or runner.get("python_solver_start_ticks") != ACTIVE_IDENTITIES["python_solver"][1]
        or runner.get("computation_pgid") != ACTIVE_IDENTITIES["time_wrapper"][0]
        or runner.get("computation_sid") != ACTIVE_IDENTITIES["time_wrapper"][0]
        or live.get("boot_id") != ACTIVE_BOOT_ID
        or receipt.get("boot_id") != ACTIVE_BOOT_ID
        or receipt.get("runner_sha256") != ACTIVE_RUNNER_SHA256
        or receipt.get("dependency_sha256", {}).get(f"bundle/{SOLVER_REL.name}")
        != ACTIVE_SOLVER_SHA256
    ):
        raise direct.SafetyError("active slot2 fixed identity differs")
    supervisor_argv = " ".join(map(str, live.get("supervisor", {}).get("argv", [])))
    expected_bundle = f"/.direct_uploads/stage1_v10k/{ACTIVE_BUNDLE_MANIFEST_SHA256}/"
    if expected_bundle not in supervisor_argv:
        raise direct.SafetyError("active slot2 bundle identity differs")
    expected_supervisor_tokens = {
        ACTIVE_RUN_ID,
        ACTIVE_PREFIX,
        ACTIVE_NODE,
        ",".join(map(str, ACTIVE_CPUS)),
        ACTIVE_RUNNER_SHA256,
    }
    if not expected_supervisor_tokens.issubset(set(live["supervisor"]["argv"])):
        raise direct.SafetyError("active slot2 supervisor argv differs")
    if (
        auxiliary.get("stderr_exists") is not True
        or auxiliary.get("stderr_bytes") != 0
        or auxiliary.get("canonical_outputs") != []
        or auxiliary.get("orphan_block") is not False
    ):
        raise direct.SafetyError("active slot2 error, output or orphan state differs")

    intent = auxiliary.get("launch_intent")
    prefix_claim = auxiliary.get("prefix_claim")
    expected_cpu_spec = ",".join(map(str, ACTIVE_CPUS))
    if not isinstance(intent, dict) or not isinstance(prefix_claim, dict):
        raise direct.SafetyError("active slot2 intent or prefix claim is absent")
    intent_command = intent.get("command")
    if (
        intent.get("action") != "plan"
        or intent.get("write_performed") is not False
        or intent.get("prefix") != ACTIVE_PREFIX
        or intent.get("interval") != [0.75, 0.775]
        or intent.get("run_id") != ACTIVE_RUN_ID
        or intent.get("node") != ACTIVE_NODE
        or intent.get("cpus") != list(ACTIVE_CPUS)
        or intent.get("memory_limit_bytes") != 64 * 1024**3
        or intent.get("heartbeat_seconds") != 300
        or intent.get("watchdog_seconds") != 82800
        or intent.get("tol") != 1e-9
        or intent.get("residual_gate") != 1e-7
        or not isinstance(intent_command, list)
        or "--force" in intent_command
        or ACTIVE_RUN_ID not in intent_command
        or ACTIVE_PREFIX not in intent_command
        or ACTIVE_NODE not in intent_command
        or expected_cpu_spec not in intent_command
        or ACTIVE_RUNNER_SHA256 not in intent_command
        or ACTIVE_BUNDLE_MANIFEST_SHA256 not in " ".join(map(str, intent_command))
        or intent_command[3:] != live["supervisor"].get("argv")
        or intent.get("recovery_of_prefix") != slot2.PARENT_PREFIX
        or intent.get("recovery_of_run_id") != slot2.PARENT_RUN
        or intent.get("dependency_prefix") != slot2.DEPENDENCY_PREFIX
        or intent.get("prerequisites") != local_prerequisites
        or intent.get("log") != f"{ROOT}/logs/{ACTIVE_PREFIX}.log"
        or intent.get("output") != f"{direct.RESULT_DIR}/{ACTIVE_PREFIX}"
    ):
        raise direct.SafetyError("active slot2 launch intent differs")
    if (
        prefix_claim.get("state") != "CLAIMED"
        or not prefix_claim.get("claimed_at")
        or prefix_claim.get("run_id") != ACTIVE_RUN_ID
        or prefix_claim.get("node") != ACTIVE_NODE
        or prefix_claim.get("canonical_prefix") != canonical_prefix
        or prefix_claim.get("lower") != 0.75
        or prefix_claim.get("upper") != 0.775
        or prefix_claim.get("runner_sha256") != ACTIVE_RUNNER_SHA256
    ):
        raise direct.SafetyError("active slot2 prefix claim differs")

    lock_records = runner.get("inherited_lock_fds")
    if not isinstance(lock_records, list) or len(lock_records) != 13:
        raise direct.SafetyError("active slot2 lock identity is incomplete")
    wanted_paths = {str(item.get("path")) for item in lock_records}
    expected_paths = {f"{ROOT}/.direct_locks/stage1_v10k.lock"} | {
        f"{ROOT}/.direct_locks/resources/{ACTIVE_NODE}.cpu{cpu:03d}.lock" for cpu in ACTIVE_CPUS
    }
    if wanted_paths != expected_paths:
        raise direct.SafetyError("active slot2 lock paths differ")
    for label, (pid, ticks) in ACTIVE_IDENTITIES.items():
        process = live.get(label)
        if (
            not isinstance(process, dict)
            or process.get("alive") is not True
            or process.get("pid") != pid
            or process.get("start_ticks") != ticks
            or process.get("affinity") != list(ACTIVE_CPUS)
            or not _locks_valid(process, wanted_paths)
        ):
            raise direct.SafetyError(f"active slot2 {label} process identity differs")
        if ACTIVE_PREFIX not in " ".join(map(str, process.get("argv", []))):
            raise direct.SafetyError(f"active slot2 {label} argv differs")
        recorded_argv = runner.get(f"{label}_argv")
        if label != "supervisor" and process.get("argv") != recorded_argv:
            raise direct.SafetyError(f"active slot2 {label} recorded argv differs")

    supervisor = live["supervisor"]
    wrapper = live["time_wrapper"]
    solver = live["python_solver"]
    if (
        supervisor.get("pgid") != ACTIVE_IDENTITIES["supervisor"][0]
        or supervisor.get("sid") != ACTIVE_IDENTITIES["supervisor"][0]
        or wrapper.get("ppid") != ACTIVE_IDENTITIES["supervisor"][0]
        or wrapper.get("pgid") != ACTIVE_IDENTITIES["time_wrapper"][0]
        or wrapper.get("sid") != ACTIVE_IDENTITIES["time_wrapper"][0]
        or solver.get("ppid") != ACTIVE_IDENTITIES["time_wrapper"][0]
        or solver.get("pgid") != ACTIVE_IDENTITIES["time_wrapper"][0]
        or solver.get("sid") != ACTIVE_IDENTITIES["time_wrapper"][0]
    ):
        raise direct.SafetyError("active slot2 process tree differs")
    group = live.get("computation_group_members")
    expected_group = sorted([wrapper, solver], key=lambda item: int(item["pid"]))
    if not isinstance(group, list) or group != expected_group:
        raise direct.SafetyError("active slot2 computation group differs")

    if (
        heartbeat.get("run_id") != ACTIVE_RUN_ID
        or heartbeat.get("time_wrapper_pid") != ACTIVE_IDENTITIES["time_wrapper"][0]
        or heartbeat.get("time_wrapper_start_ticks") != ACTIVE_IDENTITIES["time_wrapper"][1]
        or heartbeat.get("python_solver_pid") != ACTIVE_IDENTITIES["python_solver"][0]
        or heartbeat.get("python_solver_start_ticks") != ACTIVE_IDENTITIES["python_solver"][1]
    ):
        raise direct.SafetyError("active slot2 heartbeat identity differs")
    try:
        heartbeat_at = datetime.fromisoformat(
            str(heartbeat["timestamp_utc"]).replace("Z", "+00:00")
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise direct.SafetyError("active slot2 heartbeat timestamp is invalid") from exc
    current = now_utc or datetime.now(UTC)
    age = (current - heartbeat_at).total_seconds()
    if not 0 <= age <= HEARTBEAT_MAX_AGE_SECONDS:
        raise direct.SafetyError(f"active slot2 heartbeat is not fresh: age={age}")

    evidence = {
        "prefix": ACTIVE_PREFIX,
        "run_id": ACTIVE_RUN_ID,
        "node": ACTIVE_NODE,
        "cpu_set": list(ACTIVE_CPUS),
        "processes": {
            label: {"pid": pid, "start_ticks": ticks}
            for label, (pid, ticks) in ACTIVE_IDENTITIES.items()
        },
        "heartbeat_utc": heartbeat["timestamp_utc"],
        "lock_paths": sorted(wanted_paths),
    }
    return {
        "state": "RUNNING",
        "identity": evidence,
        "sha256": _canonical_sha256(evidence),
        "age_seconds": age,
    }


def _active_terminal_command() -> list[str]:
    bundle_dir = f"{ROOT}/.direct_uploads/stage1_v10k/{ACTIVE_BUNDLE_MANIFEST_SHA256}"
    cpu_spec = ",".join(map(str, ACTIVE_CPUS))
    return [
        "/usr/bin/taskset",
        "-c",
        cpu_spec,
        direct.REMOTE_PYTHON,
        "-B",
        "-u",
        f"{bundle_dir}/stage1_v10k_direct_runner.py",
        "--run-id",
        ACTIVE_RUN_ID,
        "--prefix",
        ACTIVE_PREFIX,
        "--lower",
        "0.75",
        "--upper",
        "0.775",
        "--expected-node",
        ACTIVE_NODE,
        "--cpu-set",
        cpu_spec,
        "--expected-runner-sha256",
        ACTIVE_RUNNER_SHA256,
    ]


def validate_terminal_peer(
    observations: list[dict[str, Any]],
    live: dict[str, Any],
    auxiliary: dict[str, Any],
    local_prerequisites: dict[str, Any],
) -> dict[str, Any]:
    by_node = {item.get("node"): item for item in observations}
    if set(by_node) != set(direct.ALL_NODES):
        raise direct.SafetyError("all-node V10k observation is incomplete")
    for node, item in by_node.items():
        if item.get("active") != []:
            raise direct.SafetyError(f"unexpected V10k process set on {node}")

    receipt = live.get("receipt")
    runner = live.get("runner")
    exit_record = live.get("exit")
    if not all(isinstance(item, dict) for item in (receipt, runner, exit_record)):
        raise direct.SafetyError("terminal slot2 durable identity is incomplete")
    assert isinstance(receipt, dict) and isinstance(runner, dict)
    assert isinstance(exit_record, dict)

    canonical_prefix = f"{direct.RESULT_DIR}/{ACTIVE_PREFIX}"
    if (
        receipt.get("run_id") != ACTIVE_RUN_ID
        or receipt.get("node") != ACTIVE_NODE
        or receipt.get("canonical_prefix") != canonical_prefix
        or receipt.get("lower") != 0.75
        or receipt.get("upper") != 0.775
        or receipt.get("cpu_set") != list(ACTIVE_CPUS)
        or receipt.get("supervisor_pid") != ACTIVE_IDENTITIES["supervisor"][0]
        or receipt.get("supervisor_start_ticks") != ACTIVE_IDENTITIES["supervisor"][1]
        or runner.get("time_wrapper_pid") != ACTIVE_IDENTITIES["time_wrapper"][0]
        or runner.get("time_wrapper_start_ticks") != ACTIVE_IDENTITIES["time_wrapper"][1]
        or runner.get("python_solver_pid") != ACTIVE_IDENTITIES["python_solver"][0]
        or runner.get("python_solver_start_ticks") != ACTIVE_IDENTITIES["python_solver"][1]
        or runner.get("computation_pgid") != ACTIVE_IDENTITIES["time_wrapper"][0]
        or runner.get("computation_sid") != ACTIVE_IDENTITIES["time_wrapper"][0]
        or receipt.get("boot_id") != ACTIVE_BOOT_ID
        or receipt.get("runner_sha256") != ACTIVE_RUNNER_SHA256
        or receipt.get("dependency_sha256", {}).get(f"bundle/{SOLVER_REL.name}")
        != ACTIVE_SOLVER_SHA256
    ):
        raise direct.SafetyError("terminal slot2 fixed identity differs")

    expected_solver = (
        f"{ROOT}/.direct_uploads/stage1_v10k/{ACTIVE_BUNDLE_MANIFEST_SHA256}/{SOLVER_REL.name}"
    )
    for label in ("time_wrapper", "python_solver"):
        recorded_argv = runner.get(f"{label}_argv")
        if (
            not isinstance(recorded_argv, list)
            or expected_solver not in recorded_argv
            or ACTIVE_PREFIX not in " ".join(map(str, recorded_argv))
        ):
            raise direct.SafetyError(f"terminal slot2 {label} recorded argv differs")

    for label, (pid, _ticks) in ACTIVE_IDENTITIES.items():
        process = live.get(label)
        if (
            not isinstance(process, dict)
            or process.get("pid") != pid
            or process.get("alive") is not False
        ):
            raise direct.SafetyError(f"terminal slot2 {label} process identity differs")
    if live.get("computation_group_members") != []:
        raise direct.SafetyError("terminal slot2 computation group is not empty")

    intent = auxiliary.get("launch_intent")
    prefix_claim = auxiliary.get("prefix_claim")
    if not isinstance(intent, dict) or not isinstance(prefix_claim, dict):
        raise direct.SafetyError("terminal slot2 intent or prefix claim is absent")
    if (
        intent.get("action") != "plan"
        or intent.get("write_performed") is not False
        or intent.get("prefix") != ACTIVE_PREFIX
        or intent.get("interval") != [0.75, 0.775]
        or intent.get("run_id") != ACTIVE_RUN_ID
        or intent.get("node") != ACTIVE_NODE
        or intent.get("cpus") != list(ACTIVE_CPUS)
        or intent.get("memory_limit_bytes") != 64 * 1024**3
        or intent.get("heartbeat_seconds") != 300
        or intent.get("watchdog_seconds") != 82800
        or intent.get("tol") != 1e-9
        or intent.get("residual_gate") != 1e-7
        or intent.get("command") != _active_terminal_command()
        or intent.get("recovery_of_prefix") != slot2.PARENT_PREFIX
        or intent.get("recovery_of_run_id") != slot2.PARENT_RUN
        or intent.get("dependency_prefix") != slot2.DEPENDENCY_PREFIX
        or intent.get("prerequisites") != local_prerequisites
        or intent.get("log") != f"{ROOT}/logs/{ACTIVE_PREFIX}.log"
        or intent.get("output") != canonical_prefix
    ):
        raise direct.SafetyError("terminal slot2 launch intent differs")
    if (
        prefix_claim.get("state") != "CLAIMED"
        or not prefix_claim.get("claimed_at")
        or prefix_claim.get("run_id") != ACTIVE_RUN_ID
        or prefix_claim.get("node") != ACTIVE_NODE
        or prefix_claim.get("canonical_prefix") != canonical_prefix
        or prefix_claim.get("lower") != 0.75
        or prefix_claim.get("upper") != 0.775
        or prefix_claim.get("runner_sha256") != ACTIVE_RUNNER_SHA256
    ):
        raise direct.SafetyError("terminal slot2 prefix claim differs")

    expected_canonical = {
        "json": f"{canonical_prefix}.json",
        "npz": f"{canonical_prefix}.npz",
        "time": f"{canonical_prefix}.time.txt",
    }
    expected_outputs = sorted(expected_canonical.values())
    published = auxiliary.get("published")
    complete = auxiliary.get("complete")
    metadata = auxiliary.get("canonical_metadata")
    if (
        auxiliary.get("stderr_exists") is not True
        or auxiliary.get("stderr_bytes") != 0
        or auxiliary.get("orphan_block") is not False
        or auxiliary.get("canonical_outputs") != expected_outputs
        or auxiliary.get("canonical_sha256") != ACTIVE_TERMINAL_HASHES
        or not isinstance(published, dict)
        or not isinstance(complete, dict)
        or not isinstance(metadata, dict)
    ):
        raise direct.SafetyError("terminal slot2 outputs or audit state differs")
    if (
        published.get("published_at") != ACTIVE_TERMINAL_AT
        or published.get("canonical") != expected_canonical
        or published.get("sha256") != ACTIVE_TERMINAL_HASHES
        or published.get("json_published_last") is not True
    ):
        raise direct.SafetyError("terminal slot2 publication record differs")
    if (
        complete.get("state") != "COMPLETED"
        or complete.get("completed_at") != ACTIVE_TERMINAL_AT
        or complete.get("run_id") != ACTIVE_RUN_ID
        or complete.get("node") != ACTIVE_NODE
        or complete.get("canonical_prefix") != canonical_prefix
        or complete.get("validation") != ACTIVE_TERMINAL_VALIDATION
        or complete.get("sha256") != ACTIVE_TERMINAL_HASHES
    ):
        raise direct.SafetyError("terminal slot2 completion record differs")
    if (
        exit_record.get("status") != "complete"
        or exit_record.get("reason") != "success"
        or exit_record.get("run_id") != ACTIVE_RUN_ID
        or exit_record.get("finished_at") != ACTIVE_TERMINAL_AT
        or exit_record.get("exit_code") != 0
        or exit_record.get("solver_returncode") != 0
        or exit_record.get("validation") != ACTIVE_TERMINAL_VALIDATION
        or exit_record.get("sha256") != ACTIVE_TERMINAL_HASHES
        or exit_record.get("log_sha256", {}).get("solver_stderr") != hashlib.sha256(b"").hexdigest()
    ):
        raise direct.SafetyError("terminal slot2 exit record differs")
    if (
        metadata.get("status") != "complete"
        or metadata.get("interval") != [0.75, 0.775]
        or metadata.get("tol") != 1e-9
        or metadata.get("n_eigenpairs") != ACTIVE_TERMINAL_VALIDATION["n_eigenpairs"]
        or metadata.get("relative_residual_max")
        != ACTIVE_TERMINAL_VALIDATION["relative_residual_max"]
        or metadata.get("relative_residual_max", math.inf) > 1e-7
    ):
        raise direct.SafetyError("terminal slot2 scientific result differs")

    evidence = {
        "state": "TERMINAL_SUCCESS",
        "prefix": ACTIVE_PREFIX,
        "run_id": ACTIVE_RUN_ID,
        "node": ACTIVE_NODE,
        "interval": [0.75, 0.775],
        "cpu_set": list(ACTIVE_CPUS),
        "processes": {
            label: {"pid": pid, "start_ticks": ticks, "alive": False}
            for label, (pid, ticks) in ACTIVE_IDENTITIES.items()
        },
        "n_eigenpairs": ACTIVE_TERMINAL_VALIDATION["n_eigenpairs"],
        "relative_residual_max": ACTIVE_TERMINAL_VALIDATION["relative_residual_max"],
        "output_sha256": ACTIVE_TERMINAL_HASHES,
    }
    return {
        "state": "TERMINAL_SUCCESS",
        "identity": evidence,
        "sha256": _canonical_sha256(evidence),
    }


def select_node(observations: list[dict[str, Any]]) -> dict[str, Any]:
    candidates = [
        item
        for item in observations
        if item.get("node") in CPU_NODES
        and item.get("active") == []
        and item.get("queue") == []
        and item.get("load1", math.inf) + 12 <= item.get("logical_cpus", 0) * 0.8
        and item.get("mem_available_kib", 0) >= 100_663_296
        and len(item.get("cpus", [])) == 12
        and len(set(item.get("cpus", []))) == 12
        and len(item.get("core_busy", [])) == 12
        and max(item["core_busy"]) <= 0.90
        and sum(item["core_busy"]) / 12 <= 0.35
    ]
    if not candidates:
        raise direct.SafetyError("node002-node006 have no admissible 12-core slot")
    return min(
        candidates,
        key=lambda item: (sum(item["core_busy"]), item["load1"], item["node"]),
    )


def runner_command(
    node: str,
    cpus: list[int],
    bundle: direct.Bundle,
    run_id: str,
    transition: dict[str, Any],
) -> list[str]:
    bundle_dir = f"{ROOT}/.direct_uploads/stage1_v10k/{bundle.manifest_sha256}"
    cpu_set = ",".join(map(str, sorted(cpus)))
    return [
        "/usr/bin/taskset",
        "-c",
        cpu_set,
        direct.REMOTE_PYTHON,
        "-B",
        "-u",
        f"{bundle_dir}/{RUNNER_REL.name}",
        "--execution-protocol",
        EXECUTION_PROTOCOL,
        "--run-id",
        run_id,
        "--prefix",
        PREFIX,
        "--lower",
        str(LOWER),
        "--upper",
        str(UPPER),
        "--expected-node",
        node,
        "--cpu-set",
        cpu_set,
        "--expected-runner-sha256",
        bundle.runner_sha256,
        "--batch-id",
        BATCH_ID,
        "--transition-id",
        transition["transition_id"],
        "--transition-evidence-sha256",
        transition["evidence_sha256"],
        "--transition-generation",
        "1",
        "--transition-claim-path",
        transition["claim_path"],
        "--transition-claim-payload-sha256",
        transition["claim_payload_sha256"],
        "--max-concurrent-executions",
        str(MAX_CONCURRENT_EXECUTIONS),
    ]


def make_transition(
    *, run_id: str, node: str, cpus: list[int], evidence_sha256: str
) -> dict[str, Any]:
    facts = {
        "active_evidence_sha256": evidence_sha256,
        "batch_id": BATCH_ID,
        "prefix": PREFIX,
        "interval": [LOWER, UPPER],
        "run_id": run_id,
        "node": node,
        "cpu_set": sorted(cpus),
        "maximum_concurrent_executions": MAX_CONCURRENT_EXECUTIONS,
    }
    transition_id = _canonical_sha256(facts)
    claim_path = f"{ROOT}/.direct_transition_claims/stage1_v10k/{transition_id}.json"
    index_path = f"{ROOT}/.direct_transition_claims/stage1_v10k_by_prefix/{PREFIX}.json"
    claim = {
        "state": "TRANSITION_CLAIMED",
        "transition_id": transition_id,
        "transition_evidence_sha256": evidence_sha256,
        "transition_generation": 1,
        "batch_id": BATCH_ID,
        "prefix": PREFIX,
        "interval": [LOWER, UPPER],
        "run_id": run_id,
        "node": node,
        "cpu_set": sorted(cpus),
        "maximum_concurrent_executions": MAX_CONCURRENT_EXECUTIONS,
        "execution_protocol": EXECUTION_PROTOCOL,
        "resource_lock_protocol": RESOURCE_LOCK_PROTOCOL,
        "automatic_retry_forbidden": True,
        "transition_claim_path": claim_path,
        "transition_claim_prefix_index_path": index_path,
    }
    raw = (json.dumps(claim, sort_keys=True, separators=(",", ":")) + "\n").encode()
    return {
        "transition_id": transition_id,
        "evidence_sha256": evidence_sha256,
        "claim_path": claim_path,
        "index_path": index_path,
        "claim_payload_sha256": hashlib.sha256(raw).hexdigest(),
        "claim": claim,
    }


def plan(
    session: direct.Session,
    bundle: direct.Bundle,
    completed_dependency: dict[str, Any],
) -> dict[str, Any]:
    state = json.loads(
        session.login(
            direct.python_command(
                PATH_PROBE,
                ROOT,
                PREFIX,
                environment={"PYTHONDONTWRITEBYTECODE": "1"},
            )
        )
        .require("target and input check")
        .stdout
    )
    if state["targets"] or state["missing"] or state["orphan_entries"]:
        raise direct.SafetyError(f"existing target, missing input or orphan: {state}")
    if state["cache_bytes"] != direct.EXPECTED_CACHE_BYTES or state["free_disk_kib"] < 10_485_760:
        raise direct.SafetyError("input size or available disk differs")
    cluster_queue = json.loads(
        session.login(
            direct.python_command(
                CLUSTER_V10K_QUEUE_PROBE,
                environment={"PYTHONDONTWRITEBYTECODE": "1"},
            )
        )
        .require("cluster-wide V10k scheduler check")
        .stdout
    )
    if cluster_queue.get("conflicts"):
        raise direct.SafetyError("cluster-wide scheduled V10k conflict exists")
    observations = [
        json.loads(
            session.node(
                node,
                direct.python_command(NODE_PROBE, environment={"PYTHONDONTWRITEBYTECODE": "1"}),
                timeout=60,
            )
            .require(f"node probe {node}")
            .stdout
        )
        for node in direct.ALL_NODES
    ]
    live = json.loads(
        session.node(
            ACTIVE_NODE,
            direct.python_command(
                direct.LIVE_PROBE,
                ROOT,
                ACTIVE_RUN_ID,
                str(ACTIVE_IDENTITIES["supervisor"][0]),
                environment={"PYTHONDONTWRITEBYTECODE": "1"},
            ),
            timeout=60,
        )
        .require("active slot2 identity probe")
        .stdout
    )
    auxiliary = json.loads(
        session.login(
            direct.python_command(
                ACTIVE_AUX_PROBE,
                ROOT,
                ACTIVE_RUN_ID,
                ACTIVE_PREFIX,
                environment={"PYTHONDONTWRITEBYTECODE": "1"},
            )
        )
        .require("active slot2 stderr and output probe")
        .stdout
    )
    active_evidence = validate_active_peer(observations, live, auxiliary, completed_dependency)
    selected = select_node(observations)
    selected_cpus = sorted(selected["cpus"])
    run_id = f"slot3_09750000_09875000_r2_{direct.now()}"
    transition = make_transition(
        run_id=run_id,
        node=selected["node"],
        cpus=selected_cpus,
        evidence_sha256=active_evidence["sha256"],
    )
    return {
        "action": "plan",
        "write_performed": False,
        "prefix": PREFIX,
        "interval": [LOWER, UPPER],
        "completed_dependency": completed_dependency,
        "active_peer": active_evidence,
        "cluster_v10k_queue": cluster_queue["conflicts"],
        "node": selected["node"],
        "cpus": selected_cpus,
        "memory_limit_bytes": 64 * 1024**3,
        "heartbeat_seconds": 300,
        "watchdog_seconds": 82800,
        "tol": 1e-9,
        "residual_gate": 1e-7,
        "run_id": run_id,
        "transition_id": transition["transition_id"],
        "transition_claim": transition["claim"],
        "transition_claim_path": transition["claim_path"],
        "transition_claim_prefix_index_path": transition["index_path"],
        "transition_claim_payload_sha256": transition["claim_payload_sha256"],
        "runner_sha256": bundle.runner_sha256,
        "solver_sha256": bundle.solver_sha256,
        "bundle_manifest_sha256": bundle.manifest_sha256,
        "execution_protocol": EXECUTION_PROTOCOL,
        "resource_lock_protocol": RESOURCE_LOCK_PROTOCOL,
        "maximum_concurrent_executions": MAX_CONCURRENT_EXECUTIONS,
        "automatic_retry_forbidden": True,
        "command": runner_command(selected["node"], selected_cpus, bundle, run_id, transition),
        "late_resource_command": direct.python_command(
            LATE_RESOURCE_CHECK,
            ",".join(map(str, selected_cpus)),
            environment={"PYTHONDONTWRITEBYTECODE": "1"},
        ),
        "log": f"{ROOT}/logs/{PREFIX}.log",
        "output": f"{direct.RESULT_DIR}/{PREFIX}",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--launch", action="store_true")
    args = parser.parse_args(argv)
    claim_may_exist = False
    try:
        completed_dependency = slot2.verify_local_prerequisites()
        bundle = parallel_bundle()
        with direct.Session() as session:
            result = plan(session, bundle, completed_dependency)
            if args.launch:
                direct.install_bundle(session, bundle)
                holder = acquire_admission(session, result["node"])
                try:
                    # Every decision-changing remote check is repeated while
                    # the shared admission mutex is held.
                    result = plan(session, bundle, completed_dependency)
                    resource_locks_available(session, result["node"], result["cpus"])
                    session.node(
                        result["node"], result["late_resource_command"], timeout=60
                    ).require("late resource check")
                    if holder[1].channel.exit_status_ready():
                        raise direct.SafetyError("parallel admission holder exited early")
                    claim_may_exist = True
                    launch_reply = session.node(
                        result["node"],
                        direct.python_command(LAUNCH, json.dumps(result), ROOT),
                        timeout=120,
                    )
                    launch_result = json.loads(launch_reply.stdout)
                    if launch_result.get("claimed") is False:
                        claim_may_exist = False
                    if launch_result.get("state") != "STARTED":
                        raise direct.SafetyError(f"parallel launch did not start: {launch_result}")
                    launch_result["running"] = wait_parallel_started(session, result, launch_result)
                    result = launch_result
                finally:
                    finish_admission(holder)
            print(json.dumps(result, sort_keys=True))
        return 0
    except Exception as exc:
        print(
            json.dumps(
                {
                    "state": "UNKNOWN_ACTIVE" if claim_may_exist else "BLOCKED",
                    "error": str(exc),
                    "automatic_retry_forbidden": claim_may_exist,
                },
                sort_keys=True,
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
