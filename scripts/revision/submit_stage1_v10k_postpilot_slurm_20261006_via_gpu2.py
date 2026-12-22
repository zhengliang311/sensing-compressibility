"""Observe and test admission by default; --submit releases sequence 2 once."""

from __future__ import annotations

import argparse
import base64
import json
import shlex
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport
import submit_stage1_v10k_slot3_slurm_r3_via_gpu2 as base
import stage1_v10k_postpilot_slurm_runner_20261006 as worker
import build_stage1_v10k_post_pilot_release_20261006 as release_builder

LOCAL_ROOT = Path(__file__).resolve().parents[2]
REMOTE_ROOT = worker.ROOT.as_posix()
Session = transport.Session
JOB_NAME = "s1-v10k-postpilot-seq2"
LAUNCHER_REL = Path("scripts/revision/launch_stage1_v10k_postpilot_slurm_20261006.sh")
EXECUTION_FILES = tuple(Path("scripts/revision") / name for name in (
    "stage1_v10k_postpilot_slurm_runner_20261006.py", "stage1_v10k_slurm_runner_v1.py",
    "stage1_v10k_parallel_runner_v3.py", "stage1_slepc_spectrum_slice.py", "hpc_compute_guard.py",
    "build_stage1_v10k_post_pilot_release_20261006.py")) + (LAUNCHER_REL, worker.RELEASE_REL)


def local_contract(node):
    if node not in worker.engine.CPU_NODES:
        raise base.SubmissionError("sequence 2 requires node001-node006")
    release = worker.validated_release(json.loads((LOCAL_ROOT / worker.RELEASE_REL).read_text(encoding="utf-8")))
    control_bytes=(LOCAL_ROOT / release_builder.BATCH_REL).read_bytes()
    control_binding=next(item for item in release['evidence_files']
        if item['remote_relative_path']==release_builder.BATCH_REL)
    if (not 0<len(control_bytes)<=65536 or base.sha256_bytes(control_bytes)!=release_builder.BATCH_SHA256
            or control_binding['sha256']!=release_builder.BATCH_SHA256 or control_binding['size']!=len(control_bytes)):
        raise base.SubmissionError('prepared frozen batch control file differs from the release')
    prepared_control_file=dict(remote_relative_path=release_builder.BATCH_REL,sha256=release_builder.BATCH_SHA256,
        size=len(control_bytes),body_b64=base64.b64encode(control_bytes).decode())
    files = {(worker.SNAPSHOT_REL / relative).as_posix(): base.sha256_bytes((LOCAL_ROOT / relative).read_bytes())
             for relative in EXECUTION_FILES}
    launcher = (LOCAL_ROOT / LAUNCHER_REL).read_text(encoding="utf-8")
    for text in (f"#SBATCH --job-name={JOB_NAME}", "#SBATCH --partition=cpu", "#SBATCH --nodes=1",
                 "#SBATCH --ntasks=1", "#SBATCH --cpus-per-task=24", "#SBATCH --mem=64G",
                 "#SBATCH --time=1-00:00:00", "#SBATCH --no-requeue", "S1_MANIFEST_SHA256"):
        if text not in launcher:
            raise base.SubmissionError("new launcher contract differs: " + text)
    if files[(worker.SNAPSHOT_REL / Path("scripts/revision/stage1_slepc_spectrum_slice.py")).as_posix()] != worker.v3.EXPECTED_SOLVER_SHA256:
        raise base.SubmissionError("scientific solver differs from its accepted source")
    return dict(sequence=2, prefix=worker.PREFIX, interval=list(worker.INTERVAL), requested_node=node,
        job_name=JOB_NAME, release=release, files=files, code_snapshot=worker.SNAPSHOT_REL.as_posix(),
        prepared_control_file=prepared_control_file,
        scientific_dependencies={relative.as_posix(): digest for relative, digest in worker.v3.EXPECTED_HASHES.items()},
        cache_relative_path=worker.v3.CACHE_REL.as_posix(), cache_bytes=transport.EXPECTED_CACHE_BYTES,
        allocated_logical_cpus=24, scientific_physical_cores=12, memory_gib=64,
        walltime_seconds=86400, watchdog_seconds=82800, heartbeat_seconds=300, tol=1e-9, residual_gate=1e-7)


