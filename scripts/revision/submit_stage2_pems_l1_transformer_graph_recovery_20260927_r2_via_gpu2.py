"""Preflight and explicitly submit the two-shard PeMS L1 graph recovery.

The default action is read-only. ``--submit`` installs a fresh immutable
manifest/launcher snapshot and performs one atomic Slurm array submission.
Passwords remain in the existing transient GPU2-to-HPC session environment.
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
MANIFEST_REL = Path("configs/stage2_pems_l1_transformer_graph_recovery_20260927_r2.json")
LAUNCHER_REL = Path(
    "scripts/revision/launch_stage2_pems_l1_transformer_graph_recovery_20260927_r2.sh"
)
SOURCE_CONFIG_REL = Path(
    "configs/stage2_pems_l1_transformer_graph_restore_diagnostic_20260924.json"
)
SOURCE_CONFIG_SHA256 = "af00461e4cc12315d657bc567c17ac78199c6a540767e44286688298a5ba4711"
SOURCE_SNAPSHOT_REL = Path(
    "code_snapshots/stage2_pems_l1_transformer_graph_restore_diagnostic_20260924_r1"
)
SNAPSHOT_REL = Path("code_snapshots/stage2_pems_l1_transformer_graph_recovery_20260927_r2")
REMOTE_ROOT = (
    "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
)
REMOTE_PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
REMOTE_WORKER = (
    f"{REMOTE_ROOT}/code_snapshots/stage2_pems_l1_transformer_graph_restore_diagnostic_20260924_r1/"
    "scripts/revision/stage2_train_only_transformer_file_worker.py"
)
JOB_NAME = "s2-pems-gs-r2"
FAMILY_JOB_NAMES = ("s2-pems-tf-r1", "s2-pems-gs-r1", "s2-pems-grestore-d1", JOB_NAME)
ATTEMPT_ID = "stage2_pems_l1_transformer_graph_recovery_20260927_r2"
EXPECTED_WORKER_SHA256 = "075735aabf8fe73bb28bac833ed3c3aa1ad4565a4e1c4a25a701ae9a720bc0db"
EXPECTED_INPUTS = {
    "training_graph_input": f"{REMOTE_ROOT}/data/stage2_pems_l1_raw_boundary_v1/training_graph_input",
    "validation_visible": f"{REMOTE_ROOT}/data/stage2_pems_l1_raw_boundary_v1/validation_visible",
    "guidance_npz": f"{REMOTE_ROOT}/data/stage2_train_only_guidance_pems_l1_deployment_dense_audit_r3/guidance.npz",
    "guidance_manifest": f"{REMOTE_ROOT}/data/stage2_train_only_guidance_pems_l1_deployment_dense_audit_r3/manifest.json",
    "normalized_laplacian": f"{REMOTE_ROOT}/data/stage2_train_only_guidance_pems_l1_deployment_dense_audit_r3/normalized_laplacian.npz",
    "service_binding": f"{REMOTE_ROOT}/data/stage2_pems_l1_stage1_guided_service_py310_r1/service_binding.json",
}
EXPECTED_OUTPUTS = (
    f"{REMOTE_ROOT}/data/stage2_pems_l1_transformer_all_train_only_graph_support_seed0_formal_20260927_r2",
    f"{REMOTE_ROOT}/data/stage2_pems_l1_transformer_all_train_only_graph_support_seed1_formal_20260927_r2",
)
FILES = (MANIFEST_REL, LAUNCHER_REL)
EXPECTED_SOURCE_CODE = {
    "snapshot_relative": SOURCE_SNAPSHOT_REL.as_posix(),
    "config_relative": SOURCE_CONFIG_REL.as_posix(),
    "config_sha256": SOURCE_CONFIG_SHA256,
    "worker_relative": "scripts/revision/stage2_train_only_transformer_file_worker.py",
    "file_count": 12,
}
EXPECTED_RUNTIME = {"torch": "2.5.1+cu121", "cuda": "12.1", "weights_only": True}


class SubmissionError(RuntimeError):
    """The recovery batch is not eligible for submission."""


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
    source_config_path = LOCAL_ROOT / SOURCE_CONFIG_REL
    for path in (manifest_path, launcher_path, worker_path, source_config_path):
        if not path.is_file():
            raise SubmissionError(f"missing local file: {path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("schema") != "stage2_pems_l1_transformer_graph_recovery_batch_v2":
        raise SubmissionError("unexpected recovery manifest schema")
    if manifest.get("attempt_id") != ATTEMPT_ID:
        raise SubmissionError("manifest attempt identity differs")
    if manifest.get("snapshot_relative") != SNAPSHOT_REL.as_posix():
        raise SubmissionError("manifest snapshot identity differs")
    if manifest.get("remote_root") != REMOTE_ROOT or manifest.get("python") != REMOTE_PYTHON:
        raise SubmissionError("manifest remote runtime differs")
    worker = manifest.get("worker", {})
    if worker.get("path") != REMOTE_WORKER or worker.get("sha256") != EXPECTED_WORKER_SHA256:
        raise SubmissionError("manifest worker identity differs")
    if sha256_bytes(worker_path.read_bytes()) != EXPECTED_WORKER_SHA256:
        raise SubmissionError("local worker differs from reviewed identity")
    source_config_bytes = source_config_path.read_bytes()
    if sha256_bytes(source_config_bytes) != SOURCE_CONFIG_SHA256:
        raise SubmissionError("local source-code config differs from reviewed identity")
    source_config = json.loads(source_config_bytes)
    source_files = source_config["code"]["files"]
    if (
        source_config.get("snapshot_relative") != SOURCE_SNAPSHOT_REL.as_posix()
        or len(source_files) != EXPECTED_SOURCE_CODE["file_count"]
        or source_files.get(EXPECTED_SOURCE_CODE["worker_relative"]) != EXPECTED_WORKER_SHA256
    ):
        raise SubmissionError("source-code snapshot contract differs")
    for relative, digest in source_files.items():
        path = LOCAL_ROOT / relative
        if not path.is_file() or sha256_bytes(path.read_bytes()) != digest:
            raise SubmissionError(f"local source-code identity differs: {relative}")
    if manifest.get("source_code") != EXPECTED_SOURCE_CODE:
        raise SubmissionError("manifest source-code identity differs")
    if manifest.get("runtime") != EXPECTED_RUNTIME:
        raise SubmissionError("manifest runtime differs")
    if manifest.get("input_identity_files") != source_config["input_identity_files"]:
        raise SubmissionError("manifest input identity contract differs")
    if manifest.get("submission_status") != "NOT_SUBMITTED":
        raise SubmissionError("manifest is not a fresh submission candidate")
    if manifest.get("inputs") != EXPECTED_INPUTS:
        raise SubmissionError("manifest input contract differs")

    slurm = manifest.get("slurm", {})
    expected_slurm = {
        "job_name": JOB_NAME,
        "family_job_names": list(FAMILY_JOB_NAMES),
        "array": "0-1%2",
        "partition": "gpu",
        "nodelist": "node007",
        "nodes": 1,
        "tasks": 1,
        "cpus_per_task": 12,
        "memory_gib": 32,
        "gpus_per_task": 1,
        "walltime": "2-00:00:00",
    }
    if slurm != expected_slurm:
        raise SubmissionError("manifest Slurm contract differs")
    if manifest.get("device_contract") != {
        "slurm_visible_gpu_count": 1,
        "worker_device_index": 0,
        "manual_cuda_visible_devices_override": False,
    }:
        raise SubmissionError("manifest device contract differs")

    shards = manifest.get("shards")
    if not isinstance(shards, list) or [row.get("array_index") for row in shards] != [0, 1]:
        raise SubmissionError("manifest must contain fixed array rows 0 and 1")
    outputs: list[str] = []
    for row, seed, expected_output in zip(shards, (0, 1), EXPECTED_OUTPUTS, strict=True):
        if (
            row.get("decoder_id") != "train_only_graph_support"
            or row.get("model_seed") != seed
            or row.get("budget_mode") != "all"
            or row.get("reuse_from_coarse_directory") is not None
            or row.get("output_directory") != expected_output
        ):
            raise SubmissionError(f"unexpected graph recovery shard: {row!r}")
        outputs.append(expected_output)
    if len(set(outputs)) != 2:
        raise SubmissionError("recovery output directories are not unique")

    launcher = launcher_path.read_text(encoding="utf-8")
    required = (
        "#SBATCH --job-name=s2-pems-gs-r2",
        "#SBATCH --array=0-1%2",
        "#SBATCH --nodelist=node007",
        "#SBATCH --gres=gpu:1",
        "#SBATCH --cpus-per-task=12",
        "#SBATCH --mem=32G",
        "#SBATCH --time=2-00:00:00",
        "logs/s2_pems_gs_r2_%A_%a.out",
        "logs/s2_pems_gs_r2_%A_%a.err",
        sha256_bytes(manifest_path.read_bytes()),
        SNAPSHOT_REL.as_posix(),
        "--decoder-id train_only_graph_support",
        "--budget-mode all",
        "--device-index 0",
        EXPECTED_WORKER_SHA256,
        EXPECTED_OUTPUTS[0].rsplit("/", maxsplit=1)[-1],
        EXPECTED_OUTPUTS[1].rsplit("/", maxsplit=1)[-1],
    )
    if any(fragment not in launcher for fragment in required):
        raise SubmissionError("launcher differs from the fixed recovery contract")
    if "--reuse-from-coarse-directory" in launcher or re.search(
        r"^\s*reuse=", launcher, re.MULTILINE
    ):
        raise SubmissionError("graph recovery launcher must not construct reuse arguments")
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
        "attempt_id": ATTEMPT_ID,
        "job_name": JOB_NAME,
        "family_job_names": list(FAMILY_JOB_NAMES),
        "manifest": manifest,
        "files": files,
        "deployment": deployment,
        "launcher": f"{REMOTE_ROOT}/{(SNAPSHOT_REL / LAUNCHER_REL).as_posix()}",
        "outputs": outputs,
    }


REMOTE_AUDIT = r"""
import hashlib, json, pathlib, subprocess, sys
root=pathlib.Path(sys.argv[1]); manifest=json.loads(sys.argv[2]); expected=json.loads(sys.argv[3])
require_bundle=sys.argv[4]=='1'; family_names=set(json.loads(sys.argv[5])); errors=[]; observed={}
python=pathlib.Path(manifest['python']); worker=pathlib.Path(manifest['worker']['path'])
if not python.is_file(): errors.append('python_missing')
else:
    probe=subprocess.run([str(python),'-c','import io,json,torch; b=io.BytesIO(); torch.save({"x":torch.arange(2)},b); x=torch.load(io.BytesIO(b.getvalue()),map_location="cpu",weights_only=True); print(json.dumps({"torch":torch.__version__,"cuda":torch.version.cuda,"weights_only":bool(torch.equal(x["x"],torch.arange(2)))}))'],capture_output=True,text=True)
    try: runtime=json.loads(probe.stdout)
    except Exception: runtime={}
    observed['runtime']=runtime
    if probe.returncode or runtime!=manifest['runtime']: errors.append('runtime_identity')
