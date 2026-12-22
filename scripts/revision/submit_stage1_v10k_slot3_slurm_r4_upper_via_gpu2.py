"""Preflight and explicitly submit the fresh slot-3 r4 upper sibling."""

from __future__ import annotations

import argparse
import base64
import json
import shlex
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import stage1_v10k_slurm_runner_r4_upper as upper
import submit_stage1_v10k_slot3_slurm_r3_via_gpu2 as base

LOCAL_ROOT = Path(__file__).resolve().parents[2]
REMOTE_ROOT = base.REMOTE_ROOT
PREFIX = upper.PREFIX
JOB_NAME = upper.JOB_NAME
ELIGIBLE_NODES = tuple(f"node{i:03d}" for i in range(1, 7))
SNAPSHOT_REL = Path("code_snapshots/stage1_v10k_slurm_r4_upper_20260927")
WRAPPER_REL = Path("scripts/revision/stage1_v10k_slurm_runner_r4_upper.py")
R4_LINEAGE_REL = Path("scripts/revision/stage1_v10k_slurm_runner_r4.py")
R5_LINEAGE_REL = Path("scripts/revision/stage1_v10k_slurm_runner_r5_upper.py")
ENGINE_REL = Path("scripts/revision/stage1_v10k_slurm_runner_v1.py")
HELPER_REL = Path("scripts/revision/stage1_v10k_parallel_runner_v3.py")
SOLVER_REL = Path("scripts/revision/stage1_slepc_spectrum_slice.py")
LAUNCHER_REL = Path("scripts/revision/launch_stage1_v10k_slot3_slurm_r4_upper.sh")
EXECUTION_FILES = (
    WRAPPER_REL,
    R4_LINEAGE_REL,
    R5_LINEAGE_REL,
    ENGINE_REL,
    HELPER_REL,
    SOLVER_REL,
    LAUNCHER_REL,
)
SNAPSHOT_FILES = {relative: SNAPSHOT_REL / relative for relative in EXECUTION_FILES}


class SubmissionError(RuntimeError):
    """The request failed before the submit intent."""


def local_contract(requested_node: str) -> dict[str, object]:
    if requested_node not in ELIGIBLE_NODES:
        raise SubmissionError(f"ineligible CPU node: {requested_node}")
    files = {}
    for relative in EXECUTION_FILES:
        source = LOCAL_ROOT / relative
        if not source.is_file():
            raise SubmissionError(f"missing local source: {source}")
        files[SNAPSHOT_FILES[relative].as_posix()] = base.sha256_bytes(source.read_bytes())
    launcher = (LOCAL_ROOT / LAUNCHER_REL).read_text(encoding="utf-8")
    pinned = {
        WRAPPER_REL: "WRAPPER_SHA256",
        R4_LINEAGE_REL: "R4_LINEAGE_SHA256",
        R5_LINEAGE_REL: "R5_LINEAGE_SHA256",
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
    if any(item not in launcher for item in required_directives):
        raise SubmissionError("launcher resource contract differs")
    if files[SNAPSHOT_FILES[SOLVER_REL].as_posix()] != (upper.engine.v3.EXPECTED_SOLVER_SHA256):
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
        "dependency_prefixes": [
            upper.LOWER_CHILD["prefix"],
            upper.UPPER_CHILD["prefix"],
        ],
        "requested_node": requested_node,
        "job_name": JOB_NAME,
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
        "parent_evidence_sha256": upper.PARENT_EVIDENCE_HASHES,
    }


