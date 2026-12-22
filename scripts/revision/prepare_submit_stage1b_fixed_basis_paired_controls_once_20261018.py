"""Prepare two new control sources; separately queue eight one-shot fold tasks."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession, PASSWORD_ENVIRONMENTS
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport
import run_stage1b_fixed_basis_paired_controls_20261018 as worker

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / "logs/stage1b_fixed_basis_paired_controls_dispatch_20261018_r1"
ROOT, PYTHON = worker.ROOT.as_posix(), worker.PYTHON.as_posix()
SNAPSHOT = ROOT + "/code_snapshots/" + worker.SCHEMA
CLI = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"
STATE = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state")
NODES = worker.CPU_NODES
MEMBERS = ("stage1b_fixed_basis_paired_controls_20261018.py", "run_stage1b_fixed_basis_paired_controls_20261018.py")
FOLDS = tuple((family, view) for family, definition in worker.FAMILIES.items() for view in definition["folds"])
SIGNATURE = "sensing-compressibility/fixed-basis-paired-controls-20261018-r1/"
OUTPUTS = {family + "/" + view: worker.paths_for(family, view)[3].as_posix() for family, view in FOLDS}
ENV = {"PYTHONDONTWRITEBYTECODE": "1", "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
       "MKL_NUM_THREADS": "1", "PYTHONPATH": SNAPSHOT}
INSTALL_SOURCE = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
 raise RuntimeError('new paired-control install host/account differs')
snapshot=pathlib.Path(sys.argv[1]);outputs=json.loads(sys.argv[2]);wire=sys.stdin.buffer.read(65537)
if len(wire)>65536:raise RuntimeError('new two-source payload exceeds scope')
members=json.loads(wire)
names=['stage1b_fixed_basis_paired_controls_20261018.py','run_stage1b_fixed_basis_paired_controls_20261018.py']
if [member['path'] for member in members]!=names:raise RuntimeError('new source members differ')
if any(pathlib.Path(path).exists() for path in outputs.values()):raise RuntimeError('new control output occupied')
if not snapshot.parent.is_dir():raise RuntimeError('formal snapshot parent absent')
snapshot.mkdir();installed=[]
for member in members:
 data=base64.b64decode(member['payload_b64']);path=snapshot/member['path']
 if len(data)!=member['bytes']:raise RuntimeError('new source byte count differs')
 with path.open('xb') as stream:stream.write(data)
 if path.read_bytes()!=data:raise RuntimeError('new source sent-byte comparison failed')
 installed.append(dict(path=member['path'],bytes=len(data)))
report=dict(state='NEW_PAIRED_CONTROL_TWO_SOURCES_INSTALLED_ONLY',installed=installed,copied_byte_comparison=True,
 old_source_or_runtime_reverified=False,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''
NODE_SOURCE = r'''
import json,os,pathlib,socket,sys
node=sys.argv[1];snapshot=pathlib.Path(sys.argv[2]);members=json.loads(sys.argv[3]);inputs=json.loads(sys.argv[4])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
 raise RuntimeError('new control visibility host/account differs')
def readable(path):return pathlib.Path(path).is_file() and os.access(path,os.R_OK)
source_visible=(snapshot/'SOURCE_READY.json').is_file() and all(readable(snapshot/member['path']) and
 (snapshot/member['path']).stat().st_size==member['bytes'] for member in members)
visible={key:all(readable(path) for path in paths) for key,paths in inputs.items()}
available=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='NEW_PAIRED_CONTROL_SOURCE_INPUT_RESOURCE_OBSERVATION_ONLY',node=node,uid=1004,gid=1008,
 new_source_visibility=source_visible,fold_input_visibility=visible,mem_available_kib=available,affinity_cpu_count=affinity,
 ready=source_visible and all(visible.values()) and available>=4194304 and affinity>=1,
 payloads_read=False,old_source_or_runtime_reverified=False,capacity_reserved=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def source_batch():
    payload, inventory = [], []
    for name in MEMBERS:
        data = (LOCAL / "scripts/revision" / name).read_bytes()
        record = dict(path=name, bytes=len(data))
        inventory.append(record)
        payload.append(dict(record, payload_b64=base64.b64encode(data).decode("ascii")))
    wire = json.dumps(payload).encode("ascii")
    if len(wire) > 65536:
        raise RuntimeError("new paired-control two-source stdin batch exceeds scope")
    return wire, inventory


def input_paths():
    result = {}
    for family, view in FOLDS:
        source, graph, primary, _ = worker.paths_for(family, view)
        definition = worker.FAMILIES[family]
        result[family + "/" + view] = [path.as_posix() for path in
            [source / definition["held"], source / "held_training_timestamps_us.npy", source / "node_ids.npy",
             graph / "complete.json", primary, graph / "W_dist.npz", graph / "eigenvalues.npy",
             graph / "node_basis.npy", graph / definition["center"], graph / "node_ids.npy"]]
    return result


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 65536:
        raise RuntimeError("new selected request incomplete; no later request, CLI or replay")
    return json.loads(reply.stdout)


def require_new_task_absence():
    queue = json.loads((STATE / "queue.json").read_text(encoding="utf-8"))
    if any(str(item.get("signature", "")).startswith(SIGNATURE) or MEMBERS[1] in item.get("cmd", "")
           for item in queue["tasks"]):
        raise RuntimeError("new paired-control task family already exists; no duplicate")


def prepare_task(family, view, pool):
    key = family + "/" + view
    command = shlex.join(["timeout", "7200s", "env", *[key + "=" + value for key, value in ENV.items()],
        PYTHON, "-B", SNAPSHOT + "/" + MEMBERS[1], "--family", family, "--view", view, "--write"])
    args = [CLI, "submit", "--description", "Fixed-basis paired physical/random controls " + key,
        "--cmd", command, "--cwd", ROOT, "--signature", SIGNATURE + key, "--project", "sensing-compressibility",
        "--cpu", "1", "--ram-mb", "4096", "--vram", "0", "--max-auto-retry", "0",
        "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none",
        "--allow-cpu-training", "--cpu-training-justification",
        "CPU-only physical eigensolve and 99 fixed-seed matched-subspace diagnostics on one held training fold; no neural training or main-method refit."]
    for node in pool:
        args.extend(("--allowed-node", node))
    return dict(key=key, family=family, view=view, command=command, argv=args, allowed_nodes=list(pool),
        output=OUTPUTS[key], cpu_cores=1, ram_mib=4096, max_auto_retry=0, result_sync=False)


def prepare_remote(wire, inventory):
    require_new_task_absence()
    save("preparation_intent", dict(state="CONSUMED_BEFORE_SESSION", snapshot=SNAPSHOT, new_sources=inventory,
        outputs=OUTPUTS, folds=[family + "/" + view for family, view in FOLDS],
        prior_main_method_recomputed=False, validation_or_future_read=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    pool = []
    with KeyObservationSession(keys) as connection:
        command = transport.python_command(INSTALL_SOURCE, SNAPSHOT, json.dumps(OUTPUTS), environment=ENV)
        stdin, stdout, stderr = connection.hpc.exec_command(command, timeout=60)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = transport.Result(transport.channel_text(stdout.read(65537), "control install stdout"),
            transport.channel_text(stderr.read(65537), "control install stderr"), stdout.channel.recv_exit_status())
        installed = retain("installation_result", reply, connection.selected_gateway)
        if (installed.get("state") != "NEW_PAIRED_CONTROL_TWO_SOURCES_INSTALLED_ONLY"
                or installed.get("installed") != inventory or installed.get("copied_byte_comparison") is not True):
            raise RuntimeError("new two-source installation is incomplete")
        for node in NODES:
            command = transport.python_command(NODE_SOURCE, node, SNAPSHOT, json.dumps(inventory),
                json.dumps(input_paths()), environment=ENV)
            facts = retain("prepared_" + node, connection.node(node, command, timeout=35), connection.selected_gateway)
            expected_visible = {family + "/" + view: True for family, view in FOLDS}
            if ((facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid")) != (
                    "NEW_PAIRED_CONTROL_SOURCE_INPUT_RESOURCE_OBSERVATION_ONLY", node, 1004, 1008)
                    or facts.get("new_source_visibility") is not True
                    or facts.get("fold_input_visibility") != expected_visible
                    or any(facts.get(key) is not False for key in
                        ("payloads_read", "old_source_or_runtime_reverified", "capacity_reserved", "scientific_execution"))):
                raise RuntimeError("new source/input visibility incomplete; stop remaining requests")
            expected_ready = facts["affinity_cpu_count"] >= 1 and facts["mem_available_kib"] >= 4194304
            if facts.get("ready") != expected_ready:
                raise RuntimeError("new current resource observation is incomplete")
            if facts["ready"]:
                pool.append(node)
    if not pool:
        raise RuntimeError("no currently eligible visible CPU node; no queue action")
    prepared = dict(state="EIGHT_PAIRED_CONTROL_FOLDS_PREPARED_NOT_SUBMITTED", snapshot=SNAPSHOT,
        new_sources=inventory, ready_node_pool=pool, capacity_reserved=False,
        tasks=[prepare_task(family, view, pool) for family, view in FOLDS],
        fresh_scheduler_placement_and_worker_checks_required=True)
    save("prepared", prepared)
    return prepared


def read_prepared():
    prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8"))
    pool = prepared.get("ready_node_pool")
    if (prepared.get("state") != "EIGHT_PAIRED_CONTROL_FOLDS_PREPARED_NOT_SUBMITTED"
            or prepared.get("snapshot") != SNAPSHOT or not isinstance(pool, list) or not pool
            or pool != [node for node in NODES if node in pool] or prepared.get("capacity_reserved") is not False
            or prepared.get("fresh_scheduler_placement_and_worker_checks_required") is not True
            or prepared.get("tasks") != [prepare_task(family, view, pool) for family, view in FOLDS]):
        raise RuntimeError("exact prepared eight-fold commands and eligible pool required")
    return prepared


def submit(task):
    label = task["key"].replace("/", "_")
    save("submission_" + label + "_intent", dict(task, state="SOLE_FOLD_CONSUMED_BEFORE_CLI"))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(STATE), SCHEDULEURM_NODES_FILE=str(STATE / "nodes.json"),
                       SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    try:
        reply = subprocess.run(task["argv"], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        save("submission_" + label + "_result", dict(uncertain=True,
            stdout=None if exc.stdout is None else transport.channel_text(exc.stdout, "control CLI stdout"),
            stderr=None if exc.stderr is None else transport.channel_text(exc.stderr, "control CLI stderr")))
        raise RuntimeError("sole fold queue outcome uncertain; no later fold or replay") from exc
    save("submission_" + label + "_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)", reply.stdout, re.IGNORECASE)
    if reply.returncode or len(ids) != 1:
        raise RuntimeError("sole fold queue outcome unconfirmed; no later fold or replay")
    receipt = dict(key=task["key"], task_id=ids[0], output=task["output"], scientific_acceptance=False)
    save("submission_" + label + "_receipt", receipt)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    phase = parser.add_mutually_exclusive_group()
    phase.add_argument("--prepare-remote", action="store_true")
    phase.add_argument("--submit-prepared", action="store_true")
    args = parser.parse_args(argv)
    report, code = dict(state="LOCAL_PAIRED_CONTROL_SCOPE_ONLY", submitted=[], scientific_acceptance=False), 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd required")
        if args.submit_prepared:
            prepared = read_prepared()
            require_new_task_absence()
            save("submission_phase_intent", dict(state="CONSUMED_BEFORE_FIRST_CLI", folds=list(OUTPUTS)))
            for task in prepared["tasks"]:
                report["submitted"].append(submit(task))
            report["state"] = "EIGHT_PAIRED_CONTROL_FOLDS_SUBMITTED_ONLY"
        elif args.prepare_remote:
            wire, inventory = source_batch()
            prepared = prepare_remote(wire, inventory)
            report.update(state=prepared["state"], ready_node_pool=prepared["ready_node_pool"])
        else:
            print(json.dumps(dict(report, folds=list(OUTPUTS), new_sources=list(MEMBERS), snapshot=SNAPSHOT), sort_keys=True))
            return 0
        code = 0
    except Exception as exc:
        report.update(state="HOLD_NO_FURTHER_REMOTE_OR_CLI_ACTION_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("submission_disposition" if args.submit_prepared else "preparation_disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
