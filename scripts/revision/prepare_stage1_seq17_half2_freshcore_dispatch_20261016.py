"""Install the new fresh-core half2 control/binding and submit one continuation."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import observe_stage1_seq17_half2_prerequisites_20261016 as observed
import stage1_v10k_seq17_half2_freshcore_worker_20261016 as worker

ROOT = observed.ROOT
REMOTE_ROOT = observed.transport.ROOT
BASE = "logs/stage1_seq17_half2_freshcore_dispatch_20261016_r1"
CLI = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"
SIGNATURE = "sensing-compressibility/seq17-half2-freshcore-20261016"
FAILURE_PROOF = "logs/stage1_t4123_prescience_failure_observation_20261016_r1.qualification.json"
ACCOUNT_SOURCE = r'''
import json,os,pathlib,socket,subprocess,sys,time
root=pathlib.Path(sys.argv[1]);prefix=sys.argv[2];snapshot=sys.argv[3];installed=sys.argv[4]=='1'
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('login accounting identity differs')
reply=subprocess.run(['squeue','-h','-o','%A|%u|%T|%N|%C'],capture_output=True,text=True,timeout=30)
if reply.returncode or reply.stderr or len(reply.stdout)>8192:raise RuntimeError('legacy accounting incomplete')
rows=[]
for line in reply.stdout.splitlines():
    fields=line.strip().split('|')
    if len(fields)!=5 or not fields[4].isdigit():raise RuntimeError('legacy accounting row differs')
    rows.append(dict(job_id=fields[0],user=fields[1],state=fields[2],nodes=fields[3],logical_cpus=int(fields[4])))
families=('.slurm_runs/stage1_v10k','.direct_runs/stage1_v10k','.direct_dispatches/stage1_v10k',
 '.slurm_claims/stage1_v10k','.slurm_submit_intents/stage1_v10k','.slurm_submit_receipts/stage1_v10k',
 '.direct_claims/stage1_v10k','.direct_launch_intents/stage1_v10k',
 '.direct_transition_claims/stage1_v10k_by_prefix','.scheduleurm_runs/stage1_v10k',
 '.scheduleurm_claims/stage1_v10k','.scheduleurm_launch_intents/stage1_v10k',
 'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices',
 'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2')
coordinates=('0950_0975','09500000_09625000','09500000_09562500','09562500_09625000')
ledger={coordinate:[] for coordinate in coordinates}
for coordinate in coordinates:
    for family in families:
        for path in (root/family).glob('*'+coordinate+'*'):
            ledger[coordinate].append(str(path.relative_to(root)))
existing=list(ledger[coordinates[-1]])
if (root/snapshot).exists() and not installed:existing.append(snapshot)
if (root/'.direct_locks/stage1_v10k_orphan_block.json').exists():existing.append('legacy_orphan_block')
existing.extend(str(p.relative_to(root)) for p in (root/'.direct_locks/stage1_v10k_orphans').glob('*.json'))
print(json.dumps(dict(hostname='zndx',uid=os.getuid(),gid=os.getgid(),captured_at_epoch=time.time(),
 queue=rows,existing=existing,coordinate_family_complete=True,earlier_and_current_coordinate_names=ledger,
 historical_scientific_contents_read=False),sort_keys=True))
'''
POSTINSTALL_SOURCE = r'''
import importlib.util,json,os,pathlib,socket,sys,time
root=pathlib.Path(sys.argv[1]);node=sys.argv[2];members=json.loads(sys.argv[3]);manifest_path=root/sys.argv[4]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('postinstall freshcore half2 CPU/account differs')
deadline=time.monotonic()+15
while True:
    visible=all((root/path).is_file() and (root/path).stat().st_size==size for path,size in members)
    if visible:break
    if time.monotonic()>=deadline:raise RuntimeError('new half2 controls not visible in original15s bound')
    time.sleep(.5)
spec=importlib.util.spec_from_file_location('new_half2_worker',root/members[0][0])
w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
manifest=json.loads(manifest_path.read_text())
w.check_manifest(root,manifest,node,manifest['run_id'],'t0')
import numpy,scipy
from petsc4py import PETSc
from slepc4py import SLEPc
runtime=dict(python=sys.version.split()[0],numpy=numpy.__version__,scipy=scipy.__version__,
             petsc=list(PETSc.Sys.getVersion()),slepc=list(SLEPc.Sys.getVersion()),executable=sys.executable)
if (runtime['python']!='3.10.14' or runtime['numpy']!='2.1.3' or runtime['petsc']!=[3,14,0]
    or runtime['slepc']!=[3,14,2] or PETSc.COMM_SELF.getSize()!=1
    or pathlib.Path(sys.executable).resolve()!=w.v3.PYTHON_BIN.resolve()):
    raise RuntimeError('freshcore half2 actual numerical environment differs')
required=list(manifest['scientific_dependencies'])+list(manifest['files'])
files=[]
for relative in required:
    path=root/relative;attrs=path.stat()
    if not path.is_file() or attrs.st_size<=0:raise RuntimeError('required original input/source absent')
    if relative.endswith('tamu_voltage_full2016_N10000.pkl') and attrs.st_size!=2231800531:
        raise RuntimeError('original TAMU cache bytes differ')
    files.append(dict(relative=relative,size=attrs.st_size))
try:
    logical,selected,facts=w.prepare_cpu_selection(root,node)
    report=dict(state='READY_CPU_NODE_PREPARATION_ONLY',node=node,logical_cpus=logical,
      scientific_cpus=selected,facts=facts,scientific_execution=False)
except w.v3.DirectRunError as exc:
    report=dict(state='HELD_CPU_NODE_PREPARATION_ONLY',node=node,reason=str(exc),scientific_execution=False)
report.update(runtime=runtime,required_files=files)
print(json.dumps(report,sort_keys=True))
'''


def save(label, value):
    with (ROOT / (BASE + "." + label + ".json")).open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write("\n")


def request(session, label, source, *args, node=None):
    environment = dict(PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    if node:
        environment.update(PETSC_DIR=worker.v3.PETSC_DIR, PETSC_ARCH=worker.v3.PETSC_ARCH,
            SLEPC_DIR=worker.v3.SLEPC_DIR, PYTHONPATH=worker.v3.SLEPC_PYTHON,
            LD_LIBRARY_PATH=f"{worker.v3.SLEPC_DIR}/{worker.v3.PETSC_ARCH}/lib:"
                f"{worker.v3.PETSC_DIR}/{worker.v3.PETSC_ARCH}/lib")
    command = observed.transport.transport.python_command(source, *args, environment=environment)
    reply = session.node(node, command, timeout=60) if node else session.login(command, timeout=60)
    save(label, dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                     stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError(label + " incomplete; stop all remote action and never replay")
    return json.loads(reply.stdout)


def assert_target_clear(account):
    if (account.get("hostname"),account.get("uid"),account.get("gid")) != ("zndx",1004,1008):
        raise RuntimeError("fresh login accounting identity differs")
    if account.get("existing") != [] or account.get("coordinate_family_complete") is not True:
        raise RuntimeError("half2 target occupied or incompletely reconciled")


def run_once():
    if Path.cwd().resolve() != ROOT.resolve():
        raise RuntimeError("canonical project cwd required")
    # The prior preparation and t4123 actual identity remain retired.  A proved
    # pre-science rejection permits this new controller, not a replay of either.
    proof = json.loads((ROOT / FAILURE_PROOF).read_text())
    if (proof.get("state") != "PASS_ORIGINAL_LOG_PRE_SCIENCE_RESOURCE_REJECTION"
            or proof.get("task_id") != "t4123" or proof.get("scientific_solver_started") is not False
            or proof.get("exact_run_claim_canonical_absent") is not True):
        raise RuntimeError("original t4123 log/absence proof required before any new Session")
    proof = dict(proof, source_record=FAILURE_PROOF)
    old = json.loads((ROOT / "logs/stage1_seq17_direct_half1_control3_install_20261015_r1.json").read_text())["manifest"]
    first = json.loads((ROOT / "logs/stage1_t0264_scientific_child_acceptance_20261016_r1.json").read_text())
    midpoint = json.loads((ROOT / "logs/stage1_seq17_half1_midpoint_scientific_acceptance_20261016_r1.json").read_text())
    run_id = worker.RUN_ID_PREFIX + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    source_relative = (worker.SNAPSHOT_REL / worker.WORKER_REL).as_posix()
    body = (ROOT / worker.WORKER_REL).read_bytes()
    files = {path:value for path,value in old["files"].items() if not path.endswith("stage1_v10k_seq17_direct_worker_20261015.py")}
    files[source_relative] = hashlib.sha256(body).hexdigest()
    manifest = dict(execution_protocol=worker.PROTOCOL, sequence=17,half=2,prefix=worker.PREFIX,
      interval=worker.INTERVAL,requested_node=None,allowed_nodes=list(observed.NODES),logical_cpu_list=None,
      run_id=run_id,scheduler_task_id=None,code_snapshot=worker.SNAPSHOT_REL.as_posix(),files=files,
      scientific_dependencies=old["scientific_dependencies"],preceding_child_acceptance=first,
      midpoint_acceptance=midpoint,pre_science_failure_proof=proof,
      admission=dict(cpu_resource_policy=worker.RESOURCE_POLICY,
        parallel_interval_limit=6,actual_target_admission="AT_WORKER_BEFORE_SCIENCE"),**worker.SETTINGS)
    worker.validate_scientific_prerequisites(manifest)
    manifest_body = json.dumps(manifest,sort_keys=True).encode()+b"\n"
    members=[(source_relative,body),(worker.MANIFEST_REL.as_posix(),manifest_body)]
    items=[dict(relative=path,sha256=hashlib.sha256(data).hexdigest(),body_b64=base64.b64encode(data).decode()) for path,data in members]
    save("intent",dict(state="CONSUMED_BEFORE_SESSION",scope="NEW_SEQ17_HALF2_FRESHCORE_CONTINUATION_AND_SOLE_DISPATCH",
      run_id=run_id,signature=SIGNATURE,prefix=worker.PREFIX,interval=worker.INTERVAL,
      pre_science_failure_proof=FAILURE_PROOF,prior_task_replayed=False))
    save("manifest",manifest)
    ready=[]
    keys={key:Path(r"C:\Users\Liang\.ssh\id_ed25519") for key in ("GPU2","GPU1","311linux","HPC")}
    with observed.transport.KeyObservationSession(keys) as session:
        pre=request(session,"preinstall_target",ACCOUNT_SOURCE,REMOTE_ROOT,
                    worker.PREFIX,worker.SNAPSHOT_REL.as_posix(),"0")
        assert_target_clear(pre)
        install=request(session,"installation",observed.transport.INSTALL_SOURCE,REMOTE_ROOT,json.dumps(items))
        expected=dict(state="EXCLUSIVELY_INSTALLED",files=[dict(relative=path,size=len(data),sha256=item["sha256"])
                      for (path,data),item in zip(members,items)])
        if install!=expected:raise RuntimeError("exclusive new half2 control installation differs")
        for node in observed.NODES:
            facts=request(session,node,POSTINSTALL_SOURCE,REMOTE_ROOT,node,
                 json.dumps([(path,len(data)) for path,data in members]),worker.MANIFEST_REL.as_posix(),node=node)
            if facts.get("node")!=node or facts.get("scientific_execution") is not False:
                raise RuntimeError("half2 postinstall observation identity differs")
            if facts.get("state")=="READY_CPU_NODE_PREPARATION_ONLY":ready.append(node)
            elif facts.get("state")!="HELD_CPU_NODE_PREPARATION_ONLY":
                raise RuntimeError("half2 postinstall capture incomplete")
        post=request(session,"postinstall_target",ACCOUNT_SOURCE,REMOTE_ROOT,
                     worker.PREFIX,worker.SNAPSHOT_REL.as_posix(),"1")
        assert_target_clear(post)
    if not ready:raise RuntimeError("no currently ready CPU node; no scientific dispatch")
    command=shlex.join(["env","PYTHONDONTWRITEBYTECODE=1","OMP_NUM_THREADS=12","MKL_NUM_THREADS=12",
      "OPENBLAS_NUM_THREADS=12",observed.transport.transport.REMOTE_PYTHON,"-u",REMOTE_ROOT+"/"+source_relative,
      "--half","2","--manifest",REMOTE_ROOT+"/"+worker.MANIFEST_REL.as_posix(),"--run-id",run_id])
    command+=' --scheduler-task-id "$SCHEDULEURM_TASK_ID"'
    args=[CLI,"submit","--description","V10k seq17 unstarted second half fresh-core continuation","--cmd",command,
      "--cwd",REMOTE_ROOT,"--signature",SIGNATURE,"--project","sensing-compressibility",
      "--cpu","12","--ram-mb","65536","--vram","0","--max-auto-retry","0",
      "--protect-from-auto-eviction","--allow-no-ckpt","--skip-launch-staging","--env-spec","none"]
    for node in ready:args += ["--allowed-node",node]
    save("actual_submit_intent",dict(state="SOLE_ACTUAL_SUBMIT_CONSUMED_BEFORE_CLI",run_id=run_id,
      signature=SIGNATURE,command=command,allowed_nodes=ready,automatic_retry=False,local_result_sync=False,
      prior_task_replayed=False))
    environment=os.environ.copy()
    environment.update(SCHEDULEURM_STATE_DIR=r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state",
      SCHEDULEURM_NODES_FILE=r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\nodes.json")
    try:
        reply=subprocess.run(args,cwd=ROOT,env=environment,capture_output=True,text=True,timeout=60)
    except subprocess.TimeoutExpired as exc:
        save("submit_result",dict(uncertain=True,stdout=str(exc.stdout),stderr=str(exc.stderr)))
        raise RuntimeError("sole freshcore half2 dispatch uncertain; never replay") from exc
    save("submit_result",dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode:raise RuntimeError("sole freshcore half2 CLI failed; no replay")
    ids=re.findall(r"submitted (t\d+)",reply.stdout,re.IGNORECASE)
    if len(ids)!=1:raise RuntimeError("sole freshcore half2 task identity uncertain; no replay")
    report=dict(state="SUBMITTED_NOT_RUNTIME_OR_SCIENTIFIC_ACCEPTANCE",execution_protocol=worker.PROTOCOL,
      task_id=ids[0],run_id=run_id,
      prefix=worker.PREFIX,interval=worker.INTERVAL,allowed_nodes=ready,signature=SIGNATURE,
      scheduler_cpu_physical_cores=12,scheduler_ram_mb=65536,scientific_acceptance=False,
      pre_science_failure_proof=FAILURE_PROOF,prior_task_replayed=False)
    save("receipt",report)
    return report


if __name__ == "__main__":
    code=2
    try:
        print(json.dumps(run_once(),sort_keys=True));code=0
    except Exception as exc:
        report=dict(state="HOLD_HALF2_FRESHCORE_NO_REPLAY",error_type=type(exc).__name__,error=str(exc))
        try:save("disposition",report)
        except FileExistsError:pass
        print(json.dumps(report,sort_keys=True))
    finally:
        for name in observed.transport.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    raise SystemExit(code)
