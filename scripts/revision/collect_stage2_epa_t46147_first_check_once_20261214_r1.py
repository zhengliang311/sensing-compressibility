"""Read only the missing 908-byte L2 verification summary. Both exits are already held."""
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.revision import submit_stage2_epa_scenario_stored_once_20261213_r1 as stored

TASK, NODE, CASE = "t46147", "node001", "L2__full_training"
NAME = Path(__file__).stem
PRIOR = "logs/observe_stage2_epa_t46147_launch_once_20261214_r1.disposition.json"
BASE = stored.c.LOCAL / "logs" / NAME
TARGET = BASE.with_name(NAME + "_isolated") / "complete.json"


def evidence(meta, crash):
    """Compare times only within node001; the publication is on a different filesystem."""
    if ((meta["task_id"], meta["case"], meta["node"], meta["output"], meta["state"]) !=
            (TASK, CASE, NODE, str(stored.w.OUTPUT/CASE), "HOLD_ORIGINAL_LAUNCH_METADATA_ONLY")
            or meta["unbound_attempts"] or len(meta["attempts"]) != 2
            or meta["summary"]["bytes"] != 908 or meta["log"]["bytes"] != 669):
        raise ValueError("wrong original check")
    first, = [a for a in meta["attempts"] if a["timeout_attempt_1"] and not a["queue_binding"]]
    last, = [a for a in meta["attempts"] if not a["timeout_attempt_1"] and a["queue_binding"]]
    if (any(a["exit"]["marker_matches"] is not True or a["launch"]["process"] != "PID_ABSENT"
            for a in (first, last)) or (first["exit"]["code"], last["exit"]["code"]) != (0, 1)
            or not first["launch"]["started"] < first["exit"]["epoch"] < last["launch"]["started"]
            <= meta["log"]["mtime"] <= last["exit"]["epoch"]):
        raise ValueError("two distinct matched launch outcomes required")
    p = crash["payload"]
    tail = p["tail"].strip()
    if ((crash["ts"], crash["type"], p["id"], p["node"], p["log_size"]) !=
            (1797191634.2977178, "task_crashed", TASK, NODE, 669)
            or stored.w.NAME + '.py", line 147, in main' not in tail
            or "raise FileExistsError(target)" not in tail
            or not tail.endswith("FileExistsError: " + meta["output"])):
        raise ValueError("later attempt did not stop at the occupied output check")
    return first["exit"]["epoch"] - first["launch"]["started"]


SOURCE = r"""
import base64,json,os,socket,sys
from pathlib import Path
out,prior=sys.argv[1],json.loads(sys.argv[2])
if (socket.gethostname().split(".",1)[0],os.getuid(),os.getgid())!=("node001",1004,1008):
    raise ValueError("wrong verification node")
p=Path(out)/"complete.json"
s=p.stat()
if s.st_uid!=1004 or not p.is_file() or dict(bytes=s.st_size,mtime=s.st_mtime)!=prior:
    raise ValueError("changed verification summary")
with p.open("rb") as f:b=f.read(909)
if len(b)!=908:raise ValueError("wrong summary size")
print(json.dumps(dict(node="node001",body=base64.b64encode(b).decode())))
"""


def checked_body(value, wanted, duration):
    body = base64.b64decode(value["body"], validate=True)
    if value["node"] != NODE or len(body) != 908:
        raise ValueError("wrong bounded copy")
    report = json.loads(body)
    stored.check_summary(report, wanted)
    if not 0 < report["elapsed_seconds"] <= duration:
        raise ValueError("duration incompatible with first exit")
    return body


def save(label, value):
    with BASE.with_suffix("."+label+".json").open("x", encoding="utf-8") as out:
        json.dump(value, out, allow_nan=False, sort_keys=True)
        out.write("\n")


def collect():
    if (len(sys.argv) != 1 or Path.cwd().resolve() != stored.c.LOCAL.resolve() or TARGET.parent.exists()
            or list(BASE.parent.glob(NAME+".*.json"))
            or any(stored.path(CASE, k).exists() for k in ("readback_intent", "readback_result", "first_copy",
                                                          "collect.disposition"))):
        raise RuntimeError("first summary slot unavailable")
    stored.reviewed()
    review = stored.read("logs/"+NAME+"_independent_review.json")
    if (review["controller"], review["independent"], review["test_module"], review["python_exit"]) != (
            "scripts/revision/"+NAME+".py", "PASS", "tests.test_"+NAME, 0):
        raise RuntimeError("new isolated collection review and tests required")
    meta = stored.read(PRIOR)
    with stored.WATCH.open("rb") as stream:
        stream.seek(945508977)
        duration = evidence(meta, json.loads(stream.readline(16384)))
    bound = stored.source(CASE)
    item = stored.descriptor(bound)
    row = stored.records.exact_queue_records([TASK])[TASK]
    stored.match(row, item, TASK)
    if (stored.read(stored.path(CASE, "receipt")) != dict(item, state=stored.c.original.SUBMITTED,
            task_id=TASK, result_sync=False, scientific_acceptance=False)
            or (row["node"], row["status"], row["exit_code"], row["started_at"], row["finished_at"]) !=
            (NODE, "failed", 1, 1797191521.3611796, 1797191521.6924)
            or row.get("terminal_transition_deferred") or item["source_task"] != "t46143"
            or item["output"] != meta["output"]
            or (bound["first_copy"]["original_bytes"], bound["expected"]["detail_bytes"]) != (14630, 366527)):
        raise ValueError("different original launch, inputs or receipt")
    wanted = stored.w.expected(CASE, TASK, NODE, "t46143", 14630, 366527)
    cmd = stored.access.transport.python_command(SOURCE, item["output"], stored.compact(meta["summary"]),
                                                  environment=stored.c.ENV)
    save("intent", dict(task_id=TASK, prior=PRIOR, read_only=True, node=NODE, case=CASE))
    with stored.access.KeyObservationSession(stored.c.protocol.keys()) as session:
        reply = session.node(NODE, cmd, timeout=35)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                            stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 2048:
        raise RuntimeError("incomplete original summary")
    body = checked_body(json.loads(reply.stdout), wanted, duration)
    TARGET.parent.mkdir(exist_ok=False)
    with TARGET.open("xb") as stream:
        stream.write(body)
    if TARGET.read_bytes() != body:
        raise RuntimeError("different first copy")
    result = dict(task_id=TASK, case=CASE, node=NODE, source_task="t46143", prior=PRIOR,
                  first_exit=0, scheduler_exit=1, later_failure="FileExistsError_before_verification",
                  original=TARGET.relative_to(stored.c.LOCAL).as_posix(), original_bytes=len(body),
                  first_copy_bytes_compared=True, state="ISOLATED_FIRST_CHECK_PENDING_REVIEW",
                  scientific_acceptance=False, retry_authorized=False)
    save("disposition", result)
    return result


if __name__ == "__main__":
    try:
        print(json.dumps(collect()))
    except Exception as exc:
        print(json.dumps(dict(state="HOLD_NO_REPLAY", error_type=type(exc).__name__)))
        raise SystemExit(2)
    finally:
        for key in stored.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key, None)
