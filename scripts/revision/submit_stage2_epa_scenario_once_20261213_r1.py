"""One accepted EPA join per empirical distribution job. No new predictions."""
import math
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
from scripts.revision import stage2_epa_scenario_admission_20261213_r1 as admission
from scripts.revision import submit_stage2_epa_placement_fault_check_once_20261213_r1 as shared
from scripts.revision import prepare_submit_stage2_epa_service_bounds_once_20261213_r1 as joint

w, c = admission.worker, shared.c
prior, read, access, records = c.original.prior, c.read, c.access, c.records
compact = shared.compact
BASE = "logs/"+w.NAME
REVIEW = "logs/stage2_epa_scenario_20261213_r1"
WATCH = records.STATE/"logs/watcher.log"
SOURCE = "source"


def path(key, label):
    return c.LOCAL/(BASE+"."+key+"."+label+".json")


def save(key,label,record):
    with path(key,label).open("x",encoding="utf-8") as out:
        json.dump(record,out,allow_nan=False,sort_keys=True)
        out.write("\n")


def reviewed():
    for role,names in (("science", (w.dist,w.records,w)), ("controller", (admission,sys.modules[__name__]))):
        review = read(REVIEW+"_"+role+"_independent_review.json")
        tests = read(REVIEW+"_"+role+"_tests.json")
        files = ["scripts/revision/"+Path(m.__file__).name for m in names]
        if (review["independent"]!="PASS" or review["files"]!=files or tests["main"]!="PASS"
                or [x["module"] for x in tests["results"]]!=["tests.test_"+Path(f).stem for f in files]
                or any(x["python_exit"]!=0 for x in tests["results"])):
            raise RuntimeError("scenario review and focused tests required")
    joint.accepted_bindings()


def pack():
    bodies=[(c.LOCAL/"scripts/revision"/n).read_bytes() for n in admission.NAMES]
    members=[dict(name=n,bytes=len(b)) for n,b in zip(admission.NAMES,bodies)]
    wire=compact([dict(m,body_b64=base64.b64encode(b).decode()) for m,b in zip(members,bodies)]).encode()
    if len(wire)>65536:
        raise ValueError("scenario package too large")
    return wire,members


