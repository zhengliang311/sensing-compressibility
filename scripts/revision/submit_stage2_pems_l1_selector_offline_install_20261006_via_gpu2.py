"""Read-only admission; initial submission or explicit prepared-source continuation once."""

from __future__ import annotations

import argparse
import base64
import hashlib
import inspect
import json
from pathlib import Path
import shlex
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport
import submit_stage1_v10k_slot3_slurm_r3_via_gpu2 as exclusive_files
import download_stage2_pems_l1_selector_offline_packages_20261006_via_gpu2 as download
import transfer_stage2_pems_l1_selector_offline_archives_20261006_via_gpu2 as transfer
import stage2_pems_l1_selector_offline_install_worker_20261006 as worker

LOCAL_ROOT=Path(__file__).resolve().parents[2]
Session=transport.Session
RESOURCE_BASIS_REL="logs/stage2_pems_l1_selector_install_resource_basis_20261006_r1.json"
LOCAL_INTENT_REL="logs/stage2_pems_l1_selector_offline_install_20261006_r1_submit_intent.json"
LOCAL_RECEIPT_REL="logs/stage2_pems_l1_selector_offline_install_20261006_r1_submit_receipt.json"
LOCAL_CONTINUATION_INTENT_REL="logs/stage2_pems_l1_selector_offline_install_20261006_r1_continuation_intent.json"
LOCAL_CONTINUATION_RECEIPT_REL="logs/stage2_pems_l1_selector_offline_install_20261006_r1_continuation_receipt.json"
TRANSFER_NAMES=("transfer_intent.json","transfer_receipt.json","transfer_inventory.json","local_explicit.txt")
SOURCE_FILES=("stage2_pems_l1_selector_offline_install_worker_20261006.py","hpc_compute_guard.py",
              "stage2_pems_l1_selector_offline_runtime_contract_20261002.py",
              "launch_stage2_pems_l1_selector_offline_install_20261006.sh")
REMOTE_PYTHON="/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"


def local_contract():
    plan=json.loads((LOCAL_ROOT/download.PLAN_REL).read_text(encoding="utf-8"))
    context=download.load_local_preparation(plan)
    context["download_bindings"]=transfer.load_local_download(context)
    directory=LOCAL_ROOT/transfer.LOCAL_TERMINAL_COPIES_REL
    copied=json.loads(worker.read_small(directory/"copy_manifest.json"))
    items=copied.get("files",[])
    if (copied.get("copied_byte_verification")!="MATCHED_REMOTE_BYTE_COUNTS_AND_SHA256"
            or copied.get("file_count")!=4 or len(items)!=4 or {item["name"] for item in items}!=set(TRANSFER_NAMES)
            or copied.get("total_bytes")!=sum(item["size"] for item in items)):
        raise ValueError("actual terminal transfer small-copy manifest is required")
    inputs={}; bindings=dict(context["source_bindings"],**context["download_bindings"])
    for item in items:
        body=worker.read_small(directory/item["name"])
        if len(body)!=item["size"] or hashlib.sha256(body).hexdigest()!=item["sha256"]:
            raise ValueError("copied terminal software transfer bytes differ")
        bindings[item["name"]]=dict(size=len(body),sha256=item["sha256"])
        inputs[item["name"]]=body.decode("utf-8") if item["name"].endswith(".txt") else json.loads(body)
    transfer.verify_transfer_inventory(inputs["transfer_inventory.json"],context,plan)
    identity=transfer.transfer_identity(context,plan)
    for name,state in (("transfer_intent.json","TRANSFER_STARTED"),("transfer_receipt.json","HPC_TRANSFER_ARCHIVES_VERIFIED")):
        if inputs[name].get("state")!=state or any(inputs[name].get(key)!=value for key,value in identity.items()):
            raise ValueError("actual terminal transfer intent/receipt differs")
    basis=json.loads(worker.read_small(LOCAL_ROOT/RESOURCE_BASIS_REL))
    allocation=dict(cpus=2,memory_gib=4,walltime_minutes=30)
    if (basis.get("node")!="node004" or basis.get("chosen_software_allocation")!=allocation
            or basis.get("fresh_admission_required") is not True or basis.get("scientific_allocation") is not False):
        raise ValueError("software-only allocation basis differs")
    source_files={name:hashlib.sha256((LOCAL_ROOT/"scripts/revision"/name).read_bytes()).hexdigest() for name in SOURCE_FILES}
    manifest=dict(phase_id=worker.PHASE_ID,node="node004",uid=1004,gid=1008,
        tool_root=plan["hpc"]["tool_root"],runtime_prefix=plan["hpc"]["runtime_prefix"],target=context["target"],
        packages=context["packages"],transfer_inventory=inputs["transfer_inventory.json"],
        local_explicit=inputs["local_explicit.txt"],input_bindings=bindings,source_files=source_files,
        allocation=allocation,resource_basis=basis,registry_append_disclosed=True,
        scientific_computation_performed=False,automatic_retry_forbidden=True)
    worker.validate_manifest(manifest)
    return manifest


