"""First small native-cache metadata original, never the caches themselves."""
import base64
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_tamu_native_cache_contract_once_20261028_r1 as control
import readback_tamu_existing_reader_native_once_20261028_r1 as bounded

BASE = control.LOCAL / "logs/tamu_native_cache_contract_readback_20261028_r1"
DESTINATION = control.LOCAL / "logs/tamu_native_cache_contract_originals_20261028_r1"
# Pure bounded transport source only; no former consumer/identity is executed.
SOURCE = bounded.SOURCE


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def bind_task(prepared, receipt, task):
    item = control.description(); task_id = receipt.get("task_id", "")
    if (not re.fullmatch(r"t\d+", task_id) or prepared.get("state") != "TWO_NATIVE_CACHE_CONTRACT_PREPARED_NOT_SUBMITTED"
            or prepared.get("task") != item or receipt != dict(item, state="NATIVE_CACHE_CONTRACT_TASK_SUBMITTED_NOT_ACCEPTED", task_id=task_id, scientific_acceptance=False)):
        raise RuntimeError("exact two-cache preparation and sole actual receipt required")
    expected = dict(id=task_id, signature=control.SIGNATURE, cmd=item["command"], cwd=control.SNAPSHOT,
        cpu_cores=1, ram_mb=8192, allowed_nodes=["node002"], max_auto_retry=0)
    if any(task.get(key) != value for key, value in expected.items()): raise RuntimeError("actual cache-contract identity/resources differ")
    if task.get("status") not in ("done", "failed"): return None
    if task.get("node") != "node002" or type(task.get("exit_code")) is not int or any(
            not isinstance(task.get(key), str) or not task[key] for key in ("exit_status_path", "exit_status_token", "log_path")):
        raise RuntimeError("cache-contract terminal node/exit/token/log required")
    return task


def expected_complete(task):
    return dict(schema=control.NAME, state="TWO_ORIGINAL_CACHES_NATIVE_CONTRACT_CANDIDATE", task_id=task["id"],
        launch_token=task["exit_status_token"], node=task["node"], uid=1004, gid=1008, software_dependency_task_id="t21115",
        reader_prefix=control.worker.PREFIX.as_posix(), runtime=control.worker.VERSIONS, cpu=1, virtual_limit_bytes=8589934592,
        source_cache_modified=False, package_metadata_or_archives_read=False, compatibility_monkeypatch=False,
        conversion_performed=False, numerical_analysis_or_fitting=False, original_numerical_environment_modified=False,
        scientific_acceptance=False, scientific_pilots_released=False, new_hashes=False, native_load_count=2, metadata_values_returned=False)


def decode_complete(observed, task, wanted):
    if ((observed.get("state"), observed.get("task_id"), observed.get("node"), observed.get("original_exit_code"), observed.get("original_exit_token_matches")) != (
            "NEW_READER_CHECK_SMALL_COMPLETE_CAPTURED_ONLY", task["id"], task["node"], 0, True)
            or observed.get("remote_path") != control.OUTPUT + "/complete.json"):
        raise RuntimeError("cache-contract original identity/path differs")
    body = base64.b64decode(observed["data_base64"], validate=True)
    if len(body) != observed.get("bytes") or not 0 < len(body) <= 16384: raise RuntimeError("cache-contract original bytes differ")
    value = json.loads(body)
    if any(type(value.get(key)) is not type(expected) or value[key] != expected for key, expected in wanted.items()):
        raise RuntimeError("cache-contract original embedded scope differs")
    reports = value.get("cases", [])
    if [row.get("case") for row in reports] != [row["key"] for row in control.worker.CASES]:
        raise RuntimeError("exact two-cache native results in original order required")
    for result, item in zip(reports, control.worker.CASES):
        expected = dict(source_cache=item["cache"], observed_cache_bytes=item["bytes"], native_full_cache_load_completed=True,
            meta_values_compared=False, cache_coerced_or_modified=False, raw_numeric_values_scanned=False,
            axis_values_or_meta_values_returned=False, conversion_or_math_performed=False)
        if any(result.get(key) != expected for key, expected in expected.items()): raise RuntimeError("native-cache metadata case/scope differs")
        if result.get("dense", {}).get("X", {}).get("shape") != [item["T"], item["N"]]: raise RuntimeError("native-cache signal axes differ")
    return body, value


def execute():
    if Path.cwd().resolve() != control.LOCAL.resolve() or DESTINATION.exists() or Path(str(BASE) + ".intent.json").exists():
        raise RuntimeError("canonical cwd and unused first cache-contract result required")
    control.definition(); prepared = control.load("prepared"); receipt = control.load("submission_receipt")
    task_id = receipt["task_id"]; task = bind_task(prepared, receipt, control.records.exact_queue_records([task_id])[task_id])
    if task is None: return dict(state="NATIVE_CACHE_CONTRACT_NOT_CACHED_TERMINAL_NO_SESSION", task_id=task_id)
    wanted = expected_complete(task)
    fields = ("id", "node", "exit_code", "exit_status_path", "exit_status_token", "log_path")
    save("intent", dict(state="CONSUMED_BEFORE_ONE_NATIVE_CACHE_METADATA_ORIGINAL_REQUEST", task={key: task[key] for key in fields},
        expected=wanted, maximum_complete_bytes=16384, maximum_failure_log_bytes=4096, cache_bodies_read=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with control.access.shared.KeyObservationSession(keys) as session:
        command = control.access.python_command(SOURCE, task["node"], task_id, task["exit_status_path"], task["exit_status_token"],
            task["log_path"], control.OUTPUT, str(task["exit_code"]), json.dumps(wanted, sort_keys=True))
        reply = session.node(task["node"], command, timeout=35)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:
            raise RuntimeError("selected native-cache result incomplete; no later request/reconnect/replay")
        observed = json.loads(reply.stdout)
    if observed.get("state") == "NEW_READER_CHECK_ORIGINAL_FAILURE_LOG_ONLY":
        if (observed.get("task_id"), observed.get("node"), observed.get("original_exit_code"), observed.get("original_exit_token_matches")) != (
                task_id, task["node"], task["exit_code"], True): raise RuntimeError("original native-cache failure identity differs")
        return dict(state="HOLD_NATIVE_CACHE_ORIGINAL_FAILURE_NO_LATER_ACTION_THIS_RUN", original_failure=observed, native_cache_accepted=False)
    body, value = decode_complete(observed, task, wanted); DESTINATION.mkdir(); path = DESTINATION / "complete.json"
    with path.open("xb") as stream: stream.write(body)
    if path.read_bytes() != body: raise RuntimeError("first native-cache original copy differs; no replay")
    return dict(state="NATIVE_CACHE_ORIGINAL_PENDING_COMPATIBILITY_ACCEPTANCE", task_id=task_id, node=task["node"],
        original_exit_code=0, original_exit_token_matches=True, original=str(path.relative_to(control.LOCAL)).replace("\\", "/"),
        bytes=len(body), first_copy_bytes_compared=True, conversion_performed=False, scientific_acceptance=False)


def main(argv=None):
    if (sys.argv[1:] if argv is None else argv) != ["--execute"]:
        print(json.dumps(dict(state="NATIVE_CACHE_FIRST_METADATA_ORIGINAL_PREPARED_ONLY"))); return 0
    code = 2
    try: report = execute(); code = 0
    except Exception as exc: report = dict(state="HOLD_NATIVE_CACHE_ORIGINAL_NO_LATER_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in control.access.shared.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get("state") != "NATIVE_CACHE_CONTRACT_NOT_CACHED_TERMINAL_NO_SESSION": save("disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
