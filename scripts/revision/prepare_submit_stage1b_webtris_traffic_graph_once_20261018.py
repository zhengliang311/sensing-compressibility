"""Separate WebTRIS new-source preparation from three sole Scheduleurm calls."""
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

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / "logs/stage1b_webtris_traffic_graph_dispatch_20261018_r1"
ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
SNAPSHOT = ROOT + "/code_snapshots/stage1b_webtris_traffic_graph_20261018_r1"
SHARED = ROOT + "/code_snapshots/stage1b_epa_air_graph_20261017_r1"
BOUNDARY = ROOT + "/data/stage1b_webtris_m25_training_boundary_20261017_r1"
VIEWS = ("full_training", "train2w_hold2w", "train4w_hold2w")
OUTPUTS = {view: ROOT + "/data/stage1b_webtris_traffic_graph_20261018_r1__" + view for view in VIEWS}
NAMES = ("stage1b_webtris_traffic_graph_adapter_20261018.py", "run_stage1b_webtris_traffic_training_graph_20261018.py")
INPUTS = ("manifest.json", "train_model_input_centered_log1p.npy", "train_timestamps_us.npy", "node_ids.npy",
          "coordinates_lat_lon.npy", "route.npy", "direction.npy", "chain_pos.npy", "train_observed.npy")
PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
CLI = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"
STATE = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state")
SIGNATURE = "sensing-compressibility/webtris-traffic-stage1b-20261018-r1/"
NODES = tuple(f"node{i:03d}" for i in range(1, 7))
ENV = {"PYTHONDONTWRITEBYTECODE": "1", "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
       "MKL_NUM_THREADS": "1", "PYTHONPATH": SNAPSHOT + ":" + SHARED}
INSTALL_SOURCE = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('new WebTRIS graph source install host/account differs')
snapshot=pathlib.Path(sys.argv[1]);outputs=json.loads(sys.argv[2]);members=json.loads(sys.argv[3])
if any(pathlib.Path(path).exists() for path in outputs.values()):raise RuntimeError('new WebTRIS graph output occupied')
if not snapshot.parent.is_dir():raise RuntimeError('original snapshot parent absent')
snapshot.mkdir();installed=[]
for name,encoded in members:
    data=base64.b64decode(encoded)
    with (snapshot/name).open('xb') as stream:stream.write(data)
    if (snapshot/name).read_bytes()!=data:raise RuntimeError('new WebTRIS graph source byte comparison failed')
    installed.append(dict(name=name,bytes=len(data)))
