"""Each new diagnostic original may return independently after its own terminal exit."""
import argparse
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import continue_stage1_v10k_modal_location_submit_linked_once_20261026_r2 as linked

dispatch = linked.prior
FIXED = {10: "t21101", 12: "t21102"}
BASE = dispatch.LOCAL / "logs/stage1_v10k_modal_location_t21101_02_readback_20261026_r1"
DESTINATION = dispatch.LOCAL / "logs/stage1_v10k_modal_location_t21101_02_originals_20261026_r1"
SOURCE = r'''
import base64,json,math,os,pathlib,socket,sys
node,task,sequence,exit_path,token,log_path,complete_path=sys.argv[1:8];expected=json.loads(sys.argv[8]);cached_exit=int(sys.argv[9]);sequence=int(sequence)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new diagnostic original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('new diagnostic original exit absent/oversized')
fields=raw.decode().strip().split(chr(9))
if len(fields)!=3 or fields[2]!=token or not math.isfinite(float(fields[1])) or float(fields[1])<=0:raise RuntimeError('new diagnostic original token/time differs')
code=int(fields[0])
if code!=cached_exit:raise RuntimeError('new diagnostic cached/original exit differs')
report=dict(task_id=task,sequence=sequence,node=node,uid=1004,gid=1008,original_exit=raw.decode(),original_exit_code=code,
    original_exit_token_matches=True,arrays_or_scientific_helpers_read_or_executed=False,new_hashes=False,scientific_acceptance=False)
if code:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='MODAL_LOCATION_ORIGINAL_FAILURE_LOG_ONLY',complete_read=False,log_bytes=size,log_tail=tail.decode('utf-8','replace'))
else:
    with pathlib.Path(complete_path).open('rb') as stream:body=stream.read(16385)
    if not 0<len(body)<=16384:raise RuntimeError('new diagnostic complete absent/oversized')
    value=json.loads(body)
    if type(value) is not dict or any(type(value.get(k)) is not type(v) or value[k]!=v for k,v in expected.items()):raise RuntimeError('new diagnostic fixed complete identity/scope differs')
    report.update(state='MODAL_LOCATION_SMALL_ORIGINAL_CAPTURED_ONLY',complete_read=True,remote_path=complete_path,
        bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode())>32768:raise RuntimeError('new diagnostic small response exceeds32KiB')
print(encoded)
'''


def base(sequence): return Path(str(BASE) + ".seq" + str(sequence))


