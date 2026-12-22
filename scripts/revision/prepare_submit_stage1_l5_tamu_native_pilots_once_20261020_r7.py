"""Install one thin adapter and submit only two linked L5-alone pilots."""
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
import prepare_submit_stage1_l5_missing_three_scales_once_20261020_r2 as original
import provision_stage1_l5_tamu_pandas232_reader_once_20261020_r7 as reader
import stage1_l5_tamu_native_reader_20261020_r7 as worker

shared = original.shared
LOCAL, ROOT, PYTHON, NODES = original.LOCAL, original.ROOT, original.PYTHON, original.NODES
NAME = worker.NAME
SNAPSHOT = str(worker.SNAPSHOT)
CONFIG = LOCAL / ("configs/" + NAME + ".json")
BASE = LOCAL / ("logs/" + NAME + ".dispatch")
PREFIX = "sensing-compressibility/tamu-static-l5-native-reader-20261020-r7/"
READER_REPORT = LOCAL / "logs/stage1_l5_tamu_pandas232_reader_linked_installation_20261021_r2.report.json"

VISIBLE = r'''
import json,os,pathlib,socket,sys
node,snapshot,old,tool=sys.argv[1:5];members=json.loads(sys.argv[5]);config=json.loads(sys.argv[6]);snapshot=pathlib.Path(snapshot);old=pathlib.Path(old);tool=pathlib.Path(tool)
if (socket.gethostname().split('.')[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('linked pilot visibility account differs')
ready=json.loads((tool/'READY.json').read_text())
if ready.get('state')!='TAMU_PANDAS232_NATIVE_READER_SOFTWARE_READY_ONLY' or ready.get('reader_target')!=str(tool/'site') or ready.get('native_nan_semantics') is not True:raise RuntimeError('actual reader software ready absent')
for member in members:
    path=snapshot/member['name']
    if not path.is_file() or path.stat().st_size!=member['bytes']:raise RuntimeError('new pilot source/config visibility differs')
for relative in ['stage1_l5_missing_three_scales_20261020_r2.py','scripts/revision/stage1_fullscale_sweep.py','scripts/revision/stage1_l5_ablation.py']:
    if not (old/relative).is_file():raise RuntimeError('original installed mathematics unavailable')
if not (tool/'site/pandas/__init__.py').is_file():raise RuntimeError('native reader package not visible')
for item in config['cases'].values():
    cache=pathlib.Path(item['cache']);baseline=old/item['snapshot_baseline']
    if not cache.is_file() or cache.stat().st_size!=item['observed_cache_bytes'] or not os.access(cache,os.R_OK) or not baseline.is_file():raise RuntimeError('original pilot input/baseline metadata differs')
for row in config['targets']:
    if row['phase']=='pilot' and pathlib.Path(row['target']['output']).exists():raise RuntimeError('new pilot output occupied')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
print(json.dumps(dict(state='TWO_LINKED_L5_PILOT_DEPENDENCIES_VISIBLE_ONLY',node=node,uid=1004,gid=1008,resource_ready_at_capture=memory>=8388608 and len(os.sched_getaffinity(0))>=2,arrays_read=False,scientific_execution=False,remaining21_released=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def definition():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    targets = config.get("targets", [])
    pilots = [row for row in targets if row["phase"] == "pilot"]
    if (config.get("schema") != NAME or config.get("reader_target") != reader.TARGET or config.get("reader_tool") != reader.TOOL
            or config.get("original_snapshot") != str(worker.ORIGINAL) or len(targets) != 23
            or len({row["target"]["key"] for row in targets}) != 23
            or tuple(row["target"]["key"] for row in pilots) != worker.PILOTS
            or any(row["target"]["subset"] != "L5" or row["target"]["omega"] != 1 for row in pilots)
            or any(item["cpu"] != 2 or item["ram_mib"] != 8192 for item in config["cases"].values())):
        raise RuntimeError("fixed two linked pilots and held21 mapping differ")
    return config, pilots


def reader_ready():
    value = json.loads(READER_REPORT.read_text(encoding="utf-8"))
    if (value.get("state"), value.get("reader_target"), value.get("native_nan_semantics"), value.get("source_cache_native_load_verified")) != (
            "TAMU_PANDAS232_NATIVE_READER_SOFTWARE_READY_ONLY", reader.TARGET, True, False):
        raise RuntimeError("actual new native reader software result required before science preparation")
    if [row.get("node") for row in value.get("nodes", [])] != list(NODES):
        raise RuntimeError("actual six-node native reader result incomplete")
    return value


def task(row, nodes):
    command = shlex.join(["timeout", "86400s", "env", "PYTHONDONTWRITEBYTECODE=1", "OMP_NUM_THREADS=2", "OPENBLAS_NUM_THREADS=2", "MKL_NUM_THREADS=2",
        PYTHON, "-B", SNAPSHOT + "/" + NAME + ".py", "--key", row["target"]["key"], "--write"])
    argv = [shared.records.CLI, "submit", "--description", "Native-reader linked static L5 pilot " + row["target"]["key"], "--cmd", command,
        "--cwd", ROOT, "--signature", PREFIX + row["target"]["key"], "--project", "sensing-compressibility", "--cpu", "2", "--ram-mb", "8192",
        "--vram", "0", "--max-auto-retry", "0", "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none",
        "--allow-cpu-training", "--cpu-training-justification", "CPU-only original L5-alone spectrum using a separately installed native pandas reader, unchanged numerical runtime/math; failed outputs preserved."]
    for node in nodes:
        argv += ["--allowed-node", node]
    return dict(row=row, command=command, argv=argv, allowed_nodes=list(nodes), signature=PREFIX + row["target"]["key"], output=row["target"]["output"],
        cpu_cores=2, ram_mib=8192, max_auto_retry=0, result_sync=False)


def require_new():
    if any((row.get("signature") or "").startswith(PREFIX) or NAME + ".py" in (row.get("cmd") or "") for row in shared.records.queue_tasks()):
        raise RuntimeError("linked pilot family already attempted; no replay")


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("linked pilot request incomplete; no later request/reconnection/replay")
    return json.loads(reply.stdout)


def prepare():
    config, pilots = definition(); software = reader_ready(); require_new()
    members, inventory = [], []
    for name, path in ((NAME + ".py", LOCAL / "scripts/revision" / (NAME + ".py")), (NAME + ".json", CONFIG)):
        body = path.read_bytes()
        if name.endswith(".py"):
            ast.parse(body, feature_version=(3, 10))
        members.append(dict(name=name, bytes=len(body), payload_b64=base64.b64encode(body).decode("ascii")))
        inventory.append(dict(name=name, bytes=len(body)))
    wire = json.dumps(members).encode("ascii")
    if len(wire) > 196608:
        raise RuntimeError("thin pilot adapter/config exceed original source-copy bound")
    save("preparation_intent", dict(state="CONSUMED_BEFORE_SESSION", members=inventory, pilots=pilots,
        reader_software_record=str(READER_REPORT.relative_to(LOCAL)), remaining21_released=False, arrays_read=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    ready = []
    with shared.KeyObservationSession(keys) as session:
        command = shared.transport.python_command(original.INSTALL, SNAPSHOT, json.dumps([row["target"]["output"] for row in pilots]),
            json.dumps([(item["name"], item["bytes"]) for item in inventory]), environment={"PYTHONDONTWRITEBYTECODE": "1"})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=60)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = shared.transport.Result(shared.transport.channel_text(stdout.read(65537), "pilot installation stdout"), shared.transport.channel_text(stderr.read(65537), "pilot installation stderr"), stdout.channel.recv_exit_status())
        installed = retain("installation_result", reply, session.selected_gateway)
        if (installed.get("state"), installed.get("members"), installed.get("first_copy_bytes_compared")) != ("L5_FIXED_SOURCES_AND_ACCEPTED_BASELINE_COPIES_INSTALLED_ONLY", inventory, True):
            raise RuntimeError("new two-member adapter installation differs")
        for node in NODES:
            command = reader.python_command(VISIBLE, node, SNAPSHOT, str(worker.ORIGINAL), reader.TOOL, json.dumps(inventory), json.dumps(config))
            value = retain("prepared_" + node, session.node(node, command, timeout=35), session.selected_gateway)
            if (value.get("state"), value.get("node"), value.get("arrays_read"), value.get("remaining21_released")) != ("TWO_LINKED_L5_PILOT_DEPENDENCIES_VISIBLE_ONLY", node, False, False):
                raise RuntimeError("new two-pilot visibility scope differs")
            if value["resource_ready_at_capture"]:
                ready.append(node)
    if not ready:
        raise RuntimeError("no input-visible node with original2CPU/8GiB")
    report = dict(state="TWO_LINKED_L5_PILOTS_PREPARED_NOT_SUBMITTED", config=config, tasks=[task(row, ready) for row in pilots],
        reader_target=software["reader_target"], remaining21_released=False, scientific_acceptance=False)
    save("prepared", report); return report


def prepared_tasks():
    config, pilots = definition(); reader_ready()
    prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8"))
    tasks = prepared.get("tasks", [])
    if (prepared.get("state") != "TWO_LINKED_L5_PILOTS_PREPARED_NOT_SUBMITTED" or prepared.get("config") != config or len(tasks) != 2
            or any(not item["allowed_nodes"] or any(node not in NODES for node in item["allowed_nodes"]) or item != task(row, item["allowed_nodes"]) for item, row in zip(tasks, pilots))):
        raise RuntimeError("exact two original linked pilot commands required")
    return tasks


def submit():
    tasks = prepared_tasks(); require_new(); receipts = []
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(shared.records.STATE), SCHEDULEURM_NODES_FILE=str(shared.records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for key in shared.PASSWORD_ENVIRONMENTS:
        environment.pop(key, None)
    for item in tasks:
        label = "submission_" + item["row"]["target"]["case"]
        save(label + "_intent", dict(item, state="SOLE_LINKED_PILOT_CONSUMED_BEFORE_CLI"))
        paths = [Path(str(BASE) + "." + label + suffix) for suffix in (".stdout.txt", ".stderr.txt")]
        code, uncertain = None, False
        try:
            with paths[0].open("xb") as out, paths[1].open("xb") as err:
                process = subprocess.Popen(item["argv"], cwd=LOCAL, env=environment, stdout=out, stderr=err, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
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
            result = dict(returncode=code, uncertain=uncertain, stdout=bodies[0].decode("utf-8"), stderr=bodies[1].decode("utf-8"))
        except Exception as exc:
            save(label + "_result", dict(uncertain=True, error_type=type(exc).__name__, error=str(exc)))
            raise RuntimeError("pilot CLI launch/capture uncertain; no later submit or replay") from exc
        save(label + "_result", result)
        ids = re.findall(r"submitted (t\d+)", result["stdout"], re.IGNORECASE)
        if uncertain or code or result["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1:
            raise RuntimeError("pilot CLI outcome uncertain; no later submit or replay")
        actual = shared.records.exact_queue_records(ids)[ids[0]]
        if (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"), actual.get("ram_mb"), actual.get("allowed_nodes")) != (item["signature"], item["command"], ROOT, 2, 8192, item["allowed_nodes"]):
            raise RuntimeError("new pilot queue command/resources differ")
        receipt = dict(item, task_id=ids[0], state="LINKED_L5_PILOT_SUBMITTED_NOT_ACCEPTED", scientific_acceptance=False)
        save(label + "_receipt", receipt); receipts.append(receipt)
    save("receipts", receipts)
    return dict(state="TWO_LINKED_L5_PILOTS_SUBMITTED_ONLY", task_ids=[row["task_id"] for row in receipts], remaining21_released=False, scientific_acceptance=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit")); args = parser.parse_args(); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_LINKED_PILOTS_NO_LATER_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for key in shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
