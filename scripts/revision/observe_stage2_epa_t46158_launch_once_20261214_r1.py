"""One metadata observation of the original t46158 stored check, never collection."""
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
TASK, NODE, CASE, SHARD = "t46158", "node003", "L1__full_training", "k0004_0000_0024"
KEY = CASE + "." + SHARD
OUTPUT = str(wave.check.w.OUTPUT / CASE / SHARD)
START, STAMP = 945738058, 1797193783.8587437
STATUS = r"/tmp/scheduleurm_exit_t46158_[0-9a-f]{24}[.]status"
MARKER = r"[0-9]{18,19}:[0-9]+:[0-9]+"


def bind(item, intent, receipt, row, events):
    """Only the exact first launch timeout can supply the earlier status binding."""
    if ((item["case"],item["node"],item["shard"],item["shard_task_id"],item["output"])
            != (CASE,NODE,SHARD,"t46153",OUTPUT) or wave.require_intent(item,intent,True) != START
            or receipt != dict(item,state=wave.c.original.SUBMITTED,task_id=TASK,
                               result_sync=False,scientific_acceptance=False)
            or row.get("log_path") not in (None,"","/tmp/sched_t46158.log")):
        raise ValueError("different original shard check")
    wave.edge.maps.match(row, item, TASK)
    retries = [e for e in events if e["type"] == "task_launch_retry" and e["payload"].get("task_id") == TASK]
    if not retries or retries[0]["ts"] != STAMP or retries[0]["payload"]["attempt"] != 1:
        raise ValueError("original timeout missing")
    message = retries[0]["payload"]["error"]
    paths = set(re.findall(STATUS, message))
    markers = re.findall("SCHEDULEURM_LAUNCH_TOKEN=("+MARKER+");",message)
    # Scheduleurm adds Python unbuffered output to the original check, not a new invocation.
    argv = shlex.split(item["cmd"])
    argv.insert(argv.index("-B"), "-u")
    if (len(paths) != 1 or len(markers) != 1
            or any(x not in message for x in (NODE, "timed out", "setsid", item["cwd"],
                                             "SCHEDULEURM_TASK_ID=t46158;", shlex.join(argv)))):
        raise ValueError("not the original worker launch timeout")
    first, marker = paths.pop(), markers[0]
    ack, token = row.get("exit_status_path") or "", row.get("exit_status_token") or ""
    if (first+".launch" not in message or bool(ack) != bool(token)
            or (ack and (not re.fullmatch(STATUS,ack) or not re.fullmatch(MARKER,token)
                         or (ack == first) != (marker == token)))):
        raise ValueError("inconsistent launch binding")
    # Even if the scheduler later resets its retry count, preserve any further
    # uncertainty. Do not treat a missing file as evidence of non-delivery.
    local = dict(task_id=TASK, node=NODE, case=CASE, shard=SHARD, shard_task_id="t46153",
                 output=OUTPUT, status=row["status"], exit_code=row.get("exit_code"),
                 timeout_attempt=1, event_epoch=STAMP, queue_binding=bool(ack),
                 subsequent_retry_epochs=[e["ts"] for e in retries[1:]],
                 launch_ack_uncertain=bool(row.get("launch_ack_uncertain")),
                 launch_fail_count=row.get("launch_fail_count"), read_only=True)
    return local, (first, marker, ack, token)


def prepare():
    """Local proof only; transient status arguments must not be printed or persisted."""
    req = wave.original_range(CASE,4,0,24)
    item = wave.check.descriptor(wave.binding.checked_input(req))
    def read(label):
        return wave.read(wave.check.path(KEY,label))
    intent, receipt = read("submission_intent"), read("receipt")
    if receipt != read("submit.disposition") or wave.require_intent(item,intent,True) != START:
        raise ValueError("different submission")
    row = wave.records.exact_queue_records([TASK])[TASK]
    with wave.WATCH.open("rb") as stream:
        stream.seek(START)
        return bind(item, intent, receipt, row, (json.loads(line) for line in stream if TASK.encode() in line))


