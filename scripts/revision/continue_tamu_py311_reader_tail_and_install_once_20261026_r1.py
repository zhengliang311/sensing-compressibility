"""Same-root Python tail plus eleven first transfers; one original software submit."""
import argparse
import json
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_tamu_py311_reader_offline_once_20261025_r1 as old

access, worker, records = old.access, old.worker, old.records
BASE = access.LOCAL / "logs/tamu_py311_reader_linked_continuation_20261026_r1"
STAT_BASE = access.LOCAL / "logs/tamu_partial_python_target_20261026_r1"
RESUME_BYTES = 5079040
SOURCE_BYTES = 7851

CLAIM_LINK = r'''
import json,os,pathlib,socket,sys
tool=pathlib.Path(sys.argv[1]);expected=json.loads(sys.argv[2]);active=expected['active'];remaining=expected['remaining']
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('linked reader continuation account differs')
with (tool/'accepted_installation.json').open('rb') as stream:body=stream.read(65537)
if len(body)>65536 or json.loads(body)!=expected['manifest']:raise RuntimeError('original same-root installation manifest differs')
with (tool/'transfer_intent.json').open('rb') as stream:body=stream.read(4097)
if len(body)>4096 or json.loads(body)!=dict(state='NEW_READER_TRANSFER_CONSUMED_BEFORE_FIRST_ARCHIVE',package_count=39,package_bytes=103981526):raise RuntimeError('original transfer intent differs')
if any((tool/name).exists() for name in ('TRANSFER_READY.json','local_explicit.txt','reader_prefix','root','pkgs','cache','tmp','install_intent.json','installation_receipt.json','installation_failure.json','native_import_receipt.json','linked_continuation_20261026_r1.intent.json')):raise RuntimeError('same-root continuation/install controls occupied; no replay')
if any(pathlib.Path(row['archive']).exists() for row in remaining):raise RuntimeError('an unattempted archive destination is occupied')
value=dict(state='LINKED_TAIL_AND_ELEVEN_FIRST_TRANSFERS_CONSUMED',active=active,offset=5079040,remaining_count=len(remaining),settled27_revisited=False)
with (tool/'linked_continuation_20261026_r1.intent.json').open('x') as stream:json.dump(value,stream,sort_keys=True)
print(json.dumps(value,sort_keys=True))
'''

NODE = r'''
import json,os,pathlib,shutil,socket,sys
node,tool,source,python,installer=sys.argv[1:6];tool=pathlib.Path(tool)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('linked reader using-node identity differs')
if (not pathlib.Path(source).is_file() or pathlib.Path(source).stat().st_size!=7851
 or not pathlib.Path(python).is_file() or not pathlib.Path(installer).is_file() or not os.access(installer,os.X_OK)
 or not (tool/'archives').is_dir() or not (tool/'accepted_installation.json').is_file()
 or not (tool/'TRANSFER_READY.json').is_file() or not (tool/'local_explicit.txt').is_file()
 or any((tool/name).exists() for name in ('reader_prefix','root','pkgs','cache','tmp','install_intent.json'))):raise RuntimeError('linked reader required using-node paths/output occupancy differ')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'));cpus=len(os.sched_getaffinity(0));free=shutil.disk_usage(tool).free
print(json.dumps(dict(state='LINKED_READER_USING_NODE_VISIBLE_ONLY',node=node,uid=1004,gid=1008,mem_available_kib=memory,affinity_logical_cpus=cpus,free_bytes=free,ready_at_capture=memory>=4194304 and cpus>=1 and free>=2147483648,archive_bodies_read=False,completed_archives_restatted=False),sort_keys=True))
'''

