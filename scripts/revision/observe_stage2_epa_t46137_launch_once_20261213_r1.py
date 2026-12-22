"""One t46137 metadata observation; no collection, queue changes or retry."""
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import submit_stage2_epa_placement_fault_map_once_20261213_r1 as maps


TASK, NODE, CASE = "t46137", "node005", "L2__full_training"
NAME = Path(__file__).stem
OUTPUT = str(maps.w.OUTPUT/CASE)
OFFSET, LENGTH, STAMP = 944497152, 14094, 1797168176.4824297
STATUS = r"/tmp/scheduleurm_exit_t46137_[0-9a-f]{24}[.]status"
MARKER = r"[0-9]{18,19}:[0-9]+:[0-9]+"


def bind(row, intent, receipt, event):
    """Use only the known worker timeout, not the earlier cwd probe, as launch evidence."""
    item = dict(case=CASE, node=NODE, output=OUTPUT, cwd=str(maps.w.ROOT), cmd=intent["cmd"],
                signature="sensing-compressibility/"+maps.w.NAME+"/"+CASE,
                cpu_cores=1, ram_mb=4096, allowed_nodes=[NODE], no_auto_requeue=True)
    if (intent != dict(item, state="CONSUMED_BEFORE_MAP_ADMISSION")
            or receipt != dict(item, state=maps.c.original.SUBMITTED, task_id=TASK, result_sync=False,
                               scientific_acceptance=False)
            or str(maps.w.SNAPSHOT/(maps.w.NAME+".py"))+" --case "+CASE+" --request " not in item["cmd"]
            or row.get("log_path") not in (None, "", "/tmp/sched_t46137.log")):
        raise ValueError("different original map order")
    maps.match(row, item, TASK)
    payload = event["payload"]
    msg = payload["error"]
    markers = re.findall("SCHEDULEURM_LAUNCH_TOKEN=("+MARKER+");", msg)
    paths = set(re.findall(STATUS, msg))
    if ((event["ts"], event["type"], payload["task_id"], payload["attempt"]) !=
            (STAMP, "task_launch_retry", TASK, 2) or len(paths) != 1 or len(markers) != 1
            or any(s not in msg for s in (NODE, "timed out", "setsid", item["cwd"],
                    "SCHEDULEURM_TASK_ID=t46137;", item["cmd"].replace("python -B", "python -u -B")))):
        raise ValueError("worker timeout event differs")
    second = paths.pop()
    ack, token = row.get("exit_status_path") or "", row.get("exit_status_token") or ""
    if (second+".launch" not in msg or bool(ack) != bool(token)
            or (ack and (not re.fullmatch(STATUS, ack) or not re.fullmatch(MARKER, token)
                         or (ack == second) != (token == markers[0])))):
        raise ValueError("launch bindings disagree")
    # Transient arguments only. The public snapshot never contains the marker, command or status name.
    local = dict(task_id=TASK, node=NODE, case=CASE, status=row["status"], exit_code=row.get("exit_code"),
                 queue_binding=bool(ack), launch_fail_count=row.get("launch_fail_count"),
                 timeout_attempt=2, event_epoch=STAMP, output=OUTPUT, read_only=True)
    return local, (second, markers[0], ack, token)


SOURCE = r"""
import json, math, os, re, socket, sys, time
from pathlib import Path
second,prior,ack,current=sys.argv[1:]
if (socket.gethostname().split(".",1)[0],os.getuid(),os.getgid())!=("node005",1004,1008):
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
names={second}
if ack:names.add(ack)
for ext in (".status",".status.launch"):
    for p in Path("/tmp").glob("scheduleurm_exit_t46137_*"+ext):
        names.add(str(p.with_suffix("")) if ext.endswith("launch") else str(p))
        if len(names)>12:raise ValueError("too many attempts")
attempts=[]
for name in sorted(names):
    if not re.fullmatch(%r,name):raise ValueError("wrong task")
    marker=prior if name==second else current if name==ack else None
    record=dict(timeout_attempt_2=name==second,queue_binding=name==ack,launch=None,exit=None)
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
print(json.dumps(dict(task_id="t46137",node="node005",case="L2__full_training",attempts=attempts,
    output=str(out),directory=out.is_dir(),map_file=meta(out/"map.json"),summary=meta(out/"complete.json"),
    log=meta(Path("/tmp/sched_t46137.log")),observed_epoch=time.time(),
    data_read=False,remote_writes=False,scientific_acceptance=False),allow_nan=False))
""" % (STATUS, OUTPUT)


def disposition(local, result):
    attempts = result["attempts"]
    if (any(result[k] != local[k] for k in ("task_id","node","case","output"))
            or any(result[k] is not False for k in ("data_read","remote_writes","scientific_acceptance"))
            or sum(a["timeout_attempt_2"] for a in attempts) != 1
            or sum(a["queue_binding"] for a in attempts) != int(local["queue_binding"])):
        raise ValueError("observation identities incomplete")
    # A successful later acknowledgement can reset launch_fail_count. Neither absent
    # files nor a later exit establishes the absence or outcome of another launch.
    return dict(result, local=local, state="HOLD_ORIGINAL_LAUNCH_METADATA_ONLY",
                unbound_attempts=sum(not a["timeout_attempt_2"] and not a["queue_binding"] for a in attempts),
                writer_resolved=False, retry_authorized=False)


def record(label):
    return maps.c.LOCAL/"logs"/(NAME+"."+label+".json")


def save(label, value):
    with record(label).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, allow_nan=False, sort_keys=True)
        stream.write("\n")


def observe():
    if (len(sys.argv) != 1 or Path.cwd().resolve() != maps.c.LOCAL.resolve()
            or any(record(k).exists() for k in ("intent","result","disposition"))
            or any(maps.path(CASE,k).exists() for k in ("readback_intent","first_copy"))):
        raise RuntimeError("original observation unavailable")
    review = maps.read("logs/"+NAME+"_independent_review.json")
    tests = maps.read("logs/"+NAME+"_tests.json")
    if ((review["independent"], review["observer"]) != ("PASS", "scripts/revision/"+NAME+".py")
            or (tests["main"], tests["python_exit"], tests["test_module"]) != ("PASS", 0, "tests.test_"+NAME)):
        raise ValueError("observer review and tests required")
    with (maps.records.STATE/"logs/watcher.log").open("rb") as stream:
        stream.seek(OFFSET)
        event = json.loads(stream.read(LENGTH))
    local, args = bind(maps.records.exact_queue_records([TASK])[TASK],
                       maps.read(maps.path(CASE,"submission_intent")), maps.read(maps.path(CASE,"receipt")), event)
    command = maps.access.transport.python_command(SOURCE, *args, environment=maps.c.ENV)
    save("intent", local)
    with maps.access.KeyObservationSession(maps.c.protocol.keys()) as session:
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
        for key in maps.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key,None)