def metadata():
    """Node side: stat the log and publication; open only launch/exit and recorded PID metadata."""
    import json, math, os, re, socket, sys, time
    from pathlib import Path
    timed, prior, ack, current = sys.argv[1:]
    if (socket.gethostname().split(".",1)[0],os.getuid(),os.getgid()) != ("node003",1004,1008):
        raise ValueError("different check host or account")
    def stat(p):
        try:
            s = p.stat()
        except FileNotFoundError:
            return None
        if s.st_uid != 1004 or not p.is_file():
            raise ValueError("wrong file")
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
    names = {timed,ack} - {""}
    for suffix in (".status",".status.launch"):
        for p in Path("/tmp").glob("scheduleurm_exit_t46158_*"+suffix):
            names.add(str(p).removesuffix(".launch"))
            if len(names) > 12:
                raise ValueError("attempt inventory exceeds bound")
    attempts = []
    for name in sorted(names):
        if not re.fullmatch(STATUS,name):
            raise ValueError("other task")
        marker = prior if name == timed else current if name == ack else None
        record = dict(timeout_attempt_1=name==timed,queue_binding=name==ack,launch=None,exit=None)
        start = small(Path(name+".launch"))
        if start is not None:
            fields = re.fullmatch(r"PID=(\d+)\nSTARTED_AT=([0-9.]+)(?:\nSTART_TICKS=(\d+))?",start)
            if not fields or int(fields[1]) <= 0 or not 0 < float(fields[2]) < math.inf:
                raise ValueError("invalid launch record")
            record["launch"] = dict(pid=int(fields[1]),started=float(fields[2]),process=process(fields[1],fields[3]))
        end = small(Path(name))
        if end is not None:
            code,epoch,key = end.split(chr(9))
            if not key or not 0 < float(epoch) < math.inf:
                raise ValueError("invalid exit record")
            record["exit"] = dict(code=int(code),epoch=float(epoch),marker_matches=key==marker if marker else None)
        attempts.append(record)
    out = Path(OUTPUT)
    return dict(task_id="t46158",node="node003",case="L1__full_training",shard="k0004_0000_0024",
                shard_task_id="t46153",output=OUTPUT,attempts=attempts,directory=out.is_dir(),
                summary=stat(out/"complete.json"),log=stat(Path("/tmp/sched_t46158.log")),
                observed_epoch=time.time(),data_read=False,remote_writes=False,scientific_acceptance=False)


def source():
    return (f"import json\nSTATUS={STATUS!r}\nOUTPUT={OUTPUT!r}\n" + inspect.getsource(metadata)
            + "\nprint(json.dumps(metadata(),allow_nan=False))\n")


def disposition(local, result):
    attempts = result["attempts"]
    if (any(result[k] != local[k] for k in ("task_id","node","case","shard","shard_task_id","output"))
            or any(result[k] is not False for k in ("data_read","remote_writes","scientific_acceptance"))
            or sum(a["timeout_attempt_1"] for a in attempts) != 1
            or sum(a["queue_binding"] for a in attempts) != int(local["queue_binding"])):
        raise ValueError("incomplete attribution metadata")
    return dict(result,local=local,state="HOLD_ORIGINAL_LAUNCH_METADATA_ONLY",
                unbound_attempts=sum(not a["timeout_attempt_1"] and not a["queue_binding"] for a in attempts),
                writer_resolved=False,retry_authorized=False)


def record(label):
    return wave.c.LOCAL/"logs"/(NAME+"."+label+".json")


def save(label, value):
    with record(label).open("x", encoding="utf-8") as out:
        json.dump(value,out,allow_nan=False,sort_keys=True)
        out.write("\n")


def observe():
    if (len(sys.argv) != 1 or Path.cwd().resolve() != wave.c.LOCAL.resolve()
            or any(record(k).exists() for k in ("intent","result","disposition"))
            or any(wave.check.path(KEY,k).exists() for k in ("readback_intent","readback_result",
                                                             "first_copy","collect.disposition"))
            or (wave.c.LOCAL/(wave.check.BASE+"_originals")/CASE/SHARD).exists()):
        raise RuntimeError("observation consumed or collection started")
    review = wave.read("logs/"+NAME+"_independent_review.json")
    tests = wave.read("logs/"+NAME+"_tests.json")
    if ((review["independent"],review["observer"]) != ("PASS","scripts/revision/"+NAME+".py")
            or (tests["main"],tests["python_exit"],tests["test_module"]) != ("PASS",0,"tests.test_"+NAME)):
        raise RuntimeError("review and tests required")
    local,args = prepare()
    command = wave.access.transport.python_command(source(),*args,environment=wave.c.ENV)
    save("intent",local)
    with wave.access.KeyObservationSession(wave.c.protocol.keys()) as session:
        reply = session.node(NODE,command,timeout=35)
        save("result",dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,
                           stdout=reply.stdout,stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:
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
