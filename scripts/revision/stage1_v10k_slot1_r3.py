"""One bounded V10k recovery: read-only plan by default; explicit single launch."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import dispatch_stage1_v10k_direct_via_gpu2_r2 as direct

PREFIX = "all4_w10_10500000_10531250_recert_r3"
LOWER, UPPER = 1.05, 1.053125
PARENT_PREFIX = "all4_w10_10500000_10531250_recert_r2"
PARENT_RUN = "pv3_10500000_10531250_20260901T130244Z_9f946a31"
ROOT = direct.REMOTE_ROOT
CPU_NODES = tuple(f"node{i:03d}" for i in range(1, 7))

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
r=pathlib.Path(sys.argv[1]); prefix=sys.argv[2]; old_run=sys.argv[3]; bundle=sys.argv[4]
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
terminal=json.loads((r/'.direct_runs/stage1_v10k'/old_run/'exit.json').read_text())
disk=os.statvfs(r)
print(json.dumps(dict(targets=[str(p) for p in targets],missing=missing,
    cache_bytes=(r/required[0]).stat().st_size,
    free_disk_kib=disk.f_bavail*disk.f_frsize//1024,parent_status=terminal['status'],
    parent_reason=terminal['reason'],parent_run_id=terminal['run_id'])))
"""


def select_node(observations: list[dict]) -> dict:
    if any(o["active"] for o in observations):
        raise direct.SafetyError("an existing V10k process is active")
    candidates = [
        o
        for o in observations
        if o["node"] in CPU_NODES
        and not o["queue"]
        and o["load1"] + 12 <= o["logical_cpus"] * 0.8
        and o["mem_available_kib"] >= 100_663_296
        and len(o["cpus"]) == 12
        and len(set(o["cpus"])) == 12
        and max(o["core_busy"]) <= 0.90
        and sum(o["core_busy"]) / 12 <= 0.35
    ]
    if not candidates:
        raise direct.SafetyError("no CPU node currently has 12 sufficiently idle physical cores")
    return min(candidates, key=lambda o: (sum(o["core_busy"]), o["load1"], o["node"]))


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


def plan(session: direct.Session, bundle: direct.Bundle) -> dict:
    state = json.loads(
        session.login(
            direct.python_command(
                PATH_PROBE,
                ROOT,
                PREFIX,
                PARENT_RUN,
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
    if (
        state["parent_run_id"] != PARENT_RUN
        or state["parent_status"] != "terminated"
        or not state["parent_reason"].startswith("scheduler_conflict:")
    ):
        raise direct.SafetyError("replacement parent is not the recorded terminal conflict")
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
    run_id = f"slot1_10500000_10531250_r3_{direct.now()}"
    return dict(
        action="plan",
        write_performed=False,
        prefix=PREFIX,
        interval=[LOWER, UPPER],
        recovery_of_prefix=PARENT_PREFIX,
        recovery_of_run_id=PARENT_RUN,
        observations=observations,
        node=selected["node"],
        cpus=selected["cpus"],
        memory_limit_bytes=64 * 1024**3,
        heartbeat_seconds=300,
        watchdog_seconds=82800,
        tol=1e-9,
        residual_gate=1e-7,
        run_id=run_id,
        command=runner_command(selected["node"], selected["cpus"], bundle, run_id),
        log=f"{ROOT}/logs/{PREFIX}.log",
        output=f"{direct.RESULT_DIR}/{PREFIX}",
    )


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
        bundle = direct.local_bundle()
        with direct.Session() as session:
            result = plan(session, bundle)
            if args.launch:
                direct.install_bundle(session, bundle)
                # New live observation after transport, before the unique intent.
                result = plan(session, bundle)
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
                dict(
                    state="UNKNOWN_ACTIVE" if launch_attempted else "BLOCKED",
                    error=str(exc),
                    launch_attempted=launch_attempted,
                    automatic_retry_forbidden=True,
                )
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
