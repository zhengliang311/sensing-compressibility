"""First bounded software originals for the sole independent-reader task t21103."""
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import continue_tamu_py311_reader_tail_and_install_once_20261026_r1 as linked

access, old = linked.access, linked.old
TASK = "t21103"
BASE = access.LOCAL / "logs/tamu_reader_software_t21103_readback_20261026_r1"
DESTINATION = access.LOCAL / "logs/tamu_reader_software_t21103_originals_20261026_r1"
SOURCE = r'''
import base64,json,math,os,pathlib,socket,sys
node,task,exit_path,token,log_path,tool,cached_exit=sys.argv[1:8];expected=json.loads(sys.argv[8]);cached_exit=int(cached_exit);tool=pathlib.Path(tool)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('software original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('software original exit absent/oversized')
fields=raw.decode().strip().split(chr(9))
if len(fields)!=3 or fields[2]!=token or not math.isfinite(float(fields[1])) or float(fields[1])<=0:raise RuntimeError('software original token/time differs')
code=int(fields[0])
if code!=cached_exit:raise RuntimeError('cached and original software exit differ')
report=dict(task_id=task,node=node,uid=1004,gid=1008,original_exit=raw.decode(),original_exit_code=code,original_exit_token_matches=True,
 archive_stat_or_package_body_or_scientific_cache_read=False,new_hashes=False)
if code:
 with pathlib.Path(log_path).open('rb') as stream:
  stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
 report.update(state='TAMU_SOFTWARE_ORIGINAL_FAILURE_LOG_ONLY',log_bytes=size,log_tail=tail.decode('utf-8','replace'),software_receipts_read=False)
else:
 files=[]
 for name,limit in [('installation_receipt.json',16384),('native_import_receipt.json',4096)]:
  path=tool/name
  with path.open('rb') as stream:body=stream.read(limit+1)
  if not 0<len(body)<=limit:raise RuntimeError('software original small receipt absent/oversized: '+name)
  value=json.loads(body);wanted=expected[name]
  if type(value) is not dict or any(type(value.get(k)) is not type(v) or value[k]!=v for k,v in wanted.items()):raise RuntimeError('software original task/runtime/scope identity differs: '+name)
  files.append(dict(name=name,remote_path=str(path),bytes=len(body),data_base64=base64.b64encode(body).decode('ascii')))
 report.update(state='TAMU_INSTALL_AND_NATIVE_SMALL_ORIGINALS_CAPTURED_ONLY',files=files)
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode())>32768:raise RuntimeError('software original response exceeds32KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def bind_task(prepared, receipt, task):
    wanted = linked.description("node002")
    if (prepared.get("state") != "LINKED_READER_TRANSFERRED_SINGLE_SOFTWARE_TASK_PREPARED_NOT_SUBMITTED"
            or prepared.get("task") != wanted or prepared.get("original_worker_reused_bytes") != 7851
            or receipt != dict(wanted, state="ORIGINAL_READER_INSTALL_PLUS_NATIVE_SOFTWARE_TASK_SUBMITTED_ONLY", task_id=TASK,
                linked_preparation=str(linked.BASE.relative_to(access.LOCAL)).replace("\\", "/"), native_or_cache_accepted=False)):
        raise RuntimeError("actual original worker and sole t21103 linked receipt required")
    identity = dict(id=TASK, signature=wanted["signature"], cmd=wanted["command"], cwd=old.TOOL,
        cpu_cores=1, ram_mb=4096, allowed_nodes=["node002"], max_auto_retry=0)
    if any(task.get(key) != value for key, value in identity.items()):
        raise RuntimeError("actual t21103 cached software identity/resources differ")
    if task.get("status") not in ("done", "failed"): return None
    if task.get("node") != "node002" or type(task.get("exit_code")) is not int or any(
            not isinstance(task.get(key), str) or not task[key] for key in ("exit_status_path", "exit_status_token", "log_path")):
        raise RuntimeError("actual terminal software node/exit/token/log absent")
    return task


def expected_receipts(task):
    common = dict(task_id=TASK, launch_token=task["exit_status_token"], node=task["node"], uid=1004, gid=1008, prefix=linked.worker.PREFIX.as_posix())
    installation = dict(common, state="TAMU_READER_39_PACKAGES_INSTALLED_NATIVE_NOT_YET_OBSERVED", schema=linked.worker.NAME,
        tool=old.TOOL, installer=linked.worker.INSTALLER, package_count=39, package_bytes=103981526, offline_create_exit=0,
        package_solver_or_download_run=False, stage2_python_environment_borrowed=False, old_numerical_environment_modified=False,
        scientific_cache_read=False, native_imports_performed=False, scientific_execution=False, new_hashes=False, complete_cache_compatible=False)
    native = dict(common, state="TAMU_READER_NATIVE_IMPORTS_SOFTWARE_ONLY", versions=dict(python="3.11.15", numpy="2.4.4", pandas="3.0.2", scipy="1.17.1"),
        complete_cache_read=False, scientific_execution=False, old_numerical_environment_modified=False)
    return {"installation_receipt.json": installation, "native_import_receipt.json": native}


def decode_files(observed, task, expected):
    if ((observed.get("state"), observed.get("task_id"), observed.get("node"), observed.get("original_exit_code"), observed.get("original_exit_token_matches")) != (
            "TAMU_INSTALL_AND_NATIVE_SMALL_ORIGINALS_CAPTURED_ONLY", TASK, task["node"], 0, True)
            or [row.get("name") for row in observed.get("files", [])] != list(expected)):
        raise RuntimeError("exact original install/native payload identities differ")
    result = []
    for row, limit in zip(observed["files"], (16384, 4096)):
        body = base64.b64decode(row["data_base64"], validate=True)
        if row.get("remote_path") != old.TOOL + "/" + row["name"] or len(body) != row.get("bytes") or not 0 < len(body) <= limit:
            raise RuntimeError("software original file/path/byte bound differs")
        value = json.loads(body)
        if any(type(value.get(key)) is not type(wanted) or value[key] != wanted for key, wanted in expected[row["name"]].items()):
            raise RuntimeError("software original embedded task/runtime/scope differs")
        result.append((row["name"], body))
    return result


def execute():
    if Path.cwd().resolve() != access.LOCAL.resolve() or DESTINATION.exists() or Path(str(BASE) + ".intent.json").exists():
        raise RuntimeError("canonical cwd and unused first software-original scope required")
    prepared = linked.load("prepared"); receipt = linked.load("submission_receipt")
    if receipt != old.load("submission_receipt"): raise RuntimeError("original and linked actual software receipts differ")
    task = old.records.exact_queue_records([TASK])[TASK]
    task = bind_task(prepared, receipt, task)
    if task is None:
        return dict(state="TAMU_SOFTWARE_NOT_CACHED_TERMINAL_NO_SESSION", task_id=TASK, remote_requests=0)
    expected = expected_receipts(task)
    save("intent", dict(state="CONSUMED_BEFORE_ONE_EXACT_SOFTWARE_ORIGINAL_REQUEST", task=task, expected=expected,
        maximum_installation_bytes=16384, maximum_native_bytes=4096, maximum_failure_log_bytes=4096,
        packages_or_cache_revisited=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.shared.KeyObservationSession(keys) as session:
        command = access.python_command(SOURCE, task["node"], TASK, task["exit_status_path"], task["exit_status_token"], task["log_path"],
            old.TOOL, str(task["exit_code"]), json.dumps(expected, sort_keys=True))
        reply = session.node(task["node"], command, timeout=35)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 32768:
            raise RuntimeError("selected software-original capture incomplete; no later request/reconnect/replay")
        observed = json.loads(reply.stdout)
    if observed.get("state") == "TAMU_SOFTWARE_ORIGINAL_FAILURE_LOG_ONLY":
        if (observed.get("task_id"), observed.get("node"), observed.get("original_exit_code"), observed.get("original_exit_token_matches")) != (
                TASK, task["node"], task["exit_code"], True): raise RuntimeError("software failure original identity differs")
        return dict(state="HOLD_ORIGINAL_SOFTWARE_FAILURE_NO_LATER_ACTION_THIS_RUN", task_id=TASK, original_failure=observed,
            installation_native_or_cache_accepted=False)
    files = decode_files(observed, task, expected); DESTINATION.mkdir(); copies = []
    for name, body in files:
        path = DESTINATION / name
        with path.open("xb") as stream: stream.write(body)
        if path.read_bytes() != body: raise RuntimeError("first software-original byte copy differs; no replay")
        copies.append(dict(name=name, bytes=len(body), local_path=str(path.relative_to(access.LOCAL)).replace("\\", "/"), first_copy_bytes_compared=True))
    return dict(state="TAMU_INSTALL_AND_NATIVE_ORIGINALS_PENDING_SOFTWARE_ACCEPTANCE", task_id=TASK, node=task["node"], originals=copies,
        original_exit_code=0, original_exit_token_matches=True, bytes=sum(row["bytes"] for row in copies),
        complete_cache_compatible=False, scientific_acceptance=False, package_stats_or_bodies_or_cache_read=False)


def main(argv=None):
    if (sys.argv[1:] if argv is None else argv) != ["--execute"]:
        print(json.dumps(dict(state="TAMU_SOFTWARE_FIRST_ORIGINALS_PREPARED_ONLY", task_id=TASK, remote_requests=0))); return 0
    code = 2
    try:
        report = execute(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_SOFTWARE_ORIGINAL_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.shared.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get("state") != "TAMU_SOFTWARE_NOT_CACHED_TERMINAL_NO_SESSION": save("disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