SCHEDULER_READONLY=r'''
import json,subprocess
queue=subprocess.run(['squeue','-h','-w','node004','-o','%A|%u|%j|%T|%N'],capture_output=True,text=True,timeout=30)
info=subprocess.run(['sinfo','-N','-h','-n','node004','-o','%N|%T|%O|%e|%m|%c'],capture_output=True,text=True,timeout=30)
if queue.returncode or info.returncode: raise RuntimeError('software scheduler observation failed')
fields=info.stdout.strip().split('|')
if queue.stdout.strip() or len(fields)!=6 or fields[0]!='node004' or fields[1]!='idle' or int(fields[5])<2:
    raise RuntimeError('node004 software allocation admission unavailable')
print(json.dumps(dict(node_queue_empty=True,node_observation=info.stdout.strip())))
'''


def readonly_source():
    functions=(worker.read_small,worker.validate_manifest,worker.verify_input_metadata,worker.target_identity,
               worker.archives,worker.readonly_check)
    imports="import hashlib,json,os,pathlib,platform,shutil,socket,sys,types\nfrom pathlib import Path\n"
    constants="\n".join(f"{name}={getattr(worker,name)!r}" for name in
        ("PHASE_ID","SOURCE_DIRECTORY","BOOTSTRAP_NAME","BOOTSTRAP_BYTES","BOOTSTRAP_SHA256","MIN_FREE_BYTES","NEW_PATHS"))
    return imports+constants+"\n"+"\n".join(inspect.getsource(function) for function in functions)+'''
namespace={}; exec(compile(sys.argv[3],'<pure-software-contract>','exec'),namespace)
pure=types.SimpleNamespace(**namespace)
manifest=json.loads(sys.argv[1]); installed=sys.argv[2]=='1'
tool=Path(manifest['tool_root'])
if any((tool/name).exists() for name in ('install_submit_intent.json','install_submit_receipt.json')):
    raise FileExistsError('prior software submission intent/receipt forbids replay')
print(json.dumps(readonly_check(manifest,installed),sort_keys=True))
'''


def preflight(session,manifest,installed=False):
    queue=json.loads(session.login(transport.python_command(SCHEDULER_READONLY)).require("software scheduler admission").stdout)
    pure_source=(LOCAL_ROOT/"scripts/revision/stage2_pems_l1_selector_offline_runtime_contract_20261002.py").read_text(encoding="utf-8")
    command=transport.python_command(readonly_source(),json.dumps(manifest),"1" if installed else "0",pure_source,
                                    environment={"PYTHONDONTWRITEBYTECODE":"1"})
    node=json.loads(session.node("node004",command,timeout=60).require("software target/input admission").stdout)
    launcher=manifest["tool_root"]+"/"+worker.SOURCE_DIRECTORY+"/"+SOURCE_FILES[-1]
    if installed: command="sbatch --test-only "+shlex.quote(launcher)
    else:
        body=base64.b64encode((LOCAL_ROOT/"scripts/revision"/SOURCE_FILES[-1]).read_bytes()).decode()
        command="printf %s "+shlex.quote(body)+" | base64 -d | sbatch --test-only"
    session.login(command).require("software-only Slurm test-only admission")
    return dict(scheduler=queue,node=node)


def install_source(session,manifest):
    tool=manifest["tool_root"]
    body=json.dumps(manifest,sort_keys=True).encode()+b"\n"
    files=[(name,(LOCAL_ROOT/"scripts/revision"/name).read_bytes(),0o755 if name.endswith(".sh") else 0o644)
           for name in SOURCE_FILES]+[(worker.MANIFEST_NAME,body,0o440)]
    for name,data,mode in files:
        command=transport.python_command(exclusive_files.INSTALL_FILE,tool,worker.SOURCE_DIRECTORY+"/"+name,
            hashlib.sha256(data).hexdigest(),base64.b64encode(data).decode(),f"{mode:o}",environment={"PYTHONDONTWRITEBYTECODE":"1"})
        session.login(command).require("exclusive software source installation")
    return hashlib.sha256(body).hexdigest()


