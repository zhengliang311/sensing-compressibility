"""Scheduleurm: one stratified sensitivity summary from five independently checked pairs."""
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
import sensing_v3_sensitivity_summary_20261213_r1 as w
import submit_sensing_v3_sensitivity_check_once_20261213_r1 as check
from submit_sensing_v3_operational_check_once_20261213_r1 import (
    evaluation, c, prior, access, records, compact, SOURCE,
)

BASE = "logs/"+w.NAME
CTRL = "scripts/revision/"+Path(__file__).name


def path(key, label):
    return c.LOCAL/(BASE+"."+key+"."+label+".json")


def save(key,label,record):
    with path(key,label).open("x",encoding="utf-8") as out:
        json.dump(record,out,allow_nan=False,sort_keys=True)
        out.write("\n")


def reviewed():
    check.reviewed()
    for stem, kind, script in ((BASE+"_controller","controller",CTRL),
                               (BASE,"worker","scripts/revision/"+w.NAME+".py"),
                               ("logs/sensing_v3_sensitivity_join_20261213_r1","source","scripts/revision/"+w.JOIN+".py")):
        proof = c.read(stem+("_worker" if kind=="worker" else "")+"_independent_review.json")
        tests = c.read(stem+"_tests.json")
        if (proof["independent"]!="PASS" or (kind!="source" and proof[kind]!=script)
                or (tests["main"], tests["python_exit"],tests[kind],tests["test_module"])!=
                ("PASS",0,script,"tests.test_"+stem.removeprefix("logs/"))):
            raise RuntimeError("summary "+kind+" review and tests required")


def copy_disposition(family,first):
    task = first["task_id"]
    if task not in check.MISSING:
        return c.read(check.path(family,"collect.disposition"))
    if (family,first["node"])!=check.MISSING[task][:2]:
        raise ValueError("different family or execution node")
    check.reviewed_gap(task)
    label = "missing_"+task
    intent=c.read(check.path(family,label+"_intent"))
    if (intent!=c.read(check.path(family,"readback_intent"))
            or (intent["task_id"],intent["node"])!=(task,first["node"])
            or not check.path(family,label+"_result").is_file()
            or check.path(family,"readback_result").exists()):
        raise ValueError("different original or collection history")
    return c.read(check.path(family,"complete-"+task+".disposition"))


def checker_input(family):
    """Use the original accepted compact report, never a fresh forecast or score."""
    first = c.read(check.path(family,"first_copy"))
    receipt = c.read(check.path(family,"receipt"))
    report = c.read(c.LOCAL/(check.BASE+"_originals")/family/"complete.json")
    main = c.read(check.path(family,"acceptance_main"))
    other = c.read(check.path(family,"acceptance_independent"))
    item = check.descriptor(report["originals"],first["node"])
    wanted = dict(item["spec"]["expected_complete"],scheduler_task_id=first["task_id"],
                  node=first["node"], uid=1004, gid=1008, runtime=w.RUNTIME)
    if (item["family"]!=family or first!=copy_disposition(family,first)
            or receipt!=dict(item,task_id=first["task_id"],state=c.original.SUBMITTED,
                              result_sync=False,scientific_acceptance=False)
            or main["independent_record"]!=check.path(family,"acceptance_independent").relative_to(c.LOCAL).as_posix()
            or main["original_inputs"]!=report["originals"]
            or any(report[k]!=v for k,v in wanted.items())):
        raise ValueError("wrong accepted checker input for "+family)
    return dict(first_copy=first,main=main,independent=other)


def request_for(family):
    if family!=w.CASE:
        raise ValueError("one full sensitivity panel required")
    return w.original_request({f:checker_input(f) for f in w.panel.SENSITIVITY})


def prior_tasks(item):
    return {t for row in item["spec"]["expected_complete"]["identities"].values() for t in row.values()}


