"""One read-only metadata request after the acknowledged t46184 launch failed."""
import inspect
import json
import os
from pathlib import Path
import re
import shlex
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.revision import submit_stage2_epa_placement_fault_wave_once_20261213_r1 as wave

NAME = Path(__file__).stem
TASK, NODE, CASE, SHARD = "t46184", "node005", "L1__full_training", "k0047_0355_0566"
KEY, OUTPUT = CASE+"."+SHARD, str(wave.edge.w.OUTPUT/CASE/SHARD)
OFFSET = 946693633
RETRY, ACK = 1797205525.530268, 1797205840.5714188
STARTED, FINISHED = 1797205839.895563, 1797205840.2142003
CRASH, FORENSICS = 1797205938.9962862, 1797205938.999136
KINDS = ("pre_launch_snapshot","task_launch_retry","pre_launch_snapshot",
         "task_launched","post_launch_snapshot","task_crashed","crash_forensics")
STATUS = r"/tmp/scheduleurm_exit_t46184_[0-9a-f]{24}[.]status"
MARKER = r"[0-9]{18,19}:[0-9]+:[0-9]+"


def bind(item, intent, receipt, row, events):
    if ((item["case"],item["node"],item["shard"],item["map_task_id"],item["output"])
            != (CASE,NODE,SHARD,"t46136",OUTPUT) or wave.require_intent(item,intent,False) != OFFSET
            or receipt != dict(item,state=wave.c.original.SUBMITTED,task_id=TASK,
                               result_sync=False,scientific_acceptance=False)
            or (row["node"],row["log_path"]) != (NODE,"/tmp/sched_t46184.log")
            or row["status"] != "failed" or type(row["exit_code"]) is not int or row["exit_code"] != 1
            or (row.get("started_at"),row.get("finished_at")) != (STARTED,FINISHED)
            or row.get("terminal_transition_deferred") or row.get("launch_ack_uncertain")):
        raise ValueError("wrong score intent, receipt or terminal row")
    wave.edge.maps.match(row,item,TASK)
    history = []
    for event in events:
        p = event["payload"]
        if TASK in (p.get("id"),p.get("task_id"),(p.get("task") or {}).get("id")):
            history.append(event)
    times = [e["ts"] for e in history]
    if (tuple(e["type"] for e in history) != KINDS
            or (times[1],times[3],times[5],times[6]) != (RETRY,ACK,CRASH,FORENSICS) or times != sorted(times)):
        raise ValueError("changed launch history")
    pre, retry, second, launch, post, crash, forensic = (e["payload"] for e in history)
    if (any((p["target_node"],p["task"]["node"],p["task"]["id"]) != (NODE,NODE,TASK)
            for p in (pre,second,post))
            or any(launch[k] != row[k] for k in ("id","node","cmd","cwd","signature","started_at"))
            or launch["status"] != "running"
            or (retry["task_id"],retry["attempt"]) != (TASK,1)):
        raise ValueError("different score launch")
    # This is a combined guard. The crash alone does not prove the output was occupied.
    if (any((p["id"],p["node"],p["log_path"],p["log_size"]) != (TASK,NODE,row["log_path"],640)
            for p in (crash,forensic))
            or (forensic["signature"],forensic["status"]) != (item["signature"],"failed")
            or "line 146, in main" not in str(crash["tail"])
            or "RuntimeError: wrong shard context or occupied output" not in str(crash["tail"])):
        raise ValueError("different acknowledged crash")
    message = retry["error"]
    argv = shlex.split(item["cmd"])
    argv.insert(argv.index("-B"),"-u")  # original Scheduleurm unbuffered invocation
    first, = set(re.findall(STATUS,message))
    prior, = re.findall("SCHEDULEURM_LAUNCH_TOKEN=("+MARKER+");",message)
    last, current = row["exit_status_path"],row["exit_status_token"]
    if (not re.fullmatch(STATUS,last) or not re.fullmatch(MARKER,current) or first == last or prior == current
            or any(x not in message for x in (NODE,"timed out","setsid",item["cwd"],first+".launch",
                                               "SCHEDULEURM_TASK_ID=t46184;",shlex.join(argv)))):
        raise ValueError("not two separate bindings with an original SSH launch timeout")
    local = dict(task_id=TASK,node=NODE,case=CASE,shard=SHARD,map_task_id="t46136",output=OUTPUT,
                 status=row["status"],exit_code=row["exit_code"],timeout_attempt=1,event_epoch=RETRY,
                 ack_epoch=ACK,queue_started=STARTED,queue_finished=FINISHED,watch_start=OFFSET,history_epochs=times,
                 first_delivery_unknown=True,read_only=True)
    return local,(first,prior,last,current)


def prepare():
    req = wave.original_range(CASE,47,355,566)
    item = wave.binding.score_descriptor(req,NODE)
    def read(label):
        return wave.read(wave.edge.path(KEY,label))
    receipt = read("receipt")
    if receipt != read("submit.disposition"):
        raise ValueError("different score submission")
    row = wave.records.exact_queue_records([TASK])[TASK]
    with wave.WATCH.open("rb") as stream:
        stream.seek(OFFSET)
        return bind(item,read("submission_intent"),receipt,row,
                    (json.loads(line) for line in stream if TASK.encode() in line))


