"""Prepare one new WebTRIS held worker; separately queue two fixed-rank diagnostics."""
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
BASE = LOCAL / "logs/stage1b_webtris_fixed_basis_held_dispatch_20261018_r1"
ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
SNAPSHOT = ROOT + "/code_snapshots/stage1b_webtris_fixed_basis_held_operational_20261018_r1"
BOUNDARY = ROOT + "/data/stage1b_webtris_m25_training_boundary_20261017_r1"
GRAPH_PREFIX = ROOT + "/data/stage1b_webtris_traffic_graph_20261018_r1__"
SHARED_SCORING = ROOT + "/code_snapshots/stage1b_epa_fixed_basis_held_operational_20261017_r1"
PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
CLI = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"
STATE = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state")
NODES = tuple(f"node{i:03d}" for i in range(1, 7))
FIXED_K = {"train2w_hold2w": 73, "train4w_hold2w": 109}
VIEWS = tuple(FIXED_K)
NEW = "run_stage1b_webtris_fixed_basis_held_operational_20261018.py"
SIGNATURE = "sensing-compressibility/webtris-fixed-basis-held-20261018-r1/"
OUTPUTS = {view: ROOT + "/data/stage1b_webtris_fixed_basis_held_operational_20261018_r1__" + view for view in VIEWS}
ENV = {"PYTHONDONTWRITEBYTECODE": "1", "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
       "MKL_NUM_THREADS": "1", "PYTHONPATH": SNAPSHOT + ":" + SHARED_SCORING}
