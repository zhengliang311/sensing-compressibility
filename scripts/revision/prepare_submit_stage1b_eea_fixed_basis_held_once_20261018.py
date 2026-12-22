"""Prepare one new EEA held worker, then separately queue three diagnostic folds.

No graph refit, rank selection, random controls or complete-mechanism claim.
Remote preparation and local queue mutation are separate one-shot phases.
"""
from __future__ import annotations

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
BASE = LOCAL / "logs/stage1b_eea_fixed_basis_held_dispatch_20261018_r1"
ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
SNAPSHOT = ROOT + "/code_snapshots/stage1b_eea_fixed_basis_held_operational_20261018_r1"
BOUNDARY = ROOT + "/data/stage1b_eea_germany_calendar_boundary_20261017_r1"
GRAPH_PREFIX = ROOT + "/data/stage1b_eea_air_graph_20261017_r1__"
SHARED_SCORING = ROOT + "/code_snapshots/stage1b_epa_fixed_basis_held_operational_20261017_r1"
PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
CLI = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"
STATE = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state")
QUEUE = STATE / "queue.json"
NODES = tuple(f"node{i:03d}" for i in range(1, 7))
VIEWS = ("train2018_hold2019", "train2018_2019_hold2020", "train2018_2020_hold2021")
NEW = ("run_stage1b_eea_fixed_basis_held_operational_20261018.py",)
OUTPUTS = {view: ROOT + "/data/stage1b_eea_fixed_basis_held_operational_20261018_r1__" + view for view in VIEWS}
ENV = {"PYTHONDONTWRITEBYTECODE": "1", "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
       "MKL_NUM_THREADS": "1", "PYTHONPATH": SNAPSHOT + ":" + SHARED_SCORING}

INSTALL_SOURCE = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('new held diagnostic install host/account differs')
snapshot=pathlib.Path(sys.argv[1]);outputs=json.loads(sys.argv[2]);wire=sys.stdin.buffer.read(65537)
if len(wire)>65536:raise RuntimeError('held diagnostic one-source batch exceeds scope')
members=json.loads(wire)
if any(pathlib.Path(path).exists() for path in outputs.values()):raise RuntimeError('held diagnostic target occupied')
if not snapshot.parent.is_dir():raise RuntimeError('formal source parent absent')
snapshot.mkdir();installed=[]
for item in members:
    name=item['path']
    if pathlib.PurePosixPath(name).name!=name:raise RuntimeError('new held source must be flat')
    data=base64.b64decode(item['payload_b64'])
    if len(data)!=item['bytes']:raise RuntimeError('new held source size differs')
    path=snapshot/name
    with path.open('xb') as stream:stream.write(data)
    if path.read_bytes()!=data:raise RuntimeError('new held source byte comparison failed')
    installed.append(dict(path=name,bytes=len(data)))
