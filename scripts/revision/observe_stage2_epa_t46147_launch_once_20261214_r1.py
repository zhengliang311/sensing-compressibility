"""One t46147 metadata observation; no collection, queue changes or retry."""
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.revision import submit_stage2_epa_scenario_stored_once_20261213_r1 as stored


TASK, NODE, CASE = "t46147", "node001", "L2__full_training"
NAME = Path(__file__).stem
OUTPUT = str(stored.w.OUTPUT/CASE)
OFFSET, STAMP = 945435707, 1797190822.3734553
STATUS = r"/tmp/scheduleurm_exit_t46147_[0-9a-f]{24}[.]status"
MARKER = r"[0-9]{18,19}:[0-9]+:[0-9]+"


def bind(row, intent, receipt, event):
    """Match the one timed-out launch command, without presuming remote delivery."""
    item = stored.descriptor(dict(first_copy=dict(case=CASE,node=NODE,task_id="t46143",original_bytes=14630),
                                  expected=dict(detail_bytes=366527)))
    if (intent != dict(item, state="CONSUMED_BEFORE_STORED_SCENARIO_ADMISSION", watch_start=945429523)
            or receipt != dict(item, state=stored.c.original.SUBMITTED, task_id=TASK, result_sync=False,
                               scientific_acceptance=False)
            or row.get("log_path") not in (None, "", "/tmp/sched_t46147.log")):
        raise ValueError("different original distribution check")
    stored.match(row, item, TASK)
    payload = event["payload"]
    msg = payload["error"]
    markers = re.findall("SCHEDULEURM_LAUNCH_TOKEN=("+MARKER+");", msg)
    paths = set(re.findall(STATUS, msg))
    if ((event["ts"], event["type"], payload["task_id"], payload["attempt"]) !=
            (STAMP, "task_launch_retry", TASK, 1) or len(paths) != 1 or len(markers) != 1
            or any(s not in msg for s in (NODE, "timed out", "setsid", item["cwd"],
                    "SCHEDULEURM_TASK_ID=t46147;", item["cmd"].replace("python -B", "python -u -B")))):
        raise ValueError("worker timeout event differs")
    timed = paths.pop()
    ack, token = row.get("exit_status_path") or "", row.get("exit_status_token") or ""
    if (timed+".launch" not in msg or bool(ack) != bool(token)
            or (ack and (not re.fullmatch(STATUS, ack) or not re.fullmatch(MARKER, token)
                         or (ack == timed) != (token == markers[0])))):
        raise ValueError("launch bindings disagree")
    # Transient arguments only. The public snapshot never contains the marker, command or status name.
    local = dict(task_id=TASK, node=NODE, case=CASE, status=row["status"], exit_code=row.get("exit_code"),
                 queue_binding=bool(ack), launch_fail_count=row.get("launch_fail_count"),
                 timeout_attempt=1, event_epoch=STAMP, output=OUTPUT, read_only=True)
    return local, (timed, markers[0], ack, token)


