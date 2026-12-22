"""One bounded original readback of the sole r2 natural L1 full-training task."""
import argparse
import base64
import json
import math
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_epa_88101_boundaries_once_20261101_r2 as control
from readback_tamu_neutral_export_once_20261028_r1 import SOURCE as RETAINED_SMALL_SOURCE

FIRST, TASK_ID = "L1__full_training", "t26116"
BASE = control.LOCAL / "logs/stage1b_epa_88101_boundaries_r2_first_readback_20261101_r1"
DESTINATION = control.LOCAL / "logs/stage1b_epa_88101_boundaries_r2_first_originals_20261101_r1"
SOURCE = (RETAINED_SMALL_SOURCE.replace("NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY", "EPA_R2_FIRST_ORIGINAL_FAILURE_LOG_ONLY")
    .replace("NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY", "EPA_R2_FIRST_SMALL_COMPLETE_CAPTURED_ONLY")
    .replace("cache_or_neutral_array_bodies_read", "manifest_or_array_bodies_read")
    .replace("32769", "16385").replace("32768", "16384"))


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def bind_first(prepared, receipts, single_receipt, row, config):
    items = prepared.get("tasks", []); nodes = items[0].get("allowed_nodes", []) if len(items) == 8 else []
    if (control.FIRST != FIRST or prepared.get("state") != "EIGHT_BOUNDARIES_PREPARED_NOT_SUBMITTED"
            or prepared.get("source_binding") != config or config.get("schema") != control.NAME
            or not nodes or len(set(nodes)) != len(nodes) or any(node not in control.NODES for node in nodes)
            or items != [control.task(case, nodes) for case in control.worker.CASES]):
        raise RuntimeError("exact r2 eight-view preparation and fixed first natural case required")
    item = items[0]
    expected_receipt = dict(item, state="OWN_VIEW_BOUNDARY_SUBMITTED_NOT_ACCEPTED", task_id=TASK_ID, scientific_acceptance=False)
    if item.get("case") != FIRST or receipts != [expected_receipt] or single_receipt != expected_receipt:
        raise RuntimeError("sole actual r2 first receipt differs; no arbitrary case/task")
    expected = dict(id=TASK_ID, signature=item["signature"], cmd=item["command"], cwd=control.ROOT,
        cpu_cores=1, ram_mb=4096, allowed_nodes=nodes, max_auto_retry=0)
    if any(row.get(key) != value for key, value in expected.items()):
        raise RuntimeError("r2 first exact cached task/command/resources differ")
    if row.get("status") not in ("done", "failed"):
        return None
    if (row.get("node") not in nodes or type(row.get("exit_code")) is not int
            or (row["status"] == "done") != (row["exit_code"] == 0)
            or any(not isinstance(row.get(key), str) or not row[key] for key in ("exit_status_path", "exit_status_token", "log_path"))):
        raise RuntimeError("r2 first terminal node/original exit/token/log required")
    return item, row


def expected_complete(row):
    return dict(schema=control.NAME, state="OWN_FIT_PRIMARY88101_BOUNDARY_PUBLISHED_ONLY", case=FIRST,
        scheduler_task_id=TASK_ID, node=row["node"], uid=1004, gid=1008, runtime=dict(python="3.10.14", numpy="2.1.3"),
        manifest=str(control.worker.output(FIRST) / "manifest.json"), source_task_id="t24652",
        raw_ZIP_or_CSV_read=False, old_L0_cache_read=False, source_reprocessed=False,
        POC_selection_or_eligibility_recomputed=False, fitting_center_or_scale_recomputed=False,
        graph_analysis_center_computed=False, validation_or_future_read=False, graph_fit=False,
        eigensolve=False, training_guidance_accepted=False, scientific_acceptance=False)


def original_exit_identity(value, row):
    fields = value.get("original_exit", "").strip().split("\t")
    if (len(fields) != 3 or fields[2] != row["exit_status_token"] or int(fields[0]) != row["exit_code"]
            or not math.isfinite(float(fields[1])) or float(fields[1]) <= 0
            or (value.get("task_id"), value.get("node"), value.get("uid"), value.get("gid"), value.get("original_exit_code"),
                value.get("original_exit_token_matches"), value.get("manifest_or_array_bodies_read"))
                != (TASK_ID, row["node"], 1004, 1008, row["exit_code"], True, False)):
        raise RuntimeError("r2 first original exit/token/scope differs")


def decode_complete(value, row, item, wanted):
    original_exit_identity(value, row)
    if (value.get("state") != "EPA_R2_FIRST_SMALL_COMPLETE_CAPTURED_ONLY" or row["exit_code"] != 0
            or value.get("remote_path") != item["output"] + "/complete.json"):
        raise RuntimeError("r2 first original path/state differs")
    body = base64.b64decode(value["data_base64"], validate=True)
    if len(body) != value.get("bytes") or not 0 < len(body) <= 16384:
        raise RuntimeError("r2 first original byte bound differs")
    summary = json.loads(body)
    if any(type(summary.get(key)) is not type(expected) or summary[key] != expected for key, expected in wanted.items()):
        raise RuntimeError("r2 first embedded identity/runtime/scope differs")
    return body


