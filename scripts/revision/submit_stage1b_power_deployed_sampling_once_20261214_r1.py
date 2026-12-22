"""Deployed bus sampling: shared source installation, one job and first summary per power case."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage1b_power_deployed_sampling_controller_20261214_r1 as control

common, c, w = control.common, control.c, control.w
access, records, prior = common.access, common.records, common.prior
read, compact, WATCH = common.read, common.compact, common.WATCH
REVIEW = "logs/" + Path(__file__).stem
SOURCE = "source"
INTENT = "CONSUMED_BEFORE_POWER_DEPLOYED_SAMPLING_ADMISSION"
# The shared installer makes the snapshot only. Both workers publish into
# distinct case directories below a new, writable common output directory.
INSTALL = c.protocol.INSTALL.replace("snapshot.mkdir();installed=[]",
                                    "snapshot.mkdir();output.mkdir();installed=[]", 1)


def path(key, label):
    return c.LOCAL / (control.BASE + "." + key + "." + label + ".json")


def save(key, label, record):
    with path(key, label).open("x", encoding="utf-8") as out:
        json.dump(record, out, allow_nan=False, sort_keys=True)
        out.write("\n")


def reviewed(case):
    review, tests = read(REVIEW+"_independent_review.json"), read(REVIEW+"_tests.json")
    if (review["independent"] != "PASS" or review["module"] != "scripts/revision/"+Path(__file__).name
            or tests["test_module"] != "test_"+Path(__file__).stem
            or tests["main"] != "PASS" or tests["python_exit"] != 0):
        raise RuntimeError("deployed power sampling driver review and tests required")
    return control.reviewed(case)


def retain(key, label, result, gateway):
    save(key, label, dict(selected_gateway=gateway, returncode=result.returncode,
                          stdout=result.stdout, stderr=result.stderr))
    if result.returncode or result.stderr or len(result.stdout.encode()) > 65536:
        raise RuntimeError("incomplete sampling response; no replay")
    return json.loads(result.stdout)


def install(case):
    if any(path(SOURCE, k).exists() for k in ("installation_intent", "installation_result", "prepared")):
        raise RuntimeError("shared installation consumed")
    reviewed(case)
    wire, members = control.pack()
    command = access.transport.python_command(INSTALL, str(w.SNAPSHOT),
        compact([m["name"] for m in members]), str(w.OUTPUT), environment=c.ENV)
    save(SOURCE, "installation_intent", dict(first_ready=case, members=members, scientific_execution=False))
    with access.KeyObservationSession(c.protocol.keys()) as session:
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire)
        stdin.flush()
        stdin.channel.shutdown_write()
        stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), "installation output"),
            access.transport.channel_text(stderr.read(65537), "installation stderr"), stdout.channel.recv_exit_status())
        prepared = retain(SOURCE, "installation_result", reply, session.selected_gateway)
    if prepared != prior.retained.prepared(members):
        raise RuntimeError("unconfirmed sampling installation")
    save(SOURCE, "prepared", prepared)
    return prepared


def receipt_for(item, task):
    control.expected(item["case"], task, item["node"])
    return dict(item, state=c.original.SUBMITTED, task_id=task, result_sync=False, scientific_acceptance=False)


def submit(case, node):
    if any(path(case, k).exists() for k in ("submission_intent", "submission_result", "receipt")):
        raise RuntimeError("case consumed; follow the original submission")
    decision = reviewed(case)
    item = control.descriptor(case, node)
    installed = read(path(SOURCE, "prepared"))
    query = control.admission.request(node, case, installed)
    command = access.transport.python_command(control.admission.NODE, compact(query), environment=c.ENV)
    args = control.arguments(item)
    prior.no_existing(item)
    save(case, "submission_intent", dict(item, state=INTENT, watch_start=WATCH.stat().st_size))
    start = time.monotonic()
    with access.KeyObservationSession(c.protocol.keys()) as session:
        facts = retain(case, "visibility", session.node(node, command, timeout=45), session.selected_gateway)
    prior.no_existing(item)
    save(case, "fresh_admission", control.fresh(item, decision, installed, facts, time.monotonic()-start))
    env = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE),
               SCHEDULEURM_NODES_FILE=str(records.STATE/"nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for key in access.PASSWORD_ENVIRONMENTS:
        env.pop(key, None)
    try:
        reply = subprocess.run(args, cwd=c.LOCAL, env=env, capture_output=True, text=True, encoding="utf-8",
                               timeout=60, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except subprocess.TimeoutExpired as exc:
        save(case, "submission_result", dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError("submission uncertain; no replay") from exc
    save(case, "submission_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)", reply.stdout, re.I)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1:
        raise RuntimeError("submission unconfirmed; no replay")
    task = ids[0]
    receipt = receipt_for(item, task)
    status = control.match(records.exact_queue_records([task])[task], item, task)
    save(case, "receipt", receipt)
    save(case, "submission_status", status)
    return receipt


def terminal(case):
    receipt = read(path(case, "receipt"))
    task, node = receipt["task_id"], receipt["node"]
    item = control.descriptor(case, node)
    intent = read(path(case, "submission_intent"))
    if receipt != receipt_for(item, task) or intent != dict(item, state=INTENT, watch_start=intent["watch_start"]):
        raise ValueError("different sampling submission")
    row = records.exact_queue_records([task])[task]
    state = control.match(row, item, task)
    if row.get("launch_fail_count") or row.get("launch_ack_uncertain"):
        raise RuntimeError("uncertain original launch; separate reconciliation required")
    if row["status"] not in ("done", "failed") or row.get("terminal_transition_deferred") or not row.get("finished_at"):
        return dict(state=c.original.NOT_TERMINAL, task_id=task, observation=state), None
    if (row["node"] != node or not row.get("started_at") or type(row.get("exit_code")) is not int
            or not row.get("exit_status_token") or not row["exit_status_path"].startswith("/tmp/scheduleurm_exit_"+task+"_")
            or row.get("log_path") != "/tmp/sched_"+task+".log"):
        raise RuntimeError("incomplete sampling launch identity")
    with WATCH.open("rb") as log:
        log.seek(intent["watch_start"])
        control.unique_launch((json.loads(line) for line in log if task.encode() in line), task, node)
    return dict(task_id=task, node=node, observation=state, expected=control.expected(case, task, node)), row


def collect(case):
    dest = c.LOCAL / (control.BASE+"_originals") / case
    if dest.exists() or any(path(case, k).exists() for k in ("readback_intent", "readback_result", "first_copy")):
        raise RuntimeError("case first copy consumed")
    reviewed(case)
    intent, row = terminal(case)
    if row is None:
        return intent
    node, task, wanted = intent["node"], intent["task_id"], intent["expected"]
    cmd = access.transport.python_command(c.protocol.SMALL_SOURCE, node, task, row["exit_status_path"],
        row["exit_status_token"], row["log_path"], wanted["output"], str(row["exit_code"]), compact(wanted),
        environment=c.ENV)
    save(case, "readback_intent", intent)
    with access.KeyObservationSession(c.protocol.keys()) as session:
        value = retain(case, "readback_result", session.node(node, cmd, timeout=35), session.selected_gateway)
    body = control.verified_body(value, wanted, row["exit_code"])
    dest.mkdir(parents=True, exist_ok=False)
    target = dest / "complete.json"
    with target.open("xb") as out:
        out.write(body)
    if target.read_bytes() != body:
        raise RuntimeError("different first sampling copy")
    result = dict(state="POWER_DEPLOYED_SAMPLING_FIRST_COPY_PENDING_ACCEPTANCE", task_id=task, case=case, node=node,
                  original=target.relative_to(c.LOCAL).as_posix(), original_bytes=len(body), original_exit_code=0,
                  original_exit_token_matches=True, first_copy_bytes_compared=True, scientific_acceptance=False)
    save(case, "first_copy", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("install", "submit", "collect"))
    parser.add_argument("--case", choices=control.CASES, required=True)
    parser.add_argument("--node", choices=w.NODES)
    args = parser.parse_args()
    if Path.cwd().resolve() != c.LOCAL.resolve() or (args.phase == "submit") != (args.node is not None):
        parser.error("canonical working directory and node for submission only")
    key = SOURCE if args.phase == "install" else args.case
    label = args.phase+".disposition"
    try:
        if path(key, label).exists():
            raise RuntimeError("sampling phase already recorded")
        if args.phase == "install":
            result = install(args.case)
        elif args.phase == "submit":
            result = submit(args.case, args.node)
        else:
            result = collect(args.case)
        code = 0
    except Exception as exc:
        result = dict(state="HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY", error_type=type(exc).__name__)
        code = 2
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if result["state"] != c.original.NOT_TERMINAL and not path(key, label).exists():
        save(key, label, result)
    print(compact(result))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