report=dict(state='NEW_EEA_HELD_ONE_SOURCE_INSTALLED_ONLY',installed=installed,copied_byte_comparison=True,
            existing_numpy_import_audit_repeated=False,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

NODE_SOURCE = r'''
import json,os,pathlib,socket,sys
node=sys.argv[1];snapshot=pathlib.Path(sys.argv[2]);expected=json.loads(sys.argv[3]);boundary=pathlib.Path(sys.argv[4]);graph_prefix=sys.argv[5];views=json.loads(sys.argv[6])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('held diagnostic visibility node/account differs')
source_visible=(snapshot/'SOURCE_READY.json').is_file() and all((snapshot/name).is_file() and
    (snapshot/name).stat().st_size==size for name,size in expected.items())
held_names=('held_training_model_input_z.npy','held_training_observed.npy','held_training_timestamps_us.npy','node_ids.npy')
graph_names=('complete.json','node_basis.npy','analysis_center_z.npy','node_ids.npy')
inputs={view:all((boundary/view/name).is_file() for name in held_names) and
    all((pathlib.Path(graph_prefix+view)/name).is_file() for name in graph_names) for view in views}
print(json.dumps(dict(state='EEA_HELD_NEW_SOURCE_AND_INPUT_VISIBLE_ONLY' if source_visible and all(inputs.values())
 else 'HELD_EEA_NEW_DIAGNOSTIC_SOURCE_OR_INPUT_NOT_VISIBLE',node=node,uid=1004,gid=1008,
 new_source_visibility=source_visible,fold_input_visibility=inputs,payloads_read=False,
 accepted_graph_science_revalidated=False,existing_numpy_import_audit_repeated=False,
 capacity_reserved=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def build_source_batch():
    inventory, members = [], []
    for name in NEW:
        data = (LOCAL / "scripts/revision" / name).read_bytes()
        ast.parse(data, filename=name, feature_version=(3, 10))
        inventory.append(dict(path=name, bytes=len(data)))
        members.append(dict(inventory[-1], payload_b64=base64.b64encode(data).decode("ascii")))
    wire = json.dumps(members, separators=(",", ":")).encode("ascii")
    if len(wire) > 65536:
        raise RuntimeError("new held diagnostic stdin batch exceeds scope")
    return wire, inventory


def retain_result(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 65536:
        raise RuntimeError("held diagnostic selected request incomplete; no later request/replay/CLI")
    return json.loads(reply.stdout)


def install(connection, wire):
    command = transport.python_command(INSTALL_SOURCE, SNAPSHOT, json.dumps(OUTPUTS), environment=ENV)
    stdin, stdout, stderr = connection.hpc.exec_command(command, timeout=60)
    stdin.write(wire)
    stdin.flush()
    stdin.channel.shutdown_write()
    stdin.close()
    reply = transport.Result(transport.channel_text(stdout.read(65537), "held install stdout"),
        transport.channel_text(stderr.read(65537), "held install stderr"), stdout.channel.recv_exit_status())
    return retain_result("installation_result", reply, connection.selected_gateway)


def observe_node(connection, node, expected):
    command = transport.python_command(NODE_SOURCE, node, SNAPSHOT, json.dumps(expected), BOUNDARY,
        GRAPH_PREFIX, json.dumps(VIEWS), environment=ENV)
    reply = connection.node(node, command, timeout=35)
    facts = retain_result("prepared_" + node, reply, connection.selected_gateway)
    if (facts.get("node"), facts.get("uid"), facts.get("gid")) != (node, 1004, 1008):
        raise RuntimeError("held diagnostic input visibility identity differs")
    return facts


def require_new_task_absence():
    queue = json.loads(QUEUE.read_text(encoding="utf-8"))
    if any(str(item.get("signature", "")).startswith("sensing-compressibility/eea-fixed-basis-held-20261018-r1/")
           or NEW[0] in item.get("cmd", "") for item in queue["tasks"]):
        raise RuntimeError("held diagnostic identity already submitted; no duplicate/installation")


def prepare_task(view, visible):
    command = shlex.join(["timeout", "1800s", "env", *[key + "=" + value for key, value in ENV.items()],
        PYTHON, "-B", SNAPSHOT + "/" + NEW[0], "--view", view, "--write"])
    args = [CLI, "submit", "--description", "EEA fixed-basis held operational-input diagnostic " + view,
        "--cmd", command, "--cwd", ROOT, "--signature", "sensing-compressibility/eea-fixed-basis-held-20261018-r1/" + view,
        "--project", "sensing-compressibility", "--cpu", "1", "--ram-mb", "4096", "--vram", "0",
        "--max-auto-retry", "0", "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging",
        "--env-spec", "none", "--allow-cpu-training", "--cpu-training-justification",
        "CPU-only fixed accepted subspace projection of held training-period model inputs; no new fitting or neural training."]
    for node in visible:
        args.extend(("--allowed-node", node))
    return dict(view=view, command=command, argv=args, allowed_nodes=list(visible), output=OUTPUTS[view],
                cpu_cores=1, ram_mib=4096, max_auto_retry=0, result_sync=False)


def prepare_remote(wire, inventory, report):
    require_new_task_absence()
    save("preparation_intent", dict(state="CONSUMED_BEFORE_SESSION", snapshot=SNAPSHOT,
        source_inventory=inventory, outputs=OUTPUTS, shared_existing_scoring_math=SHARED_SCORING,
        accepted_EEA_graphs_recomputed=False,
        accepted_inputs="EEA original four graph acceptance; this scope consumes three early-fit views only"))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    visible = []
    with KeyObservationSession(keys) as connection:
        installed = install(connection, wire)
        if (installed.get("state") != "NEW_EEA_HELD_ONE_SOURCE_INSTALLED_ONLY"
                or installed.get("copied_byte_comparison") is not True or installed.get("installed") != inventory):
            raise RuntimeError("new held diagnostic source installation differs")
        for node in NODES:
            facts = observe_node(connection, node, {item["path"]: item["bytes"] for item in inventory})
            if facts.get("state") == "EEA_HELD_NEW_SOURCE_AND_INPUT_VISIBLE_ONLY":
                visible.append(node)
            elif facts.get("state") != "HELD_EEA_NEW_DIAGNOSTIC_SOURCE_OR_INPUT_NOT_VISIBLE":
                raise RuntimeError("held diagnostic new source/input state differs")
    if not visible:
        raise RuntimeError("no input-visible CPU node; no prepared diagnostic submissions")
    prepared = dict(state="EEA_HELD_DIAGNOSTIC_PREPARED_NOT_SUBMITTED", snapshot=SNAPSHOT,
        visible_node_pool=visible, capacity_reserved=False, shared_existing_scoring_math=SHARED_SCORING, tasks=[prepare_task(view, visible) for view in VIEWS],
        fresh_scheduler_placement_and_worker_checks_required=True, complete_stage1b_mechanism=False)
    save("prepared", prepared)
    report.update(state=prepared["state"], visible_node_pool=visible)


def read_prepared():
    prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8"))
    visible = prepared.get("visible_node_pool", [])
    if (prepared.get("state") != "EEA_HELD_DIAGNOSTIC_PREPARED_NOT_SUBMITTED" or prepared.get("snapshot") != SNAPSHOT
            or prepared.get("shared_existing_scoring_math") != SHARED_SCORING
            or not visible or len(set(visible)) != len(visible) or any(node not in NODES for node in visible)
            or prepared.get("capacity_reserved") is not False
            or prepared.get("fresh_scheduler_placement_and_worker_checks_required") is not True
            or prepared.get("tasks") != [prepare_task(view, visible) for view in VIEWS]):
        raise RuntimeError("prepared fixed held-diagnostic commands or node pool differ")
    return prepared


def submit(task):
    view = task["view"]
    save("submission_" + view + "_intent", dict(task, state="SOLE_FOLD_CONSUMED_BEFORE_CLI"))
    environment = dict(os.environ)
    environment.update(SCHEDULEURM_STATE_DIR=str(STATE), SCHEDULEURM_NODES_FILE=str(STATE / "nodes.json"))
    try:
        reply = subprocess.run(task["argv"], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        save("submission_" + view + "_result", dict(uncertain=True,
            stdout=None if exc.stdout is None else transport.channel_text(exc.stdout, "held CLI stdout"),
            stderr=None if exc.stderr is None else transport.channel_text(exc.stderr, "held CLI stderr")))
        raise RuntimeError("sole held diagnostic submission uncertain; no later fold/replay") from exc
    save("submission_" + view + "_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)", reply.stdout, re.IGNORECASE)
    if reply.returncode or len(ids) != 1:
        raise RuntimeError("sole held diagnostic submission unconfirmed; no later fold/replay")
    receipt = dict(view=view, task_id=ids[0], output=OUTPUTS[view], scientific_acceptance=False)
    save("submission_" + view + "_receipt", receipt)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    phases = parser.add_mutually_exclusive_group()
    phases.add_argument("--prepare-remote", action="store_true")
    phases.add_argument("--submit-prepared", action="store_true")
    args = parser.parse_args(argv)
    phase = "submission" if args.submit_prepared else "preparation"
    report = dict(state="LOCAL_EEA_HELD_DIAGNOSTIC_PREPARATION_PENDING", phase=phase, submitted=[], scientific_acceptance=False)
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd required")
        if args.submit_prepared:
            prepared = read_prepared()
            require_new_task_absence()
            save("submission_phase_intent", dict(state="CONSUMED_BEFORE_FIRST_CLI", views=VIEWS,
                prepared_record=str(BASE) + ".prepared.json"))
            for task in prepared["tasks"]:
                report["submitted"].append(submit(task))
            report["state"] = "THREE_FIXED_BASIS_HELD_OPERATIONAL_DIAGNOSTICS_SUBMITTED_ONLY"
        else:
            wire, inventory = build_source_batch()
            report.update(source_inventory=inventory, source_stdin_wire_bytes=len(wire), shared_existing_scoring_math=SHARED_SCORING)
            if not args.prepare_remote:
                report.update(state="LOCAL_PREPARED_NOT_INSTALLED_NOT_SUBMITTED", diagnostic_only=True)
                print(json.dumps(report, sort_keys=True))
                return 0
            prepare_remote(wire, inventory, report)
        code = 0
    except Exception as exc:
        report.update(state="HOLD_NO_FURTHER_REMOTE_OR_CLI_ACTION_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(phase + "_disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
