"""First-copy one new control fold's scalar publication after its sole task exits."""
import argparse
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_fixed_basis_paired_controls_once_20261018 as dispatch
import pull_hpc_files_nonoverwriting as pull

BASE = dispatch.LOCAL / "logs/stage1b_fixed_basis_paired_controls_readback_20261018_r1"
SOURCE = r'''
import base64,hashlib,json,os,pathlib,socket,sys
node,exit_name,token,log_name=sys.argv[1:5];scope=json.loads(sys.argv[5])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
 raise RuntimeError('new control original-exit host/account differs')
with pathlib.Path(exit_name).open('rb') as stream:raw_exit=stream.read(4097)
if not 0<len(raw_exit)<=4096:raise RuntimeError('original scheduler exit absent or oversized')
fields=raw_exit.decode('utf-8').strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('original scheduler exit token differs')
code=int(fields[0]);finished=float(fields[1])
report=dict(task=scope['task_id'],family=scope['family'],view=scope['view'],node=node,uid=1004,gid=1008,
 original_exit_code=code,original_exit_identity_matches=True,original_finished_epoch=finished,
 arrays_or_observation_payloads_read=False,scientific_acceptance=False)
if code:
 tail=dict(path=log_name,exists=False,bytes=None,tail='')
 if log_name:
  try:
   with pathlib.Path(log_name).open('rb') as stream:
    stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));body=stream.read(4096)
   tail.update(exists=True,bytes=size,tail=body.decode('utf-8','replace'))
  except FileNotFoundError:pass
 report.update(state='FAILED_NEW_CONTROL_ORIGINAL_EXIT_AND_SMALL_LOG_ONLY',combined_log_tail=tail)
else:
 path=pathlib.Path(scope['output'])/'complete.json'
 with path.open('rb') as stream:raw=stream.read(32769)
 if not 0<len(raw)<=32768:raise RuntimeError('new control complete exceeds fixed32KiB bound')
 value=json.loads(raw)
 expected=dict(schema='stage1b_fixed_basis_paired_controls_20261018_r1',
  state='PAIRED_TRAINING_INTERNAL_CONTROLS_PUBLISHED_ONLY',family=scope['family'],view=scope['view'],
  scheduler_task_id=scope['task_id'],node=node,uid=1004,gid=1008,
  physical_nodes=scope['nodes'],fixed_K=scope['rank'],held_rows=scope['rows'],
  original_graph_task=scope['graph_task'],original_primary_task=scope['primary_task'],validation_or_future_read=False,
  main_method_rescored=False,main_basis_refit=False,main_K_reselected=False,held_mean_reestimated=False)
 if any(value.get(key)!=expected_value for key,expected_value in expected.items()):
  raise RuntimeError('new control scalar publication identity or frozen scope differs')
 report.update(state='NEW_CONTROL_ORIGINAL_COMPLETE_CAPTURED_ONLY',remote_path=str(path),bytes=len(raw),
  sha256=hashlib.sha256(raw).hexdigest(),data_base64=base64.b64encode(raw).decode('ascii'))
print(json.dumps(report,sort_keys=True,allow_nan=False))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def terminal_candidate(family, view):
    key = family + "/" + view
    label = key.replace("/", "_")
    prepared = dispatch.read_prepared()
    planned = next(task for task in prepared["tasks"] if task["key"] == key)
    receipt = json.loads(Path(str(dispatch.BASE) + ".submission_" + label + "_receipt.json").read_text(encoding="utf-8"))
    if (receipt.get("key"), receipt.get("output")) != (key, planned["output"]):
        raise RuntimeError("sole original control receipt key/output differs")
    task_id = receipt["task_id"]
    queue = json.loads((dispatch.STATE / "queue.json").read_text(encoding="utf-8"))
    matches = [task for task in queue["tasks"] if task.get("id") == task_id]
    if not matches:
        with (dispatch.STATE / "queue_archive.jsonl").open(encoding="utf-8") as archive:
            for line in archive:
                if task_id in line:
                    task = json.loads(line)
                    if task.get("id") == task_id:
                        matches.append(task)
    if len(matches) != 1:
        raise RuntimeError("exact original control queue/archive identity unavailable")
    task = matches[0]
    if (task.get("signature"), task.get("cwd"), task.get("cmd")) != (
            dispatch.SIGNATURE + key, dispatch.ROOT, planned["command"]):
        raise RuntimeError("original control signature/root/command differs")
    if task.get("status") not in ("done", "failed"):
        return None
    if (task.get("node") not in planned["allowed_nodes"] or not task.get("exit_status_path")
            or not task.get("exit_status_token")):
        raise RuntimeError("original control terminal node/launch identity absent")
    return task


def collect(family, view):
    key, label = family + "/" + view, family + "_" + view
    task = terminal_candidate(family, view)
    if task is None:
        return dict(state="CONTROL_FOLD_NOT_TERMINAL_NO_CONSUMPTION_OR_SESSION", key=key,
                    scientific_acceptance=False)
    destination = "logs/stage1b_fixed_basis_paired_controls_originals_20261018_r1/" + label + "/complete.json"
    if (dispatch.LOCAL / destination).parent.exists():
        raise RuntimeError("original control destination occupied; no repeated copy")
    fold = dispatch.worker.FAMILIES[family]["folds"][view]
    scope = dict(fold, task_id=task["id"], family=family, view=view, output=dispatch.OUTPUTS[key])
    save(label + "_intent", dict(state="SOLE_NEW_CONTROL_READBACK_CONSUMED_BEFORE_SESSION", scope=scope,
        node=task["node"], only_original="complete.json", destination=destination))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with dispatch.KeyObservationSession(keys) as session:
        command = dispatch.transport.python_command(SOURCE, task["node"], task["exit_status_path"],
            task["exit_status_token"], task.get("log_path") or "", json.dumps(scope),
            environment={"PYTHONDONTWRITEBYTECODE": "1"})
        reply = session.node(task["node"], command, timeout=45)
        save(label + "_result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
            stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 65536:
            raise RuntimeError("selected control readback incomplete; stop without replay")
        observed = json.loads(reply.stdout)
    if (observed.get("task"), observed.get("family"), observed.get("view"), observed.get("node"),
            observed.get("uid"), observed.get("gid"), observed.get("original_exit_identity_matches")) != (
            task["id"], family, view, task["node"], 1004, 1008, True):
        raise RuntimeError("retained control original-exit identity differs")
    if observed["original_exit_code"]:
        return dict(state="CONTROL_ORIGINAL_EXIT_FAILURE_NO_COPY_OR_ACCEPTANCE", key=key,
            task=task["id"], original_exit_code=observed["original_exit_code"], scientific_acceptance=False)
    if (observed.get("state"), observed.get("remote_path"), observed.get("arrays_or_observation_payloads_read")) != (
            "NEW_CONTROL_ORIGINAL_COMPLETE_CAPTURED_ONLY", dispatch.OUTPUTS[key] + "/complete.json", False):
        raise RuntimeError("retained control original complete scope differs")
    raw = base64.b64decode(observed["data_base64"], validate=True)
    if not 0 < len(raw) <= 32768 or len(raw) != observed["bytes"]:
        raise RuntimeError("original control complete transfer byte count differs")
    spec = pull.make_spec(remote_path=observed["remote_path"], local_path=destination,
        expected_sha256=observed["sha256"], expected_bytes=len(raw), repo_root=dispatch.LOCAL,
        origin="first original eight-fold paired-control scalar summary")
    temporary = pull.create_owned_temp(spec.local_path, dispatch.LOCAL)
    try:
        with temporary.open("wb") as stream:
            stream.write(raw)
        pull.verify_download(temporary, spec, len(raw))
        pull.install_exclusively(temporary, spec, dispatch.LOCAL)
    finally:
        temporary.unlink(missing_ok=True)
    return dict(state="ONE_CONTROL_ORIGINAL_FIRST_COPY_BYTE_VERIFIED_ONLY", key=key, task=task["id"],
        original_exit_code=0, original_files=1, original_bytes=len(raw), destination=destination,
        scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--family", choices=tuple(dispatch.worker.FAMILIES), required=True)
    parser.add_argument("--view", required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if (args.family, args.view) not in dispatch.FOLDS:
        raise ValueError("only the eight fixed control folds are supported")
    if not args.execute:
        print(json.dumps(dict(state="LOCAL_CONTROL_READBACK_SCOPE_ONLY", family=args.family,
            view=args.view, task_id="UNOBSERVED_UNTIL_SOLE_REAL_RECEIPT", remote_requests=0)))
        return 0
    code = 2
    try:
        if Path.cwd().resolve() != dispatch.LOCAL.resolve():
            raise RuntimeError("canonical project cwd required")
        report = collect(args.family, args.view)
        code = 0 if report["state"] != "CONTROL_ORIGINAL_EXIT_FAILURE_NO_COPY_OR_ACCEPTANCE" else 2
    except Exception as exc:
        report = dict(state="HOLD_NO_FURTHER_REMOTE_OR_REPLAY", error_type=type(exc).__name__,
                      error=str(exc), scientific_acceptance=False)
    finally:
        for name in dispatch.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report["state"] != "CONTROL_FOLD_NOT_TERMINAL_NO_CONSUMPTION_OR_SESSION":
        save(args.family + "_" + args.view + "_disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
