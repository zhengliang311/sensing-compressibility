"""Preflight or explicitly submit the one-budget graph restore diagnostic.

The default action is read-only and includes remote identity/resource checks
plus ``sbatch --test-only``.  ``--submit`` exclusively installs a fresh code
snapshot, repeats every check, creates one durable intent, and calls ``sbatch``
once.  Any response ambiguity after that intent is ``UNKNOWN_SUBMITTED`` and
must be reconciled rather than retried.
"""

# ruff: noqa: E501

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import posixpath
import re
import secrets
import shlex
import stat
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import dispatch_stage1_v10k_direct_via_gpu2 as direct
import submit_stage1_v10k_slot3_slurm_r3_via_gpu2 as stage1_submit
import upload_stage2_pems_formal_code_workspace as code_workspace

LOCAL_ROOT = Path(__file__).resolve().parents[2]
CONFIG_REL = Path("configs/stage2_pems_l1_transformer_graph_restore_diagnostic_20260924.json")
LAUNCHER_REL = Path(
    "scripts/revision/launch_stage2_transformer_graph_restore_diagnostic_20260924.sh"
)
CODE_ENTRYPOINTS = (
    "scripts/revision/stage2_train_only_transformer_file_worker.py",
    "scripts/revision/stage2_transformer_graph_restore_diagnostic.py",
)
CODE_FILES = tuple(Path(path) for path in code_workspace.dependency_closure(CODE_ENTRYPOINTS))
SNAPSHOT_REL = Path(
    "code_snapshots/stage2_pems_l1_transformer_graph_restore_diagnostic_20260924_r1"
)
REMOTE_ROOT = (
    "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
)
REMOTE_PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
ATTEMPT_ID = "stage2_pems_l1_transformer_graph_restore_diagnostic_20260924_r1"
JOB_NAME = "s2-pems-grestore-d1"
CONFLICTING_JOB_NAMES = ("s2-pems-tf-r1", "s2-pems-gs-r1", JOB_NAME)
CONSUMED_JOB_IDS = ("19157", "19158")
EXPECTED_OUTPUT = (
    f"{REMOTE_ROOT}/data/"
    "stage2_pems_l1_transformer_graph_restore_diagnostic_seed0_k00019_20260924_r1"
)
EXPECTED_INPUTS = {
    "training_graph_input": f"{REMOTE_ROOT}/data/stage2_pems_l1_raw_boundary_v1/training_graph_input",
    "validation_visible": f"{REMOTE_ROOT}/data/stage2_pems_l1_raw_boundary_v1/validation_visible",
    "guidance_npz": f"{REMOTE_ROOT}/data/stage2_train_only_guidance_pems_l1_deployment_dense_audit_r3/guidance.npz",
    "guidance_manifest": f"{REMOTE_ROOT}/data/stage2_train_only_guidance_pems_l1_deployment_dense_audit_r3/manifest.json",
    "normalized_laplacian": f"{REMOTE_ROOT}/data/stage2_train_only_guidance_pems_l1_deployment_dense_audit_r3/normalized_laplacian.npz",
    "service_binding": f"{REMOTE_ROOT}/data/stage2_pems_l1_stage1_guided_service_py310_r1/service_binding.json",
}
EXPECTED_RUNTIME = {"torch": "2.5.1+cu121", "cuda": "12.1", "weights_only": True}
EXPECTED_INPUT_IDENTITY_FILES = {
    f"{EXPECTED_INPUTS['training_graph_input']}/manifest.json": {
        "size_bytes": 11503,
        "sha256": "670973a71bb7026d504254b56f6aadc32b578839af7d733f641f0c4627971269",
    },
    f"{EXPECTED_INPUTS['validation_visible']}/manifest.json": {
        "size_bytes": 14746,
        "sha256": "badec8773d4aa92b4e57b0d3a197d6aa671d765802c948fcb7472e1b6ef5d4a6",
    },
    EXPECTED_INPUTS["guidance_npz"]: {
        "size_bytes": 1046727,
        "sha256": "f3cf566af825bf00455271e960652e0ba31fe59beb38dcbd8b0693da793da307",
    },
    EXPECTED_INPUTS["guidance_manifest"]: {
        "size_bytes": 6551,
        "sha256": "538dac37cfbbe01df88e3e61f8b065b22f2d23e175a5a938fe2b73fa9dbf1177",
    },
    EXPECTED_INPUTS["normalized_laplacian"]: {
        "size_bytes": 243042,
        "sha256": "7039a896efdb16955322979cbd82a97dd15a318503e890f01ea5468c08d228ae",
    },
    EXPECTED_INPUTS["service_binding"]: {
        "size_bytes": 397,
        "sha256": "a5139ef5c6ff5347a24890443cf5cf00e489a731d975e74b842dcfd69191f398",
    },
}
BUNDLE_FILES = (CONFIG_REL, LAUNCHER_REL, *CODE_FILES)


