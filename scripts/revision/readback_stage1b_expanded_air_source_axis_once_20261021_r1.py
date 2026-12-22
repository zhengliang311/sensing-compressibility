"""First four fixed small originals; source metadata is not training acceptance."""
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_expanded_air_source_axis_once_20261021_r1 as dispatch

IDS = ("t18094", "t18095", "t18096", "t18097")
BASE = dispatch.LOCAL / ("logs/" + dispatch.NAME + ".readback")
DESTINATION = dispatch.LOCAL / ("logs/" + dispatch.NAME + ".originals")
SOURCE = r'''
import base64,json,math,os,pathlib,socket,sys
node,task,key,exit_path,token,log_path,output=sys.argv[1:8];expected=json.loads(sys.argv[8])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('air-source original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('air-source original exit missing/oversized')
fields=raw.decode().strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('air-source original exit token differs')
code=int(fields[0]);finished=float(fields[1])
if not math.isfinite(finished) or finished<=0:raise RuntimeError('air-source original exit time differs')
report=dict(task_id=task,node=node,key=key,uid=1004,gid=1008,exit_status_path=exit_path,log_path=log_path,
    original_exit=raw.decode(),original_exit_code=code,original_exit_identity_matches=True,
    arrays_or_csv_read=False,source_or_header_revalidation=False,scientific_acceptance=False)
if code:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='FAILED_SOURCE_AXIS_ORIGINAL_EXIT_LOG_ONLY',log_bytes=size,
        original_log_tail=tail.decode('utf-8','replace'),complete_json_read=False)
else:
    path=pathlib.Path(output)/'complete.json'
    with path.open('rb') as stream:body=stream.read(16385)
    if not 0<len(body)<=16384:raise RuntimeError('source-axis complete missing/oversized')
    value=json.loads(body)
    for name,wanted in expected.items():
        if value.get(name)!=wanted:raise RuntimeError('source-axis original identity/scope differs: '+name)
    facts=value['facts'];count=facts.get('physical_candidate_stations');rows=facts.get('metadata_rows')
    if type(count) is not int or type(rows) is not int or not 0<count<=rows<=20000:raise RuntimeError('source-axis actual physical counts invalid')
    if value['family']=='EPA':
        if facts.get('source_unit')!='Micrograms/cubic meter (LC)' or facts.get('declared_frequency')!='hour':raise RuntimeError('EPA declared unit/calendar differs')
        if rows!=count or facts.get('original_pickle_body_opened') is not False or facts.get('original_values_shape')!='UNOBSERVED' or facts.get('pickle_axis_matches_metadata')!='UNOBSERVED_PENDING_TRAIN_PREFIX_BINDING':
            raise RuntimeError('EPA metadata-only result promoted unobserved pickle axes')
    else:
        if facts.get('source_unit')!='ug/m3' or facts.get('frequency')!='hour':raise RuntimeError('EEA observed unit/frequency differs')
        unique,duplicates=facts.get('unique_sampling_points'),facts.get('duplicate_sampling_rows_not_reweighted')
        if type(unique) is not int or type(duplicates) is not int or unique<count or duplicates<0 or unique+duplicates!=rows or facts.get('original_header_files_checked')!=unique:
            raise RuntimeError('EEA source mapping/header coverage differs')
        if facts.get('original_values_shape')!=[61368] or facts.get('original_values_dtype')!='float32' or facts.get('stored_timestamps_present') is not False:
            raise RuntimeError('EEA original header/calendar representation differs')
    if facts.get('observational_values_decoded') is not False or facts.get('validation_future_objects_mechanically_deserialized') is not False:
        raise RuntimeError('source metadata task opened observational bodies')
    report.update(state='SOURCE_AXIS_SMALL_ORIGINAL_CAPTURED_ONLY',remote_path=str(path),bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>32768:raise RuntimeError('source-axis retained original response exceeds32KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def candidates():
    receipts = dispatch.load("receipts")
    prepared = dispatch.load("prepared")
    if (tuple(row.get("task_id") for row in receipts) != IDS
            or tuple(row.get("key") for row in receipts) != dispatch.KEYS
            or prepared.get("state") != "FOUR_SOURCE_AXIS_SHARDS_PREPARED_NOT_SUBMITTED"
            or prepared.get("tasks") != [dispatch.description(key, prepared["allowed_nodes"]) for key in dispatch.KEYS]):
        raise RuntimeError("four fixed actual source-axis receipts/prepared coordinates required")
    records = dispatch.records.exact_queue_records(list(IDS))
    selected, all_terminal = [], True
    for receipt, original in zip(receipts, prepared["tasks"]):
        if ({key: receipt.get(key) for key in original} != original
                or receipt.get("state") != "SOURCE_AXIS_TASK_SUBMITTED_ONLY" or receipt.get("scientific_acceptance") is not False):
            raise RuntimeError("source-axis receipt differs from its sole prepared command")
        task = records[receipt["task_id"]]
        if (task.get("id"), task.get("signature"), task.get("cmd"), task.get("cwd")) != (
                receipt["task_id"], original["signature"], original["command"], dispatch.ROOT):
            raise RuntimeError("source-axis original scheduler identity differs")
        if task.get("status") not in ("done", "failed") or type(task.get("exit_code")) is not int:
            all_terminal = False
        elif task.get("node") not in original["allowed_nodes"] or any(
                not isinstance(task.get(key), str) or not task[key] for key in ("exit_status_path", "exit_status_token", "log_path")):
            raise RuntimeError("source-axis original terminal node/exit/token/log missing")
        selected.append((receipt, task))
    return selected if all_terminal else None


def expected_complete(receipt, task):
    config = json.loads((dispatch.LOCAL / ("configs/" + dispatch.NAME + ".json")).read_text(encoding="utf-8"))
    case = next(row for row in config["cases"] if row["key"] == receipt["key"])
    return dict(schema=dispatch.NAME,
        state="INPUT_METADATA_ONLY_PENDING_TRAIN_PREFIX_BINDING" if case["family"] == "EPA" else "SOURCE_PHYSICAL_AXIS_AND_HEADER_CLOSED_ONLY",
        case=case["key"], family=case["family"], view=case["view"],
        source_metadata=case["source_root"] + "/" + case["metadata"],
        physical_axis_file=receipt["output"] + "/physical_axis.csv", node=task["node"], scheduler_task_id=task["id"], uid=1004, gid=1008,
        runtime=dict(python="3.10.14", dependencies="stdlib_only"),
        time_roles=dict(training=[2018, 2019, 2020, 2021], validation=[2022], future=[2023, 2024]),
        whole_window_completeness_or_max_gap_used=False, source_observation_statistics_calculated=False,
        training_qualification_or_imputation=False, graph_or_spectral_computation=False,
        validation_or_future_numeric_operations=False, scientific_acceptance=False, source_files_modified=False, new_hashes=False)


def run():
    if (Path.cwd().resolve() != dispatch.LOCAL.resolve() or DESTINATION.exists()
            or Path(str(BASE) + ".intent.json").exists()):
        raise RuntimeError("canonical cwd and unused one-shot original destination/consumer required")
    selected = candidates()
    if selected is None:
        return dict(state="FOUR_SOURCE_AXIS_TASKS_NOT_ALL_TERMINAL_NO_SESSION", scientific_acceptance=False)
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", task_ids=list(IDS), files_per_task=1,
        original_bytes_per_file_max=16384, failure_log_tail_max=4096, arrays_or_csv_read=False, new_hashes=False))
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
                raise RuntimeError("source-axis selected original request incomplete; no later request or replay")
            observed = json.loads(reply.stdout)
            if (observed.get("task_id"), observed.get("node"), observed.get("key"), observed.get("uid"), observed.get("gid"),
                    observed.get("exit_status_path"), observed.get("log_path"), observed.get("original_exit_identity_matches"),
                    observed.get("arrays_or_csv_read"), observed.get("source_or_header_revalidation")) != (
                    task["id"], task["node"], key, 1004, 1008, task["exit_status_path"], task["log_path"], True, False, False):
                raise RuntimeError("source-axis retained original identity/scope differs")
            fields = observed.get("original_exit", "").strip().split("\t")
            if len(fields) != 3 or fields[2] != task["exit_status_token"] or int(fields[0]) != observed.get("original_exit_code"):
                raise RuntimeError("source-axis retained original exit token differs")
            if observed["original_exit_code"]:
                if (observed.get("state") != "FAILED_SOURCE_AXIS_ORIGINAL_EXIT_LOG_ONLY"
                        or observed.get("complete_json_read") is not False
                        or not isinstance(observed.get("original_log_tail"), str)
                        or len(observed["original_log_tail"].encode("utf-8")) > 12288):
                    raise RuntimeError("source-axis original failure evidence incomplete; stop later requests")
                save(key + "_failure", observed)
                failures.append(dict(key=key, task_id=task["id"], node=task["node"],
                    original_exit_code=observed["original_exit_code"], cached_exit_code=task["exit_code"],
                    retained_evidence=str(BASE.relative_to(dispatch.LOCAL)).replace("\\", "/") + "." + key + "_failure.json"))
                continue  # A matched scientific/job failure is not a failed transport request.
            body = base64.b64decode(observed["data_base64"], validate=True)
            if (observed.get("state") != "SOURCE_AXIS_SMALL_ORIGINAL_CAPTURED_ONLY" or not 0 < len(body) <= 16384
                    or len(body) != observed["bytes"] or observed["remote_path"] != receipt["output"] + "/complete.json"):
                raise RuntimeError("source-axis bounded first original bytes/path differ")
            path = DESTINATION / (key + "__complete.json")
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(body)
            if path.read_bytes() != body:
                raise RuntimeError("source-axis first original byte comparison differs")
            originals.append(dict(key=key, task_id=task["id"], node=task["node"], bytes=len(body),
                original_exit_code=0, cached_exit_code=task["exit_code"], first_copy_bytes_compared=True,
                local_path=str(path.relative_to(dispatch.LOCAL)).replace("\\", "/")))
    report = dict(state="FOUR_SOURCE_METADATA_TERMINAL_CAPTURES_COMPLETE_PENDING_FOCUSED_REVIEW", originals=originals, failures=failures,
        bytes=sum(row["bytes"] for row in originals), arrays_or_csv_read=False, new_hashes=False,
        epa_actual_pickle_axes_dates_shapes_still_unobserved=True, eea_observation_values_unread=True,
        training_acceptance=False, scientific_acceptance=False, global_count_changes=False)
    save("disposition", report)
    return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--execute"]:
            raise RuntimeError("explicit fixed four-original readback required")
        report = run(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_SOURCE_AXIS_READBACK_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
        save("failure_disposition", report)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