NATIVE = r'''
import json,os,pathlib,re,resource,socket,sys
tool=pathlib.Path(sys.argv[1]);prefix=tool/'reader_prefix';node=socket.gethostname().split('.',1)[0]
task=os.environ.get('SCHEDULEURM_TASK_ID','');token=os.environ.get('SCHEDULEURM_LAUNCH_TOKEN','')
if node not in ('node002','node003','node004','node005','node006') or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r't\d+',task) or not token:raise RuntimeError('native reader requires the original software task context')
resource.setrlimit(resource.RLIMIT_AS,(4294967296,4294967296))
if pathlib.Path(sys.executable).resolve()!=(prefix/'bin/python').resolve() or pathlib.Path(sys.prefix).resolve()!=prefix.resolve():raise RuntimeError('native reader independent prefix differs')
import numpy,pandas,scipy
versions=dict(python=sys.version.split()[0],numpy=numpy.__version__,pandas=pandas.__version__,scipy=scipy.__version__)
if versions!=dict(python='3.11.15',numpy='2.4.4',pandas='3.0.2',scipy='1.17.1'):raise RuntimeError('actual reader native versions differ')
paths={name:str(pathlib.Path(module.__file__).resolve()) for name,module in [('numpy',numpy),('pandas',pandas),('scipy',scipy)]}
if any(not pathlib.Path(path).is_relative_to(prefix.resolve()) for path in paths.values()):raise RuntimeError('reader imports escaped independent prefix')
value=dict(state='TAMU_READER_NATIVE_IMPORTS_SOFTWARE_ONLY',task_id=task,launch_token=token,node=node,uid=1004,gid=1008,prefix=str(prefix),versions=versions,module_paths=paths,complete_cache_read=False,scientific_execution=False,old_numerical_environment_modified=False)
with (tool/'native_import_receipt.json').open('x') as stream:json.dump(value,stream,sort_keys=True)
print(json.dumps(value,sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def load(label):
    return json.loads(Path(str(BASE) + "." + label + ".json").read_text(encoding="utf-8"))


def binding():
    manifest = old.bound_manifest(); packages = manifest["packages"]
    relay = old.load("relay_result"); intent = old.load("preparation_intent"); claim = old.load("claim")
    observed = json.loads(Path(str(STAT_BASE) + ".report.json").read_text(encoding="utf-8"))
    result = json.loads(Path(str(STAT_BASE) + ".result.json").read_text(encoding="utf-8"))
    independent = json.loads((access.LOCAL / "logs/tamu_partial_python_target_independent_qualification_20261026_r1.json").read_text(encoding="utf-8"))
    actual = observed.get("target", {})
    expected_completed = [dict(name=row["name"], source=row["server_path"], destination=row["archive"], bytes=row["bytes"]) for row in packages[:27]]
    active = packages[27]; remaining = packages[28:]
    if (len(remaining), active["name"], active["bytes"], relay.get("state"), relay.get("completed"), relay.get("later_request_or_cleanup")) != (
            11, "python", 30812346, "HOLD_NEW_READER_RELAY_PARTIAL_OR_UNCERTAIN_NO_REPLAY", expected_completed, False):
        raise RuntimeError("original27 completions and active-plus-eleven lineage differ")
    if relay.get("active") != dict(name=active["name"], source=active["server_path"], destination=active["archive"], expected_bytes=active["bytes"]):
        raise RuntimeError("original unique source-to-active-destination binding differs")
    if (intent.get("tool"), intent.get("source_bytes"), claim.get("returncode"), claim.get("stderr")) != (old.TOOL, SOURCE_BYTES, 0, ""):
        raise RuntimeError("original installed7851-byte worker claim required")
    if json.loads(claim["stdout"]) != dict(state="NEW_READER_TRANSFER_TARGET_CLAIMED_ONLY", tool=old.TOOL,
            source_bytes=SOURCE_BYTES, first_source_copy_bytes_compared=True, archives_transferred=False):
        raise RuntimeError("original first installed worker claim binding differs")
    if independent.get("state") != "PASS_FIRST_ACTIVE_PYTHON_DESTINATION_METADATA_ONLY":
        raise RuntimeError("independent new active-target stat qualification required")
    if (observed.get("state"), observed.get("host"), observed.get("uid"), observed.get("gid"), actual,
            result.get("selected_gateway"), result.get("returncode"), result.get("stderr")) != (
            "TAMU_ACTIVE_PYTHON_TARGET_METADATA_OBSERVED_ONLY", "zndx", 1004, 1008,
            dict(path=active["archive"], exists=True, kind="regular_file", bytes=RESUME_BYTES), "GPU2", 0, ""):
        raise RuntimeError("new actual5079040-byte active destination observation required")
    return dict(manifest=manifest, active=active, remaining=remaining)


def retained(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 8192:
        raise RuntimeError("selected linked reader request incomplete; no later request/reconnect/replay")
    return json.loads(reply.stdout)


def relay(session, rows):
    completed, active, copied = [], None, 0
    try:
        with session.gateway.open_sftp() as origin, session.hpc.open_sftp() as destination:
            origin.get_channel().settimeout(120); destination.get_channel().settimeout(120)
            for index, row in enumerate(rows):
                offset = RESUME_BYTES if index == 0 else 0
                active = dict(name=row["name"], source=row["server_path"], destination=row["archive"], expected_bytes=row["bytes"], offset=offset); copied = 0
                if origin.stat(row["server_path"]).st_size != row["bytes"]:
                    raise RuntimeError("original unsettled source archive size differs")
                if offset:
                    facts = destination.stat(row["archive"])
                    if not stat.S_ISREG(facts.st_mode) or facts.st_size != offset:
                        raise RuntimeError("observed active prefix kind/size changed; no write")
                with origin.open(row["server_path"], "rb") as inp, destination.open(row["archive"], "r+b" if offset else "wx") as out:
                    if offset: inp.seek(offset); out.seek(offset)
                    while offset + copied < row["bytes"]:
                        chunk = inp.read(min(1048576, row["bytes"] - offset - copied))
                        if not chunk: raise RuntimeError("original unsettled archive ended before fixed size")
                        out.write(chunk); copied += len(chunk)
                    out.flush()
                if origin.stat(row["server_path"]).st_size != row["bytes"] or destination.stat(row["archive"]).st_size != row["bytes"]:
                    raise RuntimeError("unsettled source/destination final size differs")
                completed.append(dict(active, newly_written_bytes=copied)); active = None
    except Exception as exc:
        save("relay_result", dict(state="HOLD_LINKED_READER_TAIL_PARTIAL_OR_UNCERTAIN", completed=completed,
            active=active, active_newly_written_bytes=copied, error_type=type(exc).__name__, error=str(exc)[:1024], later_request_or_cleanup=False))
        raise
    report = dict(state="LINKED_ACTIVE_TAIL_AND_ELEVEN_FIRST_RELAYS_COMPLETED_SIZE_BOUND_ONLY", completed=completed,
        newly_written_bytes=sum(row["newly_written_bytes"] for row in completed), settled27_revisited=False,
        original_active_prefix_overwritten_or_read=False, new_hashes=False, archive_disk_local=False)
    save("relay_result", report); return report


def description(node):
    item = old.description(node)
    native = access.python_command(NATIVE, old.TOOL, python=worker.PREFIX.as_posix() + "/bin/python")
    item["command"] = shlex.join(["timeout", "1800s", "sh", "-c", item["command"] + " && " + native])
    item["argv"][item["argv"].index("--cmd") + 1] = item["command"]
    return item


def prepare():
    old.unattempted(); linked = binding()
    save("preparation_intent", dict(state="LINKED_TAIL_CONTINUATION_CONSUMED_BEFORE_SESSION", tool=old.TOOL,
        actual_active_bytes=RESUME_BYTES, original_source_bytes=SOURCE_BYTES, new_worker_installation=False,
        completed_archives_not_revisited=27, first_transfer_count=11))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    ready = None
    with access.shared.KeyObservationSession(keys) as session:
        if session.selected_gateway != "GPU2":
            raise RuntimeError("original archive source isGPU2; hold before commands on any other gateway")
        claimed = retained("linked_claim", session.login(access.python_command(CLAIM_LINK, old.TOOL,
            json.dumps(linked, sort_keys=True)), timeout=45), session.selected_gateway)
        expected = dict(state="LINKED_TAIL_AND_ELEVEN_FIRST_TRANSFERS_CONSUMED", active=linked["active"],
            offset=RESUME_BYTES, remaining_count=11, settled27_revisited=False)
        if claimed != expected: raise RuntimeError("same-root linked continuation intent differs")
        relay(session, [linked["active"], *linked["remaining"]])
        manifest = linked["manifest"]
        final = retained("transfer_ready", session.login(access.python_command(old.FINALIZE, old.TOOL,
            json.dumps(manifest["packages"]), worker.explicit_text(manifest["packages"])), timeout=45), session.selected_gateway)
        if final != dict(state="NEW_READER_39_ARCHIVES_TRANSFERRED_SIZE_BOUND_ONLY", tool=old.TOOL,
                package_count=39, package_bytes=103981526, local_archive_disk=False, new_hashes=False):
            raise RuntimeError("original same-root explicit transfer-ready publication differs")
        for node in worker.NODES:
            facts = retained("visibility_" + node, session.node(node, access.python_command(NODE, node,
                old.TOOL, old.SOURCE, old.PYTHON, worker.INSTALLER), timeout=35), session.selected_gateway)
            if (facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid"),
                    facts.get("archive_bodies_read"), facts.get("completed_archives_restatted")) != (
                    "LINKED_READER_USING_NODE_VISIBLE_ONLY", node, 1004, 1008, False, False):
                raise RuntimeError("linked reader using-node visibility scope differs")
            if facts["ready_at_capture"]: ready = node; break
    if ready is None: raise RuntimeError("no measured eligible using node ready; installation remains unsubmitted")
    report = dict(state="LINKED_READER_TRANSFERRED_SINGLE_SOFTWARE_TASK_PREPARED_NOT_SUBMITTED", task=description(ready),
        original_submission_identity=old.SIGNATURE, original_worker_reused_bytes=SOURCE_BYTES,
        package_count=39, package_bytes=103981526, installed_or_native_or_cache_accepted=False)
    save("prepared", report); return report


def submit():
    old.unattempted(); prepared = load("prepared"); item = prepared["task"]; nodes = item["allowed_nodes"]
    if (prepared.get("state") != "LINKED_READER_TRANSFERRED_SINGLE_SOFTWARE_TASK_PREPARED_NOT_SUBMITTED"
            or len(nodes) != 1 or nodes[0] not in worker.NODES or item != description(nodes[0])):
        raise RuntimeError("exact linked prepared task under original unattempted submission identity required")
    old.save("submission_intent", dict(item, state="SOLE_ORIGINAL_READER_INSTALL_CONSUMED_FROM_LINKED_PREPARATION",
        linked_prepared_record=str(BASE.relative_to(access.LOCAL)).replace("\\", "/") + ".prepared.json"))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.shared.PASSWORD_ENVIRONMENTS: environment.pop(name, None)
    paths = [Path(str(old.BASE) + ".submit_" + label + ".txt") for label in ("stdout", "stderr")]
    with paths[0].open("x", encoding="utf-8") as out, paths[1].open("x", encoding="utf-8") as err:
        process = subprocess.Popen(item["argv"], cwd=access.LOCAL, env=environment, stdout=out, stderr=err,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        try: code = process.wait(timeout=60)
        except subprocess.TimeoutExpired:
            process.kill(); old.save("submit_result", dict(uncertain=True, stdout_path=str(paths[0]), stderr_path=str(paths[1])))
            raise RuntimeError("original sole reader CLI uncertain; no replay")
    bodies = []
    for path in paths:
        with path.open("rb") as stream: bodies.append(stream.read(65537))
    result = dict(returncode=code, stdout=bodies[0].decode(), stderr=bodies[1].decode()); old.save("submit_result", result)
    ids = re.findall(r"submitted (t\d+)", result["stdout"], re.IGNORECASE)
    if code or result["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1:
        raise RuntimeError("original sole reader CLI unconfirmed; no replay")
    actual = records.exact_queue_records(ids)[ids[0]]
    if (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"), actual.get("ram_mb"), actual.get("allowed_nodes"), actual.get("max_auto_retry")) != (
            old.SIGNATURE, item["command"], old.TOOL, 1, 4096, nodes, 0):
        raise RuntimeError("original reader scheduler identity/resources differ")
    report = dict(item, state="ORIGINAL_READER_INSTALL_PLUS_NATIVE_SOFTWARE_TASK_SUBMITTED_ONLY", task_id=ids[0],
        linked_preparation=str(BASE.relative_to(access.LOCAL)).replace("\\", "/"), native_or_cache_accepted=False)
    old.save("submission_receipt", report); save("submission_receipt", report); return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit"))
    args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != access.LOCAL.resolve(): raise RuntimeError("canonical cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_LINKED_READER_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.shared.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
