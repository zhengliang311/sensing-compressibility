"""Preflight and explicitly submit the node-isolated slot-3 r5 child."""

from __future__ import annotations

import argparse
import base64
import json
import shlex
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import stage1_v10k_slurm_runner_r5 as r5
import submit_stage1_v10k_slot3_slurm_r3_via_gpu2 as base

LOCAL_ROOT = Path(__file__).resolve().parents[2]
REMOTE_ROOT = base.REMOTE_ROOT
PREFIX = r5.PREFIX
PARENT_PREFIX = r5.PARENT_PREFIX
PARENT_RUN_ID = r5.PARENT_RUN_ID
RUN_ID_PREFIX = r5.RUN_ID_PREFIX
JOB_NAME = "s1-v10k-p0975"
ELIGIBLE_NODES = tuple(f"node{i:03d}" for i in range(1, 7))
SNAPSHOT_REL = Path("code_snapshots/stage1_v10k_slurm_r5_20260923")
SNAPSHOT_ID = SNAPSHOT_REL.name
WRAPPER_REL = Path("scripts/revision/stage1_v10k_slurm_runner_r5.py")
ENGINE_REL = Path("scripts/revision/stage1_v10k_slurm_runner_v1.py")
HELPER_REL = Path("scripts/revision/stage1_v10k_parallel_runner_v3.py")
SOLVER_REL = Path("scripts/revision/stage1_slepc_spectrum_slice.py")
LAUNCHER_REL = Path("scripts/revision/launch_stage1_v10k_slot3_slurm_r5.sh")
EXECUTION_FILES = (WRAPPER_REL, ENGINE_REL, HELPER_REL, SOLVER_REL, LAUNCHER_REL)
SNAPSHOT_FILES = {relative: SNAPSHOT_REL / relative for relative in EXECUTION_FILES}


class SubmissionError(RuntimeError):
    """Raised before a submit intent when the fresh child is ineligible."""


def local_contract(requested_node: str) -> dict[str, object]:
    if requested_node not in ELIGIBLE_NODES:
        raise SubmissionError(f"ineligible CPU node: {requested_node}")
    files: dict[str, str] = {}
    for relative in EXECUTION_FILES:
        path = LOCAL_ROOT / relative
        if not path.is_file():
            raise SubmissionError(f"missing local file: {path}")
        files[SNAPSHOT_FILES[relative].as_posix()] = base.sha256_bytes(path.read_bytes())
    launcher = (LOCAL_ROOT / LAUNCHER_REL).read_text(encoding="utf-8")
    pinned = {
        WRAPPER_REL: "WRAPPER_SHA256",
        ENGINE_REL: "ENGINE_SHA256",
        HELPER_REL: "HELPER_SHA256",
        SOLVER_REL: "SOLVER_SHA256",
    }
    for relative, label in pinned.items():
        digest = files[SNAPSHOT_FILES[relative].as_posix()]
        if f"readonly {label}={digest}" not in launcher:
            raise SubmissionError(f"launcher does not pin {relative}")
    if f"#SBATCH --job-name={JOB_NAME}" not in launcher:
        raise SubmissionError("launcher job family differs from submitter")
    if "#SBATCH --dependency=singleton" not in launcher:
        raise SubmissionError("launcher does not serialize its own dependency family")
    if files[SNAPSHOT_FILES[SOLVER_REL].as_posix()] != r5.engine.v3.EXPECTED_SOLVER_SHA256:
        raise SubmissionError("scientific solver differs from reviewed identity")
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
        "interval": [r5.LOWER, r5.UPPER],
        "parent_prefix": PARENT_PREFIX,
        "parent_run_id": PARENT_RUN_ID,
        "parent_slurm_job_id": r5.PARENT_SLURM_JOB_ID,
        "parent_interval": r5.PARENT_INTERVAL,
        "job_name": JOB_NAME,
        "requested_node": requested_node,
        "snapshot_id": SNAPSHOT_ID,
        "code_snapshot": SNAPSHOT_REL.as_posix(),
        "code_root": f"{REMOTE_ROOT}/{SNAPSHOT_REL.as_posix()}",
        "partition": "cpu",
        "nodes": 1,
        "tasks": 1,
        "allocated_logical_cpus": 24,
        "scientific_physical_cores": 12,
        "memory_gib": 64,
        "minimum_live_available_memory_mib": 98304,
        "maximum_live_load_1m": 18.0,
        "time": "1-00:00:00",
        "heartbeat_seconds": 300,
        "watchdog_seconds": 82800,
        "tol": 1e-9,
        "residual_gate": 1e-7,
        "same_family_singleton": True,
        "cross_family_parallel_allowed": True,
        "files": files,
        "deployment": deployment,
        "parent_evidence_sha256": r5.PARENT_EVIDENCE_HASHES,
    }


