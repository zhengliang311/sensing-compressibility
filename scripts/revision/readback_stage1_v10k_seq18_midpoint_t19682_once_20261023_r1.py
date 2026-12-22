"""First small scalar original for t19682; no arrays or upper dispatch."""
import argparse
import base64
import json
import math
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq18_midpoint_scalar_once_20261023_r1 as dispatch

TASK = "t19682"
BASE = dispatch.LOCAL / "logs/stage1_v10k_seq18_midpoint_t19682_readback_20261023_r1"
DESTINATION = dispatch.LOCAL / "logs/stage1_v10k_seq18_midpoint_t19682_original_20261023_r1"
QUALIFICATION = dispatch.LOCAL / "logs/stage1_v10k_seq18_midpoint_t19682_focused_qualification_20261023_r1.json"
REMOTE_COMPLETE = dispatch.OUTPUT + "/complete.json"
SOURCE = r'''
import base64,json,math,os,pathlib,socket,sys
node,task,exit_path,token,log_path,complete_path=sys.argv[1:7];expected=json.loads(sys.argv[7]);cached_code=int(sys.argv[8])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('midpoint original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('midpoint original exit missing/oversized')
fields=raw.decode().strip().split(chr(9))
if len(fields)!=3 or fields[2]!=token or not math.isfinite(float(fields[1])) or float(fields[1])<=0:raise RuntimeError('midpoint original exit token/time differs')
code=int(fields[0])
if code!=cached_code:raise RuntimeError('midpoint original and cached terminal exit disagree')
report=dict(task_id=task,node=node,uid=1004,gid=1008,original_exit=raw.decode(),original_exit_code=code,
    original_exit_token_matches=True,arrays_read=False,new_hashes=False,scientific_acceptance=False)
if code:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='MIDPOINT_ORIGINAL_FAILURE_LOG_ONLY',complete_read=False,
        log_bytes=size,log_tail=tail.decode('utf-8','replace'))
else:
    with pathlib.Path(complete_path).open('rb') as stream:body=stream.read(16385)
    if not 0<len(body)<=16384:raise RuntimeError('midpoint small complete missing/oversized')
    value=json.loads(body)
    if type(value) is not dict or any(type(value.get(k)) is not type(v) or value[k]!=v for k,v in expected.items()):raise RuntimeError('midpoint small complete fixed identity/scope differs')
    report.update(state='MIDPOINT_SMALL_ORIGINAL_CAPTURED_PENDING_SCALAR_QUALIFICATION',complete_read=True,
        remote_path=complete_path,bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>32768:raise RuntimeError('midpoint bounded original response exceeds32KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def bind_candidate(prepared, receipt, task):
    tasks = prepared.get("tasks", [])
    item = tasks[0] if len(tasks) == 1 else {}
    nodes = item.get("allowed_nodes", [])
    if (prepared.get("state") != "MIDPOINT_SCALAR_PREPARED_NOT_SUBMITTED" or not nodes
            or any(node not in dispatch.NODES for node in nodes) or len(set(nodes)) != len(nodes)
            or item != dispatch.task(nodes) or receipt.get("state") != "MIDPOINT_SCALAR_SUBMITTED_NOT_ACCEPTED"
            or receipt.get("task_id") != TASK or receipt.get("scientific_acceptance") is not False
            or any(receipt.get(k) != v for k, v in item.items())
            or (task.get("id"), task.get("signature"), task.get("cmd"), task.get("cwd"),
                task.get("cpu_cores"), task.get("ram_mb"), task.get("max_auto_retry")) !=
                (TASK, item["signature"], item["command"], dispatch.ROOT, 1, 1024, 0)):
        raise RuntimeError("sole actual midpoint task/prepared command/resources required")
    if task.get("status") not in ("done", "failed"):
        return None
    if (type(task.get("exit_code")) is not int or task.get("node") not in nodes
            or any(not isinstance(task.get(k), str) or not task[k] for k in ("exit_status_path", "exit_status_token", "log_path"))):
        raise RuntimeError("midpoint terminal original node/exit/token/log missing")
    return item, task


def expected_complete(config, node):
    result = dict(schema=dispatch.NAME, sequence=18, state="NEW_SEQ18_MIDPOINT_SCALAR_COMPARISON_FINISHED",
        scheduler_task_id=TASK, node=node, uid=1004, gid=1008, accepted_lower_task="t18549",
        accepted_lower_run_id=dispatch.worker.LOWER_RUN, original_sources=config["original_sources"],
        local_child_acceptance=config["child_acceptance"], runtime=dict(python="3.10.14", numpy="2.1.3"),
        original_scalar_files=config["files"], scalar_fields_read=["eigenvalues", "modal_energy"],
        exit_zero_means_comparison_executed_not_scientific_agreement=True)
    for key in ("arrays_returned_to_local", "residual_validator_eigensolver_or_accepted_leaf_revalidation",
            "new_hashes_computed", "other_accepted_leaves_or_failed_t13492_arrays_read", "independent_completeness_witness", "scientific_acceptance"):
        result[key] = False
    return result


def qualify_scalar(record, expected, config):
    if any(type(record.get(k)) is not type(v) or record[k] != v for k, v in expected.items()):
        raise ValueError("new scalar original task/source/runtime/scope differs")
    resources = record.get("start_resources", {})
    if (resources.get("cpu") != 1 or resources.get("virtual_limit_bytes") != 1073741824
            or type(resources.get("affinity_cpu_count")) is not int or resources["affinity_cpu_count"] < 1
            or type(resources.get("mem_available_kib")) is not int or resources["mem_available_kib"] < 1048576):
        raise ValueError("original scalar compute resource record differs")
    comparison = record.get("comparison", {}); match = comparison.get("lower_to_historical_parent_subset", {})
    partition, midpoint = comparison.get("diagnostic_parent_partition", {}), comparison.get("midpoint", {})
    def number(value, label):
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("nonfinite scalar: " + label)
        return value
    def count(value, label):
        if type(value) is not int or value < 0:
            raise ValueError("invalid diagnostic count: " + label)
        return value
    def close(actual, wanted):
        return math.isclose(actual, wanted, rel_tol=1e-12, abs_tol=1e-14)
    accepted, diagnostic = count(match.get("accepted_count"), "accepted"), count(match.get("diagnostic_count"), "subset")
    if accepted != 119 or match.get("counts_match") is not (diagnostic == 119) or match.get("count_difference") != 119 - diagnostic:
        raise ValueError("new119 diagnostic subset count relation differs")
    spectral, modal = match.get("spectral_match_max_abs"), match.get("modal_match_max_abs")
    if diagnostic == 119:
        spectral, modal = number(spectral, "spectral"), number(modal, "modal")
        if min(spectral, modal) < 0:
            raise ValueError("negative absolute per-mode difference")
        mode_pass = spectral <= 1e-8 and modal <= 1e-6
    else:
        if spectral is not None or modal is not None:
            raise ValueError("unequal-length diagnostic must not claim paired mode errors")
        mode_pass = False
    if match.get("comparison_passed") is not mode_pass:
        raise ValueError("original per-mode verdict differs from fixed tolerances")
    total, before, middle, right, failed_interval = [count(partition.get(k), k) for k in
        ("parent_count", "below_0_9625_count", "lower_subset_count", "upper_subset_count", "failed_parent_interval_observed_count")]
    near_start, near_mid = count(midpoint.get("near_start_count"), "near start"), count(midpoint.get("near_midpoint_count"), "near midpoint")
    if (partition.get("interval") != [.95, .975] or middle != diagnostic or before + middle + right > total
            or total - before - middle - right > near_start + near_mid
            or not middle + right <= failed_interval <= middle + right + near_mid
            or partition.get("failed_task_t13492_count243_is_expected_count") is not False
            or partition.get("count_difference_from243") != failed_interval - 243):
        raise ValueError("actual parent diagnostic partition is inconsistent")
    boundary, tolerance = .96875, 1e-8
    accepted_max = number(midpoint.get("accepted_lower_max"), "accepted left max")
    left, right_value = midpoint.get("historical_left_neighbor"), midpoint.get("historical_right_neighbor")
    if left is not None:
        left = number(left, "historical left")
    if right_value is not None:
        right_value = number(right_value, "historical right")
    if (midpoint.get("boundary") != boundary or midpoint.get("boundary_exclusion") != tolerance
            or accepted_max != config["accepted_lower"]["eigenvalue_max"]
            or not close(number(midpoint.get("accepted_left_gap"), "accepted gap"), boundary - accepted_max)):
        raise ValueError("actual accepted maximum/midpoint geometry differs")
    for actual, wanted, label in ((midpoint.get("historical_left_gap"), None if left is None else boundary - left, "left gap"),
            (midpoint.get("historical_right_gap"), None if right_value is None else right_value - boundary, "right gap"),
            (midpoint.get("actual_shared_gap"), None if right_value is None else right_value - accepted_max, "shared gap")):
        if (wanted is None and actual is not None) or (wanted is not None and not close(number(actual, label), wanted)):
            raise ValueError("actual midpoint gap arithmetic differs")
    geometry = bool(left is not None and right_value is not None and near_start == near_mid == 0
        and config["accepted_lower"]["eigenvalue_min"] > .9625 + tolerance
        and accepted_max < boundary - tolerance and left < boundary - tolerance
        and boundary + tolerance < right_value < .975 - tolerance)
    passed = bool(mode_pass and geometry)
    disposition = "NEW_LOWER_PARENT_SCALAR_AND_MIDPOINT_PASS_PENDING_INDEPENDENT_ACCEPTANCE" if passed else "SCALAR_OR_BOUNDARY_DISAGREEMENT_HOLD"
    if (midpoint.get("geometry_passed") is not geometry or comparison.get("comparison_passed") is not passed
            or record.get("comparison_passed") is not passed or comparison.get("disposition") != disposition
            or comparison.get("accepted_lower_count") != 119 or comparison.get("new_per_mode_comparisons") != 1
            or comparison.get("upper_boundary_numerically_eligible") is not passed
            or comparison.get("upper_expected_count") is not None
            or any(comparison.get(k) is not False for k in ("diagnostic_upper_count_is_completeness_witness",
                "upper_ready_or_submitted", "historical_parent_or_failed_t13492_accepted", "full_stage1_or_energy_promoted"))):
        raise ValueError("comparison verdict or downstream interpretation differs")
    if passed and (before + middle + right != total or failed_interval != middle + right):
        raise ValueError("separated actual partition must exhaust the observed parent")
    return dict(state="MIDPOINT_SCALAR_PASS_PENDING_INDEPENDENT_ACCEPTANCE" if passed else "MIDPOINT_SCALAR_ADVERSE_RESULT_HOLD",
        verdict="PASS_SCALAR_PREDECESSOR_ONLY" if passed else "HOLD_SCALAR_OR_BOUNDARY_DISAGREEMENT",
        task_id=TASK, node=expected["node"], comparison_passed=passed, lower_count=119,
        spectral_match_max_abs=spectral, modal_match_max_abs=modal, actual_midpoint=midpoint,
        actual_diagnostic_partition=partition, upper_expected_count=None,
        residual_validator_arrays_or_new_science=False, upper_dispatch_authorized=False,
        parent_full_stage1_or_energy_promoted=False)


def decode_original(observed, node):
    if (observed.get("state") != "MIDPOINT_SMALL_ORIGINAL_CAPTURED_PENDING_SCALAR_QUALIFICATION"
            or (observed.get("task_id"), observed.get("node"), observed.get("original_exit_code"), observed.get("original_exit_token_matches")) != (TASK, node, 0, True)
            or observed.get("remote_path") != REMOTE_COMPLETE or observed.get("complete_read") is not True):
        raise ValueError("sole original complete path/exit identity differs")
    body = base64.b64decode(observed["data_base64"], validate=True)
    if len(body) != observed.get("bytes") or not 0 < len(body) <= 16384:
        raise ValueError("new original complete byte bound differs")
    return body


def execute():
    if (Path.cwd().resolve() != dispatch.LOCAL.resolve() or DESTINATION.exists()
            or Path(str(BASE) + ".intent.json").exists()):
        raise RuntimeError("unused canonical one-shot collector/destination required")
    prepared = json.loads(Path(str(dispatch.BASE) + ".prepared.json").read_text(encoding="utf-8"))
    receipt = json.loads(Path(str(dispatch.BASE) + ".submission_receipt.json").read_text(encoding="utf-8"))
    task = dispatch.records.exact_queue_records([TASK])[TASK]
    selected = bind_candidate(prepared, receipt, task)
    if selected is None:
        return dict(state="T19682_NOT_CACHED_TERMINAL_NO_SESSION", scientific_acceptance=False)
    expected = expected_complete(prepared["source_binding"], task["node"])
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", task=task, receipt=receipt, expected=expected))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with dispatch.access.KeyObservationSession(keys) as session:
        command = dispatch.access.transport.python_command(SOURCE, task["node"], TASK, task["exit_status_path"],
            task["exit_status_token"], task["log_path"], REMOTE_COMPLETE, json.dumps(expected), str(task["exit_code"]),
            environment={"PYTHONDONTWRITEBYTECODE": "1"})
        reply = session.node(task["node"], command, timeout=35)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:
            raise RuntimeError("selected midpoint readback incomplete; no later action or replay")
        observed = json.loads(reply.stdout)
    if observed.get("state") == "MIDPOINT_ORIGINAL_FAILURE_LOG_ONLY":
        if (observed.get("task_id"), observed.get("node"), observed.get("original_exit_code"), observed.get("original_exit_token_matches")) != (TASK, task["node"], task["exit_code"], True):
            raise ValueError("original failure identity differs")
        return dict(observed, scientific_acceptance=False, upper_dispatch_authorized=False)
    body = decode_original(observed, task["node"])
    DESTINATION.mkdir()
    target = DESTINATION / "complete.json"
    with target.open("xb") as stream:
        stream.write(body)
    if target.read_bytes() != body:
        raise RuntimeError("first new small original copy differs; no replay")
    return dict(state="T19682_SMALL_ORIGINAL_FIRST_COPIED_PENDING_SCALAR_QUALIFICATION", task_id=TASK,
        node=task["node"], bytes=len(body), first_copy_bytes_compared=True, original_exit_code=0,
        original_exit_token_matches=True, arrays_read=False, scientific_acceptance=False)


def qualify():
    disposition = json.loads(Path(str(BASE) + ".execute_disposition.json").read_text(encoding="utf-8"))
    if disposition.get("state") != "T19682_SMALL_ORIGINAL_FIRST_COPIED_PENDING_SCALAR_QUALIFICATION" or disposition.get("first_copy_bytes_compared") is not True:
        raise RuntimeError("first successful original copy disposition required; no copy verification repeated")
    prepared = json.loads(Path(str(dispatch.BASE) + ".prepared.json").read_text(encoding="utf-8"))
    report = qualify_scalar(json.loads((DESTINATION / "complete.json").read_text(encoding="utf-8")),
        expected_complete(prepared["source_binding"], disposition["node"]), prepared["source_binding"])
    with QUALIFICATION.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, sort_keys=True, allow_nan=False); stream.write("\n")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("execute", "qualify"))
    args = parser.parse_args(argv); code = 2
    try:
        report = execute() if args.phase == "execute" else qualify(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_MIDPOINT_READBACK_NO_LATER_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
