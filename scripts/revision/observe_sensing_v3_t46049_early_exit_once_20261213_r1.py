"""Bind the earlier t46049 exit once. No queue access, scoring or normal receipt."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import sys

import observe_sensing_v3_t46049_collision_once_20261213_r1 as old

c, TASK, NODE = old.c, old.TASK, old.NODE
WATCHER = Path("C:/Users/Liang/Documents/Codex/tools/scheduleurm/state/logs/watcher.log")
OFFSET, LENGTH = 941248551, 11013  # task-specific bytes of line 275089, excluding newline
BASE = "logs/sensing_v3_t46049_early_exit_20261213_r1"
TARGET = c.LOCAL / (BASE + "_candidate")


def early_path(stream, item):
    """Never export the launch marker. Use Scheduleurm's existing status naming rule."""
    stream.seek(OFFSET)
    text = stream.read(LENGTH).decode("utf-8")
    markers = re.findall(r"[0-9]{18,19}:[0-9]+:[0-9]+", text)
    paths = re.findall(r"/tmp/scheduleurm_exit_t46049_[a-f0-9]{24}[.]status", text)
    command = item["cmd"].replace("python -B", "python -u -B")
    if (len(text.encode()) != LENGTH or "\n" in text
            or not re.search(r"\bt46049\b.*error.*launch.*exception.*Command.*ssh", text[:135], re.I)
            or "timed out" not in text or text.count("node002") != 1 or item["cwd"] not in text
            or text.count(command) != 1 or text.count("SCHEDULEURM_TASK_ID=t46049;") != 1
            or len(markers) != 2 or markers[0] != markers[1]
            or text.count("SCHEDULEURM_LAUNCH_TOKEN=" + markers[0] + ";") != 1
            or len(paths) != 8 or len(set(paths)) != 1 or text.count(paths[0] + ".launch") != 5
            or paths[0] != "/tmp/scheduleurm_exit_t46049_" + hashlib.sha256(
                markers[0].encode()).hexdigest()[:24] + ".status"):
        raise ValueError("original t46049 command and launch-path binding not established")
    return paths[0]


def prior(item, receipt, attempt, retained, decision, reviewed):
    if (receipt != dict(item, state=c.original.SUBMITTED, task_id=TASK, result_sync=False,
                        scientific_acceptance=False)
            or attempt != dict(task=TASK, node=NODE, output=item["output"], read_only=True)
            or retained["returncode"] != 0 or retained["stderr"]
            or reviewed["independent"] != "PASS" or reviewed["record"]["remote_pids"] != [77610]
            or (reviewed["record"]["task_id"], reviewed["record"]["node"],
                reviewed["record"]["exit_code"]) != (TASK, NODE, 1)):
        raise ValueError("prior t46049 attempt differs")
    obs = json.loads(retained["stdout"])
    if (old.disposition(obs) != decision or len(obs["statuses"]) != 2
            or len(decision["other_unbound_statuses"]) != 1
            or (obs["summary"]["uid"], obs["summary"]["size"], obs["forecast"]["uid"],
                obs["forecast"]["size"]) != (1004, 4849, 1004, 17736)):
        raise ValueError("collision metadata incomplete or changed")
    first = decision["other_unbound_statuses"][0]
    last = next(s for s in obs["statuses"] if s["acknowledged"])
    if first["code"] != 0 or not 0 < first["time"] < last["time"]:
        raise ValueError("earlier successful exit not identified")
    return dict(early=first["time"], last=last["time"], summary=obs["summary"])


SOURCE = r"""
import base64,hashlib,json,os,re,socket,sys
from pathlib import Path
def read(path, limit):
    if path.stat().st_uid != 1004:
        raise ValueError
    with path.open('rb') as stream:
        body=stream.read(limit+1)
    if not 0<len(body)<=limit:
        raise ValueError
    return body
result=dict(task_id='t46049',node='node002',early_bound=False,scientific_acceptance=False)
try:
    path,known,expected=sys.argv[1:]
    known,expected=json.loads(known),json.loads(expected)
    if ((socket.gethostname().split('.')[0],os.getuid(),os.getgid())!=('node002',1004,1008)
            or not re.fullmatch('/tmp/scheduleurm_exit_t46049_[0-9a-f]{24}[.]status',path)):
        raise ValueError
    launch=read(Path(path+'.launch'),4096).decode().strip()
    m=re.fullmatch(r'PID=(\d+)\nSTARTED_AT=([0-9.]+)(?:\nSTART_TICKS=(\d+))?',launch)
    if not m or int(m[1]) in (0,77610) or (m[3] and int(m[3])<=0):
        raise ValueError
    start=float(m[2])
    code,when,marker=read(Path(path),4096).decode().strip().split(chr(9))
    if (code!='0' or not 0<start<float(when)==known['early']<known['last']
            or not re.fullmatch(r'[0-9]{18,19}:[0-9]+:[0-9]+',marker)
            or path!='/tmp/scheduleurm_exit_t46049_'+hashlib.sha256(marker.encode()).hexdigest()[:24]+'.status'):
        raise ValueError
    result.update(early_bound=True,distinct_pid=True,original_exit_code=0,
                  exit_time=float(when),elapsed_to_exit=float(when)-start)
    # The shared volume's mtime is not a node-clock launch timestamp.
    summary=Path(expected['spec']['complete'])
    s=summary.stat()
    if dict(size=s.st_size,uid=s.st_uid,mtime=s.st_mtime)!=known['summary']:
        raise ValueError
    body=read(summary,4849)
    report=json.loads(body)
    if (len(body)!=4849 or set(report)!=set(expected)|{'max_rss_kib','elapsed_seconds'}
            or any(type(report[k]) is not type(v) or report[k]!=v for k,v in expected.items())
            or not 0<report['elapsed_seconds']<=min(3600,float(when)-start)
            or not 0<report['max_rss_kib']<=4096*1024):
        raise ValueError
    result.update(summary_base64=base64.b64encode(body).decode('ascii'))
except Exception:
    print(json.dumps(result,allow_nan=False))
    sys.exit(2)
print(json.dumps(result,allow_nan=False))
"""