REMOTE_EXCLUSIVE_JSON=r'''
import json,os,pathlib,sys
tool=pathlib.Path(sys.argv[1]); name=sys.argv[2]; payload=json.loads(sys.argv[3])
if name not in ('install_submit_intent.json','install_submit_receipt.json'): raise ValueError('software record name differs')
with (tool/name).open('x') as stream:
    json.dump(payload,stream,sort_keys=True); stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
directory=os.open(tool,os.O_DIRECTORY)
try: os.fsync(directory)
finally: os.close(directory)
print(json.dumps(dict(state='SOFTWARE_SUBMISSION_RECORD_RETAINED',name=name)))
'''


def prepared_local_contract(manifest):
    """Consume only the recorded source-visibility failure before any sbatch call."""
    bindings={}; records={}
    for name,relative in (("intent",LOCAL_INTENT_REL),("receipt",LOCAL_RECEIPT_REL)):
        body=worker.read_small(LOCAL_ROOT/relative)
        records[name]=json.loads(body)
        bindings[name]=dict(relative_path=relative,size=len(body),sha256=hashlib.sha256(body).hexdigest())
    intent,receipt=records["intent"],records["receipt"]
    expected_path=manifest["tool_root"]+"/"+worker.SOURCE_DIRECTORY+"/"+SOURCE_FILES[0]
    if (intent.get("state")!="SOFTWARE_SUBMIT_DISPATCH_STARTED" or intent.get("phase_id")!=worker.PHASE_ID
            or intent.get("tool_root")!=manifest["tool_root"]
            or intent.get("scientific_computation_performed") is not False
            or receipt.get("state")!="UNKNOWN_SOFTWARE_INSTALL_DISPATCH"
            or receipt.get("submit_dispatch_attempted") is not True or receipt.get("sbatch_called") is not False
            or receipt.get("scientific_computation_performed") is not False
            or "software target/input admission failed" not in receipt.get("error","")
            or "FileNotFoundError" not in receipt.get("error","") or expected_path not in receipt.get("error","")):
        raise ValueError("prepared continuation requires the recorded source-visibility failure with sbatch_called:false")
    if any((LOCAL_ROOT/name).exists() for name in (LOCAL_CONTINUATION_INTENT_REL,LOCAL_CONTINUATION_RECEIPT_REL)):
        raise FileExistsError("prior prepared continuation attempt requires read-only reconciliation")
    return bindings


def prepared_source_check(manifest,digest):
    tool=Path(manifest["tool_root"]); source=tool/"install-source-20261006-r1"
    names=("stage2_pems_l1_selector_offline_install_worker_20261006.py","hpc_compute_guard.py",
           "stage2_pems_l1_selector_offline_runtime_contract_20261002.py","launch_stage2_pems_l1_selector_offline_install_20261006.sh")
    if set(manifest["source_files"])!=set(names): raise ValueError("complete original four-source binding is required")
    for name in ("install_submit_intent.json","install_submit_receipt.json","runtime_install_intent.json",
                 "runtime_install_receipt.json","runtime_install_inventory.json"):
        if (tool/name).exists(): raise FileExistsError("prior software submit/runtime attempt: "+name)
    for path in tool.glob("selector_software_install_*"):
        if path.is_file() and path.suffix in (".out",".err") and path.stem.rsplit("_",1)[-1].isdigit():
            raise FileExistsError("prior software Slurm output forbids continuation: "+path.name)
    manifest_path=source/"execution_manifest.json"
    if manifest_path.stat().st_size>65536: raise ValueError("prepared manifest exceeds small readback bound")
    body=manifest_path.read_bytes()
    if hashlib.sha256(body).hexdigest()!=digest or json.loads(body)!=manifest:
        raise ValueError("original prepared execution manifest differs")
    files={}
    for name,expected in manifest["source_files"].items():
        path=source/name
        if path.stat().st_size>65536: raise ValueError("prepared source exceeds small readback bound: "+name)
        data=path.read_bytes()
        if hashlib.sha256(data).hexdigest()!=expected: raise ValueError("original prepared source differs: "+name)
        files[name]=dict(size=len(data),sha256=expected)
    return dict(state="ORIGINAL_PREPARED_SOURCE_VERIFIED",execution_manifest_sha256=digest,files=files,
                submit_and_runtime_attempts_absent=True,write_performed=False)


