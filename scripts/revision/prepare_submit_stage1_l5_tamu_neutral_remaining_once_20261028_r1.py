"""Case-local sole preparation/submission of the frozen remaining9 or12 shards."""
import argparse
import ast
import base64
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage1_l5_tamu_neutral_pilots_once_20261028_r1 as pilot
import stage1_l5_tamu_neutral_remaining_20261028_r1 as worker

access,records,LOCAL,loader=pilot.access,pilot.records,pilot.LOCAL,pilot.loader
NAME=worker.NAME;ROOT=worker.ROOT.as_posix();NODES=pilot.NODES
PREFIX="sensing-compressibility/tamu-static-l5-neutral-remaining-20261028-r1/"
VISIBLE=pilot.VISIBLE.replace("config['pilots']","config['targets']").replace("TWO_NEUTRAL_PILOT_INPUTS_VISIBLE_NOT_READ","REMAINING_NEUTRAL_L5_INPUTS_VISIBLE_NOT_READ").replace("remaining21_released=False","case_only=True").replace("runtime=pathlib.Path(python).is_file()","runtime=pathlib.Path(sys.argv[9]).is_file() and pathlib.Path(python).is_file()")


def context(case):
    if case not in worker.GROUPS:raise RuntimeError("only the two frozen TAMU cases supported")
    return dict(case=case,base=LOCAL/("logs/"+NAME+"__"+case+".dispatch"),snapshot=worker.snapshot(case).as_posix(),prefix=PREFIX+case+"__",
        main=LOCAL/("logs/stage1_l5_tamu_neutral_pilot_"+case+"_main_acceptance_20261028_r1.json"),
        independent=LOCAL/("logs/stage1_l5_tamu_neutral_pilot_"+case+"_independent_acceptance_20261028_r1.json"))


def save(c,label,value):
    with Path(str(c["base"])+"."+label+".json").open("x",encoding="utf-8") as stream:json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write("\n")


def load(c,label):return json.loads(Path(str(c["base"])+"."+label+".json").read_text(encoding="utf-8"))


def definition(c):
    case=c["case"];main=json.loads(c["main"].read_text(encoding="utf-8"));independent=json.loads(c["independent"].read_text(encoding="utf-8"))
    base=pilot.definition()  # Pure software/input binding; no former prepare/submit consumer.
    item=base["cases"][case]
    exact=dict(state=worker.PILOT_STATE,case=case,N=item["N"],T=item["T"],subset="L5",omega=1,original_core_runtime=loader.EXACT_CORE_RUNTIME,scientific_acceptance=True)
    if (any(main.get(key)!=value or independent.get(key)!=value for key,value in exact.items()) or main.get("main")!="PASS"
            or independent.get("independent")!="PASS" or main.get("task_id")!=independent.get("task_id") or not re.fullmatch(r"t\d+",main.get("task_id",""))
            or not isinstance(main.get("original"),str) or main.get("original")!=independent.get("original")):
        raise RuntimeError("this case's actual main and independent L5-alone pilot acceptance required")
    receipt=pilot.load("submission_"+case+"_receipt")
    if (receipt.get("task_id")!=main["task_id"] or receipt.get("state")!="NEW_NEUTRAL_L5_PILOT_SUBMITTED_NOT_ACCEPTED"
            or receipt.get("row",{}).get("target",{}).get("key")!=case+"__L5__w1"):
        raise RuntimeError("this accepted pilot must bind its actual sole new pilot identity")
    source=json.loads((LOCAL/"configs/stage1_l5_tamu_native_reader_20261020_r7.json").read_text(encoding="utf-8"))
    held=[row for row in source["targets"] if row["target"]["case"]==case and row["phase"]=="HELD_UNATTEMPTED_AFTER_PILOT_ACCEPTANCE"]
    frozen=worker.coordinates(case)
    if (len(held)!=len(frozen) or any({key:value for key,value in row["target"].items() if key!="output"}!={key:value for key,value in target.items() if key!="output"} for row,target in zip(held,frozen))):
        raise RuntimeError("original held9/12 natural coordinates changed; no added pilot or epsilon shards")
    targets=[dict(target=target,original_failed_task_id=row["original_failed_task_id"],original_output=row["original_output"],native_reader_output=row["target"]["output"]) for row,target in zip(held,frozen)]
    proof=dict(exact,task_id=main["task_id"],original=main["original"],main="PASS",independent="PASS",
        main_record=str(c["main"].relative_to(LOCAL)).replace("\\","/"),independent_record=str(c["independent"].relative_to(LOCAL)).replace("\\","/"))
    config={key:value for key,value in base.items() if key not in ("schema","pilots","remaining21_released")}
    config.update(schema=NAME,case=case,targets=targets,accepted_pilot=proof,other_case_released_by_this_entry=False)
    # Keep both accepted neutral/software metadata cases for the existing pure binding.
    if set(config["cases"])!={"tamu_load","tamu_v2k"}:raise RuntimeError("complete two-case neutral software binding required")
    worker.validate_pilot(config,loader);return config


