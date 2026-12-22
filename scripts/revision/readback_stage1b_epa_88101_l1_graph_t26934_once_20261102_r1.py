"""One fixed small original of the completed own-fit EPA L1 training graph."""
import argparse
import base64
import json
import math
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_epa_88101_l1_full_training_graph_once_20261101_r1 as control
from readback_tamu_neutral_export_once_20261028_r1 import SOURCE as RETAINED_SMALL_SOURCE

TASK_ID, NODE = "t26934", "node002"
EXIT_PATH = "/tmp/scheduleurm_exit_t26934_74a85126fa94337bcb3afc76.status"
EXIT_TOKEN = "1793524515800671700:14252:14256"
BASE = control.LOCAL / "logs/stage1b_epa_88101_l1_graph_t26934_readback_20261102_r1"
DESTINATION = control.LOCAL / "logs/stage1b_epa_88101_l1_graph_t26934_originals_20261102_r1"
SUMMARY_BOUND, RESULT_BOUND = 65536, 102400
SOURCE = (RETAINED_SMALL_SOURCE
    .replace("NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY", "EPA_L1_GRAPH_ORIGINAL_FAILURE_LOG_ONLY")
    .replace("NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY", "EPA_L1_GRAPH_SMALL_COMPLETE_CAPTURED_ONLY")
    .replace("cache_or_neutral_array_bodies_read", "manifest_or_array_bodies_read")
    .replace("32769", "65537").replace("32768", "65536")
    .replace("if len(encoded.encode())>65536", "if len(encoded.encode())>102400"))


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def bind_task(receipt, main, independent, row):
    item = control.task([NODE])
    if (receipt != dict(item, state="FIRST_EPA_GRAPH_SUBMITTED_ONLY", task_id=TASK_ID, scientific_acceptance=False,
            submission_phase="continue-node002-once", original_worker_and_output_unchanged=True)
            or main.get("state") != "SAME_ORIGINAL_EPA_GRAPH_UNIQUELY_SUBMITTED" or main.get("main") != "PASS_SUBMISSION_ONLY"
            or main.get("phase") != "continue-node002-once" or main.get("actual", {}).get("task_id") != TASK_ID
            or main.get("actual", {}).get("python_exit") != 0 or main.get("actual", {}).get("cli_exit") != 0
            or independent.get("state") != "PASS_NODE002_GRAPH_SUBMITTED_ONLY_NOT_SCIENCE"
            or independent.get("independent") != "PASS" or independent.get("task_id") != TASK_ID
            or independent.get("signature") != item["signature"] or independent.get("output") != item["output"]):
        raise RuntimeError("fixed original EPA graph receipt and actual submission dispositions required")
    expected = dict(id=TASK_ID, signature=item["signature"], cmd=item["command"], cwd=control.ROOT,
        cpu_cores=4, ram_mb=8192, allowed_nodes=[NODE], max_auto_retry=0)
    if any(row.get(key) != value for key, value in expected.items()):
        raise RuntimeError("fixed EPA graph cached task/command/resources differ")
    if row.get("status") not in ("done", "failed"):
        return None
    if (row.get("status") != "done" or type(row.get("exit_code")) is not int or row["exit_code"] != 0
            or row.get("node") != NODE or row.get("exit_status_path") != EXIT_PATH
            or row.get("exit_status_token") != EXIT_TOKEN or row.get("log_path") != "/tmp/sched_t26934.log"):
        raise RuntimeError("original completed EPA graph node/exit/token/log differ")
    return item, row


def expected_complete():
    worker = control.worker
    return dict(schema=control.NAME, case=worker.CASE, view=worker.VIEW, scale_id=worker.SCALE_ID,
        state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY", source_view=worker.BOUNDARY.as_posix(),
        boundary_task_id="t26116", source_manifest=(worker.BOUNDARY / "manifest.json").as_posix(),
        source_unit="Micrograms/cubic meter (LC)", raw_observation_mask=(worker.BOUNDARY / "train_observed.npy").as_posix(),
        source_model_z=(worker.BOUNDARY / "train_model_input_z.npy").as_posix(), scheduler_task_id=TASK_ID,
        node=NODE, uid=1004, gid=1008, jobs=4,
        runtime=dict(python="3.10.14", numpy="2.1.3", scipy="1.13.1", sklearn="1.7.2", joblib="1.5.3", pandas="2.2.3"),
        held_block_read=False, validation_or_future_read=False, source_boundary_reaccepted_or_modified=False,
        complete_stage1b_mechanism=False, stage2_prediction_or_budget_selection=False, scientific_acceptance=False)