PREPARED_ATTEMPTS_READONLY=r'''
import json,subprocess
queue=subprocess.run(['squeue','-h','-u','zhengliang01','-o','%A|%u|%j|%T|%N'],capture_output=True,text=True,timeout=30)
account=subprocess.run(['sacct','-n','-P','-X','-S','2026-10-06','-u','zhengliang01',
    '--name=scomp-selector-software-install','-o','JobIDRaw,JobName%80,State'],capture_output=True,text=True,timeout=30)
if queue.returncode or account.returncode: raise RuntimeError('prepared software attempt reconciliation failed')
if any(len(line.split('|'))>=3 and line.split('|')[2]=='scomp-selector-software-install' for line in queue.stdout.splitlines()) or account.stdout.strip():
    raise RuntimeError('existing or uncertain software scheduler/accounting attempt forbids continuation')
print(json.dumps(dict(matching_software_queue_absent=True,matching_software_accounting_absent=True)))
'''


def prepared_preflight(session,manifest,digest):
    source="import hashlib,json,sys\nfrom pathlib import Path\n"+inspect.getsource(prepared_source_check)+"\n"
    source+="print(json.dumps(prepared_source_check(json.loads(sys.argv[1]),sys.argv[2]),sort_keys=True))\n"
    command=transport.python_command(source,json.dumps(manifest),digest,environment={"PYTHONDONTWRITEBYTECODE":"1"})
    login=json.loads(session.login(command).require("login prepared-source readback").stdout)
    node=json.loads(session.node("node004",command,timeout=60).require("node004 prepared-source readback").stdout)
    if login!=node: raise ValueError("login/node004 prepared source visibility differs")
    attempts=json.loads(session.login(transport.python_command(PREPARED_ATTEMPTS_READONLY)).require("prepared software attempt reconciliation").stdout)
    return dict(prepared_source=dict(login=login,node004=node),prior_attempts=attempts,
                admission=preflight(session,manifest,installed=True))