REMOTE_PREFLIGHT = r'''
import base64, fcntl, hashlib, json, pathlib, re, subprocess, sys
root=pathlib.Path(sys.argv[1]); contract=json.loads(sys.argv[2]); installed=sys.argv[3]=='1'
ns={'__name__':'release_check','__file__':str(root/'scripts/revision/build_stage1_v10k_post_pilot_release_20261006.py')}
exec(compile(sys.argv[4],'<release-reader>','exec'),ns)
ns['verify_release_record'](contract['release'])
prepared=contract['prepared_control_file']; control_bytes=base64.b64decode(prepared['body_b64'],validate=True)
control_binding=next(item for item in contract['release']['evidence_files'] if item['remote_relative_path']==ns['BATCH_REL'])
if (prepared['remote_relative_path']!=ns['BATCH_REL'] or prepared['sha256']!=ns['BATCH_SHA256']
        or not 0<len(control_bytes)<=65536 or len(control_bytes)!=prepared['size']
        or hashlib.sha256(control_bytes).hexdigest()!=prepared['sha256']
        or any(prepared[key]!=control_binding[key] for key in ('remote_relative_path','sha256','size'))):
    raise RuntimeError('prepared frozen batch control file binding differs')
release_missing=[]; release_mismatched=[]; control_uninstalled=False
for item in contract['release']['evidence_files']:
    path=root/item['remote_relative_path']
    if not path.is_file():
        if item['remote_relative_path']==ns['BATCH_REL'] and not installed:
            control_uninstalled=True
        else: release_missing.append(item['remote_relative_path'])
    elif path.stat().st_size!=item['size']:
        release_mismatched.append(item['remote_relative_path'])
    else:
        body=path.read_bytes()
        if len(body)!=item['size'] or hashlib.sha256(body).hexdigest()!=item['sha256']:
            release_mismatched.append(item['remote_relative_path'])
prefix=contract['prefix']; result=root/'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2'
targets=[result/(prefix+suffix) for suffix in ('.json','.npz','.time.txt')]
targets += [root/'.slurm_claims/stage1_v10k'/prefix, root/'.slurm_submit_intents/stage1_v10k'/(prefix+'.json'),
    root/'.slurm_submit_receipts/stage1_v10k'/(prefix+'.json'),
    root/'.direct_claims/stage1_v10k'/prefix,
    root/'.direct_transition_claims/stage1_v10k_by_prefix'/prefix]
existing=[str(path) for path in targets if path.exists()]
for family in ('.slurm_runs/stage1_v10k','.direct_runs/stage1_v10k'):
    existing.extend(str(path) for path in (root/family).glob('*10468750_10500000*'))
if (root/'.direct_locks/stage1_v10k_orphan_block.json').exists(): existing.append('legacy_orphan_block')
if (root/'.direct_locks/stage1_v10k_orphans').exists():
    existing.extend(str(path) for path in (root/'.direct_locks/stage1_v10k_orphans').glob('*.json'))
snapshot=root/contract['code_snapshot']
if snapshot.exists() and not installed: existing.append(str(snapshot))
missing=[]; mismatched=[]
for relative,expected in contract['files'].items():
    path=root/relative
    if not path.is_file(): missing.append(relative)
    elif hashlib.sha256(path.read_bytes()).hexdigest()!=expected: mismatched.append(relative)
dependency_mismatch=[]
for relative,expected in contract['scientific_dependencies'].items():
    path=root/relative
    if relative==contract['cache_relative_path']:
        if not path.is_file() or path.stat().st_size!=contract['cache_bytes']: dependency_mismatch.append(relative)
    elif not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
        dependency_mismatch.append(relative)
query=subprocess.run(['squeue','-h','-o','%A|%u|%j|%T|%N'],capture_output=True,text=True,timeout=30)
if query.returncode: raise RuntimeError('squeue failed: '+query.stderr)
queue=[line.split('|') for line in query.stdout.splitlines() if line.strip()]
pattern=re.compile(r'(?:slepc|v10k|s1.*slice|stage1.*slice)',re.I)
peers=[row for row in queue if len(row)==5 and pattern.search(row[2])]
bad_peers=[row for row in peers if row[1]!='zhengliang01' or not row[2].startswith('s1-v10k-postpilot-')
           or row[4] not in [f'node{i:03d}' for i in range(1,7)]]
node=contract['requested_node']; node_queue=[row for row in queue if len(row)==5 and row[4]==node]
sinfo=subprocess.run(['sinfo','-N','-h','-n',node,'-o','%N|%T|%O|%e|%m|%c'],capture_output=True,text=True,timeout=30)
if sinfo.returncode: raise RuntimeError('sinfo failed: '+sinfo.stderr)
fields=sinfo.stdout.strip().split('|'); node_ok=False
if len(fields)==6:
    try: node_ok=(fields[0]==node and fields[1]=='idle' and float(fields[2])<=18
                  and int(fields[3])>=98304 and int(fields[4])>=65536 and int(fields[5])>=24)
    except ValueError: pass
def available(path, mode, absent_is_unoccupied=False):
    if not path.is_file(): return absent_is_unoccupied
    with path.open('r+b',buffering=0) as stream:
        try: fcntl.flock(stream.fileno(),mode|fcntl.LOCK_NB)
        except OSError: return False
        fcntl.flock(stream.fileno(),fcntl.LOCK_UN); return True
legacy=available(root/'.direct_locks/stage1_v10k.lock',fcntl.LOCK_SH)
node_lock=available(root/'.direct_locks/resources'/(node+'.v10k.lock'),fcntl.LOCK_EX,absent_is_unoccupied=True)
payload=dict(existing=existing,missing=missing,mismatched=mismatched,peers=peers,node_queue=node_queue,
    node_observation=sinfo.stdout.strip(),node_ok=node_ok,legacy_shared_guard_available=legacy,
    node_lock_available=node_lock,release_bytes_bound=True,scientific_dependency_mismatch=dependency_mismatch,
    missing_release_evidence=release_missing,mismatched_release_evidence=release_mismatched,
    prepared_control_file_uninstalled=control_uninstalled)
print(json.dumps(payload,sort_keys=True))
if existing or mismatched or release_missing or release_mismatched or dependency_mismatch or bad_peers or len(peers)>=6 or node_queue or not node_ok or not legacy or not node_lock:
    raise SystemExit(20)
if installed and missing: raise SystemExit(21)
'''