INSTALL_SOURCE = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('new WebTRIS held install host/account differs')
snapshot=pathlib.Path(sys.argv[1]);outputs=json.loads(sys.argv[2]);wire=sys.stdin.buffer.read(65537)
if len(wire)>65536:raise RuntimeError('new WebTRIS held source exceeds scope')
member=json.loads(wire)
if member['path']!='run_stage1b_webtris_fixed_basis_held_operational_20261018.py':raise RuntimeError('new worker name differs')
if any(pathlib.Path(path).exists() for path in outputs.values()):raise RuntimeError('new WebTRIS held output occupied')
if not snapshot.parent.is_dir():raise RuntimeError('formal source parent absent')
data=base64.b64decode(member['payload_b64'])
if len(data)!=member['bytes']:raise RuntimeError('new WebTRIS worker source size differs')
snapshot.mkdir();path=snapshot/member['path']
with path.open('xb') as stream:stream.write(data)
if path.read_bytes()!=data:raise RuntimeError('new WebTRIS worker source byte comparison failed')
report=dict(state='NEW_WEBTRIS_HELD_ONE_SOURCE_INSTALLED_ONLY',installed=dict(path=member['path'],bytes=len(data)),
 copied_byte_comparison=True,old_scoring_source_or_environment_audit_repeated=False,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''
NODE_SOURCE = r'''
import json,os,pathlib,socket,sys
node=sys.argv[1];snapshot=pathlib.Path(sys.argv[2]);expected=json.loads(sys.argv[3]);boundary=pathlib.Path(sys.argv[4]);graph_prefix=sys.argv[5];views=json.loads(sys.argv[6])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('new WebTRIS held visibility host/account differs')
worker=snapshot/expected['path']
source_visible=(snapshot/'SOURCE_READY.json').is_file() and worker.is_file() and worker.stat().st_size==expected['bytes']
held_names=('held_training_model_input_centered_log1p.npy','held_training_observed.npy','held_training_timestamps_us.npy','node_ids.npy')
graph_names=('complete.json','node_basis.npy','analysis_center_model_input.npy','node_ids.npy')
def readable(path):return path.is_file() and os.access(path,os.R_OK)
inputs={view:all(readable(boundary/view/name) for name in held_names) and
 all(readable(pathlib.Path(graph_prefix+view)/name) for name in graph_names) for view in views}
print(json.dumps(dict(state='WEBTRIS_HELD_NEW_SOURCE_AND_INPUT_VISIBLE_ONLY',node=node,uid=1004,gid=1008,
 new_source_visibility=source_visible,fold_input_visibility=inputs,payloads_read=False,
 accepted_graph_science_revalidated=False,old_scoring_source_or_environment_audit_repeated=False,
 capacity_reserved=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def source_batch():
    data = (LOCAL / "scripts/revision" / NEW).read_bytes()
    ast.parse(data, filename=NEW, feature_version=(3, 10))
    inventory = dict(path=NEW, bytes=len(data))
    wire = json.dumps(dict(inventory, payload_b64=base64.b64encode(data).decode("ascii"))).encode("ascii")
    if len(wire) > 65536:
        raise RuntimeError("new WebTRIS held one-source stdin batch exceeds scope")
    return wire, inventory


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 65536:
        raise RuntimeError("new WebTRIS selected request incomplete; no later request or CLI/replay")
    return json.loads(reply.stdout)


def require_new_task_absence():
    queue = json.loads((STATE / "queue.json").read_text(encoding="utf-8"))
    if any(str(item.get("signature", "")).startswith(SIGNATURE) or NEW in item.get("cmd", "") for item in queue["tasks"]):
        raise RuntimeError("WebTRIS held task identity exists; no duplicate or installation")


def prepare_task(view, visible):
    command = shlex.join(["timeout", "1800s", "env", *[key + "=" + value for key, value in ENV.items()],
        PYTHON, "-B", SNAPSHOT + "/" + NEW, "--view", view, "--fixed-k", str(FIXED_K[view]), "--write"])
    args = [CLI, "submit", "--description", "WebTRIS fixed-basis held log1p-input diagnostic " + view,
        "--cmd", command, "--cwd", ROOT, "--signature", SIGNATURE + view, "--project", "sensing-compressibility",
        "--cpu", "1", "--ram-mb", "4096", "--vram", "0", "--max-auto-retry", "0",
        "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none",
        "--allow-cpu-training", "--cpu-training-justification",
        "CPU-only projection of held training-period model inputs onto an accepted fixed subspace; no fit, rank selection or neural training."]
    for node in visible:
        args.extend(("--allowed-node", node))
    return dict(view=view, fixed_K=FIXED_K[view], command=command, argv=args, allowed_nodes=list(visible),
        output=OUTPUTS[view], cpu_cores=1, ram_mib=4096, max_auto_retry=0, result_sync=False)


def prepare_remote(wire, inventory):
    require_new_task_absence()
    save("preparation_intent", dict(state="CONSUMED_BEFORE_SESSION", snapshot=SNAPSHOT, new_worker=inventory,
        outputs=OUTPUTS, fixed_K=FIXED_K, shared_existing_scoring_math=SHARED_SCORING,
        endpoint="filled_operational_log1p_input_energy_at_accepted_fixed_K", held_rows_each=1344,
        centering="existing_fitted_graph_analysis_center_only_after_boundary_training_center",
        denominator="full_held_operational_log1p_input_energy", K_reselection=False, basis_refit=False,
        validation_or_future_read=False, controls_or_confidence_intervals_added=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with KeyObservationSession(keys) as connection:
        command = transport.python_command(INSTALL_SOURCE, SNAPSHOT, json.dumps(OUTPUTS), environment=ENV)
        stdin, stdout, stderr = connection.hpc.exec_command(command, timeout=60)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = transport.Result(transport.channel_text(stdout.read(65537), "WebTRIS held install stdout"),
            transport.channel_text(stderr.read(65537), "WebTRIS held install stderr"), stdout.channel.recv_exit_status())
        installed = retain("installation_result", reply, connection.selected_gateway)
        if (installed.get("state") != "NEW_WEBTRIS_HELD_ONE_SOURCE_INSTALLED_ONLY"
                or installed.get("installed") != inventory or installed.get("copied_byte_comparison") is not True):
            raise RuntimeError("new WebTRIS held one-source installation incomplete")
        for node in NODES:
            command = transport.python_command(NODE_SOURCE, node, SNAPSHOT, json.dumps(inventory), BOUNDARY,
                GRAPH_PREFIX, json.dumps(VIEWS), environment=ENV)
            facts = retain("prepared_" + node, connection.node(node, command, timeout=35), connection.selected_gateway)
            if ((facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid")) != (
                    "WEBTRIS_HELD_NEW_SOURCE_AND_INPUT_VISIBLE_ONLY", node, 1004, 1008)
                    or facts.get("new_source_visibility") is not True
                    or facts.get("fold_input_visibility") != {view: True for view in VIEWS}
                    or any(facts.get(key) is not False for key in ("payloads_read", "accepted_graph_science_revalidated",
                        "old_scoring_source_or_environment_audit_repeated", "capacity_reserved", "scientific_execution"))):
                raise RuntimeError("new WebTRIS held source/input scope incomplete; stop later requests")
    prepared = dict(state="WEBTRIS_TWO_HELD_DIAGNOSTICS_PREPARED_NOT_SUBMITTED", snapshot=SNAPSHOT,
        visible_node_pool=list(NODES), shared_existing_scoring_math=SHARED_SCORING, capacity_reserved=False,
        tasks=[prepare_task(view, NODES) for view in VIEWS], fresh_scheduler_placement_and_worker_checks_required=True)
    save("prepared", prepared)
    return prepared


def read_prepared():
    prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8"))
    if (prepared.get("state") != "WEBTRIS_TWO_HELD_DIAGNOSTICS_PREPARED_NOT_SUBMITTED"
            or prepared.get("snapshot") != SNAPSHOT or prepared.get("visible_node_pool") != list(NODES)
            or prepared.get("shared_existing_scoring_math") != SHARED_SCORING or prepared.get("capacity_reserved") is not False
            or prepared.get("fresh_scheduler_placement_and_worker_checks_required") is not True
            or prepared.get("tasks") != [prepare_task(view, NODES) for view in VIEWS]):
        raise RuntimeError("exact prepared WebTRIS fixed-rank commands and node pool required")
    return prepared


def submit(task):
    view = task["view"]
    save("submission_" + view + "_intent", dict(task, state="SOLE_FOLD_CONSUMED_BEFORE_CLI"))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(STATE), SCHEDULEURM_NODES_FILE=str(STATE / "nodes.json"),
                       SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    try:
        reply = subprocess.run(task["argv"], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        save("submission_" + view + "_result", dict(uncertain=True,
            stdout=None if exc.stdout is None else transport.channel_text(exc.stdout, "WebTRIS held CLI stdout"),
            stderr=None if exc.stderr is None else transport.channel_text(exc.stderr, "WebTRIS held CLI stderr")))
        raise RuntimeError("sole WebTRIS held queue outcome uncertain; no later fold or replay") from exc
    save("submission_" + view + "_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)", reply.stdout, re.IGNORECASE)
    if reply.returncode or len(ids) != 1:
        raise RuntimeError("sole WebTRIS held queue outcome unconfirmed; no later fold or replay")
    receipt = dict(view=view, fixed_K=FIXED_K[view], task_id=ids[0], output=OUTPUTS[view], scientific_acceptance=False)
    save("submission_" + view + "_receipt", receipt)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    phase = parser.add_mutually_exclusive_group()
    phase.add_argument("--prepare-remote", action="store_true")
    phase.add_argument("--submit-prepared", action="store_true")
    args = parser.parse_args(argv)
    report, code = dict(state="LOCAL_WEBTRIS_HELD_DIAGNOSTIC_PREPARATION", submitted=[], scientific_acceptance=False), 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd required")
        if args.submit_prepared:
            prepared = read_prepared()
            require_new_task_absence()
            save("submission_phase_intent", dict(state="CONSUMED_BEFORE_FIRST_CLI", fixed_K=FIXED_K))
            for task in prepared["tasks"]:
                report["submitted"].append(submit(task))
            report["state"] = "TWO_FIXED_BASIS_HELD_WEBTRIS_DIAGNOSTICS_SUBMITTED_ONLY"
        elif args.prepare_remote:
            wire, inventory = source_batch()
            prepared = prepare_remote(wire, inventory)
            report.update(state=prepared["state"], visible_node_pool=prepared["visible_node_pool"])
        else:
            print(json.dumps(dict(report, fixed_K=FIXED_K, new_worker=NEW, snapshot=SNAPSHOT, outputs=OUTPUTS), sort_keys=True))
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
