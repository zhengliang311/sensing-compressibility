"""First bounded originals from the two sole seq2/4 parent comparisons."""
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_parent_reconciliation_once_20261020 as dispatch

BASE = dispatch.LOCAL / "logs/stage1_v10k_parent_reconciliation_readback_20261020_r1"
DESTINATION = dispatch.LOCAL / "logs/stage1_v10k_parent_reconciliation_originals_20261020_r1"
TASKS = {2: "t11429", 4: "t11430"}
SOURCE = r'''
import base64,json,os,pathlib,socket,sys
node,task,exit_path,token,log_path,output,sequence=sys.argv[1:8];sequence=int(sequence)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('new parent original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('new parent original exit missing/oversized')
fields=raw.decode().strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('new parent original scheduler token differs')
code=int(fields[0]);report=dict(task_id=task,node=node,sequence=sequence,uid=1004,gid=1008,
    original_exit_code=code,original_exit=raw.decode(),original_exit_identity_matches=True,
    arrays_read=False,scientific_execution=False)
if code:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='FAILED_NEW_PARENT_ORIGINAL_EXIT_ONLY',log_bytes=size,log_tail=tail.decode('utf-8','replace'))
else:
    path=pathlib.Path(output)/'complete.json'
    with path.open('rb') as stream:body=stream.read(65537)
    if not 0<len(body)<=65536:raise RuntimeError('new parent complete missing/oversized')
    value=json.loads(body)
    expected=dict(schema='stage1_v10k_parent_reconciliation_scheduleurm_20261020_r1',
        state='PARENT_SCALAR_COMPARISON_COMPLETE_PENDING_INDEPENDENT_ACCEPTANCE',
        scheduler_task_id=task,node=node,sequence=sequence,uid=1004,gid=1008)
    if any(value.get(key)!=want for key,want in expected.items()):
        raise RuntimeError('new parent original publication identity differs')
    report.update(state='NEW_PARENT_SMALL_ORIGINAL_CAPTURED_ONLY',remote_path=str(path),
        bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>131072:raise RuntimeError('parent small original response exceeds128KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def candidates():
    receipts, prepared = dispatch.load("receipts"), dispatch.load("prepared")
    if ([row.get("sequence") for row in receipts] != [2, 4]
            or [row.get("task_id") for row in receipts] != [TASKS[2], TASKS[4]]
            or prepared.get("state") != "TWO_FIXED_PARENT_COMPARISONS_PREPARED_NOT_SUBMITTED"
            or len(prepared.get("tasks", [])) != 2):
        raise RuntimeError("exact seq2/4 sole receipts and preparation required")
    tasks = dispatch.records.exact_queue_records(list(TASKS.values()))
    selected = []
    for receipt, original in zip(receipts, prepared["tasks"]):
        sequence = receipt["sequence"]
        task = tasks[TASKS[sequence]]
        if (original != dispatch.task(sequence, original["allowed_nodes"])
                or any(receipt.get(key) != value for key, value in original.items())
                or receipt.get("state") != "NEW_PARENT_COMPARISON_SUBMITTED_ONLY"
                or (task.get("signature"), task.get("cwd"), task.get("cmd")) != (
                    original["signature"], dispatch.ROOT, original["command"])):
            raise RuntimeError("original fixed parent queue/receipt/command differs")
        if task.get("status") in ("done", "failed"):
            if (task.get("node") not in original["allowed_nodes"]
                    or not task.get("exit_status_path") or not task.get("exit_status_token") or not task.get("log_path")):
                raise RuntimeError("new parent original launch identity missing")
        selected.append((receipt, task))
    return selected if all(task.get("status") in ("done", "failed") for _, task in selected) else None


def run():
    if Path.cwd().resolve() != dispatch.LOCAL.resolve() or DESTINATION.exists():
        raise RuntimeError("canonical cwd and unused parent original destination required")
    selected = candidates()
    if selected is None:
        return dict(state="PARENTS_NOT_BOTH_TERMINAL_NO_INTENT_NO_SESSION", scientific_acceptance=False)
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", targets=[dict(sequence=r["sequence"], task_id=t["id"],
        node=t["node"]) for r, t in selected], files_per_success=1, bytes_per_complete_max=65536,
        bytes_per_failed_log_tail_max=4096, arrays_read=False, new_hashes=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    originals = []
    with dispatch.KeyObservationSession(keys) as session:
        for receipt, task in selected:
            sequence, label = receipt["sequence"], "sequence" + str(receipt["sequence"])
            command = dispatch.transport.python_command(SOURCE, task["node"], task["id"], task["exit_status_path"],
                task["exit_status_token"], task["log_path"], receipt["output"], str(sequence),
                environment={"PYTHONDONTWRITEBYTECODE": "1"})
            reply = session.node(task["node"], command, timeout=35)
            save(label + "_result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 131072:
                raise RuntimeError("selected parent readback incomplete; no later request or replay")
            observed = json.loads(reply.stdout)
            if (observed.get("task_id"), observed.get("node"), observed.get("sequence"), observed.get("uid"),
                    observed.get("gid"), observed.get("arrays_read"), observed.get("scientific_execution"),
                    observed.get("original_exit_identity_matches")) != (
                    task["id"], task["node"], sequence, 1004, 1008, False, False, True):
                raise RuntimeError("new parent original capture scope differs")
            if observed["original_exit_code"] != 0:
                save(label + "_failure", observed)
                raise RuntimeError("new parent original exit nonzero; retain failure and stop later request")
            if observed.get("state") != "NEW_PARENT_SMALL_ORIGINAL_CAPTURED_ONLY":
                raise RuntimeError("parent original state differs")
            body = base64.b64decode(observed["data_base64"], validate=True)
            if (len(body) != observed["bytes"] or not 0 < len(body) <= 65536
                    or observed["remote_path"] != receipt["output"] + "/complete.json"):
                raise RuntimeError("parent retained original path/length differs")
            directory = DESTINATION / label
            directory.mkdir(parents=True)
            path = directory / "complete.json"
            with path.open("xb") as stream:
                stream.write(body)
            if path.read_bytes() != body:
                raise RuntimeError("parent first original copy bytes differ")
            originals.append(dict(sequence=sequence, task_id=task["id"], node=task["node"], bytes=len(body),
                local_path=str(path.relative_to(dispatch.LOCAL)).replace("\\", "/"), first_copy_bytes_compared=True))
    report = dict(state="TWO_PARENT_FIRST_SMALL_ORIGINALS_COPIED_PENDING_ACCEPTANCE", originals=originals,
        bytes=sum(item["bytes"] for item in originals), arrays_read=False, new_hashes=False, scientific_acceptance=False)
    save("disposition", report)
    return report


if __name__ == "__main__":
    code = 2
    try:
        if sys.argv[1:] != ["--execute"]:
            raise RuntimeError("explicit execute required")
        report = run()
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_PARENT_READBACK_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
        save("failure_disposition", report)
    finally:
        for name in dispatch.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    print(json.dumps(report, sort_keys=True))
    sys.exit(code)
