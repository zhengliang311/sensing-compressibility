"""One read-only t46101 launch reconciliation; never produce a normal acceptance."""
import ast
import base64
import json
import os
from pathlib import Path
import re
import shlex
import sys
import submit_stage2_training_controls_once_20261213_r1 as c

TASK,NODE,GROUP = "t46101","node005","physical_only_QR_k0022"
W,MODE = c.remaining,"two_launches"
BASE = Path(__file__).stem
RECORD = "logs/stage2_eea_t46101_terminal_local_20261213_1619_r1.json"
TARGET = c.c.LOCAL/"logs"/(BASE+"_candidate")


def first_path(event,item):
    payload=event["payload"]
    msg=payload["error"]
    if (event["type"]!="task_launch_retry" or
            (payload["task_id"],payload["attempt"])!=(TASK,1) or "timed out" not in msg):
        raise ValueError("not the recorded first launch timeout")
    # Read the exact logged argv as literals, never execute it.
    command=ast.literal_eval(msg[msg.index("["):msg.rindex("]")+1])[-1]
    markers=re.findall(r"SCHEDULEURM_LAUNCH_TOKEN=([0-9]{18,19}:[0-9]+:[0-9]+);",command)
    paths=set(re.findall(r"/tmp/scheduleurm_exit_t46101_[0-9a-f]{24}[.]status",command))
    if len(markers)!=1 or len(paths)!=1 or command.count("SCHEDULEURM_TASK_ID=t46101;")!=1 or NODE not in command or item["cwd"] not in command:
        raise ValueError("first launch endpoint differs")
    for index in (2,8,5,2,38):
        command=shlex.split(command)[index]
    if command.count(shlex.quote(item["cmd"].replace("python -B","python -u -B")))!=1:
        raise ValueError("first work order differs")
    return paths.pop(),markers[0]


def prepare():
    local=c.read(RECORD)
    row=c.records.exact_queue_records([TASK])[TASK]
    item=c.descriptor(W,GROUP,NODE)
    c.match(W,row,item,TASK)
    if (c.read(c.path(W,GROUP,"receipt"))!=dict(item,state=c.c.original.SUBMITTED,task_id=TASK,
                    result_sync=False,scientific_acceptance=False)
            or (local["task_id"],local["node"],local["group"])!=(TASK,NODE,GROUP)
            or (row["node"],row["status"],row["exit_code"])!=(NODE,"failed",1)
            or any(row[k]!=local["confirmed"][k] for k in ("started_at","finished_at","remote_started_at"))
            or row["log_path"]!="/tmp/sched_t46101.log" or not row["exit_status_token"]
            or not re.fullmatch(r"/tmp/scheduleurm_exit_t46101_[0-9a-f]{24}[.]status",row["exit_status_path"])):
        raise ValueError("confirmed launch differs")
    span=local["early_event"]
    with (c.records.STATE/"logs"/"watcher.log").open("rb") as stream:
        stream.seek(span["byte_offset_zero_based"])
        event=json.loads(stream.read(span["json_bytes"]))
    early,marker=first_path(event,item)
    if early==row["exit_status_path"] or marker==row["exit_status_token"]:
        raise ValueError("not two different attempts")
    return row,early,marker,item["output"]