def task(c,row,nodes):
    command=shlex.join(["timeout","86400s","env","PYTHONDONTWRITEBYTECODE=1","OMP_NUM_THREADS=2","OPENBLAS_NUM_THREADS=2","MKL_NUM_THREADS=2",
        worker.PYTHON.as_posix(),"-B",c["snapshot"]+"/"+NAME+".py","--case",c["case"],"--key",row["target"]["key"],"--write"])
    signature=PREFIX+row["target"]["key"]
    argv=[records.CLI,"submit","--description","Original remaining natural L5 "+row["target"]["key"],"--cmd",command,"--cwd",ROOT,"--signature",signature,
        "--project","sensing-compressibility","--cpu","2","--ram-mb","8192","--vram","0","--max-auto-retry","0","--protect-from-auto-eviction",
        "--allow-no-ckpt","--skip-launch-staging","--env-spec","none","--allow-cpu-training","--cpu-training-justification",
        "CPU-only one frozen original natural L5 decomposition shared across epsilon values; accepted own-case pilot and lossless inputs; no baseline or pilot recomputation."]
    for node in nodes:argv.extend(["--allowed-node",node])
    return dict(row=row,command=command,argv=argv,signature=signature,allowed_nodes=list(nodes),output=row["target"]["output"],cpu_cores=2,ram_mib=8192,max_auto_retry=0,result_sync=False)


