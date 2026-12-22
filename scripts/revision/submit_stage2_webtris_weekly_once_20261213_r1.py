"""One Scheduleurm analysis of the accepted M25 daily losses. No fit or new prediction."""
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
import stage2_webtris_weekly_worker_20261213_r1 as w
import submit_sensing_v3_operational_folds_once_20261213_r1 as c

prior, read, access, records = c.original.prior, c.read, c.access, c.records
BASE = "logs/"+w.NAME
CTRL = "scripts/revision/"+Path(__file__).name


def path(label):
    return c.LOCAL/(BASE+"."+label+".json")


def save(label,record):
    with path(label).open("x",encoding="utf-8") as out:
        json.dump(record,out,allow_nan=False,sort_keys=True)
        out.write("\n")


def reviewed():
    review=read(BASE+"_independent_review.json")
    tests=read(BASE+"_tests.json")
    if (review["independent"]!="PASS" or review["controller"]!=CTRL
            or review["worker"]!="scripts/revision/"+w.NAME+".py"
            or review["analysis"]!="scripts/revision/"+w.weekly.__name__+".py"
            or tests["python_exit"]!=0 or tests["main"]!="PASS"):
        raise ValueError("independent review and new tests required")
    original=read("logs/stage2_eea_webtris_matched_placement_pilots_20261117_r1.accepted.json")
    window=read("logs/"+w.weekly.WINDOW+".dispatch.prepared.json")
    if (original["independent"]!="PASS_DETERMINISTIC_PILOTS_PERSISTED_DAILY_ONLY"
            or [(r["task_id"],r["original_exit_code"],r["original_exit_token_matches"])
                for r in original["cases"] if r["case"]==w.CASE]!=[("t30982",0,True)]
            or not window["first_copy_bytes_compared"]
            or window["members"][0]!=dict(name=w.WINDOW_SOURCE.name,bytes=17355)):
        raise ValueError("accepted deterministic inputs and original module required")


def compact(obj):
    return json.dumps(obj,sort_keys=True,allow_nan=False,separators=(",",":"))


def package():
    files = [(Path(m.__file__).name,Path(m.__file__).read_bytes()) for m in (w,w.weekly)]
    members = [dict(name=n,bytes=len(b)) for n,b in files]
    wire = compact([dict(r,body_b64=base64.b64encode(b).decode()) for r,(_,b) in zip(members,files)]).encode()
    if len(wire)>65536:
        raise ValueError("source exceeds original bound")
    return wire,members


