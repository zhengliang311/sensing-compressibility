"""One independent verification of each saved EPA / WebTRIS pair; never refit or score new labels."""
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

sys.path.insert(0,str(Path(__file__).resolve().parent))
import sensing_v3_operational_check_20261213_r1 as w
import submit_sensing_v3_operational_evaluation_once_20261213_r1 as evaluation

c = evaluation.c
prior, read, access, records = c.original.prior, c.read, c.access, c.records
BASE = "logs/"+w.NAME
SOURCE = "source"
SCORES = {"EPA":("t46051","node001"), "WebTRIS":("t46052","node003")}
CTRL = "scripts/revision/"+Path(__file__).name


def path(key, label):
    return c.LOCAL/(BASE+"."+key+"."+label+".json")


def save(key,label,record):
    with path(key,label).open("x",encoding="utf-8") as out:
        json.dump(record,out,allow_nan=False,sort_keys=True)
        out.write("\n")


def reviewed():
    worker = read(BASE+"_worker_independent_review.json")
    review = read(BASE+"_controller_independent_review.json")
    tests = read(BASE+"_controller_tests.json")
    if ((worker["independent"], worker["worker"]) != ("PASS","scripts/revision/"+w.NAME+".py")
            or read("logs/sensing_v3_operational_pair_20261213_r1_independent_review.json")["independent"]!="PASS"
            or (review["independent"],review["controller"])!=("PASS",CTRL)
            or (tests["main"],tests["python_exit"],tests["test_module"])!=("PASS",0,"tests.test_"+w.NAME+"_controller")):
        raise RuntimeError("worker, verifier and controller reviews and tests required")


def request_for(family):
    # work_order requires both forecast decisions plus the original forecast receipt and summary.
    task,node = SCORES[family]
    packet = c.reviewed_packet()
    item,_ = evaluation.work_order(family,node,packet)
    key = family+".evaluate"
    receipt = read(c.path(key,"receipt"))
    copied = read(c.path(key,"first_copy"))
    if (receipt != dict(item,task_id=task,state=c.original.SUBMITTED,result_sync=False,scientific_acceptance=False)
            or copied != read(c.path(key,"collect.disposition"))
            or (copied["task_id"],copied["node"],copied["prediction_task"]) != (task,node,w.ORIGINALS[family][0])):
        raise RuntimeError("evaluation original differs")
    root = evaluation.ORIGINALS/family
    return w.original_request(family,read(c.path(family,"first_copy")),read(root/"predict"/"complete.json"),
                              copied,read(root/"evaluate"/"complete.json"),packet,read("configs/"+w.fold.PLAN))


def compact(obj):
    return json.dumps(obj,sort_keys=True,allow_nan=False,separators=(",",":"))


def package():
    files = [(w.NAME+".py",Path(w.__file__).read_bytes()), (w.NAME+".json",compact(w.definition()).encode()),
             (w.VERIFIER+".py",Path(w.verifier.__file__).read_bytes())]
    members = [dict(name=n,bytes=len(b)) for n,b in files]
    wire = compact([dict(r,body_b64=base64.b64encode(b).decode()) for r,(_,b) in zip(members,files)]).encode()
    if len(wire)>65536:
        raise ValueError("source exceeds original bound")
    return wire,members


