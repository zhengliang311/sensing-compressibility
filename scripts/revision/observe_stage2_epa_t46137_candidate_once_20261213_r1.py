"""Only the missing log classification and isolated small candidate for t46137.

The two launch and exit records have already been retained. Do not repeat that
observation. Never issue a normal first-copy receipt or release new work.
"""
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import submit_stage2_epa_placement_fault_map_once_20261213_r1 as maps

NAME = Path(__file__).stem
PRIOR = "logs/observe_stage2_epa_t46137_launch_once_20261213_r1.disposition.json"
CASE, TASK, NODE = "L2__full_training", "t46137", "node005"
TARGET = maps.c.LOCAL/"logs"/(NAME+"_candidate")


def bound(meta):
    """Use only the two retained distinct launches and their matched original exits."""
    first, = [a for a in meta["attempts"] if a["timeout_attempt_2"] and not a["queue_binding"]]
    last, = [a for a in meta["attempts"] if a["queue_binding"] and not a["timeout_attempt_2"]]
    if ((meta["task_id"], meta["node"], meta["case"], meta["output"]) !=
            (TASK, NODE, CASE, str(maps.w.OUTPUT/CASE))
            or meta["state"]!="HOLD_ORIGINAL_LAUNCH_METADATA_ONLY" or meta["writer_resolved"] is not False
            or len(meta["attempts"])!=2 or meta["unbound_attempts"]!=0
            or any(a["exit"]["marker_matches"] is not True or a["launch"]["process"]!="PID_ABSENT"
                   for a in (first,last))
            or (first["exit"]["code"],last["exit"]["code"])!=(0,1)
            or not first["launch"]["started"]<first["exit"]["epoch"]<last["launch"]["started"]<last["exit"]["epoch"]
            or not last["launch"]["started"]<=meta["log"]["mtime"]<=last["exit"]["epoch"]
            or (meta["map_file"]["bytes"],meta["summary"]["bytes"],meta["log"]["bytes"])!=(14101803,3314,648)):
        raise ValueError("unexpected launch or original file evidence")
    return first["exit"]["epoch"]-first["launch"]["started"]


# No raw traceback is copied. A combined guard cannot establish which branch fired.
SOURCE = r"""
import base64,json,os,re,socket,sys
from pathlib import Path
out,meta=Path(sys.argv[1]),json.loads(sys.argv[2])
if (socket.gethostname().split(".",1)[0],os.getuid(),os.getgid())!=("node005",1004,1008):
    raise ValueError("different compute identity")
def check(p,k):
    s=p.stat()
    if s.st_uid!=1004 or not p.is_file() or dict(bytes=s.st_size,mtime=s.st_mtime)!=meta[k]:
        raise ValueError("original file changed")
def small(p,k):
    check(p,k)
    n=meta[k]["bytes"]
    with p.open("rb") as f:b=f.read(n+1)
    if len(b)!=n:raise ValueError("small file changed")
    return b
log=small(Path("/tmp/sched_t46137.log"),"log").decode()
tail=log.strip().splitlines()[-1]
guard=tail=="RuntimeError: wrong map execution context or occupied output"
frames=re.findall(r'stage2_epa_placement_fault_map_worker_20261213_r1\.py", line ([0-9]+)',log)
kind=tail.split(":",1)[0]
check(out/"map.json","map_file")
body=small(out/"complete.json","summary")
print(json.dumps(dict(task_id="t46137",case="L2__full_training",node="node005",
    guard=guard,worker_lines=[int(x) for x in frames],error_type=kind if kind in
    ("RuntimeError","ValueError","FileExistsError","KeyError","ModuleNotFoundError") else "OTHER",
    candidate=base64.b64encode(body).decode(),map_read=False,remote_writes=False)))
"""


def save(label, data):
    with (TARGET.parent/(NAME+"."+label+".json")).open("x", encoding="utf-8") as f:
        json.dump(data, f, sort_keys=True, allow_nan=False)
        f.write("\n")


def observe():
    if (len(sys.argv)!=1 or Path.cwd().resolve()!=maps.c.LOCAL.resolve() or TARGET.exists()
            or list(TARGET.parent.glob(NAME+".*.json"))
            or any(maps.path(CASE,k).exists() for k in ("readback_intent","first_copy"))):
        raise RuntimeError("candidate observation unavailable")
    review = maps.read("logs/"+NAME+"_independent_review.json")
    tests = maps.read("logs/"+NAME+"_tests.json")
    if (review["independent"]!="PASS" or review["observer"]!="scripts/revision/"+NAME+".py"
            or tests["python_exit"]!=0 or tests["test_module"]!="tests.test_"+NAME):
        raise RuntimeError("specific review and tests required")
    prior = maps.read(PRIOR)
    elapsed = bound(prior)
    req = maps.binding.request(CASE)
    item = maps.descriptor(req,CASE,NODE)
    row = maps.records.exact_queue_records([TASK])[TASK]
    maps.match(row,item,TASK)
    if (maps.read(maps.path(CASE,"receipt"))!=dict(item,state=maps.c.original.SUBMITTED,task_id=TASK,
             result_sync=False,scientific_acceptance=False)
            or (row["status"],row["node"],row["exit_code"],row["log_path"])!=("failed",NODE,1,"/tmp/sched_t46137.log")
            or row.get("terminal_transition_deferred")):
        raise RuntimeError("original queue or receipt differs")
    files = {k:prior[k] for k in ("map_file","summary","log")}
    command = maps.access.transport.python_command(SOURCE,item["output"],maps.compact(files),environment=maps.c.ENV)
    save("intent",dict(task_id=TASK,node=NODE,case=CASE,prior=PRIOR,read_only=True))
    with maps.access.KeyObservationSession(maps.c.protocol.keys()) as session:
        reply=session.node(NODE,command,timeout=35)
        save("result",dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,
                           stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>8192:
        raise RuntimeError("incomplete small observation")
    result=json.loads(reply.stdout)
    if (result["task_id"],result["node"],result["case"],result["map_read"],result["remote_writes"])!=(TASK,NODE,CASE,False,False):
        raise ValueError("wrong small response")
    body=base64.b64decode(result.pop("candidate"),validate=True)
    report=json.loads(body)
    if (len(body)!=files["summary"]["bytes"] or report["map_bytes"]!=files["map_file"]["bytes"]
            or not 0<report["elapsed_seconds"]<=elapsed):
        raise ValueError("candidate size or time differs")
    maps.check_summary(report,maps.w.expected(CASE,req,TASK,NODE),req)
    TARGET.mkdir(exist_ok=False)
    target=TARGET/"complete.json"
    with target.open("xb") as stream:
        stream.write(body)
    if target.read_bytes()!=body:
        raise RuntimeError("candidate first copy differs")
    result.update(state="HOLD_ISOLATED_MAP_CANDIDATE_ONLY",candidate=target.relative_to(maps.c.LOCAL).as_posix(),
                  first_copy_bytes_compared=True,writer_resolved=False,scientific_acceptance=False,
                  dispatch_authorized=False,queue_edited=False)
    save("disposition",result)
    return result


if __name__=="__main__":
    try:
        print(json.dumps(observe()))
    except Exception as exc:
        print(json.dumps(dict(state="HOLD_NO_REPLAY",error_type=type(exc).__name__)))
        raise SystemExit(2)
    finally:
        for key in maps.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key,None)
