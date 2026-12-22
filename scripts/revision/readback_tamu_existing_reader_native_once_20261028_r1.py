"""First small original result of the new existing-prefix software check only."""
import base64
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_tamu_existing_reader_native_once_20261028_r1 as control

BASE = control.LOCAL / "logs/tamu_existing_reader_native_readback_20261028_r1"
DESTINATION = control.LOCAL / "logs/tamu_existing_reader_native_originals_20261028_r1"
SOURCE = r'''
import base64,json,math,os,pathlib,socket,sys
node,task,exit_path,token,log_path,output,cached_exit=sys.argv[1:8];wanted=json.loads(sys.argv[8])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new software-result node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('new software original exit absent/oversized')
parts=raw.decode().strip().split(chr(9))
if len(parts)!=3 or parts[2]!=token or not math.isfinite(float(parts[1])) or float(parts[1])<=0:raise RuntimeError('new software original token/time differs')
code=int(parts[0])
if code!=int(cached_exit):raise RuntimeError('new software cached/original exit differs')
report=dict(task_id=task,node=node,uid=1004,gid=1008,original_exit=raw.decode(),original_exit_code=code,original_exit_token_matches=True,packages_archives_or_cache_read=False)
if code:
 with pathlib.Path(log_path).open('rb') as stream:
  stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));body=stream.read(4096)
 report.update(state='NEW_READER_CHECK_ORIGINAL_FAILURE_LOG_ONLY',log_bytes=size,log_tail=body.decode('utf-8','replace'))
else:
 path=pathlib.Path(output)/'complete.json'
 with path.open('rb') as stream:body=stream.read(16385)
 if not 0<len(body)<=16384:raise RuntimeError('new software complete result absent/oversized')
 value=json.loads(body)
 if any(type(value.get(k)) is not type(v) or value[k]!=v for k,v in wanted.items()):raise RuntimeError('new software complete identity/scope differs')
 report.update(state='NEW_READER_CHECK_SMALL_COMPLETE_CAPTURED_ONLY',remote_path=str(path),bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode())>32768:raise RuntimeError('new software result response exceeds32KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def bind_task(prepared, receipt, task):
    item = control.description(); task_id = receipt.get("task_id", "")
    if (not re.fullmatch(r"t\d+", task_id)
            or prepared.get("state") != "NEW_EXISTING_READER_SOFTWARE_CHECK_PREPARED_NOT_SUBMITTED"
            or prepared.get("task") != item
            or receipt != dict(item, state="NEW_EXISTING_READER_SOFTWARE_CHECK_SUBMITTED_NOT_ACCEPTED", task_id=task_id, scientific_acceptance=False)):
        raise RuntimeError("exact new software-check preparation and sole actual receipt required")
    expected = dict(id=task_id, signature=control.SIGNATURE, cmd=item["command"], cwd=control.SNAPSHOT,
        cpu_cores=1, ram_mb=4096, allowed_nodes=["node002"], max_auto_retry=0)
    if any(task.get(key) != value for key, value in expected.items()):
        raise RuntimeError("new software actual task identity/resources differ")
    if task.get("status") not in ("done", "failed"): return None
    if (task.get("node") != "node002" or type(task.get("exit_code")) is not int
            or any(not isinstance(task.get(key), str) or not task[key] for key in ("exit_status_path", "exit_status_token", "log_path"))):
        raise RuntimeError("new software terminal node/exit/token/log metadata required")
    return task


def expected_complete(task, config):
    return dict(schema=control.NAME, state="EXISTING_READER_PACKAGE_CLOSURE_AND_NATIVE_IMPORTS_SOFTWARE_CANDIDATE",
        task_id=task["id"], launch_token=task["exit_status_token"], node=task["node"], uid=1004, gid=1008,
        reader_prefix=control.worker.PREFIX.as_posix(), original_failed_task_id="t21103", package_count=39,
        cpu=1, virtual_limit_bytes=4294967296, old_failure_preserved=True, existing_reader_reinstalled=False,
        downloads_or_archive_stats=False, package_filelists_returned=False, old_numerical_environment_modified=False,
        scientific_cache_read=False, scientific_execution=False, new_hashes=False, complete_cache_compatible=False,
        installed_packages=sorted(config["packages"], key=lambda row: row["name"]))


def decode_complete(observed, task, wanted):
    if ((observed.get("state"), observed.get("task_id"), observed.get("node"), observed.get("original_exit_code"), observed.get("original_exit_token_matches")) != (
            "NEW_READER_CHECK_SMALL_COMPLETE_CAPTURED_ONLY", task["id"], task["node"], 0, True)
            or observed.get("remote_path") != control.OUTPUT + "/complete.json"):
        raise RuntimeError("new software original result identity/path differs")
    body = base64.b64decode(observed["data_base64"], validate=True)
    if len(body) != observed.get("bytes") or not 0 < len(body) <= 16384: raise RuntimeError("new software original result bytes differ")
    value = json.loads(body)
    if any(type(value.get(key)) is not type(expected) or value[key] != expected for key, expected in wanted.items()):
        raise RuntimeError("new software original embedded identity/scope differs")
    native = value.get("native", {}); prefix = control.worker.PREFIX.as_posix()
    if (native.get("versions") != control.worker.VERSIONS or native.get("native_imports_performed") is not True
            or native.get("scientific_cache_read") is not False or native.get("scientific_execution") is not False
            or not native.get("executable", "").startswith(prefix + "/bin/")
            or set(native.get("module_paths", {})) != {"numpy", "pandas", "scipy"}
            or any(not path.startswith(prefix + "/lib/python3.11/site-packages/" + name + "/")
                for name, path in native.get("module_paths", {}).items())):
        raise RuntimeError("new software original native runtime/module paths differ")
    return body, value


def execute():
    if Path.cwd().resolve() != control.LOCAL.resolve() or DESTINATION.exists() or Path(str(BASE) + ".intent.json").exists():
        raise RuntimeError("canonical cwd and unused first software-result scope required")
    config = control.definition(); prepared = control.load("prepared"); receipt = control.load("submission_receipt")
    task_id = receipt["task_id"]; task = control.records.exact_queue_records([task_id])[task_id]
    task = bind_task(prepared, receipt, task)
    if task is None: return dict(state="NEW_READER_CHECK_NOT_CACHED_TERMINAL_NO_SESSION", task_id=task_id)
    wanted = expected_complete(task, config)
    fields = ("id", "node", "exit_code", "exit_status_path", "exit_status_token", "log_path")
    save("intent", dict(state="CONSUMED_BEFORE_ONE_NEW_SOFTWARE_RESULT_REQUEST", task={key: task[key] for key in fields},
        expected=wanted, maximum_complete_bytes=16384, maximum_failure_log_bytes=4096))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with control.access.shared.KeyObservationSession(keys) as session:
        command = control.access.python_command(SOURCE, task["node"], task_id, task["exit_status_path"], task["exit_status_token"],
            task["log_path"], control.OUTPUT, str(task["exit_code"]), json.dumps(wanted, sort_keys=True))
        reply = session.node(task["node"], command, timeout=35)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:
            raise RuntimeError("new software selected result incomplete; no later request/reconnect/replay")
        observed = json.loads(reply.stdout)
    if observed.get("state") == "NEW_READER_CHECK_ORIGINAL_FAILURE_LOG_ONLY":
        if (observed.get("task_id"), observed.get("node"), observed.get("original_exit_code"), observed.get("original_exit_token_matches")) != (
                task_id, task["node"], task["exit_code"], True): raise RuntimeError("new software original failure identity differs")
        return dict(state="HOLD_NEW_READER_CHECK_ORIGINAL_FAILURE_NO_LATER_ACTION_THIS_RUN", original_failure=observed, software_accepted=False)
    body, value = decode_complete(observed, task, wanted); DESTINATION.mkdir()
    path = DESTINATION / "complete.json"
    with path.open("xb") as stream: stream.write(body)
    if path.read_bytes() != body: raise RuntimeError("first new software-result copy differs; no replay")
    return dict(state="NEW_READER_CHECK_ORIGINAL_PENDING_SOFTWARE_ACCEPTANCE", task_id=task_id, node=task["node"],
        original_exit_code=0, original_exit_token_matches=True, original=str(path.relative_to(control.LOCAL)).replace("\\", "/"),
        bytes=len(body), first_copy_bytes_compared=True, complete_cache_compatible=False, scientific_acceptance=False)


def main(argv=None):
    if (sys.argv[1:] if argv is None else argv) != ["--execute"]:
        print(json.dumps(dict(state="NEW_READER_CHECK_FIRST_RESULT_PREPARED_NOT_EXECUTED"))); return 0
    code = 2
    try: report = execute(); code = 0
    except Exception as exc: report = dict(state="HOLD_NEW_READER_CHECK_RESULT_NO_LATER_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in control.access.shared.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get("state") != "NEW_READER_CHECK_NOT_CACHED_TERMINAL_NO_SESSION": save("disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
