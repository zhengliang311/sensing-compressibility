"""One fixed small original of EPA L1 training guidance t26964; no arrays."""
import argparse
import base64
import json
import math
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_epa_88101_l1_training_guidance_once_20261102_r1 as control
from readback_tamu_neutral_export_once_20261028_r1 import SOURCE as PURE_SMALL_SOURCE

TASK_ID, NODE = "t26964", "node002"
EXIT_PATH = "/tmp/scheduleurm_exit_t26964_816889dfc8528137752feebd.status"
EXIT_TOKEN = "1793588933575224700:14252:14256"
LOG_PATH = "/tmp/sched_t26964.log"
BASE = control.LOCAL / "logs/stage1b_epa_88101_l1_guidance_t26964_readback_20261102_r1"
DESTINATION = control.LOCAL / "logs/stage1b_epa_88101_l1_guidance_t26964_originals_20261102_r1"
SUBMISSION_REVIEW = "logs/stage1b_epa_88101_l1_training_guidance_actual_independent_qualification_20261102_r1.json"
SUMMARY_BOUND, RESULT_BOUND = 32768, 65536
WAIT = "T26964_NOT_CACHED_TERMINAL_NO_SESSION"
SOURCE = (PURE_SMALL_SOURCE.replace("NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY", "EPA_GUIDANCE_ORIGINAL_FAILURE_LOG_ONLY")
    .replace("NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY", "EPA_GUIDANCE_SMALL_COMPLETE_CAPTURED_ONLY")
    .replace("cache_or_neutral_array_bodies_read", "array_bodies_read"))


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def read_record(path):
    return json.loads((control.LOCAL / path).read_text(encoding="utf-8"))


def bind_task(prepared, receipt, reviewed, row, config):
    item = control.task(NODE)
    if (config != control.worker.binding_definition()
            or prepared.get("state") != "EPA_L1_GUIDANCE_PREPARED_NOT_SUBMITTED"
            or prepared.get("source_binding") != config or prepared.get("task") != item
            or receipt != dict(item, state="EPA_L1_GUIDANCE_SUBMITTED_ONLY", task_id=TASK_ID, scientific_acceptance=False)
            or reviewed.get("state") != "INDEPENDENT_PASS_EPA_L1_TRAINING_GUIDANCE_UNIQUE_SUBMISSION_ONLY"
            or reviewed.get("independent") != "PASS" or reviewed.get("task_id") != TASK_ID
            or reviewed.get("allowed_nodes") != [NODE] or reviewed.get("signature") != control.SIGNATURE
            or reviewed.get("scientific_acceptance") is not False):
        raise RuntimeError("actual original guidance preparation/receipt/independent submission binding differs")
    wanted = dict(id=TASK_ID, signature=control.SIGNATURE, cmd=item["command"], cwd=control.ROOT,
        cpu_cores=1, ram_mb=4096, allowed_nodes=[NODE], max_auto_retry=0)
    if any(row.get(key) != value for key, value in wanted.items()):
        raise RuntimeError("fixed guidance cached task/command/resources differ")
    if row.get("status") not in ("done", "failed"):
        return None
    if (row.get("status") != "done" or type(row.get("exit_code")) is not int or row["exit_code"] != 0
            or row.get("node") != NODE or row.get("exit_status_path") != EXIT_PATH
            or row.get("exit_status_token") != EXIT_TOKEN or row.get("log_path") != LOG_PATH):
        raise RuntimeError("fixed original guidance terminal status/node/token differs")
    return item


def expected_complete(config):
    worker = control.worker
    return dict(schema=worker.NAME, state="EPA_L1_COMPLETE_RANKING_AND_TRAIN_ONLY_GUIDANCE_PUBLISHED_ONLY",
        case=worker.CASE, scale_id=worker.SCALE, view="full_training", graph_task="t26934", boundary_task="t26116",
        N=76, K_op=63, scheduler_task_id=TASK_ID, node=NODE, uid=1004, gid=1008,
        source_definition=config["source_definition"], existing_math_source=config["original_math"],
        artifacts={"ranking.npy": dict(shape=[76], dtype="int64"), "ranked_node_ids.npy": dict(shape=[76], dtype="<U11")},
        runtime=dict(python="3.10.14", numpy="2.1.3"), full_ranking_computations=1,
        ranking_rebuilt_for_verification=False, new_hashes_computed=False, old_public_core_modified=False,
        graph_refit=False, eigensolve_run=False, K_reselected=False, analysis_center_recomputed=False,
        original_numerical_acceptance_repeated=False, observations_or_held_or_future_arrays_read=False,
        matched_controls_or_stage2_run=False, sensor_quantity_or_service_requirement_selected=False,
        complete_stage1b_mechanism=False, scientific_acceptance=False)


