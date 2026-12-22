"""V3 predict-only Scheduleurm folds. Share the installed sources, not the panel data."""
import argparse
import base64
import json
import math
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import submit_sensing_epa1496_continuation_and_v3_training_once_20261213_r1 as original
import sensing_v3_fold_visibility_20261213_r1 as visibility

delivery, worker = visibility.delivery, visibility.worker
records, access, protocol = original.records, original.access, original.protocol
LOCAL, ENV, read = original.LOCAL, original.ENV, original.read
FAMILIES = ("EPA", "EEA", "WebTRIS")
SOURCE = "operational_source"
PREFIX = "logs/sensing_v3_operational_folds_20261213_r1"
CONTROL = "scripts/revision/" + Path(__file__).name
VISIBILITY = "scripts/revision/sensing_v3_fold_visibility_20261213_r1.py"
MAIN = "logs/sensing_v3_operational_training_accepted_20261213_1149_r1.json"
INDEPENDENT = "logs/sensing_v3_operational_training_independent_20261213_1149_r1.json"
ACCEPT = "PASS_TRAINING_FEATURES_ONLY"
SENSITIVITY = "with_synthetic"
POWER_TASKS = {"tamu_load_N1125":"t46045", "simbench_power_L0":"t46046"}
POWER_MAIN = "logs/sensing_v3_synthetic_training_accepted_20261213_1149_r1.json"
POWER_INDEPENDENT = "logs/sensing_v3_synthetic_training_independent_20261213_1149_r1.json"
ADDED = SENSITIVITY+"_packet"
REVIEW = "logs/sensing_v3_with_synthetic_forecast_20261213_1749_r1"


def bind(main, independent):
    """Only the joint training acceptance and its matching independent decision enter the panel."""
    return dict(panel="operational",cases=_cases(main,independent,"operational",delivery.TASKS,MAIN,INDEPENDENT))


def _cases(main,independent,panel,tasks,main_path,independent_path):
    if ((main["main"], main["independent"], main["independent_record"], main["training_inputs"]) !=
            (ACCEPT, ACCEPT, independent_path, "configs/"+worker.TRAIN)
            or (independent["independent"], independent["panel"]) != ("PASS",panel)
            or set(main["cases"]) != set(tasks) or set(independent["cases"]) != set(tasks)):
        raise ValueError("both training acceptances required: "+panel)
    cases = {}
    for case, task in tasks.items():
        row, other = main["cases"][case], independent["cases"][case]
        if ((row["case_id"], row["task_id"], other["case_id"], other["task_id"]) != (case,task,case,task)
                or row["fit_task"] != other["fit_task"] or other["original_exit_code"] != 0
                or other["independent"] != ACCEPT or row["scientific_acceptance"] is not True
                or row["same_fit_variance"] is not True or row["unavailable"] != []):
            raise ValueError("training acceptance identity differs: "+case)
        x = row["features"]
        if (any(x[k] != other[k] for k in ("N","K","holdout_family","unit"))
                or not all(math.isclose(x[k],other[t],rel_tol=1e-12,abs_tol=1e-15) for k,t in
                           (("s_tr","s_tr"),("raw_missing_fraction","raw_missing_fraction"),
                            ("covariance_effective_rank_ratio","ratio")))):
            raise ValueError("training summaries disagree: "+case)
        cases[case] = dict({k:row[k] for k in ("case_id","task_id","fit_task","features","unavailable",
                                              "same_fit_variance","scientific_acceptance")},
                           main_record=main_path, independent_record=independent_path)
    return cases


def sensitivity_packet(operational,main,independent,prepared):
    if main["panel"]!="synthetic_only" or operational["panel"]!="operational":
        raise ValueError("separate operational and power training decisions required")
    _,members=delivery.pack(operational)
    if prepared!=dict(state="V3_OPERATIONAL_SOURCE_INSTALLED_ONLY",members=members,
                      first_copy_bytes_compared=True,scientific_execution=False):
        raise ValueError("existing operational delivery required")
    cases=_cases(main,independent,"synthetic_only",POWER_TASKS,POWER_MAIN,POWER_INDEPENDENT)
    packet=dict(panel=SENSITIVITY,cases={**operational["cases"],**cases})
    worker.accepted_features(packet, read("configs/"+worker.TRAIN), SENSITIVITY, "TAMU")
    return packet


