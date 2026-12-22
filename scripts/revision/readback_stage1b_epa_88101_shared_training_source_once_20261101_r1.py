"""First original exit and small complete summary of sole EPA task t24652."""
import argparse
import base64
import json
import math
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_epa_88101_shared_training_source_once_20261031_r1 as control
from readback_tamu_neutral_export_once_20261028_r1 import SOURCE as RETAINED_SMALL_SOURCE

BASE = control.LOCAL / "logs/stage1b_epa_88101_shared_training_source_terminal_readback_20261101_r1"
DESTINATION = control.LOCAL / "logs/stage1b_epa_88101_shared_training_source_originals_20261101_r1"
TASK, NODE = "t24652", "node003"
EXIT = "/tmp/scheduleurm_exit_t24652_06b9a67cdee35729f49c4a7c.status"
TOKEN = "1793437615478492600:14252:14256"
LOG = "/tmp/sched_t24652.log"
SOURCE = (RETAINED_SMALL_SOURCE.replace("NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY", "EPA_PRIMARY_ORIGINAL_FAILURE_LOG_ONLY")
    .replace("NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY", "EPA_PRIMARY_SMALL_COMPLETE_CAPTURED_ONLY")
    .replace("cache_or_neutral_array_bodies_read", "array_or_csv_bodies_read"))


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def bind_task(prepared, receipt, row):
    item = prepared.get("task", {}); nodes = item.get("allowed_nodes", [])
    if (prepared.get("state") != "PRIMARY_SHARED_SOURCE_PREPARED_NOT_SUBMITTED"
            or prepared.get("source_binding") != control.definition() or not nodes
            or len(set(nodes)) != len(nodes) or any(node not in control.NODES for node in nodes)
            or item != control.task(nodes)
            or receipt != dict(item, state="PRIMARY_SHARED_SOURCE_SUBMITTED_ONLY", task_id=TASK, scientific_acceptance=False)):
        raise RuntimeError("sole primary source preparation/receipt differs")
    expected = dict(id=TASK, signature=control.SIGNATURE, cmd=item["command"], cwd=control.ROOT,
        cpu_cores=1, ram_mb=8192, allowed_nodes=nodes, max_auto_retry=0)
    if any(row.get(key) != value for key, value in expected.items()):
        raise RuntimeError("sole primary source cached identity/resources differ")
    if row.get("status") not in ("done", "failed"):
        return None
    if (row.get("node") != NODE or NODE not in nodes or type(row.get("exit_code")) is not int
            or (row["status"] == "done") != (row["exit_code"] == 0)
            or (row.get("exit_status_path"), row.get("exit_status_token"), row.get("log_path")) != (EXIT, TOKEN, LOG)):
        raise RuntimeError("sole primary source original terminal node/exit/token/log differs")
    return item, row


def expected_complete(row):
    return dict(schema=control.NAME, state="PRIMARY_STREAM_SOURCE_AND_FIT_SELECTION_PUBLISHED_ONLY",
        scheduler_task_id=TASK, node=row["node"], uid=1004, gid=1008,
        runtime=dict(python="3.10.14", numpy="2.1.3", pandas="2.2.3"),
        physical_variable="PM2.5 at a fixed88101 stream in original Micrograms/cubic meter (LC)",
        training_gmt_interval=["2018-01-01T00:00:00", "2022-01-01T00:00:00"], timestamp_unit="microseconds",
        source_passes_per_primary_archive=1, exact_hour_training_observations=28458012, nonhour_observations_preserved=4052,
        parameter88502_archives_opened=False, nonhour_timestamps_rounded=False,
        held_or_future_used_for_selection_or_center=False, raw_negative_zero_or_missingness_changed=False,
        graph_fit=False, eigensolve=False, training_guidance_interface_accepted=False,
        scientific_acceptance=False, geographic_boundary_published=False)


def original_exit_identity(value, row):
    parts = value.get("original_exit", "").strip().split("\t")
    if (len(parts) != 3 or parts[2] != TOKEN or int(parts[0]) != row["exit_code"]
            or not math.isfinite(float(parts[1])) or float(parts[1]) <= 0
            or (value.get("task_id"), value.get("node"), value.get("uid"), value.get("gid"), value.get("original_exit_code"),
                value.get("original_exit_token_matches"), value.get("array_or_csv_bodies_read")) != (TASK, NODE, 1004, 1008, row["exit_code"], True, False)):
        raise RuntimeError("sole primary source original exit/token/scope differs")