def save(sequence, label, value):
    with Path(str(base(sequence)) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def bind_candidate(sequence, prepared, receipts, receipt, task):
    tasks = prepared.get("tasks", [])
    if (prepared.get("state") != "TWO_MODAL_LOCATION_DIAGNOSTICS_PREPARED_NOT_SUBMITTED" or prepared.get("held_sequences") != []
            or [row.get("sequence") for row in tasks] != [10, 12]
            or [(row.get("sequence"), row.get("task_id")) for row in receipts] != list(FIXED.items())):
        raise RuntimeError("exact installed preparation and linked two-task receipts required")
    item = next(row for row in tasks if row["sequence"] == sequence); nodes = item.get("allowed_nodes", [])
    aggregate = next(row for row in receipts if row["sequence"] == sequence)
    if (not nodes or len(set(nodes)) != len(nodes) or any(node not in dispatch.NODES for node in nodes)
            or item != dispatch.task(sequence, nodes) or receipt != aggregate
            or receipt.get("state") != "NEW_MODAL_LOCATION_DIAGNOSTIC_SUBMITTED_NOT_ACCEPTED"
            or receipt.get("scientific_acceptance") is not False or any(receipt.get(key) != value for key, value in item.items())):
        raise RuntimeError("same diagnostic receipt/linked slot/prepared command differs")
    identity = dict(id=FIXED[sequence], signature=item["signature"], cmd=item["command"], cwd=dispatch.ROOT,
        cpu_cores=1, ram_mb=1024, allowed_nodes=nodes, max_auto_retry=0)
    if any(task.get(key) != value for key, value in identity.items()):
        raise RuntimeError("new diagnostic actual cached identity/resources differ")
    if task.get("status") not in ("done", "failed"): return None
    if (type(task.get("exit_code")) is not int or task.get("node") not in nodes
            or any(not isinstance(task.get(key), str) or not task[key] for key in ("exit_status_path", "exit_status_token", "log_path"))):
        raise RuntimeError("new diagnostic terminal node/original exit/token/log not observed")
    return item, task


def expected_record(sequence, task, binding):
    row = binding["cases"][str(sequence)]
    result = dict(schema=dispatch.NAME, sequence=sequence, scheduler_task_id=task["id"], launch_token=task["exit_status_token"], node=task["node"], uid=1004, gid=1008,
        accepted_left=row["accepted_left"], original_comparison=row["original_comparison"], original_scalar_files=row["files"],
        state="NEW_MODAL_DIFFERENCE_LOCATION_DIAGNOSTIC_ONLY", runtime=dict(python="3.10.14", numpy="2.1.3"), scalar_fields_read=["eigenvalues", "modal_energy"])
    for key in ("original_complete_or_comparison_helper_reexecuted", "arrays_returned_to_local", "eigensolve_residual_validator_or_new_hash",
            "accepted_left_or_historical_parent_reaccepted", "right_released", "scientific_acceptance"):
        result[key] = False
    return result


def retained_summary(record, expected):
    if any(type(record.get(key)) is not type(value) or record[key] != value for key, value in expected.items()):
        raise ValueError("new diagnostic original task/token/input/scope differs")
    resources = record.get("resources", {}); diagnostic = record.get("diagnostic", {})
    if (resources.get("cpu") != 1 or resources.get("virtual_limit_bytes") != 1073741824
            or type(resources.get("affinity_cpu_count")) is not int or resources["affinity_cpu_count"] < 1
            or type(resources.get("mem_available_kib")) is not int or resources["mem_available_kib"] < 1048576
            or diagnostic.get("compared_modes") != expected["accepted_left"]["n_eigenpairs"] or diagnostic.get("modal_atol_unchanged") != 1e-6
            or diagnostic.get("original_comparison_hold_unchanged") is not True
            or any(diagnostic.get(key) is not False for key in ("residual_arrays_read", "eigenvectors_available_or_read",
                "near_degeneracy_or_subspace_consistency_established", "local_or_broad_bias_cause_inferred", "grouping_or_modal_rule_changed",
                "accepted_left_acceptance_changed", "right_dispatch_authorized"))):
        raise ValueError("new diagnostic resource/scope or retained scientific hold differs")
    return dict(state="ORIGINAL_MODAL_LOCATION_DIAGNOSTIC_RETAINED_PENDING_FOCUSED_INTERPRETATION", sequence=record["sequence"],
        task_id=record["scheduler_task_id"], node=record["node"], diagnostic=diagnostic,
        original_comparison=record["original_comparison"], right_released=False, old_hold_changed=False, scientific_acceptance=False)


def decode_original(observed, sequence, task, output):
    if (observed.get("state") != "MODAL_LOCATION_SMALL_ORIGINAL_CAPTURED_ONLY"
            or (observed.get("task_id"), observed.get("sequence"), observed.get("node"), observed.get("original_exit_code"), observed.get("original_exit_token_matches")) != (task["id"], sequence, task["node"], 0, True)
            or observed.get("remote_path") != output + "/complete.json" or observed.get("complete_read") is not True):
        raise ValueError("new diagnostic original complete path/exit differs")
    body = base64.b64decode(observed["data_base64"], validate=True)
    if len(body) != observed.get("bytes") or not 0 < len(body) <= 16384:
        raise ValueError("new diagnostic original complete byte bound differs")
    return body


def execute(sequence):
    target = DESTINATION / ("seq" + str(sequence) + ".complete.json")
    if (Path.cwd().resolve() != dispatch.LOCAL.resolve() or target.exists() or Path(str(base(sequence)) + ".intent.json").exists()):
        raise RuntimeError("unused exact per-case original consumer required")
    prepared = json.loads(Path(str(dispatch.BASE) + ".prepared.json").read_text(encoding="utf-8"))
    receipts = json.loads(Path(str(linked.BASE) + ".receipts.json").read_text(encoding="utf-8"))
    receipt = json.loads(Path(str(linked.slot(sequence)) + ".seq" + str(sequence) + "_receipt.json").read_text(encoding="utf-8"))
    task = dispatch.records.exact_queue_records([FIXED[sequence]])[FIXED[sequence]]
    selected = bind_candidate(sequence, prepared, receipts, receipt, task)
    if selected is None:
        return dict(state="THIS_DIAGNOSTIC_NOT_CACHED_TERMINAL_NO_SESSION", sequence=sequence, task_id=FIXED[sequence], remote_requests=0)
    expected = expected_record(sequence, task, prepared["binding"])
    save(sequence, "intent", dict(state="CONSUMED_BEFORE_ONE_EXACT_ORIGINAL_REQUEST", receipt=receipt, task=task, expected=expected,
        other_case_observed_or_waited_for=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with dispatch.access.KeyObservationSession(keys) as session:
        command = dispatch.access.transport.python_command(SOURCE, task["node"], task["id"], str(sequence), task["exit_status_path"], task["exit_status_token"],
            task["log_path"], receipt["output"] + "/complete.json", json.dumps(expected), str(task["exit_code"]), environment={"PYTHONDONTWRITEBYTECODE": "1"})
        reply = session.node(task["node"], command, timeout=35)
        save(sequence, "result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:
            raise RuntimeError("selected diagnostic readback incomplete; no later request/reconnect/replay")
        observed = json.loads(reply.stdout)
    if observed.get("state") == "MODAL_LOCATION_ORIGINAL_FAILURE_LOG_ONLY":
        if (observed.get("task_id"), observed.get("sequence"), observed.get("node"), observed.get("original_exit_code"), observed.get("original_exit_token_matches")) != (task["id"], sequence, task["node"], task["exit_code"], True):
            raise ValueError("new diagnostic failure identity differs")
        return dict(state="HOLD_ORIGINAL_DIAGNOSTIC_FAILURE_NO_LATER_ACTION_THIS_RUN", original_failure=observed, right_released=False)
    body = decode_original(observed, sequence, task, receipt["output"])
    if not DESTINATION.exists(): DESTINATION.mkdir()
    with target.open("xb") as stream: stream.write(body)
    if target.read_bytes() != body: raise RuntimeError("first new diagnostic small-original byte copy differs; no replay")
    summary = retained_summary(json.loads(body), expected)
    return dict(summary, bytes=len(body), first_copy_bytes_compared=True, original_exit_code=0, original_exit_token_matches=True,
        local_original=str(target.relative_to(dispatch.LOCAL)), independent_other_case_can_be_collected_at_its_own_terminal_time=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--sequence", choices=tuple(FIXED), type=int, required=True); parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="ONE_CASE_ORIGINAL_READBACK_PREPARED_ONLY", sequence=args.sequence, remote_requests=0))); return 0
    code = 2
    try:
        report = execute(args.sequence); code = 0
    except Exception as exc:
        report = dict(state="HOLD_NEW_DIAGNOSTIC_ORIGINAL_NO_LATER_ACTION_OR_REPLAY", sequence=args.sequence, error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get("state") != "THIS_DIAGNOSTIC_NOT_CACHED_TERMINAL_NO_SESSION": save(args.sequence, "disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
