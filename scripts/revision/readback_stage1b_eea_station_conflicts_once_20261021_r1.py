"""Only two fixed EEA diagnostic originals; full conflict details stay remote."""
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_eea_station_conflicts_once_20261021_r1 as dispatch

IDS = ("t18101", "t18102")
BASE = dispatch.LOCAL / ("logs/" + dispatch.NAME + ".readback")
DESTINATION = dispatch.LOCAL / ("logs/" + dispatch.NAME + ".originals")
SOURCE = r'''
import base64,json,math,os,pathlib,socket,sys
node,task,key,exit_path,token,log_path,output=sys.argv[1:8];expected=json.loads(sys.argv[8])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('EEA diagnostic original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('EEA diagnostic original exit missing/oversized')
fields=raw.decode().strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('EEA diagnostic original exit token differs')
code=int(fields[0]);finished=float(fields[1])
if not math.isfinite(finished) or finished<=0:raise RuntimeError('EEA diagnostic original exit time differs')
report=dict(task_id=task,node=node,key=key,uid=1004,gid=1008,original_exit=raw.decode(),original_exit_code=code,
    original_exit_identity_matches=True,source_csv_header_values_or_details_read=False,scientific_acceptance=False)
if code:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='EEA_DIAGNOSTIC_ORIGINAL_FAILURE_LOG_ONLY',complete_json_read=False,
        original_log_bytes=size,original_log_tail=tail.decode('utf-8','replace'))
else:
    path=pathlib.Path(output)/'complete.json'
    with path.open('rb') as stream:body=stream.read(16385)
    if not 0<len(body)<=16384:raise RuntimeError('EEA diagnostic complete missing/oversized')
    value=json.loads(body)
    for name,wanted in expected.items():
        if value.get(name)!=wanted:raise RuntimeError('EEA diagnostic original identity/scope differs: '+name)
    summary=value.get('summary',{})
    for name in ('metadata_rows','distinct_eoi_station_keys','unique_sampling_points','conflicting_station_keys',
            'numeric_coordinate_conflict_station_keys','country_conflict_station_keys',
            'same_numeric_coordinates_different_text_station_keys','sampling_points_with_multiple_eoi_keys'):
        if type(summary.get(name)) is not int or not 0<=summary[name]<=20000:raise RuntimeError('EEA diagnostic count invalid: '+name)
    if not 0<summary['distinct_eoi_station_keys']<=summary['metadata_rows']:raise RuntimeError('EEA diagnostic row/station count inconsistent')
    if summary.get('no_automatic_rounding_tolerance') is not True or summary.get('no_coordinate_selection_or_merge') is not True:
        raise RuntimeError('EEA diagnostic silently merged/selected coordinates')
    report.update(state='EEA_DIAGNOSTIC_SMALL_ORIGINAL_CAPTURED_ONLY',remote_path=str(path),
        bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>32768:raise RuntimeError('EEA diagnostic retained response exceeds32KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def candidates():
    receipts, prepared = dispatch.load("receipts"), dispatch.load("prepared")
    if (tuple(row.get("task_id") for row in receipts) != IDS
            or tuple(row.get("key") for row in receipts) != tuple(dispatch.worker.CASES)
            or prepared.get("state") != "TWO_EEA_METADATA_DIAGNOSTICS_PREPARED_NOT_SUBMITTED"
            or prepared.get("tasks") != [dispatch.description(key, prepared["allowed_nodes"]) for key in dispatch.worker.CASES]):
        raise RuntimeError("two fixed actual EEA diagnostic receipts/prepared tasks required")
    records = dispatch.records.exact_queue_records(list(IDS))
    selected, terminal = [], True
    for receipt, original in zip(receipts, prepared["tasks"]):
        if ({key: receipt.get(key) for key in original} != original or receipt.get("state") != "NEW_EEA_METADATA_DIAGNOSTIC_SUBMITTED_ONLY"
                or receipt.get("scientific_acceptance") is not False):
            raise RuntimeError("EEA diagnostic sole receipt differs")
        task = records[receipt["task_id"]]
        if (task.get("id"), task.get("signature"), task.get("cmd"), task.get("cwd")) != (
                receipt["task_id"], original["signature"], original["command"], dispatch.ROOT):
            raise RuntimeError("EEA diagnostic exact original scheduler identity differs")
        if task.get("status") not in ("done", "failed") or type(task.get("exit_code")) is not int:
            terminal = False
        elif task.get("node") not in original["allowed_nodes"] or any(not isinstance(task.get(key), str) or not task[key]
                for key in ("exit_status_path", "exit_status_token", "log_path")):
            raise RuntimeError("EEA diagnostic original terminal node/exit/log identity missing")
        selected.append((receipt, task))
    return selected if terminal else None


def expected_complete(receipt, task):
    key = receipt["key"]
    return dict(schema=dispatch.NAME, state="EEA_STATION_CONFLICT_METADATA_DIAGNOSIS_ONLY", case=key,
        source=dispatch.worker.metadata_path(key).as_posix(), source_bytes=dispatch.worker.CASES[key][1],
        linked_failed_task=dispatch.worker.CASES[key][2], scheduler_task_id=task["id"], node=task["node"], uid=1004, gid=1008,
        full_details_server_only=receipt["output"] + "/details.json", scientific_acceptance=False,
        source_axis_accepted=False, training_acceptance=False, original_failed_tasks_replayed=False,
        original_source_modified=False, series_or_header_or_values_opened=False, new_hashes=False)


def run():
    if (Path.cwd().resolve() != dispatch.LOCAL.resolve() or DESTINATION.exists() or Path(str(BASE) + ".intent.json").exists()):
        raise RuntimeError("canonical cwd and unused EEA diagnostic original consumer/destination required")
    selected = candidates()
    if selected is None:
        return dict(state="TWO_EEA_DIAGNOSTICS_NOT_TERMINAL_NO_SESSION", scientific_acceptance=False)
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", task_ids=list(IDS), complete_per_task_max=16384,
        full_details_or_sources_read=False, new_hashes=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    originals, failures = [], []
    with dispatch.access.KeyObservationSession(keys) as session:
        for receipt, task in selected:
            key = receipt["key"]
            command = dispatch.access.transport.python_command(SOURCE, task["node"], task["id"], key,
                task["exit_status_path"], task["exit_status_token"], task["log_path"], receipt["output"],
                json.dumps(expected_complete(receipt, task)), environment={"PYTHONDONTWRITEBYTECODE": "1"})
            reply = session.node(task["node"], command, timeout=35)
            save(key + "_result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:
                raise RuntimeError("EEA diagnostic selected request incomplete; no later request/replay")
            observed = json.loads(reply.stdout)
            if (observed.get("task_id"), observed.get("node"), observed.get("key"), observed.get("uid"), observed.get("gid"),
                    observed.get("original_exit_identity_matches"), observed.get("source_csv_header_values_or_details_read")) != (
                    task["id"], task["node"], key, 1004, 1008, True, False):
                raise RuntimeError("EEA diagnostic retained original identity/scope differs")
            fields = observed.get("original_exit", "").strip().split("\t")
            if len(fields) != 3 or fields[2] != task["exit_status_token"] or int(fields[0]) != observed.get("original_exit_code"):
                raise RuntimeError("EEA diagnostic retained original exit/token differs")
            if observed["original_exit_code"]:
                if observed.get("state") != "EEA_DIAGNOSTIC_ORIGINAL_FAILURE_LOG_ONLY" or observed.get("complete_json_read") is not False:
                    raise RuntimeError("EEA diagnostic original failure evidence incomplete")
                save(key + "_failure", observed); failures.append(dict(key=key, task_id=task["id"], original_exit_code=observed["original_exit_code"]))
                continue
            body = base64.b64decode(observed["data_base64"], validate=True)
            if (observed.get("state") != "EEA_DIAGNOSTIC_SMALL_ORIGINAL_CAPTURED_ONLY" or not 0 < len(body) <= 16384
                    or len(body) != observed["bytes"] or observed["remote_path"] != receipt["output"] + "/complete.json"):
                raise RuntimeError("EEA diagnostic bounded original path/bytes differ")
            path = DESTINATION / (key + "__complete.json"); path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(body)
            if path.read_bytes() != body:
                raise RuntimeError("EEA diagnostic first original byte comparison differs")
            originals.append(dict(key=key, task_id=task["id"], node=task["node"], bytes=len(body), original_exit_code=0,
                first_copy_bytes_compared=True, local_path=str(path.relative_to(dispatch.LOCAL)).replace("\\", "/")))
    report = dict(state="TWO_EEA_DIAGNOSTIC_TERMINAL_CAPTURES_COMPLETE_PENDING_INTERPRETATION", originals=originals, failures=failures,
        bytes=sum(row["bytes"] for row in originals), source_csv_header_values_or_details_read=False,
        scientific_acceptance=False, source_axis_accepted=False, training_acceptance=False, new_hashes=False)
    save("disposition", report); return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--execute"]:
            raise RuntimeError("explicit fixed two-original EEA diagnostic readback required")
        report = run(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_EEA_DIAGNOSTIC_READBACK_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc)); save("failure_disposition", report)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