class SubmissionError(RuntimeError):
    """The diagnostic is not eligible for submission."""


def verify_local_root() -> None:
    expected = LOCAL_ROOT.resolve()
    if Path.cwd().resolve() != expected:
        raise SubmissionError(f"cwd differs from canonical repository: {Path.cwd().resolve()}")
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=LOCAL_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        raise SubmissionError(f"git top-level check failed: {result.stderr.strip()}")
    if Path(result.stdout.strip()).resolve() != expected:
        raise SubmissionError("git top-level differs from canonical repository")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def local_contract() -> dict[str, object]:
    for relative in BUNDLE_FILES:
        if not (LOCAL_ROOT / relative).is_file():
            raise SubmissionError(f"missing local file: {relative.as_posix()}")
    config_bytes = (LOCAL_ROOT / CONFIG_REL).read_bytes()
    try:
        config = json.loads(config_bytes)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SubmissionError("diagnostic config is invalid JSON") from exc
    if config.get("schema") != "stage2_pems_l1_transformer_graph_restore_diagnostic_config_v1":
        raise SubmissionError("unexpected diagnostic config schema")
    if config.get("attempt_id") != ATTEMPT_ID:
        raise SubmissionError("diagnostic attempt identity differs")
    if config.get("snapshot_relative") != SNAPSHOT_REL.as_posix():
        raise SubmissionError("diagnostic snapshot identity differs")
    if config.get("remote_root") != REMOTE_ROOT or config.get("python") != REMOTE_PYTHON:
        raise SubmissionError("diagnostic remote runtime differs")
    if config.get("runtime") != EXPECTED_RUNTIME:
        raise SubmissionError("diagnostic Python runtime identity differs")
    if config.get("inputs") != EXPECTED_INPUTS:
        raise SubmissionError("diagnostic input paths differ")
    if config.get("output_directory") != EXPECTED_OUTPUT:
        raise SubmissionError("diagnostic output identity differs")
    if config.get("diagnostic_only") is not True or config.get("scientific_result") is not False:
        raise SubmissionError("diagnostic scientific authority differs")
    if config.get("eligible_for_scientific_evidence") is not False:
        raise SubmissionError("diagnostic evidence eligibility differs")
    if config.get("submission_status") != "NOT_SUBMITTED":
        raise SubmissionError("diagnostic config is not fresh")

    coordinate = config.get("coordinate")
    if coordinate != {
        "decoder_id": "train_only_graph_support",
        "model_seed": 0,
        "budget_selection": "first_formal_dual_grid_budget",
        "expected_k": 19,
        "device_index_under_slurm_isolation": 0,
    }:
        raise SubmissionError("diagnostic coordinate differs")
    restore = config.get("restore_comparison")
    if restore != {
        "float_dtype": "float32",
        "roundoff_multiplier": 64.0,
        "scaled_tolerance": 7.62939453125e-06,
        "scale_floor_original_units": 1.0,
        "state_dict_requirement": "exact_per_tensor_after_strict_load",
    }:
        raise SubmissionError("diagnostic restore comparison differs")
    slurm = config.get("slurm")
    if slurm != {
        "job_name": JOB_NAME,
        "conflicting_job_names": list(CONFLICTING_JOB_NAMES),
        "consumed_job_ids": list(CONSUMED_JOB_IDS),
        "partition": "gpu",
        "nodelist": "node007",
        "nodes": 1,
        "tasks": 1,
        "cpus_per_task": 12,
        "memory_gib": 32,
        "gpus_per_task": 1,
        "walltime": "06:00:00",
    }:
        raise SubmissionError("diagnostic Slurm contract differs")

    code = config.get("code")
    expected_code_files = tuple(path.as_posix() for path in CODE_FILES)
    if not isinstance(code, dict) or tuple(sorted(code.get("files", {}))) != expected_code_files:
        raise SubmissionError("diagnostic code closure differs")
    if code.get("entrypoint") != CODE_ENTRYPOINTS[1] or code.get("worker") != CODE_ENTRYPOINTS[0]:
        raise SubmissionError("diagnostic code entrypoints differ")
    code_hashes = code["files"]
    for relative in CODE_FILES:
        digest = sha256_bytes((LOCAL_ROOT / relative).read_bytes())
        if code_hashes.get(relative.as_posix()) != digest:
            raise SubmissionError(f"local code identity differs: {relative.as_posix()}")

    input_identities = config.get("input_identity_files")
    if input_identities != EXPECTED_INPUT_IDENTITY_FILES:
        raise SubmissionError("diagnostic input identity contract differs")
    for path, record in input_identities.items():
        if (
            not isinstance(path, str)
            or not path.startswith(REMOTE_ROOT + "/data/")
            or not isinstance(record, dict)
            or not re.fullmatch(r"[0-9a-f]{64}", str(record.get("sha256", "")))
            or type(record.get("size_bytes")) is not int
            or record["size_bytes"] <= 0
        ):
            raise SubmissionError("diagnostic input identity record is invalid")

    config_digest = sha256_bytes(config_bytes)
    launcher = (LOCAL_ROOT / LAUNCHER_REL).read_text(encoding="utf-8")
    required_launcher = (
        "#SBATCH --job-name=s2-pems-grestore-d1",
        "#SBATCH --nodelist=node007",
        "#SBATCH --cpus-per-task=12",
        "#SBATCH --mem=32G",
        "#SBATCH --gres=gpu:1",
        "#SBATCH --time=06:00:00",
        config_digest,
        SNAPSHOT_REL.as_posix(),
        EXPECTED_OUTPUT.rsplit("/", maxsplit=1)[-1],
        "stage2_transformer_graph_restore_diagnostic.py",
        "--device-index 0",
        "--run",
    )
    if any(fragment not in launcher for fragment in required_launcher):
        raise SubmissionError("diagnostic launcher differs from the fixed contract")
    if "#SBATCH --array" in launcher:
        raise SubmissionError("diagnostic launcher must be one non-array job")
    if re.search(r"^\s*(?:export\s+)?CUDA_VISIBLE_DEVICES=", launcher, re.MULTILINE):
        raise SubmissionError("diagnostic launcher must not override Slurm GPU visibility")

    files: dict[str, str] = {}
    deployment: list[dict[str, str]] = []
    for relative in BUNDLE_FILES:
        payload = (LOCAL_ROOT / relative).read_bytes()
        remote_relative = SNAPSHOT_REL / relative
        digest = sha256_bytes(payload)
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
        "config": config,
        "config_sha256": config_digest,
        "files": files,
        "deployment": deployment,
        "launcher": f"{REMOTE_ROOT}/{(SNAPSHOT_REL / LAUNCHER_REL).as_posix()}",
        "snapshot": f"{REMOTE_ROOT}/{SNAPSHOT_REL.as_posix()}",
        "output": EXPECTED_OUTPUT,
    }


