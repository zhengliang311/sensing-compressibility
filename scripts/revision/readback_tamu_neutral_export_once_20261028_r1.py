"""First small original of the two-case lossless export, never cache bodies."""
import base64
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_tamu_neutral_export_once_20261028_r1 as control
import tamu_l5_neutral_loader_20261028_r1 as loader

BASE = control.LOCAL / "logs/tamu_neutral_export_readback_20261028_r1"
DESTINATION = control.LOCAL / "logs/tamu_neutral_export_originals_20261028_r1"
SOURCE = r'''
import base64,json,math,os,pathlib,socket,sys
node,task,exit_path,token,log_path,output,cached_exit=sys.argv[1:8];wanted=json.loads(sys.argv[8])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new neutral-result node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('new neutral original exit absent/oversized')
parts=raw.decode().strip().split(chr(9))
if len(parts)!=3 or parts[2]!=token or not math.isfinite(float(parts[1])) or float(parts[1])<=0:raise RuntimeError('new neutral original token/time differs')
code=int(parts[0])
if code!=int(cached_exit):raise RuntimeError('new neutral cached/original exit differs')
report=dict(task_id=task,node=node,uid=1004,gid=1008,original_exit=raw.decode(),original_exit_code=code,original_exit_token_matches=True,cache_or_neutral_array_bodies_read=False)
if code:
 with pathlib.Path(log_path).open('rb') as stream:
  stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));body=stream.read(4096)
 report.update(state='NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY',log_bytes=size,log_tail=body.decode('utf-8','replace'))
else:
 path=pathlib.Path(output)/'complete.json'
 with path.open('rb') as stream:body=stream.read(32769)
 if not 0<len(body)<=32768:raise RuntimeError('new neutral complete result absent/oversized')
 value=json.loads(body)
 if any(type(value.get(k)) is not type(v) or value[k]!=v for k,v in wanted.items()):raise RuntimeError('new neutral complete identity/scope differs')
 report.update(state='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY',remote_path=str(path),bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode())>65536:raise RuntimeError('new neutral response exceeds64KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def bind_task(prepared, receipt, task):
    item = control.description(); task_id = receipt.get("task_id", "")
    if (not re.fullmatch(r"t\d+", task_id) or prepared.get("state") != "TAMU_NEUTRAL_EXPORT_PREPARED_NOT_SUBMITTED"
            or prepared.get("task") != item or receipt != dict(item, state="TAMU_NEUTRAL_EXPORT_TASK_SUBMITTED_NOT_ACCEPTED", task_id=task_id, scientific_acceptance=False)):
        raise RuntimeError("exact new neutral preparation and sole actual receipt required")
    expected = dict(id=task_id, signature=control.SIGNATURE, cmd=item["command"], cwd=control.SNAPSHOT,
        cpu_cores=1, ram_mb=8192, allowed_nodes=["node002"], max_auto_retry=0)
    if any(task.get(key) != value for key, value in expected.items()): raise RuntimeError("new neutral task identity/resources differ")
    if task.get("status") not in ("done", "failed"): return None
    if task.get("node") != "node002" or type(task.get("exit_code")) is not int or any(
            not isinstance(task.get(key), str) or not task[key] for key in ("exit_status_path", "exit_status_token", "log_path")):
        raise RuntimeError("new neutral terminal node/exit/token/log required")
    return task


def expected_complete(task):
    worker = control.worker
    return dict(schema=control.NAME, state="TWO_TAMU_NEUTRAL_CACHES_LOSSLESS_AND_ORIGINAL_RUNTIME_CANDIDATE", task_id=task["id"],
        launch_token=task["exit_status_token"], node=task["node"], uid=1004, gid=1008, reader_prefix=worker.PREFIX.as_posix(),
        native_contract_task_id="t21139", neutral_schema=loader.SCHEMA, neutral_root=loader.NEUTRAL.as_posix(), cpu=1, virtual_limit_bytes=8589934592,
        source_cache_modified=False, original_numerical_environment_modified=False, numerical_analysis_or_fitting=False,
        scientific_pilots_released=False, scientific_acceptance=False, new_hashes=False, metadata_values_returned=False,
        native_pickle_load_count=2, native_roundtrip_load_count=2, original_runtime_consumer_count=2, neutral_materialization_performed=True)


def qualify_cases(value):
    cases = value.get("cases", [])
    if [row.get("key") for row in cases] != list(loader.CASES): raise RuntimeError("both exact neutral cases in original order required")
    comparison = dict(exact=True, primitive_arrays_compared=8, unique_csr_compared=16, csr_component_arrays_compared=48,
        dense_dtype_shape_layout_values_equal=True, physical_axis_dtype_order_names_values_equal=True,
        dates_dtype_unit_name_frequency_values_equal=True, scalar_meta_keys_types_values_equal=True,
        ordered_l5_components_equal=True, road_dist_alias_preserved=True, original_cache_members_preserved=True, metadata_values_returned=False)
    for row in cases:
        item = loader.CASES[row["key"]]
        expected = dict(source_cache=item["source_cache"], source_bytes=item["source_bytes"], N=item["N"], T=item["T"],
            neutral_directory=(loader.NEUTRAL / row["key"]).as_posix(), native_roundtrip=comparison)
        if any(row.get(key) != wanted for key, wanted in expected.items()): raise RuntimeError("new native lossless case comparison differs")
        consumer = row.get("original_runtime_consumer", {}); result = consumer.get("result", {})
        wanted = dict(state=loader.SOFTWARE_STATE, schema=loader.SCHEMA, case=row["key"], case_dir=row["neutral_directory"],
            complete_cache_contract_verified=True, pickle_read=False, scientific_execution=False, new_hashes=False,
            road_dist_same_object=True, native_array_files_loaded=8, unique_csr_files_loaded=16, metadata_values_returned=False,
            conversion_performed_by_consumer=False, numerical_analysis_or_fitting=False, scientific_acceptance=False)
        if (consumer.get("returncode") != 0 or consumer.get("stderr") != "" or any(result.get(key) != wanted for key, wanted in wanted.items())
                or any(result.get("runtime", {}).get(key) != wanted for key, wanted in loader.EXACT_CORE_RUNTIME.items())):
            raise RuntimeError("actual unchanged-runtime complete consumer differs")
        if result.get("dates", {}).get("dtype") != "datetime64[us]" or result.get("coords", {}).get("column_dtypes") != ["int64", "float64", "int64"]:
            raise RuntimeError("actual unchanged-runtime physical/time dtypes differ")
    return cases


def decode_complete(observed, task, wanted):
    if ((observed.get("state"), observed.get("task_id"), observed.get("node"), observed.get("original_exit_code"), observed.get("original_exit_token_matches")) != (
            "NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY", task["id"], task["node"], 0, True)
            or observed.get("remote_path") != control.OUTPUT + "/complete.json"):
        raise RuntimeError("new neutral original identity/path differs")
    body = base64.b64decode(observed["data_base64"], validate=True)
    if len(body) != observed.get("bytes") or not 0 < len(body) <= 32768: raise RuntimeError("new neutral original bytes differ")
    value = json.loads(body)
    if any(type(value.get(key)) is not type(expected) or value[key] != expected for key, expected in wanted.items()):
        raise RuntimeError("new neutral original embedded scope differs")
    qualify_cases(value); return body, value


def execute():
    if Path.cwd().resolve() != control.LOCAL.resolve() or DESTINATION.exists() or Path(str(BASE) + ".intent.json").exists():
        raise RuntimeError("canonical cwd and unused first neutral original required")
    control.definition(); prepared = control.load("prepared"); receipt = control.load("submission_receipt")
    task_id = receipt["task_id"]; task = bind_task(prepared, receipt, control.records.exact_queue_records([task_id])[task_id])
    if task is None: return dict(state="NEUTRAL_EXPORT_NOT_CACHED_TERMINAL_NO_SESSION", task_id=task_id)
    wanted = expected_complete(task)
    save("intent", dict(state="CONSUMED_BEFORE_ONE_NEUTRAL_EXPORT_SMALL_ORIGINAL_REQUEST", task={key: task[key] for key in (
        "id", "node", "exit_code", "exit_status_path", "exit_status_token", "log_path")}, expected=wanted,
        maximum_complete_bytes=32768, maximum_failure_log_bytes=4096, cache_or_neutral_array_bodies_read=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with control.access.shared.KeyObservationSession(keys) as session:
        command = control.access.python_command(SOURCE, task["node"], task_id, task["exit_status_path"], task["exit_status_token"],
            task["log_path"], control.OUTPUT, str(task["exit_code"]), json.dumps(wanted, sort_keys=True))
        reply = session.node(task["node"], command, timeout=35)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
            raise RuntimeError("selected neutral result incomplete; no later request/reconnect/replay")
        observed = json.loads(reply.stdout)
    if observed.get("state") == "NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY":
        if (observed.get("task_id"), observed.get("node"), observed.get("original_exit_code"), observed.get("original_exit_token_matches")) != (
                task_id, task["node"], task["exit_code"], True): raise RuntimeError("original neutral failure identity differs")
        return dict(state="HOLD_NEUTRAL_EXPORT_ORIGINAL_FAILURE_NO_LATER_ACTION_THIS_RUN", original_failure=observed, neutral_export_accepted=False)
    body, value = decode_complete(observed, task, wanted); DESTINATION.mkdir(); path = DESTINATION / "complete.json"
    with path.open("xb") as stream: stream.write(body)
    if path.read_bytes() != body: raise RuntimeError("first neutral original copy differs; no replay")
    return dict(state="NEUTRAL_EXPORT_ORIGINAL_PENDING_LOSSLESS_AND_RUNTIME_ACCEPTANCE", task_id=task_id, node=task["node"],
        original_exit_code=0, original_exit_token_matches=True, original=str(path.relative_to(control.LOCAL)).replace("\\", "/"),
        bytes=len(body), first_copy_bytes_compared=True, scientific_acceptance=False)


def main(argv=None):
    if (sys.argv[1:] if argv is None else argv) != ["--execute"]:
        print(json.dumps(dict(state="NEUTRAL_EXPORT_FIRST_SMALL_ORIGINAL_PREPARED_ONLY"))); return 0
    code = 2
    try: report = execute(); code = 0
    except Exception as exc: report = dict(state="HOLD_NEUTRAL_ORIGINAL_NO_LATER_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in control.access.shared.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get("state") != "NEUTRAL_EXPORT_NOT_CACHED_TERMINAL_NO_SESSION": save("disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
