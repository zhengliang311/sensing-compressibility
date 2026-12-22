"""Preflight and explicitly submit the fixed PeMS L1 four-GPU Transformer batch.

The default action is read-only. ``--submit`` installs a two-file immutable
snapshot and performs one atomic Slurm array submission. Passwords are read by
the existing GPU2-to-HPC session helper from transient environment variables.
"""

# ruff: noqa: E501

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import dispatch_stage1_v10k_direct_via_gpu2 as direct
import submit_stage1_v10k_slot3_slurm_r3_via_gpu2 as stage1_submit

LOCAL_ROOT = Path(__file__).resolve().parents[2]
MANIFEST_REL = Path("configs/stage2_pems_l1_transformer_gpu_batch_20260923.json")
LAUNCHER_REL = Path(
    "scripts/revision/launch_stage2_pems_l1_transformer_gpu_batch_20260923.sh"
)
SNAPSHOT_REL = Path("code_snapshots/stage2_pems_l1_transformer_gpu_batch_20260923_r1")
REMOTE_ROOT = (
    "/home/zhengliang01/scheduleurm_work/"
    "sensing-compressibility-stage2-formal-20260912-r2"
)
REMOTE_PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
JOB_NAME = "s2-pems-tf-r1"
EXPECTED_WORKER_SHA256 = (
    "d0b5315ab5e919926c73ecc8daefcf6adbc486c528ead451020b48bf204028a0"
)
COARSE_K = [19, 47, 94, 140, 187, 281, 468, 655]
FULL_K = [19, 47, 73, 94, 109, 140, 145, 181, 187, 218, 281, 290, 435, 468, 580, 655]
FILES = (MANIFEST_REL, LAUNCHER_REL)


class SubmissionError(RuntimeError):
    """The fixed batch is not eligible for submission."""


