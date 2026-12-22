"""One metadata observation per original stale launch. Never a queue repair or result collector."""
import json
import os
from pathlib import Path
import sys
import time

import submit_sensing_epa1496_continuation_and_v3_training_once_20261213_r1 as control

BASE = "logs/sensing_five_stale_launches_20261213_r1"
LAUNCHES = "logs/sensing_t46039_t46043_launch_observation_20261213_1119_r1.json"
CASES = {"t46039":"epa1496", "t46040":"epa_88101_L1", "t46041":"epa_88101_L2",
         "t46042":"eea_germany_L0", "t46043":"webtris_m25_L0"}

# The worker's complete.json is stat-only. The raw exit stays on the node for
# the original collector; only its token match, code and time come back.
SOURCE = r"""
import json,math,os,pathlib,socket,sys
node,task,pid,exit_path,token,summary=sys.argv[1:]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('original node/account differs')
result=dict(node=node,task=task,reported_pid=int(pid),pid_path_present=os.path.isdir('/proc/'+pid),
            exit_code=None,exit_time=None,token_matches=None,summary_bytes=None)
try:
    with open(exit_path,'rb') as f:
        raw=f.read(4097)
except FileNotFoundError:
    raw=None
if raw is not None:
    if not 0<len(raw)<=4096:
        raise RuntimeError('original exit size differs')
    code,when,identity=raw.decode().strip().split(chr(9))
    if identity!=token or not math.isfinite(float(when)) or float(when)<=0:
        raise RuntimeError('original launch or time differs')
    result.update(exit_code=int(code),exit_time=float(when),token_matches=True)
try:
    result['summary_bytes']=pathlib.Path(summary).stat().st_size
except FileNotFoundError:
    pass
print(json.dumps(result,allow_nan=False))
"""


def pending(obs, row, receipt, item, now):
    task, node = obs["id"], obs["node"]
    if control.prior.retained.terminal_row(row):
        return False  # use the normal collector
    if row.get("status") != "running" or now - row["started_at"] < 3600:
        return False
    control.check_row(row, item, task, collection=True)
    if (receipt != dict(item,state=control.SUBMITTED, task_id=task, result_sync=False, scientific_acceptance=False)
            or row["node"] != node or row["dispatch_attempt_count"] != 1
            or len(obs["pids"]) != 1 or row["remote_pids"] != obs["pids"]
            or row.get("exit_code") is not None or row.get("finished_at") is not None
            or row.get("backend_finished_at") is not None or not row.get("exit_status_token")
            or not row["exit_status_path"].startswith("/tmp/scheduleurm_exit_"+task+"_")
            or item["output"]+"/complete.json" != obs["complete_path"]):
        raise RuntimeError("stale launch identity differs")
    return True


def observe():
    review = control.read(BASE+"_independent_review.json")
    if review.get("independent") != "PASS" or review.get("observer") != "scripts/revision/"+Path(__file__).name:
        raise RuntimeError("independent observation review required")
    observations = control.read(LAUNCHES)["tasks"]
    if [o["id"] for o in observations] != list(CASES):
        raise RuntimeError("five original identities required")
    records = control.records.exact_queue_records(list(CASES))
    targets = []
    for obs in observations:
        task = obs["id"]
        case = CASES[task]
        prefix = control.base(case)
        if Path(str(prefix)+".readback_intent.json").exists() or Path(str(prefix)+".stale_intent.json").exists():
            continue
        item = control.descriptor(case, control.require_reviews(case), obs["node"])
        row = records[task]
        if pending(obs, row, control.read(str(prefix)+".receipt.json"), item, time.time()):
            targets.append((obs, case, row))
    if not targets:
        return []
    results = []
    with control.access.KeyObservationSession(control.protocol.keys()) as session:
        for obs, case, row in targets:
            task, node, pid = obs["id"], obs["node"], obs["pids"][0]
            command = control.access.transport.python_command(SOURCE, node, task, str(pid),
                row["exit_status_path"], row["exit_status_token"], obs["complete_path"], environment=control.ENV)
            control.save(case, "stale_intent", dict(task=task,node=node,pid=pid,read_only=True))
            reply = session.node(node,command,timeout=35)
            data = control.retain(case,"stale_metadata",reply,session.selected_gateway)
            if ((data["task"],data["node"],data["reported_pid"]) != (task,node,pid)
                    or (data["exit_code"] is not None and data["token_matches"] is not True)):
                raise RuntimeError("stale launch evidence incomplete")
            results.append(data)
    return results


if __name__ == "__main__":
    try:
        if len(sys.argv)!=1 or Path.cwd().resolve()!=control.LOCAL.resolve():
            raise RuntimeError("canonical project only; no arguments")
        print(json.dumps(dict(state="METADATA_ONLY_NOT_ACCEPTANCE", observations=observe())))
    finally:
        for name in control.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name,None)
