"""Sole fixed t26965 first saved-worker-runtime observation; no live/proc audit."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq20_upper2_verifiedfirst_once_20261102_r1 as dispatch
import observe_stage1_three_new_v10k_first_runtime_once_20261028_r1 as pure

LOCAL = dispatch.LOCAL
BASE = LOCAL / "logs/stage1_v10k_seq20_upper2_t26965_first_runtime_20261102_r1"
SOURCE = pure.SOURCE
TASK, NODE = "t26965", "node002"
RUN = "seq20_upper2_verifiedfirst_10109375_10125000_r3_scheduleurm_20261102T032937Z"
EXIT_PATH = "/tmp/scheduleurm_exit_t26965_8907738277d33fb54ff42f03.status"
EXIT_TOKEN = "1793590282618782500:14252:14256"
LOG_PATH = "/tmp/sched_t26965.log"
WORKER_BYTES, REMOTE_MANIFEST_BYTES = 7522, 6239
SUBMISSION_REVIEW = "logs/stage1_v10k_seq20_upper2_actual_independent_qualification_20261102_r1.json"


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def candidate(receipt, task, reviewed):
    c, target = dispatch.context(), dispatch.worker.TARGET
    expected = dict(state="NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED", target_key=dispatch.worker.KEY,
        task_id=TASK, run_id=RUN, prefix=target["prefix"], interval=target["interval"], signature=c["signature"],
        allowed_nodes=[NODE], cpu_cores=12, ram_mib=65536, max_auto_retry=0, result_sync=False,
        scientific_acceptance=False, expected_count=None, startup_order=dispatch.STARTUP_ORDER,
        source_members=[dict(name=dispatch.WORKER, bytes=WORKER_BYTES), dict(name="configs/target.json", bytes=REMOTE_MANIFEST_BYTES)])
    if (any(receipt.get(key) != value for key, value in expected.items())
            or receipt.get("command") != dispatch.phase_command(c, RUN)
            or reviewed.get("state") != "INDEPENDENT_PASS_NEW_SEQ20_UPPER2_UNIQUE_SUBMISSION_ONLY"
            or reviewed.get("independent") != "PASS" or reviewed.get("task_id") != TASK
            or reviewed.get("run_id") != RUN or reviewed.get("allowed_nodes") != [NODE]
            or reviewed.get("interval") != target["interval"] or reviewed.get("expected_count") is not None
            or reviewed.get("scientific_acceptance") is not False):
        raise RuntimeError("confirmed sole t26965 receipt/command/independent submission differs")
    wanted = dict(id=TASK, signature=c["signature"], cmd=receipt["command"], cwd=dispatch.ROOT,
        cpu_cores=12, ram_mb=65536, allowed_nodes=[NODE], max_auto_retry=0)
    if any(task.get(key) != value for key, value in wanted.items()):
        raise RuntimeError("sole t26965 cached identity/resources differ")
    if task.get("status") not in ("running", "done", "failed"):
        return "NOT_STARTED_NO_SESSION"
    if (task.get("node") != NODE or task.get("exit_status_path") != EXIT_PATH
            or task.get("exit_status_token") != EXIT_TOKEN or task.get("log_path") != LOG_PATH):
        raise RuntimeError("sole t26965 actual node/original exit/token/log missing")
    return "STARTED_CANDIDATE"


def expected_metadata(manifest):
    c, target = dispatch.context(), dispatch.worker.TARGET
    expected = {key: target[key] for key in ("sequence", "prefix", "interval", "parent_prefix",
        "child_index", "execution_role", "scientific_binding")}
    expected.update(schema=dispatch.NAME, target_key=dispatch.worker.KEY, run_id=RUN,
        code_snapshot=c["snapshot"], expected_count=None,
        execution_protocol="scheduleurm_seq20_upper2_verifiedfirst_20261102_r1", startup_order=dispatch.STARTUP_ORDER)
    if any(manifest.get(key) != value for key, value in expected.items()):
        raise RuntimeError("sole installed seq20 upper2 manifest identity differs")
    binding = manifest["scientific_binding"]
    return dict(scheduler_task_id=TASK, run_id=RUN, node=NODE, sequence=20, child_index=2,
        prefix=target["prefix"], interval=target["interval"], parent_prefix=target["parent_prefix"],
        dependency_role=target["execution_role"], execution_protocol=manifest["execution_protocol"],
        scientific_binding=binding, dependency_binding=binding, bisection=binding["bisection"],
        failed_parent=binding["failed_parent"], preceding_comparison_task=binding["scalar"]["task_id"],
        real_boundary=binding["real_cut"], manifest=c["manifest"], heartbeat_seconds=300, watchdog_seconds=82800,
        tol=1e-9, residual_gate=1e-7, virtual_address_limit_bytes=68719476736,
        resource_lock_protocol="one_v10k_per_node_plus_12_cpu_locks_v1", parallel_interval_limit=6,
        startup_order=dispatch.STARTUP_ORDER)


def qualify(value):
    target = dispatch.worker.TARGET
    expected = dict(task_id=TASK, node=NODE, run_id=RUN, prefix=target["prefix"], interval=target["interval"],
        sequence=20, child_index=2, uid=1004, gid=1008, phase="first_runtime", capture_complete=True,
        source_audit=False, arrays_read=False, new_hashes=False, saved_worker_runtime_metadata_only=True,
        live_cpu_fd_chain_observed=False, scientific_execution=False, scientific_acceptance=False)
    if any(value.get(key) != wanted for key, wanted in expected.items()):
        raise RuntimeError("sole t26965 saved-runtime identity/completeness differs")
    if value.get("worker_exit") is not None or value.get("original_scheduler_exit") is not None:
        return dict(state="TERMINAL_CANDIDATE_REQUIRES_SEPARATE_NEW_TERMINAL_SCOPE", scientific_acceptance=False)
    return pure.saved.saved_runtime_summary(value)


def observe():
    if Path(str(BASE) + ".intent.json").exists():
        raise RuntimeError("t26965 first observation already consumed; no cached/remote replay")
    c = dispatch.context()
    receipt = dispatch.load(c, "receipt")
    reviewed = json.loads((LOCAL / SUBMISSION_REVIEW).read_text(encoding="utf-8"))
    task = dispatch.records.exact_queue_records([TASK])[TASK]
    if candidate(receipt, task, reviewed) != "STARTED_CANDIDATE":
        return dict(state="T26965_NOT_STARTED_NO_SESSION", task_id=TASK, cached_status=task.get("status"),
            remote_requests=0, scientific_acceptance=False)
    wanted = expected_metadata(dispatch.load(c, "manifest"))
    save("intent", dict(state="CONSUMED_BEFORE_SOLE_T26965_FIRST_RUNTIME_REQUEST", task_id=TASK, node=NODE, run_id=RUN,
        saved_worker_runtime_metadata_only=True, live_cpu_fd_chain_observed=False,
        scope="EXACT_WORKER_RECEIPT_EXIT_LATEST_HEARTBEAT_COUNT_FOUR_2048B_TAILS_ORIGINAL_EXIT_TOKEN"))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with dispatch.access.KeyObservationSession(keys) as session:
        command = dispatch.access.transport.python_command(SOURCE, NODE, task["exit_status_path"], task["exit_status_token"],
            task["log_path"], json.dumps(wanted), environment={"PYTHONDONTWRITEBYTECODE": "1"})
        reply = session.node(NODE, command, timeout=45)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
            stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
            raise RuntimeError("sole t26965 selected request incomplete; no later request/reconnect/replay")
        value = json.loads(reply.stdout)
        value["saved_runtime_qualification"] = qualify(value)
        save("capture", value)
    return dict(state="T26965_FIRST_RUNTIME_CAPTURED_NOT_SCIENTIFIC_ACCEPTANCE", capture_complete=True,
        task_id=TASK, capture=value, remote_requests=1, scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observe", action="store_true")
    args = parser.parse_args(argv)
    if not args.observe:
        print(json.dumps(dict(state="T26965_FIRST_RUNTIME_PREPARED_ONLY", task_id=TASK, remote_requests=0)))
        return 0
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical project cwd required")
        report = observe()
        if report["state"] == "T26965_NOT_STARTED_NO_SESSION":
            print(json.dumps(report, sort_keys=True))
            return 0
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_T26965_FIRST_RUNTIME_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__,
            error=str(exc), scientific_acceptance=False)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