if not worker.is_file(): errors.append('worker_missing')
else:
    digest=hashlib.sha256(worker.read_bytes()).hexdigest(); observed['worker']=digest
    if digest!=manifest['worker']['sha256']: errors.append('worker_hash')
source=manifest['source_code']; source_root=root/source['snapshot_relative']; source_path=source_root/source['config_relative']
if not source_path.is_file(): errors.append('source_code_config_missing')
else:
    digest=hashlib.sha256(source_path.read_bytes()).hexdigest(); observed['source_config']=digest
    if digest!=source['config_sha256']: errors.append('source_code_config_hash')
    else:
        source_config=json.loads(source_path.read_bytes()); code_files=source_config['code']['files']
        if len(code_files)!=source['file_count'] or source_config['snapshot_relative']!=source['snapshot_relative']:
            errors.append('source_code_inventory')
        for rel,digest in code_files.items():
            path=source_root/rel
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
                errors.append('source_code_changed:'+rel)
for name,value in manifest['inputs'].items():
    if not pathlib.Path(value).exists(): errors.append('input_missing:'+name)
for value,record in manifest['input_identity_files'].items():
    path=pathlib.Path(value)
    if not path.is_file() or path.stat().st_size!=record['size_bytes'] or hashlib.sha256(path.read_bytes()).hexdigest()!=record['sha256']:
        errors.append('input_identity_changed:'+value)
