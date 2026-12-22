"""One V3 score per accepted panel/family forecast. Reuse the original snapshot, never refit."""
import argparse
import base64
import json
import math
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import submit_sensing_v3_operational_folds_once_20261213_r1 as c

worker, records, access = c.worker, c.records, c.access
REVIEW = "logs/sensing_v3_operational_evaluation_20261213_r1"
SENSITIVITY_REVIEW = "logs/sensing_v3_with_synthetic_evaluation_20261213_1749_r1"
CONTROLLER = "scripts/revision/" + Path(__file__).name
PASS = "PASS_FORECAST_ONLY"
ORIGINALS = c.LOCAL / "logs" / (worker.NAME+"_originals") / "operational"


def accepted_prediction(family, packet):
    """Bind saved decisions and the first prediction summary; never open forecast or labels."""
    panel = packet["panel"]
    key = c.scope(panel, family)
    if panel == c.SENSITIVITY and c.read(c.path(c.ADDED,"prepared")) != c.packet_bytes(packet)[1]:
        raise ValueError("missing sensitivity training packet receipt")
    independent_path = c.path(key, "prediction_independent")
    main, independent = c.read(c.path(key, "prediction_main")), c.read(independent_path)
    if (main["main"] != PASS or independent["independent"] != PASS
            or main["independent_record"] != independent_path.relative_to(c.LOCAL).as_posix()):
        raise ValueError("separate forecast decisions required")
    receipt = c.read(c.path(key, "receipt"))
    task, node = receipt["task_id"], receipt["node"]
    pred = c.descriptor(family, node, panel)
    if (not re.fullmatch(r"t\d+", task) or task in c.delivery.TASKS.values()
            or (panel == c.SENSITIVITY and task in c.POWER_TASKS.values())
            or receipt != dict(pred, task_id=task, state=c.original.SUBMITTED,
                               result_sync=False, scientific_acceptance=False)):
        raise ValueError("forecast receipt differs")
    copied = c.read(c.path(key, "first_copy"))
    original = ORIGINALS.parent/panel/family/"predict"/"complete.json"
    rel = original.relative_to(c.LOCAL).as_posix()
    if (copied != c.read(c.path(key, "collect.disposition"))
            or (copied["state"], copied["original"], copied["node"], copied["task_id"]) !=
            ("FIRST_ORIGINAL_SMALL_COPIED_PENDING_ACCEPTANCE", rel, node, task)
            or copied["original_exit_code"] != 0 or copied["original_exit_token_matches"] is not True
            or copied["first_copy_bytes_compared"] is not True or not 0 < copied["original_bytes"] <= 32768):
        raise ValueError("forecast original exit or first copy incomplete")
    summary = c.read(original)
    expected = dict(schema=worker.NAME, state=worker.STATE["predict"], spec=pred["spec"], scheduler_task_id=task,
                    node=node, uid=1004, gid=1008, training=packet, runtime=worker.RUNTIME,
                    scientific_acceptance=False, future_read=False)
    if (any(type(summary[k]) is not type(v) or summary[k] != v for k,v in expected.items())
            or type(summary["artifact_bytes"]) is not int or summary["artifact_bytes"] <= 0
            or not 0 < summary["elapsed_seconds"] <= pred["spec"]["resources"]["timeout_seconds"]
            or not 0 < summary["max_rss_kib"] <= pred["ram_mb"]*1024):
        raise ValueError("forecast summary or measured resources differ")
    identity = dict(family=family, panel=panel, task_id=task, node=node, original=rel, original_exit_code=0,
                    artifact_bytes=summary["artifact_bytes"], max_rss_kib=summary["max_rss_kib"], future_read=False)
    for decision in main, independent:
        if (any(type(decision[k]) is not type(v) or decision[k] != v for k,v in identity.items())
                or not math.isclose(decision["elapsed_seconds"], summary["elapsed_seconds"], rel_tol=1e-12)):
            raise ValueError("forecast decision is not for this original")
    return summary


