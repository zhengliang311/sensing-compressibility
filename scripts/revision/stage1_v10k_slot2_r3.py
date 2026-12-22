"""One bounded V10k slot-2 recovery: read-only plan; explicit single launch."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import dispatch_stage1_v10k_direct_via_gpu2_r2 as direct

PREFIX = "all4_w10_07500000_07750000_recert_r3"
LOWER, UPPER = 0.75, 0.775
PARENT_PREFIX = "all4_w10_07500000_07750000_recert_r2"
PARENT_RUN = "pv3_07500000_07750000_20260901T152801Z_1e962d78"
DEPENDENCY_PREFIX = "all4_w10_10500000_10531250_recert_r3"
LOCAL_ROOT = direct.LOCAL_ROOT
ROOT = direct.REMOTE_ROOT
CPU_NODES = tuple(f"node{i:03d}" for i in range(1, 7))

CLAIM_ONLY_LEDGER = (
    LOCAL_ROOT / "logs/stage1_v10k_claim_only_reconciliation_"
    "all4_w10_07500000_07750000_recert_r2_v1.json"
)
CLAIM_ONLY_LEDGER_SHA256 = "bc77eced7d85ea22ad12e02adefd3e9178a8ca4f21e0b7c11094926413b1d33e"
DEPENDENCY_JSON = (
    LOCAL_ROOT / "figures/revision/stage1_parseval_v2/tamu_resolution_20260714/"
    "v10k_slepc_slices_r2/all4_w10_10500000_10531250_recert_r3.json"
)


def verify_claim_only_reconciliation(path: Path = CLAIM_ONLY_LEDGER) -> dict[str, Any]:
    payload = path.read_bytes()
    observed_sha256 = hashlib.sha256(payload).hexdigest()
    if observed_sha256 != CLAIM_ONLY_LEDGER_SHA256:
        raise direct.SafetyError("slot2 claim-only reconciliation SHA256 differs")
    try:
        record = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise direct.SafetyError("slot2 claim-only reconciliation is not valid JSON") from exc
    identity = record.get("identity")
    absence = record.get("absence_evidence")
    claim = record.get("claim_evidence")
    if (
        not isinstance(identity, dict)
        or not isinstance(absence, dict)
        or not isinstance(claim, dict)
    ):
        raise direct.SafetyError("slot2 claim-only reconciliation structure differs")
    if (
        record.get("schema") != "stage1_v10k_claim_only_reconciliation_v1"
        or record.get("canonical_local_root") != str(LOCAL_ROOT)
        or record.get("read_only_reconciliation") is not True
        or record.get("remote_mutation_performed") is not False
        or record.get("automatic_retry_forbidden") is not True
        or record.get("original_prefix_reusable") is not False
        or record.get("scientific_run_started") is not False
        or record.get("scientific_result_published") is not False
        or record.get("reconciliation_conclusion") != "pre_intent_claim_consumed_no_scientific_run"
        or identity.get("prefix") != PARENT_PREFIX
        or identity.get("run_id") != PARENT_RUN
        or identity.get("interval") != ["0.75", "0.775"]
        or claim.get("payload_identity_verified") is not True
        or claim.get("byte_identical") is not True
        or absence.get("all_nonprocess_paths_absent_verified") is not True
        or absence.get("double_sample_process_absence_verified") is not True
        or absence.get("all_seven_nodes_complete") is not True
    ):
        raise direct.SafetyError("slot2 claim-only reconciliation facts differ")
    return {
        "path": str(path),
        "sha256": observed_sha256,
        "parent_prefix": PARENT_PREFIX,
        "parent_run_id": PARENT_RUN,
        "conclusion": record["reconciliation_conclusion"],
    }


def verify_completed_dependency(path: Path = DEPENDENCY_JSON) -> dict[str, Any]:
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise direct.SafetyError("slot1 r3 completion record is unavailable") from exc
    try:
        n_eigenpairs = int(record["n_eigenpairs"])
        residual = float(record["relative_residual_max"])
    except (KeyError, TypeError, ValueError) as exc:
        raise direct.SafetyError("slot1 r3 completion metrics are invalid") from exc
    if (
        record.get("status") != "complete"
        or record.get("scale_id") != "tamu_voltage_N10000"
        or record.get("interval") != [1.05, 1.053125]
        or record.get("tol") != 1e-9
        or record.get("max_relative_residual_allowed") != 1e-7
        or not isinstance(record.get("eps_converged_reason"), int)
        or record["eps_converged_reason"] <= 0
        or n_eigenpairs <= 0
        or not math.isfinite(residual)
        or residual > 1e-7
        or not record.get("run_finished_utc")
    ):
        raise direct.SafetyError("slot1 r3 completion does not satisfy the dependency")
    return {
        "path": str(path),
        "prefix": DEPENDENCY_PREFIX,
        "status": "complete",
        "n_eigenpairs": n_eigenpairs,
        "relative_residual_max": residual,
    }


def verify_local_prerequisites() -> dict[str, Any]:
    if Path.cwd().resolve(strict=True) != LOCAL_ROOT.resolve(strict=True):
        raise direct.SafetyError("current directory is not the canonical repository")
    return {
        "claim_only_reconciliation": verify_claim_only_reconciliation(),
        "completed_dependency": verify_completed_dependency(),
    }


# Reads /proc, sysfs and the scheduler only. No locks, uploads or result writes.
NODE_PROBE = r"""
import json, os, pathlib, re, socket, subprocess, time
P = pathlib.Path
active=[]
for p in P('/proc').glob('[0-9]*'):
    try:
        argv=(p/'cmdline').read_bytes().split(b'\0')
        names=[P(os.fsdecode(a)).name.encode() for a in argv if a]
        if any(re.search(rb'(stage1_(v10k|slepc)|ACTIVSg10k)', a) for a in names):
            active.append(int(p.name))
    except (OSError, ValueError):
        continue
