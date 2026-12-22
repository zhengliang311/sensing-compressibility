"""Sole midpoint2 task's first terminal scalar original; no science acceptance."""
import argparse
import base64
import json
import math
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq18_midpoint2_once_20261029_r1 as control
from readback_tamu_neutral_export_once_20261028_r1 import SOURCE as GENERIC_SOURCE

BASE = control.LOCAL / "logs/stage1_v10k_seq18_midpoint2_readback_20261029_r1"
DESTINATION = control.LOCAL / "logs/stage1_v10k_seq18_midpoint2_original_20261029_r1"
TASK = "t22204"
SOURCE = GENERIC_SOURCE.replace("NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY", "MIDPOINT2_ORIGINAL_FAILURE_LOG_ONLY").replace(
    "NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY", "MIDPOINT2_SMALL_COMPLETE_CAPTURED_ONLY")


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def bind_task(prepared, receipt, task):
    items = prepared.get("tasks", []); nodes = items[0].get("allowed_nodes", []) if len(items) == 1 else []
    if (prepared.get("state") != "MIDPOINT2_PREPARED_NOT_SUBMITTED" or not nodes
            or len(nodes) != len(set(nodes)) or any(node not in control.NODES for node in nodes)
            or items != [control.task(nodes)]):
        raise RuntimeError("sole fixed midpoint2 preparation/command/resources required")
    task_id = receipt.get("task_id", "")
    if task_id != TASK or receipt != dict(items[0], task_id=TASK,
            state="MIDPOINT2_SUBMITTED_NOT_ACCEPTED", scientific_acceptance=False):
        raise RuntimeError("midpoint2 sole original actual receipt required; no task substitution")
    wanted = dict(id=task_id, signature=control.SIGNATURE, cmd=items[0]["command"], cwd=control.ROOT,
        cpu_cores=1, ram_mb=1024, allowed_nodes=nodes, max_auto_retry=0)
    if any(task.get(key) != value for key, value in wanted.items()):
        raise RuntimeError("midpoint2 cached identity/resources differ from sole receipt")
    if task.get("status") not in ("done", "failed"): return None
    if (task.get("node") not in nodes or type(task.get("exit_code")) is not int
            or (task["status"] == "done") != (task["exit_code"] == 0) or any(
                not isinstance(task.get(key), str) or not task[key] for key in ("exit_status_path", "exit_status_token", "log_path"))):
        raise RuntimeError("midpoint2 terminal original node/exit/token/log missing")
    return items[0], task


def expected_complete(config, task):
    return dict(schema=control.NAME, state="NEW_SEQ18_MIDPOINT2_SCALAR_COMPARISON_FINISHED", sequence=18, split=0.971875,
        scheduler_task_id=task["id"], node=task["node"], uid=1004, gid=1008,
        accepted_lower_task="t21122", accepted_lower_run_id=control.worker.LOWER_RUN,
        failed_parent_task="t19717", failed_parent_run_id=control.worker.PARENT_RUN,
        original_sources=config["original_sources"], local_child_acceptance=config["child_acceptance"],
        runtime=dict(python=config["runtime"]["python_version"], numpy=config["runtime"]["numpy_version"]),
        original_scalar_files=config["files"], scalar_fields_read=["eigenvalues", "modal_energy"],
        arrays_returned_to_local=False, residual_validator_eigensolver_or_accepted_leaf_revalidation=False,
        new_hashes_computed=False, other_accepted_or_failed_arrays_read=False, independent_completeness_witness=False,
        scientific_acceptance=False, exit_zero_means_comparison_executed_not_scientific_agreement=True)


def original_exit_identity(observed, task):
    fields = observed.get("original_exit", "").strip().split("\t")
    if (len(fields) != 3 or fields[2] != task["exit_status_token"] or int(fields[0]) != task["exit_code"]
            or not math.isfinite(float(fields[1])) or float(fields[1]) <= 0
            or (observed.get("task_id"), observed.get("node"), observed.get("uid"), observed.get("gid"),
                observed.get("original_exit_code"), observed.get("original_exit_token_matches"),
                observed.get("cache_or_neutral_array_bodies_read")) != (task["id"], task["node"], 1004, 1008, task["exit_code"], True, False)):
        raise RuntimeError("retained midpoint2 original exit/token/scope differs")