def reviewed_packet(panel="operational"):
    review = read(PREFIX+"_independent_review.json")
    tests = read(PREFIX+"_tests.json")
    software = read("logs/sensing_v3_fold_worker_independent_review_20261213_r1.json")
    transfer = read("logs/sensing_v3_operational_bundle_review_20261213_r1.json")
    if ((review["independent"],review["controller"],review["visibility"]) != ("PASS",CONTROL,VISIBILITY)
            or (software["independent"],software["worker"]) != ("PASS","scripts/revision/"+worker.NAME+".py")
            or (transfer["independent"],transfer["source"]) !=
               ("PASS","scripts/revision/sensing_v3_operational_bundle_20261213_r1.py")
            or (tests["main"],tests["python_exit"],tests["test_module"],tests["visibility_test_module"]) !=
               ("PASS",0,"tests.test_sensing_v3_operational_folds_20261213_r1",
                "tests.test_sensing_v3_fold_visibility_20261213_r1")):
        raise RuntimeError("V3 operational software reviews and tests required")
    operational=bind(read(MAIN),read(INDEPENDENT))
    if panel=="operational":
        return operational
    added,checks=read(REVIEW+"_independent_review.json"),read(REVIEW+"_tests.json")
    if (panel!=SENSITIVITY or (added["independent"],added["controller"],added["visibility"])!=("PASS",CONTROL,VISIBILITY)
            or (checks["main"],checks["python_exit"],checks["controller"])!=("PASS",0,CONTROL)):
        raise ValueError("separate sensitivity forecast review required")
    return sensitivity_packet(operational,read(POWER_MAIN),read(POWER_INDEPENDENT),read(path(SOURCE,"prepared")))


def path(family, label):
    return LOCAL/(PREFIX+"."+family+"."+label+".json")


def save(family, label, value):
    with path(family,label).open("x",encoding="utf-8") as out:
        json.dump(value,out,sort_keys=True,allow_nan=False)
        out.write("\n")


def retained(family, label, reply, gateway):
    save(family,label,dict(selected_gateway=gateway,returncode=reply.returncode,
                           stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("V3 request failed or incomplete; no later remote action")
    return json.loads(reply.stdout)


ADD_PACKET = """
import json,os,pathlib,socket,sys
if (socket.gethostname().split('.')[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('V3 source host differs')
snapshot=pathlib.Path(%r)
target=snapshot/'with_synthetic.training.json'
installed=json.loads(sys.argv[1])
if (json.loads((snapshot/'SOURCE_READY.json').read_bytes())!=installed
        or any((snapshot/r['name']).stat().st_size!=r['bytes'] for r in installed['members'])
        or target.exists() or pathlib.Path(%r).exists()):
    raise RuntimeError('V3 sources changed or sensitivity slot occupied')
data=sys.stdin.buffer.read(32769)
if not 0<len(data)==int(sys.argv[2])<=32768 or json.loads(data)['panel']!='with_synthetic':
    raise ValueError('invalid V3 training packet')
with target.open('xb') as out:
    out.write(data)
if target.read_bytes()!=data:
    raise RuntimeError('V3 first packet copy differs')
print(json.dumps(dict(state='V3_SENSITIVITY_PACKET_ONLY',name=target.name,bytes=len(data),
                      first_copy_bytes_compared=True,scientific_execution=False)))
""" % (str(worker.SNAPSHOT),str(worker.DATA/worker.NAME/SENSITIVITY))


def packet_bytes(packet):
    body=(json.dumps(packet,sort_keys=True,allow_nan=False,separators=(",",":"))+"\n").encode()
    if not 0<len(body)<=32768:
        raise ValueError("unexpected V3 training packet size")
    return body,dict(state="V3_SENSITIVITY_PACKET_ONLY",name="with_synthetic.training.json",
                     bytes=len(body),first_copy_bytes_compared=True,scientific_execution=False)


def install(packet):
    if packet["panel"]==SENSITIVITY:
        wire,expected=packet_bytes(packet)
        source=ADDED
        detail=dict(name=expected["name"])
        code=ADD_PACKET
        args=[json.dumps(read(path(SOURCE,"prepared")),separators=(",",":")),str(len(wire))]
    else:
        wire,members=delivery.pack(packet)
        source=SOURCE
        detail=dict(members=members)
        code=delivery.INSTALL
        args=[json.dumps([r["bytes"] for r in members])]
        expected=dict(state="V3_OPERATIONAL_SOURCE_INSTALLED_ONLY",members=members,
                      first_copy_bytes_compared=True,scientific_execution=False)
    if any(path(source,k).exists() for k in ("installation_intent","installation_result","prepared")):
        raise RuntimeError("V3 delivery already attempted")
    save(source,"installation_intent",dict(detail,wire_bytes=len(wire),scientific_execution=False))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(code,*args,environment=ENV)
        stdin,stdout,stderr = session.hpc.exec_command(command,timeout=45)
        stdin.write(wire)
        stdin.flush()
        stdin.channel.shutdown_write()
        stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537),"fold install stdout"),
                                        access.transport.channel_text(stderr.read(65537),"fold install stderr"),
                                        stdout.channel.recv_exit_status())
        result = retained(source,"installation_result",reply,session.selected_gateway)
    if result != expected:
        raise RuntimeError("V3 installation incomplete; no replay")
    save(source,"prepared",result)
    return result


