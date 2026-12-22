"""Preflight and explicitly submit the node-isolated slot-3 r5 upper sibling."""

from __future__ import annotations

import argparse
import base64
import json
import shlex
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import stage1_v10k_slurm_runner_r5_upper as upper
import submit_stage1_v10k_slot3_slurm_r3_via_gpu2 as base

LOCAL_ROOT = Path(__file__).resolve().parents[2]
REMOTE_ROOT = base.REMOTE_ROOT
PREFIX = upper.PREFIX
JOB_NAME = "s1-v10k-p0978125"
ELIGIBLE_NODES = tuple(f"node{i:03d}" for i in range(1, 7))
SNAPSHOT_REL = Path("code_snapshots/stage1_v10k_slurm_r5_upper_20260924")
SNAPSHOT_ID = SNAPSHOT_REL.name
WRAPPER_REL = Path("scripts/revision/stage1_v10k_slurm_runner_r5_upper.py")
ENGINE_REL = Path("scripts/revision/stage1_v10k_slurm_runner_v1.py")
HELPER_REL = Path("scripts/revision/stage1_v10k_parallel_runner_v3.py")
SOLVER_REL = Path("scripts/revision/stage1_slepc_spectrum_slice.py")
LAUNCHER_REL = Path("scripts/revision/launch_stage1_v10k_slot3_slurm_r5_upper.sh")
EXECUTION_FILES = (WRAPPER_REL, ENGINE_REL, HELPER_REL, SOLVER_REL, LAUNCHER_REL)
SNAPSHOT_FILES = {relative: SNAPSHOT_REL / relative for relative in EXECUTION_FILES}


class SubmissionError(RuntimeError):
    """Raised before a submit intent when the upper sibling is ineligible."""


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
    required_directives = (
        f"#SBATCH --job-name={JOB_NAME}",
        "#SBATCH --partition=cpu",
        "#SBATCH --nodes=1",
        "#SBATCH --ntasks=1",
        "#SBATCH --cpus-per-task=24",
        "#SBATCH --mem=64G",
        "#SBATCH --time=1-00:00:00",
        "#SBATCH --dependency=singleton",
        "#SBATCH --no-requeue",
    )
    missing_directives = [item for item in required_directives if item not in launcher]
    if missing_directives:
        raise SubmissionError(f"launcher resource contract differs: {missing_directives}")
    if files[SNAPSHOT_FILES[SOLVER_REL].as_posix()] != upper.engine.v3.EXPECTED_SOLVER_SHA256:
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
        "interval": [upper.LOWER, upper.UPPER],
        "failed_parent_prefix": upper.PARENT_PREFIX,
        "failed_parent_run_id": upper.PARENT_RUN_ID,
        "dependency_prefix": upper.DEPENDENCY_PREFIX,
        "dependency_run_id": upper.DEPENDENCY_RUN_ID,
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
        "failed_parent_evidence_sha256": upper.PARENT_EVIDENCE_HASHES,
        "dependency_result_sha256": upper.DEPENDENCY_RESULT_HASHES,
    }