REMOTE_PREFLIGHT = r"""
import fcntl, hashlib, json, math, pathlib, subprocess, sys
import numpy as np
root=pathlib.Path(sys.argv[1]); prefix=sys.argv[2]; parent_prefix=sys.argv[3]
parent_run=sys.argv[4]; expected=json.loads(sys.argv[5]); evidence_hashes=json.loads(sys.argv[6])
require_bundle=sys.argv[7]=='1'; parent_job=sys.argv[8]
parent_interval=[float(x) for x in json.loads(sys.argv[9])]
child_interval=[float(x) for x in json.loads(sys.argv[10])]
expected_bad=int(sys.argv[11]); job_name=sys.argv[12]; requested_node=sys.argv[13]
result=root/'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2'
targets=[result/(prefix+'.json'),result/(prefix+'.npz'),result/(prefix+'.time.txt'),
         root/'.slurm_claims/stage1_v10k'/prefix,
         root/'.slurm_submit_intents/stage1_v10k'/(prefix+'.json')]
existing=[str(p) for p in targets if p.exists()]
run_dir=root/'.slurm_runs/stage1_v10k'/parent_run
staging=run_dir/'staging'/parent_prefix
evidence={'exit.json':run_dir/'exit.json','staging.json':staging.with_suffix('.json'),
          'staging.npz':staging.with_suffix('.npz'),
          'staging.time':pathlib.Path(str(staging)+'.time.txt')}
parent_ok=True; parent_errors=[]
for name,path in evidence.items():
    if not path.is_file() or path.stat().st_size<=0:
        parent_ok=False; parent_errors.append('missing:'+str(path)); continue
    actual=hashlib.sha256(path.read_bytes()).hexdigest()
    if actual!=evidence_hashes[name]:
        parent_ok=False; parent_errors.append('hash:'+name+':'+actual)
if parent_ok:
    terminal=json.loads(evidence['exit.json'].read_text())
    metadata=json.loads(evidence['staging.json'].read_text())
    exact={'run_id':parent_run,'slurm_job_id':parent_job,'prefix':parent_prefix,
           'status':'solver_failed','reason':'solver_returncode_1',
           'exit_code':1,'solver_returncode':1}
    for key,value in exact.items():
        if terminal.get(key)!=value: parent_ok=False; parent_errors.append('terminal:'+key)
    if [float(x) for x in terminal.get('interval',[])]!=parent_interval:
        parent_ok=False; parent_errors.append('terminal:interval')
    recorded=float(metadata.get('relative_residual_max',math.nan))
    if (metadata.get('status')!='quality_gate_failed'
        or [float(x) for x in metadata.get('interval',[])]!=parent_interval
        or float(metadata.get('max_relative_residual_allowed',math.nan))!=1e-7
        or not math.isfinite(recorded) or recorded<=1e-7):
        parent_ok=False; parent_errors.append('staging:quality_gate')
    with np.load(evidence['staging.npz'],allow_pickle=False) as arrays:
        residual=np.asarray(arrays['relative_residual'],dtype=float)
        eigenvalues=np.asarray(arrays['eigenvalues'],dtype=float)
    bad=residual>1e-7
    if (not residual.size or residual.shape!=eigenvalues.shape
        or not np.all(np.isfinite(residual)) or not np.all(np.isfinite(eigenvalues))
        or not math.isclose(float(np.max(residual)),recorded,rel_tol=1e-12,abs_tol=1e-15)
        or int(np.count_nonzero(bad))!=expected_bad
        or not np.all((eigenvalues[bad]>=child_interval[0])
                      & (eigenvalues[bad]<child_interval[1]))):
        parent_ok=False; parent_errors.append('staging:residual_localization')
parent_canonical=result/parent_prefix
forbidden=[parent_canonical.with_suffix('.json'),parent_canonical.with_suffix('.npz'),
           pathlib.Path(str(parent_canonical)+'.time.txt'),run_dir/'published.json',
           root/'.slurm_claims/stage1_v10k'/parent_prefix/'complete.json']
if any(p.exists() for p in forbidden): parent_ok=False; parent_errors.append('parent:published')
required=[root/'.slurm_claims/stage1_v10k'/parent_prefix/'claim.json',
          root/'.slurm_submit_intents/stage1_v10k'/(parent_prefix+'.json')]
if any(not p.is_file() for p in required):
    parent_ok=False; parent_errors.append('parent:not_consumed')
observed={}; missing=[]; mismatched=[]
for rel,digest in expected.items():
    p=root/rel
    if not p.is_file(): missing.append(rel); continue
    h=hashlib.sha256(p.read_bytes()).hexdigest(); observed[rel]=h
    if h!=digest: mismatched.append(rel)
q=subprocess.run(['squeue','-h','-u','zhengliang01','-o','%A|%j|%k|%T|%N|%R'],
                 capture_output=True,text=True)
if q.returncode: raise RuntimeError('squeue failed: '+q.stderr)
same_family=[]
for line in q.stdout.splitlines():
    fields=line.split('|')
    if len(fields)>=2 and fields[1]==job_name: same_family.append(line)
node_query=subprocess.run(['sinfo','-N','-h','-n',requested_node,
                           '-o','%N|%T|%O|%e|%m|%c'],capture_output=True,text=True)
if node_query.returncode: raise RuntimeError('sinfo failed: '+node_query.stderr)
node_lines=[line for line in node_query.stdout.splitlines() if line.strip()]
node_ok=False; node_observation=node_lines
if len(node_lines)==1:
    fields=node_lines[0].split('|')
    if len(fields)==6:
        name,state,load_text,free_text,total_text,cpu_text=fields
        try: load=float(load_text); free=int(free_text); total=int(total_text); cpus=int(cpu_text)
        except ValueError: pass
        else:
            node_ok=(name==requested_node and state.rstrip('*')=='idle' and load<=18.0
                     and free>=98304 and total>=65536 and cpus>=24)
def can_lock(path,operation):
    if not path.is_file(): return False
    stream=open(path,'r+b',buffering=0)
    try:
        fcntl.flock(stream.fileno(),operation|fcntl.LOCK_NB)
    except OSError:
        stream.close(); return False
    fcntl.flock(stream.fileno(),fcntl.LOCK_UN); stream.close(); return True
legacy_shared_available=can_lock(root/'.direct_locks/stage1_v10k.lock',fcntl.LOCK_SH)
node_lock_available=can_lock(root/'.direct_locks/resources'/(requested_node+'.v10k.lock'),fcntl.LOCK_EX)
payload=dict(existing=existing,parent_ok=parent_ok,parent_errors=parent_errors,
             missing=missing,mismatched=mismatched,observed=observed,
             same_family_queue=same_family,requested_node=requested_node,
             node_observation=node_observation,node_ok=node_ok,
             legacy_shared_guard_available=legacy_shared_available,
             node_lock_available=node_lock_available,require_bundle=require_bundle)
print(json.dumps(payload,sort_keys=True))
if (existing or not parent_ok or mismatched or same_family or not node_ok
    or not legacy_shared_available or not node_lock_available):
    raise SystemExit(20)
if require_bundle and missing: raise SystemExit(21)
"""


