"""One compute-node software probe; no L5 retry or shared-environment change."""
import argparse
import ast
import base64
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_tamu_load_fixed_basis_held_once_20261020 as shared
import stage1_l5_tamu_pickle_probe_20261020_r4 as worker

LOCAL, ROOT, PYTHON, NODES = shared.LOCAL, shared.ROOT, shared.PYTHON, shared.NODES
NAME, SNAPSHOT, OUTPUT = worker.NAME, str(worker.SNAPSHOT), str(worker.OUTPUT)
BASE = LOCAL / ("logs/" + NAME + ".dispatch")
PREFIX = "sensing-compressibility/static-l5-tamu-pickle-software-probe-20261020-r4/"

INSTALL = r'''
import base64,json,os,pathlib,socket,sys
snapshot=pathlib.Path(sys.argv[1]);output=pathlib.Path(sys.argv[2]);member=json.loads(sys.stdin.buffer.read(32769))
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('probe installation account differs')
if snapshot.exists() or output.exists():raise RuntimeError('new software probe source/output occupied')
body=base64.b64decode(member['payload_b64'],validate=True)
if member['name']!='stage1_l5_tamu_pickle_probe_20261020_r4.py' or len(body)!=member['bytes'] or len(body)>16384:raise RuntimeError('fixed probe source differs')
snapshot.mkdir();path=snapshot/member['name']
with path.open('xb') as stream:stream.write(body)
if path.read_bytes()!=body:raise RuntimeError('first probe source copy differs')
print(json.dumps(dict(state='ONE_TAMU_PICKLE_PROBE_SOURCE_INSTALLED_ONLY',name=member['name'],bytes=len(body),first_copy_bytes_compared=True,scientific_execution=False),sort_keys=True))
'''