def decode_complete(observed, task, item, wanted):
    original_exit_identity(observed, task)
    if (observed.get("state") != "MIDPOINT2_SMALL_COMPLETE_CAPTURED_ONLY" or task["exit_code"] != 0
            or observed.get("remote_path") != item["output"] + "/complete.json"):
        raise RuntimeError("midpoint2 original complete path/state differs")
    body = base64.b64decode(observed["data_base64"], validate=True)
    if len(body) != observed.get("bytes") or not 0 < len(body) <= 32768:
        raise RuntimeError("midpoint2 original complete byte bound differs")
    value = json.loads(body)
    if any(type(value.get(key)) is not type(expected) or value[key] != expected for key, expected in wanted.items()):
        raise RuntimeError("midpoint2 original complete identity/settings differ")
    if (type(value.get("comparison_passed")) is not bool or not isinstance(value.get("comparison"), dict)
            or value["comparison"].get("comparison_passed") is not value["comparison_passed"]):
        raise RuntimeError("midpoint2 comparison execution report missing or inconsistent")
    return body, value


def execute():
    if (Path.cwd().resolve() != control.LOCAL.resolve() or DESTINATION.exists()
            or Path(str(BASE) + ".intent.json").exists()):
        raise RuntimeError("canonical cwd and unused sole midpoint2 terminal collector required")
    prepared = json.loads(Path(str(control.BASE) + ".prepared.json").read_text(encoding="utf-8"))
    receipt = json.loads(Path(str(control.BASE) + ".submission_receipt.json").read_text(encoding="utf-8"))
    task_id = receipt.get("task_id", "")
    if task_id != TASK: raise RuntimeError("sole original midpoint2 task t22204 receipt required")
    bound = bind_task(prepared, receipt, control.records.exact_queue_records([task_id])[task_id])
    if bound is None: return dict(state="MIDPOINT2_NOT_CACHED_TERMINAL_NO_SESSION", task_id=task_id, remote_requests=0)
    item, task = bound; config = prepared.get("source_binding", {})
    control.worker.validate_binding(config, control.contract)
    wanted = expected_complete(config, task)
    save("intent", dict(state="CONSUMED_BEFORE_SOLE_MIDPOINT2_TERMINAL_SESSION", task={key: task[key] for key in (
        "id", "node", "exit_code", "exit_status_path", "exit_status_token", "log_path")}, expected=wanted,
        maximum_complete_bytes=32768, maximum_failure_log_bytes=4096, remote_requests_max=1, arrays_read=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with control.access.KeyObservationSession(keys) as session:
        command = control.access.transport.python_command(SOURCE, task["node"], task["id"], task["exit_status_path"],
            task["exit_status_token"], task["log_path"], item["output"], str(task["exit_code"]), json.dumps(wanted, sort_keys=True),
            environment={"PYTHONDONTWRITEBYTECODE": "1"})
        reply = session.node(task["node"], command, timeout=35)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
            raise RuntimeError("selected midpoint2 terminal request failed/incomplete; no later action/reconnect/replay")
        observed = json.loads(reply.stdout)
    original_exit_identity(observed, task)
    if observed.get("state") == "MIDPOINT2_ORIGINAL_FAILURE_LOG_ONLY":
        if task["exit_code"] == 0: raise RuntimeError("midpoint2 failure capture contradicts zero exit")
        save("original_failure", observed)
        return dict(state="HOLD_MIDPOINT2_ORIGINAL_EXECUTION_FAILURE_NO_LATER_ACTION_THIS_RUN", task_id=task_id,
            node=task["node"], original_failure=observed, scientific_acceptance=False, upper_ready_or_submitted=False)
    body, value = decode_complete(observed, task, item, wanted)
    DESTINATION.mkdir(); path = DESTINATION / "complete.json"
    with path.open("xb") as stream: stream.write(body)
    if path.read_bytes() != body: raise RuntimeError("midpoint2 first original copy byte comparison differs; no replay")
    return dict(state="MIDPOINT2_ORIGINAL_FIRST_COPIED_PENDING_FOCUSED_MAIN_AND_INDEPENDENT_INTERPRETATION",
        task_id=task_id, node=task["node"], original=str(path.relative_to(control.LOCAL)).replace("\\", "/"),
        bytes=len(body), first_copy_bytes_compared=True, original_exit_code=0, original_exit_token_matches=True,
        comparison_reported_passed=value["comparison_passed"], arrays_read=False, scientific_acceptance=False,
        failed_parent_accepted=False, upper_ready_or_submitted=False, parent_full_stage1_or_energy_promoted=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--execute", action="store_true"); args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="SOLE_MIDPOINT2_TERMINAL_COLLECTOR_PREPARED_ONLY", remote_requests=0))); return 0
    code = 2
    try: report = execute(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_MIDPOINT2_TERMINAL_NO_LATER_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False)
    finally:
        for name in control.access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get("state") != "MIDPOINT2_NOT_CACHED_TERMINAL_NO_SESSION": save("disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