REMOTE_AUDIT = r"""
import hashlib,json,pathlib,subprocess,sys
root=pathlib.Path(sys.argv[1]); config=json.loads(sys.argv[2]); expected=json.loads(sys.argv[3]); phase=sys.argv[4]
job_names=set(json.loads(sys.argv[5])); consumed_ids=set(json.loads(sys.argv[6])); errors=[]; observed={}
python=pathlib.Path(config['python'])
if not python.is_file(): errors.append('python_missing')
else:
    probe=subprocess.run([str(python),'-c','import io,json,torch; b=io.BytesIO(); torch.save({"x":torch.arange(2)},b); x=torch.load(io.BytesIO(b.getvalue()),map_location="cpu",weights_only=True); print(json.dumps({"torch":torch.__version__,"cuda":torch.version.cuda,"weights_only":bool(torch.equal(x["x"],torch.arange(2)))}))'],capture_output=True,text=True)
    try: runtime=json.loads(probe.stdout)
    except Exception: runtime={}
    observed['runtime']=runtime
    expected_runtime=config['runtime']
    if probe.returncode or runtime!=expected_runtime: errors.append('runtime_identity')
for name,value in config['inputs'].items():
    if not pathlib.Path(value).exists(): errors.append('input_missing:'+name)
for value,record in config['input_identity_files'].items():
    path=pathlib.Path(value)
    if not path.is_file(): errors.append('identity_file_missing:'+value); continue
    size=path.stat().st_size; digest=hashlib.sha256(path.read_bytes()).hexdigest(); observed[value]={'size_bytes':size,'sha256':digest}
    if size!=record['size_bytes'] or digest!=record['sha256']: errors.append('identity_file_changed:'+value)
output=pathlib.Path(config['output_directory']); existing_output=str(output) if output.exists() else None
snapshot=root/config['snapshot_relative']; snapshot_exists=snapshot.exists()
missing=[]; mismatched=[]; unexpected=[]
for rel,digest in expected.items():
    path=root/rel
    if not path.is_file(): missing.append(rel); continue
    actual=hashlib.sha256(path.read_bytes()).hexdigest(); observed[rel]=actual
    if actual!=digest: mismatched.append(rel)
if snapshot_exists:
    actual_files={path.relative_to(root).as_posix() for path in snapshot.rglob('*') if path.is_file()}
    unexpected=sorted(actual_files-set(expected))
queue=subprocess.run(['squeue','-h','-u','zhengliang01','-o','%A|%j|%T|%N|%R'],capture_output=True,text=True)
if queue.returncode: errors.append('squeue_failed')
queue_conflicts=[]
for line in queue.stdout.splitlines():
    fields=line.split('|')
    if len(fields)>1 and (fields[0].split('_',1)[0] in consumed_ids or fields[1] in job_names): queue_conflicts.append(line)
node=subprocess.run(['sinfo','-N','-h','-n','node007','-o','%N|%T|%C|%e|%m|%G'],capture_output=True,text=True)
node_lines=[line for line in node.stdout.splitlines() if line.strip()]
node_ok=(node.returncode==0 and len(node_lines)==1 and node_lines[0].split('|')[0]=='node007'
         and node_lines[0].split('|')[1].rstrip('*')=='idle' and 'gpu:4' in node_lines[0].split('|')[5])
intent=root/'.slurm_submit_intents/stage2_pems_l1_transformer'/(config['attempt_id']+'.json')
payload=dict(errors=errors,existing_output=existing_output,snapshot_exists=snapshot_exists,missing_bundle=missing,
             mismatched_bundle=mismatched,unexpected_bundle=unexpected,queue_conflicts=queue_conflicts,
             node_observation=node_lines,node_ok=node_ok,intent_exists=intent.exists(),observed=observed,phase=phase)
print(json.dumps(payload,sort_keys=True))
blocked=errors or existing_output or mismatched or unexpected or queue_conflicts or not node_ok or intent.exists()
if phase=='absent': blocked=blocked or snapshot_exists or len(missing)!=len(expected)
elif phase=='installed': blocked=blocked or not snapshot_exists or bool(missing)
else: blocked=True
if blocked: raise SystemExit(20)
"""


