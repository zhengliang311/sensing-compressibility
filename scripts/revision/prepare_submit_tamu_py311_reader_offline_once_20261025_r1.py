"""GPU2-only bounded archive relay, then one new offline software task."""
import argparse
import ast
import base64
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import acquire_tamu_py311_reader_archives_once_20261025_r1 as acquisition
import install_tamu_py311_reader_offline_20261025_r1 as worker

access = acquisition.access
records = access.shared.records
LOCAL, PYTHON = access.LOCAL, access.PYTHON
TOOL, NAME = worker.TOOL.as_posix(), worker.NAME
BASE = LOCAL / "logs/tamu_py311_reader_offline_install_20261025_r1.dispatch"
SOURCE = TOOL + "/install_tamu_py311_reader_offline_20261025_r1.py"
SIGNATURE = "sensing-compressibility/tamu-py311-reader-offline-install-20261025-r1"
INSTALLER_REPORT = LOCAL / "logs/tamu_recorded_micromamba_binary_20261025_r1.report.json"
ACQUIRED = LOCAL / "logs/tamu_py311_reader_archives_acquisition_20261025_r1.report.json"

CLAIM = r'''
import base64,json,os,pathlib,socket,sys
tool=pathlib.Path(sys.argv[1]);wire=sys.stdin.buffer.read(65537)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008) or len(wire)>65536:raise RuntimeError('new reader claim identity/wire differs')
value=json.loads(wire);manifest=value['manifest'];member=value['source']
if manifest['tool']!=str(tool) or tool.exists():raise RuntimeError('new reader target occupied; no repeat or alternative root')
body=base64.b64decode(member['body_b64'],validate=True)
if member['name']!='install_tamu_py311_reader_offline_20261025_r1.py' or len(body)!=member['bytes']:raise RuntimeError('new reader source member differs')
tool.parent.mkdir(exist_ok=True);tool.mkdir();(tool/'archives').mkdir()
for name,payload in [('transfer_intent.json',dict(state='NEW_READER_TRANSFER_CONSUMED_BEFORE_FIRST_ARCHIVE',package_count=39,package_bytes=103981526)),('accepted_installation.json',manifest)]:
 with (tool/name).open('x') as stream:json.dump(payload,stream,sort_keys=True);stream.write('\n')
path=tool/member['name']
with path.open('xb') as stream:stream.write(body)
if path.read_bytes()!=body:raise RuntimeError('new reader first worker source copy differs')
print(json.dumps(dict(state='NEW_READER_TRANSFER_TARGET_CLAIMED_ONLY',tool=str(tool),source_bytes=len(body),first_source_copy_bytes_compared=True,archives_transferred=False)))
'''
FINALIZE = r'''
import json,os,pathlib,socket,sys
tool=pathlib.Path(sys.argv[1]);expected=json.loads(sys.argv[2]);text=sys.argv[3]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('new reader transfer finalize account differs')
if len(expected)!=39 or sum(row['bytes'] for row in expected)!=103981526:raise RuntimeError('new reader completed transfer binding differs')
with (tool/'local_explicit.txt').open('x') as stream:stream.write(text)
report=dict(state='NEW_READER_39_ARCHIVES_TRANSFERRED_SIZE_BOUND_ONLY',tool=str(tool),package_count=len(expected),package_bytes=sum(row['bytes'] for row in expected),local_archive_disk=False,new_hashes=False)
with (tool/'TRANSFER_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''
NODE = r'''
import json,os,pathlib,shutil,socket,sys
node,tool,source,size,python,installer=sys.argv[1:7];tool=pathlib.Path(tool);packages=json.loads(sys.argv[7])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new reader actual-node visibility identity differs')
if (not pathlib.Path(source).is_file() or pathlib.Path(source).stat().st_size!=int(size) or not pathlib.Path(python).is_file()
 or not pathlib.Path(installer).is_file() or pathlib.Path(installer).stat().st_size!=18292808 or not os.access(installer,os.X_OK)
 or not (tool/'TRANSFER_READY.json').is_file() or not (tool/'local_explicit.txt').is_file()
 or any(not pathlib.Path(row['archive']).is_file() or pathlib.Path(row['archive']).stat().st_size!=row['bytes'] for row in packages)
 or any((tool/name).exists() for name in ('reader_prefix','root','pkgs','cache','tmp','install_intent.json'))):raise RuntimeError('new reader actual-node transferred inputs/installer/source/output visibility differs')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'));affinity=len(os.sched_getaffinity(0));free=shutil.disk_usage(tool).free