def decode_complete(value, row, item, wanted):
    original_exit_identity(value, row)
    if (value.get("state") != "EPA_PRIMARY_SMALL_COMPLETE_CAPTURED_ONLY" or row["exit_code"] != 0
            or value.get("remote_path") != item["output"] + "/complete.json"):
        raise RuntimeError("sole primary source original path/state differs")
    body = base64.b64decode(value["data_base64"], validate=True)
    if len(body) != value.get("bytes") or not 0 < len(body) <= 32768:
        raise RuntimeError("sole primary source original byte bound differs")
    summary = json.loads(body)
    if any(type(summary.get(key)) is not type(expected) or summary[key] != expected for key, expected in wanted.items()):
        raise RuntimeError("sole primary source embedded identity/scope differs")
    return body


def execute():
    if Path.cwd().resolve() != control.LOCAL.resolve() or DESTINATION.exists() or Path(str(BASE) + ".intent.json").exists():
        raise RuntimeError("canonical cwd and unused first EPA primary collector required")
    prepared = json.loads(Path(str(control.BASE) + ".prepared.json").read_text(encoding="utf-8"))
    receipt = json.loads(Path(str(control.BASE) + ".submission_receipt.json").read_text(encoding="utf-8"))
    bound = bind_task(prepared, receipt, control.records.exact_queue_records([TASK])[TASK])
    if bound is None:
        return dict(state="EPA_PRIMARY_NOT_CACHED_TERMINAL_NO_SESSION", remote_requests=0)
    item, row = bound
    save("intent", dict(state="CONSUMED_BEFORE_SOLE_EPA_PRIMARY_TERMINAL_REQUEST", task_id=TASK, node=NODE,
        maximum_original_exit_bytes=4096, maximum_summary_bytes=32768, maximum_failure_log_bytes=4096,
        array_or_csv_bodies_read=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with control.access.KeyObservationSession(keys) as session:
        wanted = expected_complete(row)
        command = control.access.transport.python_command(SOURCE, NODE, TASK, EXIT, TOKEN, LOG,
            item["output"], str(row["exit_code"]), json.dumps(wanted, sort_keys=True), environment={"PYTHONDONTWRITEBYTECODE": "1"})
        reply = session.node(NODE, command, timeout=35)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
            raise RuntimeError("sole EPA primary selected request incomplete; no later request/reconnect/replay")
        value = json.loads(reply.stdout); original_exit_identity(value, row)
        if value.get("state") == "EPA_PRIMARY_ORIGINAL_FAILURE_LOG_ONLY":
            if row["exit_code"] == 0:
                raise RuntimeError("sole EPA primary original failure contradicts zero exit")
            save("original_failure", value)
            return dict(state="HOLD_EPA_PRIMARY_ORIGINAL_FAILURE_NO_LATER_REQUEST", task_id=TASK,
                original_failure=value, scientific_acceptance=False)
        body = decode_complete(value, row, item, wanted)
        DESTINATION.mkdir(); path = DESTINATION / (TASK + ".complete.json")
        with path.open("xb") as stream:
            stream.write(body)
        if path.read_bytes() != body:
            raise RuntimeError("sole EPA primary first original copy differs; no replay")
    return dict(state="EPA_PRIMARY_ORIGINAL_FIRST_COPIED_PENDING_PRECURSOR_INTERPRETATION", task_id=TASK, node=NODE,
        original=str(path.relative_to(control.LOCAL)).replace("\\", "/"), original_bytes=len(body),
        first_copy_bytes_compared=True, original_exit_code=0, original_exit_token_matches=True,
        array_or_csv_bodies_read=False, scientific_acceptance=False, geographic_boundary_accepted=False,
        training_guidance_accepted=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--execute", action="store_true"); args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="FIXED_EPA_PRIMARY_COLLECTOR_PREPARED_ONLY", remote_requests=0))); return 0
    code = 2
    try:
        report = execute(); code = 0 if report.get("state") != "HOLD_EPA_PRIMARY_ORIGINAL_FAILURE_NO_LATER_REQUEST" else 2
    except Exception as exc:
        report = dict(state="HOLD_EPA_PRIMARY_TERMINAL_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False)
    finally:
        for name in control.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report.get("state") != "EPA_PRIMARY_NOT_CACHED_TERMINAL_NO_SESSION":
        save("disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
