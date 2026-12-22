"""Only two original2CPU/8GiB L5 pilots after actual neutral software acceptance."""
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
import prepare_submit_tamu_existing_reader_native_once_20261028_r1 as software
import stage1_l5_tamu_neutral_pilots_20261028_r1 as worker
import tamu_l5_neutral_loader_20261028_r1 as loader

access,records,LOCAL=software.access,software.records,software.LOCAL
NAME=worker.NAME;BASE=LOCAL/("logs/"+NAME+".dispatch");ROOT=worker.ROOT.as_posix();SNAPSHOT=worker.SNAPSHOT.as_posix()
NODES=("node002","node003","node006");PREFIX="sensing-compressibility/tamu-static-l5-neutral-20261028-r1/"
MAIN=LOCAL/"logs/tamu_neutral_export_main_acceptance_20261028_r1.json"
INDEPENDENT=LOCAL/"logs/tamu_neutral_export_independent_acceptance_20261028_r1.json"
ORIGINAL_COMPLETE=LOCAL/"logs/tamu_neutral_export_originals_20261028_r1/complete.json"
VISIBLE=r'''
import json,os,pathlib,socket,sys
node,snapshot,old,loader,conversion,python=sys.argv[1:7];members=json.loads(sys.argv[7]);config=json.loads(sys.argv[8])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new neutral pilot using-node account differs')
snapshot=pathlib.Path(snapshot);old=pathlib.Path(old)
source_ok=all((snapshot/row['name']).is_file() and (snapshot/row['name']).stat().st_size==row['bytes'] for row in members)
math_ok=all((old/name).is_file() for name in ('stage1_l5_missing_three_scales_20261020_r2.py','scripts/revision/stage1_fullscale_sweep.py','scripts/revision/stage1_l5_ablation.py'))
inputs={}
files=['X.npy','X_raw.npy','total_load_mw.npy','coords_index.npy','coords_BUS_AREA.npy','coords_BASE_KV.npy','coords_ZONE.npy','dates.npy','meta.json','manifest.json','W_road.npz','W_corr.npz','W_mi.npz','W_gran.npz']+['layer5_%02d.npz'%i for i in range(12)]
for key,item in config['cases'].items():
 directory=pathlib.Path(item['neutral_directory']);inputs[key]=all((directory/name).is_file() and os.access(directory/name,os.R_OK) for name in files) and (old/item['snapshot_baseline']).is_file()
output_occupied=any(pathlib.Path(row['target']['output']).exists() for row in config['pilots'])
runtime=pathlib.Path(python).is_file() and os.access(python,os.X_OK) and pathlib.Path(loader).is_file() and pathlib.Path(conversion).is_file()
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'));cpus=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='TWO_NEUTRAL_PILOT_INPUTS_VISIBLE_NOT_READ',node=node,uid=1004,gid=1008,source_visible=source_ok,math_visible=math_ok,input_visibility=inputs,output_occupied=output_occupied,resource_ready_at_capture=source_ok and math_ok and runtime and all(inputs.values()) and not output_occupied and memory>=8388608 and cpus>=2,mem_available_kib=memory,affinity_logical_cpus=cpus,arrays_read=False,scientific_execution=False,remaining21_released=False),sort_keys=True))
'''


def save(label,value):
    with Path(str(BASE)+"."+label+".json").open("x",encoding="utf-8") as stream:json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write("\n")


def load(label):return json.loads(Path(str(BASE)+"."+label+".json").read_text(encoding="utf-8"))