outputs=[pathlib.Path(row['output_directory']) for row in manifest['shards']]
existing=[str(path) for path in outputs if path.exists()]
snapshot=root/manifest['snapshot_relative']; snapshot_exists=snapshot.exists()
missing=[]; mismatched=[]
for rel,digest in expected.items():
    path=root/rel
    if not path.is_file(): missing.append(rel); continue
    actual=hashlib.sha256(path.read_bytes()).hexdigest(); observed[rel]=actual
    if actual!=digest: mismatched.append(rel)
queue=subprocess.run(['squeue','-h','-u','zhengliang01','-o','%A|%j|%T|%N|%R'],capture_output=True,text=True)
if queue.returncode: errors.append('squeue_failed')
same_family=[]
for line in queue.stdout.splitlines():
    fields=line.split('|')
    if len(fields)>1 and fields[1] in family_names: same_family.append(line)
node_queue=subprocess.run(['squeue','-h','-w','node007','-o','%A|%j|%T|%N|%R'],capture_output=True,text=True)
if node_queue.returncode: errors.append('node_queue_failed')
node_queue_lines=[line for line in node_queue.stdout.splitlines() if line.strip()]
node=subprocess.run(['sinfo','-N','-h','-n','node007','-o','%N|%T|%C|%e|%m|%G'],capture_output=True,text=True)
node_lines=[line for line in node.stdout.splitlines() if line.strip()]
node_ok=(node.returncode==0 and len(node_lines)==1 and node_lines[0].split('|')[0]=='node007'
         and node_lines[0].split('|')[1].rstrip('*')=='idle' and 'gpu:4' in node_lines[0].split('|')[5])