REMOTE_PREFLIGHT = r"""
import fcntl, hashlib, json, math, pathlib, subprocess, sys
import numpy as np
root=pathlib.Path(sys.argv[1]); prefix=sys.argv[2]; expected=json.loads(sys.argv[3])
require_bundle=sys.argv[4]=='1'; job_name=sys.argv[5]; requested_node=sys.argv[6]
parent_prefix=sys.argv[7]; parent_run=sys.argv[8]; parent_job=sys.argv[9]
parent_interval=[float(x) for x in json.loads(sys.argv[10])]
parent_hashes=json.loads(sys.argv[11]); dependency_prefix=sys.argv[12]
dependency_run=sys.argv[13]; dependency_job=sys.argv[14]
dependency_interval=[float(x) for x in json.loads(sys.argv[15])]
dependency_hashes=json.loads(sys.argv[16])
child_interval=[float(x) for x in json.loads(sys.argv[17])]
expected_matrix='ce40e2cc6a0d160bc7f79b32b43a1d9abeedb91327c813589c4d7cbbfc7a28c1'
result=root/'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2'
targets=[result/(prefix+'.json'),result/(prefix+'.npz'),result/(prefix+'.time.txt'),
         root/'.slurm_claims/stage1_v10k'/prefix,
         root/'.slurm_submit_intents/stage1_v10k'/(prefix+'.json')]
existing=[str(p) for p in targets if p.exists()]
errors=[]
parent_dir=root/'.slurm_runs/stage1_v10k'/parent_run
parent_staging=parent_dir/'staging'/parent_prefix
parent_files={'exit.json':parent_dir/'exit.json',
              'staging.json':parent_staging.with_suffix('.json'),
              'staging.npz':parent_staging.with_suffix('.npz'),
              'staging.time':pathlib.Path(str(parent_staging)+'.time.txt')}
for name,path in parent_files.items():
    if not path.is_file() or path.stat().st_size<=0:
        errors.append('parent_missing:'+str(path)); continue
    actual=hashlib.sha256(path.read_bytes()).hexdigest()
    if actual!=parent_hashes[name]: errors.append('parent_hash:'+name+':'+actual)
parent_eigenvalues=None; parent_residual=None
if not any(item.startswith('parent_') for item in errors):
    terminal=json.loads(parent_files['exit.json'].read_text())
    metadata=json.loads(parent_files['staging.json'].read_text())
    exact={'run_id':parent_run,'slurm_job_id':parent_job,'prefix':parent_prefix,
           'status':'solver_failed','reason':'solver_returncode_1',
           'exit_code':1,'solver_returncode':1}
    for key,value in exact.items():
        if terminal.get(key)!=value: errors.append('parent_terminal:'+key)
    if [float(x) for x in terminal.get('interval',[])]!=parent_interval:
        errors.append('parent_terminal:interval')
    recorded=float(metadata.get('relative_residual_max',math.nan))
    if (metadata.get('status')!='quality_gate_failed'
        or [float(x) for x in metadata.get('interval',[])]!=parent_interval
        or float(metadata.get('max_relative_residual_allowed',math.nan))!=1e-7
        or not math.isfinite(recorded) or recorded<=1e-7):
        errors.append('parent_staging:quality_gate')
    with np.load(parent_files['staging.npz'],allow_pickle=False) as arrays:
        parent_eigenvalues=np.asarray(arrays['eigenvalues'],dtype=float)
        parent_residual=np.asarray(arrays['relative_residual'],dtype=float)
    if (not parent_residual.size or parent_residual.shape!=parent_eigenvalues.shape
        or not np.all(np.isfinite(parent_residual))
        or not np.all(np.isfinite(parent_eigenvalues))
        or not math.isclose(float(np.max(parent_residual)),recorded,
                            rel_tol=1e-12,abs_tol=1e-15)):
        errors.append('parent_staging:arrays')
    else:
        bad=parent_residual>1e-7
        if (int(np.count_nonzero(bad))!=2
            or not np.all((parent_eigenvalues[bad]>=dependency_interval[0])
                          & (parent_eigenvalues[bad]<dependency_interval[1]))):
            errors.append('parent_staging:residual_localization')
parent_canonical=result/parent_prefix
parent_forbidden=[parent_canonical.with_suffix('.json'),parent_canonical.with_suffix('.npz'),
                  pathlib.Path(str(parent_canonical)+'.time.txt'),parent_dir/'published.json',
                  root/'.slurm_claims/stage1_v10k'/parent_prefix/'complete.json']
if any(p.exists() for p in parent_forbidden): errors.append('parent_published')
parent_required=[root/'.slurm_claims/stage1_v10k'/parent_prefix/'claim.json',
                 root/'.slurm_submit_intents/stage1_v10k'/(parent_prefix+'.json')]
if any(not p.is_file() for p in parent_required): errors.append('parent_not_consumed')
dependency_base=result/dependency_prefix
dependency_files={'json':dependency_base.with_suffix('.json'),
                  'npz':dependency_base.with_suffix('.npz'),
                  'time':pathlib.Path(str(dependency_base)+'.time.txt')}
for name,path in dependency_files.items():
    if not path.is_file() or path.stat().st_size<=0:
        errors.append('dependency_missing:'+str(path)); continue
    actual=hashlib.sha256(path.read_bytes()).hexdigest()
    if actual!=dependency_hashes[name]: errors.append('dependency_hash:'+name+':'+actual)
dependency_eigenvalues=None
if not any(item.startswith('dependency_') for item in errors):
    metadata=json.loads(dependency_files['json'].read_text())
    time_text=dependency_files['time'].read_text()
    if (metadata.get('status')!='complete'
        or [float(x) for x in metadata.get('interval',[])]!=dependency_interval
        or float(metadata.get('tol',math.nan))!=1e-9
        or float(metadata.get('max_relative_residual_allowed',math.nan))!=1e-7
        or metadata.get('matrix_sha256')!=expected_matrix
        or int(metadata.get('n_eigenpairs',-1))!=63
        or 'Exit status: 0' not in time_text):
        errors.append('dependency_science:metadata')
    with np.load(dependency_files['npz'],allow_pickle=False) as arrays:
        dependency_eigenvalues=np.asarray(arrays['eigenvalues'],dtype=float)
        dependency_residual=np.asarray(arrays['relative_residual'],dtype=float)
    if (dependency_eigenvalues.shape!=(63,)
        or dependency_residual.shape!=(63,)
        or not np.all(np.isfinite(dependency_eigenvalues))
        or not np.all(np.isfinite(dependency_residual))
        or np.any(np.diff(dependency_eigenvalues)<0)
        or float(np.max(dependency_residual))>1e-7):
        errors.append('dependency_science:arrays')
dependency_dir=root/'.slurm_runs/stage1_v10k'/dependency_run
dependency_terminal=dependency_dir/'exit.json'; dependency_published=dependency_dir/'published.json'
dependency_complete=root/'.slurm_claims/stage1_v10k'/dependency_prefix/'complete.json'
dependency_intent=root/'.slurm_submit_intents/stage1_v10k'/(dependency_prefix+'.json')
if any(not p.is_file() for p in (dependency_terminal,dependency_published,
                                  dependency_complete,dependency_intent)):
    errors.append('dependency_publication:incomplete')
else:
    terminal=json.loads(dependency_terminal.read_text())
    exact={'run_id':dependency_run,'slurm_job_id':dependency_job,
           'prefix':dependency_prefix,'status':'complete',
           'reason':'scientific_result_published','exit_code':0,'solver_returncode':0}
    for key,value in exact.items():
        if terminal.get(key)!=value: errors.append('dependency_terminal:'+key)
    if [float(x) for x in terminal.get('interval',[])]!=dependency_interval:
        errors.append('dependency_terminal:interval')
    for label,path in (('published',dependency_published),('complete',dependency_complete)):
        payload=json.loads(path.read_text())
        if (payload.get('state')!='COMPLETED' or payload.get('run_id')!=dependency_run
            or payload.get('slurm_job_id')!=dependency_job
            or payload.get('prefix')!=dependency_prefix
            or [float(x) for x in payload.get('interval',[])]!=dependency_interval
            or payload.get('json_published_last') is not True
            or payload.get('sha256')!=dependency_hashes):
            errors.append('dependency_publication:'+label)
if parent_eigenvalues is not None and dependency_eigenvalues is not None:
    parent_lower=parent_eigenvalues[(parent_eigenvalues>=dependency_interval[0])
                                    & (parent_eigenvalues<dependency_interval[1])]
    upper_mask=(parent_eigenvalues>=child_interval[0])&(parent_eigenvalues<child_interval[1])
    parent_upper=parent_eigenvalues[upper_mask]
    if parent_lower.shape!=(63,) or parent_upper.shape!=(66,):
        errors.append('boundary:diagnostic_count')
    elif (float(np.max(np.abs(dependency_eigenvalues-parent_lower)))>1e-8
          or float(dependency_eigenvalues[-1])>=child_interval[0]-1e-8
          or float(parent_upper[0])<=child_interval[0]+1e-8
          or float(np.max(parent_residual[upper_mask]))>1e-7):
        errors.append('boundary:not_clear')
observed={}; missing=[]; mismatched=[]
for rel,digest in expected.items():
    path=root/rel
    if not path.is_file(): missing.append(rel); continue
    actual=hashlib.sha256(path.read_bytes()).hexdigest(); observed[rel]=actual
    if actual!=digest: mismatched.append(rel)
queue=subprocess.run(['squeue','-h','-u','zhengliang01','-o','%A|%j|%k|%T|%N|%R'],
                     capture_output=True,text=True)
if queue.returncode: raise RuntimeError('squeue failed: '+queue.stderr)
same_family=[line for line in queue.stdout.splitlines()
             if len(line.split('|'))>=2 and line.split('|')[1]==job_name]
node_query=subprocess.run(['sinfo','-N','-h','-n',requested_node,
                           '-o','%N|%T|%O|%e|%m|%c'],capture_output=True,text=True)
if node_query.returncode: raise RuntimeError('sinfo failed: '+node_query.stderr)
node_lines=[line for line in node_query.stdout.splitlines() if line.strip()]
node_ok=False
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
    try: fcntl.flock(stream.fileno(),operation|fcntl.LOCK_NB)
    except OSError: stream.close(); return False
    fcntl.flock(stream.fileno(),fcntl.LOCK_UN); stream.close(); return True
legacy_shared=can_lock(root/'.direct_locks/stage1_v10k.lock',fcntl.LOCK_SH)
node_lock=can_lock(root/'.direct_locks/resources'/(requested_node+'.v10k.lock'),fcntl.LOCK_EX)
payload=dict(existing=existing,lineage_errors=errors,missing=missing,mismatched=mismatched,
             observed=observed,same_family_queue=same_family,requested_node=requested_node,
             node_observation=node_lines,node_ok=node_ok,
             legacy_shared_guard_available=legacy_shared,node_lock_available=node_lock,
             require_bundle=require_bundle)
print(json.dumps(payload,sort_keys=True))
if (existing or errors or mismatched or same_family or not node_ok
    or not legacy_shared or not node_lock): raise SystemExit(20)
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
            json.dumps(contract["files"], sort_keys=True),
            "1" if require_bundle else "0",
            JOB_NAME,
            str(contract["requested_node"]),
            upper.PARENT_PREFIX,
            upper.PARENT_RUN_ID,
            upper.PARENT_SLURM_JOB_ID,
            json.dumps(upper.PARENT_INTERVAL),
            json.dumps(upper.PARENT_EVIDENCE_HASHES, sort_keys=True),
            upper.DEPENDENCY_PREFIX,
            upper.DEPENDENCY_RUN_ID,
            upper.DEPENDENCY_SLURM_JOB_ID,
            json.dumps(upper.DEPENDENCY_INTERVAL),
            json.dumps(upper.DEPENDENCY_RESULT_HASHES, sort_keys=True),
            json.dumps([upper.LOWER, upper.UPPER]),
            environment={"PYTHONDONTWRITEBYTECODE": "1"},
        )
    )
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise SubmissionError(f"remote preflight returned invalid JSON: {result.stdout!r}") from exc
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
        command = f"printf %s {shlex.quote(encoded)} | base64 -d | sbatch --test-only {node_arg}"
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
    run_id = upper.RUN_ID_PREFIX + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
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
                "failed_parent_prefix": upper.PARENT_PREFIX,
                "failed_parent_run_id": upper.PARENT_RUN_ID,
                "dependency_prefix": upper.DEPENDENCY_PREFIX,
                "dependency_run_id": upper.DEPENDENCY_RUN_ID,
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
                        f"squeue -h -u zhengliang01 -n {JOB_NAME} -o '%A|%j|%k|%T|%N|%R'"
                    ),
                },
                sort_keys=True,
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
