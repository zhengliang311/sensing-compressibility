"""First small software-probe original; no static cache is downloaded."""
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_l5_tamu_pickle_probe_once_20261020_r4 as dispatch

BASE = dispatch.LOCAL / ("logs/" + dispatch.NAME + ".readback")
DESTINATION = dispatch.LOCAL / ("logs/" + dispatch.NAME + ".original")
SOURCE = r'''
import base64,json,os,pathlib,socket,sys
node,task,exit_path,token,log_path,output=sys.argv[1:7]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('probe original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('probe original exit absent/oversized')
fields=raw.decode().strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('probe original token differs')
report=dict(task_id=task,node=node,uid=1004,gid=1008,original_exit=raw.decode(),original_exit_code=int(fields[0]),original_exit_identity_matches=True,arrays_downloaded=False)
if report['original_exit_code']:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='TAMU_PICKLE_PROBE_ORIGINAL_FAILED',log_tail=tail.decode('utf-8','replace'))
else:
    path=pathlib.Path(output)/'complete.json'
    with path.open('rb') as stream:body=stream.read(8193)
    if not 0<len(body)<=8192:raise RuntimeError('probe original complete absent/oversized')
    value=json.loads(body)
    if (value.get('schema'),value.get('state'),value.get('scheduler_task_id'),value.get('node'),value.get('uid'),value.get('gid'))!=('stage1_l5_tamu_pickle_probe_20261020_r4','TAMU_PICKLE_SOFTWARE_PROBE_PUBLISHED_ONLY',task,node,1004,1008):raise RuntimeError('probe original task/source differs')
    for key in ('compatibility_patch_applied','source_cache_modified','dtype_metadata_discarded','arrays_published','eigensolve','graph_refit','projection','baseline_recomputed','new_hashes_computed','scientific_acceptance'):
        if value.get(key) is not False:raise RuntimeError('software probe scope differs: '+key)
    if [row.get('case') for row in value.get('observations',[])]!=['tamu_load','tamu_v2k']:raise RuntimeError('probe original two-cache coordinates differ')
    report.update(state='TAMU_PICKLE_PROBE_SMALL_ORIGINAL_CAPTURED_ONLY',remote_path=str(path),bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
print(json.dumps(report,sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def run():
    prepared = json.loads(Path(str(dispatch.BASE) + ".prepared.json").read_text(encoding="utf-8"))
    receipt = json.loads(Path(str(dispatch.BASE) + ".submission_receipt.json").read_text(encoding="utf-8"))
    item = prepared["task"]
    if (not item["allowed_nodes"] or any(node not in dispatch.NODES for node in item["allowed_nodes"])
            or item != dispatch.task(item["allowed_nodes"])
            or receipt != dict(item, state="ONE_TAMU_PICKLE_SOFTWARE_PROBE_SUBMITTED_NOT_SCIENCE", task_id=receipt["task_id"], scientific_acceptance=False)):
        raise RuntimeError("sole software-probe original receipt differs")
    row = dispatch.shared.records.exact_queue_records([receipt["task_id"]])[receipt["task_id"]]
    if (row.get("signature"), row.get("cwd"), row.get("cmd")) != (item["signature"], dispatch.ROOT, item["command"]):
        raise RuntimeError("probe original command differs")
    if row.get("status") not in ("done", "failed"):
        return dict(state="TAMU_PICKLE_PROBE_NOT_TERMINAL_NO_SESSION", scientific_acceptance=False)
    if row.get("node") not in item["allowed_nodes"] or any(not row.get(key) for key in ("exit_status_path", "exit_status_token", "log_path")):
        raise RuntimeError("probe original launch binding absent")
    if DESTINATION.exists():
        raise RuntimeError("probe first originals destination occupied")
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", task_id=row["id"], node=row["node"], bytes_max=8192, cache_read=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with dispatch.shared.KeyObservationSession(keys) as session:
        command = dispatch.shared.transport.python_command(SOURCE, row["node"], row["id"], row["exit_status_path"], row["exit_status_token"], row["log_path"], dispatch.OUTPUT, environment={"PYTHONDONTWRITEBYTECODE": "1"})
        reply = session.node(row["node"], command, timeout=35)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 16384:
            raise RuntimeError("probe original request incomplete; no later request or replay")
        observed = json.loads(reply.stdout)
    if (observed.get("task_id"), observed.get("node"), observed.get("original_exit_identity_matches")) != (row["id"], row["node"], True):
        raise RuntimeError("probe original captured identity differs")
    if observed["original_exit_code"]:
        save("failure", observed)
        return dict(state="TAMU_PICKLE_PROBE_ORIGINAL_FAILURE_RETAINED", task_id=row["id"], scientific_acceptance=False)
    body = base64.b64decode(observed["data_base64"], validate=True)
    if observed.get("state") != "TAMU_PICKLE_PROBE_SMALL_ORIGINAL_CAPTURED_ONLY" or not 0<len(body)<=8192 or len(body)!=observed["bytes"] or observed["remote_path"]!=dispatch.OUTPUT+"/complete.json":
        raise RuntimeError("probe original bounded path/bytes differs")
    DESTINATION.mkdir()
    path = DESTINATION / "complete.json"
    with path.open("xb") as stream:
        stream.write(body)
    if path.read_bytes() != body:
        raise RuntimeError("probe first original byte comparison differs")
    return dict(state="TAMU_PICKLE_PROBE_FIRST_SOFTWARE_ORIGINAL_COPIED_ONLY", task_id=row["id"], node=row["node"],
        local_path=str(path.relative_to(dispatch.LOCAL)).replace("\\", "/"), bytes=len(body), first_copy_bytes_compared=True,
        arrays_downloaded=False, scientific_acceptance=False)


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--execute"] or Path.cwd().resolve() != dispatch.LOCAL.resolve():
            raise RuntimeError("canonical cwd and explicit execute required")
        report = run(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_TAMU_PICKLE_PROBE_READBACK_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for key in dispatch.shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key, None)
    save("disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())


