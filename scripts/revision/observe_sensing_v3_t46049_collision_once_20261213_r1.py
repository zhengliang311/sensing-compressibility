"""Read-only reconciliation of the EEA forecast directory collision, not a recovery."""
import json
import math
import os
from pathlib import Path
import re
import sys

import submit_sensing_v3_operational_folds_once_20261213_r1 as c

TASK, NODE = "t46049", "node002"
STAMP = "EEA.collision"
REVIEW = "logs/sensing_v3_t46049_collision_20261213_r1_independent_review.json"
HISTORY = "logs/sensing_parallel_progress_20261213_1149_r1.json"

SOURCE = r"""
import json,math,os,re,socket,sys
from pathlib import Path
current,token,out = sys.argv[1:]
if (socket.gethostname().split('.')[0],os.getuid(),os.getgid()) != ('node002',1004,1008):
    raise RuntimeError('wrong t46049 node or account')
paths = sorted(Path('/tmp').glob('scheduleurm_exit_t46049_*.status'))
if len(paths)>2:
    raise RuntimeError('unexpected number of t46049 status files')
statuses=[]
for path in paths:
    if not re.fullmatch('scheduleurm_exit_t46049_[0-9a-f]{24}[.]status',path.name) or path.stat().st_uid!=1004:
        raise RuntimeError('unexpected t46049 exit identity')
    with path.open('rb') as stream:
        body=stream.read(4097)
    if not 0<len(body)<=4096:
        raise RuntimeError('wrong t46049 exit size')
    code,when,identity=body.decode().strip().split(chr(9))
    latest=str(path)==current
    if not identity or latest!=(identity==token) or not math.isfinite(float(when)) or float(when)<=0:
        raise RuntimeError('inconsistent t46049 exit')
    statuses.append(dict(acknowledged=latest,code=int(code),time=float(when)))
def meta(path):
    try:
        s=path.stat()
    except FileNotFoundError:
        return None
    return dict(size=s.st_size,mtime=s.st_mtime,uid=s.st_uid)
print(json.dumps(dict(task='t46049',node='node002',statuses=statuses,
    directory=meta(Path(out)),forecast=meta(Path(out)/'forecast.json'),
    summary=meta(Path(out)/'complete.json')),allow_nan=False))
"""


def prepare(row, receipt, observed):
    item = c.descriptor("EEA", NODE)
    c.match(row,item,TASK)
    if (receipt != dict(item,state=c.original.SUBMITTED,task_id=TASK,result_sync=False,scientific_acceptance=False)
            or (row["node"],row["status"],row["exit_code"]) != (NODE,"failed",1)
            or (observed["id"],observed["node"],observed["status"],observed["exit_code"]) != (TASK,NODE,"failed",1)
            or any(row[k]!=observed[k] for k in ("remote_pids","started_at","finished_at"))
            or row["remote_pids"] != [77610] or row["log_path"]!="/tmp/sched_t46049.log"
            or not re.fullmatch(r"/tmp/scheduleurm_exit_t46049_[0-9a-f]{24}[.]status",row["exit_status_path"])
            or not row["exit_status_token"]):
        raise RuntimeError("t46049 collision launch differs")
    return item["output"]


def disposition(obs):
    if (obs["task"],obs["node"]) != (TASK,NODE):
        raise RuntimeError("wrong observation")
    known = [s for s in obs["statuses"] if s["acknowledged"]]
    if len(known)!=1 or known[0]["code"]!=1 or not math.isfinite(known[0]["time"]):
        raise RuntimeError("acknowledged failed exit not verified; retain and stop")
    return dict(task=TASK,node=NODE,acknowledged_exit=1,
                other_unbound_statuses=[s for s in obs["statuses"] if not s["acknowledged"]],
                directory=obs["directory"],forecast=obs["forecast"],summary=obs["summary"],
                state="HOLD_WRITER_ATTRIBUTION",scientific_acceptance=False)


def observe():
    review=c.read(REVIEW)
    if (review["independent"],review["observer"])!=("PASS","scripts/revision/"+Path(__file__).name):
        raise RuntimeError("collision scope needs independent review")
    if c.path(STAMP,"intent").exists() or c.path("EEA","readback_intent").exists():
        raise RuntimeError("observation or normal collection already attempted")
    latest=c.read(HISTORY)["v3_operational"]["later_local_queue"][-1]["rows"]
    row=c.records.exact_queue_records([TASK])[TASK]
    output=prepare(row,c.read(c.path("EEA","receipt")),latest)
    command=c.access.transport.python_command(SOURCE,row["exit_status_path"],row["exit_status_token"],
                                              output,environment=c.ENV)
    c.save(STAMP,"intent",dict(task=TASK,node=NODE,output=output,read_only=True))
    with c.access.KeyObservationSession(c.protocol.keys()) as session:
        reply=session.node(NODE,command,timeout=35)
        obs=c.retained(STAMP,"metadata",reply,session.selected_gateway)
    result=disposition(obs)
    c.save(STAMP,"disposition",result)
    return result


if __name__=="__main__":
    try:
        if len(sys.argv)!=1 or Path.cwd().resolve()!=c.LOCAL.resolve():
            raise RuntimeError("canonical project only; no arguments")
        print(json.dumps(observe()))
    finally:
        for name in c.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name,None)