SOURCE=r"""
import base64,json,math,os,re,socket,sys
from pathlib import Path
first,last,prior,token,pid,out=sys.argv[1:]
if (socket.gethostname().split('.')[0],os.getuid(),os.getgid())!=('node005',1004,1008):
    raise ValueError('wrong compute identity')
def small(p,n):
    if p.stat().st_uid!=1004:raise ValueError('owner differs')
    with p.open('rb') as f:b=f.read(n+1)
    if not 0<len(b)<=n:raise ValueError('size differs')
    return b
def status(name,ack):
    p=Path(name)
    if not re.fullmatch('/tmp/scheduleurm_exit_t46101_[0-9a-f]{24}[.]status',name):
        raise ValueError('path differs')
    if not ack and not p.exists():return None
    code,t,identity=small(p,4096).decode().strip().split(chr(9))
    if not identity or identity!=(token if ack else prior) or not math.isfinite(float(t)) or float(t)<=0:
        raise ValueError('wrong exit')
    launch=Path(name+'.launch')
    rec=dict(code=int(code),exit_time=float(t),acknowledged=ack,has_launch=launch.exists())
    if rec['has_launch']:
        m=re.fullmatch(r'PID=(\d+)\nSTARTED_AT=([0-9.]+)(?:\nSTART_TICKS=(\d+))?',small(launch,4096).decode().strip())
        if not m or int(m[1])<=0 or (m[1]==pid)!=ack or not 0<float(m[2])<=float(t):
            raise ValueError('wrong launch')
        rec['started']=float(m[2])
    return rec
b=status(last,True)
a=status(first,False)
directory=Path(out)
summary=directory/'complete.json'
ans=dict(task_id='t46101',node='node005',first=a,last=b,output_directory=directory.is_dir(),
         summary_size=summary.stat().st_size if summary.exists() else None,
         scientific_acceptance=False,validation_or_future_read=False)
if a and a['code']==0 and b['code']==1 and a['has_launch'] and b['has_launch'] and a['exit_time']<b['started'] and summary.is_file():
    body=small(summary,32768)
    ans['candidate']=base64.b64encode(body).decode('ascii')
print(json.dumps(ans,allow_nan=False))
"""


def classify(result):
    if ((result["task_id"],result["node"],result["last"]["code"])!=(TASK,NODE,1)
            or not result["last"]["acknowledged"]):
        raise ValueError("confirmed failed exit not identified")
    first,last=result["first"],result["last"]
    if last["has_launch"] and last["started"]!=c.read(RECORD)["confirmed"]["remote_started_at"]:
        raise ValueError("confirmed launch start differs")
    d=dict(task_id=TASK,node=NODE,group=GROUP,first=first,last=last,summary_size=result["summary_size"],
           scientific_acceptance=False,state="HOLD_FIRST_WRITER_UNRESOLVED")
    if "candidate" not in result:
        return d,None
    body=base64.b64decode(result["candidate"],validate=True)
    report=json.loads(body)
    if (not first or first["acknowledged"] or first["code"]!=0 or not first["has_launch"] or not last["has_launch"]
            or not 0<first["started"]<first["exit_time"]<last["started"]<=last["exit_time"]
            or not 0<len(body)==result["summary_size"]<=32768
            or not 0<report["elapsed_seconds"]<=min(3600,first["exit_time"]-first["started"])
            or not 0<report["peak_rss_kib"]<=4096*1024
            or any(report[k]!=v for k,v in W.expected(GROUP,TASK,NODE).items())):
        raise ValueError("first writer not bound")
    W.check_counts(report)
    d["state"]="EARLY_ORIGINAL_CANDIDATE_ONLY"
    return d,body


def observe():
    if (len(sys.argv)!=1 or Path.cwd().resolve()!=c.c.LOCAL.resolve() or TARGET.exists()
            or any(c.path(W,GROUP,key).exists() for key in ("readback_intent","first_copy",MODE+"_intent"))):
        raise RuntimeError("observation held")
    review=c.read("logs/"+BASE+"_independent_review.json")
    if (review["observer"],review["independent"])!=("scripts/revision/"+BASE+".py","PASS"):
        raise ValueError("specific review required")
    row,early,marker,out=prepare()
    pid,=row["remote_pids"]
    cmd=c.access.transport.python_command(SOURCE,early,row["exit_status_path"],marker,row["exit_status_token"],str(pid),out,
                                          environment=c.c.ENV)
    c.save(W,GROUP,MODE+"_intent",dict(task_id=TASK,node=NODE,group=GROUP,output=out,read_only=True))
    with c.access.KeyObservationSession(c.c.protocol.keys()) as s:
        reply=s.node(NODE,cmd,timeout=35)
        result=c.retain(W,GROUP,MODE+"_result",reply,s.selected_gateway)
    d,body=classify(result)
    if body is not None:
        TARGET.mkdir(exist_ok=False)
        p=TARGET/"complete.json"
        with p.open("xb") as f:
            f.write(body)
        if p.read_bytes()!=body:
            raise ValueError("first candidate copy differs")
        d.update(candidate=p.relative_to(c.c.LOCAL).as_posix(),first_copy_bytes_compared=True)
    c.save(W,GROUP,MODE+"_disposition",d)
    return d


if __name__=="__main__":
    try:
        print(json.dumps(observe()))
    finally:
        for key in c.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key,None)
