"""Verify a published EPA placement pilot on the exact original node. No recomputation."""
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
from scripts.revision import stage2_epa_placement_fault_check_admission_20261213_r1 as admission
import submit_stage2_epa_placement_fault_pilots_once_20261213_r1 as pilot

w, c = admission.worker, pilot.c
prior, read, access, records = pilot.prior, pilot.read, pilot.access, pilot.records
BASE = "logs/"+w.NAME
SOURCE = "source"
CTRL = "scripts/revision/"+Path(__file__).name


def path(key, label):
    return c.LOCAL/(BASE+"."+key+"."+label+".json")


def save(key,label,record):
    with path(key,label).open("x",encoding="utf-8") as out:
        json.dump(record,out,allow_nan=False,sort_keys=True)
        out.write("\n")


def reviewed():
    review=read(BASE+"_controller_independent_review.json")
    tests=read(BASE+"_controller_tests.json")
    if ((review["independent"],review["controller"],review["admission"])!=
            ("PASS",CTRL,"scripts/revision/"+Path(admission.__file__).name)
            or (tests["main"],tests["python_exit"],tests["test_module"])!=
               ("PASS",0,"tests.test_"+w.NAME+"_controller")):
        raise RuntimeError("stored check interfaces, reviews and tests required")
    return pilot.reviewed()


def original(spec,case):
    receipt=read(pilot.path(case,"receipt"))
    t,node=receipt["task_id"],receipt["node"]
    expected=pilot.descriptor(spec,case,node)
    copied=read(pilot.path(case,"first_copy"))
    target=pilot.BASE+"_originals/"+case+"/complete.json"
    if (receipt!=dict(expected,state=c.original.SUBMITTED,task_id=t,result_sync=False,scientific_acceptance=False)
            or copied!=read(pilot.path(case,"collect.disposition"))
            or copied["original"]!=target or copied["state"]!="PILOT_FIRST_COPY_PENDING_STORED_CHECK"
            or copied["case"]!=case or copied["scientific_acceptance"] is not False):
        raise RuntimeError("original pilot receipt or first copy differs")
    node=pilot.execution_node(case,receipt)
    summary=read(target)
    if any(summary[k]!=v for k,v in pilot.expected(spec,case,node,t).items()):
        raise ValueError("pilot does not match original controls")
    return w.original_request(case,t,node,copied,summary)


def pack():
    bodies=[(c.LOCAL/"scripts/revision"/n).read_bytes() for n in admission.NAMES]
    members=[dict(name=n,bytes=len(b)) for n,b in zip(admission.NAMES,bodies)]
    wire=compact([dict(m,body_b64=base64.b64encode(b).decode()) for m,b in zip(members,bodies)]).encode()
    if len(wire)>65536:
        raise ValueError("check package too large")
    return wire,members


def compact(obj):
    return json.dumps(obj,sort_keys=True,allow_nan=False,separators=(",",":"))


