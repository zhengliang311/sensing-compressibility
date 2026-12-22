"""One fixed small original per newly completed EPA fitting graph, no arrays."""
import argparse
import base64
import json
import math
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_epa_88101_seven_graphs_once_20261102_r1 as control
from readback_stage1b_epa_88101_l1_graph_t26934_once_20261102_r1 import SOURCE as RETAINED_SOURCE

FIXED = {
    "L1__train2018_hold2019": ("t26957", "node002", "5258e5901ef6aefe7d2c1935", "1793588798591072700:14252:14256"),
    "L1__train2018_2019_hold2020": ("t26958", "node002", "e9777f7ab6ff83f2baa4b22b", "1793588798593496400:14252:14256"),
    "L1__train2018_2020_hold2021": ("t26959", "node002", "533a881c636cc6269b242de4", "1793588798595858900:14252:14256"),
    "L2__full_training": ("t26960", "node003", "c263055517f9139da16324fe", "1793588798598066500:14252:14256"),
    "L2__train2018_hold2019": ("t26961", "node004", "fc05dde41a47e6c59f2015d9", "1793588798600926100:14252:14256"),
    "L2__train2018_2019_hold2020": ("t26962", "node005", "88fb9dbc1fecf173b668719c", "1793588933571193100:14252:14256"),
    "L2__train2018_2020_hold2021": ("t26963", "node006", "4fe965307524c3716de5d91f", "1793588933573441600:14252:14256"),
}
NATIVE_CAPTURE = control.LOCAL / "logs/sensing_stage1ab_nine_new_tasks_native_snapshot_20261102_r3.json"
ACTUAL = control.LOCAL / "logs/stage1b_epa_88101_seven_graphs_actual_independent_qualification_20261102_r1.json"
BASE = control.LOCAL / "logs/stage1b_epa_88101_seven_graphs_terminal_readback_20261102_r1"
DESTINATION = control.LOCAL / "logs/stage1b_epa_88101_seven_graphs_terminal_originals_20261102_r1"
SUMMARY_BOUND, RESULT_BOUND = 65536, 102400
SOURCE = (RETAINED_SOURCE.replace("EPA_L1_GRAPH_ORIGINAL_FAILURE_LOG_ONLY", "EPA_SEVEN_GRAPH_ORIGINAL_FAILURE_LOG_ONLY")
    .replace("EPA_L1_GRAPH_SMALL_COMPLETE_CAPTURED_ONLY", "EPA_SEVEN_GRAPH_SMALL_COMPLETE_CAPTURED_ONLY"))


def identity(case):
    task, node, suffix, token = FIXED[case]
    return dict(task_id=task, node=node, exit_path="/tmp/scheduleurm_exit_" + task + "_" + suffix + ".status",
        exit_token=token, log_path="/tmp/sched_" + task + ".log")


def path_for(case, label):
    return Path(str(BASE) + "." + case + "." + label + ".json")


def save(case, label, value):
    with path_for(case, label).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def bind_task(case, receipt, qualified, row):
    fixed = identity(case); item = control.task(case, fixed["node"])
    if receipt != dict(item, state="EPA_NATURAL_GRAPH_SUBMITTED_ONLY", task_id=fixed["task_id"], scientific_acceptance=False):
        raise RuntimeError("exact original per-view graph receipt required")
    matched = [value for value in qualified.get("results", []) if value.get("case") == case]
    if (qualified.get("state") != "INDEPENDENT_PASS_SEVEN_EPA_NATURAL_GRAPHS_SUBMITTED_ONLY"
            or qualified.get("independent") != "PASS" or len(matched) != 1
            or (matched[0].get("task_id"), matched[0].get("allowed_node")) != (fixed["task_id"], fixed["node"])):
        raise RuntimeError("original independent actual per-view submission binding required")
    expected = dict(id=fixed["task_id"], signature=item["signature"], cmd=item["command"], cwd=control.ROOT,
        cpu_cores=item["cpu_cores"], ram_mb=item["ram_mib"], allowed_nodes=[fixed["node"]], max_auto_retry=0)
    if any(row.get(key) != value for key, value in expected.items()):
        raise RuntimeError("fixed new graph cached command/case/resources differ")
    if row.get("status") not in ("done", "failed"):
        return None
    if (row.get("status") != "done" or type(row.get("exit_code")) is not int or row["exit_code"] != 0
            or row.get("node") != fixed["node"] or row.get("exit_status_path") != fixed["exit_path"]
            or row.get("exit_status_token") != fixed["exit_token"] or row.get("log_path") != fixed["log_path"]):
        raise RuntimeError("original successful terminal graph node/exit/token/log required")
    return item, row


def context(case):
    fixed = identity(case)
    native = json.loads(NATIVE_CAPTURE.read_text(encoding="utf-8"))
    captured = [row for row in native.get("tasks", []) if row.get("id") == fixed["task_id"]]
    if (len(captured) != 1 or any(captured[0].get(key) != value for key, value in dict(
            node=fixed["node"], exit_status_path=fixed["exit_path"], exit_status_token=fixed["exit_token"], log_path=fixed["log_path"]).items())):
        raise RuntimeError("fixed original native task identity capture differs")
    receipt = json.loads(Path(str(control.BASE) + "." + case + "_submission_receipt.json").read_text(encoding="utf-8"))
    qualified = json.loads(ACTUAL.read_text(encoding="utf-8"))
    # Pure local retained queue/archive reader; no MCP/CLI or remote observation.
    row = control.records.exact_queue_records([fixed["task_id"]])[fixed["task_id"]]
    return bind_task(case, receipt, qualified, row)


