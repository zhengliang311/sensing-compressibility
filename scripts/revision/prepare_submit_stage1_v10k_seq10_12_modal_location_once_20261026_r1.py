"""Install two fixed modal-location bindings, then submit each diagnostic once."""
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
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access
import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as records
import stage1_v10k_seq10_12_modal_location_diagnostic_20261026_r1 as worker

LOCAL = Path(__file__).resolve().parents[2]
NAME, ROOT, PYTHON, SNAPSHOT = worker.NAME, str(worker.ROOT), str(worker.PYTHON), str(worker.SNAPSHOT)
CONFIG = LOCAL / ("configs/" + NAME + ".json")
BASE = LOCAL / ("logs/" + NAME + ".dispatch")
NAMES, NODES = (NAME + ".py", NAME + ".json"), worker.NODES
PREFIX = "sensing-compressibility/v10k-seq10-12-modal-location-20261026-r1/seq"
ENV = dict(PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", CUDA_VISIBLE_DEVICES="-1")

INSTALL = r'''
import base64,json,os,pathlib,socket,sys
snapshot=pathlib.Path(sys.argv[1]);names=json.loads(sys.argv[2]);outputs=json.loads(sys.argv[3]);wire=sys.stdin.buffer.read(65537)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('new two-modal install identity differs')
if len(wire)>65536 or snapshot.exists() or any(pathlib.Path(p).exists() for p in outputs):raise RuntimeError('new two-modal source/output occupied or oversized')
members=json.loads(wire)
if [row['name'] for row in members]!=names:raise RuntimeError('exact new worker/binding required')
snapshot.mkdir();installed=[]
for row in members:
    body=base64.b64decode(row['body_b64'],validate=True)
    if len(body)!=row['bytes']:raise RuntimeError('new source length differs')
    path=snapshot/row['name']
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('new first source copy differs')
    installed.append(dict(name=row['name'],bytes=len(body)))
print(json.dumps(dict(state='NEW_TWO_MODAL_LOCATION_WORKER_BINDING_INSTALLED_ONLY',members=installed,first_copy_bytes_compared=True,scientific_execution=False)))
'''

NODE = r'''
import json,os,pathlib,socket,sys,time
node,snapshot,python=sys.argv[1:4];snapshot=pathlib.Path(snapshot);members=json.loads(sys.argv[4]);common=json.loads(sys.argv[5]);cases=json.loads(sys.argv[6])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new two-modal using-node identity differs')
def metadata(record):
    path=pathlib.Path(record['path'])
    if not path.is_file() or not os.access(path,os.R_OK):return dict(path=record['path'],ready=False,reason='absent_or_unreadable')
    size=path.stat().st_size
    good=0<size<=record['max_bytes'] and ('existing_observed_size' not in record or size==record['existing_observed_size'])
    return dict(path=record['path'],bytes=size,ready=good,reason=None if good else 'size_differs')
source_visible=all((snapshot/row['name']).is_file() and (snapshot/row['name']).stat().st_size==row['bytes'] for row in members)
runtime=pathlib.Path(python);numpy_init=runtime.parent.parent/'lib/python3.10/site-packages/numpy/__init__.py'
runtime_visible=all(p.is_file() and os.access(p,os.R_OK) for p in (runtime,numpy_init)) and os.access(runtime,os.X_OK)
shared={key:metadata(row) for key,row in common.items()}
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0));result={}
for sequence,row in cases.items():
    observed={key:metadata(item) for key,item in row['files'].items()};occupied=pathlib.Path(row['output']).exists()
    ready=source_visible and runtime_visible and all(p['ready'] for p in shared.values()) and all(p['ready'] for p in observed.values()) and not occupied and memory>=1048576 and affinity>=1
    result[sequence]=dict(files=observed,output_occupied=occupied,ready_at_capture=ready)
print(json.dumps(dict(state='NEW_TWO_MODAL_LOCATION_SOURCE_SCALAR_VISIBILITY_ONLY',node=node,uid=1004,gid=1008,source_visible=source_visible,runtime_visible=runtime_visible,
    common=shared,cases=result,mem_available_kib=memory,affinity_cpu_count=affinity,captured_epoch=time.time(),capacity_reserved=False,
    arrays_read=False,runtime_import_repeated=False,hashes_computed=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def definition():
    binding = json.loads(CONFIG.read_text(encoding="utf-8"))
    original_binding = json.loads((LOCAL / binding["original_source_binding"]).read_text(encoding="utf-8"))
    main = json.loads((LOCAL / binding["main_hold_record"]).read_text(encoding="utf-8"))
    independent = json.loads((LOCAL / binding["independent_hold_record"]).read_text(encoding="utf-8"))
    if ((binding.get("schema"), binding.get("root")) != (NAME, ROOT) or set(binding["cases"]) != {"10", "12"}
            or binding["common_identity"] != original_binding["common_identity"] or binding["runtime"] != original_binding["runtime"]
            or binding["helpers"] != original_binding["helpers"]
            or binding["rules"] != dict(modal_atol=1e-6, spectral_atol_unchanged=1e-8, boundary_exclusion_unchanged=1e-8,
                residual_gate_unchanged_not_recomputed=1e-7)):
        raise RuntimeError("exact two original modal holds/settings required")
    for sequence, target in worker.TARGETS.items():
        key = str(sequence); row = binding["cases"][key]; previous = original_binding["cases"][key]
        held_main = main["pairs"][key]
        held_independent = [p for p in independent["pairs"] if p["sequence"] == sequence]
        if (row["accepted_left"] != previous["accepted_left"] or row["parent_interval"] != previous["parent_interval"] or row["files"] != previous["files"]
                or held_main.get("task") != target["comparison_task"] or held_main.get("disposition") != "ADVERSE_MODAL_COMPARISON_HOLD_RIGHT"
                or len(held_independent) != 1 or held_independent[0].get("task_id") != target["comparison_task"]
                or held_independent[0].get("disposition") != "ADVERSE_MODAL_DISAGREEMENT_HOLD"):
            raise RuntimeError("actual retained modal-comparison hold and exact scalar files required")
        wanted = dict(task_id=target["comparison_task"], comparison_passed=False,
            main_disposition=held_main["disposition"], independent_disposition=held_independent[0]["disposition"],
            recorded_modal_max=target["recorded_modal_max"],
            original_complete_local="logs/stage1_v10k_five_parent_scalar_t19720_24_originals_20261025_r1/seq" + key + ".complete.json",
            original_complete_remote=ROOT + "/logs/stage1_v10k_five_parent_scalar_comparisons_20261025_r1__seq" + key + "/complete.json")
        if (row["original_comparison"] != wanted or held_main["modal_max_abs"] != wanted["recorded_modal_max"]
                or held_independent[0]["modal_max_abs"] != wanted["recorded_modal_max"]):
            raise RuntimeError("specific original adverse comparison differs")
    return binding


def unattempted(sequence):
    signature = PREFIX + str(sequence)
    if Path(str(BASE) + ".seq" + str(sequence) + "_intent.json").exists():
        raise RuntimeError("new modal diagnostic actual intent consumed; no replay")
    rows = records.queue_tasks()
    if any(row.get("signature") == signature or (SNAPSHOT + "/" + NAMES[0] in (row.get("cmd") or "") and "--sequence " + str(sequence) + " " in (row.get("cmd") or "")) for row in rows):
        raise RuntimeError("new modal diagnostic current identity exists")
    with (records.STATE / "queue_archive.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            if signature in line:
                raise RuntimeError("new modal diagnostic archived identity exists")
    return [dict(task_id=row.get("id"), status=row.get("status"), node=row.get("node"), cpu_cores=row.get("cpu_cores"), ram_mb=row.get("ram_mb"))
        for row in rows if row.get("status") not in ("done", "failed", "cancelled")]


def task(sequence, nodes):
    command = shlex.join(["timeout", "300s", "env", *[key + "=" + value for key, value in ENV.items()], PYTHON, "-B", SNAPSHOT + "/" + NAMES[0], "--sequence", str(sequence), "--write"])
    argv = [records.CLI, "submit", "--description", "V10k seq" + str(sequence) + " retained modal mismatch signed-location diagnostic", "--cmd", command,
        "--cwd", ROOT, "--signature", PREFIX + str(sequence), "--project", "sensing-compressibility", "--cpu", "1", "--ram-mb", "1024", "--vram", "0",
        "--max-auto-retry", "0", "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none", "--allow-cpu-training",
        "--cpu-training-justification", "CPU-only signed modal-difference locations and neighboring scalar gaps; no training, eigensolve or residual validator."]
    for node in nodes:
        argv += ["--allowed-node", node]
    return dict(sequence=sequence, signature=PREFIX + str(sequence), command=command, argv=argv, allowed_nodes=list(nodes), output=str(worker.output(sequence)),
        cpu_cores=1, ram_mib=1024, max_auto_retry=0, result_sync=False)


def retained(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("selected two-modal request failed/incomplete; no later action or replay")
    return json.loads(reply.stdout)


def prepare():
    binding = definition()
    for sequence in worker.TARGETS:
        unattempted(sequence)
    members = []
    for name in NAMES:
        source = LOCAL / ("configs" if name.endswith(".json") else "scripts/revision") / name
        body = source.read_bytes()
        if name.endswith(".py"):
            ast.parse(body, feature_version=(3, 10))
        members.append(dict(name=name, bytes=len(body), body_b64=base64.b64encode(body).decode("ascii")))
    wire = json.dumps(members).encode("ascii")
    if len(wire) > 65536:
        raise RuntimeError("new two-member source wire exceeds64KiB")
    inventory = [dict(name=row["name"], bytes=row["bytes"]) for row in members]
    cases = {key: dict(files=row["files"], output=str(worker.output(int(key)))) for key, row in binding["cases"].items()}
    common = dict(comparator=dict(path=str(worker.ORIGINAL), max_bytes=65536), tree=dict(path=str(worker.TREE), max_bytes=65536, existing_observed_size=18217))
    save("preparation_intent", dict(state="CONSUMED_BEFORE_SESSION", binding=binding, members=inventory, excluded_unknown_nodes=["node001", "node004", "node005"], scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    ready = {key: [] for key in cases}
    with access.KeyObservationSession(keys) as session:
        command = access.transport.python_command(INSTALL, SNAPSHOT, json.dumps(NAMES), json.dumps([row["output"] for row in cases.values()]), environment={"PYTHONDONTWRITEBYTECODE": "1"})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), "two-modal install stdout"), access.transport.channel_text(stderr.read(65537), "two-modal install stderr"), stdout.channel.recv_exit_status())
        installed = retained("installation_result", reply, session.selected_gateway)
        if installed != dict(state="NEW_TWO_MODAL_LOCATION_WORKER_BINDING_INSTALLED_ONLY", members=inventory, first_copy_bytes_compared=True, scientific_execution=False):
            raise RuntimeError("new source installation unconfirmed")
        for node in NODES:
            command = access.transport.python_command(NODE, node, SNAPSHOT, PYTHON, json.dumps(inventory), json.dumps(common), json.dumps(cases), environment={"PYTHONDONTWRITEBYTECODE": "1"})
            facts = retained("visibility_" + node, session.node(node, command, timeout=35), session.selected_gateway)
            if ((facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid")) != ("NEW_TWO_MODAL_LOCATION_SOURCE_SCALAR_VISIBILITY_ONLY", node, 1004, 1008)
                    or set(facts["cases"]) != set(cases) or any(facts.get(key) is not False for key in ("arrays_read", "runtime_import_repeated", "hashes_computed", "scientific_execution"))):
                raise RuntimeError("new diagnostic source/scalar visibility scope differs")
            for key in cases:
                if facts["cases"][key]["ready_at_capture"]:
                    ready[key].append(node)
    tasks = [task(sequence, ready[str(sequence)]) for sequence in worker.TARGETS if ready[str(sequence)]]
    prepared = dict(state="TWO_MODAL_LOCATION_DIAGNOSTICS_PREPARED_NOT_SUBMITTED", binding=binding, members=inventory, tasks=tasks,
        held_sequences=[sequence for sequence in worker.TARGETS if not ready[str(sequence)]], capacity_reserved=False, scientific_execution=False)
    save("prepared", prepared); return prepared


def submit():
    binding = definition(); prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8"))
    if prepared.get("state") != "TWO_MODAL_LOCATION_DIAGNOSTICS_PREPARED_NOT_SUBMITTED" or prepared.get("binding") != binding or not prepared.get("tasks"):
        raise RuntimeError("actual source-bound preparation with at least one eligible pair required")
    tasks = prepared["tasks"]
    if len({item["sequence"] for item in tasks}) != len(tasks):
        raise RuntimeError("duplicate new modal diagnostic coordinate")
    for item in tasks:
        sequence, nodes = item["sequence"], item["allowed_nodes"]
        if sequence not in worker.TARGETS or not nodes or len(set(nodes)) != len(nodes) or any(node not in NODES for node in nodes) or item != task(sequence, nodes):
            raise RuntimeError("exact prepared independent comparison task required")
        unattempted(sequence)
    receipts = []
    for item in tasks:
        sequence = item["sequence"]; label = "seq" + str(sequence)
        account = unattempted(sequence)
        save(label + "_intent", dict(item, state="CONSUMED_BEFORE_SOLE_CLI", current_scheduler_account=account))
        environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
        for name in access.PASSWORD_ENVIRONMENTS:
            environment.pop(name, None)
        paths = [Path(str(BASE) + "." + label + "_" + name + ".txt") for name in ("stdout", "stderr")]
        with paths[0].open("x", encoding="utf-8") as out, paths[1].open("x", encoding="utf-8") as err:
            child = subprocess.Popen(item["argv"], cwd=LOCAL, env=environment, stdout=out, stderr=err, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            try:
                code = child.wait(timeout=60)
            except subprocess.TimeoutExpired:
                child.kill(); save(label + "_result", dict(uncertain=True, stdout_path=str(paths[0]), stderr_path=str(paths[1])))
                raise RuntimeError("new modal diagnostic sole CLI uncertain; no later action or replay")
        bodies = []
        for path in paths:
            with path.open("rb") as stream:
                bodies.append(stream.read(65537))
        result = dict(returncode=code, stdout=bodies[0].decode(), stderr=bodies[1].decode()); save(label + "_result", result)
        ids = re.findall(r"submitted (t\d+)", result["stdout"], re.IGNORECASE)
        if code or result["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1:
            raise RuntimeError("new modal diagnostic queue outcome unconfirmed; no later action or replay")
        actual = records.exact_queue_records(ids)[ids[0]]
        if (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"), actual.get("ram_mb"), actual.get("allowed_nodes"), actual.get("max_auto_retry")) != (item["signature"], item["command"], ROOT, 1, 1024, item["allowed_nodes"], 0):
            raise RuntimeError("actual new modal diagnostic scheduler identity/resource differs")
        receipt = dict(item, task_id=ids[0], state="NEW_MODAL_LOCATION_DIAGNOSTIC_SUBMITTED_NOT_ACCEPTED", scientific_acceptance=False)
        save(label + "_receipt", receipt); receipts.append(receipt)
    save("receipts", receipts); return dict(state="NEW_TWO_MODAL_LOCATION_SUBMISSION_PASS_NOT_SCIENCE", receipts=receipts, held_sequences=prepared["held_sequences"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit")); args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical project cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_TWO_MODAL_LOCATION_NO_LATER_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