def continue_prepared(submit):
    attempted=called=False
    try:
        manifest=local_contract()
        original_records=prepared_local_contract(manifest)
        digest=hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()+b"\n").hexdigest()
        with Session() as session:
            observed=prepared_preflight(session,manifest,digest)
            if not submit:
                print(json.dumps(dict(state="PREPARED_PREFLIGHT_OK",remote=observed,write_performed=False,
                                      scientific_computation_performed=False),sort_keys=True)); return 0
            run_id="selector_software_install_continue_"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())
            intent=dict(state="SOFTWARE_PREPARED_CONTINUATION_STARTED",phase_id=worker.PHASE_ID,run_id=run_id,
                tool_root=manifest["tool_root"],execution_manifest_sha256=digest,original_records=original_records,
                automatic_retry_forbidden=True,scientific_computation_performed=False)
            worker.exclusive_json(LOCAL_ROOT/LOCAL_CONTINUATION_INTENT_REL,intent)
            attempted=True
            remote_intent=dict(intent,state="SOFTWARE_SUBMIT_INTENT",prepared_source_continuation=True)
            session.login(transport.python_command(REMOTE_EXCLUSIVE_JSON,manifest["tool_root"],"install_submit_intent.json",json.dumps(remote_intent),
                environment={"PYTHONDONTWRITEBYTECODE":"1"})).require("exclusive prepared software Slurm intent")
            launcher=manifest["tool_root"]+"/"+worker.SOURCE_DIRECTORY+"/"+SOURCE_FILES[-1]
            command=shlex.join(["sbatch","--parsable",f"--comment={run_id}",f"--export=ALL,SELECTOR_SOFTWARE_MANIFEST_SHA256={digest}",
                "--output="+manifest["tool_root"]+f"/{run_id}_%j.out","--error="+manifest["tool_root"]+f"/{run_id}_%j.err",launcher])
            called=True
            reply=session.login(command).require("single prepared software-only sbatch")
            job_id=exclusive_files.parse_job_id(reply.stdout)
            receipt=dict(remote_intent,state="SOFTWARE_SUBMITTED",job_id=job_id,node="node004")
            session.login(transport.python_command(REMOTE_EXCLUSIVE_JSON,manifest["tool_root"],"install_submit_receipt.json",json.dumps(receipt),
                environment={"PYTHONDONTWRITEBYTECODE":"1"})).require("prepared software submit receipt")
            worker.exclusive_json(LOCAL_ROOT/LOCAL_CONTINUATION_RECEIPT_REL,receipt)
            print(json.dumps(receipt,sort_keys=True)); return 0
    except Exception as exc:
        receipt=dict(state="UNKNOWN_SUBMITTED" if called else "UNKNOWN_PREPARED_SOFTWARE_DISPATCH" if attempted else "BLOCKED",
            error=str(exc),continuation_dispatch_attempted=attempted,sbatch_called=called,
            automatic_retry_forbidden=attempted or isinstance(exc,FileExistsError),scientific_computation_performed=False)
        if attempted and not (LOCAL_ROOT/LOCAL_CONTINUATION_RECEIPT_REL).exists():
            worker.exclusive_json(LOCAL_ROOT/LOCAL_CONTINUATION_RECEIPT_REL,receipt)
        print(json.dumps(receipt,sort_keys=True)); return 2


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument("--submit",action="store_true")
    modes.add_argument("--prepared-preflight",action="store_true")
    modes.add_argument("--continue-prepared",action="store_true")
    args=parser.parse_args(argv)
    if args.prepared_preflight or args.continue_prepared:
        return continue_prepared(args.continue_prepared)
    attempted=called=False
    try:
        manifest=local_contract()
        local_intent,local_receipt=LOCAL_ROOT/LOCAL_INTENT_REL,LOCAL_ROOT/LOCAL_RECEIPT_REL
        if local_intent.exists() or local_receipt.exists(): raise FileExistsError("prior local software submit attempt requires read-only reconciliation")
        with Session() as session:
            observed=preflight(session,manifest)
            if not args.submit:
                print(json.dumps(dict(state="PREFLIGHT_OK",remote=observed,write_performed=False,scientific_computation_performed=False)))
                return 0
            worker.exclusive_json(local_intent,dict(state="SOFTWARE_SUBMIT_DISPATCH_STARTED",phase_id=worker.PHASE_ID,
                tool_root=manifest["tool_root"],automatic_retry_forbidden=True,scientific_computation_performed=False))
            attempted=True
            digest=install_source(session,manifest)
            preflight(session,manifest,installed=True)
            run_id="selector_software_install_"+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())
            intent=dict(state="SOFTWARE_SUBMIT_INTENT",phase_id=worker.PHASE_ID,run_id=run_id,
                execution_manifest_sha256=digest,automatic_retry_forbidden=True,scientific_computation_performed=False)
            session.login(transport.python_command(REMOTE_EXCLUSIVE_JSON,manifest["tool_root"],"install_submit_intent.json",json.dumps(intent),
                environment={"PYTHONDONTWRITEBYTECODE":"1"})).require("exclusive software Slurm intent")
            launcher=manifest["tool_root"]+"/"+worker.SOURCE_DIRECTORY+"/"+SOURCE_FILES[-1]
            command=shlex.join(["sbatch","--parsable",f"--comment={run_id}",f"--export=ALL,SELECTOR_SOFTWARE_MANIFEST_SHA256={digest}",
                "--output="+manifest["tool_root"]+f"/{run_id}_%j.out","--error="+manifest["tool_root"]+f"/{run_id}_%j.err",launcher])
            called=True
            reply=session.login(command).require("single software-only sbatch")
            job_id=exclusive_files.parse_job_id(reply.stdout)
            receipt=dict(intent,state="SOFTWARE_SUBMITTED",job_id=job_id,node="node004")
            session.login(transport.python_command(REMOTE_EXCLUSIVE_JSON,manifest["tool_root"],"install_submit_receipt.json",json.dumps(receipt),
                environment={"PYTHONDONTWRITEBYTECODE":"1"})).require("software submit receipt")
            worker.exclusive_json(local_receipt,receipt)
            print(json.dumps(receipt,sort_keys=True)); return 0
    except Exception as exc:
        receipt=dict(state="UNKNOWN_SUBMITTED" if called else "UNKNOWN_SOFTWARE_INSTALL_DISPATCH" if attempted else "BLOCKED",
            error=str(exc),submit_dispatch_attempted=attempted,sbatch_called=called,
            automatic_retry_forbidden=attempted or isinstance(exc,FileExistsError),scientific_computation_performed=False)
        if attempted and not (LOCAL_ROOT/LOCAL_RECEIPT_REL).exists(): worker.exclusive_json(LOCAL_ROOT/LOCAL_RECEIPT_REL,receipt)
        print(json.dumps(receipt,sort_keys=True)); return 2


if __name__=="__main__":
    raise SystemExit(main())
