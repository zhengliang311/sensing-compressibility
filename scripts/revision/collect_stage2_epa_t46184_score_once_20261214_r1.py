"""First t46184 score copy after attribution. The earlier launch delivery remains unknown."""
import base64
import json
import math
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.revision import observe_stage2_epa_t46184_launch_once_20261214_r1 as prior

wave, edge = prior.wave, prior.wave.edge
TASK, NODE, CASE, SHARD, KEY = prior.TASK, prior.NODE, prior.CASE, prior.SHARD, prior.KEY
NAME = Path(__file__).stem
DECISION = "logs/stage2_epa_t46184_launch_reconciliation_20261214_r1.json"
OBSERVATION = f"logs/{prior.NAME}.disposition.json"
PASS = "PASS_ATTRIBUTION_OF_SUCCESSFUL_WRITER_ONLY"
SUCCESS = json.dumps(dict(case=CASE,shard=SHARD,task_id=TASK,state=edge.w.STATE)) + "\n"
TARGET = wave.c.LOCAL/(edge.BASE+"_originals")/CASE/SHARD/"complete.json"


def attribution(decision,meta):
    identity = [TASK,NODE,CASE,SHARD,"t46136"]
    local,queue = meta["local"],decision["queue"]
    log,summary = meta["log"],meta["summary"]
    keys = ("task_id","node","case","shard","map_task_id")
    if (decision["identity"]!=identity or decision["observation"]!=OBSERVATION
            or decision["main"]!=PASS or decision["independent"]!=PASS or decision["local_exit"]!=0
            or any(decision[k] is not False for k in ("scientific_acceptance","retry_authorized","scheduler_change"))
            or (queue["id"],queue["node"],queue["state"],queue["exit"])!=(TASK,NODE,"done",0)
            or queue["deferred"] or queue["original"] is not True):
        raise ValueError("separate writer decisions required")
    if (any([obj[k] for k in keys]!=identity or obj["output"]!=prior.OUTPUT for obj in (local,meta))
            or meta["state"]!="HOLD_ORIGINAL_LAUNCH_METADATA_ONLY" or meta["unbound_attempts"]
            or log!=decision["log"] or summary!=decision["summary"] or not meta["directory"] or len(meta["attempts"])!=2
            or not log or log["bytes"]!=len(SUCCESS.encode("ascii")) or not summary
            or not 0<summary["bytes"]<=32768 or not math.isfinite(summary["mtime"]) or summary["mtime"]<=0
            or local["watch_start"]!=prior.OFFSET or local["queue_started"]!=prior.STARTED
            or local["read_only"] is not True
            or any(meta[k] is not False for k in ("data_read","remote_writes","scientific_acceptance","retry_authorized",
                                                  "writer_resolved"))
            or (local["status"],local["exit_code"],local["event_epoch"],local["ack_epoch"])
            != ("done",0,prior.RETRY,prior.ACK) or local["first_delivery_unknown"] is not True):
        raise ValueError("different attribution observation")
    first, = [a for a in meta["attempts"] if a["timeout_attempt_1"] and not a["queue_binding"]]
    last, = [a for a in meta["attempts"] if a["queue_binding"] and not a["timeout_attempt_1"]]
    launch,end = last["launch"],last["exit"]
    # Only launch, exit and /tmp share the node clock. The publication is on shared storage.
    if (first["launch"] is not None or first["exit"] is not None or not launch or not end
            or launch["process"]!="PID_ABSENT"
            or end["marker_matches"] is not True or end["code"]!=0
            or (launch["started"],end["epoch"])!=(decision["node_started"],decision["node_exit"])
            or not 0<launch["started"]<=log["mtime"]<=end["epoch"]<=meta["observed_epoch"]
            or end["epoch"]<=launch["started"]):
        raise ValueError("original acknowledged launch/exit unavailable")
    return dict(decision=DECISION,observation=OBSERVATION,first_launch_delivery="UNKNOWN",
                successful_writer="LATER_ACKNOWLEDGED_ATTEMPT",node_seconds=end["epoch"]-launch["started"],
                log=log,summary=summary,original_exit_code=0,original_exit_token_matches=True,exit_reread=False)


def prepare():
    """Local records only: no replay of the observation and no live queue lookup."""
    meta = wave.read(OBSERVATION)
    reply = wave.read(prior.record("result"))
    if (reply["returncode"] or reply["stderr"]
            or prior.disposition(wave.read(prior.record("intent")),json.loads(reply["stdout"])) != meta):
        raise ValueError("incomplete or different original metadata observation")
    evidence = attribution(wave.read(DECISION),meta)
    req = wave.original_range(CASE,47,355,566)
    item = wave.binding.score_descriptor(req,NODE)
    receipt = wave.read(edge.path(KEY,"receipt"))
    if (wave.require_intent(item,wave.read(edge.path(KEY,"submission_intent")),False)!=prior.OFFSET
            or (item["node"],item["shard"],item["map_task_id"],item["output"])!=(NODE,SHARD,"t46136",prior.OUTPUT)
            or receipt!=dict(item,state=wave.c.original.SUBMITTED,task_id=TASK,
                             result_sync=False,scientific_acceptance=False)
            or receipt!=wave.read(edge.path(KEY,"submit.disposition"))):
        raise ValueError("different original score")
    return edge.w.expected(CASE,req,TASK,NODE),evidence


