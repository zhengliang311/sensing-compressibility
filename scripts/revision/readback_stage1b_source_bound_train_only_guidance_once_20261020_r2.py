"""First small source-bound guidance originals for the five sole actual tasks."""
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_source_bound_train_only_guidance_once_20261020_r2 as dispatch

BASE = dispatch.LOCAL / "logs/stage1b_source_bound_train_only_guidance_readback_20261020_r2"
DESTINATION = dispatch.LOCAL / "logs/stage1b_source_bound_train_only_guidance_originals_20261020_r2"
SOURCE = r'''
import base64,json,os,pathlib,socket,sys
node,task,exit_path,token,log_path,output,case=sys.argv[1:8];definition=json.loads(sys.argv[8])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('guidance original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('guidance original exit missing/oversized')
fields=raw.decode().strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('guidance original launch token differs')
code=int(fields[0]);report=dict(task_id=task,node=node,case=case,uid=1004,gid=1008,original_exit_code=code,original_exit=raw.decode(),original_exit_identity_matches=True,arrays_read=False)
if code:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='FAILED_GUIDANCE_ORIGINAL_EXIT_ONLY',log_bytes=size,log_tail=tail.decode('utf-8','replace'))
else:
    path=pathlib.Path(output)/'complete.json'
    with path.open('rb') as stream:body=stream.read(16385)
    if not 0<len(body)<=16384:raise RuntimeError('guidance complete missing/oversized')
    value=json.loads(body)
    for key,wanted in dict(schema='stage1b_source_bound_train_only_guidance_20261020_r2',state='SOURCE_BOUND_TRAIN_ONLY_DEPLOYMENT_GUIDANCE_PUBLISHED',case=case,scale_id=definition['scale_id'],view='full_training',N=definition['N'],K_op=definition['K_op'],graph_task=definition['graph_task'],ranking_task=definition['ranking_task'],scheduler_task_id=task,node=node,uid=1004,gid=1008,source_definition=definition).items():
        if type(value.get(key)) is not type(wanted) or value[key]!=wanted:raise RuntimeError('guidance original task/source/dimension differs: '+key)
    summary=value['summary']
    for key,wanted in dict(physical_id_dtype=definition['physical_id_dtype'],row_index_dtype='int64',low_frequency_basis_shape=[definition['N'],definition['K_op']],normalized_operator_shape=[definition['N'],definition['N']],original_axis_join=True,original_ranked_id_join=True,complete_saved_ranking_consumed=True,graph_signal_guidance_loaded=True,sample_lmmse_guidance_loaded=True,original_analysis_center_loaded=True,fitted_parameter_names=sorted(definition['preprocessing']['fitted_parameter_files'])).items():
        if type(summary.get(key)) is not type(wanted) or summary[key]!=wanted:raise RuntimeError('guidance new source join/consumer differs: '+key)
    for key in ('arrays_copied_or_republished','new_hashes_computed','graph_refit','eigensolve_run','ranking_recomputed','K_reselected','original_numerical_acceptance_repeated','observation_or_held_or_future_arrays_read','stage2_work_order_or_target_domain_claimed','stage2_science_run','complete_stage1b_mechanism','scientific_acceptance'):
        if value.get(key) is not False:raise RuntimeError('guidance scope differs: '+key)
    report.update(state='GUIDANCE_SMALL_ORIGINAL_CAPTURED_ONLY',remote_path=str(path),bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>32768:raise RuntimeError('guidance original response exceeds32KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def candidates():
    receipts = json.loads(Path(str(dispatch.BASE) + ".receipts.json").read_text(encoding="utf-8"))
    prepared = json.loads(Path(str(dispatch.BASE) + ".prepared.json").read_text(encoding="utf-8"))
    if (type(receipts) is not list or len(receipts) != 5 or [r.get("case") for r in receipts] != list(dispatch.CASES)
            or prepared.get("state") != "FIVE_GUIDANCE_JOINS_PREPARED_NOT_SUBMITTED"
            or prepared.get("source_bindings") != {case: dispatch.worker.definition(case) for case in dispatch.CASES}):
        raise RuntimeError("five sole actual guidance receipts and fixed own-source definitions required")
    nodes = prepared["tasks"][0]["allowed_nodes"]
    if not nodes or any(node not in dispatch.NODES for node in nodes) or prepared["tasks"] != [dispatch.task(case, nodes) for case in dispatch.CASES]:
        raise RuntimeError("original five prepared guidance commands differ")
    records = dispatch.shared.records.exact_queue_records([r["task_id"] for r in receipts])
    selected, all_terminal = [], True
    for receipt, original in zip(receipts, prepared["tasks"]):
        if ({key: receipt.get(key) for key in original} != original
                or receipt.get("state") != "GUIDANCE_JOIN_SUBMITTED_NOT_ACCEPTED" or receipt.get("scientific_acceptance") is not False):
            raise RuntimeError("guidance sole receipt differs from original prepared command")
        record = records[receipt["task_id"]]
        if (record.get("id"), record.get("signature"), record.get("cwd"), record.get("cmd")) != (receipt["task_id"], original["signature"], dispatch.ROOT, original["command"]):
            raise RuntimeError("guidance original queue task/command differs")
        if record.get("status") not in ("done", "failed"):
            all_terminal = False
        elif (record.get("node") not in nodes or any(not isinstance(record.get(key), str) or not record[key] for key in ("exit_status_path", "exit_status_token", "log_path"))):
            raise RuntimeError("terminal guidance original exit/token/log identity missing")
        selected.append((receipt, record))
    return selected if all_terminal else None


def run():
    if Path.cwd().resolve() != dispatch.LOCAL.resolve() or DESTINATION.exists():
        raise RuntimeError("canonical cwd and unused guidance originals destination required")
    selected = candidates()
    if selected is None:
        return dict(state="GUIDANCE_TASKS_NOT_ALL_TERMINAL_NO_SESSION", scientific_acceptance=False)
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", targets=[dict(case=r["case"], task_id=t["id"], node=t["node"]) for r, t in selected],
        files_per_task=1, bytes_per_file_max=16384, arrays_read=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    originals = []
    with dispatch.shared.KeyObservationSession(keys) as session:
        for receipt, task in selected:
            case = receipt["case"]
            command = dispatch.shared.transport.python_command(SOURCE, task["node"], task["id"], task["exit_status_path"], task["exit_status_token"], task["log_path"], receipt["output"], case,
                json.dumps(dispatch.worker.definition(case)), environment={"PYTHONDONTWRITEBYTECODE": "1"})
            reply = session.node(task["node"], command, timeout=35)
            save(case + "_result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:
                raise RuntimeError("guidance selected request incomplete; no later request or replay")
            observed = json.loads(reply.stdout)
            if (observed.get("task_id"), observed.get("node"), observed.get("case"), observed.get("uid"), observed.get("gid"), observed.get("arrays_read"), observed.get("original_exit_identity_matches")) != (task["id"], task["node"], case, 1004, 1008, False, True):
                raise RuntimeError("guidance original capture scope differs")
            if observed["original_exit_code"] != 0:
                save(case + "_failure", observed)
                raise RuntimeError("guidance original exit nonzero; preserve and stop later requests")
            if observed.get("state") != "GUIDANCE_SMALL_ORIGINAL_CAPTURED_ONLY":
                raise RuntimeError("guidance original small capture state differs")
            body = base64.b64decode(observed["data_base64"], validate=True)
            if not 0 < len(body) <= 16384 or len(body) != observed["bytes"] or observed["remote_path"] != receipt["output"] + "/complete.json":
                raise RuntimeError("guidance original path/bounded bytes differ")
            directory = DESTINATION / case; directory.mkdir(parents=True)
            path = directory / "complete.json"
            with path.open("xb") as stream: stream.write(body)
            if path.read_bytes() != body:
                raise RuntimeError("guidance first small original copy differs")
            originals.append(dict(case=case, task_id=task["id"], node=task["node"], bytes=len(body),
                local_path=str(path.relative_to(dispatch.LOCAL)).replace("\\", "/"), first_copy_bytes_compared=True))
    report = dict(state="FIVE_GUIDANCE_FIRST_SMALL_ORIGINALS_COPIED_PENDING_ACCEPTANCE", originals=originals,
        bytes=sum(item["bytes"] for item in originals), arrays_read=False, scientific_acceptance=False)
    save("disposition", report)
    return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--execute"]:
            raise RuntimeError("explicit execute required")
        report = run(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_GUIDANCE_READBACK_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
        save("failure_disposition", report)
    finally:
        for name in dispatch.shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
