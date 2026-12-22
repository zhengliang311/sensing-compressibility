"""One cost measurement at the largest non-full EPA budget per accepted map.

Freeze the leading range at no more than the number of owners measured in
that case's pilot. This entry cannot release another range or change budget.
"""
import math
import zlib
import argparse
import base64
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from scripts.revision import stage2_epa_placement_fault_shard_admission_20261213_r1 as admission
from scripts.revision import stage2_epa_placement_fault_shard_plan_20261213_r1 as plan

w, maps = admission.worker, plan.maps
c, prior, read, access, records = maps.c, maps.prior, maps.read, maps.access, maps.records
compact = maps.compact
BASE = "logs/" + w.NAME
REVIEW = "logs/stage2_epa_placement_fault_edge_20261213_r1"
SOURCE = "source"
CTRL = "scripts/revision/" + Path(__file__).name


def path(key, label):
    return c.LOCAL/(BASE+"."+key+"."+label+".json")


def save(key,label,record):
    with path(key,label).open("x",encoding="utf-8") as out:
        json.dump(record,out,allow_nan=False,sort_keys=True)
        out.write("\n")


def reviewed():
    review = read(REVIEW+"_controller_independent_review.json")
    tests = read(REVIEW+"_controller_tests.json")
    if (review["independent"]!="PASS" or review["controller"]!=CTRL or tests["controller"]!=CTRL
            or tests["main"]!="PASS" or tests["python_exit"]!=0):
        raise RuntimeError("edge controller tests and independent review required")
    for module, role in ((w,"worker"),(plan,"plan"),(admission,"admission")):
        record = read("logs/"+Path(module.__file__).stem+"_independent_review.json")
        if record["independent"]!="PASS" or record[role]!="scripts/revision/"+Path(module.__file__).name:
            raise RuntimeError("missing review for "+role)


def pilot_report(case):
    return read(f"{maps.binding.check.pilot.BASE}_originals/{case}/complete.json")


def first(case):
    report = plan.accepted_map(case)
    pilot = pilot_report(case)
    width = pilot["computed_owner_coordinates"]
    if (pilot["scheduler_task_id"]!=report["pilot_task_id"] or pilot["case"]!=case
            or not 0 < pilot["elapsed_seconds"] < 3600 or not 0 < pilot["worker_peak_rss_KiB"] < 4096*1024
            or width!=report["owner_counts"]["placement_pilot"] or width<=0):
        raise ValueError("no matching measured pilot")
    k = report["budgets"][-2]
    parts = plan.remaining(report, k, width, prior_intents=[])
    if not parts:
        raise ValueError("no new high-budget work")
    return parts[0]


def key_for(case,req):
    return case+"."+w.coordinate(case,req)["shard"]


def unclaimed(case,req):
    # No later range can be chosen here. Even an incomplete attempt blocks this case.
    root = c.LOCAL/"logs"
    if any(root.glob(w.NAME+"."+case+".*")) or (c.LOCAL/(BASE+"_originals")/case).exists():
        raise RuntimeError("existing shard record; follow original only")
    if req["start"] != 0:
        raise ValueError("only the initial owner range")


def pack():
    bodies=[(c.LOCAL/"scripts/revision"/n).read_bytes() for n in admission.NAMES]
    members=[dict(name=n,bytes=len(b)) for n,b in zip(admission.NAMES,bodies)]
    wire=compact([dict(m,body_b64=base64.b64encode(b).decode()) for m,b in zip(members,bodies)]).encode()
    if len(wire)>65536:
        raise ValueError("shard package too large")
    return wire,members


def retain(key,label,result,gateway):
    save(key,label,dict(selected_gateway=gateway,returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    if result.returncode or result.stderr or len(result.stdout.encode())>65536:
        raise RuntimeError("remote request incomplete")
    return json.loads(result.stdout)


def install(case):
    req = first(case)
    unclaimed(case,req)
    wire,members = pack()
    save(SOURCE,"installation_intent",dict(members=members,first_ready=case,scientific_execution=False))
    command = access.transport.python_command(c.protocol.INSTALL,str(w.SNAPSHOT),
              compact([m["name"] for m in members]),str(w.OUTPUT),environment=c.ENV)
    with access.KeyObservationSession(c.protocol.keys()) as session:
        stdin,stdout,stderr = session.hpc.exec_command(command,timeout=45)
        stdin.write(wire)
        stdin.flush()
        stdin.channel.shutdown_write()
        stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537),"installation output"),
            access.transport.channel_text(stderr.read(65537),"installation stderr"),stdout.channel.recv_exit_status())
        result = retain(SOURCE,"installation_result",reply,session.selected_gateway)
    if result!=prior.retained.prepared(members):
        raise RuntimeError("installation unconfirmed")
    save(SOURCE,"prepared",result)
    return result