report=dict(state='NEW_WEBTRIS_GRAPH_TWO_SOURCES_INSTALLED_ONLY',installed=installed,copied_byte_comparison=True,
            reused_shared_sources_modified=False,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''
NODE_SOURCE = r'''
import json,os,pathlib,socket,sys
node=sys.argv[1];snapshot=pathlib.Path(sys.argv[2]);shared=pathlib.Path(sys.argv[3]);expected=json.loads(sys.argv[4])
boundary=pathlib.Path(sys.argv[5]);outputs=json.loads(sys.argv[6]);names=json.loads(sys.argv[7])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('new WebTRIS graph prerequisite node/account differs')
source_visible=(snapshot/'SOURCE_READY.json').is_file() and all((snapshot/name).is_file() and
               (snapshot/name).stat().st_size==size for name,size in expected.items())
shared_visible=all((shared/name).is_file() for name in ('scripts/revision/webtris_12week_cache.py',
                  'scripts/revision/stage2_actionable_node_bandwidth.py','sensingcompress/graphs/multilayer.py'))
inputs={view:all((boundary/view/name).is_file() and os.access(boundary/view/name,os.R_OK) for name in names)
        for view in outputs}
if not source_visible or not shared_visible or not all(inputs.values()):raise RuntimeError('new WebTRIS graph source/input visibility incomplete')
if any(pathlib.Path(path).exists() for path in outputs.values()):raise RuntimeError('new WebTRIS graph output occupied')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='NEW_WEBTRIS_TRAFFIC_GRAPH_PREREQUISITES_ONLY',node=node,uid=1004,gid=1008,
 new_source_visibility=source_visible,shared_dependency_visibility=shared_visible,input_view_visibility=inputs,
 output_unoccupied=True,mem_available_kib=memory,affinity_logical_cpu_count=affinity,load1m=os.getloadavg()[0],
 resource_ready_at_capture=memory>=8388608 and affinity>=4,
 old_environment_import_or_source_audit_repeated=False,payloads_read=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def source_members():
    members, inventory = [], []
    for name in NAMES:
        body = (LOCAL / "scripts/revision" / name).read_bytes()
        members.append((name, base64.b64encode(body).decode("ascii")))
        inventory.append(dict(name=name, bytes=len(body)))
    if len(json.dumps(members).encode("ascii")) > 65536:
        raise RuntimeError("new WebTRIS source argument batch exceeds its bound")
    return members, inventory


def exact_queue_matches():
    queue = json.loads((STATE / "queue.json").read_text(encoding="utf-8"))
    return [{key: task.get(key) for key in ("id", "status", "node", "signature")}
            for task in queue["tasks"] if str(task.get("signature", "")).startswith(SIGNATURE)
            or NAMES[-1] in task.get("cmd", "")]


def request(connection, label, source, *args, node=None):
    command = transport.python_command(source, *args, environment=ENV)
    reply = connection.node(node, command, timeout=45) if node else connection.login(command, timeout=45)
    save(label, dict(selected_gateway=connection.selected_gateway, returncode=reply.returncode,
                    stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 65536:
        raise RuntimeError(label + " incomplete; stop all further remote action")
    return json.loads(reply.stdout)


def validate_node(node, facts):
    if ((facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid"))
            != ("NEW_WEBTRIS_TRAFFIC_GRAPH_PREREQUISITES_ONLY", node, 1004, 1008)
            or not facts.get("new_source_visibility") or not facts.get("shared_dependency_visibility")
            or facts.get("input_view_visibility") != {view: True for view in VIEWS}
            or facts.get("output_unoccupied") is not True
            or facts.get("old_environment_import_or_source_audit_repeated") is not False
            or facts.get("payloads_read") is not False or facts.get("scientific_execution") is not False
            or "resource_ready_at_capture" not in facts):
        raise RuntimeError("new WebTRIS graph node binding incomplete; stop all later requests")


def worker_command(view):
    return shlex.join(["timeout", "14400s", "env", *[key + "=" + value for key, value in ENV.items()], PYTHON,
        "-B", SNAPSHOT + "/" + NAMES[-1], "--view", view, "--jobs", "4", "--write"])


def prepare():
    members, inventory = source_members()
    if exact_queue_matches():
        raise RuntimeError("WebTRIS graph task identity already exists; no installation or replay")
    save("preparation_intent", dict(state="CONSUMED_BEFORE_SESSION", snapshot=SNAPSHOT, outputs=OUTPUTS,
        source_inventory=inventory, accepted_boundary_reference="logs/stage1b_webtris_t7278_training_boundary_acceptance_20261017_r1.json"))
    keys = {label: Path(r"C:\Users\Liang\.ssh\id_ed25519") for label in ("GPU2", "GPU1", "311linux", "HPC")}
    facts = []
    with KeyObservationSession(keys) as connection:
        installed = request(connection, "installation_result", INSTALL_SOURCE, SNAPSHOT, json.dumps(OUTPUTS), json.dumps(members))
        if (installed.get("state") != "NEW_WEBTRIS_GRAPH_TWO_SOURCES_INSTALLED_ONLY"
                or installed.get("installed") != inventory or installed.get("copied_byte_comparison") is not True):
            raise RuntimeError("new two-source WebTRIS installation incomplete")
        expected = {item["name"]: item["bytes"] for item in inventory}
        for node in NODES:
            observed = request(connection, "prepared_" + node, NODE_SOURCE, node, SNAPSHOT, SHARED, json.dumps(expected),
                               BOUNDARY, json.dumps(OUTPUTS), json.dumps(INPUTS), node=node)
            validate_node(node, observed)
            facts.append(observed)
    descriptor = dict(state="WEBTRIS_THREE_GRAPH_VIEWS_PREPARED_NOT_SUBMITTED", snapshot=SNAPSHOT,
        shared_dependency_snapshot=SHARED, outputs=OUTPUTS, source_inventory=inventory, allowed_nodes=list(NODES),
        resource_ready_nodes_at_preparation=[item["node"] for item in facts if item["resource_ready_at_capture"]],
        cpu_cores=4, ram_mib=8192, commands={view: worker_command(view) for view in VIEWS},
        resource_note="Preparation is not future capacity; Scheduleurm budgets current placement and each worker checks resources before its fitting payload load.")
    save("prepared", descriptor)
    return descriptor


def submission_argv(view, command):
    args = [CLI, "submit", "--description", "WebTRIS train-only traffic graph and node structure " + view,
        "--cmd", command, "--cwd", ROOT, "--signature", SIGNATURE + view, "--project", "sensing-compressibility",
        "--cpu", "4", "--ram-mb", "8192", "--vram", "0", "--max-auto-retry", "0",
        "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none",
        "--allow-cpu-training", "--cpu-training-justification",
        "WebTRIS traffic graphs and dense node spectra are CPU-only scientific computation, not neural training; four CPU cores and eight GiB per independent fitting view."]
    for node in NODES:
        args.extend(("--allowed-node", node))
    return args


def submit_prepared():
    """Root runs only this phase with exec_command require_escalated; no Session."""
    prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8"))
    if (prepared.get("state") != "WEBTRIS_THREE_GRAPH_VIEWS_PREPARED_NOT_SUBMITTED"
            or prepared.get("snapshot") != SNAPSHOT or prepared.get("outputs") != OUTPUTS
            or prepared.get("shared_dependency_snapshot") != SHARED
            or prepared.get("allowed_nodes") != list(NODES)
            or prepared.get("commands") != {view: worker_command(view) for view in VIEWS}
            or not prepared.get("resource_ready_nodes_at_preparation")):
        raise RuntimeError("exact new WebTRIS prepared descriptor and measured resources required")
    if exact_queue_matches():
        raise RuntimeError("WebTRIS graph task already exists; no duplicate queue action")
    save("submission_phase_intent", dict(state="CONSUMED_BEFORE_FIRST_CLI", views=VIEWS,
                                        max_auto_retry=0, result_directory_sync=False))
    receipts = []
    environment = {**os.environ, "SCHEDULEURM_STATE_DIR": str(STATE),
                   "SCHEDULEURM_NODES_FILE": str(STATE / "nodes.json"), "SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS": "0"}
    for view in VIEWS:
        command = worker_command(view)
        save("submission_" + view + "_intent", dict(state="SOLE_VIEW_CONSUMED_BEFORE_CLI", view=view,
             command=command, output=OUTPUTS[view], allowed_nodes=list(NODES), cpu_cores=4, ram_mib=8192,
             max_auto_retry=0, result_directory_sync=False))
        try:
            result = subprocess.run(submission_argv(view, command), cwd=LOCAL, capture_output=True, text=True,
                                    timeout=60, env=environment)
        except subprocess.TimeoutExpired as exc:
            save("submission_" + view + "_result", dict(uncertain=True,
                stdout=None if exc.stdout is None else transport.channel_text(exc.stdout, "CLI stdout"),
                stderr=None if exc.stderr is None else transport.channel_text(exc.stderr, "CLI stderr")))
            raise RuntimeError("sole WebTRIS view queue outcome uncertain; stop later views and never replay") from exc
        save("submission_" + view + "_result", dict(returncode=result.returncode, stdout=result.stdout, stderr=result.stderr))
        ids = re.findall(r"submitted (t\d+)", result.stdout, re.IGNORECASE)
        if result.returncode or len(ids) != 1:
            raise RuntimeError("sole WebTRIS view submission unconfirmed; stop later views and never replay")
        receipt = dict(view=view, task_id=ids[0], output=OUTPUTS[view], scientific_acceptance=False)
        save("submission_" + view + "_receipt", receipt)
        receipts.append(receipt)
    return dict(state="THREE_WEBTRIS_TRAINING_GRAPH_TASKS_SUBMITTED_ONLY", submitted=receipts,
                scientific_acceptance=False, result_directory_sync=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    phase = parser.add_mutually_exclusive_group()
    phase.add_argument("--prepare", action="store_true")
    phase.add_argument("--submit-prepared", action="store_true")
    args = parser.parse_args(argv)
    report, code = dict(state="LOCAL_WEBTRIS_TRAFFIC_GRAPH_PREPARED_ONLY", scientific_acceptance=False), 2
    label = "submission_disposition" if args.submit_prepared else "preparation_disposition"
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd required")
        if not args.prepare and not args.submit_prepared:
            print(json.dumps(dict(report, views=VIEWS, snapshot=SNAPSHOT, shared_dependency_snapshot=SHARED,
                                  outputs=OUTPUTS, source_names=NAMES), sort_keys=True))
            return 0
        report = prepare() if args.prepare else submit_prepared()
        code = 0
    except Exception as exc:
        report.update(state="HOLD_NO_FURTHER_REMOTE_OR_QUEUE_ACTION_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(label, report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