intent=root/'.slurm_submit_intents/stage2_pems_l1_transformer'/(manifest['attempt_id']+'.json')
payload=dict(errors=errors,existing_outputs=existing,missing_bundle=missing,mismatched_bundle=mismatched,
             observed=observed,same_family_queue=same_family,node_observation=node_lines,node_ok=node_ok,
             node_queue=node_queue_lines,intent_exists=intent.exists(),require_bundle=require_bundle,
             snapshot_exists=snapshot_exists)
print(json.dumps(payload,sort_keys=True))
if errors or existing or mismatched or same_family or node_queue_lines or not node_ok or intent.exists(): raise SystemExit(20)
if require_bundle:
    if not snapshot_exists or missing: raise SystemExit(21)
elif snapshot_exists or len(missing)!=len(expected): raise SystemExit(22)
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
family_names=set(json.loads(sys.argv[7])); node_source=base64.b64decode(sys.argv[8]).decode()
manifest=json.loads(manifest_path.read_text()); lock_dir=root/'.slurm_submit_locks'; lock_dir.mkdir(parents=True,exist_ok=True)
lock_path=lock_dir/'stage2_pems_l1_transformer.lock'; lock=open(lock_path,'a+b',buffering=0)
try: fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
except OSError: raise SystemExit('submission admission lock is held')
if hashlib.sha256(manifest_path.read_bytes()).hexdigest()!=expected_manifest: raise SystemExit('manifest hash changed')
if hashlib.sha256(launcher.read_bytes()).hexdigest()!=expected_launcher: raise SystemExit('launcher hash changed')
worker=pathlib.Path(manifest['worker']['path'])
if not worker.is_file() or hashlib.sha256(worker.read_bytes()).hexdigest()!=manifest['worker']['sha256']:
    raise SystemExit('worker identity changed')
source=manifest['source_code']; source_root=root/source['snapshot_relative']; source_path=source_root/source['config_relative']
if not source_path.is_file() or hashlib.sha256(source_path.read_bytes()).hexdigest()!=source['config_sha256']:
    raise SystemExit('source-code config identity changed')
source_config=json.loads(source_path.read_bytes()); code_files=source_config['code']['files']
if len(code_files)!=source['file_count'] or source_config['snapshot_relative']!=source['snapshot_relative']:
    raise SystemExit('source-code inventory changed')
for rel,digest in code_files.items():
    path=source_root/rel
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
        raise SystemExit('source-code file changed:'+rel)
