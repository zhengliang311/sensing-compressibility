"""First two overlap summaries only; all ZIP bodies and detailed keys stay remote."""
import argparse
import base64
import json
import math
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_epa_cross_archive_overlap_once_20261025_r1 as dispatch

BASE = dispatch.LOCAL / "logs/stage1b_epa_cross_archive_overlap_20261025_r1.readback"
DESTINATION = dispatch.LOCAL / "logs/stage1b_epa_cross_archive_overlap_20261025_r1.originals"
MERGE = dispatch.LOCAL / "logs/stage1b_epa_cross_archive_overlap_20261025_r1.scalar_summary.json"
FIXED = (("88101", "t19718"), ("88502", "t19719"))
SOURCE = r'''
import base64,json,math,os,pathlib,socket,sys
node,task,parameter,exit_path,token,log_path,output=sys.argv[1:8];expected=json.loads(sys.argv[8]);cached_exit=int(sys.argv[9])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('EPA overlap original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('EPA overlap original exit absent/oversized')
fields=raw.decode().strip().split(chr(9))
if len(fields)!=3 or fields[2]!=token or not math.isfinite(float(fields[1])) or float(fields[1])<=0:raise RuntimeError('EPA overlap original exit/token/time differs')
code=int(fields[0])
if code!=cached_exit:raise RuntimeError('EPA overlap cached and original exit disagree')
report=dict(task_id=task,node=node,parameter=parameter,uid=1004,gid=1008,original_exit=raw.decode(),
    original_exit_code=code,original_exit_token_matches=True,arrays_zip_or_details_read=False,new_hashes=False,scientific_acceptance=False)
if code:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='EPA_OVERLAP_ORIGINAL_FAILURE_LOG_ONLY',complete_read=False,log_bytes=size,log_tail=tail.decode('utf-8','replace'))
else:
    path=pathlib.Path(output)/'complete.json'
    with path.open('rb') as stream:body=stream.read(16385)
    if not 0<len(body)<=16384:raise RuntimeError('EPA overlap complete absent/oversized')
    value=json.loads(body)
    if type(value) is not dict or any(type(value.get(k)) is not type(v) or value[k]!=v for k,v in expected.items()):raise RuntimeError('EPA overlap fixed report identity/scope differs')
    report.update(state='EPA_OVERLAP_SMALL_ORIGINAL_CAPTURED_ONLY',complete_read=True,remote_path=str(path),
        bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode())>32768:raise RuntimeError('EPA overlap small original response exceeds32KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def bind_candidates(prepared, receipts, queued):
    if (prepared.get("state") != "TWO_EPA_OVERLAP_DIAGNOSTICS_PREPARED_NOT_SUBMITTED"
            or len(prepared.get("tasks", [])) != 2 or len(receipts) != 2
            or [(row.get("key"), row.get("task_id")) for row in receipts] != list(FIXED)):
        raise RuntimeError("exact two original parameter receipts and prepared tasks required")
    selected, terminal = [], True
    for (parameter, task_id), item, receipt in zip(FIXED, prepared["tasks"], receipts):
        nodes = item.get("allowed_nodes", [])
        if (not nodes or any(node not in dispatch.NODES for node in nodes) or len(set(nodes)) != len(nodes)
                or item != dispatch.description(parameter, nodes) or receipt.get("state") != "NEW_EPA_OVERLAP_DIAGNOSTIC_SUBMITTED_ONLY"
                or receipt.get("scientific_acceptance") is not False or any(receipt.get(k) != v for k, v in item.items())):
            raise RuntimeError("sole EPA overlap receipt/prepared command differs")
        task = queued[task_id]
        identity = dict(id=task_id, signature=item["signature"], cmd=item["command"], cwd=dispatch.ROOT,
            cpu_cores=1, ram_mb=4096, allowed_nodes=nodes, max_auto_retry=0)
        if any(task.get(k) != v for k, v in identity.items()):
            raise RuntimeError("EPA overlap exact cached identity/resources differ")
        if task.get("status") not in ("done", "failed"):
            terminal = False
        elif (type(task.get("exit_code")) is not int or task.get("node") not in nodes
                or any(not isinstance(task.get(k), str) or not task[k] for k in ("exit_status_path", "exit_status_token", "log_path"))):
            raise RuntimeError("EPA overlap terminal original node/exit/token/log binding missing")
        selected.append((receipt, task))
    return selected if terminal else None


def expected_record(parameter, task, output):
    w = dispatch.worker
    bound = sum(n for year in w.YEARS for actual, n in w.CALENDARS[f"{parameter}_{year}"].items()
        if actual in w.YEARS and actual != year)
    expected = dict(schema=w.NAME, state="EPA_CROSS_ARCHIVE_STREAM_OVERLAP_DIAGNOSTIC_ONLY",
        parameter=parameter, scheduler_task_id=task["id"], launch_token=task["exit_status_token"], node=task["node"], uid=1004, gid=1008,
        inputs=[w.original.input_spec(f"{parameter}_{year}") for year in w.YEARS],
        chunk_rows=100000, stream_time_key=list(w.KEY_FIELDS), training_years=list(w.YEARS), source_passes_per_archive=1,
        accepted_foreign_training_rows=bound, actual_foreign_training_rows=bound, retained_foreign_row_bound=bound,
        detail_server_only=output + "/cross_archive_details.json",
        measurement_literal_rule="Original CSV-decoded string, without trimming; exact equality only",
        numeric_rule="Exact Decimal equality for finite candidate values only; not a validity or aggregation rule")
    for key in ("non_hour_gmt_rounded", "negative_zero_or_nonhour_rows_dropped", "future_or_validation_archives_opened",
            "out_of_training_measurements_compared", "rows_deduplicated_averaged_or_units_poc_merged", "cohort_selected",
            "training_arrays_written", "old_inputs_modified", "training_source_accepted", "scientific_acceptance", "new_hashes"):
        expected[key] = False
    return expected


def qualify_record(record, expected):
    if any(type(record.get(k)) is not type(v) or record[k] != v for k, v in expected.items()):
        raise ValueError("new overlap report task/input/token/scope differs")
    runtime = record.get("runtime", {})
    if ((runtime.get("python"), runtime.get("numpy"), runtime.get("executable")) !=
            ("3.10.14", "2.1.3", dispatch.worker.original.PYTHON.as_posix())
            or not isinstance(runtime.get("pandas"), str) or not runtime["pandas"]):
        raise ValueError("new overlap original runtime metadata differs")
    def count(value):
        if type(value) is not int or value < 0:
            raise ValueError("overlap scalar counts must be nonnegative integers")
        return value
    parameter = record["parameter"]; per_file = record.get("per_file", [])
    if len(per_file) != 4 or [row.get("case") for row in per_file] != [f"{parameter}_{year}" for year in dispatch.worker.YEARS]:
        raise ValueError("complete unique four-year parameter partition required")
    for year, row in zip(dispatch.worker.YEARS, per_file):
        calendar = dispatch.worker.CALENDARS[f"{parameter}_{year}"]
        wanted = {str(k): v for k, v in calendar.items()}
        counts = row.get("source_row_counts", {})
        expected_counts = dict(source_rows=sum(calendar.values()), invalid_gmt_rows=0,
            training_gmt_rows=sum(n for actual, n in calendar.items() if actual in dispatch.worker.YEARS),
            outside_training_gmt_rows=sum(n for actual, n in calendar.items() if actual not in dispatch.worker.YEARS),
            non_hour_training_gmt_rows=4052 if (parameter, year) == ("88101", 2021) else 0,
            parameter_mismatch_rows=0, missing_site_code_rows=0)
        if row.get("parsed_gmt_calendar_year_row_counts") != wanted or counts != expected_counts:
            raise ValueError("new complete annual counts differ from fixed accepted source calendar")
    keys, rows, additional, candidates, unmatched = [count(record.get(key)) for key in
        ("cross_archive_keys", "cross_archive_rows", "cross_archive_additional_rows", "retained_candidate_keys", "unmatched_foreign_candidate_keys")]
    categories = record.get("cross_archive_key_categories", {}); pairs = record.get("archive_pair_key_counts", {})
    allowed = {"identical_measurement_literal", "literal_difference_decimal_agreement", "finite_decimal_conflict", "nonfinite_or_nonnumeric_literal_conflict"}
    possible_pairs = {f"{left}:{right}" for left in dispatch.worker.YEARS for right in dispatch.worker.YEARS if left < right}
    if (not isinstance(categories, dict) or not set(categories).issubset(allowed)
            or sum(count(value) for value in categories.values()) != keys
            or not isinstance(pairs, dict) or not set(pairs).issubset(possible_pairs)
            or not keys <= sum(count(value) for value in pairs.values()) <= 6 * keys
            or rows < 2 * keys or additional != rows - keys or unmatched + keys != candidates
            or candidates > expected["actual_foreign_training_rows"]):
        raise ValueError("new cross-archive category/partition arithmetic differs")
    negative, zero = count(record.get("cross_archive_negative_finite_rows")), count(record.get("cross_archive_zero_finite_rows"))
    elapsed = record.get("elapsed_seconds")
    if negative + zero > rows or type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed < 0:
        raise ValueError("overlap signed counts or elapsed scalar differs")
    return dict(parameter=parameter, task_id=record["scheduler_task_id"], node=record["node"], runtime=runtime,
        per_file=per_file, accepted_foreign_training_rows=record["accepted_foreign_training_rows"],
        retained_candidate_keys=candidates, unmatched_foreign_candidate_keys=unmatched,
        cross_archive_keys=keys, cross_archive_rows=rows, cross_archive_additional_rows=additional,
        cross_archive_key_categories=categories, archive_pair_key_counts=pairs,
        cross_archive_negative_finite_rows=negative, cross_archive_zero_finite_rows=zero,
        detail_server_only=record["detail_server_only"], training_source_accepted=False)


def decode_original(observed, parameter, task, output):
    if (observed.get("state") != "EPA_OVERLAP_SMALL_ORIGINAL_CAPTURED_ONLY"
            or (observed.get("task_id"), observed.get("node"), observed.get("parameter"), observed.get("original_exit_code"), observed.get("original_exit_token_matches")) !=
                (task["id"], task["node"], parameter, 0, True)
            or observed.get("remote_path") != output + "/complete.json" or observed.get("complete_read") is not True):
        raise ValueError("EPA overlap fixed original path/exit identity differs")
    body = base64.b64decode(observed["data_base64"], validate=True)
    if len(body) != observed.get("bytes") or not 0 < len(body) <= 16384:
        raise ValueError("EPA overlap original byte bound differs")
    return body


def execute():
    if (Path.cwd().resolve() != dispatch.LOCAL.resolve() or DESTINATION.exists() or MERGE.exists()
            or Path(str(BASE) + ".intent.json").exists()):
        raise RuntimeError("unused canonical two-parameter collector/output required")
    prepared, receipts = dispatch.load("prepared"), dispatch.load("receipts")
    queued = dispatch.records.exact_queue_records([task for _, task in FIXED])
    selected = bind_candidates(prepared, receipts, queued)
    if selected is None:
        return dict(state="TWO_EPA_OVERLAP_TASKS_NOT_BOTH_CACHED_TERMINAL_NO_SESSION", remote_requests=0, scientific_acceptance=False)
    save("intent", dict(state="CONSUMED_BEFORE_ONE_SESSION_TWO_FIXED_REQUESTS", selected=[dict(receipt=r, task=t) for r, t in selected],
        scope="ORIGINAL_EXIT_AND_TOKEN_THEN_ONLY_PARAMETER_COMPLETE_LE16KiB_OR_FAILURE_LOG_LE4KiB"))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    summaries, files = [], []
    with dispatch.access.KeyObservationSession(keys) as session:
        for (parameter, _), (receipt, task) in zip(FIXED, selected):
            expected = expected_record(parameter, task, receipt["output"])
            command = dispatch.access.transport.python_command(SOURCE, task["node"], task["id"], parameter,
                task["exit_status_path"], task["exit_status_token"], task["log_path"], receipt["output"], json.dumps(expected), str(task["exit_code"]),
                environment={"PYTHONDONTWRITEBYTECODE": "1"})
            reply = session.node(task["node"], command, timeout=35)
            save(parameter + "_result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:
                raise RuntimeError("EPA overlap selected request incomplete; no next request/reconnect/replay")
            observed = json.loads(reply.stdout)
            if observed.get("state") == "EPA_OVERLAP_ORIGINAL_FAILURE_LOG_ONLY":
                if (observed.get("task_id"), observed.get("node"), observed.get("parameter"), observed.get("original_exit_code"), observed.get("original_exit_token_matches")) != (task["id"], task["node"], parameter, task["exit_code"], True):
                    raise ValueError("EPA overlap original failure identity differs")
                return dict(state="HOLD_EPA_OVERLAP_ORIGINAL_TASK_FAILURE_NO_NEXT_REQUEST", failure=observed, first_copied_files=files, scientific_acceptance=False)
            body = decode_original(observed, parameter, task, receipt["output"])
            if not DESTINATION.exists():
                DESTINATION.mkdir()
            path = DESTINATION / (parameter + ".complete.json")
            with path.open("xb") as stream:
                stream.write(body)
            if path.read_bytes() != body:
                raise RuntimeError("first EPA overlap small-original byte copy differs; no replay")
            files.append(dict(parameter=parameter, task_id=task["id"], node=task["node"], bytes=len(body), first_copy_bytes_compared=True))
            summaries.append(qualify_record(json.loads(body), expected))
    result = dict(state="TWO_EPA_OVERLAP_SCALARS_MECHANICALLY_JOINED_PENDING_LIMITED_ACCEPTANCE", parameters=summaries,
        coordinate_order=[parameter for parameter, _ in FIXED], first_originals=files,
        diagnostic_parameters_poc_or_units_pooled=False, rows_deduplicated_or_training_arrays_constructed=False,
        source_input_or_stage1b_scientifically_accepted=False, arrays_zip_or_details_read=False,
        old_science_or_new_statistical_computation=False)
    with MERGE.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, sort_keys=True, allow_nan=False); stream.write("\n")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--execute", action="store_true")
    if not parser.parse_args(argv).execute:
        print(json.dumps(dict(state="TWO_EPA_OVERLAP_FIRST_SMALL_SCOPE_PREPARED_ONLY", remote_requests=0))); return 0
    code = 2
    try:
        report = execute(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_EPA_OVERLAP_READBACK_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