NODE007_AUDIT = r"""
import json,os,pathlib,subprocess
self_pid=os.getpid(); conflicts=[]
for entry in pathlib.Path('/proc').iterdir():
    if not entry.name.isdigit() or int(entry.name)==self_pid: continue
    try: cmd=(entry/'cmdline').read_bytes().replace(b'\0',b' ').decode('utf-8','replace')
    except OSError: continue
    if ('stage2_train_only_transformer_file_worker.py' in cmd or
        'stage2_transformer_graph_restore_diagnostic.py' in cmd): conflicts.append([int(entry.name),cmd])
binary='/cm/local/apps/cuda/libs/current/bin/nvidia-smi'
query=subprocess.run([binary,'--query-gpu=index,name,memory.total,memory.used,memory.free,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True)
rows=[]; gpu_ok=query.returncode==0
if gpu_ok:
    for line in query.stdout.splitlines():
        fields=[part.strip() for part in line.split(',')]
        if len(fields)!=6: gpu_ok=False; continue
        try: row=dict(index=int(fields[0]),name=fields[1],total_mib=int(fields[2]),used_mib=int(fields[3]),free_mib=int(fields[4]),util_percent=int(fields[5]))
        except ValueError: gpu_ok=False; continue
        rows.append(row)
    gpu_ok=(gpu_ok and len(rows)==4 and [row['index'] for row in rows]==[0,1,2,3]
            and all(row['used_mib']<=256 and row['free_mib']>=10000 and row['util_percent']<=5 for row in rows))
apps=subprocess.run([binary,'--query-compute-apps=pid,process_name,used_memory','--format=csv,noheader,nounits'],capture_output=True,text=True)
app_rows=[line for line in apps.stdout.splitlines() if line.strip() and 'No running' not in line]
load1=float(pathlib.Path('/proc/loadavg').read_text().split()[0]); mem={}
for line in pathlib.Path('/proc/meminfo').read_text().splitlines():
    key,value,*_=line.replace(':','').split(); mem[key]=int(value)
resource_ok=(os.cpu_count() is not None and os.cpu_count()>=12 and load1<=24.0 and mem.get('MemAvailable',0)>=40*1024*1024)
payload=dict(worker_conflicts=conflicts,gpus=rows,gpu_ok=gpu_ok,compute_apps=app_rows,load_1m=load1,
             logical_cpus=os.cpu_count(),mem_available_kib=mem.get('MemAvailable'),resource_ok=resource_ok)
print(json.dumps(payload,sort_keys=True))
if conflicts or not gpu_ok or app_rows or not resource_ok: raise SystemExit(20)
"""