def expected_complete(case):
    fixed, wanted = identity(case), control.worker.specification(case)
    return dict(schema=control.NAME, case=case, view=wanted["view"], scale_id=wanted["scale_id"],
        state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY", source_view=wanted["boundary"],
        boundary_task_id=wanted["boundary_task_id"], source_manifest=wanted["boundary"] + "/manifest.json",
        source_unit="Micrograms/cubic meter (LC)", raw_observation_mask=wanted["boundary"] + "/train_observed.npy",
        source_model_z=wanted["boundary"] + "/train_model_input_z.npy", scheduler_task_id=fixed["task_id"],
        node=fixed["node"], uid=1004, gid=1008, jobs=control.worker.resource_plan(case)["jobs"],
        execution=control.worker.resource_plan(case), boundary_acceptance_records=control.worker.RECORDS,
        runtime=dict(python="3.10.14", numpy="2.1.3", scipy="1.13.1", sklearn="1.7.2", joblib="1.5.3", pandas="2.2.3"),
        held_block_read=False, validation_or_future_read=False, source_boundary_reaccepted_or_modified=False,
        complete_stage1b_mechanism=False, stage2_prediction_or_budget_selection=False, scientific_acceptance=False)


def decode_complete(case, value, item):
    fixed = identity(case); raw = value.get("original_exit", "")
    fields = raw.strip().split("\t")
    if (not 0 < len(raw.encode()) <= 4096 or len(fields) != 3 or fields[2] != fixed["exit_token"] or int(fields[0]) != 0
            or not math.isfinite(float(fields[1])) or float(fields[1]) <= 0
            or (value.get("state"), value.get("task_id"), value.get("node"), value.get("uid"), value.get("gid"),
                value.get("original_exit_code"), value.get("original_exit_token_matches"), value.get("manifest_or_array_bodies_read"))
                != ("EPA_SEVEN_GRAPH_SMALL_COMPLETE_CAPTURED_ONLY", fixed["task_id"], fixed["node"], 1004, 1008, 0, True, False)
            or value.get("remote_path") != item["output"] + "/complete.json"):
        raise RuntimeError("fixed graph original exit/token/path/scope differs")
    body = base64.b64decode(value["data_base64"], validate=True)
    if len(body) != value.get("bytes") or not 0 < len(body) <= SUMMARY_BOUND:
        raise RuntimeError("original graph small summary byte bound differs")
    summary = json.loads(body)
    if any(type(summary.get(key)) is not type(expected) or summary[key] != expected for key, expected in expected_complete(case).items()):
        raise RuntimeError("original graph embedded case/node/runtime/scope differs")
    return body


def retain_reply(case, reply, gateway):
    save(case, "result", dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > RESULT_BOUND:
        raise RuntimeError("selected graph request incomplete; end all remote/CLI without reconnect/replay")
    return json.loads(reply.stdout)


def copy_original(case, body):
    destination = DESTINATION / case
    destination.mkdir(parents=True)
    path = destination / "complete.json"
    with path.open("xb") as stream:
        stream.write(body)
    if path.read_bytes() != body:
        raise RuntimeError("first original graph copy differs; no replay")
    return path


def execute(case):
    fixed = identity(case)
    if Path.cwd().resolve() != control.LOCAL.resolve() or (DESTINATION / case).exists() or path_for(case, "intent").exists():
        raise RuntimeError("canonical cwd and unused fixed per-view original collector required")
    bound = context(case)
    if bound is None:
        return dict(state="EPA_GRAPH_NOT_CACHED_SUCCESS_TERMINAL_NO_SESSION", case=case, task_id=fixed["task_id"], remote_requests=0)
    item, row = bound
    save(case, "intent", dict(state="CONSUMED_BEFORE_SOLE_NEW_GRAPH_SMALL_ORIGINAL_REQUEST", case=case, **fixed,
        signature=item["signature"], command=item["command"], output=item["output"],
        maximum_original_exit_bytes=4096, maximum_summary_bytes=SUMMARY_BOUND, maximum_result_bytes=RESULT_BOUND,
        maximum_failure_log_tail_bytes=4096, manifest_or_array_bodies_read=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with control.access.KeyObservationSession(keys) as session:
        command = control.access.transport.python_command(SOURCE, fixed["node"], fixed["task_id"], fixed["exit_path"],
            fixed["exit_token"], row["log_path"], item["output"], "0", json.dumps(expected_complete(case), sort_keys=True),
            environment={"PYTHONDONTWRITEBYTECODE": "1"})
        reply = session.node(fixed["node"], command, timeout=35)
        body = decode_complete(case, retain_reply(case, reply, session.selected_gateway), item)
    path = copy_original(case, body)
    return dict(state="EPA_GRAPH_ORIGINAL_COPIED_PENDING_FOCUSED_ACCEPTANCE", case=case, task_id=fixed["task_id"], node=fixed["node"],
        original=path.relative_to(control.LOCAL).as_posix(), original_files=1, original_bytes=len(body),
        original_exit_code=0, original_exit_token_matches=True, first_copy_bytes_compared=True,
        manifest_or_array_bodies_read=False, graph_or_guidance_accepted=False, scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--case", choices=tuple(FIXED), required=True)
    parser.add_argument("--execute", action="store_true"); args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="FIXED_SEVEN_GRAPH_ORIGINAL_SCOPE_PREPARED_ONLY", case=args.case, **identity(args.case), remote_requests=0))); return 0
    code = 2
    try:
        report = execute(args.case); code = 0
    except Exception as exc:
        report = dict(state="HOLD_NEW_GRAPH_ORIGINAL_NO_LATER_REQUEST_OR_REPLAY", case=args.case,
            task_id=identity(args.case)["task_id"], error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False)
    finally:
        for name in control.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report.get("state") != "EPA_GRAPH_NOT_CACHED_SUCCESS_TERMINAL_NO_SESSION":
        save(args.case, "disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
