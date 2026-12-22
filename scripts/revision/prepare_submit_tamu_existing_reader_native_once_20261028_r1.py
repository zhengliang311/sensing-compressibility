"""First source/using-node preparation and sole existing-prefix software submit."""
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
import continue_tamu_py311_reader_tail_and_install_once_20261026_r1 as shared
import verify_tamu_existing_reader_native_20261028_r1 as worker

access, records = shared.access, shared.records
LOCAL, PYTHON, NAME = access.LOCAL, worker.PYTHON, worker.NAME
BASE = LOCAL / ("logs/" + NAME + ".dispatch")
CONFIG = LOCAL / ("configs/" + NAME + ".json")
SNAPSHOT, OUTPUT = worker.SNAPSHOT.as_posix(), worker.OUTPUT.as_posix()
SOURCE = SNAPSHOT + "/" + worker.WORKER_NAME
SIGNATURE = "sensing-compressibility/" + NAME.replace("_", "-")

INSTALL = r'''
import base64,json,os,pathlib,socket,sys
snapshot=pathlib.Path(sys.argv[1]);wire=sys.stdin.buffer.read(65537);names=json.loads(sys.argv[2])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008) or len(wire)>65536:raise RuntimeError('existing-reader new source account/wire differs')
if snapshot.exists():raise RuntimeError('new software-check source/output occupied; no replay')
members=json.loads(wire)
if [row['name'] for row in members]!=names:raise RuntimeError('fixed new software worker/config members required')
snapshot.parent.mkdir(exist_ok=True);snapshot.mkdir();installed=[]
for row in members:
 body=base64.b64decode(row['body_b64'],validate=True)
 if len(body)!=row['bytes']:raise RuntimeError('new software source byte count differs')
 path=snapshot/row['name']
 with path.open('xb') as stream:stream.write(body)
 if path.read_bytes()!=body:raise RuntimeError('new software source first byte copy differs')
 installed.append(dict(name=row['name'],bytes=len(body)))
print(json.dumps(dict(state='NEW_EXISTING_READER_CHECK_TWO_MEMBERS_INSTALLED_ONLY',members=installed,first_copy_bytes_compared=True,existing_prefix_modified=False),sort_keys=True))
'''