def definition():
    # Missing actual acceptance ends locally, before installation or Session.
    main=json.loads(MAIN.read_text(encoding="utf-8"));independent=json.loads(INDEPENDENT.read_text(encoding="utf-8"))
    exact=dict(state=worker.ACCEPTANCE_STATE,neutral_schema=loader.SCHEMA,neutral_root=loader.NEUTRAL.as_posix(),cases=["tamu_load","tamu_v2k"],
        original_core_runtime=loader.EXACT_CORE_RUNTIME,node="node002",scientific_acceptance=False)
    if (any(main.get(key)!=value or independent.get(key)!=value for key,value in exact.items()) or main.get("main")!="PASS"
            or independent.get("independent")!="PASS" or main.get("task_id")!=independent.get("task_id") or not re.fullmatch(r"t\d+",main.get("task_id",""))):
        raise RuntimeError("actual main and independent neutral export/complete old-runtime acceptance required")
    old=json.loads((LOCAL/"configs/stage1_l5_tamu_native_reader_20261020_r7.json").read_text(encoding="utf-8"))
    if old.get("original_snapshot")!=worker.ORIGINAL.as_posix():raise RuntimeError("original frozen L5 source reference differs")
    cases={key:dict(value,neutral_directory=(loader.NEUTRAL/key).as_posix()) for key,value in old["cases"].items()}
    pilots=[]
    for row in old["targets"]:
        if row["phase"]!="pilot":continue
        target=row["target"]
        if target["key"] not in worker.PILOTS or target["subset"]!="L5" or target["omega"]!=1:raise RuntimeError("original L5-alone coordinates differ")
        pilots.append(dict(target=dict(target,output=(worker.ROOT/"data"/(NAME+"__"+target["key"])).as_posix()),
            original_failed_task_id=row["original_failed_task_id"],original_output=row["original_output"],native_reader_output=target["output"]))
    if (tuple(row["target"]["key"] for row in pilots)!=worker.PILOTS or set(cases)!={"tamu_load","tamu_v2k"}
            or any((cases[key]["N"],cases[key]["T"],cases[key]["cpu"],cases[key]["ram_mib"],cases[key]["n_modes_max"])!=(
                loader.CASES[key]["N"],8784,2,8192,1600 if key=="tamu_load" else 2400) for key in cases)):
        raise RuntimeError("only the unchanged two original2CPU/8GiB L5 pilots are released")
    proof=dict(exact,task_id=main["task_id"],main="PASS",independent="PASS",main_record=str(MAIN.relative_to(LOCAL)).replace("\\","/"),
        independent_record=str(INDEPENDENT.relative_to(LOCAL)).replace("\\","/"))
    config=dict(schema=NAME,scope=old["scope"],original_snapshot=worker.ORIGINAL.as_posix(),cases=cases,pilots=pilots,
        original_numerical_paths=old["original_numerical_paths"],accepted_neutral=proof,remaining21_released=False)
    original=json.loads(ORIGINAL_COMPLETE.read_text(encoding="utf-8"));worker.validate_conversion_value(config,loader,original)
    return config


def task(row,nodes):
    command=shlex.join(["timeout","86400s","env","PYTHONDONTWRITEBYTECODE=1","OMP_NUM_THREADS=2","OPENBLAS_NUM_THREADS=2","MKL_NUM_THREADS=2",
        worker.PYTHON.as_posix(),"-B",SNAPSHOT+"/"+NAME+".py","--key",row["target"]["key"],"--write"])
    argv=[records.CLI,"submit","--description","Lossless-neutral original L5-alone pilot "+row["target"]["key"],"--cmd",command,"--cwd",ROOT,
        "--signature",PREFIX+row["target"]["key"],"--project","sensing-compressibility","--cpu","2","--ram-mb","8192","--vram","0",
        "--max-auto-retry","0","--protect-from-auto-eviction","--allow-no-ckpt","--skip-launch-staging","--env-spec","none","--allow-cpu-training",
        "--cpu-training-justification","CPU-only unchanged original L5-alone decomposition and Parseval analysis using accepted lossless neutral inputs; baseline not recomputed."]
    for node in nodes:argv.extend(["--allowed-node",node])
    return dict(row=row,command=command,argv=argv,signature=PREFIX+row["target"]["key"],allowed_nodes=list(nodes),output=row["target"]["output"],cpu_cores=2,ram_mib=8192,max_auto_retry=0,result_sync=False)


