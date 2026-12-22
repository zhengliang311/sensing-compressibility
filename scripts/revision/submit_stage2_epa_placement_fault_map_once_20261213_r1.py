"""One metadata-only ownership map per accepted EPA pilot, no scoring or shard release."""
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
from scripts.revision import stage2_epa_placement_fault_map_admission_20261213_r1 as admission
from scripts.revision import stage2_epa_placement_fault_map_binding_20261213_r1 as binding

w, c = admission.worker, binding.check.c
prior, read, access, records = c.original.prior, c.read, c.access, c.records
compact = binding.check.compact
BASE = "logs/"+w.NAME
REVIEW = "logs/stage2_epa_placement_fault_map_20261213_r1"
SOURCE = "source"
CTRL = "scripts/revision/"+Path(__file__).name


def path(key, label):
    return c.LOCAL/(BASE+"."+key+"."+label+".json")


def save(key,label,record):
    with path(key,label).open("x",encoding="utf-8") as out:
        json.dump(record,out,allow_nan=False,sort_keys=True)
        out.write("\n")


def reviewed():
    review=read(REVIEW+"_controller_independent_review.json")
    tests=read(REVIEW+"_controller_tests.json")
    if ((review["independent"],review["controller"],review["admission"],review["worker"])!=
            ("PASS",CTRL,"scripts/revision/"+Path(admission.__file__).name,"scripts/revision/"+w.NAME+".py")
            or (tests["main"],tests["python_exit"],tests["test_module"])!=
               ("PASS",0,"tests.test_stage2_epa_placement_fault_map_20261213_r1_controller")):
        raise RuntimeError("map admission, transport and controller review required")
    for module, key in ((w,"worker"),(binding,"binding")):
        name=Path(module.__file__).stem
        original=read("logs/"+name+"_independent_review.json")
        if original["independent"]!="PASS" or original[key]!="scripts/revision/"+name+".py":
            raise RuntimeError("original map or decision interface not reviewed")


def pack():
    bodies=[(c.LOCAL/"scripts/revision"/n).read_bytes() for n in admission.NAMES]
    members=[dict(name=n,bytes=len(b)) for n,b in zip(admission.NAMES,bodies)]
    wire=compact([dict(m,body_b64=base64.b64encode(b).decode()) for m,b in zip(members,bodies)]).encode()
    if len(wire)>65536:
        raise ValueError("map package too large")
    return wire,members


