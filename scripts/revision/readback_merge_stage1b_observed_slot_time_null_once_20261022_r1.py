"""First eleven small time-null originals and one mechanical scalar join."""
from __future__ import annotations

import base64
import json
import math
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_observed_slot_time_null_once_20261022_r1 as dispatch

BASE = dispatch.LOCAL / ("logs/" + dispatch.NAME + ".readback")
DESTINATION = dispatch.LOCAL / ("logs/" + dispatch.NAME + ".originals")
MERGE = dispatch.LOCAL / ("logs/" + dispatch.NAME + ".scalar_merge.json")
REFERENCE = dispatch.LOCAL / "logs/stage1b_all_single_layer_samek_scalar_merge_20261020_r3.json"
MAX_FILE_BYTES, MAX_RESPONSE_BYTES = 16384, 32768
SOURCE = r'''
import base64,json,math,os,pathlib,socket,sys
node,task,case,exit_path,token,log_path,output=sys.argv[1:8];expected=json.loads(sys.argv[8])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('time-null original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('time-null original exit absent/oversized')
fields=raw.decode().strip().split(chr(9))
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('time-null original exit token differs')
code=int(fields[0]);finished=float(fields[1])
if not math.isfinite(finished) or finished<=0:raise RuntimeError('time-null original exit time differs')
report=dict(task_id=task,node=node,case=case,uid=1004,gid=1008,original_exit=raw.decode(),original_exit_code=code,
    original_exit_identity_matches=True,arrays_or_details_read=False,scientific_acceptance=False)
if code:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='TIME_NULL_ORIGINAL_FAILURE_LOG_ONLY',complete_json_read=False,
        original_log_bytes=size,original_log_tail=tail.decode('utf-8','replace'))
else:
    path=pathlib.Path(output)/'complete.json'
    with path.open('rb') as stream:body=stream.read(16385)
    if not 0<len(body)<=16384:raise RuntimeError('time-null complete absent/oversized')
    value=json.loads(body)
    if type(value) is not dict:raise RuntimeError('time-null original complete must be an object')
    for key,wanted in expected.items():
        if type(value.get(key)) is not type(wanted) or value[key]!=wanted:raise RuntimeError('time-null original identity/scope differs: '+key)
    if any(key in value for key in ('observed_counts','observed_population_sums')):raise RuntimeError('server-only node vectors must not enter the small complete')
    report.update(state='TIME_NULL_SMALL_ORIGINAL_CAPTURED_ONLY',complete_json_read=True,remote_path=str(path),
        bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>32768:raise RuntimeError('time-null original response exceeds32KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def bind_candidates(prepared, receipts, queued):
    cases = dispatch.worker.CASES
    if (prepared.get("state") != "TIME_NULL_ELIGIBLE_COORDINATES_PREPARED_NOT_SUBMITTED"
            or prepared.get("held_cases") != [] or prepared.get("complete_coordinate_order") != list(cases)
            or type(receipts) is not list or len(receipts) != 11 or len(prepared.get("tasks", [])) != 11
            or [row.get("case") for row in receipts] != list(cases)
            or len({row.get("task_id") for row in receipts}) != 11
            or any(re.fullmatch(r"t\d+", row.get("task_id", "")) is None for row in receipts)):
        raise RuntimeError("all eleven original-fold sole receipts/prepared coordinates are required")
    selected, terminal = [], True
    for case, receipt, original in zip(cases, receipts, prepared["tasks"]):
        if (original != dispatch.task(case, original.get("allowed_nodes", []))
                or not original["allowed_nodes"] or any(node not in dispatch.NODES for node in original["allowed_nodes"])
                or {key: receipt.get(key) for key in original} != original
                or receipt.get("state") != "TIME_NULL_SUBMITTED_NOT_ACCEPTED" or receipt.get("scientific_acceptance") is not False):
            raise RuntimeError("time-null receipt differs from its unique original prepared task")
        task = queued[receipt["task_id"]]
        if (task.get("id"), task.get("signature"), task.get("cmd"), task.get("cwd")) != (
                receipt["task_id"], original["signature"], original["command"], dispatch.ROOT):
            raise RuntimeError("time-null cached task/signature/command/cwd identity differs")
        if task.get("status") not in ("done", "failed") or type(task.get("exit_code")) is not int:
            terminal = False
        elif task.get("node") not in original["allowed_nodes"] or any(
                not isinstance(task.get(key), str) or not task[key] for key in ("exit_status_path", "exit_status_token", "log_path")):
            raise RuntimeError("time-null terminal original node/exit/token/log binding missing")
        selected.append((receipt, task))
    return selected if terminal else None


def main_references(base):
    """Reference already accepted joined D/main scalars, not old originals."""
    previous = json.loads(REFERENCE.read_text(encoding="utf-8"))
    rows = previous["folds"]
    if previous.get("fold_count") != 11 or [row["case"] for row in rows] != list(dispatch.worker.CASES):
        raise RuntimeError("the existing accepted eleven-fold scalar references are incomplete")
    result = {}
    for row in rows:
        item = dispatch.worker.definition(base, row["case"])
        if (row["N"], row["K"], row["panel"], row["family"], row["view"]) != (
                item["N"], item["K"], item["panel"], item["family"], item["view"]):
            raise RuntimeError("time-null reference scalar cohort differs")
        result[row["case"]] = dict(main=row["main_fraction"], denominator=row["full_held_denominator"])
    return result


def expected_complete(case, task, base, reference):
    item = dispatch.worker.definition(base, case)
    source, graph, primary, _ = dispatch.worker.locations(item)
    # Dates are fixed by the old fold definition; no observation array is read.
    from datetime import datetime, timezone
    first = int(datetime.fromisoformat(item["held_start"]).replace(tzinfo=timezone.utc).timestamp() * 1000000)
    last = first + (item["rows"] - 1) * item["step_minutes"] * 60000000
    wanted = dict(schema=dispatch.NAME, state="EXACT_CONDITIONAL_TIME_NULL_PUBLISHED_ONLY", case=case,
        family=item["family"], panel=item["panel"], view=item["view"], scale_id=item["scale_id"],
        source_unit=item["source_unit"], model_domain=item["model_domain"], physical_nodes=item["N"], fixed_K=item["K"], held_rows=item["rows"],
        accepted_main_fraction=reference["main"], accepted_full_held_denominator=reference["denominator"],
        original_graph_task=item["graph_task"], original_primary_task=item["primary_task"],
        original_graph_complete=str(graph / "complete.json"), original_primary_complete=str(primary),
        original_boundary_manifest=str(source / "manifest.json"), original_case_config=str(dispatch.worker.BASE_CONFIG),
        original_input_reader=str(dispatch.worker.LOADERS[item["family"]]), held_first_timestamp_us=first, held_last_timestamp_us=last,
        scheduler_task_id=task["id"], node=task["node"], uid=1004, gid=1008,
        runtime=dict(python="3.10.14", numpy="2.1.3"), simulated_instances=0, root_seed=None,
        per_node_details="node_population_details.json", per_node_details_server_only=True)
    for key in ("formal_p_value_or_confidence_interval", "main_projection_recomputed", "basis_refit", "K_reselected",
            "analysis_center_changed", "missing_calendar_or_filled_cells_changed", "phase_or_autocorrelation_preserved",
            "validation_or_future_read", "scientific_acceptance", "complete_stage1b_mechanism", "detector_quantity_or_service_performance"):
        wanted[key] = False
    return wanted


def qualify_scalar(record, expected):
    if any(type(record.get(key)) is not type(value) or record[key] != value for key, value in expected.items()):
        raise ValueError("new time-null scalar task/source/fixed-coordinate identity differs")
    if any(key in record for key in ("observed_counts", "observed_population_sums")):
        raise ValueError("time-null small original includes forbidden server-only vectors")
    def number(key):
        value = record.get(key)
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("time-null scalar is not finite: " + key)
        return value
    def close(value, wanted):
        return math.isclose(value, wanted, rel_tol=1e-8, abs_tol=1e-8)
    denominator, main = number("accepted_full_held_denominator"), number("accepted_main_fraction")
    fixed, population = number("fixed_mask_mean_projection_energy"), number("independent_observed_population_energy")
    energy, eta, delta = number("expected_time_null_energy"), number("expected_time_null_fraction"), number("delta_original_minus_time_null")
    if (denominator <= 0 or not 0 <= main <= 1 or not close(number("computed_full_held_energy"), denominator)
            or min(fixed, population, energy) < 0 or not close(energy, fixed + population)
            or not -1e-8 <= eta <= 1 + 1e-8 or not close(eta, energy / denominator) or not close(delta, main - eta)):
        raise ValueError("time-null D, additive numerator, fraction or paired delta is inconsistent")
    n, rows = record["physical_nodes"], record["held_rows"]
    integer_fields = ("observed_count", "observed_count_per_node_min", "observed_count_per_node_max",
        "zero_observed_columns", "one_observed_columns", "effective_temporal_variation_columns")
    if any(type(record.get(key)) is not int or record[key] < 0 for key in integer_fields):
        raise ValueError("time-null coverage/degeneracy counts must be nonnegative integers")
    count, low, high = (record[key] for key in integer_fields[:3])
    zero, one, effective = (record[key] for key in integer_fields[3:])
    if (not 0 <= low <= high <= rows or not n * low <= count <= n * high
            or zero + one > n or effective > n - zero - one
            or not close(number("observed_coverage"), count / (rows * n))):
        raise ValueError("time-null observed-slot coverage counts are inconsistent")
    status = ("uninformative_full_rank" if record["fixed_K"] == n else
        "not_identified_no_effective_temporal_variation" if effective == 0 else
        "identified_conditional_time_permutation_expectation")
    if record.get("status") != status:
        raise ValueError("time-null degeneracy status disagrees with its fixed rank/effective variation")
    if ((effective == 0 and not close(delta, 0.0)) or (record["fixed_K"] == n and not close(eta, 1.0))):
        raise ValueError("time-null inactive/full-rank diagnostic is inconsistent with its scalar identity")
    return dict(case=record["case"], panel=record["panel"], family=record["family"], view=record["view"],
        task_id=record["scheduler_task_id"], node=record["node"], N=n, K=record["fixed_K"], held_rows=rows,
        full_held_denominator=denominator, main_fraction=main, time_null_fraction=eta, delta=delta, status=status,
        fixed_mask_mean_projection_energy=fixed, independent_observed_population_energy=population,
        expected_time_null_energy=energy, observed_coverage=record["observed_coverage"],
        effective_temporal_variation_columns=effective)


def converge(records, expected):
    if len(records) != 11 or [row.get("case") for row in records] != list(dispatch.worker.CASES) or set(expected) != set(dispatch.worker.CASES):
        raise ValueError("exactly all eleven new unique time-null coordinates in frozen order required")
    rows = [qualify_scalar(row, expected[row["case"]]) for row in records]
    panels = {name: [row for row in rows if row["panel"] == name] for name in
        ("old_eight_fold_followup_separate", "new_three_fold_followup_separate")}
    if [len(part) for part in panels.values()] != [8, 3]:
        raise ValueError("the old-eight and new-three panels must remain separate")
    return dict(state="ELEVEN_TIME_NULL_SCALARS_JOINED_PENDING_FOCUSED_ACCEPTANCE", fold_count=11, panels=panels,
        averages_p_values_or_confidence_intervals_computed=False, old_eight_and_new_three_pooled=False,
        arrays_or_details_read=False, main_projection_or_scientific_math_recomputed=False,
        scientific_acceptance=False, complete_Stage1B_or_Stage2_promoted=False)


def run():
    if (Path.cwd().resolve() != dispatch.LOCAL.resolve() or DESTINATION.exists() or MERGE.exists()
            or Path(str(BASE) + ".intent.json").exists()):
        raise RuntimeError("canonical cwd and unused time-null collector/destination/join required")
    base, _, _ = dispatch.definitions()
    prepared = json.loads(Path(str(dispatch.BASE) + ".prepared.json").read_text(encoding="utf-8"))
    receipts = json.loads(Path(str(dispatch.BASE) + ".receipts.json").read_text(encoding="utf-8"))
    queued = dispatch.records.exact_queue_records([row["task_id"] for row in receipts])
    selected = bind_candidates(prepared, receipts, queued)
    if selected is None:
        return dict(state="ELEVEN_TIME_NULL_COORDINATES_NOT_ALL_CACHED_TERMINAL_NO_SESSION", scientific_acceptance=False)
    references = main_references(base)
    wanted = {receipt["case"]: expected_complete(receipt["case"], task, base, references[receipt["case"]]) for receipt, task in selected}
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", targets=[dict(case=r["case"], task_id=t["id"], node=t["node"],
        exit_status_path=t["exit_status_path"], exit_status_token=t["exit_status_token"], log_path=t["log_path"]) for r, t in selected],
        complete_bytes_per_file_max=MAX_FILE_BYTES, arrays_or_details_read=False, original_reference=str(REFERENCE)))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    originals, records = [], []
    with dispatch.access.KeyObservationSession(keys) as session:
        for receipt, task in selected:
            case = receipt["case"]
            command = dispatch.access.transport.python_command(SOURCE, task["node"], task["id"], case, task["exit_status_path"],
                task["exit_status_token"], task["log_path"], receipt["output"], json.dumps(wanted[case]), environment={"PYTHONDONTWRITEBYTECODE": "1"})
            reply = session.node(task["node"], command, timeout=35)
            save(case + "_result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode()) > MAX_RESPONSE_BYTES:
                raise RuntimeError("time-null selected original request failed/incomplete; no later request/replay")
            observed = json.loads(reply.stdout)
            if (observed.get("task_id"), observed.get("node"), observed.get("case"), observed.get("uid"), observed.get("gid"),
                    observed.get("original_exit_identity_matches"), observed.get("arrays_or_details_read")) != (task["id"], task["node"], case, 1004, 1008, True, False):
                raise RuntimeError("time-null retained original task/node/scope differs")
            fields = observed.get("original_exit", "").strip().split("\t")
            if len(fields) != 3 or fields[2] != task["exit_status_token"] or int(fields[0]) != observed.get("original_exit_code") or int(fields[0]) != task["exit_code"]:
                raise RuntimeError("time-null retained original exit/token differs from cached terminal")
            if observed["original_exit_code"]:
                if observed.get("state") != "TIME_NULL_ORIGINAL_FAILURE_LOG_ONLY" or observed.get("complete_json_read") is not False:
                    raise RuntimeError("time-null original failure capture scope differs")
                save(case + "_failure", observed)
                save("stopped", dict(state="ORIGINAL_TIME_NULL_FAILURE_CAPTURED_NO_LATER_REQUEST", failed_case=case,
                    originals=originals, scientific_acceptance=False))
                raise RuntimeError("time-null original nonzero exit preserved; stop remaining requests")
            body = base64.b64decode(observed["data_base64"], validate=True)
            if (observed.get("state") != "TIME_NULL_SMALL_ORIGINAL_CAPTURED_ONLY" or not 0 < len(body) <= MAX_FILE_BYTES
                    or len(body) != observed.get("bytes") or observed.get("remote_path") != receipt["output"] + "/complete.json"):
                raise RuntimeError("time-null bounded original path/bytes differ")
            path = DESTINATION / (case + "__complete.json"); path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(body)
            if path.read_bytes() != body:
                raise RuntimeError("time-null first original copy byte comparison differs")
            record = json.loads(body)
            qualify_scalar(record, wanted[case])
            records.append(record)
            originals.append(dict(case=case, task_id=task["id"], node=task["node"], original_exit_code=0,
                bytes=len(body), first_copy_bytes_compared=True, local_path=str(path.relative_to(dispatch.LOCAL)).replace("\\", "/")))
    joined = converge(records, wanted)
    with MERGE.open("x", encoding="utf-8") as stream:
        json.dump(joined, stream, sort_keys=True, allow_nan=False); stream.write("\n")
    report = dict(state="ELEVEN_TIME_NULL_FIRST_SMALL_ORIGINALS_AND_SCALAR_JOIN_PENDING_ACCEPTANCE", originals=originals,
        bytes=sum(row["bytes"] for row in originals), scalar_merge=str(MERGE.relative_to(dispatch.LOCAL)).replace("\\", "/"),
        arrays_or_details_read=False, scientific_acceptance=False)
    save("disposition", report); return report


def main(argv=None):
    code = 2
    try:
        if (sys.argv[1:] if argv is None else argv) != ["--execute"]:
            raise RuntimeError("explicit sole eleven-fold time-null readback/join execute required")
        report = run(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_TIME_NULL_COLLECTOR_NO_LATER_REQUEST_NO_REPLAY", error_type=type(exc).__name__, error=str(exc)); save("failure_disposition", report)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
