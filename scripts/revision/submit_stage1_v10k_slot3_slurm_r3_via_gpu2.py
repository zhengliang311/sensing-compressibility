"""Preflight and explicitly submit the scheduler-managed slot-3 r3 recovery.

The default mode is read-only: it verifies local identities, remote scientific
inputs, absence of the fresh prefix, the fixed r2 terminal lineage, the V10k
queue/lock, and Slurm admission with ``sbatch --test-only``.  Only ``--submit``
installs the four execution files without replacement, creates a durable submit intent,
and calls ``sbatch`` once.  Any non-parseable outcome after that call is
UNKNOWN_SUBMITTED and is never retried automatically.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import shlex
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import dispatch_stage1_v10k_direct_via_gpu2_r2 as direct
import stage1_v10k_parallel_runner_v3 as v3

LOCAL_ROOT = Path(__file__).resolve().parents[2]
REMOTE_ROOT = direct.REMOTE_ROOT
PREFIX = "all4_w10_09750000_09875000_recert_r3"
PARENT_RUN_ID = "slot3_09750000_09875000_r2_20260919T123351Z"
RUN_ID_PREFIX = "slot3_09750000_09875000_r3_slurm_"
JOB_NAME = "s1-v10k-serial"
SNAPSHOT_REL = Path("code_snapshots/stage1_v10k_slurm_r3_20260920")
SNAPSHOT_ID = SNAPSHOT_REL.name
RUNNER_REL = Path("scripts/revision/stage1_v10k_slurm_runner_v1.py")
LAUNCHER_REL = Path("scripts/revision/launch_stage1_v10k_slot3_slurm_r3.sh")
HELPER_REL = Path("scripts/revision/stage1_v10k_parallel_runner_v3.py")
SOLVER_REL = Path("scripts/revision/stage1_slepc_spectrum_slice.py")
EXECUTION_FILES = (RUNNER_REL, HELPER_REL, SOLVER_REL, LAUNCHER_REL)
SNAPSHOT_FILES = {relative: SNAPSHOT_REL / relative for relative in EXECUTION_FILES}
JOB_ID = re.compile(r"^(?P<job>[1-9][0-9]*)(?:;[A-Za-z0-9_.-]+)?$")


class SubmissionError(RuntimeError):
    """Raised before a submit intent when the recovery is ineligible."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def local_contract() -> dict[str, object]:
    files = {}
    for relative in EXECUTION_FILES:
        path = LOCAL_ROOT / relative
        if not path.is_file():
            raise SubmissionError(f"missing local file: {path}")
        files[SNAPSHOT_FILES[relative].as_posix()] = sha256_bytes(path.read_bytes())
    if files[SNAPSHOT_FILES[RUNNER_REL].as_posix()] not in (
        LOCAL_ROOT / LAUNCHER_REL
    ).read_text(
        encoding="utf-8"
    ):
        raise SubmissionError("launcher does not pin the current Slurm runner")
    if files[SNAPSHOT_FILES[SOLVER_REL].as_posix()] != v3.EXPECTED_SOLVER_SHA256:
        raise SubmissionError("local scientific solver differs from reviewed identity")
    deployment = [
        {
            "source": relative.as_posix(),
            "destination": f"{REMOTE_ROOT}/{SNAPSHOT_FILES[relative].as_posix()}",
            "sha256": files[SNAPSHOT_FILES[relative].as_posix()],
        }
        for relative in EXECUTION_FILES
    ]
    return {
        "prefix": PREFIX,
        "parent_run_id": PARENT_RUN_ID,
        "job_name": JOB_NAME,
        "snapshot_id": SNAPSHOT_ID,
        "code_snapshot": SNAPSHOT_REL.as_posix(),
        "code_root": f"{REMOTE_ROOT}/{SNAPSHOT_REL.as_posix()}",
        "partition": "cpu",
        "nodes": 1,
        "tasks": 1,
        "allocated_logical_cpus": 24,
        "scientific_physical_cores": 12,
        "memory_gib": 64,
        "time": "1-00:00:00",
        "heartbeat_seconds": 300,
        "watchdog_seconds": 82800,
        "tol": 1e-9,
        "residual_gate": 1e-7,
        "files": files,
        "deployment": deployment,
    }


