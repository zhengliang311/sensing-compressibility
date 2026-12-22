"""Fixed six EPA held primary tasks; one necessary small terminal original per case."""
import argparse
import base64
import json
import math
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_epa_88101_six_held_once_20261102_r1 as control
from readback_tamu_neutral_export_once_20261028_r1 import SOURCE as PURE_SMALL_SOURCE

TASKS = {
    "L1__train2018_hold2019": ("t26968", "node003"),
    "L1__train2018_2019_hold2020": ("t26969", "node004"),
    "L1__train2018_2020_hold2021": ("t26970", "node005"),
    "L2__train2018_hold2019": ("t26971", "node006"),
    "L2__train2018_2019_hold2020": ("t26972", "node003"),
    "L2__train2018_2020_hold2021": ("t26973", "node004"),
}
BASE = control.LOCAL / "logs/stage1b_epa_88101_six_held_terminal_readback_20261102_r1"
DESTINATION = control.LOCAL / "logs/stage1b_epa_88101_six_held_terminal_originals_20261102_r1"
SUBMISSION_REVIEW = "logs/stage1b_epa_88101_six_held_actual_independent_qualification_20261102_r1.json"
SUMMARY_BOUND, RESULT_BOUND = 32768, 65536
WAIT = "EPA_HELD_FIXED_CASE_NOT_TERMINAL_NO_SESSION"
SOURCE = (PURE_SMALL_SOURCE.replace("NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY", "EPA_HELD_ORIGINAL_FAILURE_LOG_ONLY")
    .replace("NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY", "EPA_HELD_SMALL_COMPLETE_CAPTURED_ONLY")
    .replace("cache_or_neutral_array_bodies_read", "array_bodies_read"))


