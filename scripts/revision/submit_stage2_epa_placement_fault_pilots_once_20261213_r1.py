"""Two EPA validation placement/outage pilots. Source and original reports only; no expansion."""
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
from scripts.revision import stage2_epa_placement_fault_pilot_admission_20261213_r1 as admission
import submit_sensing_v3_operational_folds_once_20261213_r1 as c
import stage2_epa_placement_fault_check_20261213_r1 as check

w = admission.pilot
prior, read, access, records = c.original.prior, c.read, c.access, c.records
BASE = "logs/"+w.NAME
SOURCE = "source"
CTRL = "scripts/revision/"+Path(__file__).name
RELEASE = "configs/"+w.NAME+".reviewed_inputs.json"
INTERFACES = "logs/stage2_epa_placement_fault_pilot_interfaces_20261213_r1_independent_review.json"


def path(key, label):
    return c.LOCAL/(BASE+"."+key+"."+label+".json")


def save(key,label,record):
    with path(key,label).open("x",encoding="utf-8") as out:
        json.dump(record,out,allow_nan=False,sort_keys=True)
        out.write("\n")


def reviewed():
    original = read(BASE+"_independent_review.json")
    interfaces = read(INTERFACES)
    review = read(BASE+"_controller_independent_review.json")
    tests = read(BASE+"_controller_tests.json")
    release = read(BASE+"_inputs_release.json")
    if ((original["independent"],original["worker"])!=("PASS","scripts/revision/"+w.NAME+".py")
            or (interfaces["independent"],interfaces["admission"],interfaces["worker"])!=
            ("PASS","scripts/revision/"+Path(admission.__file__).name,"scripts/revision/"+check.NAME+".py")
            or (review["independent"],review["controller"])!=("PASS",CTRL)
            or (tests["main"],tests["python_exit"],tests["test_module"])!=("PASS",0,"tests.test_"+w.NAME+"_controller")
            or (release["main"],release["independent"],release["spec"],release["cases"],release["future_read"])
            !=("REVIEWED_TWO_PILOT_INPUTS","PASS",RELEASE,list(w.CASES),False)):
        raise RuntimeError("separate worker, admission, storage, controller and input release required")
    spec=read(RELEASE)
    admission._binding(spec)
    return spec


def compact(obj):
    return json.dumps(obj,sort_keys=True,allow_nan=False,separators=(",",":"))