def retain(label,result,gateway):
    save(label,dict(selected_gateway=gateway,returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    if result.returncode or result.stderr or len(result.stdout.encode())>65536:
        raise RuntimeError("remote request incomplete")
    return json.loads(result.stdout)


def install():
    wire,members = package()
    save("installation_intent",dict(members=members,scientific_execution=False))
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
        result = retain("installation_result",reply,session.selected_gateway)
    if result!=prior.retained.prepared(members):
        raise RuntimeError("installation unconfirmed")
    save("prepared",result)
    return result



def descriptor(node):
    if node not in w.NODES or w.RESOURCES!=dict(cpu_cores=1,ram_mib=4096,timeout_seconds=3600):
        raise ValueError("wrong node or resources")
    cmd = shlex.join(["timeout","3600s","env",*[k+"="+v for k,v in c.ENV.items()],
                      str(w.PYTHON),"-B",str(w.SNAPSHOT/(w.NAME+".py")),"--write"])
    return dict(family=w.CASE,node=node,output=str(w.OUTPUT/w.CASE),cmd=cmd,cwd=str(w.ROOT),
                signature="sensing-compressibility/"+w.NAME+"/"+w.CASE,
                cpu_cores=1,ram_mb=4096,allowed_nodes=[node],no_auto_requeue=True)


# Keep the established identity, stat-only inputs, output vacancy, runtime and live resource
# checks. The second new member is the weekly analysis, not a JSON config.
def node_source():
    src=c.protocol.NODE
    start=src.index("with (snapshot/members[1]['name'])")
    stop=src.index("import numpy,scipy",start)
    return src[:start]+"""if worker.source_inputs()!=inputs or worker.CASE!=case or str(worker.OUTPUT/case)!=output:
 raise RuntimeError('weekly source bindings differ')
if pathlib.Path(worker.weekly.__file__).resolve()!=snapshot/members[1]['name']:
 raise RuntimeError('weekly analysis not imported from its snapshot')
worker.window_module()
"""+src[stop:]


def check_admission(item,inputs,facts):
    if ((facts["state"],facts["node"],facts["case"],facts["uid"],facts["gid"])!=
            ("NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY",item["node"],item["family"],1004,1008)
            or facts["runtime"]!=dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1")
            or facts["resource_ready"] is not True
            or any(facts[k] is not False for k in ("arrays_read","scientific_execution","capacity_reserved"))
            or len(facts["inputs"])!=len(inputs)
            or {r["role"]:r["path"] for r in facts["inputs"] if r["ready"] is True} != {k:v["path"] for k,v in inputs.items()}
            or any(inputs[r["role"]].get("existing_observed_size",r["bytes"])!=r["bytes"] for r in facts["inputs"])):
        raise RuntimeError("original files, modules, runtime or resources not ready")


def submit(node):
    family=w.CASE
    if any(path(k).exists() for k in ("submission_intent","submission_result","receipt")):
        raise RuntimeError("submission consumed; follow original only")
    item, inputs = descriptor(node), w.source_inputs()
    _,members = package()
    if read(path("prepared"))!=prior.retained.prepared(members):
        raise RuntimeError("reviewed installation required")
    args = c.arguments(item)
    args[args.index("--description")+1] = "WebTRIS primary M25 weekly validation decomposition"
    args[args.index("--cpu-training-justification")+1] = "Stored validation SSE and counts only. No model, raw observations or future."
    command = access.transport.python_command(node_source(),node,str(w.SNAPSHOT),item["output"],
              str(w.PYTHON),family,compact(members),compact(inputs),"4096",environment=c.ENV)
    prior.no_existing(item)
    save("submission_intent",dict(item,state="CONSUMED_BEFORE_WEBTRIS_WEEKLY_ADMISSION"))
    start = time.monotonic()
    with access.KeyObservationSession(c.protocol.keys()) as session:
        facts = retain("visibility",session.node(node,command,timeout=45),session.selected_gateway)
    check_admission(item,inputs,facts)
    prior.no_existing(item)
    if not 0<=time.monotonic()-start<=120:
        raise RuntimeError("expired admission")
    save("fresh_admission",dict(item,captured_epoch=facts["captured_epoch"],capacity_reserved=False,
                                       final_resource_admission="Scheduleurm_live_claim_headroom_node_policy"))
    env = dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/"nodes.json"),
               SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for k in access.PASSWORD_ENVIRONMENTS:
        env.pop(k,None)
    try:
        reply = subprocess.run(args,cwd=c.LOCAL,env=env,capture_output=True,text=True,encoding="utf-8",
                               timeout=60,creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
    except subprocess.TimeoutExpired as exc:
        save("submission_result",dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError("uncertain submission; no replay") from exc
    save("submission_result",dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)",reply.stdout,re.I)
    if (reply.returncode or reply.stderr or len(reply.stdout.encode())>65536 or len(ids)!=1
            or ids[0] in ("t30945","t30951","t30982","t38207")):
        raise RuntimeError("unconfirmed submission; no replay")
    task = ids[0]
    status = c.match(records.exact_queue_records([task])[task],item,task)
    result = dict(item,state=c.original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
    save("receipt",result)
    save("submission_status",status)
    return result


def collect():
    family=w.CASE
    dest = c.LOCAL/(BASE+"_originals")/family
    if path("readback_intent").exists() or dest.exists():
        raise RuntimeError("first collection consumed")
    receipt = read(path("receipt"))
    task,node = receipt["task_id"],receipt["node"]
    item = descriptor(node)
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
    wanted = w.expected(task,node)
    save("readback_intent",dict(task_id=task,node=node,expected=wanted,observation=state))
    cmd = access.transport.python_command(c.protocol.SMALL_SOURCE,node,task,row["exit_status_path"],row["exit_status_token"],
            row["log_path"],item["output"],str(row["exit_code"]),compact(wanted),environment=c.ENV)
    with access.KeyObservationSession(c.protocol.keys()) as session:
        value = retain("readback_result",session.node(node,cmd,timeout=35),session.selected_gateway)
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
    if (any(type(report[k]) is not type(v) or report[k]!=v for k,v in wanted.items())
            or [len(report[k]) for k in ("pooled","weekly","changes")]!=[32,96,8]):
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
    save("first_copy",result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("install","submit","collect"))
    parser.add_argument("--node",choices=w.NODES)
    args = parser.parse_args()
    if Path.cwd().resolve()!=c.LOCAL.resolve() or (args.phase=="submit")!=(args.node is not None):
        parser.error("use canonical cwd, node only for submit")
    try:
        reviewed()
        if args.phase=="install":
            result=install()
        elif args.phase=="submit":
            result=submit(args.node)
        else:
            result=collect()
        code=0
    except Exception as exc:
        result=dict(state="HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY",error_type=type(exc).__name__,error=str(exc))
        code=2
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key,None)
    if result["state"]!=c.original.NOT_TERMINAL:
        save(args.phase+".disposition",result)
    print(compact(result))
    return code


if __name__=="__main__":
    raise SystemExit(main())