REMOTE_PREFLIGHT = r"""
import fcntl, hashlib, json, os, pathlib, re, subprocess, sys
root=pathlib.Path(sys.argv[1]); prefix=sys.argv[2]; parent_run=sys.argv[3]
expected=json.loads(sys.argv[4]); require_bundle=sys.argv[5]=='1'
result=root/'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2'
targets=[result/(prefix+'.json'),result/(prefix+'.npz'),result/(prefix+'.time.txt'),
         root/'.slurm_claims/stage1_v10k'/prefix,
         root/'.slurm_submit_intents/stage1_v10k'/(prefix+'.json')]
existing=[str(p) for p in targets if p.exists()]
parent_path=root/'.direct_runs/stage1_v10k'/parent_run/'exit.json'
parent=json.loads(parent_path.read_text())
parent_prefix=result/'all4_w10_09750000_09875000_recert_r2'
parent_outputs=[parent_prefix.with_suffix('.json'),parent_prefix.with_suffix('.npz'),
                pathlib.Path(str(parent_prefix)+'.time.txt'),parent_path.parent/'published.json']
parent_ok=(parent.get('run_id')==parent_run and parent.get('status')=='terminated'
           and parent.get('exit_code')==90 and parent.get('solver_returncode')==-15
           and str(parent.get('reason','')).startswith('scheduler_conflict:')
           and not any(p.exists() for p in parent_outputs))
observed={}; missing=[]; mismatched=[]
for rel,digest in expected.items():
    p=root/rel
    if not p.is_file(): missing.append(rel); continue
    h=hashlib.sha256(p.read_bytes()).hexdigest(); observed[rel]=h
    if h!=digest: mismatched.append(rel)
q=subprocess.run(['squeue','-h','-u','zhengliang01','-o','%A|%j|%T|%N|%R'],
                 capture_output=True,text=True)
if q.returncode: raise RuntimeError('squeue failed: '+q.stderr)
pattern=re.compile(r'(?:slepc|v10k|s1.*slice|stage1.*slice)',re.I)
conflicts=[line for line in q.stdout.splitlines() if pattern.search(line.split('|')[1])]
lock_path=root/'.direct_locks/stage1_v10k.lock'; lock_available=False
if lock_path.is_file():
    lock=open(lock_path,'r+b',buffering=0)
    try: fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    except OSError: pass
    else:
        lock_available=True; fcntl.flock(lock.fileno(),fcntl.LOCK_UN)
    lock.close()
payload=dict(existing=existing,parent_ok=parent_ok,missing=missing,mismatched=mismatched,
             observed=observed,queue_conflicts=conflicts,global_lock_available=lock_available,
             require_bundle=require_bundle)
print(json.dumps(payload,sort_keys=True))
if existing or not parent_ok or mismatched or conflicts or not lock_available:
    raise SystemExit(20)
if require_bundle and missing: raise SystemExit(21)
"""


INSTALL_FILE = r"""
import base64, hashlib, json, os, pathlib, sys, time
root=pathlib.Path(sys.argv[1]); rel=sys.argv[2]; expected=sys.argv[3]
data=base64.b64decode(sys.argv[4]); mode=int(sys.argv[5],8); target=root/rel
if hashlib.sha256(data).hexdigest()!=expected: raise RuntimeError('transport digest mismatch')
target.parent.mkdir(parents=True,exist_ok=True)
if target.exists():
    actual=hashlib.sha256(target.read_bytes()).hexdigest()
    if actual!=expected: raise RuntimeError('existing remote file differs: '+str(target))
    print(json.dumps(dict(state='REUSED',path=str(target),sha256=actual))); raise SystemExit
temp=target.with_name('.'+target.name+'.install.'+str(os.getpid())+'.'+str(time.time_ns()))
fd=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,mode)
try:
    with os.fdopen(fd,'wb') as stream: stream.write(data); stream.flush(); os.fsync(stream.fileno())
    os.link(temp,target); os.chmod(target,mode)
    dfd=os.open(target.parent,os.O_RDONLY); os.fsync(dfd); os.close(dfd)
finally:
    try: temp.unlink()
    except OSError: pass
print(json.dumps(dict(state='INSTALLED',path=str(target),sha256=expected)))
"""


CREATE_INTENT = r"""
import json, os, pathlib, sys
root=pathlib.Path(sys.argv[1]); payload=json.loads(sys.argv[2])
path=root/'.slurm_submit_intents/stage1_v10k'/(payload['prefix']+'.json')
path.parent.mkdir(parents=True,exist_ok=True)
fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o440)
with os.fdopen(fd,'w') as stream:
    json.dump(payload,stream,indent=2,sort_keys=True)
    stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
dfd=os.open(path.parent,os.O_RDONLY); os.fsync(dfd); os.close(dfd)
print(json.dumps(dict(state='SUBMIT_INTENT_CREATED',path=str(path))))
"""


