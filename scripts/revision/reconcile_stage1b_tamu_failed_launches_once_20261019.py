"""Reconcile the fifteen failed row identities against their actual launch receipts.

Only fixed small exit/launch/publication records are read. Original outputs and
the scheduler queue are never modified. A missing exit is not a failed science
result and does not authorize a new launch.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as dispatch

BASE = dispatch.LOCAL / "logs/stage1b_tamu_failed_launches_reconciliation_20261019_r1"
WATCHER = dispatch.STATE / "logs/watcher.log"
FAILED = ("t9941", "t9942", "t9949", "t9989", "t10047", "t10048", "t10085", "t10087",
          "t10102", "t10122", "t10135", "t10181", "t10234", "t10244", "t10246")
SETTLED_CURRENT = {
    "t9941": ("node006", "1792389561212517600:45292:31224"),
    "t9942": ("node006", "1792389561218197900:45292:31224"),
    "t9989": ("node004", "1792389561313388000:45292:31224"),
    "t10048": ("node001", "1792389789263855000:45292:31224"),
    "t10085": ("node006", "1792389789337121700:45292:31224"),
}
FITTING_ROWS = dict(train_janfeb_hold_marapr=1440, train_janapr_hold_mayjun=2904, full_training=4368)

SOURCE = r'''
import json,os,pathlib,socket,sys
node,root=sys.argv[1:3];items=json.loads(sys.argv[3]);root=pathlib.Path(root)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('TAMU failed-launch reconciliation host/account differs')
def small(path,limit):
    try:
        with pathlib.Path(path).open('rb') as stream:body=stream.read(limit+1)
    except FileNotFoundError:return None
    if len(body)>limit:raise RuntimeError('fixed small TAMU launch record exceeds bound')
    return body.decode('utf-8')
observed=[]
for item in items:
    if item['node']!=node or not item['exit_status_path'].startswith('/tmp/scheduleurm_exit_'+item['task_id']+'_'):
        raise RuntimeError('exact TAMU recorded launch path differs')
    # Exit and launch precede any scientific publication read.
    exit_text=small(item['exit_status_path'],4096)
    launch_text=small(item['exit_status_path']+'.launch',4096)
    record=dict(item,exit_text=exit_text,launch_text=launch_text,original_exit_code=None,
        original_exit_token_matches=False,process_observation=None,complete=None,payload_metadata=None)
    if exit_text is not None:
        fields=exit_text.strip().split('\t')
        if len(fields)!=3 or fields[2]!=item['exit_status_token']:
            raise RuntimeError('actual TAMU original exit token differs')
        record.update(original_exit_code=int(fields[0]),original_finished_epoch=float(fields[1]),
                      original_exit_token_matches=True)
    elif launch_text:
        fields=dict(line.split('=',1) for line in launch_text.splitlines() if '=' in line)
        pid=fields.get('PID','');ticks=fields.get('START_TICKS')
        if not pid.isdigit():raise RuntimeError('actual TAMU launch receipt PID absent')
        raw=small('/proc/'+pid+'/stat',4096)
        if raw is None:record['process_observation']=dict(pid=int(pid),same_process_alive=False)
        else:
            parts=raw[raw.rfind(')')+2:].split();actual_ticks=parts[19]
            record['process_observation']=dict(pid=int(pid),state=parts[0],recorded_start_ticks=ticks,
                observed_start_ticks=actual_ticks,same_process_alive=None if ticks is None else ticks==actual_ticks)
    if record['original_exit_code']==0:
        directory=root/('data/stage1b_tamu_load_training_graph_rows_20261018_r1__'+item['view']+
            '__'+item['layer']+'__%04d_%04d'%(item['start'],item['start']+25))
        text=small(directory/'complete.json',8192)
        if text is not None:record['complete']=json.loads(text)
        payload=directory/'target_rows.npz'
        try:
            st=payload.stat();record['payload_metadata']=dict(path=str(payload),bytes=st.st_size,is_file=payload.is_file())
        except FileNotFoundError:pass
    observed.append(record)
report=dict(state='FIFTEEN_FAILED_ROW_ACTUAL_LAUNCH_RECORDS_ONLY',node=node,uid=1004,gid=1008,
    candidates=observed,arrays_read=False,scientific_acceptance=False,recovery_or_submission=False)
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode('utf-8'))>65536:raise RuntimeError('TAMU reconciliation node response exceeds64KiB')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def extract_command_identity(error, task_id):
    """Use recorded commands, never synthesize token-derived paths."""
    tokens = set(re.findall(r"SCHEDULEURM_LAUNCH_TOKEN=([0-9:]+)", error))
    paths = set(re.findall(r"/tmp/scheduleurm_exit_" + re.escape(task_id) + r"_[a-f0-9]+\.status", error))
    nodes = set(re.findall(r"/usr/bin/ssh (node\d+)", error))
    if not tokens and not paths and not nodes:
        return None  # A pre-command route error is not a scientific launch.
    if len(tokens) != 1 or len(paths) != 1 or len(nodes) != 1:
        raise RuntimeError("actual failed-launch event has ambiguous identity")
    return dict(node=nodes.pop(), exit_status_token=tokens.pop(), exit_status_path=paths.pop())


def exact_candidates():
    receipts = dispatch.load("row_receipts")
    prepared = dispatch.load("prepared_rows")
    tasks = dispatch.exact_queue_records([item["task_id"] for item in receipts])
    failed_ids = {task_id for task_id, task in tasks.items() if task.get("status") == "failed"}
    if failed_ids != set(FAILED) or len(receipts) != 270:
        raise RuntimeError("fifteen failed TAMU row identities changed; review actual state")
    selected, by_id = [], {}
    for receipt, description in zip(receipts, prepared["tasks"]):
        task_id = receipt["task_id"]
        if task_id not in failed_ids:
            continue
        if (any(receipt.get(key) != value for key, value in description.items())
                or (tasks[task_id].get("cmd"), tasks[task_id].get("signature"), tasks[task_id].get("cwd")) !=
                   (description["command"], description["signature"], dispatch.ROOT)):
            raise RuntimeError("failed TAMU original sole receipt/command differs")
        by_id[task_id] = dict(task_id=task_id, view=receipt["view"], layer=receipt["layer"], start=receipt["start"])
    for line_number, line in enumerate(WATCHER.open(encoding="utf-8"), 1):
        event = json.loads(line)
        payload = event.get("payload", {})
        task_id = payload.get("task_id")
        if task_id not in failed_ids or event.get("type") not in ("task_launch_retry", "task_failed"):
            continue
        identity = extract_command_identity(payload.get("error", ""), task_id)
        if identity:
            selected.append(dict(by_id[task_id], **identity, event_line=line_number, origin="actual_watcher_launch_command"))
    for task_id in FAILED:
        task = tasks[task_id]
        if task.get("exit_status_token"):
            candidate = dict(by_id[task_id], node=task["node"], exit_status_token=task["exit_status_token"],
                exit_status_path=task["exit_status_path"], origin="actual_current_queue_or_archive", event_line=None)
            if not any((item["task_id"], item["exit_status_token"]) == (task_id, candidate["exit_status_token"]) for item in selected):
                selected.append(candidate)
    if set(item["task_id"] for item in selected) != failed_ids:
        raise RuntimeError("a failed TAMU row lacks an actual recorded launch identity")
    if any(item["node"] not in dispatch.NODES for item in selected):
        raise RuntimeError("actual failed TAMU launch outside approved CPU nodes")
    identities = [(item["task_id"], item["exit_status_token"]) for item in selected]
    if len(identities) != len(set(identities)):
        raise RuntimeError("duplicate actual failed TAMU launch identity")
    # The previous first-copy capture already settled these five current exits.
    settled = json.loads((dispatch.LOCAL / "logs/stage1b_tamu_five_failed_rows_capture_20261019_r1.disposition.json").read_text())
    settled_rows = {item["task_id"]: item for item in settled["jobs"]}
    if set(settled_rows) != set(SETTLED_CURRENT) or any(item["original_exit_code"] != 1 or
            item["original_exit_token_matches"] is not True for item in settled_rows.values()):
        raise RuntimeError("settled original five current exits unavailable")
    if any((tasks[task_id].get("node"), tasks[task_id].get("exit_status_token")) != binding
           or settled_rows[task_id].get("node") != binding[0] for task_id, binding in SETTLED_CURRENT.items()):
        raise RuntimeError("settled five captured current launch identities changed")
    remote = [item for item in selected if not (item["task_id"] in SETTLED_CURRENT and
              item["exit_status_token"] == tasks[item["task_id"]].get("exit_status_token"))]
    return selected, remote


def reusable_publication(item):
    complete = item.get("complete") or {}
    expected = dict(schema=dispatch.SCHEMA, state="FINAL_ALL_PAIR_TARGET_ROWS_PUBLISHED_ONLY",
        view=item["view"], layer=item["layer"], target_start=item["start"], target_stop=item["start"] + 25,
        target_count=25, physical_node_count=1125, scheduler_task_id=item["task_id"], node=item["node"],
        uid=1004, gid=1008, source_unit="MW", fitting_rows=FITTING_ROWS[item["view"]],
        all_fitting_rows_used=True, all_feature_columns_in_original_order=True,
        no_pilot_or_discarded_calibration=True, global_symmetry_or_topk_applied=False,
        held_block_read=False, validation_or_future_read=False, weight_shape=[25, 1125])
    return (item.get("original_exit_code") == 0 and item.get("original_exit_token_matches") is True
        and all(complete.get(key) == value for key, value in expected.items())
        and (item.get("payload_metadata") or {}).get("is_file") is True
        and item["payload_metadata"]["bytes"] > 0
        and complete.get("payload") == item["payload_metadata"]["path"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args(argv)
    if Path.cwd().resolve() != dispatch.LOCAL.resolve():
        raise RuntimeError("canonical project cwd required")
    selected, remote = exact_candidates()
    if not args.execute:
        print(json.dumps(dict(state="LOCAL_ACTUAL_FAILED_LAUNCH_SCOPE_ONLY", candidates=selected,
            remote_candidate_count=len(remote), settled_current_exit_records_reused=5, remote_requests=0), sort_keys=True))
        return 0
    report, code = dict(state="FAILED_TAMU_LAUNCH_RECONCILIATION_PENDING", candidates=[], remote_requests=0), 2
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", candidates=selected, remote_candidates=remote,
        settled_current_exit_records_reused=5, maximum_requests=6, arrays_read=False))
    try:
        keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
        with dispatch.access.KeyObservationSession(keys) as session:
            for node in dispatch.NODES:
                items = [item for item in remote if item["node"] == node]
                if not items:
                    continue
                command = dispatch.access.transport.python_command(SOURCE, node, dispatch.ROOT,
                    json.dumps(items), environment={"PYTHONDONTWRITEBYTECODE": "1"})
                report["remote_requests"] += 1
                reply = session.node(node, command, timeout=45)
                save(node + "_result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                    stdout=reply.stdout, stderr=reply.stderr))
                if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 65536:
                    raise RuntimeError("failed TAMU launch capture incomplete; no later selected request")
                observed = json.loads(reply.stdout)
                if ((observed.get("state"), observed.get("node"), observed.get("uid"), observed.get("gid")) !=
                        ("FIFTEEN_FAILED_ROW_ACTUAL_LAUNCH_RECORDS_ONLY", node, 1004, 1008)
                        or len(observed.get("candidates", [])) != len(items)
                        or any(any(row.get(key) != value for key, value in source.items())
                               for row, source in zip(observed["candidates"], items))
                        or any(observed.get(name) is not False for name in
                               ("arrays_read", "scientific_acceptance", "recovery_or_submission"))):
                    raise RuntimeError("failed TAMU launch retained capture scope differs")
                report["candidates"].extend(observed["candidates"])
        reusable, unresolved = [], []
        for task_id in FAILED:
            rows = [item for item in report["candidates"] if item["task_id"] == task_id]
            good = [item for item in rows if reusable_publication(item)]
            if len(good) == 1 and all(item.get("original_exit_code") is not None for item in rows):
                item = good[0]
                reusable.append({key: item[key] for key in ("task_id", "view", "layer", "start", "node",
                    "exit_status_path", "exit_status_token", "original_exit_code", "original_exit_token_matches")})
            else:
                unresolved.append(dict(task_id=task_id, matching_exit_zero_publications=len(good),
                    unobserved_exit_candidates=sum(item.get("original_exit_code") is None for item in rows)))
        report.update(state="ACTUAL_FAILED_ROW_LAUNCH_RECORDS_RECONCILED_ONLY", reusable_rows=reusable,
            unresolved_rows=unresolved, settled_current_exit_records_reused=5, scientific_acceptance=False,
            arrays_read=False, recovery_or_submission=False)
        code = 0
    except Exception as exc:
        report.update(state="HOLD_FAILED_TAMU_RECONCILIATION_NO_LATER_REMOTE_ACTION_OR_REPLAY",
            error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