def decode_complete(value, item):
    fields = value.get("original_exit", "").strip().split("\t")
    if (len(fields) != 3 or fields[2] != EXIT_TOKEN or int(fields[0]) != 0
            or not math.isfinite(float(fields[1])) or float(fields[1]) <= 0
            or (value.get("state"), value.get("task_id"), value.get("node"), value.get("uid"), value.get("gid"),
                value.get("original_exit_code"), value.get("original_exit_token_matches"), value.get("manifest_or_array_bodies_read"))
                != ("EPA_L1_GRAPH_SMALL_COMPLETE_CAPTURED_ONLY", TASK_ID, NODE, 1004, 1008, 0, True, False)
            or value.get("remote_path") != item["output"] + "/complete.json"):
        raise RuntimeError("fixed graph original exit/token/path/scope differs")
    body = base64.b64decode(value["data_base64"], validate=True)
    if len(body) != value.get("bytes") or not 0 < len(body) <= SUMMARY_BOUND:
        raise RuntimeError("fixed graph original summary byte bound differs")
    summary = json.loads(body)
    if any(type(summary.get(key)) is not type(expected) or summary[key] != expected for key, expected in expected_complete().items()):
        raise RuntimeError("fixed graph original embedded identity/runtime/scope differs")
    return body


def execute():
    if Path.cwd().resolve() != control.LOCAL.resolve() or DESTINATION.exists() or Path(str(BASE) + ".intent.json").exists():
        raise RuntimeError("canonical cwd and unused fixed t26934 original collector required")
    receipt = json.loads(Path(str(control.BASE) + ".node002_only_submission_receipt.json").read_text(encoding="utf-8"))
    read = lambda name: json.loads((control.LOCAL / "logs" / name).read_text(encoding="utf-8"))
    main = read("stage1b_epa_88101_l1_graph_node002_actual_main_disposition_20261101_r1.json")
    independent = read("stage1b_epa_88101_l1_graph_node002_actual_independent_qualification_20261101_r1.json")
    bound = bind_task(receipt, main, independent, control.records.exact_queue_records([TASK_ID])[TASK_ID])
    if bound is None:
        return dict(state="EPA_L1_GRAPH_NOT_CACHED_TERMINAL_NO_SESSION", task_id=TASK_ID, remote_requests=0)
    item, row = bound; wanted = expected_complete()
    save("intent", dict(state="CONSUMED_BEFORE_SOLE_T26934_SMALL_ORIGINAL_REQUEST", task_id=TASK_ID, node=NODE,
        signature=item["signature"], command=item["command"], output=item["output"], original_exit_path=EXIT_PATH,
        original_exit_token=EXIT_TOKEN, maximum_original_exit_bytes=4096, maximum_summary_bytes=SUMMARY_BOUND,
        maximum_result_bytes=RESULT_BOUND, maximum_failure_log_tail_bytes=4096, manifest_or_array_bodies_read=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with control.access.KeyObservationSession(keys) as session:
        command = control.access.transport.python_command(SOURCE, NODE, TASK_ID, EXIT_PATH, EXIT_TOKEN, row["log_path"],
            item["output"], "0", json.dumps(wanted, sort_keys=True), environment={"PYTHONDONTWRITEBYTECODE": "1"})
        reply = session.node(NODE, command, timeout=35)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > RESULT_BOUND:
            raise RuntimeError("fixed graph selected request incomplete; no later request/reconnect/replay")
        body = decode_complete(json.loads(reply.stdout), item)
    DESTINATION.mkdir(); path = DESTINATION / "complete.json"
    with path.open("xb") as stream:
        stream.write(body)
    if path.read_bytes() != body:
        raise RuntimeError("first graph original copy differs; no replay")
    return dict(state="EPA_L1_GRAPH_ORIGINAL_COPIED_PENDING_FOCUSED_ACCEPTANCE", task_id=TASK_ID, node=NODE,
        original=str(path.relative_to(control.LOCAL)).replace("\\", "/"), original_files=1, original_bytes=len(body),
        original_exit_code=0, original_exit_token_matches=True, first_copy_bytes_compared=True,
        manifest_or_array_bodies_read=False, graph_or_guidance_accepted=False, scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--execute", action="store_true"); args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="FIXED_T26934_COLLECTOR_PREPARED_ONLY", task_id=TASK_ID, remote_requests=0))); return 0
    code = 2
    try:
        report = execute(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_T26934_ORIGINAL_NO_LATER_REQUEST_OR_REPLAY", task_id=TASK_ID,
            error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False)
    finally:
        for name in control.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report.get("state") != "EPA_L1_GRAPH_NOT_CACHED_TERMINAL_NO_SESSION":
        save("disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