def unattempted(c):
    if any(Path(str(c["base"])+".submission_"+row["key"]+"_intent.json").exists() for row in worker.coordinates(c["case"])):
        raise RuntimeError("this case has a consumed new target actual identity; no batch replay")
    def matches(row):return (row.get("signature") or "").startswith(c["prefix"]) or c["snapshot"]+"/"+NAME+".py" in (row.get("cmd") or "")
    if any(matches(row) for row in records.queue_tasks()):raise RuntimeError("this new remaining case family already queued")
    with (records.STATE/"queue_archive.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            if (c["prefix"] in line or c["snapshot"] in line) and matches(json.loads(line)):raise RuntimeError("this new remaining case family already archived")


def retained(c,label,reply,gateway):
    save(c,label,dict(selected_gateway=gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>8192:raise RuntimeError("new remaining L5 request incomplete; no later request/reconnect/replay")
    return json.loads(reply.stdout)


def prepare(c):
    config=definition(c);unattempted(c)
    if Path(str(c["base"])+".preparation_intent.json").exists():raise RuntimeError("this remaining case preparation consumed; no replay")
    source=(LOCAL/"scripts/revision"/(NAME+".py")).read_bytes();ast.parse(source,feature_version=(3,10));body=(json.dumps(config,sort_keys=True,allow_nan=False)+"\n").encode()
    members=[dict(name=NAME+".py",bytes=len(source)),dict(name=NAME+".json",bytes=len(body))]
    wire=json.dumps([dict(row,body_b64=base64.b64encode(value).decode("ascii")) for row,value in zip(members,(source,body))]).encode("ascii")
    if len(wire)>65536:raise RuntimeError("new remaining L5 worker/work-order wire exceeds64KiB")
    save(c,"preparation_intent",dict(state="CASE_REMAINING_L5_PREPARATION_CONSUMED_BEFORE_SESSION",case=c["case"],members=members,accepted_pilot=config["accepted_pilot"],
        target_keys=[row["target"]["key"] for row in config["targets"]],other_case_released_by_this_entry=False,arrays_read=False));save(c,"manifest",config)
    keys={name:Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2","GPU1","311linux","HPC")};ready=[]
    with access.shared.KeyObservationSession(keys) as session:
        command=access.python_command(pilot.software.INSTALL,c["snapshot"],json.dumps([row["name"] for row in members]))
        stdin,stdout,stderr=session.hpc.exec_command(command,timeout=45);stdin.write(wire);stdin.flush();stdin.channel.shutdown_write();stdin.close()
        reply=access.shared.transport.Result(access.shared.transport.channel_text(stdout.read(8193),"remaining L5 install stdout"),
            access.shared.transport.channel_text(stderr.read(8193),"remaining L5 install stderr"),stdout.channel.recv_exit_status())
        installed=retained(c,"installation",reply,session.selected_gateway)
        if installed!=dict(state="NEW_EXISTING_READER_CHECK_TWO_MEMBERS_INSTALLED_ONLY",members=members,first_copy_bytes_compared=True,existing_prefix_modified=False):
            raise RuntimeError("remaining L5 first two-member copy differs")
        for node in NODES:
            facts=retained(c,"visibility_"+node,session.node(node,access.python_command(VISIBLE,node,c["snapshot"],worker.ORIGINAL.as_posix(),pilot.worker.LOADER.as_posix(),
                pilot.worker.CONVERSION_COMPLETE.as_posix(),worker.PYTHON.as_posix(),json.dumps(members),json.dumps(config),worker.PILOT_SOURCE.as_posix()),timeout=35),session.selected_gateway)
            if (facts.get("state"),facts.get("node"),facts.get("uid"),facts.get("gid"),facts.get("arrays_read"),facts.get("scientific_execution"),facts.get("case_only"))!=(
                    "REMAINING_NEUTRAL_L5_INPUTS_VISIBLE_NOT_READ",node,1004,1008,False,False,True):raise RuntimeError("case remaining L5 visibility/resource scope differs")
            if facts.get("resource_ready_at_capture") is True:ready.append(node)
    if not ready:raise RuntimeError("no input-visible node with original2CPU/8GiB; case actual targets remain unattempted")
    report=dict(state="CASE_REMAINING_L5_PREPARED_NOT_SUBMITTED",case=c["case"],config=config,tasks=[task(c,row,ready) for row in config["targets"]],scientific_acceptance=False)
    save(c,"prepared",report);return report


def submit(c):
    config=definition(c);unattempted(c);prepared=load(c,"prepared");items=prepared.get("tasks",[])
    if (prepared.get("state")!="CASE_REMAINING_L5_PREPARED_NOT_SUBMITTED" or prepared.get("case")!=c["case"] or prepared.get("config")!=config or len(items)!=len(config["targets"])
            or any(not item.get("allowed_nodes") or any(node not in NODES for node in item["allowed_nodes"]) or item!=task(c,row,item["allowed_nodes"]) for row,item in zip(config["targets"],items))):
        raise RuntimeError("exact own-case original natural-shard commands required")
    environment=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/"nodes.json"),SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.shared.PASSWORD_ENVIRONMENTS:environment.pop(name,None)
    receipts=[]
    for item in items:
        label="submission_"+item["row"]["target"]["key"];save(c,label+"_intent",dict(item,state="SOLE_NEW_NATURAL_L5_TARGET_CONSUMED_BEFORE_CLI"))
        paths=[Path(str(c["base"])+"."+label+"_"+name+".txt") for name in ("stdout","stderr")];code=None;uncertain=False
        try:
            with paths[0].open("x",encoding="utf-8") as out,paths[1].open("x",encoding="utf-8") as err:
                process=subprocess.Popen(item["argv"],cwd=LOCAL,env=environment,stdout=out,stderr=err,creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
                try:code=process.wait(timeout=60)
                except subprocess.TimeoutExpired:
                    uncertain=True;process.kill()
                    try:code=process.wait(timeout=5)
                    except subprocess.TimeoutExpired:pass
            bodies=[]
            for path in paths:
                with path.open("rb") as stream:bodies.append(stream.read(65537))
            result=dict(returncode=code,uncertain=uncertain,stdout=bodies[0].decode(),stderr=bodies[1].decode())
        except Exception as exc:
            save(c,label+"_result",dict(uncertain=True,error_type=type(exc).__name__,error=str(exc)));raise RuntimeError("natural target CLI capture uncertain; no later submit/replay") from exc
        save(c,label+"_result",result);ids=re.findall(r"submitted (t\d+)",result["stdout"],re.IGNORECASE)
        if uncertain or code or result["stderr"] or any(len(body)>65536 for body in bodies) or len(ids)!=1:raise RuntimeError("natural target sole CLI outcome unconfirmed; no later submit/replay")
        actual=records.exact_queue_records(ids)[ids[0]]
        if (actual.get("signature"),actual.get("cmd"),actual.get("cwd"),actual.get("cpu_cores"),actual.get("ram_mb"),actual.get("allowed_nodes"),actual.get("max_auto_retry"))!=(
                item["signature"],item["command"],ROOT,2,8192,item["allowed_nodes"],0):raise RuntimeError("new natural target actual identity/resources differ")
        receipt=dict(item,task_id=ids[0],state="NEW_REMAINING_NATURAL_L5_SUBMITTED_NOT_ACCEPTED",scientific_acceptance=False)
        save(c,label+"_receipt",receipt);receipts.append(receipt)
    save(c,"receipts",receipts);return dict(state="CASE_REMAINING_L5_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED",case=c["case"],tasks=[row["task_id"] for row in receipts],scientific_acceptance=False)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("case",choices=tuple(worker.GROUPS));parser.add_argument("phase",choices=("prepare","submit"));args=parser.parse_args(argv);c=context(args.case);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError("canonical cwd required")
        if not c["main"].is_file() or not c["independent"].is_file():
            print(json.dumps(dict(state="CASE_WAITING_FOR_OWN_ACCEPTED_PILOT_NO_SESSION",case=args.case,remote_requests=0,scientific_acceptance=False),sort_keys=True));return 0
        report=prepare(c) if args.phase=="prepare" else submit(c);code=0
    except Exception as exc:report=dict(state="HOLD_REMAINING_NATURAL_L5_NO_LATER_ACTION_OR_REPLAY",case=args.case,error_type=type(exc).__name__,error=str(exc),scientific_acceptance=False)
    finally:
        for name in access.shared.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save(c,args.phase+"_disposition",report);print(json.dumps(report,sort_keys=True));return code


if __name__=="__main__":raise SystemExit(main())
