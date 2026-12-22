"""First fixed five scalar originals; no arrays or comparison helper execution."""
import argparse
import base64
import json
import math
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_five_parent_scalar_comparisons_once_20261025_r1 as dispatch

BASE = dispatch.LOCAL / "logs/stage1_v10k_five_parent_scalar_t19720_24_readback_20261025_r1"
DESTINATION = dispatch.LOCAL / "logs/stage1_v10k_five_parent_scalar_t19720_24_originals_20261025_r1"
MERGE = dispatch.LOCAL / "logs/stage1_v10k_five_parent_scalar_t19720_24_mechanical_merge_20261025_r1.json"
FIXED = ((10, "t19720"), (12, "t19721"), (14, "t19722"), (16, "t19723"), (20, "t19724"))
SOURCE = r'''
import base64,json,math,os,pathlib,socket,sys
node,task,sequence,exit_path,token,log_path,complete_path=sys.argv[1:8];expected=json.loads(sys.argv[8]);cached_exit=int(sys.argv[9]);sequence=int(sequence)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new pair original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('new pair original exit absent/oversized')
fields=raw.decode().strip().split(chr(9))
if len(fields)!=3 or fields[2]!=token or not math.isfinite(float(fields[1])) or float(fields[1])<=0:raise RuntimeError('new pair original exit/token/time differs')
code=int(fields[0])
if code!=cached_exit:raise RuntimeError('new pair cached and original exit disagree')
report=dict(task_id=task,sequence=sequence,node=node,uid=1004,gid=1008,original_exit=raw.decode(),original_exit_code=code,
    original_exit_token_matches=True,arrays_or_helpers_read_or_executed=False,new_hashes=False,scientific_acceptance=False)
if code:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='PAIR_ORIGINAL_FAILURE_LOG_ONLY',complete_read=False,log_bytes=size,log_tail=tail.decode('utf-8','replace'))
else:
    with pathlib.Path(complete_path).open('rb') as stream:body=stream.read(16385)
    if not 0<len(body)<=16384:raise RuntimeError('new pair small complete absent/oversized')
    value=json.loads(body)
    if type(value) is not dict or any(type(value.get(k)) is not type(v) or value[k]!=v for k,v in expected.items()):raise RuntimeError('new pair complete fixed identity/scope differs')
    report.update(state='PAIR_SMALL_ORIGINAL_CAPTURED_PENDING_FOCUSED_ACCEPTANCE',complete_read=True,remote_path=complete_path,
        bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode())>32768:raise RuntimeError('new pair bounded response exceeds32KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def bind_candidates(prepared, receipts, queued):
    if (prepared.get("state") != "FIVE_PAIR_SCALARS_PREPARED_NOT_SUBMITTED" or prepared.get("held_sequences") != []
            or len(prepared.get("tasks", [])) != 5 or [(r.get("sequence"), r.get("task_id")) for r in receipts] != list(FIXED)):
        raise RuntimeError("exact five actual prepared tasks/receipts required")
    selected, terminal = [], True
    for (sequence, task_id), item, receipt in zip(FIXED, prepared["tasks"], receipts):
        nodes = item.get("allowed_nodes", [])
        if (not nodes or len(set(nodes)) != len(nodes) or any(node not in dispatch.NODES for node in nodes)
                or item != dispatch.task(sequence, nodes) or receipt.get("state") != "NEW_PAIR_SCALAR_SUBMITTED_NOT_ACCEPTED"
                or receipt.get("scientific_acceptance") is not False or any(receipt.get(k) != value for k, value in item.items())):
            raise RuntimeError("new pair actual prepared command/resources differ")
        task = queued[task_id]
        identity = dict(id=task_id, signature=item["signature"], cmd=item["command"], cwd=dispatch.ROOT,
            cpu_cores=1, ram_mb=1024, allowed_nodes=nodes, max_auto_retry=0)
        if any(task.get(key) != value for key, value in identity.items()):
            raise RuntimeError("new pair exact cached task identity/resources differ")
        if task.get("status") not in ("done", "failed"):
            terminal = False
        elif (type(task.get("exit_code")) is not int or task.get("node") not in nodes
                or any(not isinstance(task.get(key), str) or not task[key] for key in ("exit_status_path", "exit_status_token", "log_path"))):
            raise RuntimeError("new pair terminal original node/exit/token/log missing")
        selected.append((receipt, task))
    return selected if terminal else None


def expected_record(sequence, task, binding):
    row = binding["cases"][str(sequence)]
    result = dict(schema=dispatch.NAME, sequence=sequence, state="NEW_PARENT_LEFT_AND_CUT_SCALAR_COMPARISON_FINISHED",
        scheduler_task_id=task["id"], launch_token=task["exit_status_token"], node=task["node"], uid=1004, gid=1008,
        accepted_left=row["accepted_left"], split=row["split"], parent_interval=row["parent_interval"],
        original_scalar_files=row["files"], original_sources=binding["helpers"], runtime=dict(python="3.10.14", numpy="2.1.3"),
        scalar_fields_read=["eigenvalues", "modal_energy"], exit_zero_means_comparison_executed_not_scientific_agreement=True)
    for key in ("arrays_returned_to_local", "residual_validator_eigensolver_or_accepted_leaf_revalidation", "new_hashes_computed",
            "other_pair_arrays_read", "independent_completeness_witness", "scientific_acceptance"):
        result[key] = False
    return result


def mechanical_summary(record, expected):
    if any(type(record.get(key)) is not type(value) or record[key] != value for key, value in expected.items()):
        raise ValueError("new scalar original task/input/token/scope differs")
    resources, comparison = record.get("start_resources", {}), record.get("comparison", {})
    passed = comparison.get("comparison_passed")
    wanted = "SCALAR_PREDECESSOR_PASS_PENDING_INDEPENDENT_ACCEPTANCE" if passed else "SCALAR_OR_BOUNDARY_DISAGREEMENT_HOLD"
    if (resources.get("cpu") != 1 or resources.get("virtual_limit_bytes") != 1073741824
            or type(resources.get("affinity_cpu_count")) is not int or resources["affinity_cpu_count"] < 1
            or type(resources.get("mem_available_kib")) is not int or resources["mem_available_kib"] < 1048576
            or type(passed) is not bool or record.get("comparison_passed") is not passed or comparison.get("disposition") != wanted
            or comparison.get("accepted_left_count") != expected["accepted_left"]["n_eigenpairs"]
            or comparison.get("new_per_mode_comparisons") != 1 or comparison.get("right_expected_count") is not None
            or comparison.get("right_boundary_numerically_eligible") is not passed
            or any(comparison.get(key) is not False for key in ("diagnostic_upper_count_is_completeness_witness", "right_ready_or_submitted",
                "historical_parent_accepted", "full_stage1_or_energy_promoted"))):
        raise ValueError("new scalar resource/verdict/held-right interpretation differs")
    return dict(sequence=record["sequence"], task_id=record["scheduler_task_id"], node=record["node"],
        state="REPORTED_SCALAR_PASS_PENDING_FOCUSED_ACCEPTANCE" if passed else "REPORTED_SCALAR_ADVERSE_HOLD",
        comparison_passed=passed, comparison=comparison, original_scalar_files=record["original_scalar_files"],
        independent_mathematical_acceptance=False, right_expected_count=None, right_dispatch_authorized=False)


def decode_original(observed, sequence, task, output):
    if (observed.get("state") != "PAIR_SMALL_ORIGINAL_CAPTURED_PENDING_FOCUSED_ACCEPTANCE"
            or (observed.get("task_id"), observed.get("sequence"), observed.get("node"), observed.get("original_exit_code"), observed.get("original_exit_token_matches")) !=
                (task["id"], sequence, task["node"], 0, True)
            or observed.get("remote_path") != output + "/complete.json" or observed.get("complete_read") is not True):
        raise ValueError("new pair exact original path/exit identity differs")
    body = base64.b64decode(observed["data_base64"], validate=True)
    if len(body) != observed.get("bytes") or not 0 < len(body) <= 16384:
        raise ValueError("new pair original complete byte bound differs")
    return body


def execute():
    if (Path.cwd().resolve() != dispatch.LOCAL.resolve() or DESTINATION.exists() or MERGE.exists()
            or Path(str(BASE) + ".intent.json").exists()):
        raise RuntimeError("unused canonical fixed five-original collector required")
    prepared = json.loads(Path(str(dispatch.BASE) + ".prepared.json").read_text(encoding="utf-8"))
    receipts = json.loads(Path(str(dispatch.BASE) + ".receipts.json").read_text(encoding="utf-8"))
    queued = dispatch.records.exact_queue_records([task for _, task in FIXED])
    selected = bind_candidates(prepared, receipts, queued)
    if selected is None:
        return dict(state="FIVE_PAIR_TASKS_NOT_ALL_CACHED_TERMINAL_NO_SESSION", remote_requests=0, scientific_acceptance=False)
    save("intent", dict(state="CONSUMED_BEFORE_ONE_SESSION_FIVE_FIXED_REQUESTS", selected=[dict(receipt=r, task=t) for r, t in selected],
        scope="ONLY_ORIGINAL_EXIT_TOKEN_THEN_COMPLETE_LE16KiB_OR_FAILURE_LOG_LE4KiB"))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    summaries, files = [], []
    with dispatch.access.KeyObservationSession(keys) as session:
        for (sequence, _), (receipt, task) in zip(FIXED, selected):
            expected = expected_record(sequence, task, prepared["binding"])
            command = dispatch.access.transport.python_command(SOURCE, task["node"], task["id"], str(sequence), task["exit_status_path"],
                task["exit_status_token"], task["log_path"], receipt["output"] + "/complete.json", json.dumps(expected), str(task["exit_code"]),
                environment={"PYTHONDONTWRITEBYTECODE": "1"})
            reply = session.node(task["node"], command, timeout=35)
            save("seq" + str(sequence) + "_result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:
                raise RuntimeError("new pair selected request incomplete; no next request/reconnect/replay")
            observed = json.loads(reply.stdout)
            if observed.get("state") == "PAIR_ORIGINAL_FAILURE_LOG_ONLY":
                if (observed.get("task_id"), observed.get("sequence"), observed.get("node"), observed.get("original_exit_code"), observed.get("original_exit_token_matches")) != (task["id"], sequence, task["node"], task["exit_code"], True):
                    raise ValueError("new pair original failure identity differs")
                return dict(state="HOLD_ORIGINAL_PAIR_FAILURE_NO_LATER_REQUEST", failure=observed, first_copied_files=files,
                    earlier_scalar_summaries=summaries, scientific_acceptance=False)
            body = decode_original(observed, sequence, task, receipt["output"])
            if not DESTINATION.exists():
                DESTINATION.mkdir()
            target = DESTINATION / ("seq" + str(sequence) + ".complete.json")
            with target.open("xb") as stream:
                stream.write(body)
            if target.read_bytes() != body:
                raise RuntimeError("new first small-original copy differs; no replay")
            files.append(dict(sequence=sequence, task_id=task["id"], node=task["node"], bytes=len(body), original_exit_code=0,
                original_exit_token_matches=True, first_copy_bytes_compared=True))
            summaries.append(mechanical_summary(json.loads(body), expected))
    result = dict(state="FIVE_PAIR_ORIGINALS_MECHANICALLY_JOINED_PENDING_FOCUSED_ACCEPTANCE", coordinate_order=[sequence for sequence, _ in FIXED],
        pairs=summaries, first_originals=files, bytes=sum(row["bytes"] for row in files), comparison_false_is_technical_failure=False,
        arrays_or_comparison_helpers_read_or_executed=False, new_scalar_statistics_computed=False, right_dispatch_authorized=False,
        right_expected_counts=[None] * 5, parent_full_stage1_or_energy_promoted=False)
    with MERGE.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, sort_keys=True, allow_nan=False); stream.write("\n")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--execute", action="store_true")
    if not parser.parse_args(argv).execute:
        print(json.dumps(dict(state="FIVE_PAIR_FIRST_SMALL_SCOPE_PREPARED_ONLY", remote_requests=0))); return 0
    code = 2
    try:
        report = execute(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_FIVE_PAIR_READBACK_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report.get("state") != "FIVE_PAIR_TASKS_NOT_ALL_CACHED_TERMINAL_NO_SESSION":
        save("disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