def retain(key,label,result,gateway):
    save(key,label,dict(selected_gateway=gateway,returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    if result.returncode or result.stderr or len(result.stdout.encode())>65536:
        raise RuntimeError("remote request incomplete")
    return json.loads(result.stdout)


def install(family):
    request_for(family)
    wire,members = package()
    save(SOURCE,"installation_intent",dict(members=members,first_ready=family,scientific_execution=False))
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


def descriptor(req,node):
    spec = w.specification(req)
    family = req["family"]
    if node not in w.NODES or spec["resources"]!=dict(cpu_cores=1,ram_mib=4096,timeout_seconds=3600):
        raise ValueError("wrong node or resources")
    cmd = shlex.join(["timeout","3600s","env",*[k+"="+v for k,v in c.ENV.items()],
                      str(w.PYTHON),"-B",str(w.SNAPSHOT/(w.NAME+".py")),
                      "--family",family,"--request",compact(req),"--write"])
    return dict(family=family,node=node,spec=spec,output=spec["output"],cmd=cmd,cwd=str(w.ROOT),
                signature="sensing-compressibility/"+w.NAME+"/"+family,
                cpu_cores=1,ram_mb=4096,allowed_nodes=[node],no_auto_requeue=True)


def check_admission(item,inputs,facts):
    if ((facts["state"],facts["node"],facts["case"],facts["uid"],facts["gid"])!=
            ("NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY",item["node"],item["family"],1004,1008)
            or facts["runtime"]!=dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1")
            or facts["source_bindings"]!=w.source_bindings_expected() or facts["resource_ready"] is not True
            or any(facts[k] is not False for k in ("arrays_read","scientific_execution","capacity_reserved"))
            or len(facts["inputs"])!=len(inputs)
            or {r["role"]:r["path"] for r in facts["inputs"] if r["ready"] is True} != {k:v["path"] for k,v in inputs.items()}
            or any(inputs[r["role"]].get("existing_observed_size",r["bytes"])!=r["bytes"] for r in facts["inputs"])):
        raise RuntimeError("original files, modules, runtime or resources not ready")


def submit(family,node):
    if any(path(family,k).exists() for k in ("submission_intent","submission_result","receipt")):
        raise RuntimeError("submission consumed; follow original only")
    req = request_for(family)
    item, inputs = descriptor(req,node), w.required_inputs(req)
    _,members = package()
    if read(path(SOURCE,"prepared"))!=prior.retained.prepared(members):
        raise RuntimeError("reviewed installation required")
    args = c.arguments(item)
    args[args.index("--description")+1] = "V3 saved-pair verification "+family
    args[args.index("--cpu-training-justification")+1] = "Verify stored scores and forecasts only. No refit or labels."
    command = access.transport.python_command(prior.retained.NODE,node,str(w.SNAPSHOT),item["output"],
              str(w.PYTHON),family,compact(members),compact(inputs),"4096",environment=c.ENV)
    prior.no_existing(item)
    save(family,"submission_intent",dict(item,state="CONSUMED_BEFORE_SAVED_PAIR_ADMISSION"))
    start = time.monotonic()
    with access.KeyObservationSession(c.protocol.keys()) as session:
        facts = retain(family,"visibility",session.node(node,command,timeout=45),session.selected_gateway)
    check_admission(item,inputs,facts)
    prior.no_existing(item)
    if not 0<=time.monotonic()-start<=120:
        raise RuntimeError("expired admission")
    save(family,"fresh_admission",dict(item,captured_epoch=facts["captured_epoch"],capacity_reserved=False,
                                       final_resource_admission="Scheduleurm_live_claim_headroom_node_policy"))
    env = dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/"nodes.json"),
               SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for k in access.PASSWORD_ENVIRONMENTS:
        env.pop(k,None)
    try:
        reply = subprocess.run(args,cwd=c.LOCAL,env=env,capture_output=True,text=True,encoding="utf-8",
                               timeout=60,creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
    except subprocess.TimeoutExpired as exc:
        save(family,"submission_result",dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError("uncertain submission; no replay") from exc
    save(family,"submission_result",dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)",reply.stdout,re.I)
    if (reply.returncode or reply.stderr or len(reply.stdout.encode())>65536 or len(ids)!=1
            or ids[0] in (req["predict"]["task_id"],req["evaluate"]["task_id"])):
        raise RuntimeError("unconfirmed submission; no replay")
    task = ids[0]
    status = c.match(records.exact_queue_records([task])[task],item,task)
    result = dict(item,state=c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
    save(family,"receipt",result)
    save(family,"submission_status",status)
    return result


def collect(family):
    dest = c.LOCAL/(BASE+"_originals")/family
    if path(family,"readback_intent").exists() or dest.exists():
        raise RuntimeError("first collection consumed")
    receipt = read(path(family,"receipt"))
    task,node = receipt["task_id"],receipt["node"]
    req = request_for(family)
    item = descriptor(req,node)
    if receipt!=dict(item,state=c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False):
        raise ValueError("wrong verification receipt")
    row = records.exact_queue_records([task])[task]
    state = c.match(row,item,task)
    if not prior.retained.terminal_row(row):
        return dict(state=c.original.NOT_TERMINAL,task_id=task,observation=state)
    if (row["node"]!=node or not row.get("started_at") or type(row.get("exit_code")) is not int
            or not row.get("exit_status_token") or not row["exit_status_path"].startswith("/tmp/scheduleurm_exit_"+task+"_")
            or row.get("log_path")!="/tmp/sched_"+task+".log"):
        raise RuntimeError("verification launch identity incomplete")
    wanted = dict(item["spec"]["expected_complete"],scheduler_task_id=task,node=node,uid=1004,gid=1008,runtime=w.fold.RUNTIME)
    save(family,"readback_intent",dict(task_id=task,node=node,expected=wanted,observation=state))
    cmd = access.transport.python_command(c.protocol.SMALL_SOURCE,node,task,row["exit_status_path"],row["exit_status_token"],
            row["log_path"],item["output"],str(row["exit_code"]),compact(wanted),environment=c.ENV)
    with access.KeyObservationSession(c.protocol.keys()) as session:
        value = retain(family,"readback_result",session.node(node,cmd,timeout=35),session.selected_gateway)
    if ((value["task_id"],value["node"],value["original_exit_code"],value["original_exit_token_matches"])
            !=(task,node,row["exit_code"],True) or row["exit_code"]):
        raise RuntimeError("failed verification or different original exit")
    if (value["state"]!="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY"
            or value["remote_path"]!=item["spec"]["complete"]):
        raise RuntimeError("verification file differs")
    body = base64.b64decode(value["data_base64"],validate=True)
    if not 0<len(body)==value["bytes"]<=32768:
        raise RuntimeError("wrong small verification report size")
    report = json.loads(body)
    if (any(type(report[k]) is not type(v) or report[k]!=v for k,v in wanted.items())
            or len(report["table"]["rows"])!=wanted["checked_metric_sets"]):
        raise RuntimeError("verification report identity or coverage differs")
    dest.mkdir(parents=True,exist_ok=False)
    target = dest/"complete.json"
    with target.open("xb") as out:
        out.write(body)
    if target.read_bytes()!=body:
        raise RuntimeError("verification first copy differs")
    result = dict(state="FIRST_ORIGINAL_SMALL_COPIED_PENDING_ACCEPTANCE",task_id=task,node=node,
                  original=target.relative_to(c.LOCAL).as_posix(),original_bytes=len(body),original_exit_code=0,
                  original_exit_token_matches=True,first_copy_bytes_compared=True,scientific_acceptance=False)
    save(family,"first_copy",result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("install","submit","collect"))
    parser.add_argument("--family",choices=tuple(SCORES),required=True)
    parser.add_argument("--node",choices=w.NODES)
    args = parser.parse_args()
    if Path.cwd().resolve()!=c.LOCAL.resolve() or (args.phase=="submit")!=(args.node is not None):
        parser.error("use canonical cwd, node only for submit")
    try:
        reviewed()
        if args.phase=="install":
            result=install(args.family)
        elif args.phase=="submit":
            result=submit(args.family,args.node)
        else:
            result=collect(args.family)
        code=0
    except Exception as exc:
        result=dict(state="HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY",error_type=type(exc).__name__,error=str(exc))
        code=2
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key,None)
    if result["state"]!=c.original.NOT_TERMINAL:
        save(SOURCE if args.phase=="install" else args.family,args.phase+".disposition",result)
    print(compact(result))
    return code


if __name__=="__main__":
    raise SystemExit(main())
