"""Install a new seq17 half1 control after a proven pre-science control failure.

The original numerical snapshot stays installed in place. The sole write mode
requires the completed control2 installation, retained missing-squeue failure and
terminal task record, then installs only the new worker and manifest. Target resources
are observed by that worker immediately before science, not at installation time.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import (
    KeyObservationSession, PASSWORD_ENVIRONMENTS,
)
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport

LOCAL_ROOT = Path(__file__).resolve().parents[2]
QUEUE_PATH = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json")
ROOT = transport.REMOTE_ROOT
PREFIX = "all4_w10_09500000_09562500_recert_r2"
SNAPSHOT = "code_snapshots/stage1_v10k_seq17_half1_direct_20261015"
MANIFEST = SNAPSHOT + "/configs/direct_execution.json"
CONTROL_SNAPSHOT = SNAPSHOT + "_r3"
CONTROL_MANIFEST = CONTROL_SNAPSHOT + "/configs/direct_execution.json"
WORKER = "scripts/revision/stage1_v10k_seq17_direct_worker_20261015.py"
NODES = tuple(f"node{number:03d}" for number in range(1, 8))
CPU_NODES = NODES[:6]
RESOURCE_POLICY = "human_authorized_node001_006_available_resources_20261015"

# One new passive resource observation; deliberately reads no process environ,
# argv, project source, science data, or old job output. It is not admission.
ACCOUNT_BOUND_SOURCE = r'''
import json,os,pathlib,socket,sys,time
node=sys.argv[1];previous_pid=int(sys.argv[2]);host=socket.gethostname().split('.',1)[0]
if host!=node or node not in ('node001','node002','node003','node004','node005','node006','node007') or (os.getuid(),os.getgid())!=(1004,1008):
    raise RuntimeError('passive resource observation node/account differs')
report=dict(schema='stage1_passive_own_account_cpu_bound_v2',node=node,uid=os.getuid(),gid=os.getgid(),
 previous_pid=previous_pid,processes=[],cgroup_scopes={},cgroup_ancestors={},errors=[],observation_complete=False,
 scientific_execution=False,admission_performed=False,environment_read=False)
def compact_cpus(cpus):
    ordered=sorted(cpus);runs=[]
    for cpu in ordered:
        if runs and cpu==runs[-1][1]+1:runs[-1][1]=cpu
        else:runs.append([cpu,cpu])
    return ','.join(str(first) if first==last else str(first)+'-'+str(last) for first,last in runs)
mounts=[]
for line in pathlib.Path('/proc/self/mountinfo').read_text().splitlines():
    before,after=line.split(' - ',1);left=before.split();right=after.split()
    if right[0] in ('cgroup','cgroup2'):
        mounts.append(dict(root=left[3],mountpoint=left[4],version=2 if right[0]=='cgroup2' else 1,
            controllers=right[2].split(',')))
ignored={os.getpid()};parent=os.getppid()
while parent>1:
    ignored.add(parent)
    try:parent=int(pathlib.Path('/proc',str(parent),'stat').read_text().rsplit(')',1)[1].split()[1])
    except (OSError,ValueError):break
scope_ids={}
def ancestor_records(membership):
    hierarchy,controllers,group=membership.split(':',2);controllers=controllers.split(',') if controllers else []
    if hierarchy!='0' and not set(controllers).intersection(('cpu','cpuset')):return None
    if membership in scope_ids:return scope_ids[membership]
    relevant=[m for m in mounts if (m['version']==2 and hierarchy=='0') or
        (m['version']==1 and set(controllers).intersection(('cpu','cpuset')) and set(controllers).intersection(m['controllers']))]
    keys=[]
    for mount in relevant:
        relative=pathlib.PurePosixPath(group).relative_to(pathlib.PurePosixPath(mount['root']))
        base=pathlib.Path(mount['mountpoint']);current=base/relative
        for depth in range(32):
            key=str(current);keys.append(key)
            if key not in report['cgroup_ancestors']:
                names=('cpu.max','cpuset.cpus.effective','cpuset.cpus') if mount['version']==2 else (
                    ('cpu.cfs_quota_us','cpu.cfs_period_us') if 'cpu' in controllers else
                    ('cpuset.effective_cpus','cpuset.cpus'))
                values={}
                for name in names:
                    path=current/name
                    if path.is_file():
                        with path.open('r') as stream:value=stream.read(257)
                        if len(value)>256:raise RuntimeError('cgroup value exceeds small metadata bound')
                        values[name]=value.strip()
                report['cgroup_ancestors'][key]=dict(path=key,version=mount['version'],values=values)
            if current==base:break
            current=current.parent
        else:raise RuntimeError('cgroup ancestor metadata exceeds bound')
    scope='g'+str(len(scope_ids));scope_ids[membership]=scope
    report['cgroup_scopes'][scope]=dict(hierarchy=hierarchy,controllers=controllers,path=group,ancestor_paths=keys)
    return scope
for directory in pathlib.Path('/proc').iterdir():
    if not directory.name.isdigit() or int(directory.name) in ignored:continue
    try:
        if directory.stat().st_uid!=1004:continue
        text=(directory/'stat').read_text();fields=text.rsplit(')',1)[1].split()
        if fields[0]=='Z':continue
        item=dict(pid=int(directory.name),ppid=int(fields[1]),pgid=int(fields[2]),sid=int(fields[3]),
            start_ticks=int(fields[19]),comm=text.split('(',1)[1].rsplit(')',1)[0],threads=int(fields[17]),
            cpu_seconds=(int(fields[11])+int(fields[12]))/os.sysconf('SC_CLK_TCK'),
            affinity_cpulist=compact_cpus(os.sched_getaffinity(int(directory.name))),cwd=os.readlink(directory/'cwd'),
            executable=os.readlink(directory/'exe'),cpu_cgroup_scopes=[])
        tids=sorted(int(entry.name) for entry in (directory/'task').iterdir() if entry.name.isdigit())
        if not tids:raise RuntimeError('live process thread metadata is empty')
        if len(tids)>4096:raise RuntimeError('per-process thread metadata exceeds4096 threads')
        thread_affinity=set();mask_counts={}
        for tid in tids:
            mask=os.sched_getaffinity(tid);thread_affinity.update(mask);key=compact_cpus(mask)
            mask_counts[key]=mask_counts.get(key,0)+1
        if len(tids)!=item['threads']:raise RuntimeError('thread set changed during passive resource observation')
        item.update(thread_affinity_union_cpulist=compact_cpus(thread_affinity),thread_affinity_count=len(tids),
            thread_affinity_groups=[dict(cpulist=mask,count=count) for mask,count in sorted(mask_counts.items())],
            thread_affinity_complete=True)
        for membership in (directory/'cgroup').read_text().splitlines():
            scope=ancestor_records(membership)
            if scope is not None:item['cpu_cgroup_scopes'].append(scope)
        report['processes'].append(item)
        if len(report['processes'])>256:raise RuntimeError('own-user process metadata exceeds256 processes')
    except FileNotFoundError:
        if directory.exists():
            report['errors'].append(dict(pid=int(directory.name),error_type='IncompleteProcessMetadata',
                error='live process or thread metadata disappeared during observation'))
            break
        continue
    except (OSError,ValueError,RuntimeError) as exc:
        report['errors'].append(dict(pid=int(directory.name),error_type=type(exc).__name__,error=str(exc)))
        break
report.update(captured_at_epoch=time.time(),observation_complete=not report['errors'],
 previous_pid_present=any(item['pid']==previous_pid for item in report['processes']))
encoded=json.dumps(report,sort_keys=True)
if len(encoded)>524288:raise RuntimeError('passive resource JSON exceeds512KiB metadata bound')
print(encoded)
raise SystemExit(0 if report['observation_complete'] else 2)
'''


def cpulist_values(specification):
    values = set()
    for token in specification.split(","):
        if "-" in token:
            first, last = map(int, token.split("-"))
            values.update(range(first, last + 1))
        elif token:
            values.add(int(token))
    return values


def passive_account_bound_summary(payload):
    """Summarize kernel observations without treating CPU use as a reservation."""
    if (payload.get("schema") != "stage1_passive_own_account_cpu_bound_v2"
            or payload.get("node") not in NODES or payload.get("uid") != 1004
            or payload.get("gid") != 1008 or payload.get("observation_complete") is not True
            or payload.get("environment_read") is not False):
        raise RuntimeError("complete passive kernel resource observation required")
    groups = {}
    for process in payload["processes"]:
        if (process.get("thread_affinity_complete") is not True
                or process.get("threads", 0) < 1
                or process.get("thread_affinity_count") != process.get("threads")
                or sum(group["count"] for group in process["thread_affinity_groups"]) != process["threads"]):
            raise RuntimeError("all live thread CPU affinities must be observed")
        union = cpulist_values(process["thread_affinity_union_cpulist"])
        grouped = set().union(*(cpulist_values(group["cpulist"]) for group in process["thread_affinity_groups"]))
        if union != grouped:
            raise RuntimeError("the compact thread groups do not cover the observed CPU union")
        group = groups.setdefault(process["pgid"], dict(pgid=process["pgid"], pids=[], affinity=set()))
        group["pids"].append(process["pid"])
        group["affinity"].update(union)
    for group in groups.values():
        group["affinity"] = sorted(group["affinity"])
        group["observed_affinity_logical_cpu_count"] = len(group["affinity"])
    quotas = []
    for record in payload["cgroup_ancestors"].values():
        values = record["values"]
        if "cpu.max" in values:
            quota, period = values["cpu.max"].split()
            if quota != "max":quotas.append(dict(path=record["path"],quota_us=int(quota),period_us=int(period)))
        elif "cpu.cfs_quota_us" in values and int(values["cpu.cfs_quota_us"]) >= 0:
            quotas.append(dict(path=record["path"],quota_us=int(values["cpu.cfs_quota_us"]),
                               period_us=int(values["cpu.cfs_period_us"])))
    return dict(node=payload["node"],previous_pid_present=payload["previous_pid_present"],
        process_groups=list(groups.values()),finite_cpu_bandwidth_quotas=quotas,
        quota_is_bandwidth_not_a_logical_cpu_reservation=True,
        single_node_observation_is_complete_account_admission=False,
        new_unmanaged_process_admission="NOT_IMPLEMENTED_PENDING_ACTUAL_BOUND_REVIEW")

# Small metadata only. This is allocation accounting, not Slurm management.
ACCOUNT_SOURCE = r'''
import json,os,pathlib,socket,subprocess,sys,time
root=pathlib.Path(sys.argv[1]);prefix=sys.argv[2];snapshot=sys.argv[3];installed=sys.argv[4]=='1'
host=socket.gethostname().split('.',1)[0]
if (host,os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('login host/account identity differs')
reply=subprocess.run(['squeue','-h','-o','%A|%u|%T|%N|%C'],capture_output=True,text=True,timeout=30)
if reply.returncode or len(reply.stdout)>8192 or len(reply.stderr)>8192:
    raise RuntimeError('complete legacy allocation accounting unavailable')
rows=[]
for line in reply.stdout.splitlines():
    fields=line.strip().split('|')
    if len(fields)!=5 or not fields[4].isdigit(): raise RuntimeError('legacy allocation row differs')
    rows.append(dict(job_id=fields[0],user=fields[1],state=fields[2],nodes=fields[3],logical_cpus=int(fields[4])))
coordinate=prefix.removeprefix('all4_w10_').removesuffix('_recert_r2')
families=('.slurm_runs/stage1_v10k','.direct_runs/stage1_v10k','.direct_dispatches/stage1_v10k',
 '.slurm_claims/stage1_v10k','.slurm_submit_intents/stage1_v10k','.slurm_submit_receipts/stage1_v10k',
 '.direct_claims/stage1_v10k','.direct_launch_intents/stage1_v10k',
 '.direct_transition_claims/stage1_v10k_by_prefix','.scheduleurm_runs/stage1_v10k',
 '.scheduleurm_claims/stage1_v10k','.scheduleurm_launch_intents/stage1_v10k')
existing=[str(p.relative_to(root)) for family in families for p in (root/family).glob('*'+coordinate+'*')]
result=root/'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2'
existing.extend(str(p.relative_to(root)) for p in result.glob('*'+coordinate+'*'))
if (root/snapshot).exists() and not installed: existing.append(snapshot)
if (root/'.direct_locks/stage1_v10k_orphan_block.json').exists():existing.append('legacy_orphan_block')
existing.extend(str(p.relative_to(root)) for p in (root/'.direct_locks/stage1_v10k_orphans').glob('*.json'))
print(json.dumps(dict(hostname=host,uid=os.getuid(),gid=os.getgid(),captured_at_epoch=time.time(),queue=rows,existing=existing,
 coordinate_family_complete=True),sort_keys=True))
'''

NODE_SOURCE = r'''
import fcntl,json,os,pathlib,socket,sys,time
root=pathlib.Path(sys.argv[1]);node=sys.argv[2]
if socket.gethostname().split('.',1)[0]!=node or (os.getuid(),os.getgid())!=(1004,1008):
    raise RuntimeError('compute node/account identity differs')
own=[];ignored={os.getpid()};parent=os.getppid()
while parent>1:
    ignored.add(parent)
    try:parent=int(pathlib.Path('/proc',str(parent),'stat').read_text().rsplit(')',1)[1].split()[1])
    except (OSError,ValueError):break
ticks=os.sysconf('SC_CLK_TCK')
for directory in pathlib.Path('/proc').iterdir():
    if not directory.name.isdigit() or int(directory.name) in ignored:continue
    try:
        if directory.stat().st_uid!=1004:continue
        status=(directory/'stat').read_text();comm=status.split('(',1)[1].rsplit(')',1)[0]
        fields=status.rsplit(')',1)[1].split()
        if fields[0]=='Z':continue
        argv=(directory/'cmdline').read_bytes()[:2048].replace(b'\0',b' ').decode('utf-8','replace')
        own.append(dict(pid=int(directory.name),ppid=int(fields[1]),comm=comm,
            cpu_seconds=(int(fields[11])+int(fields[12]))/ticks,argv=argv,
            cgroup=(directory/'cgroup').read_text()[:1024]))
    except (OSError,ValueError,IndexError):continue
if len(own)>256:raise RuntimeError('own-account process metadata exceeds small observation bound')
allowed=sorted(os.sched_getaffinity(0));topology=[]
for cpu in allowed:
    p=pathlib.Path('/sys/devices/system/cpu')/('cpu'+str(cpu))/'topology'
    topology.append([cpu,int((p/'physical_package_id').read_text()),int((p/'core_id').read_text())])
mem={line.split(':',1)[0]:int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines()}
def available(path,shared=False):
    if not path.exists():return True
    with path.open('r+b',buffering=0) as stream:
        try:fcntl.flock(stream.fileno(),(fcntl.LOCK_SH if shared else fcntl.LOCK_EX)|fcntl.LOCK_NB)
        except OSError:return False
        fcntl.flock(stream.fileno(),fcntl.LOCK_UN);return True
groups={}
for cpu,package,core in topology:groups.setdefault((package,core),[]).append(cpu)
selected=[min(groups[key]) for key in sorted(groups) if len(groups[key])==2][:12]
print(json.dumps(dict(node=node,uid=os.getuid(),gid=os.getgid(),captured_at_epoch=time.time(),
 processes=own,topology=topology,mem_available_kib=mem['MemAvailable'],load_1m=os.getloadavg()[0],
 shared_guard_available=available(root/'.direct_locks/stage1_v10k.lock',True),
 node_lock_available=available(root/'.direct_locks/resources'/(node+'.v10k.lock')),
 selected_cpu_locks_available=len(selected)==12 and all(available(root/'.direct_locks/resources'/(node+'.cpu'+str(cpu).zfill(3)+'.lock')) for cpu in selected)),sort_keys=True))
'''

INSTALL_SOURCE = r'''
import base64,hashlib,json,os,pathlib,sys
root=pathlib.Path(sys.argv[1]);items=json.loads(sys.argv[2]);installed=[]
for item in items:
    path=root/item['relative'];data=base64.b64decode(item['body_b64'],validate=True)
    if hashlib.sha256(data).hexdigest()!=item['sha256']:raise RuntimeError('source transport differs')
    path.parent.mkdir(parents=True,exist_ok=True)
    descriptor=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o440)
    with os.fdopen(descriptor,'wb') as stream:stream.write(data);stream.flush();os.fsync(stream.fileno())
    installed.append(dict(relative=item['relative'],size=len(data),sha256=item['sha256']))
print(json.dumps(dict(state='EXCLUSIVELY_INSTALLED',files=installed),sort_keys=True))
'''

RUNTIME_SOURCE = r'''
import hashlib,json,pathlib,sys
import numpy,scipy
from petsc4py import PETSc
from slepc4py import SLEPc
root=pathlib.Path(sys.argv[1]);dependencies=json.loads(sys.argv[2]);cache=sys.argv[3]
bad=[]
for relative,expected in dependencies.items():
    path=root/relative
    if relative==cache:
        if not path.is_file() or path.stat().st_size!=2231800531:bad.append(relative)
    elif not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=expected:bad.append(relative)
if bad:raise RuntimeError('required scientific dependency missing or differs: '+str(bad))
if PETSc.COMM_SELF.getSize()!=1:raise RuntimeError('single-rank COMM_SELF differs')
if tuple(PETSc.Sys.getVersion())!=(3,14,0) or tuple(SLEPc.Sys.getVersion())!=(3,14,2):
    raise RuntimeError('accepted PETSc/SLEPc scientific backend differs')
print(json.dumps(dict(scope='NEW_DIRECT_RUNTIME_AND_INPUT_READINESS_ONLY',python=sys.version.split()[0],
 numpy=numpy.__version__,scipy=scipy.__version__,petsc=list(PETSc.Sys.getVersion()),
 slepc=list(SLEPc.Sys.getVersion()),comm_self_size=PETSc.COMM_SELF.getSize(),
 scientific_dependencies_ready=True,cache_bytes=2231800531),sort_keys=True))
'''


def save_exclusive(path, payload):
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, sort_keys=True)
        stream.write("\n")


def current_scheduler_allocations(queue_path=QUEUE_PATH):
    queue = json.loads(Path(queue_path).read_text(encoding="utf-8"))
    return [{key: task.get(key) for key in
             ("id", "node", "status", "cpu_cores", "remote_pids", "process_group",
              "started_at", "launching_started_at")}
            for task in queue["tasks"]
            if task.get("node") in CPU_NODES and task.get("status") in ("running", "launching")]


def select_logical_cpus(topology):
    groups = {}
    for cpu, package, core in topology:
        groups.setdefault((package, core), []).append(cpu)
    pairs = [sorted(groups[key]) for key in sorted(groups) if len(groups[key]) == 2]
    if len(pairs) < 12:
        raise RuntimeError("twelve complete physical-core SMT pairs unavailable")
    return sorted(cpu for pair in pairs[:12] for cpu in pair)


def legacy_contains_node(specification, requested_node):
    """Resolve the CPU node names in an observed Slurm allocation, including ranges."""
    number = int(requested_node.removeprefix("node"))
    for token in re.findall(r"node(?:\[[0-9,-]+\]|[0-9]{3})", specification):
        if token == requested_node:
            return True
        if token.startswith("node["):
            for part in token[5:-1].split(","):
                ends = part.split("-")
                if int(ends[0]) <= number <= int(ends[-1]):
                    return True
    return False


def admission(account, nodes, scheduler_allocations, requested_node, *, now=None, postinstall=False):
    """Use available CPU-node resources under the explicit direct-scheduling policy."""
    now = time.time() if now is None else now
    if set(nodes) != set(CPU_NODES) or requested_node not in CPU_NODES:
        raise RuntimeError("complete node001-node006 CPU observation required")
    if (account.get("hostname"), account.get("uid"), account.get("gid")) != ("zndx", 1004, 1008):
        raise RuntimeError("login host or account identity differs")
    if account["existing"] or not account.get("coordinate_family_complete"):
        raise RuntimeError("new coordinate family is occupied or incomplete")
    captures = [account["captured_at_epoch"], *(item["captured_at_epoch"] for item in nodes.values())]
    if any(not 0 <= now - captured <= 120 for captured in captures):
        raise RuntimeError("CPU candidate/target observation is no longer fresh")
    active_states = {"RUNNING", "COMPLETING", "CONFIGURING", "RESIZING", "SUSPENDED"}
    legacy = [row for row in account["queue"] if row["state"] in active_states]
    if any(legacy_contains_node(row["nodes"], requested_node) for row in legacy):
        raise RuntimeError("requested node has a live legacy allocation")
    for node, observed in nodes.items():
        if (observed.get("node"), observed.get("uid"), observed.get("gid")) != (node, 1004, 1008):
            raise RuntimeError("node or account identity differs")
    target = nodes[requested_node]
    processes = {item["pid"]: item for item in target["processes"]}
    scheduled = [task for task in scheduler_allocations if task["node"] == requested_node]
    roots = set()
    for task in scheduled:
        pids = set(task.get("remote_pids") or ())
        if task.get("process_group"):
            pids.add(task["process_group"])
        if not pids or not pids.intersection(processes):
            raise RuntimeError("scheduler allocation is not reconciled to live own-user processes")
        roots.update(pids)
    known = set(roots)
    while True:
        enlarged = known | {pid for pid, item in processes.items() if item["ppid"] in known}
        if enlarged == known:
            break
        known = enlarged
    for pid, item in processes.items():
        if pid in known:
            continue
        scientific = item["comm"].lower().startswith(("python", "julia", "rscript", "java", "matlab"))
        busy = item["cpu_seconds"] > 10 and item["comm"] not in {"sshd", "bash", "sh", "sleep", "tmux"}
        if scientific or busy:
            raise RuntimeError(f"unreconciled own-user compute process on {requested_node}: pid {pid}")
    if scheduled:
        raise RuntimeError("requested node has a direct scheduler allocation")
    if (target["mem_available_kib"] < 100663296 or target["load_1m"] > 18
            or not target["shared_guard_available"] or not target["node_lock_available"]
            or not target["selected_cpu_locks_available"]):
        raise RuntimeError("unchanged node memory/load/resource-lock admission held")
    return dict(captured_at_epoch=min(captures), cpu_resource_policy=RESOURCE_POLICY,
                cpu_candidates_complete=True, node_complete=True, coordinate_family_complete=True,
                parallel_interval_limit=6,
                postinstall=postinstall, logical_cpus=select_logical_cpus(target["topology"]))


def retained_request(report, session, label, source, *args, node=None, environment=None):
    command = transport.python_command(source, *args,
        environment={"PYTHONDONTWRITEBYTECODE": "1", **(environment or {})})
    reply = session.node(node, command, timeout=60) if node else session.login(command, timeout=60)
    report["requests"].append(dict(label=label, node=node, stdout=reply.stdout,
                                   stderr=reply.stderr, returncode=reply.returncode))
    if reply.returncode or reply.stderr:
        raise RuntimeError(label + " failed or incomplete; no further remote action")
    return json.loads(reply.stdout)


def reconcile_scheduler_captures(before, after, nodes, requested_node):
    """Fold completed records once; do not turn a newly launched task into room."""
    before = [task for task in before if task["node"] == requested_node]
    after = [task for task in after if task["node"] == requested_node]
    earlier = {task["id"]: task for task in before}
    later = {task["id"]: task for task in after}
    reconciled = list(after)
    dropped, retained = [], []
    identity_fields = ("node", "cpu_cores", "remote_pids", "process_group")
    for task in after:
        observed = nodes[task["node"]]
        old = earlier.get(task["id"])
        changed = old is None or any(task.get(key) != old.get(key) for key in identity_fields)
        started = task.get("started_at") or task.get("launching_started_at")
        if ((isinstance(started, (int, float)) and started > observed["captured_at_epoch"])
                or (changed and not isinstance(started, (int, float)))):
            raise RuntimeError("scheduler allocation started or changed after its node capture")
    for task_id, task in earlier.items():
        if task_id in later:
            continue
        processes = {item["pid"]: item for item in nodes[task["node"]]["processes"]}
        roots = set(task.get("remote_pids") or ())
        if task.get("process_group"):
            roots.add(task["process_group"])
        descendants = set(roots)
        while True:
            expanded = descendants | {
                pid for pid, item in processes.items() if item["ppid"] in descendants}
            if expanded == descendants:
                break
            descendants = expanded
        if descendants.intersection(processes) or (not roots and processes):
            reconciled.append(task)
            retained.append(task_id)
        else:
            dropped.append(task_id)
    return reconciled, dict(completed_absent_from_node_capture=dropped,
        completed_but_observed_processes_retained=retained,
        newly_started_after_node_capture_allowed=False)


def capture_admission(report, session, node, *, installed):
    scheduler_capture = dict(phase="postinstall" if installed else "preinstall",
        before=dict(captured_at_epoch=time.time(), allocations=current_scheduler_allocations()))
    report.setdefault("scheduler_account_observations", []).append(scheduler_capture)
    account = retained_request(report, session, "complete_account_and_new_coordinate", ACCOUNT_SOURCE,
                               ROOT, PREFIX, SNAPSHOT, "1" if installed else "0")
    nodes = {name: retained_request(report, session, "current_compute_account", NODE_SOURCE,
                                   ROOT, name, node=name) for name in CPU_NODES}
    scheduler_capture["after"] = dict(captured_at_epoch=time.time(),
                                      allocations=current_scheduler_allocations())
    scheduled, scheduler_capture["reconciliation"] = reconcile_scheduler_captures(
        scheduler_capture["before"]["allocations"],
        scheduler_capture["after"]["allocations"], nodes, node)
    return admission(account, nodes, scheduled, node, postinstall=installed)


def source_members():
    import stage1_v10k_seq17_direct_worker_20261015 as worker
    if transport.REMOTE_PYTHON != worker.v3.PYTHON_BIN.as_posix():
        raise RuntimeError("preparation and scientific worker interpreter paths differ")
    members = []
    for relative in worker.BUNDLE_FILES:
        relative = Path(relative).as_posix()
        body = (LOCAL_ROOT / relative).read_bytes()
        if relative.endswith("/stage1_slepc_spectrum_slice.py") and hashlib.sha256(body).hexdigest() != worker.v3.EXPECTED_SOLVER_SHA256:
            raise RuntimeError("local accepted scientific solver differs before Session")
        members.append(dict(relative=SNAPSHOT + "/" + relative, size=len(body),
                            sha256=hashlib.sha256(body).hexdigest(),
                            body_b64=base64.b64encode(body).decode()))
    return members, worker


def account_hold_continuation(previous_output, node):
    """A completed read-only capacity hold did not consume source installation."""
    previous_output = Path(previous_output)
    if not previous_output.is_absolute():
        raise ValueError("the retained previous account hold must be an absolute path")
    previous_intent = previous_output.with_name(previous_output.stem + ".intent.json")
    intent = json.loads(previous_intent.read_text(encoding="utf-8"))
    previous = json.loads(previous_output.read_text(encoding="utf-8"))
    error = previous.get("error", "")
    stale_scheduler_hold = (
        error == "scheduler allocation is not reconciled to live own-user processes")
    if (intent.get("state") != "CONSUMED_BEFORE_SESSION" or intent.get("node") != node
            or intent.get("scope") not in ("NEW_SEQ17_HALF1_DIRECT_PREPARATION",
                                           "NEW_SEQ17_HALF1_ACCOUNT_HOLD_CONTINUATION")
            or intent.get("install") is not True or previous.get("state") != "HELD"
            or previous.get("scientific_execution") is not False
            or previous.get("scientific_acceptance") is not False
            or not (error.startswith("unreconciled own-user compute process on ")
                    or stale_scheduler_hold)
            or any(key in previous for key in ("installation", "manifest_installation",
                                               "direct_runtime_readiness", "manifest", "scheduler"))):
        raise RuntimeError("only the completed pre-install own-account hold can continue")
    requests = previous.get("requests", [])
    historical_nodes = tuple(item.get("node") for item in requests[1:])
    if historical_nodes not in (NODES, CPU_NODES):
        raise RuntimeError("the earlier fixed node capture sequence was incomplete")
    expected = [("complete_account_and_new_coordinate", None)] + [
        ("current_compute_account", name) for name in historical_nodes]
    if ([(item.get("label"), item.get("node")) for item in requests] != expected
            or any(item.get("returncode") != 0 or item.get("stderr") for item in requests)):
        raise RuntimeError("failed or uncertain selected-session requests cannot be replayed")
    account = json.loads(requests[0]["stdout"])
    if (account.get("existing") != [] or account.get("coordinate_family_complete") is not True
            or (account.get("hostname"), account.get("uid"), account.get("gid")) != ("zndx", 1004, 1008)):
        raise RuntimeError("the earlier new-target observation was incomplete or occupied")
    empty_nodes = []
    for name, item in zip(historical_nodes, requests[1:]):
        observed = json.loads(item["stdout"])
        if (observed.get("node"), observed.get("uid"), observed.get("gid")) != (name, 1004, 1008):
            raise RuntimeError("the earlier own-account node observation was incomplete")
        if observed.get("processes") == []:
            empty_nodes.append(name)
    proof = {}
    if stale_scheduler_hold:
        own_active = [row for row in account["queue"] if row["user"] == "zhengliang01"
            and row["state"] in {"RUNNING", "COMPLETING", "CONFIGURING", "RESIZING", "SUSPENDED"}]
        if empty_nodes != list(historical_nodes) or own_active:
            raise RuntimeError("stale-scheduler continuation requires the complete "
                               "own-process captures and legacy allocations empty")
        proof = dict(previous_hold_reason="COMPLETED_PREINSTALL_STALE_SCHEDULER_RECORD",
            previous_empty_own_process_nodes=empty_nodes, previous_own_legacy_active_count=0,
            historical_scheduler_task_identity_unobserved=True)
    return dict(previous_intent=str(previous_intent), previous_output=str(previous_output),
                previous_state="HELD_BEFORE_RUNTIME_OR_INSTALLATION",
                earlier_capture_is_current_capacity=False, cpu_resource_policy=RESOURCE_POLICY,
                **proof)


def prepare_once(intent_path, output_path, node, identities, *, install=False,
                 session_factory=None, continue_held_account=None):
    if install:
        raise ValueError("the original source installation is consumed; use the new control-only continuation")
    if not Path(intent_path).is_absolute() or not Path(output_path).is_absolute():
        raise ValueError("absolute exclusive preparation intent/output required")
    if Path(intent_path) == Path(output_path):
        raise ValueError("preparation intent and output must differ")
    continuation = None
    if continue_held_account is not None:
        if not install:
            raise ValueError("account-hold continuation is for the still-unattempted --install-once phase")
        continuation = account_hold_continuation(continue_held_account, node)
    save_exclusive(intent_path, dict(state="CONSUMED_BEFORE_SESSION", node=node,
        scope="NEW_SEQ17_HALF1_ACCOUNT_HOLD_CONTINUATION" if continuation else "NEW_SEQ17_HALF1_DIRECT_PREPARATION",
        install=install, cpu_resource_policy=RESOURCE_POLICY,
        **({"continued_from": continuation} if continuation else {})))
    report = dict(state="HELD", scientific_execution=False, scientific_acceptance=False, requests=[],
                  cpu_resource_policy=RESOURCE_POLICY)
    if continuation:
        report["continued_from"] = continuation
    code = 2
    with Path(output_path).open("x", encoding="utf-8") as stream:
        try:
            members, worker = source_members()
            with (session_factory or (lambda: KeyObservationSession(identities)))() as session:
                report["selected_gateway"] = session.selected_gateway
                report["preinstall_admission"] = capture_admission(report, session, node, installed=False)
                dependencies = {path.as_posix(): digest for path, digest in worker.v3.EXPECTED_HASHES.items()}
                report["direct_runtime_readiness"] = retained_request(report, session, "new_direct_runtime_readiness",
                    RUNTIME_SOURCE, ROOT, json.dumps(dependencies), worker.v3.CACHE_REL.as_posix(), node=node,
                    environment=dict(PETSC_DIR=worker.v3.PETSC_DIR, PETSC_ARCH=worker.v3.PETSC_ARCH,
                        SLEPC_DIR=worker.v3.SLEPC_DIR, PYTHONPATH=worker.v3.SLEPC_PYTHON,
                        LD_LIBRARY_PATH=f"{worker.v3.SLEPC_DIR}/{worker.v3.PETSC_ARCH}/lib:{worker.v3.PETSC_DIR}/{worker.v3.PETSC_ARCH}/lib",
                        OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1"))
                if install:
                    report["installation"] = []
                    for member in members:
                        report["installation"].append(retained_request(report, session, "exclusive_source_install",
                            INSTALL_SOURCE, ROOT, json.dumps([member])))
                    admitted = capture_admission(report, session, node, installed=True)
                    run_id = "seq17_09500000_09562500_r2_direct_" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
                    manifest = dict(execution_protocol=worker.PROTOCOL, sequence=17, half=1,
                        prefix=PREFIX, interval=[.95, .95625],
                        requested_node=node, logical_cpu_list=admitted.pop("logical_cpus"), run_id=run_id,
                        scheduler_task_id=None, code_snapshot=SNAPSHOT,
                        files={item["relative"]: item["sha256"] for item in members},
                        scientific_dependencies=dependencies,
                        admission=admitted, **worker.SETTINGS)
                    body = json.dumps(manifest, sort_keys=True).encode() + b"\n"
                    item = dict(relative=MANIFEST, sha256=hashlib.sha256(body).hexdigest(),
                                body_b64=base64.b64encode(body).decode())
                    report["manifest_installation"] = retained_request(report, session, "exclusive_direct_manifest",
                                                                         INSTALL_SOURCE, ROOT, json.dumps([item]))
                    report.update(state="READY_FOR_SOLE_DIRECT_SCHEDULEURM_DISPATCH", manifest=manifest,
                        scheduler=dict(node=node, cwd=ROOT, cpu_physical_cores=12, ram_mb=65536, vram_mb=0,
                            max_auto_retry=0, protect_from_auto_eviction=True, skip_launch_staging=True,
                            environment="none", result_sync=False,
                            command=shlex.join(["env", "PYTHONDONTWRITEBYTECODE=1", "OMP_NUM_THREADS=12",
                                "MKL_NUM_THREADS=12", "OPENBLAS_NUM_THREADS=12",
                                transport.REMOTE_PYTHON, "-u", ROOT + "/" + SNAPSHOT + "/" + WORKER,
                                "--half", "1", "--manifest", ROOT + "/" + MANIFEST, "--run-id", run_id])
                                + ' --scheduler-task-id "$SCHEDULEURM_TASK_ID"'))
                else:
                    report["state"] = "PREFLIGHT_ONLY_NO_INSTALL_NO_SCIENCE"
                code = 0
        except Exception as exc:
            report.update(error_type=type(exc).__name__, error=str(exc), no_remote_replay=True)
        finally:
            json.dump(report, stream, sort_keys=True)
            stream.write("\n")
    return report, code


def installed_control_continuation(installed_output, local_submit_output, node):
    """Bind the successful original installation to its provably local-only refusal."""
    installed = json.loads(Path(installed_output).read_text(encoding="utf-8"))
    refused = json.loads(Path(local_submit_output).read_text(encoding="utf-8"))
    old = installed.get("manifest", {})
    expected = {SNAPSHOT + "/scripts/revision/" + name for name in (
        "stage1_v10k_seq17_direct_worker_20261015.py", "stage1_v10k_slurm_runner_v1.py",
        "stage1_v10k_parallel_runner_v3.py", "stage1_slepc_spectrum_slice.py")}
    if (installed.get("state") != "READY_FOR_SOLE_DIRECT_SCHEDULEURM_DISPATCH"
            or installed.get("scientific_execution") is not False
            or installed.get("scientific_acceptance") is not False
            or old.get("requested_node") != node or old.get("prefix") != PREFIX
            or old.get("code_snapshot") != SNAPSHOT or old.get("interval") != [.95, .95625]
            or set(old.get("files", {})) != expected
            or len(installed.get("installation", [])) != 4
            or any(item.get("state") != "EXCLUSIVELY_INSTALLED" for item in installed["installation"])
            or installed.get("manifest_installation", {}).get("state") != "EXCLUSIVELY_INSTALLED"
            or not installed.get("requests")
            or any(item.get("returncode") != 0 or item.get("stderr")
                   for item in installed.get("requests", []))):
        raise RuntimeError("the completed original installation record is required")
    refusal_line = ("scheduler submit: error: argument --require-node: invalid choice: "
                    + repr(node) + " (choose from local)")
    if (refused.get("returncode") != 2 or refused.get("stdout") != ""
            or refused.get("run_id") != old.get("run_id")
            or refused.get("stderr", "").strip().splitlines()[-1:] != [refusal_line]):
        raise RuntimeError("the exact local argparse refusal with zero submission effect is required")
    return old, dict(original_installation=str(installed_output),
        local_argparse_zero_effect=str(local_submit_output),
        original_science_unattempted=True, original_installation_reused_in_place=True,
        original_preparation_timestamp_is_current_capacity=False)


def pre_science_failure_continuation(installed_output, failure_output, terminal_task_output, node):
    """This exact failed control never reached the scientific intent or solver."""
    installed = json.loads(Path(installed_output).read_text(encoding="utf-8"))
    observed = json.loads(Path(failure_output).read_text(encoding="utf-8"))
    terminal = json.loads(Path(terminal_task_output).read_text(encoding="utf-8"))
    old = installed.get("manifest", {})
    control2 = SNAPSHOT + "_r2"
    expected = {SNAPSHOT + "/scripts/revision/" + name for name in (
        "stage1_v10k_slurm_runner_v1.py", "stage1_v10k_parallel_runner_v3.py",
        "stage1_slepc_spectrum_slice.py")} | {control2 + "/" + WORKER}
    if (installed.get("state") != "READY_FOR_SOLE_NEW_CONTROL_SCHEDULEURM_DISPATCH"
            or installed.get("scientific_execution") is not False
            or installed.get("scientific_acceptance") is not False
            or old.get("code_snapshot") != control2 or old.get("requested_node") != node
            or old.get("prefix") != PREFIX or old.get("interval") != [.95, .95625]
            or set(old.get("files", {})) != expected
            or installed.get("control_installation", {}).get("state") != "EXCLUSIVELY_INSTALLED"
            or installed.get("manifest_installation", {}).get("state") != "EXCLUSIVELY_INSTALLED"
            or not installed.get("requests")
            or any(item.get("returncode") != 0 or item.get("stderr") for item in installed["requests"])
            or observed.get("returncode") != 0 or observed.get("stderr") != ""):
        raise RuntimeError("complete control2 installation and successful retained failure observation required")
    failure = json.loads(observed["stdout"])
    tail = failure.get("tails", {}).get("scheduler_log", "")
    if ((failure.get("node"), failure.get("uid"), failure.get("gid"), failure.get("task_id"))
            != (node, 1004, 1008, "t0247")
            or failure.get("run_id") != old.get("run_id")
            or any(failure.get(key) is not None for key in ("intent", "receipt", "exit", "latest_heartbeat"))
            or failure.get("heartbeat_count") != 0
            or any(failure.get("tails", {}).get(key) is not None for key in ("solver_stdout", "solver_stderr"))
            or control2 + "/" + WORKER not in tail or "fresh_target_admission" not in tail
            or "FileNotFoundError: [Errno 2] No such file or directory: 'squeue'" not in tail
            or terminal.get("task_id") != "t0247" or terminal.get("status") != "failed"
            or terminal.get("node") != node or terminal.get("run_id") != old.get("run_id")
            or terminal.get("max_auto_retry") != 0 or terminal.get("automatic_retry_task_ids") != []):
        raise RuntimeError("only the exact terminal t0247 missing-squeue failure before science may continue")
    return old, dict(previous_control_installation=str(installed_output),
        pre_science_failure_observation=str(failure_output), terminal_task_record=str(terminal_task_output),
        failed_task_id="t0247", failed_task_retired=True, original_science_unattempted=True,
        original_numerical_installation_reused_in_place=True)


def install_control_once(intent_path, output_path, node, identities, *, installed_output,
                         pre_science_failure_output, terminal_task_output, session_factory=None):
    if not all(Path(path).is_absolute() for path in
               (intent_path, output_path, installed_output, pre_science_failure_output, terminal_task_output)):
        raise ValueError("absolute new control intent/output and retained evidence paths required")
    old, continuation = pre_science_failure_continuation(
        installed_output, pre_science_failure_output, terminal_task_output, node)
    import stage1_v10k_seq17_direct_worker_20261015 as worker
    if (worker.SNAPSHOT_REL.as_posix() != CONTROL_SNAPSHOT
            or worker.NUMERICAL_SNAPSHOT_REL.as_posix() != SNAPSHOT):
        raise RuntimeError("new control and preserved numerical snapshots differ")
    body = (LOCAL_ROOT / WORKER).read_bytes()
    member = dict(relative=CONTROL_SNAPSHOT + "/" + WORKER, size=len(body),
                  sha256=hashlib.sha256(body).hexdigest(), body_b64=base64.b64encode(body).decode())
    files = {path: digest for path, digest in old["files"].items()
             if not path.endswith("/stage1_v10k_seq17_direct_worker_20261015.py")}
    files[member["relative"]] = member["sha256"]
    run_id = worker.RUN_ID_PREFIX + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    manifest = dict(execution_protocol=worker.PROTOCOL, sequence=17, half=1, prefix=PREFIX,
        interval=[.95, .95625], requested_node=node, logical_cpu_list=old["logical_cpu_list"],
        run_id=run_id, scheduler_task_id=None, code_snapshot=CONTROL_SNAPSHOT, files=files,
        scientific_dependencies=old["scientific_dependencies"], continued_from=continuation,
        admission=dict(cpu_resource_policy=RESOURCE_POLICY, parallel_interval_limit=6,
                       actual_target_admission="AT_WORKER_BEFORE_SCIENCE"), **worker.SETTINGS)
    save_exclusive(intent_path, dict(state="CONSUMED_BEFORE_SESSION", node=node,
        scope="NEW_SEQ17_HALF1_CONTROL3_AFTER_PROVEN_PRE_SCIENCE_SQUEUE_FAILURE", continued_from=continuation))
    report = dict(state="HELD", scientific_execution=False, scientific_acceptance=False,
                  continued_from=continuation, requests=[])
    code = 2
    with Path(output_path).open("x", encoding="utf-8") as stream:
        try:
            with (session_factory or (lambda: KeyObservationSession(identities)))() as session:
                report["selected_gateway"] = session.selected_gateway
                report["control_installation"] = retained_request(report, session,
                    "exclusive_new_control_only", INSTALL_SOURCE, ROOT, json.dumps([member]))
                manifest_body = json.dumps(manifest, sort_keys=True).encode() + b"\n"
                item = dict(relative=CONTROL_MANIFEST,
                    sha256=hashlib.sha256(manifest_body).hexdigest(),
                    body_b64=base64.b64encode(manifest_body).decode())
                report["manifest_installation"] = retained_request(report, session,
                    "exclusive_new_control_manifest", INSTALL_SOURCE, ROOT, json.dumps([item]))
                command = shlex.join(["env", "PYTHONDONTWRITEBYTECODE=1", "OMP_NUM_THREADS=12",
                    "MKL_NUM_THREADS=12", "OPENBLAS_NUM_THREADS=12", transport.REMOTE_PYTHON,
                    "-u", ROOT + "/" + CONTROL_SNAPSHOT + "/" + WORKER,
                    "--half", "1", "--manifest", ROOT + "/" + CONTROL_MANIFEST, "--run-id", run_id])
                report.update(state="READY_FOR_SOLE_NEW_CONTROL_SCHEDULEURM_DISPATCH", manifest=manifest,
                    scheduler=dict(node=node, cwd=ROOT, cpu_physical_cores=12, ram_mb=65536, vram_mb=0,
                        max_auto_retry=0, protect_from_auto_eviction=True, skip_launch_staging=True,
                        environment="none", result_sync=False,
                        command=command + ' --scheduler-task-id "$SCHEDULEURM_TASK_ID"'))
                code = 0
        except Exception as exc:
            report.update(error_type=type(exc).__name__, error=str(exc), no_remote_replay=True)
        finally:
            json.dump(report, stream, sort_keys=True)
            stream.write("\n")
    return report, code


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", choices=CPU_NODES, required=True)
    parser.add_argument("--intent-path", type=Path, required=True)
    parser.add_argument("--output-path", type=Path, required=True)
    parser.add_argument("--install-once", action="store_true")
    parser.add_argument("--continue-installed-control", type=Path, required=True)
    parser.add_argument("--pre-science-failure", type=Path, required=True)
    parser.add_argument("--terminal-task-record", type=Path, required=True)
    for name in ("gpu2", "gpu1", "linux311", "hpc"):
        parser.add_argument("--" + name + "-identity-file", type=Path, required=True)
    try:
        args = parser.parse_args(argv)
        if not args.install_once:
            parser.error("this new control-only continuation requires --install-once")
        report, code = install_control_once(args.intent_path, args.output_path, args.node,
            {"GPU2": args.gpu2_identity_file, "GPU1": args.gpu1_identity_file,
             "311linux": args.linux311_identity_file, "HPC": args.hpc_identity_file},
            installed_output=args.continue_installed_control,
            pre_science_failure_output=args.pre_science_failure,
            terminal_task_output=args.terminal_task_record)
        print(json.dumps({key: report.get(key) for key in
            ("state", "error_type", "error", "scientific_execution", "scientific_acceptance")}
            | {"output_path": str(args.output_path)}, sort_keys=True))
        return code
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)


if __name__ == "__main__":
    raise SystemExit(main())
