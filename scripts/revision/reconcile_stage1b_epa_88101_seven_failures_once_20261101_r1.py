"""Reconcile seven known EPA r1 failures once; never read boundary outputs."""
import argparse
import json
import math
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_epa_88101_boundaries_once_20261101_r1 as control

BASE = control.LOCAL / "logs/stage1b_epa_88101_seven_failures_reconciliation_20261101_r1"
TASKS = (
    ("L1__train2018_hold2019", "t26109"),
    ("L1__train2018_2019_hold2020", "t26110"),
    ("L1__train2018_2020_hold2021", "t26111"),
    ("L2__full_training", "t26112"),
    ("L2__train2018_hold2019", "t26113"),
    ("L2__train2018_2019_hold2020", "t26114"),
    ("L2__train2018_2020_hold2021", "t26115"),
)
ALL_TASKS = (("L1__full_training", "t26108"),) + TASKS
CLASSIFICATION = "SAME_PUREPOSIXPATH_MMAP_RESOLVE_INTERFACE_BUG"
SUCCESS = "SEVEN_ORIGINAL_FAILURES_RECONCILED_SAME_PATH_INTERFACE_BUG"
NO_SESSION = "SEVEN_PEERS_NOT_ALL_KNOWN_CACHED_FAILURE_NO_SESSION"
SOURCE = r'''
import json,math,os,pathlib,socket,sys
node,task,exit_path,token,log_path=sys.argv[1:6]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('EPA failure peer node/account differs')
exit_file=pathlib.Path(exit_path)
if not exit_file.is_file() or not 0<exit_file.stat().st_size<=4096:raise RuntimeError('EPA original exit absent or over4KiB')
text=exit_file.read_text();parts=text.strip().split('\t')
if len(parts)!=3 or parts[2]!=token or int(parts[0])!=1 or not math.isfinite(float(parts[1])) or float(parts[1])<=0:raise RuntimeError('EPA known failure original exit/token differs')
log=pathlib.Path(log_path)
if not log.is_file():raise RuntimeError('EPA original failure log absent')
size=log.stat().st_size
with log.open('rb') as stream:
    if size>4096:stream.seek(size-4096)
    body=stream.read(4097)
report=dict(state='EPA_BOUNDARY_KNOWN_FAILURE_EXIT_LOG_ONLY',task_id=task,node=node,uid=1004,gid=1008,
 original_exit=text,original_exit_code=1,original_exit_token_matches=True,log_path=log_path,log_bytes=size,
 log_tail=body.decode('utf-8',errors='replace'),complete_small_log=0<size<=4096 and len(body)==size,
 manifest_or_array_bodies_read=False,scientific_execution=False)
print(json.dumps(report,sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def bind_peers(prepared, receipts, rows):
    items = prepared.get("tasks", [])
    nodes = items[0].get("allowed_nodes", []) if len(items) == 8 else []
    if (prepared.get("state") != "EIGHT_BOUNDARIES_PREPARED_NOT_SUBMITTED"
            or prepared.get("source_binding") != control.definition()
            or not nodes or len(set(nodes)) != len(nodes) or any(node not in control.NODES for node in nodes)
            or items != [control.task(case, nodes) for case, _task in ALL_TASKS]
            or len(receipts) != 8 or set(rows) != {task for _case, task in TASKS}):
        raise RuntimeError("fixed original eight preparations/receipts and seven peer rows required")
    for (case, task_id), item, receipt in zip(ALL_TASKS, items, receipts):
        if receipt != dict(item, state="OWN_VIEW_BOUNDARY_SUBMITTED_NOT_ACCEPTED", task_id=task_id, scientific_acceptance=False):
            raise RuntimeError("original EPA r1 receipt differs; no replay")
    bound = []
    for (case, task_id), item in zip(TASKS, items[1:]):
        row = rows[task_id]
        expected = dict(id=task_id, signature=item["signature"], cmd=item["command"], cwd=control.ROOT,
            cpu_cores=1, ram_mb=4096, allowed_nodes=nodes, max_auto_retry=0)
        if any(row.get(key) != value for key, value in expected.items()):
            raise RuntimeError("EPA peer cached task identity/resources differ")
        if row.get("status") not in ("done", "failed"):
            return None
        if (row.get("status") != "failed" or type(row.get("exit_code")) is not int or row["exit_code"] != 1
                or row.get("node") not in nodes
                or any(not isinstance(row.get(key), str) or not row[key] for key in ("exit_status_path", "exit_status_token", "log_path"))):
            raise RuntimeError("only the seven fixed cached exit1 peers may be reconciled")
        bound.append((case, item, row))
    return bound


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 16384:
        raise RuntimeError("EPA selected peer request incomplete; no later request/reconnect/replay")
    return json.loads(reply.stdout)


def classify_failure(value, row, case):
    fields = value.get("original_exit", "").strip().split("\t")
    if (len(fields) != 3 or fields[2] != row["exit_status_token"] or int(fields[0]) != 1
            or not math.isfinite(float(fields[1])) or float(fields[1]) <= 0
            or (value.get("state"), value.get("task_id"), value.get("node"), value.get("uid"), value.get("gid"),
                value.get("original_exit_code"), value.get("original_exit_token_matches"), value.get("log_path"),
                value.get("manifest_or_array_bodies_read"), value.get("scientific_execution")) != (
                "EPA_BOUNDARY_KNOWN_FAILURE_EXIT_LOG_ONLY", row["id"], row["node"], 1004, 1008, 1, True, row["log_path"], False, False)):
        raise RuntimeError("EPA peer original exit/token/node/scope differs; stop")
    log = value.get("log_tail")
    size = value.get("log_bytes")
    if (value.get("complete_small_log") is not True or type(size) is not int or not 0 < size <= 4096
            or not isinstance(log, str) or len(log.encode()) != size):
        raise RuntimeError("EPA peer failure log is not small and complete; stop")
    expected_source = str(control.worker.SNAPSHOT / (control.NAME + ".py"))
    markers = ("Traceback (most recent call last):", expected_source, "in read_inputs",
        'values = np.load(SOURCE / "primary_stream_values.npy", mmap_mode="r", allow_pickle=False)',
        "numpy/_core/memmap.py", "self.filename = filename.resolve()",
        "AttributeError: 'PurePosixPath' object has no attribute 'resolve'")
    if (any(marker not in log for marker in markers)
            or not log.rstrip().endswith(markers[-1])):
        raise RuntimeError("EPA peer has a new unexpected original cause; stop without later request")
    path = Path(str(BASE) + "." + row["id"] + "_original_failure.json")
    return dict(task_id=row["id"], case=case, node=row["node"], original_exit_code=1,
        original_exit_token_matches=True, complete_small_log=True, log_bytes=size,
        classification=CLASSIFICATION, evidence=str(path.relative_to(control.LOCAL)).replace("\\", "/"))


def reconcile_bound(session, bound, results):
    for case, _item, row in bound:
        command = control.access.transport.python_command(SOURCE, row["node"], row["id"], row["exit_status_path"],
            row["exit_status_token"], row["log_path"], environment={"PYTHONDONTWRITEBYTECODE": "1"})
        value = retain(row["id"] + "_result", session.node(row["node"], command, timeout=35), session.selected_gateway)
        save(row["id"] + "_original_failure", value)
        results.append(classify_failure(value, row, case))


def execute():
    if (Path.cwd().resolve() != control.LOCAL.resolve() or Path(str(BASE) + ".intent.json").exists()
            or Path(str(BASE) + ".disposition.json").exists()):
        raise RuntimeError("canonical cwd and unused seven-peer reconciliation identity required")
    prepared = json.loads(Path(str(control.BASE) + ".prepared.json").read_text(encoding="utf-8"))
    receipts = json.loads(Path(str(control.BASE) + ".receipts.json").read_text(encoding="utf-8"))
    rows = control.records.exact_queue_records([task for _case, task in TASKS])
    bound = bind_peers(prepared, receipts, rows)
    if bound is None:
        return dict(state=NO_SESSION, remote_requests=0, scientific_acceptance=False)
    save("intent", dict(state="CONSUMED_BEFORE_SEVEN_FIXED_KNOWN_FAILURE_REQUESTS", task_ids=[task for _case, task in TASKS],
        excluded_already_reconciled_task="t26108", maximum_original_exit_bytes=4096,
        maximum_failure_log_bytes=4096, manifest_or_array_bodies_read=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    results = []
    try:
        with control.access.KeyObservationSession(keys) as session:
            reconcile_bound(session, bound, results)
        return dict(state=SUCCESS, results=results, remote_requests=len(results),
            all_selected_requests_returncode_zero_and_stderr_empty=True,
            zero_start_proved=False, zero_output_proved=False, scientific_acceptance=False,
            original_r1_source_and_outputs_preserved=True, reconciliation_scope="CONSUMED_AND_RETIRED")
    except Exception as exc:
        return dict(state="HOLD_SEVEN_PEER_RECONCILIATION_NO_LATER_REMOTE_OR_CLI_NO_REPLAY", results=results,
            error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state="SEVEN_KNOWN_FAILURES_RECONCILIATION_PREPARED_ONLY", remote_requests=0)))
        return 0
    try:
        report = execute()
    except Exception as exc:
        report = dict(state="HOLD_SEVEN_PEER_RECONCILIATION_NO_SESSION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False)
    finally:
        for name in control.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report["state"] != NO_SESSION:
        save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return 0 if report["state"] in (SUCCESS, NO_SESSION) else 2


if __name__ == "__main__":
    raise SystemExit(main())