def descriptor(req,case,node):
    part = w.coordinate(case,req)
    if node not in w.NODES or part["start"]!=0 or part["budget"]!=req["map_report"]["budgets"][-2]:
        raise ValueError("only the first high-budget range on the approved nodes")
    packed = base64.b64encode(zlib.compress(compact(req).encode())).decode("ascii")
    if maps.w.decode_request(packed) != req:
        raise ValueError("different map report or range after transport")
    cmd = shlex.join(["timeout","3600s","env",*[k+"="+v for k,v in c.ENV.items()],
                     str(w.PYTHON),"-B",str(w.SNAPSHOT/(w.NAME+".py")),
                     "--case",case,"--request",packed,"--write"])
    return dict(part,node=node,map_task_id=req["map_report"]["scheduler_task_id"],
                output=str(w.OUTPUT/case/part["shard"]),cmd=cmd,cwd=str(w.ROOT),
                signature="sensing-compressibility/"+w.NAME+"/"+case+"/"+part["shard"],
                cpu_cores=1,ram_mb=4096,allowed_nodes=[node],no_auto_requeue=True)


def arguments(item):
    args=c.arguments(dict(item,family=item["case"]))
    args[args.index("--description")+1] = "EPA control outage "+item["case"]+" "+item["shard"]
    args[args.index("--cpu-training-justification")+1] = "Fixed covariance validation only, no fitting or future."
    args.extend(["--ram-resource-family",item["signature"]])
    if len(subprocess.list2cmdline(args))>7600:
        raise ValueError("slice exceeds local batch limit")
    return args