def run_preflight(
    session: base.direct.Session,
    contract: dict[str, object],
    *,
    require_bundle: bool,
) -> dict[str, object]:
    result = session.login(
        base.direct.python_command(
            REMOTE_PREFLIGHT,
            REMOTE_ROOT,
            PREFIX,
            PARENT_PREFIX,
            PARENT_RUN_ID,
            json.dumps(contract["files"], sort_keys=True),
            json.dumps(r5.PARENT_EVIDENCE_HASHES, sort_keys=True),
            "1" if require_bundle else "0",
            r5.PARENT_SLURM_JOB_ID,
            json.dumps(r5.PARENT_INTERVAL),
            json.dumps([r5.LOWER, r5.UPPER]),
            str(r5.EXPECTED_EXCEEDANCE_COUNT),
            JOB_NAME,
            str(contract["requested_node"]),
            environment={"PYTHONDONTWRITEBYTECODE": "1"},
        )
    )
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise SubmissionError(
            f"remote preflight returned invalid JSON: {result.stdout!r}"
        ) from exc
    if result.returncode:
        raise SubmissionError(f"remote preflight blocked rc={result.returncode}: {payload}")
    launcher = f"{REMOTE_ROOT}/{SNAPSHOT_FILES[LAUNCHER_REL].as_posix()}"
    node_arg = f"--nodelist={contract['requested_node']}"
    if require_bundle:
        command = "sbatch --test-only " + node_arg + " " + shlex.quote(launcher)
        test_source = "installed_snapshot"
        bundle_state = "REMOTE_SNAPSHOT_READY"
    else:
        encoded = base64.b64encode((LOCAL_ROOT / LAUNCHER_REL).read_bytes()).decode("ascii")
        command = (
            f"printf %s {shlex.quote(encoded)} | base64 -d | "
            f"sbatch --test-only {node_arg}"
        )
        test_source = "local_candidate"
        bundle_state = "INSTALL_REQUIRED" if payload["missing"] else "REMOTE_SNAPSHOT_READY"
    admission = session.login(command)
    if admission.returncode:
        raise SubmissionError(
            f"sbatch --test-only failed rc={admission.returncode}: "
            f"{admission.stdout!r} {admission.stderr!r}"
        )
    payload.update(
        sbatch_test_only=admission.stdout.strip(),
        test_source=test_source,
        bundle_state=bundle_state,
    )
    return payload