def times():
    out={}
    for line in P('/proc/stat').read_text().splitlines():
        f=line.split()
        if re.fullmatch(r'cpu\d+',f[0]):
            v=list(map(int,f[1:])); out[int(f[0][3:])]=(sum(v),v[3]+v[4])
    return out
a=times(); time.sleep(1); b=times()
busy={i: 1-(b[i][1]-a[i][1])/(b[i][0]-a[i][0]) for i in a if b[i][0]>a[i][0]}
cores={}
for i in sorted(os.sched_getaffinity(0)):
    t=P('/sys/devices/system/cpu')/f'cpu{i}'/'topology'
    key=((t/'physical_package_id').read_text().strip(),(t/'core_id').read_text().strip())
    cores.setdefault(key,[]).append(i)
groups=sorted((max(busy.get(i,1) for i in group),group) for group in cores.values())
selected=groups[:12]
mem={}
for line in P('/proc/meminfo').read_text().splitlines():
    f=line.split()
    if f[0] in ('MemAvailable:','MemTotal:'): mem[f[0].rstrip(':')]=int(f[1])
node=socket.gethostname().split('.')[0]
q=subprocess.run(['/cm/shared/apps/slurm/19.05.7/bin/squeue','-h','-w',node,'-o','%i'],capture_output=True,text=True)
if q.returncode: raise RuntimeError('scheduler query failed: '+q.stderr)
print(json.dumps(dict(node=node,active=active,queue=q.stdout.split(),
    logical_cpus=os.cpu_count(),load1=float(P('/proc/loadavg').read_text().split()[0]),
    mem_available_kib=mem['MemAvailable'],cpus=[g[1][0] for g in selected],
    core_busy=[g[0] for g in selected])))
"""

PATH_PROBE = r"""
import json, os, pathlib, sys
r=pathlib.Path(sys.argv[1]); prefix=sys.argv[2]; bundle=sys.argv[3]
result=r/'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2'
targets=list(result.glob(prefix+'*'))+list((r/'logs').glob(prefix+'*'))
for rel in ['.direct_claims/stage1_v10k/'+prefix,
            '.direct_launch_intents/stage1_v10k/'+prefix+'.json',
            '.direct_locks/stage1_v10k_orphan_block.json']:
    if (r/rel).exists(): targets.append(r/rel)
required=['data/path_b_cache_fullscale/tamu_voltage_full2016_N10000.pkl',
          bundle+'/stage1_v10k_direct_runner.py',bundle+'/stage1_slepc_spectrum_slice.py',
          'configs/fullscale_systems_registry.csv']