def submit(case,node):
    req = first(case)
    unclaimed(case,req)
    key = key_for(case,req)
    item = descriptor(req,case,node)
    query = admission.request(node,case,req,read(path(SOURCE,"prepared")))
    args=arguments(item)
    command = access.transport.python_command(admission.NODE,compact(query),environment=c.ENV)
    prior.no_existing(item)
    save(key,"submission_intent",dict(item,state="CONSUMED_BEFORE_SHARD_ADMISSION"))
    start=time.monotonic()
    with access.KeyObservationSession(c.protocol.keys()) as session:
        facts=retain(key,"visibility",session.node(node,command,timeout=45),session.selected_gateway)
    admission.check(query,facts)

    prior.no_existing(item)
    if not 0<=time.monotonic()-start<=120:
        raise RuntimeError("expired admission")
    save(key,"fresh_admission",dict(item,captured_epoch=facts["captured_epoch"],capacity_reserved=False,
                                       final_resource_admission="Scheduleurm_live_claim_headroom_node_policy"))
    env = dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/"nodes.json"),
               SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for k in access.PASSWORD_ENVIRONMENTS:
        env.pop(k,None)
    try:
        reply = subprocess.run(args,cwd=c.LOCAL,env=env,capture_output=True,text=True,encoding="utf-8",
                               timeout=60,creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
    except subprocess.TimeoutExpired as exc:
        save(key,"submission_result",dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError("uncertain submission; no replay") from exc
    save(key,"submission_result",dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)",reply.stdout,re.I)
    if (reply.returncode or reply.stderr or len(reply.stdout.encode())>65536 or len(ids)!=1
            or ids[0] in (item["map_task_id"],req["map_report"]["pilot_task_id"],req["map_report"]["verification_task_id"])):
        raise RuntimeError("unconfirmed submission; no replay")
    task = ids[0]
    status = maps.match(records.exact_queue_records([task])[task],item,task)
    result = dict(item,state=c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
    save(key,"receipt",result)
    save(key,"submission_status",status)
    return result


def check_summary(report,wanted):
    n = wanted["computed_owner_coordinates"]
    width = 2*n
    expected = {"day_start_us.npy":dict(shape=[365],dtype="int64")}
    for name in ("valid_count","model_sse","matched_reference_sse"):
        expected[name+".npy"] = dict(shape=[365,width],dtype="int64" if name=="valid_count" else "float64")
    refs,random,directed,aliases = [report[k] for k in (
        "nominal_reference_rows","random_reference_rows","leverage_reference_rows","alias_rows")]
    diag = report["diagnostic_maxima"]
    if (any(type(report[k]) is not type(v) or report[k]!=v for k,v in wanted.items())
            or report["source_tasks"]!=pilot_report(wanted["case"])["source_tasks"]
            or report["artifacts"]!=expected
            or any(type(v) is not int or v<0 for v in (refs,random,directed,aliases,
                                                        report["input_blocks"],report["output_blocks"]))
            or refs!=random+directed or refs!=n+aliases
            or not 0<=diag["maximum_normalized_backward_error"]<=1e-10
            or not 0<=diag["maximum_conservative_forward_error_bound"]<=1e-4
            or not 0<report["worker_peak_rss_KiB"]<=4096*1024
            or not 0<report["elapsed_seconds"]<=3600
            or not math.isfinite(report["cpu_seconds"]) or report["cpu_seconds"]<=0):
        raise ValueError("shard timing, arrays, dependencies, numerical bounds or aliases differ")


def collect(case):
    req = first(case)
    key = key_for(case,req)
    dest = c.LOCAL/(BASE+"_originals")/case/w.coordinate(case,req)["shard"]
    if path(key,"readback_intent").exists() or dest.exists():
        raise RuntimeError("first collection consumed")
    receipt=read(path(key,"receipt"))
    task,node=receipt["task_id"],receipt["node"]
    item=descriptor(req,case,node)
    if receipt!=dict(item,state=c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False):
        raise ValueError("wrong shard receipt")
    row = records.exact_queue_records([task])[task]
    state = maps.match(row,item,task)
    if row.get("launch_fail_count"):
        raise RuntimeError("ambiguous shard launch history; reconcile original attempts first")
    if row["status"] not in ("done","failed") or row.get("terminal_transition_deferred") or not row.get("finished_at"):
        return dict(state=c.original.NOT_TERMINAL,task_id=task,observation=state)
    if (row["node"]!=node or not row.get("started_at") or type(row.get("exit_code")) is not int
            or not row.get("exit_status_token") or not row["exit_status_path"].startswith("/tmp/scheduleurm_exit_"+task+"_")
            or row.get("log_path")!="/tmp/sched_"+task+".log"):
        raise RuntimeError("shard launch identity incomplete")
    wanted = w.expected(case,req,task,node)
    save(key,"readback_intent",dict(task_id=task,node=node,expected=wanted,observation=state))
    cmd = access.transport.python_command(c.protocol.SMALL_SOURCE,node,task,row["exit_status_path"],row["exit_status_token"],
            row["log_path"],item["output"],str(row["exit_code"]),compact(wanted),environment=c.ENV)
    with access.KeyObservationSession(c.protocol.keys()) as session:
        value = retain(key,"readback_result",session.node(node,cmd,timeout=35),session.selected_gateway)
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
    check_summary(report,wanted)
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
    save(key,"first_copy",result)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("install","submit","collect"))
    parser.add_argument("--case",choices=w.COUNTS,required=True)
    parser.add_argument("--node",choices=w.NODES)
    args=parser.parse_args()
    if Path.cwd().resolve()!=c.LOCAL.resolve() or (args.phase=="submit")!=(args.node is not None):
        parser.error("canonical cwd; node is required only for submit")
    try:
        reviewed()
        if args.phase=="submit":
            result=submit(args.case,args.node)
        elif args.phase=="install":
            result=install(args.case)
        else:
            result=collect(args.case)
        code=0
    except Exception as exc:
        result=dict(state="HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY",error_type=type(exc).__name__,error=str(exc))
        code=2
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key,None)
    if result["state"]!=c.original.NOT_TERMINAL:
        save(SOURCE if args.phase=="install" else args.case+".edge",args.phase+".disposition",result)
    print(compact(result))
    return code


if __name__=="__main__":
    raise SystemExit(main())