def scope(panel,family):
    if panel=="operational" and family in FAMILIES:
        return family
    if panel==SENSITIVITY and family in (*FAMILIES,"TAMU","SimBench"):
        return panel+"."+family
    raise ValueError("unknown panel or held family")


def descriptor(family, node, panel="operational"):
    scope(panel,family)
    if node not in worker.NODES:
        raise ValueError("one approved CPU node required")
    spec = worker.specification(read("configs/"+worker.PLAN),panel,family,"predict")
    if spec["resources"] != dict(cpu_cores=1,ram_mib=4096,timeout_seconds=3600):
        raise ValueError("V3 task resources differ")
    cmd = shlex.join(["timeout","3600s","env",*[k+"="+v for k,v in ENV.items()],
                      str(worker.PYTHON),"-B",str(worker.SNAPSHOT/(worker.NAME+".py")),
                      "--panel",panel,"--family",family,"--phase","predict"])
    return dict(family=family,node=node,spec=spec,output=spec["output"],cmd=cmd,cwd=str(worker.ROOT),
                signature="sensing-compressibility/"+worker.NAME+"/"+panel+"/"+family+"/predict",
                cpu_cores=1,ram_mb=4096,allowed_nodes=[node],no_auto_requeue=True)


def arguments(item):
    panel=item.get("spec",{}).get("panel","operational")
    args=[records.CLI,"submit","--description","V3 "+panel+" held-out prediction "+item["family"],
            "--cmd",item["cmd"],"--cwd",item["cwd"],"--signature",item["signature"],
            "--project","sensing-compressibility","--cpu","1","--ram-mb","4096","--vram","0",
            "--no-auto-requeue","--protect-from-auto-eviction","--allow-no-ckpt","--skip-launch-staging",
            "--env-spec","none","--allowed-node",item["node"],"--allow-cpu-training",
            "--cpu-training-justification","V3 CPU-only regression on non-held development summaries; no held scores or future."]
    if panel==SENSITIVITY:
        args.extend(["--ram-resource-family",item["signature"]])
    return args