def save(case, label, value):
    with Path(str(BASE) + "." + case + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def read_record(path):
    return json.loads((control.LOCAL / path).read_text(encoding="utf-8"))


def bind_task(case, receipt, reviewed, row):
    task_id, node = TASKS[case]
    item = control.task(case, node)
    accepted = [value for value in reviewed.get("results", []) if value.get("case") == case]
    if (reviewed.get("state") != "INDEPENDENT_PASS_SIX_EPA_OWN_HELD_PRIMARY_TASKS_SUBMITTED_ONLY"
            or reviewed.get("independent") != "PASS" or reviewed.get("scientific_acceptance") is not False
            or len(accepted) != 1 or accepted[0].get("task_id") != task_id or accepted[0].get("allowed_node") != node
            or receipt != dict(item, state="EPA_OWN_HELD_SCORE_SUBMITTED_ONLY", task_id=task_id, scientific_acceptance=False)):
        raise RuntimeError("fixed own-held actual receipt/independent submission binding differs")
    wanted = dict(id=task_id, signature=item["signature"], cmd=item["command"], cwd=control.ROOT,
        cpu_cores=1, ram_mb=4096, allowed_nodes=[node], max_auto_retry=0)
    if any(row.get(key) != value for key, value in wanted.items()):
        raise RuntimeError("fixed own-held cached task/command/resources differ")
    if row.get("status") not in ("done", "failed"):
        return None
    if (row.get("status") != "done" or type(row.get("exit_code")) is not int or row["exit_code"] != 0
            or row.get("node") != node or not isinstance(row.get("exit_status_path"), str)
            or not row["exit_status_path"].startswith("/tmp/scheduleurm_exit_" + task_id + "_")
            or not row["exit_status_path"].endswith(".status")
            or not isinstance(row.get("exit_status_token"), str) or not row["exit_status_token"]
            or row.get("log_path") != "/tmp/sched_" + task_id + ".log"):
        raise RuntimeError("genuinely completed own-held task with original node/exit/token required")
    return item


def expected_complete(case):
    task_id, node = TASKS[case]
    worker = control.worker
    target = worker.specification(case)
    return dict(schema=worker.NAME, scientific_schema="stage1b_epa_fixed_basis_held_operational_20261017_r1",
        state="FIXED_BASIS_HELD_OPERATIONAL_INPUT_DIAGNOSTIC_PUBLISHED_ONLY", target=target,
        scheduler_task_id=task_id, node=node, uid=1004, gid=1008,
        original_scoring=worker.SCORING.as_posix(), original_fitting_graph_task=target["graph_task"],
        original_boundary_task=target["boundary_task"],
        input_paths={role: (Path(directory) / filename).as_posix()
            for role, (filename, directory, _, _) in worker.input_specs(case).items()},
        runtime=dict(python="3.10.14", numpy="2.1.3"), physical_nodes=target["N"],
        held_rows=target["held_rows"], fixed_K=target["K_op"], supplied_basis_columns=target["N"],
        prespecified_energy_target=0.95, centering="subtract_existing_fitted_analysis_center_z_only",
        denominator="full_held_operational_input_energy_not_energy_in_supplied_modes",
        mask_role="coverage_only_not_filled_values_as_truth",
        numerical_object="full_filled_held_operational_z_energy_after_saved_fitting_analysis_center",
        basis_refit=False, K_reselected=False, held_mean_reestimated=False,
        raw_latent_signal_energy_claimed=False, confidence_interval_or_random_control=False,
        complete_stage1b_mechanism=False, detector_quantity_or_service_performance=False,
        scoring_truth_or_reconstruction_error_claimed=False, graph_basis_or_ranking_recomputed=False,
        accepted_graph_revalidated=False, validation_or_future_read=False,
        original_cohorts_or_old_results_replaced=False, matched_controls_run=False, scientific_acceptance=False)


def decode_complete(case, observed, row, item, wanted):
    task_id, node = TASKS[case]
    fields = observed.get("original_exit", "").strip().split("\t")
    if (len(fields) != 3 or int(fields[0]) != 0 or fields[2] != row["exit_status_token"]
            or not math.isfinite(float(fields[1])) or float(fields[1]) <= 0
            or (observed.get("state"), observed.get("task_id"), observed.get("node"), observed.get("uid"), observed.get("gid"),
                observed.get("original_exit_code"), observed.get("original_exit_token_matches"), observed.get("array_bodies_read")) !=
                ("EPA_HELD_SMALL_COMPLETE_CAPTURED_ONLY", task_id, node, 1004, 1008, 0, True, False)
            or observed.get("remote_path") != item["output"] + "/complete.json"):
        raise RuntimeError("fixed own-held original raw exit/token/path/scope differs")
    body = base64.b64decode(observed["data_base64"], validate=True)
    if len(body) != observed.get("bytes") or not 0 < len(body) <= SUMMARY_BOUND:
        raise RuntimeError("own-held original small complete bytes differ")
    value = json.loads(body)
    if any(type(value.get(key)) is not type(expected) or value[key] != expected for key, expected in wanted.items()):
        raise RuntimeError("own-held original target/basis/K/center/denominator/source scope differs")
    target, coverage = wanted["target"], value.get("observed_coverage", {})
    if (coverage.get("count") != target["held_observed_count"] or coverage.get("possible") != target["N"] * target["held_rows"]
            or type(value.get("point_fraction_meets_energy_target")) is not bool
            or value.get("start_resources", {}).get("virtual_limit_bytes") != 4294967296
            or any(name not in value for name in ("held_operational_input_energy", "captured_operational_input_energy",
                "captured_fraction_at_fixed_K", "tail_fraction_at_fixed_K"))):
        raise RuntimeError("own-held full-grid coverage/outcome summary incomplete")
    # Retain the original quantitative outcome, favorable or adverse. Do not
    # recompute projections/ratios or require the point fraction to reach0.95.
    return body, value


def execute(case):
    task_id, node = TASKS[case]
    destination = DESTINATION / case
    if (Path.cwd().resolve() != control.LOCAL.resolve() or destination.exists()
            or any(Path(str(BASE) + "." + case + "." + label + ".json").exists() for label in ("intent", "disposition"))):
        raise RuntimeError("canonical cwd and unused fixed own-held case collector required")
    config = read_record(control.CONFIG.relative_to(control.LOCAL))
    if config != control.worker.binding_definition():
        raise RuntimeError("original fixed six own-held binding differs")
    receipt = read_record(Path(str(control.BASE) + "." + case + "_submission_receipt.json").relative_to(control.LOCAL))
    reviewed = read_record(SUBMISSION_REVIEW)
    row = control.records.exact_queue_records([task_id])[task_id]
    item = bind_task(case, receipt, reviewed, row)
    if item is None:
        return dict(state=WAIT, case=case, task_id=task_id, cached_status=row.get("status"), remote_requests=0, scientific_acceptance=False)
    wanted = expected_complete(case)
    save(case, "intent", dict(state="CONSUMED_BEFORE_ONE_FIXED_OWN_HELD_ORIGINAL_REQUEST", case=case, task_id=task_id,
        node=node, output=item["output"], original_exit_path=row["exit_status_path"], original_exit_token=row["exit_status_token"],
        expected=wanted, maximum_original_exit_bytes=4096, maximum_complete_bytes=SUMMARY_BOUND,
        maximum_failure_log_bytes=4096, arrays_read=False, scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with control.access.KeyObservationSession(keys) as session:
        command = control.access.transport.python_command(SOURCE, node, task_id, row["exit_status_path"], row["exit_status_token"],
            row["log_path"], item["output"], "0", json.dumps(wanted, sort_keys=True), environment={"PYTHONDONTWRITEBYTECODE": "1"})
        reply = session.node(node, command, timeout=35)
        save(case, "result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > RESULT_BOUND:
            raise RuntimeError("fixed own-held selected request incomplete; stop all later action/no replay")
        body, value = decode_complete(case, json.loads(reply.stdout), row, item, wanted)
    DESTINATION.mkdir(exist_ok=True)
    destination.mkdir()
    path = destination / "complete.json"
    with path.open("xb") as stream:
        stream.write(body)
    if path.read_bytes() != body:
        raise RuntimeError("first own-held original copy differs; no later action/replay")
    return dict(state="OWN_HELD_SMALL_ORIGINAL_FIRST_COPIED_PENDING_FOCUSED_INTERPRETATION", case=case,
        task_id=task_id, node=node, original=str(path.relative_to(control.LOCAL)).replace("\\", "/"),
        original_files=1, original_bytes=len(body), original_exit_code=0, original_exit_token_matches=True,
        first_copy_bytes_compared=True, original_point_fraction=value["captured_fraction_at_fixed_K"],
        original_point_fraction_meets_energy_target=value["point_fraction_meets_energy_target"],
        arrays_read=False, scientific_acceptance=False, matched_controls_run=False, complete_stage1b_mechanism=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=tuple(TASKS), required=True)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="FIXED_OWN_HELD_COLLECTOR_PREPARED_ONLY", case=args.case, remote_requests=0)))
        return 0
    code = 2
    try:
        report = execute(args.case)
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_OWN_HELD_ORIGINAL_NO_LATER_REMOTE_OR_REPLAY", case=args.case,
            task_id=TASKS[args.case][0], error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False)
    finally:
        for name in control.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report.get("state") != WAIT:
        save(args.case, "disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