NODE = r'''
import json,os,pathlib,socket,sys
snapshot,tool,python=sys.argv[1:4];members=json.loads(sys.argv[4]);snapshot=pathlib.Path(snapshot);tool=pathlib.Path(tool);prefix=tool/'reader_prefix'
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node002',1004,1008):raise RuntimeError('existing-reader actual using-node account differs')
source_ok=all((snapshot/row['name']).is_file() and (snapshot/row['name']).stat().st_size==row['bytes'] for row in members)
paths=[pathlib.Path(python),prefix/'bin/python',prefix/'conda-meta',tool/'accepted_installation.json',tool/'installation_failure.json']
paths.extend(prefix/'lib/python3.11/site-packages'/name/'__init__.py' for name in ('numpy','pandas','scipy'))
dependencies_visible=all(path.exists() and os.access(path,os.R_OK) for path in paths) and os.access(prefix/'bin/python',os.X_OK) and os.access(pathlib.Path(python),os.X_OK)
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'));cpus=len(os.sched_getaffinity(0));occupied=(snapshot/'result').exists()
print(json.dumps(dict(state='EXISTING_READER_NODE002_SOURCE_DEPENDENCIES_VISIBLE_ONLY',node='node002',uid=1004,gid=1008,source_visible=source_ok,dependencies_visible=dependencies_visible,output_occupied=occupied,mem_available_kib=memory,affinity_logical_cpus=cpus,ready_at_capture=source_ok and dependencies_visible and not occupied and memory>=4194304 and cpus>=1,archive_stat_or_cache_read=False,existing_prefix_modified=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def load(label):
    return json.loads(Path(str(BASE) + "." + label + ".json").read_text(encoding="utf-8"))


def definition():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    plan = json.loads((LOCAL / config["original_plan"]).read_text(encoding="utf-8"))
    capture = json.loads((LOCAL / config["original_failure_capture"]).read_text(encoding="utf-8"))
    observed = capture["original_failure"]; failure = json.loads(observed["log_tail"])
    if (config.get("schema"), config.get("reader_tool"), config.get("reader_prefix"), config.get("allowed_nodes"),
            config.get("native_versions"), config.get("cpu"), config.get("ram_mib"), config.get("timeout_seconds")) != (
            NAME, worker.TOOL.as_posix(), worker.PREFIX.as_posix(), ["node002"], worker.VERSIONS, 1, 4096, 300):
        raise RuntimeError("fixed existing-prefix verification resources/versions required")
    if (plan.get("package_count"), plan.get("package_bytes"), plan.get("complete_link_fetch_closure"), plan.get("solver_exit")) != (39, 103981526, True, 0):
        raise RuntimeError("original actual39-package solved plan required without a new solve")
    if config["packages"] != [worker.package_fields(row) for row in plan["packages"]]:
        raise RuntimeError("only the original39 package identity fields may be checked")
    if (observed.get("task_id"), observed.get("original_exit_code"), observed.get("original_exit_token_matches"),
            failure.get("phase"), failure.get("error"), failure.get("native_imports_performed")) != (
            "t21103", 2, True, "installed_metadata_closure", "single package installation metadata exceeds1MiB", False):
        raise RuntimeError("actual retained original post-create metadata failure required")
    return config


def unattempted():
    if Path(str(BASE) + ".submission_intent.json").exists(): raise RuntimeError("sole software-check submission consumed; no replay")
    def matches(row): return row.get("signature") == SIGNATURE or SOURCE in (row.get("cmd") or "")
    if any(matches(row) for row in records.queue_tasks()): raise RuntimeError("new software-check task already in current queue")
    with (records.STATE / "queue_archive.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            if (SIGNATURE in line or SOURCE in line) and matches(json.loads(line)):
                raise RuntimeError("new software-check task already archived")


def description():
    command = shlex.join(["timeout", "300s", "env", "PYTHONDONTWRITEBYTECODE=1", "OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1", "MKL_NUM_THREADS=1", PYTHON, "-B", SOURCE, "--write"])
    argv = [records.CLI, "submit", "--description", "TAMU existing reader package closure and native imports only", "--cmd", command,
        "--cwd", SNAPSHOT, "--signature", SIGNATURE, "--project", "sensing-compressibility", "--cpu", "1", "--ram-mb", "4096", "--vram", "0",
        "--max-auto-retry", "0", "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none",
        "--allow-cpu-training", "--cpu-training-justification", "CPU-only existing package identity and native-import software check; no installation, training, archives or scientific-cache read.", "--allowed-node", "node002"]
    return dict(signature=SIGNATURE, command=command, argv=argv, allowed_nodes=["node002"], output=OUTPUT, cpu=1, ram_mib=4096, result_sync=False)


def retained(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 8192:
        raise RuntimeError("selected new software-check request incomplete; no later request/reconnect/replay")
    return json.loads(reply.stdout)


def prepare():
    unattempted(); definition()
    names = [worker.WORKER_NAME, NAME + ".json"]; members = []
    for name in names:
        path = LOCAL / ("configs" if name.endswith(".json") else "scripts/revision") / name
        body = path.read_bytes()
        if name.endswith(".py"): ast.parse(body, feature_version=(3, 10))
        members.append(dict(name=name, bytes=len(body), body_b64=base64.b64encode(body).decode("ascii")))
    wire = json.dumps(members).encode("ascii")
    if len(wire) > 65536: raise RuntimeError("new two-member software source wire exceeds64KiB")
    inventory = [{key: row[key] for key in ("name", "bytes")} for row in members]
    save("preparation_intent", dict(state="NEW_EXISTING_PREFIX_CHECK_PREPARATION_CONSUMED_BEFORE_SESSION", members=inventory,
        old_task_id="t21103", existing_prefix_reinstalled=False, archive_stats_or_cache_read=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.shared.KeyObservationSession(keys) as session:
        command = access.python_command(INSTALL, SNAPSHOT, json.dumps(names))
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.shared.transport.Result(access.shared.transport.channel_text(stdout.read(8193), "new software source stdout"),
            access.shared.transport.channel_text(stderr.read(8193), "new software source stderr"), stdout.channel.recv_exit_status())
        installed = retained("installation", reply, session.selected_gateway)
        if installed != dict(state="NEW_EXISTING_READER_CHECK_TWO_MEMBERS_INSTALLED_ONLY", members=inventory, first_copy_bytes_compared=True, existing_prefix_modified=False):
            raise RuntimeError("new software-check first source installation differs")
        facts = retained("visibility_node002", session.node("node002", access.python_command(NODE, SNAPSHOT,
            worker.TOOL.as_posix(), PYTHON, json.dumps(inventory)), timeout=35), session.selected_gateway)
        if ((facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid"), facts.get("archive_stat_or_cache_read"), facts.get("existing_prefix_modified")) != (
                "EXISTING_READER_NODE002_SOURCE_DEPENDENCIES_VISIBLE_ONLY", "node002", 1004, 1008, False, False)
                or facts.get("ready_at_capture") is not True):
            raise RuntimeError("new software-check using-node visibility/resource prerequisite held")
    report = dict(state="NEW_EXISTING_READER_SOFTWARE_CHECK_PREPARED_NOT_SUBMITTED", task=description(), members=inventory,
        old_task_preserved="t21103", existing_prefix_reinstalled=False, scientific_or_software_acceptance=False)
    save("prepared", report); return report


def submit():
    unattempted(); definition(); prepared = load("prepared"); item = description()
    if prepared.get("state") != "NEW_EXISTING_READER_SOFTWARE_CHECK_PREPARED_NOT_SUBMITTED" or prepared.get("task") != item:
        raise RuntimeError("actual new prepared software-check command required")
    save("submission_intent", dict(item, state="SOLE_NEW_EXISTING_READER_SOFTWARE_CHECK_CONSUMED_BEFORE_CLI"))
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
        raise RuntimeError("new software-check CLI launch/capture uncertain; no replay") from exc
    save("submit_result", result)
    ids = re.findall(r"submitted (t\d+)", result["stdout"], re.IGNORECASE)
    if uncertain or code or result["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1:
        raise RuntimeError("new sole software-check CLI outcome unconfirmed; no replay")
    actual = records.exact_queue_records(ids)[ids[0]]
    if (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"), actual.get("ram_mb"), actual.get("allowed_nodes"), actual.get("max_auto_retry")) != (
            SIGNATURE, item["command"], SNAPSHOT, 1, 4096, ["node002"], 0):
        raise RuntimeError("actual new software-check queue identity/resources differ")
    report = dict(item, state="NEW_EXISTING_READER_SOFTWARE_CHECK_SUBMITTED_NOT_ACCEPTED", task_id=ids[0], scientific_acceptance=False)
    save("submission_receipt", report); return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit")); args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError("canonical project cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_NEW_EXISTING_READER_CHECK_NO_LATER_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.shared.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
