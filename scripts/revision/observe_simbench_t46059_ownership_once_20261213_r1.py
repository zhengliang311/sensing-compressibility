"""After the observed node001 timeout: identify prior writers, not a relaunch or result import."""
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import submit_stage2_training_controls_once_20261213_r1 as control


TASK, NODE, GROUP = "t46059","node001","placement"
WORKER = control.simbench
HISTORY = "logs/stage2_simbench_t46059_launch_uncertainty_20261213_1319_r1.json"
REVIEW = "logs/simbench_t46059_ownership_20261213_r1_independent_review.json"
SOURCE = r"""
import json,math,os,re,socket,sys
from pathlib import Path
ack,output=sys.argv[1:]
if (socket.gethostname().split('.')[0],os.getuid(),os.getgid()) != ('node001',1004,1008):
    raise RuntimeError('wrong placement node or account')
statuses={}
for pattern in ('scheduleurm_exit_t46059_*.status','scheduleurm_exit_t46059_*.status.launch'):
    for p in Path('/tmp').glob(pattern):
        if not re.fullmatch(r'scheduleurm_exit_t46059_[0-9a-f]{24}[.]status([.]launch)?',p.name) or p.stat().st_uid!=1004:
            raise RuntimeError('wrong placement file')
        marker=p.suffix=='.launch'
        key=str(p.with_suffix('')) if marker else str(p)
        item=statuses.setdefault(key,dict(current=key==ack,exit_present=False,launch_present=False))
        if len(statuses)>2:
            raise RuntimeError('unexpected extra launch identity')
        if marker:
            item['launch_present']=True
        else:
            item['exit_present']=True
            if key!=ack:
                with p.open('rb') as f: data=f.read(4097)
                if not 0<len(data)<=4096:raise RuntimeError('prior exit length')
                code,when,identity=data.decode().strip().split(chr(9))
                if not identity or not math.isfinite(float(when)) or float(when)<=0:
                    raise RuntimeError('incomplete prior exit')
                item.update(unbound_code=int(code),unbound_time=float(when))
def meta(p):
    try: s=p.stat()
    except FileNotFoundError:return None
    return dict(uid=s.st_uid,bytes=s.st_size,mtime=s.st_mtime)
out=Path(output)
print(json.dumps(dict(task='t46059',node='node001',attempts=list(statuses.values()),
    directory=meta(out),summary=meta(out/'complete.json')),allow_nan=False))
"""


def prepare(row, receipt, history):
    item=control.descriptor(WORKER,GROUP,NODE)
    control.c.match(row,item,TASK)
    if (history["task"]!=TASK or history["allowed_node"]!=NODE
            or not any(o.get("launch_failures")==1 for o in history["local_observations"])
            or receipt!=dict(item,state=control.c.original.SUBMITTED,task_id=TASK,
                             result_sync=False,scientific_acceptance=False)
            or row["node"]!=NODE or row.get("remote_pids")!=[557613]
            or row.get("started_at")!=1797140112.7643464 or not control.prior.retained.terminal_row(row)
            or type(row.get("exit_code")) is not int or not row.get("exit_status_token")
            or not re.fullmatch(r"/tmp/scheduleurm_exit_t46059_[0-9a-f]{24}[.]status",row["exit_status_path"])):
        raise ValueError("original acknowledgement or terminal binding differs")
    return item["output"]


def disposition(obs, code):
    if (obs["task"],obs["node"])!=(TASK,NODE):
        raise ValueError("wrong task or node")
    attempts=obs["attempts"]
    single=(len(attempts)==1 and attempts[0]["current"] and attempts[0]["exit_present"])
    directory,summary=obs["directory"],obs["summary"]
    ready=(single and code==0 and directory is not None and summary is not None
           and directory["uid"]==summary["uid"]==1004 and 0<summary["bytes"]<=32768)
    return dict(obs,state="READY_FOR_ORIGINAL_COLLECTION_ONLY" if ready else "HOLD_WRITER_OR_EXIT",
                scientific_acceptance=False)


def observe():
    review=control.read(REVIEW)
    if (review["independent"],review["observer"])!=("PASS","scripts/revision/"+Path(__file__).name):
        raise ValueError("observer review absent")
    if any(control.path(WORKER,GROUP,k).exists() for k in ("ownership_intent","readback_intent")):
        raise RuntimeError("already attempted")
    row=control.records.exact_queue_records([TASK])[TASK]
    output=prepare(row,control.read(control.path(WORKER,GROUP,"receipt")),control.read(HISTORY))
    cmd=control.access.transport.python_command(SOURCE,row["exit_status_path"],output,environment=control.c.ENV)
    control.save(WORKER,GROUP,"ownership_intent",dict(task_id=TASK,node=NODE,read_only=True))
    with control.access.KeyObservationSession(control.c.protocol.keys()) as session:
        obs=control.retain(WORKER,GROUP,"ownership_observation",session.node(NODE,cmd,timeout=35),session.selected_gateway)
    result=disposition(obs,row["exit_code"])
    control.save(WORKER,GROUP,"ownership_disposition",result)
    return result


if __name__=="__main__":
    try:
        if len(sys.argv)!=1 or Path.cwd().resolve()!=control.c.LOCAL.resolve():
            raise ValueError("canonical cwd; no arguments")
        print(control.compact(observe()))
    finally:
        for key in control.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key,None)
