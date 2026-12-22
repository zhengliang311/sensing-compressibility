"""One exact t22203 saved-runtime observation, never a live/proc or science audit."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import observe_stage1_three_new_v10k_first_runtime_once_20261028_r1 as pure

dispatch = pure.dispatch
LOCAL = dispatch.LOCAL
BASE = LOCAL / "logs/stage1_seq20_t22203_first_runtime_20261029_r1"
TASK = "t22203"
NODE = "node002"
RUN = "seq20_right_verifiedfirst_10062500_10125000_r2_scheduleurm_20261029T020009Z"
ITEM = dict(key="seq20_right", task=TASK, node=NODE, run=RUN, manifest_bytes=5667)
SOURCE = pure.SOURCE
CONTINUATION_RECEIPT = LOCAL / "logs/stage1_v10k_seq20_local_refusal_continuation_20261029_r1.receipt.json"


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def bound_candidate(receipt, continuation, task):
    if (receipt != continuation or receipt.get("original_local_refusal_preserved") is not True
            or receipt.get("linked_from_original_installed_manifest") is not True):
        raise RuntimeError("sole t22203 canonical/new-continuation receipt binding differs")
    return pure.candidate(ITEM, receipt, task)


def observe():
    c = dispatch.context("seq20_right")
    receipt = dispatch.load(c, "receipt")
    continuation = json.loads(CONTINUATION_RECEIPT.read_text(encoding="utf-8"))
    task = dispatch.records.exact_queue_records([TASK])[TASK]
    if bound_candidate(receipt, continuation, task) != "STARTED_CANDIDATE":
        return dict(state="SEQ20_T22203_NOT_STARTED_NO_SESSION", task_id=TASK,
            cached_status=task.get("status"), remote_requests=0, scientific_acceptance=False)
    wanted = pure.expected_metadata(ITEM, dispatch.load(c, "manifest"))
    save("intent", dict(state="CONSUMED_BEFORE_SOLE_T22203_FIRST_RUNTIME_REQUEST", task_id=TASK, node=NODE, run_id=RUN,
        scope="EXACT_WORKER_RECEIPT_EXIT_LATEST_HEARTBEAT_COUNT_FOUR_2048B_TAILS_ORIGINAL_EXIT_TOKEN",
        saved_worker_runtime_metadata_only=True, live_cpu_fd_chain_observed=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with dispatch.access.KeyObservationSession(keys) as session:
        command = dispatch.access.transport.python_command(SOURCE, NODE, task["exit_status_path"], task["exit_status_token"],
            task["log_path"], json.dumps(wanted), environment={"PYTHONDONTWRITEBYTECODE": "1"})
        reply = session.node(NODE, command, timeout=45)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
            stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
            raise RuntimeError("sole t22203 first-runtime request incomplete; no later request/reconnect/replay")
        value = json.loads(reply.stdout)
        value["saved_runtime_qualification"] = pure.qualify(ITEM, value)
        save("capture", value)
    return dict(state="SEQ20_T22203_FIRST_RUNTIME_CAPTURE_COMPLETE_NOT_SCIENTIFIC_ACCEPTANCE", capture_complete=True,
        task_id=TASK, node=NODE, run_id=RUN, capture=value, remote_requests=1, scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observe", action="store_true")
    args = parser.parse_args(argv)
    if not args.observe:
        print(json.dumps(dict(state="T22203_FIRST_RUNTIME_SCOPE_PREPARED_ONLY", task_id=TASK, node=NODE, remote_requests=0)))
        return 0
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical project cwd required")
        report = observe()
        if report.get("state") == "SEQ20_T22203_NOT_STARTED_NO_SESSION":
            print(json.dumps(report, sort_keys=True))
            return 0
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_T22203_FIRST_RUNTIME_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__,
            error=str(exc), scientific_acceptance=False)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
