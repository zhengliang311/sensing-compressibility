"""PREPARATION_ONLY software identity scheduler; every remote mode is NOT_INVOKED.

Requires an independently reviewed software request, not a scientific binding.
One pinned session is used; any uncertainty after the local intent forbids replay.
"""

import argparse
import ast
import base64
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import time
from types import SimpleNamespace

LOCAL_ROOT = Path(__file__).resolve().parents[2]
ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007"
PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
FAMILY = "stage1_v10k_parent_runtime_identity"
JOB_NAME = "s1-parent-runtime-identity"
NAMES = dict(worker="stage1_v10k_parent_runtime_identity_worker_20261007.py",
             launcher="launch_stage1_v10k_parent_runtime_identity_20261007.sh",
             guard="hpc_compute_guard.py")
ENV = {"PYTHONDONTWRITEBYTECODE": "1"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def build_contract(request):
    require(request.get("scope") == "software_identity_only" and
            request.get("software_review") == "INDEPENDENTLY_REVIEWED",
            "independent software-only request required")
    target = request["request_id"]
    require(isinstance(target, str) and re.fullmatch(r"[a-z0-9_-]{1,64}", target), "explicit software target required")
    require(request["python_executable"] == PYTHON, "fixed scomp-py310 executable required")
    snapshot, output = PurePosixPath(request["snapshot"]), PurePosixPath(request["output"])
    for path, category in ((snapshot, "code_snapshots"), (output, "software_runs")):
        require(path == PurePosixPath(ROOT) / category / FAMILY / target, "target-specific software paths required")
    allocation = request["allocation"]
    require(set(allocation) == {"node", "partition", "cpus", "memory_mib", "walltime",
        "account_cpu_limit", "minimum_live_memory_mib", "maximum_live_load"}, "complete explicit allocation required")
    require(allocation["node"] in {f"node{i:03d}" for i in range(1, 7)} and
            allocation["partition"] == "cpu", "CPU node001-node006 required")
    require(all(type(allocation[key]) is int and allocation[key] > 0 for key in
        ("cpus", "memory_mib", "account_cpu_limit", "minimum_live_memory_mib")) and
        allocation["cpus"] <= allocation["account_cpu_limit"] and
        allocation["memory_mib"] <= allocation["minimum_live_memory_mib"] and
        type(allocation["maximum_live_load"]) in (int, float) and
        0 <= allocation["maximum_live_load"] < float("inf") and
        isinstance(allocation["walltime"], str) and
        re.fullmatch(r"(?:\d+-)?\d{1,2}:\d{2}:\d{2}", allocation["walltime"]), "capacity-derived allocation missing")
    basis = request["allocation_basis"]
    require(basis.get("kind") == "capacity_derived_software_only" and
        isinstance(basis.get("record"), str) and basis["record"].strip() and
        basis.get("chosen_allocation") == allocation, "reviewed capacity basis differs")
    require(set(request["sources"]) == set(NAMES), "exact software source closure required")
    members = []
    for role, name in NAMES.items():
        record = request["sources"][role]
        source = Path(record["path"])
        require(source.is_absolute() and source.name == name, "explicit reviewed source path required")
        require(0 < source.stat().st_size <= 65536, "software source must be small")
        body = source.read_bytes()
        require(body == base64.b64decode(record["body_b64"], validate=True), "reviewed source bytes differ")
        members.append(dict(path=str(snapshot / "scripts/revision" / name), body_b64=record["body_b64"],
                            mode="755" if role == "launcher" else "644"))
    return dict(request_id=target, snapshot=str(snapshot), output=str(output), allocation=allocation,
                allocation_basis=basis, python_executable=PYTHON, members=members,
                launcher=str(snapshot / "scripts/revision" / NAMES["launcher"]))


RECONCILE = r'''
import base64,json,os,pathlib,pwd,subprocess,sys
root=pathlib.Path(sys.argv[1]); c=json.loads(sys.argv[2]); installed=sys.argv[3]=='1'
family='stage1_v10k_parent_runtime_identity'; job='s1-parent-runtime-identity'
if (os.getuid(),os.getgid())!=(1004,1008): raise RuntimeError('software account identity differs')
existing=[]
for directory in (root/'.slurm_submit_intents'/family,root/'.slurm_submit_receipts'/family,
                  root/'software_runs'/family):
    existing.extend(str(path) for path in directory.glob('*'))
existing.extend(str(path) for path in (root/'logs').glob(family+'_*'))
snapshots=list((root/'code_snapshots'/family).glob('*'))
existing.extend(str(path) for path in snapshots if not installed or str(path)!=c['snapshot'])
if installed:
    for member in c['members']:
        path=pathlib.Path(member['path'])
        if not path.is_file() or path.stat().st_size>65536 or path.read_bytes()!=base64.b64decode(member['body_b64']):
            raise RuntimeError('installed software source differs')
def query(argv): return subprocess.check_output(argv,text=True,timeout=30).strip()
owner=pwd.getpwuid(os.getuid()).pw_name
queue=query(['squeue','-h','-u',owner,'-o','%i|%t|%C|%j|%k'])
rows=[line.split('|') for line in queue.splitlines()]
matching=[row for row in rows if row[3]==job or row[4].startswith(family+'_')]
accounting=query(['sacct','-n','-X','-u',owner,'--name='+job,'-S','2026-10-07',
                  '--format=JobIDRaw,JobName%80,State,ExitCode','-P'])
active=sum(int(row[2]) for row in rows if row[1] in ('R','CG','CF'))
node=c['allocation']['node']
node_queue=query(['squeue','-h','-w',node,'-o','%i'])
state=query(['sinfo','-N','-n',node,'-h','-o','%N|%T|%c']).split('|')
python=pathlib.Path(c['python_executable'])
if not python.is_file() or not os.access(python,os.X_OK): raise RuntimeError('fixed Python unavailable')
if not pathlib.Path(c['output']).parent.is_dir(): raise RuntimeError('software output parent missing')
print(json.dumps(dict(existing=existing,matching=matching,accounting=accounting,
    account_allocated_cpus=active,node_queue=node_queue,node_state=state)))
'''

CAPACITY = r'''
import base64,json,os,pathlib,socket,sys
c=json.loads(sys.argv[1]); installed=sys.argv[2]=='1'
if socket.gethostname().split('.',1)[0]!=c['allocation']['node'] or (os.getuid(),os.getgid())!=(1004,1008):
    raise RuntimeError('software capacity identity differs')
if installed:
    for member in c['members']:
        path=pathlib.Path(member['path'])
        if not path.is_file() or path.stat().st_size>65536 or path.read_bytes()!=base64.b64decode(member['body_b64']):
            raise RuntimeError('compute-node software source visibility differs')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
print(json.dumps(dict(mem_available_kib=memory,load_1m=float(pathlib.Path('/proc/loadavg').read_text().split()[0]),logical_cpus=os.cpu_count())))
'''

EXCLUSIVE_RECORD = r'''
import json,os,pathlib,sys
root=pathlib.Path(sys.argv[1]); kind=sys.argv[2]; payload=json.loads(sys.argv[3])
if kind not in ('intent','receipt'): raise ValueError('software record kind differs')
path=root/('.slurm_submit_'+('intents' if kind=='intent' else 'receipts'))/'stage1_v10k_parent_runtime_identity'/(payload['request_id']+'.json')
path.parent.mkdir(parents=True,exist_ok=True)
with path.open('x') as stream:
    json.dump(payload,stream,sort_keys=True); stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
fd=os.open(path.parent,os.O_RDONLY); os.fsync(fd); os.close(fd)
print(json.dumps(dict(state='SOFTWARE_RECORD_RETAINED',path=str(path))))
'''


def install_literal():
    source = LOCAL_ROOT / "scripts/revision/submit_stage1_v10k_slot3_slurm_r3_via_gpu2.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    return ast.literal_eval(next(node.value for node in tree.body if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "INSTALL_FILE" for target in node.targets)))


def load_primitives():
    # Direct-script CLI uses its existing script directory; no shared globals change.
    import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport
    return SimpleNamespace(Session=transport.Session, python_command=transport.python_command,
                           install_file=install_literal())


def scheduler_args(c, mode, run_id=""):
    a = c["allocation"]
    args = ["sbatch", mode, "--partition=cpu", "--nodes=1", "--ntasks=1", "--no-requeue",
        f"--nodelist={a['node']}", f"--cpus-per-task={a['cpus']}", f"--mem={a['memory_mib']}M",
        f"--time={a['walltime']}", f"--job-name={JOB_NAME}"]
    if run_id:
        args += [f"--comment={run_id}", f"--output={ROOT}/logs/{run_id}_%j.out", f"--error={ROOT}/logs/{run_id}_%j.err"]
    return args


def preflight(session, c, primitives, local_existing, installed=False):
    command = primitives.python_command(RECONCILE, ROOT, json.dumps(c), "1" if installed else "0", environment=ENV)
    observed = json.loads(session.login(command).require("software-family reconciliation").stdout)
    require(not local_existing and not any(observed[key] for key in ("existing", "matching", "accounting")),
            "current or earlier software-family attempt requires read-only reconciliation; replay forbidden")
    a, state = c["allocation"], observed["node_state"]
    require(not observed["node_queue"] and state[:2] == [a["node"], "idle"] and int(state[2]) >= a["cpus"]
        and observed["account_allocated_cpus"] + a["cpus"] <= a["account_cpu_limit"], "fresh software CPU admission held")
    capacity = json.loads(session.node(a["node"], primitives.python_command(CAPACITY, json.dumps(c),
        "1" if installed else "0", environment=ENV)).require("software capacity/source visibility").stdout)
    require(capacity["mem_available_kib"] >= 1024*a["minimum_live_memory_mib"] and
        capacity["load_1m"] <= a["maximum_live_load"] and capacity["logical_cpus"] >= a["cpus"],
        f"fresh measured software capacity held: MemAvailable={capacity['mem_available_kib']}KiB "
        f"(minimum={1024*a['minimum_live_memory_mib']}KiB), load_1m={capacity['load_1m']} "
        f"(maximum={a['maximum_live_load']}), logical_cpus={capacity['logical_cpus']} "
        f"(minimum={a['cpus']})")
    args = scheduler_args(c, "--test-only")
    if installed:
        command = shlex.join(args + [c["launcher"], PYTHON, c["snapshot"], c["output"]])
    else:
        launcher = next(member for member in c["members"] if member["path"] == c["launcher"])
        command = "printf %s " + shlex.quote(launcher["body_b64"]) + " | base64 -d | " + shlex.join(args)
    session.login(command).require("software-only Slurm test-only admission")
    return dict(reconciliation=observed, capacity=capacity)


def save_local(directory, kind, payload):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ("submit_" + kind + ".json")).open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, sort_keys=True); stream.write("\n"); stream.flush(); os.fsync(stream.fileno())


