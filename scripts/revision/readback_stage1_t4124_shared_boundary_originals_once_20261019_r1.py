"""First-copy the actual scalar-comparison result/exit; never release upper."""
import argparse
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import continue_stage1_t4124_shared_boundary_posix_once_20261019_r1 as dispatch
import pull_hpc_files_nonoverwriting as pull

BASE = dispatch.LOCAL / "logs/stage1_t4124_shared_boundary_originals_readback_20261019_r1"
DESTINATION = "logs/stage1_t4124_shared_boundary_originals_20261019_r1"
FILES = ("result.json", "exit.json")
SOURCE = r'''
import base64,hashlib,json,os,pathlib,socket,sys
node,exit_path,token,log_path=sys.argv[1:5];scope=json.loads(sys.argv[5])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
 raise RuntimeError('new comparison original-exit host/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw_exit=stream.read(4097)
if not 0<len(raw_exit)<=4096:raise RuntimeError('original scheduler exit absent or oversized')
fields=raw_exit.decode('utf-8').strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('original scheduler exit token differs')
code=int(fields[0]);finished=float(fields[1])
report=dict(task_id=scope['task_id'],node=node,uid=1004,gid=1008,output=scope['output'],
 original_exit_code=code,original_exit_identity_matches=True,original_finished_epoch=finished,
 arrays_or_old_accepted_chain_read=False,scientific_acceptance=False,upper_released=False)
if code:
 tail=dict(path=log_path,exists=False,bytes=None,tail='')
 if log_path:
  try:
   with pathlib.Path(log_path).open('rb') as stream:
    stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));body=stream.read(4096)
   tail.update(exists=True,bytes=size,tail=body.decode('utf-8','replace'))
  except FileNotFoundError:pass
 report.update(state='SCALAR_COMPARISON_ORIGINAL_FAILURE_EXIT_AND_LOG_ONLY',combined_log_tail=tail)
else:
 members=[];total=0
 for name in ('result.json','exit.json'):
  path=pathlib.Path(scope['output'])/name
  with path.open('rb') as stream:raw=stream.read(32769)
  total+=len(raw)
  if not raw or total>32768:raise RuntimeError('two scalar originals exceed total32KiB scope')
  value=json.loads(raw)
  expected=dict(task_id=scope['task_id'],node=node,uid=1004,gid=1008,output=scope['output'],
   source_reference_task='t7322',lower_task='t8405',lower_prefix=scope['lower_prefix'],boundary=.959375,
   scientific_acceptance=False,matrix_or_vectors_or_future_read=False)
  if any(value.get(key)!=item for key,item in expected.items()):
   raise RuntimeError('original scalar publication identity differs')
  if name=='exit.json' and value.get('exit_code')!=0:raise RuntimeError('worker/scheduler exit mismatch')
  members.append(dict(name=name,remote_path=str(path),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),
   data_base64=base64.b64encode(raw).decode('ascii')))
 report.update(state='TWO_NEW_SCALAR_COMPARISON_ORIGINALS_CAPTURED_ONLY',original_files=2,
  original_bytes=total,members=members)
print(json.dumps(report,sort_keys=True,allow_nan=False))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def receipt_scope():
    prepared = dispatch.read_prepared()
    receipt = json.loads(Path(str(dispatch.BASE) + ".receipt.json").read_text(encoding="utf-8"))
    if (receipt.get("state"), receipt.get("signature"), receipt.get("output")) != (
            "CORRECTED_PATH_SAME_SCALAR_COMPARISON_SUBMITTED_ONLY", dispatch.original.SIGNATURE, dispatch.OUTPUT):
        raise RuntimeError("actual sole corrected comparison receipt differs")
    task_id = receipt["task_id"]
    if not (task_id.startswith("t") and task_id[1:].isdigit()):
        raise RuntimeError("actual comparison receipt task id absent")
    scope = dict(task_id=task_id, output=dispatch.OUTPUT, lower_prefix=dispatch.original.worker.LOWER.name)
    return prepared["task"], scope


def qualify_cached_task(task, planned, scope):
    if (task.get("id"), task.get("signature"), task.get("cwd"), task.get("cmd")) != (
            scope["task_id"], dispatch.original.SIGNATURE, dispatch.original.worker.ROOT.as_posix(), planned["command"]):
        raise RuntimeError("exact comparison queue/archive identity differs")
    if task.get("status") not in ("done", "failed"):
        return None
    if (task.get("node") not in planned["allowed_nodes"] or not task.get("exit_status_path")
            or not task.get("exit_status_token")):
        raise RuntimeError("original comparison terminal node/launch identity absent")
    return task


def terminal_candidate():
    planned, scope = receipt_scope()
    queue = json.loads((dispatch.STATE / "queue.json").read_text(encoding="utf-8"))
    matches = [task for task in queue["tasks"] if task.get("id") == scope["task_id"]]
    if not matches:
        with (dispatch.STATE / "queue_archive.jsonl").open(encoding="utf-8") as archive:
            for line in archive:
                if scope["task_id"] not in line:
                    continue
                task = json.loads(line)
                if task.get("id") == scope["task_id"]:
                    matches.append(task)
    if len(matches) != 1:
        raise RuntimeError("unique original comparison queue/archive entry unavailable")
    return qualify_cached_task(matches[0], planned, scope), scope


def collect():
    task, scope = terminal_candidate()
    if task is None:
        return dict(state="COMPARISON_NOT_TERMINAL_NO_CONSUMPTION_OR_SESSION", task_id=scope["task_id"],
                    scientific_acceptance=False, upper_released=False)
    if (dispatch.LOCAL / DESTINATION).exists():
        raise RuntimeError("original scalar destination occupied; no repeated readback")
    save("intent", dict(state="SOLE_SCALAR_ORIGINAL_READBACK_CONSUMED_BEFORE_SESSION", scope=scope,
        node=task["node"], original_files=list(FILES), destination=DESTINATION,
        scientific_acceptance=False, upper_released=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with dispatch.original.access.KeyObservationSession(keys) as session:
        command = dispatch.original.access.transport.python_command(SOURCE, task["node"], task["exit_status_path"],
            task["exit_status_token"], task.get("log_path") or "", json.dumps(scope),
            environment={"PYTHONDONTWRITEBYTECODE": "1"})
        reply = session.node(task["node"], command, timeout=45)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
            stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 65536:
            raise RuntimeError("selected original readback incomplete; no later request or replay")
        observed = json.loads(reply.stdout)
    expected = dict(task_id=scope["task_id"], node=task["node"], uid=1004, gid=1008, output=dispatch.OUTPUT,
        original_exit_identity_matches=True, arrays_or_old_accepted_chain_read=False,
        scientific_acceptance=False, upper_released=False)
    if any(observed.get(key) != value for key, value in expected.items()):
        raise RuntimeError("retained original comparison identity differs")
    if observed["original_exit_code"]:
        return dict(state="COMPARISON_ORIGINAL_FAILURE_CAPTURED_ONLY", task_id=scope["task_id"],
            original_exit_code=observed["original_exit_code"], scientific_acceptance=False, upper_released=False)
    members = observed.get("members", [])
    if (observed.get("state") != "TWO_NEW_SCALAR_COMPARISON_ORIGINALS_CAPTURED_ONLY"
            or observed.get("original_files") != 2 or not 0 < observed.get("original_bytes", 0) <= 32768
            or [member.get("name") for member in members] != list(FILES)):
        raise RuntimeError("two retained original scalar files incomplete")
    for member in members:
        raw = base64.b64decode(member["data_base64"], validate=True)
        if (member["remote_path"] != dispatch.OUTPUT + "/" + member["name"]
                or len(raw) != member["bytes"] or not 0 < len(raw) <= 32768):
            raise RuntimeError("retained original scalar path/size differs")
        spec = pull.make_spec(remote_path=member["remote_path"], local_path=DESTINATION + "/" + member["name"],
            expected_sha256=member["sha256"], expected_bytes=len(raw), repo_root=dispatch.LOCAL,
            origin="first original scalar shared-boundary comparison result/exit")
        temporary = pull.create_owned_temp(spec.local_path, dispatch.LOCAL)
        try:
            with temporary.open("wb") as stream:
                stream.write(raw)
            pull.verify_download(temporary, spec, len(raw))
            pull.install_exclusively(temporary, spec, dispatch.LOCAL)
        finally:
            temporary.unlink(missing_ok=True)
    return dict(state="TWO_SCALAR_COMPARISON_ORIGINALS_FIRST_COPY_BYTE_VERIFIED_ONLY", task_id=scope["task_id"],
        original_exit_code=0, original_files=2, original_bytes=observed["original_bytes"], destination=DESTINATION,
        scientific_acceptance=False, upper_released=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if not args.execute:
        _, scope = receipt_scope()
        print(json.dumps(dict(state="LOCAL_ACTUAL_COMPARISON_ORIGINAL_SCOPE_ONLY", scope=scope,
            original_files=list(FILES), remote_requests=0, scientific_acceptance=False, upper_released=False)))
        return 0
    code = 2
    try:
        if Path.cwd().resolve() != dispatch.LOCAL.resolve():
            raise RuntimeError("canonical project cwd required")
        report = collect()
        code = 0 if report["state"] != "COMPARISON_ORIGINAL_FAILURE_CAPTURED_ONLY" else 2
    except Exception as exc:
        report = dict(state="HOLD_NO_FURTHER_REMOTE_OR_REPLAY", error_type=type(exc).__name__,
            error=str(exc), scientific_acceptance=False, upper_released=False)
    finally:
        for name in dispatch.original.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report["state"] != "COMPARISON_NOT_TERMINAL_NO_CONSUMPTION_OR_SESSION":
        save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
