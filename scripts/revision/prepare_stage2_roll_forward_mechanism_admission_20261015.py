"""One-shot measured node004/node006 admission under the approved direct policy."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from importlib import import_module
from pathlib import Path, PurePosixPath

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.revision import prepare_stage2_roll_forward_mechanism_snapshot_20261015 as transfer
from scripts.revision import stage2_roll_forward_mechanism_direct_context_20261015 as context

LOCAL_ROOT = Path(__file__).resolve().parents[2]
CONTROL_ROOT = PurePosixPath(context.CONTROL_SNAPSHOT.as_posix())
FORMAL_ROOT = PurePosixPath(context.FORMAL_ROOT.as_posix())
INTENT = LOCAL_ROOT / "logs/stage2_roll_forward_mechanism_admission_20261015_r2.intent.json"
RECEIPT = LOCAL_ROOT / "logs/stage2_roll_forward_mechanism_admission_20261015_r2.json"
QUEUE_PATH = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json")
NODES = tuple(context.NODES.values())
ACTIVE = {"RUNNING", "COMPLETING", "CONFIGURING", "RESIZING", "SUSPENDED"}
PASSWORD_ENVIRONMENTS = context.PASSWORD_ENVIRONMENTS
TARGETS = {
    name: {
        "output": context.OUTPUTS[name].as_posix(),
        "intent": str(
            FORMAL_ROOT / ".scheduleurm_runs/stage2_roll_forward_mechanism" / f"{name}.intent.json"
        ),
        "admission": str(CONTROL_ROOT / f"configs/{name}_admission.json"),
    }
    for name in context.NODES
}

ACCOUNT_SOURCE = r"""
import json,os,pathlib,socket,subprocess,sys,time
host=socket.gethostname().split('.',1)[0];targets=json.loads(sys.argv[1])
if (host,os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('login host/account differs')
reply=subprocess.run(['squeue','-h','-w','node004,node006','-o','%A|%u|%T|%N|%C'],
 capture_output=True,text=True,timeout=30)
if reply.returncode or reply.stderr or len(reply.stdout)>8192:
    raise RuntimeError('complete target-node legacy observation unavailable')
rows=[]
for line in reply.stdout.splitlines():
    parts=line.strip().split('|')
    if len(parts)!=5 or not parts[4].isdigit():raise RuntimeError('legacy allocation row differs')
    rows.append(dict(job_id=parts[0],user=parts[1],state=parts[2],nodes=parts[3],
     logical_cpus=int(parts[4])))
occupied=[path for members in targets.values() for path in members.values()
 if pathlib.Path(path).exists()]
print(json.dumps(dict(hostname=host,uid=os.getuid(),gid=os.getgid(),captured_at_epoch=time.time(),
 scope_nodes=['node004','node006'],queue=rows,occupied=occupied,observation_complete=True),
 sort_keys=True))
"""

NODE_SOURCE = r"""
import fcntl,json,os,pathlib,socket,sys,time
resources=pathlib.Path(sys.argv[1]);node=sys.argv[2]
if node not in ('node004','node006') or socket.gethostname().split('.',1)[0]!=node or \
 (os.getuid(),os.getgid())!=(1004,1008):raise RuntimeError('target node/account differs')
ignored={os.getpid()};parent=os.getppid();own=[]
while parent>1:
    ignored.add(parent)
    try:parent=int(pathlib.Path('/proc',str(parent),'stat').read_text().rsplit(')',1)[1].split()[1])
    except (OSError,ValueError):break
for directory in pathlib.Path('/proc').iterdir():
    if not directory.name.isdigit() or int(directory.name) in ignored:continue
    try:
        if directory.stat().st_uid!=1004:continue
        status=(directory/'stat').read_text();fields=status.rsplit(')',1)[1].split()
        if fields[0]=='Z':continue
        tids=[int(p.name) for p in (directory/'task').iterdir() if p.name.isdigit()]
        if not tids or len(tids)>4096 or len(tids)!=int(fields[17]):
            raise RuntimeError('live own-process thread observation incomplete')
        affinity=set()
        for tid in tids:affinity.update(os.sched_getaffinity(tid))
        own.append(dict(pid=int(directory.name),ppid=int(fields[1]),pgid=int(fields[2]),
         comm=status.split('(',1)[1].rsplit(')',1)[0],logical_cpus=sorted(affinity)))
    except (OSError,ValueError,IndexError):
        if directory.exists():raise RuntimeError('live own-process metadata incomplete')
        continue
    if len(own)>256:raise RuntimeError('target own-process observation exceeds small bound')
topology=[];groups={}
for cpu in sorted(os.sched_getaffinity(0)):
    p=pathlib.Path('/sys/devices/system/cpu')/('cpu'+str(cpu))/'topology'
    package=int((p/'physical_package_id').read_text());core=int((p/'core_id').read_text())
    topology.append([cpu,package,core]);groups.setdefault((package,core),[]).append(cpu)
def available(cpu):
    path=resources/(node+'.cpu'+str(cpu).zfill(3)+'.lock')
    if not path.exists():return True
    with path.open('r+b',buffering=0) as stream:
        try:fcntl.flock(stream.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:return False
        fcntl.flock(stream.fileno(),fcntl.LOCK_UN);return True
mem={line.split(':',1)[0]:int(line.split()[1])
 for line in pathlib.Path('/proc/meminfo').read_text().splitlines()}
print(json.dumps(dict(node=node,uid=os.getuid(),gid=os.getgid(),captured_at_epoch=time.time(),
 processes=own,topology=topology,mem_available_kib=mem['MemAvailable'],load_1m=os.getloadavg()[0],
 mechanism_cpu_pairs=[dict(logical_cpus=sorted(groups[key]),
 lock_available=available(min(groups[key]))) for key in sorted(groups) if len(groups[key])==2]),
 sort_keys=True))
"""


def current_target_scheduler_claims():
    queue = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
    fields = (
        "id",
        "node",
        "status",
        "cpu_cores",
        "remote_pids",
        "process_group",
        "started_at",
        "launching_started_at",
    )
    return [
        {key: task.get(key) for key in fields}
        for task in queue["tasks"]
        if task.get("node") in NODES and task.get("status") in {"running", "launching"}
    ]


def target_node_admission(account, nodes, before, after, *, now=None):
    now = time.time() if now is None else now
    if (account.get("hostname"), account.get("uid"), account.get("gid")) != ("zndx", 1004, 1008):
        raise RuntimeError("login host/account differs")
    if (
        not account.get("observation_complete")
        or account["occupied"]
        or account.get("scope_nodes") != list(NODES)
    ):
        raise RuntimeError("fixed target outputs/intents/admissions occupied or unobserved")
    if set(nodes) != set(NODES):
        raise RuntimeError("both actual mechanism target-node observations required")
    captures = [
        account["captured_at_epoch"],
        before["captured_at_epoch"],
        after["captured_at_epoch"],
    ]
    if any(row["state"] in ACTIVE for row in account["queue"]):
        raise RuntimeError("a target node has an active all-user legacy allocation")
    earlier = {task["id"]: task for task in before["allocations"]}
    later = {task["id"]: task for task in after["allocations"]}
    claims = dict(later)
    for task in later.values():
        old = earlier.get(task["id"])
        started = task.get("started_at") or task.get("launching_started_at")
        if (
            task["node"] not in NODES
            or old is None
            or any(
                task.get(key) != old.get(key)
                for key in ("node", "remote_pids", "process_group", "cpu_cores")
            )
            or isinstance(started, (int, float))
            and started > nodes[task["node"]]["captured_at_epoch"]
        ):
            raise RuntimeError("target scheduler claim changed after the node observation")
    result = {}
    for system, node in context.NODES.items():
        observed = nodes[node]
        if (observed.get("node"), observed.get("uid"), observed.get("gid")) != (node, 1004, 1008):
            raise RuntimeError("target node/account differs")
        captures.append(observed["captured_at_epoch"])
        processes = {item["pid"]: item for item in observed["processes"]}
        for task_id, task in earlier.items():
            if task_id not in later and task["node"] == node:
                roots = set(task.get("remote_pids") or ()) | {task.get("process_group")}
                if roots.intersection(processes):
                    claims[task_id] = task
        compute = {
            pid
            for pid, item in processes.items()
            if item["comm"] not in {"sshd", "bash", "sh", "sleep", "tmux"}
        }
        occupied = set()
        for pid in compute:
            occupied.update(processes[pid]["logical_cpus"])
        for task in claims.values():
            if task["node"] != node:
                continue
            roots = set(task.get("remote_pids") or ()) | {task.get("process_group")}
            known = roots.intersection(processes)
            while True:
                expanded = known | {pid for pid, item in processes.items() if item["ppid"] in known}
                if expanded == known:
                    break
                known = expanded
            if not known.intersection(compute):
                raise RuntimeError("target scheduler compute binding is not yet observable")
        topology = {cpu: (package, core) for cpu, package, core in observed["topology"]}
        pairs = [
            item["logical_cpus"]
            for item in observed["mechanism_cpu_pairs"]
            if item.get("lock_available") is True
            and not occupied.intersection(item["logical_cpus"])
        ]
        if not pairs or observed["mem_available_kib"] < context.MEMORY_BYTES // 1024:
            raise RuntimeError("actual disjoint target core/lock or 8-GiB memory unavailable")
        pair = pairs[0]
        if (
            len(pair) != 2
            or len(set(pair)) != 2
            or any(cpu not in topology for cpu in pair)
            or topology[pair[0]] != topology[pair[1]]
        ):
            raise RuntimeError("target SMT pair lacks matching actual physical-core topology")
        result[system] = {
            "schema": context.SCHEMA,
            "system": system,
            "node": node,
            "scientific_snapshot": context.SCIENTIFIC_SNAPSHOT.as_posix(),
            "node_evidence_reference": RECEIPT.relative_to(LOCAL_ROOT).as_posix(),
            "logical_cpu_pair": sorted(pair),
            "occupied_logical_cpus": sorted(occupied),
            "memory_bytes": context.MEMORY_BYTES,
            "mem_available_kib": observed["mem_available_kib"],
            "observed_load_1m": observed["load_1m"],
        }
    if any(not 0 <= now - captured <= 120 for captured in captures):
        raise RuntimeError("target-node resource observations are older than 120 seconds")
    for admission in result.values():
        admission["captured_at_epoch"] = min(captures)
    return result


def prepare_once(identities, *, session_factory=None, scheduler_capture=None):
    try:
        p = import_module("scripts.revision.prepare_stage1_v10k_seq17_direct_half1_20261015")
        transfer.uploader.verify_local_repository()
        scheduler_capture = scheduler_capture or current_target_scheduler_claims
        with INTENT.open("x", encoding="utf-8") as stream:
            json.dump({"state": "CONSUMED_BEFORE_SESSION", "scientific_execution": False}, stream)
            stream.write("\n")
        report = {
            "state": "HOLD_R2_TARGET_NODE_ADMISSION",
            "requests": [],
            "scientific_execution": False,
            "scientific_acceptance": False,
        }
        code = 2
        with RECEIPT.open("x", encoding="utf-8") as stream:
            try:
                report["scheduler_before"] = {
                    "captured_at_epoch": time.time(),
                    "allocations": scheduler_capture(),
                }
                factory = session_factory or (lambda: p.KeyObservationSession(identities))
                with factory() as session:
                    report["selected_gateway"] = session.selected_gateway
                    for node in (None, *NODES):
                        source, args = (
                            (ACCOUNT_SOURCE, (json.dumps(TARGETS),))
                            if node is None
                            else (NODE_SOURCE, (context.RESOURCE_ROOT.as_posix(), node))
                        )
                        command = p.transport.python_command(
                            source, *args, environment={"PYTHONDONTWRITEBYTECODE": "1"}
                        )
                        reply = (
                            session.node(node, command, timeout=60)
                            if node
                            else session.login(command, timeout=60)
                        )
                        report["requests"].append(
                            {
                                "node": node,
                                "stdout": reply.stdout,
                                "stderr": reply.stderr,
                                "returncode": reply.returncode,
                            }
                        )
                        if reply.returncode or reply.stderr:
                            raise RuntimeError(
                                "selected-session capture failed; stop remote action"
                            )
                    report["scheduler_after"] = {
                        "captured_at_epoch": time.time(),
                        "allocations": scheduler_capture(),
                    }
                    account, *observed = [json.loads(item["stdout"]) for item in report["requests"]]
                    admissions = target_node_admission(
                        account,
                        dict(zip(NODES, observed, strict=True)),
                        report["scheduler_before"],
                        report["scheduler_after"],
                    )
                    report["admissions"] = admissions
                    report["installed_admissions"] = []
                    sftp = session.hpc.open_sftp()
                    try:
                        for system, admission in admissions.items():
                            body = (json.dumps(admission, sort_keys=True) + "\n").encode()
                            transfer._write_verified(sftp, TARGETS[system]["admission"], body)
                            report["installed_admissions"].append(TARGETS[system]["admission"])
                    finally:
                        sftp.close()
                    report["state"] = "TWO_R2_TARGET_ADMISSIONS_INSTALLED_NO_SCIENTIFIC_DISPATCH"
                    code = 0
            except Exception as exc:
                report.update(error_type=type(exc).__name__, error=str(exc), no_remote_replay=True)
            finally:
                json.dump(report, stream, sort_keys=True)
                stream.write("\n")
        return report, code
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)


def main(argv=None):
    try:
        parser = argparse.ArgumentParser(description=__doc__)
        for name in ("gpu2", "gpu1", "linux311", "hpc"):
            parser.add_argument("--" + name + "-identity-file", type=Path, required=True)
        args = parser.parse_args(argv)
        identities = {
            "GPU2": args.gpu2_identity_file,
            "GPU1": args.gpu1_identity_file,
            "311linux": args.linux311_identity_file,
            "HPC": args.hpc_identity_file,
        }
        report, code = prepare_once(identities)
        print(json.dumps(report, sort_keys=True))
        return code
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)


if __name__ == "__main__":
    raise SystemExit(main())