def execute(request, submit=False, *, primitives=None, local_root=LOCAL_ROOT):
    c = build_contract(request)
    directory = Path(local_root) / "logs" / FAMILY
    local_existing = [str(path) for path in directory.glob("*")]
    require(not submit or not local_existing, "local software-family attempt consumed; replay forbidden")
    run_id = FAMILY + "_" + c["request_id"] + "_" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    started = called = False
    job_id, stage = None, "LOCAL_INTENT" if submit else "CONNECT"
    record = dict(request_id=c["request_id"], run_id=run_id, scope="software_identity_only",
        snapshot=c["snapshot"], output=c["output"], allocation=c["allocation"], automatic_retry_forbidden=True)
    try:
        if submit:
            started = True
            save_local(directory, "intent", dict(record, state="SOFTWARE_SUBMIT_INTENT"))
        stage = "CONNECT"
        primitives = primitives or load_primitives()
        with primitives.Session() as session:
            stage = "PREFLIGHT"
            observed = preflight(session, c, primitives, local_existing)
            if not submit:
                return dict(state="SOFTWARE_PREFLIGHT_OK", remote=observed, write_performed=False)
            stage = "INSTALL"
            for member in c["members"]:
                body = base64.b64decode(member["body_b64"])
                relative = str(PurePosixPath(member["path"]).relative_to(ROOT))
                reply = session.login(primitives.python_command(primitives.install_file, ROOT, relative,
                    hashlib.sha256(body).hexdigest(), member["body_b64"], member["mode"], environment=ENV)).require("exclusive software source install")
                require(json.loads(reply.stdout)["state"] == "INSTALLED", "preexisting software source held")
            stage = "INSTALLED_PREFLIGHT"
            preflight(session, c, primitives, [], installed=True)
            stage = "REMOTE_INTENT"
            session.login(primitives.python_command(EXCLUSIVE_RECORD, ROOT, "intent", json.dumps(record), environment=ENV)).require("exclusive software intent")
            args = scheduler_args(c, "--parsable", run_id) + [c["launcher"], PYTHON, c["snapshot"], c["output"]]
            stage, called = "SBATCH", True
            reply = session.login(shlex.join(args)).require("sole software sbatch").stdout.strip()
            require(re.fullmatch(r"[1-9][0-9]*(?:;[A-Za-z0-9_.-]+)?", reply), "unparseable software sbatch response")
            job_id = reply.split(";", 1)[0]
            receipt = dict(record, state="SOFTWARE_SUBMITTED", job_id=job_id)
            stage = "REMOTE_RECEIPT"
            session.login(primitives.python_command(EXCLUSIVE_RECORD, ROOT, "receipt", json.dumps(receipt), environment=ENV)).require("software submission receipt")
            stage = "LOCAL_RECEIPT"
            save_local(directory, "receipt", receipt)
            return receipt
    except Exception as exc:
        failure = dict(record, state="UNKNOWN_SUBMITTED" if called else "UNKNOWN_SOFTWARE_DISPATCH" if started else "SOFTWARE_ADMISSION_HELD",
            stage=stage, job_id=job_id, sbatch_called=called, error_type=type(exc).__name__, error=str(exc))
        if started:
            try:
                save_local(directory, "receipt", failure)
            except Exception as receipt_exc:
                failure["local_receipt_error_type"] = type(receipt_exc).__name__
        return failure


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True, help="independently reviewed software-only JSON request")
    parser.add_argument("--submit", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = execute(json.loads(Path(args.request).read_bytes()), args.submit)
    except Exception as exc:
        result = dict(state="SOFTWARE_REQUEST_HELD", error_type=type(exc).__name__, error=str(exc))
    print(json.dumps(result, sort_keys=True))
    return 0 if result["state"] in ("SOFTWARE_PREFLIGHT_OK", "SOFTWARE_SUBMITTED") else 2


if __name__ == "__main__":
    raise SystemExit(main())