PREPARE_BUNDLE_STAGE = r"""
import fcntl,json,os,pathlib,stat,sys
root=pathlib.Path(sys.argv[1]); snapshot_rel=pathlib.PurePosixPath(sys.argv[2]); expected=json.loads(sys.argv[3]); stage_name=sys.argv[4]
destination=root/snapshot_rel; prefix=snapshot_rel.as_posix().rstrip('/')+'/'
if snapshot_rel.is_absolute() or '..' in snapshot_rel.parts: raise SystemExit('invalid snapshot destination')
if '/' in stage_name or not stage_name.startswith('.stage2_graph_restore.') or not stage_name.endswith('.staging'):
    raise SystemExit('invalid staging identity')
if any(not rel.startswith(prefix) for rel in expected): raise SystemExit('bundle destination differs')
expected_inside={rel[len(prefix):]:digest for rel,digest in expected.items()}
for name,digest in expected_inside.items():
    member=pathlib.PurePosixPath(name)
    if member.is_absolute() or '..' in member.parts or not name or len(digest)!=64: raise SystemExit('invalid bundle member:'+name)
lock_dir=root/'.slurm_submit_locks'; lock_dir.mkdir(parents=True,exist_ok=True)
lock=open(lock_dir/'stage2_pems_l1_transformer.lock','a+b',buffering=0)
try: fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
except OSError: raise SystemExit('submission admission lock is held')
if destination.exists(): raise SystemExit('fresh diagnostic snapshot already exists')
destination.parent.mkdir(parents=True,exist_ok=True)
if destination.parent.is_symlink() or not destination.parent.is_dir(): raise SystemExit('snapshot parent is not a real directory')
stage=destination.parent/stage_name
stage.mkdir(mode=0o700)
directories=sorted({parent for name in expected_inside for parent in pathlib.PurePosixPath(name).parents if parent.as_posix()!='.'},key=lambda item:(len(item.parts),item.as_posix()))
for relative in directories: (stage/relative).mkdir(mode=0o700)
dfd=os.open(destination.parent,os.O_RDONLY)
try: os.fsync(dfd)
finally: os.close(dfd)
print(json.dumps(dict(state='STAGING_CREATED',staging=str(stage),file_count=len(expected_inside)),sort_keys=True))
"""