missing=[s for s in required if not (r/s).is_file() or not os.access(r/s,os.R_OK)]
disk=os.statvfs(r)
print(json.dumps(dict(targets=[str(p) for p in targets],missing=missing,
    cache_bytes=(r/required[0]).stat().st_size,
    free_disk_kib=disk.f_bavail*disk.f_frsize//1024)))
"""


def select_node(observations: list[dict[str, Any]]) -> dict[str, Any]:
    if any(observation["active"] for observation in observations):
        raise direct.SafetyError("an existing V10k process is active")
    candidates = [
        observation
        for observation in observations
        if observation["node"] in CPU_NODES
        and not observation["queue"]
        and observation["load1"] + 12 <= observation["logical_cpus"] * 0.8
        and observation["mem_available_kib"] >= 100_663_296
        and len(observation["cpus"]) == 12
        and len(set(observation["cpus"])) == 12
        and max(observation["core_busy"]) <= 0.90
        and sum(observation["core_busy"]) / 12 <= 0.35
    ]
    if not candidates:
        raise direct.SafetyError("no CPU node currently has 12 sufficiently idle physical cores")
    return min(
        candidates,
        key=lambda observation: (
            sum(observation["core_busy"]),
            observation["load1"],
            observation["node"],
        ),
    )


def runner_command(node: str, cpus: list[int], bundle: direct.Bundle, run_id: str) -> list[str]:
    bundle_dir = f"{ROOT}/.direct_uploads/stage1_v10k/{bundle.manifest_sha256}"
    return [
        "/usr/bin/taskset",
        "-c",
        ",".join(map(str, sorted(cpus))),
        direct.REMOTE_PYTHON,
        "-B",
        "-u",
        f"{bundle_dir}/stage1_v10k_direct_runner.py",
        "--run-id",
        run_id,
        "--prefix",
        PREFIX,
        "--lower",
        str(LOWER),
        "--upper",
        str(UPPER),
        "--expected-node",
        node,
        "--cpu-set",
        ",".join(map(str, sorted(cpus))),
        "--expected-runner-sha256",
        bundle.runner_sha256,
    ]


def plan(
    session: direct.Session,
    bundle: direct.Bundle,
    prerequisites: dict[str, Any],
) -> dict[str, Any]:
    state = json.loads(
        session.login(
            direct.python_command(
                PATH_PROBE,
                ROOT,
                PREFIX,
                f".direct_uploads/stage1_v10k/{bundle.manifest_sha256}",
                environment={"PYTHONDONTWRITEBYTECODE": "1"},
            )
        )
        .require("input and target check")
        .stdout
    )
    if state["targets"] or state["missing"]:
        raise direct.SafetyError(f"existing target or missing input: {state}")
    if state["cache_bytes"] != direct.EXPECTED_CACHE_BYTES or state["free_disk_kib"] < 10_485_760:
        raise direct.SafetyError("input size or available disk differs")
    observations = [
        json.loads(
            session.node(
                node,
                direct.python_command(NODE_PROBE, environment={"PYTHONDONTWRITEBYTECODE": "1"}),
                timeout=60,
            )
            .require("node probe")
            .stdout
        )
        for node in direct.ALL_NODES
    ]
    selected = select_node(observations)
    run_id = f"slot2_07500000_07750000_r3_{direct.now()}"
    return {
        "action": "plan",
        "write_performed": False,
        "prefix": PREFIX,
        "interval": [LOWER, UPPER],
        "recovery_of_prefix": PARENT_PREFIX,
        "recovery_of_run_id": PARENT_RUN,
        "dependency_prefix": DEPENDENCY_PREFIX,
        "prerequisites": prerequisites,
        "observations": observations,
        "node": selected["node"],
        "cpus": selected["cpus"],
        "memory_limit_bytes": 64 * 1024**3,
        "heartbeat_seconds": 300,
        "watchdog_seconds": 82800,
        "tol": 1e-9,
        "residual_gate": 1e-7,
        "run_id": run_id,
        "command": runner_command(selected["node"], selected["cpus"], bundle, run_id),
        "log": f"{ROOT}/logs/{PREFIX}.log",
        "output": f"{direct.RESULT_DIR}/{PREFIX}",
    }


# Only the explicit launch branch executes this source. The runner owns its
# exclusive prefix claim and the 1 global + 12 CPU locks, inherited by solver.
LAUNCH = r"""
import json, os, pathlib, resource, subprocess, sys
p=json.loads(sys.argv[1]); root=pathlib.Path(sys.argv[2]); os.chdir(root)
intent=root/'.direct_launch_intents/stage1_v10k'/(p['prefix']+'.json')
intent.parent.mkdir(parents=True,exist_ok=True)
with intent.open('x') as f: json.dump(p,f); f.flush(); os.fsync(f.fileno())
try:
    resource.setrlimit(resource.RLIMIT_AS,(p['memory_limit_bytes'],p['memory_limit_bytes']))
    env=os.environ.copy()
    env.update(DIRECT_EXECUTION_MODE='guarded_direct_ssh',
               PYTHONDONTWRITEBYTECODE='1',PYTHONPATH=str(root))
    with open(p['log'],'xb',buffering=0) as log:
        proc=subprocess.Popen(p['command'],stdin=subprocess.DEVNULL,stdout=log,stderr=log,env=env,start_new_session=True)
    fields=pathlib.Path('/proc',str(proc.pid),'stat').read_text().rsplit(')',1)[1].split()
    print(json.dumps(dict(state='STARTED',pid=proc.pid,start_ticks=int(fields[19]),intent=str(intent),plan=p)))
except BaseException:
    print(json.dumps(dict(state='UNKNOWN_ACTIVE',intent=str(intent),automatic_retry_forbidden=True)))
    raise
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--launch", action="store_true")
    args = parser.parse_args(argv)
    launch_attempted = False
    try:
        prerequisites = verify_local_prerequisites()
        bundle = direct.local_bundle()
        with direct.Session() as session:
            result = plan(session, bundle, prerequisites)
            if args.launch:
                direct.install_bundle(session, bundle)
                # New live observation after transport, before the unique intent.
                result = plan(session, bundle, prerequisites)
                launch_attempted = True
                result = json.loads(
                    session.node(
                        result["node"], direct.python_command(LAUNCH, json.dumps(result), ROOT)
                    )
                    .require("single launch")
                    .stdout
                )
            print(json.dumps(result, sort_keys=True))
        return 0
    except Exception as exc:
        print(
            json.dumps(
                {
                    "state": "UNKNOWN_ACTIVE" if launch_attempted else "BLOCKED",
                    "error": str(exc),
                    "launch_attempted": launch_attempted,
                    "automatic_retry_forbidden": True,
                }
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
