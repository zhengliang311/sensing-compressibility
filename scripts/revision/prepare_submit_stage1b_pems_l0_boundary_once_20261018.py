"""Prepare two new sources and an explicit source specification; queue one L0 boundary."""
import argparse
import ast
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

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / "logs/stage1b_pems_l0_boundary_dispatch_20261018_r1"
OBSERVATION = LOCAL / "logs/stage1b_pems_l0_source_metadata_20261018_r1.disposition.json"
ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
SNAPSHOT = ROOT + "/code_snapshots/stage1b_pems_l0_training_boundary_20261018_r1"
OUTPUT = ROOT + "/data/stage1b_pems_d4_us101_training_boundary_20261018_r1"
SHARED_PARSER = ROOT + "/scripts/revision/stage2_pems_l1_raw_boundary_materializer.py"
NAMES = ("stage1b_pems_l0_training_boundary_adapter_20261018.py", "run_stage1b_pems_l0_training_boundary_20261018.py")
PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
CLI = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"
STATE = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state")
SIGNATURE = "sensing-compressibility/pems-us101-training-boundary-20261018-r1"
NODES = tuple(f"node{i:03d}" for i in range(1, 7))
ENV = {"PYTHONDONTWRITEBYTECODE": "1", "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
       "MKL_NUM_THREADS": "1", "PYTHONPATH": SNAPSHOT + ":" + ROOT + "/scripts/revision"}
INSTALL_SOURCE = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('new L0 install account differs')
snapshot=pathlib.Path(sys.argv[1]);output=pathlib.Path(sys.argv[2]);wire=sys.stdin.buffer.read(65537)
if len(wire)>65536:raise RuntimeError('new L0 source batch exceeds bound')
members=json.loads(wire)
if output.exists() or not snapshot.parent.is_dir() or not output.parent.is_dir():raise RuntimeError('new L0 parents or target differ')
snapshot.mkdir();installed=[]
for member in members:
    name=member['name'];data=base64.b64decode(member['payload_b64'])
    if pathlib.PurePosixPath(name).name!=name or len(data)!=member['bytes']:raise RuntimeError('new L0 member differs')
    path=snapshot/name
    with path.open('xb') as stream:stream.write(data)
    if path.read_bytes()!=data:raise RuntimeError('new L0 source byte comparison failed')
    installed.append(dict(name=name,bytes=len(data)))
