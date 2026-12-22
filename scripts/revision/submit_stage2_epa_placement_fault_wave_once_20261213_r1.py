"""One measured EPA probe range at a time, after the accepted high-budget pair.

Scoring and same-node verification have distinct tasks and use their existing
installations. There is no installation, repair, automatic loop or retry here.
"""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from scripts.revision import stage2_epa_placement_fault_range_binding_20261213_r1 as binding
from scripts.revision import stage2_epa_placement_fault_wave_20261213_r1 as sizing
from scripts.revision.submit_stage2_epa_scenario_once_20261213_r1 import unique_launch, WATCH

edge, check, coverage = binding.edge, binding.check, binding.coverage
access, records, c, read = edge.access, edge.records, edge.c, edge.read
INTENTS = ("CONSUMED_BEFORE_SHARD_ADMISSION", "CONSUMED_BEFORE_SHARD_CHECK_ADMISSION")


def reviewed():
    check.reviewed()
    for module in (sizing, binding, sys.modules[__name__]):
        path = Path(module.__file__)
        name = "scripts/revision/"+path.name
        status = read("logs/"+path.stem+"_tests.json")
        review = read("logs/"+path.stem+"_independent_review.json")
        if (status["main"]!="PASS" or status["python_exit"]!=0 or status["files"]!=[name]
                or review["independent"]!="PASS" or review["module"]!=name):
            raise RuntimeError("new range module not reviewed: "+name)


def score_request(case, budget, start, stop, target_seconds, parallel_slots):
    """Use the current holes; do not replace a stale planned slice by another one."""
    from scripts.revision import stage2_epa_placement_fault_scaleout_20261214_r1 as scaleout
    from scripts.revision import stage2_epa_placement_fault_third_wave_20261214_r1 as third
    from scripts.revision import stage2_epa_placement_fault_remainder_20261214_r1 as rest
    if case == rest.CASE and budget in rest.STARTS and start >= rest.STARTS[budget]:
        plan, propose = rest, rest.remainder
        label_entry = "stage2_epa_placement_fault_remainder_entry_20261214_r1"
    elif case == third.CASE and any((budget, start) == pair[:2] for pair in third.TARGETS):
        plan, propose = third, third.third_wave
        label_entry = "stage2_epa_placement_fault_third_wave_entry_20261214_r1"
    elif case == scaleout.CASE and any((budget, start) == pair[:2] for pair in scaleout.TARGETS):
        plan, propose = scaleout, scaleout.second_wave
        label_entry = "stage2_epa_placement_fault_scaleout_entry_20261214_r1"
    else:
        plan = None
    if plan is not None:
        if target_seconds != plan.SECONDS:
            raise ValueError("measured wave uses the 120-second sizing target")
        stem = Path(plan.__file__).stem
        for path, label in ((Path(plan.__file__), stem),
                            (Path(__file__), label_entry)):
            name = "scripts/revision/" + path.name
            tests = read("logs/" + label + "_tests.json")
            review = read("logs/" + label + "_independent_review.json")
            if (tests["main"] != "PASS" or tests["python_exit"] != 0 or tests["files"] != [name]
                    or review["independent"] != "PASS" or review["module"] != name):
                raise RuntimeError("missing measured-wave review")
        wave = propose(case, parallel_slots=parallel_slots)
    else:
        wave = sizing.first_wave(case, target_seconds=target_seconds, parallel_slots=parallel_slots)
    valid = [r for r in wave["requests"] if (r["budget"],r["start"],r["stop"])==(budget,start,stop)]
    if len(valid)!=1:
        raise ValueError("not a currently available measured probe range")
    return valid[0], {k:v for k,v in wave.items() if k!="requests"}


def original_range(case, budget, start, stop):
    """Recover only a recorded score intent; the leading range has its own entry."""
    first, _, _ = coverage.accepted_edge(case)
    report = first["map_report"]
    req = dict(map_report=report, budget=budget, start=start, stop=stop)
    part = edge.w.coordinate(case,req)
    occupied = coverage.occupied(report)[budget]
    width = next(r["new_owners"] for r in report["by_budget"] if r["budget"]==budget)
    edge.plan.remaining(report,budget,width,prior_intents=occupied)
    matches = [i for i in occupied if i["shard"]==part["shard"]]
    if len(matches)!=1:
        raise ValueError("no unique score intent for this range")
    intent = matches[0]
    item = binding.score_descriptor(req,intent["node"])
    require_intent(item,intent,False)
    return req


def require_intent(item, intent, checking):
    offset = intent["watch_start"]
    if (type(offset) is not int or offset<0
            or intent!=dict(item,state=INTENTS[checking],watch_start=offset)):
        raise ValueError("different range submission intent")
    return offset


