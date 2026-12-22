"""Prepared, target-specific parent comparison controller; all remote modes uninvoked.

Default admission requires a complete independently reviewed supplied request.
Actual submission consumes a local intent before connecting; uncertain outcomes
retain receipts and cannot be replayed. Resources and installed paths have no defaults.
"""

import argparse
import base64
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.revision import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport
from scripts.revision import submit_stage1_v10k_slot3_slurm_r3_via_gpu2 as controls
from scripts.revision import prepare_stage1_v10k_postpilot_parent_file_binding_20261007 as preparation

Session = transport.Session
ROOT = preparation.worker.ROOT
LOCAL_ROOT = Path(__file__).resolve().parents[2]
FAMILY = "stage1_v10k_parent_comparison"
OUTER_NAMES = dict(entry="stage1_v10k_postpilot_parent_hpc_entry_20261007.py",
                  launcher="launch_stage1_v10k_postpilot_parent_comparison_20261007.sh")
ENV = {"PYTHONDONTWRITEBYTECODE": "1"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def build_contract(request):
    """Consume explicit reviewed engineering records, not local scientific inputs."""
    binding = request["binding"]
    require(request.get("reviewed") is True and binding.get("reviewed") is True,
            "real reviewed request/binding required; preparation candidates remain held")
    seq = binding["sequence"]
    candidate = preparation.build_binding(seq, base64.b64decode(request["release_b64"]),
        base64.b64decode(request["publication_b64"]), binding["files"], binding["sources"],
        binding["runtime"], binding["output_relative_path"])
    require(all(binding[key] == candidate[key] for key in
        ("schema", "sequence", "files", "sources", "runtime", "output_relative_path")), "binding contract differs")
    allocation = request["allocation"]
    required = {"reviewed", "node", "partition", "cpus", "memory_mib", "walltime",
                "account_cpu_limit", "minimum_live_memory_mib", "maximum_live_load"}
    require(set(allocation) == required and allocation["reviewed"] is True
        and allocation["node"] in {f"node{i:03d}" for i in range(1, 7)}
        and allocation["partition"] == "cpu", "explicit reviewed CPU allocation required")
    require(all(type(allocation[key]) is int and allocation[key] > 0 for key in
        ("cpus", "memory_mib", "account_cpu_limit", "minimum_live_memory_mib"))
        and allocation["account_cpu_limit"] >= allocation["cpus"]
        and allocation["minimum_live_memory_mib"] >= allocation["memory_mib"]
        and isinstance(allocation["maximum_live_load"], (int, float))
        and 0 <= allocation["maximum_live_load"] < float("inf")
        and re.fullmatch(r"(?:\d+-)?\d{1,2}:\d{2}:\d{2}", allocation["walltime"]),
        "observed allocation/admission values missing")
    snapshot = PurePosixPath(request["snapshot"])
    require(snapshot.is_absolute() and ".." not in snapshot.parts
        and str(snapshot).startswith(ROOT + "/code_snapshots/"), "explicit new snapshot path required")
    binding_path = PurePosixPath(request["binding_path"])
    require(binding_path.is_relative_to(snapshot) and ".." not in binding_path.parts
        and binding_path.suffix == ".json", "explicit installed binding path required")
    records = dict(binding["sources"], **request["outer_sources"])
    names = dict(preparation.SOURCE_NAMES, **OUTER_NAMES)
    require(set(records) == set(names) and set(request["source_b64"]) == set(names), "six-source closure required")
    members = []
    for role, name in names.items():
        path = str(snapshot / "scripts/revision" / name)
        preparation.identity(records[role], path)
        body = base64.b64decode(request["source_b64"][role])
        require(len(body) == records[role]["size"] and controls.sha256_bytes(body) == records[role]["sha256"],
                "reviewed source bytes differ")
        members.append(dict(path=path, size=len(body), sha256=records[role]["sha256"],
            body_b64=request["source_b64"][role], mode="755" if role == "launcher" else "644"))
    body = (json.dumps(binding, sort_keys=True) + "\n").encode()
    require(len(body) <= 65536, "installed binding is not small")
    members.append(dict(path=str(binding_path), size=len(body), sha256=controls.sha256_bytes(body),
                        body_b64=base64.b64encode(body).decode(), mode="440"))
    require(len({member["path"] for member in members}) == len(members), "install members overlap")
    return dict(sequence=seq, prefix=f"parent_comparison_seq{seq}", job_name=f"s1-parent-compare-seq{seq}",
        binding=binding, snapshot=str(snapshot), binding_path=str(binding_path), allocation=allocation,
        members=members, launcher=str(snapshot / "scripts/revision" / OUTER_NAMES["launcher"]),
        output=ROOT + "/" + binding["output_relative_path"], remote_modes_state="NOT_INVOKED")


REMOTE_RECONCILIATION = r'''
import hashlib, json, os, pathlib, pwd, subprocess, sys
root=pathlib.Path(sys.argv[1]); c=json.loads(sys.argv[2]); installed=sys.argv[3]=='1'
if (os.getuid(),os.getgid())!=(1004,1008): raise RuntimeError('login identity differs')
prefix=c['prefix']; family='stage1_v10k_parent_comparison'; a=c['allocation']
targets=[root/'.slurm_submit_intents'/family/(prefix+'.json'), root/'.slurm_submit_receipts'/family/(prefix+'.json'), pathlib.Path(c['output'])]
existing=[str(path) for path in targets if path.exists()]
existing += [str(path) for path in (root/'logs').glob(prefix+'_*')]
if not installed and pathlib.Path(c['snapshot']).exists(): existing.append(c['snapshot'])
for role, record in c['binding']['files'].items():
    path=pathlib.Path(record['path'])
    if path.stat().st_size!=record['size']: raise RuntimeError('input size differs: '+role)
    if not role.endswith('npz') and hashlib.sha256(path.read_bytes()).hexdigest()!=record['sha256']:
        raise RuntimeError('metadata identity differs: '+role)
if installed:
    for record in c['members']:
        path=pathlib.Path(record['path'])
        if path.stat().st_size!=record['size'] or hashlib.sha256(path.read_bytes()).hexdigest()!=record['sha256']:
            raise RuntimeError('installed source/binding differs')
python=pathlib.Path(c['binding']['runtime']['python_executable'])
if not python.is_file() or not os.access(python,os.X_OK): raise RuntimeError('observed Python unavailable')
def query(argv): return subprocess.check_output(argv,text=True).strip()
queue=query(['squeue','-h','-u',pwd.getpwuid(os.getuid()).pw_name,'-o','%i|%t|%C|%j'])
rows=[line.split('|') for line in queue.splitlines()]
active=sum(int(row[2]) for row in rows if row[1] in ('R','CG'))
matching=[row for row in rows if row[3]==c['job_name']]
accounting=query(['sacct','-n','-X','--name='+c['job_name'],'-S','2026-10-07','--format=JobID,State,ExitCode','-P'])
node_queue=query(['squeue','-h','-w',a['node'],'-o','%i'])
state=query(['sinfo','-N','-n',a['node'],'-h','-o','%N|%T|%c']).split('|')
if existing or matching or accounting or node_queue or state[:2]!=[a['node'],'idle'] or int(state[2])<a['cpus'] or active+a['cpus']>a['account_cpu_limit']:
    raise RuntimeError('parent target/resource reconciliation held')
print(json.dumps(dict(existing=existing,accounting=accounting,account_allocated_cpus=active,node=a['node'])))
'''

NODE_CAPACITY = r'''
import json, os, pathlib, socket, sys
if socket.gethostname().split('.',1)[0]!=sys.argv[1] or (os.getuid(),os.getgid())!=(1004,1008):
    raise RuntimeError('read-only capacity identity differs')
mem=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
print(json.dumps(dict(mem_available_kib=mem,load_1m=float(pathlib.Path('/proc/loadavg').read_text().split()[0]),logical_cpus=os.cpu_count())))
'''

# The existing exclusive/fsynced intent/receipt pattern, in its own target family.
CREATE_INTENT = r'''
import json, os, pathlib, sys
root=pathlib.Path(sys.argv[1]); payload=json.loads(sys.argv[2]); path=root/'.slurm_submit_intents/stage1_v10k_parent_comparison'/(payload['prefix']+'.json')
path.parent.mkdir(parents=True,exist_ok=True)
fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o440)
with os.fdopen(fd,'w') as stream: json.dump(payload,stream,sort_keys=True); stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
fd=os.open(path.parent,os.O_RDONLY); os.fsync(fd); os.close(fd)
print(json.dumps(dict(state='SUBMIT_INTENT_CREATED',path=str(path))))
'''
SAVE_RECEIPT = r'''
import json, os, pathlib, sys
root=pathlib.Path(sys.argv[1]); payload=json.loads(sys.argv[2]); path=root/'.slurm_submit_receipts/stage1_v10k_parent_comparison'/(payload['prefix']+'.json')
path.parent.mkdir(parents=True,exist_ok=True)
with path.open('x') as stream: json.dump(payload,stream,sort_keys=True); stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
fd=os.open(path.parent,os.O_RDONLY); os.fsync(fd); os.close(fd)
print(json.dumps(dict(receipt=str(path))))
'''


def scheduler_args(contract, mode, run_id=""):
    a = contract["allocation"]
    args = ["sbatch", mode, "--partition=cpu", "--nodes=1", "--ntasks=1", "--no-requeue",
        f"--nodelist={a['node']}", f"--cpus-per-task={a['cpus']}", f"--mem={a['memory_mib']}M",
        f"--time={a['walltime']}", f"--job-name={contract['job_name']}"]
    if run_id:
        args += [f"--comment={run_id}", f"--output={ROOT}/logs/{run_id}_%j.out", f"--error={ROOT}/logs/{run_id}_%j.err"]
    return args


def preflight(session, contract, installed=False):
    remote = {key: value for key, value in contract.items() if key != "members"}
    remote["members"] = [{key: item[key] for key in ("path", "size", "sha256")} for item in contract["members"]]
    result = session.login(transport.python_command(REMOTE_RECONCILIATION, ROOT,
        json.dumps(remote), "1" if installed else "0", environment=ENV)).require("parent reconciliation")
    observed = json.loads(result.stdout)
    a = contract["allocation"]
    result = session.node(a["node"], transport.python_command(NODE_CAPACITY, a["node"], environment=ENV)).require("read-only parent capacity")
    capacity = json.loads(result.stdout)
    require(capacity["mem_available_kib"] >= 1024 * a["minimum_live_memory_mib"]
        and capacity["load_1m"] <= a["maximum_live_load"] and capacity["logical_cpus"] >= a["cpus"], "fresh CPU capacity unavailable")
    args = scheduler_args(contract, "--test-only")
    if installed:
        args += [contract["launcher"], contract["binding"]["runtime"]["python_executable"], contract["snapshot"], contract["binding_path"]]
        command = shlex.join(args)
    else:
        launcher = next(member for member in contract["members"] if member["path"] == contract["launcher"])
        command = "printf %s " + shlex.quote(launcher["body_b64"]) + " | base64 -d | " + shlex.join(args)
    session.login(command).require("parent Slurm test-only admission")
    return dict(reconciliation=observed, capacity=capacity)


def local_path(prefix, kind):
    return LOCAL_ROOT / "logs" / f"{prefix}_20261007_actual_{kind}.json"


def local_consumed(prefix):
    return any(local_path(prefix, kind).exists() for kind in ("intent", "receipt"))


def save_local(prefix, kind, payload):
    with local_path(prefix, kind).open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, sort_keys=True); stream.write("\n"); stream.flush(); os.fsync(stream.fileno())