SOURCE = r"""
import json, math, os, re, socket, sys, time
from pathlib import Path
timed,prior,ack,current=sys.argv[1:]
if (socket.gethostname().split(".",1)[0],os.getuid(),os.getgid())!=("node001",1004,1008):
    raise ValueError("wrong node or account")
def meta(p):
    try:s=p.stat()
    except FileNotFoundError:return None
    if s.st_uid!=1004 or not p.is_file():raise ValueError("wrong original file")
    return dict(bytes=s.st_size,mtime=s.st_mtime)
def text(p):
    if meta(p) is None:return None
    with p.open("rb") as f: raw=f.read(4097)
    if not 0<len(raw)<=4096:raise ValueError("incomplete launch metadata")
    return raw.decode().strip()
def process(pid,ticks):
    # No process scan. Check only the PID recorded for this exact launch;
    # without kernel start ticks an extant PID is not proof of a worker.
    p=Path("/proc")/str(pid)/"stat"
    try:
        if p.stat().st_uid!=1004:return "PID_OWNER_DIFFERS"
        with p.open("rb") as f: stat=f.read(4096).rsplit(b") ",1)[1].split()
    except (FileNotFoundError,ProcessLookupError):return "PID_ABSENT"
    if ticks is None:return "PID_UNBOUND"
    if int(stat[19])!=int(ticks):return "PID_REUSED"
    return "ENDED" if stat[0] in (b"Z",b"X") else "LAUNCH_PROCESS_PRESENT"
names={timed}
if ack:names.add(ack)
for ext in (".status",".status.launch"):
    for p in Path("/tmp").glob("scheduleurm_exit_t46147_*"+ext):
        names.add(str(p.with_suffix("")) if ext.endswith("launch") else str(p))
        if len(names)>12:raise ValueError("too many attempts")
attempts=[]
for name in sorted(names):
    if not re.fullmatch(%r,name):raise ValueError("wrong task")
    marker=prior if name==timed else current if name==ack else None
    record=dict(timeout_attempt_1=name==timed,queue_binding=name==ack,launch=None,exit=None)
    launch=text(Path(name+".launch"))
    if launch is not None:
        a=re.fullmatch(r"PID=(\d+)\nSTARTED_AT=([0-9.]+)(?:\nSTART_TICKS=(\d+))?",launch)
        if not a or int(a[1])<=0 or not 0<float(a[2])<math.inf:raise ValueError("invalid launch")
        record["launch"]=dict(pid=int(a[1]),started=float(a[2]),process=process(a[1],a[3]))
    end=text(Path(name))
    if end is not None:
        code,epoch,key=end.split(chr(9))
        if not key or not 0<float(epoch)<math.inf:raise ValueError("invalid exit")
        record["exit"]=dict(code=int(code),epoch=float(epoch),
                            marker_matches=None if marker is None else key==marker)
    attempts.append(record)
out=Path(%r)
print(json.dumps(dict(task_id="t46147",node="node001",case="L2__full_training",attempts=attempts,
    output=str(out),directory=out.is_dir(),summary=meta(out/"complete.json"),
    log=meta(Path("/tmp/sched_t46147.log")),observed_epoch=time.time(),
    data_read=False,remote_writes=False,scientific_acceptance=False),allow_nan=False))
""" % (STATUS, OUTPUT)


def disposition(local, result):
    attempts = result["attempts"]
    if (any(result[k] != local[k] for k in ("task_id","node","case","output"))
            or any(result[k] is not False for k in ("data_read","remote_writes","scientific_acceptance"))
            or sum(a["timeout_attempt_1"] for a in attempts) != 1
            or sum(a["queue_binding"] for a in attempts) != int(local["queue_binding"])):
        raise ValueError("observation identities incomplete")
    # A successful later acknowledgement can reset launch_fail_count. Neither absent
    # files nor a later exit establishes the absence or outcome of another launch.
    return dict(result, local=local, state="HOLD_ORIGINAL_LAUNCH_METADATA_ONLY",
                unbound_attempts=sum(not a["timeout_attempt_1"] and not a["queue_binding"] for a in attempts),
                writer_resolved=False, retry_authorized=False)


def record(label):
    return stored.c.LOCAL/"logs"/(NAME+"."+label+".json")


def save(label, value):
    with record(label).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, allow_nan=False, sort_keys=True)
        stream.write("\n")


def observe():
    if (len(sys.argv) != 1 or Path.cwd().resolve() != stored.c.LOCAL.resolve()
            or any(record(k).exists() for k in ("intent","result","disposition"))
            or any(stored.path(CASE,k).exists() for k in ("readback_intent","first_copy"))):
        raise RuntimeError("original observation unavailable")
    review = stored.read("logs/"+NAME+"_independent_review.json")
    tests = stored.read("logs/"+NAME+"_tests.json")
    if ((review["independent"], review["observer"]) != ("PASS", "scripts/revision/"+NAME+".py")
            or (tests["main"], tests["python_exit"], tests["test_module"]) != ("PASS", 0, "tests.test_"+NAME)):
        raise ValueError("observer review and tests required")
    with (stored.records.STATE/"logs/watcher.log").open("rb") as stream:
        stream.seek(OFFSET)
        event = json.loads(stream.readline(16384))
    local, args = bind(stored.records.exact_queue_records([TASK])[TASK],
                       stored.read(stored.path(CASE,"submission_intent")), stored.read(stored.path(CASE,"receipt")), event)
    command = stored.access.transport.python_command(SOURCE, *args, environment=stored.c.ENV)
    save("intent", local)
    with stored.access.KeyObservationSession(stored.c.protocol.keys()) as session:
        reply = session.node(NODE, command, timeout=35)
        save("result",dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                           stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode())>32768:
            raise RuntimeError("incomplete observation")
        result = disposition(local,json.loads(reply.stdout))
    save("disposition",result)
    return result


if __name__=="__main__":
    try:
        print(json.dumps(observe(),allow_nan=False))
    except Exception as exc:
        print(json.dumps(dict(state="HOLD_NO_REPLAY",error_type=type(exc).__name__)))
        raise SystemExit(2)
    finally:
        for key in stored.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key,None)
