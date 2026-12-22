"""First bounded L5 originals; cache, eigenspaces and signal arrays stay remote."""
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_l5_missing_three_scales_once_20261020_r2 as dispatch

BASE = dispatch.LOCAL / "logs/stage1_l5_missing_three_scales_readback_20261020_r2"
DESTINATION = dispatch.LOCAL / "logs/stage1_l5_missing_three_scales_originals_20261020_r2"
SOURCE = r'''
import base64,json,os,pathlib,socket,sys
node,task,exit_path,token,log_path,output=sys.argv[1:7];target=json.loads(sys.argv[7]);item=json.loads(sys.argv[8])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('L5 original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('L5 original exit missing/oversized')
fields=raw.decode().strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('L5 original launch token differs')
code=int(fields[0]);report=dict(task_id=task,node=node,key=target['key'],uid=1004,gid=1008,original_exit_code=code,original_exit=raw.decode(),original_exit_identity_matches=True,arrays_read=False)
if code:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='FAILED_L5_ORIGINAL_EXIT_ONLY',log_bytes=size,log_tail=tail.decode('utf-8','replace'))
else:
    path=pathlib.Path(output)/'complete.json'
    with path.open('rb') as stream:body=stream.read(16385)
    if not 0<len(body)<=16384:raise RuntimeError('L5 complete missing/oversized')
    value=json.loads(body)
    for key,wanted in dict(schema='stage1_l5_missing_three_scales_20261020_r2',state='STATIC_L5_NATURAL_SHARD_CANDIDATE_PUBLISHED',target=target,scheduler_task_id=task,node=node,uid=1004,gid=1008,source_cache=item['cache'],N=item['N'],T=item['T'],n_modes_max=item['n_modes_max'],spectral_contract='parseval_full_lifted_projector_v2',decomposition_count=1,epsilon_decompositions_shared=True).items():
        if type(value.get(key)) is not type(wanted) or value[key]!=wanted:raise RuntimeError('L5 original source/task/coordinate differs: '+key)
    for key in ('graph_refit','static_baseline_recomputed','new_hashes_computed','arrays_published','stage1b_or_stage2_science','scientific_acceptance','global_count_promotion'):
        if value.get(key) is not False:raise RuntimeError('L5 original scope differs: '+key)
    if len(value.get('results',[]))!=4 or type(value.get('quality')) is not dict:raise RuntimeError('L5 original epsilon/quality record absent')
    report.update(state='L5_SMALL_ORIGINAL_CAPTURED_ONLY',remote_path=str(path),bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>32768:raise RuntimeError('L5 original response exceeds32KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def candidates():
    config, targets = dispatch.definition()
    receipts = json.loads(Path(str(dispatch.BASE) + ".receipts.json").read_text(encoding="utf-8"))
    prepared = json.loads(Path(str(dispatch.BASE) + ".prepared.json").read_text(encoding="utf-8"))
    if (prepared.get("state") != "THIRTY_THREE_NATURAL_L5_TASKS_PREPARED_NOT_SUBMITTED" or prepared.get("config") != config
            or prepared.get("targets") != targets or len(prepared.get("tasks", [])) != 33
            or type(receipts) is not list or len(receipts) != 33 or len({r["task_id"] for r in receipts}) != 33):
        raise RuntimeError("exact33 sole actual L5 receipts and fixed source coordinates required")
    records = dispatch.shared.records.exact_queue_records([row["task_id"] for row in receipts])
    selected, all_terminal = [], True
    for receipt, original, target in zip(receipts, prepared["tasks"], targets):
        nodes = original["allowed_nodes"]
        if (not nodes or any(node not in dispatch.NODES for node in nodes) or original != dispatch.task(target, nodes, config)
                or {key: receipt.get(key) for key in original} != original
                or receipt.get("state") != "NATURAL_L5_TASK_SUBMITTED_NOT_ACCEPTED" or receipt.get("scientific_acceptance") is not False):
            raise RuntimeError("L5 sole receipt differs from its original natural coordinate")
        row = records[receipt["task_id"]]
        if (row.get("id"), row.get("signature"), row.get("cwd"), row.get("cmd")) != (receipt["task_id"], original["signature"], dispatch.ROOT, original["command"]):
            raise RuntimeError("L5 original cached task/command differs")
        if row.get("status") not in ("done", "failed"):
            all_terminal = False
        elif row.get("node") not in nodes or any(not isinstance(row.get(key), str) or not row[key] for key in ("exit_status_path", "exit_status_token", "log_path")):
            raise RuntimeError("terminal L5 original exit/token/log identity missing")
        selected.append((receipt, row))
    return (config, selected) if all_terminal else None


def run():
    if Path.cwd().resolve() != dispatch.LOCAL.resolve() or DESTINATION.exists():
        raise RuntimeError("canonical cwd and unused first L5 originals destination required")
    result = candidates()
    if result is None:
        return dict(state="L5_TASKS_NOT_ALL_TERMINAL_NO_SESSION", scientific_acceptance=False)
    config, selected = result
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", targets=[dict(task_id=t["id"], node=t["node"], target=r["target"]) for r, t in selected],
        files_per_task=1, bytes_per_file_max=16384, arrays_read=False, global_count_promotion=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    originals = []
    with dispatch.shared.KeyObservationSession(keys) as session:
        for receipt, row in selected:
            target = receipt["target"]
            command = dispatch.shared.transport.python_command(SOURCE, row["node"], row["id"], row["exit_status_path"], row["exit_status_token"], row["log_path"], target["output"],
                json.dumps(target), json.dumps(config["cases"][target["case"]]), environment={"PYTHONDONTWRITEBYTECODE": "1"})
            reply = session.node(row["node"], command, timeout=35)
            save(target["key"] + "_result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:
                raise RuntimeError("L5 selected request incomplete; no later request or replay")
            observed = json.loads(reply.stdout)
            if (observed.get("task_id"), observed.get("node"), observed.get("key"), observed.get("uid"), observed.get("gid"), observed.get("arrays_read"), observed.get("original_exit_identity_matches")) != (row["id"], row["node"], target["key"], 1004, 1008, False, True):
                raise RuntimeError("L5 original capture scope differs")
            if observed["original_exit_code"] != 0:
                save(target["key"] + "_failure", observed)
                raise RuntimeError("L5 original exit nonzero; failure retained and later requests held")
            if observed.get("state") != "L5_SMALL_ORIGINAL_CAPTURED_ONLY":
                raise RuntimeError("L5 original small capture state differs")
            body = base64.b64decode(observed["data_base64"], validate=True)
            if not 0 < len(body) <= 16384 or len(body) != observed["bytes"] or observed["remote_path"] != target["output"] + "/complete.json":
                raise RuntimeError("L5 original bounded bytes/path differs")
            directory = DESTINATION / target["key"]; directory.mkdir(parents=True)
            path = directory / "complete.json"
            with path.open("xb") as stream: stream.write(body)
            if path.read_bytes() != body:
                raise RuntimeError("L5 first original byte comparison failed")
            originals.append(dict(key=target["key"], case=target["case"], task_id=row["id"], node=row["node"], bytes=len(body),
                local_path=str(path.relative_to(dispatch.LOCAL)).replace("\\", "/"), first_copy_bytes_compared=True))
    report = dict(state="THIRTY_THREE_L5_FIRST_SMALL_ORIGINALS_COPIED_PENDING_ACCEPTANCE", originals=originals,
        bytes=sum(row["bytes"] for row in originals), arrays_read=False, scientific_acceptance=False, global_count_promotion=False)
    save("disposition", report)
    return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--execute"]:
            raise RuntimeError("explicit execute required")
        report = run(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_L5_READBACK_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
        save("failure_disposition", report)
    finally:
        for name in dispatch.shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