def run_preflight(
    session: direct.Session,
    contract: dict[str, object],
    *,
    require_bundle: bool,
) -> dict[str, object]:
    result = session.login(
        direct.python_command(
            REMOTE_PREFLIGHT,
            REMOTE_ROOT,
            PREFIX,
            PARENT_RUN_ID,
            json.dumps(contract["files"], sort_keys=True),
            "1" if require_bundle else "0",
            environment={"PYTHONDONTWRITEBYTECODE": "1"},
        )
    )
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise SubmissionError(f"remote preflight returned invalid JSON: {result.stdout!r}") from exc
    if result.returncode:
        raise SubmissionError(f"remote preflight blocked rc={result.returncode}: {payload}")
    if require_bundle:
        installed_launcher = (
            f"{REMOTE_ROOT}/{SNAPSHOT_FILES[LAUNCHER_REL].as_posix()}"
        )
        command = "sbatch --test-only " + shlex.quote(installed_launcher)
        test_source = "installed_snapshot"
        bundle_state = "REMOTE_SNAPSHOT_READY"
    else:
        launcher = (LOCAL_ROOT / LAUNCHER_REL).read_bytes()
        encoded = base64.b64encode(launcher).decode("ascii")
        command = (
            f"printf %s {shlex.quote(encoded)} | base64 -d | "
            "sbatch --test-only"
        )
        test_source = "local_candidate"
        bundle_state = "INSTALL_REQUIRED" if payload["missing"] else "REMOTE_SNAPSHOT_READY"
    admission = session.login(command)
    if admission.returncode:
        raise SubmissionError(
            f"sbatch --test-only failed rc={admission.returncode}: "
            f"{admission.stdout!r} {admission.stderr!r}"
        )
    payload["sbatch_test_only"] = admission.stdout.strip()
    payload["test_source"] = test_source
    payload["bundle_state"] = bundle_state
    return payload


def install_bundle(session: direct.Session, contract: dict[str, object]) -> list[dict]:
    installed = []
    for local_relative in EXECUTION_FILES:
        remote_relative = SNAPSHOT_FILES[local_relative]
        mode = 0o755 if local_relative == LAUNCHER_REL else 0o644
        data = (LOCAL_ROOT / local_relative).read_bytes()
        digest = str(contract["files"][remote_relative.as_posix()])
        reply = session.login(
            direct.python_command(
                INSTALL_FILE,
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


def parse_job_id(text: str) -> str:
    match = JOB_ID.fullmatch(text.strip())
    if not match:
        raise ValueError(f"unparseable sbatch --parsable output: {text!r}")
    return match.group("job")


def submit_command(run_id: str) -> str:
    launcher = f"{REMOTE_ROOT}/{SNAPSHOT_FILES[LAUNCHER_REL].as_posix()}"
    output = f"{REMOTE_ROOT}/logs/{run_id}_%j.out"
    error = f"{REMOTE_ROOT}/logs/{run_id}_%j.err"
    return shlex.join(
        [
            "sbatch",
            "--parsable",
            f"--comment={run_id}",
            f"--export=ALL,S1_V10K_RUN_ID={run_id}",
            f"--output={output}",
            f"--error={error}",
            launcher,
        ]
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--submit", action="store_true")
    args = parser.parse_args(argv)
    contract = local_contract()
    intent_created = False
    intent_attempted = False
    sbatch_called = False
    run_id = RUN_ID_PREFIX + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    try:
        with direct.Session() as session:
            preflight = run_preflight(session, contract, require_bundle=False)
            if not args.submit:
                print(
                    json.dumps(
                        {
                            "state": "PREFLIGHT_OK",
                            "write_performed": False,
                            "contract": contract,
                            "remote": preflight,
                        },
                        sort_keys=True,
                    )
                )
                return 0
            installed = install_bundle(session, contract)
            preflight = run_preflight(session, contract, require_bundle=True)
            intent = {
                "state": "SUBMIT_INTENT",
                "prefix": PREFIX,
                "run_id": run_id,
                "job_name": JOB_NAME,
                "snapshot_id": contract["snapshot_id"],
                "code_root": contract["code_root"],
                "deployment": contract["deployment"],
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "contract": contract,
                "automatic_retry_forbidden": True,
            }
            intent_attempted = True
            session.login(
                direct.python_command(
                    CREATE_INTENT,
                    REMOTE_ROOT,
                    json.dumps(intent, sort_keys=True),
                    environment={"PYTHONDONTWRITEBYTECODE": "1"},
                )
            ).require("create submit intent")
            intent_created = True
            sbatch_called = True
            reply = session.login(submit_command(run_id))
            if reply.returncode:
                raise RuntimeError(
                    f"sbatch outcome rc={reply.returncode}: {reply.stdout!r} {reply.stderr!r}"
                )
            job_id = parse_job_id(reply.stdout)
            print(
                json.dumps(
                    {
                        "state": "SUBMITTED",
                        "job_id": job_id,
                        "run_id": run_id,
                        "prefix": PREFIX,
                        "installed": installed,
                        "preflight": preflight,
                        "automatic_retry_forbidden": True,
                    },
                    sort_keys=True,
                )
            )
            return 0
    except Exception as exc:
        state = "UNKNOWN_SUBMITTED" if sbatch_called else "BLOCKED"
        print(
            json.dumps(
                {
                    "state": state,
                    "error": str(exc),
                    "prefix": PREFIX,
                    "run_id": run_id,
                    "submit_intent_created": intent_created,
                    "sbatch_called": sbatch_called,
                    "submit_intent_attempted": intent_attempted,
                    "automatic_retry_forbidden": intent_attempted,
                    "reconcile": (
                        f"squeue -h -u zhengliang01 -n {JOB_NAME} -o '%A|%j|%k|%T|%N|%R'"
                    ),
                },
                sort_keys=True,
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