def retain(reply, gateway):
    save("result", dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("r2 first selected request incomplete; no later request/reconnect/replay")
    return json.loads(reply.stdout)


def execute():
    if Path.cwd().resolve() != control.LOCAL.resolve() or DESTINATION.exists() or Path(str(BASE) + ".intent.json").exists():
        raise RuntimeError("canonical cwd and unused r2 first collector required")
    def read(label):
        return json.loads(Path(str(control.BASE) + "." + label + ".json").read_text(encoding="utf-8"))
    prepared, receipts, single = read("prepared"), read("first_receipts"), read("submission_" + FIRST + "_receipt")
    config = json.loads(control.CONFIG.read_text(encoding="utf-8"))
    bound = bind_first(prepared, receipts, single, control.records.exact_queue_records([TASK_ID])[TASK_ID], config)
    if bound is None:
        return dict(state="EPA_R2_FIRST_NOT_CACHED_TERMINAL_NO_SESSION", task_id=TASK_ID, remote_requests=0)
    item, row = bound; wanted = expected_complete(row)
    save("intent", dict(state="CONSUMED_BEFORE_SOLE_R2_FIRST_ORIGINAL_REQUEST", case=FIRST, task_id=TASK_ID, node=row["node"],
        signature=item["signature"], command=item["command"], output=item["output"], maximum_original_exit_bytes=4096,
        maximum_summary_bytes=16384, maximum_failure_log_tail_bytes=4096, manifest_or_array_bodies_read=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with control.access.KeyObservationSession(keys) as session:
        command = control.access.transport.python_command(SOURCE, row["node"], TASK_ID, row["exit_status_path"], row["exit_status_token"],
            row["log_path"], item["output"], str(row["exit_code"]), json.dumps(wanted, sort_keys=True), environment={"PYTHONDONTWRITEBYTECODE": "1"})
        value = retain(session.node(row["node"], command, timeout=35), session.selected_gateway)
        original_exit_identity(value, row)
        if value.get("state") == "EPA_R2_FIRST_ORIGINAL_FAILURE_LOG_ONLY":
            save("original_failure", value)
            if (row["exit_code"] == 0 or type(value.get("log_bytes")) is not int or value["log_bytes"] < 0
                    or not isinstance(value.get("log_tail"), str) or len(value["log_tail"]) > 4096):
                raise RuntimeError("r2 first failure log/exit bound differs")
            return dict(state="HOLD_R2_FIRST_ORIGINAL_FAILURE_NO_LATER_REQUEST", task_id=TASK_ID, case=FIRST, node=row["node"],
                original_exit_code=row["exit_code"], original_exit_token_matches=True, original_failure=value,
                originals=[], original_bytes=0, scientific_acceptance=False)
        body = decode_complete(value, row, item, wanted)
        DESTINATION.mkdir()
        path = DESTINATION / "first.complete.json"
        with path.open("xb") as stream:
            stream.write(body)
        if path.read_bytes() != body:
            raise RuntimeError("r2 first original copy differs; no replay")
    original = dict(case=FIRST, task_id=TASK_ID, node=row["node"],
        original=str(path.relative_to(control.LOCAL)).replace("\\", "/"), bytes=len(body), first_copy_bytes_compared=True,
        original_exit_code=0, original_exit_token_matches=True)
    return dict(state="R2_FIRST_ORIGINAL_COPIED_PENDING_FOCUSED_ACCEPTANCE", case=FIRST, task_id=TASK_ID, node=row["node"],
        originals=[original], original_files=1, original_bytes=len(body), original_exit_code=0, original_exit_token_matches=True,
        first_copy_bytes_compared=True, manifest_or_array_bodies_read=False, graph_or_guidance_accepted=False, scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--execute", action="store_true"); args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="FIXED_R2_FIRST_COLLECTOR_PREPARED_ONLY", task_id=TASK_ID, remote_requests=0))); return 0
    code = 2
    try:
        report = execute(); code = 2 if report.get("state") == "HOLD_R2_FIRST_ORIGINAL_FAILURE_NO_LATER_REQUEST" else 0
    except Exception as exc:
        report = dict(state="HOLD_R2_FIRST_TERMINAL_NO_LATER_REQUEST_OR_REPLAY", task_id=TASK_ID,
            error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False)
    finally:
        for name in control.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report.get("state") != "EPA_R2_FIRST_NOT_CACHED_TERMINAL_NO_SESSION":
        save("disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
