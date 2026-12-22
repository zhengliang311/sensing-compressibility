"""One bounded readback of the seven remaining r2 EPA own-fit boundaries."""
import argparse
import base64
import json
import math
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_epa_88101_boundaries_once_20261101_r2 as control
from readback_stage1b_epa_88101_boundaries_r2_first_once_20261101_r1 import SOURCE as FIRST_SMALL_SOURCE

CASES = tuple(case for case in control.worker.CASES if case != "L1__full_training")
FIRST_TASK = "t26116"
BASE = control.LOCAL / "logs/stage1b_epa_88101_boundaries_r2_remaining_readback_20261101_r1"
DESTINATION = control.LOCAL / "logs/stage1b_epa_88101_boundaries_r2_remaining_originals_20261101_r1"
SOURCE = FIRST_SMALL_SOURCE.replace("EPA_R2_FIRST_", "EPA_R2_REMAINING_")


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def receipt_mapping(prepared, receipts, combined):
    items = prepared.get("tasks", []); nodes = items[0].get("allowed_nodes", []) if len(items) == 7 else []
    if (CASES != control.REMAINING or not nodes or len(set(nodes)) != len(nodes) or any(node not in control.NODES for node in nodes)
            or items != [control.task(case, nodes) for case in CASES] or len(receipts) != 7
            or len(combined) != 8 or combined[1:] != receipts
            or (combined[0].get("case"), combined[0].get("task_id")) != ("L1__full_training", FIRST_TASK)):
        raise RuntimeError("exact seven remaining preparations/combined receipts required; first is excluded")
    ids = []
    for case, item, receipt in zip(CASES, items, receipts):
        task_id = receipt.get("task_id", "")
        if (not isinstance(task_id, str) or re.fullmatch(r"t\d+", task_id) is None or task_id == FIRST_TASK
                or receipt != dict(item, state="OWN_VIEW_BOUNDARY_SUBMITTED_NOT_ACCEPTED", task_id=task_id, scientific_acceptance=False)):
            raise RuntimeError("fixed remaining case actual receipt differs")
        ids.append(task_id)
    if len(set(ids)) != 7:
        raise RuntimeError("seven distinct actual remaining task IDs required")
    return list(zip(CASES, items, ids))


def bind_terminal(mapping, rows):
    bound = []
    if set(rows) != {task for _case, _item, task in mapping} or FIRST_TASK in rows:
        raise RuntimeError("only the seven actual remaining tasks may be queried")
    for case, item, task_id in mapping:
        row = rows[task_id]
        expected = dict(id=task_id, signature=item["signature"], cmd=item["command"], cwd=control.ROOT,
            cpu_cores=1, ram_mb=4096, allowed_nodes=item["allowed_nodes"], max_auto_retry=0)
        if any(row.get(key) != value for key, value in expected.items()):
            raise RuntimeError("remaining exact cached identity/command/resources differ")
        if row.get("status") not in ("done", "failed"):
            return None
        if (row.get("node") not in item["allowed_nodes"] or type(row.get("exit_code")) is not int
                or (row["status"] == "done") != (row["exit_code"] == 0)
                or any(not isinstance(row.get(key), str) or not row[key] for key in ("exit_status_path", "exit_status_token", "log_path"))):
            raise RuntimeError("remaining original terminal node/exit/token/log required")
        bound.append((case, item, row))
    return bound


def expected_complete(case, row):
    return dict(schema=control.NAME, state="OWN_FIT_PRIMARY88101_BOUNDARY_PUBLISHED_ONLY", case=case,
        scheduler_task_id=row["id"], node=row["node"], uid=1004, gid=1008, runtime=dict(python="3.10.14", numpy="2.1.3"),
        manifest=str(control.worker.output(case) / "manifest.json"), source_task_id="t24652",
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
                != (row["id"], row["node"], 1004, 1008, row["exit_code"], True, False)):
        raise RuntimeError("remaining original exit/token/scope differs")


def decode_complete(value, row, item, wanted):
    original_exit_identity(value, row)
    if (value.get("state") != "EPA_R2_REMAINING_SMALL_COMPLETE_CAPTURED_ONLY" or row["exit_code"] != 0
            or value.get("remote_path") != item["output"] + "/complete.json"):
        raise RuntimeError("remaining original path/state differs")
    body = base64.b64decode(value["data_base64"], validate=True)
    if len(body) != value.get("bytes") or not 0 < len(body) <= 16384:
        raise RuntimeError("remaining original byte bound differs")
    summary = json.loads(body)
    if any(type(summary.get(key)) is not type(expected) or summary[key] != expected for key, expected in wanted.items()):
        raise RuntimeError("remaining embedded identity/runtime/scope differs")
    return body