def match(row, item, task):
    """Keep the request unchanged. A scheduler estimate is neither a request nor a measured peak."""
    if row.get("node") not in (None,item["node"]):
        raise RuntimeError("wrong V3 node")
    update = None
    if item.get("spec",{}).get("panel")==SENSITIVITY and (
            row.get("ram_resource_family")!=item["signature"] or row.get("ram_mb")!=4096):
        raise RuntimeError("wrong sensitivity family or memory")
    if row.get("ram_mb") != item["ram_mb"]:
        update = row.get("last_resource_estimate_update") or {}
        if (row.get("ram_mb_explicit") is not True
                or (update.get("kind"),update.get("evidence_scope")) != ("ram_learned_project_lower","project")
                or item["ram_mb"] != 4096 or update.get("old_ram_mb") != item["ram_mb"]
                or update.get("new_ram_mb") != row.get("ram_mb") or not 512 <= row["ram_mb"] < item["ram_mb"]
                or not 0 < update.get("observed_mb",0) <= row["ram_mb"] or update.get("sample_count",0) <= 0
                or not row["submitted_at"] <= update["ts"] <= (row.get("started_at") or time.time())):
            raise RuntimeError("unexplained V3 scheduler estimate")
    original.check_row(row,dict(item,ram_mb=row["ram_mb"]),task)
    return dict(status=row["status"],submitted_ram_mb=item["ram_mb"],queue_ram_mb=row["ram_mb"],
                estimate_update=update,node=row.get("node"),dispatch_attempt_count=row.get("dispatch_attempt_count"),
                started_at=row.get("started_at"),finished_at=row.get("finished_at"),exit_code=row.get("exit_code"))


