"""First two actual subset summaries; all source rows remain server-side."""
import base64
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_eea_conflict_subset_once_20261022_r1 as dispatch

BASE = dispatch.LOCAL / ("logs/" + dispatch.NAME + ".readback")
DESTINATION = dispatch.LOCAL / ("logs/" + dispatch.NAME + ".originals")
SOURCE = r'''
import base64,json,math,os,pathlib,socket,sys
node,task,key,exit_path,token,log_path,output=sys.argv[1:8];expected=json.loads(sys.argv[8])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('EEA subset original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('EEA subset original exit missing/oversized')
fields=raw.decode().strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('EEA subset original exit token differs')
code=int(fields[0]);finished=float(fields[1])
if not math.isfinite(finished) or finished<=0:raise RuntimeError('EEA subset original exit time differs')
report=dict(task_id=task,node=node,key=key,uid=1004,gid=1008,original_exit=raw.decode(),original_exit_code=code,
    original_exit_identity_matches=True,subset_or_source_csv_or_details_read=False,scientific_acceptance=False)
if code:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='EEA_SUBSET_ORIGINAL_FAILURE_LOG_ONLY',complete_json_read=False,
        original_log_bytes=size,original_log_tail=tail.decode('utf-8','replace'))
else:
    path=pathlib.Path(output)/'complete.json'
    with path.open('rb') as stream:body=stream.read(16385)
    if not 0<len(body)<=16384:raise RuntimeError('EEA subset complete missing/oversized')
    value=json.loads(body)
    for name,wanted in expected.items():
        if value.get(name)!=wanted:raise RuntimeError('EEA subset original identity/scope differs: '+name)
    counts=value.get('retained_rows_by_manifest',{});roles={'rawdata_links','series_manifest','download_manifest'}
    if set(counts)!=roles or any(type(number) is not int or number<value['conflict_eoi_keys'] for number in counts.values()):raise RuntimeError('EEA subset three-source coverage differs')
    if value.get('all_retained_source_rows')!=sum(counts.values()):raise RuntimeError('EEA subset retained row total differs')
    stations=value.get('station_evidence',[])
    if len(stations)!=value['conflict_eoi_keys'] or len({row.get('eoi') for row in stations})!=len(stations):raise RuntimeError('EEA subset unique18/30station coverage differs')
    if sum(row.get('retained_source_rows',0) for row in stations)!=value['all_retained_source_rows']:raise RuntimeError('EEA subset per-station row totals differ')
    labels={'EXCLUDED_BY_POST_TRAINING_BEGIN','EXCLUDED_BY_PRE_TRAINING_END','UNRESOLVED_EFFECTIVE_DATE_FORMAT',
        'UNRESOLVED_CONTRADICTORY_ACTIVITY_INTERVAL','UNKNOWN_MISSING_ACTIVITY_INTERVAL','TRAINING_OVERLAP_NOT_EXCLUDED_HISTORY_UNVERIFIED'}
    for row in stations:
        evidence=row.get('period_evidence',{});unique=row.get('distinct_metadata_evidence_rows')
        if type(unique) is not int or not 0<unique<=row['retained_source_rows'] or not set(evidence).issubset(labels) or any(type(n) is not int or n<0 for n in evidence.values()) or sum(evidence.values())!=unique:
            raise RuntimeError('EEA subset literal-period evidence coverage differs')
        if not 0<=row.get('coordinate_variants_not_excluded',-1)<=row.get('coordinate_variants_all',-1)<=unique:raise RuntimeError('EEA subset coordinate evidence count differs')
    report.update(state='EEA_SUBSET_SMALL_ORIGINAL_CAPTURED_ONLY',remote_path=str(path),bytes=len(body),
        data_base64=base64.b64encode(body).decode('ascii'))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>32768:raise RuntimeError('EEA subset retained response exceeds32KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def candidates():
    receipts, prepared = dispatch.load("receipts"), dispatch.load("prepared")
    if (not isinstance(receipts, list) or len(receipts) != 2
            or tuple(row.get("key") for row in receipts) != tuple(dispatch.worker.CASES)
            or len({row.get("task_id") for row in receipts}) != 2
            or any(re.fullmatch(r"t\d+", row.get("task_id", "")) is None for row in receipts)
            or prepared.get("state") != "TWO_EEA_CONFLICT_SUBSETS_PREPARED_NOT_SUBMITTED"
            or prepared.get("tasks") != [dispatch.description(key, prepared["allowed_nodes"]) for key in dispatch.worker.CASES]):
        raise RuntimeError("two actual unique subset receipts/prepared tasks required; no guessed IDs")
    tasks = dispatch.records.exact_queue_records([row["task_id"] for row in receipts])
    selected, terminal = [], True
    for receipt, original in zip(receipts, prepared["tasks"]):
        if ({key: receipt.get(key) for key in original} != original or receipt.get("state") != "NEW_EEA_CONFLICT_SUBSET_SUBMITTED_ONLY"
                or receipt.get("scientific_acceptance") is not False):
            raise RuntimeError("EEA subset sole receipt differs")
        task = tasks[receipt["task_id"]]
        if (task.get("id"), task.get("signature"), task.get("cmd"), task.get("cwd")) != (
                receipt["task_id"], original["signature"], original["command"], dispatch.ROOT):
            raise RuntimeError("EEA subset original scheduler identity differs")
        if task.get("status") not in ("done", "failed") or type(task.get("exit_code")) is not int:
            terminal = False
        elif task.get("node") not in original["allowed_nodes"] or any(not isinstance(task.get(key), str) or not task[key]
                for key in ("exit_status_path", "exit_status_token", "log_path")):
            raise RuntimeError("EEA subset original terminal node/exit/log identity missing")
        selected.append((receipt, task))
    return selected if terminal else None


def expected_complete(receipt, task):
    key = receipt["key"]
    return dict(schema=dispatch.NAME, state="EEA_CONFLICT_METADATA_SUBSET_PUBLISHED_ONLY", case=key,
        linked_diagnostic_task=dispatch.worker.CASES[key]["diagnostic"], conflict_eoi_keys=dispatch.worker.CASES[key]["conflicts"],
        scheduler_task_id=task["id"], node=task["node"], uid=1004, gid=1008,
        subset_rows_server_only=receipt["output"] + "/subset.csv",
        time_roles=dict(training=[2018, 2019, 2020, 2021], validation=[2022], future=[2023, 2024]),
        years_seen_or_missing_ReportingYear_used_as_year_evidence=False, original_pre_groupby_metadata_versions_recovered=False,
        annual_historical_station_mapping="UNOBSERVED", activity_interval_overlap_is_observation_availability_proof=False,
        coordinate_chosen_averaged_or_tolerance_applied=False, cohort_modified=False,
        source_axis_accepted=False, training_acceptance=False, scientific_acceptance=False,
        series_header_values_or_future_observations_opened=False, source_modified=False, new_hashes=False)


def run():
    if (Path.cwd().resolve() != dispatch.LOCAL.resolve() or DESTINATION.exists() or Path(str(BASE) + ".intent.json").exists()):
        raise RuntimeError("canonical cwd and unused subset readback identity/destination required")
    selected = candidates()
    if selected is None:
        return dict(state="TWO_EEA_SUBSETS_NOT_TERMINAL_NO_SESSION", scientific_acceptance=False)
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", task_ids=[task["id"] for _, task in selected],
        complete_per_task_max=16384, subset_or_source_csv_or_details_read=False, new_hashes=False))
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
                raise RuntimeError("EEA subset selected original request incomplete; no later request/replay")
            observed = json.loads(reply.stdout)
            if (observed.get("task_id"), observed.get("node"), observed.get("key"), observed.get("uid"), observed.get("gid"),
                    observed.get("original_exit_identity_matches"), observed.get("subset_or_source_csv_or_details_read")) != (
                    task["id"], task["node"], key, 1004, 1008, True, False):
                raise RuntimeError("EEA subset retained original identity/scope differs")
            fields = observed.get("original_exit", "").strip().split("\t")
            if len(fields) != 3 or fields[2] != task["exit_status_token"] or int(fields[0]) != observed.get("original_exit_code"):
                raise RuntimeError("EEA subset retained original exit/token differs")
            if observed["original_exit_code"]:
                if observed.get("state") != "EEA_SUBSET_ORIGINAL_FAILURE_LOG_ONLY" or observed.get("complete_json_read") is not False:
                    raise RuntimeError("EEA subset original failure evidence incomplete")
                save(key + "_failure", observed); failures.append(dict(key=key, task_id=task["id"], original_exit_code=observed["original_exit_code"]))
                continue
            body = base64.b64decode(observed["data_base64"], validate=True)
            if (observed.get("state") != "EEA_SUBSET_SMALL_ORIGINAL_CAPTURED_ONLY" or not 0 < len(body) <= 16384
                    or len(body) != observed["bytes"] or observed["remote_path"] != receipt["output"] + "/complete.json"):
                raise RuntimeError("EEA subset bounded original path/bytes differ")
            # The already accepted D/T0 pattern: first exclusive small original
            # write and byte comparison, without hashes or a second transfer.
            path = DESTINATION / (key + "__complete.json"); path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(body)
            if path.read_bytes() != body:
                raise RuntimeError("EEA subset first original byte comparison differs")
            originals.append(dict(key=key, task_id=task["id"], node=task["node"], bytes=len(body), original_exit_code=0,
                first_copy_bytes_compared=True, local_path=str(path.relative_to(dispatch.LOCAL)).replace("\\", "/")))
    report = dict(state="TWO_EEA_CONFLICT_SUBSET_TERMINAL_CAPTURES_COMPLETE_PENDING_FOCUSED_REVIEW", originals=originals, failures=failures,
        bytes=sum(row["bytes"] for row in originals), subset_or_source_csv_or_details_read=False,
        source_axis_accepted=False, training_acceptance=False, scientific_acceptance=False, new_hashes=False)
    save("disposition", report); return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--execute"]:
            raise RuntimeError("explicit two actual-receipt subset readback required")
        report = run(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_EEA_SUBSET_READBACK_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc)); save("failure_disposition", report)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
