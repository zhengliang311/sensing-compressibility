"""One new native two-cache contract task after accepted reader software only."""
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
import prepare_submit_tamu_existing_reader_native_once_20261028_r1 as software
import inspect_tamu_native_cache_contract_20261028_r1 as worker

access, records, LOCAL = software.access, software.records, software.LOCAL
NAME = worker.NAME
BASE = LOCAL / ("logs/" + NAME + ".dispatch")
CONFIG = LOCAL / ("configs/" + NAME + ".json")
SNAPSHOT, OUTPUT = worker.SNAPSHOT.as_posix(), worker.OUTPUT.as_posix()
SOURCE = SNAPSHOT + "/" + worker.WORKER_NAME
PYTHON = worker.PREFIX.as_posix() + "/bin/python"
SIGNATURE = "sensing-compressibility/" + NAME.replace("_", "-")
INSTALL = software.INSTALL

NODE = r'''
import json,os,pathlib,socket,sys
snapshot,python=sys.argv[1:3];members=json.loads(sys.argv[3]);cases=json.loads(sys.argv[4]);snapshot=pathlib.Path(snapshot)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node002',1004,1008):raise RuntimeError('native-cache actual using-node differs')
sources=all((snapshot/row['name']).is_file() and (snapshot/row['name']).stat().st_size==row['bytes'] for row in members)
runtime=pathlib.Path(python).is_file() and os.access(python,os.X_OK)
inputs={row['key']:pathlib.Path(row['cache']).is_file() and os.access(row['cache'],os.R_OK) and pathlib.Path(row['cache']).stat().st_size==row['bytes'] for row in cases}
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'));cpus=len(os.sched_getaffinity(0));occupied=(snapshot/'result').exists()
print(json.dumps(dict(state='TWO_NATIVE_CACHE_INPUTS_VISIBLE_NOT_READ',node='node002',uid=1004,gid=1008,sources_visible=sources,runtime_visible=runtime,cache_metadata_visible=inputs,output_occupied=occupied,mem_available_kib=memory,affinity_logical_cpus=cpus,ready_at_capture=sources and runtime and all(inputs.values()) and not occupied and memory>=8388608 and cpus>=1,cache_bodies_read=False,package_metadata_or_archives_revisited=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def load(label):
    return json.loads(Path(str(BASE) + "." + label + ".json").read_text(encoding="utf-8"))


def definition():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    if ((config.get("schema"), config.get("reader_prefix"), config.get("software_task_id"), config.get("native_versions"),
            config.get("cases"), config.get("allowed_nodes"), config.get("cpu"), config.get("ram_mib"), config.get("timeout_seconds")) != (
            NAME, worker.PREFIX.as_posix(), "t21115", worker.VERSIONS, worker.CASES, ["node002"], 1, 8192, 600)
            or config.get("conversion_or_scientific_pilots_released") is not False):
        raise RuntimeError("fixed two-original-cache native metadata scope required")
    main = json.loads((LOCAL / config["software_main"]).read_text(encoding="utf-8"))
    independent = json.loads((LOCAL / config["software_independent"]).read_text(encoding="utf-8"))
    state = "SOFTWARE_ONLY_ACCEPTED_EXISTING_READER_PACKAGE_CLOSURE_AND_NATIVE_IMPORTS"
    if ((main.get("state"), main.get("task_id"), main.get("node"), main.get("main"), main.get("native_runtime"), main.get("complete_cache_compatible")) != (
            state, "t21115", "node002", "PASS", worker.VERSIONS, False)
            or (independent.get("state"), independent.get("task_id"), independent.get("node"), independent.get("independent"), independent.get("native")) != (
                state, "t21115", "node002", "PASS", worker.VERSIONS)):
        raise RuntimeError("actual main and independent accepted reader software required; not assumed cache compatibility")
    return config


def unattempted():
    if Path(str(BASE) + ".submission_intent.json").exists(): raise RuntimeError("sole native-cache submission consumed; no replay")
    def matches(row): return row.get("signature") == SIGNATURE or SOURCE in (row.get("cmd") or "")
    if any(matches(row) for row in records.queue_tasks()): raise RuntimeError("new native-cache task already in queue")
    with (records.STATE / "queue_archive.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            if (SIGNATURE in line or SOURCE in line) and matches(json.loads(line)): raise RuntimeError("new native-cache task already archived")


def description():
    command = shlex.join(["timeout", "600s", "env", "PYTHONDONTWRITEBYTECODE=1", "OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1", "MKL_NUM_THREADS=1", PYTHON, "-I", "-B", SOURCE, "--write"])
    argv = [records.CLI, "submit", "--description", "TAMU original two-cache native type contract only", "--cmd", command,
        "--cwd", SNAPSHOT, "--signature", SIGNATURE, "--project", "sensing-compressibility", "--cpu", "1", "--ram-mb", "8192", "--vram", "0",
        "--max-auto-retry", "0", "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none",
        "--allow-cpu-training", "--cpu-training-justification", "CPU-only native compatibility and type metadata of two fixed descriptive caches; no fitting, reconstruction, eigensolve or format conversion.", "--allowed-node", "node002"]
    return dict(signature=SIGNATURE, command=command, argv=argv, allowed_nodes=["node002"], output=OUTPUT, cpu=1, ram_mib=8192, result_sync=False)


def retained(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 8192:
        raise RuntimeError("selected native-cache preparation incomplete; no later request/reconnect/replay")
    return json.loads(reply.stdout)


def prepare():
    unattempted(); config = definition(); names = [worker.WORKER_NAME, NAME + ".json"]; members = []
    for name in names:
        path = LOCAL / ("configs" if name.endswith(".json") else "scripts/revision") / name
        body = path.read_bytes()
        if name.endswith(".py"): ast.parse(body, feature_version=(3, 10))
        members.append(dict(name=name, bytes=len(body), body_b64=base64.b64encode(body).decode("ascii")))
    wire = json.dumps(members).encode("ascii")
    if len(wire) > 65536: raise RuntimeError("new native-cache worker/config wire exceeds64KiB")
    inventory = [{key: row[key] for key in ("name", "bytes")} for row in members]
    save("preparation_intent", dict(state="FIRST_NATIVE_CACHE_PREPARATION_CONSUMED_BEFORE_SESSION", members=inventory,
        accepted_software_task_id="t21115", cache_bodies_read=False, conversion_performed=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.shared.KeyObservationSession(keys) as session:
        command = access.python_command(INSTALL, SNAPSHOT, json.dumps(names))
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.shared.transport.Result(access.shared.transport.channel_text(stdout.read(8193), "native-cache new source stdout"),
            access.shared.transport.channel_text(stderr.read(8193), "native-cache new source stderr"), stdout.channel.recv_exit_status())
        installed = retained("installation", reply, session.selected_gateway)
        if installed != dict(state="NEW_EXISTING_READER_CHECK_TWO_MEMBERS_INSTALLED_ONLY", members=inventory, first_copy_bytes_compared=True, existing_prefix_modified=False):
            raise RuntimeError("first new native-cache two-member source installation differs")
        facts = retained("visibility_node002", session.node("node002", access.python_command(NODE, SNAPSHOT, PYTHON,
            json.dumps(inventory), json.dumps(config["cases"])), timeout=35), session.selected_gateway)
        if ((facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid"), facts.get("cache_bodies_read"), facts.get("package_metadata_or_archives_revisited")) != (
                "TWO_NATIVE_CACHE_INPUTS_VISIBLE_NOT_READ", "node002", 1004, 1008, False, False) or facts.get("ready_at_capture") is not True):
            raise RuntimeError("native-cache actual source/input/1CPU8GiB visibility held")
    report = dict(state="TWO_NATIVE_CACHE_CONTRACT_PREPARED_NOT_SUBMITTED", task=description(), members=inventory,
        accepted_software_task_id="t21115", native_cache_compatibility_or_science_accepted=False)
    save("prepared", report); return report


def submit():
    unattempted(); definition(); prepared = load("prepared"); item = description()
    if prepared.get("state") != "TWO_NATIVE_CACHE_CONTRACT_PREPARED_NOT_SUBMITTED" or prepared.get("task") != item:
        raise RuntimeError("actual prepared native-cache task required")
    save("submission_intent", dict(item, state="SOLE_NATIVE_CACHE_TASK_CONSUMED_BEFORE_CLI"))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.shared.PASSWORD_ENVIRONMENTS: environment.pop(name, None)
    paths = [Path(str(BASE) + ".submit_" + label + ".txt") for label in ("stdout", "stderr")]
    uncertain, code = False, None
    try:
        with paths[0].open("x", encoding="utf-8") as out, paths[1].open("x", encoding="utf-8") as err:
            child = subprocess.Popen(item["argv"], cwd=LOCAL, env=environment, stdout=out, stderr=err,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            try: code = child.wait(timeout=60)
            except subprocess.TimeoutExpired:
                uncertain = True; child.kill()
                try: code = child.wait(timeout=5)
                except subprocess.TimeoutExpired: pass
        bodies = []
        for path in paths:
            with path.open("rb") as stream: bodies.append(stream.read(65537))
        result = dict(returncode=code, stdout=bodies[0].decode(), stderr=bodies[1].decode(), uncertain=uncertain)
    except Exception as exc:
        save("submit_result", dict(uncertain=True, error_type=type(exc).__name__, error=str(exc)))
        raise RuntimeError("native-cache CLI launch/capture uncertain; no replay") from exc
    save("submit_result", result); ids = re.findall(r"submitted (t\d+)", result["stdout"], re.IGNORECASE)
    if uncertain or code or result["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1:
        raise RuntimeError("sole native-cache CLI outcome unconfirmed; no replay")
    actual = records.exact_queue_records(ids)[ids[0]]
    if (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"), actual.get("ram_mb"), actual.get("allowed_nodes"), actual.get("max_auto_retry")) != (
            SIGNATURE, item["command"], SNAPSHOT, 1, 8192, ["node002"], 0): raise RuntimeError("actual native-cache queue identity/resources differ")
    report = dict(item, state="NATIVE_CACHE_CONTRACT_TASK_SUBMITTED_NOT_ACCEPTED", task_id=ids[0], scientific_acceptance=False)
    save("submission_receipt", report); return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit")); args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError("canonical project cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_NEW_NATIVE_CACHE_SCOPE_NO_LATER_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.shared.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