NODE_OBSERVATION = r'''
import json, os, pathlib, pwd, socket, sys
node=sys.argv[1]; actual=socket.gethostname().split('.',1)[0]
if actual!=node or (os.getuid(),os.getgid())!=(1004,1008): raise RuntimeError('compute audit identity differs')
mem={line.split(':')[0]:int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines()
     if line.startswith(('MemAvailable:','MemTotal:'))}
processes=[]
for path in pathlib.Path('/proc').glob('[0-9]*/cmdline'):
    try: argv=[value.decode() for value in path.read_bytes().split(b'\0') if value]
    except (OSError,UnicodeError): continue
    if not any(value=='stage1_slepc_spectrum_slice.py' or value.endswith('/stage1_slepc_spectrum_slice.py')
               or (pathlib.Path(value).name.startswith('stage1_v10k_') and value.endswith('.py')) for value in argv): continue
    try: env=dict(value.split(b'=',1) for value in (path.parent/'environ').read_bytes().split(b'\0') if b'=' in value)
    except OSError: env={}
    processes.append(dict(pid=int(path.parent.name),job_id=env.get(b'SLURM_JOB_ID',b'').decode()))
print(json.dumps(dict(node=node,mem_available_kib=mem['MemAvailable'],
    load_1m=float(pathlib.Path('/proc/loadavg').read_text().split()[0]),logical_cpus=os.cpu_count(),processes=processes)))
'''


def preflight(session, contract, installed=False):
    source=(LOCAL_ROOT / "scripts/revision/build_stage1_v10k_post_pilot_release_20261006.py").read_text(encoding="utf-8")
    reply=session.login(transport.python_command(REMOTE_PREFLIGHT,REMOTE_ROOT,json.dumps(contract),
        "1" if installed else "0",source,environment={"PYTHONDONTWRITEBYTECODE":"1"})).require("sequence-2 release/admission")
    payload=json.loads(reply.stdout)
    jobs={row[0]:row[4] for row in payload["peers"]}
    observations=[]
    for node in transport.ALL_NODES:
        observed=json.loads(session.node(node,transport.python_command(NODE_OBSERVATION,node,
            environment={"PYTHONDONTWRITEBYTECODE":"1"}),timeout=60).require("V10k process observation").stdout)
        if any(item["job_id"] not in jobs or jobs[item["job_id"]]!=node for item in observed["processes"]):
            raise base.SubmissionError("unreconciled V10k process on " + node)
        if node==contract["requested_node"] and (observed["mem_available_kib"]<100663296
                or observed["load_1m"]>18 or observed["logical_cpus"]<24 or observed["processes"]):
            raise base.SubmissionError("requested CPU node lacks unchanged live admission")
        observations.append(observed)
    payload["node_observations"]=observations
    launcher=f"{REMOTE_ROOT}/{worker.SNAPSHOT_REL.as_posix()}/{LAUNCHER_REL.as_posix()}"
    if installed:
        test="sbatch --test-only --nodelist="+shlex.quote(contract["requested_node"])+" "+shlex.quote(launcher)
    else:
        encoded=base64.b64encode((LOCAL_ROOT/LAUNCHER_REL).read_bytes()).decode()
        test="printf %s "+shlex.quote(encoded)+" | base64 -d | sbatch --test-only --nodelist="+shlex.quote(contract["requested_node"])
    session.login(test).require("sequence-2 Slurm test-only admission")
    return payload