def retain(key,label,result,gateway):
    save(key,label,dict(selected_gateway=gateway,returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    if result.returncode or result.stderr or len(result.stdout.encode())>65536:
        raise RuntimeError("remote request incomplete")
    return json.loads(result.stdout)


def install(case):
    if any(path(SOURCE,k).exists() for k in ("installation_intent","installation_result","prepared")):
        raise RuntimeError("single shared installation already consumed")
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


def descriptor(case,node):
    if node not in w.NODES or case not in w.JOINS:
        raise ValueError("approved EPA case and CPU node required")
    cmd=shlex.join(["timeout","3600s","env",*[k+"="+v for k,v in c.ENV.items()],
                    str(w.PYTHON),"-B",str(w.SNAPSHOT/(w.NAME+".py")),
                    "--case",case,"--write"])
    return dict(case=case,node=node,output=str(w.OUTPUT/case),cmd=cmd,cwd=str(w.ROOT),
                signature="sensing-compressibility/"+w.NAME+"/"+case,
                cpu_cores=1,ram_mb=4096,allowed_nodes=[node],no_auto_requeue=True)


def arguments(item):
    args=c.arguments(dict(item,family=item["case"]))
    args[args.index("--description")+1] = "EPA annual random outage distribution "+item["case"]
    args[args.index("--cpu-training-justification")+1] = "Restore empirical RMSE from existing annual totals, no refitting."
    args.extend(["--ram-resource-family",item["signature"]])
    if len(subprocess.list2cmdline(args))>7600:
        raise ValueError("scenario request too long for local batch entry")
    return args


def match(row,item,task):
    if row.get("ram_resource_family")!=item["signature"] or row.get("ram_mb")!=item["ram_mb"]:
        raise ValueError("expected distinct scenario memory family and original allocation")
    return c.match(row,item,task)


def submit(case,node):
    if any(path(case,k).exists() for k in ("submission_intent","submission_result","receipt")):
        raise RuntimeError("submission consumed; follow original only")
    item=descriptor(case,node)
    query=admission.request(node,case,read(path(SOURCE,"prepared")))
    args=arguments(item)
    command = access.transport.python_command(admission.NODE,compact(query),environment=c.ENV)
    prior.no_existing(item)
    save(case,"submission_intent",dict(item,state="CONSUMED_BEFORE_SCENARIO_ADMISSION",watch_start=WATCH.stat().st_size))
    start=time.monotonic()
    with access.KeyObservationSession(c.protocol.keys()) as session:
        facts=retain(case,"visibility",session.node(node,command,timeout=45),session.selected_gateway)
    admission.check(query,facts)

    prior.no_existing(item)
    if not 0<=time.monotonic()-start<=120:
        raise RuntimeError("expired admission")
    save(case,"fresh_admission",dict(item,captured_epoch=facts["captured_epoch"],capacity_reserved=False,
                                       final_resource_admission="Scheduleurm_live_claim_headroom_node_policy"))
    env = dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/"nodes.json"),
               SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for k in access.PASSWORD_ENVIRONMENTS:
        env.pop(k,None)
    try:
        reply = subprocess.run(args,cwd=c.LOCAL,env=env,capture_output=True,text=True,encoding="utf-8",
                               timeout=60,creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
    except subprocess.TimeoutExpired as exc:
        save(case,"submission_result",dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError("uncertain submission; no replay") from exc
    save(case,"submission_result",dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)",reply.stdout,re.I)
    if (reply.returncode or reply.stderr or len(reply.stdout.encode())>65536 or len(ids)!=1
            or ids[0] in w.records.JOINS.values()):
        raise RuntimeError("unconfirmed submission; no replay")
    task = ids[0]
    status = match(records.exact_queue_records([task])[task],item,task)
    result = dict(item,state=c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
    save(case,"receipt",result)
    save(case,"submission_status",status)
    return result


def unique_launch(events, task, node):
    """The queue's retry counter can disappear after a later acknowledgement."""
    starts, posts = [], []
    for event in events:
        kind, p = event["type"], event["payload"]
        if kind == "task_launch_retry" and p.get("task_id") == task:
            raise RuntimeError("prior launch attempt requires separate reconciliation")
        if kind == "task_launched" and p.get("id") == task:
            starts.append(p.get("node"))
        if kind == "post_launch_snapshot" and p.get("task",{}).get("id") == task:
            posts.append(p["task"].get("node"))
    if starts != [node] or posts != [node]:
        raise RuntimeError("no unique launch on the original node")


def check_summary(report, wanted):
    case = wanted["case"]
    if (any(report[k]!=v for k,v in wanted.items())
            or report["methods"]!=list(w.dist.METHODS) or report["views"]!=list(w.dist.VIEWS)
            or report["columns"]!=["k","method","percent","view","failed","unique_owners","mixture_rmse",
                                   "min_rmse","max_rmse","first_worst_id","worst_ties"]
            or not 0<report["detail_bytes"]<=1048576 or not 0<report["peak_rss_kib"]<=4194304
            or not 0<report["elapsed_seconds"]<=3600):
        raise ValueError("different empirical distribution output")
    grid = {(k,m,p,v) for k in w.dist.BUDGETS[case] for m in range(2) for p in w.dist.RATES for v in range(2)}
    for k,m,p,v,n,count,value,lo,hi,first,ties in report["rows"]:
        if ((k,m,p,v) not in grid or n!=(k*p+99)//100 or not 1<=count<=99
                or not all(math.isfinite(x) for x in (lo,value,hi)) or not 0<=lo<=hi
                or not lo-1e-11<=value<=hi+1e-11 or not 0<=first<99 or not 1<=ties<=99-first):
            raise ValueError("wrong scenario group, RMSE or worst-case index")
        grid.remove((k,m,p,v))
    if grid:
        raise ValueError("missing scenario groups")


def collect(case):
    dest = c.LOCAL/(BASE+"_originals")/case
    if path(case,"readback_intent").exists() or dest.exists():
        raise RuntimeError("first collection consumed")
    receipt=read(path(case,"receipt"))
    task,node=receipt["task_id"],receipt["node"]
    item=descriptor(case,node)
    if receipt!=dict(item,state=c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False):
        raise ValueError("wrong scenario receipt")
    row = records.exact_queue_records([task])[task]
    state = match(row,item,task)
    if row.get("launch_fail_count"):
        raise RuntimeError("ambiguous scenario launch history; reconcile original attempts first")
    if row["status"] not in ("done","failed") or row.get("terminal_transition_deferred") or not row.get("finished_at"):
        return dict(state=c.original.NOT_TERMINAL,task_id=task,observation=state)
    if (row["node"]!=node or not row.get("started_at") or type(row.get("exit_code")) is not int
            or not row.get("exit_status_token") or not row["exit_status_path"].startswith("/tmp/scheduleurm_exit_"+task+"_")
            or row.get("log_path")!="/tmp/sched_"+task+".log"):
        raise RuntimeError("scenario launch identity incomplete")
    intent = read(path(case,"submission_intent"))
    with WATCH.open("rb") as log:
        log.seek(intent["watch_start"])
        unique_launch((json.loads(line) for line in log if task.encode() in line), task, node)
    wanted = w.expected(case,task,node)
    save(case,"readback_intent",dict(task_id=task,node=node,expected=wanted,observation=state))
    cmd = access.transport.python_command(c.protocol.SMALL_SOURCE,node,task,row["exit_status_path"],row["exit_status_token"],
            row["log_path"],item["output"],str(row["exit_code"]),compact(wanted),environment=c.ENV)
    with access.KeyObservationSession(c.protocol.keys()) as session:
        value = retain(case,"readback_result",session.node(node,cmd,timeout=35),session.selected_gateway)
    if ((value["task_id"],value["node"],value["original_exit_code"],value["original_exit_token_matches"])
            !=(task,node,row["exit_code"],True) or row["exit_code"]):
        raise RuntimeError("failed scenario or different original exit")
    if (value["state"]!="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY"
            or value["remote_path"]!=item["output"]+"/complete.json"):
        raise RuntimeError("scenario file differs")
    body = base64.b64decode(value["data_base64"],validate=True)
    if not 0<len(body)==value["bytes"]<=32768:
        raise RuntimeError("wrong small scenario report size")
    report = json.loads(body)
    check_summary(report,wanted)
    dest.mkdir(parents=True,exist_ok=False)
    target=dest/"complete.json"
    with target.open("xb") as stream:
        stream.write(body)
    if target.read_bytes()!=body:
        raise RuntimeError("scenario first copy differs")
    result=dict(state="SCENARIO_FIRST_COPY_PENDING_ACCEPTANCE",task_id=task,join_task=wanted["join_task"],
                node=node,case=case,original=target.relative_to(c.LOCAL).as_posix(),original_bytes=len(body),
                original_exit_code=0,original_exit_token_matches=True,first_copy_bytes_compared=True,scientific_acceptance=False)
    save(case,"first_copy",result)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("install","submit","collect"))
    parser.add_argument("--case",choices=w.JOINS,required=True)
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
        result=dict(state="HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY",error_type=type(exc).__name__)
        code=2
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key,None)
    if result["state"]!=c.original.NOT_TERMINAL:
        save(SOURCE if args.phase=="install" else args.case,args.phase+".disposition",result)
    print(compact(result))
    return code


if __name__=="__main__":
    raise SystemExit(main())