def unattempted():
    if any(Path(str(BASE)+".submission_"+key+"_intent.json").exists() for key in loader.CASES):raise RuntimeError("new two-pilot actual opportunity consumed; no replay")
    def matches(row):return (row.get("signature") or "").startswith(PREFIX) or NAME+".py" in (row.get("cmd") or "")
    if any(matches(row) for row in records.queue_tasks()):raise RuntimeError("new neutral pilot family already queued")
    with (records.STATE/"queue_archive.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            if (PREFIX in line or NAME+".py" in line) and matches(json.loads(line)):raise RuntimeError("new neutral pilot family already archived")


def retained(label,reply,gateway):
    save(label,dict(selected_gateway=gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>8192:raise RuntimeError("new neutral pilot request incomplete; no later request/reconnection/replay")
    return json.loads(reply.stdout)


def prepare():
    config=definition();unattempted()
    source=(LOCAL/"scripts/revision"/(NAME+".py")).read_bytes();ast.parse(source,feature_version=(3,10));body=(json.dumps(config,sort_keys=True,allow_nan=False)+"\n").encode()
    members=[dict(name=NAME+".py",bytes=len(source)),dict(name=NAME+".json",bytes=len(body))]
    wire=json.dumps([dict(row,body_b64=base64.b64encode(value).decode("ascii")) for row,value in zip(members,(source,body))]).encode("ascii")
    if len(wire)>65536:raise RuntimeError("new two-pilot source/config wire exceeds64KiB")
    save("preparation_intent",dict(state="NEW_NEUTRAL_TWO_PILOTS_PREPARATION_CONSUMED_BEFORE_SESSION",members=members,
        accepted_neutral=config["accepted_neutral"],remaining21_released=False,arrays_read=False));save("manifest",config)
    keys={key:Path(r"C:\Users\Liang\.ssh\id_ed25519") for key in ("GPU2","GPU1","311linux","HPC")};ready=[]
    with access.shared.KeyObservationSession(keys) as session:
        command=access.python_command(software.INSTALL,SNAPSHOT,json.dumps([row["name"] for row in members]))
        stdin,stdout,stderr=session.hpc.exec_command(command,timeout=45);stdin.write(wire);stdin.flush();stdin.channel.shutdown_write();stdin.close()
        reply=access.shared.transport.Result(access.shared.transport.channel_text(stdout.read(8193),"new neutral pilot install stdout"),
            access.shared.transport.channel_text(stderr.read(8193),"new neutral pilot install stderr"),stdout.channel.recv_exit_status())
        installed=retained("installation",reply,session.selected_gateway)
        if installed!=dict(state="NEW_EXISTING_READER_CHECK_TWO_MEMBERS_INSTALLED_ONLY",members=members,first_copy_bytes_compared=True,existing_prefix_modified=False):
            raise RuntimeError("new two-pilot first source copy differs")
        for node in NODES:
            value=retained("visibility_"+node,session.node(node,access.python_command(VISIBLE,node,SNAPSHOT,worker.ORIGINAL.as_posix(),worker.LOADER.as_posix(),
                worker.CONVERSION_COMPLETE.as_posix(),worker.PYTHON.as_posix(),json.dumps(members),json.dumps(config)),timeout=35),session.selected_gateway)
            if (value.get("state"),value.get("node"),value.get("uid"),value.get("gid"),value.get("arrays_read"),value.get("scientific_execution"),value.get("remaining21_released"))!=(
                    "TWO_NEUTRAL_PILOT_INPUTS_VISIBLE_NOT_READ",node,1004,1008,False,False,False):raise RuntimeError("new two-pilot dependency scope differs")
            if value.get("resource_ready_at_capture") is True:ready.append(node)
    if not ready:raise RuntimeError("no input-visible node with original2CPU/8GiB; actual pilots unattempted")
    report=dict(state="TWO_NEUTRAL_L5_PILOTS_PREPARED_NOT_SUBMITTED",config=config,tasks=[task(row,ready) for row in config["pilots"]],remaining21_released=False,scientific_acceptance=False)
    save("prepared",report);return report


def submit():
    config=definition();unattempted();prepared=load("prepared");items=prepared.get("tasks",[])
    if (prepared.get("state")!="TWO_NEUTRAL_L5_PILOTS_PREPARED_NOT_SUBMITTED" or prepared.get("config")!=config or len(items)!=2
            or any(not item.get("allowed_nodes") or any(node not in NODES for node in item["allowed_nodes"]) or item!=task(row,item["allowed_nodes"]) for row,item in zip(config["pilots"],items))):
        raise RuntimeError("actual prepared unchanged two-pilot commands required")
    environment=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/"nodes.json"),SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for key in access.shared.PASSWORD_ENVIRONMENTS:environment.pop(key,None)
    receipts=[]
    for item in items:
        label="submission_"+item["row"]["target"]["case"];save(label+"_intent",dict(item,state="SOLE_NEW_NEUTRAL_PILOT_CONSUMED_BEFORE_CLI"))
        paths=[Path(str(BASE)+"."+label+"_"+name+".txt") for name in ("stdout","stderr")];code=None;uncertain=False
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
            save(label+"_result",dict(uncertain=True,error_type=type(exc).__name__,error=str(exc)));raise RuntimeError("new pilot CLI launch/capture uncertain; no later submit/replay") from exc
        save(label+"_result",result);ids=re.findall(r"submitted (t\d+)",result["stdout"],re.IGNORECASE)
        if uncertain or code or result["stderr"] or any(len(body)>65536 for body in bodies) or len(ids)!=1:raise RuntimeError("new pilot sole CLI outcome unconfirmed; no later submit/replay")
        actual=records.exact_queue_records(ids)[ids[0]]
        if (actual.get("signature"),actual.get("cmd"),actual.get("cwd"),actual.get("cpu_cores"),actual.get("ram_mb"),actual.get("allowed_nodes"),actual.get("max_auto_retry"))!=(
                item["signature"],item["command"],ROOT,2,8192,item["allowed_nodes"],0):raise RuntimeError("new pilot actual identity/resources differ")
        receipt=dict(item,task_id=ids[0],state="NEW_NEUTRAL_L5_PILOT_SUBMITTED_NOT_ACCEPTED",scientific_acceptance=False)
        save(label+"_receipt",receipt);receipts.append(receipt)
    save("receipts",receipts);return dict(state="TWO_NEW_NEUTRAL_L5_PILOTS_SUBMITTED_NOT_ACCEPTED",tasks=[row["task_id"] for row in receipts],remaining21_released=False,scientific_acceptance=False)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("phase",choices=("prepare","submit"));args=parser.parse_args(argv);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError("canonical cwd required")
        if not MAIN.is_file() or not INDEPENDENT.is_file():
            print(json.dumps(dict(state="TWO_NEUTRAL_PILOTS_WAITING_FOR_ACTUAL_ACCEPTANCE_NO_SESSION",remote_requests=0,scientific_acceptance=False),sort_keys=True));return 0
        report=prepare() if args.phase=="prepare" else submit();code=0
    except Exception as exc:report=dict(state="HOLD_TWO_NEW_NEUTRAL_PILOTS_NO_LATER_ACTION_OR_REPLAY",error_type=type(exc).__name__,error=str(exc),scientific_acceptance=False)
    finally:
        for key in access.shared.PASSWORD_ENVIRONMENTS:os.environ.pop(key,None)
    save(args.phase+"_disposition",report);print(json.dumps(report,sort_keys=True));return code


if __name__=="__main__":raise SystemExit(main())