def install(session, contract):
    control=contract['prepared_control_file']
    payloads=[(control['remote_relative_path'],base64.b64decode(control['body_b64']),0o440)]
    payloads.extend(((worker.SNAPSHOT_REL/relative).as_posix(),(LOCAL_ROOT/relative).read_bytes(),
               0o755 if relative==LAUNCHER_REL else 0o644) for relative in EXECUTION_FILES)
    manifest=json.dumps(contract,sort_keys=True).encode()+b"\n"
    payloads.append((worker.MANIFEST_REL.as_posix(),manifest,0o440))
    for relative,data,mode in payloads:
        session.login(transport.python_command(base.INSTALL_FILE,REMOTE_ROOT,relative,base.sha256_bytes(data),
            base64.b64encode(data).decode(),f"{mode:o}",environment={"PYTHONDONTWRITEBYTECODE":"1"})).require("exclusive execution install")
    return base.sha256_bytes(manifest)


SAVE_RECEIPT = r'''
import json, os, pathlib, sys
root=pathlib.Path(sys.argv[1]); payload=json.loads(sys.argv[2]); path=root/'.slurm_submit_receipts/stage1_v10k'/(payload['prefix']+'.json')
path.parent.mkdir(parents=True,exist_ok=True)
with path.open('x') as stream:
    json.dump(payload,stream,sort_keys=True); stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
directory=os.open(str(path.parent),os.O_DIRECTORY)
try: os.fsync(directory)
finally: os.close(directory)
print(json.dumps(dict(receipt=str(path))))
'''


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node",choices=worker.engine.CPU_NODES,required=True)
    parser.add_argument("--submit",action="store_true")
    args=parser.parse_args(argv)
    attempted=called=installation_attempted=False
    run_id=worker.RUN_ID_PREFIX+time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())
    try:
        contract=local_contract(args.node)
        with Session() as session:
            observed=preflight(session,contract)
            if not args.submit:
                print(json.dumps(dict(state="PREFLIGHT_OK",write_performed=False,scientific_computation_performed=False,remote=observed)))
                return 0
            installation_attempted=True
            manifest_hash=install(session,contract)
            preflight(session,contract,installed=True)
            intent=dict(state="SUBMIT_INTENT",prefix=worker.PREFIX,run_id=run_id,contract=contract,
                execution_manifest_sha256=manifest_hash,automatic_retry_forbidden=True)
            attempted=True
            session.login(transport.python_command(base.CREATE_INTENT,REMOTE_ROOT,json.dumps(intent),
                environment={"PYTHONDONTWRITEBYTECODE":"1"})).require("exclusive Stage1 submit intent")
            launcher=f"{REMOTE_ROOT}/{worker.SNAPSHOT_REL.as_posix()}/{LAUNCHER_REL.as_posix()}"
            command=shlex.join(["sbatch","--parsable",f"--nodelist={args.node}",f"--comment={run_id}",
                f"--export=ALL,S1_V10K_RUN_ID={run_id},S1_MANIFEST_SHA256={manifest_hash}",
                f"--output={REMOTE_ROOT}/logs/{run_id}_%j.out",f"--error={REMOTE_ROOT}/logs/{run_id}_%j.err",launcher])
            called=True
            reply=session.login(command).require("single Stage1 sbatch")
            job_id=base.parse_job_id(reply.stdout)
            receipt=dict(state="SUBMITTED",prefix=worker.PREFIX,run_id=run_id,job_id=job_id,node=args.node,
                execution_manifest_sha256=manifest_hash,automatic_retry_forbidden=True)
            session.login(transport.python_command(SAVE_RECEIPT,REMOTE_ROOT,json.dumps(receipt),
                environment={"PYTHONDONTWRITEBYTECODE":"1"})).require("retain confirmed Stage1 submit receipt")
            print(json.dumps(receipt,sort_keys=True))
            return 0
    except Exception as exc:
        print(json.dumps(dict(state="UNKNOWN_SUBMITTED" if called else "UNKNOWN_ACTIVE" if attempted else "BLOCKED",
            error=str(exc),prefix=worker.PREFIX,run_id=run_id,submit_intent_attempted=attempted,sbatch_called=called,
            installation_attempted=installation_attempted,automatic_retry_forbidden=attempted or installation_attempted,
            scientific_computation_performed=None if called else False),sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
