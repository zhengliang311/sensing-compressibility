"""First bounded EPA eight-shard terminal capture and additive-row reconciliation."""
import base64
from collections import Counter
import json
import math
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import continue_submit_stage1b_epa_source_semantics_cpu_once_20261023_r2 as dispatch

BASE = dispatch.LOCAL / ("logs/" + dispatch.NAME + ".readback")
DESTINATION = dispatch.LOCAL / ("logs/" + dispatch.NAME + ".originals")
SOURCE = r'''
import base64,json,math,os,pathlib,socket,sys
node,task,key,exit_path,token,log_path,output=sys.argv[1:8];expected=json.loads(sys.argv[8])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('EPA diagnostic original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('EPA diagnostic original exit missing/oversized')
fields=raw.decode().strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('EPA diagnostic original exit token differs')
code=int(fields[0]);finished=float(fields[1])
if not math.isfinite(finished) or finished<=0:raise RuntimeError('EPA diagnostic original exit time differs')
report=dict(task_id=task,node=node,key=key,uid=1004,gid=1008,original_exit=raw.decode(),original_exit_code=code,
    original_exit_identity_matches=True,stream_metadata_archives_or_arrays_read=False,scientific_acceptance=False)
if code:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='EPA_DIAGNOSTIC_ORIGINAL_FAILURE_LOG_ONLY',complete_json_read=False,
        original_log_bytes=size,original_log_tail=tail.decode('utf-8','replace'))
else:
    path=pathlib.Path(output)/'complete.json'
    with path.open('rb') as stream:body=stream.read(16385)
    if not 0<len(body)<=16384:raise RuntimeError('EPA diagnostic complete missing/oversized')
    value=json.loads(body)
    for name,wanted in expected.items():
        if value.get(name)!=wanted:raise RuntimeError('EPA diagnostic original identity/scope differs: '+name)
    report.update(state='EPA_DIAGNOSTIC_SMALL_ORIGINAL_CAPTURED_ONLY',remote_path=str(path),bytes=len(body),
        data_base64=base64.b64encode(body).decode('ascii'))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>32768:raise RuntimeError('EPA diagnostic retained response exceeds32KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def candidates():
    receipts, prepared = dispatch.load("receipts"), dispatch.load("prepared")
    if (not isinstance(receipts, list) or len(receipts) != 8
            or tuple(row.get("key") for row in receipts) != tuple(dispatch.worker.SPECS)
            or len({row.get("task_id") for row in receipts}) != 8
            or any(re.fullmatch(r"t\d+", row.get("task_id", "")) is None for row in receipts)
            or prepared.get("state") != dispatch.PREPARED_STATE
            or prepared.get("tasks") != [dispatch.description(key, prepared["allowed_nodes"]) for key in dispatch.worker.SPECS]):
        raise RuntimeError("eight actual unique EPA diagnostic receipts/prepared tasks required; no guessed IDs")
    tasks = dispatch.records.exact_queue_records([row["task_id"] for row in receipts])
    selected, terminal = [], True
    for receipt, original in zip(receipts, prepared["tasks"]):
        if ({key: receipt.get(key) for key in original} != original or receipt.get("state") != "NEW_EPA_SOURCE_DIAGNOSTIC_SUBMITTED_ONLY"
                or receipt.get("scientific_acceptance") is not False):
            raise RuntimeError("EPA diagnostic sole receipt differs")
        task = tasks[receipt["task_id"]]
        if (task.get("id"), task.get("signature"), task.get("cmd"), task.get("cwd")) != (
                receipt["task_id"], original["signature"], original["command"], dispatch.ROOT):
            raise RuntimeError("EPA diagnostic original scheduler identity differs")
        if task.get("status") not in ("done", "failed") or type(task.get("exit_code")) is not int:
            terminal = False
        elif task.get("node") not in original["allowed_nodes"] or any(not isinstance(task.get(key), str) or not task[key]
                for key in ("exit_status_path", "exit_status_token", "log_path")):
            raise RuntimeError("EPA diagnostic original terminal node/exit/log identity missing")
        selected.append((receipt, task))
    return selected if terminal else None


def expected_complete(receipt, task):
    return dict(schema=dispatch.NAME, state="EPA_TRAINING_SOURCE_SEMANTICS_DIAGNOSTIC_COMPLETE_ONLY", case=receipt["key"],
        scheduler_task_id=task["id"], launch_token=task["exit_status_token"], node=task["node"], uid=1004, gid=1008,
        input=dispatch.worker.input_spec(receipt["key"]), chunk_rows=dispatch.worker.CHUNK_ROWS,
        station_stream_details_server_only=receipt["output"] + "/stream_metadata.json", training_years=list(dispatch.worker.TRAIN_YEARS),
        future_or_validation_archives_opened=False, out_of_training_values_classified=False,
        stream_values_merged_or_units_converted=False, cohort_selected=False, training_arrays_written=False,
        old_inputs_modified=False, training_source_accepted=False, scientific_acceptance=False, new_hashes=False)


def checked_counts(value):
    """Only first-capture scalar consistency, never re-read observations or metadata."""
    key = value["case"]
    if key not in dispatch.worker.SPECS:
        raise RuntimeError("EPA diagnostic parameter/year is not one of the fixed eight")
    allowed = set(dispatch.worker.FLAGS) | {"parameter_mismatch_rows", "missing_site_code_rows"}
    original = value.get("source_row_counts", {})
    if not isinstance(original, dict) or not set(original).issubset(allowed) or any(type(number) is not int or number < 0 for number in original.values()):
        raise RuntimeError("EPA diagnostic row counts are not nonnegative integers")
    counts = {name: original.get(name, 0) for name in allowed}
    n, training = counts["source_rows"], counts["training_gmt_rows"]
    if n and set(original) != allowed:
        raise RuntimeError("EPA diagnostic nonempty row-count categories incomplete")
    if (any(number > n for number in counts.values())
            or n != counts["invalid_gmt_rows"] + counts["outside_training_gmt_rows"] + training
            or training != counts["empty_measurement_training_rows"] + counts["nonnumeric_or_nan_training_rows"]
                + counts["nonfinite_numeric_training_rows"] + counts["finite_training_rows"]
            or training != counts["aligned_training_rows"] + counts["non_hour_training_gmt_rows"]
            or counts["negative_finite_training_rows"] + counts["zero_finite_training_rows"] > counts["finite_training_rows"]
            or counts["aligned_finite_training_rows"] > min(counts["finite_training_rows"], counts["aligned_training_rows"])):
        raise RuntimeError("EPA diagnostic GMT/finite-category partition identity differs")
    literal = value.get("literal_field_row_counts", {})
    if set(literal) != {"parameter_code", "poc", "units_of_measure"}:
        raise RuntimeError("EPA diagnostic actual parameter/POC/unit counts missing")
    for frequency in literal.values():
        if not isinstance(frequency, dict) or any(type(number) is not int or number < 0 for number in frequency.values()) or sum(frequency.values()) != n:
            raise RuntimeError("EPA diagnostic literal-field row partition differs")
    parameter, nominal_year = key.split("_")
    if counts["parameter_mismatch_rows"] != n - literal["parameter_code"].get(parameter, 0):
        raise RuntimeError("EPA diagnostic actual-vs-filename parameter count differs")
    calendar = value.get("parsed_gmt_calendar_year_row_counts", {})
    if (not isinstance(calendar, dict) or any(not re.fullmatch(r"\d{4}", year) or type(number) is not int or number < 0 for year, number in calendar.items())
            or sum(calendar.values()) != n - counts["invalid_gmt_rows"]
            or sum(calendar.get(str(year), 0) for year in dispatch.worker.TRAIN_YEARS) != training
            or sum(calendar.values()) - calendar.get(nominal_year, 0) != counts["outside_file_year_gmt_rows"]):
        raise RuntimeError("EPA diagnostic actual GMT annual row partition differs")
    fields = ("distinct_source_site_code_triples", "distinct_streams", "summed_stream_distinct_training_hours", "summed_stream_distinct_finite_training_hours")
    if any(type(value.get(name)) is not int or value[name] < 0 for name in fields):
        raise RuntimeError("EPA diagnostic site/stream/hour counts are not nonnegative integers")
    sites, streams, hours, finite_hours = (value[name] for name in fields)
    if not (sites <= streams <= n and finite_hours <= hours <= counts["aligned_training_rows"]
            and finite_hours <= counts["aligned_finite_training_rows"]):
        raise RuntimeError("EPA diagnostic stream/finite/duplicate-hour count differs")
    runtime = value.get("runtime", {})
    if runtime.get("python") != "3.10.14" or runtime.get("executable") != dispatch.worker.PYTHON.as_posix():
        raise RuntimeError("EPA diagnostic original numerical runtime path differs")
    return dict(counts, duplicate_aligned_rows=counts["aligned_training_rows"] - hours,
        duplicate_aligned_finite_rows=counts["aligned_finite_training_rows"] - finite_hours)


def mechanical_merge(values, failures):
    cases = [value["case"] for value in values]
    failed_cases = [row["key"] for row in failures]
    if (len(cases + failed_cases) != 8 or len(set(cases + failed_cases)) != 8
            or set(cases + failed_cases) != set(dispatch.worker.SPECS)):
        raise RuntimeError("EPA diagnostic terminal capture is not the unique complete2x4 task partition")
    totals = Counter()
    per_case = []
    for value in values:
        counts = checked_counts(value); totals.update(counts)
        per_case.append(dict(case=value["case"], source_row_counts=counts,
            literal_field_row_counts=value["literal_field_row_counts"],
            parsed_gmt_calendar_year_row_counts=value["parsed_gmt_calendar_year_row_counts"],
            distinct_source_site_code_triples=value["distinct_source_site_code_triples"], distinct_streams=value["distinct_streams"],
            summed_stream_distinct_training_hours=value["summed_stream_distinct_training_hours"],
            summed_stream_distinct_finite_training_hours=value["summed_stream_distinct_finite_training_hours"]))
    return dict(state="EIGHT_EPA_SOURCE_DIAGNOSTIC_MECHANICAL_ROW_RECONCILIATION_ONLY",
        all_eight_original_successes=len(values) == 8, successful_cases=cases, failed_cases=failed_cases,
        additive_row_totals_for_successful_cases=dict(totals), per_successful_case=per_case,
        distinct_sites_or_stream_hours_summed_across_cases=False, units_or_poc_streams_merged=False,
        cohort_selected=False, training_source_accepted=False, scientific_acceptance=False)


def run():
    if Path.cwd().resolve() != dispatch.LOCAL.resolve() or DESTINATION.exists() or Path(str(BASE) + ".intent.json").exists():
        raise RuntimeError("canonical cwd and unused EPA diagnostic readback identity/destination required")
    selected = candidates()
    if selected is None:
        return dict(state="EIGHT_EPA_DIAGNOSTICS_NOT_ALL_TERMINAL_NO_SESSION", scientific_acceptance=False)
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", task_ids=[task["id"] for _, task in selected],
        complete_per_task_max=16384, failure_log_tail_max=4096, stream_metadata_archives_or_arrays_read=False, new_hashes=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    originals, values, failures = [], [], []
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
                raise RuntimeError("EPA diagnostic selected original request incomplete; no later request/replay")
            observed = json.loads(reply.stdout)
            if (observed.get("task_id"), observed.get("node"), observed.get("key"), observed.get("uid"), observed.get("gid"),
                    observed.get("original_exit_identity_matches"), observed.get("stream_metadata_archives_or_arrays_read")) != (
                    task["id"], task["node"], key, 1004, 1008, True, False):
                raise RuntimeError("EPA diagnostic retained original identity/scope differs")
            fields = observed.get("original_exit", "").strip().split("\t")
            if (len(fields) != 3 or fields[2] != task["exit_status_token"] or int(fields[0]) != observed.get("original_exit_code")
                    or not math.isfinite(float(fields[1])) or float(fields[1]) <= 0 or int(fields[0]) != task["exit_code"]):
                raise RuntimeError("EPA diagnostic retained original exit/token or cached code differs")
            if observed["original_exit_code"]:
                if observed.get("state") != "EPA_DIAGNOSTIC_ORIGINAL_FAILURE_LOG_ONLY" or observed.get("complete_json_read") is not False:
                    raise RuntimeError("EPA diagnostic original failure evidence incomplete")
                save(key + "_failure", observed)
                failures.append(dict(key=key, task_id=task["id"], original_exit_code=observed["original_exit_code"]))
                continue
            body = base64.b64decode(observed["data_base64"], validate=True)
            if (observed.get("state") != "EPA_DIAGNOSTIC_SMALL_ORIGINAL_CAPTURED_ONLY" or not 0 < len(body) <= 16384
                    or len(body) != observed["bytes"] or observed["remote_path"] != receipt["output"] + "/complete.json"):
                raise RuntimeError("EPA diagnostic bounded original path/bytes differ")
            path = DESTINATION / (key + "__complete.json"); path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(body)
            if path.read_bytes() != body:
                raise RuntimeError("EPA diagnostic first original byte comparison differs")
            value = json.loads(body)
            if any(value.get(name) != wanted for name, wanted in expected_complete(receipt, task).items()):
                raise RuntimeError("EPA diagnostic retained original source/time/task binding differs")
            checked_counts(value); values.append(value)
            originals.append(dict(key=key, task_id=task["id"], node=task["node"], bytes=len(body), original_exit_code=0,
                first_copy_bytes_compared=True, local_path=str(path.relative_to(dispatch.LOCAL)).replace("\\", "/")))
    merged = mechanical_merge(values, failures); save("mechanical_merge", merged)
    report = dict(state="EIGHT_EPA_SOURCE_DIAGNOSTIC_TERMINAL_CAPTURES_COMPLETE_PENDING_FOCUSED_REVIEW",
        originals=originals, failures=failures, bytes=sum(row["bytes"] for row in originals),
        mechanical_merge=str(Path(str(BASE) + ".mechanical_merge.json").relative_to(dispatch.LOCAL)).replace("\\", "/"),
        all_eight_original_successes=not failures, stream_metadata_archives_or_arrays_read=False,
        training_source_accepted=False, scientific_acceptance=False, new_hashes=False)
    save("disposition", report); return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--execute"]:
            raise RuntimeError("explicit eight actual-receipt EPA diagnostic readback required")
        report = run(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_EPA_DIAGNOSTIC_READBACK_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
        save("failure_disposition", report)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