def decode_complete(observed, item, wanted):
    fields = observed.get("original_exit", "").strip().split("\t")
    if (len(fields) != 3 or int(fields[0]) != 0 or fields[2] != EXIT_TOKEN
            or not math.isfinite(float(fields[1])) or float(fields[1]) <= 0
            or (observed.get("state"), observed.get("task_id"), observed.get("node"), observed.get("uid"), observed.get("gid"),
                observed.get("original_exit_code"), observed.get("original_exit_token_matches"), observed.get("array_bodies_read")) !=
                ("EPA_GUIDANCE_SMALL_COMPLETE_CAPTURED_ONLY", TASK_ID, NODE, 1004, 1008, 0, True, False)
            or observed.get("remote_path") != item["output"] + "/complete.json"):
        raise RuntimeError("fixed original guidance raw exit/token/path/scope differs")
    body = base64.b64decode(observed["data_base64"], validate=True)
    if len(body) != observed.get("bytes") or not 0 < len(body) <= SUMMARY_BOUND:
        raise RuntimeError("fixed original guidance small complete bytes differ")
    value = json.loads(body)
    if any(type(value.get(key)) is not type(expected) or value[key] != expected for key, expected in wanted.items()):
        raise RuntimeError("new guidance embedded source/axis/math/runtime/scope differs")
    joined = value.get("guidance_summary", {})
    expected_join = dict(original_axis_join=True, original_analysis_center_loaded=True,
        fitted_parameter_names=["center", "scale"], graph_signal_guidance_loaded=True,
        sample_lmmse_guidance_loaded=True, low_frequency_basis_shape=[76, 63], operator_shape=[76, 76],
        physical_id_dtype="<U11", row_index_dtype="int64", ranked_id_join=True)
    ranking = value.get("ranking_summary", {})
    if (any(type(joined.get(key)) is not type(expected) or joined[key] != expected for key, expected in expected_join.items())
            or type(joined.get("operator_nnz")) is not int or joined["operator_nnz"] <= 0
            or (ranking.get("N"), ranking.get("K_op"), ranking.get("deployable_capacity")) != (76, 63, 76)
            or ranking.get("complete_permutation") is not True or ranking.get("full_column_rank_at_K_op") is not True
            or value.get("start_resources", {}).get("virtual_limit_bytes") != 4294967296
            or not isinstance(value.get("original_operator_identity"), str) or not value["original_operator_identity"]):
        raise RuntimeError("new guidance original joined-axis/ranking/resource summary incomplete")
    return body, value


def execute():
    if Path.cwd().resolve() != control.LOCAL.resolve() or DESTINATION.exists() or Path(str(BASE) + ".intent.json").exists():
        raise RuntimeError("canonical cwd and unused fixed guidance terminal collector required")
    prepared = read_record(Path(str(control.BASE) + ".prepared.json").relative_to(control.LOCAL))
    receipt = read_record(Path(str(control.BASE) + ".submission_receipt.json").relative_to(control.LOCAL))
    reviewed, config = read_record(SUBMISSION_REVIEW), read_record(control.CONFIG.relative_to(control.LOCAL))
    item = bind_task(prepared, receipt, reviewed, control.records.exact_queue_records([TASK_ID])[TASK_ID], config)
    if item is None:
        return dict(state=WAIT, task_id=TASK_ID, remote_requests=0, scientific_acceptance=False)
    wanted = expected_complete(config)
    save("intent", dict(state="CONSUMED_BEFORE_ONE_FIXED_T26964_SMALL_ORIGINAL_REQUEST", task_id=TASK_ID, node=NODE,
        original_exit_path=EXIT_PATH, original_exit_token=EXIT_TOKEN, output=item["output"], expected=wanted,
        maximum_original_exit_bytes=4096, maximum_complete_bytes=SUMMARY_BOUND, maximum_failure_log_bytes=4096,
        guidance_json_read=False, array_bodies_read=False, scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with control.access.KeyObservationSession(keys) as session:
        command = control.access.transport.python_command(SOURCE, NODE, TASK_ID, EXIT_PATH, EXIT_TOKEN, LOG_PATH,
            item["output"], "0", json.dumps(wanted, sort_keys=True), environment={"PYTHONDONTWRITEBYTECODE": "1"})
        reply = session.node(NODE, command, timeout=35)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > RESULT_BOUND:
            raise RuntimeError("fixed guidance selected request incomplete; no later request/replay")
        body, value = decode_complete(json.loads(reply.stdout), item, wanted)
    DESTINATION.mkdir()
    path = DESTINATION / "complete.json"
    with path.open("xb") as stream:
        stream.write(body)
    if path.read_bytes() != body:
        raise RuntimeError("first guidance small original copy differs; no replay")
    return dict(state="T26964_ORIGINAL_FIRST_COPIED_PENDING_MAIN_AND_INDEPENDENT_ACCEPTANCE", task_id=TASK_ID, node=NODE,
        original=str(path.relative_to(control.LOCAL)).replace("\\", "/"), original_files=1, original_bytes=len(body),
        original_exit_code=0, original_exit_token_matches=True, first_copy_bytes_compared=True,
        N=value["N"], K_op=value["K_op"], full_ranking_computations=value["full_ranking_computations"],
        guidance_json_read=False, array_bodies_read=False, scientific_acceptance=False,
        complete_stage1b_mechanism=False, stage2_or_sensor_quantity_accepted=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="FIXED_T26964_COLLECTOR_PREPARED_ONLY", task_id=TASK_ID, remote_requests=0)))
        return 0
    code = 2
    try:
        report = execute()
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_T26964_ORIGINAL_NO_LATER_REMOTE_OR_REPLAY", task_id=TASK_ID,
            error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False)
    finally:
        for name in control.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report.get("state") != WAIT:
        save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