print(json.dumps(dict(state='NEW_READER_ONE_NODE_SOFTWARE_INPUTS_VISIBLE_ONLY',node=node,uid=1004,gid=1008,mem_available_kib=memory,affinity_logical_cpus=affinity,free_bytes=free,ready_at_capture=memory>=4194304 and affinity>=1 and free>=2147483648,archive_bodies_or_scientific_cache_read=False,native_prefix_or_cache_accepted=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def load(label):
    return json.loads(Path(str(BASE) + "." + label + ".json").read_text(encoding="utf-8"))


def bound_manifest():
    plan = acquisition.accepted_plan(); packages = acquisition.checked_packages(plan)
    acquired = acquisition.qualify(json.loads(ACQUIRED.read_text(encoding="utf-8")), packages)
    main = json.loads((LOCAL / "logs/tamu_py311_reader_archives_acquisition_main_qualification_20261025_r1.json").read_text(encoding="utf-8"))
    independent = json.loads((LOCAL / "logs/tamu_py311_reader_archives_acquisition_independent_qualification_20261025_r1.json").read_text(encoding="utf-8"))
    installer = json.loads(INSTALLER_REPORT.read_text(encoding="utf-8"))
    if (main.get("state") != "PASS_NEW_ACQUISITION_ONLY_NOT_ENVIRONMENT_INSTALLATION" or independent.get("state") != "PASS_39_ARCHIVES_ACQUIRED_SIZE_BOUND_ONLY"
            or installer.get("state") != "EXACT_RECORDED_MICROMAMBA_OBSERVED_ONLY" or installer.get("recorded_version_matches") is not True
            or installer.get("path") != worker.INSTALLER or installer.get("bytes") != 18292808):
        raise RuntimeError("actual accepted39 archives and observed generic installer required")
    result = dict(schema=NAME, tool=TOOL, prefix=worker.PREFIX.as_posix(), installer=worker.INSTALLER, packages=[])
    for row in acquired["archives"]:
        filename = PurePosixPath(row["server_path"]).name
        result["packages"].append(dict(row, filename=filename, archive=TOOL + "/archives/" + filename))
    worker.checked_manifest(result)
    return result


def unattempted():
    if Path(str(BASE) + ".submission_intent.json").exists(): raise RuntimeError("new reader sole actual submission consumed; no replay")
    def matches(row): return row.get("signature") == SIGNATURE or SOURCE in (row.get("cmd") or "")
    if any(matches(row) for row in records.queue_tasks()): raise RuntimeError("new reader task already in current queue")
    with (records.STATE / "queue_archive.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            if (SIGNATURE in line or SOURCE in line) and matches(json.loads(line)): raise RuntimeError("new reader task already archived")


def retained(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 8192:
        raise RuntimeError("selected new reader request incomplete; no later request/reconnect/replay")
    return json.loads(reply.stdout)


def relay(session, packages):
    completed, active, copied = [], None, 0
    try:
        with session.gateway.open_sftp() as origin, session.hpc.open_sftp() as destination:
            origin.get_channel().settimeout(120); destination.get_channel().settimeout(120)
            for row in packages:
                active = dict(name=row["name"], source=row["server_path"], destination=row["archive"], expected_bytes=row["bytes"]); copied = 0
                if origin.stat(row["server_path"]).st_size != row["bytes"]: raise RuntimeError("accepted GPU2 archive size changed before relay")
                with origin.open(row["server_path"], "rb") as inp, destination.open(row["archive"], "wx") as out:
                    while copied < row["bytes"]:
                        chunk = inp.read(min(1048576, row["bytes"] - copied))
                        if not chunk: raise RuntimeError("accepted GPU2 archive ended before fixed size")
                        out.write(chunk); copied += len(chunk)
                    out.flush()
                if origin.stat(row["server_path"]).st_size != row["bytes"] or destination.stat(row["archive"]).st_size != row["bytes"]:
                    raise RuntimeError("accepted source/destination size differs after bounded relay")
                completed.append(dict(name=row["name"], source=row["server_path"], destination=row["archive"], bytes=copied)); active = None
    except Exception as exc:
        save("relay_result", dict(state="HOLD_NEW_READER_RELAY_PARTIAL_OR_UNCERTAIN_NO_REPLAY", completed=completed,
            active=active, active_copied_bytes=copied, error_type=type(exc).__name__, error=str(exc)[:1024], later_request_or_cleanup=False))
        raise
    report = dict(state="NEW_READER_39_RAM_RELAYS_COMPLETED_SIZE_BOUND_ONLY", completed=completed,
        package_count=len(completed), package_bytes=sum(row["bytes"] for row in completed), chunk_bytes_max=1048576,
        source_gateway="GPU2", local_archive_disk=False, new_hashes=False)
    save("relay_result", report); return report


def description(node):
    command = shlex.join(["timeout", "1800s", "env", "PYTHONDONTWRITEBYTECODE=1", "OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1", "MKL_NUM_THREADS=1", PYTHON, "-B", SOURCE, "--write"])
    argv = [records.CLI, "submit", "--description", "TAMU independent Python3.11 offline reader installation", "--cmd", command,
        "--cwd", TOOL, "--signature", SIGNATURE, "--project", "sensing-compressibility", "--cpu", "1", "--ram-mb", "4096", "--vram", "0",
        "--max-auto-retry", "0", "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none",
        "--allow-cpu-training", "--cpu-training-justification", "Software-only explicit offline package installation; no model training or scientific-cache read.", "--allowed-node", node]
    return dict(command=command, argv=argv, signature=SIGNATURE, allowed_nodes=[node], output=TOOL, cpu=1, ram_mib=4096, result_sync=False)


def prepare():
    unattempted(); manifest = bound_manifest()
    if Path(str(BASE) + ".preparation_intent.json").exists(): raise RuntimeError("new reader transfer/preparation consumed; no replay")
    source = (LOCAL / "scripts/revision" / Path(SOURCE).name).read_bytes(); ast.parse(source, feature_version=(3, 10))
    member = dict(name=Path(SOURCE).name, bytes=len(source), body_b64=base64.b64encode(source).decode())
    wire = json.dumps(dict(manifest=manifest, source=member)).encode()
    if len(wire) > 65536: raise RuntimeError("new reader manifest/source wire exceeds64KiB")
    save("preparation_intent", dict(state="NEW_READER_TRANSFER_CONSUMED_BEFORE_SESSION", tool=TOOL, source_bytes=len(source),
        accepted39_archives=True, source_gateway="GPU2", native_imports_or_cache_read=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    ready = None
    with access.shared.KeyObservationSession(keys) as session:
        if session.selected_gateway != "GPU2": raise RuntimeError("accepted archives are GPU2-only; stop before any command on another gateway")
        command = access.python_command(CLAIM, TOOL)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.shared.transport.Result(access.shared.transport.channel_text(stdout.read(8193), "new reader claim stdout"),
            access.shared.transport.channel_text(stderr.read(8193), "new reader claim stderr"), stdout.channel.recv_exit_status())
        claimed = retained("claim", reply, session.selected_gateway)
        if claimed != dict(state="NEW_READER_TRANSFER_TARGET_CLAIMED_ONLY", tool=TOOL, source_bytes=len(source), first_source_copy_bytes_compared=True, archives_transferred=False):
            raise RuntimeError("new reader exclusive source/target claim differs")
        relay(session, manifest["packages"])
        final = retained("transfer_ready", session.login(access.python_command(FINALIZE, TOOL,
            json.dumps(manifest["packages"]), worker.explicit_text(manifest["packages"])), timeout=45), session.selected_gateway)
        if final != dict(state="NEW_READER_39_ARCHIVES_TRANSFERRED_SIZE_BOUND_ONLY", tool=TOOL, package_count=39, package_bytes=103981526, local_archive_disk=False, new_hashes=False):
            raise RuntimeError("new reader explicit transfer completion differs")
        for node in worker.NODES:
            facts = retained("visibility_" + node, session.node(node, access.python_command(NODE, node, TOOL, SOURCE,
                str(len(source)), PYTHON, worker.INSTALLER, json.dumps(manifest["packages"])), timeout=35), session.selected_gateway)
            if (facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid"), facts.get("archive_bodies_or_scientific_cache_read")) != (
                    "NEW_READER_ONE_NODE_SOFTWARE_INPUTS_VISIBLE_ONLY", node, 1004, 1008, False): raise RuntimeError("new reader compute visibility scope differs")
            if facts["ready_at_capture"]: ready = node; break
    if ready is None: raise RuntimeError("no measured single compute node ready for new independent software task")
    report = dict(state="NEW_READER_ARCHIVES_TRANSFERRED_SINGLE_NODE_INSTALL_PREPARED_NOT_SUBMITTED", task=description(ready),
        package_count=39, package_bytes=103981526, independent_prefix_installed=False, capacity_reserved=False)
    save("prepared", report); return report


def submit():
    unattempted(); bound_manifest(); prepared = load("prepared"); nodes = prepared["task"]["allowed_nodes"]
    if (prepared.get("state") != "NEW_READER_ARCHIVES_TRANSFERRED_SINGLE_NODE_INSTALL_PREPARED_NOT_SUBMITTED" or len(nodes) != 1
            or nodes[0] not in worker.NODES or prepared["task"] != description(nodes[0])): raise RuntimeError("exact new single-node prepared software task required")
    item = prepared["task"]; save("submission_intent", dict(item, state="SOLE_NEW_READER_INSTALL_CONSUMED_BEFORE_CLI"))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.shared.PASSWORD_ENVIRONMENTS: environment.pop(name, None)
    paths = [Path(str(BASE) + ".submit_" + label + ".txt") for label in ("stdout", "stderr")]
    with paths[0].open("x", encoding="utf-8") as out, paths[1].open("x", encoding="utf-8") as err:
        process = subprocess.Popen(item["argv"], cwd=LOCAL, env=environment, stdout=out, stderr=err,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        try: code = process.wait(timeout=60)
        except subprocess.TimeoutExpired:
            process.kill(); save("submit_result", dict(uncertain=True, stdout_path=str(paths[0]), stderr_path=str(paths[1])))
            raise RuntimeError("new reader CLI uncertain; no replay")
    bodies = []
    for path in paths:
        with path.open("rb") as stream: bodies.append(stream.read(65537))
    result = dict(returncode=code, stdout=bodies[0].decode(), stderr=bodies[1].decode()); save("submit_result", result)
    ids = re.findall(r"submitted (t\d+)", result["stdout"], re.IGNORECASE)
    if code or result["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1: raise RuntimeError("new reader CLI unconfirmed; no replay")
    actual = records.exact_queue_records(ids)[ids[0]]
    if (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"), actual.get("ram_mb"), actual.get("allowed_nodes"), actual.get("max_auto_retry")) != (
            SIGNATURE, item["command"], TOOL, 1, 4096, nodes, 0): raise RuntimeError("new reader scheduler identity/resources differ")
    report = dict(item, state="NEW_INDEPENDENT_READER_INSTALL_SOFTWARE_TASK_SUBMITTED_ONLY", task_id=ids[0], native_or_cache_accepted=False)
    save("submission_receipt", report); return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit")); args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError("canonical cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc: report = dict(state="HOLD_NEW_READER_OFFLINE_INSTALL_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.shared.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