INSTALL_BUNDLE = r"""
import fcntl,hashlib,json,os,pathlib,stat,sys
root=pathlib.Path(sys.argv[1]); snapshot_rel=pathlib.PurePosixPath(sys.argv[2]); expected=json.loads(sys.argv[3]); stage_name=sys.argv[4]; launcher_inside=sys.argv[5]
destination=root/snapshot_rel; prefix=snapshot_rel.as_posix().rstrip('/')+'/'
if snapshot_rel.is_absolute() or '..' in snapshot_rel.parts: raise SystemExit('invalid snapshot destination')
if '/' in stage_name or not stage_name.startswith('.stage2_graph_restore.') or not stage_name.endswith('.staging'):
    raise SystemExit('invalid staging identity')
if any(not rel.startswith(prefix) for rel in expected): raise SystemExit('bundle destination differs')
expected_inside={rel[len(prefix):]:digest for rel,digest in expected.items()}; stage=destination.parent/stage_name
expected_modes={name:(0o755 if name==launcher_inside else 0o644) for name in expected_inside}
expected_dirs={parent.as_posix() for name in expected_inside for parent in pathlib.PurePosixPath(name).parents if parent.as_posix()!='.'}
lock_dir=root/'.slurm_submit_locks'; lock_dir.mkdir(parents=True,exist_ok=True)
lock=open(lock_dir/'stage2_pems_l1_transformer.lock','a+b',buffering=0)
try: fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
except OSError: raise SystemExit('submission admission lock is held')
if destination.exists(): raise SystemExit('fresh diagnostic snapshot already exists')
try: stage_mode=stage.lstat().st_mode
except FileNotFoundError: raise SystemExit('diagnostic staging directory is missing')
if stat.S_ISLNK(stage_mode) or not stat.S_ISDIR(stage_mode): raise SystemExit('diagnostic staging path is not a real directory')
actual_files=set(); actual_dirs=set()
for path in stage.rglob('*'):
    mode=path.lstat().st_mode; relative=path.relative_to(stage).as_posix()
    if stat.S_ISLNK(mode): raise SystemExit('staging inventory contains symlink:'+relative)
    if stat.S_ISREG(mode): actual_files.add(relative)
    elif stat.S_ISDIR(mode): actual_dirs.add(relative)
    else: raise SystemExit('staging inventory contains unsupported entry:'+relative)
if actual_files!=set(expected_inside) or actual_dirs!=expected_dirs: raise SystemExit('staging inventory differs')
for name,digest in expected_inside.items():
    path=stage/pathlib.PurePosixPath(name); mode=stat.S_IMODE(path.stat().st_mode)
    if mode!=expected_modes[name]: raise SystemExit('bundle member mode differs:'+name)
    if hashlib.sha256(path.read_bytes()).hexdigest()!=digest: raise SystemExit('bundle member digest differs:'+name)
    fd=os.open(path,os.O_RDONLY)
    try: os.fsync(fd)
    finally: os.close(fd)
for relative in sorted(expected_dirs,key=lambda value:(-len(pathlib.PurePosixPath(value).parts),value)):
    dfd=os.open(stage/pathlib.PurePosixPath(relative),os.O_RDONLY)
    try: os.fsync(dfd)
    finally: os.close(dfd)
sfd=os.open(stage,os.O_RDONLY)
try: os.fsync(sfd)
finally: os.close(sfd)
if destination.exists(): raise SystemExit('fresh diagnostic snapshot appeared during install')
os.rename(stage,destination)
dfd=os.open(destination.parent,os.O_RDONLY)
try: os.fsync(dfd)
finally: os.close(dfd)
print(json.dumps(dict(state='ATOMICALLY_INSTALLED',snapshot=str(destination),file_count=len(expected_inside)),sort_keys=True))
"""