REMOTE_PREFLIGHT = r"""
import fcntl, hashlib, json, math, pathlib, subprocess, sys
import numpy as np
root=pathlib.Path(sys.argv[1]); prefix=sys.argv[2]; expected=json.loads(sys.argv[3])
require_bundle=sys.argv[4]=='1'; job_name=sys.argv[5]; node=sys.argv[6]
parent_prefix=sys.argv[7]; parent_run=sys.argv[8]; parent_job=sys.argv[9]
parent_hashes=json.loads(sys.argv[10]); children=json.loads(sys.argv[11])
result=root/'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2'
matrix='ce40e2cc6a0d160bc7f79b32b43a1d9abeedb91327c813589c4d7cbbfc7a28c1'
targets=[result/(prefix+'.json'),result/(prefix+'.npz'),result/(prefix+'.time.txt'),
         root/'.slurm_claims/stage1_v10k'/prefix,
         root/'.slurm_submit_intents/stage1_v10k'/(prefix+'.json')]
existing=[str(path) for path in targets if path.exists()]; errors=[]
run_root=root/'.slurm_runs/stage1_v10k'
existing.extend(str(path) for path in run_root.glob('slot3_09812500_09875000_r4_slurm_*'))
def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def required_hash(path, expected_hash, label):
    if not path.is_file() or path.stat().st_size<=0: errors.append(label+':missing'); return False
    if digest(path)!=expected_hash: errors.append(label+':hash'); return False
    return True
parent_dir=root/'.slurm_runs/stage1_v10k'/parent_run
staging=parent_dir/'staging'/parent_prefix
parent_files={'exit.json':parent_dir/'exit.json','staging.json':staging.with_suffix('.json'),
              'staging.npz':staging.with_suffix('.npz'),
              'staging.time':pathlib.Path(str(staging)+'.time.txt')}
parent_ready=all(required_hash(path,parent_hashes[name],'parent:'+name)
                 for name,path in parent_files.items())
diagnostic=None; modal=None; residual=None
if parent_ready:
    terminal=json.loads(parent_files['exit.json'].read_text())
    metadata=json.loads(parent_files['staging.json'].read_text())
    exact={'run_id':parent_run,'slurm_job_id':parent_job,'prefix':parent_prefix,
           'status':'solver_failed','reason':'solver_returncode_1',
           'exit_code':1,'solver_returncode':1,'interval':[0.975,0.9875]}
    if any(terminal.get(key)!=value for key,value in exact.items()):
        errors.append('parent:terminal')
    if (metadata.get('status')!='quality_gate_failed'
        or metadata.get('interval')!=[0.975,0.9875]
        or float(metadata.get('max_relative_residual_allowed',math.nan))!=1e-7):
        errors.append('parent:metadata')
    with np.load(parent_files['staging.npz'],allow_pickle=False) as arrays:
        diagnostic=np.asarray(arrays['eigenvalues'],dtype=float)
        modal=np.asarray(arrays['modal_energy'],dtype=float)
        residual=np.asarray(arrays['relative_residual'],dtype=float)
    if (any(values.shape!=(267,) or not np.all(np.isfinite(values))
            for values in (diagnostic,modal,residual))
        or np.any(np.diff(diagnostic)<=0)
        or int(np.count_nonzero(residual>1e-7))!=5
        or np.any(diagnostic[residual>1e-7]>=0.98125)
        or not math.isclose(float(np.max(residual)),
                            float(metadata.get('relative_residual_max',math.nan)),
                            rel_tol=1e-12,abs_tol=1e-15)):
        errors.append('parent:diagnostic')
    forbidden=[result/(parent_prefix+'.json'),result/(parent_prefix+'.npz'),
               result/(parent_prefix+'.time.txt'),parent_dir/'published.json',
               root/'.slurm_claims/stage1_v10k'/parent_prefix/'complete.json']
    if any(path.exists() for path in forbidden): errors.append('parent:published')
    required=[root/'.slurm_claims/stage1_v10k'/parent_prefix/'claim.json',
              root/'.slurm_submit_intents/stage1_v10k'/(parent_prefix+'.json')]
    if any(not path.is_file() for path in required): errors.append('parent:unconsumed')
joined=[]; energies=[]
for child in children:
    child_prefix=child['prefix']; interval=child['interval']; count=child['count']
    path=result/child_prefix
    files={'json':path.with_suffix('.json'),'npz':path.with_suffix('.npz'),
           'time':pathlib.Path(str(path)+'.time.txt')}
    ready=all(required_hash(file,child['sha256'][name],child_prefix+':'+name)
              for name,file in files.items())
    if not ready: continue
    metadata=json.loads(files['json'].read_text()); time_text=files['time'].read_text()
    if (metadata.get('status')!='complete' or metadata.get('interval')!=interval
        or metadata.get('matrix_sha256')!=matrix
        or float(metadata.get('tol',math.nan))!=1e-9
        or float(metadata.get('max_relative_residual_allowed',math.nan))!=1e-7
        or metadata.get('n_eigenpairs')!=count or 'Exit status: 0' not in time_text):
        errors.append(child_prefix+':metadata')
    with np.load(files['npz'],allow_pickle=False) as arrays:
        eigenvalues=np.asarray(arrays['eigenvalues'],dtype=float)
        energy=np.asarray(arrays['modal_energy'],dtype=float)
        relres=np.asarray(arrays['relative_residual'],dtype=float)
    if (any(values.shape!=(count,) or not np.all(np.isfinite(values))
            for values in (eigenvalues,energy,relres))
        or np.any(np.diff(eigenvalues)<=0) or eigenvalues[0]<interval[0]-1e-8
        or eigenvalues[-1]>interval[1]+1e-8 or np.max(relres)>1e-7):
        errors.append(child_prefix+':arrays')
    run_dir=root/'.slurm_runs/stage1_v10k'/child['run_id']
    receipts={'exit':run_dir/'exit.json','published':run_dir/'published.json',
              'complete':root/'.slurm_claims/stage1_v10k'/child_prefix/'complete.json',
              'intent':root/'.slurm_submit_intents/stage1_v10k'/(child_prefix+'.json')}
    if any(not file.is_file() for file in receipts.values()):
        errors.append(child_prefix+':publication')
    else:
        terminal=json.loads(receipts['exit'].read_text())
        exact={'run_id':child['run_id'],'slurm_job_id':child['job_id'],
               'prefix':child_prefix,'interval':interval,'status':'complete',
               'reason':'scientific_result_published','exit_code':0,'solver_returncode':0}
        if any(terminal.get(key)!=value for key,value in exact.items()):
            errors.append(child_prefix+':terminal')
        for label in ('published','complete'):
            receipt=json.loads(receipts[label].read_text())
            publication={'state':'COMPLETED','run_id':child['run_id'],
                         'slurm_job_id':child['job_id'],'prefix':child_prefix,
                         'interval':interval,'json_published_last':True,
                         'sha256':child['sha256']}
            if any(receipt.get(key)!=value for key,value in publication.items()):
                errors.append(child_prefix+':'+label)
    joined.append(eigenvalues); energies.append(energy)
if diagnostic is not None and len(joined)==2:
    replacement=np.concatenate(joined); replacement_energy=np.concatenate(energies)
    old_lower=diagnostic[diagnostic<0.98125]
    old_upper=diagnostic[(diagnostic>=0.98125)&(diagnostic<0.9875)]
    if (replacement.shape!=(129,) or old_lower.shape!=(129,) or old_upper.shape!=(138,)
        or np.any(np.diff(replacement)<=0)
        or np.max(np.abs(replacement-old_lower))>1e-8
        or np.max(np.abs(replacement_energy-modal[:129]))>1e-6
        or replacement[-1]>=0.98125-1e-8 or old_upper[0]<=0.98125+1e-8
        or np.max(residual[(diagnostic>=0.98125)&(diagnostic<0.9875)])>1e-7):
        errors.append('boundary:0.98125')
observed={}; missing=[]; mismatched=[]
for rel,expected_hash in expected.items():
    path=root/rel
    if not path.is_file(): missing.append(rel); continue
    actual=digest(path); observed[rel]=actual
    if actual!=expected_hash: mismatched.append(rel)
queue=subprocess.run(['squeue','-h','-u','zhengliang01','-o','%A|%j|%k|%T|%N|%R'],
                     capture_output=True,text=True)
if queue.returncode: raise RuntimeError('squeue failed: '+queue.stderr)
same_family=[line for line in queue.stdout.splitlines()
             if len(line.split('|'))>=2 and line.split('|')[1]==job_name]
node_query=subprocess.run(['sinfo','-N','-h','-n',node,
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
            node_ok=(name==node and state=='idle' and load<=18.0
                     and free>=98304 and total>=65536 and cpus>=24)
def can_lock(path,operation):
    if not path.is_file(): return False
    stream=open(path,'r+b',buffering=0)
    try: fcntl.flock(stream.fileno(),operation|fcntl.LOCK_NB)
    except OSError: stream.close(); return False
    fcntl.flock(stream.fileno(),fcntl.LOCK_UN); stream.close(); return True
legacy_shared=can_lock(root/'.direct_locks/stage1_v10k.lock',fcntl.LOCK_SH)
node_lock=can_lock(root/'.direct_locks/resources'/(node+'.v10k.lock'),fcntl.LOCK_EX)
payload=dict(existing=existing,lineage_errors=errors,missing=missing,mismatched=mismatched,
             observed=observed,same_family_queue=same_family,requested_node=node,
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
    reply = session.login(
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
            json.dumps(upper.PARENT_EVIDENCE_HASHES, sort_keys=True),
            json.dumps([upper.LOWER_CHILD, upper.UPPER_CHILD], sort_keys=True),
            environment={"PYTHONDONTWRITEBYTECODE": "1"},
        )
    )
    try:
        payload = json.loads(reply.stdout)
    except json.JSONDecodeError as exc:
        raise SubmissionError(f"remote preflight returned invalid JSON: {reply.stdout!r}") from exc
    if reply.returncode:
        raise SubmissionError(f"remote preflight blocked rc={reply.returncode}: {payload}")
    launcher = f"{REMOTE_ROOT}/{SNAPSHOT_FILES[LAUNCHER_REL].as_posix()}"
    node_arg = f"--nodelist={contract['requested_node']}"
    if require_bundle:
        syntax_command = "bash -n " + shlex.quote(launcher)
        command = "sbatch --test-only " + node_arg + " " + shlex.quote(launcher)
        test_source = "installed_snapshot"
        bundle_state = "REMOTE_SNAPSHOT_READY"
    else:
        encoded = base64.b64encode((LOCAL_ROOT / LAUNCHER_REL).read_bytes()).decode("ascii")
        syntax_command = f"printf %s {shlex.quote(encoded)} | base64 -d | bash -n"
        command = f"printf %s {shlex.quote(encoded)} | base64 -d | sbatch --test-only {node_arg}"
        test_source = "local_candidate"
        bundle_state = "INSTALL_REQUIRED" if payload["missing"] else "REMOTE_SNAPSHOT_READY"
    syntax = session.login(syntax_command)
    if syntax.returncode:
        raise SubmissionError(
            f"bash -n failed rc={syntax.returncode}: {syntax.stdout!r} {syntax.stderr!r}"
        )
    admission = session.login(command)
    if admission.returncode:
        raise SubmissionError(
            f"sbatch --test-only failed rc={admission.returncode}: "
            f"{admission.stdout!r} {admission.stderr!r}"
        )
    payload.update(
        bash_syntax="ok",
        sbatch_test_only=admission.stdout.strip(),
        test_source=test_source,
        bundle_state=bundle_state,
    )
    return payload


def install_bundle(session: base.direct.Session, contract: dict[str, object]) -> list[dict]:
    installed = []
    for relative in EXECUTION_FILES:
        remote_relative = SNAPSHOT_FILES[relative]
        mode = 0o755 if relative == LAUNCHER_REL else 0o644
        data = (LOCAL_ROOT / relative).read_bytes()
        digest = contract["files"][remote_relative.as_posix()]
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
    intent_attempted = False
    intent_created = False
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
                "code_root": contract["code_root"],
                "deployment": contract["deployment"],
                "failed_parent_prefix": upper.PARENT_PREFIX,
                "failed_parent_run_id": upper.PARENT_RUN_ID,
                "dependency_prefixes": contract["dependency_prefixes"],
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
        print(
            json.dumps(
                {
                    "state": "UNKNOWN_ACTIVE" if intent_attempted else "BLOCKED",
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