def retain(key,label,result,gateway):
    save(key,label,dict(selected_gateway=gateway,returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    if result.returncode or result.stderr or len(result.stdout.encode())>65536:
        raise RuntimeError("remote request incomplete")
    return json.loads(result.stdout)


def install(case):
    binding.request(case)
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
    if node not in w.NODES or case not in w.CASES:
        raise ValueError("approved map case and node required")
    packed=base64.b64encode(zlib.compress(compact(req).encode())).decode("ascii")
    if w.decode_request(packed)!=req:
        raise ValueError("loss of pilot or accepted input in delivery")
    cmd=shlex.join(["timeout","3600s","env",*[k+"="+v for k,v in c.ENV.items()],
                    str(w.PYTHON),"-B",str(w.SNAPSHOT/(w.NAME+".py")),
                    "--case",case,"--request",packed,"--write"])
    return dict(case=case,node=node,output=str(w.OUTPUT/case),cmd=cmd,cwd=str(w.ROOT),
                signature="sensing-compressibility/"+w.NAME+"/"+case,
                cpu_cores=1,ram_mb=4096,allowed_nodes=[node],no_auto_requeue=True)


def arguments(item):
    args=c.arguments(dict(item,family=item["case"]))
    args[args.index("--description")+1] = "EPA placement fault owner map "+item["case"]
    args[args.index("--cpu-training-justification")+1] = "Metadata only: match existing pilot and normal references, no fit."
    args.extend(["--ram-resource-family",item["signature"]])
    if len(subprocess.list2cmdline(args))>7600:
        raise ValueError("map request too long for local batch entry")
    return args


def match(row,item,task):
    if row.get("ram_resource_family")!=item["signature"] or row.get("ram_mb")!=item["ram_mb"]:
        raise ValueError("expected distinct map memory family and original allocation")
    return c.match(row,item,task)


def submit(case,node):
    if any(path(case,k).exists() for k in ("submission_intent","submission_result","receipt")):
        raise RuntimeError("submission consumed; follow original only")
    req=binding.request(case)
    item=descriptor(req,case,node)
    query=admission.request(node,case,req,read(path(SOURCE,"prepared")))
    args=arguments(item)
    command = access.transport.python_command(admission.NODE,compact(query),environment=c.ENV)
    prior.no_existing(item)
    save(case,"submission_intent",dict(item,state="CONSUMED_BEFORE_MAP_ADMISSION"))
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
            or ids[0] in (query["pilot_task_id"],query["verification_task_id"])):
        raise RuntimeError("unconfirmed submission; no replay")
    task = ids[0]
    status = match(records.exact_queue_records([task])[task],item,task)
    result = dict(item,state=c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
    save(case,"receipt",result)
    save(case,"submission_status",status)
    return result


def check_summary(report,wanted,req):
    case=wanted["case"]
    cfg=req["spec"]["cases"][case]
    arms=cfg["controls"]
    grid=wanted["budgets"]
    width=len(arms)*400
    total=len(grid)*width
    if (any(type(report[k]) is not type(v) or report[k]!=v for k,v in wanted.items())
            or report["controls"]!=arms or report["unavailable"]!=cfg.get("unavailable",{})
            or report["nominal_conditions"]!=total or report["groups_per_priority_family"]!=total//100
            or (report["random_draws_per_group"],report["directed_draws_per_group"])!=(99,1)
            or report["nominal_weights_exact"] is not True or not 0<report["map_bytes"]<=w.MAP_LIMIT
            or not all(math.isfinite(report[k]) and report[k]>0 for k in ("elapsed_seconds","peak_rss_kib"))
            or report["equal_survivor_groups_not_redirected"]<0):
        raise ValueError("map identity, nominal coverage, weights or resources differ")
    counts=dict(primary=0,placement_pilot=0,new=0)
    for k,r in zip(grid,report["by_budget"],strict=True):
        use_pilot=k==cfg["budget"]
        inherited=req["original"]["computed_owner_coordinates"] if use_pilot else 0
        full=width if k==grid[-1] else 0
        if (any(type(v) is not int or v<0 for v in r.values())
                or (r["budget"],r["nominal_controls"])!=(k,width)
                or not 1<=r["primary_owners_reused"]<=400 or r["pilot_owners_reused"]!=inherited
                or not (r["pilot_reference_rows"]>=req["original"]["nominal_conditions"] if use_pilot
                        else r["pilot_reference_rows"]==0)
                or r["full_set_reference_rows"]!=full
                or r["new_owners"]+r["new_alias_rows"]+r["pilot_reference_rows"]+full!=width
                or (r["new_alias_rows"] and not r["new_owners"])):
            raise ValueError("map budget, pilot reference or full-set alias differs")
        counts["primary"]+=r["primary_owners_reused"]
        counts["placement_pilot"]+=inherited
        counts["new"]+=r["new_owners"]
    if (report["owner_counts"]!=counts or report["new_owners"]!=counts["new"]
            or report["control_rows_reusing_work"]!=total-counts["new"]):
        raise ValueError("map direct and reused owner totals differ")


def collect(case):
    dest = c.LOCAL/(BASE+"_originals")/case
    if path(case,"readback_intent").exists() or dest.exists():
        raise RuntimeError("first collection consumed")
    receipt=read(path(case,"receipt"))
    task,node=receipt["task_id"],receipt["node"]
    req=binding.request(case)
    item=descriptor(req,case,node)
    if receipt!=dict(item,state=c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False):
        raise ValueError("wrong map receipt")
    row = records.exact_queue_records([task])[task]
    state = match(row,item,task)
    if row.get("launch_fail_count"):
        raise RuntimeError("ambiguous map launch history; reconcile original attempts first")
    if row["status"] not in ("done","failed") or row.get("terminal_transition_deferred") or not row.get("finished_at"):
        return dict(state=c.original.NOT_TERMINAL,task_id=task,observation=state)
    if (row["node"]!=node or not row.get("started_at") or type(row.get("exit_code")) is not int
            or not row.get("exit_status_token") or not row["exit_status_path"].startswith("/tmp/scheduleurm_exit_"+task+"_")
            or row.get("log_path")!="/tmp/sched_"+task+".log"):
        raise RuntimeError("map launch identity incomplete")
    wanted = w.expected(case,req,task,node)
    save(case,"readback_intent",dict(task_id=task,node=node,expected=wanted,observation=state))
    cmd = access.transport.python_command(c.protocol.SMALL_SOURCE,node,task,row["exit_status_path"],row["exit_status_token"],
            row["log_path"],item["output"],str(row["exit_code"]),compact(wanted),environment=c.ENV)
    with access.KeyObservationSession(c.protocol.keys()) as session:
        value = retain(case,"readback_result",session.node(node,cmd,timeout=35),session.selected_gateway)
    if ((value["task_id"],value["node"],value["original_exit_code"],value["original_exit_token_matches"])
            !=(task,node,row["exit_code"],True) or row["exit_code"]):
        raise RuntimeError("failed map or different original exit")
    if (value["state"]!="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY"
            or value["remote_path"]!=item["output"]+"/complete.json"):
        raise RuntimeError("map file differs")
    body = base64.b64decode(value["data_base64"],validate=True)
    if not 0<len(body)==value["bytes"]<=32768:
        raise RuntimeError("wrong small map report size")
    report = json.loads(body)
    check_summary(report,wanted,req)
    dest.mkdir(parents=True,exist_ok=False)
    target=dest/"complete.json"
    with target.open("xb") as stream:
        stream.write(body)
    if target.read_bytes()!=body:
        raise RuntimeError("map first copy differs")
    result=dict(state="MAP_FIRST_COPY_PENDING_ACCEPTANCE",task_id=task,pilot_task_id=wanted["pilot_task_id"],
                verification_task_id=wanted["verification_task_id"],
                node=node,case=case,original=target.relative_to(c.LOCAL).as_posix(),original_bytes=len(body),
                original_exit_code=0,original_exit_token_matches=True,first_copy_bytes_compared=True,scientific_acceptance=False)
    save(case,"first_copy",result)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("install","submit","collect"))
    parser.add_argument("--case",choices=w.CASES,required=True)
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
        save(SOURCE if args.phase=="install" else args.case,args.phase+".disposition",result)
    print(compact(result))
    return code


if __name__=="__main__":
    raise SystemExit(main())