def package():
    files = [(w.NAME+".py",Path(w.__file__).read_bytes()), (w.NAME+".json",compact(w.definition()).encode()),
             (w.JOIN+".py",Path(w.panel.__file__).read_bytes())]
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
    if any(path(SOURCE,k).exists() for k in ("installation_intent","installation_result","prepared")):
        raise RuntimeError("sensitivity summary installation consumed")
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
    # The shared argument and queue checks key the dedicated RAM family on spec.panel.
    spec = w.specification(req)
    family = req["family"]
    if spec["panel"] != c.SENSITIVITY or node not in w.NODES or spec["resources"]!=dict(cpu_cores=1,ram_mib=4096,timeout_seconds=3600):
        raise ValueError("wrong node or resources")
    cmd = shlex.join(["timeout","3600s","env",*[k+"="+v for k,v in c.ENV.items()],
                      str(w.PYTHON),"-B",str(w.SNAPSHOT/(w.NAME+".py")),
                      "--family",family,"--request",compact(req),"--write"])
    return dict(family=family,node=node,spec=spec,output=spec["output"],cmd=cmd,cwd=str(w.ROOT),
                signature="sensing-compressibility/"+w.NAME+"/"+w.PANEL+"/"+family,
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
    if c.read(path(SOURCE,"prepared"))!=prior.retained.prepared(members):
        raise RuntimeError("reviewed installation required")
    args = c.arguments(item)
    args[args.index("--description")+1] = "V3 stratified paired summary "+family
    args[args.index("--cpu-training-justification")+1] = "Summarize five verified compact tables only. No model fit, labels or predictions."
    command = access.transport.python_command(prior.retained.NODE,node,str(w.SNAPSHOT),item["output"],
              str(w.PYTHON),family,compact(members),compact(inputs),"4096",environment=c.ENV)
    prior.no_existing(item)
    save(family,"submission_intent",dict(item,state="CONSUMED_BEFORE_SUMMARY_ADMISSION"))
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
            or ids[0] in prior_tasks(item)):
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
    receipt = c.read(path(family,"receipt"))
    task,node = receipt["task_id"],receipt["node"]
    req = request_for(family)
    item = descriptor(req,node)
    if (task in prior_tasks(item)
            or receipt!=dict(item,state=c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)):
        raise ValueError("wrong summary receipt")
    row = records.exact_queue_records([task])[task]
    state = c.match(row,item,task)
    if not prior.retained.terminal_row(row):
        return dict(state=c.original.NOT_TERMINAL,task_id=task,observation=state)
    if row.get("launch_fail_count") or row.get("terminal_transition_deferred"):
        raise RuntimeError("uncertain sensitivity launch requires original-record reconciliation")
    if (row["node"]!=node or not row.get("started_at") or type(row.get("exit_code")) is not int
            or not row.get("exit_status_token") or not row["exit_status_path"].startswith("/tmp/scheduleurm_exit_"+task+"_")
            or row.get("log_path")!="/tmp/sched_"+task+".log"):
        raise RuntimeError("summary launch identity incomplete")
    wanted = dict(item["spec"]["expected_complete"],scheduler_task_id=task,node=node,uid=1004,gid=1008,runtime=w.RUNTIME)
    save(family,"readback_intent",dict(task_id=task,node=node,expected=wanted,observation=state))
    cmd = access.transport.python_command(c.protocol.SMALL_SOURCE,node,task,row["exit_status_path"],row["exit_status_token"],
            row["log_path"],item["output"],str(row["exit_code"]),compact(wanted),environment=c.ENV)
    with access.KeyObservationSession(c.protocol.keys()) as session:
        value = retain(family,"readback_result",session.node(node,cmd,timeout=35),session.selected_gateway)
    if ((value["task_id"],value["node"],value["original_exit_code"],value["original_exit_token_matches"])
            !=(task,node,row["exit_code"],True) or row["exit_code"]):
        raise RuntimeError("failed summary or different original exit")
    if (value["state"]!="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY"
            or value["remote_path"]!=item["spec"]["complete"]):
        raise RuntimeError("summary file differs")
    body = base64.b64decode(value["data_base64"],validate=True)
    if not 0<len(body)==value["bytes"]<=32768:
        raise RuntimeError("wrong small summary size")
    report = json.loads(body)
    if (any(type(report[k]) is not type(v) or report[k]!=v for k,v in wanted.items())
            or not 0<report["elapsed_seconds"]<=3600 or not 0<report["max_rss_kib"]<=4096*1024
            or set(report["strata"])!={"operational","synthetic"}
            or any(len(t["errors"])!=32 or len(t["paired"])!=24 for t in report["strata"].values())):
        raise RuntimeError("summary identity or coverage differs")
    dest.mkdir(parents=True,exist_ok=False)
    target = dest/"complete.json"
    with target.open("xb") as out:
        out.write(body)
    if target.read_bytes()!=body:
        raise RuntimeError("summary first copy differs")
    result = dict(state="FIRST_ORIGINAL_SMALL_COPIED_PENDING_ACCEPTANCE",task_id=task,node=node,
                  original=target.relative_to(c.LOCAL).as_posix(),original_bytes=len(body),original_exit_code=0,
                  original_exit_token_matches=True,first_copy_bytes_compared=True,scientific_acceptance=False)
    save(family,"first_copy",result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("install","submit","collect"))
    parser.add_argument("--family",choices=(w.CASE,),required=True)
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
