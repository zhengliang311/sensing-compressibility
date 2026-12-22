"""Only the missing t46158 check summary. The first launch delivery remains unknown."""
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.revision import observe_stage2_epa_t46158_launch_once_20261214_r1 as prior

wave = prior.wave
check = wave.check
TASK, NODE, CASE, SHARD, KEY = prior.TASK, prior.NODE, prior.CASE, prior.SHARD, prior.KEY
NAME = Path(__file__).stem
DECISION = "logs/stage2_epa_t46158_launch_reconciliation_20261214_0449_r1.json"
OBSERVATION = f"logs/{prior.NAME}.disposition.json"
PASS = "PASS_ATTRIBUTION_OF_SUCCESSFUL_WRITER_ONLY"
SUMMARY = dict(bytes=1239, mtime=1797194533.094803)
TARGET = wave.c.LOCAL / (check.BASE+"_originals") / CASE / SHARD / "complete.json"


def attribution(decision, meta):
    """The acknowledged attempt wrote exclusively; do not infer a single execution."""
    identity = [TASK, NODE, CASE, SHARD, "t46153"]
    local, queue = meta["local"], decision["queue"]
    keys = ("task_id", "node", "case", "shard", "shard_task_id")
    if (decision["identity"] != identity or decision["observation"] != OBSERVATION
            or decision["main"] != PASS or decision["independent"] != PASS or decision["local_exit"] != 0
            or any(decision[k] is not False for k in ("scientific_acceptance", "retry_authorized", "scheduler_change"))
            or (queue["id"],queue["node"],queue["state"],queue["exit"]) != (TASK,NODE,"done",0)
            or queue["deferred"] or queue["original"] is not True):
        raise ValueError("no separate successful-writer attribution")
    if (any([obj[k] for k in keys] != identity or obj["output"] != prior.OUTPUT for obj in (meta,local))
            or meta["state"] != "HOLD_ORIGINAL_LAUNCH_METADATA_ONLY" or meta["unbound_attempts"]
            or meta["summary"] != SUMMARY or not meta["directory"] or len(meta["attempts"]) != 2
            or (local["status"],local["exit_code"],local["event_epoch"]) != ("done",0,prior.STAMP)
            or not local["queue_binding"] or local["subsequent_retry_epochs"] or local["launch_ack_uncertain"]):
        raise ValueError("different prior observation")
    first, = [a for a in meta["attempts"] if a["timeout_attempt_1"] and not a["queue_binding"]]
    last, = [a for a in meta["attempts"] if a["queue_binding"] and not a["timeout_attempt_1"]]
    if (first["launch"] is not None or first["exit"] is not None or last["launch"]["process"] != "PID_ABSENT"
            or last["exit"]["marker_matches"] is not True or last["exit"]["code"] != 0
            or not last["launch"]["started"] <= meta["log"]["mtime"] <= last["exit"]["epoch"]):
        raise ValueError("different launch or original exit")
    duration = last["exit"]["epoch"] - last["launch"]["started"]
    if not duration > 0:
        raise ValueError("no positive node-local duration")
    return dict(decision=DECISION, observation=OBSERVATION, first_launch_delivery="UNKNOWN",
                successful_writer="LATER_ACKNOWLEDGED_ATTEMPT", node_seconds=duration,
                original_exit_code=0, original_exit_token_matches=True, exit_reread=False)


def prepare():
    """Only project records; neither queue nor watcher nor remote access."""
    evidence = attribution(wave.read(DECISION), wave.read(OBSERVATION))
    original = wave.binding.checked_input(wave.original_range(CASE,4,0,24))
    item = check.descriptor(original)
    receipt = wave.read(check.path(KEY,"receipt"))
    if (wave.require_intent(item,wave.read(check.path(KEY,"submission_intent")),True) != prior.START
            or (item["node"],item["shard"],item["shard_task_id"],item["output"]) != (NODE,SHARD,"t46153",prior.OUTPUT)
            or receipt != dict(item,state=wave.c.original.SUBMITTED,task_id=TASK,
                               result_sync=False,scientific_acceptance=False)
            or receipt != wave.read(check.path(KEY,"submit.disposition"))):
        raise ValueError("different original check")
    wanted = dict(check.w.specification(original,wave.edge.w)["expected_complete"], scheduler_task_id=TASK)
    return wanted, evidence