def install_bundle(session: base.direct.Session, contract: dict[str, object]) -> list[dict]:
    installed = []
    for local_relative in EXECUTION_FILES:
        remote_relative = SNAPSHOT_FILES[local_relative]
        mode = 0o755 if local_relative == LAUNCHER_REL else 0o644
        data = (LOCAL_ROOT / local_relative).read_bytes()
        digest = str(contract["files"][remote_relative.as_posix()])
        reply = session.login(
            base.direct.python_command(
                base.INSTALL_FILE,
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


def submit_command(run_id: str, requested_node: str) -> str:
    launcher = f"{REMOTE_ROOT}/{SNAPSHOT_FILES[LAUNCHER_REL].as_posix()}"
    output = f"{REMOTE_ROOT}/logs/{run_id}_%j.out"
    error = f"{REMOTE_ROOT}/logs/{run_id}_%j.err"
    return shlex.join(
        [
            "sbatch",
            "--parsable",
            f"--nodelist={requested_node}",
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
    parser.add_argument("--node", choices=ELIGIBLE_NODES, required=True)
    args = parser.parse_args(argv)
    contract = local_contract(args.node)
    intent_created = False
    intent_attempted = False
    sbatch_called = False
    run_id = RUN_ID_PREFIX + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    try:
        with base.direct.Session() as session:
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
                "requested_node": args.node,
                "snapshot_id": contract["snapshot_id"],
                "code_root": contract["code_root"],
                "deployment": contract["deployment"],
                "parent_prefix": PARENT_PREFIX,
                "parent_run_id": PARENT_RUN_ID,
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "contract": contract,
                "automatic_retry_forbidden": True,
            }
            intent_attempted = True
            session.login(
                base.direct.python_command(
                    base.CREATE_INTENT,
                    REMOTE_ROOT,
                    json.dumps(intent, sort_keys=True),
                    environment={"PYTHONDONTWRITEBYTECODE": "1"},
                )
            ).require("create submit intent")
            intent_created = True
            sbatch_called = True
            reply = session.login(submit_command(run_id, args.node))
            if reply.returncode:
                raise RuntimeError(
                    f"sbatch outcome rc={reply.returncode}: {reply.stdout!r} {reply.stderr!r}"
                )
            job_id = base.parse_job_id(reply.stdout)
            print(
                json.dumps(
                    {
                        "state": "SUBMITTED",
                        "job_id": job_id,
                        "run_id": run_id,
                        "prefix": PREFIX,
                        "requested_node": args.node,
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
                    "requested_node": args.node,
                    "submit_intent_created": intent_created,
                    "submit_intent_attempted": intent_attempted,
                    "sbatch_called": sbatch_called,
                    "automatic_retry_forbidden": intent_attempted,
                    "reconcile": (
                        f"squeue -h -u zhengliang01 -n {JOB_NAME} "
                        "-o '%A|%j|%k|%T|%N|%R'"
                    ),
                },
                sort_keys=True,
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
