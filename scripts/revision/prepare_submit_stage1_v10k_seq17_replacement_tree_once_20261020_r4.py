"""New one-shot seq17 scalar comparison; the failed r3 task is preserved."""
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
import prepare_submit_stage1_v10k_seq17_replacement_tree_once_20261020_r3 as protocol
import stage1_v10k_seq17_replacement_tree_scalar_20261020_r4 as worker

LOCAL, ROOT, PYTHON, NODES = protocol.LOCAL, protocol.ROOT, protocol.PYTHON, protocol.NODES
KeyObservationSession, PASSWORD_ENVIRONMENTS = protocol.KeyObservationSession, protocol.PASSWORD_ENVIRONMENTS
transport, records = protocol.transport, protocol.records
NAME = SCHEMA = worker.NAME
BASE = LOCAL / ("logs/" + NAME + ".dispatch")
CONFIG = LOCAL / ("configs/" + NAME + ".json")
SNAPSHOT, OUTPUT = str(worker.SNAPSHOT), str(worker.OUTPUT)
OLD_COMPARISON = str(worker.OLD_COMPARISON)
NAMES = (NAME + ".py", NAME + ".json")
SIGNATURE = "sensing-compressibility/v10k-seq17-replacement-tree-20261020-r4"
ENV = dict(PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", CUDA_VISIBLE_DEVICES="-1")


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def load(label):
    return json.loads(Path(str(BASE) + "." + label + ".json").read_text(encoding="utf-8"))


def definition():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    if (config.get("schema") != NAME or config.get("root") != ROOT or config.get("sequence") != 17
            or len(config.get("files", {})) != 10
            or config.get("original_tree_math") != dict(path=str(worker.TREE_MATH), existing_observed_size=18217)
            or config["diagnostic_reference"]["summary_identity"] != worker.reference_identity(config)):
        raise RuntimeError("new r4 real-reference-schema and original ten scalar files required")
    return config


def source_inputs(config):
    return dict(config["files"], unchanged_tree_math=dict(path=str(worker.TREE_MATH), max_bytes=65536,
        existing_observed_size=config["original_tree_math"]["existing_observed_size"]))


def task(nodes):
    command = shlex.join(["timeout", "300s", "env", *[key + "=" + value for key, value in ENV.items()],
        PYTHON, "-B", SNAPSHOT + "/" + NAMES[0], "--write"])
    argv = [records.CLI, "submit", "--description", "V10k seq17 actual-reference-schema scalar comparison r4",
        "--cmd", command, "--cwd", ROOT, "--signature", SIGNATURE, "--project", "sensing-compressibility",
        "--cpu", "1", "--ram-mb", "1024", "--vram", "0", "--max-auto-retry", "0", "--protect-from-auto-eviction",
        "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none", "--allow-cpu-training",
        "--cpu-training-justification", "CPU-only fixed original scalar comparison with the actual failed-reference metadata; no eigensolve or residual recomputation."]
    for node in nodes:
        argv += ["--allowed-node", node]
    return dict(sequence=17, signature=SIGNATURE, command=command, argv=argv, allowed_nodes=list(nodes),
        output=OUTPUT, cpu_cores=1, ram_mib=1024, max_auto_retry=0, result_sync=False)


def require_new_family():
    if any(row.get("signature") == SIGNATURE or NAMES[0] in (row.get("cmd") or "") for row in records.queue_tasks()):
        raise RuntimeError("new r4 comparison already has an actual task; no duplicate")


def source_batch():
    members, inventory = [], []
    for name, path in ((NAMES[0], LOCAL / "scripts/revision" / NAMES[0]), (NAMES[1], CONFIG)):
        body = path.read_bytes()
        if name.endswith(".py"):
            ast.parse(body, filename=name, feature_version=(3, 10))
        inventory.append(dict(name=name, bytes=len(body)))
        members.append(dict(name=name, bytes=len(body), payload_b64=base64.b64encode(body).decode("ascii")))
    wire = json.dumps(members).encode("ascii")
    if len(wire) > 131071:
        raise RuntimeError("new r4 source/config installation exceeds128KiB")
    return wire, inventory


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("r4 selected request incomplete; no later request or replay")
    return json.loads(reply.stdout)


def prepare():
    config = definition(); require_new_family()
    wire, members = source_batch(); inputs = source_inputs(config)
    save("preparation_intent", dict(state="CONSUMED_BEFORE_SESSION", snapshot=SNAPSHOT, output=OUTPUT,
        source_binding=config, members=members, failed_task_t12241_untouched=True, scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    ready = []
    with KeyObservationSession(keys) as session:
        command = transport.python_command(protocol.INSTALL, SNAPSHOT, json.dumps(NAMES), OUTPUT,
            environment={"PYTHONDONTWRITEBYTECODE": "1"})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=60)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = transport.Result(transport.channel_text(stdout.read(65537), "r4 install stdout"),
            transport.channel_text(stderr.read(65537), "r4 install stderr"), stdout.channel.recv_exit_status())
        installed = retain("installation_result", reply, session.selected_gateway)
        if (installed.get("state"), installed.get("members"), installed.get("first_copy_bytes_compared")) != (
                "SEQ17_NEW_WORKER_CONFIG_INSTALLED_ONLY", members, True):
            raise RuntimeError("new r4 worker/config installation unconfirmed")
        for node in NODES:
            command = transport.python_command(protocol.VISIBILITY, node, SNAPSHOT, OUTPUT, PYTHON, OLD_COMPARISON,
                json.dumps(members), json.dumps(inputs), environment={"PYTHONDONTWRITEBYTECODE": "1"})
            facts = retain("prepared_" + node, session.node(node, command, timeout=35), session.selected_gateway)
            observed = facts.get("inputs", [])
            if ((facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid")) != (
                    "SEQ17_SCALAR_DEPENDENCIES_VISIBLE_ONLY", node, 1004, 1008)
                    or any(facts.get(key) is not False for key in ("arrays_read", "old_input_hashes_recomputed", "runtime_reimported", "scientific_execution"))
                    or len(observed) != 11 or {row.get("role") for row in observed} != set(inputs)
                    or any(row.get("path") != inputs[row["role"]]["path"]
                        or row.get("max_bytes") != inputs[row["role"]]["max_bytes"]
                        or type(row.get("bytes")) is not int or not 0 < row["bytes"] <= row["max_bytes"]
                        or ("existing_observed_size" in inputs[row["role"]]
                            and row["bytes"] != inputs[row["role"]]["existing_observed_size"]) for row in observed)):
                raise RuntimeError("r4 original metadata or unchanged math visibility differs")
            if facts["resource_ready_at_capture"]:
                ready.append(node)
    if not ready:
        raise RuntimeError("no original-input-visible CPU node has one CPU and1GiB")
    prepared = dict(state="SEQ17_COMPARISON_PREPARED_NOT_SUBMITTED", tasks=[task(ready)], source_binding=config,
        arrays_read=False, original_runtime_reused=True, capacity_reserved=False)
    save("prepared", prepared)
    return dict(state=prepared["state"], allowed_nodes=ready, scientific_execution=False)


def prepared_task(prepared, config):
    tasks = prepared.get("tasks", [])
    nodes = tasks[0].get("allowed_nodes", []) if len(tasks) == 1 else []
    if (prepared.get("state") != "SEQ17_COMPARISON_PREPARED_NOT_SUBMITTED" or prepared.get("source_binding") != config
            or not nodes or len(set(nodes)) != len(nodes) or any(node not in NODES for node in nodes) or tasks != [task(nodes)]):
        raise RuntimeError("exact sole prepared r4 task required")
    return tasks[0]


def submit():
    item = prepared_task(load("prepared"), definition()); require_new_family()
    save("submission_intent", dict(item, state="SOLE_SEQ17_TASK_CONSUMED_BEFORE_CLI"))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE),
        SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    paths = [Path(str(BASE) + ".submission_" + name + ".txt") for name in ("stdout", "stderr")]
    uncertain, code = False, None
    try:
        with paths[0].open("x", encoding="utf-8") as out, paths[1].open("x", encoding="utf-8") as err:
            process = subprocess.Popen(item["argv"], cwd=LOCAL, env=environment, stdout=out, stderr=err,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            try:
                code = process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                uncertain = True
                try:
                    process.kill()
                except OSError:
                    pass
                try:
                    code = process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
        bodies = []
        for path in paths:
            with path.open("rb") as stream:
                bodies.append(stream.read(65537))
        reply = dict(returncode=code, stdout=bodies[0].decode("utf-8"), stderr=bodies[1].decode("utf-8"), uncertain=uncertain)
    except Exception as exc:
        save("submission_result", dict(uncertain=True, error_type=type(exc).__name__, error=str(exc)))
        raise RuntimeError("r4 CLI launch/capture uncertain; no replay") from exc
    save("submission_result", reply)
    ids = re.findall(r"submitted (t\d+)", reply["stdout"], re.IGNORECASE)
    if uncertain or code or reply["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1:
        raise RuntimeError("r4 sole CLI outcome unconfirmed; no replay")
    actual = records.exact_queue_records(ids)[ids[0]]
    if (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"),
            actual.get("ram_mb"), actual.get("allowed_nodes")) != (SIGNATURE, item["command"], ROOT, 1, 1024, item["allowed_nodes"]):
        raise RuntimeError("r4 actual queue command/resources differ; no later action")
    receipt = dict(item, task_id=ids[0], state="SEQ17_COMPARISON_SUBMITTED_NOT_ACCEPTED", scientific_acceptance=False)
    save("submission_receipt", receipt); save("receipts", [receipt])
    return dict(state="SEQ17_COMPARISON_SUBMITTED_ONLY", task_id=ids[0], scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit"))
    args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical project cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_SEQ17_R4_NO_LATER_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