def submit(packet, family, node):
    panel=packet["panel"]
    key=scope(panel,family)
    if any(path(key,k).exists() for k in ("submission_intent","submission_result","receipt")):
        raise RuntimeError("V3 submission already attempted; follow original only")
    if panel==SENSITIVITY and read(path(ADDED,"prepared"))!=packet_bytes(packet)[1]:
        raise ValueError("missing sensitivity training packet receipt")
    item = descriptor(family,node,panel)
    query = visibility.request(node,packet,read(path(SOURCE,"prepared")),family,"predict")
    if query["spec"] != item["spec"]:
        raise ValueError("V3 admission scope differs")
    original.prior.no_existing(item)
    save(key,"submission_intent",dict(item,state="CONSUMED_BEFORE_FRESH_V3_ADMISSION"))
    started = time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(visibility.NODE,json.dumps(query,separators=(",",":")),environment=ENV)
        facts = retained(key,"visibility",session.node(node,command,timeout=45),session.selected_gateway)
    visibility.check(query,facts)
    original.prior.no_existing(item)
    if not 0 <= time.monotonic()-started <= 120:
        raise RuntimeError("V3 fresh admission expired")
    save(key,"fresh_admission",dict(item,captured_epoch=facts["captured_epoch"],capacity_reserved=False,
            final_resource_admission="unchanged_Scheduleurm_live_claim_headroom_node_policy"))
    env = dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/"nodes.json"),
               SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for variable in access.PASSWORD_ENVIRONMENTS:
        env.pop(variable,None)
    try:
        reply = subprocess.run(arguments(item),cwd=LOCAL,env=env,capture_output=True,text=True,encoding="utf-8",
                               timeout=60,creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
    except subprocess.TimeoutExpired as exc:
        save(key,"submission_result",dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError("V3 scheduler response uncertain; no later request") from exc
    save(key,"submission_result",dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)",reply.stdout,re.I)
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536 or len(ids)!=1:
        raise RuntimeError("V3 original submission unconfirmed; no replay")
    task = ids[0]
    state = match(records.exact_queue_records([task])[task],item,task)
    result = dict(item,state=original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
    save(key,"receipt",result)
    save(key,"submission_status",state)
    return result


def collect(packet, family):
    panel=packet["panel"]
    key=scope(panel,family)
    target = LOCAL/"logs"/(worker.NAME+"_originals")/panel/family/"predict"
    if path(key,"readback_intent").exists() or target.exists():
        raise RuntimeError("V3 prediction collection already attempted")
    receipt = read(path(key,"receipt"))
    item = descriptor(family,receipt["node"],panel)
    task, node = receipt["task_id"], item["node"]
    if receipt != dict(item,state=original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False):
        raise RuntimeError("original V3 prediction receipt differs")
    row = records.exact_queue_records([task])[task]
    state = match(row,item,task)
    if not original.prior.retained.terminal_row(row):
        return dict(state=original.NOT_TERMINAL,task_id=task,observation=state)
    if panel==SENSITIVITY and (row.get("launch_fail_count") or row.get("terminal_transition_deferred")):
        raise RuntimeError("uncertain sensitivity launch requires original-record reconciliation")
    if (row["node"] != node or not row.get("started_at")
            or type(row.get("exit_code")) is not int or not row.get("exit_status_token")
            or not str(row.get("exit_status_path","")).startswith("/tmp/scheduleurm_exit_"+task+"_")
            or row.get("log_path")!="/tmp/sched_"+task+".log"):
        raise RuntimeError("original V3 terminal identity incomplete")
    wanted = dict(schema=worker.NAME,state=worker.STATE["predict"],spec=item["spec"],scheduler_task_id=task,
                  node=node,uid=1004,gid=1008,training=packet,runtime=worker.RUNTIME,
                  future_read=False,scientific_acceptance=False)
    save(key,"readback_intent",dict(task_id=task,node=node,expected=wanted,observation=state))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.SMALL_SOURCE,node,task,row["exit_status_path"],
            row["exit_status_token"],row["log_path"],item["output"],str(row["exit_code"]),
            json.dumps(wanted,separators=(",",":")),environment=ENV)
        value = retained(key,"readback_result",session.node(node,command,timeout=35),session.selected_gateway)
    if ((value.get("task_id"),value.get("node"),value.get("original_exit_code"),value.get("original_exit_token_matches"))
            != (task,node,row["exit_code"],True)):
        raise RuntimeError("original V3 exit binding differs")
    if row["exit_code"]:
        raise RuntimeError("original V3 failure retained; no replay")
    if (value.get("state")!="NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY"
            or value.get("remote_path") != item["spec"]["complete"]):
        raise RuntimeError("V3 result path differs")
    body = base64.b64decode(value["data_base64"],validate=True)
    if not 0<len(body)==value["bytes"]<=32768:
        raise RuntimeError("V3 summary size differs")
    report = json.loads(body)
    if any(type(report.get(k)) is not type(v) or report[k]!=v for k,v in wanted.items()):
        raise RuntimeError("V3 prediction identity differs")
    target.mkdir(parents=True,exist_ok=False)
    dest = target/"complete.json"
    with dest.open("xb") as stream:
        stream.write(body)
    if dest.read_bytes()!=body:
        raise RuntimeError("V3 first copy differs")
    result = dict(state="FIRST_ORIGINAL_SMALL_COPIED_PENDING_ACCEPTANCE",task_id=task,node=node,
        original=dest.relative_to(LOCAL).as_posix(),original_bytes=len(body),original_exit_code=0,
        original_exit_token_matches=True,first_copy_bytes_compared=True,scientific_acceptance=False)
    save(key,"first_copy",result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=("install","submit","collect"))
    parser.add_argument("--panel",choices=("operational",SENSITIVITY),default="operational")
    parser.add_argument("--family",choices=(*FAMILIES,"TAMU","SimBench"))
    parser.add_argument("--node",choices=worker.NODES)
    args = parser.parse_args(argv)
    if (Path.cwd().resolve()!=LOCAL.resolve() or (args.phase=="install") != (args.family is None)
            or (args.phase=="submit") != (args.node is not None)):
        parser.error("canonical cwd; install takes no options; submit needs family and node; collect only family")
    record=(ADDED if args.panel==SENSITIVITY else SOURCE) if not args.family else scope(args.panel,args.family)
    try:
        packet = reviewed_packet(args.panel)
        if args.phase=="install":
            result = install(packet)
        elif args.phase=="submit":
            result = submit(packet,args.family,args.node)
        else:
            result = collect(packet,args.family)
        code = 0
    except Exception as exc:
        result = dict(state="HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY",error_type=type(exc).__name__,error=str(exc))
        code = 2
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key,None)
    if result["state"] != original.NOT_TERMINAL:
        save(record,args.phase+".disposition",result)
    print(json.dumps(result,sort_keys=True))
    return code


if __name__=="__main__":
    raise SystemExit(main())