def metadata():
    """Inspect scheduler metadata only. No log or publication body is opened."""
    import math, os, re, socket, sys, time
    from pathlib import Path
    first,prior,last,current = sys.argv[1:]
    if (socket.gethostname().split(".",1)[0],os.getuid(),os.getgid()) != ("node005",1004,1008):
        raise ValueError("wrong host or account")
    def stat(p):
        try:
            s = p.stat()
        except FileNotFoundError:
            return None
        if s.st_uid != 1004 or not p.is_file():
            raise ValueError("wrong metadata owner or type")
        return dict(bytes=s.st_size,mtime=s.st_mtime)
    def small(p):
        if stat(p) is None:
            return None
        with p.open("rb") as f:
            data = f.read(4097)
        if not 0 < len(data) <= 4096:
            raise ValueError("incomplete metadata")
        return data.decode().strip()
    def process(pid,ticks):
        p = Path("/proc")/pid/"stat"
        try:
            if p.stat().st_uid != 1004:
                return "PID_OWNER_DIFFERS"
            with p.open("rb") as f:
                fields = f.read(4096).rsplit(b") ",1)[1].split()
        except (FileNotFoundError,ProcessLookupError):
            return "PID_ABSENT"
        if not ticks:
            return "PID_UNBOUND"
        if int(fields[19]) != int(ticks):
            return "PID_REUSED"
        return "ENDED" if fields[0] in (b"Z",b"X") else "LAUNCH_PROCESS_PRESENT"
    names = {first,last}
    for suffix in (".status",".status.launch"):
        for p in Path("/tmp").glob("scheduleurm_exit_t46184_*"+suffix):
            names.add(str(p).removesuffix(".launch"))
            if len(names)>12:
                raise ValueError("unexpected number of attempts")
    attempts = []
    for name in sorted(names):
        if not re.fullmatch(STATUS,name):
            raise ValueError("wrong attempt path")
        marker = prior if name == first else current if name == last else None
        record = dict(timeout_attempt_1=name==first,queue_binding=name==last,launch=None,exit=None)
        start = small(Path(name+".launch"))
        if start is not None:
            fields = re.fullmatch(r"PID=(\d+)\nSTARTED_AT=([0-9.]+)(?:\nSTART_TICKS=(\d+))?",start)
            if not fields or int(fields[1])<=0 or not 0<float(fields[2])<math.inf:
                raise ValueError("invalid launch record")
            record["launch"] = dict(pid=int(fields[1]),started=float(fields[2]),process=process(fields[1],fields[3]))
        end = small(Path(name))
        if end is not None:
            code,epoch,key = end.split(chr(9))
            if not key or not 0<float(epoch)<math.inf:
                raise ValueError("invalid exit record")
            record["exit"] = dict(code=int(code),epoch=float(epoch),marker_matches=key==marker if marker else None)
        attempts.append(record)
    out = Path(OUTPUT)
    return dict(task_id="t46184",node="node005",case="L1__full_training",shard="k0047_0355_0566",
                map_task_id="t46136",output=OUTPUT,attempts=attempts,directory=out.is_dir(),
                summary=stat(out/"complete.json"),log=stat(Path("/tmp/sched_t46184.log")),
                observed_epoch=time.time(),data_read=False,remote_writes=False,scientific_acceptance=False)


def source():
    return (f"import json\nSTATUS={STATUS!r}\nOUTPUT={OUTPUT!r}\n"+inspect.getsource(metadata)
            +"\nprint(json.dumps(metadata(),allow_nan=False))\n")


def disposition(local,result):
    flags = [(a["timeout_attempt_1"],a["queue_binding"]) for a in result["attempts"]]
    if (any(result[k] != local[k] for k in ("task_id","node","case","shard","map_task_id","output"))
            or any(result[k] is not False for k in ("data_read","remote_writes","scientific_acceptance"))
            or flags.count((True,False))!=1 or flags.count((False,True))!=1 or (True,True) in flags):
        raise ValueError("incomplete attribution")
    return dict(result,local=local,state="HOLD_FAILED_LAUNCH_METADATA_ONLY",
                unbound_attempts=flags.count((False,False)),writer_resolved=False,
                first_copy_authorized=False,retry_authorized=False)


def record(label):
    return wave.c.LOCAL/"logs"/(NAME+"."+label+".json")


def save(label,value):
    with record(label).open("x",encoding="utf-8") as out:
        json.dump(value,out,allow_nan=False,sort_keys=True)
        out.write("\n")


def observe():
    if (len(sys.argv)!=1 or Path.cwd().resolve()!=wave.c.LOCAL.resolve()
            or any(record(k).exists() for k in ("intent","result","disposition"))
            or any(wave.edge.path(KEY,k).exists() for k in ("readback_intent","readback_result",
                                                            "first_copy","collect.disposition"))
            or (wave.c.LOCAL/(wave.edge.BASE+"_originals")/CASE/SHARD).exists()):
        raise RuntimeError("observation consumed or collection started")
    review = wave.read("logs/"+NAME+"_failed_route_independent_review.json")
    tests = wave.read("logs/"+NAME+"_failed_route_tests.json")
    if ((review["independent"],review["observer"])!=("PASS","scripts/revision/"+NAME+".py")
            or (tests["main"],tests["python_exit"],tests["test_module"])!=("PASS",0,"scripts.revision.test_"+NAME)):
        raise RuntimeError("review and tests required")
    local,args = prepare()
    command = wave.access.transport.python_command(source(),*args,environment=wave.c.ENV)
    save("intent",local)
    with wave.access.KeyObservationSession(wave.c.protocol.keys()) as session:
        reply = session.node(NODE,command,timeout=35)
        save("result",dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,
                           stdout=reply.stdout,stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode())>32768:
            raise RuntimeError("incomplete observation")
        result = disposition(local,json.loads(reply.stdout))
    save("disposition",result)
    return result


if __name__ == "__main__":
    try:
        print(json.dumps(observe(),allow_nan=False))
    except Exception as exc:
        print(json.dumps(dict(state="HOLD_NO_REPLAY",error_type=type(exc).__name__)))
        raise SystemExit(2)
    finally:
        for name in wave.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name,None)