ATOMIC_SUBMIT = r"""
import base64,fcntl,hashlib,json,os,pathlib,re,shlex,subprocess,sys,time
root=pathlib.Path(sys.argv[1]); config_path=pathlib.Path(sys.argv[2]); launcher=pathlib.Path(sys.argv[3])
expected_config=sys.argv[4]; expected_launcher=sys.argv[5]; expected_files=json.loads(sys.argv[6]); node_source=base64.b64decode(sys.argv[7]).decode()
config=json.loads(config_path.read_text()); lock_dir=root/'.slurm_submit_locks'; lock_dir.mkdir(parents=True,exist_ok=True)
lock=open(lock_dir/'stage2_pems_l1_transformer.lock','a+b',buffering=0)
try: fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
except OSError: raise SystemExit('submission admission lock is held')
if hashlib.sha256(config_path.read_bytes()).hexdigest()!=expected_config: raise SystemExit('config identity changed')
if hashlib.sha256(launcher.read_bytes()).hexdigest()!=expected_launcher: raise SystemExit('launcher identity changed')
for rel,digest in expected_files.items():
    path=root/rel
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest: raise SystemExit('snapshot identity changed:'+rel)
runtime_probe=subprocess.run([config['python'],'-c','import io,json,torch; b=io.BytesIO(); torch.save({"x":torch.arange(2)},b); x=torch.load(io.BytesIO(b.getvalue()),map_location="cpu",weights_only=True); print(json.dumps({"torch":torch.__version__,"cuda":torch.version.cuda,"weights_only":bool(torch.equal(x["x"],torch.arange(2)))}))'],capture_output=True,text=True)
try: runtime=json.loads(runtime_probe.stdout)
except Exception: runtime={}
if runtime_probe.returncode or runtime!=config['runtime']: raise SystemExit('runtime identity changed')
for value,record in config['input_identity_files'].items():
    path=pathlib.Path(value)
    if not path.is_file() or path.stat().st_size!=record['size_bytes'] or hashlib.sha256(path.read_bytes()).hexdigest()!=record['sha256']:
        raise SystemExit('input identity changed:'+value)
if any(not pathlib.Path(value).exists() for value in config['inputs'].values()): raise SystemExit('an input is missing')
if pathlib.Path(config['output_directory']).exists(): raise SystemExit('diagnostic output exists')
q=subprocess.run(['squeue','-h','-u','zhengliang01','-o','%A|%j|%T|%N|%R'],capture_output=True,text=True)
if q.returncode: raise SystemExit('queue query failed')
names=set(config['slurm']['conflicting_job_names']); consumed=set(config['slurm']['consumed_job_ids'])
for line in q.stdout.splitlines():
    fields=line.split('|')
    if len(fields)>1 and (fields[0].split('_',1)[0] in consumed or fields[1] in names): raise SystemExit('conflicting queue entry:'+line)
node=subprocess.run(['sinfo','-N','-h','-n','node007','-o','%N|%T|%G'],capture_output=True,text=True)
rows=[line for line in node.stdout.splitlines() if line.strip()]
if (node.returncode or len(rows)!=1 or rows[0].split('|')[0]!='node007' or rows[0].split('|')[1].rstrip('*')!='idle' or 'gpu:4' not in rows[0].split('|')[2]):
    raise SystemExit('node007 is not idle with four GPUs')
driver=('import base64;exec(compile(base64.b64decode('+repr(base64.b64encode(node_source.encode()))+"),'<node007-final-audit>','exec'))")
as_user=shlex.join(['runuser','-u','zhengliang01','--',sys.executable,'-c',driver])
node_reply=subprocess.run(['sudo','-n','/usr/bin/ssh','node007',as_user],capture_output=True,text=True)
if node_reply.returncode: raise SystemExit('node007 final audit failed:'+node_reply.stdout[-1000:]+node_reply.stderr[-1000:])
intent=root/'.slurm_submit_intents/stage2_pems_l1_transformer'/(config['attempt_id']+'.json'); intent.parent.mkdir(parents=True,exist_ok=True)
payload=dict(schema='stage2_pems_l1_transformer_submit_intent_v1',attempt_id=config['attempt_id'],job_name=config['slurm']['job_name'],
             config_sha256=expected_config,launcher_sha256=expected_launcher,created_at=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),automatic_retry_forbidden=True)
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


def verify_remote_audit_payload(payload: dict[str, object], *, phase: str) -> None:
    blockers = {
        "errors": payload.get("errors"),
        "existing_output": payload.get("existing_output"),
        "mismatched_bundle": payload.get("mismatched_bundle"),
        "unexpected_bundle": payload.get("unexpected_bundle"),
        "queue_conflicts": payload.get("queue_conflicts"),
    }
    active = {name: value for name, value in blockers.items() if value}
    if active:
        raise SubmissionError(f"remote preflight blockers: {active}")
    if payload.get("intent_exists"):
        raise SubmissionError("diagnostic submit intent already exists")
    if payload.get("node_ok") is not True:
        raise SubmissionError("node007 is not idle with four GPUs")
    if phase == "absent":
        if payload.get("snapshot_exists"):
            raise SubmissionError("fresh diagnostic snapshot already exists")
    elif phase == "installed":
        if not payload.get("snapshot_exists") or payload.get("missing_bundle"):
            raise SubmissionError("installed diagnostic snapshot is incomplete")
    else:
        raise SubmissionError(f"unsupported audit phase: {phase}")


def run_audit(
    session: direct.Session, contract: dict[str, object], *, phase: str
) -> dict[str, object]:
    reply = session.login(
        direct.python_command(
            REMOTE_AUDIT,
            REMOTE_ROOT,
            json.dumps(contract["config"], sort_keys=True),
            json.dumps(contract["files"], sort_keys=True),
            phase,
            json.dumps(CONFLICTING_JOB_NAMES),
            json.dumps(CONSUMED_JOB_IDS),
            environment={"PYTHONDONTWRITEBYTECODE": "1"},
        )
    )
    try:
        payload = json.loads(reply.stdout)
    except json.JSONDecodeError as exc:
        raise SubmissionError(f"invalid remote audit JSON: {reply.stdout!r}") from exc
    verify_remote_audit_payload(payload, phase=phase)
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


def remote_sha256(session: direct.Session, path: str) -> str:
    reply = session.login(
        "sha256sum -- " + shlex.quote(path),
        timeout=120,
    ).require(f"remote SHA256 {path}")
    digest = reply.stdout.strip().split(maxsplit=1)[0].lower()
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise SubmissionError(f"invalid remote SHA256 output for {path}: {reply.stdout!r}")
    return digest


def _parse_install_reply(reply: direct.Result, *, expected_state: str) -> dict[str, object]:
    reply.require(expected_state.lower().replace("_", " "))
    try:
        payload = json.loads(reply.stdout)
    except json.JSONDecodeError as exc:
        raise SubmissionError(f"invalid bundle-install response: {reply.stdout!r}") from exc
    if payload.get("state") != expected_state:
        raise SubmissionError(f"unexpected bundle-install response: {payload!r}")
    return payload


def install_bundle(session: direct.Session, contract: dict[str, object]) -> dict[str, object]:
    stage_name = f".stage2_graph_restore.{ATTEMPT_ID}.{secrets.token_hex(12)}.staging"
    stage_path = posixpath.join(
        REMOTE_ROOT,
        SNAPSHOT_REL.parent.as_posix(),
        stage_name,
    )
    prepare = session.login(
        direct.python_command(
            PREPARE_BUNDLE_STAGE,
            REMOTE_ROOT,
            SNAPSHOT_REL.as_posix(),
            json.dumps(contract["files"], sort_keys=True),
            stage_name,
            environment={"PYTHONDONTWRITEBYTECODE": "1"},
        ),
        timeout=180,
    )
    prepared = _parse_install_reply(prepare, expected_state="STAGING_CREATED")
    if prepared.get("staging") != stage_path or prepared.get("file_count") != len(BUNDLE_FILES):
        raise SubmissionError(f"unexpected staging response: {prepared!r}")

    sftp = session.sftp()
    try:
        for relative in BUNDLE_FILES:
            local_path = LOCAL_ROOT / relative
            target = posixpath.join(stage_path, relative.as_posix())
            expected_digest = str(contract["files"][(SNAPSHOT_REL / relative).as_posix()])
            expected_mode = 0o755 if relative == LAUNCHER_REL else 0o644
            temporary = target + f".{secrets.token_hex(12)}.upload"
            try:
                stream = sftp.open(temporary, mode="wx", bufsize=1024 * 1024)
                try:
                    with local_path.open("rb") as source:
                        while chunk := source.read(1024 * 1024):
                            stream.write(chunk)
                    stream.flush()
                finally:
                    stream.close()
                sftp.chmod(temporary, expected_mode)
            except OSError as exc:
                raise SubmissionError(f"exclusive SFTP upload failed: {temporary}: {exc}") from exc
            if remote_sha256(session, temporary) != expected_digest:
                raise SubmissionError(f"temporary upload hash mismatch: {relative.as_posix()}")
            try:
                sftp.lstat(target)
            except OSError:
                pass
            else:
                raise SubmissionError(f"fresh staging target already exists: {target}")
            try:
                sftp.rename(temporary, target)
                sftp.chmod(target, expected_mode)
                attributes = sftp.lstat(target)
            except OSError as exc:
                raise SubmissionError(
                    f"SFTP publication inside staging failed: {target}: {exc}"
                ) from exc
            if (
                not stat.S_ISREG(attributes.st_mode)
                or stat.S_IMODE(attributes.st_mode) != expected_mode
            ):
                raise SubmissionError(f"staged member mode differs: {relative.as_posix()}")
            if remote_sha256(session, target) != expected_digest:
                raise SubmissionError(f"staged member hash mismatch: {relative.as_posix()}")
    finally:
        sftp.close()

    publish = session.login(
        direct.python_command(
            INSTALL_BUNDLE,
            REMOTE_ROOT,
            SNAPSHOT_REL.as_posix(),
            json.dumps(contract["files"], sort_keys=True),
            stage_name,
            LAUNCHER_REL.as_posix(),
            environment={"PYTHONDONTWRITEBYTECODE": "1"},
        ),
        timeout=180,
    )
    installed = _parse_install_reply(publish, expected_state="ATOMICALLY_INSTALLED")
    if installed.get("snapshot") != str(contract["snapshot"]) or installed.get("file_count") != len(
        BUNDLE_FILES
    ):
        raise SubmissionError(f"unexpected bundle-install response: {installed!r}")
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
            audit = run_audit(session, contract, phase="absent")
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
            audit = run_audit(session, contract, phase="installed")
            admission = test_admission(session, contract, installed=True)
            config_remote = f"{REMOTE_ROOT}/{(SNAPSHOT_REL / CONFIG_REL).as_posix()}"
            launcher_remote = str(contract["launcher"])
            launcher_digest = str(contract["files"][(SNAPSHOT_REL / LAUNCHER_REL).as_posix()])
            submit_attempted = True
            reply = session.login(
                direct.python_command(
                    ATOMIC_SUBMIT,
                    REMOTE_ROOT,
                    config_remote,
                    launcher_remote,
                    str(contract["config_sha256"]),
                    launcher_digest,
                    json.dumps(contract["files"], sort_keys=True),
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
                    "reconcile": "squeue -h -u zhengliang01 -o '%A|%j|%T|%N|%R'",
                },
                sort_keys=True,
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
