"""One original EPA exit and small report, after an identified pre-worker cwd timeout.

No submission, installation, resumption or change to the scheduler. The first
copy remains pending its original stored-file check and separate acceptance.
"""
import argparse
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.revision import stage2_epa_probe_history_20261214_r1 as history
from scripts.revision import submit_stage2_epa_placement_fault_edge_once_20261213_r1 as edge
from scripts.revision import submit_stage2_epa_scenario_once_20261213_r1 as scenario

NAME = Path(__file__).stem
CASE = "L1__full_training"
SHARD = "k0053_0000_0024"
ORIGINALS = {"t46141": scenario, "t46142": edge, "t46143": scenario}


def reviewed(source, task):
    source.reviewed()
    review = source.read(f"logs/{NAME}_independent_review.json")
    tests = source.read(f"logs/{NAME}_tests.json")
    if (review["independent"] != "PASS" or review["controller"] != f"scripts/revision/{NAME}.py"
            or tests["python_exit"] != 0 or tests["test_module"] != "tests.test_" + NAME):
        raise RuntimeError("separate collection review and focused tests required")
    if task == "t46143":
        extra = source.read("logs/stage2_epa_t46143_observer_extension_20261214_0319_r1.json")
        if (extra["main"], extra["independent"], extra["task"]) != ("PASS_NEW_TESTS_ONLY", "PASS", task):
            raise RuntimeError("t46143 extension tests and independent review required")


def collect(task):
    source = ORIGINALS[task]
    node = history.FIRST[task][0]
    reviewed(source, task)
    case = "L2__full_training" if task == "t46143" else CASE
    dest = source.c.LOCAL / (source.BASE + "_originals") / case
    if source is scenario:
        key = disposition = case
        item = scenario.descriptor(case, node)
        wanted = scenario.w.expected(case, task, node)
        match = scenario.match
        fields = dict(state="SCENARIO_FIRST_COPY_PENDING_ACCEPTANCE", join_task=wanted["join_task"])
    else:
        req = edge.first(CASE)
        key, disposition = edge.key_for(CASE, req), CASE + ".edge"
        item = edge.descriptor(req, CASE, node)
        if item["shard"] != SHARD:
            raise ValueError("not the original high-budget leading range")
        dest /= SHARD
        wanted = edge.w.expected(CASE, req, task, node)
        match = edge.maps.match
        fields = dict(state="SHARD_FIRST_COPY_PENDING_STORED_CHECK", shard=SHARD,
                      pilot_task_id=wanted["pilot_task_id"], verification_task_id=wanted["verification_task_id"],
                      map_task_id=wanted["map_task_id"])

    if (dest.exists() or source.path(disposition, "collect.disposition").exists()
            or any(source.path(key, k).exists() for k in ("readback_intent", "readback_result", "first_copy"))):
        raise RuntimeError("original readback already consumed")
    receipt = source.read(source.path(key, "receipt"))
    admission = source.read(source.path(key, "fresh_admission"))
    if (receipt != dict(item, state=source.c.original.SUBMITTED, task_id=task,
                        result_sync=False, scientific_acceptance=False)
            or receipt != source.read(source.path(disposition, "submit.disposition"))
            or any(admission[k] != v for k, v in item.items())):
        raise ValueError("different original admission or submission")
    row = source.records.exact_queue_records([task])[task]
    observation = match(row, item, task)
    if row["status"] != "done" or row.get("launch_fail_count"):
        raise RuntimeError("no settled successful dispatch")
    # The six-event check admits only the original, identified pre-launch
    # probe error. No retry record is erased or filtered out of the history.
    evidence = history.original(row, scenario.WATCH)
    source.save(key, "readback_intent", dict(task_id=task, node=node, expected=wanted,
                                             observation=observation, probe_history=evidence))
    try:
        cmd = source.access.transport.python_command(
            source.c.protocol.SMALL_SOURCE, node, task, row["exit_status_path"], row["exit_status_token"],
            row["log_path"], item["output"], str(row["exit_code"]), source.compact(wanted), environment=source.c.ENV)
        with source.access.KeyObservationSession(source.c.protocol.keys()) as session:
            reply = session.node(node, cmd, timeout=35)
            value = source.retain(key, "readback_result", reply, session.selected_gateway)
        if (value["task_id"] != task or value["node"] != node or value["original_exit_token_matches"] is not True
                or type(value["original_exit_code"]) is not int or value["original_exit_code"] != 0
                or value["state"] != "NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY"
                or value["remote_path"] != item["output"] + "/complete.json"):
            raise ValueError("different original exit or report")
        body = base64.b64decode(value["data_base64"], validate=True)
        if not 0 < len(body) == value["bytes"] <= 32768:
            raise ValueError("wrong original report size")
        source.check_summary(json.loads(body), wanted)
        dest.mkdir(parents=True, exist_ok=False)
        target = dest / "complete.json"
        with target.open("xb") as stream:
            stream.write(body)
        if target.read_bytes() != body:
            raise RuntimeError("original first copy differs")
        result = dict(fields, task_id=task, node=node, case=case,
                      original=target.relative_to(source.c.LOCAL).as_posix(), original_bytes=len(body),
                      original_exit_code=0, original_exit_token_matches=True,
                      first_copy_bytes_compared=True, scientific_acceptance=False)
        source.save(key, "first_copy", result)
    except Exception as exc:
        source.save(disposition, "collect.disposition", dict(task_id=task, state="HOLD_NO_REPLAY",
                                                           error_type=type(exc).__name__))
        raise
    source.save(disposition, "collect.disposition", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=tuple(ORIGINALS), required=True)
    args = parser.parse_args()
    if Path.cwd().resolve() != history.ROOT:
        parser.error("canonical project root required")
    try:
        result = collect(args.task)
    except Exception as exc:
        print(json.dumps(dict(task_id=args.task, state="HOLD_NO_REPLAY", error_type=type(exc).__name__)))
        return 2
    finally:
        for name in scenario.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
