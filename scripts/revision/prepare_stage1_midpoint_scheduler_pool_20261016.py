"""Install one small pool launcher and verify real prerequisites on six CPU nodes."""
import base64
import hashlib
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_seq17_midpoint_capacity_20261016 as original
import stage1_seq17_midpoint_scheduler_pool_20261016 as launcher

ROOT = original.ROOT
BASE = "logs/stage1_midpoint_scheduler_pool_preparation_20261016_r1"
SNAPSHOT = "code_snapshots/stage1_seq17_midpoint_scheduler_pool_20261016_r1"
LOCAL_SOURCE = "scripts/revision/stage1_seq17_midpoint_scheduler_pool_20261016.py"
REMOTE_SOURCE = SNAPSHOT + "/" + LOCAL_SOURCE
NODES = tuple(f"node{i:03d}" for i in range(1, 7))


def save(label, value):
    with (ROOT / (BASE + "." + label + ".json")).open("x", encoding="utf-8") as f:
        json.dump(value, f, sort_keys=True)
        f.write("\n")


def request(session, label, source, *args, node=None):
    command = original.p.existing.transport.python_command(source, *args,
        environment={"PYTHONDONTWRITEBYTECODE": "1", "OPENBLAS_NUM_THREADS": "1",
                     "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"})
    reply = session.node(node, command, timeout=60) if node else session.login(command, timeout=60)
    save(label, dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                     stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError(label + " incomplete; no further remote requests")
    return json.loads(reply.stdout)


def run_once():
    if Path.cwd().resolve() != ROOT.resolve():
        raise RuntimeError("run from project root")
    save("intent", dict(state="CONSUMED_BEFORE_SESSION", task_id="t4112",
                        scope="SINGLE_NEW_LAUNCHER_AND_ACTUAL_SIX_NODE_PREREQUISITES"))
    task = next(t for t in json.loads(original.p.existing.QUEUE_PATH.read_text())["tasks"] if t["id"] == "t4112")
    if task["status"] != "queued" or task.get("started_at") or task.get("remote_pids"):
        raise RuntimeError("t4112 is no longer unstarted; no placement change")
    body = (ROOT / LOCAL_SOURCE).read_bytes()
    item = dict(relative=REMOTE_SOURCE, sha256=hashlib.sha256(body).hexdigest(),
                body_b64=base64.b64encode(body).decode())
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    eligible = []
    with original.p.existing.KeyObservationSession(keys) as session:
        result = request(session, "installation", original.p.existing.INSTALL_SOURCE,
                         original.REMOTE_ROOT, json.dumps([item]))
        if result != dict(state="EXCLUSIVELY_INSTALLED", files=[dict(relative=REMOTE_SOURCE,
                size=len(body), sha256=item["sha256"])]):
            raise RuntimeError("new launcher exclusive installation differs")
        members = launcher.MEMBERS + [(REMOTE_SOURCE, len(body))]
        for node in NODES:
            facts = request(session, node, launcher.RESOURCE_SOURCE, original.REMOTE_ROOT,
                SNAPSHOT, original.OUTPUT, node, "installed", "null", json.dumps(members), node=node)
            original.validate_capture(facts, node)
            if facts["eligible"]:
                eligible.append(node)
    if not eligible:
        raise RuntimeError("no verified eligible CPU node; leave original queued task unchanged")
    report = dict(state="POOL_LAUNCHER_INSTALLED_PREREQUISITES_VERIFIED_NOT_YET_EDITED",
        task_id="t4112", eligible_nodes=eligible, launcher=original.REMOTE_ROOT + "/" + REMOTE_SOURCE,
        original_worker=launcher.WORKER, original_binding=launcher.BINDING,
        environment_installation=False, scientific_submission=False, numeric_change=False)
    save("receipt", report)
    return report


if __name__ == "__main__":
    code = 2
    try:
        print(json.dumps(run_once(), sort_keys=True))
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_POOL_PREREQUISITES_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
        try:
            save("disposition", report)
        except FileExistsError:
            pass
        print(json.dumps(report, sort_keys=True))
    finally:
        for name in original.p.existing.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    raise SystemExit(code)
