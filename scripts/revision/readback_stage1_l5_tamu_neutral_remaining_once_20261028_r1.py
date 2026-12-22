"""One fixed remaining natural L5 shard's first small original, asynchronously."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_l5_tamu_neutral_remaining_once_20261028_r1 as control
from readback_stage1_l5_tamu_neutral_pilots_once_20261028_r1 import SOURCE as PILOT_SOURCE

BASE = control.LOCAL / "logs/stage1_l5_tamu_neutral_remaining_readback_20261028_r1"
DESTINATION = control.LOCAL / "logs/stage1_l5_tamu_neutral_remaining_originals_20261028_r1"
CASES = tuple(control.worker.GROUPS)
SOURCE = PILOT_SOURCE.replace("NEUTRAL_L5_PILOT_ORIGINAL_FAILURE_LOG_ONLY", "NATURAL_L5_SHARD_ORIGINAL_FAILURE_LOG_ONLY").replace(
    "NEUTRAL_L5_PILOT_SMALL_COMPLETE_CAPTURED_ONLY", "NATURAL_L5_SHARD_SMALL_COMPLETE_CAPTURED_ONLY")


def save(case, key, label, value):
    with Path(str(BASE) + "." + case + "." + key + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def bind_task(c, key, prepared, manifest, receipt, task):
    case = c["case"]; frozen = control.worker.coordinates(case); targets = manifest.get("targets", []); items = prepared.get("tasks", [])
    if (c != control.context(case) or key not in [row["key"] for row in frozen] or manifest.get("schema") != control.NAME
            or manifest.get("case") != case or manifest.get("other_case_released_by_this_entry") is not False
            or [row.get("target") for row in targets] != frozen or prepared.get("state") != "CASE_REMAINING_L5_PREPARED_NOT_SUBMITTED"
            or prepared.get("case") != case or prepared.get("config") != manifest or len(items) != len(frozen)):
        raise RuntimeError("actual remaining own-case preparation/manifest and frozen natural key required")
    index = [row["key"] for row in frozen].index(key); row, item = targets[index], items[index]; nodes = item.get("allowed_nodes", [])
    if not nodes or any(node not in control.NODES for node in nodes) or item != control.task(c, row, nodes):
        raise RuntimeError("selected natural L5 command/output/resources differ")
    task_id = receipt.get("task_id", "")
    if (not re.fullmatch(r"t\d+", task_id) or receipt != dict(item, task_id=task_id,
            state="NEW_REMAINING_NATURAL_L5_SUBMITTED_NOT_ACCEPTED", scientific_acceptance=False)):
        raise RuntimeError("selected natural L5 shard requires its sole actual receipt")
    wanted = dict(id=task_id, signature=item["signature"], cmd=item["command"], cwd=control.ROOT,
        cpu_cores=2, ram_mb=8192, allowed_nodes=nodes, max_auto_retry=0)
    if any(task.get(name) != value for name, value in wanted.items()): raise RuntimeError("selected natural shard cached identity/resources differ")
    if task.get("status") not in ("done", "failed"): return None
    if (task.get("node") not in nodes or type(task.get("exit_code")) is not int or any(
            not isinstance(task.get(name), str) or not task[name] for name in ("exit_status_path", "exit_status_token", "log_path"))):
        raise RuntimeError("selected natural shard terminal actual node/exit/token/log required")
    return row, item, task


def expected_complete(row, manifest, task):
    target = row["target"]; item = manifest["cases"][target["case"]]
    return dict(schema=control.NAME, state="STATIC_L5_REMAINING_NATURAL_SHARD_CANDIDATE_PUBLISHED", target=target,
        scheduler_task_id=task["id"], node=task["node"], uid=1004, gid=1008, scope=manifest["scope"],
        original_failed_task_id=row["original_failed_task_id"], original_failed_output_preserved=row["original_output"],
        original_native_reader_output_preserved=row["native_reader_output"], source_cache=item["cache"],
        source_neutral_directory=item["neutral_directory"], accepted_neutral=manifest["accepted_neutral"], accepted_pilot=manifest["accepted_pilot"],
        original_scientific_adapter=(control.worker.ORIGINAL / "stage1_l5_missing_three_scales_20261020_r2.py").as_posix(),
        baseline_reference=(control.worker.ORIGINAL / item["snapshot_baseline"]).as_posix(), N=item["N"], T=item["T"],
        subset_size=len(target["subset"].split("+")), n_modes_max=item["n_modes_max"], decomposition_count=1, epsilon_decompositions_shared=True,
        neutral_complete_load=True, original_pickle_read=False, pilot_recomputed=False, graph_refit=False, static_baseline_recomputed=False,
        new_hashes_computed=False, arrays_published=False, stage1b_or_stage2_science=False, source_cache_modified=False,
        neutral_source_modified=False, shared_environment_upgrade=False, other_case_released_by_this_entry=False,
        scientific_acceptance=False, global_count_promotion=False)


def decode_complete(observed, task, item, wanted):
    if ((observed.get("state"), observed.get("task_id"), observed.get("node"), observed.get("original_exit_code"), observed.get("original_exit_token_matches")) != (
            "NATURAL_L5_SHARD_SMALL_COMPLETE_CAPTURED_ONLY", task["id"], task["node"], 0, True)
            or observed.get("remote_path") != item["output"] + "/complete.json"):
        raise RuntimeError("new natural L5 shard original identity/path differs")
    body = base64.b64decode(observed["data_base64"], validate=True)
    if len(body) != observed.get("bytes") or not 0 < len(body) <= 32768: raise RuntimeError("new natural shard original byte count differs")
    value = json.loads(body)
    if any(type(value.get(name)) is not type(expected) or value[name] != expected for name, expected in wanted.items()):
        raise RuntimeError("new natural L5 shard complete scope/identity differs")
    return body, value


def collect_key(bound, manifest, session):
    row, item, task = bound; case, key = row["target"]["case"], row["target"]["key"]; wanted = expected_complete(row, manifest, task)
    command = control.access.python_command(SOURCE, task["node"], task["id"], task["exit_status_path"], task["exit_status_token"],
        task["log_path"], item["output"], str(task["exit_code"]), json.dumps(wanted, sort_keys=True))
    reply = session.node(task["node"], command, timeout=35)
    save(case, key, "result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("selected natural L5 original incomplete; no later request/reconnect/replay")
    observed = json.loads(reply.stdout)
    if observed.get("state") == "NATURAL_L5_SHARD_ORIGINAL_FAILURE_LOG_ONLY":
        if (observed.get("task_id"), observed.get("node"), observed.get("original_exit_code"), observed.get("original_exit_token_matches")) != (
                task["id"], task["node"], task["exit_code"], True) or not task["exit_code"]:
            raise RuntimeError("new natural shard original failure identity differs")
        save(case, key, "original_failure", observed)
        return dict(state="HOLD_NATURAL_L5_ORIGINAL_FAILURE_NO_LATER_ACTION_THIS_RUN", case=case, key=key,
            original_failure=observed, scientific_acceptance=False, global_count_promotion=False)
    body, value = decode_complete(observed, task, item, wanted); path = DESTINATION / (key + ".complete.json")
    with path.open("xb") as stream: stream.write(body)
    if path.read_bytes() != body: raise RuntimeError("first natural L5 original byte comparison differs; no replay")
    return dict(state="NATURAL_L5_SHARD_ORIGINAL_CAPTURED_PENDING_SCIENTIFIC_ACCEPTANCE", case=case, key=key,
        task_id=task["id"], node=task["node"], original_exit_code=0, original_exit_token_matches=True,
        original=str(path.relative_to(control.LOCAL)).replace("\\", "/"), bytes=len(body), first_copy_bytes_compared=True,
        scientific_acceptance=False, global_count_promotion=False)


def execute(case, key):
    if (Path.cwd().resolve() != control.LOCAL.resolve() or (DESTINATION / (key + ".complete.json")).exists()
            or Path(str(BASE) + "." + case + "." + key + ".intent.json").exists()):
        raise RuntimeError("canonical cwd and unused selected natural-shard original required")
    c = control.context(case); prepared = control.load(c, "prepared"); manifest = control.load(c, "manifest")
    receipt = control.load(c, "submission_" + key + "_receipt"); task_id = receipt["task_id"]
    bound = bind_task(c, key, prepared, manifest, receipt, control.records.exact_queue_records([task_id])[task_id])
    if bound is None: return dict(state="NATURAL_L5_SHARD_NOT_CACHED_TERMINAL_NO_SESSION", case=case, key=key, task_id=task_id)
    task = bound[2]
    save(case, key, "intent", dict(state="CONSUMED_BEFORE_SELECTED_NATURAL_L5_SHARD_FIRST_ORIGINAL", task={name: task[name] for name in (
        "id", "node", "exit_code", "exit_status_path", "exit_status_token", "log_path")},
        maximum_complete_bytes=32768, maximum_failure_log_bytes=4096, cache_or_neutral_array_bodies_read=False))
    DESTINATION.mkdir(exist_ok=True)
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with control.access.shared.KeyObservationSession(keys) as session: return collect_key(bound, manifest, session)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--case", required=True, choices=CASES)
    parser.add_argument("--key", required=True); parser.add_argument("--execute", action="store_true"); args = parser.parse_args(argv)
    if args.key not in [row["key"] for row in control.worker.coordinates(args.case)]: parser.error("--key must be a frozen natural coordinate of --case")
    if not args.execute:
        print(json.dumps(dict(state="NATURAL_L5_SHARD_FIRST_SMALL_ORIGINAL_PREPARED_ONLY", case=args.case, key=args.key))); return 0
    code = 2
    try: report = execute(args.case, args.key); code = 0
    except Exception as exc: report = dict(state="HOLD_NATURAL_L5_ORIGINAL_NO_LATER_ACTION_OR_REPLAY", case=args.case, key=args.key, error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in control.access.shared.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get("state") != "NATURAL_L5_SHARD_NOT_CACHED_TERMINAL_NO_SESSION": save(args.case, args.key, "disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