def retain(key,label,result,gateway):
    save(key,label,dict(selected_gateway=gateway,returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    if result.returncode or result.stderr or len(result.stdout.encode())>65536:
        raise RuntimeError("remote request incomplete")
    return json.loads(result.stdout)


def install(spec,case):
    original(spec,case)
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


def descriptor(req):
    spec=w.specification(req)
    node,case=req["node"],req["case"]
    cmd=shlex.join(["timeout","3600s","env",*[k+"="+v for k,v in c.ENV.items()],
                    str(w.PYTHON),"-B",str(w.SNAPSHOT/(w.NAME+".py")),
                    "--case",case,"--request",compact(req),"--write"])
    return dict(case=case,node=node,output=spec["output"],cmd=cmd,cwd=str(w.ROOT),
                signature="sensing-compressibility/"+w.NAME+"/"+case,
                cpu_cores=1,ram_mb=4096,allowed_nodes=[node],no_auto_requeue=True)


def submit(spec,case):
    if any(path(case,k).exists() for k in ("submission_intent","submission_result","receipt")):
        raise RuntimeError("submission consumed; follow original only")
    req=original(spec,case)
    item,node=descriptor(req),req["node"]
    query=admission.request(req,spec,read(pilot.path(pilot.SOURCE,"prepared")),read(path(SOURCE,"prepared")))
    args=c.arguments(dict(item,family=case))
    args[args.index("--description")+1] = "EPA stored pilot verification "+case
    args[args.index("--cpu-training-justification")+1] = "Original pilot: audit stored daily counts, contrasts and reuse only, no refit."
    command = access.transport.python_command(admission.NODE,compact(query),environment=c.ENV)
    prior.no_existing(item)
    save(case,"submission_intent",dict(item,state="CONSUMED_BEFORE_STORED_CHECK_ADMISSION"))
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
            or ids[0]==req["task_id"]):
        raise RuntimeError("unconfirmed submission; no replay")
    task = ids[0]
    status = c.match(records.exact_queue_records([task])[task],item,task)
    result = dict(item,state=c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
    save(case,"receipt",result)
    save(case,"submission_status",status)
    return result


def collect(spec,case):
    dest = c.LOCAL/(BASE+"_originals")/case
    if path(case,"readback_intent").exists() or dest.exists():
        raise RuntimeError("first collection consumed")
    receipt=read(path(case,"receipt"))
    task,node=receipt["task_id"],receipt["node"]
    req=original(spec,case)
    item=descriptor(req)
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
    wanted = dict(w.specification(req)["expected_complete"],scheduler_task_id=task)
    save(case,"readback_intent",dict(task_id=task,node=node,expected=wanted,observation=state))
    cmd = access.transport.python_command(c.protocol.SMALL_SOURCE,node,task,row["exit_status_path"],row["exit_status_token"],
            row["log_path"],item["output"],str(row["exit_code"]),compact(wanted),environment=c.ENV)
    with access.KeyObservationSession(c.protocol.keys()) as session:
        value = retain(case,"readback_result",session.node(node,cmd,timeout=35),session.selected_gateway)
    if ((value["task_id"],value["node"],value["original_exit_code"],value["original_exit_token_matches"])
            !=(task,node,row["exit_code"],True) or row["exit_code"]):
        raise RuntimeError("failed verification or different original exit")
    if (value["state"]!="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY"
            or value["remote_path"]!=item["output"]+"/complete.json"):
        raise RuntimeError("verification file differs")
    body = base64.b64decode(value["data_base64"],validate=True)
    if not 0<len(body)==value["bytes"]<=32768:
        raise RuntimeError("wrong small verification report size")
    report = json.loads(body)
    if any(type(report[k]) is not type(v) or report[k]!=v for k,v in wanted.items()):
        raise RuntimeError("verification report or matched coverage differs")
    dest.mkdir(parents=True,exist_ok=False)
    target=dest/"complete.json"
    with target.open("xb") as stream:
        stream.write(body)
    if target.read_bytes()!=body:
        raise RuntimeError("verification first copy differs")
    result=dict(state="STORED_CHECK_FIRST_COPY_PENDING_ACCEPTANCE",task_id=task,pilot_task_id=req["task_id"],
                node=node,case=case,original=target.relative_to(c.LOCAL).as_posix(),original_bytes=len(body),
                original_exit_code=0,original_exit_token_matches=True,first_copy_bytes_compared=True,scientific_acceptance=False)
    save(case,"first_copy",result)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("install","submit","collect"))
    parser.add_argument("--case",choices=w.CASES,required=True)
    args=parser.parse_args()
    if Path.cwd().resolve()!=c.LOCAL.resolve():
        parser.error("canonical cwd only")
    try:
        spec=reviewed()
        result={"install":install,"submit":submit,"collect":collect}[args.phase](spec,args.case)
        code=0
    except Exception as exc:
        result=dict(state="HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY",error_type=type(exc).__name__,error=str(exc))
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