def submit(case, budget, start, stop, *, node=None, target_seconds=None, parallel_slots=None):
    """A check inherits its score's original node. A score requires a measured plan."""
    checking = node is None
    if checking:
        req = original_range(case,budget,start,stop)
    else:
        req,plan = score_request(case,budget,start,stop,target_seconds,parallel_slots)
    controller = check if checking else edge
    key = edge.key_for(case,req)
    if (any((c.LOCAL/"logs").glob(controller.w.NAME+"."+key+".*"))
            or (c.LOCAL/(controller.BASE+"_originals")/case/edge.w.coordinate(case,req)["shard"]).exists()):
        raise RuntimeError("existing range attempt; follow its original ID")
    installed = read(controller.path(controller.SOURCE,"prepared"))
    if checking:
        original = binding.checked_input(req)
        item = check.descriptor(original)
        node = item["node"]
        query = check.admission.request(original,installed)
    else:
        item = binding.score_descriptor(req,node)
        query = edge.admission.request(node,case,req,installed)
    args = controller.arguments(item)
    command = access.transport.python_command(controller.admission.NODE,edge.compact(query),environment=c.ENV)
    edge.prior.no_existing(item)
    controller.save(key,"submission_intent",dict(item,state=INTENTS[checking],watch_start=WATCH.stat().st_size))
    if not checking:
        edge.save(key,"measurement",plan)
    start = time.monotonic()
    with access.KeyObservationSession(c.protocol.keys()) as session:
        facts = controller.retain(key,"visibility",session.node(node,command,timeout=45),session.selected_gateway)
    controller.admission.check(query,facts)
    edge.prior.no_existing(item)
    if not 0<=time.monotonic()-start<=120:
        raise RuntimeError("expired admission")
    controller.save(key,"fresh_admission",dict(item,captured_epoch=facts["captured_epoch"],capacity_reserved=False,
                    final_resource_admission="Scheduleurm_live_claim_headroom_node_policy"))
    env = dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/"nodes.json"),
               SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for k in access.PASSWORD_ENVIRONMENTS:
        env.pop(k,None)
    try:
        reply = subprocess.run(args,cwd=c.LOCAL,env=env,capture_output=True,text=True,encoding="utf-8",
                               timeout=60,creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
    except subprocess.TimeoutExpired as exc:
        controller.save(key,"submission_result",dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError("uncertain submission; no replay") from exc
    controller.save(key,"submission_result",dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)",reply.stdout,re.I)
    if (reply.returncode or reply.stderr or len(reply.stdout.encode())>65536 or len(ids)!=1
            or ids[0] in (req["map_report"]["scheduler_task_id"],req["map_report"]["pilot_task_id"],
                          req["map_report"]["verification_task_id"],item.get("shard_task_id"))):
        raise RuntimeError("unconfirmed submission; no replay")
    task = ids[0]
    status = edge.maps.match(records.exact_queue_records([task])[task],item,task)
    result = dict(item,state=c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
    controller.save(key,"receipt",result)
    controller.save(key,"submission_status",status)
    return result


def collection_history(row, item, offset, events, *, checking):
    task = row["id"]
    if checking or task != "t46159":
        unique_launch(events, task, row["node"])
        return {}
    from scripts.revision import stage2_epa_t46159_probe_20261214_r1 as probe
    review = read("logs/stage2_epa_t46159_probe_20261214_r1_review.json")
    if (review["modules"] != [Path(probe.__file__).name, Path(__file__).name]
            or review["independent"] != "PASS" or review["python_exit"] != 0):
        raise RuntimeError("unreviewed t46159 history")
    proof = probe.validate(row, item, offset, events,
                           read("logs/stage2_epa_t46159_cwd_prelaunch_20261214_0649_r1.json"))
    return dict(prelaunch_history=proof)


def collect(case, budget, start, stop, *, checking):
    req = original_range(case,budget,start,stop)
    controller = check if checking else edge
    key = edge.key_for(case,req)
    shard = edge.w.coordinate(case,req)["shard"]
    dest = c.LOCAL/(controller.BASE+"_originals")/case/shard
    if controller.path(key,"readback_intent").exists() or dest.exists():
        raise RuntimeError("first collection consumed")
    receipt = read(controller.path(key,"receipt"))
    task,node = receipt["task_id"],receipt["node"]
    if checking:
        original = binding.checked_input(req)
        item = check.descriptor(original)
    else:
        item = binding.score_descriptor(req,node)
    if receipt!=dict(item,state=c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False):
        raise ValueError("wrong range receipt")
    row = records.exact_queue_records([task])[task]
    state = edge.maps.match(row,item,task)
    if row.get("launch_fail_count"):
        raise RuntimeError("ambiguous shard launch history; reconcile original attempts first")
    if row["status"] not in ("done","failed") or row.get("terminal_transition_deferred") or not row.get("finished_at"):
        return dict(state=c.original.NOT_TERMINAL,task_id=task,observation=state)
    if (row["node"]!=node or not row.get("started_at") or type(row.get("exit_code")) is not int
            or not row.get("exit_status_token") or not row["exit_status_path"].startswith("/tmp/scheduleurm_exit_"+task+"_")
            or row.get("log_path")!="/tmp/sched_"+task+".log"):
        raise RuntimeError("shard launch identity incomplete")
    offset = require_intent(item,read(controller.path(key,"submission_intent")),checking)
    with WATCH.open("rb") as log:
        log.seek(offset)
        events = (json.loads(line) for line in log if task.encode() in line)
        history = collection_history(row, item, offset, events, checking=checking)
    if checking:
        wanted = dict(check.w.specification(original,edge.w)["expected_complete"],scheduler_task_id=task)
        if wanted["task_id"]==task:
            raise ValueError("stored check must be a different task")
    else:
        wanted = edge.w.expected(case,req,task,node)
    controller.save(key,"readback_intent",dict(task_id=task,node=node,expected=wanted,observation=state,**history))
    cmd = access.transport.python_command(c.protocol.SMALL_SOURCE,node,task,row["exit_status_path"],row["exit_status_token"],
            row["log_path"],item["output"],str(row["exit_code"]),edge.compact(wanted),environment=c.ENV)
    with access.KeyObservationSession(c.protocol.keys()) as session:
        value = controller.retain(key,"readback_result",session.node(node,cmd,timeout=35),session.selected_gateway)
    if ((value["task_id"],value["node"],value["original_exit_code"],value["original_exit_token_matches"])
            !=(task,node,row["exit_code"],True) or row["exit_code"]):
        raise RuntimeError("failed shard or different original exit")
    if (value["state"]!="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY"
            or value["remote_path"]!=item["output"]+"/complete.json"):
        raise RuntimeError("shard file differs")
    body = base64.b64decode(value["data_base64"],validate=True)
    if not 0<len(body)==value["bytes"]<=32768:
        raise RuntimeError("wrong small shard report size")
    report = json.loads(body)
    controller.check_summary(report,wanted)
    dest.mkdir(parents=True,exist_ok=False)
    target=dest/"complete.json"
    with target.open("xb") as stream:
        stream.write(body)
    if target.read_bytes()!=body:
        raise RuntimeError("shard first copy differs")
    result=dict(state="SHARD_FIRST_COPY_PENDING_STORED_CHECK",task_id=task,pilot_task_id=wanted["pilot_task_id"],
                verification_task_id=wanted["verification_task_id"],
                map_task_id=wanted["map_task_id"],shard=wanted["shard"],
                node=node,case=case,original=target.relative_to(c.LOCAL).as_posix(),original_bytes=len(body),
                original_exit_code=0,original_exit_token_matches=True,first_copy_bytes_compared=True,scientific_acceptance=False)
    if checking:
        result.update(state="SHARD_CHECK_FIRST_COPY_PENDING_ACCEPTANCE", shard_task_id=wanted["task_id"])
    controller.save(key,"first_copy",result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("score-submit","score-collect","check-submit","check-collect"))
    parser.add_argument("--case", required=True, choices=edge.w.COUNTS)
    for key in ("budget","start","stop"):
        parser.add_argument("--"+key, type=int, required=True)
    parser.add_argument("--node", choices=edge.w.NODES)
    parser.add_argument("--target-seconds", type=float)
    parser.add_argument("--parallel-slots", type=int)
    args = parser.parse_args()
    is_score = args.phase=="score-submit"
    if (Path.cwd().resolve()!=c.LOCAL.resolve()
            or any((v is not None)!=is_score for v in (args.node,args.target_seconds,args.parallel_slots))):
        parser.error("canonical cwd; measured sizing inputs and node only for score-submit")
    checking = args.phase.startswith("check-")
    controller = check if checking else edge
    key = f"{args.case}.k{args.budget:04d}_{args.start:04d}_{args.stop:04d}"
    disposition = args.phase.split("-")[1]+".disposition"
    marker = controller.path(key,"submission_intent" if args.phase.endswith("-submit") else "readback_intent")
    consumed = marker.exists()
    try:
        reviewed()
        if consumed or controller.path(key,disposition).exists():
            raise RuntimeError("phase already consumed")
        pos = args.case,args.budget,args.start,args.stop
        if args.phase.endswith("-submit"):
            result = submit(*pos,node=args.node,target_seconds=args.target_seconds,parallel_slots=args.parallel_slots)
        else:
            result = collect(*pos,checking=checking)
        code = 0
    except Exception as exc:
        result = dict(state="HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY",error_type=type(exc).__name__)
        code = 2
    finally:
        for k in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(k,None)
    if not consumed and marker.exists() and not controller.path(key,disposition).exists():
        controller.save(key,disposition,result)
    print(edge.compact(result))
    return code


if __name__=="__main__":
    raise SystemExit(main())