SOURCE = r"""
import base64,json,os,socket,stat
from pathlib import Path
if (socket.gethostname().split(".",1)[0],os.getuid(),os.getgid())!=("node003",1004,1008):
    raise ValueError("different check node or identity")
p=Path(%r)
s=p.stat()
if not stat.S_ISREG(s.st_mode) or s.st_uid!=1004 or (s.st_size,s.st_mtime)!=(1239,%r):
    raise ValueError("different check summary")
with p.open("rb") as f:body=f.read(1240)
if len(body)!=1239:raise ValueError("wrong report length")
print(json.dumps(dict(state="T46158_ORIGINAL_SUMMARY_ONLY",task_id="t46158",node="node003",
    remote_path=str(p),bytes=len(body),mtime=s.st_mtime,data_base64=base64.b64encode(body).decode())))
""" % (prior.OUTPUT+"/complete.json", SUMMARY["mtime"])


def checked_body(value, wanted, evidence):
    if ((value["state"], value["task_id"], value["node"], value["remote_path"]) !=
            ("T46158_ORIGINAL_SUMMARY_ONLY", TASK, NODE, prior.OUTPUT+"/complete.json")
            or any(value[k] != v for k,v in SUMMARY.items())):
        raise ValueError("different original summary")
    body = base64.b64decode(value["data_base64"], validate=True)
    if len(body) != SUMMARY["bytes"]:
        raise ValueError("different byte count")
    report = json.loads(body)
    check.check_summary(report, wanted)
    if report["elapsed_seconds"] > evidence["node_seconds"]:
        raise ValueError("verification longer than the acknowledged attempt")
    return body


def collect():
    if (len(sys.argv) != 1 or Path.cwd().resolve() != wave.c.LOCAL.resolve() or TARGET.parent.exists()
            or any(check.path(KEY,k).exists() for k in ("readback_intent","readback_result","first_copy",
                                                        "collect.disposition","main_acceptance","independent_acceptance"))):
        raise RuntimeError("original check first copy not available")
    wave.reviewed()
    review = wave.read("logs/"+NAME+"_independent_review.json")
    tests = wave.read("logs/"+NAME+"_tests.json")
    if ((review["independent"],review["controller"]) != ("PASS","scripts/revision/"+NAME+".py")
            or (tests["main"],tests["python_exit"],tests["test_module"]) != ("PASS",0,"tests.test_"+NAME)):
        raise RuntimeError("specific first-copy review and tests required")
    wanted,evidence = prepare()
    command = wave.access.transport.python_command(SOURCE, environment=wave.c.ENV)
    check.save(KEY,"readback_intent",dict(task_id=TASK,node=NODE,expected=wanted,attribution=evidence,
                                          controller=NAME,summary=SUMMARY))
    try:
        with wave.access.KeyObservationSession(wave.c.protocol.keys()) as session:
            value = check.retain(KEY,"readback_result",session.node(NODE,command,timeout=35),session.selected_gateway)
        body = checked_body(value,wanted,evidence)
        TARGET.parent.mkdir(parents=True,exist_ok=False)
        with TARGET.open("xb") as out:
            out.write(body)
        if TARGET.read_bytes() != body:
            raise RuntimeError("check first copy differs")
        result = dict(state="SHARD_CHECK_FIRST_COPY_PENDING_ACCEPTANCE",task_id=TASK,
                      shard_task_id=wanted["task_id"],node=NODE,case=CASE,shard=SHARD,
                      pilot_task_id=wanted["pilot_task_id"],verification_task_id=wanted["verification_task_id"],
                      map_task_id=wanted["map_task_id"],original=TARGET.relative_to(wave.c.LOCAL).as_posix(),
                      original_bytes=len(body),original_exit_code=evidence["original_exit_code"],
                      original_exit_token_matches=evidence["original_exit_token_matches"],
                      first_copy_bytes_compared=True,scientific_acceptance=False)
        check.save(KEY,"first_copy",result)
    except Exception as exc:
        check.save(KEY,"collect.disposition",dict(state="HOLD_NO_REPLAY",task_id=TASK,error_type=type(exc).__name__))
        raise
    check.save(KEY,"collect.disposition",result)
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