def retain(task_id, reply, gateway):
    save(task_id + "_result", dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("remaining selected request incomplete; no later request/reconnect/replay")
    return json.loads(reply.stdout)


def collect(bound):
    save("intent", dict(state="CONSUMED_BEFORE_SEVEN_REMAINING_ORIGINAL_REQUESTS", tasks=[row["id"] for _case, _item, row in bound],
        cases=list(CASES), excluded_first_task=FIRST_TASK, maximum_original_exit_bytes=4096, maximum_summary_bytes=16384,
        maximum_failure_log_tail_bytes=4096, manifest_or_array_bodies_read=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    originals = []
    with control.access.KeyObservationSession(keys) as session:
        for case, item, row in bound:
            wanted = expected_complete(case, row)
            command = control.access.transport.python_command(SOURCE, row["node"], row["id"], row["exit_status_path"], row["exit_status_token"],
                row["log_path"], item["output"], str(row["exit_code"]), json.dumps(wanted, sort_keys=True), environment={"PYTHONDONTWRITEBYTECODE": "1"})
            value = retain(row["id"], session.node(row["node"], command, timeout=35), session.selected_gateway)
            original_exit_identity(value, row)
            if value.get("state") == "EPA_R2_REMAINING_ORIGINAL_FAILURE_LOG_ONLY":
                save(row["id"] + "_original_failure", value)
                if (row["exit_code"] == 0 or type(value.get("log_bytes")) is not int or value["log_bytes"] < 0
                        or not isinstance(value.get("log_tail"), str) or len(value["log_tail"]) > 4096):
                    raise RuntimeError("remaining original failure log/exit bound differs")
                return dict(state="HOLD_R2_REMAINING_ORIGINAL_FAILURE_NO_LATER_REQUEST", task_id=row["id"], case=case, node=row["node"],
                    original_exit_code=row["exit_code"], original_exit_token_matches=True, original_failure=value, originals=originals,
                    original_files=len(originals), original_bytes=sum(row["bytes"] for row in originals), scientific_acceptance=False)
            body = decode_complete(value, row, item, wanted)
            if not DESTINATION.exists():
                DESTINATION.mkdir()
            path = DESTINATION / (case + ".complete.json")
            with path.open("xb") as stream:
                stream.write(body)
            if path.read_bytes() != body:
                raise RuntimeError("remaining first original copy differs; no replay")
            originals.append(dict(case=case, task_id=row["id"], node=row["node"],
                original=str(path.relative_to(control.LOCAL)).replace("\\", "/"), bytes=len(body), first_copy_bytes_compared=True,
                original_exit_code=0, original_exit_token_matches=True))
    return dict(state="SEVEN_R2_REMAINING_ORIGINALS_COPIED_PENDING_FOCUSED_ACCEPTANCE", originals=originals,
        original_files=len(originals), original_bytes=sum(row["bytes"] for row in originals), first_task_queried_or_copied=False,
        manifest_or_array_bodies_read=False, graph_or_guidance_accepted=False, scientific_acceptance=False)


def execute():
    if Path.cwd().resolve() != control.LOCAL.resolve() or DESTINATION.exists() or Path(str(BASE) + ".intent.json").exists():
        raise RuntimeError("canonical cwd and unused remaining-seven collector required")
    def read(label):
        return json.loads(Path(str(control.BASE) + "." + label + ".json").read_text(encoding="utf-8"))
    mapping = receipt_mapping(read("remaining_prepared"), read("remaining_receipts"), read("receipts"))
    bound = bind_terminal(mapping, control.records.exact_queue_records([task for _case, _item, task in mapping]))
    if bound is None:
        return dict(state="EPA_R2_REMAINING_NOT_ALL_CACHED_TERMINAL_NO_SESSION", remote_requests=0, first_task_queried_or_copied=False)
    return collect(bound)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--execute", action="store_true"); args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="FIXED_R2_REMAINING_COLLECTOR_PREPARED_ONLY", cases=list(CASES), remote_requests=0))); return 0
    code = 2
    try:
        report = execute(); code = 2 if report.get("state") == "HOLD_R2_REMAINING_ORIGINAL_FAILURE_NO_LATER_REQUEST" else 0
    except Exception as exc:
        report = dict(state="HOLD_R2_REMAINING_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False)
    finally:
        for name in control.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report.get("state") != "EPA_R2_REMAINING_NOT_ALL_CACHED_TERMINAL_NO_SESSION":
        save("disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