def execute(request, submit=False):
    """Normal admission or sole actual dispatch, only with the supplied real contract."""
    contract = build_contract(request)
    prefix = contract["prefix"]
    require(not local_consumed(prefix), "actual target consumed or uncertain; read-only reconciliation only")
    run_id = prefix + "_" + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    flags = dict(installation_attempted=False, submit_intent_attempted=False, sbatch_called=False)
    local_started = False
    job_id = None
    try:
        if submit:
            local_started = True
            save_local(prefix, "intent", dict(state="SUBMIT_INTENT", prefix=prefix, run_id=run_id,
                automatic_retry_forbidden=True, contract=contract))
        with Session() as session:
            observed = preflight(session, contract)
            if not submit:
                return dict(state="PREFLIGHT_OK", write_performed=False, scientific_computation_performed=False, remote=observed)
            flags["installation_attempted"] = True
            for member in contract["members"]:
                relative = str(PurePosixPath(member["path"]).relative_to(PurePosixPath(ROOT)))
                result = session.login(transport.python_command(controls.INSTALL_FILE, ROOT, relative,
                    member["sha256"], member["body_b64"], member["mode"], environment=ENV)).require("exclusive parent install")
                require(json.loads(result.stdout)["state"] == "INSTALLED", "preexisting install member held")
            preflight(session, contract, installed=True)
            intent = dict(state="SUBMIT_INTENT", prefix=prefix, run_id=run_id, contract=contract, automatic_retry_forbidden=True)
            flags["submit_intent_attempted"] = True
            session.login(transport.python_command(CREATE_INTENT, ROOT, json.dumps(intent), environment=ENV)).require("exclusive parent submit intent")
            args = scheduler_args(contract, "--parsable", run_id) + [contract["launcher"],
                contract["binding"]["runtime"]["python_executable"], contract["snapshot"], contract["binding_path"]]
            flags["sbatch_called"] = True
            job_id = controls.parse_job_id(session.login(shlex.join(args)).require("sole parent sbatch").stdout)
            receipt = dict(state="SUBMITTED", prefix=prefix, run_id=run_id, job_id=job_id,
                node=contract["allocation"]["node"], automatic_retry_forbidden=True)
            session.login(transport.python_command(SAVE_RECEIPT, ROOT, json.dumps(receipt), environment=ENV)).require("retain parent submit receipt")
            save_local(prefix, "receipt", receipt)
            return receipt
    except Exception as exc:
        failure = dict(state="UNKNOWN_SUBMITTED" if flags["sbatch_called"] else "UNKNOWN_DISPATCH" if local_started else "OBSERVATION_FAILED",
            prefix=prefix, run_id=run_id, job_id=job_id, error_type=type(exc).__name__, **flags,
            automatic_retry_forbidden=local_started, scientific_computation_performed=None if flags["sbatch_called"] else False)
        if local_started:
            try:
                save_local(prefix, "receipt", failure)
            except Exception as receipt_exc:
                failure["local_receipt_error_type"] = type(receipt_exc).__name__
        return failure


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True, help="future independently reviewed engineering JSON request")
    parser.add_argument("--submit", action="store_true")
    args = parser.parse_args(argv)
    try:
        request = json.loads(Path(args.request).read_bytes())
        result = execute(request, submit=args.submit)
    except Exception as exc:
        result = dict(state="BLOCKED", error_type=type(exc).__name__, scientific_computation_performed=False)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["state"] in ("PREFLIGHT_OK", "SUBMITTED") else 2


if __name__ == "__main__":
    raise SystemExit(main())
