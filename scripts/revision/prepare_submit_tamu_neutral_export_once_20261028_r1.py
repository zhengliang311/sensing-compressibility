"""One new lossless TAMU export plus original-runtime full consumer task."""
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
import export_tamu_neutral_cache_20261028_r1 as worker

access, records, LOCAL = software.access, software.records, software.LOCAL
NAME = worker.NAME
BASE = LOCAL / ("logs/" + NAME + ".dispatch")
CONFIG = LOCAL / ("configs/" + NAME + ".json")
SNAPSHOT, OUTPUT = worker.SNAPSHOT.as_posix(), worker.OUTPUT.as_posix()
SOURCE = SNAPSHOT + "/" + worker.WORKER_NAME
PYTHON = worker.PREFIX.as_posix() + "/bin/python"
SIGNATURE = "sensing-compressibility/" + NAME.replace("_", "-")
INSTALL_STATE = "NEW_TAMU_NEUTRAL_EXPORT_THREE_MEMBERS_INSTALLED_ONLY"
INSTALL = software.INSTALL.replace("NEW_EXISTING_READER_CHECK_TWO_MEMBERS_INSTALLED_ONLY", INSTALL_STATE)

NODE = r'''
import json,os,pathlib,socket,sys
snapshot,python,oldpython,neutral=sys.argv[1:5];members=json.loads(sys.argv[5]);cases=json.loads(sys.argv[6]);snapshot=pathlib.Path(snapshot)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node002',1004,1008):raise RuntimeError('neutral-export actual using-node differs')
sources=all((snapshot/row['name']).is_file() and (snapshot/row['name']).stat().st_size==row['bytes'] for row in members)
runtimes=all(pathlib.Path(path).is_file() and os.access(path,os.X_OK) for path in (python,oldpython))
inputs={row['key']:pathlib.Path(row['cache']).is_file() and os.access(row['cache'],os.R_OK) and pathlib.Path(row['cache']).stat().st_size==row['bytes'] for row in cases}
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'));cpus=len(os.sched_getaffinity(0));occupied=(snapshot/'result').exists() or pathlib.Path(neutral).exists()
print(json.dumps(dict(state='TAMU_NEUTRAL_EXPORT_SOURCES_RUNTIMES_INPUTS_VISIBLE_ONLY',node='node002',uid=1004,gid=1008,sources_visible=sources,runtimes_visible=runtimes,cache_metadata_visible=inputs,new_output_occupied=occupied,mem_available_kib=memory,affinity_logical_cpus=cpus,ready_at_capture=sources and runtimes and all(inputs.values()) and not occupied and memory>=8388608 and cpus>=1,cache_bodies_read=False,package_metadata_or_archives_revisited=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def load(label):
    return json.loads(Path(str(BASE) + "." + label + ".json").read_text(encoding="utf-8"))


def definition():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    if ((config.get("schema"), config.get("reader_prefix"), config.get("native_contract_task_id"), config.get("native_versions"), config.get("cases"),
            config.get("neutral_root"), config.get("old_python"), config.get("allowed_nodes"), config.get("cpu"), config.get("ram_mib"), config.get("timeout_seconds")) != (
            NAME, worker.PREFIX.as_posix(), "t21139", worker.VERSIONS, worker.CASES, worker.NEUTRAL_ROOT.as_posix(), worker.OLD_PYTHON.as_posix(), ["node002"], 1, 8192, 600)
            or config.get("scientific_pilots_released") is not False):
        raise RuntimeError("fixed actual-cache lossless export and original-runtime consumer required")
    main = json.loads((LOCAL / config["native_contract_main"]).read_text(encoding="utf-8"))
    independent = json.loads((LOCAL / config["native_contract_independent"]).read_text(encoding="utf-8"))
    state = "NATIVE_FULL_CACHE_COMPATIBILITY_ACCEPTED_NOT_CONVERSION_OR_SCIENCE"
    if ((main.get("state"), main.get("task_id"), main.get("node"), main.get("main"), main.get("native_load_count"), main.get("original_exit_code"), main.get("original_exit_token_matches")) != (
            state, "t21139", "node002", "PASS", 2, 0, True)
            or (independent.get("state"), independent.get("task_id"), independent.get("node"), independent.get("independent")) != (state, "t21139", "node002", "PASS")):
        raise RuntimeError("actual main and independent native full-cache compatibility acceptance required")
    return config


def unattempted():
    if Path(str(BASE) + ".submission_intent.json").exists(): raise RuntimeError("sole new neutral-export submission consumed; no replay")
    def matches(row): return row.get("signature") == SIGNATURE or SOURCE in (row.get("cmd") or "")
    if any(matches(row) for row in records.queue_tasks()): raise RuntimeError("new neutral-export task already in queue")
    with (records.STATE / "queue_archive.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            if (SIGNATURE in line or SOURCE in line) and matches(json.loads(line)): raise RuntimeError("new neutral-export task already archived")


def description():
    command = shlex.join(["timeout", "600s", "env", "PYTHONDONTWRITEBYTECODE=1", "OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1", "MKL_NUM_THREADS=1", PYTHON, "-I", "-B", SOURCE, "--write"])
    argv = [records.CLI, "submit", "--description", "TAMU two-cache lossless export and original-runtime complete consumer only", "--cmd", command,
        "--cwd", SNAPSHOT, "--signature", SIGNATURE, "--project", "sensing-compressibility", "--cpu", "1", "--ram-mb", "8192", "--vram", "0",
        "--max-auto-retry", "0", "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none",
        "--allow-cpu-training", "--cpu-training-justification", "CPU-only exact lossless serialization and old-runtime full software consumption of two fixed caches; no fitting, reconstruction or eigensolve.", "--allowed-node", "node002"]
    return dict(signature=SIGNATURE, command=command, argv=argv, allowed_nodes=["node002"], output=OUTPUT, cpu=1, ram_mib=8192, result_sync=False)


def retained(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 8192:
        raise RuntimeError("selected neutral-export preparation incomplete; no later request/reconnect/replay")
    return json.loads(reply.stdout)


def source_members():
    names = [worker.WORKER_NAME, NAME + ".json", worker.LOADER_NAME]; members = []
    for name in names:
        path = LOCAL / ("configs" if name.endswith(".json") else "scripts/revision") / name
        body = path.read_bytes()
        if name.endswith(".py"): ast.parse(body, feature_version=(3, 10))
        members.append(dict(name=name, bytes=len(body), body_b64=base64.b64encode(body).decode("ascii")))
    return members


def prepare():
    unattempted(); config = definition(); members = source_members(); names = [row["name"] for row in members]
    wire = json.dumps(members).encode("ascii")
    if len(wire) > 65536: raise RuntimeError("new neutral worker/config/loader wire exceeds64KiB")
    inventory = [{key: row[key] for key in ("name", "bytes")} for row in members]
    save("preparation_intent", dict(state="FIRST_NEUTRAL_EXPORT_PREPARATION_CONSUMED_BEFORE_SESSION", members=inventory,
        native_contract_task_id="t21139", package_metadata_or_archives_revisited=False, cache_bodies_read=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.shared.KeyObservationSession(keys) as session:
        command = access.python_command(INSTALL, SNAPSHOT, json.dumps(names))
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.shared.transport.Result(access.shared.transport.channel_text(stdout.read(8193), "neutral-export new source stdout"),
            access.shared.transport.channel_text(stderr.read(8193), "neutral-export new source stderr"), stdout.channel.recv_exit_status())
        installed = retained("installation", reply, session.selected_gateway)
        if installed != dict(state=INSTALL_STATE, members=inventory, first_copy_bytes_compared=True, existing_prefix_modified=False):
            raise RuntimeError("first new neutral-export three-member source installation differs")
        facts = retained("visibility_node002", session.node("node002", access.python_command(NODE, SNAPSHOT, PYTHON,
            worker.OLD_PYTHON.as_posix(), worker.NEUTRAL_ROOT.as_posix(), json.dumps(inventory), json.dumps(config["cases"])), timeout=35), session.selected_gateway)
        if ((facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid"), facts.get("cache_bodies_read"), facts.get("package_metadata_or_archives_revisited")) != (
                "TAMU_NEUTRAL_EXPORT_SOURCES_RUNTIMES_INPUTS_VISIBLE_ONLY", "node002", 1004, 1008, False, False) or facts.get("ready_at_capture") is not True):
            raise RuntimeError("neutral-export actual source/input/old-runtime/1CPU8GiB visibility held")
    report = dict(state="TAMU_NEUTRAL_EXPORT_PREPARED_NOT_SUBMITTED", task=description(), members=inventory,
        native_contract_task_id="t21139", conversion_or_scientific_acceptance=False)
    save("prepared", report); return report


def submit():
    unattempted(); definition(); prepared = load("prepared"); item = description()
    if prepared.get("state") != "TAMU_NEUTRAL_EXPORT_PREPARED_NOT_SUBMITTED" or prepared.get("task") != item:
        raise RuntimeError("actual prepared new neutral-export task required")
    save("submission_intent", dict(item, state="SOLE_NEUTRAL_EXPORT_TASK_CONSUMED_BEFORE_CLI"))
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
        raise RuntimeError("neutral-export CLI launch/capture uncertain; no replay") from exc
    save("submit_result", result); ids = re.findall(r"submitted (t\d+)", result["stdout"], re.IGNORECASE)
    if uncertain or code or result["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1:
        raise RuntimeError("sole neutral-export CLI outcome unconfirmed; no replay")
    actual = records.exact_queue_records(ids)[ids[0]]
    if (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"), actual.get("ram_mb"), actual.get("allowed_nodes"), actual.get("max_auto_retry")) != (
            SIGNATURE, item["command"], SNAPSHOT, 1, 8192, ["node002"], 0): raise RuntimeError("actual neutral-export queue identity/resources differ")
    report = dict(item, state="TAMU_NEUTRAL_EXPORT_TASK_SUBMITTED_NOT_ACCEPTED", task_id=ids[0], scientific_acceptance=False)
    save("submission_receipt", report); return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit")); args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError("canonical project cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_NEW_NEUTRAL_EXPORT_NO_LATER_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.shared.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