def work_order(family, node, packet):
    prior = accepted_prediction(family, packet)
    query = c.visibility.request(node, packet, c.read(c.path(c.SOURCE,"prepared")), family, "evaluate", prediction=prior)
    spec = query["spec"]
    item = c.descriptor(family, node, packet["panel"])
    if spec["resources"] != item["spec"]["resources"] or spec["preceding"] != item["output"]:
        raise ValueError("forecast and evaluation scope mismatch")
    command = shlex.split(item["cmd"])
    if command[-2:] != ["--phase","predict"] or not item["signature"].endswith("/predict"):
        raise ValueError("original fold interface changed")
    cmd = shlex.join(command[:-1] + ["evaluate","--prediction-task",prior["scheduler_task_id"]])
    return dict(item, spec=spec, output=spec["output"], cmd=cmd,
                signature=item["signature"].removesuffix("predict")+"evaluate"), query


def submit(family, node, packet):
    key = c.scope(packet["panel"], family)+".evaluate"
    if any(c.path(key,k).exists() for k in ("submission_intent","submission_result","receipt")):
        raise RuntimeError("evaluation submission consumed; follow original")
    item, query = work_order(family, node, packet)
    args = c.arguments(item)
    args[args.index("--description")+1] = "V3 "+packet["panel"]+" evaluation "+family
    args[args.index("--cpu-training-justification")+1] = "Score saved forecast at fixed validation budgets; no refit or future."
    c.original.prior.no_existing(item)
    c.save(key, "submission_intent", dict(item, state="CONSUMED_BEFORE_EVALUATION_ADMISSION"))
    started = time.monotonic()
    with access.KeyObservationSession(c.protocol.keys()) as session:
        command = access.transport.python_command(c.visibility.NODE, json.dumps(query,separators=(",",":")), environment=c.ENV)
        facts = c.retained(key, "visibility", session.node(node,command,timeout=45), session.selected_gateway)
    c.visibility.check(query, facts)
    c.original.prior.no_existing(item)
    if not 0 <= time.monotonic()-started <= 120:
        raise RuntimeError("evaluation resource measurement expired")
    c.save(key, "fresh_admission", dict(item, captured_epoch=facts["captured_epoch"], capacity_reserved=False,
                                      final_resource_admission="unchanged_Scheduleurm_live_claim_headroom_node_policy"))
    env = dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/"nodes.json"),
               SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.PASSWORD_ENVIRONMENTS:
        env.pop(name,None)
    try:
        reply = subprocess.run(args, cwd=c.LOCAL,env=env,capture_output=True,text=True,encoding="utf-8",
                               timeout=60,creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
    except subprocess.TimeoutExpired as exc:
        c.save(key,"submission_result",dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError("evaluation submission uncertain; no replay") from exc
    c.save(key,"submission_result",dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)",reply.stdout,re.I)
    if (reply.returncode or reply.stderr or len(reply.stdout.encode())>65536 or len(ids)!=1
            or ids[0] == item["spec"]["prediction_task"]):
        raise RuntimeError("new evaluation submission unconfirmed")
    task = ids[0]
    status = c.match(records.exact_queue_records([task])[task], item, task)
    result = dict(item, state=c.original.SUBMITTED, task_id=task, result_sync=False, scientific_acceptance=False)
    c.save(key,"receipt",result)
    c.save(key,"submission_status",status)
    return result


def collect(family, packet):
    panel = packet["panel"]
    key, target = c.scope(panel, family)+".evaluate", ORIGINALS.parent/panel/family/"evaluate"
    if c.path(key,"readback_intent").exists() or target.exists():
        raise RuntimeError("evaluation readback consumed")
    receipt = c.read(c.path(key,"receipt"))
    task, node = receipt["task_id"], receipt["node"]
    item, _ = work_order(family, node, packet)
    if (task == item["spec"]["prediction_task"] or receipt != dict(item, state=c.original.SUBMITTED, task_id=task,
                                                                  result_sync=False, scientific_acceptance=False)):
        raise ValueError("wrong evaluation receipt")
    row = records.exact_queue_records([task])[task]
    state = c.match(row,item,task)
    if not c.original.prior.retained.terminal_row(row):
        return dict(state=c.original.NOT_TERMINAL,task_id=task,observation=state)
    if panel == c.SENSITIVITY and (row.get("launch_fail_count") or row.get("terminal_transition_deferred")):
        raise RuntimeError("uncertain sensitivity launch requires original-record reconciliation")
    if (row["node"] != node or not row.get("started_at") or type(row["exit_code"]) is not int
            or not row.get("exit_status_token") or not row["exit_status_path"].startswith("/tmp/scheduleurm_exit_"+task+"_")
            or row["log_path"] != "/tmp/sched_"+task+".log"):
        raise RuntimeError("evaluation terminal identity incomplete")
    wanted = dict(schema=worker.NAME, state=worker.STATE["evaluate"], spec=item["spec"], scheduler_task_id=task,
                  node=node, uid=1004, gid=1008, training=packet, runtime=worker.RUNTIME,
                  future_read=False, scientific_acceptance=False)
    c.save(key,"readback_intent",dict(task_id=task,node=node,expected=wanted,observation=state))
    with access.KeyObservationSession(c.protocol.keys()) as session:
        cmd = access.transport.python_command(c.protocol.SMALL_SOURCE, node,task,row["exit_status_path"],
            row["exit_status_token"],row["log_path"],item["output"],str(row["exit_code"]),
            json.dumps(wanted,separators=(",",":")),environment=c.ENV)
        value = c.retained(key,"readback_result",session.node(node,cmd,timeout=35),session.selected_gateway)
    if ((value["task_id"],value["node"],value["original_exit_code"],value["original_exit_token_matches"])
            != (task,node,row["exit_code"],True) or row["exit_code"]):
        raise RuntimeError("evaluation failure or mismatched exit retained; no replay")
    if value["state"] != "NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY" or value["remote_path"] != item["spec"]["complete"]:
        raise RuntimeError("wrong evaluation summary")
    body = base64.b64decode(value["data_base64"],validate=True)
    if not 0 < len(body) == value["bytes"] <= 32768:
        raise RuntimeError("evaluation summary size differs")
    report = json.loads(body)
    if any(type(report[k]) is not type(v) or report[k]!=v for k,v in wanted.items()):
        raise RuntimeError("evaluation fold identity differs")
    target.mkdir(parents=True,exist_ok=False)
    dest = target/"complete.json"
    with dest.open("xb") as stream:
        stream.write(body)
    if dest.read_bytes() != body:
        raise RuntimeError("evaluation first-copy differs")
    result = dict(state="FIRST_ORIGINAL_SMALL_COPIED_PENDING_ACCEPTANCE",task_id=task,node=node,
                  prediction_task=item["spec"]["prediction_task"],original=dest.relative_to(c.LOCAL).as_posix(),
                  original_bytes=len(body),original_exit_code=0,original_exit_token_matches=True,
                  first_copy_bytes_compared=True,scientific_acceptance=False)
    c.save(key,"first_copy",result)
    return result


def reviewed_packet(panel):
    review, tests = c.read(REVIEW+"_independent_review.json"), c.read(REVIEW+"_tests.json")
    if ((review["independent"],review["controller"]) != ("PASS",CONTROLLER)
            or (tests["main"],tests["python_exit"],tests["test_module"]) !=
            ("PASS",0,"tests.test_sensing_v3_operational_evaluation_20261213_r1")):
        raise RuntimeError("evaluation controller review and tests required")
    if panel == c.SENSITIVITY:
        review = c.read(SENSITIVITY_REVIEW+"_independent_review.json")
        tests = c.read(SENSITIVITY_REVIEW+"_tests.json")
        if ((review["independent"], review["controller"], review["panel"]) != ("PASS", CONTROLLER, panel)
                or (tests["main"], tests["python_exit"], tests["test_module"], tests["controller"], tests["panel"]) !=
                ("PASS",0,"tests.test_sensing_v3_sensitivity_evaluation_20261213_r1", CONTROLLER, panel)):
            raise RuntimeError("separate sensitivity evaluation review and tests required")
    return c.reviewed_packet(panel)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("submit","collect"))
    parser.add_argument("--panel",choices=("operational",c.SENSITIVITY),default="operational")
    parser.add_argument("--family",required=True,choices=(*c.FAMILIES,"TAMU","SimBench"))
    parser.add_argument("--node",choices=worker.NODES)
    args = parser.parse_args()
    if Path.cwd().resolve()!=c.LOCAL.resolve() or (args.phase=="submit") != (args.node is not None):
        parser.error("canonical cwd and family required; node only at submission")
    key = c.scope(args.panel,args.family)+".evaluate"
    try:
        packet = reviewed_packet(args.panel)
        result = submit(args.family,args.node,packet) if args.phase=="submit" else collect(args.family,packet)
        code = 0
    except Exception as exc:
        result = dict(state="HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
        code = 2
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name,None)
    if result["state"] != c.original.NOT_TERMINAL:
        c.save(key,args.phase+".disposition",result)
    print(json.dumps(result,sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