VISIBLE = r'''
import json,os,pathlib,socket,sys
import numpy,scipy,pandas
node,snapshot,name,size,output=sys.argv[1:6];cases=json.loads(sys.argv[6]);snapshot=pathlib.Path(snapshot)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('probe visibility account differs')
runtime=dict(python=sys.version.split()[0],numpy=numpy.__version__,scipy=scipy.__version__,pandas=pandas.__version__)
if runtime!=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1',pandas='2.2.3'):raise RuntimeError('original recorded L5 runtime differs')
if pathlib.Path(sys.executable).resolve()!=pathlib.Path('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python').resolve():raise RuntimeError('probe executable differs')
if not (snapshot/name).is_file() or (snapshot/name).stat().st_size!=int(size) or pathlib.Path(output).exists():raise RuntimeError('probe source/output visibility differs')
for item in cases.values():
    path=pathlib.Path(item['path'])
    if not path.is_file() or not os.access(path,os.R_OK) or path.stat().st_size!=item['bytes']:raise RuntimeError('fixed original cache metadata differs')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
print(json.dumps(dict(state='TAMU_PICKLE_PROBE_DEPENDENCIES_VISIBLE_ONLY',node=node,uid=1004,gid=1008,runtime=runtime,resource_ready_at_capture=memory>=4194304 and len(os.sched_getaffinity(0))>=1,cache_bodies_read=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 16384:
        raise RuntimeError("probe request incomplete; no later request or replay")
    return json.loads(reply.stdout)


def task(nodes):
    env = dict(PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    command = shlex.join(["timeout", "300s", "env", *[key + "=" + value for key, value in env.items()], PYTHON, "-B", SNAPSHOT + "/" + NAME + ".py", "--write"])
    argv = [shared.records.CLI, "submit", "--description", "Observe two TAMU static-cache StringDtype reducers only", "--cmd", command,
        "--cwd", ROOT, "--signature", PREFIX + "two-original-caches", "--project", "sensing-compressibility", "--cpu", "1", "--ram-mb", "4096",
        "--vram", "0", "--max-auto-retry", "0", "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none",
        "--allow-cpu-training", "--cpu-training-justification", "Software-only original pickle reducer diagnosis; no eigensolve, graph fitting, projection, cache conversion or baseline rerun."]
    for node in nodes:
        argv += ["--allowed-node", node]
    return dict(command=command, argv=argv, allowed_nodes=list(nodes), signature=PREFIX + "two-original-caches", output=OUTPUT,
        cpu_cores=1, ram_mib=4096, max_auto_retry=0, result_sync=False, cases=worker.CASES)


def require_new():
    if any((row.get("signature") or "").startswith(PREFIX) or NAME + ".py" in (row.get("cmd") or "") for row in shared.records.queue_tasks()):
        raise RuntimeError("software-probe family already attempted")


def prepare():
    require_new()
    body = (LOCAL / "scripts/revision" / (NAME + ".py")).read_bytes()
    ast.parse(body, feature_version=(3, 10))
    member = dict(name=NAME + ".py", bytes=len(body), payload_b64=base64.b64encode(body).decode("ascii"))
    save("preparation_intent", dict(state="CONSUMED_BEFORE_SESSION", source=member["name"], bytes=len(body), cases=worker.CASES,
        source_cache_modified=False, compatibility_patch_applied=False, scientific_execution=False))
    ready = []
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with shared.KeyObservationSession(keys) as session:
        command = shared.transport.python_command(INSTALL, SNAPSHOT, OUTPUT, environment={"PYTHONDONTWRITEBYTECODE": "1"})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(json.dumps(member).encode()); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = shared.transport.Result(shared.transport.channel_text(stdout.read(16385), "probe source stdout"), shared.transport.channel_text(stderr.read(16385), "probe source stderr"), stdout.channel.recv_exit_status())
        result = retain("installation_result", reply, session.selected_gateway)
        if result != dict(state="ONE_TAMU_PICKLE_PROBE_SOURCE_INSTALLED_ONLY", name=member["name"], bytes=len(body), first_copy_bytes_compared=True, scientific_execution=False):
            raise RuntimeError("probe first source copy unconfirmed")
        for node in NODES:
            encoded = base64.b64encode(VISIBLE.encode()).decode("ascii")
            driver = "import base64;exec(compile(base64.b64decode(" + repr(encoded) + "),'<TAMU-pickle-probe-visibility>','exec'))"
            command = shlex.join(["env", "PYTHONDONTWRITEBYTECODE=1", "OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1", "MKL_NUM_THREADS=1", PYTHON, "-B", "-c", driver, node, SNAPSHOT, member["name"], str(len(body)), OUTPUT, json.dumps(worker.CASES)])
            value = retain("prepared_" + node, session.node(node, command, timeout=35), session.selected_gateway)
            if (value.get("state"), value.get("node"), value.get("uid"), value.get("gid"), value.get("cache_bodies_read")) != ("TAMU_PICKLE_PROBE_DEPENDENCIES_VISIBLE_ONLY", node, 1004, 1008, False):
                raise RuntimeError("probe fixed metadata visibility differs")
            if value["resource_ready_at_capture"]:
                ready.append(node)
    if not ready:
        raise RuntimeError("no actual one-CPU4GiB input-visible node")
    report = dict(state="ONE_TAMU_PICKLE_SOFTWARE_PROBE_PREPARED_NOT_SUBMITTED", task=task(ready), scientific_acceptance=False)
    save("prepared", report)
    return report


def submit():
    require_new()
    prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8"))
    item = prepared["task"]
    if (prepared.get("state") != "ONE_TAMU_PICKLE_SOFTWARE_PROBE_PREPARED_NOT_SUBMITTED" or not item["allowed_nodes"]
            or any(node not in NODES for node in item["allowed_nodes"]) or item != task(item["allowed_nodes"])):
        raise RuntimeError("fixed sole software-probe prepared command differs")
    save("submission_intent", dict(item, state="SOLE_SOFTWARE_PROBE_CONSUMED_BEFORE_CLI"))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(shared.records.STATE), SCHEDULEURM_NODES_FILE=str(shared.records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for key in shared.PASSWORD_ENVIRONMENTS:
        environment.pop(key, None)
    stdout_path, stderr_path = Path(str(BASE) + ".submission.stdout.txt"), Path(str(BASE) + ".submission.stderr.txt")
    code, uncertain = None, False
    try:
        with stdout_path.open("xb") as out, stderr_path.open("xb") as err:
            process = subprocess.Popen(item["argv"], cwd=LOCAL, env=environment, stdout=out, stderr=err,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            try:
                code = process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                uncertain = True
                try:
                    process.kill()
                except OSError:
                    pass
                try:
                    code = process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
        with stdout_path.open("rb") as stream:
            stdout = stream.read(16385).decode("utf-8")
        with stderr_path.open("rb") as stream:
            stderr = stream.read(16385).decode("utf-8")
    except Exception as exc:
        save("submission_result", dict(uncertain=True, error_type=type(exc).__name__, error=str(exc)))
        raise RuntimeError("probe CLI launch/capture uncertain; no replay") from exc
    save("submission_result", dict(returncode=code, uncertain=uncertain, stdout=stdout, stderr=stderr))
    ids = re.findall(r"submitted (t\d+)", stdout, re.IGNORECASE)
    if uncertain or code or stderr or len(stdout.encode()) > 16384 or len(ids) != 1:
        raise RuntimeError("probe submission uncertain; no replay")
    row = shared.records.exact_queue_records(ids)[ids[0]]
    if (row.get("signature"), row.get("cwd"), row.get("cmd")) != (item["signature"], ROOT, item["command"]):
        raise RuntimeError("sole software-probe actual command differs")
    report = dict(item, state="ONE_TAMU_PICKLE_SOFTWARE_PROBE_SUBMITTED_NOT_SCIENCE", task_id=ids[0], scientific_acceptance=False)
    save("submission_receipt", report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit")); args = parser.parse_args(); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_TAMU_PICKLE_SOFTWARE_PROBE_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for key in shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())