def verify_local_root() -> None:
    cwd = Path.cwd().resolve()
    expected = LOCAL_ROOT.resolve()
    if cwd != expected:
        raise SubmissionError(f"cwd differs from canonical repository: {cwd}")
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=LOCAL_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        raise SubmissionError(f"git top-level check failed: {result.stderr.strip()}")
    actual = Path(result.stdout.strip()).resolve()
    if actual != expected:
        raise SubmissionError(f"git top-level differs from canonical repository: {actual}")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def local_contract() -> dict[str, object]:
    manifest_path = LOCAL_ROOT / MANIFEST_REL
    launcher_path = LOCAL_ROOT / LAUNCHER_REL
    worker_path = LOCAL_ROOT / "scripts/revision/stage2_train_only_transformer_file_worker.py"
    for path in (manifest_path, launcher_path, worker_path):
        if not path.is_file():
            raise SubmissionError(f"missing local file: {path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != "stage2_pems_l1_transformer_gpu_batch_v1":
        raise SubmissionError("unexpected batch manifest schema")
    if manifest.get("remote_root") != REMOTE_ROOT:
        raise SubmissionError("manifest remote root differs")
    if manifest.get("worker", {}).get("sha256") != EXPECTED_WORKER_SHA256:
        raise SubmissionError("manifest worker identity differs")
    if sha256_bytes(worker_path.read_bytes()) != EXPECTED_WORKER_SHA256:
        raise SubmissionError("local worker differs from reviewed identity")
    shards = manifest.get("shards")
    if not isinstance(shards, list) or [row.get("array_index") for row in shards] != list(
        range(4)
    ):
        raise SubmissionError("manifest must contain fixed array rows 0..3")
    coordinates = [
        ("true_none", 0, True),
        ("spectral_only", 0, True),
        ("train_only_graph_support", 0, False),
        ("train_only_graph_support", 1, False),
    ]
    outputs: list[str] = []
    for row, expected in zip(shards, coordinates, strict=True):
        actual = (
            row.get("decoder_id"),
            row.get("model_seed"),
            row.get("reuse_from_coarse_directory") is not None,
        )
        if actual != expected or row.get("budget_mode") != "all":
            raise SubmissionError(f"unexpected shard coordinate: {actual!r}")
        output = row.get("output_directory")
        if not isinstance(output, str) or not output.startswith(REMOTE_ROOT + "/data/"):
            raise SubmissionError("invalid shard output directory")
        outputs.append(output)
    if len(set(outputs)) != 4:
        raise SubmissionError("shard output directories are not unique")
    launcher = launcher_path.read_text(encoding="utf-8")
    required = (
        "#SBATCH --job-name=s2-pems-tf-r1",
        "#SBATCH --array=0-3%4",
        "#SBATCH --nodelist=node007",
        "#SBATCH --gres=gpu:1",
        "#SBATCH --cpus-per-task=12",
        "#SBATCH --mem=32G",
        "#SBATCH --time=2-00:00:00",
        "--device-index 0",
        EXPECTED_WORKER_SHA256,
    )
    if any(fragment not in launcher for fragment in required):
        raise SubmissionError("launcher differs from the fixed resource/science contract")
    if re.search(r"^\s*(?:export\s+)?CUDA_VISIBLE_DEVICES=", launcher, re.MULTILINE):
        raise SubmissionError("launcher must not override Slurm GPU visibility")
    files: dict[str, str] = {}
    deployment: list[dict[str, str]] = []
    for relative in FILES:
        data = (LOCAL_ROOT / relative).read_bytes()
        remote_relative = SNAPSHOT_REL / relative
        digest = sha256_bytes(data)
        files[remote_relative.as_posix()] = digest
        deployment.append(
            {
                "source": relative.as_posix(),
                "destination": f"{REMOTE_ROOT}/{remote_relative.as_posix()}",
                "sha256": digest,
            }
        )
    return {
        "attempt_id": manifest["attempt_id"],
        "job_name": JOB_NAME,
        "manifest": manifest,
        "files": files,
        "deployment": deployment,
        "launcher": f"{REMOTE_ROOT}/{(SNAPSHOT_REL / LAUNCHER_REL).as_posix()}",
        "outputs": outputs,
    }


REMOTE_AUDIT = r"""
import hashlib, json, pathlib, subprocess, sys
root=pathlib.Path(sys.argv[1]); manifest=json.loads(sys.argv[2]); expected=json.loads(sys.argv[3])
require_bundle=sys.argv[4]=='1'; job_name=sys.argv[5]; coarse_k=json.loads(sys.argv[6])
worker=pathlib.Path(manifest['worker']['path']); errors=[]; observed={}
if not worker.is_file(): errors.append('worker_missing')
else:
    digest=hashlib.sha256(worker.read_bytes()).hexdigest(); observed['worker']=digest
    if digest!=manifest['worker']['sha256']: errors.append('worker_hash')
for name,value in manifest['inputs'].items():
    if not pathlib.Path(value).exists(): errors.append('input_missing:'+name)
shards=manifest['shards']; outputs=[pathlib.Path(row['output_directory']) for row in shards]
existing=[str(path) for path in outputs if path.exists()]
for row in shards:
    source=row.get('reuse_from_coarse_directory')
    if source is None: continue
    directory=pathlib.Path(source); inventory_path=directory/'inventory.json'
    if not inventory_path.is_file(): errors.append('coarse_inventory_missing:'+str(directory)); continue
    try: inventory=json.loads(inventory_path.read_text())
    except Exception: errors.append('coarse_inventory_invalid:'+str(directory)); continue
    execution=inventory.get('budget_execution',{})
    if (inventory.get('decoder_id')!=row['decoder_id'] or inventory.get('model_seeds')!=[row['model_seed']]
        or execution.get('mode')!='coarse_q' or execution.get('executed_budget_ks')!=coarse_k
        or execution.get('executed_budget_count')!=len(coarse_k)
        or len(inventory.get('artifacts',[]))!=len(coarse_k)):
        errors.append('coarse_inventory_contract:'+str(directory))
    for record in inventory.get('artifacts',[]):
        if not isinstance(record,dict): errors.append('coarse_artifact_record:'+str(directory)); continue
        for key in ('checkpoint_path','metadata_path','payload_path'):
            value=record.get(key)
            path=directory/value if isinstance(value,str) else None
            if path is None or not path.is_file() or path.stat().st_size<=0:
                errors.append('coarse_artifact_missing:'+str(directory)+':'+key)
    if directory.stat().st_dev!=pathlib.Path(row['output_directory']).parent.stat().st_dev:
        errors.append('coarse_cross_filesystem:'+str(directory))
missing=[]; mismatched=[]
for rel,digest in expected.items():
    path=root/rel
    if not path.is_file(): missing.append(rel); continue
    actual=hashlib.sha256(path.read_bytes()).hexdigest(); observed[rel]=actual
    if actual!=digest: mismatched.append(rel)
queue=subprocess.run(['squeue','-h','-u','zhengliang01','-o','%A|%j|%T|%N|%R'],capture_output=True,text=True)
if queue.returncode: errors.append('squeue_failed')
same_family=[line for line in queue.stdout.splitlines() if len(line.split('|'))>1 and line.split('|')[1]==job_name]
node=subprocess.run(['sinfo','-N','-h','-n','node007','-o','%N|%T|%C|%e|%m|%G'],capture_output=True,text=True)
node_lines=[line for line in node.stdout.splitlines() if line.strip()]
node_ok=(node.returncode==0 and len(node_lines)==1 and node_lines[0].split('|')[0]=='node007'
         and node_lines[0].split('|')[1].rstrip('*')=='idle' and 'gpu:4' in node_lines[0].split('|')[5])
intent=root/'.slurm_submit_intents/stage2_pems_l1_transformer'/(manifest['attempt_id']+'.json')
payload=dict(errors=errors,existing_outputs=existing,missing_bundle=missing,mismatched_bundle=mismatched,
             observed=observed,same_family_queue=same_family,node_observation=node_lines,node_ok=node_ok,
             intent_exists=intent.exists(),require_bundle=require_bundle)
print(json.dumps(payload,sort_keys=True))
if errors or existing or mismatched or same_family or not node_ok or intent.exists(): raise SystemExit(20)
if require_bundle and missing: raise SystemExit(21)
"""


NODE007_AUDIT = r"""
import json, os, pathlib, subprocess
self_pid=os.getpid(); conflicts=[]
for entry in pathlib.Path('/proc').iterdir():
    if not entry.name.isdigit() or int(entry.name)==self_pid: continue
    try: cmd=(entry/'cmdline').read_bytes().replace(b'\0',b' ').decode('utf-8','replace')
    except OSError: continue
    if 'stage2_train_only_transformer_file_worker.py' in cmd: conflicts.append([int(entry.name),cmd])
binary='/cm/local/apps/cuda/libs/current/bin/nvidia-smi'
query=subprocess.run([binary,'--query-gpu=index,name,memory.total,memory.used,memory.free,utilization.gpu',
                      '--format=csv,noheader,nounits'],capture_output=True,text=True)
rows=[]; gpu_ok=query.returncode==0
if gpu_ok:
    for line in query.stdout.splitlines():
        fields=[part.strip() for part in line.split(',')]
        if len(fields)!=6: gpu_ok=False; continue
        try: index=int(fields[0]); total=int(fields[2]); used=int(fields[3]); free=int(fields[4]); util=int(fields[5])
        except ValueError: gpu_ok=False; continue
        rows.append(dict(index=index,name=fields[1],total_mib=total,used_mib=used,free_mib=free,util_percent=util))
    gpu_ok=gpu_ok and len(rows)==4 and [row['index'] for row in rows]==[0,1,2,3]
    gpu_ok=gpu_ok and all(row['used_mib']<=256 and row['free_mib']>=10000 and row['util_percent']<=5 for row in rows)
apps=subprocess.run([binary,'--query-compute-apps=pid,process_name,used_memory','--format=csv,noheader,nounits'],
                    capture_output=True,text=True)
app_rows=[line for line in apps.stdout.splitlines() if line.strip() and 'No running' not in line]
print(json.dumps(dict(worker_conflicts=conflicts,gpus=rows,gpu_ok=gpu_ok,compute_apps=app_rows),sort_keys=True))
if conflicts or not gpu_ok or app_rows: raise SystemExit(20)
"""


ATOMIC_SUBMIT = r"""
import base64, fcntl, hashlib, json, os, pathlib, re, shlex, subprocess, sys, time
root=pathlib.Path(sys.argv[1]); manifest_path=pathlib.Path(sys.argv[2]); launcher=pathlib.Path(sys.argv[3])
expected_manifest=sys.argv[4]; expected_launcher=sys.argv[5]; job_name=sys.argv[6]
coarse_k=json.loads(sys.argv[7]); node_source=base64.b64decode(sys.argv[8]).decode()
manifest=json.loads(manifest_path.read_text()); lock_dir=root/'.slurm_submit_locks'; lock_dir.mkdir(parents=True,exist_ok=True)
lock_path=lock_dir/'stage2_pems_l1_transformer.lock'; lock=open(lock_path,'a+b',buffering=0)
try: fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
except OSError: raise SystemExit('submission admission lock is held')
if hashlib.sha256(manifest_path.read_bytes()).hexdigest()!=expected_manifest: raise SystemExit('manifest hash changed')
if hashlib.sha256(launcher.read_bytes()).hexdigest()!=expected_launcher: raise SystemExit('launcher hash changed')
worker=pathlib.Path(manifest['worker']['path'])
if not worker.is_file() or hashlib.sha256(worker.read_bytes()).hexdigest()!=manifest['worker']['sha256']:
    raise SystemExit('worker identity changed')
if any(not pathlib.Path(value).exists() for value in manifest['inputs'].values()):
    raise SystemExit('an input is now missing')
outputs=[pathlib.Path(row['output_directory']) for row in manifest['shards']]
if any(path.exists() for path in outputs): raise SystemExit('an output directory now exists')
for row in manifest['shards']:
    source=row.get('reuse_from_coarse_directory')
    if source is None: continue
    directory=pathlib.Path(source); inventory=json.loads((directory/'inventory.json').read_text())
    execution=inventory.get('budget_execution',{}); records=inventory.get('artifacts',[])
    if (inventory.get('decoder_id')!=row['decoder_id'] or inventory.get('model_seeds')!=[row['model_seed']]
        or execution.get('mode')!='coarse_q' or execution.get('executed_budget_ks')!=coarse_k
        or execution.get('executed_budget_count')!=len(coarse_k) or len(records)!=len(coarse_k)):
        raise SystemExit('coarse inventory changed')
    for record in records:
        for key in ('checkpoint_path','metadata_path','payload_path'):
            value=record.get(key); path=directory/value if isinstance(value,str) else None
            if path is None or not path.is_file() or path.stat().st_size<=0:
                raise SystemExit('coarse artifact is missing')
q=subprocess.run(['squeue','-h','-u','zhengliang01','-n',job_name,'-o','%A|%j|%T|%N|%R'],capture_output=True,text=True)
if q.returncode or q.stdout.strip(): raise SystemExit('same-family queue is nonempty')
node_queue=subprocess.run(['squeue','-h','-w','node007','-o','%A|%j|%T|%N|%R'],capture_output=True,text=True)
if node_queue.returncode or node_queue.stdout.strip(): raise SystemExit('node007 queue is nonempty')
node=subprocess.run(['sinfo','-N','-h','-n','node007','-o','%N|%T|%G'],capture_output=True,text=True)
node_lines=[line for line in node.stdout.splitlines() if line.strip()]
if (node.returncode or len(node_lines)!=1 or node_lines[0].split('|')[0]!='node007'
    or node_lines[0].split('|')[1].rstrip('*')!='idle' or 'gpu:4' not in node_lines[0].split('|')[2]):
    raise SystemExit('node007 is not idle with four GPUs')
driver=('import base64;exec(compile(base64.b64decode('+repr(base64.b64encode(node_source.encode()))+
        "),'<node007-final-audit>','exec'))")
as_user=shlex.join(['runuser','-u','zhengliang01','--',sys.executable,'-c',driver])
node_reply=subprocess.run(['sudo','-n','/usr/bin/ssh','node007',as_user],capture_output=True,text=True)
if node_reply.returncode: raise SystemExit('node007 final audit failed: '+node_reply.stdout[-1000:]+node_reply.stderr[-1000:])
intent=root/'.slurm_submit_intents/stage2_pems_l1_transformer'/(manifest['attempt_id']+'.json')
intent.parent.mkdir(parents=True,exist_ok=True)
payload=dict(schema='stage2_pems_l1_transformer_submit_intent_v1',attempt_id=manifest['attempt_id'],
             job_name=job_name,manifest_sha256=expected_manifest,launcher_sha256=expected_launcher,
             created_at=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),automatic_retry_forbidden=True)
fd=os.open(intent,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o440)
with os.fdopen(fd,'w') as stream:
    json.dump(payload,stream,indent=2,sort_keys=True); stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
dfd=os.open(intent.parent,os.O_RDONLY); os.fsync(dfd); os.close(dfd)
reply=subprocess.run(['sbatch','--parsable',str(launcher)],capture_output=True,text=True)
result=dict(intent=str(intent),sbatch_returncode=reply.returncode,stdout=reply.stdout.strip(),stderr=reply.stderr.strip())
print(json.dumps(result,sort_keys=True),flush=True)
if reply.returncode: raise SystemExit(30)
if not re.fullmatch(r'[1-9][0-9]*(?:;[A-Za-z0-9_.-]+)?',reply.stdout.strip()): raise SystemExit(31)
"""


def run_audit(
    session: direct.Session, contract: dict[str, object], *, require_bundle: bool
) -> dict[str, object]:
    reply = session.login(
        direct.python_command(
            REMOTE_AUDIT,
            REMOTE_ROOT,
            json.dumps(contract["manifest"], sort_keys=True),
            json.dumps(contract["files"], sort_keys=True),
            "1" if require_bundle else "0",
            JOB_NAME,
            json.dumps(COARSE_K),
            environment={"PYTHONDONTWRITEBYTECODE": "1"},
        )
    )
    try:
        payload = json.loads(reply.stdout)
    except json.JSONDecodeError as exc:
        raise SubmissionError(f"invalid remote audit JSON: {reply.stdout!r}") from exc
    if reply.returncode:
        raise SubmissionError(f"remote audit blocked rc={reply.returncode}: {payload}")
    node = session.node(
        "node007",
        direct.python_command(
            NODE007_AUDIT, environment={"PYTHONDONTWRITEBYTECODE": "1"}
        ),
    )
    try:
        node_payload = json.loads(node.stdout)
    except json.JSONDecodeError as exc:
        raise SubmissionError(f"invalid node007 audit JSON: {node.stdout!r}") from exc
    if node.returncode:
        raise SubmissionError(f"node007 audit blocked rc={node.returncode}: {node_payload}")
    payload["node007"] = node_payload
    return payload


def test_admission(session: direct.Session, contract: dict[str, object], *, installed: bool) -> str:
    if installed:
        command = "sbatch --test-only " + shlex.quote(str(contract["launcher"]))
    else:
        encoded = base64.b64encode((LOCAL_ROOT / LAUNCHER_REL).read_bytes()).decode("ascii")
        command = f"printf %s {shlex.quote(encoded)} | base64 -d | sbatch --test-only"
    reply = session.login(command)
    if reply.returncode:
        raise SubmissionError(
            f"sbatch --test-only failed rc={reply.returncode}: {reply.stdout!r} {reply.stderr!r}"
        )
    return reply.stdout.strip()


def install_bundle(session: direct.Session, contract: dict[str, object]) -> list[dict[str, object]]:
    installed: list[dict[str, object]] = []
    for relative in FILES:
        remote_relative = SNAPSHOT_REL / relative
        data = (LOCAL_ROOT / relative).read_bytes()
        digest = str(contract["files"][remote_relative.as_posix()])
        mode = 0o755 if relative == LAUNCHER_REL else 0o644
        reply = session.login(
            direct.python_command(
                stage1_submit.INSTALL_FILE,
                REMOTE_ROOT,
                remote_relative.as_posix(),
                digest,
                base64.b64encode(data).decode("ascii"),
                f"{mode:o}",
                environment={"PYTHONDONTWRITEBYTECODE": "1"},
            )
        ).require(f"install {remote_relative}")
        installed.append(json.loads(reply.stdout))
    return installed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--submit", action="store_true")
    args = parser.parse_args(argv)
    verify_local_root()
    contract = local_contract()
    submit_attempted = False
    try:
        with direct.Session() as session:
            audit = run_audit(session, contract, require_bundle=False)
            admission = test_admission(session, contract, installed=False)
            if not args.submit:
                print(
                    json.dumps(
                        {
                            "state": "PREFLIGHT_OK",
                            "write_performed": False,
                            "contract": contract,
                            "remote": audit,
                            "sbatch_test_only": admission,
                        },
                        sort_keys=True,
                    )
                )
                return 0
            installed = install_bundle(session, contract)
            audit = run_audit(session, contract, require_bundle=True)
            admission = test_admission(session, contract, installed=True)
            manifest_remote = f"{REMOTE_ROOT}/{(SNAPSHOT_REL / MANIFEST_REL).as_posix()}"
            launcher_remote = str(contract["launcher"])
            manifest_digest = str(contract["files"][(SNAPSHOT_REL / MANIFEST_REL).as_posix()])
            launcher_digest = str(contract["files"][(SNAPSHOT_REL / LAUNCHER_REL).as_posix()])
            submit_attempted = True
            reply = session.login(
                direct.python_command(
                    ATOMIC_SUBMIT,
                    REMOTE_ROOT,
                    manifest_remote,
                    launcher_remote,
                    manifest_digest,
                    launcher_digest,
                    JOB_NAME,
                    json.dumps(COARSE_K),
                    base64.b64encode(NODE007_AUDIT.encode()).decode("ascii"),
                    environment={"PYTHONDONTWRITEBYTECODE": "1"},
                ),
                timeout=180,
            )
            try:
                outcome = json.loads(reply.stdout.splitlines()[-1])
            except (IndexError, json.JSONDecodeError) as exc:
                raise RuntimeError(
                    f"ambiguous atomic submit response: {reply.stdout!r} {reply.stderr!r}"
                ) from exc
            if reply.returncode:
                raise RuntimeError(f"atomic submit failed rc={reply.returncode}: {outcome}")
            job_id = stage1_submit.parse_job_id(str(outcome["stdout"]))
            print(
                json.dumps(
                    {
                        "state": "SUBMITTED",
                        "job_id": job_id,
                        "job_name": JOB_NAME,
                        "attempt_id": contract["attempt_id"],
                        "installed": installed,
                        "remote": audit,
                        "sbatch_test_only": admission,
                        "automatic_retry_forbidden": True,
                    },
                    sort_keys=True,
                )
            )
            return 0
    except Exception as exc:
        print(
            json.dumps(
                {
                    "state": "UNKNOWN_SUBMITTED" if submit_attempted else "BLOCKED",
                    "error": str(exc),
                    "job_name": JOB_NAME,
                    "attempt_id": contract.get("attempt_id"),
                    "automatic_retry_forbidden": submit_attempted,
                    "reconcile": f"squeue -h -u zhengliang01 -n {JOB_NAME} -o '%A|%j|%T|%N|%R'",
                },
                sort_keys=True,
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
