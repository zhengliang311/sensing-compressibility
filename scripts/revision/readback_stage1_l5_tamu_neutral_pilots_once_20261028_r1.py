"""First two original neutral L5 pilot scalar records; never arrays or validators."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_l5_tamu_neutral_pilots_once_20261028_r1 as control
from readback_tamu_neutral_export_once_20261028_r1 import SOURCE as EXPORT_SOURCE

BASE = control.LOCAL / "logs/stage1_l5_tamu_neutral_pilots_readback_20261028_r1"
DESTINATION = control.LOCAL / "logs/stage1_l5_tamu_neutral_pilots_originals_20261028_r1"
CASES = ("tamu_load", "tamu_v2k")
SOURCE = EXPORT_SOURCE.replace("NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY", "NEUTRAL_L5_PILOT_ORIGINAL_FAILURE_LOG_ONLY").replace(
    "NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY", "NEUTRAL_L5_PILOT_SMALL_COMPLETE_CAPTURED_ONLY")


def save(case, label, value):
    with Path(str(BASE) + "." + case + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def bind_task(case, prepared, manifest, receipt, task):
    items = prepared.get("tasks", []); pilots = manifest.get("pilots", [])
    if (prepared.get("state") != "TWO_NEUTRAL_L5_PILOTS_PREPARED_NOT_SUBMITTED" or prepared.get("config") != manifest
            or manifest.get("schema") != control.NAME or manifest.get("remaining21_released") is not False
            or len(items) != 2 or [row.get("target", {}).get("key") for row in pilots] != list(control.worker.PILOTS)
            or [row.get("target", {}).get("case") for row in pilots] != list(CASES) or case not in CASES):
        raise RuntimeError("new two-pilot actual preparation/manifest and fixed case order required")
    index = CASES.index(case); row, item = pilots[index], items[index]; nodes = item.get("allowed_nodes", [])
    if (not nodes or any(node not in control.NODES for node in nodes) or item != control.task(row, nodes)
            or item.get("output") != (control.worker.ROOT / "data" / (control.NAME + "__" + row["target"]["key"])).as_posix()):
        raise RuntimeError("new fixed L5-alone output/command/resources differ")
    task_id = receipt.get("task_id", "")
    if (not re.fullmatch(r"t\d+", task_id) or receipt != dict(item, task_id=task_id,
            state="NEW_NEUTRAL_L5_PILOT_SUBMITTED_NOT_ACCEPTED", scientific_acceptance=False)):
        raise RuntimeError("selected new pilot requires its sole actual receipt")
    wanted = dict(id=task_id, signature=item["signature"], cmd=item["command"], cwd=control.ROOT,
        cpu_cores=2, ram_mb=8192, allowed_nodes=nodes, max_auto_retry=0)
    if any(task.get(key) != value for key, value in wanted.items()): raise RuntimeError("new neutral pilot cached identity/resources differ")
    if task.get("status") not in ("done", "failed"): return None
    if (task.get("node") not in nodes or type(task.get("exit_code")) is not int or any(
            not isinstance(task.get(key), str) or not task[key] for key in ("exit_status_path", "exit_status_token", "log_path"))):
        raise RuntimeError("new pilot terminal actual node/exit/token/log required")
    return row, item, task


def expected_complete(row, manifest, task):
    item = manifest["cases"][row["target"]["case"]]
    return dict(schema=control.NAME, state="TAMU_NEUTRAL_L5_PILOT_CANDIDATE_PUBLISHED", target=row["target"],
        scheduler_task_id=task["id"], node=task["node"], uid=1004, gid=1008, scope=manifest["scope"],
        original_failed_task_id=row["original_failed_task_id"], original_failed_output_preserved=row["original_output"],
        original_native_reader_output_preserved=row["native_reader_output"], source_cache=item["cache"],
        source_neutral_directory=item["neutral_directory"], accepted_neutral=manifest["accepted_neutral"],
        original_scientific_adapter=(control.worker.ORIGINAL / "stage1_l5_missing_three_scales_20261020_r2.py").as_posix(),
        baseline_reference=(control.worker.ORIGINAL / item["snapshot_baseline"]).as_posix(), N=item["N"], T=item["T"],
        subset_size=1, n_modes_max=item["n_modes_max"], decomposition_count=1, epsilon_decompositions_shared=True,
        neutral_complete_load=True, original_pickle_read=False, graph_refit=False, static_baseline_recomputed=False,
        new_hashes_computed=False, arrays_published=False, stage1b_or_stage2_science=False, source_cache_modified=False,
        neutral_source_modified=False, shared_environment_upgrade=False, remaining21_released=False,
        scientific_acceptance=False, global_count_promotion=False)


def decode_complete(observed, task, item, wanted):
    if ((observed.get("state"), observed.get("task_id"), observed.get("node"), observed.get("original_exit_code"), observed.get("original_exit_token_matches")) != (
            "NEUTRAL_L5_PILOT_SMALL_COMPLETE_CAPTURED_ONLY", task["id"], task["node"], 0, True)
            or observed.get("remote_path") != item["output"] + "/complete.json"):
        raise RuntimeError("new L5 pilot original identity/path differs")
    body = base64.b64decode(observed["data_base64"], validate=True)
    if len(body) != observed.get("bytes") or not 0 < len(body) <= 32768: raise RuntimeError("new L5 pilot original byte count differs")
    value = json.loads(body)
    if any(type(value.get(key)) is not type(expected) or value[key] != expected for key, expected in wanted.items()):
        raise RuntimeError("new L5 pilot complete scope/identity differs")
    return body, value


def collect_case(bound, manifest, session):
    row, item, task = bound; case = row["target"]["case"]; wanted = expected_complete(row, manifest, task)
    command = control.access.python_command(SOURCE, task["node"], task["id"], task["exit_status_path"], task["exit_status_token"],
        task["log_path"], item["output"], str(task["exit_code"]), json.dumps(wanted, sort_keys=True))
    reply = session.node(task["node"], command, timeout=35)
    save(case, "result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("selected new L5 pilot original incomplete; no later request/reconnect/replay")
    observed = json.loads(reply.stdout)
    if observed.get("state") == "NEUTRAL_L5_PILOT_ORIGINAL_FAILURE_LOG_ONLY":
        if (observed.get("task_id"), observed.get("node"), observed.get("original_exit_code"), observed.get("original_exit_token_matches")) != (
                task["id"], task["node"], task["exit_code"], True) or not task["exit_code"]:
            raise RuntimeError("new pilot original failure identity differs")
        save(case, "original_failure", observed)
        return dict(state="HOLD_NEW_NEUTRAL_L5_PILOT_ORIGINAL_FAILURE_NO_LATER_ACTION_THIS_RUN", case=case,
            original_failure=observed, remaining21_released=False, scientific_acceptance=False)
    body, value = decode_complete(observed, task, item, wanted); path = DESTINATION / (case + ".complete.json")
    with path.open("xb") as stream: stream.write(body)
    if path.read_bytes() != body: raise RuntimeError("first new L5 pilot original byte comparison differs; no replay")
    return dict(state="NEUTRAL_L5_PILOT_ORIGINAL_CAPTURED_PENDING_SCIENTIFIC_ACCEPTANCE", case=case,
        task_id=task["id"], node=task["node"], original_exit_code=0, original_exit_token_matches=True,
        original=str(path.relative_to(control.LOCAL)).replace("\\", "/"), bytes=len(body), first_copy_bytes_compared=True,
        remaining21_released=False, scientific_acceptance=False)


def execute(case):
    if (Path.cwd().resolve() != control.LOCAL.resolve() or (DESTINATION / (case + ".complete.json")).exists()
            or Path(str(BASE) + "." + case + ".intent.json").exists()):
        raise RuntimeError("canonical cwd and unused selected-case first pilot original required")
    prepared = control.load("prepared"); manifest = control.load("manifest")
    receipt = control.load("submission_" + case + "_receipt"); task_id = receipt["task_id"]
    bound = bind_task(case, prepared, manifest, receipt, control.records.exact_queue_records([task_id])[task_id])
    if bound is None: return dict(state="NEUTRAL_L5_PILOT_NOT_CACHED_TERMINAL_NO_SESSION", case=case, task_id=task_id)
    task = bound[2]
    save(case, "intent", dict(state="CONSUMED_BEFORE_SELECTED_NEUTRAL_L5_PILOT_FIRST_ORIGINAL", task={key: task[key] for key in (
        "id", "node", "exit_code", "exit_status_path", "exit_status_token", "log_path")},
        maximum_complete_bytes=32768, maximum_failure_log_bytes=4096, cache_or_neutral_array_bodies_read=False))
    DESTINATION.mkdir(exist_ok=True)
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with control.access.shared.KeyObservationSession(keys) as session: return collect_case(bound, manifest, session)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--case", required=True, choices=CASES); parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="NEUTRAL_L5_PILOT_FIRST_SMALL_ORIGINAL_PREPARED_ONLY", case=args.case))); return 0
    code = 2
    try: report = execute(args.case); code = 0
    except Exception as exc: report = dict(state="HOLD_NEW_NEUTRAL_L5_PILOT_ORIGINAL_NO_LATER_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in control.access.shared.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get("state") != "NEUTRAL_L5_PILOT_NOT_CACHED_TERMINAL_NO_SESSION": save(args.case, "disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