def retain(key,label,result,gateway):
    save(key,label,dict(selected_gateway=gateway,returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    if result.returncode or result.stderr or len(result.stdout.encode())>65536:
        raise RuntimeError("remote request incomplete")
    return json.loads(result.stdout)


def install(spec):
    wire,members = admission.pack(spec)
    save(SOURCE,"installation_intent",dict(members=members,release=RELEASE,scientific_execution=False))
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


def descriptor(spec,case,node):
    w.validate_spec(spec)
    if case not in w.CASES or node not in admission.NODES:
        raise ValueError("pilot case or node differs")
    cmd = shlex.join(["timeout","14400s","env",*[k+"="+v for k,v in c.ENV.items()],
                      str(w.PYTHON),"-B",str(w.SNAPSHOT/(w.NAME+".py")),"--case",case,"--write"])
    return dict(case=case,node=node,output=str(w.OUTPUT/case),cmd=cmd,cwd=str(w.ROOT),
                signature="sensing-compressibility/"+w.NAME+"/"+case,
                cpu_cores=1,ram_mb=4096,allowed_nodes=[node],no_auto_requeue=True)


def submit(spec,case,node):
    if any(path(case,k).exists() for k in ("submission_intent","submission_result","receipt")):
        raise RuntimeError("submission consumed; follow original only")
    item=descriptor(spec,case,node)
    query=admission.request(node,case,spec,read(path(SOURCE,"prepared")))
    args=c.arguments(dict(item,family=case))
    args[args.index("--description")+1] = "EPA validation placement and outage pilot "+case
    args[args.index("--cpu-training-justification")+1] = "Fixed sample-LMMSE controls; validation only, no model training or future."
    command = access.transport.python_command(admission.NODE,compact(query),environment=c.ENV)
    prior.no_existing(item)
    save(case,"submission_intent",dict(item,state="CONSUMED_BEFORE_FRESH_PILOT_ADMISSION"))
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
            or ids[0] in read(admission.BINDING)["inventory"][case]["source_tasks"].values()):
        raise RuntimeError("unconfirmed submission; no replay")
    task = ids[0]
    status = c.match(records.exact_queue_records([task])[task],item,task)
    result = dict(item,state=c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
    save(case,"receipt",result)
    save(case,"submission_status",status)
    return result


def expected(spec,case,node,task):
    cfg=spec["cases"][case]
    return dict(schema=w.NAME,state=w.STATE,scheduler_task_id=task,node=node,uid=1004,gid=1008,case=case,
                original_budget=cfg["budget"],output=str(w.OUTPUT/case),method=spec["method"],
                source_tasks={role:ref["task"] for role,ref in w._references(case,spec).items()},
                priorities=spec["priorities"],nominal_percent=spec["nominal_percent"],failed_counts=cfg["failed_counts"],
                realized_fractions=[n/cfg["budget"] for n in cfg["failed_counts"]],controls=cfg["controls"],
                views=list(w.VIEWS),valid_counts=cfg["valid_counts"],calendar_days=365,
                nominal_conditions=cfg["nominal_new_controls"],paired_columns=cfg["nominal_new_view_columns"],
                runtime=admission.RUNTIME,future_read=False,inference_or_selection=False,scientific_acceptance=False)


def execution_node(case,receipt):
    """Resolve a recorded pre-launch move only after validating the submission."""
    change=path(case,"reassignment."+receipt["task_id"])
    if not change.is_file():
        return receipt["node"]
    record=read(change)
    facts=record["admission"]
    node=record["to_node"]
    if (record["original_receipt"]!=receipt or record["before"]["status"]!="queued"
            or record["before"]["started_at"] is not None or record["before"]["node"] is not None
            or node not in admission.NODES or node==receipt["node"]
            or (facts["node"],facts["case"],facts["output"])!=(node,case,receipt["output"])
            or facts["state"]!="EPA_PLACEMENT_FAULT_VISIBILITY_ONLY" or facts["output_absent"] is not True):
        raise ValueError("pilot reassignment differs from submission or node admission")
    return node


def collect(spec,case):
    dest = c.LOCAL/(BASE+"_originals")/case
    if path(case,"readback_intent").exists() or dest.exists():
        raise RuntimeError("first collection consumed")
    receipt=read(path(case,"receipt"))
    task,node=receipt["task_id"],receipt["node"]
    item=descriptor(spec,case,node)
    if receipt!=dict(item,state=c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False):
        raise ValueError("wrong pilot receipt")
    node=execution_node(case,receipt)
    item=descriptor(spec,case,node)
    row = records.exact_queue_records([task])[task]
    state = c.match(row,item,task)
    if not prior.retained.terminal_row(row):
        return dict(state=c.original.NOT_TERMINAL,task_id=task,observation=state)
    if (row["node"]!=node or not row.get("started_at") or type(row.get("exit_code")) is not int
            or not row.get("exit_status_token") or not row["exit_status_path"].startswith("/tmp/scheduleurm_exit_"+task+"_")
            or row.get("log_path")!="/tmp/sched_"+task+".log"):
        raise RuntimeError("pilot launch identity incomplete")
    wanted = expected(spec,case,node,task)
    save(case,"readback_intent",dict(task_id=task,node=node,expected=wanted,observation=state))
    cmd = access.transport.python_command(c.protocol.SMALL_SOURCE,node,task,row["exit_status_path"],row["exit_status_token"],
            row["log_path"],item["output"],str(row["exit_code"]),compact(wanted),environment=c.ENV)
    with access.KeyObservationSession(c.protocol.keys()) as session:
        value = retain(case,"readback_result",session.node(node,cmd,timeout=35),session.selected_gateway)
    if ((value["task_id"],value["node"],value["original_exit_code"],value["original_exit_token_matches"])
            !=(task,node,row["exit_code"],True) or row["exit_code"]):
        raise RuntimeError("failed pilot or different original exit")
    if (value["state"]!="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY"
            or value["remote_path"]!=item["output"]+"/complete.json"):
        raise RuntimeError("pilot file differs")
    body = base64.b64decode(value["data_base64"],validate=True)
    if not 0<len(body)==value["bytes"]<=32768:
        raise RuntimeError("wrong small pilot report size")
    report = json.loads(body)
    if any(type(report[k]) is not type(v) or report[k]!=v for k,v in wanted.items()):
        raise RuntimeError("pilot report or matched coverage differs")
    dest.mkdir(parents=True,exist_ok=False)
    target=dest/"complete.json"
    with target.open("xb") as stream:
        stream.write(body)
    if target.read_bytes()!=body:
        raise RuntimeError("pilot first copy differs")
    result=dict(state="PILOT_FIRST_COPY_PENDING_STORED_CHECK",task_id=task,node=node,case=case,
                original=target.relative_to(c.LOCAL).as_posix(),original_bytes=len(body),original_exit_code=0,
                original_exit_token_matches=True,first_copy_bytes_compared=True,scientific_acceptance=False)
    save(case,"first_copy",result)
    check.original_request(case,task,node,result,report)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("install","submit","collect"))
    parser.add_argument("--case",choices=w.CASES)
    parser.add_argument("--node",choices=admission.NODES)
    args=parser.parse_args()
    if (Path.cwd().resolve()!=c.LOCAL.resolve() or (args.phase=="install")!=(args.case is None)
            or (args.phase=="submit")!=(args.node is not None)):
        parser.error("canonical cwd; install takes no options; submit needs case and node; collect only case")
    try:
        spec=reviewed()
        if args.phase=="install":
            result=install(spec)
        elif args.phase=="submit":
            result=submit(spec,args.case,args.node)
        else:
            result=collect(spec,args.case)
        code=0
    except Exception as exc:
        result=dict(state="HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY",error_type=type(exc).__name__,error=str(exc))
        code=2
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key,None)
    if result["state"]!=c.original.NOT_TERMINAL:
        save(args.case or SOURCE,args.phase+".disposition",result)
    print(compact(result))
    return code


if __name__=="__main__":
    raise SystemExit(main())