if not pathlib.Path(manifest['python']).is_file(): raise SystemExit('python runtime is missing')
probe=subprocess.run([manifest['python'],'-c','import io,json,torch; b=io.BytesIO(); torch.save({"x":torch.arange(2)},b); x=torch.load(io.BytesIO(b.getvalue()),map_location="cpu",weights_only=True); print(json.dumps({"torch":torch.__version__,"cuda":torch.version.cuda,"weights_only":bool(torch.equal(x["x"],torch.arange(2)))}))'],capture_output=True,text=True)
try: runtime=json.loads(probe.stdout)
except Exception: runtime={}
if probe.returncode or runtime!=manifest['runtime']: raise SystemExit('runtime identity changed')
if any(not pathlib.Path(value).exists() for value in manifest['inputs'].values()):
    raise SystemExit('an input is now missing')
for value,record in manifest['input_identity_files'].items():
    path=pathlib.Path(value)
    if not path.is_file() or path.stat().st_size!=record['size_bytes'] or hashlib.sha256(path.read_bytes()).hexdigest()!=record['sha256']:
        raise SystemExit('input identity changed:'+value)
outputs=[pathlib.Path(row['output_directory']) for row in manifest['shards']]
if any(path.exists() for path in outputs): raise SystemExit('an output directory now exists')
q=subprocess.run(['squeue','-h','-u','zhengliang01','-o','%A|%j|%T|%N|%R'],capture_output=True,text=True)
same_family=[]
for line in q.stdout.splitlines():
    fields=line.split('|')
    if len(fields)>1 and fields[1] in family_names: same_family.append(line)
if q.returncode or same_family: raise SystemExit('same-family queue is nonempty')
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


def verify_remote_audit_payload(payload: dict[str, object], *, require_bundle: bool) -> None:
    blockers = {
        "errors": payload.get("errors"),
        "existing_outputs": payload.get("existing_outputs"),
        "mismatched_bundle": payload.get("mismatched_bundle"),
        "same_family_queue": payload.get("same_family_queue"),
        "node_queue": payload.get("node_queue"),
    }
    active = {name: value for name, value in blockers.items() if value}
    if active:
        raise SubmissionError(f"remote preflight blockers: {active}")
    if payload.get("intent_exists"):
        raise SubmissionError("recovery submit intent already exists")
    if payload.get("node_ok") is not True:
        raise SubmissionError("node007 is not idle with four GPUs")
    if require_bundle:
        if not payload.get("snapshot_exists") or payload.get("missing_bundle"):
            raise SubmissionError("remote snapshot is incomplete")
    elif payload.get("snapshot_exists"):
        raise SubmissionError("fresh r2 snapshot already exists")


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
            json.dumps(FAMILY_JOB_NAMES),
            environment={"PYTHONDONTWRITEBYTECODE": "1"},
        )
    )
    try:
        payload = json.loads(reply.stdout)
    except json.JSONDecodeError as exc:
        raise SubmissionError(f"invalid remote audit JSON: {reply.stdout!r}") from exc
    verify_remote_audit_payload(payload, require_bundle=require_bundle)
    if reply.returncode:
        raise SubmissionError(f"remote audit blocked rc={reply.returncode}: {payload}")
    node = session.node(
        "node007",
        direct.python_command(NODE007_AUDIT, environment={"PYTHONDONTWRITEBYTECODE": "1"}),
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
        syntax_command = "bash -n " + shlex.quote(str(contract["launcher"]))
        command = "sbatch --test-only " + shlex.quote(str(contract["launcher"]))
    else:
        encoded = base64.b64encode((LOCAL_ROOT / LAUNCHER_REL).read_bytes()).decode("ascii")
        syntax_command = f"printf %s {shlex.quote(encoded)} | base64 -d | bash -n"
        command = f"printf %s {shlex.quote(encoded)} | base64 -d | sbatch --test-only"
    syntax = session.login(syntax_command)
    if syntax.returncode:
        raise SubmissionError(
            f"bash -n failed rc={syntax.returncode}: {syntax.stdout!r} {syntax.stderr!r}"
        )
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
                    json.dumps(FAMILY_JOB_NAMES),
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
                        "attempt_id": ATTEMPT_ID,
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
                    "attempt_id": ATTEMPT_ID,
                    "automatic_retry_forbidden": submit_attempted,
                    "reconcile": ("squeue -h -u zhengliang01 -o '%A|%j|%T|%N|%R'"),
                },
                sort_keys=True,
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