SOURCE = r"""
import base64,json,os,socket,stat
from pathlib import Path
if (socket.gethostname().split(".",1)[0],os.getuid(),os.getgid())!=("node005",1004,1008):
    raise ValueError("different score node or identity")
def bounded(path,binding):
    p=Path(path)
    s=p.stat()
    n=binding["bytes"]
    if not stat.S_ISREG(s.st_mode) or s.st_uid!=1004 or (s.st_size,s.st_mtime)!=(n,binding["mtime"]):
        raise ValueError("different original file")
    with p.open("rb") as f:body=f.read(n+1)
    if len(body)!=n:raise ValueError("wrong original length")
    return body
log,summary=%r,%r
line=bounded("/tmp/sched_t46184.log",log)
if line!=%r:raise ValueError("different score completion line")
path=%r
body=bounded(path,summary)
print(json.dumps(dict(state="T46184_ORIGINAL_SCORE_AND_SUCCESS_LINE",task_id="t46184",node="node005",
    log=log,success_line=line.decode("ascii"),remote_path=path,summary=summary,
    data_base64=base64.b64encode(body).decode())))
"""


def source(evidence):
    return SOURCE % (evidence["log"],evidence["summary"],SUCCESS.encode("ascii"),prior.OUTPUT+"/complete.json")


def checked_body(value,wanted,evidence):
    if ((value["state"],value["task_id"],value["node"],value["remote_path"]) !=
            ("T46184_ORIGINAL_SCORE_AND_SUCCESS_LINE",TASK,NODE,prior.OUTPUT+"/complete.json")
            or value["log"]!=evidence["log"] or value["success_line"]!=SUCCESS or value["summary"]!=evidence["summary"]):
        raise ValueError("wrong log, score identity or publication")
    body = base64.b64decode(value["data_base64"],validate=True)
    if len(body)!=evidence["summary"]["bytes"]:
        raise ValueError("wrong score length")
    report = json.loads(body)
    edge.check_summary(report,wanted)
    if report["elapsed_seconds"]>evidence["node_seconds"]:
        raise ValueError("score exceeds acknowledged attempt duration")
    return body


def collect():
    if (len(sys.argv)!=1 or Path.cwd().resolve()!=wave.c.LOCAL.resolve() or TARGET.parent.exists()
            or any(edge.path(KEY,k).exists() for k in ("readback_intent","readback_result","first_copy",
                                                       "collect.disposition","main_acceptance","independent_acceptance"))):
        raise RuntimeError("score intake consumed or unavailable")
    wave.reviewed()
    review = wave.read("logs/"+NAME+"_independent_review.json")
    tests = wave.read("logs/"+NAME+"_tests.json")
    if ((review["independent"],review["controller"])!=("PASS","scripts/revision/"+NAME+".py")
            or (tests["main"],tests["python_exit"],tests["test_module"])!=("PASS",0,"scripts.revision.test_"+NAME)):
        raise RuntimeError("specific first-copy review and tests required")
    wanted,evidence = prepare()
    command = wave.access.transport.python_command(source(evidence),environment=wave.c.ENV)
    edge.save(KEY,"readback_intent",dict(task_id=TASK,node=NODE,expected=wanted,attribution=evidence,
                                         controller=NAME,log=evidence["log"],summary=evidence["summary"]))
    try:
        with wave.access.KeyObservationSession(wave.c.protocol.keys()) as session:
            value = edge.retain(KEY,"readback_result",session.node(NODE,command,timeout=35),session.selected_gateway)
        body = checked_body(value,wanted,evidence)
        TARGET.parent.mkdir(parents=True,exist_ok=False)
        with TARGET.open("xb") as out:
            out.write(body)
        if TARGET.read_bytes()!=body:
            raise RuntimeError("score first copy differs")
        result = dict(state="SHARD_FIRST_COPY_PENDING_STORED_CHECK",task_id=TASK,node=NODE,case=CASE,shard=SHARD,
                      pilot_task_id=wanted["pilot_task_id"],verification_task_id=wanted["verification_task_id"],
                      map_task_id=wanted["map_task_id"],original=TARGET.relative_to(wave.c.LOCAL).as_posix(),
                      original_bytes=len(body),original_exit_code=evidence["original_exit_code"],
                      original_exit_token_matches=evidence["original_exit_token_matches"],
                      first_copy_bytes_compared=True,scientific_acceptance=False)
        edge.save(KEY,"first_copy",result)
    except Exception as exc:
        edge.save(KEY,"collect.disposition",dict(state="HOLD_NO_REPLAY",task_id=TASK,error_type=type(exc).__name__))
        raise
    edge.save(KEY,"collect.disposition",result)
    return result


if __name__ == "__main__":
    try:
        print(json.dumps(collect(),allow_nan=False))
    except Exception as exc:
        print(json.dumps(dict(state="HOLD_NO_REPLAY",error_type=type(exc).__name__)))
        raise SystemExit(2)
    finally:
        for key in wave.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key,None)