report=dict(state='NEW_L0_TWO_SOURCES_AND_SPEC_INSTALLED_ONLY',installed=installed,copied_byte_comparison=True,
 old_parser_or_runtime_reinstalled=False,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''
NODE_SOURCE = r'''
import json,os,pathlib,socket,sys
node=sys.argv[1];snapshot=pathlib.Path(sys.argv[2]);expected=json.loads(sys.argv[3]);root=pathlib.Path(sys.argv[4]);output=pathlib.Path(sys.argv[5])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new L0 node account differs')
visible=(snapshot/'SOURCE_READY.json').is_file() and all((snapshot/name).is_file() and (snapshot/name).stat().st_size==size for name,size in expected.items())
parser=root/'scripts/revision/stage2_pems_l1_raw_boundary_materializer.py'
metadata=root/'data/pems/d04_text_meta_2026_04_08.txt'
source_visible=parser.is_file() and os.access(parser,os.R_OK) and os.access(root/'data/pems',os.R_OK) and os.access(metadata,os.R_OK)
if not visible or not source_visible or output.exists():raise RuntimeError('new L0 source/input/output visibility differs')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='NEW_L0_BOUNDARY_VISIBILITY_AND_RESOURCE_ONLY',node=node,uid=1004,gid=1008,
 new_source_visibility=True,original_parser_and_source_directory_visible=True,output_unoccupied=True,
 mem_available_kib=memory,affinity_cpu_count=affinity,load1m=os.getloadavg()[0],resource_ready_at_capture=memory>=4194304 and affinity>=1,
 old_source_members_statted_or_hashed=False,old_runtime_import_repeated=False,observation_values_read=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def source_specification():
    retained = json.loads(OBSERVATION.read_text(encoding="utf-8"))
    value = retained["observation"]
    if (retained.get("state") != "PASS_NEW_L0_STATIC_SOURCE_OBSERVATION_ONLY" or value.get("year") != 2026
            or value.get("static_candidate_count") != 673 or value.get("candidate_metadata_issues") != []
            or value.get("source_root") != ROOT or value.get("source_count") != 29):
        raise RuntimeError("actual first L0 static source observation is not complete")
    return dict(schema="stage1b_pems_l0_training_source_scope_20261018_r1", year=2026,
        metadata_path=value["metadata_path"], original_source_manifest=value["source_manifest"],
        static_candidate_count=673, static_candidate_ids=value["static_candidate_ids"],
        training_sources=[item for item in value["source_paths"] if item["role"] == "training"],
        observation_reference="logs/stage1b_pems_l0_source_metadata_20261018_r1.disposition.json",
        validation_or_future_values_included=False)


def source_batch():
    bodies = []
    for name in NAMES:
        body = (LOCAL / "scripts/revision" / name).read_bytes()
        ast.parse(body, filename=name, feature_version=(3, 10))
        bodies.append((name, body))
    bodies.append(("source_scope.json", json.dumps(source_specification(), sort_keys=True, allow_nan=False).encode("utf-8")))
    inventory = [dict(name=name, bytes=len(body)) for name, body in bodies]
    wire = json.dumps([dict(record, payload_b64=base64.b64encode(body).decode("ascii"))
                      for record, (_, body) in zip(inventory, bodies)]).encode("ascii")
    if len(wire) > 65536:
        raise RuntimeError("new L0 source batch exceeds64KiB")
    return wire, inventory


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 65536:
        raise RuntimeError("new L0 selected request incomplete; stop later action without replay")
    return json.loads(reply.stdout)


def require_absence():
    queue = json.loads((STATE / "queue.json").read_text(encoding="utf-8"))
    if any(item.get("signature") == SIGNATURE or NAMES[-1] in item.get("cmd", "") for item in queue["tasks"]):
        raise RuntimeError("new L0 boundary task identity already exists")


def task_description(nodes):
    command = shlex.join(["timeout", "3600s", "env", *[key + "=" + value for key, value in ENV.items()],
        PYTHON, "-B", SNAPSHOT + "/" + NAMES[-1], "--source-scope", SNAPSHOT + "/source_scope.json", "--write"])
    args = [CLI, "submit", "--description", "PeMS US101 fourteen-day train-only boundary and independent first-week view",
        "--cmd", command, "--cwd", ROOT, "--signature", SIGNATURE, "--project", "sensing-compressibility",
        "--cpu", "1", "--ram-mb", "4096", "--vram", "0", "--max-auto-retry", "0",
        "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none",
        "--allow-cpu-training", "--cpu-training-justification",
        "CPU-only gzip parsing and training-only observation preprocessing shared by two fitting views; no graph, eigensolve or neural training."]
    for node in nodes:
        args.extend(("--allowed-node", node))
    return dict(command=command, argv=args, allowed_nodes=list(nodes), output=OUTPUT,
                cpu_cores=1, ram_mib=4096, max_auto_retry=0, result_sync=False)


def prepare_remote():
    wire, inventory = source_batch()
    require_absence()
    save("preparation_intent", dict(state="CONSUMED_BEFORE_SESSION", snapshot=SNAPSHOT, output=OUTPUT,
        new_members=inventory, original_parser_reused_in_place=SHARED_PARSER))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    ready = []
    with KeyObservationSession(keys) as session:
        command = transport.python_command(INSTALL_SOURCE, SNAPSHOT, OUTPUT, environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=60)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = transport.Result(transport.channel_text(stdout.read(65537), "L0 install stdout"),
            transport.channel_text(stderr.read(65537), "L0 install stderr"), stdout.channel.recv_exit_status())
        installed = retain("installation_result", reply, session.selected_gateway)
        if (installed.get("state") != "NEW_L0_TWO_SOURCES_AND_SPEC_INSTALLED_ONLY"
                or installed.get("installed") != inventory or installed.get("copied_byte_comparison") is not True):
            raise RuntimeError("new L0 source installation differs")
        for node in NODES:
            command = transport.python_command(NODE_SOURCE, node, SNAPSHOT,
                json.dumps({item["name"]: item["bytes"] for item in inventory}), ROOT, OUTPUT, environment=ENV)
            facts = retain("prepared_" + node, session.node(node, command, timeout=35), session.selected_gateway)
            if ((facts.get("state"),facts.get("node"),facts.get("uid"),facts.get("gid")) != (
                    "NEW_L0_BOUNDARY_VISIBILITY_AND_RESOURCE_ONLY",node,1004,1008)
                    or any(facts.get(key) is not True for key in ('new_source_visibility','original_parser_and_source_directory_visible','output_unoccupied'))
                    or any(facts.get(key) is not False for key in ('old_source_members_statted_or_hashed','old_runtime_import_repeated','observation_values_read','scientific_execution'))
                    or "resource_ready_at_capture" not in facts):
                raise RuntimeError("new L0 prerequisite scope differs; stop later requests")
            if facts["resource_ready_at_capture"]:
                ready.append(node)
    if not ready:
        raise RuntimeError("no newly resource-ready L0 input-visible CPU node")
    prepared = dict(state="NEW_PEMS_L0_BOUNDARY_PREPARED_NOT_SUBMITTED", snapshot=SNAPSHOT, original_parser=SHARED_PARSER,
        source_inventory=inventory, task=task_description(ready), capacity_reserved=False, worker_runtime_resource_check_required=True)
    save("prepared", prepared)
    return prepared


def submit_prepared():
    prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8"))
    task = prepared["task"]
    nodes = task["allowed_nodes"]
    if (prepared.get("state") != "NEW_PEMS_L0_BOUNDARY_PREPARED_NOT_SUBMITTED" or prepared.get("snapshot") != SNAPSHOT
            or prepared.get("original_parser") != SHARED_PARSER or not nodes or len(set(nodes)) != len(nodes)
            or any(node not in NODES for node in nodes) or task != task_description(nodes)
            or prepared.get("capacity_reserved") is not False or prepared.get("worker_runtime_resource_check_required") is not True):
        raise RuntimeError("new L0 prepared source/runtime/resource command differs")
    require_absence()
    save("submission_intent", dict(task, state="SOLE_BOUNDARY_CONSUMED_BEFORE_CLI"))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(STATE), SCHEDULEURM_NODES_FILE=str(STATE / "nodes.json"),
                       SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    try:
        reply = subprocess.run(task["argv"], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        save("submission_result", dict(uncertain=True,
            stdout=None if exc.stdout is None else transport.channel_text(exc.stdout, "L0 CLI stdout"),
            stderr=None if exc.stderr is None else transport.channel_text(exc.stderr, "L0 CLI stderr")))
        raise RuntimeError("sole L0 boundary queue outcome uncertain; never replay") from exc
    save("submission_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)", reply.stdout, re.IGNORECASE)
    if reply.returncode or len(ids) != 1:
        raise RuntimeError("sole L0 boundary queue outcome unconfirmed; never replay")
    receipt = dict(state="NEW_L0_BOUNDARY_SUBMITTED_ONLY", task_id=ids[0], signature=SIGNATURE, output=OUTPUT, scientific_acceptance=False)
    save("receipt", receipt)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    phase = parser.add_mutually_exclusive_group()
    phase.add_argument("--prepare-remote", action="store_true")
    phase.add_argument("--submit-prepared", action="store_true")
    args = parser.parse_args(argv)
    report, code = dict(state="LOCAL_NEW_L0_BOUNDARY_SCOPE_ONLY", scientific_acceptance=False), 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd required")
        if not args.prepare_remote and not args.submit_prepared:
            print(json.dumps(dict(report, snapshot=SNAPSHOT, output=OUTPUT, new_sources=NAMES, original_parser=SHARED_PARSER)))
            return 0
        report = prepare_remote() if args.prepare_remote else submit_prepared()
        code = 0
    except Exception as exc:
        report.update(state="HOLD_NEW_L0_NO_LATER_REMOTE_OR_QUEUE_ACTION_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("submission_disposition" if args.submit_prepared else "preparation_disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