def copy_candidate(result, known, expected):
    if ((result["task_id"], result["node"], result["original_exit_code"], result["exit_time"])
            != (TASK, NODE, 0, known["early"]) or result["early_bound"] is not True
            or result["distinct_pid"] is not True or result["scientific_acceptance"] is not False):
        raise ValueError("earlier launch not bound")
    body = base64.b64decode(result["summary_base64"], validate=True)
    report = json.loads(body)
    if (len(body) != 4849 or set(report) != set(expected) | {"max_rss_kib", "elapsed_seconds"}
            or any(type(report[k]) is not type(v) or report[k] != v for k, v in expected.items())
            or not 0 < report["elapsed_seconds"] <= min(3600, result["elapsed_to_exit"])
            or not 0 < report["max_rss_kib"] <= 4096*1024):
        raise ValueError("candidate summary differs")
    dest = TARGET / "complete.json"
    with dest.open("xb") as f:
        f.write(body)
    if dest.read_bytes() != body:
        raise ValueError("candidate first copy differs")
    return dict(state="EARLY_EXIT_BOUND_CANDIDATE_ONLY", task_id=TASK, node=NODE,
                earlier_exit=0, acknowledged_exit=1, first_copy_bytes_compared=True,
                candidate=dest.relative_to(c.LOCAL).as_posix(), candidate_bytes=len(body),
                scientific_acceptance=False, scoring_authorized=False, future_read=False)


def save(name, value):
    with (TARGET / (name + ".json")).open("x", encoding="utf-8") as f:
        json.dump(value, f, sort_keys=True, allow_nan=False)


def observe():
    review = c.read(BASE + "_independent_review.json")
    tests = c.read(BASE + "_tests.json")
    normal = c.LOCAL / "logs" / (c.worker.NAME + "_originals") / "operational/EEA/predict"
    if ((review["independent"], review["observer"]) != ("PASS", "scripts/revision/" + Path(__file__).name)
            or (tests["main"], tests["python_exit"]) != ("PASS", 0)
            or TARGET.exists() or normal.exists() or c.path("EEA", "readback_intent").exists()):
        raise RuntimeError("review required or already attempted")
    item = c.descriptor("EEA", NODE)
    known = prior(item, c.read(c.path("EEA", "receipt")),
                  *(c.read(c.path(old.STAMP, name)) for name in ("intent", "metadata", "disposition")),
                  c.read(old.REVIEW))
    expected = dict(schema=c.worker.NAME, state=c.worker.STATE["predict"], spec=item["spec"],
                    scheduler_task_id=TASK, node=NODE, uid=1004, gid=1008, training=c.reviewed_packet(),
                    runtime=c.worker.RUNTIME, future_read=False, scientific_acceptance=False, artifact_bytes=17736)
    with WATCHER.open("rb", buffering=0) as stream:
        path = early_path(stream, item)
    command = c.access.transport.python_command(SOURCE, path, json.dumps(known), json.dumps(expected),
                                                environment=c.ENV)
    TARGET.mkdir(exist_ok=False)
    save("intent", dict(task_id=TASK, node=NODE, watcher_line=275089, read_only=True, candidate_only=True))
    with c.access.KeyObservationSession(c.protocol.keys()) as session:
        reply = session.node(NODE, command, timeout=35)
        save("reply", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                           stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 12000:
        raise RuntimeError("earlier observation incomplete; hold")
    result = copy_candidate(json.loads(reply.stdout), known, expected)
    save("disposition", result)
    return result


if __name__ == "__main__":
    try:
        if sys.argv[1:] != ["--observe-once"] or Path.cwd().resolve() != c.LOCAL.resolve():
            raise RuntimeError("canonical project and explicit observation required")
        print(json.dumps(observe()))
    except Exception:
        raise SystemExit("t46049 evidence not closed; no further request") from None
    finally:
        for name in c.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
