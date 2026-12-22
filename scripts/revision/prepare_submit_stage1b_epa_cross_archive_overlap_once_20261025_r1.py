"""New two-parameter EPA overlap preparation and sole Scheduleurm dispatch."""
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
import prepare_submit_stage1b_epa_source_semantics_once_20261022_r1 as prior
import stage1b_epa_cross_archive_stream_overlap_20261025_r1 as worker

access, records = prior.access, prior.records
LOCAL, ROOT = prior.LOCAL, worker.ROOT.as_posix()
NAME = worker.NAME
BASE = LOCAL / ("logs/" + NAME + ".dispatch")
SNAPSHOT = ROOT + "/code_snapshots/" + NAME
ORIGINAL_SOURCE = ROOT + "/code_snapshots/" + worker.ORIGINAL_NAME + "/" + worker.ORIGINAL_NAME + ".py"
NODES = prior.NODES  # node001 remains excluded; no inherited UNKNOWN is promoted.
PREFIX = "sensing-compressibility/epa-cross-archive-overlap-20261025-r1/"
MAIN = "logs/stage1b_epa_source_semantics_main_diagnostic_acceptance_20261025_r1.json"
INDEPENDENT = "logs/stage1b_epa_training_source_semantics_independent_diagnostic_acceptance_20261025_r1.json"
INSTALL = r'''
import base64,json,os,pathlib,socket,sys
snapshot,root,name=sys.argv[1:4];snapshot=pathlib.Path(snapshot);root=pathlib.Path(root);wire=sys.stdin.buffer.read(32769)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('new overlap install identity differs')
if len(wire)>32768:raise RuntimeError('new overlap source wire exceeds32KiB')
member=json.loads(wire)
if member['name']!=name+'.py' or snapshot.exists() or any((root/('data/'+name+'__'+p)).exists() for p in ('88101','88502')):raise RuntimeError('new overlap identity occupied')
body=base64.b64decode(member['body_b64'],validate=True)
if len(body)!=member['bytes']:raise RuntimeError('new overlap source length differs')
snapshot.mkdir();path=snapshot/member['name']
with path.open('xb') as stream:stream.write(body)
if path.read_bytes()!=body:raise RuntimeError('new overlap first source copy differs')
print(json.dumps(dict(state='NEW_EPA_OVERLAP_SOURCE_INSTALLED_ONLY',name=member['name'],bytes=len(body),first_copy_bytes_compared=True)))
'''
NODE = r'''
import json,os,pathlib,socket,sys
node,source,size,original,python=sys.argv[1:6];items=json.loads(sys.argv[6])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new overlap node/account differs')
for path,wanted in ((source,int(size)),(original,12094)):
    candidate=pathlib.Path(path)
    if not candidate.is_file() or candidate.stat().st_size!=wanted:raise RuntimeError('new/previous installed source unavailable')
if not pathlib.Path(python).is_file() or any(not pathlib.Path(row['path']).is_file() or pathlib.Path(row['path']).stat().st_size!=row['bytes'] for row in items):raise RuntimeError('overlap runtime or original8ZIP visibility differs')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='NEW_EPA_OVERLAP_VISIBILITY_RESOURCES_ONLY',node=node,uid=1004,gid=1008,
    inputs_and_original_worker_visible=True,mem_available_kib=memory,affinity_logical_cpus=affinity,
    ready_at_capture=memory>=4194304 and affinity>=1,source_contents_or_observations_read=False)))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def load(label):
    return json.loads(Path(str(BASE) + "." + label + ".json").read_text(encoding="utf-8"))


def bound_sources():
    main = json.loads((LOCAL / MAIN).read_text(encoding="utf-8"))
    independent = json.loads((LOCAL / INDEPENDENT).read_text(encoding="utf-8"))
    expected_ids = ["t" + str(number) for number in range(19674, 19682)]
    if (main.get("state") != "ACCEPTED_EIGHT_SOURCE_DIAGNOSTICS_ONLY" or main.get("main") != "PASS"
            or main.get("tasks") != expected_ids or main.get("all_eight_original_exits_and_tokens") != "MATCHED_ZERO"
            or independent.get("state") != "PASS_EIGHT_SOURCE_SEMANTICS_DIAGNOSTICS_ONLY"
            or independent.get("task_ids") != expected_ids):
        raise RuntimeError("actual main/independent eight-source diagnostic acceptance required")
    return [worker.original.input_spec(f"{parameter}_{year}") for parameter in worker.PARAMETERS for year in worker.YEARS]


def unattempted():
    if any(Path(str(BASE) + "." + key + "_intent.json").exists() for key in worker.PARAMETERS):
        raise RuntimeError("new overlap actual opportunity consumed; no replay")
    def matches(row):
        return (row.get("signature") or "").startswith(PREFIX) or SNAPSHOT + "/" + NAME + ".py" in (row.get("cmd") or "")
    if any(matches(row) for row in records.queue_tasks()):
        raise RuntimeError("new overlap current task identity exists")
    with (records.STATE / "queue_archive.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            if (PREFIX in line or NAME in line) and matches(json.loads(line)):
                raise RuntimeError("new overlap archived task identity exists")


def description(parameter, nodes):
    command = shlex.join(["timeout", str(worker.TIMEOUT_SECONDS) + "s", "env", "PYTHONDONTWRITEBYTECODE=1", "OMP_NUM_THREADS=1",
        "OPENBLAS_NUM_THREADS=1", "MKL_NUM_THREADS=1", worker.original.PYTHON.as_posix(), "-B",
        SNAPSHOT + "/" + NAME + ".py", "--parameter", parameter, "--write"])
    argv = [records.CLI, "submit", "--description", "EPA cross-archive stream overlap " + parameter, "--cmd", command,
        "--cwd", ROOT, "--signature", PREFIX + parameter, "--project", "sensing-compressibility", "--cpu", "1",
        "--ram-mb", str(worker.RAM_MIB), "--vram", "0", "--max-auto-retry", "0", "--protect-from-auto-eviction",
        "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none", "--allow-cpu-training",
        "--cpu-training-justification", "CPU-only fixed training-ZIP cross-archive source diagnostic; no model training."]
    for node in nodes:
        argv += ["--allowed-node", node]
    return dict(key=parameter, command=command, argv=argv, signature=PREFIX + parameter,
        allowed_nodes=list(nodes), output=ROOT + "/data/" + NAME + "__" + parameter,
        cpu=1, ram_mib=worker.RAM_MIB, result_sync=False)


def retained(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 16384:
        raise RuntimeError("new overlap selected request incomplete; no later request or replay")
    return json.loads(reply.stdout)


def prepare():
    unattempted(); inputs = bound_sources()
    if Path(str(BASE) + ".preparation_intent.json").exists():
        raise RuntimeError("new overlap preparation consumed; no replay")
    source = (LOCAL / "scripts/revision" / (NAME + ".py")).read_bytes(); ast.parse(source, feature_version=(3, 10))
    member = dict(name=NAME + ".py", bytes=len(source), body_b64=base64.b64encode(source).decode())
    if len(json.dumps(member).encode()) > 32768:
        raise RuntimeError("new overlap source exceeds32KiB wire")
    save("preparation_intent", dict(state="CONSUMED_BEFORE_SESSION", inputs=inputs, source_bytes=len(source),
        main_acceptance=MAIN, independent_acceptance=INDEPENDENT, original_worker_reinstalled=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    ready = []
    with access.KeyObservationSession(keys) as session:
        command = access.transport.python_command(INSTALL, SNAPSHOT, ROOT, NAME, environment={"PYTHONDONTWRITEBYTECODE": "1"})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(json.dumps(member).encode()); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(16385), "new overlap install stdout"),
            access.transport.channel_text(stderr.read(16385), "new overlap install stderr"), stdout.channel.recv_exit_status())
        if retained("installation", reply, session.selected_gateway) != dict(state="NEW_EPA_OVERLAP_SOURCE_INSTALLED_ONLY",
                name=NAME + ".py", bytes=len(source), first_copy_bytes_compared=True):
            raise RuntimeError("new overlap source installation unconfirmed")
        for node in NODES:
            command = access.transport.python_command(NODE, node, SNAPSHOT + "/" + NAME + ".py", str(len(source)),
                ORIGINAL_SOURCE, worker.original.PYTHON.as_posix(), json.dumps(inputs), environment={"PYTHONDONTWRITEBYTECODE": "1"})
            facts = retained("prepared_" + node, session.node(node, command, timeout=35), session.selected_gateway)
            if (facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid"), facts.get("inputs_and_original_worker_visible")) != (
                    "NEW_EPA_OVERLAP_VISIBILITY_RESOURCES_ONLY", node, 1004, 1008, True):
                raise RuntimeError("new overlap node identity/scope differs")
            if facts["ready_at_capture"]:
                ready.append(node)
    if not ready:
        raise RuntimeError("no currently measured source-visible overlap node has4GiB")
    report = dict(state="TWO_EPA_OVERLAP_DIAGNOSTICS_PREPARED_NOT_SUBMITTED", allowed_nodes=ready,
        tasks=[description(parameter, ready) for parameter in worker.PARAMETERS], capacity_reserved=False, scientific_acceptance=False)
    save("prepared", report); return report


def submit():
    unattempted(); bound_sources(); prepared = load("prepared"); nodes = prepared["allowed_nodes"]
    if (prepared.get("state") != "TWO_EPA_OVERLAP_DIAGNOSTICS_PREPARED_NOT_SUBMITTED" or not nodes
            or len(nodes) != len(set(nodes)) or any(node not in NODES for node in nodes)
            or prepared["tasks"] != [description(parameter, nodes) for parameter in worker.PARAMETERS]):
        raise RuntimeError("two exact prepared overlap commands required")
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    receipts = []
    for item in prepared["tasks"]:
        key = item["key"]; save(key + "_intent", dict(item, state="SOLE_NEW_OVERLAP_CONSUMED_BEFORE_CLI"))
        paths = [Path(str(BASE) + "." + key + "_" + suffix + ".txt") for suffix in ("stdout", "stderr")]
        with paths[0].open("x", encoding="utf-8") as out, paths[1].open("x", encoding="utf-8") as err:
            process = subprocess.Popen(item["argv"], cwd=LOCAL, env=environment, stdout=out, stderr=err,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            try:
                code = process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                process.kill(); save(key + "_result", dict(uncertain=True, stdout_path=str(paths[0]), stderr_path=str(paths[1])))
                raise RuntimeError("new overlap CLI uncertain; no later task or replay")
        bodies = []
        for path in paths:
            with path.open("rb") as stream:
                bodies.append(stream.read(65537))
        result = dict(returncode=code, stdout=bodies[0].decode(), stderr=bodies[1].decode()); save(key + "_result", result)
        ids = re.findall(r"submitted (t\d+)", result["stdout"], re.IGNORECASE)
        if code or result["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1:
            raise RuntimeError("new overlap CLI unconfirmed; stop without replay")
        actual = records.exact_queue_records(ids)[ids[0]]
        if (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"), actual.get("ram_mb"), actual.get("allowed_nodes"), actual.get("max_auto_retry")) != (
                item["signature"], item["command"], ROOT, 1, worker.RAM_MIB, nodes, 0):
            raise RuntimeError("new overlap scheduler identity/resources differ")
        receipt = dict(item, state="NEW_EPA_OVERLAP_DIAGNOSTIC_SUBMITTED_ONLY", task_id=ids[0], scientific_acceptance=False)
        save(key + "_receipt", receipt); receipts.append(receipt)
    if len({row["task_id"] for row in receipts}) != 2:
        raise RuntimeError("overlap task IDs are not unique")
    save("receipts", receipts)
    return dict(state="TWO_EPA_OVERLAP_DIAGNOSTICS_SUBMITTED_ONLY", tasks=[row["task_id"] for row in receipts], scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit"))
    args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_EPA_OVERLAP_NO_LATER_REMOTE_OR_QUEUE_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
