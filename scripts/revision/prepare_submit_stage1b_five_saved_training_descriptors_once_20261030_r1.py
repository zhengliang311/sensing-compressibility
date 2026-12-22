"""Five independent saved-training descriptor tasks; root is the sole caller."""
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
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_four_closure_verifiedfirst_once_20261030_r1 as access_core
import stage1b_source_bound_train_only_guidance_20261020_r2 as bindings
import stage1b_five_saved_training_descriptors_20261030_r1 as worker

LOCAL = access_core.LOCAL
ROOT, PYTHON, NODES = str(worker.ROOT), str(worker.PYTHON), worker.NODES
NAME = worker.NAME
NEW = NAME + ".py"
BASE = LOCAL / "logs" / (NAME + ".dispatch")
CONFIG = LOCAL / "configs" / (NAME + ".json")
SNAPSHOT = str(worker.SNAPSHOT)
PREFIX = "sensing-compressibility/saved-training-descriptors-20261030-r1/"
OUTPUTS = {case: str(worker.output_path(case)) for case in worker.CASES}
ENV = dict(PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
access, records = access_core.access, access_core.records

INSTALL = r'''
import base64,json,os,pathlib,socket,sys
snapshot=pathlib.Path(sys.argv[1]);name=sys.argv[2];outputs=json.loads(sys.argv[3]);wire=sys.stdin.buffer.read(65537)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('descriptor install account differs')
if len(wire)>65536 or snapshot.exists() or any(pathlib.Path(p).exists() for p in outputs):raise RuntimeError('new descriptor source/output occupied or wire too large')
member=json.loads(wire);body=base64.b64decode(member['payload_b64'],validate=True)
if member['name']!=name or len(body)!=member['bytes']:raise RuntimeError('new descriptor source member differs')
snapshot.mkdir();path=snapshot/name
with path.open('xb') as stream:stream.write(body)
if path.read_bytes()!=body:raise RuntimeError('new descriptor first source copy differs')
report=dict(state='NEW_DESCRIPTOR_SOURCE_INSTALLED_ONLY',name=name,bytes=len(body),first_copy_bytes_compared=True,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

VISIBILITY = r'''
import json,os,pathlib,socket,sys,time
import numpy as np
node,snapshot,name,size=sys.argv[1:5];snapshot=pathlib.Path(snapshot);inputs=json.loads(sys.argv[5]);outputs=json.loads(sys.argv[6])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('descriptor node/account differs')
if sys.version.split()[0]!='3.10.14' or np.__version__!='2.1.3' or pathlib.Path(sys.executable).resolve()!=pathlib.Path('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python').resolve():raise RuntimeError('descriptor original runtime differs')
if not(snapshot/'SOURCE_READY.json').is_file() or (snapshot/name).stat().st_size!=int(size):raise RuntimeError('new descriptor source not visible')
if not all(pathlib.Path(p).is_file() and os.access(p,os.R_OK) for p in inputs) or any(pathlib.Path(p).exists() for p in outputs):raise RuntimeError('descriptor saved inputs or new outputs differ')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='DESCRIPTOR_INPUT_RUNTIME_VISIBLE_ONLY',node=node,uid=1004,gid=1008,
 mem_available_kib=memory,affinity_cpu_count=affinity,resource_ready_at_capture=memory>=4194304 and affinity>=1,
 captured_at_epoch=time.time(),arrays_read=False,scientific_execution=False,capacity_reserved=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def definition():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    expected = dict(schema=NAME, release_cases=list(worker.CASES), view="full_training", allowed_nodes=list(NODES),
        cpu_cores=1, ram_mib=4096, timeout_seconds=300, max_auto_retry=0, result_sync=False,
        no_new_graph_spectrum_ranking_or_K=True, no_observation_held_or_future_inputs=True, actual_submitted=False)
    if any(config.get(key) != value for key, value in expected.items()) or tuple(bindings.CASES) != worker.CASES:
        raise RuntimeError("fixed five training descriptor workorder differs")
    accepted = json.loads((LOCAL / "logs/sensing_seq6_and_five_guidance_main_acceptance_20261020_r3.json").read_text(encoding="utf-8"))["guidance"]
    if (accepted["cases"] != list(worker.CASES) or accepted["N"] != [bindings.CASES[c]["N"] for c in worker.CASES]
            or accepted["K_op"] != [bindings.CASES[c]["K"] for c in worker.CASES]
            or accepted["original_graph_ranking_physical_axis_and_analysis_centers_joined"] is not True):
        raise RuntimeError("accepted five own-axis training guidance bindings differ")
    return config


def require_new_family():
    if any((row.get("signature") or "").startswith(PREFIX) or NEW in (row.get("cmd") or "") for row in records.queue_tasks()):
        raise RuntimeError("new descriptor family already has an actual; no duplicate")
    archive = records.STATE / "queue_archive.jsonl"
    if archive.exists():
        with archive.open(encoding="utf-8") as stream:
            if any(PREFIX in line or NEW in line for line in stream):
                raise RuntimeError("new descriptor family already archived; no replay")
    if any(Path(str(BASE) + ".submission_" + case + "_intent.json").exists() for case in worker.CASES):
        raise RuntimeError("sole descriptor submission already consumed")


def task(case, nodes):
    command = shlex.join(["timeout", "300s", "env", *[key + "=" + value for key, value in ENV.items()],
        PYTHON, "-B", SNAPSHOT + "/" + NEW, "--case", case, "--write"])
    argv = [records.CLI, "submit", "--description", "Original-K saved training descriptors " + case,
        "--cmd", command, "--cwd", ROOT, "--signature", PREFIX + case, "--project", "sensing-compressibility",
        "--cpu", "1", "--ram-mb", "4096", "--vram", "0", "--max-auto-retry", "0",
        "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none",
        "--allow-cpu-training", "--cpu-training-justification",
        "CPU-only saved-array training descriptors; no model fitting, eigensolve or training."]
    for node in nodes:
        argv += ["--allowed-node", node]
    return dict(case=case, command=command, argv=argv, signature=PREFIX + case, allowed_nodes=list(nodes),
        output=OUTPUTS[case], cpu_cores=1, ram_mib=4096, max_auto_retry=0, result_sync=False)


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("new descriptor selected request incomplete; no later remote/queue/replay")
    return json.loads(reply.stdout)


def prepare():
    config = definition()
    require_new_family()
    body = (LOCAL / "scripts/revision" / NEW).read_bytes()
    ast.parse(body, filename=NEW, feature_version=(3, 10))
    member = dict(name=NEW, bytes=len(body), payload_b64=base64.b64encode(body).decode("ascii"))
    wire = json.dumps(member).encode("ascii")
    if len(wire) > 65536:
        raise RuntimeError("descriptor source installation wire exceeds64KiB")
    inputs = sorted({PYTHON, str(worker.GUIDANCE_SOURCE), *(path for case in worker.CASES for path in worker.input_paths(case, bindings))})
    save("preparation_intent", dict(state="CONSUMED_BEFORE_SESSION", member=dict(name=NEW, bytes=len(body)),
        outputs=OUTPUTS, input_paths=inputs, source_bindings=config, scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    ready = []
    with access.KeyObservationSession(keys) as session:
        command = access.transport.python_command(INSTALL, SNAPSHOT, NEW, json.dumps(list(OUTPUTS.values())), environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=60)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), "descriptor install stdout"),
            access.transport.channel_text(stderr.read(65537), "descriptor install stderr"), stdout.channel.recv_exit_status())
        installed = retain("installation_result", reply, session.selected_gateway)
        if (installed.get("state"), installed.get("name"), installed.get("bytes"), installed.get("first_copy_bytes_compared")) != ("NEW_DESCRIPTOR_SOURCE_INSTALLED_ONLY", NEW, len(body), True):
            raise RuntimeError("new descriptor sole source installation unconfirmed")
        for node in NODES:
            command = access.transport.python_command(VISIBILITY, node, SNAPSHOT, NEW, str(len(body)), json.dumps(inputs), json.dumps(list(OUTPUTS.values())), environment=ENV)
            facts = retain("visibility_" + node, session.node(node, command, timeout=45), session.selected_gateway)
            if (facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid"), facts.get("arrays_read"), facts.get("scientific_execution")) != ("DESCRIPTOR_INPUT_RUNTIME_VISIBLE_ONLY", node, 1004, 1008, False, False):
                raise RuntimeError("new descriptor preparation scope differs")
            if facts["resource_ready_at_capture"]:
                ready.append(node)
    if not ready:
        raise RuntimeError("no original-input/runtime visible1CPU/4GiB candidate")
    report = dict(state="FIVE_DESCRIPTOR_SHARDS_PREPARED_NOT_SUBMITTED", prepared_at_epoch=time.time(),
        tasks=[task(case, ready) for case in worker.CASES], source_bindings=config)
    save("prepared", report)
    return dict(state=report["state"], tasks=5, allowed_nodes=ready, scientific_acceptance=False)


def submit():
    config = definition()
    require_new_family()
    prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8"))
    tasks = prepared["tasks"]
    nodes = tasks[0]["allowed_nodes"]
    if (prepared.get("state") != "FIVE_DESCRIPTOR_SHARDS_PREPARED_NOT_SUBMITTED" or prepared.get("source_bindings") != config
            or not nodes or any(node not in NODES for node in nodes) or tasks != [task(case, nodes) for case in worker.CASES]
            or not 0 <= time.time() - prepared.get("prepared_at_epoch", 0) <= 120):
        raise RuntimeError("fresh exact five descriptor tasks required")
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    receipts = []
    for item in tasks:
        label = "submission_" + item["case"]
        save(label + "_intent", dict(item, state="SOLE_DESCRIPTOR_SUBMISSION_CONSUMED_BEFORE_CLI"))
        try:
            reply = subprocess.run(item["argv"], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired as exc:
            save(label + "_result", dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
            raise RuntimeError("descriptor CLI outcome uncertain; no replay or later task") from exc
        save(label + "_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        ids = re.findall(r"submitted (t\d+)", reply.stdout, re.IGNORECASE)
        if reply.returncode or reply.stderr or len(ids) != 1:
            raise RuntimeError("descriptor sole queue outcome unconfirmed; no later task/replay")
        actual = records.exact_queue_records(ids)[ids[0]]
        if tuple(actual.get(key) for key in ("signature", "cmd", "cwd", "cpu_cores", "ram_mb", "allowed_nodes", "max_auto_retry")) != (item["signature"], item["command"], ROOT, 1, 4096, nodes, 0):
            raise RuntimeError("new descriptor actual queue identity/resources differ")
        receipt = dict(item, state="DESCRIPTOR_SHARD_SUBMITTED_NOT_ACCEPTED", task_id=ids[0], scientific_acceptance=False)
        save(label + "_receipt", receipt)
        receipts.append(receipt)
    save("receipts", receipts)
    return dict(state="FIVE_DESCRIPTOR_SHARDS_SUBMITTED_ONLY", task_ids=[row["task_id"] for row in receipts], scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "submit"))
    args = parser.parse_args(argv)
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd required")
        report = prepare() if args.phase == "prepare" else submit()
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_DESCRIPTOR_NO_LATER_REMOTE_OR_QUEUE_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + "_disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
